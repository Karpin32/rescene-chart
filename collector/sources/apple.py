"""애플 뮤직 한국 인기곡 해석 (순수 함수). 네트워크 접속은 하지 않는다."""
from email.utils import parsedate_to_datetime

from collector.sources import ParseError, check_table, wrap_errors
from collector.timeutil import KST, fmt

URL = "https://rss.marketingtools.apple.com/api/v2/kr/music/most-played/100/songs.json"


@wrap_errors
def parse_rss(data: dict) -> dict:
    feed = data["feed"]
    results = feed["results"]
    if not isinstance(results, list) or not results:
        raise ParseError("results 목록이 비었거나 없음")
    updated = parsedate_to_datetime(feed["updated"])
    if updated.tzinfo is None:
        raise ParseError("updated에 시간대 없음")
    entries = [{"rank": i, "song_id": str(r["id"]), "title": str(r["name"]),
                "artist": str(r["artistName"]), "artist_ids": [str(r["artistId"])],
                "rank_change": None, "is_new": False}  # 애플은 등락 정보 없음
               for i, r in enumerate(results, 1)]
    return {"chart": "apple_kr", "rank_time": fmt(updated.astimezone(KST)),
            "entries": check_table(entries)}
