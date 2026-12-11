"""멜론 응답 해석 (순수 함수). 네트워크 접속은 하지 않는다."""
import html as htmllib
import re

from collector.sources import TABLE_SIZE, ParseError, check_table, wrap_errors
from collector.timeutil import fmt, parse_melon_time

# 주소·cpId·cpKey·appVer 값은 bunniesnu/melon-api (MIT)에서 가져왔다.
TOP100_HTML = "https://www.melon.com/chart/index.htm"
REALTIME = ("https://m.app.melon.com/chart/hourly/hourlyChartList.json?cpId=AS40&cpKey=14LNM3"
            "&v=4.0&resolution=2&appVer=4.1.0.1&osVersion=11&isRecom=N&pageSize=100")
HOT100_D100 = "https://m2.melon.com/m6/chart/hot100/list.json?chartType=D100&cpId=IS40&cpKey=17LNM9&appVer=6.22.1"
HOUR_GRAPH = "https://m2.melon.com/m6/chart/hour/graph.json?v=4.0&cpId=IS40&cpKey=17LNM9"
DAILY_URL = "https://m2.melon.com/m5/chart/top/daily/songChartList.json?cpId=IS40&cpKey=17LNM9&appVer=6.22.1"
# 아래 두 주소 키: bunniesnu/melon-api(MIT), 주소 확인: 2026-12-11
CHART_GRAPH = ("https://m2.melon.com/chart/hourly/hourlyChartGraph.json"
               "?appVer=5.0.4&cpId=IS40&cpKey=17LNM9&resolution=2&v=4.0")
TOP_FIVE = "https://m.app.melon.com/chart/hourly/fiveChartGraph.json?cpId=AS40&cpKey=14LNM3&v=4.0"


def five_graph_url(minute: int) -> str:
    return f"https://m2.melon.com/m6/chart/hour/five/graph.json?v=4.0&minute={minute}"


def report_url(song_id: str) -> str:
    return f"https://m2.melon.com/m6/chart/song/chartReport.json?appVer=6.6.2.1&songId={song_id}"


def _response(data) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("response"), dict):
        raise ParseError("response 없음")
    return data["response"]


def _nonempty_list(v, what: str) -> list:
    if not isinstance(v, list) or not v:
        raise ParseError(f"{what} 목록이 비었거나 없음")
    return v


def _rank_time(resp: dict, default_hour: str | None = None, default_day: str | None = None) -> str:
    hour = resp.get("RANKHOUR") or default_hour
    if hour is None:
        raise ParseError("RANKHOUR 없음")
    day = resp.get("RANKDAY") or default_day
    if not day:
        raise ParseError("RANKDAY 없음")
    return fmt(parse_melon_time(day, hour))


def _artists(lst) -> tuple[str, list[str]]:
    names = [str(a["ARTISTNAME"]) for a in lst]
    ids = [str(a["ARTISTID"]) for a in lst]
    return ", ".join(names), ids


