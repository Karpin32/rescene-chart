import json
import os
import re
import tempfile
import unittest
from datetime import date, datetime
from unittest import mock

from collector.alerts import Alerts
from collector.collect import run_slot
from collector.http import Client
from collector.songs import load_songs
from collector.status import Status
from collector.store import Store
from collector.timeutil import KST

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
HOURLY = ("melon_top100", "melon_realtime", "melon_hot100_d100", "bugs_realtime", "flo_24h")


def raw(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


def edit_json(name, fn):
    d = json.loads(raw(name).decode("utf-8"))
    fn(d)
    return json.dumps(d, ensure_ascii=False).encode("utf-8")


def set_time(day, hour):
    def fn(d):
        d["response"]["RANKDAY"], d["response"]["RANKHOUR"] = day, hour
    return fn


def fixtures(day="2026.12.10", hour="22:00"):
    """정각 차트 6종의 기준 시각을 day/hour로 바꾼 응답 (파일은 건드리지 않음)."""
    top = re.sub(rb'class="year">\s*[\d.]+', b'class="year">' + day.encode(), raw("melon_top100.html"))
    top = re.sub(rb'class="hour">\s*[\d:]+', b'class="hour">' + hour.encode(), top)
    bugs = re.sub(rb'datetime="[\d.]+ [\d:]+"', f'datetime="{day} {hour}"'.encode(), raw("bugs_realtime.html"), count=1)

    def flo(d):
        d["data"]["basedOnUpdate"] = re.sub(r"\(\d{1,2}시 기준\)", f"({int(hour[:2])}시 기준)",
                                            d["data"]["basedOnUpdate"])
    return {"top100": top, "bugs": bugs,
            "realtime": edit_json("melon_realtime.json", set_time(day, hour)),
            "d100": edit_json("melon_hot100_d100.json", set_time(day, hour)),
            "hourgraph": edit_json("melon_hourgraph.json", set_time(day, hour[:3] + "05")),
            "five": raw("melon_five.json"), "flo": edit_json("flo_chart.json", flo),
            "report": raw("melon_report.json")}


class Net:
    ROUTES = (("chart/index.htm", "top100"), ("hourlyChartList", "realtime"), ("hot100/list.json", "d100"),
              ("hour/graph.json", "hourgraph"), ("five/graph.json", "five"), ("chartReport.json", "report"),
              ("bugs.co.kr", "bugs"), ("music-flo.com", "flo"))

    def __init__(self, bodies):
        self.bodies, self.calls, self.status = bodies, [], {}

    def __call__(self, url, headers, timeout, data=None):
        name = next(n for s, n in self.ROUTES if s in url)
        self.calls.append(name)
        st = self.status.get(name, 200)
        if isinstance(st, Exception):
            raise st
        body = self.bodies[name]
        if name == "report":
            sid = url.split("songId=")[1]
            d = json.loads(self.bodies.get(("report", sid), body).decode("utf-8"))
            d["response"]["SONGINFO"]["SONGID"] = sid
            body = json.dumps(d, ensure_ascii=False).encode("utf-8")
        return st, body


class Clock:
    t = None

    def __call__(self):
        return self.t


class CollectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.store = Store(self.root)
        self.clock = Clock()
        self.net = Net(fixtures())
        self.client = Client(os.path.join(self.root, "http_state.json"), transport=self.net,
                             sleep=lambda s: None, clock=self.clock, dev=False)
        self.status = Status(self.store, clock=self.clock)
        self.alerts = Alerts(self.store, None, None, clock=self.clock)
        self.songs = load_songs()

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

    def test_full_hour_slot_saves_all_hourly_charts(self):
        res = self.run_at(22, 0)
        for c in HOURLY:
            self.assertTrue(self.exists(f"charts/{c}/2026-12-10/22.json"), c)
        self.assertTrue(self.exists("hour_graph/2026-12-10/22.json"))
        self.assertEqual(res["failed"], [])
        self.assertTrue({*HOURLY, "melon_hot100_graph", "five", "reports"} <= set(res["done"]))
        latest = self.read("latest.json")
        self.assertEqual(latest["updated_at"], "2026-12-10T22:00+09:00")
        self.assertEqual(len(latest["songs"]), 26)
        self.assertEqual(latest["songs"]["with"]["ranks"]["melon_top100"],
                         {"rank": 5, "rank_change": latest["songs"]["with"]["ranks"]["melon_top100"]["rank_change"],
                          "time": "2026-12-10T22:00+09:00"})
        self.assertEqual(set(latest["songs"]["with"]["ranks"]), set(HOURLY))
        self.assertIsNone(latest["songs"]["yoyo"]["ranks"]["melon_top100"])
        self.assertEqual(latest["sources"]["melon"]["status"], "ok")
        self.assertEqual(latest["platforms"], {})
        self.assertEqual(latest["notice"], "멜론·벅스·플로의 데이터이며 각 서비스와 제휴 관계가 아닙니다.")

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
        self.net.bodies = fixtures(hour="02:00")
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
        self.net.bodies = fixtures(hour="21:00")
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
        self.assertEqual(self.net.calls, ["five"])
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

    def test_unexpected_error_in_one_job_does_not_stop_others(self):
        self.net.status["bugs"] = RuntimeError("boom")
        res = self.run_at(22, 0)
        self.assertIn("bugs_realtime", res["failed"])
        self.assertEqual(self.site("bugs")["last_error"], "RuntimeError")
        self.assertIn("flo_24h", res["done"])
        self.assertTrue(self.exists("latest.json"))

    def test_reports_written_for_rescene_and_top3(self):
        def pred(d):
            d["response"]["RECENTTIME"] = "21:50"
        self.net.bodies[("report", "603712834")] = edit_json("melon_report_predicted.json", pred)  # With
        res = self.run_at(22, 0)
        self.assertIn("reports", res["done"])
        self.assertEqual(self.net.calls.count("report"), 13)  # 리센느 10곡 + TOP3 3곡
        rep = self.read("reports/603712834/2026-12-10.json")
        self.assertEqual(rep[0]["recent_time"], "2026-12-10T21:50+09:00")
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

    def test_report_time_after_midnight_uses_previous_day(self):
        self.net.bodies = fixtures(day="2026.12.11", hour="00:00")

        def late(d):
            d["response"]["RECENTTIME"] = "23:50"
        self.net.bodies["report"] = edit_json("melon_report.json", late)
        self.run_at(0, 0, day=11)
        rep = self.read("reports/603712834/2026-12-11.json")
        self.assertEqual(rep[0]["recent_time"], "2026-12-10T23:50+09:00")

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
        self.net.bodies = fixtures(hour="23:00")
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
        self.run_at(22, 0)
        ranks = [r for r in self.read("songs/yoyo/2026-12.json") if r["type"] == "rank"]
        self.assertEqual(ranks, [{"type": "rank", "time": "2026-12-10T22:00+09:00", "chart": "melon_realtime",
                                  "rank": 10, "rank_change": ranks[0]["rank_change"]}])
        lr = self.read("songs/lucky-you/2026-12.json")
        self.assertEqual([(r["chart"], r["rank"]) for r in lr], [("flo_24h", 5)])
        disc = self.read("discovered_ids.json")  # songs.json의 bugs/flo 번호가 비어 있어 fixture 곡도 기록됨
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


if __name__ == "__main__":
    unittest.main()
