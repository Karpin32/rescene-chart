"""아이튠즈 나라별 인기곡(다운로드 판매 순위) 해석 (순수 함수). 네트워크 접속은 하지 않는다.

애플의 공개 RSS 피드(키·로그인 없음)를 JSON으로 받는다.
"""
from datetime import datetime

from collector.sources import ParseError, wrap_errors
from collector.timeutil import KST, fmt


def country_url(cc: str) -> str:
    return f"https://itunes.apple.com/{cc}/rss/topsongs/limit=100/json"


def _label(d) -> str:
    return str(d["label"])


@wrap_errors
def parse_country(data: dict) -> dict:
    feed = data["feed"]
    items = feed.get("entry")
    if isinstance(items, dict):  # 한 곡뿐이면 목록이 아니라 하나로 온다
        items = [items]
    if not isinstance(items, list) or not items or len(items) > 100:
        raise ParseError("entry 목록이 비었거나 100곡보다 많음")
    updated = datetime.fromisoformat(_label(feed["updated"]))
    if updated.tzinfo is None:
        raise ParseError("updated에 시간대 없음")
    entries = []
    for i, e in enumerate(items, 1):
        images = e.get("im:image") or []
        entries.append({"rank": i, "title": _label(e["im:name"]), "artist": _label(e["im:artist"]),
                        "art": _label(images[-1]) if images else None})
    return {"feed_updated": fmt(updated.astimezone(KST)), "entries": entries}
