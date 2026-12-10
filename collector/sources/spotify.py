"""스포티파이 공식 차트(한국 일간) 연결. 비밀값은 인자로만 받고 어디에도 남기지 않는다."""
import base64
import json
import re

from collector.http import FetchError
from collector.sources import ParseError, wrap_errors

TOKEN_URL = "https://accounts.spotify.com/api/token"
CHART_URL = "https://charts-spotify-com-service.spotify.com/auth/v0/charts/regional-kr-daily/latest"
MAX_ROWS = 200  # 실측 200줄


class AuthError(Exception):
    """스포티파이 로그인(refresh token)이 거부됨. 다시 로그인 필요."""


def access_token(client, client_id: str, client_secret: str, refresh_token: str) -> str:
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    try:
        body = client.post_form(
            TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": refresh_token},
            headers={"Authorization": "Basic " + basic})
    except FetchError as e:
        if e.status in (400, 401):
            raise AuthError(f"스포티파이 토큰 요청 거부 (HTTP {e.status})") from None
        raise
    try:
        return json.loads(body.decode("utf-8"))["access_token"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ParseError("토큰 응답에 access_token 없음") from None


def fetch_chart(client, token: str) -> dict:
    try:
        return client.get_json(CHART_URL, headers={"Authorization": "Bearer " + token})
    except FetchError as e:
        if e.status == 401:
            raise AuthError("스포티파이 차트 요청 거부 (HTTP 401)") from None
        raise


@wrap_errors
def parse_chart(data: dict) -> dict:
    """실제 응답(Task 15 실측)으로 필드 이름을 확정했다."""
    date = str(data["displayChart"]["date"])[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ParseError(f"기준일 형식 이상: {date!r}")
    raw = data["entries"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ROWS:
        raise ParseError(f"행 수 이상: {len(raw) if isinstance(raw, list) else raw!r}")
    entries = []
    for r in raw:
        cd, tm = r["chartEntryData"], r["trackMetadata"]
        rank = cd["currentRank"]
        if not isinstance(rank, int) or isinstance(rank, bool):
            raise ParseError(f"순위가 정수가 아님: {rank!r}")
        prev = cd.get("previousRank")
        has_prev = isinstance(prev, int) and not isinstance(prev, bool) and prev >= 1
        change = prev - rank if has_prev else None
        is_new = cd.get("entryStatus") == "NEW_ENTRY"
        artists = [str(a["name"]) for a in tm["artists"]]
        artist_ids = [str(a["spotifyUri"]).rsplit(":", 1)[-1] for a in tm["artists"]]
        entries.append({"rank": rank, "song_id": str(tm["trackUri"]).rsplit(":", 1)[-1],
                        "title": str(tm["trackName"]), "artist": ", ".join(artists),
                        "artist_ids": artist_ids, "rank_change": change, "is_new": is_new})
    ranks = [e["rank"] for e in entries]
    if min(ranks) != 1 or len(set(ranks)) != len(ranks):
        raise ParseError("순위가 1부터 시작하는 고유한 정수가 아님")
    return {"chart": "spotify_kr_daily", "rank_time": f"{date}T00:00+09:00",
            "entries": entries}