def _int_or_none(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    return int(s) if s.lstrip("-").isdigit() else None


def _float_or_none(v):
    """그래프 값. 그 시각에 차트에 없던 곡은 빈 문자열로 온다."""
    if v is None or str(v).strip() == "":
        return None
    return float(v)


# ---------- TOP100 HTML ----------
_TR = re.compile(r'<tr\b[^>]*\bdata-song-no="(\d+)"[^>]*>(.*?)</tr>', re.S)
_TAG = re.compile(r"<[^>]+>")


def _top100_change(body: str) -> tuple[int | None, bool]:
    m = re.search(r'class="bullet_icons\s+rank_(\w+)"', body)
    if not m:
        raise ParseError("순위 변동 표시 없음")
    kind = m.group(1)
    if kind == "static":
        return 0, False
    if kind == "new":
        return None, True
    g = re.search(r'class="(?:up|down)">\s*(\d+)\s*<', body)
    if kind in ("up", "down") and g:
        n = int(g.group(1))
        return (n if kind == "up" else -n), False
    raise ParseError(f"알 수 없는 순위 변동: {kind}")


@wrap_errors
def parse_top100_html(html: str) -> dict:
    if not isinstance(html, str):
        raise ParseError("HTML이 문자열이 아님")
    y = re.search(r'class="year">\s*(\d{4}\.\d{2}\.\d{2})\s*<', html)
    h = re.search(r'class="hour">\s*(\d{1,2}:\d{2})\s*<', html)
    if not y or not h:
        raise ParseError("기준 시각 없음")
    rank_time = fmt(parse_melon_time(y.group(1), h.group(1)))
    entries = []
    for song_id, body in _TR.findall(html):
        rk = re.search(r'<span class="rank\s*">\s*(\d+)\s*</span>', body)
        title = re.search(r'class="ellipsis rank01">.*?<a [^>]*>(.*?)</a>', body, re.S)
        art = re.search(r'class="ellipsis rank02">(.*?)(?:<span class="checkEllipsis"|</div>)', body, re.S)
        if not rk or not title or not art:
            raise ParseError("행 구조 변경")
        names, ids = [], []
        for aid, name in re.findall(r'artistId=(\d+)"[^>]*>(.*?)</a>', art.group(1), re.S):
            if aid not in ids:
                ids.append(aid)
                names.append(htmllib.unescape(_TAG.sub("", name)).replace("\xa0", " ").strip())
        if not ids:
            raise ParseError("가수 없음")
        change, is_new = _top100_change(body)
        img = re.search(r'<img [^>]*src="(https://cdnimg\.melon\.co\.kr/[^"]+)"', body)
        entries.append({
            "rank": int(rk.group(1)), "song_id": song_id,
            "title": htmllib.unescape(_TAG.sub("", title.group(1))).strip(),
            "artist": ", ".join(names), "artist_ids": ids,
            "rank_change": change, "is_new": is_new,
            "album_img": img.group(1) if img else None})
    return {"chart": "melon_top100", "rank_time": rank_time, "entries": check_table(entries)}


# ---------- 실시간 / HOT100 ----------
def _change(row: dict) -> tuple[int | None, bool]:
    t = row["RANKTYPE"]
    if t == "NEW":
        return None, True
    if t == "NONE":
        return 0, False
    gap = int(row["RANKGAP"])
    if t == "UP":
        return gap, False
    if t == "DOWN":
        return -gap, False
    raise ParseError(f"알 수 없는 RANKTYPE: {t}")


@wrap_errors
def parse_song_list(data: dict, chart: str, list_key: str, day: str | None = None) -> dict:
    """day("YYYY.MM.DD")는 응답에 RANKDAY가 없을 때만 쓰는 대체값."""
    resp = _response(data)
    rows = _nonempty_list(resp.get(list_key), list_key)
    if len(rows) != TABLE_SIZE:
        raise ParseError(f"{list_key} {len(rows)}줄 != {TABLE_SIZE}")
    entries = []
    for r in rows:
        artist, ids = _artists(r["ARTISTLIST"])
        change, is_new = _change(r)
        entries.append({"rank": int(r["CURRANK"]), "song_id": str(r["SONGID"]),
                        "title": str(r["SONGNAME"]), "artist": artist,
                        "artist_ids": ids, "rank_change": change, "is_new": is_new})
    return {"chart": chart, "rank_time": _rank_time(resp, "00:00", day), "entries": check_table(entries)}


def parse_daily(data: dict, day) -> dict:
    """멜론 일간 TOP100. 실제 응답의 RANKDAY가 null이라 기준일(date)을 호출 측이 준다."""
    return parse_song_list(data, "melon_daily", "CHARTLIST", day.strftime("%Y.%m.%d"))


# ---------- HOT100 그래프 ----------
def five_paused(data) -> bool:
    """5분 그래프를 지금 제공하지 않는다는 안내 응답인지.

    실측 2026-12-12 01:20: 새벽에는 response 없이 notification.message
    "5분 단위 그래프 정보는\n매일 오전 07시부터 제공합니다."만 온다.
    """
    if not isinstance(data, dict) or isinstance(data.get("response"), dict):
        return False
    note = data.get("notification")
    msg = note.get("message") if isinstance(note, dict) else None
    return isinstance(msg, str) and "5분" in msg and "제공" in msg


@wrap_errors
def parse_five_graph(data: dict) -> dict:
    resp = _response(data)
    songs = []
    for g in _nonempty_list(resp.get("GRAPHDATALIST"), "GRAPHDATALIST"):
        info = g["GRAPHCHARTINFO"]
        songs.append({"rank": int(info["CURRANK"]), "song_id": str(g["SONGID"]),
                      "title": str(info["SONGNAME"]),
                      "artist": _artists(info["ARTISTLIST"])[0],
                      "score": float(g["LSTGRPCURSCORE"]),
                      "points": [_float_or_none(p["VAL"]) for p in g["GRAPHDATA"]],
                      "album_img": info.get("ALBUMIMG") or None})
    return {"chart": "melon_hot100_5min", "rank_time": _rank_time(resp), "songs": songs}


@wrap_errors
def parse_hour_graph(data: dict) -> dict:
    resp = _response(data)
    songs = []
    for g in _nonempty_list(resp.get("GRAPHDATALIST"), "GRAPHDATALIST"):
        info = g["GRAPHCHARTINFO"]
        songs.append({
            "rank": int(info["CURRANK"]), "song_id": str(g["SONGID"]),
            "title": str(info["SONGNAME"]),
            "points": [_float_or_none(p["VAL"]) for p in g["GRAPHDATA"]],
            "ent_ranks": [_int_or_none(p.get("RANK")) for p in g["ENTGRAPHDATA"]],
            "peak_time": g.get("PEEKTIME") or None,
            "first_rank_count": _int_or_none(g.get("FIRSTRANKCOUNT")),
            "first_rank_serial_count": _int_or_none(g.get("FIRSTRANKSERIALCOUNT"))})
    return {"chart": "melon_hot100_graph", "rank_time": _rank_time(resp),
            "x_labels": [str(x) for x in resp["XCATE"]],
            "ent_x_labels": [str(x) for x in resp["ENTCHARTXCATE"]],
            "songs": songs}


# ---------- 곡별 리포트 ----------
def _split_prediction(rank_chart: dict, labels: list[str], values: dict):
    """예측 규칙 (실제 응답 구조 기준).

    PREDICTEDDATA 항목 중 XINDEX가 "예측" 라벨을 가리키는 것이 예측이다.
    PREDICTEDDATA에만 있는 다른 지점(예: "현재")은 DATA에 값이 없을 때만 채운다.
    반환: (예측 dict 또는 None, 순위 기록에 쓸 라벨 수, 보충된 값 dict)
    """
    n = len(labels)
    pd = rank_chart.get("PREDICTEDDATA")
    if not pd or "예측" not in labels:
        return None, n, values
    pi = labels.index("예측")
    points = {int(d["XINDEX"]): _int_or_none(d.get("VALUE")) for d in pd}
    rank = points.get(pi)
    if rank is None:
        raise ParseError("예측 순위 없음")
    merged = dict(values)
    for i, v in points.items():
        if i != pi and merged.get(i) is None:
            merged[i] = v
    if rank <= 0:  # 0이나 음수는 순위가 아니므로 예측 없음으로 본다
        return None, pi, merged
    return {"label": "예측", "rank": rank}, pi, merged


@wrap_errors
def parse_report(data: dict, day: str | None = None) -> dict:
    resp = _response(data)
    song_id = str(resp["SONGINFO"]["SONGID"])
    recent = str(resp["RECENTTIME"])
    if day:
        recent = fmt(parse_melon_time(day, recent))
    lv = resp["LISTENERCHART"]["TITLE"].get("VALUE")
    listeners = _int_or_none(lv)
    rc = resp["RANKCHART"]
    labels = [str(x["XLABEL"]) for x in rc["XLABELS"]]
    if not labels:
        raise ParseError("RANKCHART 라벨 없음")
    values = {int(d["XINDEX"]): _int_or_none(d.get("VALUE")) for d in rc["DATA"]}
    prediction, n_real, values = _split_prediction(rc, labels, values)
    history = [{"label": labels[i], "rank": values.get(i)} for i in range(n_real)]
    yc = resp["YESTERCHARTINFO"]
    first = yc.get("FIRSTINFOVALUE")
    m = re.search(r"\d+", str(yc.get("SECONDINFOVALUE") or "").replace(",", ""))
    return {"song_id": song_id, "recent_time": recent, "listeners": listeners,
            "rank_history": history, "prediction": prediction,
            "yesterday_daily_rank": _int_or_none(re.sub(r"\D", "", str(yc["TITLE"].get("VALUE") or ""))),
            "first_no1_date": first if first and re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", first) else None,
            "no1_count": int(m.group()) if m else None}


# ---------- 실시간 차트 그래프(이용자수) / TOP100 5분 그래프 ----------
@wrap_errors
def parse_chart_graph(data: dict) -> dict:
    """곡 이름은 응답이 깨져 오므로 저장하지 않는다."""
    resp = _response(data)
    songs = []
    for g in _nonempty_list(resp.get("GRAPHDATALIST"), "GRAPHDATALIST"):
        info = g["GRAPHCHARTINFO"]
        st = g.get("CHARTSTATIC") or {}
        songs.append({
            "rank": int(info["CURRANK"]), "song_id": str(g["SONGID"]),
            "users": _int_or_none(st.get("SUMMCNT")),
            "female": _float_or_none(st.get("FEMALERT")),
            "male": _float_or_none(st.get("MALERT")),
            "ages": {a: _float_or_none(st.get(f"AGE{a}RT")) for a in ("10", "20", "30", "40", "50", "60")},
            "points": [_float_or_none(p["VAL"]) for p in g["GRAPHDATA"]],
            "album_img": info.get("ALBUMIMG") or None})
    return {"chart": "melon_chart_graph", "rank_time": _rank_time(resp),
            "x_labels": [x.strip() for x in str(resp["XCATE"]).split(",")],
            "songs": songs}


def chart_graph_complete(g) -> bool:
    """곡이 있고 모든 곡의 이용자수(CHARTSTATIC)가 채워졌는지. 멜론은 정각 뒤 그래프를 먼저 바꾸고 통계를 늦게 채운다."""
    songs = g.get("songs") if isinstance(g, dict) else None
    return bool(songs) and all(isinstance(x, dict) and x.get("users") is not None for x in songs)


@wrap_errors
def parse_top_five(data: dict) -> dict:
    """GRAPHRANK는 0부터 센다. 기준 시각은 응답에 없어 호출 측이 정하고, FIVETIME = 다음 정각(실측 2026-12-11)이라 원값을 five_time에 남긴다."""
    resp = _response(data)
    songs = []
    for g in _nonempty_list(resp.get("GRAPHDATALIST"), "GRAPHDATALIST"):
        songs.append({"rank": int(g["GRAPHRANK"]) + 1, "song_id": str(g["SONGID"]),
                      "score": float(g["LSTGRPCURSCORE"]),
                      "points": [_float_or_none(p["VAL"]) for p in g["GRAPHDATA"]]})
    five_time = resp.get("FIVETIME")
    return {"chart": "melon_top_five", "five_time": None if five_time is None else str(five_time), "songs": songs}
