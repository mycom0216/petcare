"""반려동물/체중 서비스 테스트.

목적: 펫 등록 검증, 나이 계산, 체중 기록/추세 분석의 핵심 규칙을 검증한다.
역할: FR-001~FR-008 에 대응하는 단위 테스트.
사용처: `python -m unittest discover -s tests`.
"""

import unittest
from datetime import date

import _setup
from petcare.service import pets, weights
from petcare.util import PetcareError

TODAY = date(2026, 6, 1)


class PetTests(unittest.TestCase):
    """펫 등록/조회/삭제/나이 테스트."""

    def setUp(self):
        self.conn = _setup.new_conn()

    def test_add_and_get_pet(self):
        """등록한 펫을 id 로 다시 조회할 수 있다."""
        pid = pets.add_pet(self.conn, "콩이", "dog", "2022-03-15", "말티즈", "M", True, TODAY)
        pet = pets.get_pet(self.conn, pid)
        self.assertEqual(pet.name, "콩이")
        self.assertEqual(pet.neutered, 1)

    def test_invalid_species_rejected(self):
        """허용되지 않은 종은 거부한다."""
        with self.assertRaises(PetcareError):
            pets.add_pet(self.conn, "토토", "hamster", "2022-01-01", today=TODAY)

    def test_future_birth_rejected(self):
        """미래 생일은 거부한다."""
        with self.assertRaises(PetcareError):
            pets.add_pet(self.conn, "토토", "dog", "2026-12-01", today=TODAY)

    def test_age_in_months(self):
        """개월 수 계산: 일(day)이 덜 찼으면 한 달을 뺀다."""
        pid = pets.add_pet(self.conn, "A", "dog", "2025-03-15", today=TODAY)
        pet = pets.get_pet(self.conn, pid)
        self.assertEqual(pets.age_in_months(pet, date(2026, 6, 14)), 14)
        self.assertEqual(pets.age_in_months(pet, date(2026, 6, 15)), 15)
        self.assertEqual(pets.format_age(15), "1살 3개월")

    def test_delete_cascades(self):
        """펫을 지우면 체중 기록도 함께 지워진다(외래키 CASCADE)."""
        pid = pets.add_pet(self.conn, "A", "cat", "2024-01-01", today=TODAY)
        weights.add_weight(self.conn, pid, 4.0, "2026-05-01", today=TODAY)
        pets.delete_pet(self.conn, pid)
        n = self.conn.execute("SELECT COUNT(*) FROM weight_logs").fetchone()[0]
        self.assertEqual(n, 0)


class WeightTests(unittest.TestCase):
    """체중 기록/추세 테스트."""

    def setUp(self):
        self.conn = _setup.new_conn()
        self.pid = pets.add_pet(self.conn, "A", "dog", "2022-01-01", today=TODAY)

    def test_duplicate_date_rejected(self):
        """같은 날 두 번 기록하면 오류."""
        weights.add_weight(self.conn, self.pid, 5.0, "2026-05-01", today=TODAY)
        with self.assertRaises(PetcareError):
            weights.add_weight(self.conn, self.pid, 5.1, "2026-05-01", today=TODAY)

    def test_nonpositive_weight_rejected(self):
        """0 이하 체중은 거부한다."""
        with self.assertRaises(PetcareError):
            weights.add_weight(self.conn, self.pid, 0, "2026-05-01", today=TODAY)

    def test_trend_increase(self):
        """4주 동안 매주 0.1kg 증가 -> 기울기 0.1kg/주, 증가."""
        for i, kg in enumerate([5.0, 5.1, 5.2, 5.3]):
            weights.add_weight(self.conn, self.pid, kg, f"2026-05-{1 + i * 7:02d}", today=TODAY)
        t = weights.analyze_trend(self.conn, self.pid)
        self.assertEqual(t.status, "증가")
        self.assertAlmostEqual(t.weekly_slope_kg, 0.1, places=3)
        self.assertEqual(t.change_kg, 0.3)

    def test_trend_stable_and_decrease(self):
        """변화가 거의 없으면 유지, 꾸준히 줄면 감소."""
        weights.add_weight(self.conn, self.pid, 5.00, "2026-05-01", today=TODAY)
        weights.add_weight(self.conn, self.pid, 5.01, "2026-05-15", today=TODAY)
        self.assertEqual(weights.analyze_trend(self.conn, self.pid).status, "유지")
        pid2 = pets.add_pet(self.conn, "B", "dog", "2022-01-01", today=TODAY)
        weights.add_weight(self.conn, pid2, 6.0, "2026-05-01", today=TODAY)
        weights.add_weight(self.conn, pid2, 5.6, "2026-05-15", today=TODAY)
        self.assertEqual(weights.analyze_trend(self.conn, pid2).status, "감소")

    def test_trend_insufficient_and_rapid(self):
        """1건이면 데이터 부족, 직전 대비 10% 이상 변하면 rapid_change."""
        weights.add_weight(self.conn, self.pid, 5.0, "2026-05-01", today=TODAY)
        self.assertEqual(weights.analyze_trend(self.conn, self.pid).status, "데이터 부족")
        weights.add_weight(self.conn, self.pid, 5.6, "2026-05-08", today=TODAY)
        self.assertTrue(weights.analyze_trend(self.conn, self.pid).rapid_change)


if __name__ == "__main__":
    unittest.main()
