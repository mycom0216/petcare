"""예방접종 서비스 테스트.

목적: 다음 접종일 계산, 종 불일치 검증, 임박/지연 판정, 알림 수집을 검증한다.
역할: FR-009~FR-013 에 대응하는 단위 테스트.
사용처: `python -m unittest discover -s tests`.
"""

import unittest
from datetime import date

import _setup
from petcare.service import expenses, pets, vaccines
from petcare.util import PetcareError

TODAY = date(2026, 6, 1)


class VaccineTests(unittest.TestCase):
    """접종 기록/스케줄 테스트."""

    def setUp(self):
        self.conn = _setup.new_conn()
        self.dog = pets.add_pet(self.conn, "콩이", "dog", "2022-03-15", today=TODAY)
        self.cat = pets.add_pet(self.conn, "나비", "cat", "2023-07-01", today=TODAY)
        self.types = {v.name: v for v in vaccines.list_vaccine_types(self.conn)}

    def test_default_types_seeded(self):
        """스키마가 기본 백신 종류를 넣어 둔다."""
        self.assertIn("광견병", self.types)

    def test_calc_next_due(self):
        """다음 접종일 = 접종일 + 주기(윤년 경계 포함)."""
        self.assertEqual(vaccines.calc_next_due("2026-01-01", 365), "2027-01-01")
        self.assertEqual(vaccines.calc_next_due("2023-12-31", 365), "2024-12-30")

    def test_record_sets_next_due_and_cost(self):
        """접종 기록 시 next_due_date 가 저장되고 비용이 있으면 '접종' 비용이 생긴다."""
        vt = self.types["광견병"]
        vid = vaccines.record_vaccination(self.conn, self.dog, vt.id, "2026-05-20", cost=15000, today=TODAY)
        row = self.conn.execute("SELECT next_due_date FROM vaccinations WHERE id=?", (vid,)).fetchone()
        self.assertEqual(row[0], "2027-05-20")
        exps = expenses.list_expenses(self.conn, self.dog)
        self.assertEqual((exps[0].category, exps[0].amount, exps[0].vaccination_id), ("접종", 15000, vid))

    def test_species_mismatch_rejected(self):
        """고양이에게 강아지 전용 백신은 기록할 수 없다."""
        with self.assertRaises(PetcareError):
            vaccines.record_vaccination(self.conn, self.cat, self.types["켄넬코프"].id, "2026-05-01", today=TODAY)

    def test_classify(self):
        """지남=overdue, 0~14일=soon, 그 이후=ok."""
        self.assertEqual(vaccines.classify(-1), "overdue")
        self.assertEqual(vaccines.classify(0), "soon")
        self.assertEqual(vaccines.classify(14), "soon")
        self.assertEqual(vaccines.classify(15), "ok")

    def test_schedule_uses_latest_and_sorts(self):
        """같은 백신을 두 번 맞으면 최근 접종 기준, 정렬은 지연이 먼저."""
        rab = self.types["광견병"].id
        vaccines.record_vaccination(self.conn, self.dog, rab, "2024-01-01", today=TODAY)  # 오래된 것
        vaccines.record_vaccination(self.conn, self.dog, rab, "2026-05-25", today=TODAY)  # 최근 것
        old = self.types["종합백신(DHPPL)"].id
        vaccines.record_vaccination(self.conn, self.dog, old, "2025-05-01", today=TODAY)  # 이미 지남
        sched = vaccines.get_schedule(self.conn, self.dog, TODAY)
        self.assertEqual(sched[0].vaccine_name, "종합백신(DHPPL)")
        self.assertEqual(sched[0].status, "overdue")
        rab_row = [s for s in sched if s.vaccine_name == "광견병"][0]
        self.assertEqual(rab_row.last_given_date, "2026-05-25")
        self.assertEqual(rab_row.status, "ok")
        # 고양이 전용 백신은 강아지 스케줄에 나오지 않는다.
        self.assertNotIn("종합백신(FVRCP)", [s.vaccine_name for s in sched])

    def test_alerts_exclude_never_and_ok(self):
        """알림에는 임박/지연만 들어가고 미접종·여유는 빠진다."""
        rab = self.types["광견병"].id
        vaccines.record_vaccination(self.conn, self.cat, rab, "2025-06-10", today=TODAY)  # 다음 2026-06-10 -> 9일 남음
        alerts = vaccines.get_alerts(self.conn, TODAY)
        self.assertEqual(len(alerts), 1)
        self.assertEqual((alerts[0].pet_name, alerts[0].status, alerts[0].days_left), ("나비", "soon", 9))


if __name__ == "__main__":
    unittest.main()
