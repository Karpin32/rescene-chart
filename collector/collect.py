"""5분 구간 하나의 수집 실행: 정각 차트, HOT100 5분 그래프, 곡별 리포트, latest.json."""
import json
import os
from collections import namedtuple
from datetime import datetime, timedelta

from collector.daily import run_daily
from collector.overseas import run_overseas
from collector.http import BlockedError, CapReached, FetchError, SITE_OF
from collector import live
from collector.latest import build_latest
from collector.select import CHARTS as REPORT_CHARTS, select_predict_targets, select_report_targets, top100_usable
from collector.songs import RESCENE_ARTIST_ID, best_rank, match_entry, song_by_melon_id
from collector.sources import ParseError, bugs, flo, genie, melon
from collector.timing import Timing
from collector.timeutil import KST, due_jobs, fmt

_RESCENE_WORDS = ("리센느", "rescene")

# 정각 차트: 이름, 주소, 받아서 해석하기(client, slot), 번호 목록 이름(None이면 시간 그래프)
HourlyJob = namedtuple("HourlyJob", "name url fetch platform")
HOURLY_JOBS = (
    HourlyJob("melon_top100", melon.TOP100_HTML,
              lambda c, s: melon.parse_top100_html(c.get(melon.TOP100_HTML).decode("utf-8")), "melon"),
    HourlyJob("melon_realtime", melon.REALTIME,
              lambda c, s: melon.parse_song_list(c.get_json(melon.REALTIME), "melon_realtime", "CHARTLIST"),
              "melon"),
    HourlyJob("melon_hot100_d100", melon.HOT100_D100,
              lambda c, s: melon.parse_song_list(c.get_json(melon.HOT100_D100), "melon_hot100_d100", "SONGLIST"),
              "melon"),
    HourlyJob("melon_hot100_graph", melon.HOUR_GRAPH,
              lambda c, s: melon.parse_hour_graph(c.get_json(melon.HOUR_GRAPH)), None),
    HourlyJob("bugs_realtime", bugs.URL,
              lambda c, s: bugs.parse_realtime(c.get(bugs.URL).decode("utf-8")), "bugs"),
    HourlyJob("flo_24h", flo.URL,
              lambda c, s: flo.parse_chart(c.get_json(flo.URL), fetched_at=s), "flo"),
    HourlyJob("genie_realtime", genie.REALTIME_URL,
              lambda c, s: genie.parse_realtime(
                  json.loads(c.post_form(genie.REALTIME_URL, {"pgSize": "200"}).decode("utf-8")), fetched_at=s),
              "genie"),
)
UNMATCHED_ONLY = ("vibe", "apple", "spotify")  # 미등록 알림 대신 _unmatched에만 기록
GIVE_UP_MINUTE = 15
DAWN_USERS_HOURS = range(2, 7)  # 02~06시: 멜론 그래프 rank_time은 01:00에 멈추지만 이용자수 통계는 그 시간 값으로 채워진다
DAWN_HOURS = range(1, 7)  # 01~06시: 07시 재개 구간은 정상 재확인한다.
# 01:00~06:55: 멜론이 5분 그래프(HOT100·TOP100)를 주지 않는다("매일 오전 07시부터 제공"). 요청하지 않는다.
FIVE_OFF_HOURS = range(1, 7)
POLL_GAP = 5       # 갱신 전이면 같은 구간 안에서 이만큼(초) 쉬고 다시 확인
HOURLY_POLLS = 8   # 정각 확인 재요청 최대 횟수
REPORT_POLLS = 4   # 리포트 확인 재요청 최대 횟수
GRAPH_POLLS = 6    # 1~3위 이용자수 그래프 확인 재요청 최대 횟수(한 구간)
GRAPH_POLLS_PER_HOUR = 6  # 이용자수 그래프 재확인 시간당 상한(http_state.json의 _graph_polls). 한 시간 요청은 최대 약 9회
POLL_RESERVE = 40  # 멜론 남은 한도가 이 값 미만이면 재요청하지 않음
# 재확인(정각·리포트·이용자수 그래프 합계) 시간당 총량 상한. 설계 최대 94회 + 35 (멜론 상한 450 계산은 http.py 주석).
# 횟수는 http_state.json에 남아 실행이 바뀌어도 이어진다.
MAX_POLLS_PER_HOUR = 44  # 항목별 재확인 횟수 변경에도 시간당 총량 상한 유지
# 멜론 TOP100은 실시간 차트보다 약 1분 늦게 바뀐다(디시 첫 글 정각 뒤 1분 4~16초). 정각 첫 확인에서 아직이면
# 정각 구간 안에서 이 시각(정각 뒤 초)에 다시 확인한다 (2026-12-12 결정).
TOP100_RECHECK = (25, 40, 50, 70, 120, 180)
# 정각 구간(:00)에서 3분 50초와 4분경부터 15초 간격으로 이용자수를 확인한다.
# 멜론은 정각 뒤 약 3분 50초~5분 20초에 갱신한다(디시 첫 글 기준). :05 구간이 늦지 않게 4분 50초까지만.
USERS_EARLY_FROM = timedelta(minutes=3, seconds=50)
USERS_EARLY_UNTIL = timedelta(minutes=4, seconds=50)
USERS_EARLY_GAP = 15
USERS_EARLY_MAX = 5
# 30·40·50분 구간의 TOP100 100곡 리포트 배치
PREDICT_MINUTES = (30, 40, 50)
PREDICT_LIMIT_FULL = 100
PREDICT_LIMIT_REDUCED = 30
PREDICT_STATE = "predict_state.json"
PREDICT_REDUCED_MINUTES = 120  # 차단 뒤 쉬는 시간 60분 + 60분
PREDICT_BUDGET_SECONDS = 200  # 구간 시작부터 이 시간이 지나면 남은 곡은 건너뛴다
PREDICT_RESERVE = 20           # 멜론 남은 한도가 이 값 미만이면 멈춘다
PREDICT_SAVE_EVERY = 20        # 행이 이만큼 늘 때마다 중간 저장
# 멜론은 갱신 직후 몇 초 동안 일부 곡 리포트를 "예측" 칸 없는 이전 모양으로 준다(2026-12-12 01:40 확인).
# 예측이 빈 곡은 한 번 더 받는다. 한 배치에 최대 이만큼.
PREDICT_RETRY_MAX = 10


