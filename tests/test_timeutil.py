import unittest
from datetime import datetime

from collector.timeutil import (
    KST,
    due_jobs,
    floor_slot,
    fmt,
    now_kst,
    parse_melon_time,
)


def dt(h, m, s=0):
    return datetime(2026, 12, 10, h, m, s, tzinfo=KST)


class TimeUtilTest(unittest.TestCase):
    def test_floor_slot(self):
        self.assertEqual(floor_slot(dt(22, 7, 41)), dt(22, 5, 0))

    def test_due_jobs_on_hour(self):
        self.assertEqual(due_jobs(dt(22, 0)), {"five", "reports", "hourly"})

    def test_due_jobs_at_35(self):
        self.assertEqual(due_jobs(dt(22, 35)), {"five"})

    def test_due_jobs_at_15(self):
        self.assertEqual(due_jobs(dt(22, 15)), {"five", "hourly"})

    def test_due_jobs_at_20(self):
        self.assertEqual(due_jobs(dt(22, 20)), {"five", "reports", "overseas"})

    def test_parse_melon_time(self):
        self.assertEqual(fmt(parse_melon_time("2026.12.10", "22:05")), "2026-12-10T22:05+09:00")

    def test_kst_is_utc_plus_9(self):
        self.assertEqual(KST.utcoffset(None).total_seconds(), 9 * 3600)

    def test_now_kst_is_aware_kst(self):
        now = now_kst()
        self.assertIsNotNone(now.tzinfo)
        self.assertEqual(now.utcoffset().total_seconds(), 9 * 3600)


if __name__ == "__main__":
    unittest.main()
