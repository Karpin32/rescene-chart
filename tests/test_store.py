import json
import os
import tempfile
import unittest
from datetime import date, datetime
from unittest import mock

from collector.sources import ParseError
from collector.store import Store
from collector.timeutil import KST


def snap(chart="melon_top100", rank_time="2026-12-10T22:00+09:00", title="리센느"):
    return {"chart": chart, "rank_time": rank_time,
            "entries": [{"rank": 1, "song_id": "1", "title": title, "artist": "a",
                         "artist_ids": [], "rank_change": None, "is_new": False}]}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name
        self.store = Store(self.root)

    def p(self, *parts):
        return os.path.join(self.root, *parts)

    def test_snapshot_path_and_no_overwrite(self):
        self.assertTrue(self.store.save_snapshot(snap()))
        path = self.p("charts", "melon_top100", "2026-12-10", "22.json")
        self.assertTrue(os.path.exists(path))
        self.assertFalse(self.store.save_snapshot(snap(title="바뀐제목")))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["entries"][0]["title"], "리센느")
        self.assertTrue(self.store.has_snapshot("melon_top100", datetime(2026, 12, 10, 22, 30, tzinfo=KST)))
        self.assertFalse(self.store.has_snapshot("melon_top100", datetime(2026, 12, 10, 21, 0, tzinfo=KST)))

    def test_latest_snapshot_ignores_non_hourly(self):
        self.assertIsNone(self.store.latest_snapshot("melon_top100"))
        self.store.save_snapshot(snap(rank_time="2026-12-09T23:00+09:00"))
        self.store.save_snapshot(snap(rank_time="2026-12-10T05:00+09:00"))
        self.store.save_snapshot(snap(rank_time="2026-12-10T22:00+09:00"))
        self.store.write_json("charts/melon_top100/2026-12-10/daily.json", {"x": 1})
        self.assertEqual(self.store.latest_snapshot("melon_top100")["rank_time"], "2026-12-10T22:00+09:00")

    def test_append_five_dedup(self):
        g = {"chart": "melon_hot100_5min", "rank_time": "2026-12-10T22:05+09:00", "songs": []}
        self.store.append_five(g)
        self.store.append_five(g)
        self.store.append_five({**g, "rank_time": "2026-12-10T22:10+09:00"})
        self.assertEqual(len(self.store.read_json("five/2026-12-10.json", [])), 2)

    def test_save_hour_graph(self):
        self.store.save_hour_graph({"chart": "melon_hot100_graph", "rank_time": "2026-12-10T22:00+09:00",
                                    "x_labels": [], "ent_x_labels": [], "songs": []})
        self.assertTrue(os.path.exists(self.p("hour_graph", "2026-12-10", "22.json")))

    def test_has_hour_graph(self):
        hour = datetime(2026, 12, 10, 22, 0, tzinfo=KST)
        self.assertFalse(self.store.has_hour_graph(hour))
        self.store.save_hour_graph({"chart": "melon_hot100_graph", "rank_time": "2026-12-10T22:05+09:00",
                                    "x_labels": [], "ent_x_labels": [], "songs": []})
        self.assertTrue(self.store.has_hour_graph(hour))
        self.assertFalse(self.store.has_hour_graph(datetime(2026, 12, 10, 21, 0, tzinfo=KST)))

    def test_append_report_dedup_same_slot(self):
        r = {"song_id": "9", "recent_time": "2026-12-10T22:00+09:00", "listeners": 10}
        slot = datetime(2026, 12, 10, 22, 10, tzinfo=KST)
        self.store.append_report(r, slot)
        self.store.append_report(r, slot)
        self.store.append_report(r, datetime(2026, 12, 10, 22, 20, tzinfo=KST))
        items = self.store.read_json("reports/9/2026-12-10.json", [])
        self.assertEqual([i["slot"] for i in items],
                         ["2026-12-10T22:10+09:00", "2026-12-10T22:20+09:00"])

    def test_append_top3_dedup_by_slot_rank(self):
        slot = datetime(2026, 12, 10, 22, 10, tzinfo=KST)
        rows = [{"slot": "2026-12-10T22:10+09:00", "rank": i, "song_id": str(i), "title": "t",
                 "artist": "a", "listeners": 1, "prediction": None} for i in (1, 2, 3)]
        self.store.append_top3(slot, rows)
        self.store.append_top3(slot, rows)
        self.assertEqual(len(self.store.read_json("top3/2026-12-10.json", [])), 3)

    def test_append_song_record_dedup_and_month_file(self):
        rec = {"type": "rank", "time": "2026-12-10T22:00+09:00", "chart": "melon_top100", "rank": 5, "rank_change": 1}
        self.store.append_song_record("k", rec)
        self.store.append_song_record("k", rec)
        self.store.append_song_record("k", {**rec, "chart": "melon_realtime"})
        self.store.append_song_record("k", {"type": "listeners", "time": rec["time"], "listeners": 3})
        self.assertEqual(len(self.store.read_json("songs/k/2026-12.json", [])), 3)

    def test_atomic_write_leaves_valid_json(self):
        self.store.write_json("a.json", {"v": 1})
        with mock.patch("collector.store.json.dump", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.store.write_json("a.json", {"v": 2})
        self.assertEqual(self.store.read_json("a.json", None), {"v": 1})
        self.assertEqual(os.listdir(self.root), ["a.json"])

    def test_atomic_write_unserializable_cleans_temp(self):
        with self.assertRaises(TypeError):
            self.store.write_json("b.json", {"v": object()})
        self.assertEqual(os.listdir(self.root), [])

    def test_read_json_missing_and_corrupt(self):
        self.assertEqual(self.store.read_json("nope.json", []), [])
        with open(self.p("bad.json"), "w") as f:
            f.write("{oops")
        self.assertEqual(self.store.read_json("bad.json", {"d": 1}), {"d": 1})

    def test_write_latest(self):
        self.store.write_latest({"updated_at": "x"})
        self.assertEqual(self.store.read_json("latest.json", None), {"updated_at": "x"})

    def test_prune_deletes_old_detail_keeps_charts(self):
        for rel in ("reports/x/2026-11-09.json", "reports/x/2026-11-10.json",
                    "five/2026-11-09.json", "five/2026-11-10.json",
                    "charts/melon_top100/2026-01-01/00.json", "hour_graph/2026-01-01/00.json",
                    "top3/2026-01-01.json", "reports/x/notes.json"):
            self.store.write_json(rel, [])
        self.store.prune(date(2026, 12, 10))
        self.assertFalse(os.path.exists(self.p("reports/x/2026-11-09.json")))
        self.assertFalse(os.path.exists(self.p("five/2026-11-09.json")))
        for rel in ("reports/x/2026-11-10.json", "five/2026-11-10.json",
                    "charts/melon_top100/2026-01-01/00.json", "hour_graph/2026-01-01/00.json",
                    "top3/2026-01-01.json", "reports/x/notes.json"):
            self.assertTrue(os.path.exists(self.p(rel)), rel)

    def _top_five(self, n, five_time="21"):
        return {"chart": "melon_top_five", "five_time": five_time,
                "songs": [{"rank": 1, "song_id": "1", "score": 1.0, "points": [1.0] * n}]}

    def test_top_five_file_by_five_time(self):
        self.store.save_top_five(datetime(2026, 12, 11, 20, 5, tzinfo=KST), self._top_five(3, "21"))
        got = self.store.read_json("five_top/2026-12-11/21.json", None)
        self.assertEqual(got["slot"], "2026-12-11T20:05+09:00")
        self.assertEqual(os.listdir(self.p("five_top", "2026-12-11")), ["21.json"])

    def test_top_five_five_time_next_day(self):
        self.store.save_top_five(datetime(2026, 12, 11, 23, 55, tzinfo=KST), self._top_five(12, "0"))
        self.assertTrue(os.path.exists(self.p("five_top", "2026-12-12", "00.json")))
        self.assertFalse(os.path.exists(self.p("five_top", "2026-12-11")))

    def test_top_five_overwrites_same_cycle(self):
        a = datetime(2026, 12, 11, 20, 5, tzinfo=KST)
        b = datetime(2026, 12, 11, 20, 10, tzinfo=KST)
        self.store.save_top_five(a, self._top_five(3, "21"))
        self.store.save_top_five(b, self._top_five(4, "21"))
        self.assertEqual(os.listdir(self.p("five_top", "2026-12-11")), ["21.json"])
        got = self.store.read_json("five_top/2026-12-11/21.json", None)
        self.assertEqual(got["slot"], "2026-12-11T20:10+09:00")
        self.assertEqual(len(got["songs"][0]["points"]), 4)

    def test_top_five_bad_five_time_raises(self):
        for bad in (None, "", "abc", "24", "-1"):
            with self.assertRaises(ParseError, msg=repr(bad)):
                self.store.save_top_five(datetime(2026, 12, 11, 20, 5, tzinfo=KST), self._top_five(3, bad))
        self.assertFalse(os.path.exists(self.p("five_top")))

    def test_prune_removes_old_five_top_days(self):
        for rel in ("five_top/2026-11-09/10.json", "five_top/2026-11-09/11.json",
                    "five_top/2026-11-10/10.json", "five_top/memo/x.json"):
            self.store.write_json(rel, {})
        self.store.prune(date(2026, 12, 10))
        self.assertFalse(os.path.exists(self.p("five_top", "2026-11-09")))
        self.assertTrue(os.path.exists(self.p("five_top", "2026-11-10", "10.json")))
        self.assertTrue(os.path.exists(self.p("five_top", "memo", "x.json")))

    def test_save_predict_sorted_by_rank(self):
        doc = {"slot": "2026-12-10T18:30+09:00", "recent_time": None, "mode": "full", "complete": True,
               "requested": 2, "rows": [{"rank": 5, "song_id": "b"}, {"rank": 1, "song_id": "a"}]}
        self.store.save_predict(datetime(2026, 12, 10, 18, 30, tzinfo=KST), doc)
        got = self.store.read_json("predict/2026-12-10/18-30.json", None)
        self.assertEqual([r["rank"] for r in got["rows"]], [1, 5])
        self.assertEqual(got["complete"], True)

    def test_prune_predict_keeps_50(self):
        for rel in ("predict/2026-11-09/18-30.json", "predict/2026-11-09/18-40.json",
                    "predict/2026-11-09/18-50.json", "predict/2026-11-10/18-30.json",
                    "predict/memo/18-30.json"):
            self.store.write_json(rel, {})
        self.store.prune(date(2026, 12, 10))
        self.assertFalse(os.path.exists(self.p("predict", "2026-11-09", "18-30.json")))
        self.assertFalse(os.path.exists(self.p("predict", "2026-11-09", "18-40.json")))
        self.assertTrue(os.path.exists(self.p("predict", "2026-11-09", "18-50.json")))
        self.assertTrue(os.path.exists(self.p("predict", "2026-11-10", "18-30.json")))
        self.assertTrue(os.path.exists(self.p("predict", "memo", "18-30.json")))

    def test_prune_downsamples_old_song_month(self):
        recs = [
            {"type": "listeners", "time": "2026-10-05T22:00+09:00", "listeners": 1},
            {"type": "listeners", "time": "2026-10-05T22:10+09:00", "listeners": 2},
            {"type": "five", "time": "2026-10-05T22:05+09:00", "score": 1.0, "rank": 3},
            {"type": "five", "time": "2026-10-05T23:00+09:00", "score": 1.0, "rank": 3},
            {"type": "rank", "time": "2026-10-05T22:10+09:00", "chart": "c", "rank": 1, "rank_change": 0},
            {"type": "prediction", "time": "2026-10-05T22:10+09:00", "rank": 2},
        ]
        self.store.write_json("songs/k/2026-10.json", recs)
        self.store.write_json("songs/k/2026-11.json", recs)  # 11월은 컷오프 달: 유지
        self.store.write_json("songs/k/2026-12.json", recs)
        self.store.prune(date(2026, 12, 10))
        got = self.store.read_json("songs/k/2026-10.json", [])
        self.assertEqual([(r["type"], r["time"][11:16]) for r in got],
                         [("listeners", "22:00"), ("five", "23:00"), ("rank", "22:10"), ("prediction", "22:10")])
        self.assertEqual(len(self.store.read_json("songs/k/2026-11.json", [])), 6)
        self.assertEqual(len(self.store.read_json("songs/k/2026-12.json", [])), 6)

    def test_korean_saved_as_utf8_text(self):
        self.store.save_snapshot(snap())
        with open(self.p("charts", "melon_top100", "2026-12-10", "22.json"), "rb") as f:
            self.assertIn("리센느".encode("utf-8"), f.read())


    def test_daily_save_has_and_latest(self):
        a = snap("genie_daily", "2026-12-09T00:00+09:00", "a")
        b = snap("genie_daily", "2026-12-10T00:00+09:00", "b")
        self.assertIsNone(self.store.latest_daily("genie_daily"))
        self.assertFalse(self.store.has_daily("genie_daily", date(2026, 12, 9)))
        self.assertTrue(self.store.save_daily(a))
        self.assertTrue(os.path.exists(self.p("charts", "genie_daily", "2026-12-09", "daily.json")))
        self.assertTrue(self.store.has_daily("genie_daily", date(2026, 12, 9)))
        self.assertFalse(self.store.has_daily("genie_daily", date(2026, 12, 10)))
        self.assertFalse(self.store.save_daily(snap("genie_daily", "2026-12-09T00:00+09:00", "other")))
        self.assertEqual(self.store.latest_daily("genie_daily"), a)  # 덮어쓰지 않음
        self.assertTrue(self.store.save_daily(b))
        self.assertEqual(self.store.latest_daily("genie_daily"), b)
        self.assertIsNone(self.store.latest_daily("vibe_today"))

    def test_daily_does_not_disturb_latest_snapshot(self):
        self.store.save_daily(snap("melon_daily", "2026-12-10T00:00+09:00"))
        self.assertIsNone(self.store.latest_snapshot("melon_daily"))

    def test_has_chart_graph_false_when_users_null(self):
        h = datetime(2026, 12, 11, 18, 0, tzinfo=KST)
        g = {"chart": "melon_chart_graph", "rank_time": "2026-12-11T18:00+09:00", "x_labels": [],
             "songs": [{"rank": 1, "song_id": "A", "users": None}, {"rank": 2, "song_id": "B", "users": 5}]}
        self.store.save_chart_graph(g)
        self.assertFalse(self.store.has_chart_graph(h))
        g["songs"][0]["users"] = 7
        self.store.save_chart_graph(g)
        self.assertTrue(self.store.has_chart_graph(h))

    def test_chart_graph_saved_by_rank_hour(self):
        g = {"chart": "melon_chart_graph", "rank_time": "2026-12-11T18:00+09:00", "x_labels": [],
             "songs": [{"rank": 1, "song_id": "A", "users": 10}]}
        self.store.save_chart_graph(g)
        self.assertTrue(os.path.exists(self.p("users", "2026-12-11", "18.json")))
        self.assertTrue(self.store.has_chart_graph(datetime(2026, 12, 11, 18, 0, tzinfo=KST)))
        self.assertFalse(self.store.has_chart_graph(datetime(2026, 12, 11, 17, 0, tzinfo=KST)))


if __name__ == "__main__":
    unittest.main()
