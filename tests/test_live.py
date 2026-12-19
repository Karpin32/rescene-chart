import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta

from collector import live
from collector.store import Store
from collector.timeutil import KST, fmt

SONGS = [
    {"key": "meme", "title": "밈", "melon_ids": ["B"], "bugs_ids": [], "flo_ids": [], "spotify_ids": []},
]


def kst(*a):
    return datetime(*a, tzinfo=KST)


def entry(rank, sid, title="t", **kw):
    return {"rank": rank, "song_id": sid, "title": title, "artist": "가수", "artist_ids": [],
            "rank_change": 0, "is_new": False, **kw}


def top100(rank_time, entries):
    return {"chart": "melon_top100", "rank_time": rank_time, "entries": entries}


def pred(slot, rows, **kw):
    return {"slot": slot, "mode": "full", "complete": True, "requested": 100, "targets": 100,
            "failed": 0, "top100_time": None, "rows": rows, **kw}


def prow(rank, sid, listeners, prediction):
    return {"rank": rank, "song_id": sid, "listeners": listeners, "prediction": prediction,
            "recent_time": None}


class LiveTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = Store(self._tmp.name)

    def put_top(self, rank_time, entries):
        self.store.save_snapshot(top100(rank_time, entries))

    def put_pred(self, day, name, doc):
        self.store.write_json(f"predict/{day}/{name}.json", doc)

    def test_top100_joins_listeners_and_rescene(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A", album_img="http://x/a.jpg"), entry(2, "B")])
        self.put_pred("2026-12-11", "20-30", pred("2026-12-11T20:30+09:00",
                                                  [prow(1, "A", 3905, 1), prow(2, "B", 100, 2)]))
        doc = live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertEqual(doc["rank_time"], "2026-12-11T20:00+09:00")
        self.assertEqual(doc["listeners_time"], "2026-12-11T20:30+09:00")
        self.assertEqual(doc["entries"][0]["listeners"], 3905)
        self.assertEqual(doc["entries"][0]["album_img"], "http://x/a.jpg")
        self.assertIsNone(doc["entries"][0]["rescene_key"])
        self.assertEqual(doc["entries"][1]["rescene_key"], "meme")

    def test_listeners_before_30_use_previous_hour_50(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        self.put_pred("2026-12-11", "19-50", pred("2026-12-11T19:50+09:00", [prow(1, "A", 7, 1)]))
        doc = live.build_top100(kst(2026, 12, 11, 20, 5), self.store, SONGS)
        self.assertEqual(doc["listeners_time"], "2026-12-11T19:50+09:00")
        self.assertEqual(doc["entries"][0]["listeners"], 7)

    def test_listeners_missing_song_is_none(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A"), entry(2, "B")])
        self.put_pred("2026-12-11", "20-30", pred("2026-12-11T20:30+09:00", [prow(1, "A", 0, 1)]))
        doc = live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertEqual(doc["entries"][0]["listeners"], 0)
        self.assertIsNone(doc["entries"][1]["listeners"])

    def test_old_snapshot_without_album_img(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        doc = live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertIsNone(doc["entries"][0]["album_img"])
        self.assertIsNone(doc["listeners_time"])

    def test_top100_five_and_hot100_five(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A", "제목A")])
        self.store.write_json("five_top/2026-12-11/21.json", {
            "five_time": "21", "slot": "2026-12-11T20:35+09:00",
            "songs": [{"rank": 1, "song_id": "A", "score": 3.63, "points": [3.95]},
                      {"rank": 2, "song_id": "Z", "score": 1.0, "points": [1.0]}]})
        self.store.write_json("five/2026-12-11.json", [
            {"rank_time": "2026-12-11T20:30+09:00", "songs": [], "x": 1},
            {"rank_time": "2026-12-11T20:35+09:00", "songs": [{"rank": 1, "song_id": "H"}], "x": 2}])
        doc = live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertEqual(doc["five"]["five_time"], "21")
        self.assertEqual(doc["five"]["songs"][0]["title"], "제목A")
        self.assertIsNone(doc["five"]["songs"][1]["title"])
        self.assertEqual(doc["hot100_five"], {"rank_time": "2026-12-11T20:35+09:00",
                                              "songs": [{"rank": 1, "song_id": "H"}]})

    def _five_boundary(self, now):
        self.put_top("2026-12-11T23:00+09:00", [entry(1, "A")])
        self.store.write_json("five_top/2026-12-11/23.json", {
            "five_time": "23", "slot": "2026-12-11T22:55+09:00", "songs": []})
        self.store.write_json("five_top/2026-12-12/00.json", {
            "five_time": "0", "slot": "2026-12-11T23:55+09:00", "songs": []})
        return live.build_top100(now, self.store, SONGS)["five"]

    def test_five_picks_next_day_file_at_2355(self):
        five = self._five_boundary(kst(2026, 12, 11, 23, 55))
        self.assertEqual(five["five_time"], "0")

    def test_five_picks_23_file_at_2305(self):
        five = self._five_boundary(kst(2026, 12, 11, 23, 5))
        self.assertEqual(five["five_time"], "23")

    def test_top100_none_when_no_snapshot(self):
        self.assertIsNone(live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS))

    def test_predict_before_30_has_empty_slots(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        # 직전 시간 파일은 쓰지 않는다
        self.put_pred("2026-12-11", "19-50", pred("2026-12-11T19:50+09:00", [prow(1, "A", 7, 1)]))
        doc = live.build_predict(kst(2026, 12, 11, 20, 10), self.store, SONGS)
        self.assertEqual(doc["target_time"], "2026-12-11T21:00+09:00")
        self.assertEqual(doc["top100_time"], "2026-12-11T20:00+09:00")
        self.assertEqual(doc["slots"], {"30": None, "40": None, "50": None})
        self.assertTrue(all(r["p30"] is None for r in doc["rows"]))

    def test_predict_merges_30_40(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A"), entry(2, "B")])
        self.put_pred("2026-12-11", "20-30", pred("2026-12-11T20:30+09:00",
                                                  [prow(1, "A", 1, 2), prow(2, "B", 1, 5)]))
        self.put_pred("2026-12-11", "20-40", pred("2026-12-11T20:40+09:00", [prow(1, "A", 1, 1)],
                                                  complete=False, targets=60))
        doc = live.build_predict(kst(2026, 12, 11, 20, 45), self.store, SONGS)
        a = doc["rows"][0]
        self.assertEqual((a["p30"], a["p40"], a["p50"]), (2, 1, None))
        self.assertFalse(doc["slots"]["40"]["complete"])
        self.assertEqual(doc["slots"]["40"]["targets"], 60)
        self.assertEqual(doc["slots"]["30"]["time"], "2026-12-11T20:30+09:00")
        self.assertIsNone(doc["rows"][1]["p40"])
        self.assertEqual(doc["rows"][1]["p30"], 5)

    def _setup_hits(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A"), entry(2, "B", "비")])
        self.store.write_json("charts/melon_top100/2026-12-11/20.json", top100(
            "2026-12-11T20:00+09:00", [entry(1, "A"), entry(4, "B")]))
        self.put_pred("2026-12-11", "19-50", pred("2026-12-11T19:50+09:00", [
            prow(1, "A", 1, 1), prow(2, "B", 1, 3), prow(3, "C", 1, 50), prow(4, "D", 1, None)]))

    def test_record_hits_counts_exact_within1_and_dropped(self):
        self._setup_hits()
        live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
        rec = self.store.read_json("predict_hits/2026-12.json", [])
        self.assertEqual(rec[0]["hour"], "2026-12-11T20:00+09:00")
        self.assertEqual((rec[0]["total"], rec[0]["exact"], rec[0]["within1"]), (3, 1, 2))
        self.assertIn({"song_id": "C", "predicted": 50, "actual": None}, rec[0]["rows"])
        self.assertNotIn("D", [r["song_id"] for r in rec[0]["rows"]])

    def test_record_hits_saves_title_from_previous_hour_chart(self):
        self._setup_hits()
        self.store.write_json("charts/melon_top100/2026-12-11/19.json", top100(
            "2026-12-11T19:00+09:00", [entry(1, "A", "가"), entry(50, "C", "차트밖곡")]))
        live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
        rec = self.store.read_json("predict_hits/2026-12.json", [])
        c = [r for r in rec[0]["rows"] if r["song_id"] == "C"][0]
        self.assertIsNone(c["actual"])
        self.assertEqual(c["title"], "차트밖곡")

    def test_hits_summary_prefers_saved_title_and_handles_old_rows(self):
        self.put_top("2026-12-02T10:00+09:00", [entry(1, "A", "기준제목")])
        self.store.write_json("predict_hits/2026-12.json", [{
            "hour": "2026-12-02T10:00+09:00", "total": 2, "exact": 0, "within1": 0,
            "rows": [{"song_id": "Z", "title": "저장제목", "predicted": 5, "actual": None},
                     {"song_id": "A", "predicted": 1, "actual": 2}]}])
        rows = live.build_predict(kst(2026, 12, 2, 10, 5), self.store, SONGS)["hits"]["last"]["rows"]
        self.assertEqual(rows[0]["title"], "저장제목")
        self.assertEqual(rows[1]["title"], "기준제목")

    def test_record_hits_once_per_hour(self):
        self._setup_hits()
        live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
        live.record_hits(kst(2026, 12, 11, 20, 10), self.store)
        self.assertEqual(len(self.store.read_json("predict_hits/2026-12.json", [])), 1)

    def test_record_hits_midnight_uses_previous_day_2350(self):
        self.put_pred("2026-12-31", "23-50", pred("2026-12-31T23:50+09:00", [prow(1, "A", 1, 1)]))
        self.put_top("2027-01-01T00:00+09:00", [entry(1, "A")])
        live.record_hits(kst(2027, 1, 1, 0, 5), self.store)
        rec = self.store.read_json("predict_hits/2027-01.json", [])
        self.assertEqual(len(rec), 1)
        self.assertEqual(rec[0]["exact"], 1)

    def test_record_hits_skips_without_files(self):
        live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
        self.assertEqual(self.store.read_json("predict_hits/2026-12.json", None), None)
        # 예측만 있고 순위표가 없어도 기록하지 않는다
        self.put_pred("2026-12-11", "19-50", pred("2026-12-11T19:50+09:00", [prow(1, "A", 1, 1)]))
        live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
        self.assertEqual(self.store.read_json("predict_hits/2026-12.json", None), None)

    def test_predict_hits_summary_24h_7d(self):
        self.put_top("2026-12-02T10:00+09:00", [entry(1, "A", "제목")])
        slot = kst(2026, 12, 2, 10, 5)

        def line(dt, total):
            return {"hour": fmt(dt), "total": total, "exact": total - 1, "within1": total,
                    "rows": [{"song_id": "A", "predicted": 1, "actual": 2}]}
        self.store.write_json("predict_hits/2026-11.json", [
            line(kst(2026, 11, 25, 9, 0), 1000),   # 7일 밖
            line(kst(2026, 11, 26, 11, 0), 10)])   # 7일 안(168h 전보다 나중)
        self.store.write_json("predict_hits/2026-12.json", [
            line(kst(2026, 12, 1, 9, 0), 20),      # 24h 밖, 7d 안
            line(kst(2026, 12, 1, 11, 0), 30),     # 24h 안
            line(kst(2026, 12, 2, 10, 0), 40)])    # 최근 줄
        doc = live.build_predict(slot, self.store, SONGS)
        h = doc["hits"]
        self.assertEqual(h["last"]["hour"], "2026-12-02T10:00+09:00")
        self.assertEqual(h["last"]["rows"][0]["title"], "제목")
        self.assertEqual(h["h24"], {"hours": 2, "total": 70, "exact": 68, "within1": 70})
        self.assertEqual(h["d7"], {"hours": 4, "total": 100, "exact": 96, "within1": 100})

    def test_hits_empty(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        doc = live.build_predict(kst(2026, 12, 11, 20, 10), self.store, SONGS)
        self.assertIsNone(doc["hits"]["last"])
        self.assertEqual(doc["hits"]["h24"], {"hours": 0, "total": 0, "exact": 0, "within1": 0})

    # ---- users / write_live ----
    def put_users(self, hour, songs, day=None):
        d, h = hour
        self.store.write_json(f"users/{d}/{h:02d}.json", {
            "rank_time": f"{d}T{h:02d}:00+09:00", "x_labels": [],
            "songs": [{"rank": r, "song_id": sid, "users": u, "female": 55, "male": 45,
                       "ages": {"10": 10, "20": 40, "30": 25, "40": 15, "50": 7, "60": 3},
                       "points": [], "album_img": "http://x/" + sid} for r, sid, u in songs]})

    def put_rank(self, chart, d, h, entries):
        self.store.write_json(f"charts/{chart}/{d}/{h:02d}.json",
                              {"chart": chart, "rank_time": f"{d}T{h:02d}:00+09:00", "entries": entries})

    def _users_setup(self):
        self.put_users(("2026-12-11", 21), [(1, "A", 270100), (2, "B", 5000), (3, "C", 4000)])
        self.put_users(("2026-12-11", 20), [(1, "A", 269401), (2, "B", 4900), (3, "C", 3900)])
        self.put_users(("2026-12-10", 21), [(1, "X", 251000), (2, "Y", 1)])

    def test_users_25_hours_newest_first(self):
        self._users_setup()
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        hours = doc["songs"][0]["hours"]
        self.assertEqual(len(hours), 25)
        self.assertEqual(hours[0]["time"], "2026-12-11T21:00+09:00")
        self.assertEqual(hours[-1]["time"], "2026-12-10T21:00+09:00")
        self.assertEqual(hours[1]["users"], 269401)
        self.assertIsNone(hours[5]["users"])

    def test_users_rank_and_t100_outside_top3(self):
        self._users_setup()
        self.put_rank("melon_realtime", "2026-12-11", 19, [entry(5, "A")])
        self.put_rank("melon_top100", "2026-12-11", 19, [entry(4, "A")])
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        h = doc["songs"][0]["hours"][2]  # 19시
        self.assertEqual((h["rank"], h["t100"], h["users"]), (5, 4, None))

    def test_users_title_from_realtime_snapshot(self):
        self._users_setup()
        self.put_rank("melon_realtime", "2026-12-11", 20, [entry(1, "A", "제목A")])
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        s = doc["songs"][0]
        self.assertEqual((s["title"], s["artist"]), ("제목A", "가수"))
        self.assertEqual(s["album_img"], "http://x/A")
        self.assertEqual(s["female"], 55)
        self.assertIsNone(doc["songs"][1]["title"])

    def test_users_peak_since_start(self):
        self._users_setup()
        self.store.write_json("users_peak.json", {"A": {"users": 100, "time": "2026-12-01T10:00+09:00"},
                                                  "B": {"users": 99999, "time": "2026-12-01T10:00+09:00"}})
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        self.assertEqual(doc["songs"][0]["peak"], {"users": 270100, "time": "2026-12-11T21:00+09:00"})
        self.assertEqual(doc["songs"][1]["peak"], {"users": 99999, "time": "2026-12-01T10:00+09:00"})
        saved = self.store.read_json("users_peak.json", {})
        self.assertEqual(saved["A"]["users"], 270100)
        self.assertEqual(saved["B"]["users"], 99999)

    def test_users_by_rank_yesterday(self):
        self._users_setup()
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        self.assertEqual(doc["by_rank"][0], {"rank": 1, "now": 270100, "yesterday": 251000})
        self.assertEqual(doc["by_rank"][2]["yesterday"], None)  # 어제 3위 없음
        self.assertEqual(doc["rank_time"], "2026-12-11T21:00+09:00")
        self.assertEqual(doc["updated_at"], "2026-12-11T21:10+09:00")

    def test_users_by_rank_no_yesterday_file(self):
        self.put_users(("2026-12-11", 21), [(1, "A", 7)])
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        self.assertIsNone(doc["by_rank"][0]["yesterday"])

    def test_users_before_first_file_is_none(self):
        self.assertIsNone(live.build_users(kst(2026, 12, 11, 21, 10), self.store))

    def test_write_live_writes_version_last_with_hashes(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        self.store.write_latest({"updated_at": "x"})
        paths = live.write_live(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertEqual(paths[-1], "live/version.json")
        v = self.store.read_json("live/version.json", None)
        self.assertEqual(v["poll_ms"], 5000)
        self.assertRegex(v["files"]["live/top100.json"], r"^[0-9a-f]{12}$")
        self.assertRegex(v["files"]["latest.json"], r"^[0-9a-f]{12}$")

    def test_write_live_tracks_fresh_hourly_melon_snapshots(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        self.store.write_json("charts/melon_hot100_d100/2026-12-11/20.json", {"entries": []})
        self.store.write_json("charts/melon_realtime/2026-12-11/20.json", {"entries": []})
        live.write_live(kst(2026, 12, 11, 20, 0), self.store, SONGS)
        files = self.store.read_json("live/version.json", {})["files"]
        self.assertIn("charts/melon_hot100_d100/2026-12-11/20.json", files)
        self.assertIn("charts/melon_realtime/2026-12-11/20.json", files)

    def test_write_live_skips_missing_parts(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        paths = live.write_live(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertNotIn("live/users.json", paths)
        self.assertIsNone(self.store.read_json("live/users.json", None))
        v = self.store.read_json("live/version.json", None)
        self.assertNotIn("live/users.json", v["files"])
        self.assertNotIn("latest.json", v["files"])

    def test_write_live_part_failure_keeps_others(self):
        self.put_top("2026-12-11T20:00+09:00", [entry(1, "A")])
        with mock.patch("collector.live.build_users", side_effect=RuntimeError("boom")):
            paths = live.write_live(kst(2026, 12, 11, 20, 35), self.store, SONGS)
        self.assertIn("failed:users", paths)
        self.assertEqual(paths[-1], "live/version.json")
        self.assertIn("live/top100.json", paths)
        self.assertIn("live/predict.json", paths)
        v = self.store.read_json("live/version.json", None)
        self.assertIn("live/predict.json", v["files"])
        self.assertNotIn("live/users.json", v["files"])

    def test_users_yesterday_file_not_dict(self):
        self.put_users(("2026-12-11", 21), [(1, "A", 7)])
        self.store.write_json("users/2026-12-10/21.json", [1, 2])
        doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
        self.assertIsNone(doc["by_rank"][0]["yesterday"])

    def test_write_live_includes_users(self):
        self.put_top("2026-12-11T21:00+09:00", [entry(1, "A")])
        self._users_setup()
        paths = live.write_live(kst(2026, 12, 11, 21, 10), self.store, SONGS)
        self.assertIn("live/users.json", paths)
        self.assertIn("live/users.json", self.store.read_json("live/version.json", None)["files"])


if __name__ == "__main__":
    unittest.main()
