"""사료 관리 및 급여량 계산 서비스.

목적: 체중 기반 RER 공식으로 하루 필요 열량과 사료 급여량(g)을 계산한다.
역할: foods CRUD, RER/MER 계산 순수 함수, 최근 체중을 이용한 급여량 계산.
사용처: petcare.cli(food-add/food-list/feed-calc).

공식:
    RER(kcal/일) = 70 x 체중(kg)^0.75
    MER(kcal/일) = RER x 계수(생애단계, 중성화, 목표)
    급여량(g/일) = MER / (사료 kcal per 100g) x 100
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional, Tuple

from petcare.models import FeedingResult, Food, Pet
from petcare.service.pets import age_in_months, get_pet
from petcare.service.weights import latest_weight
from petcare.util import PetcareError, to_model

GOALS = ("maintain", "lose", "gain")


def rer(weight_kg: float) -> float:
    """안정시 에너지 요구량(RER)을 계산한다.

    Args:
        weight_kg: 체중(kg), 0 초과.

    Returns:
        70 x 체중^0.75 (kcal/일).

    Raises:
        PetcareError: 체중이 0 이하일 때.
    """
    if weight_kg <= 0:
        raise PetcareError("체중은 0보다 커야 합니다.")
    return 70 * weight_kg ** 0.75


# 급여량 추정에 필요한 배율 선택과 사료별 무게 변환을 분리한다. 이 결과는 기록용 추정치이며 수의사의 개별 처방을 대신하지 않는다.
def choose_factor(pet: Pet, goal: str = "maintain", today: Optional[date] = None) -> Tuple[str, float]:
    """생애단계/중성화/목표에 맞는 MER 계수를 고른다.

    Args:
        pet: 대상 Pet.
        goal: 'maintain'(유지) | 'lose'(감량) | 'gain'(증량).
        today: 기준일(나이 계산용).

    Returns:
        (단계 설명 문자열, 계수).

    Raises:
        PetcareError: goal 값이 잘못되었을 때.
    """
    if goal not in GOALS:
        raise PetcareError(f"목표(goal)는 {GOALS} 중 하나여야 합니다: {goal!r}")
    months = age_in_months(pet, today)

    # 성장기는 체중 목표보다 성장이 우선이므로 goal 을 무시하고 성장 계수를 쓴다.
    if pet.species == "dog":
        if months < 4:
            return "성장기(4개월 미만)", 3.0
        if months < 12:
            return "성장기(4~12개월)", 2.0
        adult = 1.6 if pet.neutered else 1.8
        lose = 1.0
    else:  # cat
        if months < 12:
            return "성장기(12개월 미만)", 2.5
        adult = 1.2 if pet.neutered else 1.4
        lose = 0.8

    label = "중성화 성체" if pet.neutered else "미중성 성체"
    if goal == "lose":
        return f"{label}-감량", lose
    if goal == "gain":
        return f"{label}-증량", round(adult * 1.2, 2)  # 유지 계수의 120%
    return label, adult


def add_food(
    conn: sqlite3.Connection, name: str, species: str, kcal_per_100g: float, note: Optional[str] = None
) -> int:
    """사료 제품을 등록한다.

    Args:
        conn: DB 연결.
        name: 제품명(중복 불가).
        species: 'dog' | 'cat' | 'all'.
        kcal_per_100g: 사료 100g 당 열량(kcal), 0 초과.
        note: 메모.

    Returns:
        foods.id.

    Raises:
        PetcareError: 값 오류 또는 이름 중복.
    """
    if species not in ("dog", "cat", "all"):
        raise PetcareError("사료 대상 종은 dog, cat, all 중 하나여야 합니다.")
    if kcal_per_100g <= 0:
        raise PetcareError("사료 열량은 0보다 커야 합니다.")
    try:
        cur = conn.execute(
            "INSERT INTO foods (name, species, kcal_per_100g, note) VALUES (?, ?, ?, ?)",
            (name, species, kcal_per_100g, note),
        )
    except sqlite3.IntegrityError:
        raise PetcareError(f"이미 등록된 사료입니다: {name}")
    conn.commit()
    return cur.lastrowid


def list_foods(conn: sqlite3.Connection) -> List[Food]:
    """등록된 사료 전체를 돌려준다.

    Args:
        conn: DB 연결.

    Returns:
        Food 리스트(id 순).
    """
    return [to_model(Food, r) for r in conn.execute("SELECT * FROM foods ORDER BY id").fetchall()]


def get_food(conn: sqlite3.Connection, food_id: int) -> Food:
    """id 로 사료를 조회한다.

    Args:
        conn: DB 연결.
        food_id: foods.id.

    Returns:
        Food.

    Raises:
        PetcareError: 없는 id 일 때.
    """
    row = conn.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
    if row is None:
        raise PetcareError(f"id={food_id} 인 사료가 없습니다.")
    return to_model(Food, row)


def calc_feeding(
    conn: sqlite3.Connection,
    pet_id: int,
    food_id: int,
    goal: str = "maintain",
    meals_per_day: int = 2,
    weight_kg: Optional[float] = None,
    today: Optional[date] = None,
) -> FeedingResult:
    """펫 + 사료 조합의 하루/1회 급여량을 계산한다.

    Args:
        conn: DB 연결.
        pet_id: 펫 id.
        food_id: 사료 id.
        goal: 'maintain' | 'lose' | 'gain'.
        meals_per_day: 하루 급여 횟수(1 이상).
        weight_kg: 체중 직접 지정(없으면 가장 최근 체중 기록 사용).
        today: 기준일.

    Returns:
        FeedingResult.

    Raises:
        PetcareError: 펫/사료 없음, 체중 기록 없음, 사료가 다른 종 전용, 횟수 오류.
    """
    pet = get_pet(conn, pet_id)
    food = get_food(conn, food_id)
    if meals_per_day < 1:
        raise PetcareError("급여 횟수는 1 이상이어야 합니다.")
    if food.species != "all" and food.species != pet.species:
        raise PetcareError(f"'{food.name}' 은(는) {food.species} 전용 사료입니다.")

    if weight_kg is None:
        latest = latest_weight(conn, pet_id)
        if latest is None:
            raise PetcareError("체중 기록이 없습니다. 체중을 먼저 기록하거나 --weight 로 지정하세요.")
        weight_kg = latest.weight_kg

    stage, factor = choose_factor(pet, goal, today)
    base = rer(weight_kg)
    mer = base * factor
    grams = mer / food.kcal_per_100g * 100  # kcal 을 사료 열량 밀도로 나눠 g 으로 환산
    return FeedingResult(
        pet_name=pet.name,
        weight_kg=weight_kg,
        food_name=food.name,
        stage=stage,
        rer_kcal=round(base, 1),
        factor=factor,
        mer_kcal=round(mer, 1),
        grams_per_day=round(grams, 1),
        meals_per_day=meals_per_day,
        grams_per_meal=round(grams / meals_per_day, 1),
    )
