import unittest

from collector.select import select_predict_targets, select_report_targets
from collector.songs import load_songs

SONGS = load_songs()
BY_KEY = {s["key"]: s for s in SONGS}


def entry(rank, song_id, title="x", artist="other", artist_ids=None):
    return {"rank": rank, "song_id": str(song_id), "title": title, "artist": artist,
            "artist_ids": artist_ids or [], "rank_change": None, "is_new": False}


def snap(chart, entries):
    return {"chart": chart, "rank_time": "2026-12-10T10:00+09:00", "entries": entries}


def rescene(rank, key, idx=0):
    s = BY_KEY[key]
    return entry(rank, s["melon_ids"][idx], s["title"], "RESCENE", ["3709231"])


def filler(start, n):
    return [entry(start + i, 900000 + start + i) for i in range(n)]


class SelectTest(unittest.TestCase):
    def test_rescene_in_realtime_only_is_selected(self):
        snaps = {"melon_top100": snap("melon_top100", filler(1, 5)),
                 "melon_realtime": snap("melon_realtime", [rescene(40, "dragon")]),
                 "melon_hot100_d100": None}
        rows = select_report_targets(SONGS, snaps)
        rescene_rows = [r for r in rows if r["reason"] == "rescene"]
        self.assertEqual(rescene_rows, [{"song_id": "603712837", "key": "dragon", "reason": "rescene"}])

    def test_cap_10_newest_first(self):
        keys = ["dragon", "meme", "with", "finest-thing", "pretty-girl", "runaway", "busy-boy",
                "mvp", "hello-xo", "love-echo", "bloom", "heart-drop"]
        ents = [rescene(10 + i, k) for i, k in enumerate(keys)]
        snaps = {"melon_top100": snap("melon_top100", filler(1, 3) + ents)}
        rows = select_report_targets(SONGS, snaps)
        rescene_rows = [r for r in rows if r["reason"] == "rescene"]
        self.assertEqual(len(rescene_rows), 10)
        first4 = {r["key"] for r in rescene_rows[:4]}
        self.assertEqual(first4, {"dragon", "meme", "with", "finest-thing"})
        self.assertNotIn("bloom", {r["key"] for r in rows})

    def test_top3_not_counted_in_cap(self):
        keys = ["dragon", "meme", "with", "finest-thing", "pretty-girl", "runaway", "busy-boy",
                "mvp", "hello-xo", "love-echo"]
        ents = [rescene(10 + i, k) for i, k in enumerate(keys)]
        snaps = {"melon_top100": snap("melon_top100", filler(1, 3) + ents)}
        rows = select_report_targets(SONGS, snaps)
        self.assertEqual(len(rows), 13)
        self.assertEqual([r["reason"] for r in rows[10:]], ["top3"] * 3)
        self.assertEqual([r["song_id"] for r in rows[10:]], ["900001", "900002", "900003"])
        self.assertTrue(all(r["key"] is None for r in rows[10:]))

    def test_rescene_in_top3_merged_as_both(self):
        ents = [entry(1, 900001), rescene(2, "meme"), entry(3, 900003)]
        snaps = {"melon_top100": snap("melon_top100", ents)}
        rows = select_report_targets(SONGS, snaps)
        self.assertEqual(rows, [
            {"song_id": "603712836", "key": "meme", "reason": "both"},
            {"song_id": "900001", "key": None, "reason": "top3"},
            {"song_id": "900003", "key": None, "reason": "top3"}])

    def test_rescene_cut_by_cap_but_in_top3_still_appears_as_both(self):
        keys = ["dragon", "meme", "with", "finest-thing", "pretty-girl", "runaway", "busy-boy",
                "mvp", "hello-xo", "love-echo"]
        ents = [entry(1, 900001), entry(2, 900002), rescene(3, "yoyo")]
        ents += [rescene(10 + i, k) for i, k in enumerate(keys)]
        rows = select_report_targets(SONGS, {"melon_top100": snap("melon_top100", ents)})
        self.assertEqual(len(rows), 13)
        self.assertEqual(rows[-1], {"song_id": "37264967", "key": "yoyo", "reason": "both"})

    def test_yoyo_uses_charting_id(self):
        ents = [rescene(30, "yoyo", 1)]
        rows = select_report_targets(SONGS, {"melon_realtime": snap("melon_realtime", ents)})
        self.assertEqual(rows, [{"song_id": "37348528", "key": "yoyo", "reason": "rescene"}])

    def test_yoyo_both_ids_uses_better_rank(self):
        a = snap("melon_top100", [rescene(50, "yoyo", 0)])
        b = snap("melon_realtime", [rescene(20, "yoyo", 1)])
        rows = select_report_targets(SONGS, {"melon_top100": a, "melon_realtime": b})
        self.assertEqual([r["song_id"] for r in rows], ["37348528"])

    def test_no_top100_no_top3(self):
        snaps = {"melon_top100": None,
                 "melon_realtime": snap("melon_realtime", filler(1, 3) + [rescene(5, "with")]),
                 "melon_hot100_d100": None}
        rows = select_report_targets(SONGS, snaps)
        self.assertEqual(rows, [{"song_id": "603712834", "key": "with", "reason": "rescene"}])

    def _top100_with_rescene_at_45(self):
        ents = filler(1, 44) + [rescene(45, "with")] + filler(46, 55)
        return {"melon_top100": snap("melon_top100", ents)}

    def test_predict_targets_keep_rescene_and_top3_first(self):
        snaps = self._top100_with_rescene_at_45()
        base = select_report_targets(SONGS, snaps)
        rows = select_predict_targets(SONGS, snaps, limit=100)
        self.assertEqual(len(base), 4)  # 리센느 1곡 + TOP3 3곡
        self.assertEqual(rows[:4], base)
        self.assertEqual([r["song_id"] for r in rows[4:8]], ["900004", "900005", "900006", "900007"])
        self.assertTrue(all(r["reason"] == "top100" for r in rows[4:]))
        ids = [r["song_id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(rows), 100)  # 100곡 전부, 중복 없음
        self.assertEqual(rows[4]["key"], None)

    def test_predict_targets_reduced_limit(self):
        snaps = self._top100_with_rescene_at_45()
        rows = select_predict_targets(SONGS, snaps, limit=30)
        top = [r for r in rows if r["reason"] == "top100"]
        self.assertEqual(len(top), 27)  # 4~30위 (1~3위는 TOP3로 앞에 있음)
        self.assertEqual(top[-1]["song_id"], "900030")
        self.assertIn("with", {r["key"] for r in rows})  # 45위 리센느 곡은 그대로 들어간다

    def test_predict_targets_top100_rescene_song_keeps_key(self):
        keys = ["dragon", "meme", "with", "finest-thing", "pretty-girl", "runaway", "busy-boy",
                "mvp", "hello-xo", "love-echo", "bloom"]
        ents = filler(1, 3) + [rescene(10 + i, k) for i, k in enumerate(keys)]
        rows = select_predict_targets(SONGS, {"melon_top100": snap("melon_top100", ents)}, limit=100)
        priority = [r for r in rows if r["reason"] == "rescene"]
        self.assertEqual(len(priority), 11)
        self.assertIn("bloom", {r["key"] for r in rows[:11]})

    def test_predict_targets_without_top100(self):
        snaps = {"melon_top100": None,
                 "melon_realtime": snap("melon_realtime", filler(1, 3) + [rescene(5, "with")]),
                 "melon_hot100_d100": None}
        self.assertEqual(select_predict_targets(SONGS, snaps, limit=100), select_report_targets(SONGS, snaps))


if __name__ == "__main__":
    unittest.main()
