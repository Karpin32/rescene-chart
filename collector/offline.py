"""오프라인 확인용 transport: tests/fixtures를 URL 일부로 골라 돌려준다. 실제 접속 없음."""
import json
import os
import re

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures")
HOURLY = ("melon_top100", "melon_realtime", "melon_hot100_d100", "bugs_realtime", "flo_24h")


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
    """정각 차트 6종의 기준 시각을 day/hour로 바꾼 응답 (파일은 건드리지 않음)."""
    top = re.sub(rb'class="year">\s*[\d.]+', b'class="year">' + day.encode(), raw("melon_top100.html"))
    top = re.sub(rb'class="hour">\s*[\d:]+', b'class="hour">' + hour.encode(), top)
    bugs = re.sub(rb'datetime="[\d.]+ [\d:]+"', f'datetime="{day} {hour}"'.encode(), raw("bugs_realtime.html"), count=1)

    def flo(d):
        d["data"]["basedOnUpdate"] = re.sub(r"\(\d{1,2}시 기준\)", f"({int(hour[:2])}시 기준)",
                                            d["data"]["basedOnUpdate"])
    return {"top100": top, "bugs": bugs,
            "realtime": edit_json("melon_realtime.json", set_time(day, hour)),
            "d100": edit_json("melon_hot100_d100.json", set_time(day, hour)),
            "hourgraph": edit_json("melon_hourgraph.json", set_time(day, hour[:3] + "05")),
            "five": raw("melon_five.json"), "flo": edit_json("flo_chart.json", flo),
            "report": raw("melon_report.json")}


class Net:
    ROUTES = (("chart/index.htm", "top100"), ("hourlyChartList", "realtime"), ("hot100/list.json", "d100"),
              ("hour/graph.json", "hourgraph"), ("five/graph.json", "five"), ("chartReport.json", "report"),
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
        if name == "report":
            sid = url.split("songId=")[1]
            d = json.loads(self.bodies.get(("report", sid), body).decode("utf-8"))
            d["response"]["SONGINFO"]["SONGID"] = sid
            body = json.dumps(d, ensure_ascii=False).encode("utf-8")
        return st, body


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
