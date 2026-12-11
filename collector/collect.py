"""5분 구간 하나의 수집 실행: 정각 차트, HOT100 5분 그래프, 곡별 리포트, latest.json."""
import json
import os
from collections import namedtuple
from datetime import datetime, timedelta

from collector.daily import run_daily
from collector.http import BlockedError, CapReached, FetchError, SITE_OF
from collector.latest import build_latest
from collector.select import CHARTS as REPORT_CHARTS, select_report_targets
from collector.songs import RESCENE_ARTIST_ID, best_rank, match_entry, song_by_melon_id
from collector.sources import ParseError, bugs, flo, genie, melon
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
DAWN_HOURS = range(1, 8)  # 01~07시: 정각 차트가 갱신되지 않아도 실패가 아님


def _kst(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=KST) if dt.tzinfo is None else dt.astimezone(KST)


def _short(e: Exception) -> str:
    """상태 기록용 짧은 오류 (클래스 이름 + HTTP 상태). 주소·헤더는 넣지 않는다.

    해석 오류는 원인을 알 수 있게 내용도 남긴다 (우리 쪽 문구 + 공개 차트 값이라 비밀 없음).
    """
    if isinstance(e, ParseError):
        return f"ParseError: {str(e)[:120]}"
    st = getattr(e, "status", None)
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
    def __init__(self, slot, client, store, status, alerts, songs, env=None):
        self.slot, self.client, self.store = slot, client, store
        self.status, self.alerts, self.songs = status, alerts, songs
        self.env = os.environ if env is None else env
        self.res = {"done": [], "skipped": [], "failed": []}
        self.fresh = {"listeners": {}, "prediction": {}, "five": {}, "top3": None}

    def attempt(self, name: str, site: str, fn, job_key: str | None = None) -> bool:
        """fn() 실행. 실패해도 예외를 밖으로 내지 않고 상태·결과에 기록한다.

        해석 실패(ParseError/ValueError)는 사이트 키와 함께 작업 키(job_key)에도 기록한다.
        같은 사이트의 다른 작업 성공이 형식 변경을 가리지 않게 하기 위함이다.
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
            self.res["failed"].append(name)
        except FetchError as e:
            self.status.fail(site, _short(e))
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
    def hourly(self) -> None:
        hour = self.slot.replace(minute=0, second=0, microsecond=0)
        for job in HOURLY_JOBS:
            saved = (self.store.has_hour_graph(hour) if job.platform is None
                     else self.store.has_snapshot(job.name, hour))
            if not saved:
                self.attempt(job.name, SITE_OF(job.url), lambda job=job: self._hourly_one(job, hour),
                             job_key=job.name)

    def _hourly_one(self, job: HourlyJob, hour: datetime) -> None:
        site = SITE_OF(job.url)
        data = job.fetch(self.client, self.slot)
        got = _kst(data["rank_time"])
        if job.platform is None:  # 시간 그래프는 5분마다 갱신되므로 시 단위로 비교
            got = got.replace(minute=0)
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

    # ---- HOT100 5분 그래프 ----
    def five(self) -> None:
        g = melon.parse_five_graph(self.client.get_json(melon.five_graph_url(self.slot.minute)))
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

    # ---- 곡별 리포트 ----
    def reports(self) -> None:
        snaps = {k: self.store.latest_snapshot(k) for k in REPORT_CHARTS}
        top100 = {str(e["song_id"]): e for e in (snaps.get("melon_top100") or {}).get("entries", [])}
        rows = []
        for t in select_report_targets(self.songs, snaps):
            # 매번 can_request를 다시 확인하므로 차단되면 남은 대상은 요청 없이 건너뛴다
            self.attempt(f"reports:{t['song_id']}", "melon", lambda t=t: self._report_one(t, top100, rows),
                         job_key="melon_reports")
        if rows:
            rows.sort(key=lambda r: r["rank"])
            self.store.append_top3(self.slot, rows)
            self.fresh["top3"] = [{"rank": r["rank"], "song_id": r["song_id"], "title": r["title"],
                                   "artist": r["artist"], "listeners": r["listeners"], "time": r["slot"]}
                                  for r in rows]
        self.res["done"].append("reports")

    def _report_day(self, data) -> str:
        """리포트 시각(HH:MM)이 구간 시각보다 늦으면 전날 값이다 (자정 직후)."""
        hh = int(melon.parse_report(data)["recent_time"][:2])
        day = self.slot.date() - timedelta(days=1 if hh > self.slot.hour else 0)
        return day.strftime("%Y.%m.%d")

    def _report_one(self, t: dict, top100: dict, rows: list) -> None:
        data = self.client.get_json(melon.report_url(t["song_id"]))
        r = melon.parse_report(data, day=self._report_day(data))
        self.status.ok("melon")
        self.status.ok("melon_reports")
        self.store.append_report(r, self.slot)
        now = fmt(self.slot)
        pred = r["prediction"]["rank"] if r["prediction"] else None
        key = t.get("key")
        if t["reason"] in ("rescene", "both") and key:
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


def run_slot(slot, client, store, status, alerts, songs, env=None) -> dict:
    """5분 구간 하나 실행. env는 스포티파이 비밀값 주입용(기본 os.environ). 반환 {"done": [...], "skipped": [...], "failed": [...]}."""
    run = _Run(slot, client, store, status, alerts, songs, env)
    jobs = due_jobs(slot)
    if "hourly" in jobs:
        run.hourly()
    if "daily_check" in jobs:
        run_daily(run)
    if "five" in jobs:
        run.attempt("five", "melon", run.five, job_key="melon_five")
    if "reports" in jobs:
        run.attempt("reports", "melon", run.reports, job_key="melon_reports")
    try:
        store.write_latest(build_latest(slot, store, status, songs, run.fresh))
    except Exception:  # latest.json 실패가 알림·정리를 막지 않게
        run.res["failed"].append("latest")
    alerts.sync(status.alerts_needed())
    if slot.hour == 4 and slot.minute == 0:
        store.prune(slot.date())
    return run.res
