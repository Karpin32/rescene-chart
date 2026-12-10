import unittest

from collector.songs import (
    RESCENE_ARTIST_ID,
    best_rank,
    load_songs,
    match_entry,
    normalize_title,
    song_by_melon_id,
)


def entry(rank, song_id, title="x", artist="x", artist_ids=None):
    return {"rank": rank, "song_id": song_id, "title": title, "artist": artist,
            "artist_ids": artist_ids or [], "rank_change": None, "is_new": False}


class SongsTest(unittest.TestCase):
    def test_loads_26_songs(self):
        self.assertEqual(len(load_songs()), 26)

    def test_yoyo_has_two_melon_ids(self):
        m = song_by_melon_id(load_songs())
        self.assertIs(m["37264967"], m["37348528"])
        self.assertEqual(m["37264967"]["issue_date"], "2024-02-29")

    def test_keys_unique_and_follow_rule(self):
        keys = [s["key"] for s in load_songs()]
        self.assertEqual(len(set(keys)), 26)
        for k in ("love-attack", "with", "lucky-you", "백화요란", "yoyo", "in-my-lotion"):
            self.assertIn(k, keys)

    def test_best_rank_picks_higher_of_two_ids(self):
        a = entry(40, "37264967")
        b = entry(12, "37348528")
        self.assertEqual(best_rank([a, b])["rank"], 12)

    def test_match_by_melon_id(self):
        e = entry(3, "37928381")
        self.assertEqual(match_entry(load_songs(), e, "melon")["key"], "love-attack")

    def test_match_by_title_when_no_platform_id(self):
        e = entry(5, "999", "LOVE ATTACK", "RESCENE (리센느)")
        self.assertEqual(match_entry(load_songs(), e, "bugs")["key"], "love-attack")

    def test_no_match_for_other_artist_same_title(self):
        e = entry(5, "999", "Mood", "다른가수")
        self.assertIsNone(match_entry(load_songs(), e, "flo"))

    def test_normalize_title_drops_subtitle(self):
        self.assertEqual(normalize_title("백화요란 (Inside Out)"), "백화요란")
        self.assertEqual(normalize_title("LOVE ATTACK"), "loveattack")

    def test_artist_id_constant(self):
        self.assertEqual(RESCENE_ARTIST_ID, "3709231")


if __name__ == "__main__":
    unittest.main()
