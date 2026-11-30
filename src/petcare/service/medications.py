"""투약 기록 서비스.

목적: 약 복용 이력과 "현재 복용 중인 약"을 관리한다.
역할: medications CRUD, 특정 날짜 기준 복용 중 판정.
사용처: petcare.cli(med-add/med-list).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional

from petcare.models import Medication
from petcare.service.pets import get_pet
from petcare.service.visits import get_visit
from petcare.util import PetcareError, parse_date, to_model


def add_medication(
    conn: sqlite3.Connection,
    pet_id: int,
    name: str,
    start_date: str,
    end_date: Optional[str] = None,
    dosage: Optional[str] = None,
    frequency: Optional[str] = None,
    visit_id: Optional[int] = None,
    note: Optional[str] = None,
) -> int:
    """투약 기록을 추가한다.

    Args:
        conn: DB 연결.
        pet_id: 펫 id.
        name: 약 이름(필수).
        start_date: 투약 시작일.
        end_date: 종료일(없으면 계속 복용 중으로 간주).
        dosage: 용량 예 '1정'.
        frequency: 횟수 예 '하루 2회'.
        visit_id: 연결할 진료 id(선택, 같은 펫의 진료여야 함).
        note: 메모.

    Returns:
        medications.id.

    Raises:
        PetcareError: 펫/진료 없음, 약 이름 누락, 종료일이 시작일보다 빠름, 진료가 다른 펫의 것일 때.
    """
    get_pet(conn, pet_id)
    if not name or not name.strip():
        raise PetcareError("약 이름은 비워 둘 수 없습니다.")
    start = parse_date(start_date, "시작일")
    if end_date is not None and parse_date(end_date, "종료일") < start:
        raise PetcareError("종료일은 시작일보다 빠를 수 없습니다.")
    if visit_id is not None:
        visit = get_visit(conn, visit_id)
        # 다른 펫의 진료에 약을 연결하면 기록이 뒤섞이므로 막는다.
        if visit.pet_id != pet_id:
            raise PetcareError("연결하려는 진료 기록이 이 반려동물의 것이 아닙니다.")

    cur = conn.execute(
        "INSERT INTO medications (pet_id, visit_id, name, dosage, frequency, start_date, end_date, note)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (pet_id, visit_id, name.strip(), dosage, frequency, start_date, end_date, note),
    )
    conn.commit()
    return cur.lastrowid


def list_medications(
    conn: sqlite3.Connection, pet_id: int, active_on: Optional[date] = None
) -> List[Medication]:
    """투약 기록을 돌려준다.

    Args:
        conn: DB 연결.
        pet_id: 펫 id.
        active_on: 지정하면 그 날짜에 복용 중인 약만(시작일 <= 날짜 <= 종료일, 종료일 없으면 계속).

    Returns:
        Medication 리스트(시작일 최신순).

    Raises:
        PetcareError: 펫이 없을 때.
    """
    get_pet(conn, pet_id)
    sql = "SELECT * FROM medications WHERE pet_id = ?"
    params: list = [pet_id]
    if active_on is not None:
        day = active_on.isoformat()
        # end_date IS NULL 은 '종료일 미정 = 계속 복용' 이라는 뜻이다.
        sql += " AND start_date <= ? AND (end_date IS NULL OR end_date >= ?)"
        params += [day, day]
    sql += " ORDER BY start_date DESC, id DESC"
    return [to_model(Medication, r) for r in conn.execute(sql, params).fetchall()]
