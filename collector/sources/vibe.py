"""바이브 오늘 Top 100 해석 (순수 함수). 네트워크 접속은 하지 않는다."""
from datetime import datetime, timezone

from collector.sources import ParseError, check_table, wrap_errors
from collector.timeutil import KST, fmt

URL = "https://apis.naver.com/vibeWeb/musicapiweb/vibe/v1/chart/track/total?start=1&display=100"


@wrap_errors
def parse_today(data: dict) -> dict:
    chart = data["response"]["result"]["chart"]
    tracks = chart["items"]["tracks"]
    if not isinstance(tracks, list) or not tracks:
        raise ParseError("tracks 목록이 비었거나 없음")
    t = datetime.fromtimestamp(int(chart["date"]) / 1000, timezone.utc).astimezone(KST)
    entries = []
    for tr in tracks:
        rk = tr["rank"]
        is_new = bool(rk["isNew"])
        arts = tr["artists"]
        entries.append({
            "rank": int(rk["currentRank"]), "song_id": str(tr["trackId"]),
            "title": str(tr["trackTitle"]),
            "artist": ", ".join(str(a["artistName"]) for a in arts),
            "artist_ids": [str(a["artistId"]) for a in arts],
            "rank_change": None if is_new else int(rk["rankVariation"]), "is_new": is_new})
    return {"chart": "vibe_today", "rank_time": fmt(t), "entries": check_table(entries)}
