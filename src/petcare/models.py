"""데이터 모델(dataclass) 정의.

목적: DB 행(row)과 계산 결과를 타입이 있는 파이썬 객체로 다룬다.
역할: 테이블 1개 = 클래스 1개(필드명은 컬럼명과 동일), 그리고 서비스 계산 결과용 클래스.
사용처: petcare.service.* 가 반환하고 petcare.cli 가 출력에 사용한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Pet:
    """반려동물 프로필 (pets 테이블)."""

    id: int
    name: str
    species: str  # 'dog' | 'cat'
    breed: Optional[str]
    sex: Optional[str]  # 'M' | 'F' | None
    birth_date: str  # 'YYYY-MM-DD'
    neutered: int  # 0 | 1
    created_at: str


@dataclass
class WeightLog:
    """체중 기록 (weight_logs 테이블)."""

    id: int
    pet_id: int
    measured_date: str
    weight_kg: float
    note: Optional[str]


@dataclass
class VaccineType:
    """백신 종류 마스터 (vaccine_types 테이블)."""

    id: int
    name: str
    species: str  # 'dog' | 'cat' | 'all'
    interval_days: int
    description: Optional[str]


@dataclass
class Vaccination:
    """접종 기록 (vaccinations 테이블)."""

    id: int
    pet_id: int
    vaccine_type_id: int
    given_date: str
    next_due_date: str
    clinic: Optional[str]
    note: Optional[str]


@dataclass
class VetVisit:
    """병원 진료 기록 (vet_visits 테이블)."""

    id: int
    pet_id: int
    visit_date: str
    clinic: Optional[str]
    reason: str
    diagnosis: Optional[str]
    cost: int
    note: Optional[str]


@dataclass
class Medication:
    """투약 기록 (medications 테이블)."""

    id: int
    pet_id: int
    visit_id: Optional[int]
    name: str
    dosage: Optional[str]
    frequency: Optional[str]
    start_date: str
    end_date: Optional[str]
    note: Optional[str]


@dataclass
class Food:
    """사료 제품 (foods 테이블)."""

    id: int
    name: str
    species: str  # 'dog' | 'cat' | 'all'
    kcal_per_100g: float
    note: Optional[str]


@dataclass
class Expense:
    """비용 기록 (expenses 테이블)."""

    id: int
    pet_id: int
    expense_date: str
    category: str
    amount: int
    description: Optional[str]
    visit_id: Optional[int]
    vaccination_id: Optional[int]


# ---------------------------------------------------------------------------
# 아래는 DB 테이블이 아니라 "계산 결과"를 담는 클래스들이다.
# ---------------------------------------------------------------------------


@dataclass
class WeightTrend:
    """체중 추세 분석 결과.

    Attributes:
        count: 기록 개수.
        first_weight / latest_weight: 최초/최근 체중(kg). 기록이 없으면 None.
        change_kg / change_pct: 최초 대비 최근 변화량(kg, %).
        weekly_slope_kg: 최소제곱 직선의 주당 변화량(kg/주).
        status: '증가' | '감소' | '유지' | '데이터 부족'.
        rapid_change: 직전 측정 대비 10% 이상 변했으면 True(경고 대상).
    """

    count: int
    first_weight: Optional[float] = None
    latest_weight: Optional[float] = None
    change_kg: Optional[float] = None
    change_pct: Optional[float] = None
    weekly_slope_kg: Optional[float] = None
    status: str = "데이터 부족"
    rapid_change: bool = False


@dataclass
class VaccineStatus:
    """접종 스케줄 한 줄(펫 + 백신 종류 1쌍의 현재 상태).

    Attributes:
        status: 'overdue'(지연) | 'soon'(임박) | 'ok'(여유) | 'never'(미접종).
        days_left: 다음 접종일까지 남은 일수(지연이면 음수). 미접종이면 None.
    """

    pet_id: int
    pet_name: str
    vaccine_name: str
    last_given_date: Optional[str]
    next_due_date: Optional[str]
    days_left: Optional[int]
    status: str


@dataclass
class FeedingResult:
    """사료 급여량 계산 결과.

    Attributes:
        rer_kcal: 안정시 에너지 요구량(70 x 체중^0.75).
        factor: 생애단계/중성화/목표에 따른 계수.
        mer_kcal: 하루 필요 열량(RER x factor).
        grams_per_day / grams_per_meal: 하루/1회 급여량(g).
    """

    pet_name: str
    weight_kg: float
    food_name: str
    stage: str
    rer_kcal: float
    factor: float
    mer_kcal: float
    grams_per_day: float
    meals_per_day: int
    grams_per_meal: float


@dataclass
class MonthlyStat:
    """월별 비용 통계 1개월분.

    Attributes:
        month: 'YYYY-MM'.
        total: 그 달 합계(원).
        by_category: 카테고리별 합계.
    """

    month: str
    total: int = 0
    by_category: dict = field(default_factory=dict)
