import copy
import json
import os
import unittest
from datetime import date, datetime

from collector.sources import ParseError, apple, bugs, check_table, genie, melon, vibe
from collector.timeutil import KST

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def read_json(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


class GenieTest(unittest.TestCase):
    def test_genie_realtime_200(self):
        s = genie.parse_realtime(read_json("genie_realtime.json"), datetime(2026, 12, 10, 22, 3, tzinfo=KST))
        self.assertEqual(s["chart"], "genie_realtime")
        self.assertEqual(len(s["entries"]), 200)
        self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")
        e = s["entries"][1]
        self.assertEqual(e["title"], "연애의 조건 (Love Options)")
        self.assertEqual(e["artist"], "베스티")
        self.assertEqual((e["rank"], e["rank_change"], e["is_new"]), (2, 0, False))
        self.assertEqual(s["entries"][0]["song_id"], "115591939")
        self.assertEqual(s["entries"][0]["artist_ids"], ["83234110"])
        # 이전 순위 210 -> 현재 148: 62계단 상승
        self.assertEqual(s["entries"][147]["rank_change"], 62)

    def test_genie_realtime_chart_time_after_fetch_hour_is_yesterday(self):
        s = genie.parse_realtime(read_json("genie_realtime.json"), datetime(2026, 12, 11, 0, 2, tzinfo=KST))
        self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")

    def test_genie_realtime_errors(self):
        at = datetime(2026, 12, 10, 22, 3, tzinfo=KST)
        d = read_json("genie_realtime.json")
        d["DataSet"]["DATA"] = d["DataSet"]["DATA"][:100]
        with self.assertRaises(ParseError):
            genie.parse_realtime(d, at)
        d = read_json("genie_realtime.json")
        del d["PageInfo"]["ChartTime"]
        with self.assertRaises(ParseError):
            genie.parse_realtime(d, at)

    def test_genie_daily_page_25(self):
        rows = genie.parse_daily_page(read_json("genie_daily_p1.json"))
        self.assertEqual(len(rows), 25)
        self.assertEqual([r["rank"] for r in rows], list(range(1, 26)))
        self.assertEqual(rows[15]["rank_change"], 1)  # 이전 17 -> 16

    def test_genie_merge_daily_needs_100(self):
        p1 = genie.parse_daily_page(read_json("genie_daily_p1.json"))
        p2 = [dict(e, rank=e["rank"] + 25, song_id="x" + e["song_id"]) for e in p1]
        with self.assertRaises(ParseError):
            genie.merge_daily([p1, p2], date(2026, 12, 10))

    def test_genie_merge_daily_four_pages(self):
        p1 = genie.parse_daily_page(read_json("genie_daily_p1.json"))
        pages = [[dict(e, rank=e["rank"] + 25 * i) for e in p1] for i in range(4)]
        s = genie.merge_daily(pages, date(2026, 12, 10))
        self.assertEqual((s["chart"], s["rank_time"]), ("genie_daily", "2026-12-10T00:00+09:00"))
        self.assertEqual([e["rank"] for e in s["entries"]], list(range(1, 101)))

    def test_urls(self):
        self.assertTrue(genie.REALTIME_URL.endswith("/chart/j_RealTimeRankSongList.json"))
        self.assertTrue(genie.DAILY_URL.endswith("/chart/j_RankSongList.json"))


class VibeBugsTest(unittest.TestCase):
    def test_vibe_today_100(self):
        s = vibe.parse_today(read_json("vibe_today.json"))
        self.assertEqual((s["chart"], len(s["entries"])), ("vibe_today", 100))
        self.assertEqual(s["rank_time"], "2026-12-10T07:00+09:00")
        e = s["entries"][0]
        self.assertEqual((e["rank"], e["song_id"], e["artist"], e["artist_ids"]),
                         (1, "105037310", "머무르", ["10451404"]))
        self.assertEqual(s["entries"][17]["rank_change"], 1)
        self.assertEqual(s["entries"][18]["rank_change"], -1)

    def test_vibe_parse_error_on_missing(self):
        d = read_json("vibe_today.json")
        del d["response"]["result"]["chart"]["items"]["tracks"]
        with self.assertRaises(ParseError):
            vibe.parse_today(d)

    def test_bugs_daily_100(self):
        s = bugs.parse_daily(read_json("bugs_daily.json"))
        self.assertEqual((s["chart"], len(s["entries"])), ("bugs_daily", 100))
        self.assertEqual(s["rank_time"], "2026-12-09T00:00+09:00")
        self.assertEqual(s["entries"][2]["rank_change"], 1)    # 4위 -> 3위
        self.assertEqual(s["entries"][3]["rank_change"], -1)   # 3위 -> 4위
        e = s["entries"][0]
        self.assertEqual((e["song_id"], e["artist_ids"]), ("33972776", ["14619367"]))

    def test_bugs_daily_constants_and_error(self):
        self.assertEqual(bugs.DAILY_URL, "https://m.bugs.co.kr/api/getChartTrack")
        self.assertEqual(bugs.DAILY_FORM, {"period_tp": "day", "svc_type": "20152", "size": "100"})
        d = read_json("bugs_daily.json")
        d["list"] = []
        with self.assertRaises(ParseError):
            bugs.parse_daily(d)


class MelonAppleTest(unittest.TestCase):
    def test_melon_daily_parse(self):
        s = melon.parse_daily(read_json("melon_daily.json"), date(2026, 12, 10))
        self.assertEqual((s["chart"], len(s["entries"])), ("melon_daily", 100))
        self.assertEqual(s["rank_time"], "2026-12-10T00:00+09:00")
        self.assertTrue(melon.DAILY_URL.startswith("https://m2.melon.com/m5/chart/top/daily/songChartList.json"))

    def test_melon_daily_uses_rankday_when_present(self):
        d = read_json("melon_daily.json")
        d["response"]["RANKDAY"] = "2026.12.09"
        s = melon.parse_song_list(d, "melon_daily", "CHARTLIST")
        self.assertEqual(s["rank_time"], "2026-12-09T00:00+09:00")

    def test_melon_daily_without_any_day_is_error(self):
        with self.assertRaises(ParseError):
            melon.parse_song_list(read_json("melon_daily.json"), "melon_daily", "CHARTLIST")

    def test_apple_kr_100_and_kst_time(self):
        s = apple.parse_rss(read_json("apple_kr.json"))
        self.assertEqual((s["chart"], len(s["entries"])), ("apple_kr", 100))
        self.assertEqual(s["rank_time"], "2026-12-10T22:35+09:00")
        e = s["entries"][0]
        self.assertEqual((e["rank"], e["song_id"], e["title"], e["artist"]),
                         (1, "6818511627", "체포하겠어", "아일릿"))
        self.assertEqual((e["rank_change"], e["is_new"], e["artist_ids"]), (None, False, ["1734551937"]))

    def test_apple_parse_error(self):
        d = read_json("apple_kr.json")
        d["feed"]["results"] = d["feed"]["results"][:50]
        with self.assertRaises(ParseError):
            apple.parse_rss(d)


class CheckTableSizeTest(unittest.TestCase):
    def test_size_argument(self):
        rows = [{"rank": i} for i in range(1, 201)]
        self.assertEqual(len(check_table(rows, size=200)), 200)
        with self.assertRaises(ParseError):
            check_table(rows)
        with self.assertRaises(ParseError):
            check_table(rows[:100], size=200)


if __name__ == "__main__":
    unittest.main()
