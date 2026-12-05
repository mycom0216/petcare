"""예방접종 스케줄 서비스.

목적: 접종을 기록하고 다음 접종일을 계산하며 임박/지연 알림을 만든다.
역할: vaccine_types 관리, vaccinations 기록(다음 접종일 = 접종일 + 주기), 스케줄 상태 판정.
사용처: petcare.cli(vaccine-types/vaccine-add/vaccine-schedule/vaccine-alerts).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional

from petcare.models import VaccineStatus, VaccineType
from petcare.service import expenses
from petcare.service.pets import get_pet, list_pets
from petcare.util import PetcareError, add_days, parse_date, to_model

# 다음 접종일까지 이 일수 이하로 남으면 '임박'으로 본다.
DEFAULT_WARN_DAYS = 14


def list_vaccine_types(conn: sqlite3.Connection) -> List[VaccineType]:
    """백신 종류 전체를 돌려준다.

    Args:
        conn: DB 연결.

    Returns:
        VaccineType 리스트(id 순).
    """
    rows = conn.execute("SELECT * FROM vaccine_types ORDER BY id").fetchall()
    return [to_model(VaccineType, r) for r in rows]


def add_vaccine_type(
    conn: sqlite3.Connection,
    name: str,
    species: str,
    interval_days: int,
    description: Optional[str] = None,
) -> int:
    """새 백신 종류를 등록한다.

    Args:
        conn: DB 연결.
        name: 백신 이름(중복 불가).
        species: 'dog' | 'cat' | 'all'.
        interval_days: 접종 주기(일), 1 이상.
        description: 설명(선택).

    Returns:
        vaccine_types.id.

    Raises:
        PetcareError: 값이 잘못되었거나 이름이 중복일 때.
    """
    if species not in ("dog", "cat", "all"):
        raise PetcareError("백신 대상 종은 dog, cat, all 중 하나여야 합니다.")
    if interval_days <= 0:
        raise PetcareError("접종 주기(일)는 1 이상이어야 합니다.")
    try:
        cur = conn.execute(
            "INSERT INTO vaccine_types (name, species, interval_days, description) VALUES (?, ?, ?, ?)",
            (name, species, interval_days, description),
        )
    except sqlite3.IntegrityError:
        raise PetcareError(f"이미 등록된 백신 이름입니다: {name}")
    conn.commit()
    return cur.lastrowid


def get_vaccine_type(conn: sqlite3.Connection, vaccine_type_id: int) -> VaccineType:
    """id 로 백신 종류를 조회한다.

    Args:
        conn: DB 연결.
        vaccine_type_id: vaccine_types.id.

    Returns:
        VaccineType.

    Raises:
        PetcareError: 없는 id 일 때.
    """
    row = conn.execute("SELECT * FROM vaccine_types WHERE id = ?", (vaccine_type_id,)).fetchone()
    if row is None:
        raise PetcareError(f"id={vaccine_type_id} 인 백신 종류가 없습니다.")
    return to_model(VaccineType, row)


def calc_next_due(given_date: str, interval_days: int) -> str:
    """다음 접종일을 계산한다.

    Args:
        given_date: 접종일 'YYYY-MM-DD'.
        interval_days: 접종 주기(일).

    Returns:
        접종일 + 주기 의 'YYYY-MM-DD'.
    """
    return add_days(given_date, interval_days)


def record_vaccination(
    conn: sqlite3.Connection,
    pet_id: int,
    vaccine_type_id: int,
    given_date: str,
    clinic: Optional[str] = None,
    note: Optional[str] = None,
    cost: int = 0,
    today: Optional[date] = None,
) -> int:
    """접종을 기록하고 다음 접종일을 저장한다. cost>0 이면 '접종' 비용도 함께 기록한다.

    Args:
        conn: DB 연결.
        pet_id: 대상 펫 id.
        vaccine_type_id: 백신 종류 id.
        given_date: 접종일(미래 불가).
        clinic: 병원명(선택).
        note: 메모(선택).
        cost: 접종 비용(원). 0 이면 비용 기록을 만들지 않는다.
        today: 기준일(테스트용).

    Returns:
        vaccinations.id.

    Raises:
        PetcareError: 펫/백신 없음, 종 불일치, 날짜 오류, 비용 음수.
    """
    today = today or date.today()
    pet = get_pet(conn, pet_id)
    vt = get_vaccine_type(conn, vaccine_type_id)
    # 고양이에게 강아지 전용 백신을 기록하는 등의 실수를 막는다.
    if vt.species != "all" and vt.species != pet.species:
        raise PetcareError(f"'{vt.name}' 은(는) {vt.species} 전용 백신이라 {pet.name}({pet.species})에게 기록할 수 없습니다.")
    if parse_date(given_date, "접종일") > today:
        raise PetcareError("접종일이 미래 날짜일 수 없습니다.")
    if cost < 0:
        raise PetcareError("비용은 0 이상이어야 합니다.")

    next_due = calc_next_due(given_date, vt.interval_days)
    cur = conn.execute(
        "INSERT INTO vaccinations (pet_id, vaccine_type_id, given_date, next_due_date, clinic, note)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (pet_id, vaccine_type_id, given_date, next_due, clinic, note),
    )
    # 접종을 먼저 등록해 발급받은 행 ID를 비용 기록에 연결한다. 날짜와 이름만 비교하지 않아도 이 비용이 어느 접종에서 나온 것인지 조회할 수 있다.
    vacc_id = cur.lastrowid
    if cost > 0:
        # 접종 기록과 비용 기록은 한 트랜잭션: 둘 다 저장되거나 둘 다 취소되어야 통계가 어긋나지 않는다.
        expenses.add_expense(
            conn, pet_id, given_date, "접종", cost, f"{vt.name} 접종", vaccination_id=vacc_id, commit=False
        )
    conn.commit()
    return vacc_id


def classify(days_left: int, warn_days: int = DEFAULT_WARN_DAYS) -> str:
    """남은 일수로 상태를 판정한다.

    Args:
        days_left: 다음 접종일까지 남은 일수(음수=지남).
        warn_days: 임박 기준 일수.

    Returns:
        'overdue'(0 미만) | 'soon'(0 ~ warn_days) | 'ok'.
    """
    if days_left < 0:
        return "overdue"
    if days_left <= warn_days:
        return "soon"
    return "ok"


def get_schedule(
    conn: sqlite3.Connection,
    pet_id: int,
    today: Optional[date] = None,
    warn_days: int = DEFAULT_WARN_DAYS,
) -> List[VaccineStatus]:
    """한 펫에게 해당하는 모든 백신의 현재 상태를 돌려준다.

    Args:
        conn: DB 연결.
        pet_id: 펫 id.
        today: 기준일(기본 오늘).
        warn_days: 임박 기준 일수.

    Returns:
        VaccineStatus 리스트. 급한 순(지연 -> 임박 -> 여유 -> 미접종)으로 정렬.

    Raises:
        PetcareError: 펫이 없을 때.
    """
    today = today or date.today()
    pet = get_pet(conn, pet_id)
    result: List[VaccineStatus] = []
    for vt in list_vaccine_types(conn):
        if vt.species != "all" and vt.species != pet.species:
            continue  # 이 펫과 상관없는 백신은 스케줄에서 제외
        # 같은 백신을 여러 번 맞았다면 '가장 최근 접종'만 기준이 된다.
        row = conn.execute(
            "SELECT given_date, next_due_date FROM vaccinations"
            " WHERE pet_id = ? AND vaccine_type_id = ? ORDER BY given_date DESC, id DESC LIMIT 1",
            (pet_id, vt.id),
        ).fetchone()
        if row is None:
            result.append(VaccineStatus(pet.id, pet.name, vt.name, None, None, None, "never"))
            continue
        # 저장해 둔 다음 접종일에서 조회 기준일을 뺀다. 기준일을 인자로 받으므로 오늘 마감인 경우(0일)와 기한을 넘긴 경우(음수)를 테스트할 수 있다.
        days_left = (parse_date(row["next_due_date"]) - today).days
        result.append(
            VaccineStatus(
                pet.id, pet.name, vt.name, row["given_date"], row["next_due_date"],
                days_left, classify(days_left, warn_days),
            )
        )
    order = {"overdue": 0, "soon": 1, "ok": 2, "never": 3}
    # 상태 우선순위, 같으면 남은 일수가 적은 것 먼저
    result.sort(key=lambda s: (order[s.status], s.days_left if s.days_left is not None else 10**9))
    return result


def get_alerts(
    conn: sqlite3.Connection,
    today: Optional[date] = None,
    warn_days: int = DEFAULT_WARN_DAYS,
) -> List[VaccineStatus]:
    """모든 반려동물의 임박/지연 접종만 모아 돌려준다.

    Args:
        conn: DB 연결.
        today: 기준일.
        warn_days: 임박 기준 일수.

    Returns:
        status 가 'overdue' 또는 'soon' 인 VaccineStatus(남은 일수 오름차순).
        미접종('never')은 "알림"이 아니라 "안내" 성격이라 제외한다.
    """
    alerts: List[VaccineStatus] = []
    for pet in list_pets(conn):
        for s in get_schedule(conn, pet.id, today, warn_days):
            if s.status in ("overdue", "soon"):
                alerts.append(s)
    alerts.sort(key=lambda s: s.days_left)
    return alerts
