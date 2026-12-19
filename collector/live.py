"""사이트용 live 파일 내용 만들기. 수집기가 저장한 파일만 읽는다(요청 없음).

build_*·listeners_doc은 dict만 돌려준다. 파일은 record_hits(predict_hits/)·build_users(users_peak.json)·write_live(live/)가 쓴다.
"""
import hashlib
import os
from datetime import datetime, timedelta

from .songs import match_entry
from .timeutil import KST, fmt

POLL_MS = 5000
_ZERO = {"hours": 0, "total": 0, "exact": 0, "within1": 0}


def _hour(slot: datetime) -> datetime:
    return slot.astimezone(KST).replace(minute=0, second=0, microsecond=0)


def _kst(s: str) -> datetime:
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=KST) if dt.tzinfo is None else dt.astimezone(KST)


def _predict_rel(hour: datetime, minute: int) -> str:
    return f"predict/{hour:%Y-%m-%d}/{hour:%H}-{minute:02d}.json"


def _snap_rel(hour: datetime) -> str:
    return f"charts/melon_top100/{hour:%Y-%m-%d}/{hour:%H}.json"


def listeners_doc(slot: datetime, store):
    """감상자 수에 쓸 예측 파일. 이번 시간의 slot 분 이하 가운데 가장 늦은 것, 없으면 직전 시간의 50·40·30."""
    slot = slot.astimezone(KST)
    h = _hour(slot)
    cands = [(h, m) for m in (50, 40, 30) if m <= slot.minute]
    cands += [(h - timedelta(hours=1), m) for m in (50, 40, 30)]
    for hh, m in cands:
        doc = store.read_json(_predict_rel(hh, m), None)
        if isinstance(doc, dict):
            return doc
    return None


def _rescene_key(songs, entry):
    s = match_entry(songs, entry, "melon")
    return s["key"] if s else None


def build_top100(slot: datetime, store, songs):
    base = store.latest_snapshot("melon_top100")
    if not base:
        return None
    slot = slot.astimezone(KST)
    ldoc = listeners_doc(slot, store)
    by_listen = {}
    if ldoc:
        by_listen = {str(r["song_id"]): r.get("listeners") for r in ldoc.get("rows", [])}
    entries = []
    info = {}
    for e in base.get("entries", []):
        sid = str(e["song_id"])
        info[sid] = e
        entries.append({
            "rank": e["rank"], "song_id": sid, "title": e.get("title"), "artist": e.get("artist"),
            "rank_change": e.get("rank_change"), "is_new": e.get("is_new", False),
            "album_img": e.get("album_img"),
            "listeners": by_listen.get(sid),
            "rescene_key": _rescene_key(songs, e),
        })
    return {
        "updated_at": fmt(slot),
        "rank_time": base.get("rank_time"),
        "listeners_time": ldoc.get("slot") if ldoc else None,
        "entries": entries,
        "five": _latest_five(slot, store, info),
        "hot100_five": _latest_hot100_five(slot, store),
    }


def _with_info(songs_list, info):
    out = []
    for s in songs_list:
        e = info.get(str(s.get("song_id")), {})
        out.append({"rank": s.get("rank"), "song_id": s.get("song_id"),
                    "title": e.get("title"), "artist": e.get("artist"),
                    "score": s.get("score"), "points": s.get("points")})
    return out


def _latest_five(slot, store, info):
    """five_top 파일 가운데 안의 slot이 가장 최근인 것(요청 slot 이하).

    FIVETIME이 구간 시보다 작으면 다음 날 폴더에 저장되므로 어제·오늘·내일 폴더를 모두 본다."""
    best = None
    for delta in (-1, 0, 1):
        day = slot + timedelta(days=delta)
        base = store._path(f"five_top/{day:%Y-%m-%d}")
        try:
            names = [n for n in os.listdir(base) if len(n) == 7 and n.endswith(".json") and n[:2].isdigit()]
        except OSError:
            continue
        for n in names:
            f = store.read_json(f"five_top/{day:%Y-%m-%d}/{n}", None)
            if not isinstance(f, dict) or not f.get("slot"):
                continue
            try:
                t = _kst(f["slot"])
            except ValueError:
                continue
            if t <= slot and (best is None or t > best[0]):
                best = (t, f)
    if best is None:
        return None
    f = best[1]
    return {"five_time": f.get("five_time"), "slot": f.get("slot"),
            "songs": _with_info(f.get("songs", []), info)}


def _latest_hot100_five(slot, store):
    for day in (slot, slot - timedelta(days=1)):
        items = store.read_json(f"five/{day:%Y-%m-%d}.json", [])
        if isinstance(items, list) and items:
            g = items[-1]
            return {"rank_time": g.get("rank_time"), "songs": g.get("songs", [])}
    return None