def _kst(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=KST) if dt.tzinfo is None else dt.astimezone(KST)


def _short(e: Exception) -> str:
    """상태 기록용 짧은 오류 (클래스 이름 + HTTP 상태). 주소·헤더는 넣지 않는다.

    해석 오류는 원인을 알 수 있게 내용도 남긴다 (우리 쪽 문구 + 공개 차트 값이라 비밀 없음).
    """
    if isinstance(e, ParseError):
        return f"ParseError: {str(e)[:120]}"
    st = getattr(e, "status", None) or getattr(e, "kind", None)  # HTTP 상태, 없으면 연결 실패 종류(timeout 등)
    return f"{type(e).__name__} {st}" if st else type(e).__name__


def _is_rescene(e: dict, platform: str) -> bool:
    """멜론은 아티스트 번호가 있으면 번호로만 판정(멤버 솔로 제외).

    벅스·플로의 아티스트 번호는 플랫폼마다 달라 항상 이름(리센느/rescene)으로 본다.
    """
    ids = [str(a) for a in e.get("artist_ids") or []]
    if platform == "melon" and ids:
        return RESCENE_ARTIST_ID in ids
    artist = str(e.get("artist", "")).lower()
    return any(w in artist for w in _RESCENE_WORDS)


class _Run:
    def __init__(self, slot, client, store, status, alerts, songs, env=None, checkpoint=None):
        self.slot, self.client, self.store = slot, client, store
        self.checkpoint = checkpoint  # 구간 중간에 먼저 올릴 때 부르는 함수(커밋·푸시). 없으면 안 올린다
        self.status, self.alerts, self.songs = status, alerts, songs
        self.env = os.environ if env is None else env
        self.res = {"done": [], "skipped": [], "failed": []}
        self.fresh = {"listeners": {}, "prediction": {}, "five": {}, "top3": None}
        self.timing = Timing(store)

    def _seen(self, item: str, target: datetime, fresh: bool) -> None:
        """갱신 시점(초) 기록. 기록 실패가 수집을 막지 않게 한다."""
        try:
            self.timing.observe(item, target, fresh, self.client.clock())
        except Exception:
            pass

    def attempt(self, name: str, site: str, fn, job_key: str | None = None) -> bool:
        """fn() 실행. 실패해도 예외를 밖으로 내지 않고 상태·결과에 기록한다.

        해석 실패(ParseError/ValueError)·HTTP 오류(FetchError)·차단(BlockedError)은 사이트 키와 함께
        작업 키(job_key)에도 실패로 기록한다. 같은 사이트의 다른 작업 성공이 한 작업의 계속된 실패를
        가리지 않게 하기 위함이다. 차단은 사이트 키에만 쉬는 시간을 둔다(작업 키는 실패 기록만).
        """
        if not self.status.can_request(site):
            self.res["skipped"].append(name)
            return False
        try:
            fn()
            return True
        except CapReached:
            self.res["skipped"].append(name)
        except BlockedError as e:
            self.status.blocked(site, str(e))
            if site == "melon":  # 어느 멜론 작업이든 차단되면 다음 예측 배치를 줄인다
                self._record_predict_block()
            if job_key:
                self.status.fail(job_key, _short(e))
            self.res["failed"].append(name)
        except FetchError as e:
            self.status.fail(site, _short(e))
            if job_key:
                self.status.fail(job_key, _short(e))
            self.res["failed"].append(name)
        except (ParseError, ValueError) as e:
            self.status.fail(site, _short(e))
            if job_key:
                self.status.fail(job_key, _short(e))
            self.res["failed"].append(name)
        except Exception as e:  # 예상 못 한 오류도 이 작업에서 멈춘다
            self.status.fail(site, type(e).__name__)
            self.res["failed"].append(name)
        return False

    # ---- 정각 차트 ----
    def hourly(self, after_melon=None) -> None:
        hour = self.slot.replace(minute=0, second=0, microsecond=0)
        todo = [job for job in HOURLY_JOBS
                if not (self.store.has_hour_graph(hour) if job.platform is None
                        else self.store.has_snapshot(job.name, hour))]
        melon_jobs = [j for j in todo if j.platform == "melon" or j.name == "melon_hot100_graph"]
        others = [j for j in todo if j not in melon_jobs]
        confirm = next((j for j in melon_jobs if j.name == "melon_realtime"), None)
        hold = False  # 멜론이 아직 이전 시각이면 나머지 멜론 작업은 요청하지 않는다
        if confirm is not None:
            data = self._poll_hourly(confirm, hour)
            if data is not None:
                self.attempt(confirm.name, "melon", lambda: self._hourly_one(confirm, hour, data),
                             job_key=confirm.name)
                hold = _kst(data["rank_time"]) < hour and self.slot.minute < GIVE_UP_MINUTE
        for job in melon_jobs:
            if job is confirm:
                continue
            if hold and job in melon_jobs:
                self.res["skipped"].append(f"{job.name}:pending")
            else:
                self.attempt(job.name, SITE_OF(job.url), lambda job=job: self._hourly_one(job, hour),
                             job_key=job.name)
        if after_melon and any(job.name in self.res["done"] for job in melon_jobs if job.platform == "melon"):
            after_melon()
        for job in others:
            self.attempt(job.name, SITE_OF(job.url), lambda job=job: self._hourly_one(job, hour),
                         job_key=job.name)

    def _poll_hourly(self, job: HourlyJob, hour: datetime):
        """멜론 실시간 차트를 받아 새 정각이 될 때까지 같은 구간 안에서 짧게 다시 받는다.

        받은 응답(마지막 것)을 돌려준다. 요청이 실패하면 None (실패 기록은 attempt가 한다).
        """
        got = {}
        polls = 0
        while True:
            got.clear()
            if not self.attempt(job.name, "melon", lambda: got.update(data=job.fetch(self.client, self.slot)),
                                job_key=job.name):
                return None
            data = got["data"]
            self._seen(job.name, hour, _kst(data["rank_time"]) >= hour)
            if (_kst(data["rank_time"]) >= hour or polls >= HOURLY_POLLS or hour.hour in DAWN_HOURS
                    or self.slot.minute >= GIVE_UP_MINUTE or not self._can_poll()):
                return data
            polls += 1
            self.client.count_poll()
            self.client.sleep(POLL_GAP)

    def _can_poll(self) -> bool:
        """멜론 본 요청 여유(POLL_RESERVE)와 이번 시간 재확인 총량(MAX_POLLS_PER_HOUR)이 모두 남았을 때만."""
        return (self.client.remaining("melon") >= POLL_RESERVE
                and self.client.polls_this_hour() < MAX_POLLS_PER_HOUR)

    def _hourly_one(self, job: HourlyJob, hour: datetime, data: dict | None = None) -> None:
        site = SITE_OF(job.url)
        observed = data is not None  # 재확인(_poll_hourly)에서 이미 기록함
        if data is None:
            data = job.fetch(self.client, self.slot)
        got = _kst(data["rank_time"])
        if job.platform is None:  # 시간 그래프는 5분마다 갱신되므로 시 단위로 비교
            got = got.replace(minute=0)
        if not observed:
            self._seen(job.name, hour, got >= hour)
        # 사이트 키는 요청 성공 여부, 차트 키(job.name)는 정각 갱신 여부를 따로 기록한다.
        self.status.ok(site)
        if got == hour:
            if job.platform is None:
                self.store.save_hour_graph(data)
            elif self.store.save_snapshot(data):
                self._record_ranks(data, job.platform)
            self.status.ok(job.name)
            self.res["done"].append(job.name)
        elif got > hour or self.slot.minute < GIVE_UP_MINUTE:
            self.res["skipped"].append(f"{job.name}:pending")  # 다음 구간에 다시 시도
        elif hour.hour in DAWN_HOURS:
            self.status.ok(job.name)
            self.res["done"].append(f"{job.name}:no_update")
        else:
            self.status.fail(job.name, "stale")
            self.res["failed"].append(job.name)

    def _record_ranks(self, snap: dict, platform: str) -> None:
        found = {}
        for e in snap["entries"]:
            song = match_entry(self.songs, e, platform)
            if song is None:
                if _is_rescene(e, platform):
                    if platform in UNMATCHED_ONLY:
                        self._unmatched(e, platform)
                    else:
                        self._unregistered(e)
                continue
            found.setdefault(song["key"], []).append(e)
            sid = str(e["song_id"])
            if platform != "melon" and sid not in song.get(f"{platform}_ids", []):
                self._discovered(song["key"], platform, sid)
        for key, entries in found.items():
            e = best_rank(entries)
            self.store.append_song_record(key, {"type": "rank", "time": snap["rank_time"], "chart": snap["chart"],
                                                "rank": e["rank"], "rank_change": e["rank_change"]})

    def _unregistered(self, e: dict) -> None:
        sid, title = str(e["song_id"]), str(e["title"])
        items = self.store.read_json("unregistered.json", [])
        items = items if isinstance(items, list) else []
        if not any(isinstance(x, dict) and x.get("song_id") == sid for x in items):
            items.append({"song_id": sid, "title": title, "first_seen": fmt(self.slot)})
            self.store.write_json("unregistered.json", items)
        self.alerts.unregistered(sid, title)

    def _unmatched(self, e: dict, platform: str) -> None:
        """영어 제목 등으로 매칭이 안 될 수 있는 플랫폼: 알림 없이 사람이 확인할 목록에만 남긴다."""
        d = self.store.read_json("discovered_ids.json", {})
        d = d if isinstance(d, dict) else {}
        um = d.get("_unmatched") if isinstance(d.get("_unmatched"), dict) else {}
        items = um.setdefault(platform, [])
        sid = str(e["song_id"])
        if not any(isinstance(x, dict) and x.get("song_id") == sid for x in items):
            items.append({"song_id": sid, "title": str(e["title"]), "artist": str(e["artist"])})
            d["_unmatched"] = um
            self.store.write_json("discovered_ids.json", d)

    def _discovered(self, key: str, platform: str, sid: str) -> None:
        d = self.store.read_json("discovered_ids.json", {})
        d = d if isinstance(d, dict) else {}
        rec = d.setdefault(key, {"bugs": [], "flo": []})  # 그 밖의 플랫폼 키는 setdefault로 추가
        ids = rec.setdefault(platform, [])
        if sid not in ids:
            ids.append(sid)
            self.store.write_json("discovered_ids.json", d)

    # ---- 1~3위 24시간 이용자수 그래프 ----
    def chart_graph(self) -> None:
        hour = self.slot.replace(minute=0, second=0, microsecond=0)
        if self.store.has_chart_graph(hour):
            return
        if self.slot.minute < 5:  # 값이 올라오기 전이라 요청하지 않는다
            self.res["skipped"].append("melon_chart_graph:early")
            return
        self.attempt("melon_chart_graph", "melon", lambda: self._chart_graph_run(hour),
                     job_key="melon_chart_graph")

    def top100_early(self) -> bool:
        """정각 구간에서 멜론 TOP100이 아직 이전 시각이면 TOP100_RECHECK 시각에 다시 받는다. 새 값을 저장했으면 True."""
        hour = self.slot.replace(minute=0, second=0, microsecond=0)
        job = next(j for j in HOURLY_JOBS if j.name == "melon_top100")
        for sec in TOP100_RECHECK:
            if self.store.has_snapshot(job.name, hour):
                return True
            at = hour + timedelta(seconds=sec)
            now = self.client.clock()
            if now < at:
                self.client.sleep((at - now).total_seconds())
            if not self._can_poll() or not self.status.can_request("melon"):
                return False
            self.client.count_poll()
            got = {}
            if not self.attempt(job.name, "melon", lambda: got.update(data=job.fetch(self.client, self.slot)),
                                job_key=job.name):
                return False
            fresh = _kst(got["data"]["rank_time"]) >= hour
            self._seen(job.name, hour, fresh)
            if fresh:
                self.attempt(job.name, "melon", lambda: self._hourly_one(job, hour, got["data"]), job_key=job.name)
                return self.store.has_snapshot(job.name, hour)
        return False

    def _dawn_graph(self, g: dict, hour: datetime) -> "dict | None":
        """새벽(02~06시) 이용자수 규칙. 그래프 rank_time은 그날 01:00에 멈추지만 통계는 매시 그 시간 값으로 채워진다.

        받은 시각이 이번 시(hour)이고, rank_time이 같은 날 01:00이며, 통계가 차고, 직전 시간 파일과 숫자가 다를 때만
        rank_time을 hour로 바꾼 사본(melon_rank_time에 원래 값)을 돌려준다. 아니면 None."""
        if hour.hour not in DAWN_USERS_HOURS:
            return None
        now = self.client.clock().astimezone(KST)
        if now.replace(minute=0, second=0, microsecond=0) != hour:
            return None
        rt = _kst(g["rank_time"])
        if rt != hour.replace(hour=1) or not melon.chart_graph_complete(g):
            return None
        prev = hour - timedelta(hours=1)
        old = self.store.read_json(f"users/{prev:%Y-%m-%d}/{prev:%H}.json", None)
        if melon.chart_graph_complete(old):
            cur = {x["song_id"]: x["users"] for x in g["songs"]}
            if cur == {x["song_id"]: x["users"] for x in old["songs"]}:
                return None  # 직전 시간과 같은 숫자 = 아직 안 바뀐 값
        return {**g, "rank_time": fmt(hour), "melon_rank_time": g["rank_time"]}

    def users_early(self) -> bool:
        """정각 구간에서 3분 50초부터 이용자수 그래프를 확인한다. 새 값을 저장했으면 True.

        통계까지 찬 새 값만 저장한다(아니면 :05 구간이 이어서 받는다). 재확인 총량(_can_poll)을 지킨다."""
        hour = self.slot.replace(minute=0, second=0, microsecond=0)
        if self.store.has_chart_graph(hour):
            return False
        at = hour + USERS_EARLY_FROM
        for i in range(USERS_EARLY_MAX):
            now = self.client.clock()
            if now < at:
                self.client.sleep((at - now).total_seconds())
            if self.client.clock() > hour + USERS_EARLY_UNTIL or not self._can_poll() \
                    or not self.status.can_request("melon"):
                return False
            self.client.count_poll()
            got = {}

            def fetch():
                got["g"] = melon.parse_chart_graph(self.client.get_json(melon.CHART_GRAPH))
            if not self.attempt("melon_chart_graph:early", "melon", fetch, job_key="melon_chart_graph"):
                return False
            g = got["g"]
            fresh = _kst(g["rank_time"]).replace(minute=0) == hour and melon.chart_graph_complete(g)
            if not fresh:
                dawn = self._dawn_graph(g, hour)
                if dawn is not None:
                    g, fresh = dawn, True
            self._seen("melon_chart_graph", hour, fresh)
            if fresh:
                self.status.ok("melon")
                self.status.ok("melon_chart_graph")
                self.store.save_chart_graph(g)
                self.res["done"].append("melon_chart_graph")
                return True
            at = self.client.clock() + timedelta(seconds=10 if i == 0 else USERS_EARLY_GAP)
        return False

    def _chart_graph_run(self, hour: datetime) -> None:
        """이번 정각 값이 올 때까지 같은 구간 안에서 다시 받는다(:05 이상). 새벽에도 값이 바뀌므로 새벽 예외는 없다.

        GIVE_UP_MINUTE 이후는 한 번만 받는다. 재확인은 _can_poll과 시간당 GRAPH_POLLS_PER_HOUR를 모두 지킨다.
        """
        polls = 0
        while True:
            g = melon.parse_chart_graph(self.client.get_json(melon.CHART_GRAPH))
            got = _kst(g["rank_time"]).replace(minute=0)  # 시 단위로 비교
            done = got >= hour and melon.chart_graph_complete(g)  # 통계까지 찬 값만 새 값
            dawn = None if done else self._dawn_graph(g, hour)
            self._seen("melon_chart_graph", hour, done or dawn is not None)
            if (done or dawn is not None or got > hour or self.slot.minute >= GIVE_UP_MINUTE or polls >= GRAPH_POLLS
                    or self.client.graph_polls_this_hour() >= GRAPH_POLLS_PER_HOUR or not self._can_poll()):
                break
            polls += 1
            self.client.count_poll()
            self.client.count_graph_poll()
            self.client.sleep(POLL_GAP)
        self.status.ok("melon")
        if dawn is not None:
            self.store.save_chart_graph(dawn)
            self.status.ok("melon_chart_graph")
            self.res["done"].append("melon_chart_graph")
        elif got == hour:
            self.store.save_chart_graph(g)  # 통계가 비어도 그래프 점은 저장한다
            if melon.chart_graph_complete(g):
                self.status.ok("melon_chart_graph")
                self.res["done"].append("melon_chart_graph")
            else:
                self.res["skipped"].append("melon_chart_graph:nostats")  # 다음 구간에 다시 받는다
        elif got > hour or self.slot.minute < GIVE_UP_MINUTE:
            self.res["skipped"].append("melon_chart_graph:pending")  # 다음 구간에 다시 시도
        elif hour.hour in DAWN_USERS_HOURS and got == hour.replace(hour=1):
            self.res["skipped"].append("melon_chart_graph:no_update")  # 새벽 01:00 그래프는 통계가 안 바뀔 수 있어 실패가 아니다
        else:
            self.status.fail("melon_chart_graph", "stale")
            self.res["failed"].append("melon_chart_graph")

    # ---- HOT100 5분 그래프 ----
    def five(self) -> None:
        data = self.client.get_json(melon.five_graph_url(self.slot.minute))
        if melon.five_paused(data):  # 제공하지 않는 시간의 안내: 실패가 아니다
            self.status.ok("melon")
            self.status.ok("melon_five")
            self.res["skipped"].append("five:paused")
            return
        g = melon.parse_five_graph(data)
        self.status.ok("melon")
        self.status.ok("melon_five")
        self.store.append_five(g)
        by_id = song_by_melon_id(self.songs)
        best = {}
        for s in g["songs"]:
            song = by_id.get(s["song_id"])
            if song and (song["key"] not in best or s["rank"] < best[song["key"]]["rank"]):
                best[song["key"]] = s
        for key, s in best.items():
            self.store.append_song_record(key, {"type": "five", "time": g["rank_time"],
                                                "score": s["score"], "rank": s["rank"]})
            self.fresh["five"][key] = {"score": s["score"], "rank": s["rank"], "time": g["rank_time"]}
        self.res["done"].append("five")

    # ---- TOP100 5분 그래프 ----
    def top_five(self) -> None:
        data = self.client.get_json(melon.TOP_FIVE)
        if melon.five_paused(data):
            self.status.ok("melon")
            self.status.ok("melon_top_five")
            self.res["skipped"].append("top_five:paused")
            return
        f = melon.parse_top_five(data)
        self.store.save_top_five(self.slot, f)
        self.status.ok("melon")
        self.status.ok("melon_top_five")
        self.res["done"].append("top_five")

    # ---- 곡별 리포트 ----
    def reports(self) -> None:
        snaps = {k: self.store.latest_snapshot(k) for k in REPORT_CHARTS}
        top100 = {str(e["song_id"]): e for e in (snaps.get("melon_top100") or {}).get("entries", [])}
        rows = []
        if self.slot.minute in PREDICT_MINUTES:
            self._predict_batch(snaps, top100, rows)
        else:
            for i, t in enumerate(select_report_targets(self.songs, snaps)):
                # 매번 can_request를 다시 확인하므로 차단되면 남은 대상은 요청 없이 건너뛴다
                fn = ((lambda t=t: self._report_one(t, top100, rows, self._poll_report(t))) if i == 0
                      else (lambda t=t: self._report_one(t, top100, rows)))
                self.attempt(f"reports:{t['song_id']}", "melon", fn, job_key="melon_reports")
        if rows:
            rows.sort(key=lambda r: r["rank"])
            # 파일 날짜도 행의 기준 시각으로 정한다 (자정 직후 전날 기준 값이 다른 날 파일에 중복되지 않게)
            for day in sorted({r["slot"][:10] for r in rows}):
                self.store.append_top3(_kst(day + "T00:00+09:00"), [r for r in rows if r["slot"][:10] == day])
            self.fresh["top3"] = [{"rank": r["rank"], "song_id": r["song_id"], "title": r["title"],
                                   "artist": r["artist"], "listeners": r["listeners"], "time": r["slot"]}
                                  for r in rows]
        self.res["done"].append("reports")

    def _predict_stop(self) -> bool:
        """시간 예산과 남은 한도를 확인한다. 차단 여부는 바로 이어지는 attempt에서 확인한다."""
        return ((self.client.clock() - self.slot).total_seconds() >= PREDICT_BUDGET_SECONDS
                or self.client.remaining("melon") < PREDICT_RESERVE)

    def _blocked_times(self) -> list:
        """predict_state.json의 blocked_at 중 읽을 수 있는 항목만 [(원문, 시각)]으로. 최상위가 dict가 아니면 빈 상태."""
        state = self.store.read_json(PREDICT_STATE, {})
        items = state.get("blocked_at") if isinstance(state, dict) else None
        out = []
        for s in items if isinstance(items, list) else []:
            try:
                out.append((s, _kst(s)))
            except (ValueError, TypeError):
                continue
        return out

    def _predict_mode(self, now: datetime) -> str:
        """오늘(KST) 차단이 2회 이상이면 오늘 끝까지, 차단 시각 + 120분(쉬는 시간 60분 + 60분) 안이면 날짜와 상관없이 reduced."""
        blocked = [b for _, b in self._blocked_times()]
        today = now.astimezone(KST).date()
        if sum(b.astimezone(KST).date() == today for b in blocked) >= 2:
            return "reduced"
        if any(now < b + timedelta(minutes=PREDICT_REDUCED_MINUTES) for b in blocked):
            return "reduced"
        return "full"

    def _record_predict_block(self) -> None:
        """멜론 차단 시각을 기록한다. 이틀 넘은 기록은 정리한다. 기록 실패는 수집을 막지 않고 결과에 남긴다."""
        try:
            now = self.client.clock()
            oldest = now.astimezone(KST).date() - timedelta(days=1)
            keep = [s for s, b in self._blocked_times() if b.astimezone(KST).date() >= oldest]
            keep.append(fmt(now))
            self.store.write_json(PREDICT_STATE, {"blocked_at": keep})
        except OSError:
            self.res["failed"].append("predict_state")

    def _predict_batch(self, snaps: dict, top100: dict, rows: list) -> None:
        """TOP100 곡의 리포트를 받아 예측·감상자 수를 predict/ 파일에 저장한다. 차단 뒤에는 30곡으로 줄인다."""
        mode = self._predict_mode(self.slot)
        limit = PREDICT_LIMIT_FULL if mode == "full" else PREDICT_LIMIT_REDUCED
        targets = select_predict_targets(self.songs, snaps, limit=limit, slot=self.slot)
        top100_snap = snaps.get("melon_top100")
        top100_time = top100_snap["rank_time"] if top100_usable(top100_snap, self.slot) else None
        prows, state = [], {"recent": None, "failed": 0}
        start = self.client.requests_this_hour("melon")

        def save(complete: bool, stage: int) -> None:
            self.store.save_predict(self.slot, {
                "slot": fmt(self.slot), "recent_time": state["recent"], "mode": mode,
                "complete": complete, "stage": stage, "requested": max(0, self.client.requests_this_hour("melon") - start),
                "targets": len(targets), "failed": state["failed"], "top100_time": top100_time,
                "rows": list(prows)})

        complete, saved, push_i, tried, stage = True, 0, 0, set(), 0
        by_id = {str(t["song_id"]): t for t in targets}
        # 리센느 우선 대상과 실제 TOP30의 마지막 요청 위치에서 각각 공개한다.
        priority_end = max((i + 1 for i, t in enumerate(targets)
                            if t["reason"] in ("rescene", "both")), default=10)
        top30_end = max((i + 1 for i, t in enumerate(targets)
                         if top100.get(str(t["song_id"]), {}).get("rank", 101) <= 30), default=0)
        push_at = sorted({n for n in (priority_end, top30_end) if 0 < n < len(targets)})
        for i, t in enumerate(targets):
            if self._predict_stop():
                complete = False
                break

            def fn(t=t, i=i):
                data = self._poll_report(t) if i == 0 else None
                r = self._report_one(t, top100, rows, data, prows)
                if state["recent"] is None:
                    state["recent"] = r["recent_time"]
            ok = self.attempt(f"reports:{t['song_id']}", "melon", fn, job_key="melon_reports")
            if not ok:
                if f"reports:{t['song_id']}" in self.res["skipped"]:
                    complete = False  # 한도 도달·차단으로 요청하지 못함
                    break
                state["failed"] += 1
            if self.checkpoint and push_i < len(push_at) and i + 1 >= push_at[push_i]:
                push_i += 1
                stage = 2 if 0 < top30_end <= i + 1 else 1
                if push_i == len(push_at):  # 첫 곡들은 갱신 직후라 바로 다시 받아도 같을 수 있어, 마지막 먼저 올리기 때만
                    self._retry_missing(by_id, top100, rows, prows, tried)
                saved = len(prows)
                save(False, stage)
                self._push_early()
            elif len(prows) - saved >= PREDICT_SAVE_EVERY:
                saved = len(prows)
                save(False, stage)
        if complete:
            self._retry_missing(by_id, top100, rows, prows, tried)
        save(complete, 3)

    def _retry_missing(self, by_id: dict, top100: dict, rows: list, prows: list, tried: set) -> None:
        """예측이 빈 줄만 한 번 더 받아 바꾼다. 곡마다 한 번, 배치 전체에서 PREDICT_RETRY_MAX번까지."""
        for idx, p in enumerate(prows):
            sid = p["song_id"]
            if p["prediction"] is not None or sid in tried or sid not in by_id:
                continue
            if len(tried) >= PREDICT_RETRY_MAX or self._predict_stop():
                return
            tried.add(sid)
            out = []
            name = f"reports:{sid}:retry"
            ok = self.attempt(name, "melon", lambda t=by_id[sid], out=out: self._report_one(t, top100, [], None, out),
                              job_key="melon_reports")
            if not ok:
                if name in self.res["skipped"]:
                    return
                continue  # 다시 받기 실패면 첫 값(예측 없음)을 그대로 쓴다
            if out and out[0]["prediction"] is not None:
                prows[idx] = out[0]
                for r in rows:
                    if r["song_id"] == sid:
                        r["prediction"] = out[0]["prediction"]

    def _push_early(self) -> None:
        """받은 데까지 live 파일을 만들고 먼저 올린다. 실패해도 배치는 계속한다."""
        try:
            live.write_live(self.slot, self.store, self.songs, self.client.clock())
            self.checkpoint()
        except Exception:
            self.res["failed"].append("predict:early_push")

    def _report_day(self, data) -> str:
        """리포트 시각(HH:MM)이 구간 시각보다 늦으면 전날 값이다 (자정 직후)."""
        hh = int(melon.parse_report(data)["recent_time"][:2])
        day = self.slot.date() - timedelta(days=1 if hh > self.slot.hour else 0)
        return day.strftime("%Y.%m.%d")

    def _poll_report(self, t: dict) -> dict:
        """첫 곡 리포트의 기준 시각(HH:MM)이 구간 시각이 될 때까지 같은 구간 안에서 다시 받는다 (마지막 응답을 돌려줌).

        새벽(DAWN_HOURS)에는 다시 받지 않는다.
        """
        want = self.slot.strftime("%H:%M")
        polls = 0
        while True:
            data = self.client.get_json(melon.report_url(t["song_id"]))
            fresh = melon.parse_report(data, day=self._report_day(data))["recent_time"][11:16] == want
            self._seen("melon_report", self.slot, fresh)
            if (fresh
                    or polls >= REPORT_POLLS or self.slot.hour in DAWN_HOURS or not self._can_poll()):
                return data
            polls += 1
            self.client.count_poll()
            self.client.sleep(POLL_GAP)

    def _report_one(self, t: dict, top100: dict, rows: list, data: dict | None = None,
                    predict_rows: list | None = None) -> dict:
        if data is None:
            data = self.client.get_json(melon.report_url(t["song_id"]))
        r = melon.parse_report(data, day=self._report_day(data))
        self.status.ok_many("melon", "melon_reports")
        if t["reason"] != "top100":  # TOP100 나머지 곡은 곡마다 파일이 생기지 않게 predict 파일에만 남긴다
            self.store.append_report(r, self.slot)
        # 기록 시각은 구간 시각이 아니라 응답의 기준 시각이다. 기준 시각이 안 바뀐 응답을
        # 새 구간 값으로 남기지 않고, 같은 기준 시각 값은 저장소의 중복 방지 키로 한 번만 남는다.
        now = r["recent_time"]
        pred = r["prediction"]["rank"] if r["prediction"] else None
        key = t.get("key")
        if t["reason"] in ("rescene", "both", "top100") and key:  # 상한 밖 리센느 곡도 곡별 기록은 남긴다
            if r["listeners"] is not None:
                self.store.append_song_record(key, {"type": "listeners", "time": now, "listeners": r["listeners"]})
                self.fresh["listeners"][key] = {"value": r["listeners"], "time": now}
            if pred is not None:
                self.store.append_song_record(key, {"type": "prediction", "time": now, "rank": pred})
                self.fresh["prediction"][key] = {"rank": pred, "time": now}
        if t["reason"] in ("top3", "both"):
            e = top100.get(str(t["song_id"]))
            if e is not None:
                rows.append({"slot": now, "rank": e["rank"], "song_id": str(t["song_id"]), "title": e["title"],
                             "artist": e["artist"], "listeners": r["listeners"], "prediction": pred})
        if predict_rows is not None:
            e = top100.get(str(t["song_id"]))
            if e is not None:
                predict_rows.append({"rank": e["rank"], "song_id": str(t["song_id"]),
                                     "listeners": r["listeners"], "prediction": pred, "recent_time": now})
        return r


