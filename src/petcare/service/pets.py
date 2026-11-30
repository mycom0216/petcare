"""반려동물 프로필 서비스.

목적: 반려동물 등록/조회/삭제와 나이 계산.
역할: pets 테이블에 대한 CRUD 및 입력 검증.
사용처: petcare.cli(pet-* 명령), 다른 서비스(펫 존재 확인).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional

from petcare.models import Pet
from petcare.util import PetcareError, parse_date, to_model

VALID_SPECIES = ("dog", "cat")


def add_pet(
    conn: sqlite3.Connection,
    name: str,
    species: str,
    birth_date: str,
    breed: Optional[str] = None,
    sex: Optional[str] = None,
    neutered: bool = False,
    today: Optional[date] = None,
) -> int:
    """반려동물을 등록한다.

    Args:
        conn: DB 연결.
        name: 이름(공백 불가).
        species: 'dog' 또는 'cat'.
        birth_date: 생일 'YYYY-MM-DD' (미래 날짜 불가).
        breed: 품종(선택).
        sex: 'M' 또는 'F'(선택).
        neutered: 중성화 여부.
        today: 기준일(테스트용, 기본 오늘).

    Returns:
        새로 만들어진 pets.id.

    Raises:
        PetcareError: 이름이 비었거나 종/성별 값이 틀렸거나 생일이 미래일 때.
    """
    today = today or date.today()
    if not name or not name.strip():
        raise PetcareError("이름은 비워 둘 수 없습니다.")
    if species not in VALID_SPECIES:
        raise PetcareError(f"종(species)은 {VALID_SPECIES} 중 하나여야 합니다: {species!r}")
    if sex is not None and sex not in ("M", "F"):
        raise PetcareError("성별(sex)은 M 또는 F 여야 합니다.")
    born = parse_date(birth_date, "생일")
    # 아직 태어나지 않은 날짜는 나이 계산이 음수가 되므로 막는다.
    if born > today:
        raise PetcareError("생일이 미래 날짜일 수 없습니다.")

    cur = conn.execute(
        "INSERT INTO pets (name, species, breed, sex, birth_date, neutered) VALUES (?, ?, ?, ?, ?, ?)",
        (name.strip(), species, breed, sex, birth_date, 1 if neutered else 0),
    )
    conn.commit()
    return cur.lastrowid


def get_pet(conn: sqlite3.Connection, pet_id: int) -> Pet:
    """id 로 반려동물 1마리를 조회한다.

    Args:
        conn: DB 연결.
        pet_id: pets.id.

    Returns:
        Pet 객체.

    Raises:
        PetcareError: 해당 id 가 없을 때. 다른 서비스도 이 함수로 "펫 존재 확인"을 한다.
    """
    row = conn.execute("SELECT * FROM pets WHERE id = ?", (pet_id,)).fetchone()
    if row is None:
        raise PetcareError(f"id={pet_id} 인 반려동물이 없습니다.")
    return to_model(Pet, row)


def list_pets(conn: sqlite3.Connection) -> List[Pet]:
    """모든 반려동물을 id 순으로 돌려준다.

    Args:
        conn: DB 연결.

    Returns:
        Pet 리스트(없으면 빈 리스트).
    """
    rows = conn.execute("SELECT * FROM pets ORDER BY id").fetchall()
    return [to_model(Pet, r) for r in rows]


def delete_pet(conn: sqlite3.Connection, pet_id: int) -> None:
    """반려동물과 그에 딸린 모든 기록을 삭제한다(외래키 CASCADE).

    Args:
        conn: DB 연결.
        pet_id: 삭제할 pets.id.

    Raises:
        PetcareError: 존재하지 않는 id 일 때.
    """
    get_pet(conn, pet_id)  # 없으면 여기서 예외
    conn.execute("DELETE FROM pets WHERE id = ?", (pet_id,))
    conn.commit()


def age_in_months(pet: Pet, today: Optional[date] = None) -> int:
    """만 개월 수 나이를 계산한다.

    Args:
        pet: Pet 객체.
        today: 기준일(기본 오늘).

    Returns:
        생일부터 기준일까지의 완전히 지난 개월 수(0 이상).
    """
    today = today or date.today()
    born = parse_date(pet.birth_date, "생일")
    months = (today.year - born.year) * 12 + (today.month - born.month)
    # 이번 달의 '일'이 아직 생일 '일'에 못 미치면 한 달이 아직 안 찬 것이다.
    if today.day < born.day:
        months -= 1
    return max(months, 0)


def format_age(months: int) -> str:
    """개월 수를 '2살 3개월' 같은 문자열로 바꾼다.

    Args:
        months: 개월 수.

    Returns:
        1년 미만이면 'N개월', 이상이면 'N살 M개월'.
    """
    years, rest = divmod(months, 12)
    if years == 0:
        return f"{rest}개월"
    return f"{years}살 {rest}개월"
