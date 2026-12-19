"""명령줄 실행: 한 구간 실행 / 연속 루프 / 오프라인 확인."""
import argparse
import json
import faulthandler
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta

from .alerts import Alerts
from .collect import run_slot
from .http import Client
from .songs import load_songs
from .status import Status
from .store import Store
from .timeutil import KST, floor_slot, fmt, in_noon_window, now_kst

LOCK_NAME = ".lock"
LOCK_MAX_AGE = timedelta(hours=2)
LOOP_DELAY = timedelta(seconds=3)
SLOT = timedelta(minutes=5)
SLOT_WATCHDOG_SECONDS = 330  # 정각 구간은 이용자수를 4분 50초까지 확인하므로 그보다 길게. 구간 하나가 이보다 오래 걸리면 모든 스레드의 위치를 로그에 남긴다(멈춘 곳 진단용)
AFTER_TIMEOUT_SECONDS = 180  # --after-slot 명령(커밋·푸시) 최대 실행 시간
# 멜론이 응답 없이 막히면(2026-12-12 02~07시: 실행 서버 주소가 막힌 것으로 보임) 실행을 일찍 끝내
# 다음 실행이 새 서버에서 시작되게 한다. 워크플로는 60분 넘게 돈 실행만 다음 실행을 부르므로 61분 뒤부터.
MELON_STUCK = timedelta(minutes=10)
QUICK_RESTART_WINDOW = timedelta(minutes=60)  # 이 시간 안에
QUICK_RESTART_MAX = 3  # 이만큼 새 서버로 다시 시작했으면 더 넘기지 않고 이 서버에서 계속 시도한다
RESTART_FLAG_ENV = "RESTART_FLAG"  # 워크플로가 주는 파일 경로. 새 서버로 넘길 때 만들어 다음 실행을 바로 부르게 한다
# main에 새 코드가 오면 330분을 기다리지 않고 다음 실행에 넘긴다(새 실행이 새 코드로 시작).
# 바로 다음 구간이 일반 확인인 :10·:15·:20 구간 뒤에만 넘기고(예측 :30~ 와 정각 :00 앞은 피함),
# 넘기기 전에 새 코드의 테스트를 이 서버에서 돌려 통과할 때만 넘긴다. 실패·확인 오류면 지금 코드로 계속 수집한다.
UPDATE_SLOT_MINUTES = (10, 15, 20)
UPDATE_MIN_LEFT = timedelta(minutes=30)  # 실행이 이보다 일찍 끝날 예정이면 넘기지 않는다(곧 원래대로 이어짐)
UPDATE_TEST_TIMEOUT = 200  # 새 코드 테스트 최대 시간(초). 다음 구간(5분 뒤) 전에 끝나도록
UPDATE_DIR = "next-code"
DEFAULT_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def parse_slot(text: str) -> datetime:
    if text == "now":
        return floor_slot(now_kst())
    return floor_slot(datetime.strptime(text, "%Y-%m-%dT%H:%M").replace(tzinfo=KST))


