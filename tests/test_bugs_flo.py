import copy
import json
import os
import unittest
from datetime import datetime

from collector.sources import ParseError, bugs, flo
from collector.timeutil import KST

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def read_json(name):
    return json.loads(read(name))


class BugsTest(unittest.TestCase):
    def test_bugs_100_rows_and_time(self):
        s = bugs.parse_realtime(read("bugs_realtime.html"))
        self.assertEqual(s["chart"], "bugs_realtime")
        self.assertEqual(len(s["entries"]), 100)
        # 실측(2026-12-11): datetime 속성은 집계 시작 시각(21:00), 화면 표기 <em>이 차트 시각(22:00)
        self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")
        e = s["entries"][0]
        self.assertEqual(e["song_id"], "33972776")
        self.assertEqual((e["rank"], e["rank_change"], e["is_new"]), (1, 0, False))
        self.assertEqual(e["artist_ids"], ["14619367"])
        self.assertTrue(e["title"] and e["artist"])
        self.assertEqual([x["rank"] for x in s["entries"]], list(range(1, 101)))

    def test_bugs_change_signs(self):
        s = bugs.parse_realtime(read("bugs_realtime.html"))
        ch = [e["rank_change"] for e in s["entries"]]
        self.assertTrue(any(c > 0 for c in ch) and any(c < 0 for c in ch))

    def test_bugs_renew_is_reentry(self):
        # 실측(2026-12-12 12:05~12:15): 재진입 곡은 change renew로 표시됨
        h = read("bugs_realtime.html").replace('<p class="change none">', '<p class="change renew">', 1)
        e = bugs.parse_realtime(h)["entries"][0]
        self.assertEqual((e["rank_change"], e["is_new"]), (None, False))

    def test_bugs_unknown_change_is_error(self):
        h = read("bugs_realtime.html").replace('<p class="change none">', '<p class="change weird">', 1)
        with self.assertRaises(ParseError):
            bugs.parse_realtime(h)

    def test_bugs_multi_artist_uses_first_link_only(self):
        s = bugs.parse_realtime(read("bugs_realtime.html"))
        e = next(x for x in s["entries"] if x["song_id"] == "6520369")
        self.assertEqual(e["artist"], "코드 쿤스트")

    def test_bugs_parse_error_on_empty_table(self):
        with self.assertRaises(ParseError):
            bugs.parse_realtime("<table></table>")

    def test_bugs_duplicate_rank_is_error(self):
        h = read("bugs_realtime.html").replace("<strong>2</strong>", "<strong>1</strong>", 1)
        with self.assertRaises(ParseError):
            bugs.parse_realtime(h)

    def test_bugs_zero_rank_is_error(self):
        h = read("bugs_realtime.html").replace("<strong>2</strong>", "<strong>0</strong>", 1)
        with self.assertRaises(ParseError):
            bugs.parse_realtime(h)


    def test_bugs_time_uses_displayed_date_and_hour(self):
        h = read("bugs_realtime.html")
        h = h.replace('datetime="2026.12.10 21:00"', 'datetime="2026.12.10 23:00"', 1)
        h = h.replace("2026.12.10\n\t\t\t\t\t\t<em>22:00</em>", "2026.12.11\n\t\t\t\t\t\t<em>00:00</em>", 1)
        self.assertEqual(bugs.parse_realtime(h)["rank_time"], "2026-12-11T00:00+09:00")

    def test_bugs_missing_displayed_time_is_error(self):
        h = read("bugs_realtime.html").replace("<em>22:00</em>", "", 1)
        with self.assertRaises(ParseError):
            bugs.parse_realtime(h)


class FloTest(unittest.TestCase):
    def test_flo_100_and_hour(self):
        s = flo.parse_chart(read_json("flo_chart.json"), datetime(2026, 12, 10, 22, 7, tzinfo=KST))
        self.assertEqual(s["chart"], "flo_24h")
        self.assertEqual(len(s["entries"]), 100)
        self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")
        e = s["entries"][0]
        self.assertEqual((e["rank"], e["song_id"], e["rank_change"], e["is_new"]), (1, "593496108", 0, False))
        self.assertEqual(e["artist_ids"], ["413497209"])

    def test_flo_hour_before_midnight_uses_previous_day(self):
        d = copy.deepcopy(read_json("flo_chart.json"))
        d["data"]["basedOnUpdate"] = "24시간 기준 (23시 기준)"
        s = flo.parse_chart(d, datetime(2026, 12, 11, 0, 3, tzinfo=KST))
        self.assertEqual(s["rank_time"], "2026-12-10T23:00+09:00")

    def test_flo_missing_hour_is_error(self):
        d = copy.deepcopy(read_json("flo_chart.json"))
        d["data"]["basedOnUpdate"] = "24시간 기준"
        with self.assertRaises(ParseError):
            flo.parse_chart(d, datetime(2026, 12, 10, 22, 7, tzinfo=KST))

    def test_flo_new_and_change(self):
        d = copy.deepcopy(read_json("flo_chart.json"))
        tl = d["data"]["trackList"]
        tl[0]["rank"] = {"newYn": "Y", "rankBadge": 0}
        tl[1]["rank"] = {"newYn": "N", "rankBadge": -3}
        s = flo.parse_chart(d, datetime(2026, 12, 10, 22, 7, tzinfo=KST))
        self.assertEqual((s["entries"][0]["rank_change"], s["entries"][0]["is_new"]), (None, True))
        self.assertEqual(s["entries"][1]["rank_change"], -3)

    def test_flo_wrong_size_and_missing_keys(self):
        now = datetime(2026, 12, 10, 22, 7, tzinfo=KST)
        d = copy.deepcopy(read_json("flo_chart.json"))
        d["data"]["trackList"].pop()
        with self.assertRaises(ParseError):
            flo.parse_chart(d, now)
        with self.assertRaises(ParseError):
            flo.parse_chart({}, now)
        with self.assertRaises(ParseError):
            flo.parse_chart({"data": {"trackList": []}}, now)


if __name__ == "__main__":
    unittest.main()
