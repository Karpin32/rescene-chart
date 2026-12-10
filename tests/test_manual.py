import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from collector import manual
from collector.latest import _youtube_cell
from collector.songs import load_songs
from collector.store import Store

SONGS = load_songs()


class ParseRanksTest(unittest.TestCase):
    def test_parse_ranks_ok(self):
        self.assertEqual(manual.parse_ranks("With=7, LOVE ATTACK=11", SONGS), {"with": 7, "love-attack": 11})

    def test_key_subtitle_and_spacing(self):
        got = manual.parse_ranks(" love-attack = 3 , 백화요란=5 ", SONGS)
        self.assertEqual(got, {"love-attack": 3, "백화요란": 5})
        self.assertEqual(manual.parse_ranks("Inside Out=9", SONGS), {"백화요란": 9})

    def test_unknown_song_error_names_it(self):
        with self.assertRaises(ValueError) as cm:
            manual.parse_ranks("Withh=7", SONGS)
        self.assertIn("Withh", str(cm.exception))

    def test_rank_out_of_range(self):
        for text in ("With=0", "With=101", "With=abc", "With"):
            with self.assertRaises(ValueError, msg=text):
                manual.parse_ranks(text, SONGS)

    def test_duplicate_and_empty(self):
        with self.assertRaises(ValueError) as cm:
            manual.parse_ranks("With=7, with=8", SONGS)
        self.assertIn("with=8", str(cm.exception))
        for text in ("", "  ", " , "):
            with self.assertRaises(ValueError):
                manual.parse_ranks(text, SONGS)


class PeriodTest(unittest.TestCase):
    def test_period_must_be_fri_to_thu(self):
        manual.validate_period("2026-11-27", "2026-12-03")
        for s, e in (("2026-11-28", "2026-12-04"), ("2026-11-27", "2026-12-04"),
                     ("2026-11-27", "2026-12-10"), ("2026/11/27", "2026-12-03"), ("x", "y")):
            with self.assertRaises(ValueError, msg=(s, e)):
                manual.validate_period(s, e)


class SaveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(self.tmp.name)

    def run_cli(self, start, end, ranks):
        out = io.StringIO()
        with redirect_stdout(out):
            code = manual.main(["youtube", "--start", start, "--end", end, "--ranks", ranks, "--data", self.tmp.name])
        return code, out.getvalue()

    def test_saved_file_and_latest_period(self):
        code, out = self.run_cli("2026-11-27", "2026-12-03", "With=7, LOVE ATTACK=11")
        self.assertEqual(code, 0)
        path = os.path.join(self.tmp.name, "manual", "youtube_kr_weekly", "2026-12-03.json")
        self.assertTrue(os.path.exists(path))
        self.assertIn("2026-12-03.json", out)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["period"], "2026-11-27~2026-12-03")
        self.assertEqual(data["ranks"], {"with": 7, "love-attack": 11})
        self.assertIn("entered_at", data)
        cell = _youtube_cell(self.store, {"key": "with"})
        self.assertEqual(cell, {"rank": 7, "rank_change": None, "rank_time": "2026-12-03T00:00+09:00",
                                "period": "2026-11-27~2026-12-03"})
        self.assertIsNone(_youtube_cell(self.store, {"key": "mood"}))

    def test_rank_change_vs_previous_week(self):
        self.run_cli("2026-11-20", "2026-11-26", "With=10, Mood=4")
        self.run_cli("2026-11-27", "2026-12-03", "With=7, LOVE ATTACK=11")
        self.assertEqual(_youtube_cell(self.store, {"key": "with"})["rank_change"], 3)
        self.assertIsNone(_youtube_cell(self.store, {"key": "love-attack"})["rank_change"])

    def test_gap_week_gives_no_change(self):
        self.run_cli("2026-11-13", "2026-11-19", "With=10")
        self.run_cli("2026-11-27", "2026-12-03", "With=7")
        self.assertIsNone(_youtube_cell(self.store, {"key": "with"})["rank_change"])

    def test_overwrite_noted(self):
        self.run_cli("2026-11-27", "2026-12-03", "With=7")
        code, out = self.run_cli("2026-11-27", "2026-12-03", "With=8")
        self.assertEqual(code, 0)
        self.assertIn("덮어", out)
        self.assertEqual(_youtube_cell(self.store, {"key": "with"})["rank"], 8)

    def test_error_returns_1_and_saves_nothing(self):
        code, out = self.run_cli("2026-11-28", "2026-12-04", "With=7")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "manual")))

    def test_no_files_gives_none(self):
        self.assertIsNone(_youtube_cell(self.store, {"key": "with"}))


if __name__ == "__main__":
    unittest.main()
