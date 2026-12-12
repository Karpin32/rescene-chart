"""해외차트: 나라별 애플뮤직·아이튠즈 인기곡 (매시 :20 구간).

둘 다 애플의 공식 공개 RSS 피드(키·로그인 없음)다. 하루 단위 정도로 바뀌어 한 시간에 한 번만 받는다
(2026-12-12 결정). 나라마다 파일 하나(overseas/<출처>/<나라>.json)와, 리센느 곡 순위만 모은
overseas/summary.json을 쓴다. 순위가 바뀐 때만 overseas/history/YYYY-MM.json에 리센느 순위를 쌓는다.
"""
import hashlib
import json
from collections import namedtuple

from collector.http import BlockedError, CapReached, FetchError
from collector.sources import ParseError, apple, itunes
from collector.timeutil import fmt

# 나라 순서가 사이트 표 순서다
COUNTRIES = (("jp", "일본"), ("tw", "대만"), ("hk", "홍콩"), ("th", "태국"), ("vn", "베트남"),
             ("id", "인도네시아"), ("ph", "필리핀"), ("my", "말레이시아"), ("sg", "싱가포르"), ("cn", "중국"))
Source = namedtuple("Source", "key name site url parse unavailable")
# 아이튠즈를 먼저 받는다: 애플뮤직 피드 서버가 느려(나라에 따라 시간 초과) 시간을 다 쓰면 나머지를 못 받기 때문.
# unavailable: 그 나라에 서비스가 없어 요청하지 않는 나라 (중국 아이튠즈는 음악 판매가 없어 빈 차트, 2026-12-12 확인)
SOURCES = (Source("itunes", "아이튠즈", "itunes", itunes.country_url, itunes.parse_country, ("cn",)),
           Source("apple", "애플뮤직", "apple", apple.country_url, apple.parse_country, ()))
BUDGET_SECONDS = 150  # 구간 감시(330초) 안에 끝내려고, 이 시간이 지나면 남은 나라는 다음 시간에 받는다
SUMMARY = "overseas/summary.json"
_WORDS = ("리센느", "rescene")


def is_rescene(artist: str) -> bool:
    a = str(artist or "").lower()
    return any(w in a for w in _WORDS)


def _fingerprint(entries: list) -> str:
    raw = json.dumps([(e["rank"], e["title"], e["artist"]) for e in entries], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _short(e: Exception) -> str:
    st = getattr(e, "status", None) or getattr(e, "kind", None)
    return f"{type(e).__name__} {st}" if st else type(e).__name__


def _save(run, src: Source, cc: str, name: str, parsed: dict, summary: dict) -> None:
    now = fmt(run.client.clock())
    entries = [{**e, "rescene": is_rescene(e["artist"])} for e in parsed["entries"]]
    run.store.write_json(f"overseas/{src.key}/{cc}.json", {
        "source": src.key, "country": cc, "name": name, "feed_updated": parsed["feed_updated"],
        "fetched_at": now, "entries": entries})
    ranks = [{"title": e["title"], "rank": e["rank"]} for e in entries if e["rescene"]]
    fp = _fingerprint(entries)
    prev = summary.setdefault("sources", {}).setdefault(src.key, {}).get(cc) or {}
    summary["sources"][src.key][cc] = {"feed_updated": parsed["feed_updated"], "fetched_at": now,
                                       "size": len(entries), "rescene": ranks, "fp": fp}
    if prev.get("fp") != fp:  # 순위표가 바뀐 때만 쌓는다 (리센느가 차트 밖이면 빈 목록)
        rel = f"overseas/history/{run.slot.strftime('%Y-%m')}.json"
        items = run.store.read_json(rel, [])
        items = items if isinstance(items, list) else []
        items.append({"at": now, "source": src.key, "country": cc,
                      "feed_updated": parsed["feed_updated"], "rescene": ranks})
        run.store.write_json(rel, items)


def run_overseas(run) -> None:
    """나라별로 받아 저장한다. 한 나라 실패는 그 나라만 건너뛰고(이전 값 유지) 다음 나라로 간다.
    출처(사이트)마다 한 나라라도 받으면 성공, 다 실패하면 실패로 상태에 남긴다. 차단(403·429)이면 그 출처는 멈춘다."""
    start = run.client.clock()
    summary = run.store.read_json(SUMMARY, {})
    summary = summary if isinstance(summary, dict) else {}
    summary["countries"] = [{"code": cc, "name": name} for cc, name in COUNTRIES]
    summary["source_names"] = {s.key: s.name for s in SOURCES}
    summary["unavailable"] = {s.key: list(s.unavailable) for s in SOURCES}
    for src in SOURCES:
        if not run.status.can_request(src.site):
            run.res["skipped"].append(f"overseas_{src.key}:blocked")
            continue
        got, errors = 0, []
        for cc, name in COUNTRIES:
            if cc in src.unavailable:
                continue
            if (run.client.clock() - start).total_seconds() > BUDGET_SECONDS:
                run.res["skipped"].append(f"overseas_{src.key}_{cc}:time")
                continue
            try:
                parsed = src.parse(run.client.get_json(src.url(cc)))
            except CapReached:
                run.res["skipped"].append(f"overseas_{src.key}_{cc}:cap")
                break
            except BlockedError as e:
                run.status.blocked(src.site, str(e))
                run.res["failed"].append(f"overseas_{src.key}_{cc}")
                break
            except (FetchError, ParseError, ValueError) as e:
                errors.append(f"{cc} {_short(e)}")
                run.res["failed"].append(f"overseas_{src.key}_{cc}")
                continue
            _save(run, src, cc, name, parsed, summary)
            got += 1
        if got:
            run.status.ok(src.site)
            run.res["done"].append(f"overseas_{src.key}:{got}")
        elif errors:
            run.status.fail(src.site, "; ".join(errors[:3]))
    summary["updated_at"] = fmt(run.client.clock())
    run.store.write_json(SUMMARY, summary)
