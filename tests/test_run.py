import io
import json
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

    def test_offline_slot_20_collects_overseas(self):
        code, out = self.main(["--slot", "2026-12-10T22:20", "--offline", "--data", self.root])
        self.assertEqual(code, 0, out)
        summary = Store(self.root).read_json("overseas/summary.json", None)
        self.assertEqual(set(summary["sources"]), {"itunes", "apple"})
        self.assertEqual(len(summary["sources"]["itunes"]), 9)
        self.assertIn("overseas_itunes:9", out)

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

    def test_loop_sleeps_until_next_slot_plus_3s(self):
        ft = FakeTime(kst(22, 3))
        slots = []
        orig, run.run_slot = run.run_slot, lambda slot, *a, **k: (slots.append(slot), {"done": [], "skipped": [], "failed": []})[1]
        self.addCleanup(setattr, run, "run_slot", orig)
        code, out = self.main(["--loop", "--minutes", "4", "--offline", "--data", self.root],
                              clock=ft.clock, sleep=ft.sleep)
        self.assertEqual(code, 0)
        self.assertEqual(ft.sleeps[0], 123)
        self.assertEqual(slots, [kst(22, 5)])  # 다음 구간 22:10:03은 종료 시각(22:07) 뒤라 실행하지 않는다

    def _melon_status(self, **rec):
        base = {"last_success": None, "last_failure": None, "failing_since": None,
                "consecutive_failures": 5, "blocked_until": None, "last_error": "FetchError"}
        base.update(rec)
        with open(os.path.join(self.root, "status.json"), "w", encoding="utf-8") as f:
            json.dump({"melon": base}, f)

    def test_early_push_runs_in_background_and_slot_end_waits(self):
        import threading
        order, gate, started = [], threading.Event(), threading.Event()

        def runner(cmd, shell, timeout):
            order.append(("start", threading.current_thread() is threading.main_thread()))
            if len(order) == 1:
                started.set()
                gate.wait(5)  # 첫 먼저 올리기가 오래 걸리는 동안
            order.append(("end",))
            return type("R", (), {"returncode": 0})()
        e = run.EarlyPush("x", runner)
        e.push()
        started.wait(5)
        order.append(("batch continues",))  # 올리는 동안 수집은 계속된다
        gate.set()
        e.push()  # 앞 올리기가 끝난 뒤 시작
        e.wait()
        self.assertEqual(order, [("start", False), ("batch continues",), ("end",), ("start", False), ("end",)])

    def test_melon_stuck_rules(self):
        now = kst(23, 0)
        self._melon_status(failing_since=run.fmt(kst(22, 40)), last_success=run.fmt(kst(22, 30)))
        self.assertTrue(run.melon_stuck(self.root, now))
        self.assertFalse(run.melon_stuck(self.root, kst(22, 49)))  # 아직 9분
        self._melon_status(failing_since=run.fmt(kst(22, 40)), last_error="BlockedError: 403")
        self.assertFalse(run.melon_stuck(self.root, now))  # 차단은 따로 처리
        self._melon_status(failing_since=None, consecutive_failures=0, last_error=None)
        self.assertFalse(run.melon_stuck(self.root, now))
        os.remove(os.path.join(self.root, "status.json"))
        self.assertFalse(run.melon_stuck(self.root, now))

    def _stub_slots(self):
        slots = []
        orig, run.run_slot = run.run_slot, lambda slot, *a, **k: (slots.append(slot), {"done": [], "skipped": [], "failed": []})[1]
        self.addCleanup(setattr, run, "run_slot", orig)
        orig_build = run.build
        self.addCleanup(setattr, run, "build", orig_build)
        run.build = lambda *a, **k: (None, None, None, None)
        return slots

    def test_loop_ends_when_melon_stuck_10_minutes_into_run(self):
        ft = FakeTime(kst(22, 3))
        slots = self._stub_slots()
        flag = os.path.join(self.root, "restart-flag")
        os.environ[run.RESTART_FLAG_ENV] = flag
        self.addCleanup(os.environ.pop, run.RESTART_FLAG_ENV, None)
        # 앞 실행 때부터 실패 중이어도 이 실행 시작(22:03)부터 센다
        self._melon_status(failing_since=run.fmt(kst(21, 0)))
        code, out = self.main(["--loop", "--minutes", "300", "--data", self.root], clock=ft.clock, sleep=ft.sleep)
        self.assertEqual(code, 0)
        # 22:03 시작 → 10분이 지난 첫 구간(22:15) 뒤에 끝낸다
        self.assertEqual(slots[-1], kst(22, 15))
        self.assertIn("새 서버", out)
        self.assertTrue(os.path.exists(flag))  # 워크플로가 다음 실행을 바로 부르게
        events = Store(self.root).read_json("run_events.json", [])
        self.assertEqual([e["event"] for e in events], ["start", "restart"])
        self.assertIn("FetchError", events[-1]["detail"])
        self.assertEqual(events[-1]["at"], "2026-12-10T22:15:03+09:00")

    def test_loop_stays_after_3_quick_restarts(self):
        ft = FakeTime(kst(22, 3))
        slots = self._stub_slots()
        Store(self.root).write_json("run_events.json", [
            {"at": f"2026-12-10T21:{m}:00+09:00", "event": "restart"} for m in ("40", "45", "50")])
        self._melon_status(failing_since=run.fmt(kst(21, 0)))
        code, out = self.main(["--loop", "--minutes", "30", "--data", self.root], clock=ft.clock, sleep=ft.sleep)
        self.assertEqual(code, 0)
        self.assertEqual(slots[-1], kst(22, 30))  # 끝까지 이 서버에서 계속
        self.assertEqual(out.count("계속 시도"), 1)
        events = Store(self.root).read_json("run_events.json", [])
        self.assertEqual([e["event"] for e in events][-2:], ["start", "end"])

    def test_melon_stuck_counts_from_run_start(self):
        self._melon_status(failing_since=run.fmt(kst(21, 0)))
        self.assertFalse(run.melon_stuck(self.root, kst(22, 10), started=kst(22, 3)))
        self.assertTrue(run.melon_stuck(self.root, kst(22, 13), started=kst(22, 3)))

    def test_loop_records_start_and_end(self):
        ft = FakeTime(kst(22, 3))
        orig, run.run_slot = run.run_slot, lambda slot, *a, **k: {"done": [], "skipped": [], "failed": []}
        self.addCleanup(setattr, run, "run_slot", orig)
        self.main(["--loop", "--minutes", "4", "--offline", "--data", self.root], clock=ft.clock, sleep=ft.sleep)
        events = Store(self.root).read_json("run_events.json", [])
        self.assertEqual([e["event"] for e in events], ["start", "end"])
        self.assertEqual(events[0]["at"], "2026-12-10T22:03:00+09:00")

    def test_loop_continues_after_slot_error(self):
        ft = FakeTime(kst(22, 3))
        calls = []

        def flaky(slot, *a, **k):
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

    def test_lock_time_refreshed_each_slot(self):
        ft = FakeTime(kst(22, 3))
        seen = []
        lock = os.path.join(self.root, ".lock")

        def fake(slot, *a, **k):
            with open(lock, encoding="utf-8") as f:
                seen.append(f.read().split("\n"))
            return {"done": [], "skipped": [], "failed": []}
        orig, run.run_slot = run.run_slot, fake
        self.addCleanup(setattr, run, "run_slot", orig)
        code, out = self.main(["--loop", "--minutes", "10", "--offline", "--data", self.root],
                              clock=ft.clock, sleep=ft.sleep)
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0][1], run.fmt(kst(22, 5)))
        self.assertEqual(seen[1][1], run.fmt(kst(22, 10)))
        self.assertEqual(seen[0][0], seen[1][0])  # PID는 그대로
        self.assertEqual(seen[0][0], str(os.getpid()))

    def test_after_slot_command_runs_each_slot(self):
        ft = FakeTime(kst(22, 3))
        orig, run.run_slot = run.run_slot, lambda slot, *a, **k: {"done": [], "skipped": [], "failed": []}
        self.addCleanup(setattr, run, "run_slot", orig)
        cmds = []

        def runner(cmd, shell=False, **kw):
            cmds.append((cmd, shell))
            return type("R", (), {"returncode": 1 if len(cmds) == 1 else 0})()
        code, out = self.main(["--loop", "--minutes", "10", "--offline", "--data", self.root,
                               "--after-slot", "echo hi"],
                              clock=ft.clock, sleep=ft.sleep, runner=runner)
        self.assertEqual(code, 0)
        self.assertEqual(cmds, [("echo hi", True), ("echo hi", True)])  # 첫 실패에도 루프 계속
        self.assertIn("종료 코드 1", out)

    def test_after_slot_runs_once_for_single_slot(self):
        cmds = []
        runner = lambda cmd, shell=False, **kw: cmds.append(cmd) or type("R", (), {"returncode": 0})()  # noqa: E731
        code, out = self.main(["--slot", "2026-12-10T22:00", "--offline", "--data", self.root,
                               "--after-slot", "echo x"], runner=runner)
        self.assertEqual(code, 0, out)
        self.assertEqual(cmds, ["echo x"])