def _lock_started(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return datetime.fromisoformat(f.read().split("\n")[1].strip())
    except (OSError, IndexError, ValueError):
        try:
            return datetime.fromtimestamp(os.path.getmtime(path), KST)
        except OSError:
            return None


def acquire_lock(data: str, clock=now_kst):
    """잠금을 만든다. 이미 (2시간 안의) 잠금이 있으면 None."""
    os.makedirs(data, exist_ok=True)
    path = os.path.join(data, LOCK_NAME)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            started = _lock_started(path)
            if started is not None and clock() - started <= LOCK_MAX_AGE:
                return None
            try:
                os.remove(path)  # 오래된 잠금은 무시하고 새로 쓴다
            except FileNotFoundError:
                pass
            continue
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(f"{os.getpid()}\n{fmt(clock())}\n")
        return path
    return None


def refresh_lock(path: str, clock=now_kst) -> None:
    """잠금의 시각만 지금으로 다시 쓴다(PID는 그대로). 2시간 기준은 마지막 갱신 시각."""
    try:
        with open(path, encoding="utf-8") as f:
            pid = f.read().split("\n")[0].strip() or str(os.getpid())
    except OSError:
        pid = str(os.getpid())
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(f"{pid}\n{fmt(clock())}\n")
    except OSError:
        pass


def release_lock(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def build(data: str, slot: datetime, offline: bool, clock):
    store = Store(data)
    state = os.path.join(data, "http_state.json")
    if offline:
        from .offline import OfflineTransport
        at = lambda: slot  # noqa: E731  오프라인은 시각을 구간에 고정
        client = Client(state, transport=OfflineTransport(slot), sleep=lambda s: None, clock=at)
        status, alerts = Status(store, clock=at), Alerts(store, None, None, clock=at)
    else:
        client = Client(state, clock=clock)
        status = Status(store, clock=clock)
        alerts = Alerts(store, os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY"), clock=clock)
    return client, store, status, alerts


def execute_slot(slot, data, offline, clock, checkpoint=None) -> dict:
    client, store, status, alerts = build(data, slot, offline, clock)
    try:
        return run_slot(slot, client, store, status, alerts, load_songs(), checkpoint=checkpoint)
    finally:
        client.close()


def summary(slot: datetime, res: dict) -> str:
    parts = [f"{k}={len(res[k])}[{', '.join(res[k])}]" for k in ("done", "skipped", "failed")]
    return f"[{fmt(slot)}] " + " ".join(parts)


def run_after(cmd, runner) -> None:
    """구간 처리 뒤 셸 명령 실행. 실패해도 종료 코드만 알리고 계속한다."""
    if not cmd:
        return
    try:
        res = runner(cmd, shell=True, timeout=AFTER_TIMEOUT_SECONDS)
        if res.returncode != 0:
            print(f"--after-slot 명령 실패: 종료 코드 {res.returncode}", flush=True)
    except Exception as e:
        print(f"--after-slot 명령 오류: {type(e).__name__}: {e}", flush=True)


def melon_error(data) -> str:
    try:
        with open(os.path.join(data, "status.json"), encoding="utf-8") as f:
            rec = json.load(f).get("melon") or {}
        return f"{rec.get('last_error')} (연속 {rec.get('consecutive_failures')}회, {rec.get('failing_since')}부터)"
    except (OSError, ValueError, AttributeError):
        return "알 수 없음"


def melon_stuck(data, now, started=None) -> bool:
    """멜론이 MELON_STUCK 넘게 연결 오류(FetchError)로만 실패 중인지. 403·429 차단은 쉬는 시간 규칙이 따로 있어 제외.
    started를 주면 이 실행이 시작한 뒤부터만 센다(앞 실행의 실패 기록 때문에 새 서버가 바로 끝나지 않게)."""
    try:
        with open(os.path.join(data, "status.json"), encoding="utf-8") as f:
            rec = json.load(f).get("melon") or {}
    except (OSError, ValueError, AttributeError):
        return False
    if not str(rec.get("last_error") or "").startswith("FetchError") or rec.get("blocked_until"):
        return False
    try:
        since = datetime.fromisoformat(rec["failing_since"])
        last_ok = datetime.fromisoformat(rec["last_success"]) if rec.get("last_success") else None
    except (KeyError, TypeError, ValueError):
        return False
    if last_ok is not None and last_ok >= since:
        return False
    if started is not None and started > since:
        since = started
    return now - since >= MELON_STUCK


def recent_restarts(data, now) -> int:
    """QUICK_RESTART_WINDOW 안에 기록된 새 서버로 다시 시작 횟수."""
    try:
        items = Store(data).read_json(RUN_EVENTS, [])
    except Exception:
        return 0
    n = 0
    for e in items if isinstance(items, list) else []:
        try:
            at = datetime.fromisoformat(e["at"])
        except (KeyError, TypeError, ValueError):
            continue
        if e.get("event") == "restart" and now - at <= QUICK_RESTART_WINDOW:
            n += 1
    return n


def mark_restart(kind: str = "restart") -> None:
    """워크플로가 다음 실행을 바로 부르게 표시 파일을 만든다. kind: restart(멜론 막힘) / update(새 코드)."""
    path = os.environ.get(RESTART_FLAG_ENV)
    if not path:
        return
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(kind + "\n")
    except OSError as e:
        print(f"다시 시작 표시 실패: {type(e).__name__}", flush=True)


def code_update(slot, now, end, runner, rejected: set) -> "str | None":
    """다음 실행에 넘길 새 main 커밋(전체 SHA). 넘기지 않으면 None. 어떤 오류도 밖으로 내지 않는다.

    깃허브 실행(GITHUB_SHA)이고 main에서 돌 때, :10·:15·:20 구간 뒤(정오 일간 구간 제외), 실행이 30분 넘게 남았을 때만
    원격 main을 확인한다. 새 커밋이면 따로 받아 테스트를 돌려 통과할 때만 돌려준다. 실패한 커밋은 rejected에 넣어 다시 돌리지 않는다."""
    current = os.environ.get("GITHUB_SHA")
    if not current or os.environ.get("GITHUB_REF_NAME") != "main":
        return None
    if slot.minute not in UPDATE_SLOT_MINUTES or in_noon_window(slot) or end - now <= UPDATE_MIN_LEFT:
        return None
    try:
        res = runner(["git", "ls-remote", "origin", "refs/heads/main"], capture_output=True, encoding="utf-8", errors="replace", timeout=20)
        if res.returncode != 0 or not res.stdout.strip():
            return None
        sha = res.stdout.split()[0]
        if sha == current or sha in rejected:
            return None
        if new_code_ok(sha, runner):
            return sha
        rejected.add(sha)
        print(f"[{fmt(slot)}] 새 코드 {sha[:7]} 테스트 실패: 지금 코드로 계속 수집합니다.", flush=True)
    except Exception as e:
        print(f"[{fmt(slot)}] 새 코드 확인 오류: {type(e).__name__}: {e}", flush=True)
    return None


# 새 코드 테스트에는 깃허브 실행 표시(GITHUB_SHA 등)를 넘기지 않는다.
# 넘기면 테스트 안의 반복 실행이 또 새 코드를 받아 테스트를 돌리는 일이 끝없이 이어져 시간 제한에 걸린다(2026-12-18 발견).
def test_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_SHA", "GITHUB_REF_NAME")}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def new_code_ok(sha: str, runner) -> bool:
    """새 커밋을 임시 폴더에 받아 전체 테스트(오프라인)를 돌린다. 통과면 True. 임시 폴더는 지운다."""
    base = os.environ.get("RUNNER_TEMP") or os.path.join(os.path.dirname(DEFAULT_DATA), ".tmp")
    path = os.path.join(base, UPDATE_DIR)
    run_git = lambda *a: runner(["git", *a], capture_output=True, encoding="utf-8", errors="replace", timeout=60)  # noqa: E731
    run_git("worktree", "remove", "--force", path)
    try:
        if run_git("fetch", "-q", "--depth=1", "origin", sha).returncode != 0:
            return False
        if run_git("worktree", "add", "--detach", path, sha).returncode != 0:
            return False
        res = runner([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"], cwd=path,
                     capture_output=True, encoding="utf-8", errors="replace", timeout=UPDATE_TEST_TIMEOUT,
                     env=test_env())
        return res.returncode == 0
    finally:
        run_git("worktree", "remove", "--force", path)


RUN_EVENTS = "run_events.json"
RUN_EVENTS_KEEP = 300


def record_event(data, clock, event: str, detail: str = "") -> None:
    """수집기 실행 시작·끝·새 서버로 다시 시작을 data/run_events.json에 남긴다(사이트 수집 기록 메뉴용).
    실패해도 수집은 계속한다."""
    try:
        store = Store(data)
        items = store.read_json(RUN_EVENTS, [])
        items = items if isinstance(items, list) else []
        items.append({"at": clock().astimezone(KST).isoformat(timespec="seconds"), "event": event,
                      "run": os.environ.get("GITHUB_RUN_ID") or None, "detail": detail})
        store.write_json(RUN_EVENTS, items[-RUN_EVENTS_KEEP:])
    except Exception as e:  # 기록 실패가 수집을 막지 않게
        print(f"실행 기록 실패: {type(e).__name__}", flush=True)


class EarlyPush:
    """예측 배치 도중 먼저 올리기. 올리는(커밋·푸시) 동안에도 곡을 계속 받도록 별도 스레드에서 돌린다.
    git이 겹치지 않게 앞의 올리기가 끝난 뒤에만 다음 것을 시작하고, 구간 끝 올리기 전에도 기다린다."""

    def __init__(self, after, runner):
        self.after, self.runner, self.thread = after, runner, None

    def push(self) -> None:
        self.wait()
        self.thread = threading.Thread(target=run_after, args=(self.after, self.runner), daemon=True)
        self.thread.start()

    def wait(self) -> None:
        if self.thread is not None:
            self.thread.join(AFTER_TIMEOUT_SECONDS + 10)
            self.thread = None


def loop(minutes, data, offline, clock, sleep, lock=None, after=None, runner=subprocess.run) -> None:
    started = clock()
    end = started + timedelta(minutes=minutes)
    record_event(data, clock, "start", f"{minutes}분 실행 시작")
    reason = "end"
    rejected = set()  # 테스트에 실패한 새 코드(다시 돌리지 않음)
    held = False  # 다시 시작을 너무 자주 해서 이 서버에서 계속 시도 중인지(안내를 한 번만 찍는다)
    while True:
        now = clock()
        slot = floor_slot(now) + SLOT
        target = slot + LOOP_DELAY
        if now >= end or target > end:
            break
        sleep(max(0.0, (target - now).total_seconds()))
        if lock:
            refresh_lock(lock, clock)
        faulthandler.dump_traceback_later(SLOT_WATCHDOG_SECONDS, exit=False)
        try:
            early = EarlyPush(after, runner) if after else None  # 예측 앞쪽 곡을 먼저 올린다
            print(summary(slot, execute_slot(slot, data, offline, clock, early and early.push)), flush=True)
        except Exception as e:  # 한 구간 오류가 루프를 멈추지 않게
            print(f"[{fmt(slot)}] 오류: {type(e).__name__}: {e}", flush=True)
        finally:
            faulthandler.cancel_dump_traceback_later()
            if early:
                early.wait()
        run_after(after, runner)
        now = clock()
        if not offline and melon_stuck(data, now, started):
            if recent_restarts(data, now) >= QUICK_RESTART_MAX:
                if not held:
                    print(f"[{fmt(slot)}] 멜론이 응답하지 않지만 최근 {int(QUICK_RESTART_WINDOW.total_seconds() // 60)}분 안에 "
                          f"{QUICK_RESTART_MAX}번 새 서버로 넘겨서 이 서버에서 계속 시도합니다.", flush=True)
                    held = True
                continue
            print(f"[{fmt(slot)}] 멜론이 {int(MELON_STUCK.total_seconds() // 60)}분 넘게 응답하지 않아 실행을 끝냅니다 "
                  f"(다음 실행이 새 서버에서 시작). 마지막 오류: {melon_error(data)}", flush=True)
            reason = "restart"
            record_event(data, clock, "restart", f"멜론이 {int(MELON_STUCK.total_seconds() // 60)}분 넘게 응답 없음. "
                         f"마지막 오류: {melon_error(data)}")
            mark_restart()
            break
        sha = None if offline else code_update(slot, clock(), end, runner, rejected)
        if sha:
            print(f"[{fmt(slot)}] main에 새 코드({sha[:7]})가 있고 테스트를 통과해 실행을 끝냅니다 "
                  f"(다음 실행이 새 코드로 바로 시작).", flush=True)
            reason = "update"
            record_event(data, clock, "update", f"새 코드 {sha[:7]}로 바꾸려고 끝냄 (테스트 통과, 다음 실행이 바로 시작)")
            mark_restart("update")
            break
    if reason == "end":
        record_event(data, clock, "end", "정해진 실행 시간이 끝남 (다음 실행이 이어서 시작)")


def main(argv=None, clock=now_kst, sleep=time.sleep, runner=subprocess.run) -> int:
    ap = argparse.ArgumentParser(prog="collector.run", description="리센느 차트 수집기")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--slot", help="now 또는 YYYY-MM-DDTHH:MM (KST)")
    mode.add_argument("--loop", action="store_true", help="5분 구간마다 반복 실행")
    ap.add_argument("--minutes", type=int, default=0, help="--loop 실행 시간(분)")
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--offline", action="store_true", help="실제 접속 없이 tests/fixtures 사용")
    ap.add_argument("--after-slot", default=None, metavar="명령", help="구간 처리가 끝날 때마다 실행할 셸 명령")
    args = ap.parse_args(argv)
    if args.loop and args.minutes <= 0:
        ap.error("--loop에는 --minutes N(1 이상)이 필요합니다")

    lock = acquire_lock(args.data, clock)
    if lock is None:
        print(f"다른 실행이 진행 중입니다(잠금: {os.path.join(args.data, LOCK_NAME)}). 종료합니다.")
        return 2
    try:
        if args.loop:
            loop(args.minutes, args.data, args.offline, clock, sleep, lock, args.after_slot, runner)
        else:
            slot = parse_slot(args.slot)
            print(summary(slot, execute_slot(slot, args.data, args.offline, clock)))
            run_after(args.after_slot, runner)
    finally:
        release_lock(lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
