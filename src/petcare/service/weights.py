"""체중 기록 및 추세 분석 서비스.

목적: 체중을 기록하고, 시간에 따른 증감 추세를 계산한다.
역할: weight_logs CRUD + 최소제곱 선형회귀로 주당 변화량 산출.
사용처: petcare.cli(weight-add/weight-list/weight-trend), service.feeding(최근 체중 조회).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List, Optional

from petcare.models import WeightLog, WeightTrend
from petcare.service.pets import get_pet
from petcare.util import PetcareError, parse_date, to_model

# 주당 변화율이 이 값(체중 대비 %) 이내면 '유지'로 본다.
STABLE_PCT_PER_WEEK = 0.5
# 직전 측정 대비 이 비율 이상 변하면 '급격한 변화'로 경고한다.
RAPID_CHANGE_RATIO = 0.10


def add_weight(
    conn: sqlite3.Connection,
    pet_id: int,
    weight_kg: float,
    measured_date: str,
    note: Optional[str] = None,
    today: Optional[date] = None,
) -> int:
    """체중을 기록한다.

    Args:
        conn: DB 연결.
        pet_id: 대상 반려동물 id.
        weight_kg: 체중(kg), 0 초과.
        measured_date: 측정일 'YYYY-MM-DD'(미래 불가).
        note: 메모(선택).
        today: 기준일(테스트용).

    Returns:
        weight_logs.id.

    Raises:
        PetcareError: 펫이 없거나, 체중이 0 이하이거나, 날짜가 잘못/미래이거나, 같은 날 기록이 이미 있을 때.
    """
    today = today or date.today()
    get_pet(conn, pet_id)
    if weight_kg is None or weight_kg <= 0:
        raise PetcareError("체중은 0보다 커야 합니다.")
    if parse_date(measured_date, "측정일") > today:
        raise PetcareError("측정일이 미래 날짜일 수 없습니다.")
    try:
        cur = conn.execute(
            "INSERT INTO weight_logs (pet_id, measured_date, weight_kg, note) VALUES (?, ?, ?, ?)",
            (pet_id, measured_date, weight_kg, note),
        )
    except sqlite3.IntegrityError:
        # UNIQUE(pet_id, measured_date) 위반: 같은 날 중복 기록
        raise PetcareError(f"{measured_date} 에는 이미 체중 기록이 있습니다.")
    conn.commit()
    return cur.lastrowid


def list_weights(conn: sqlite3.Connection, pet_id: int) -> List[WeightLog]:
    """체중 기록을 날짜 오름차순으로 돌려준다.

    Args:
        conn: DB 연결.
        pet_id: 반려동물 id.

    Returns:
        WeightLog 리스트(오래된 것부터).

    Raises:
        PetcareError: 펫이 없을 때.
    """
    get_pet(conn, pet_id)
    rows = conn.execute(
        "SELECT * FROM weight_logs WHERE pet_id = ? ORDER BY measured_date", (pet_id,)
    ).fetchall()
    return [to_model(WeightLog, r) for r in rows]


def latest_weight(conn: sqlite3.Connection, pet_id: int) -> Optional[WeightLog]:
    """가장 최근 체중 기록을 돌려준다.

    Args:
        conn: DB 연결.
        pet_id: 반려동물 id.

    Returns:
        WeightLog 또는 기록이 없으면 None.
    """
    row = conn.execute(
        "SELECT * FROM weight_logs WHERE pet_id = ? ORDER BY measured_date DESC LIMIT 1",
        (pet_id,),
    ).fetchone()
    return to_model(WeightLog, row)


def weekly_slope(points: List[tuple]) -> float:
    """(날짜, 체중) 점들의 최소제곱 직선 기울기를 주당 kg 으로 돌려준다.

    Args:
        points: [(date, kg), ...] 2개 이상이며 날짜가 서로 달라야 한다.

    Returns:
        주당 체중 변화량(kg/주). 날짜 분산이 0 이면 0.0.
    """
    base = points[0][0]
    # x = 첫 측정일로부터의 경과 일수, y = 체중
    xs = [(d - base).days for d, _ in points]
    ys = [w for _, w in points]
    n = len(points)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    # 측정 간격이 일정하다고 가정하지 않고 실제 경과 일수를 쓴다. 날짜가 모두 같아 분산이 0이면 기울기를 나눌 수 없으므로 0으로 처리한다.
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    slope_per_day = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    return slope_per_day * 7  # 일 단위 기울기를 주 단위로 환산


# 체중의 최근 측정값과 여러 날짜를 바탕으로 한 변화 추세는 서로 다른 정보입니다.
# 이에 따라 측정점이 적거나 간격이 불규칙한 경우도 포함해 결과를 읽고, 추세만으로 건강 상태를 단정하지 않습니다.
def analyze_trend(conn: sqlite3.Connection, pet_id: int) -> WeightTrend:
    """체중 추세(증가/감소/유지)와 급변 여부를 분석한다.

    Args:
        conn: DB 연결.
        pet_id: 반려동물 id.

    Returns:
        WeightTrend. 기록이 2개 미만이면 status='데이터 부족'.

    Raises:
        PetcareError: 펫이 없을 때.
    """
    logs = list_weights(conn, pet_id)
    if len(logs) < 2:
        # 추세는 점이 2개 이상이어야 의미가 있다. 1개면 값만 채워 돌려준다.
        trend = WeightTrend(count=len(logs))
        if logs:
            trend.first_weight = trend.latest_weight = logs[0].weight_kg
        return trend

    # 처음과 마지막의 변화량, 모든 점의 주간 추세, 마지막 두 점의 급변 여부는 서로 다른 지표다. 최근 한 번 튄 값과 장기 변화를 따로 볼 수 있다.
    first, last, prev = logs[0], logs[-1], logs[-2]
    change = last.weight_kg - first.weight_kg
    slope = weekly_slope([(parse_date(l.measured_date), l.weight_kg) for l in logs])
    # 주당 변화율(%) = 기울기 / 최근 체중 x 100. 몸집이 큰 동물과 작은 동물을 같은 기준으로 비교하려는 것.
    slope_pct = slope / last.weight_kg * 100
    if slope_pct > STABLE_PCT_PER_WEEK:
        status = "증가"
    elif slope_pct < -STABLE_PCT_PER_WEEK:
        status = "감소"
    else:
        status = "유지"

    return WeightTrend(
        count=len(logs),
        first_weight=first.weight_kg,
        latest_weight=last.weight_kg,
        change_kg=round(change, 2),
        change_pct=round(change / first.weight_kg * 100, 1),
        weekly_slope_kg=round(slope, 3),
        status=status,
        rapid_change=abs(last.weight_kg - prev.weight_kg) / prev.weight_kg >= RAPID_CHANGE_RATIO,
    )
