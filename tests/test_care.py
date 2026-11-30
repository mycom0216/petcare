"""진료/투약/급여량/비용/시드 테스트.

목적: 진료-비용 연동, 투약 기간 판정, RER 급여량 계산, 월별 통계, 샘플 시드를 검증한다.
역할: FR-014~FR-025 에 대응하는 단위 테스트.
사용처: `python -m unittest discover -s tests`.
"""

import unittest
from datetime import date

import _setup
from petcare import seed
from petcare.service import expenses, feeding, medications, pets, visits, weights
from petcare.util import PetcareError

TODAY = date(2026, 6, 1)


class CareTests(unittest.TestCase):
    """진료/투약/급여/비용 테스트."""

    def setUp(self):
        self.conn = _setup.new_conn()
        self.dog = pets.add_pet(self.conn, "콩이", "dog", "2022-03-15", neutered=True, today=TODAY)

    def test_visit_creates_expense(self):
        """비용이 있는 진료는 '진료' 비용 1건을 자동 생성한다."""
        vid = visits.add_visit(self.conn, self.dog, "2026-05-10", "정기 검진", cost=45000, today=TODAY)
        exps = expenses.list_expenses(self.conn, self.dog)
        self.assertEqual(len(exps), 1)
        self.assertEqual((exps[0].category, exps[0].visit_id), ("진료", vid))

    def test_visit_zero_cost_no_expense(self):
        """비용 0 이면 비용 기록을 만들지 않는다."""
        visits.add_visit(self.conn, self.dog, "2026-05-10", "상담", cost=0, today=TODAY)
        self.assertEqual(expenses.list_expenses(self.conn), [])

    def test_visit_requires_reason(self):
        """진료 사유가 비면 거부."""
        with self.assertRaises(PetcareError):
            visits.add_visit(self.conn, self.dog, "2026-05-10", "  ", today=TODAY)

    def test_medication_active_filter(self):
        """종료일이 지난 약은 제외, 종료일 없는 약은 계속 복용 중."""
        medications.add_medication(self.conn, self.dog, "항생제", "2026-05-01", "2026-05-10")
        medications.add_medication(self.conn, self.dog, "영양제", "2026-05-20")
        active = medications.list_medications(self.conn, self.dog, TODAY)
        self.assertEqual([m.name for m in active], ["영양제"])
        self.assertEqual(len(medications.list_medications(self.conn, self.dog)), 2)

    def test_medication_end_before_start_rejected(self):
        """종료일이 시작일보다 빠르면 거부."""
        with self.assertRaises(PetcareError):
            medications.add_medication(self.conn, self.dog, "X", "2026-05-10", "2026-05-01")

    def test_rer_formula(self):
        """RER = 70 x 10^0.75 = 393.65 (10kg)."""
        self.assertAlmostEqual(feeding.rer(10), 393.65, places=1)
        with self.assertRaises(PetcareError):
            feeding.rer(0)

    def test_feeding_calc_neutered_dog(self):
        """중성화 성견 5kg: RER=234.1, x1.6=374.6kcal, 390kcal/100g 사료 -> 약 96g."""
        weights.add_weight(self.conn, self.dog, 5.0, "2026-05-30", today=TODAY)
        food = feeding.add_food(self.conn, "테스트사료", "dog", 390)
        r = feeding.calc_feeding(self.conn, self.dog, food, "maintain", 2, today=TODAY)
        self.assertEqual(r.factor, 1.6)
        self.assertAlmostEqual(r.rer_kcal, 234.1, places=1)
        self.assertAlmostEqual(r.grams_per_day, 96.0, delta=0.2)
        self.assertAlmostEqual(r.grams_per_meal, r.grams_per_day / 2, delta=0.1)

    def test_feeding_factors(self):
        """감량 계수는 유지보다 작고, 강아지(3개월)는 성장기 계수 3.0."""
        pet = pets.get_pet(self.conn, self.dog)
        self.assertLess(feeding.choose_factor(pet, "lose", TODAY)[1], feeding.choose_factor(pet, "maintain", TODAY)[1])
        puppy = pets.get_pet(self.conn, pets.add_pet(self.conn, "P", "dog", "2026-03-10", today=TODAY))
        self.assertEqual(feeding.choose_factor(puppy, "lose", TODAY)[1], 3.0)

    def test_feeding_requires_weight_and_matching_species(self):
        """체중 기록이 없거나 다른 종 전용 사료면 오류."""
        food = feeding.add_food(self.conn, "고양이사료", "cat", 400)
        with self.assertRaises(PetcareError):
            feeding.calc_feeding(self.conn, self.dog, food, today=TODAY)
        weights.add_weight(self.conn, self.dog, 5.0, "2026-05-30", today=TODAY)
        with self.assertRaises(PetcareError):
            feeding.calc_feeding(self.conn, self.dog, food, today=TODAY)

    def test_monthly_stats(self):
        """월별/카테고리별 합계 집계."""
        expenses.add_expense(self.conn, self.dog, "2026-04-03", "사료", 30000)
        expenses.add_expense(self.conn, self.dog, "2026-04-20", "용품", 10000)
        expenses.add_expense(self.conn, self.dog, "2026-05-02", "사료", 20000)
        stats = expenses.monthly_stats(self.conn, self.dog)
        self.assertEqual([s.month for s in stats], ["2026-04", "2026-05"])
        self.assertEqual(stats[0].total, 40000)
        self.assertEqual(stats[0].by_category, {"사료": 30000, "용품": 10000})
        self.assertEqual(expenses.monthly_stats(self.conn, year=2025), [])

    def test_expense_validation(self):
        """금액 0, 잘못된 카테고리는 거부."""
        with self.assertRaises(PetcareError):
            expenses.add_expense(self.conn, self.dog, "2026-04-03", "사료", 0)
        with self.assertRaises(PetcareError):
            expenses.add_expense(self.conn, self.dog, "2026-04-03", "게임", 1000)

    def test_seed_runs_once(self):
        """시드는 빈 DB 에서만 동작하고 두 번째는 거부한다."""
        conn = _setup.new_conn()
        counts = seed.seed(conn, TODAY)
        self.assertEqual(counts["pets"], 2)
        self.assertGreater(counts["expenses"], 0)
        with self.assertRaises(PetcareError):
            seed.seed(conn, TODAY)


if __name__ == "__main__":
    unittest.main()
