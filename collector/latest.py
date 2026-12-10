"""latest.json 만들기 (사이트가 읽는 현재 값 요약). 나중 Task가 차트·플랫폼을 더한다."""
from collector.songs import best_rank, match_entry
from collector.timeutil import fmt

# 순위표 차트 키 -> songs.json 번호 목록 이름 (지니는 나중 Task에서 추가)
RANK_CHARTS = {"melon_top100": "melon", "melon_realtime": "melon", "melon_hot100_d100": "melon",
               "bugs_realtime": "bugs", "flo_24h": "flo"}
NOTICE = "멜론·벅스·플로의 데이터이며 각 서비스와 제휴 관계가 아닙니다."
FRESH_FIELDS = ("listeners", "prediction", "five")


def _chart_ranks(snap, songs, platform) -> dict:
    """순위표에서 곡 key -> 가장 높은 순위 줄."""
    found = {}
    for e in snap["entries"]:
        s = match_entry(songs, e, platform)
        if s is not None:
            found.setdefault(s["key"], []).append(e)
    return {k: best_rank(es) for k, es in found.items()}


def build_latest(slot, store, status, songs, fresh: dict) -> dict:
    """fresh: {"listeners"|"prediction"|"five": {key: 값}, "top3": 행 목록 또는 None}.

    이번 구간에 새로 받지 못한 값은 이전 latest.json 값을 그대로 쓴다.
    """
    prev = store.read_json("latest.json", {})
    prev = prev if isinstance(prev, dict) else {}
    prev_songs = prev.get("songs") if isinstance(prev.get("songs"), dict) else {}
    charts = {}
    for chart, platform in RANK_CHARTS.items():
        snap = store.latest_snapshot(chart)
        charts[chart] = (snap["rank_time"], _chart_ranks(snap, songs, platform)) if snap else None

    out = {}
    for s in songs:
        ranks = {}
        for chart, got in charts.items():
            e = got[1].get(s["key"]) if got else None
            ranks[chart] = {"rank": e["rank"], "rank_change": e["rank_change"], "time": got[0]} if e else None
        old = prev_songs.get(s["key"]) if isinstance(prev_songs.get(s["key"]), dict) else {}
        item = {"title": s["title"], "ranks": ranks}
        for f in FRESH_FIELDS:
            item[f] = fresh.get(f, {}).get(s["key"], old.get(f))
        out[s["key"]] = item

    unreg = store.read_json("unregistered.json", [])
    return {"updated_at": fmt(slot), "songs": out,
            "top3": fresh["top3"] if fresh.get("top3") else prev.get("top3", []),
            "sources": status.summary(),
            "unregistered": unreg if isinstance(unreg, list) else [],
            "platforms": {},
            "notice": NOTICE}
