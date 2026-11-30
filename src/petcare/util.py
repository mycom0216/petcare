"""공용 유틸리티: 예외, 날짜 파싱, Row -> dataclass 변환.

목적: 서비스/CLI 가 함께 쓰는 작은 도구를 한 곳에 둔다.
역할: PetcareError(사용자 입력 오류), parse_date, add_days, to_model.
사용처: petcare.service.*, petcare.cli.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Optional, Type, TypeVar

T = TypeVar("T")


class PetcareError(Exception):
    """사용자 입력이 잘못되었거나 업무 규칙을 위반했을 때 발생시키는 예외.

    CLI 는 이 예외만 잡아서 친절한 메시지로 보여 준다(그 외 예외는 버그이므로 그대로 노출).
    """


def parse_date(text: str, field_name: str = "날짜") -> date:
    """'YYYY-MM-DD' 문자열을 date 로 변환한다.

    Args:
        text: 입력 문자열.
        field_name: 오류 메시지에 쓸 항목 이름.

    Returns:
        datetime.date 객체.

    Raises:
        PetcareError: 형식이 틀리거나 존재하지 않는 날짜일 때.
    """
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise PetcareError(f"{field_name} 형식이 올바르지 않습니다(YYYY-MM-DD): {text!r}")


def add_days(day: str, days: int) -> str:
    """날짜 문자열에 일수를 더해 새 날짜 문자열을 돌려준다.

    Args:
        day: 'YYYY-MM-DD'.
        days: 더할 일수(음수 가능).

    Returns:
        'YYYY-MM-DD' 형식 문자열.
    """
    return (parse_date(day) + timedelta(days=days)).isoformat()


def to_model(cls: Type[T], row: Optional[sqlite3.Row]) -> Optional[T]:
    """sqlite3.Row 를 dataclass 인스턴스로 바꾼다.

    Args:
        cls: 대상 dataclass(필드명이 컬럼명과 같아야 함).
        row: 조회된 행. None 이면 None 을 돌려준다.

    Returns:
        cls 인스턴스 또는 None.
    """
    if row is None:
        return None
    return cls(**dict(row))
