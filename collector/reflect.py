"""반영 기록: data 브랜치에 커밋할 때마다 "어느 시각 데이터가 언제 올라갔는지"를 log/reflect.json에 쌓는다.

관리자 페이지의 수집 기록 화면이 읽는다(예전 로컬 tools/overnight_log.py가 git 기록에서 계산하던 것과 같은 값).
.github/scripts/commit-data.sh가 git add 뒤, 커밋 직전에 부른다. 실패해도 커밋은 그대로 한다.

  top100   charts/melon_top100/<날짜>/<시>.json 이 처음 올라간 시각
  users    users/<날짜>/<시>.json 이 처음 올라간 시각
  predict  predict/<날짜>/<시>-<분>.json: 처음 올라간 시각(early)과 곡 수, 다 받은 시각(full),
           지켜보는 곡 예측·순위, 리센느 곡이 모두 올라간 시각(rescene), 30곡이 올라간 시각(at30)
"""
import argparse
import json
import os
import re
import subprocess
from datetime import datetime, timedelta

from collector.timeutil import KST

PATH = "log/reflect.json"
KEEP_HOURS = 72
WATCH = {"603712834": "With", "603712835": "백화요란", "603712833": "Finest Thing"}
_TOP = re.compile(r"^charts/melon_top100/(\d{4}-\d{2}-\d{2})/(\d{2})\.json$")
_USERS = re.compile(r"^users/(\d{4}-\d{2}-\d{2})/(\d{2})\.json$")
_PRED = re.compile(r"^predict/(\d{4}-\d{2}-\d{2})/(\d{2})-(30|40|50)\.json$")


def _hour(doc, d, hh):
    return doc.setdefault("hours", {}).setdefault(f"{d} {hh}", {})


def _predict(h, m, at, pred):
    p = h.setdefault("predict", {}).setdefault(m, {"seen": []})
    if p.get("full") or not isinstance(pred, dict):
        return
    rows = [r for r in (pred.get("rows") or []) if isinstance(r, dict)]
    ids = {str(r.get("song_id")) for r in rows}
    p["seen"].append({"t": at, "n": len(ids), "w": sorted(ids & set(WATCH)), "stage": pred.get("stage")})
    if p.get("early") is None:
        p["early"] = at
        p["early_rows"] = len(rows)
    complete = pred.get("complete")
    if complete is not None and (pred.get("stage") == 3 or complete or len(rows) >= (pred.get("targets") or 0)):
        by = {str(r.get("song_id")): r for r in rows}
        p["full"] = at
        p["full_rows"] = len(rows)
        p["complete"] = bool(complete)
        p["songs"] = {name: (by[sid].get("prediction") if sid in by else "없음") for sid, name in WATCH.items()}
        p["songs_rank"] = {name: (by[sid].get("rank") if sid in by else None) for sid, name in WATCH.items()}
        want = set(WATCH) & set(by)
        if pred.get("stage") is not None:
            p["rescene"] = next((s["t"] for s in p["seen"] if s.get("stage") in (1, 2) or (complete and s.get("stage") == 3)), None)
            p["at30"] = next((s["t"] for s in p["seen"] if s.get("stage") == 2 or (complete and s.get("stage") == 3)), None)
        else:
            p["rescene"] = next((s["t"] for s in p["seen"] if want and want <= set(s["w"])), None)
            p["at30"] = next((s["t"] for s in p["seen"] if s["n"] >= 30), None)
        p.pop("seen", None)


def update(doc, paths, at, read_json):
    """paths: 이번 커밋에 들어가는 파일들. at: 커밋 시각(ISO). read_json(path) -> 그 파일 내용(없으면 None)."""
    doc = doc if isinstance(doc, dict) else {}
    for p in paths:
        m = _TOP.match(p)
        if m:
            _hour(doc, *m.groups()).setdefault("top100", at)
            continue
        m = _USERS.match(p)
        if m:
            _hour(doc, *m.groups()).setdefault("users", at)
            continue
        m = _PRED.match(p)
        if m:
            d, hh, mm = m.groups()
            _predict(_hour(doc, d, hh), mm, at, read_json(p))
    return doc


def prune(doc, now: datetime):
    cut = (now - timedelta(hours=KEEP_HOURS)).strftime("%Y-%m-%d %H")
    hours = doc.get("hours") or {}
    doc["hours"] = {k: v for k, v in sorted(hours.items()) if k >= cut}
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="data 브랜치 작업 폴더")
    a = ap.parse_args(argv)
    names = subprocess.run(["git", "-C", a.data, "diff", "--cached", "--name-only"],
                           capture_output=True, check=True).stdout.decode("utf-8").split("\n")
    names = [n.strip() for n in names if n.strip() and n.strip() != PATH]
    if not names:
        return 0

    def read_json(rel):
        try:
            with open(os.path.join(a.data, rel), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    now = datetime.now(KST)
    full = os.path.join(a.data, PATH)
    doc = read_json(PATH)
    doc = update(doc, names, now.isoformat(timespec="seconds"), read_json)
    doc = prune(doc, now)
    doc["updated_at"] = now.isoformat(timespec="seconds")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    tmp = full + ".part"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, full)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
