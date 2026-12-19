"""멜론 곡별 리포트를 조회할 곡 고르기."""
from datetime import datetime, timedelta

from collector.songs import match_entry
from collector.timeutil import KST

TOP100_MAX_AGE = timedelta(hours=2)  # 구간 직전 정각보다 이만큼 넘게 오래된 순위표로는 100곡을 돌리지 않는다

CHARTS = ("melon_top100", "melon_realtime", "melon_hot100_d100")


def select_report_targets(songs, snaps, cap=10):
    best = {}  # song key -> (rank, song_id, song)
    for chart in CHARTS:
        snap = snaps.get(chart)
        if not snap:
            continue
        for e in snap["entries"]:
            song = match_entry(songs, e, "melon")
            if song is None:
                continue
            cur = best.get(song["key"])
            if cur is None or e["rank"] < cur[0]:
                best[song["key"]] = (e["rank"], str(e["song_id"]), song)

    ordered = sorted(best.values(), key=lambda t: (t[0], t[2]["key"]))
    ordered.sort(key=lambda t: t[2]["issue_date"], reverse=True)  # 안정 정렬: 발매일 최신 순

    top3 = []
    top100 = snaps.get("melon_top100")
    if top100:
        top3 = sorted((e for e in top100["entries"] if 1 <= e["rank"] <= 3),
                      key=lambda e: e["rank"])
    top3_ids = {str(e["song_id"]): e for e in top3}

    rows, used = [], set()
    for _, song_id, song in ordered[:cap]:
        reason = "both" if song_id in top3_ids else "rescene"
        rows.append({"song_id": song_id, "key": song["key"], "reason": reason})
        used.add(song_id)
    for e in top3:
        sid = str(e["song_id"])
        if sid in used:
            continue
        used.add(sid)
        song = match_entry(songs, e, "melon")
        if song is not None:
            # 상한에 잘렸지만 TOP3에 든 리센느 곡
            rows.append({"song_id": sid, "key": song["key"], "reason": "both"})
        else:
            rows.append({"song_id": sid, "key": None, "reason": "top3"})
    return rows



def top100_usable(snap, slot) -> bool:
    """TOP100 순위표의 rank_time이 구간 시각의 직전 정각보다 2시간 넘게 오래되지 않았는가."""
    if not snap:
        return False
    try:
        t = datetime.fromisoformat(snap["rank_time"])
    except (KeyError, ValueError, TypeError):
        return False
    t = t.replace(tzinfo=KST) if t.tzinfo is None else t.astimezone(KST)
    hour = slot.astimezone(KST).replace(minute=0, second=0, microsecond=0)
    return t >= hour - TOP100_MAX_AGE


def select_predict_targets(songs, snaps, limit, slot=None):
    """기존 리포트 대상(리센느·TOP3)을 앞에 두고, TOP100 나머지 곡을 순위 순으로 붙인다.

    붙는 곡은 rank <= limit 인 곡이고 reason은 "top100"이다. 리센느·TOP3는 limit와 상관없이 늘 들어간다.
    slot을 주면 오래된 순위표(top100_usable 아님)에서는 덧붙이지 않는다.
    """
    rows = select_report_targets(songs, snaps, cap=len(songs))
    top100 = snaps.get("melon_top100")
    if not top100 or (slot is not None and not top100_usable(top100, slot)):
        return rows
    used = {r["song_id"] for r in rows}
    for e in sorted(top100["entries"], key=lambda e: e["rank"]):
        sid = str(e["song_id"])
        if e["rank"] > limit or sid in used:
            continue
        used.add(sid)
        song = match_entry(songs, e, "melon")
        rows.append({"song_id": sid, "key": song["key"] if song else None, "reason": "top100"})
    return rows
