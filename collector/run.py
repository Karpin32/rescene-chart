"""명령줄 실행: 한 구간 실행 / 연속 루프 / 오프라인 확인."""
import argparse
import os
import sys
import time
from datetime import datetime, timedelta

from .alerts import Alerts
from .collect import run_slot
from .http import Client
from .songs import load_songs
from .status import Status
from .store import Store
from .timeutil import KST, floor_slot, fmt, now_kst

LOCK_NAME = ".lock"
LOCK_MAX_AGE = timedelta(hours=2)
LOOP_DELAY = timedelta(seconds=12)
SLOT = timedelta(minutes=5)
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


def execute_slot(slot, data, offline, clock) -> dict:
    client, store, status, alerts = build(data, slot, offline, clock)
    return run_slot(slot, client, store, status, alerts, load_songs())


def summary(slot: datetime, res: dict) -> str:
    parts = [f"{k}={len(res[k])}[{', '.join(res[k])}]" for k in ("done", "skipped", "failed")]
    return f"[{fmt(slot)}] " + " ".join(parts)


def loop(minutes, data, offline, clock, sleep) -> None:
    end = clock() + timedelta(minutes=minutes)
    while True:
        now = clock()
        slot = floor_slot(now) + SLOT
        target = slot + LOOP_DELAY
        if now >= end or target > end:
            break
        sleep(max(0.0, (target - now).total_seconds()))
        try:
            print(summary(slot, execute_slot(slot, data, offline, clock)), flush=True)
        except Exception as e:  # 한 구간 오류가 루프를 멈추지 않게
            print(f"[{fmt(slot)}] 오류: {type(e).__name__}: {e}", flush=True)


def main(argv=None, clock=now_kst, sleep=time.sleep) -> int:
    ap = argparse.ArgumentParser(prog="collector.run", description="리센느 차트 수집기")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--slot", help="now 또는 YYYY-MM-DDTHH:MM (KST)")
    mode.add_argument("--loop", action="store_true", help="5분 구간마다 반복 실행")
    ap.add_argument("--minutes", type=int, default=0, help="--loop 실행 시간(분)")
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--offline", action="store_true", help="실제 접속 없이 tests/fixtures 사용")
    args = ap.parse_args(argv)
    if args.loop and args.minutes <= 0:
        ap.error("--loop에는 --minutes N(1 이상)이 필요합니다")

    lock = acquire_lock(args.data, clock)
    if lock is None:
        print(f"다른 실행이 진행 중입니다(잠금: {os.path.join(args.data, LOCK_NAME)}). 종료합니다.")
        return 2
    try:
        if args.loop:
            loop(args.minutes, args.data, args.offline, clock, sleep)
        else:
            slot = parse_slot(args.slot)
            print(summary(slot, execute_slot(slot, args.data, args.offline, clock)))
    finally:
        release_lock(lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
