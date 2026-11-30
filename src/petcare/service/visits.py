"""병원 진료 기록 서비스.

목적: 진료 내역을 기록/조회하고 진료비를 비용 통계와 연결한다.
역할: vet_visits CRUD, cost>0 이면 expenses('진료') 자동 생성.
사용처: petcare.cli(visit-add/visit-list), service.medications(진료 id 검증).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional

from petcare.models import VetVisit
from petcare.service import expenses
from petcare.service.pets import get_pet
from petcare.util import PetcareError, parse_date, to_model


def add_visit(
    conn: sqlite3.Connection,
    pet_id: int,
    visit_date: str,
    reason: str,
    clinic: Optional[str] = None,
    diagnosis: Optional[str] = None,
    cost: int = 0,
    note: Optional[str] = None,
    today: Optional[date] = None,
) -> int:
    """진료 1건을 기록한다. cost>0 이면 '진료' 비용도 같은 트랜잭션으로 기록한다.

    Args:
        conn: DB 연결.
        pet_id: 대상 펫 id.
        visit_date: 진료일(미래 불가).
        reason: 진료 사유(필수).
        clinic: 병원명.
        diagnosis: 진단명.
        cost: 진료비(원), 0 이상.
        note: 메모.
        today: 기준일(테스트용).

    Returns:
        vet_visits.id.

    Raises:
        PetcareError: 펫 없음, 사유 누락, 날짜/비용 오류.
    """
    today = today or date.today()
    get_pet(conn, pet_id)
    if not reason or not reason.strip():
        raise PetcareError("진료 사유는 비워 둘 수 없습니다.")
    if parse_date(visit_date, "진료일") > today:
        raise PetcareError("진료일이 미래 날짜일 수 없습니다.")
    if cost < 0:
        raise PetcareError("진료비는 0 이상이어야 합니다.")

    cur = conn.execute(
        "INSERT INTO vet_visits (pet_id, visit_date, clinic, reason, diagnosis, cost, note)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (pet_id, visit_date, clinic, reason.strip(), diagnosis, cost, note),
    )
    visit_id = cur.lastrowid
    if cost > 0:
        # 진료 기록과 비용 기록을 한 트랜잭션으로 묶는다(중간 실패 시 둘 다 롤백).
        expenses.add_expense(
            conn, pet_id, visit_date, "진료", cost, reason.strip(), visit_id=visit_id, commit=False
        )
    conn.commit()
    return visit_id


def get_visit(conn: sqlite3.Connection, visit_id: int) -> VetVisit:
    """id 로 진료 기록을 조회한다.

    Args:
        conn: DB 연결.
        visit_id: vet_visits.id.

    Returns:
        VetVisit.

    Raises:
        PetcareError: 없는 id 일 때.
    """
    row = conn.execute("SELECT * FROM vet_visits WHERE id = ?", (visit_id,)).fetchone()
    if row is None:
        raise PetcareError(f"id={visit_id} 인 진료 기록이 없습니다.")
    return to_model(VetVisit, row)


def list_visits(conn: sqlite3.Connection, pet_id: int, limit: Optional[int] = None) -> List[VetVisit]:
    """한 펫의 진료 기록을 최신순으로 돌려준다.

    Args:
        conn: DB 연결.
        pet_id: 펫 id.
        limit: 최대 개수(없으면 전체).

    Returns:
        VetVisit 리스트.

    Raises:
        PetcareError: 펫이 없을 때.
    """
    get_pet(conn, pet_id)
    sql = "SELECT * FROM vet_visits WHERE pet_id = ? ORDER BY visit_date DESC, id DESC"
    params: list = [pet_id]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    return [to_model(VetVisit, r) for r in conn.execute(sql, params).fetchall()]
