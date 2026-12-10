import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta

from collector import run
from collector.store import Store
from collector.timeutil import KST


def kst(h, m, s=0, day=10):
    return datetime(2026, 12, day, h, m, s, tzinfo=KST)


class FakeTime:
    def __init__(self, t):
        self.t, self.sleeps = t, []

    def clock(self):
        return self.t

    def sleep(self, sec):
        self.sleeps.append(sec)
        self.t += timedelta(seconds=sec)


class RunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def main(self, argv, **kw):
        out = io.StringIO()
        with redirect_stdout(out):
            code = run.main(argv, **kw)
        return code, out.getvalue()

    def test_offline_slot_creates_latest(self):
        code, out = self.main(["--slot", "2026-12-10T22:00", "--offline", "--data", self.root])
        self.assertEqual(code, 0, out)
        latest = Store(self.root).read_json("latest.json", None)
        self.assertEqual(latest["updated_at"], "2026-12-10T22:00+09:00")
        self.assertIn("done=", out)
        self.assertIn("melon_top100", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".lock")))

    def test_lock_prevents_second_run(self):
        lock = os.path.join(self.root, ".lock")
        with open(lock, "w") as f:
            f.write(f"123\n{run.fmt(run.now_kst())}\n")
        code, out = self.main(["--slot", "2026-12-10T22:00", "--offline", "--data", self.root])
        self.assertEqual(code, 2)
        self.assertIn("잠금", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "latest.json")))
        self.assertTrue(os.path.exists(lock))  # 남의 잠금은 지우지 않는다

    def test_stale_lock_ignored(self):
        lock = os.path.join(self.root, ".lock")
        with open(lock, "w") as f:
            f.write(f"123\n{run.fmt(run.now_kst() - timedelta(hours=3))}\n")
        code, out = self.main(["--slot", "2026-12-10T22:00", "--offline", "--data", self.root])
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.root, "latest.json")))
        self.assertFalse(os.path.exists(lock))

    def test_lock_removed_even_when_run_fails(self):
        def boom(*a, **k):
            raise RuntimeError("boom")
        orig, run.run_slot = run.run_slot, boom
        self.addCleanup(setattr, run, "run_slot", orig)
        with self.assertRaises(RuntimeError):
            self.main(["--slot", "2026-12-10T22:00", "--offline", "--data", self.root])
        self.assertFalse(os.path.exists(os.path.join(self.root, ".lock")))

    def test_loop_sleeps_until_next_slot_plus_12s(self):
        ft = FakeTime(kst(22, 3))
        slots = []
        orig, run.run_slot = run.run_slot, lambda slot, *a: (slots.append(slot), {"done": [], "skipped": [], "failed": []})[1]
        self.addCleanup(setattr, run, "run_slot", orig)
        code, out = self.main(["--loop", "--minutes", "4", "--offline", "--data", self.root],
                              clock=ft.clock, sleep=ft.sleep)
        self.assertEqual(code, 0)
        self.assertEqual(ft.sleeps[0], 132)
        self.assertEqual(slots, [kst(22, 5)])  # 다음 구간 22:10:12는 종료 시각(22:07) 뒤라 실행하지 않는다

    def test_loop_continues_after_slot_error(self):
        ft = FakeTime(kst(22, 3))
        calls = []

        def flaky(slot, *a):
            calls.append(slot)
            if len(calls) == 1:
                raise RuntimeError("일시 오류")
            return {"done": ["five"], "skipped": [], "failed": []}
        orig, run.run_slot = run.run_slot, flaky
        self.addCleanup(setattr, run, "run_slot", orig)
        code, out = self.main(["--loop", "--minutes", "10", "--offline", "--data", self.root],
                              clock=ft.clock, sleep=ft.sleep)
        self.assertEqual(code, 0)
        self.assertEqual(calls, [kst(22, 5), kst(22, 10)])
        self.assertIn("RuntimeError", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".lock")))


if __name__ == "__main__":
    unittest.main()
