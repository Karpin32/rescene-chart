"""지니 실시간·일간 차트 해석 (순수 함수). 네트워크 접속은 하지 않는다."""
from datetime import date, datetime, timedelta
from urllib.parse import unquote

from collector.sources import ParseError, check_table, wrap_errors
from collector.timeutil import KST, fmt

# 주소는 설계 메모 기준. 일간 쪽 번호 파라미터 이름은 Task 15 실측에서 확정한다.
REALTIME_URL = "https://app.genie.co.kr/chart/j_RealTimeRankSongList.json"  # POST, pgSize=200
DAILY_URL = "https://app.genie.co.kr/chart/j_RankSongList.json"  # POST, ditc=D, 한 쪽 25곡, 4쪽

REALTIME_SIZE = 200
DAILY_PAGES = 4


def _rows(data) -> list:
    rows = data["DataSet"]["DATA"]
    if not isinstance(rows, list) or not rows:
        raise ParseError("DATA 목록이 비었거나 없음")
    return rows


def _entry(r: dict) -> dict:
    rank = int(r["RANK_NO"])
    pre = str(r.get("PRE_RANK_NO") or "").strip()
    if pre.isdigit() and int(pre) > 0:
        change, is_new = int(pre) - rank, False
    else:  # 이전 순위가 없으면 신규 진입
        change, is_new = None, True
    return {"rank": rank, "song_id": str(r["SONG_ID"]),
            "title": unquote(str(r["SONG_NAME"])), "artist": unquote(str(r["ARTIST_NAME"])),
            "artist_ids": [str(r["ARTIST_ID"])], "rank_change": change, "is_new": is_new}


@wrap_errors
def parse_realtime(data: dict, fetched_at: datetime) -> dict:
    entries = [_entry(r) for r in _rows(data)]
    hh, mm = str(data["PageInfo"]["ChartTime"]).split(":")
    at = fetched_at.astimezone(KST) if fetched_at.tzinfo else fetched_at.replace(tzinfo=KST)
    t = at.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    if t > at:  # 기준 시각이 받은 시각보다 늦으면 전날 차트
        t -= timedelta(days=1)
    return {"chart": "genie_realtime", "rank_time": fmt(t),
            "entries": check_table(entries, REALTIME_SIZE)}


@wrap_errors
def parse_daily_page(data: dict) -> list[dict]:
    return [_entry(r) for r in _rows(data)]


@wrap_errors
def merge_daily(pages: list, day: date) -> dict:
    entries = sorted((e for page in pages for e in page), key=lambda e: e["rank"])
    t = datetime(day.year, day.month, day.day, tzinfo=KST)
    return {"chart": "genie_daily", "rank_time": fmt(t), "entries": check_table(entries)}
