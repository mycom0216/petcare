"""비용 기록 및 월별 통계 서비스.

목적: 반려동물 관련 지출을 기록하고 월별/카테고리별로 집계한다.
역할: expenses CRUD, SQL GROUP BY 기반 월별 통계.
사용처: petcare.cli(expense-*), service.visits / service.vaccines(자동 비용 생성).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional

from petcare.models import Expense, MonthlyStat
from petcare.service.pets import get_pet
from petcare.util import PetcareError, parse_date, to_model

CATEGORIES = ("진료", "접종", "약", "사료", "용품", "미용", "기타")


def add_expense(
    conn: sqlite3.Connection,
    pet_id: int,
    expense_date: str,
    category: str,
    amount: int,
    description: Optional[str] = None,
    visit_id: Optional[int] = None,
    vaccination_id: Optional[int] = None,
    commit: bool = True,
) -> int:
    """비용 1건을 기록한다.

    Args:
        conn: DB 연결.
        pet_id: 대상 펫 id.
        expense_date: 지출일 'YYYY-MM-DD'.
        category: CATEGORIES 중 하나.
        amount: 금액(원), 1 이상 정수.
        description: 설명(선택).
        visit_id / vaccination_id: 원본 진료/접종 기록 id(선택).
        commit: False 면 커밋하지 않는다(호출자가 한 트랜잭션으로 묶을 때).

    Returns:
        expenses.id.

    Raises:
        PetcareError: 펫 없음, 카테고리/금액/날짜 오류.
    """
    get_pet(conn, pet_id)
    if category not in CATEGORIES:
        raise PetcareError(f"카테고리는 {CATEGORIES} 중 하나여야 합니다: {category!r}")
    if not isinstance(amount, int) or amount <= 0:
        raise PetcareError("금액은 1 이상의 정수(원)여야 합니다.")
    parse_date(expense_date, "지출일")
    cur = conn.execute(
        "INSERT INTO expenses (pet_id, expense_date, category, amount, description, visit_id, vaccination_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (pet_id, expense_date, category, amount, description, visit_id, vaccination_id),
    )
    if commit:
        conn.commit()
    return cur.lastrowid


def list_expenses(
    conn: sqlite3.Connection, pet_id: Optional[int] = None, month: Optional[str] = None
) -> List[Expense]:
    """비용 목록을 최신순으로 돌려준다.

    Args:
        conn: DB 연결.
        pet_id: 지정하면 해당 펫만.
        month: 'YYYY-MM' 지정 시 그 달만.

    Returns:
        Expense 리스트.

    Raises:
        PetcareError: month 형식이 틀릴 때.
    """
    sql = "SELECT * FROM expenses WHERE 1=1"
    params: list = []
    if pet_id is not None:
        sql += " AND pet_id = ?"
        params.append(pet_id)
    if month is not None:
        parse_date(month + "-01", "월")  # 'YYYY-MM' 형식 검증을 날짜 파서에 맡긴다
        # strftime 으로 'YYYY-MM' 만 잘라 비교한다.
        sql += " AND strftime('%Y-%m', expense_date) = ?"
        params.append(month)
    sql += " ORDER BY expense_date DESC, id DESC"
    return [to_model(Expense, r) for r in conn.execute(sql, params).fetchall()]


# 개별 비용 행을 나열하는 기능과 월간 집계를 분리한다. 집계용 기준 월을 넘기므로 저장된 원본 날짜를 바꾸지 않고 이전 달도 비교할 수 있다.
def monthly_stats(
    conn: sqlite3.Connection, pet_id: Optional[int] = None, year: Optional[int] = None
) -> List[MonthlyStat]:
    """월별 합계와 카테고리별 합계를 집계한다.

    Args:
        conn: DB 연결.
        pet_id: 지정하면 해당 펫만, None 이면 전체 합산.
        year: 지정하면 그 해만.

    Returns:
        MonthlyStat 리스트(월 오름차순). 지출이 없는 달은 포함되지 않는다.
    """
    sql = (
        "SELECT strftime('%Y-%m', expense_date) AS month, category, SUM(amount) AS total "
        "FROM expenses WHERE 1=1"
    )
    params: list = []
    if pet_id is not None:
        sql += " AND pet_id = ?"
        params.append(pet_id)
    if year is not None:
        sql += " AND strftime('%Y', expense_date) = ?"
        params.append(f"{year:04d}")
    sql += " GROUP BY month, category ORDER BY month, category"

    stats: dict = {}
    for row in conn.execute(sql, params).fetchall():
        # 같은 달의 행들을 하나의 MonthlyStat 으로 모은다.
        stat = stats.setdefault(row["month"], MonthlyStat(month=row["month"]))
        stat.by_category[row["category"]] = row["total"]
        stat.total += row["total"]
    return list(stats.values())
