import os
import tempfile
import unittest
from datetime import datetime

from collector.store import Store
from collector.timeutil import KST
from collector.timing import Timing


def at(h, m, s):
    return datetime(2026, 12, 11, h, m, s, tzinfo=KST)


class TimingTest(unittest.TestCase):
    """항목별 갱신 시점(초) 기록: 갱신 전 마지막 확인 ~ 새 값 첫 확인."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)
        self.t = Timing(self.store)
        self.hour = at(18, 0, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def records(self):
        return self.store.read_json("timing/2026-12.json", [])

    def test_stale_then_fresh_records_window(self):
        self.t.observe("melon_realtime", self.hour, False, at(18, 0, 3))
        self.t.observe("melon_realtime", self.hour, False, at(18, 0, 14))
        self.t.observe("melon_realtime", self.hour, True, at(18, 0, 19))
        self.assertEqual(self.records(), [{
            "item": "melon_realtime", "target": "2026-12-11T18:00+09:00",
            "last_stale": "2026-12-11T18:00:14+09:00", "first_fresh": "2026-12-11T18:00:19+09:00",
            "stale_checks": 2}])

    def test_fresh_recorded_once_per_target(self):
        self.t.observe("melon_realtime", self.hour, True, at(18, 0, 19))
        self.t.observe("melon_realtime", self.hour, True, at(18, 5, 3))
        recs = self.records()
        self.assertEqual(len(recs), 1)
        self.assertIsNone(recs[0]["last_stale"])  # 처음부터 새 값이면 갱신 시점의 아래쪽 경계는 모름
        self.assertEqual(recs[0]["stale_checks"], 0)

    def test_state_survives_new_instance_across_slots(self):
        # TOP100처럼 :00 구간엔 갱신 전, :05 구간에 새 값인 경우 (실행이 바뀌어도 이어짐)
        self.t.observe("melon_top100", self.hour, False, at(18, 0, 25))
        Timing(self.store).observe("melon_top100", self.hour, True, at(18, 5, 4))
        rec = self.records()[0]
        self.assertEqual((rec["last_stale"], rec["first_fresh"]),
                         ("2026-12-11T18:00:25+09:00", "2026-12-11T18:05:04+09:00"))

    def test_new_target_resets_stale(self):
        self.t.observe("report", self.hour, False, at(18, 0, 3))
        self.t.observe("report", self.hour, True, at(18, 0, 9))
        nxt = at(18, 10, 0)
        self.t.observe("report", nxt, True, at(18, 10, 4))
        recs = self.records()
        self.assertEqual([r["target"] for r in recs], ["2026-12-11T18:00+09:00", "2026-12-11T18:10+09:00"])
        self.assertIsNone(recs[1]["last_stale"])

    def test_broken_state_file_does_not_raise(self):
        self.store.write_json("timing_state.json", ["깨짐"])
        self.t.observe("melon_realtime", self.hour, True, at(18, 0, 19))
        self.assertEqual(len(self.records()), 1)


if __name__ == "__main__":
    unittest.main()
