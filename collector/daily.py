"""일간 차트 확인 (매시 :10 구간의 daily_check). collect._Run을 받아 같은 오류 처리·기록 방식을 쓴다."""
import json
from collections import namedtuple
from datetime import timedelta

from collector.http import SITE_OF
from collector.sources import apple, bugs, genie, melon, spotify, vibe

SAME = "daily_same"  # 새 기준일(또는 내용)이 아니라 저장하지 않음
SPOTIFY_AUTH_KEY = "spotify-auth"
SPOTIFY_AUTH_TITLE = "[수집 문제] 스포티파이 다시 로그인 필요"
SPOTIFY_AUTH_BODY = ("스포티파이 로그인(refresh token)이 거부되어 일간 차트를 받지 못합니다. "
                     "스포티파이에 다시 로그인해 SPOTIFY_REFRESH_TOKEN을 새로 발급받아 등록하세요.")
SPOTIFY_ENV = ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REFRESH_TOKEN")
GENIE_PAGES = 4
GENIE_PAGE_SIZE = 25

# fetch(run)은 순위표를 돌려주고, 기준이 같아 받을 필요가 없으면 None을 돌려준다.
# by_content: 응답에 기준일이 없어(멜론) 저장된 최신 일간과 순위표 내용을 비교해 갱신 여부를 판단한다.
DailyJob = namedtuple("DailyJob", "name url platform fetch by_content")


def _json(body: bytes):
    return json.loads(body.decode("utf-8"))


def _table(snap: dict) -> list:
    return [(str(e["song_id"]), e["rank"]) for e in snap["entries"]]


def _base_day(run):
    """임시 규칙(Task 15 실측에서 확정): 응답에 기준일이 없는 차트는 slot 날짜 - 1일을 기준일로 본다."""
    return run.slot.date() - timedelta(days=1)


def _melon(run) -> dict:
    return melon.parse_daily(run.client.get_json(melon.DAILY_URL), day=_base_day(run))


def _genie(run):
    """1쪽을 먼저 받아 저장된 최신 일간의 1~25위와 같으면 나머지 쪽을 받지 않는다(None).

    쪽 번호 파라미터 이름 "pg"는 임시(Task 15 실측에서 확정). 중간 쪽이 실패하면 예외로 끝나 저장하지 않는다.
    """
    def page(n: int) -> list:
        form = {"ditc": "D", "pg": str(n), "pgSize": str(GENIE_PAGE_SIZE)}
        return genie.parse_daily_page(_json(run.client.post_form(genie.DAILY_URL, form)))

    first = page(1)
    last = run.store.latest_daily("genie_daily")
    if last and _table({"entries": first}) == _table({"entries": last["entries"][:GENIE_PAGE_SIZE]}):
        return None
    pages = [first] + [page(n) for n in range(2, GENIE_PAGES + 1)]
    return genie.merge_daily(pages, day=_base_day(run))


DAILY_JOBS = (
    DailyJob("melon_daily", melon.DAILY_URL, "melon", _melon, True),
    DailyJob("genie_daily", genie.DAILY_URL, "genie", _genie, False),
    DailyJob("vibe_today", vibe.URL, "vibe",
             lambda r: vibe.parse_today(r.client.get_json(
                 vibe.URL, headers={"Accept": "application/json"})), False),
    DailyJob("bugs_daily", bugs.DAILY_URL, "bugs",
             lambda r: bugs.parse_daily(_json(r.client.post_form(bugs.DAILY_URL, bugs.DAILY_FORM))), False),
    DailyJob("apple_kr", apple.URL, "apple",
             lambda r: apple.parse_rss(r.client.get_json(apple.URL)), False),
)


def _store(run, name: str, platform: str, snap, by_content: bool) -> None:
    """받은 일간 순위표를 새 기준일(내용)일 때만 저장하고 정각 차트와 같은 방식으로 처리한다."""
    run.status.ok(name)
    if snap is not None and by_content:
        last = run.store.latest_daily(snap["chart"])
        if last is not None and _table(last) == _table(snap):
            snap = None
    if snap is not None and run.store.save_daily(snap):
        run._record_ranks(snap, platform)
        run.res["done"].append(name)
    else:
        run.res["skipped"].append(f"{name}:{SAME}")


def _one(run, job: DailyJob) -> None:
    snap = job.fetch(run)
    run.status.ok(SITE_OF(job.url))
    _store(run, job.name, job.platform, snap, job.by_content)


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
    _store(run, "spotify_kr_daily", "spotify", snap, False)


def run_daily(run) -> None:
    for job in DAILY_JOBS:
        run.attempt(job.name, SITE_OF(job.url), lambda job=job: _one(run, job), job_key=job.name)
    creds = tuple(run.env.get(k) for k in SPOTIFY_ENV)
    if not all(creds):  # 비밀값이 없으면 실패가 아니라 건너뜀 (상태 기록 없음)
        run.res["skipped"].append("spotify_kr_daily:no_secrets")
        return
    run.attempt("spotify_kr_daily", "spotify", lambda: _spotify(run, creds), job_key="spotify_kr_daily")
