"""일간 차트 확인 (매시 :10 구간의 daily_check). collect._Run을 받아 같은 오류 처리·기록 방식을 쓴다."""
import hashlib
import json
from collections import namedtuple
from datetime import datetime, timedelta

from collector.http import SITE_OF
from collector.sources import apple, bugs, genie, melon, spotify, vibe
from collector.timeutil import KST, fmt

SAME = "daily_same"  # 새 기준일(또는 내용)이 아니라 저장하지 않음
SPOTIFY_AUTH_KEY = "spotify-auth"
SPOTIFY_AUTH_TITLE = "[수집 문제] 스포티파이 다시 로그인 필요"
SPOTIFY_AUTH_BODY = ("스포티파이 로그인(refresh token)이 거부되어 일간 차트를 받지 못합니다. "
                     "스포티파이에 다시 로그인해 SPOTIFY_REFRESH_TOKEN을 새로 발급받아 등록하세요.")
SPOTIFY_ENV = ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")
GENIE_PAGES = 4
GENIE_PAGE_SIZE = 25
# 날짜 없는 일간(멜론·지니)의 직전 관측(시각 + 내용 지문). 실행이 바뀌어도 이어지게 data 안에 둔다.
STATE_FILE = "daily_state.json"
OBSERVE_WITHIN = timedelta(minutes=90)  # 직전 관측이 이 안에 있어야 "바뀌는 순간을 직접 봤다"

# fetch(run)은 저장할 순위표를 돌려주고, 저장할 것이 없으면(같은 기준·첫 관측 등) None을 돌려준다.
DailyJob = namedtuple("DailyJob", "name url platform fetch")


def _json(body: bytes):
    return json.loads(body.decode("utf-8"))


def _table(snap: dict) -> list:
    return [(str(e["song_id"]), e["rank"]) for e in snap["entries"]]


def _base_day(run):
    """응답에 기준일이 없는 일간의 기준일: 관측 구간 날짜 - 1일.

    내용이 바뀌는 순간을 직접 본 경우에만 쓴다(_changed_seen). 한 번 어긋난 날짜가 계속 밀리지 않게 하려는 규칙.
    """
    return run.slot.date() - timedelta(days=1)


def _fingerprint(entries: list) -> str:
    raw = json.dumps(_table({"entries": entries}), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _changed_seen(run, chart: str, fp: str) -> bool:
    """직전 관측이 90분 이내에 있었고 내용(지문)이 달라졌으면 True."""
    prev = run.store.read_json(STATE_FILE, {})
    prev = prev.get(chart) if isinstance(prev, dict) else None
    if not isinstance(prev, dict) or not prev.get("fp"):
        return False
    try:
        t = datetime.fromisoformat(str(prev.get("time")))
    except ValueError:
        return False
    t = t.replace(tzinfo=KST) if t.tzinfo is None else t
    return timedelta(0) < run.slot - t <= OBSERVE_WITHIN and prev["fp"] != fp


def _remember(run, chart: str, fp: str) -> None:
    state = run.store.read_json(STATE_FILE, {})
    state = state if isinstance(state, dict) else {}
    state[chart] = {"time": fmt(run.slot), "fp": fp}
    run.store.write_json(STATE_FILE, state)


def _melon(run):
    snap = melon.parse_daily(run.client.get_json(melon.DAILY_URL), day=_base_day(run))
    fp = _fingerprint(snap["entries"])
    seen = _changed_seen(run, "melon_daily", fp)
    _remember(run, "melon_daily", fp)
    return snap if seen else None


def _genie(run):
    """1쪽을 받아 직전 관측과 비교한다. 바뀌는 순간을 직접 본 경우에만 나머지 쪽을 받아 저장한다.

    그 밖에는 1쪽 지문만 기준으로 기억하고 None. 쪽 번호 파라미터 이름 "pg"는 Task 15 실측 기준.
    중간 쪽이 실패하면 예외로 끝나 저장하지 않으며, 직전 관측도 바꾸지 않는다.
    """
    def page(n: int) -> list:
        form = {"ditc": "D", "pg": str(n), "pgSize": str(GENIE_PAGE_SIZE)}
        return genie.parse_daily_page(_json(run.client.post_form(genie.DAILY_URL, form)))

    first = page(1)
    fp = _fingerprint(first)
    if not _changed_seen(run, "genie_daily", fp):
        _remember(run, "genie_daily", fp)
        return None
    pages = [first] + [page(n) for n in range(2, GENIE_PAGES + 1)]
    snap = genie.merge_daily(pages, day=_base_day(run))
    _remember(run, "genie_daily", fp)
    return snap


DAILY_JOBS = (
    DailyJob("melon_daily", melon.DAILY_URL, "melon", _melon),
    DailyJob("genie_daily", genie.DAILY_URL, "genie", _genie),
    DailyJob("vibe_today", vibe.URL, "vibe",
             lambda r: vibe.parse_today(r.client.get_json(
                 vibe.URL, headers={"Accept": "application/json"}))),
    DailyJob("bugs_daily", bugs.DAILY_URL, "bugs",
             lambda r: bugs.parse_daily(_json(r.client.post_form(bugs.DAILY_URL, bugs.DAILY_FORM)))),
    DailyJob("apple_kr", apple.URL, "apple",
             lambda r: apple.parse_rss(r.client.get_json(apple.URL))),
)


def _store(run, name: str, platform: str, snap) -> None:
    """받은 일간 순위표를 새 기준일일 때만 저장하고 정각 차트와 같은 방식으로 처리한다 (날짜 폴더가 이미 있으면 그대로)."""
    run.status.ok(name)
    if snap is not None and run.store.save_daily(snap):
        run._record_ranks(snap, platform)
        run.res["done"].append(name)
    else:
        run.res["skipped"].append(f"{name}:{SAME}")


def _one(run, job: DailyJob) -> None:
    snap = job.fetch(run)
    run.status.ok(SITE_OF(job.url))
    _store(run, job.name, job.platform, snap)


def _spotify(run, creds: tuple) -> None:
    try:
        token = spotify.access_token(run.client, *creds)
        data = spotify.fetch_chart(run.client, token)
    except spotify.AuthError:
        # 사이트 장애가 아니므로 사이트 상태는 건드리지 않고 전용 알림만 연다 (이미 열려 있으면 그대로)
        run.alerts.auth_problem(SPOTIFY_AUTH_KEY, SPOTIFY_AUTH_TITLE, SPOTIFY_AUTH_BODY)
        run.res["failed"].append("spotify_kr_daily:auth")
        return
    snap = spotify.parse_chart(data)
    run.status.ok("spotify")
    run.alerts.auth_recovered(SPOTIFY_AUTH_KEY, SPOTIFY_AUTH_TITLE)
    _store(run, "spotify_kr_daily", "spotify", snap)


def run_daily(run) -> None:
    for job in DAILY_JOBS:
        run.attempt(job.name, SITE_OF(job.url), lambda job=job: _one(run, job), job_key=job.name)
    creds = tuple(run.env.get(k) for k in SPOTIFY_ENV)
    if not all(creds):  # 비밀값이 없으면 실패가 아니라 건너뜀 (상태 기록 없음)
        run.res["skipped"].append("spotify_kr_daily:no_secrets")
        return
    run.attempt("spotify_kr_daily", "spotify", lambda: _spotify(run, creds), job_key="spotify_kr_daily")
