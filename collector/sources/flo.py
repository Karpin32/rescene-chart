"""FLO 차트 JSON 해석 (순수 함수). 네트워크 접속은 하지 않는다."""
import re
from datetime import datetime, timedelta

from collector.sources import ParseError, check_table, wrap_errors
from collector.timeutil import fmt

URL = "https://www.music-flo.com/api/display/v1/browser/chart/1/track/list?size=100"


def _rank_time(based_on: str, fetched_at: datetime) -> str:
    m = re.search(r"\((\d{1,2})시 기준\)", based_on)
    if not m or not 0 <= int(m.group(1)) <= 23:
        raise ParseError(f"기준 시각 해석 불가: {based_on!r}")
    hour = int(m.group(1))
    base = fetched_at.replace(hour=hour, minute=0, second=0, microsecond=0)
    if hour > fetched_at.hour:  # 자정 직후에 전날 23시 기준이 오는 경우
        base -= timedelta(days=1)
    return fmt(base)


@wrap_errors
def parse_chart(data: dict, fetched_at: datetime) -> dict:
    body = data["data"]
    rank_time = _rank_time(str(body["basedOnUpdate"]), fetched_at)
    tracks = body["trackList"]
    if not isinstance(tracks, list) or not tracks:
        raise ParseError("trackList가 비었거나 없음")
    entries = []
    for i, t in enumerate(tracks, start=1):
        rk = t["rank"]
        is_new = rk["newYn"] == "Y"
        entries.append({
            "rank": i, "song_id": str(t["id"]), "title": str(t["name"]),
            "artist": str(t["representationArtist"]["name"]),
            "artist_ids": [str(a["id"]) for a in t["artistList"]],
            "rank_change": None if is_new else int(rk["rankBadge"]), "is_new": is_new})
    return {"chart": "flo_24h", "rank_time": rank_time, "entries": check_table(entries)}
