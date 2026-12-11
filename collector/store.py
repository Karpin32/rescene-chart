"""수집 데이터 파일 저장. 모든 쓰기는 임시 파일에 쓴 뒤 os.replace로 바꿔치기한다."""
import json
import os
import re
import shutil
import tempfile
from datetime import date, datetime, timedelta

from .sources import ParseError
from .sources.melon import chart_graph_complete
from .timeutil import KST, fmt

_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})\.json$")
_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})\.json$")
_HOUR_RE = re.compile(r"^(\d{2})\.json$")
_PREDICT_KEEP_RE = re.compile(r"^\d{2}-50\.json$")


def _kst(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=KST)
    return dt.astimezone(KST)


def _parse_date_name(name: str):
    m = _DATE_RE.match(name)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


class Store:
    def __init__(self, root: str):
        self.root = root

    def _path(self, rel: str) -> str:
        return os.path.join(self.root, *rel.split("/"))

    # ---- 기본 읽기/쓰기 ----
    def write_json(self, rel: str, obj) -> None:
        path = self._path(rel)
        d = os.path.dirname(path)
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(obj, f, ensure_ascii=False)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise

    def read_json(self, rel: str, default):
        try:
            with open(self._path(rel), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def write_latest(self, latest: dict) -> None:
        self.write_json("latest.json", latest)

    def _append_unique(self, rel: str, item: dict, key) -> None:
        items = self.read_json(rel, [])
        if not isinstance(items, list):
            items = []
        k = key(item)
        if any(key(x) == k for x in items if isinstance(x, dict)):
            return
        items.append(item)
        self.write_json(rel, items)

    # ---- 순위표 ----
    def _snap_rel(self, chart: str, dt: datetime) -> str:
        return f"charts/{chart}/{dt:%Y-%m-%d}/{dt:%H}.json"

    def save_snapshot(self, snap: dict) -> bool:
        rel = self._snap_rel(snap["chart"], _kst(snap["rank_time"]))
        if os.path.exists(self._path(rel)):
            return False
        self.write_json(rel, snap)
        return True

    def has_snapshot(self, chart: str, hour: datetime) -> bool:
        return os.path.exists(self._path(self._snap_rel(chart, hour.astimezone(KST))))

    def latest_snapshot(self, chart: str):
        base = self._path(f"charts/{chart}")
        try:
            days = sorted((n for n in os.listdir(base) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", n)), reverse=True)
        except OSError:
            return None
        for day in days:
            try:
                hours = sorted((n for n in os.listdir(os.path.join(base, day)) if _HOUR_RE.match(n)), reverse=True)
            except OSError:
                continue
            for h in hours:
                snap = self.read_json(f"charts/{chart}/{day}/{h}", None)
                if snap is not None:
                    return snap
        return None

    # ---- 일간 순위표 (charts/<chart>/<YYYY-MM-DD>/daily.json) ----
    @staticmethod
    def _daily_rel(chart: str, day) -> str:
        return f"charts/{chart}/{day:%Y-%m-%d}/daily.json"

    def has_daily(self, chart: str, day: date) -> bool:
        return os.path.exists(self._path(self._daily_rel(chart, day)))

    def save_daily(self, snap: dict) -> bool:
        """날짜는 snap의 rank_time에서 가져온다. 이미 있으면 덮어쓰지 않고 False."""
        rel = self._daily_rel(snap["chart"], _kst(snap["rank_time"]).date())
        if os.path.exists(self._path(rel)):
            return False
        self.write_json(rel, snap)
        return True

    def latest_daily(self, chart: str):
        base = self._path(f"charts/{chart}")
        try:
            days = sorted((n for n in os.listdir(base) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", n)), reverse=True)
        except OSError:
            return None
        for day in days:
            snap = self.read_json(f"charts/{chart}/{day}/daily.json", None)
            if snap is not None:
                return snap
        return None

    # ---- 그래프·리포트 ----
    def append_five(self, g: dict) -> None:
        dt = _kst(g["rank_time"])
        self._append_unique(f"five/{dt:%Y-%m-%d}.json", g, lambda x: x.get("rank_time"))

    def save_hour_graph(self, g: dict) -> None:
        dt = _kst(g["rank_time"])
        self.write_json(f"hour_graph/{dt:%Y-%m-%d}/{dt:%H}.json", g)

    def has_hour_graph(self, hour: datetime) -> bool:
        dt = hour.astimezone(KST)
        return os.path.exists(self._path(f"hour_graph/{dt:%Y-%m-%d}/{dt:%H}.json"))

    def save_chart_graph(self, g: dict) -> None:
        dt = _kst(g["rank_time"])
        self.write_json(f"users/{dt:%Y-%m-%d}/{dt:%H}.json", g)

    def has_chart_graph(self, hour: datetime) -> bool:
        dt = hour.astimezone(KST)
        g = self.read_json(f"users/{dt:%Y-%m-%d}/{dt:%H}.json", None)
        return chart_graph_complete(g)  # 통계가 비어 있으면 다시 받아 덮어쓴다

    def save_top_five(self, slot: datetime, f: dict) -> None:
        """TOP100 5분 그래프. 파일 시 = FIVETIME(점들이 향하는 다음 정각, 0~23). 같은 주기 안에서는 점이 늘어나므로 덮어쓴다.
        구간 날짜 기준이되 FIVETIME 시가 구간 시보다 작으면(예: 23:55 구간에 "0") 다음 날 파일이다."""
        try:
            hour = int(f["five_time"])
        except (KeyError, TypeError, ValueError):
            hour = -1
        if not 0 <= hour <= 23:
            raise ParseError(f"save_top_five: FIVETIME을 0~23 정수로 읽을 수 없음: {f.get('five_time')!r}")
        dt = slot.astimezone(KST)
        day = dt.date() + timedelta(days=1) if hour < dt.hour else dt.date()
        self.write_json(f"five_top/{day:%Y-%m-%d}/{hour:02d}.json", {**f, "slot": fmt(slot)})

    def save_predict(self, slot: datetime, doc: dict) -> None:
        """30·40·50분 TOP100 예측·감상자 수. 같은 구간 파일을 덮어쓴다(중간 저장 → 최종). rows는 순위 순."""
        dt = slot.astimezone(KST)
        rows = sorted(doc["rows"], key=lambda r: r["rank"])
        self.write_json(f"predict/{dt:%Y-%m-%d}/{dt:%H-%M}.json", {**doc, "rows": rows})

    def append_report(self, r: dict, slot: datetime) -> None:
        slot = slot.astimezone(KST)
        item = {**r, "slot": fmt(slot)}
        self._append_unique(f"reports/{r['song_id']}/{slot:%Y-%m-%d}.json", item, lambda x: x.get("slot"))

    def append_top3(self, slot: datetime, rows: list) -> None:
        slot = slot.astimezone(KST)
        rel = f"top3/{slot:%Y-%m-%d}.json"
        items = self.read_json(rel, [])
        if not isinstance(items, list):
            items = []
        seen = {(x.get("slot"), x.get("rank")) for x in items if isinstance(x, dict)}
        added = False
        for row in rows:
            k = (row.get("slot"), row.get("rank"))
            if k not in seen:
                seen.add(k)
                items.append(row)
                added = True
        if added:
            self.write_json(rel, items)

    def append_song_record(self, key: str, record: dict) -> None:
        dt = _kst(record["time"])
        self._append_unique(f"songs/{key}/{dt:%Y-%m}.json", record,
                            lambda x: (x.get("type"), x.get("time"), x.get("chart")))

    # ---- 보관 기간 정리 ----
    def prune(self, today: date, keep_days: int = 30) -> None:
        cutoff = today - timedelta(days=keep_days)
        dirs = [self._path("five")]
        reports = self._path("reports")
        if os.path.isdir(reports):
            dirs += [os.path.join(reports, n) for n in os.listdir(reports)]
        for d in dirs:
            if not os.path.isdir(d):
                continue
            for name in os.listdir(d):
                day = _parse_date_name(name)
                if day is not None and day < cutoff:
                    try:
                        os.remove(os.path.join(d, name))
                    except OSError:
                        pass
        five_top = self._path("five_top")
        if os.path.isdir(five_top):
            for name in os.listdir(five_top):
                m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", name)
                try:
                    day = date(int(m[1]), int(m[2]), int(m[3])) if m else None
                except ValueError:
                    day = None
                if day is not None and day < cutoff:
                    shutil.rmtree(os.path.join(five_top, name), ignore_errors=True)
        predict = self._path("predict")
        if os.path.isdir(predict):
            for name in os.listdir(predict):
                m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", name)
                try:
                    day = date(int(m[1]), int(m[2]), int(m[3])) if m else None
                except ValueError:
                    day = None
                d = os.path.join(predict, name)
                if day is None or day >= cutoff or not os.path.isdir(d):
                    continue
                for f in os.listdir(d):
                    if _PREDICT_KEEP_RE.match(f):  # :50 파일은 적중 기록용 요약이라 남긴다
                        continue
                    try:
                        os.remove(os.path.join(d, f))
                    except OSError:
                        pass
        songs = self._path("songs")
        if not os.path.isdir(songs):
            return
        cut_month = (cutoff.year, cutoff.month)
        for key in os.listdir(songs):
            kd = os.path.join(songs, key)
            if not os.path.isdir(kd):
                continue
            for name in os.listdir(kd):
                m = _MONTH_RE.match(name)
                if not m or (int(m[1]), int(m[2])) >= cut_month:
                    continue
                rel = f"songs/{key}/{name}"
                recs = self.read_json(rel, None)
                if not isinstance(recs, list):
                    continue
                kept = [r for r in recs if not self._droppable(r)]
                if len(kept) != len(recs):
                    self.write_json(rel, kept)

    @staticmethod
    def _droppable(r) -> bool:
        if not isinstance(r, dict) or r.get("type") not in ("listeners", "five"):
            return False
        try:
            return _kst(r["time"]).minute != 0
        except (KeyError, ValueError, TypeError):
            return False