class HangGuardTest(unittest.TestCase):
    """실측(2026-12-11 깃허브): 구간이 끝나지 않고 멈춤 → 저장 명령 시간 상한과 구간 감시."""

    def test_after_slot_has_timeout_and_survives_expiry(self):
        import subprocess
        from collector.run import AFTER_TIMEOUT_SECONDS, run_after
        seen = {}

        def runner(cmd, shell=False, **kw):
            seen.update(kw)
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        run_after("bash x.sh", runner)  # 예외가 밖으로 나오지 않아야 한다
        self.assertEqual(seen["timeout"], AFTER_TIMEOUT_SECONDS)

    def test_loop_arms_and_cancels_watchdog_each_slot(self):
        from unittest import mock
        from collector import run as runmod
        t0 = datetime(2026, 12, 10, 22, 0, 30, tzinfo=KST)
        now = [t0]
        with mock.patch.object(runmod, "execute_slot", return_value={"done": [], "skipped": [], "failed": []}), \
                mock.patch.object(runmod.faulthandler, "dump_traceback_later") as arm, \
                mock.patch.object(runmod.faulthandler, "cancel_dump_traceback_later") as cancel:
            def sleep(s):
                now[0] = now[0] + timedelta(seconds=s)
            with tempfile.TemporaryDirectory() as tmp:  # 실행 기록 파일이 작업 폴더에 생기지 않게
                runmod.loop(11, tmp, True, lambda: now[0], sleep)
        self.assertEqual(arm.call_count, 2)
        self.assertEqual(cancel.call_count, 2)
        arm.assert_called_with(runmod.SLOT_WATCHDOG_SECONDS, exit=False)
        self.assertEqual(runmod.SLOT_WATCHDOG_SECONDS, 330)  # 정각 구간 이용자수 확인(4분 50초) + 여유


if __name__ == "__main__":
    unittest.main()
