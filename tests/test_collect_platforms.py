import json
import os
import tempfile
import unittest
from datetime import datetime
from urllib.parse import parse_qs

from collector.alerts import Alerts
from collector.collect import run_slot
from collector.http import Client
from collector.offline import Net, edit_json, fixtures, raw
from collector.songs import load_songs
from collector.sources import spotify
from collector.status import Status
from collector.store import Store
from collector.timeutil import KST, due_jobs

SECRETS = {"SPOTIFY_CLIENT_ID": "ID-QRS-789", "SPOTIFY_CLIENT_SECRET": "SECRET-ABC-456",
           "SPOTIFY_REFRESH_TOKEN": "REFRESH-XYZ-123"}
DAILY = ("melon_daily", "genie_daily", "vibe_today", "bugs_daily", "apple_kr")
UNDATED = ("melon_daily", "genie_daily")  # 응답에 기준일이 없는 일간
DATED = tuple(c for c in DAILY if c not in UNDATED)


class Clock:
    t = None

    def __call__(self):
        return self.t


class SpotifyNet:
    """Net 앞에서 스포티파이 주소만 가로채는 가짜 transport."""

    def __init__(self, net, token_status=200, chart_status=200):
        self.net, self.token_status, self.chart_status = net, token_status, chart_status
        self.spotify_calls = 0
        self.page_status = {}  # 지니 일간 쪽 번호 -> 응답 상태

    def __call__(self, url, headers, timeout, data=None):
        if url == spotify.TOKEN_URL:
            self.spotify_calls += 1
            return self.token_status, json.dumps({"access_token": "TOK"}).encode()
        if url == spotify.CHART_URL:
            self.spotify_calls += 1
            return self.chart_status, raw("spotify_kr_daily.json")
        if "j_RankSongList" in url:
            pg = parse_qs((data or b"").decode()).get("pg", ["1"])[0]
            if pg in self.page_status:
                self.net.calls.append("genie_daily")
                return self.page_status[pg], b""
        return self.net(url, headers, timeout, data)


class PlatformsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.store = Store(self.root)
        self.clock = Clock()
        self.net = Net(fixtures())
        self.transport = SpotifyNet(self.net)
        self.client = Client(os.path.join(self.root, "http_state.json"), transport=self.transport,
                             sleep=lambda s: None, clock=self.clock, dev=False)
        self.status = Status(self.store, clock=self.clock)
        self.alerts = Alerts(self.store, None, None, clock=self.clock)
        self.songs = load_songs()

    def run_at(self, h, m, day=10, env=None):
        slot = datetime(2026, 12, day, h, m, tzinfo=KST)
        self.clock.t = slot
        return run_slot(slot, self.client, self.store, self.status, self.alerts, self.songs,
                        env={} if env is None else env)

    def exists(self, rel):
        return os.path.exists(os.path.join(self.root, *rel.split("/")))

    def read(self, rel, default=None):
        return self.store.read_json(rel, default)

    def test_due_jobs_at_10_has_daily_check(self):
        self.assertIn("daily_check", due_jobs(datetime(2026, 12, 10, 22, 10, tzinfo=KST)))
        for m in (0, 5, 15, 20, 30, 35):
            self.assertNotIn("daily_check", due_jobs(datetime(2026, 12, 10, 22, m, tzinfo=KST)), m)

    def test_due_jobs_noon_window_every_5_minutes(self):
        def at(h, m):
            return datetime(2026, 12, 10, h, m, tzinfo=KST)
        for h, m in ((12, 0), (12, 5), (12, 35), (13, 0), (13, 25), (13, 30)):
            self.assertIn("daily_check", due_jobs(at(h, m)), (h, m))
        for h, m in ((11, 55), (13, 35), (14, 0), (14, 5)):
            self.assertNotIn("daily_check", due_jobs(at(h, m)), (h, m))
        for h in (11, 14, 20):  # 그 밖에는 매시 :10
            self.assertIn("daily_check", due_jobs(at(h, 10)), h)

    def test_noon_window_off_10_checks_only_melon_genie_bugs(self):
        self.net.calls.clear()
        res = self.run_at(12, 5, env=SECRETS)
        for c in ("melon_daily", "genie_daily", "bugs_daily"):
            self.assertIn(c, self.net.calls, c)
        for c in ("vibe", "apple"):
            self.assertNotIn(c, self.net.calls, c)
        self.assertEqual(self.transport.spotify_calls, 0)
        self.assertEqual(res["failed"], [])

    def test_undated_saved_in_noon_window_then_rests_until_next_noon(self):
        self.run_at(12, 0, day=11)
        self.change_undated()
        res = self.run_at(12, 5, day=11)  # 5분 뒤 바뀜 -> 10일 기준으로 저장
        for c in UNDATED:
            self.assertIn(c, res["done"], c)
            self.assertTrue(self.exists(f"charts/{c}/2026-12-10/daily.json"), c)
        for day, h, m in ((11, 12, 10), (11, 15, 10), (12, 0, 10), (12, 11, 10)):
            self.net.calls.clear()
            res = self.run_at(h, m, day=day)
            for c in UNDATED:
                self.assertIn(f"{c}:daily_done", res["skipped"], (day, h, c))
                self.assertNotIn(c, self.net.calls, (day, h, c))
        self.net.calls.clear()
        self.run_at(12, 0, day=12)  # 다음 날 12시부터 다시 확인
        for c in UNDATED:
            self.assertIn(c, self.net.calls, c)

    def test_undated_next_day_same_content_not_saved(self):
        self.run_at(23, 10, day=10)
        self.change_undated()
        self.run_at(0, 10, day=11)  # 10일 기준 저장
        res = self.run_at(12, 0, day=12)  # 아직 안 바뀜(저장본과 같음)
        for c in UNDATED:
            self.assertIn(f"{c}:daily_same", res["skipped"], c)
            self.assertFalse(self.exists(f"charts/{c}/2026-12-11/daily.json"), c)

    def test_undated_next_day_change_compared_with_stored(self):
        """쉬는 동안 직전 관측이 오래돼도(36시간 전) 저장본(하루 전 기준일)과 달라지면 새 기준일로 저장한다."""
        self.run_at(23, 10, day=10)
        self.change_undated()
        self.run_at(0, 10, day=11)  # 10일 기준 저장
        self.net.bodies["melon_daily"] = raw("melon_daily.json")  # 원래 내용으로 되돌림 = 바뀜
        self.net.bodies["genie_daily"] = raw("genie_daily_p1.json")
        self.store = Store(self.root)  # 새 실행이어도 같음
        self.status = Status(self.store, clock=self.clock)
        self.alerts = Alerts(self.store, None, None, clock=self.clock)
        res = self.run_at(12, 0, day=12)
        for c in UNDATED:
            self.assertIn(c, res["done"], c)
            self.assertTrue(self.exists(f"charts/{c}/2026-12-11/daily.json"), c)
        self.assertEqual(len(self.store.latest_daily("genie_daily")["entries"]), 100)

    def test_undated_change_after_missed_day_not_dated_from_stored(self):
        self.run_at(23, 10, day=10)
        self.change_undated()
        self.run_at(0, 10, day=11)  # 10일 기준 저장
        self.net.bodies["melon_daily"] = raw("melon_daily.json")
        self.net.bodies["genie_daily"] = raw("genie_daily_p1.json")
        res = self.run_at(12, 0, day=13)  # 12일에 하루 통째로 못 봄: 언제 바뀐 건지 모르므로 저장 안 함
        for c in UNDATED:
            self.assertIn(f"{c}:daily_same", res["skipped"], c)
            self.assertFalse(self.exists(f"charts/{c}/2026-12-12/daily.json"), c)

    def change_undated(self):
        """날짜 없는 일간(멜론·지니) 응답의 내용을 바꾼다 (1·2위 곡 번호 맞바꿈)."""
        def melon_swap(d):
            rows = d["response"]["CHARTLIST"]
            rows[0]["SONGID"], rows[1]["SONGID"] = rows[1]["SONGID"], rows[0]["SONGID"]

        def genie_swap(d):
            rows = d["DataSet"]["DATA"]
            rows[0]["SONG_ID"], rows[1]["SONG_ID"] = rows[1]["SONG_ID"], rows[0]["SONG_ID"]
        self.net.bodies["melon_daily"] = edit_json("melon_daily.json", melon_swap)
        self.net.bodies["genie_daily"] = edit_json("genie_daily_p1.json", genie_swap)

    def test_daily_saved_only_when_new_date(self):
        res = self.run_at(22, 10)
        self.assertEqual(res["failed"], [])
        for c in DATED:
            self.assertIn(c, res["done"], c)
            self.assertIsNotNone(self.store.latest_daily(c), c)
        before = {c: self.store.latest_daily(c) for c in DATED}
        res = self.run_at(23, 10)
        for c in DATED:  # 벅스는 이번 기준일(9일)을 이미 저장해 확인 자체를 쉰다
            self.assertIn(f"{c}:daily_done" if c == "bugs_daily" else f"{c}:daily_same", res["skipped"], c)
        self.assertEqual({c: self.store.latest_daily(c) for c in DATED}, before)
        self.assertEqual(res["failed"], [])
        for c in DATED:  # 날짜 폴더마다 daily.json 하나뿐
            base = os.path.join(self.root, "charts", c)
            self.assertEqual(sum(len(f) for _, _, f in os.walk(base)), 1, c)

    def test_undated_daily_first_observation_not_saved(self):
        res = self.run_at(22, 10)
        for c in UNDATED:
            self.assertIn(f"{c}:daily_same", res["skipped"], c)
            self.assertIsNone(self.store.latest_daily(c), c)
            self.assertIsNone(self.read("status.json")[c]["failing_since"], c)  # 실패가 아님
        state = self.read("daily_state.json")
        for c in UNDATED:
            self.assertEqual(state[c]["time"], "2026-12-10T22:10+09:00", c)

    def test_undated_daily_same_content_hour_later_not_saved(self):
        self.run_at(22, 10)
        res = self.run_at(23, 10)
        for c in UNDATED:
            self.assertIn(f"{c}:daily_same", res["skipped"], c)
            self.assertIsNone(self.store.latest_daily(c), c)

    def test_undated_daily_change_seen_saved_as_previous_day(self):
        self.run_at(23, 10, day=10)
        self.change_undated()
        res = self.run_at(0, 10, day=11)  # 1시간 뒤 내용이 바뀜 -> 관측 구간 날짜(11일) - 1일
        for c in UNDATED:
            self.assertIn(c, res["done"], c)
            self.assertTrue(self.exists(f"charts/{c}/2026-12-10/daily.json"), c)
        res = self.run_at(1, 10, day=11)  # 저장했으므로 다음 날 12시까지 확인하지 않음
        for c in UNDATED:
            self.assertIn(f"{c}:daily_done", res["skipped"], c)
            base = os.path.join(self.root, "charts", c)
            self.assertEqual(sum(len(f) for _, _, f in os.walk(base)), 1, c)

    def test_undated_daily_change_after_long_gap_only_updates_baseline(self):
        self.run_at(20, 10)
        self.change_undated()
        res = self.run_at(23, 10)  # 3시간 공백 뒤 바뀐 내용: 언제 바뀌었는지 모르므로 저장하지 않음
        for c in UNDATED:
            self.assertIn(f"{c}:daily_same", res["skipped"], c)
            self.assertIsNone(self.store.latest_daily(c), c)
            self.assertEqual(self.read("daily_state.json")[c]["time"], "2026-12-10T23:10+09:00", c)
        res = self.run_at(0, 10, day=11)  # 기준이 갱신되어 같은 내용은 계속 저장 안 함
        for c in UNDATED:
            self.assertIsNone(self.store.latest_daily(c), c)

    def test_undated_daily_state_survives_new_run(self):
        self.run_at(22, 10)
        self.change_undated()
        # 실행이 바뀌어도(새 Store·Status 객체) data 안 상태 파일로 이어진다
        self.store = Store(self.root)
        self.status = Status(self.store, clock=self.clock)
        self.alerts = Alerts(self.store, None, None, clock=self.clock)
        self.run_at(23, 10)
        self.assertTrue(self.exists("charts/melon_daily/2026-12-09/daily.json"))

    def test_melon_daily_same_content_not_saved_on_next_day(self):
        self.run_at(22, 10)
        res = self.run_at(22, 10, day=11)  # 응답이 아직 갱신되지 않음
        self.assertIn("melon_daily:daily_same", res["skipped"])
        self.assertFalse(self.exists("charts/melon_daily/2026-12-10/daily.json"))

    def test_genie_daily_stops_after_page1_unless_change_seen(self):
        self.run_at(22, 10)
        self.assertEqual(self.net.calls.count("genie_daily"), 1)  # 첫 관측: 기준만
        self.net.calls.clear()
        self.run_at(23, 10)
        self.assertEqual(self.net.calls.count("genie_daily"), 1)
        self.change_undated()
        self.net.calls.clear()
        self.run_at(0, 10, day=11)
        self.assertEqual(self.net.calls.count("genie_daily"), 4)
        self.assertEqual(len(self.store.latest_daily("genie_daily")["entries"]), 100)

    def test_genie_daily_middle_page_failure_saves_nothing(self):
        self.run_at(21, 10)
        self.change_undated()
        self.transport.page_status["3"] = 404
        res = self.run_at(22, 10)
        self.assertIn("genie_daily", res["failed"])
        self.assertIsNone(self.store.latest_daily("genie_daily"))
        self.assertEqual(self.read("status.json")["genie"]["last_error"], "FetchError 404")
        self.assertEqual(self.read("status.json")["genie_daily"]["last_error"], "FetchError 404")
        self.assertIn("vibe_today:daily_same", res["skipped"])  # 다른 일간 차트는 계속 (21:10에 이미 저장)
        self.assertNotIn("vibe_today", res["failed"])
        # 중간 쪽 실패면 직전 관측도 바꾸지 않는다
        self.assertEqual(self.read("daily_state.json")["genie_daily"]["time"], "2026-12-10T21:10+09:00")

    def test_daily_fetch_error_recorded_on_chart_key(self):
        self.net.status["vibe"] = 404
        res = self.run_at(22, 10)
        self.assertIn("vibe_today", res["failed"])
        st = self.read("status.json")
        self.assertEqual(st["vibe_today"]["last_error"], "FetchError 404")
        self.assertEqual(st["vibe_today"]["failing_since"], "2026-12-10T22:10+09:00")

    def test_daily_parse_error_recorded_on_chart_key(self):
        self.net.bodies["vibe"] = b'{"response": {"result": {}}}'
        res = self.run_at(22, 10)
        self.assertIn("vibe_today", res["failed"])
        self.assertIsNotNone(self.read("status.json")["vibe_today"]["failing_since"])
        self.assertIsNotNone(self.read("status.json")["vibe"]["failing_since"])
        self.assertIsNone(self.store.latest_daily("vibe_today"))

    def test_daily_ranks_recorded_and_discovered(self):
        for s in self.songs:  # 등록 번호가 비어 있을 때 발견 기록을 보려고 비움
            if s["key"] == "love-attack":
                s["apple_ids"] = []
        self.run_at(22, 10)  # apple_kr fixture의 12위가 LOVE ATTACK(리센느)
        recs = self.read("songs/love-attack/2026-12.json", [])
        self.assertTrue(any(r.get("chart") == "apple_kr" and r.get("rank") == 12 for r in recs), recs)
        disc = self.read("discovered_ids.json")
        self.assertEqual(len(disc["love-attack"]["apple"]), 1)

    def test_platforms_in_latest(self):
        def plant(d):
            row = d["DataSet"]["DATA"][3]
            row["SONG_NAME"], row["ARTIST_NAME"] = "LOVE ATTACK", "리센느"
        self.net.bodies["genie"] = edit_json("genie_realtime.json", lambda d: (
            d["PageInfo"].update(ChartTime="22:00"), plant(d)))
        self.run_at(22, 0)
        self.run_at(22, 10)
        latest = self.read("latest.json")
        plat = latest["platforms"]
        self.assertEqual(len(plat), 26)
        keys = {"melon_top100", "melon_daily", "genie_realtime", "genie_daily", "flo_24h", "vibe_today",
                "bugs_realtime", "bugs_daily", "apple_kr", "spotify_kr_daily", "youtube_kr_weekly"}
        for song in plat.values():
            self.assertEqual(set(song), keys)
        cell = plat["love-attack"]["genie_realtime"]
        self.assertEqual(cell, {"rank": 4, "rank_change": cell["rank_change"],
                                "rank_time": "2026-12-10T22:00+09:00"})
        self.assertEqual(latest["songs"]["love-attack"]["ranks"]["genie_realtime"]["rank"], 4)
        self.assertIsNone(plat["yoyo"]["genie_realtime"])
        self.assertIsNone(plat["love-attack"]["youtube_kr_weekly"])
        self.assertIsNone(plat["love-attack"]["spotify_kr_daily"])
        self.assertEqual(plat["with"]["melon_top100"]["rank"], 5)
        self.assertEqual(plat["with"]["melon_top100"]["rank_time"], "2026-12-10T22:00+09:00")

    def test_spotify_missing_secrets_is_skipped_not_failed(self):
        for env in ({}, {k: v for k, v in SECRETS.items() if k != "SPOTIFY_REFRESH_TOKEN"}):
            res = self.run_at(22, 10, env=env)
            self.assertIn("spotify_kr_daily:no_secrets", res["skipped"])
            self.assertNotIn("spotify_kr_daily", res["failed"])
            self.assertEqual(res["failed"], [])
        self.assertNotIn("spotify", self.read("status.json"))
        self.assertNotIn("spotify_kr_daily", self.read("status.json"))
        self.assertEqual(self.transport.spotify_calls, 0)

    def test_spotify_saved_and_closes_auth_alert(self):
        self.clock.t = datetime(2026, 12, 10, 21, 0, tzinfo=KST)
        self.alerts.auth_problem("spotify-auth", "[수집 문제] 스포티파이 다시 로그인 필요", "본문")
        self.assertIn("spotify-auth", self.read("alerts_state.json"))
        res = self.run_at(22, 10, env=SECRETS)
        self.assertIn("spotify_kr_daily", res["done"])
        self.assertIsNotNone(self.store.latest_daily("spotify_kr_daily"))
        self.assertNotIn("spotify-auth", self.read("alerts_state.json"))

    def test_spotify_auth_error_opens_alert(self):
        self.transport.token_status = 401
        res = self.run_at(22, 10, env=SECRETS)
        self.assertIn("spotify_kr_daily:auth", res["failed"])
        self.assertIn("spotify-auth", self.read("alerts_state.json"))
        def opened():
            return [x for x in self.read("alerts.json") if x["key"] == "spotify-auth"]
        self.assertEqual(opened()[0]["title"], "[수집 문제] 스포티파이 다시 로그인 필요")
        self.run_at(23, 10, env=SECRETS)  # 다시 시도해도 알림은 한 번만
        self.assertEqual(len(opened()), 1)
        self.assertIsNone(self.store.latest_daily("spotify_kr_daily"))
        for rel in ("alerts.json", "alerts_state.json", "status.json", "latest.json"):
            text = json.dumps(self.read(rel))
            for v in SECRETS.values():
                self.assertNotIn(v, text, rel)

    def test_apple_unmatched_rescene_recorded_without_alert(self):
        d = json.loads(self.net.bodies["apple"].decode())
        d["feed"]["results"][0].update(id="999", name="Unknown Song", artistName="RESCENE", artistId=1)
        self.net.bodies["apple"] = json.dumps(d).encode()
        self.run_at(22, 10)
        self.assertEqual(self.read("discovered_ids.json")["_unmatched"]["apple"],
                         [{"song_id": "999", "title": "Unknown Song", "artist": "RESCENE"}])
        self.assertFalse(any("999" in x["key"] for x in self.read("alerts.json", [])))
        self.assertFalse(any("999" in (x.get("song_id") or "") for x in self.read("unregistered.json", [])))
        self.run_at(22, 10, day=11)  # 다시 받아도 중복 기록 없음
        self.assertEqual(len(self.read("discovered_ids.json")["_unmatched"]["apple"]), 1)