def build_predict(slot: datetime, store, songs):
    base = store.latest_snapshot("melon_top100")
    if not base:
        return None
    slot = slot.astimezone(KST)
    h = _hour(slot)
    docs = {m: store.read_json(_predict_rel(h, m), None) for m in (30, 40, 50)}
    slots = {}
    preds = {}
    for m, d in docs.items():
        if not isinstance(d, dict):
            slots[str(m)] = None
            preds[m] = {}
            continue
        slots[str(m)] = {"time": d.get("slot"), "mode": d.get("mode"), "complete": d.get("complete"), "stage": d.get("stage"),
                         "requested": d.get("requested"), "targets": d.get("targets"),
                         "failed": d.get("failed")}
        preds[m] = {str(r["song_id"]): r.get("prediction") for r in d.get("rows", [])}
    rows = []
    for e in base.get("entries", []):
        sid = str(e["song_id"])
        rows.append({"rank": e["rank"], "song_id": sid, "title": e.get("title"),
                     "artist": e.get("artist"), "album_img": e.get("album_img"),
                     "rescene_key": _rescene_key(songs, e),
                     "p30": preds[30].get(sid), "p40": preds[40].get(sid), "p50": preds[50].get(sid)})
    titles = {str(e["song_id"]): e.get("title") for e in base.get("entries", [])}
    return {
        "updated_at": fmt(slot),
        "target_time": fmt(h + timedelta(hours=1)),
        "top100_time": base.get("rank_time"),
        "slots": slots,
        "rows": rows,
        "hits": _hits_summary(slot, store, titles),
    }


def _month_rel(dt: datetime) -> str:
    return f"predict_hits/{dt:%Y-%m}.json"


def _read_month(store, dt):
    items = store.read_json(_month_rel(dt), [])
    return items if isinstance(items, list) else []


def _hits_summary(slot, store, titles):
    start = slot - timedelta(days=7)
    months = {_month_rel(slot): slot, _month_rel(start): start}
    lines = []
    for dt in months.values():
        lines += [x for x in _read_month(store, dt) if isinstance(x, dict) and x.get("hour")]
    lines.sort(key=lambda x: _kst(x["hour"]))
    lines = [x for x in lines if _kst(x["hour"]) <= slot]
    last = None
    if lines:
        x = lines[-1]
        last = {"hour": x["hour"], "total": x["total"], "exact": x["exact"], "within1": x["within1"],
                "rows": [{"song_id": r["song_id"], "title": r.get("title") or titles.get(str(r["song_id"])),
                          "predicted": r["predicted"], "actual": r["actual"]} for r in x.get("rows", [])]}

    def agg(hours):
        sel = [x for x in lines if slot - timedelta(hours=hours) < _kst(x["hour"]) <= slot]
        if not sel:
            return dict(_ZERO)
        return {"hours": len(sel), "total": sum(x["total"] for x in sel),
                "exact": sum(x["exact"] for x in sel), "within1": sum(x["within1"] for x in sel)}

    return {"last": last, "h24": agg(24), "d7": agg(168)}


def record_hits(slot: datetime, store) -> None:
    """정각 H의 TOP100 순위표와 H-1시 50분 예측이 둘 다 있으면 적중을 한 줄 기록한다(시간당 한 번)."""
    h = _hour(slot)
    rel = _month_rel(h)
    items = store.read_json(rel, [])
    if not isinstance(items, list):
        items = []
    hour_s = fmt(h)
    if any(isinstance(x, dict) and x.get("hour") == hour_s for x in items):
        return
    snap = store.read_json(_snap_rel(h), None)
    pred = store.read_json(_predict_rel(h - timedelta(hours=1), 50), None)
    if not isinstance(snap, dict) or not isinstance(pred, dict):
        return
    actual = {str(e["song_id"]): e["rank"] for e in snap.get("entries", [])}
    # 차트 밖 곡은 H시 순위표에 없어 이름이 비므로, 예측 대상이던 H-1시 순위표에서 제목을 찾아 함께 저장한다.
    prev = store.read_json(_snap_rel(h - timedelta(hours=1)), None)
    titles = {}
    if isinstance(prev, dict):
        titles = {str(e["song_id"]): e.get("title") for e in prev.get("entries", [])
                  if isinstance(e, dict) and "song_id" in e}
    rows = []
    exact = within1 = 0
    for r in pred.get("rows", []):
        p = r.get("prediction")
        if p is None:
            continue
        sid = str(r["song_id"])
        a = actual.get(sid)
        if a is not None:
            exact += p == a
            within1 += abs(p - a) <= 1
        row = {"song_id": sid, "predicted": p, "actual": a}
        title = titles.get(sid)
        if title:
            row["title"] = title
        rows.append(row)
    items.append({"hour": hour_s, "total": len(rows), "exact": exact, "within1": within1, "rows": rows})
    store.write_json(rel, items)


def _users_rel(hour: datetime) -> str:
    return f"users/{hour:%Y-%m-%d}/{hour:%H}.json"


def _realtime_rel(hour: datetime) -> str:
    return f"charts/melon_realtime/{hour:%Y-%m-%d}/{hour:%H}.json"


