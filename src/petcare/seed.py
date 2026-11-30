"""샘플 데이터 시드.

목적: data/sample_data.json 의 예시 데이터를 DB 에 넣어 바로 기능을 체험하게 한다.
역할: JSON 의 'N일 전' 상대 값을 기준일로부터 실제 날짜로 바꿔 서비스 함수로 저장한다.
      (고정 날짜를 쓰면 시간이 지나 접종 알림이 의미 없어지므로 상대 날짜를 쓴다.)
사용처: petcare.cli 의 `seed` 명령, tests.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Optional

from petcare.service import expenses, feeding, medications, pets, vaccines, visits, weights
from petcare.util import PetcareError

# 프로젝트 루트/data/sample_data.json (src/petcare/seed.py 기준으로 두 단계 위가 루트)
SAMPLE_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_data.json"


def _days_ago(today: date, n: int) -> str:
    """기준일에서 n 일 전 날짜를 'YYYY-MM-DD' 로 돌려준다.

    Args:
        today: 기준일.
        n: 며칠 전인지.

    Returns:
        날짜 문자열.
    """
    return (today - timedelta(days=n)).isoformat()


def seed(conn: sqlite3.Connection, today: Optional[date] = None, path: Path = SAMPLE_PATH) -> Dict[str, int]:
    """샘플 데이터를 입력한다.

    Args:
        conn: DB 연결.
        today: 기준일(기본 오늘).
        path: 샘플 JSON 경로.

    Returns:
        입력한 건수 요약 {'pets': n, 'weights': n, ...}.

    Raises:
        PetcareError: 이미 펫이 등록되어 있을 때(중복 입력 방지), 또는 샘플 파일이 없을 때.
    """
    today = today or date.today()
    if pets.list_pets(conn):
        raise PetcareError("이미 데이터가 있어 시드를 건너뜁니다(빈 DB 에서만 실행).")
    if not Path(path).exists():
        raise PetcareError(f"샘플 데이터 파일이 없습니다: {path}")
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    counts = {"pets": 0, "weights": 0, "vaccinations": 0, "visits": 0, "medications": 0, "expenses": 0, "foods": 0}
    # 백신 이름 -> id 매핑(schema.sql 이 기본 백신을 이미 넣어 두었다)
    vaccine_ids = {vt.name: vt.id for vt in vaccines.list_vaccine_types(conn)}

    for p in data["pets"]:
        pet_id = pets.add_pet(
            conn, p["name"], p["species"], p["birth_date"], p.get("breed"), p.get("sex"),
            p.get("neutered", False), today,
        )
        counts["pets"] += 1
        for days, kg in p.get("weights", []):
            weights.add_weight(conn, pet_id, kg, _days_ago(today, days), today=today)
            counts["weights"] += 1
        for v in p.get("vaccinations", []):
            vaccines.record_vaccination(
                conn, pet_id, vaccine_ids[v["vaccine"]], _days_ago(today, v["days_ago"]),
                v.get("clinic"), cost=v.get("cost", 0), today=today,
            )
            counts["vaccinations"] += 1
        visit_ids = []
        for v in p.get("visits", []):
            visit_ids.append(
                visits.add_visit(
                    conn, pet_id, _days_ago(today, v["days_ago"]), v["reason"], v.get("clinic"),
                    v.get("diagnosis"), v.get("cost", 0), today=today,
                )
            )
            counts["visits"] += 1
        for m in p.get("medications", []):
            idx = m.get("visit_index")
            end = m.get("end_days_ago")
            medications.add_medication(
                conn, pet_id, m["name"], _days_ago(today, m["start_days_ago"]),
                _days_ago(today, end) if end is not None else None,
                m.get("dosage"), m.get("frequency"), visit_ids[idx] if idx is not None else None,
            )
            counts["medications"] += 1
        for e in p.get("expenses", []):
            expenses.add_expense(
                conn, pet_id, _days_ago(today, e["days_ago"]), e["category"], e["amount"], e.get("description")
            )
            counts["expenses"] += 1

    for f in data.get("foods", []):
        feeding.add_food(conn, f["name"], f["species"], f["kcal_per_100g"], f.get("note"))
        counts["foods"] += 1
    return counts
