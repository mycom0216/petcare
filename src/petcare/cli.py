"""명령줄 인터페이스(CLI).

목적: 사용자가 터미널에서 petcare 기능을 호출하게 한다.
역할: argparse 로 하위 명령을 정의하고, 서비스 함수를 호출해 결과를 보기 좋게 출력한다.
      비즈니스 로직은 service 패키지에 두고 여기서는 입출력만 담당한다.
사용처: `python main.py <명령>` 또는 `python -m petcare <명령>`.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import Callable, Dict, List, Optional

from petcare import db, seed as seed_module
from petcare.service import expenses, feeding, medications, pets, vaccines, visits, weights
from petcare.util import PetcareError, parse_date

SPECIES_KO = {"dog": "강아지", "cat": "고양이", "all": "공통"}
STATUS_KO = {"overdue": "지연", "soon": "임박", "ok": "여유", "never": "미접종"}
GOAL_KO = {"maintain": "유지", "lose": "감량", "gain": "증량"}


def build_parser() -> argparse.ArgumentParser:
    """모든 하위 명령을 가진 argparse 파서를 만든다.

    Returns:
        설정이 끝난 ArgumentParser.
    """
    p = argparse.ArgumentParser(prog="petcare", description="반려동물 건강 관리 CLI")
    p.add_argument("--db", default=db.DEFAULT_DB_PATH, help="DB 파일 경로 (기본: data/petcare.db 또는 환경변수 PETCARE_DB)")
    p.add_argument("--today", help="기준 날짜 YYYY-MM-DD (테스트/재현용, 기본 오늘)")
    sub = p.add_subparsers(dest="command", required=True)

    def cmd(name: str, help_: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_)

    cmd("init", "DB 와 테이블을 생성한다")
    cmd("seed", "샘플 데이터를 입력한다(빈 DB 에서만)")

    c = cmd("pet-add", "반려동물 등록")
    c.add_argument("name")
    c.add_argument("--species", required=True, choices=["dog", "cat"])
    c.add_argument("--birth", required=True, help="생일 YYYY-MM-DD")
    c.add_argument("--breed")
    c.add_argument("--sex", choices=["M", "F"])
    c.add_argument("--neutered", action="store_true", help="중성화 여부")
    cmd("pet-list", "반려동물 목록")
    c = cmd("pet-show", "반려동물 상세(최근 체중, 임박 접종, 복용 중인 약)")
    c.add_argument("pet_id", type=int)
    c = cmd("pet-delete", "반려동물과 모든 기록 삭제")
    c.add_argument("pet_id", type=int)

    c = cmd("weight-add", "체중 기록")
    c.add_argument("pet_id", type=int)
    c.add_argument("weight", type=float, help="kg")
    c.add_argument("--date", help="측정일(기본 기준일)")
    c.add_argument("--note")
    c = cmd("weight-list", "체중 기록 목록")
    c.add_argument("pet_id", type=int)
    c = cmd("weight-trend", "체중 추세 분석")
    c.add_argument("pet_id", type=int)

    cmd("vaccine-types", "백신 종류 목록")
    c = cmd("vaccine-type-add", "백신 종류 등록")
    c.add_argument("name")
    c.add_argument("--species", required=True, choices=["dog", "cat", "all"])
    c.add_argument("--interval-days", required=True, type=int)
    c.add_argument("--description")
    c = cmd("vaccine-add", "접종 기록(다음 접종일 자동 계산)")
    c.add_argument("pet_id", type=int)
    c.add_argument("vaccine_type_id", type=int)
    c.add_argument("--date", help="접종일(기본 기준일)")
    c.add_argument("--clinic")
    c.add_argument("--cost", type=int, default=0)
    c.add_argument("--note")
    c = cmd("vaccine-schedule", "펫의 접종 스케줄")
    c.add_argument("pet_id", type=int)
    c.add_argument("--warn-days", type=int, default=vaccines.DEFAULT_WARN_DAYS)
    c = cmd("vaccine-alerts", "모든 펫의 임박/지연 접종 알림")
    c.add_argument("--warn-days", type=int, default=vaccines.DEFAULT_WARN_DAYS)

    c = cmd("visit-add", "진료 기록")
    c.add_argument("pet_id", type=int)
    c.add_argument("reason")
    c.add_argument("--date", help="진료일(기본 기준일)")
    c.add_argument("--clinic")
    c.add_argument("--diagnosis")
    c.add_argument("--cost", type=int, default=0)
    c.add_argument("--note")
    c = cmd("visit-list", "진료 기록 목록")
    c.add_argument("pet_id", type=int)

    c = cmd("med-add", "투약 기록")
    c.add_argument("pet_id", type=int)
    c.add_argument("name")
    c.add_argument("--start", help="시작일(기본 기준일)")
    c.add_argument("--end", help="종료일(없으면 복용 중)")
    c.add_argument("--dosage")
    c.add_argument("--frequency")
    c.add_argument("--visit-id", type=int)
    c.add_argument("--note")
    c = cmd("med-list", "투약 기록 목록")
    c.add_argument("pet_id", type=int)
    c.add_argument("--active", action="store_true", help="기준일에 복용 중인 약만")

    c = cmd("food-add", "사료 등록")
    c.add_argument("name")
    c.add_argument("--species", required=True, choices=["dog", "cat", "all"])
    c.add_argument("--kcal", required=True, type=float, help="100g 당 kcal")
    c.add_argument("--note")
    cmd("food-list", "사료 목록")
    c = cmd("feed-calc", "사료 급여량 계산(RER 기반)")
    c.add_argument("pet_id", type=int)
    c.add_argument("food_id", type=int)
    c.add_argument("--goal", default="maintain", choices=list(feeding.GOALS))
    c.add_argument("--meals", type=int, default=2)
    c.add_argument("--weight", type=float, help="체중 직접 지정(kg)")

    c = cmd("expense-add", "비용 기록")
    c.add_argument("pet_id", type=int)
    c.add_argument("category", choices=list(expenses.CATEGORIES))
    c.add_argument("amount", type=int)
    c.add_argument("--date", help="지출일(기본 기준일)")
    c.add_argument("--description")
    c = cmd("expense-list", "비용 목록")
    c.add_argument("--pet-id", type=int)
    c.add_argument("--month", help="YYYY-MM")
    c = cmd("expense-monthly", "월별 비용 통계")
    c.add_argument("--pet-id", type=int)
    c.add_argument("--year", type=int)
    return p


def _won(n: int) -> str:
    """정수를 '12,000원' 형태로 만든다.

    Args:
        n: 금액.

    Returns:
        천 단위 쉼표가 있는 문자열.
    """
    return f"{n:,}원"


# 날짜를 입력하지 않은 CLI 동작은 전달받은 기준일로 보완한다. 핵심 서비스와 화면이 다른 시각에 날짜를 독립적으로 계산하지 않게 한다.
def _day(args: argparse.Namespace, attr: str, today: date) -> str:
    """명령 옵션의 날짜 값을 가져오고 없으면 기준일을 쓴다.

    Args:
        args: 파싱 결과.
        attr: 속성 이름(예 'date').
        today: 기준일.

    Returns:
        'YYYY-MM-DD' 문자열.
    """
    value = getattr(args, attr, None)
    return value if value else today.isoformat()


# ---------------------------------------------------------------------------
# 명령 처리 함수들: (conn, args, today) -> None, 결과는 print 로 출력
# ---------------------------------------------------------------------------

def _pet_add(conn, a, today):
    pid = pets.add_pet(conn, a.name, a.species, a.birth, a.breed, a.sex, a.neutered, today)
    print(f"등록 완료: id={pid} {a.name}")


def _pet_list(conn, a, today):
    rows = pets.list_pets(conn)
    if not rows:
        print("등록된 반려동물이 없습니다. (pet-add 또는 seed 를 사용하세요)")
        return
    print("ID  이름    종       품종            성별  중성화  나이")
    for p in rows:
        age = pets.format_age(pets.age_in_months(p, today))
        print(f"{p.id:<3} {p.name:<6} {SPECIES_KO[p.species]:<6} {(p.breed or '-'):<14} "
              f"{(p.sex or '-'):<4} {'예' if p.neutered else '아니오':<5} {age}")


def _pet_show(conn, a, today):
    p = pets.get_pet(conn, a.pet_id)
    print(f"[{p.id}] {p.name} ({SPECIES_KO[p.species]}, {p.breed or '품종 미상'}) "
          f"{pets.format_age(pets.age_in_months(p, today))}, 중성화 {'O' if p.neutered else 'X'}")
    w = weights.latest_weight(conn, p.id)
    print(f"  최근 체중: {f'{w.weight_kg}kg ({w.measured_date})' if w else '기록 없음'}")
    alerts = [s for s in vaccines.get_schedule(conn, p.id, today) if s.status in ("overdue", "soon")]
    print("  접종 알림: " + (", ".join(f"{s.vaccine_name} {STATUS_KO[s.status]}({s.days_left}일)" for s in alerts) or "없음"))
    meds = medications.list_medications(conn, p.id, today)
    print("  복용 중인 약: " + (", ".join(m.name for m in meds) or "없음"))


def _pet_delete(conn, a, today):
    pets.delete_pet(conn, a.pet_id)
    print(f"삭제 완료: id={a.pet_id}")


def _weight_add(conn, a, today):
    wid = weights.add_weight(conn, a.pet_id, a.weight, _day(a, "date", today), a.note, today)
    print(f"체중 기록 완료: id={wid} {a.weight}kg")


def _weight_list(conn, a, today):
    rows = weights.list_weights(conn, a.pet_id)
    if not rows:
        print("체중 기록이 없습니다.")
    for w in rows:
        print(f"{w.measured_date}  {w.weight_kg:.2f}kg  {w.note or ''}")


def _weight_trend(conn, a, today):
    pet = pets.get_pet(conn, a.pet_id)
    t = weights.analyze_trend(conn, a.pet_id)
    print(f"[{pet.name}] 체중 추세")
    if t.status == "데이터 부족":
        print(f"  기록 {t.count}건 - 추세 분석에는 2건 이상 필요합니다.")
        return
    print(f"  기록 수: {t.count}건")
    print(f"  최초 {t.first_weight}kg -> 최근 {t.latest_weight}kg ({t.change_kg:+}kg, {t.change_pct:+}%)")
    print(f"  주당 변화: {t.weekly_slope_kg:+}kg/주")
    print(f"  판정: {t.status}")
    if t.rapid_change:
        print("  경고: 직전 측정 대비 10% 이상 변했습니다. 수의사 상담을 권장합니다.")


def _vaccine_types(conn, a, today):
    print("ID  이름                 대상    주기(일)  설명")
    for v in vaccines.list_vaccine_types(conn):
        print(f"{v.id:<3} {v.name:<18} {SPECIES_KO[v.species]:<6} {v.interval_days:<8} {v.description or ''}")


def _vaccine_type_add(conn, a, today):
    vid = vaccines.add_vaccine_type(conn, a.name, a.species, a.interval_days, a.description)
    print(f"백신 종류 등록 완료: id={vid}")


def _vaccine_add(conn, a, today):
    vid = vaccines.record_vaccination(
        conn, a.pet_id, a.vaccine_type_id, _day(a, "date", today), a.clinic, a.note, a.cost, today
    )
    row = conn.execute("SELECT next_due_date FROM vaccinations WHERE id = ?", (vid,)).fetchone()
    print(f"접종 기록 완료: id={vid}, 다음 접종일 {row['next_due_date']}")


def _print_status(s):
    if s.status == "never":
        print(f"  [{STATUS_KO[s.status]}] {s.vaccine_name}")
    else:
        # D-day 표기: 남았으면 D-5, 당일이면 D-day, 지났으면 D+3
        d = "D-day" if s.days_left == 0 else (f"D-{s.days_left}" if s.days_left > 0 else f"D+{-s.days_left}")
        print(f"  [{STATUS_KO[s.status]}] {s.vaccine_name}  마지막 {s.last_given_date}  "
              f"다음 {s.next_due_date} ({d})")


def _vaccine_schedule(conn, a, today):
    pet = pets.get_pet(conn, a.pet_id)
    print(f"[{pet.name}] 접종 스케줄 (기준일 {today})")
    for s in vaccines.get_schedule(conn, a.pet_id, today, a.warn_days):
        _print_status(s)


def _vaccine_alerts(conn, a, today):
    alerts = vaccines.get_alerts(conn, today, a.warn_days)
    if not alerts:
        print(f"{a.warn_days}일 이내 접종 예정/지연 항목이 없습니다.")
        return
    print(f"접종 알림 (기준일 {today}, 임박 기준 {a.warn_days}일)")
    for s in alerts:
        when = f"{-s.days_left}일 지연" if s.days_left < 0 else f"{s.days_left}일 남음"
        print(f"  [{STATUS_KO[s.status]}] {s.pet_name} - {s.vaccine_name}: {s.next_due_date} ({when})")


def _visit_add(conn, a, today):
    vid = visits.add_visit(conn, a.pet_id, _day(a, "date", today), a.reason, a.clinic, a.diagnosis, a.cost, a.note, today)
    print(f"진료 기록 완료: id={vid}")


def _visit_list(conn, a, today):
    rows = visits.list_visits(conn, a.pet_id)
    if not rows:
        print("진료 기록이 없습니다.")
    for v in rows:
        print(f"#{v.id} {v.visit_date} {v.clinic or '-'} | {v.reason} -> {v.diagnosis or '-'} | {_won(v.cost)}")


def _med_add(conn, a, today):
    mid = medications.add_medication(
        conn, a.pet_id, a.name, _day(a, "start", today), a.end, a.dosage, a.frequency, a.visit_id, a.note
    )
    print(f"투약 기록 완료: id={mid}")


def _med_list(conn, a, today):
    rows = medications.list_medications(conn, a.pet_id, today if a.active else None)
    if not rows:
        print("투약 기록이 없습니다.")
    for m in rows:
        print(f"#{m.id} {m.name} {m.dosage or ''} {m.frequency or ''} "
              f"({m.start_date} ~ {m.end_date or '복용 중'})")


def _food_add(conn, a, today):
    fid = feeding.add_food(conn, a.name, a.species, a.kcal, a.note)
    print(f"사료 등록 완료: id={fid}")


def _food_list(conn, a, today):
    for f in feeding.list_foods(conn):
        print(f"#{f.id} {f.name} ({SPECIES_KO[f.species]}) {f.kcal_per_100g}kcal/100g")


def _feed_calc(conn, a, today):
    r = feeding.calc_feeding(conn, a.pet_id, a.food_id, a.goal, a.meals, a.weight, today)
    print(f"[{r.pet_name}] 급여량 계산 - 목표: {GOAL_KO[a.goal]}")
    print(f"  체중 {r.weight_kg}kg / 단계: {r.stage}")
    print(f"  RER = 70 x {r.weight_kg}^0.75 = {r.rer_kcal} kcal")
    print(f"  MER = RER x {r.factor} = {r.mer_kcal} kcal/일")
    print(f"  사료: {r.food_name}")
    print(f"  하루 {r.grams_per_day}g (1회 {r.grams_per_meal}g x {r.meals_per_day}회)")


def _expense_add(conn, a, today):
    eid = expenses.add_expense(conn, a.pet_id, _day(a, "date", today), a.category, a.amount, a.description)
    print(f"비용 기록 완료: id={eid}")


def _expense_list(conn, a, today):
    rows = expenses.list_expenses(conn, a.pet_id, a.month)
    if not rows:
        print("비용 기록이 없습니다.")
    for e in rows:
        print(f"#{e.id} {e.expense_date} 펫{e.pet_id} [{e.category}] {_won(e.amount)} {e.description or ''}")


def _expense_monthly(conn, a, today):
    stats = expenses.monthly_stats(conn, a.pet_id, a.year)
    if not stats:
        print("집계할 비용이 없습니다.")
        return
    grand = 0
    for s in stats:
        detail = ", ".join(f"{k} {_won(v)}" for k, v in s.by_category.items())
        print(f"{s.month}  합계 {_won(s.total)}  ({detail})")
        grand += s.total
    print(f"총합 {_won(grand)} / 월평균 {_won(grand // len(stats))}")


def _init(conn, a, today):
    print(f"DB 준비 완료: {a.db}")


def _seed(conn, a, today):
    c = seed_module.seed(conn, today)
    print("샘플 데이터 입력 완료: " + ", ".join(f"{k} {v}" for k, v in c.items()))


HANDLERS: Dict[str, Callable] = {
    "init": _init, "seed": _seed,
    "pet-add": _pet_add, "pet-list": _pet_list, "pet-show": _pet_show, "pet-delete": _pet_delete,
    "weight-add": _weight_add, "weight-list": _weight_list, "weight-trend": _weight_trend,
    "vaccine-types": _vaccine_types, "vaccine-type-add": _vaccine_type_add, "vaccine-add": _vaccine_add,
    "vaccine-schedule": _vaccine_schedule, "vaccine-alerts": _vaccine_alerts,
    "visit-add": _visit_add, "visit-list": _visit_list,
    "med-add": _med_add, "med-list": _med_list,
    "food-add": _food_add, "food-list": _food_list, "feed-calc": _feed_calc,
    "expense-add": _expense_add, "expense-list": _expense_list, "expense-monthly": _expense_monthly,
}


def main(argv: Optional[List[str]] = None) -> int:
    """CLI 진입 함수.

    Args:
        argv: 명령줄 인자 리스트(None 이면 sys.argv 사용).

    Returns:
        종료 코드. 0=성공, 1=사용자 입력/업무 규칙 오류.
    """
    # 윈도우 콘솔 기본 인코딩(cp949)에서 한글/기호가 깨지거나 예외가 나는 것을 막는다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    args = build_parser().parse_args(argv)
    try:
        today = parse_date(args.today, "--today") if args.today else date.today()
        conn = db.connect(args.db)
        try:
            HANDLERS[args.command](conn, args, today)
        finally:
            conn.close()
        return 0
    except PetcareError as e:
        # 예상된 오류는 스택트레이스 없이 메시지만 보여 준다.
        print(f"오류: {e}", file=sys.stderr)
        return 1
