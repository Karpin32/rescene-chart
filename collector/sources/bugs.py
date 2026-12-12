"""벅스 실시간 차트 HTML 해석 (순수 함수). 네트워크 접속은 하지 않는다."""
import html as htmllib
import re
from datetime import datetime, timezone

from collector.sources import ParseError, check_table, wrap_errors
from collector.timeutil import KST, fmt, parse_melon_time

URL = "https://music.bugs.co.kr/chart/track/realtime/total"
DAILY_URL = "https://m.bugs.co.kr/api/getChartTrack"  # POST 폼
DAILY_FORM = {"period_tp": "day", "svc_type": "20152", "size": "100"}

# 실측(2026-12-11): datetime 속성은 집계 시작 시각(한 시간 전)이고, 화면에 보이는 날짜·<em>시각이 차트 시각이다.
_TIME = re.compile(r'<time\b[^>]*datetime="[^"]*">\s*(\d{4}\.\d{2}\.\d{2})\s*<em>\s*(\d{1,2}:\d{2})\s*</em>')
_TR = re.compile(r'<tr\b([^>]*\browType="track"[^>]*)>(.*?)</tr>', re.S)
_TAG = re.compile(r"<[^>]+>")


def _attr(attrs: str, name: str) -> str:
    m = re.search(rf'\b{name}="([^"]*)"', attrs)
    if not m:
        raise ParseError(f"{name} 속성 없음")
    return m.group(1)


def _text(s: str) -> str:
    return htmllib.unescape(_TAG.sub("", s)).strip()


def _change(body: str) -> tuple[int | None, bool]:
    m = re.search(r'<p class="change (\w+)"[^>]*>(.*?)</p>', body, re.S)
    if not m:
        raise ParseError("순위 변동 표시 없음")
    kind = m.group(1)
    if kind == "none":
        return 0, False
    if kind == "new":
        return None, True
    if kind == "renew":  # 재진입: 직전 순위가 없어 변동 폭을 알 수 없음
        return None, False
    n = re.search(r"<em>\s*(\d+)\s*</em>", m.group(2))
    if kind in ("up", "down") and n:
        return (int(n.group(1)) if kind == "up" else -int(n.group(1))), False
    raise ParseError(f"알 수 없는 순위 변동: {kind}")


@wrap_errors
def parse_realtime(html: str) -> dict:
    if not isinstance(html, str):
        raise ParseError("HTML이 문자열이 아님")
    t = _TIME.search(html)
    if not t:
        raise ParseError("기준 시각 없음")
    rank_time = fmt(parse_melon_time(t.group(1), t.group(2)))
    entries = []
    for attrs, body in _TR.findall(html):
        rk = re.search(r'<div class="ranking">\s*<strong>\s*(\d+)\s*</strong>', body)
        title = re.search(r'<p class="title"[^>]*>.*?<a\b[^>]*>(.*?)</a>', body, re.S)
        # 여러 아티스트 곡은 첫 링크가 대표 아티스트, 뒤 링크("more")는 같은 이름 반복이라 첫 링크만 쓴다.
        artist = re.search(r'<p class="artist">.*?<a\b[^>]*>(.*?)</a>', body, re.S)
        if not rk or not title or not artist:
            raise ParseError("행 구조 변경")
        change, is_new = _change(body)
        entries.append({
            "rank": int(rk.group(1)), "song_id": _attr(attrs, "trackId"),
            "title": _text(title.group(1)), "artist": _text(artist.group(1)),
            "artist_ids": [_attr(attrs, "artistId")],
            "rank_change": change, "is_new": is_new})
    return {"chart": "bugs_realtime", "rank_time": rank_time, "entries": check_table(entries)}


@wrap_errors
def parse_daily(data: dict) -> dict:
    rows = data["list"]
    if not isinstance(rows, list) or not rows:
        raise ParseError("list 목록이 비었거나 없음")
    t = datetime.fromtimestamp(int(data["info"]["end_dt"]) / 1000, timezone.utc).astimezone(KST)
    entries = []
    for r in rows:
        la = r["list_attr"]
        rank, last = int(la["rank"]), int(la.get("rank_last") or 0)
        is_new = la.get("rank_code") == "NEW" or last <= 0  # 이전 순위가 없으면 신규
        arts = r["artists"]
        entries.append({
            "rank": rank, "song_id": str(r["track_id"]), "title": str(r["track_title"]),
            "artist": ", ".join(str(a["artist_nm"]) for a in arts),
            "artist_ids": [str(a["artist_id"]) for a in arts],
            "rank_change": None if is_new else last - rank, "is_new": is_new})
    return {"chart": "bugs_daily", "rank_time": fmt(t), "entries": check_table(entries)}
