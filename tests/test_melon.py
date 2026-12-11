import json
import os
import re
import unittest

from collector.sources import ParseError, melon
from collector.sources.melon import (
    parse_five_graph, parse_hour_graph, parse_report, parse_song_list,
    parse_top100_html, five_graph_url, report_url, TOP100_HTML, REALTIME,
    HOT100_D100, HOUR_GRAPH)

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def read_json(name):
    return json.loads(read(name))


class MelonParseTest(unittest.TestCase):
    def test_urls(self):
        self.assertEqual(five_graph_url(5), "https://m2.melon.com/m6/chart/hour/five/graph.json?v=4.0&minute=5")
        self.assertEqual(report_url("123"), "https://m2.melon.com/m6/chart/song/chartReport.json?appVer=6.6.2.1&songId=123")
        self.assertTrue(TOP100_HTML.startswith("https://www.melon.com/"))
        self.assertIn("cpId=AS40", REALTIME)
        self.assertIn("chartType=D100", HOT100_D100)
        self.assertIn("graph.json", HOUR_GRAPH)

    def test_top100_html_has_100_and_time(self):
        s = parse_top100_html(read("melon_top100.html"))
        self.assertEqual(len(s["entries"]), 100)
        self.assertEqual(s["rank_time"], "2026-12-10T21:00+09:00")
        self.assertEqual(s["entries"][0]["rank"], 1)
        self.assertEqual(s["chart"], "melon_top100")
        e = s["entries"][0]
        self.assertEqual(e["song_id"], "602290711")
        self.assertEqual(e["artist_ids"], ["4828712"])
        self.assertEqual(e["rank_change"], 0)
        self.assertFalse(e["is_new"])
        self.assertEqual([x["rank"] for x in s["entries"]], list(range(1, 101)))
        self.assertTrue(any(x["rank_change"] and x["rank_change"] > 0 for x in s["entries"]))
        self.assertTrue(any(x["rank_change"] and x["rank_change"] < 0 for x in s["entries"]))
        multi = [x for x in s["entries"] if len(x["artist_ids"]) > 1]
        self.assertTrue(multi)
        self.assertNotIn("&nbsp;", multi[0]["artist"])

    def test_realtime_parse(self):
        s = parse_song_list(read_json("melon_realtime.json"), "melon_realtime", "CHARTLIST")
        self.assertEqual(len(s["entries"]), 100)
        self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")
        self.assertEqual(s["chart"], "melon_realtime")
        new = [e for e in s["entries"] if e["is_new"]]
        self.assertTrue(new)
        self.assertTrue(all(e["rank_change"] is None for e in new))
        self.assertTrue(any(e["rank_change"] and e["rank_change"] < 0 for e in s["entries"]))

    def test_hot100_d100_parse(self):
        s = parse_song_list(read_json("melon_hot100_d100.json"), "melon_hot100_d100", "SONGLIST")
        self.assertEqual(len(s["entries"]), 100)
        self.assertEqual(s["entries"][0]["rank_change"], 0)
        self.assertEqual(s["entries"][0]["rank"], 1)

    def test_missing_rankhour_is_midnight(self):
        d = read_json("melon_hot100_d100.json")
        del d["response"]["RANKHOUR"]
        s = parse_song_list(d, "melon_daily", "SONGLIST")
        self.assertEqual(s["rank_time"], "2026-12-10T00:00+09:00")

    def test_five_graph_top5(self):
        g = parse_five_graph(read_json("melon_five.json"))
        self.assertEqual(len(g["songs"]), 5)
        self.assertEqual(g["rank_time"], "2026-12-10T22:05+09:00")
        self.assertAlmostEqual(g["songs"][0]["score"], 11.63939)
        self.assertEqual(g["songs"][0]["points"], [0.0, 11.63939])
        self.assertEqual(g["songs"][0]["song_id"], "604232619")

    def test_five_graph_album_img(self):
        g = parse_five_graph(read_json("melon_five.json"))
        self.assertTrue(g["songs"][0]["album_img"].startswith("https://cdnimg.melon.co.kr/"))
        d = read_json("melon_five.json")
        del d["response"]["GRAPHDATALIST"][0]["GRAPHCHARTINFO"]["ALBUMIMG"]
        self.assertIsNone(parse_five_graph(d)["songs"][0]["album_img"])

    def test_five_graph_blank_points_are_none(self):
        # 실측 2026-12-11 14:00: 새로 진입한 곡은 진입 전 구간 VAL이 빈 문자열
        g = parse_five_graph(read_json("melon_five_new_entry.json"))
        self.assertEqual(g["rank_time"], "2026-12-11T14:00+09:00")
        self.assertEqual([s["rank"] for s in g["songs"]], [1, 2, 3, 4, 5])
        self.assertEqual(g["songs"][2]["points"][:3], [None, 0.0, 3.79318])
        self.assertEqual(g["songs"][4]["points"][:6], [None] * 6)
        self.assertEqual(len(g["songs"][0]["points"]), 13)

    def test_hour_graph_blank_points_are_none(self):
        d = read_json("melon_hourgraph.json")
        d["response"]["GRAPHDATALIST"][0]["GRAPHDATA"][0]["VAL"] = ""
        self.assertIsNone(parse_hour_graph(d)["songs"][0]["points"][0])

    def test_hour_graph_ent_ranks(self):
        h = parse_hour_graph(read_json("melon_hourgraph.json"))
        self.assertEqual(h["songs"][0]["ent_ranks"][:3], [3, 4, 3])
        self.assertEqual(h["songs"][0]["first_rank_serial_count"], 7)
        self.assertEqual(h["songs"][0]["first_rank_count"], 0)
        self.assertEqual(h["songs"][0]["peak_time"], "10일 09시")
        self.assertEqual(len(h["x_labels"]), 19)
        self.assertEqual(len(h["ent_x_labels"]), 24)
        self.assertEqual(h["rank_time"], "2026-12-10T22:05+09:00")
        self.assertAlmostEqual(h["songs"][0]["points"][0], 3.862)

    def test_hour_graph_blank_ent_rank_is_none(self):
        d = read_json("melon_hourgraph.json")
        d["response"]["GRAPHDATALIST"][0]["ENTGRAPHDATA"][1]["RANK"] = ""
        h = parse_hour_graph(d)
        self.assertEqual(h["songs"][0]["ent_ranks"][:3], [3, None, 3])

    def test_report_listeners_and_no1(self):
        r = parse_report(read_json("melon_report.json"))
        self.assertEqual(r["listeners"], 2953)
        self.assertEqual(r["no1_count"], 27)
        self.assertEqual(r["first_no1_date"], "2026.11.13")
        self.assertIsNone(r["prediction"])
        self.assertEqual(r["yesterday_daily_rank"], 1)
        self.assertEqual(r["rank_history"][0], {"label": "15시", "rank": 1})
        self.assertEqual(r["rank_history"][-1], {"label": "현재", "rank": 1})
        self.assertEqual(len(r["rank_history"]), 8)

    def test_report_listeners_none_when_not_numeric(self):
        d = read_json("melon_report.json")
        d["response"]["LISTENERCHART"]["TITLE"]["VALUE"] = ""
        self.assertIsNone(parse_report(d)["listeners"])

    def test_report_prediction_by_label(self):
        d = read_json("melon_report.json")
        rc = d["response"]["RANKCHART"]
        rc["XLABELS"].append({"XLABEL": "예측", "HIGHLIGHTING": False})
        rc["PREDICTEDDATA"] = [{"XINDEX": 8, "VALUE": 2}]
        r = parse_report(d)
        self.assertEqual(r["prediction"], {"label": "예측", "rank": 2})
        self.assertEqual(len(r["rank_history"]), 8)

    def test_report_no_prediction_without_predicteddata(self):
        d = read_json("melon_report.json")
        d["response"]["RANKCHART"]["XLABELS"].append({"XLABEL": "예측"})
        self.assertIsNone(parse_report(d)["prediction"])

    def test_report_prediction_present(self):
        r = parse_report(read_json("melon_report_predicted.json"))
        self.assertIsInstance(r["prediction"]["rank"], int)
        self.assertEqual(r["prediction"]["rank"], 1)
        labels = [h["label"] for h in r["rank_history"]]
        self.assertNotIn("예측", labels)
        self.assertEqual(labels[-1], "현재")
        self.assertEqual(len(labels), 7)

    def test_report_prediction_zero_or_negative_is_none(self):
        for bad in (0, -3):
            d = read_json("melon_report_predicted.json")
            for p in d["response"]["RANKCHART"]["PREDICTEDDATA"]:
                p["VALUE"] = bad
            r = parse_report(d)
            self.assertIsNone(r["prediction"], bad)
            self.assertNotIn("예측", [h["label"] for h in r["rank_history"]])

    def test_song_list_rank_out_of_range_or_duplicate_is_error(self):
        for bad in ("0", "101", "2"):  # 0위, 범위 밖, 2위 중복
            d = read_json("melon_realtime.json")
            d["response"]["CHARTLIST"][0]["CURRANK"] = bad
            with self.assertRaises(ParseError, msg=bad):
                parse_song_list(d, "melon_realtime", "CHARTLIST")

    def test_top100_album_img(self):
        snap = parse_top100_html(read("melon_top100.html"))
        first = snap["entries"][0]
        self.assertEqual(first["album_img"],
            "https://cdnimg.melon.co.kr/cm2/album/images/137/44/621/13744621_20260617115134_500.jpg/melon/resize/120/quality/80/optimize")
        self.assertTrue(all(e["album_img"].startswith("https://cdnimg.melon.co.kr/") for e in snap["entries"]))

    def test_top100_album_img_missing_is_none(self):
        html = read("melon_top100.html")
        html = re.sub(r'<img onerror="WEBPOCIMG[^>]*>', "", html, count=1)
        self.assertIsNone(parse_top100_html(html)["entries"][0]["album_img"])

    def test_top100_html_duplicate_rank_is_error(self):
        html = read("melon_top100.html")
        self.assertIn('<span class="rank ">2</span>', html)
        bad = html.replace('<span class="rank ">2</span>', '<span class="rank ">1</span>', 1)  # 2위 행을 1위로
        with self.assertRaises(ParseError):
            parse_top100_html(bad)

    def test_parse_errors_on_missing_keys(self):
        with self.assertRaises(ParseError):
            parse_five_graph({"response": {}})
        with self.assertRaises(ParseError):
            parse_song_list({"response": {"CHARTLIST": []}}, "melon_realtime", "CHARTLIST")
        with self.assertRaises(ParseError):
            parse_top100_html("<html></html>")

    def test_parse_errors_on_bad_shapes(self):
        for bad in (None, [], "x", {}, {"response": None}, {"response": []}):
            for fn in (parse_five_graph, parse_hour_graph, parse_report):
                with self.assertRaises(ParseError):
                    fn(bad)
            with self.assertRaises(ParseError):
                parse_song_list(bad, "c", "CHARTLIST")
        d = read_json("melon_realtime.json")
        d["response"]["CHARTLIST"] = d["response"]["CHARTLIST"][:99]
        with self.assertRaises(ParseError):
            parse_song_list(d, "melon_realtime", "CHARTLIST")
        d = read_json("melon_realtime.json")
        del d["response"]["CHARTLIST"][0]["SONGID"]
        with self.assertRaises(ParseError):
            parse_song_list(d, "melon_realtime", "CHARTLIST")
        with self.assertRaises(ParseError):
            parse_top100_html(None)