def _push(run, checkpoint, name) -> None:
    try:
        checkpoint()
    except Exception:  # 먼저 올리기 실패가 수집을 막지 않게
        run.res["failed"].append(name)


def _write_outputs(run, slot, store, status, songs) -> None:
    try:
        store.write_latest(build_latest(slot, store, status, songs, run.fresh))
    except Exception:  # latest.json 실패가 알림·정리를 막지 않게
        run.res["failed"].append("latest")
    try:
        for x in live.write_live(slot, store, songs, run.client.clock()):
            if x.startswith("failed:"):
                run.res["failed"].append("live:" + x[7:])
    except Exception:  # live 파일 실패가 알림·정리를 막지 않게
        run.res["failed"].append("live")


def run_slot(slot, client, store, status, alerts, songs, env=None, checkpoint=None) -> dict:
    """5분 구간 하나 실행. env는 스포티파이 비밀값 주입용(기본 os.environ).
    checkpoint는 예측 배치 중간에 먼저 올릴 때 부르는 함수(없으면 구간 끝에만 올라간다).
    반환 {"done": [...], "skipped": [...], "failed": [...]}."""
    run = _Run(slot, client, store, status, alerts, songs, env, checkpoint)
    jobs = due_jobs(slot)

    def publish_melon():
        _write_outputs(run, slot, store, status, songs)
        if checkpoint:
            _push(run, checkpoint, "melon:early_push")

    if "hourly" in jobs:
        run.hourly(publish_melon if checkpoint else None)
    if "reports" in jobs:
        run.attempt("reports", "melon", run.reports, job_key="melon_reports")
    if "hourly" in jobs:
        hour = slot.replace(minute=0, second=0, microsecond=0)
        had_users = store.has_chart_graph(hour)
        run.chart_graph()
        if checkpoint and not had_users and store.has_chart_graph(hour):
            publish_melon()
    if "five" in jobs and slot.hour in FIVE_OFF_HOURS:
        run.res["skipped"] += ["five:dawn", "top_five:dawn"]
    elif "five" in jobs:
        run.attempt("five", "melon", run.five, job_key="melon_five")
        run.attempt("top_five", "melon", run.top_five, job_key="melon_top_five")
    if "daily_check" in jobs:
        run_daily(run)
    if "overseas" in jobs:
        try:
            run_overseas(run)
        except Exception as e:  # 해외차트 오류가 구간을 멈추지 않게
            run.res["failed"].append(f"overseas:{type(e).__name__}")
    _write_outputs(run, slot, store, status, songs)
    # 정각 구간: 정각 차트를 먼저 올린 뒤, 아직 안 바뀐 멜론 TOP100을 다시 확인하고(정각 뒤 50초~3분),
    # 이용자수를 :05 구간보다 먼저 확인한다(4분부터). 새 값을 받을 때마다 바로 올린다.
    if "hourly" in jobs and slot.minute == 0 and checkpoint:
        need_top = not store.has_snapshot("melon_top100", slot)
        need_users = not store.has_chart_graph(slot)
        if need_top or need_users:
            _push(run, checkpoint, "hourly:early_push")
        if need_top and run.top100_early():
            _write_outputs(run, slot, store, status, songs)
            _push(run, checkpoint, "top100:early_push")
        if need_users and run.users_early():
            _write_outputs(run, slot, store, status, songs)
            _push(run, checkpoint, "users:early_push")
    alerts.sync(status.alerts_needed())
    if slot.hour == 4 and slot.minute == 0:
        store.prune(slot.date())
    return run.res
