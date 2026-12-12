import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta

from collector import overseas
from collector.http import BlockedError, FetchError
from collector.sources import ParseError, apple, itunes
from collector.status import Status
from collector.store import Store
from collector.timeutil import KST

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def apple_feed(artists):
    return {"feed": {"updated": "Thu, 10 Dec 2026 13:35:41 +0000",
                     "results": [{"name": f"곡{i}", "artistName": a, "id": str(i), "artworkUrl100": "u"}
                                 for i, a in enumerate(artists, 1)]}}


def itunes_feed(artists):
    return {"feed": {"updated": {"label": "2026-12-11T18:24:00-07:00"},
                     "entry": [{"im:name": {"label": f"곡{i}"}, "im:artist": {"label": a},
                                "im:image": [{"label": "s"}, {"label": "b"}]} for i, a in enumerate(artists, 1)]}}


class FakeClient:
    def __init__(self, bodies, step=1):
        self.bodies, self.calls, self.t, self.step = bodies, [], datetime(2026, 12, 12, 11, 20, 3, tzinfo=KST), step

    def clock(self):
        return self.t

    def get_json(self, url):
        self.calls.append(url)
        self.t += timedelta(seconds=self.step)
        for key, body in self.bodies.items():
            if key in url:
                if isinstance(body, Exception):
                    raise body
                return body
        raise FetchError("없음", status=404)


class FakeRun:
    def __init__(self, root, client):
        self.store, self.client = Store(root), client
        self.status = Status(self.store, client.clock)
        self.slot = datetime(2026, 12, 12, 11, 20, tzinfo=KST)
        self.res = {"done": [], "skipped": [], "failed": []}


class ParseTest(unittest.TestCase):
    def test_itunes_fixture(self):
        r = itunes.parse_country(load("itunes_jp.json"))
        self.assertEqual(r["feed_updated"], "2026-12-12T10:24+09:00")
        self.assertEqual(len(r["entries"]), 100)
        self.assertEqual(r["entries"][0]["rank"], 1)
        self.assertTrue(r["entries"][0]["art"].endswith("170x170bb.png"))  # 가장 큰 그림

    def test_apple_country_fixture(self):
        r = apple.parse_country(load("apple_kr.json"))
        self.assertEqual(r["feed_updated"], "2026-12-10T22:35+09:00")
        self.assertEqual(r["entries"][0]["title"], "체포하겠어")

    def test_short_feeds_ok_and_single_itunes_entry(self):
        self.assertEqual(len(apple.parse_country(apple_feed(["A", "B"]))["entries"]), 2)
        one = itunes_feed(["A"])
        one["feed"]["entry"] = one["feed"]["entry"][0]
        self.assertEqual(len(itunes.parse_country(one)["entries"]), 1)

    def test_bad_feeds(self):
        with self.assertRaises(ParseError):
            apple.parse_country({"feed": {"results": []}})
        with self.assertRaises(ParseError):
            itunes.parse_country({"feed": {}})

    def test_urls(self):
        self.assertEqual(apple.country_url("jp"),
                         "https://rss.marketingtools.apple.com/api/v2/jp/music/most-played/100/songs.json")
        self.assertEqual(itunes.country_url("th"), "https://itunes.apple.com/th/rss/topsongs/limit=100/json")


class RunTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def run_with(self, bodies, step=1):
        client = FakeClient(bodies, step)
        run = FakeRun(self.root, client)
        overseas.run_overseas(run)
        return run, client

    def test_saves_country_files_summary_and_history(self):
        bodies = {"itunes.apple.com/jp/": itunes_feed(["X", "RESCENE", "리센느 (RESCENE)"]),
                  "/v2/jp/": apple_feed(["Y", "Z", "RESCENE"])}
        run, client = self.run_with(bodies)
        self.assertEqual(client.calls[0], itunes.country_url("jp"))  # 아이튠즈 먼저
        self.assertEqual(len(client.calls), 19)  # 10개국 x 2, 중국 아이튠즈는 서비스가 없어 빼고
        self.assertNotIn(itunes.country_url("cn"), client.calls)
        doc = run.store.read_json("overseas/itunes/jp.json", None)
        self.assertEqual(doc["name"], "일본")
        self.assertEqual([e["rescene"] for e in doc["entries"]], [False, True, True])
        s = run.store.read_json(overseas.SUMMARY, None)
        self.assertEqual(s["sources"]["apple"]["jp"]["rescene"], [{"title": "곡3", "rank": 3}])
        self.assertEqual([c["code"] for c in s["countries"]][:3], ["jp", "tw", "hk"])
        self.assertNotIn("tw", s["sources"]["apple"])  # 받지 못한 나라는 없다
        hist = run.store.read_json("overseas/history/2026-12.json", [])
        self.assertEqual(len(hist), 2)
        st = run.store.read_json("status.json", {})
        self.assertEqual(st["itunes"]["consecutive_failures"], 0)  # 한 나라라도 받으면 성공
        self.assertIn("overseas_itunes_tw", run.res["failed"])

    def test_history_only_when_changed_and_failed_country_keeps_old(self):
        bodies = {"itunes.apple.com/jp/": itunes_feed(["RESCENE"]), "/v2/jp/": apple_feed(["A"])}
        self.run_with(bodies)
        bodies["/v2/jp/"] = FetchError("x", kind="timeout")
        run, _ = self.run_with(bodies)  # 같은 아이튠즈 순위, 애플은 실패
        hist = run.store.read_json("overseas/history/2026-12.json", [])
        self.assertEqual(len(hist), 2)  # 다시 쌓지 않는다
        self.assertEqual(run.store.read_json("overseas/apple/jp.json", None)["entries"][0]["title"], "곡1")
        st = run.store.read_json("status.json", {})
        self.assertEqual(st["apple"]["consecutive_failures"], 1)  # 애플은 한 나라도 못 받음
        self.assertIn("jp FetchError timeout", st["apple"]["last_error"])

    def test_blocked_stops_that_source_only(self):
        bodies = {"itunes.apple.com": BlockedError("막힘", 403), "/v2/": apple_feed(["A"])}
        run, client = self.run_with(bodies)
        self.assertEqual(sum("itunes.apple.com" in c for c in client.calls), 1)
        self.assertEqual(sum("/v2/" in c for c in client.calls), 10)
        self.assertEqual(run.store.read_json(overseas.SUMMARY, None)["unavailable"], {"itunes": ["cn"], "apple": []})
        self.assertFalse(run.status.can_request("itunes"))

    def test_time_budget_skips_rest(self):
        bodies = {"itunes.apple.com": itunes_feed(["A"]), "/v2/": apple_feed(["A"])}
        run, client = self.run_with(bodies, step=20)  # 요청마다 20초
        self.assertLess(len(client.calls), 20)
        self.assertTrue(any(s.endswith(":time") for s in run.res["skipped"]))
        self.assertIsNotNone(run.store.read_json(overseas.SUMMARY, None)["updated_at"])


if __name__ == "__main__":
    unittest.main()