def _rank_map(store, rel):
    doc = store.read_json(rel, None)
    if not isinstance(doc, dict):
        return None
    return {str(e["song_id"]): e for e in doc.get("entries", []) if isinstance(e, dict) and "song_id" in e}


def _users_by_song(doc):
    if not isinstance(doc, dict):
        return {}
    return {str(s["song_id"]): s.get("users") for s in doc.get("songs", []) if isinstance(s, dict) and "song_id" in s}


def _users_by_rank(doc):
    if not isinstance(doc, dict):
        return {}
    return {s.get("rank"): s.get("users") for s in doc.get("songs", []) if isinstance(s, dict)}


def build_users(slot: datetime, store):
    """실시간 1~3위 곡의 이용자수 25시간표. users 파일이 하나도 없으면 None. users_peak.json을 갱신해 쓴다."""
    h0 = _hour(slot)
    base = base_hour = None
    for back in range(48):  # 오늘과 어제 폴더
        hh = h0 - timedelta(hours=back)
        doc = store.read_json(_users_rel(hh), None)
        if isinstance(doc, dict):
            base, base_hour = doc, hh
            break
    if base is None:
        return None
    targets = [s for s in base.get("songs", []) if isinstance(s, dict) and s.get("rank") in (1, 2, 3)]
    times = [base_hour - timedelta(hours=i) for i in range(25)]
    users_at = [_users_by_song(store.read_json(_users_rel(t), None)) for t in times]
    real_at = [_rank_map(store, _realtime_rel(t)) for t in times]
    top_at = [_rank_map(store, _snap_rel(t)) for t in times]

    def rank_of(maps, i, sid):
        m = maps[i]
        e = m.get(sid) if m else None
        return e.get("rank") if e else None

    peaks = store.read_json("users_peak.json", {})
    if not isinstance(peaks, dict):
        peaks = {}
    new_peaks = dict(peaks)
    songs_out = []
    for s in sorted(targets, key=lambda x: x["rank"]):
        sid = str(s["song_id"])
        title = artist = None
        for m in real_at:
            e = m.get(sid) if m else None
            if e:
                title, artist = e.get("title"), e.get("artist")
                break
        hours = [{"time": fmt(t), "rank": rank_of(real_at, i, sid), "t100": rank_of(top_at, i, sid),
                  "users": users_at[i].get(sid)} for i, t in enumerate(times)]
        peak = peaks.get(sid) if isinstance(peaks.get(sid), dict) else None
        for hr in hours:
            u = hr["users"]
            if u is not None and (peak is None or u > peak["users"]):
                peak = {"users": u, "time": hr["time"]}
        if peak is not None:
            new_peaks[sid] = peak
        songs_out.append({"rank": s["rank"], "song_id": sid, "title": title, "artist": artist,
                          "album_img": s.get("album_img"), "female": s.get("female"), "male": s.get("male"),
                          "ages": s.get("ages"), "peak": peak, "hours": hours})
    if new_peaks != peaks:
        store.write_json("users_peak.json", new_peaks)
    yesterday = _users_by_rank(store.read_json(_users_rel(base_hour - timedelta(hours=24)), None))
    by_rank = [{"rank": s["rank"], "now": s.get("users"), "yesterday": yesterday.get(s["rank"])}
               for s in sorted(targets, key=lambda x: x["rank"])]
    return {"updated_at": fmt(slot.astimezone(KST)), "rank_time": base.get("rank_time"),
            "songs": songs_out, "by_rank": by_rank}


def _file_hash(store, rel):
    try:
        with open(store._path(rel), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:12]
    except OSError:
        return None


def write_live(slot: datetime, store, songs, now: datetime | None = None) -> list:
    """live 파일을 쓰고 쓴 경로를 돌려준다. 실패한 부분은 "failed:이름"으로 넣고 나머지는 계속한다.
    live/version.json은 항상 마지막."""
    out = []
    try:
        record_hits(slot, store)
    except Exception:
        out.append("failed:hits")
    parts = (("top100", "live/top100.json", lambda: build_top100(slot, store, songs)),
             ("predict", "live/predict.json", lambda: build_predict(slot, store, songs)),
             ("users", "live/users.json", lambda: build_users(slot, store)))
    paths = []
    for name, rel, fn in parts:
        try:
            doc = fn()
            if doc is not None:
                store.write_json(rel, doc)
                paths.append(rel)
        except Exception:
            out.append(f"failed:{name}")
    files = {}
    hour = _hour(slot)
    hourly = [f"charts/{name}/{hour:%Y-%m-%d}/{hour:%H}.json" for name in ("melon_hot100_d100", "melon_realtime")]
    for rel in ["latest.json"] + paths + hourly:
        hsh = _file_hash(store, rel)
        if hsh:
            files[rel] = hsh
    store.write_json("live/version.json", {"updated_at": fmt(slot.astimezone(KST)),
                                           "published_at": (now or slot).astimezone(KST).isoformat(timespec="milliseconds"),
                                           "poll_ms": POLL_MS, "files": files})
    return paths + out + ["live/version.json"]