class ChartGraphTest(unittest.TestCase):
    def test_chart_graph_users_and_ratios(self):
        g = melon.parse_chart_graph(read_json("melon_chart_graph.json"))
        self.assertEqual(g["rank_time"], "2026-12-11T18:00+09:00")
        self.assertEqual([s["rank"] for s in g["songs"]], [1, 2, 3])
        self.assertEqual([s["users"] for s in g["songs"]], [265964, 201487, 186768])
        self.assertEqual(g["songs"][0]["song_id"], "602290711")
        self.assertEqual(g["songs"][0]["female"], 50.6)
        self.assertEqual(g["songs"][0]["ages"]["30"], 34.0)
        self.assertNotIn("title", g["songs"][0])  # 깨진 이름은 저장하지 않는다
        self.assertNotIn("\ufffd", json.dumps(g, ensure_ascii=False))

    def test_chart_graph_missing_static_is_none(self):
        d = read_json("melon_chart_graph.json")
        d["response"]["GRAPHDATALIST"][1]["CHARTSTATIC"] = None
        g = melon.parse_chart_graph(d)
        self.assertIsNone(g["songs"][1]["users"])
        self.assertIsNone(g["songs"][1]["female"])

    def test_empty_list_is_parse_error(self):
        d = read_json("melon_chart_graph.json")
        d["response"]["GRAPHDATALIST"] = []
        with self.assertRaises(ParseError):
            melon.parse_chart_graph(d)


class TopFiveTest(unittest.TestCase):
    def test_top_five_ranks_from_zero_based(self):
        f = melon.parse_top_five(read_json("melon_top_five.json"))
        self.assertEqual(f["songs"][0]["rank"], 1)
        self.assertEqual(f["songs"][0]["song_id"], "602290711")
        self.assertEqual(f["songs"][0]["score"], 4.08501)
        self.assertEqual(len(f["songs"][0]["points"]), 10)
        self.assertNotIn("\ufffd", json.dumps(f, ensure_ascii=False))

    def test_top_five_keeps_raw_five_time(self):
        f = melon.parse_top_five(read_json("melon_top_five.json"))
        self.assertEqual(f["five_time"], "19")
        d = read_json("melon_top_five.json")
        del d["response"]["FIVETIME"]
        self.assertIsNone(melon.parse_top_five(d)["five_time"])

    def test_top_five_empty_list_is_parse_error(self):
        d = read_json("melon_top_five.json")
        d["response"]["GRAPHDATALIST"] = []
        with self.assertRaises(ParseError):
            melon.parse_top_five(d)


if __name__ == "__main__":
    unittest.main()
