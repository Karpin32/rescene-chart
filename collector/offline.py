"""오프라인 확인용 transport: tests/fixtures를 URL 일부로 골라 돌려준다. 실제 접속 없음."""
import json
import os
import re
from urllib.parse import parse_qs

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")
HOURLY = ("melon_top100", "melon_realtime", "melon_hot100_d100", "bugs_realtime", "flo_24h", "genie_realtime")


def raw(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


def edit_json(name, fn):
    d = json.loads(raw(name).decode("utf-8"))
    fn(d)
    return json.dumps(d, ensure_ascii=False).encode("utf-8")


def set_time(day, hour):
    def fn(d):
        d["response"]["RANKDAY"], d["response"]["RANKHOUR"] = day, hour
    return fn


def fixtures(day="2026.12.10", hour="22:00"):
    """정각 차트 7종의 기준 시각을 day/hour로 바꾼 응답 (파일은 건드리지 않음).

    일간 차트(지니·바이브·벅스·멜론·애플)는 fixture 그대로다(시각을 바꾸지 않는다).
    """
    top = re.sub(rb'class="year">\s*[\d.]+', b'class="year">' + day.encode(), raw("melon_top100.html"))
    top = re.sub(rb'class="hour">\s*[\d:]+', b'class="hour">' + hour.encode(), top)
    bugs = re.sub(rb'(<time\b[^>]*datetime="[^"]*">\s*)[\d.]+(\s*<em>\s*)[\d:]+',
                  lambda m: m.group(1) + day.encode() + m.group(2) + hour.encode(),
                  raw("bugs_realtime.html"), count=1)

    def flo(d):
        d["data"]["basedOnUpdate"] = re.sub(r"\(\d{1,2}시 기준\)", f"({int(hour[:2])}시 기준)",
                                            d["data"]["basedOnUpdate"])
    def genie(d):
        d["PageInfo"]["ChartTime"] = hour
    return {"top100": top, "genie": edit_json("genie_realtime.json", genie),
            "genie_daily": raw("genie_daily_p1.json"), "vibe": raw("vibe_today.json"),
            "bugs_daily": raw("bugs_daily.json"), "melon_daily": raw("melon_daily.json"),
            "apple": raw("apple_kr.json"), "itunes": raw("itunes_jp.json"), "bugs": bugs,
            "realtime": edit_json("melon_realtime.json", set_time(day, hour)),
            "d100": edit_json("melon_hot100_d100.json", set_time(day, hour)),
            "hourgraph": edit_json("melon_hourgraph.json", set_time(day, hour[:3] + "05")),
            "chart_graph": edit_json("melon_chart_graph.json", set_time(day, hour)),
            "five": raw("melon_five.json"), "top_five": raw("melon_top_five.json"), "flo": edit_json("flo_chart.json", flo),
            "report": raw("melon_report.json")}


class Net:
    ROUTES = (("j_RealTimeRankSongList", "genie"), ("j_RankSongList", "genie_daily"),
              ("songChartList", "melon_daily"), ("getChartTrack", "bugs_daily"),
              ("apis.naver.com", "vibe"), ("marketingtools.apple.com", "apple"), ("itunes.apple.com", "itunes"),
              ("chart/index.htm", "top100"), ("hourlyChartList", "realtime"), ("hot100/list.json", "d100"),
              ("hour/graph.json", "hourgraph"), ("hourlyChartGraph", "chart_graph"), ("five/graph.json", "five"), ("fiveChartGraph", "top_five"), ("chartReport.json", "report"),
              ("bugs.co.kr", "bugs"), ("music-flo.com", "flo"))

    def __init__(self, bodies):
        self.bodies, self.calls, self.status = bodies, [], {}

    def __call__(self, url, headers, timeout, data=None):
        name = next(n for s, n in self.ROUTES if s in url)
        self.calls.append(name)
        st = self.status.get(name, 200)
        if isinstance(st, Exception):
            raise st
        body = self.bodies[name]
        if name == "genie_daily":
            body = self._genie_page(body, data)
        if name == "report":
            sid = url.split("songId=")[1]
            d = json.loads(self.bodies.get(("report", sid), body).decode("utf-8"))
            d["response"]["SONGINFO"]["SONGID"] = sid
            body = json.dumps(d, ensure_ascii=False).encode("utf-8")
        return st, body


    @staticmethod
    def _genie_page(body, data):
        """지니 일간 1쪽 fixture를 pg 값에 맞는 쪽(25줄씩)으로 바꿔 4쪽이 이어지게 한다. pg=1은 그대로."""
        pg = int(parse_qs((data or b"").decode()).get("pg", ["1"])[0])
        if pg == 1:
            return body
        d = json.loads(body.decode("utf-8"))
        for r in d["DataSet"]["DATA"]:
            r["RANK_NO"] = str(int(r["RANK_NO"]) + 25 * (pg - 1))
            r["PRE_RANK_NO"] = str(int(r["PRE_RANK_NO"]) + 25 * (pg - 1))
            r["SONG_ID"] = f"p{pg}-{r['SONG_ID']}"
        return json.dumps(d, ensure_ascii=False).encode("utf-8")


class OfflineTransport(Net):
    """구간마다 정각 차트의 기준 시각을 그 구간의 정각으로 바꿔 돌려준다.

    fixture의 시각은 고정이라 그대로 두면 다른 시각의 구간에서 pending이 된다.
    run.py가 구간을 실행하기 전에 `slot`을 지정한다.
    """

    def __init__(self, slot=None):
        super().__init__({})
        self.slot = slot

    def __call__(self, url, headers, timeout, data=None):
        if self.slot is not None:
            self.bodies = fixtures(self.slot.strftime("%Y.%m.%d"), f"{self.slot.hour:02d}:00")
        return super().__call__(url, headers, timeout, data)
