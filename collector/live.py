"""사이트용 live 파일 내용 만들기. 수집기가 저장한 파일만 읽는다(요청 없음).

build_*·listeners_doc은 dict만 돌려주고, 파일은 record_hits만 쓴다(predict_hits/).
"""
import os
from datetime import datetime, timedelta

from .songs import match_entry
from .timeutil import KST, fmt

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
        slots[str(m)] = {"time": d.get("slot"), "mode": d.get("mode"), "complete": d.get("complete"),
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
                "rows": [{"song_id": r["song_id"], "title": titles.get(str(r["song_id"])),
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
        rows.append({"song_id": sid, "predicted": p, "actual": a})
    items.append({"hour": hour_s, "total": len(rows), "exact": exact, "within1": within1, "rows": rows})
    store.write_json(rel, items)
