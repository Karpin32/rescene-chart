"""멜론 곡별 리포트를 조회할 곡 고르기."""
from collector.songs import match_entry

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

