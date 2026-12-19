import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime

from collector import reflect
from collector.timeutil import KST


def pred(ids, complete=None, targets=None):
    rows = [{"song_id": i, "prediction": 5, "rank": 7} for i in ids]
    return {"rows": rows, "complete": complete, "targets": targets}


class ReflectTest(unittest.TestCase):
    def test_first_time_only(self):
        doc = reflect.update({}, ["charts/melon_top100/2026-12-18/13.json", "users/2026-12-18/13.json"], "T1", lambda p: None)
        doc = reflect.update(doc, ["charts/melon_top100/2026-12-18/13.json"], "T2", lambda p: None)
        h = doc["hours"]["2026-12-18 13"]
        self.assertEqual(h["top100"], "T1")
        self.assertEqual(h["users"], "T1")

    def test_predict_early_then_full(self):
        watch = list(reflect.WATCH)
        other = [str(i) for i in range(40)]
        files = {}
        rd = lambda p: files.get(p)
        p = "predict/2026-12-18/13-30.json"
        files[p] = pred(other[:10])
        doc = reflect.update({}, [p], "T1", rd)
        files[p] = pred(other[:30] + watch[:2])
        doc = reflect.update(doc, [p], "T2", rd)
        files[p] = pred(other + watch[:2], complete=True, targets=42)
        doc = reflect.update(doc, [p], "T3", rd)
        files[p] = pred(other, complete=True, targets=40)  # 다 받은 뒤 바뀌어도 무시
        doc = reflect.update(doc, [p], "T4", rd)
        x = doc["hours"]["2026-12-18 13"]["predict"]["30"]
        self.assertEqual((x["early"], x["early_rows"]), ("T1", 10))
        self.assertEqual((x["full"], x["full_rows"], x["complete"]), ("T3", 42, True))
        self.assertEqual(x["rescene"], "T2")
        self.assertEqual(x["at30"], "T2")
        self.assertEqual(x["songs"]["With"], 5)
        self.assertEqual(x["songs"]["Finest Thing"], "없음")
        self.assertNotIn("seen", x)

    def test_not_complete_when_short(self):
        p = "predict/2026-12-18/13-40.json"
        doc = reflect.update({}, [p], "T1", lambda _: pred(["1", "2"], complete=False, targets=5))
        x = doc["hours"]["2026-12-18 13"]["predict"]["40"]
        self.assertIsNone(x.get("full"))
        doc = reflect.update(doc, [p], "T2", lambda _: pred(["1", "2", "3", "4", "5"], complete=False, targets=5))
        x = doc["hours"]["2026-12-18 13"]["predict"]["40"]
        self.assertEqual(x["full"], "T2")
        self.assertFalse(x["complete"])

    def test_actual_publication_stages(self):
        path = "predict/2026-12-18/13-30.json"
        doc = {}
        for stage, count in [(1, 4), (2, 32), (3, 40)]:
            item = dict(pred([str(i) for i in range(count)], complete=False, targets=100), stage=stage)
            doc = reflect.update(doc, [path], f"T{stage}", lambda _: item)
        x = doc["hours"]["2026-12-18 13"]["predict"]["30"]
        self.assertEqual((x["rescene"], x["at30"], x["full"]), ("T1", "T2", "T3"))
        self.assertFalse(x["complete"])

    def test_bad_file_and_other_paths(self):
        doc = reflect.update(None, ["predict/2026-12-18/13-50.json", "live/x.json", "predict/2026-12-18/13-35.json"],
                             "T1", lambda _: None)
        self.assertEqual(doc["hours"]["2026-12-18 13"]["predict"]["50"], {"seen": []})
        self.assertEqual(len(doc["hours"]), 1)

    def test_prune(self):
        doc = {"hours": {"2026-12-14 00": {}, "2026-12-17 13": {}, "2026-12-18 13": {}}}
        out = reflect.prune(doc, datetime(2026, 12, 18, 13, 30, tzinfo=KST))
        self.assertEqual(list(out["hours"]), ["2026-12-17 13", "2026-12-18 13"])

    def test_main_reads_staged_files(self):
        with tempfile.TemporaryDirectory() as d:
            run = lambda *a: subprocess.run(["git", "-C", d, *a], capture_output=True, check=True)
            run("init", "-q")
            os.makedirs(os.path.join(d, "users", "2026-12-18"))
            with open(os.path.join(d, "users", "2026-12-18", "13.json"), "w") as f:
                f.write("{}")
            run("add", "-A")
            self.assertEqual(reflect.main(["--data", d]), 0)
            with open(os.path.join(d, "log", "reflect.json"), encoding="utf-8") as f:
                doc = json.load(f)
            self.assertIn("2026-12-18 13", doc["hours"])
            self.assertIn("users", doc["hours"]["2026-12-18 13"])


if __name__ == "__main__":
    unittest.main()
