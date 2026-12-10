"""사람이 직접 입력하는 순위 (유튜브 뮤직 한국 주간 차트)."""
import argparse
import os
import re
import sys
from datetime import date, datetime, timedelta

from .songs import load_songs, normalize_title
from .store import Store
from .timeutil import fmt, now_kst

YOUTUBE_DIR = "manual/youtube_kr_weekly"
_FILE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")
DEFAULT_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _lookup(songs) -> tuple[dict, dict]:
    """(제목·key 이름 -> 곡 key, 괄호 부제 -> 곡 key 목록)."""
    names, subs = {}, {}
    for s in songs:
        names.setdefault(normalize_title(s["title"]), s["key"])
        names.setdefault(normalize_title(s["key"]), s["key"])
        for sub in re.findall(r"\(([^)]*)\)", s["title"]):
            subs.setdefault(normalize_title(sub), []).append(s["key"])
    return names, subs


def parse_ranks(text: str, songs: list) -> dict:
    """"곡=순위, 곡=순위" -> {곡 key: 순위}. 잘못된 항목은 원문을 넣어 ValueError."""
    names, subs = _lookup(songs)
    items = [p.strip() for p in (text or "").split(",") if p.strip()]
    if not items:
        raise ValueError("순위 입력이 비어 있습니다. 예: With=7, LOVE ATTACK=11")
    out = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"'{item}': '곡 이름=순위' 형식이 아닙니다")
        name, _, rank_text = item.rpartition("=")
        name, rank_text = name.strip(), rank_text.strip()
        key = names.get(normalize_title(name))
        if key is None:
            cands = subs.get(normalize_title(name), [])
            key = cands[0] if len(cands) == 1 else None
        if key is None or not name:
            raise ValueError(f"'{item}': 등록되지 않은 곡입니다 ('{name}')")
        if not re.fullmatch(r"\d{1,3}", rank_text) or not 1 <= int(rank_text) <= 100:
            raise ValueError(f"'{item}': 순위는 1~100 사이 숫자여야 합니다")
        if key in out:
            raise ValueError(f"'{item}': 같은 곡이 두 번 입력되었습니다")
        out[key] = int(rank_text)
    return out


def _date(text: str, label: str) -> date:
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text or ""):
            raise ValueError
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{label} '{text}': YYYY-MM-DD 형식의 날짜가 아닙니다") from None


def validate_period(start: str, end: str) -> tuple[date, date]:
    s, e = _date(start, "시작일"), _date(end, "종료일")
    if s.weekday() != 4:
        raise ValueError(f"시작일 '{start}'은 금요일이어야 합니다")
    if e.weekday() != 3:
        raise ValueError(f"종료일 '{end}'은 목요일이어야 합니다")
    if e - s != timedelta(days=6):
        raise ValueError(f"기간 '{start}~{end}'이 7일(금~목)이 아닙니다")
    return s, e


def save_youtube(store: Store, start: str, end: str, ranks_text: str, songs: list, now=None) -> tuple[str, dict, bool]:
    """검증 후 저장. (상대 경로, 순위, 덮어썼는지)를 돌려준다."""
    validate_period(start, end)
    ranks = parse_ranks(ranks_text, songs)
    rel = f"{YOUTUBE_DIR}/{end}.json"
    overwritten = os.path.exists(store._path(rel))
    store.write_json(rel, {"period": f"{start}~{end}", "entered_at": fmt(now or now_kst()), "ranks": ranks})
    return rel, ranks, overwritten


def latest_youtube(store: Store) -> tuple[dict | None, dict | None]:
    """(종료일이 가장 최근인 파일, 그 바로 7일 전 종료일 파일). 없으면 None."""
    try:
        ends = sorted((m[1] for n in os.listdir(store._path(YOUTUBE_DIR)) if (m := _FILE_RE.match(n))), reverse=True)
    except OSError:
        return None, None
    for end in ends:
        cur = store.read_json(f"{YOUTUBE_DIR}/{end}.json", None)
        if not isinstance(cur, dict) or not isinstance(cur.get("ranks"), dict):
            continue
        try:
            prev_end = (date.fromisoformat(end) - timedelta(days=7)).isoformat()
        except ValueError:
            continue
        prev = store.read_json(f"{YOUTUBE_DIR}/{prev_end}.json", None)
        prev = prev if isinstance(prev, dict) and isinstance(prev.get("ranks"), dict) else None
        return {**cur, "end": end}, prev
    return None, None


def youtube_cell(store: Store, key: str) -> dict | None:
    cur, prev = latest_youtube(store)
    if cur is None or not isinstance(cur["ranks"].get(key), int):
        return None
    rank = cur["ranks"][key]
    before = prev["ranks"].get(key) if prev else None
    return {"rank": rank, "rank_change": before - rank if isinstance(before, int) else None,
            "rank_time": f"{cur['end']}T00:00+09:00", "period": cur.get("period")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="collector.manual", description="직접 입력 순위")
    sub = ap.add_subparsers(dest="cmd", required=True)
    yt = sub.add_parser("youtube", help="유튜브 뮤직 한국 주간 순위")
    yt.add_argument("--start", required=True, help="시작일(금요일) YYYY-MM-DD")
    yt.add_argument("--end", required=True, help="종료일(목요일) YYYY-MM-DD")
    yt.add_argument("--ranks", required=True, help='예: "With=7, LOVE ATTACK=11"')
    yt.add_argument("--data", default=DEFAULT_DATA)
    args = ap.parse_args(argv)
    songs = load_songs()
    try:
        rel, ranks, overwritten = save_youtube(Store(args.data), args.start, args.end, args.ranks, songs)
    except ValueError as e:
        print(f"입력 오류: {e}")
        return 1
    titles = {s["key"]: s["title"] for s in songs}
    print(f"저장했습니다: {os.path.join(args.data, *rel.split('/'))}")
    if overwritten:
        print("같은 종료일 파일이 이미 있어 덮어썼습니다.")
    for key, rank in sorted(ranks.items(), key=lambda kv: kv[1]):
        print(f"  {rank}위  {titles[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
