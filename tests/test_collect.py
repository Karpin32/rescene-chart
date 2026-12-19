import json
import os
import re
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from collector.alerts import Alerts
from collector.collect import run_slot
from collector.http import CAPS, Client
from collector.collect import PREDICT_BUDGET_SECONDS, PREDICT_RESERVE
from collector.collect import GRAPH_POLLS, GRAPH_POLLS_PER_HOUR, MAX_POLLS_PER_HOUR, POLL_GAP, POLL_RESERVE
from collector.offline import HOURLY, Net, edit_json, fixtures, raw, set_time
from collector.select import CHARTS as REPORT_CHARTS, select_report_targets
from collector.songs import load_songs
from collector.sources import melon
from collector.status import Status
from collector.store import Store
from collector.timeutil import KST


class Clock:
    t = None

    def __call__(self):
        return self.t


class Seq(dict):
    """같은 이름의 응답을 부를 때마다 차례로 돌려준다 (마지막 것은 계속 반복)."""

    def __init__(self, *a):
        super().__init__(*a)
        self.q = {}

    def _next(self, k):
        q = self.q[k]
        return q.pop(0) if len(q) > 1 else q[0]

    def __getitem__(self, k):
        return self._next(k) if k in self.q else super().__getitem__(k)

    def get(self, k, default=None):
        return self._next(k) if k in self.q else super().get(k, default)


def rt_body(hour):
    return edit_json("melon_realtime.json", set_time("2026.12.10", hour))


def report_body(recent):
    def fn(d):
        d["response"]["RECENTTIME"] = recent
    return edit_json("melon_report.json", fn)


def cg_body(hour, day="2026.12.11"):
    return edit_json("melon_chart_graph.json", set_time(day, hour))


def cg_nostats(hour, day="2026.12.11"):
    """정각 그래프는 바뀌었지만 CHARTSTATIC(이용자수 통계)가 비어 있는 응답."""
    def fn(d):
        set_time(day, hour)(d)
        for g in d["response"]["GRAPHDATALIST"]:
            g.pop("CHARTSTATIC", None)
    return edit_json("melon_chart_graph.json", fn)


def cg_users(hour, add, day="2026.12.11"):
    """cg_body와 같되 모든 곡의 이용자 수(CHARTSTATIC의 SUMMCNT)에 add를 더한 응답."""
    def fn(d):
        set_time(day, hour)(d)
        for g in d["response"]["GRAPHDATALIST"]:
            g["CHARTSTATIC"]["SUMMCNT"] += add
    return edit_json("melon_chart_graph.json", fn)


class CollectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.store = Store(self.root)
        self.clock = Clock()
        self.net = Net(Seq(fixtures()))
        self.urls, self.sleeps = [], []
        self.client = Client(os.path.join(self.root, "http_state.json"), transport=self.transport,
                             sleep=self.sleeps.append, clock=self.clock, dev=False)
        self.status = Status(self.store, clock=self.clock)
        self.alerts = Alerts(self.store, None, None, clock=self.clock)
        self.songs = load_songs()
        # 기본 리포트 fixture에는 예측이 없어 다시 받기가 요청 수를 바꾼다. 다시 받기 테스트에서만 켠다.
        p = mock.patch("collector.collect.PREDICT_RETRY_MAX", 0)
        p.start()
        self.addCleanup(p.stop)

    def transport(self, url, headers, timeout, data=None):
        self.urls.append(url)
        return self.net(url, headers, timeout, data=data)

    def run_at(self, h, m, day=10):
        slot = datetime(2026, 12, day, h, m, tzinfo=KST)
        self.clock.t = slot
        return run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs)

    def exists(self, rel):
        return os.path.exists(os.path.join(self.root, *rel.split("/")))

    def read(self, rel, default=None):
        return self.store.read_json(rel, default)

    def site(self, site):
        return self.read("status.json", {}).get(site, {})

    def test_run_slot_live_failure_does_not_stop_alerts(self):
        with mock.patch("collector.live.write_live", side_effect=RuntimeError("boom")), \
                mock.patch.object(self.alerts, "sync") as sync:
            res = self.run_at(22, 0)
        self.assertIn("live", res["failed"])
        sync.assert_called_once()
        self.assertTrue(self.exists("latest.json"))

    def test_run_slot_live_part_failure_named(self):
        with mock.patch("collector.live.build_users", side_effect=RuntimeError("boom")):
            res = self.run_at(22, 0)
        self.assertIn("live:users", res["failed"])
        self.assertTrue(self.exists("live/version.json"))

    def test_run_slot_writes_live_files(self):
        res = self.run_at(22, 0)
        self.assertNotIn("live", res["failed"])
        self.assertTrue(self.exists("live/version.json"))
        self.assertTrue(self.exists("live/top100.json"))

    def test_full_hour_slot_saves_all_hourly_charts(self):
        res = self.run_at(22, 0)
        for c in HOURLY:
            self.assertTrue(self.exists(f"charts/{c}/2026-12-10/22.json"), c)
        self.assertTrue(self.exists("hour_graph/2026-12-10/22.json"))
        self.assertEqual(res["failed"], [])
        self.assertTrue({*HOURLY, "melon_hot100_graph", "five", "reports"} <= set(res["done"]))
        latest = self.read("latest.json")
        self.assertEqual(latest["updated_at"], "2026-12-10T22:00+09:00")
        self.assertEqual(len(latest["songs"]), 27)
        self.assertEqual(latest["songs"]["with"]["ranks"]["melon_top100"],
                         {"rank": 5, "rank_change": latest["songs"]["with"]["ranks"]["melon_top100"]["rank_change"],
                          "time": "2026-12-10T22:00+09:00"})
        self.assertEqual(set(latest["songs"]["with"]["ranks"]), set(HOURLY))
        self.assertIsNone(latest["songs"]["yoyo"]["ranks"]["melon_top100"])
        self.assertEqual(latest["sources"]["melon"]["status"], "ok")
        self.assertEqual(len(latest["platforms"]), 27)
        self.assertEqual(latest["notice"], "멜론·벅스·플로·지니·바이브·애플 뮤직·스포티파이·유튜브(수동 입력)의 데이터이며 "
                                           "각 서비스와 제휴 관계가 아닙니다.")

    def test_hourly_stale_response_retried_then_given_up(self):
        for m in (0, 5, 10):
            res = self.run_at(23, m)
            self.assertIn("melon_top100:pending", res["skipped"])
            self.assertIn("melon_hot100_graph:pending", res["skipped"])
            self.assertEqual(res["failed"], [])
            self.assertIsNone(self.site("melon").get("last_error"))
        res = self.run_at(23, 15)
        self.assertTrue({*HOURLY, "melon_hot100_graph"} <= set(res["failed"]))
        for c in (*HOURLY, "melon_hot100_graph"):  # 지연은 차트 키에 기록
            self.assertEqual(self.site(c)["last_error"], "stale", c)
        for site in ("melon", "bugs", "flo"):  # 사이트 키는 요청 성공 여부만
            self.assertIsNone(self.site(site)["last_error"], site)
        for c in HOURLY:
            self.assertFalse(self.exists(f"charts/{c}/2026-12-10/23.json"), c)
        self.assertFalse(self.exists("hour_graph/2026-12-10/23.json"))

    def test_hourly_no_update_at_dawn_is_not_failure(self):
        self.net.bodies = Seq(fixtures(hour="02:00"))
        self.net.bodies["chart_graph"] = cg_body("03:00", day="2026.12.10")  # 이용자수 그래프는 새벽에도 갱신됨
        for m in (0, 5, 10):
            self.assertEqual(self.run_at(3, m)["failed"], [])
        res = self.run_at(3, 15)
        self.assertEqual(res["failed"], [])
        self.assertIn("melon_top100:no_update", res["done"])
        self.assertIn("bugs_realtime:no_update", res["done"])
        self.assertIsNone(self.site("melon").get("last_error"))
        self.assertFalse(any(k.startswith("source-") for k in self.read("alerts_state.json", {})))
        self.assertFalse(self.exists("charts/melon_top100/2026-12-10/03.json"))
        self.assertIsNone(self.site("melon_top100")["failing_since"])
        self.assertFalse(any(a["open"] for a in self.status.alerts_needed()))

    def test_stale_chart_across_hours_opens_alert(self):
        self.net.bodies = Seq(fixtures(hour="21:00"))
        self.assertIn("melon_top100", self.run_at(22, 15)["failed"])
        for m in (0, 5, 10):  # 다음 시각 pending 동안 5분 그래프는 성공
            res = self.run_at(23, m)
            self.assertIn("five", res["done"])
            self.assertIn("melon_top100:pending", res["skipped"])
        res = self.run_at(23, 15)
        self.assertIn("melon_top100", res["failed"])
        self.assertEqual(self.site("melon_top100")["failing_since"], "2026-12-10T22:15+09:00")
        wanted = {a["key"]: a["open"] for a in self.status.alerts_needed()}
        self.assertTrue(wanted["source-melon_top100"])
        self.assertFalse(wanted["source-melon"])
        self.assertIn("source-melon_top100", self.read("alerts_state.json", {}))
        self.assertIn("melon_top100", self.read("latest.json")["sources"])

    def test_hourly_skips_already_saved(self):
        self.run_at(22, 0)
        self.net.calls.clear()
        res = self.run_at(22, 5)
        self.assertEqual(self.net.calls, ["chart_graph", "five", "top_five"])  # 이용자수 그래프는 :05부터 받는다
        self.assertEqual(res["failed"], [])

    def test_one_source_blocked_others_continue(self):
        self.net.status["bugs"] = 403
        res = self.run_at(22, 0)
        self.assertIn("bugs_realtime", res["failed"])
        self.assertFalse(self.status.can_request("bugs"))
        for c in ("melon_top100", "melon_realtime", "flo_24h"):
            self.assertTrue(self.exists(f"charts/{c}/2026-12-10/22.json"), c)
        self.assertFalse(self.exists("charts/bugs_realtime/2026-12-10/22.json"))
        self.assertEqual(self.read("latest.json")["sources"]["bugs"]["status"], "blocked")
        self.net.calls.clear()
        res = self.run_at(22, 5)
        self.assertNotIn("bugs", self.net.calls)
        self.assertIn("bugs_realtime", res["skipped"])

    def test_fetch_error_recorded_on_job_key_and_alerts_after_30_min(self):
        self.net.status["d100"] = 404  # D100만 계속 404, 다른 멜론 요청은 성공
        for m in (0, 5, 10, 15):
            self.assertIn("melon_hot100_d100", self.run_at(22, m)["failed"])
        rec = self.site("melon_hot100_d100")
        self.assertEqual(rec["failing_since"], "2026-12-10T22:00+09:00")
        self.assertEqual(rec["last_error"], "FetchError 404")
        self.run_at(22, 30)
        wanted = {a["key"]: a["open"] for a in self.status.alerts_needed()}
        self.assertTrue(wanted["source-melon_hot100_d100"])
        self.assertFalse(wanted["source-melon"])
        self.assertIn("source-melon_hot100_d100", self.read("alerts_state.json", {}))

    def test_blocked_error_recorded_on_job_key(self):
        self.net.status["bugs"] = 403
        self.run_at(22, 0)
        self.assertEqual(self.site("bugs_realtime")["last_error"], "BlockedError 403")
        self.assertIsNotNone(self.site("bugs")["blocked_until"])  # 사이트 키는 차단으로
        self.assertIsNone(self.site("bugs_realtime")["blocked_until"])  # 작업 키는 실패로만

    def test_unexpected_error_in_one_job_does_not_stop_others(self):
        self.net.status["bugs"] = RuntimeError("boom")
        res = self.run_at(22, 0)
        self.assertIn("bugs_realtime", res["failed"])
        self.assertEqual(self.site("bugs")["last_error"], "RuntimeError")
        self.assertIn("flo_24h", res["done"])
        self.assertTrue(self.exists("latest.json"))

    def test_reports_written_for_rescene_and_top3(self):
        def pred(d):
            d["response"]["RECENTTIME"] = "22:00"
        self.net.bodies[("report", "603712834")] = edit_json("melon_report_predicted.json", pred)  # With
        res = self.run_at(22, 0)
        self.assertIn("reports", res["done"])
        self.assertEqual(self.net.calls.count("report"), 13)  # 리센느 10곡 + TOP3 3곡
        rep = self.read("reports/603712834/2026-12-10.json")
        self.assertEqual(rep[0]["recent_time"], "2026-12-10T22:00+09:00")
        self.assertEqual(rep[0]["slot"], "2026-12-10T22:00+09:00")
        recs = self.read("songs/with/2026-12.json")
        self.assertIn({"type": "listeners", "time": "2026-12-10T22:00+09:00", "listeners": 2004}, recs)
        self.assertIn({"type": "prediction", "time": "2026-12-10T22:00+09:00", "rank": 1}, recs)
        top3 = self.read("top3/2026-12-10.json")
        self.assertEqual([r["rank"] for r in top3], [1, 2, 3])
        self.assertEqual(top3[0]["song_id"], "602290711")
        self.assertEqual(top3[0]["listeners"], 2953)
        self.assertIsNone(top3[0]["prediction"])
        self.assertEqual(top3[0]["slot"], "2026-12-10T22:00+09:00")
        latest = self.read("latest.json")
        self.assertEqual(latest["songs"]["with"]["listeners"], {"value": 2004, "time": "2026-12-10T22:00+09:00"})
        self.assertEqual(latest["songs"]["with"]["prediction"], {"rank": 1, "time": "2026-12-10T22:00+09:00"})
        self.assertEqual(len(latest["top3"]), 3)
        self.run_at(22, 5)  # 리포트 없는 구간: 이전 값 유지
        latest = self.read("latest.json")
        self.assertEqual(latest["songs"]["with"]["listeners"]["value"], 2004)
        self.assertEqual(len(latest["top3"]), 3)

    def test_report_records_use_response_time_not_slot(self):
        self.run_at(22, 0)

        def pred(d):
            d["response"]["RECENTTIME"] = "22:30"
        self.net.bodies[("report", "603712834")] = edit_json("melon_report_predicted.json", pred)  # With
        self.net.bodies["report"] = report_body("22:30")
        self.run_at(22, 30)
        self.run_at(22, 40)  # :40 구간인데 응답은 아직 :30 기준
        recs = self.read("songs/with/2026-12.json")
        for typ in ("listeners", "prediction"):
            times = [r["time"] for r in recs if r["type"] == typ]
            self.assertEqual(times.count("2026-12-10T22:30+09:00"), 1, typ)
            self.assertNotIn("2026-12-10T22:40+09:00", times, typ)
        top3 = self.read("top3/2026-12-10.json")
        self.assertEqual(len([r for r in top3 if r["slot"] == "2026-12-10T22:30+09:00"]), 3)
        self.assertFalse(any(r["slot"] == "2026-12-10T22:40+09:00" for r in top3))
        latest = self.read("latest.json")
        self.assertEqual(latest["songs"]["with"]["listeners"]["time"], "2026-12-10T22:30+09:00")
        self.assertEqual(latest["songs"]["with"]["prediction"]["time"], "2026-12-10T22:30+09:00")
        self.assertEqual({r["time"] for r in latest["top3"]}, {"2026-12-10T22:30+09:00"})

    def test_report_time_after_midnight_uses_previous_day(self):
        self.net.bodies = Seq(fixtures(day="2026.12.11", hour="00:00"))

        def late(d):
            d["response"]["RECENTTIME"] = "23:50"
        self.net.bodies["report"] = edit_json("melon_report.json", late)
        self.run_at(0, 0, day=11)
        rep = self.read("reports/603712834/2026-12-11.json")
        self.assertEqual(rep[0]["recent_time"], "2026-12-10T23:50+09:00")
        top3 = self.read("top3/2026-12-10.json")  # 전날 기준 값은 전날 파일에
        self.assertEqual({r["slot"] for r in top3}, {"2026-12-10T23:50+09:00"})
        self.assertFalse(self.exists("top3/2026-12-11.json"))

    def test_report_block_stops_further_melon_requests(self):
        self.run_at(22, 0)
        self.net.calls.clear()
        self.net.status["report"] = 429
        res = self.run_at(22, 10)
        self.assertEqual(self.net.calls.count("report"), 1)
        self.assertFalse(self.status.can_request("melon"))
        self.assertTrue(res["failed"])

    def test_unregistered_rescene_song_recorded(self):
        # HOT100 D100 fixture: 목록에 없는 "Magic"(RESCENE 3709231, 604050537)
        self.run_at(22, 0)
        unreg = self.read("latest.json")["unregistered"]
        self.assertEqual([u["song_id"] for u in unreg], ["604050537"])
        self.assertEqual(unreg[0]["first_seen"], "2026-12-10T22:00+09:00")
        self.assertIn("unregistered-604050537", self.read("alerts_state.json", {}))
        self.net.bodies = Seq(fixtures(hour="23:00"))
        self.run_at(23, 0)
        self.assertEqual(self.read("latest.json")["unregistered"], unreg)

    def test_member_solo_not_flagged_unregistered(self):
        # "사랑해볼래, 나" (603959458): 아티스트명 "미나미 of RESCENE", 번호 3709922 (리센느 번호 아님)
        row = next(r for r in json.loads(raw("melon_hot100_d100.json"))["response"]["SONGLIST"]
                   if r["SONGID"] == "603959458")
        self.assertNotIn("3709231", [a["ARTISTID"] for a in row["ARTISTLIST"]])
        self.run_at(22, 0)
        self.assertNotIn("603959458", [u["song_id"] for u in self.read("unregistered.json", [])])
        self.assertNotIn("unregistered-603959458", self.read("alerts_state.json", {}))

    def test_bugs_rescene_name_flagged_despite_other_artist_ids(self):
        html = self.net.bodies["bugs"]
        i = html.index(b'trackId="33972776"')  # 벅스 아티스트 번호 14619367 (리센느 멜론 번호 아님)
        j = html.index(b"</tr>", i)
        row = re.sub(rb'(<p class="title"[^>]*>.*?<a\b[^>]*>).*?(</a>)', lambda m: m[1] + b"Unknown Song" + m[2],
                     html[i:j], count=1, flags=re.S)
        row = re.sub(rb'(<p class="artist">.*?<a\b[^>]*>).*?(</a>)',
                     lambda m: m[1] + "RESCENE (리센느)".encode() + m[2], row, count=1, flags=re.S)
        self.net.bodies["bugs"] = html[:i] + row + html[j:]
        self.run_at(22, 0)
        self.assertIn("33972776", [u["song_id"] for u in self.read("unregistered.json", [])])
        self.assertIn("unregistered-33972776", self.read("alerts_state.json", {}))

    def test_five_parse_failure_alerts_despite_other_melon_success(self):
        self.net.bodies["five"] = b'{"response": {}}'
        for m in range(0, 40, 5):
            res = self.run_at(22, m)
            self.assertIn("five", res["failed"])
        self.assertTrue(self.exists("charts/melon_top100/2026-12-10/22.json"))
        self.assertIsNone(self.site("melon_reports")["last_error"])
        self.assertEqual(self.site("melon_five")["failing_since"], "2026-12-10T22:00+09:00")
        wanted = {a["key"]: a["open"] for a in self.status.alerts_needed()}
        self.assertTrue(wanted["source-melon_five"])
        self.assertFalse(wanted["source-melon"])

    def test_rank_five_records_and_discovered_ids(self):
        def yoyo(d):
            rows = d["response"]["CHARTLIST"]
            for i, sid in ((9, "37348528"), (39, "37264967")):
                rows[i].update(SONGID=sid, SONGNAME="YoYo",
                               ARTISTLIST=[{"ARTISTID": "3709231", "ARTISTNAME": "RESCENE (리센느)"}])

        def lucky(d):
            t = d["data"]["trackList"][4]
            t.update(id=12345, name="Lucky you")
            t["representationArtist"] = {"id": 1, "name": "RESCENE (리센느)", "type": "ARTIST"}
            t["artistList"] = [{"id": 1, "name": "RESCENE (리센느)", "type": "ARTIST"}]

        def five(d):
            d["response"]["GRAPHDATALIST"][1]["SONGID"] = "603712834"
        flo_d = json.loads(self.net.bodies["flo"].decode("utf-8"))
        lucky(flo_d)
        self.net.bodies.update(
            realtime=edit_json("melon_realtime.json", lambda d: (set_time("2026.12.10", "22:00")(d), yoyo(d))),
            flo=json.dumps(flo_d, ensure_ascii=False).encode("utf-8"),
            five=edit_json("melon_five.json", five))
        for s in self.songs:  # 등록 번호가 비어 있을 때 발견 기록을 보려고 비움
            if s["key"] in ("with", "lucky-you"):
                s["bugs_ids"], s["flo_ids"] = [], []
        self.run_at(22, 0)
        ranks = [r for r in self.read("songs/yoyo/2026-12.json") if r["type"] == "rank"]
        self.assertEqual(ranks, [{"type": "rank", "time": "2026-12-10T22:00+09:00", "chart": "melon_realtime",
                                  "rank": 10, "rank_change": ranks[0]["rank_change"]}])
        lr = self.read("songs/lucky-you/2026-12.json")
        self.assertEqual([(r["chart"], r["rank"]) for r in lr], [("flo_24h", 5)])
        disc = self.read("discovered_ids.json")
        self.assertEqual(disc["lucky-you"], {"bugs": [], "flo": ["12345"]})
        self.assertEqual(disc["with"]["bugs"], ["6514886"])
        self.assertIn({"type": "five", "time": "2026-12-10T22:05+09:00", "score": mock.ANY, "rank": 2},
                      self.read("songs/with/2026-12.json"))
        latest = self.read("latest.json")
        self.assertEqual(latest["songs"]["yoyo"]["ranks"]["melon_realtime"]["rank"], 10)
        self.assertEqual(latest["songs"]["with"]["five"]["rank"], 2)

    def test_failed_slot_writes_no_values(self):
        self.net.bodies["five"] = b'{"response": {}}'
        res = self.run_at(22, 5)
        self.assertIn("five", res["failed"])
        five = self.read("five/2026-12-10.json", [])
        self.assertFalse(any(g.get("rank_time") == "2026-12-10T22:05+09:00" for g in five))
        self.assertIsNone(self.read("latest.json")["songs"]["with"]["five"])

    def test_prune_runs_once_a_day_at_4(self):
        with mock.patch.object(self.store, "prune") as prune:
            self.run_at(4, 5)
            prune.assert_not_called()
            self.run_at(4, 0)
            prune.assert_called_once_with(date(2026, 12, 10))

    # ---- 정각·예측 빠른 반영 (같은 구간 안 재확인) ----
    def test_hourly_polls_until_melon_updates(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00"), rt_body("21:00"), rt_body("22:00")]
        res = self.run_at(22, 0)
        self.assertEqual(self.net.calls.count("realtime"), 3)
        self.assertEqual(self.sleeps.count(POLL_GAP), 2)
        for n in ("top100", "d100", "hourgraph"):
            self.assertEqual(self.net.calls.count(n), 1, n)
        for c in HOURLY:
            self.assertTrue(self.exists(f"charts/{c}/2026-12-10/22.json"), c)
        self.assertTrue(self.exists("hour_graph/2026-12-10/22.json"))
        self.assertEqual(res["failed"], [])
        # 갱신 시점 기록: 실시간은 이전 값 2번 뒤 새 값, 나머지는 처음부터 새 값
        tm = {r["item"]: r for r in self.read("timing/2026-12.json")}
        self.assertEqual(tm["melon_realtime"]["stale_checks"], 2)
        self.assertIsNotNone(tm["melon_realtime"]["last_stale"])
        self.assertEqual(tm["melon_realtime"]["target"], "2026-12-10T22:00+09:00")
        self.assertEqual(tm["melon_top100"]["stale_checks"], 0)

    def test_hourly_poll_gives_up_after_limit(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00")]
        res = self.run_at(22, 0)
        self.assertEqual(self.net.calls.count("realtime"), 9)
        self.assertEqual(self.sleeps.count(POLL_GAP), 8)
        for n in ("top100", "d100", "hourgraph"):
            self.assertEqual(self.net.calls.count(n), 0, n)
        for n in ("melon_top100", "melon_realtime", "melon_hot100_d100", "melon_hot100_graph"):
            self.assertIn(f"{n}:pending", res["skipped"])
        for n in ("bugs", "flo", "genie"):
            self.assertEqual(self.net.calls.count(n), 1, n)
        self.assertEqual(res["failed"], [])
        self.assertFalse(self.exists("charts/melon_realtime/2026-12-10/22.json"))

    def test_hourly_no_poll_at_dawn(self):
        self.net.bodies = Seq(fixtures(hour="02:00"))
        self.run_at(3, 0)
        self.assertEqual(self.net.calls.count("realtime"), 1)
        self.assertNotIn(POLL_GAP, self.sleeps)

    def test_hourly_no_poll_when_budget_low(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00")]
        with open(os.path.join(self.root, "http_state.json"), "w", encoding="utf-8") as f:
            json.dump({"melon": {"hour": "2026-12-10T22", "count": CAPS["melon"] - POLL_RESERVE + 1}}, f)
        self.run_at(22, 0)
        self.assertEqual(self.net.calls.count("realtime"), 1)
        self.assertNotIn(POLL_GAP, self.sleeps)

    def test_hourly_no_poll_after_give_up_minute(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00")]
        res = self.run_at(22, 15)
        self.assertEqual(self.net.calls.count("realtime"), 1)
        self.assertNotIn(POLL_GAP, self.sleeps)
        for n in ("top100", "d100", "hourgraph"):
            self.assertEqual(self.net.calls.count(n), 1, n)
        self.assertIn("melon_realtime", res["failed"])

    def set_polls(self, count, hour="2026-12-10T22"):
        with open(os.path.join(self.root, "http_state.json"), "w", encoding="utf-8") as f:
            json.dump({"_polls": {"hour": hour, "count": count}}, f)

    def test_polls_counted_in_http_state(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00")]
        self.run_at(22, 0)
        self.assertEqual(self.client.polls_this_hour(), 8)
        with open(os.path.join(self.root, "http_state.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["_polls"], {"hour": "2026-12-10T22", "count": 8})

    def test_no_poll_when_hourly_poll_cap_reached(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00")]
        self.set_polls(MAX_POLLS_PER_HOUR)
        self.run_at(22, 0)
        self.assertEqual(self.net.calls.count("realtime"), 1)
        self.assertNotIn(POLL_GAP, self.sleeps)

    def test_poll_cap_stops_midway_and_resets_next_hour(self):
        self.net.bodies.q["realtime"] = [rt_body("21:00")]
        self.set_polls(MAX_POLLS_PER_HOUR - 2)
        self.run_at(22, 0)
        self.assertEqual(self.net.calls.count("realtime"), 3)  # 재확인 2회만
        self.assertEqual(self.client.polls_this_hour(), MAX_POLLS_PER_HOUR)
        self.set_polls(MAX_POLLS_PER_HOUR, hour="2026-12-10T21")  # 지난 시간 기록은 세지 않음
        self.clock.t = datetime(2026, 12, 10, 22, 5, tzinfo=KST)
        self.assertEqual(self.client.polls_this_hour(), 0)

    def test_report_no_poll_when_poll_cap_reached(self):
        self.run_at(22, 0)
        first = self._first_report_target()
        self.net.bodies.q[("report", first)] = [report_body("22:20")]
        self.set_polls(MAX_POLLS_PER_HOUR)
        self.urls.clear()
        self.sleeps.clear()
        self.run_at(22, 30)
        reports = [u for u in self.urls if "chartReport" in u]
        self.assertEqual(sum(u.endswith(f"songId={first}") for u in reports), 1)
        self.assertNotIn(POLL_GAP, self.sleeps)

    def test_report_no_poll_at_dawn(self):
        self.net.bodies = Seq(fixtures(hour="03:00"))
        self.net.bodies["report"] = report_body("02:50")
        self.run_at(3, 0)
        self.assertNotIn(POLL_GAP, self.sleeps)
        self.assertEqual(self.net.calls.count("report"), 13)

    def _first_report_target(self):
        snaps = {k: self.store.latest_snapshot(k) for k in REPORT_CHARTS}
        return select_report_targets(self.songs, snaps)[0]["song_id"]

    def test_reports_poll_first_target_until_fresh(self):
        self.run_at(22, 0)
        first = self._first_report_target()
        self.net.bodies.q[("report", first)] = [report_body("22:10"), report_body("22:20")]
        self.net.bodies["report"] = report_body("22:20")
        self.urls.clear()
        self.sleeps.clear()
        self.run_at(22, 20)
        reports = [u for u in self.urls if "chartReport" in u]
        self.assertEqual(sum(u.endswith(f"songId={first}") for u in reports), 2)
        self.assertEqual(len(reports), 14)  # 첫 곡 2회 + 나머지 12곡 1회
        self.assertEqual(self.sleeps.count(POLL_GAP), 1)
        rep = self.read(f"reports/{first}/2026-12-10.json")
        self.assertEqual(rep[-1]["recent_time"], "2026-12-10T22:20+09:00")
        self.assertEqual(len([r for r in rep if r["slot"] == "2026-12-10T22:20+09:00"]), 1)
        tm = [r for r in self.read("timing/2026-12.json") if r["item"] == "melon_report"]
        self.assertEqual([(r["target"], r["stale_checks"]) for r in tm][-1], ("2026-12-10T22:20+09:00", 1))

    def test_reports_poll_limit(self):
        self.run_at(22, 0)
        first = self._first_report_target()
        self.net.bodies.q[("report", first)] = [report_body("22:10")]
        self.net.bodies["report"] = report_body("22:20")
        self.urls.clear()
        self.sleeps.clear()
        self.run_at(22, 20)
        reports = [u for u in self.urls if "chartReport" in u]
        self.assertEqual(sum(u.endswith(f"songId={first}") for u in reports), 5)
        self.assertEqual(len(reports), 17)
        self.assertEqual(self.sleeps.count(POLL_GAP), 4)
        rep = self.read(f"reports/{first}/2026-12-10.json")
        self.assertEqual(rep[-1]["recent_time"], "2026-12-10T22:10+09:00")  # 횟수를 다 써도 받은 값 저장

    # ---- 30·40·50분 TOP100 100곡 ----
    def predict_setup(self, n=5, hour="18:30", rank_time="2026-12-11T18:00+09:00"):
        """TOP100 순위표가 n곡짜리(리센느 곡 없음)이고, 5분 그래프 등은 기본 fixture인 :30 구간 준비."""
        self.net.bodies = Seq(fixtures("2026.12.11", hour))
        ents = [{"rank": i + 1, "song_id": str(900000 + i + 1), "title": f"t{i + 1}", "artist": "other",
                 "artist_ids": [], "rank_change": None, "is_new": False} for i in range(n)]
        self.store.save_snapshot({"chart": "melon_top100", "rank_time": rank_time, "entries": ents})
        self.net.bodies["report"] = report_body(hour)
        self.urls.clear()

    def report_urls(self):
        return [u for u in self.urls if "chartReport" in u]

    def test_predict_batch_full_at_30(self):
        self.predict_setup(5)

        def pred(d):
            d["response"]["RECENTTIME"] = "18:30"
        self.net.bodies[("report", "900004")] = edit_json("melon_report_predicted.json", pred)
        res = self.run_at(18, 30, day=11)
        self.assertEqual(len(self.report_urls()), 5)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertTrue(doc["complete"])
        self.assertEqual(doc["mode"], "full")
        self.assertEqual(doc["requested"], 5)
        self.assertEqual((doc["targets"], doc["failed"]), (5, 0))
        self.assertEqual(doc["top100_time"], "2026-12-11T18:00+09:00")
        self.assertEqual(doc["slot"], "2026-12-11T18:30+09:00")
        self.assertEqual(doc["recent_time"], "2026-12-11T18:30+09:00")
        self.assertEqual([r["rank"] for r in doc["rows"]], [1, 2, 3, 4, 5])
        self.assertEqual([r["song_id"] for r in doc["rows"]], [str(900001 + i) for i in range(5)])
        for r in doc["rows"]:
            self.assertIsNotNone(r["listeners"])
            self.assertEqual(r["recent_time"], "2026-12-11T18:30+09:00")
        self.assertIsNotNone(doc["rows"][3]["prediction"])
        self.assertIsNone(doc["rows"][0]["prediction"])
        for i in (1, 2, 3):  # TOP3는 기존대로 reports에도 남는다
            self.assertTrue(self.exists(f"reports/{900000 + i}/2026-12-11.json"))
        for i in (4, 5):  # 나머지 TOP100 곡은 곡별 파일을 만들지 않는다
            self.assertFalse(self.exists(f"reports/{900000 + i}/2026-12-11.json"))
        self.assertEqual(len(self.read("top3/2026-12-11.json")), 3)  # TOP3 처리는 그대로
        self.assertIn("reports", res["done"])

    def test_predict_no_prediction_row_kept(self):
        self.predict_setup(2)
        self.run_at(18, 30, day=11)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertEqual(len(doc["rows"]), 2)
        self.assertIsNone(doc["rows"][1]["prediction"])
        self.assertIsNotNone(doc["rows"][1]["listeners"])

    def _advance_per_report(self, seconds):
        base = self.client.transport

        def tick(url, headers, timeout, data=None):
            out = base(url, headers, timeout, data=data)
            if "chartReport" in url:
                self.clock.t = self.clock.t + timedelta(seconds=seconds)
            return out
        self.client.transport = tick

    def test_predict_budget_stops_batch(self):
        self.predict_setup(10)
        self._advance_per_report(60)
        self.run_at(18, 30, day=11)
        self.assertEqual(len(self.report_urls()), 4)  # 0, 60, 120, 180초에 요청; 240초에는 멈춤
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertFalse(doc["complete"])
        self.assertEqual(doc["requested"], 4)
        self.assertEqual(len(doc["rows"]), 4)
        self.assertGreaterEqual(PREDICT_BUDGET_SECONDS, 200)

    def test_predict_reserve_stops_batch(self):
        self.predict_setup(10)
        with open(os.path.join(self.root, "http_state.json"), "w", encoding="utf-8") as f:
            json.dump({"melon": {"hour": "2026-12-11T18", "count": CAPS["melon"] - PREDICT_RESERVE - 2}}, f)
        self.run_at(18, 30, day=11)
        # 남은 한도 22 → 5분 그래프보다 앞서 리포트가 한도를 쓴다. 남은 한도가 20 미만이 되는 시점에 멈춘다
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertFalse(doc["complete"])
        self.assertEqual(doc["requested"], 3)  # 22 → 21 → 20 → 19(<20)
        self.assertEqual(len(self.report_urls()), 3)

    def test_predict_block_stops_batch(self):
        self.predict_setup(10)
        self.net.status["report"] = 429
        self.run_at(18, 30, day=11)
        self.assertEqual(len(self.report_urls()), 1)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertFalse(doc["complete"])
        self.assertEqual(doc["rows"], [])

    def test_predict_parse_failure_drops_only_that_row(self):
        self.predict_setup(4)
        self.net.bodies[("report", "900002")] = b'{"response": {"RESULTCODE": "9"}}'
        self.run_at(18, 30, day=11)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertTrue(doc["complete"])
        self.assertEqual((doc["targets"], doc["failed"]), (4, 1))
        self.assertEqual([r["rank"] for r in doc["rows"]], [1, 3, 4])

    def test_predict_saves_midway_every_20_rows(self):
        self.predict_setup(45)
        saved = []
        orig = self.store.save_predict
        self.store.save_predict = lambda slot, doc: (saved.append((doc["complete"], len(doc["rows"]))),
                                                      orig(slot, doc))[1]
        self.run_at(18, 30, day=11)
        self.assertEqual(saved, [(False, 20), (False, 40), (True, 45)])

    def _predicted_body(self, recent="18:30"):
        def pred(d):
            d["response"]["RECENTTIME"] = recent
        return edit_json("melon_report_predicted.json", pred)

    def test_predict_retries_missing_prediction_once(self):
        """멜론이 갱신 직후 예측 칸 없이 준 곡은 배치 끝에 한 번 더 받아 채운다."""
        self.predict_setup(5)
        for i in (1, 3, 4, 5):
            self.net.bodies[("report", str(900000 + i))] = self._predicted_body()
        # 2위 곡: 처음엔 예측 없음, 다시 받으면 예측 있음
        self.net.bodies.q[("report", "900002")] = [report_body("18:30"), self._predicted_body()]
        with mock.patch("collector.collect.PREDICT_RETRY_MAX", 10):
            self.run_at(18, 30, day=11)
        urls = self.report_urls()
        self.assertEqual(sum(u.endswith("songId=900002") for u in urls), 2)
        self.assertEqual(len(urls), 6)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertEqual([r["song_id"] for r in doc["rows"]], [str(900001 + i) for i in range(5)])
        self.assertTrue(all(r["prediction"] is not None for r in doc["rows"]))
        self.assertEqual(doc["failed"], 0)

    def test_predict_retry_capped(self):
        self.predict_setup(5)  # 모든 곡 예측 없음
        with mock.patch("collector.collect.PREDICT_RETRY_MAX", 2):
            self.run_at(18, 30, day=11)
        self.assertEqual(len(self.report_urls()), 5 + 2)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertTrue(doc["complete"])
        self.assertEqual(len(doc["rows"]), 5)

    def test_predict_pushes_early_at_10_and_30_rows(self):
        self.predict_setup(45)
        pushed = []
        slot = datetime(2026, 12, 11, 18, 30, tzinfo=KST)
        self.clock.t = slot

        def early():
            doc = self.read("live/predict.json")
            pushed.append((len(self.read("predict/2026-12-11/18-30.json")["rows"]), doc is not None))
        run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs, checkpoint=early)
        self.assertEqual(pushed, [(10, True), (30, True)])
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertTrue(doc["complete"])
        self.assertEqual(len(doc["rows"]), 45)

    def test_predict_early_push_failure_does_not_stop_batch(self):
        self.predict_setup(35)
        slot = datetime(2026, 12, 11, 18, 30, tzinfo=KST)
        self.clock.t = slot

        def boom():
            raise RuntimeError("push")
        res = run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs, checkpoint=boom)
        self.assertIn("predict:early_push", res["failed"])
        self.assertEqual(len(self.read("predict/2026-12-11/18-30.json")["rows"]), 35)

    def test_predict_publishes_rescene_then_actual_top30(self):
        self.predict_setup(45)
        snap = self.store.latest_snapshot("melon_top100")
        song = next(s for s in self.songs if s["key"] == "with")
        snap["entries"][39].update(song_id=song["melon_ids"][0], title=song["title"], artist="RESCENE")
        self.store.write_json("charts/melon_top100/2026-12-11/18.json", snap)
        slot = datetime(2026, 12, 11, 18, 30, tzinfo=KST)
        self.clock.t = slot
        published = []

        def early():
            doc = self.read("predict/2026-12-11/18-30.json")
            published.append((doc["stage"], {row["rank"] for row in doc["rows"]}))

        run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs, checkpoint=early)
        self.assertEqual(published, [(1, {40}), (2, set(range(1, 31)) | {40})])
        self.assertEqual(self.read("predict/2026-12-11/18-30.json")["stage"], 3)

    # ---- 차단 뒤 축소 모드 ----
    def _block_on_report(self, n):
        """리포트 n번째 요청부터 403."""
        calls = {"n": 0}

        class St(dict):
            def get(s, k, default=None):
                if k != "report":
                    return 200
                calls["n"] += 1
                return 403 if calls["n"] >= n else 200
        self.net.status = St()

    def _mode(self, h, m, day=11):
        from collector.collect import _Run
        slot = datetime(2026, 12, day, h, m, tzinfo=KST)
        run = _Run(slot, self.client, self.store, self.status, self.alerts, self.songs)
        return run._predict_mode(slot)

    def test_block_mid_batch_saves_partial_and_reduces(self):
        self.predict_setup(10)
        self._block_on_report(3)
        self.run_at(18, 30, day=11)
        self.assertEqual(len(self.report_urls()), 3)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertFalse(doc["complete"])
        self.assertEqual(len(doc["rows"]), 2)
        st = self.read("predict_state.json")
        self.assertEqual(len(st["blocked_at"]), 1)
        self.assertEqual(self._mode(19, 0), "reduced")

    def test_no_block_leaves_no_state(self):
        self.predict_setup(3)
        self.run_at(18, 30, day=11)
        self.assertFalse(self.exists("predict_state.json"))

    def test_mode_reduced_window(self):
        b = datetime(2026, 12, 11, 10, 0, tzinfo=KST)
        self.store.write_json("predict_state.json", {"blocked_at": [b.isoformat(timespec="minutes")],
                                                     "reduced_until": None})
        self.assertEqual(self._mode(11, 30), "reduced")  # +90분
        self.assertEqual(self._mode(12, 1), "full")      # +121분

    def test_second_block_same_day_reduced_until_midnight(self):
        self.store.write_json("predict_state.json", {"blocked_at": ["2026-12-11T10:00+09:00",
                                                                    "2026-12-11T13:00+09:00"],
                                                     "reduced_until": None})
        self.assertEqual(self._mode(23, 50), "reduced")
        self.assertEqual(self._mode(0, 30, day=12), "full")

    def test_reduced_mode_limits_to_30(self):
        self.predict_setup(50)
        self.store.write_json("predict_state.json", {"blocked_at": ["2026-12-11T18:00+09:00"],
                                                     "reduced_until": None})
        self.run_at(18, 30, day=11)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertEqual(doc["mode"], "reduced")
        self.assertEqual(len(self.report_urls()), 30 + 0)
        self.assertTrue(doc["complete"])
        self.assertEqual(max(r["rank"] for r in doc["rows"]), 30)

    def test_block_outside_batch_turns_on_reduced(self):
        self.predict_setup(5, hour="18:20")
        self.net.status["report"] = 403
        res = self.run_at(18, 20, day=11)  # 배치가 아닌 :20 리포트에서 차단
        self.assertIn("reports:900001", res["failed"])
        self.assertEqual(len(self.read("predict_state.json")["blocked_at"]), 1)
        self.assertEqual(self._mode(18, 30), "reduced")

    def test_other_site_block_does_not_turn_on_reduced(self):
        self.predict_setup(5, hour="18:20")
        self.net.status["bugs"] = 403
        self.run_at(18, 20, day=11)
        self.assertFalse(self.exists("predict_state.json"))

    def test_single_block_window_crosses_midnight(self):
        self.store.write_json("predict_state.json", {"blocked_at": ["2026-12-11T23:30+09:00"]})
        self.assertEqual(self._mode(0, 30, day=12), "reduced")
        self.assertEqual(self._mode(1, 20, day=12), "reduced")
        self.assertEqual(self._mode(1, 31, day=12), "full")

    def test_state_not_dict_is_empty(self):
        self.store.write_json("predict_state.json", ["x"])
        self.assertEqual(self._mode(18, 30), "full")
        self.predict_setup(3)
        self._block_on_report(1)
        self.run_at(18, 30, day=11)
        self.assertEqual(len(self.read("predict_state.json")["blocked_at"]), 1)

    def test_bad_blocked_at_items_skipped(self):
        bad = ["garbage", None, 5, "2026-12-11T10:00+09:00"]
        self.store.write_json("predict_state.json", {"blocked_at": bad})
        self.assertEqual(self._mode(10, 30), "reduced")
        self.assertEqual(self._mode(13, 0), "full")
        self.predict_setup(3, hour="18:20")
        self.net.status["report"] = 403
        self.run_at(18, 20, day=11)
        kept = self.read("predict_state.json")["blocked_at"]
        self.assertEqual(kept, ["2026-12-11T10:00+09:00", "2026-12-11T18:20+09:00"])
        self.assertNotIn("reduced_until", self.read("predict_state.json"))

    def test_predict_state_write_failure_is_reported(self):
        self.predict_setup(3, hour="18:20")
        self.net.status["report"] = 403
        orig = self.store.write_json

        def write(rel, data):
            if rel == "predict_state.json":
                raise OSError("disk")
            return orig(rel, data)
        self.store.write_json = write
        res = self.run_at(18, 20, day=11)
        self.assertIn("predict_state", res["failed"])
        self.assertIn("reports", res["done"])  # 수집은 계속

    def test_stale_top100_is_not_appended(self):
        self.predict_setup(6, rank_time="2026-12-11T15:00+09:00")  # 3시간 전 순위표
        self.run_at(18, 30, day=11)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertEqual(len(self.report_urls()), 3)  # 리센느 없음 + TOP3만
        self.assertEqual(doc["targets"], 3)
        self.assertIsNone(doc["top100_time"])

    def test_top100_two_hours_old_is_still_used(self):
        self.predict_setup(6, rank_time="2026-12-11T16:00+09:00")
        self.run_at(18, 30, day=11)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertEqual(doc["targets"], 6)
        self.assertEqual(doc["top100_time"], "2026-12-11T16:00+09:00")

    def test_top100_rescene_song_beyond_cap_recorded_to_song_file(self):
        self.predict_setup(3)
        import collector.collect as cm
        rows = [{"song_id": "900001", "key": "with", "reason": "top100"}]
        with mock.patch.object(cm, "select_predict_targets", lambda *a, **k: rows):
            res = self.run_at(18, 30, day=11)
        recs = self.read("songs/with/2026-12.json")
        self.assertIn("listeners", [r["type"] for r in recs])
        self.assertFalse(self.exists("reports/900001/2026-12-11.json"))  # append_report는 부르지 않는다
        self.assertEqual(res["failed"], [])

    def test_first_song_polled_in_batch(self):
        self.predict_setup(5)
        self.net.bodies.q[("report", "900001")] = [report_body("18:20"), report_body("18:30")]
        self.run_at(18, 30, day=11)
        urls = self.report_urls()
        self.assertEqual(sum(u.endswith("songId=900001") for u in urls), 2)
        self.assertEqual(len(urls), 6)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertEqual(doc["requested"], 6)  # 대상 5 + 재확인 1
        self.assertEqual(doc["recent_time"], "2026-12-11T18:30+09:00")
        self.assertEqual(self.sleeps.count(POLL_GAP), 1)

    def test_cap_reached_stops_batch_without_more_requests(self):
        self.predict_setup(10)
        from collector.http import CapReached
        orig = self.client.get_json
        seen = {"n": 0}

        def get_json(url, *a, **k):
            if "chartReport" in url:
                seen["n"] += 1
                if seen["n"] > 2:
                    raise CapReached()
            return orig(url, *a, **k)
        self.client.get_json = get_json
        self.run_at(18, 30, day=11)
        self.assertEqual(seen["n"], 3)  # 세 번째 시도에서 멈추고 더 요청하지 않음
        self.assertEqual(len(self.report_urls()), 2)
        doc = self.read("predict/2026-12-11/18-30.json")
        self.assertFalse(doc["complete"])
        self.assertEqual(len(doc["rows"]), 2)

    def test_reports_at_20_unchanged(self):
        self.predict_setup(5, hour="18:20")
        self.run_at(18, 20, day=11)  # :20은 기존 동작
        self.assertEqual(len(self.report_urls()), 3)  # TOP3만
        self.assertFalse(self.exists("predict/2026-12-11/18-20.json"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "predict")))

    def test_predict_runs_at_40_and_50(self):
        self.predict_setup(3, hour="18:40")
        self.run_at(18, 40, day=11)
        self.assertTrue(self.exists("predict/2026-12-11/18-40.json"))
        self.net.bodies["report"] = report_body("18:50")
        self.run_at(18, 50, day=11)
        self.assertTrue(self.exists("predict/2026-12-11/18-50.json"))

    # ---- 1~3위 이용자수 그래프 ----
    def graph_slot_bodies(self):
        """18시 구간용: 다른 차트는 18시 값이라 재확인 없이 지나가고, 그래프 응답은 각 테스트가 정한다."""
        self.net.bodies = Seq(fixtures("2026.12.11", "18:00"))

    def test_chart_graph_saved_at_05_slot(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00"), cg_body("18:00")]
        res = self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 2)
        self.assertEqual(self.sleeps.count(POLL_GAP), 1)
        self.assertTrue(self.exists("users/2026-12-11/18.json"))
        self.assertIn("melon_chart_graph", res["done"])
        self.assertIsNone(self.site("melon_chart_graph").get("last_error"))
        tm = {r["item"]: r for r in self.read("timing/2026-12.json")}
        self.assertEqual(tm["melon_chart_graph"]["stale_checks"], 1)

    def test_chart_graph_incomplete_keeps_polling(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_nostats("18:00"), cg_body("18:00")]
        res = self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 2)
        saved = self.read("users/2026-12-11/18.json")
        self.assertTrue(all(x["users"] is not None for x in saved["songs"]))
        self.assertIn("melon_chart_graph", res["done"])
        self.assertNotIn("melon_chart_graph:nostats", res["skipped"])

    def test_chart_graph_incomplete_saved_and_retried_next_slot(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_nostats("18:00")]
        self.set_polls(MAX_POLLS_PER_HOUR, hour="2026-12-11T18")
        res = self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 1)
        self.assertIn("melon_chart_graph:nostats", res["skipped"])
        self.assertNotIn("melon_chart_graph", res["done"])
        self.assertNotIn("melon_chart_graph", res["failed"])
        self.assertTrue(self.exists("users/2026-12-11/18.json"))
        self.assertTrue(all(x["users"] is None for x in self.read("users/2026-12-11/18.json")["songs"]))
        self.assertFalse(self.store.has_chart_graph(datetime(2026, 12, 11, 18, 0, tzinfo=KST)))
        self.net.bodies.q["chart_graph"] = [cg_body("18:00")]
        self.set_polls(0, hour="2026-12-11T18")
        res = self.run_at(18, 10, day=11)
        self.assertIn("melon_chart_graph", res["done"])
        self.assertTrue(all(x["users"] is not None for x in self.read("users/2026-12-11/18.json")["songs"]))
        self.assertTrue(self.store.has_chart_graph(datetime(2026, 12, 11, 18, 0, tzinfo=KST)))

    def test_chart_graph_skipped_before_05(self):
        self.graph_slot_bodies()
        res = self.run_at(18, 0, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 0)
        self.assertFalse(self.exists("users/2026-12-11/18.json"))
        self.assertIn("melon_chart_graph:early", res["skipped"])
        self.assertNotIn("melon_chart_graph:pending", res["skipped"])

    def _run_00_with_push(self):
        pushed = []
        slot = datetime(2026, 12, 11, 18, 0, tzinfo=KST)
        self.clock.t = slot
        res = run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs,
                       checkpoint=lambda: pushed.append(self.exists("users/2026-12-11/18.json")))
        return res, pushed

    def test_users_checked_early_from_3_minutes_50_seconds(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00"), cg_body("18:00")]
        res, pushed = self._run_00_with_push()
        self.assertEqual(pushed, [False, False, True])  # 초기 차트와 나머지 자료, 이용자수 공개
        self.assertEqual(self.net.calls.count("chart_graph"), 2)
        self.assertIn(230.0, self.sleeps)  # 정각 + 3분 50초까지
        self.assertIn(10.0, self.sleeps)   # 다음 확인은 4분경
        self.assertTrue(self.exists("users/2026-12-11/18.json"))
        self.assertIn("melon_chart_graph", res["done"])
        self.assertIsNotNone(self.read("live/users.json"))

    def test_top100_rechecked_in_00_slot_until_updated(self):
        self.graph_slot_bodies()
        old = fixtures("2026.12.11", "17:00")["top100"]
        new = fixtures("2026.12.11", "18:00")["top100"]
        self.net.bodies.q["top100"] = [old, old, new]  # 정각 첫 확인·25초는 이전, 40초에 바뀜
        res, pushed = self._run_00_with_push()
        self.assertEqual(self.net.calls.count("top100"), 3)
        self.assertIn(25.0, self.sleeps)
        self.assertTrue(self.exists("charts/melon_top100/2026-12-11/18.json"))
        self.assertIn("melon_top100", res["done"])
        self.assertEqual(len(pushed), 4)  # 멜론, 초기 자료, TOP100 갱신, 이용자수 공개
        tm = {r["item"]: r for r in self.read("timing/2026-12.json")}
        self.assertEqual(tm["melon_top100"]["stale_checks"], 2)

    def test_top100_recheck_gives_up_after_6(self):
        self.graph_slot_bodies()
        self.net.bodies.q["top100"] = [fixtures("2026.12.11", "17:00")["top100"]]
        res, _ = self._run_00_with_push()
        self.assertEqual(self.net.calls.count("top100"), 1 + 6)
        self.assertFalse(self.exists("charts/melon_top100/2026-12-11/18.json"))
        self.assertNotIn("melon_top100", res["failed"])

    def test_top100_not_rechecked_when_already_updated(self):
        self.graph_slot_bodies()
        self._run_00_with_push()
        self.assertEqual(self.net.calls.count("top100"), 1)

    def test_users_early_gives_up_after_5_checks(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        res, _ = self._run_00_with_push()
        self.assertEqual(self.net.calls.count("chart_graph"), 5)
        self.assertFalse(self.exists("users/2026-12-11/18.json"))
        self.assertNotIn("melon_chart_graph", res["done"])
        self.assertNotIn("melon_chart_graph", res["failed"])

    def test_users_early_respects_poll_cap(self):
        self.graph_slot_bodies()
        self.set_polls(MAX_POLLS_PER_HOUR, hour="2026-12-11T18")
        res, pushed = self._run_00_with_push()
        self.assertEqual(self.net.calls.count("chart_graph"), 0)
        self.assertEqual(pushed, [False, False])

    def test_chart_graph_pending_at_05_when_not_updated(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        self.set_polls(MAX_POLLS_PER_HOUR, hour="2026-12-11T18")
        res = self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 1)
        self.assertIn("melon_chart_graph:pending", res["skipped"])

    def test_chart_graph_single_fetch_at_15(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        self.run_at(18, 15, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 1)
        self.assertNotIn(POLL_GAP, self.sleeps)

    def test_chart_graph_hourly_poll_cap(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), GRAPH_POLLS_PER_HOUR + 1)
        self.assertEqual(self.client.graph_polls_this_hour(), GRAPH_POLLS_PER_HOUR)
        self.run_at(18, 10, day=11)  # 이번 시간 재확인을 다 써서 한 번만
        self.assertEqual(self.net.calls.count("chart_graph"), GRAPH_POLLS_PER_HOUR + 2)

    def test_chart_graph_not_refetched_when_saved(self):
        self.graph_slot_bodies()
        self.run_at(18, 5, day=11)
        self.assertTrue(self.exists("users/2026-12-11/18.json"))
        self.net.calls.clear()
        self.run_at(18, 10, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 0)

    def test_chart_graph_stale_after_15(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        res = self.run_at(18, 15, day=11)
        self.assertIn("melon_chart_graph", res["failed"])
        self.assertEqual(self.site("melon_chart_graph")["consecutive_failures"], 1)
        self.assertFalse(self.exists("users/2026-12-11/18.json"))

    def test_chart_graph_poll_limit(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), GRAPH_POLLS + 1)
        self.assertEqual(self.sleeps.count(POLL_GAP), GRAPH_POLLS)

    def test_chart_graph_no_poll_when_poll_cap_reached(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_body("17:00")]
        self.set_polls(MAX_POLLS_PER_HOUR, hour="2026-12-11T18")
        self.run_at(18, 5, day=11)
        self.assertEqual(self.net.calls.count("chart_graph"), 1)

    # ---- 새벽(02~06시) 이용자수: 그래프 rank_time은 01:00에 멈추고 통계만 그 시간 값으로 바뀐다 ----
    def dawn_setup(self, hour, prev=None):
        """다른 차트는 hour시 값. prev가 있으면 그 시 파일을 기본 숫자로 미리 저장한다."""
        self.net.bodies = Seq(fixtures("2026.12.11", f"{hour:02d}:00"))
        if prev is not None:
            self.store.save_chart_graph(melon.parse_chart_graph(json.loads(cg_body(f"{prev:02d}:00"))))

    def test_dawn_users_saved_at_05_slot(self):
        self.dawn_setup(3, prev=2)
        self.net.bodies.q["chart_graph"] = [cg_users("01:00", 70)]
        res = self.run_at(3, 5, day=11)
        saved = self.read("users/2026-12-11/03.json")
        self.assertEqual(saved["rank_time"], "2026-12-11T03:00+09:00")
        self.assertEqual(saved["melon_rank_time"], "2026-12-11T01:00+09:00")
        self.assertIn("melon_chart_graph", res["done"])
        self.assertFalse(self.exists("users/2026-12-11/01.json"))  # 01시 파일을 새로 쓰지 않음

    def test_dawn_users_checked_early_in_00_slot(self):
        self.dawn_setup(3, prev=2)
        self.net.bodies.q["chart_graph"] = [cg_nostats("01:00"), cg_users("01:00", 70)]
        slot = datetime(2026, 12, 11, 3, 0, tzinfo=KST)
        self.clock.t = slot
        res = run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs, checkpoint=lambda: None)
        self.assertEqual(self.net.calls.count("chart_graph"), 2)
        self.assertEqual(self.read("users/2026-12-11/03.json")["rank_time"], "2026-12-11T03:00+09:00")
        self.assertIn("melon_chart_graph", res["done"])

    def test_dawn_users_empty_stats_not_saved(self):
        self.dawn_setup(3, prev=2)
        self.net.bodies.q["chart_graph"] = [cg_nostats("01:00")]
        res = self.run_at(3, 5, day=11)
        self.assertFalse(self.exists("users/2026-12-11/03.json"))
        self.assertNotIn("melon_chart_graph", res["failed"])

    def test_dawn_users_same_as_previous_hour_not_saved(self):
        self.dawn_setup(3, prev=2)
        self.net.bodies.q["chart_graph"] = [cg_body("01:00")]
        res = self.run_at(3, 5, day=11)
        self.assertFalse(self.exists("users/2026-12-11/03.json"))
        self.assertIn("melon_chart_graph:pending", res["skipped"])

    def test_dawn_users_other_day_0100_ignored(self):
        self.dawn_setup(3, prev=2)
        self.net.bodies.q["chart_graph"] = [cg_users("01:00", 70, day="2026.12.10")]
        self.run_at(3, 5, day=11)
        self.assertFalse(self.exists("users/2026-12-11/03.json"))

    def test_non_dawn_hour_ignores_0100_graph(self):
        self.graph_slot_bodies()
        self.net.bodies.q["chart_graph"] = [cg_users("01:00", 70)]
        self.run_at(18, 5, day=11)
        self.assertFalse(self.exists("users/2026-12-11/18.json"))

    def test_dawn_users_not_failed_after_15(self):
        self.dawn_setup(3, prev=2)
        self.net.bodies.q["chart_graph"] = [cg_body("01:00")]
        res = self.run_at(3, 15, day=11)  # 15분 이후(:20은 정각 구간이 아님)
        self.assertNotIn("melon_chart_graph", res["failed"])
        self.assertIn("melon_chart_graph:no_update", res["skipped"])
        self.assertIsNone(self.site("melon_chart_graph").get("last_error"))
        self.assertFalse(self.exists("users/2026-12-11/03.json"))

    def test_dawn_users_first_dawn_hour_compares_with_01(self):
        self.dawn_setup(2, prev=1)
        self.net.bodies.q["chart_graph"] = [cg_users("01:00", 70)]
        res = self.run_at(2, 5, day=11)
        self.assertEqual(self.read("users/2026-12-11/02.json")["rank_time"], "2026-12-11T02:00+09:00")
        self.assertIn("melon_chart_graph", res["done"])

    def test_chart_graph_stale_at_dawn_too(self):
        self.net.bodies = Seq(fixtures("2026.12.11", "03:00"))
        self.net.bodies.q["chart_graph"] = [cg_body("02:00")]
        res = self.run_at(3, 15, day=11)
        self.assertIn("melon_chart_graph", res["failed"])

    def test_five_not_requested_at_dawn(self):
        # 실측 2026-12-12 01:20: 멜론이 "5분 단위 그래프 정보는 매일 오전 07시부터 제공합니다." 안내만 돌려준다
        self.net.bodies = Seq(fixtures("2026.12.11", "03:00"))
        for h, m in ((1, 0), (3, 15), (6, 55)):
            res = self.run_at(h, m, day=11)
            self.assertIn("five:dawn", res["skipped"])
            self.assertIn("top_five:dawn", res["skipped"])
            self.assertNotIn("five", res["failed"])
        self.assertNotIn("five", self.net.calls)
        self.assertNotIn("top_five", self.net.calls)
        self.assertFalse(self.site("melon_five").get("consecutive_failures"))

    def test_five_paused_notice_is_skipped_not_failed(self):
        notice = json.dumps({"httpsDomain": "https://m2.melon.com", "notification": {
            "actionType": "NA4000", "message": "5분 단위 그래프 정보는\n매일 오전 07시부터 제공합니다.",
            "subMessage": "", "redirectScheme": "", "buttons": []}}, ensure_ascii=False).encode("utf-8")
        self.net.bodies["five"] = notice
        self.net.bodies["top_five"] = notice
        res = self.run_at(22, 5)
        self.assertIn("five:paused", res["skipped"])
        self.assertIn("top_five:paused", res["skipped"])
        self.assertNotIn("five", res["failed"])
        self.assertNotIn("top_five", res["failed"])
        self.assertFalse(self.site("melon_five").get("consecutive_failures"))
        self.assertFalse(self.site("melon_top_five").get("consecutive_failures"))

    def test_top_five_runs_every_slot(self):
        res = self.run_at(18, 45)
        self.assertEqual(self.net.calls.count("top_five"), 1)
        self.assertIn("top_five", res["done"])
        self.assertIsNone(self.site("melon_top_five").get("last_error"))
        self.assertEqual(self.site("melon_top_five")["consecutive_failures"], 0)
        got = self.read("five_top/2026-12-10/19.json")
        self.assertEqual(got["chart"], "melon_top_five")
        self.assertEqual(got["slot"], "2026-12-10T18:45+09:00")
        c = self.net.calls
        self.assertLess(c.index("five"), c.index("top_five"))

    def test_chart_graph_runs_after_reports_before_five(self):
        self.net.bodies["chart_graph"] = cg_body("22:00", day="2026.12.10")
        self.net.bodies["report"] = report_body("22:10")
        self.run_at(22, 10)
        c = self.net.calls
        self.assertLess(c.index("report"), c.index("chart_graph"))
        self.assertLess(c.index("chart_graph"), c.index("five"))

    def test_slot_order(self):
        self.net.bodies["report"] = report_body("22:10")
        self.run_at(22, 10)
        c = self.net.calls

        def first(*names):
            return min(c.index(n) for n in names if n in c)
        self.assertLess(first("realtime", "top100", "bugs", "flo", "genie"), first("report"))
        self.assertLess(first("report"), first("five"))
        self.assertLess(first("five"), first("melon_daily", "genie_daily", "vibe", "apple", "bugs_daily"))


class ShortErrorTest(unittest.TestCase):
    def test_parse_error_keeps_reason(self):
        from collector.collect import _short
        from collector.sources import ParseError
        self.assertEqual(_short(ParseError("SONGLIST 98줄 != 100")), "ParseError: SONGLIST 98줄 != 100")
        self.assertEqual(len(_short(ParseError("x" * 500))), len("ParseError: ") + 120)


if __name__ == "__main__":
    unittest.main()


class ShortErrorTest(unittest.TestCase):
    def test_short_keeps_failure_kind(self):
        from collector.collect import _short
        from collector.http import FetchError
        self.assertEqual(_short(FetchError("u 요청 실패: timeout", kind="timeout")), "FetchError timeout")
        self.assertEqual(_short(FetchError("u 서버 오류 HTTP 502", 502)), "FetchError 502")
        self.assertEqual(_short(FetchError("x")), "FetchError")
