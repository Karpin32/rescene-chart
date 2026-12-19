"""사이트별 수집 상태, 차단 쉬는 시간, 알림 필요 여부."""
from datetime import datetime, timedelta

from .store import Store
from .timeutil import KST, fmt, now_kst

BLOCK_MINUTES = 60
ALERT_AFTER_MINUTES = 30
ALERT_MIN_FAILURES = 2  # 실패 지속 알림은 연속 실패가 이 횟수 이상일 때만 (차단은 바로)
DELAYED_AFTER_MINUTES = 20
# 일간 차트 키는 하루 한 번 바뀌므로 더 늦게 지연으로 본다 (키 목록은 이 표 한 곳에서만 관리)
DAILY_DELAYED_AFTER_MINUTES = 90
DAILY_KEYS = frozenset({"melon_daily", "genie_daily", "vibe_today", "bugs_daily", "apple_kr",
                        "spotify_kr_daily"})
# 정각(한 시간에 한 번 확인) 출처는 80분까지 정상으로 본다
HOURLY_DELAYED_AFTER_MINUTES = 80
HOURLY_KEYS = frozenset({"melon_top100", "melon_realtime", "melon_hot100_d100", "melon_hot100_graph",
                         "melon_chart_graph", "genie_realtime", "bugs_realtime", "flo_24h",
                         "apple", "itunes"})  # 애플·아이튠즈: 매시 :20 해외차트 (2026-12-12)

_EMPTY = {"last_success": None, "last_failure": None, "failing_since": None,
          "consecutive_failures": 0, "blocked_until": None, "last_error": None}


def _parse(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None
    return dt.replace(tzinfo=KST) if dt.tzinfo is None else dt.astimezone(KST)


class Status:
    def __init__(self, store: Store, clock=now_kst):
        self.store = store
        self.clock = clock

    def _all(self) -> dict:
        d = self.store.read_json("status.json", {})
        return d if isinstance(d, dict) else {}

    def _update(self, site: str, fn) -> None:
        data = self._all()
        rec = {**_EMPTY, **(data.get(site) if isinstance(data.get(site), dict) else {})}
        fn(rec)
        if data.get(site) == rec:
            return
        data[site] = rec
        self.store.write_json("status.json", data)

    def ok(self, site: str) -> None:
        self.ok_many(site)

    def ok_many(self, *sites: str) -> None:
        """한 응답에 해당하는 상태를 함께 기록하고 동일한 값이면 저장하지 않는다."""
        now = fmt(self.clock())
        data = self._all()
        changed = False
        for site in sites:
            old = data.get(site)
            rec = {**_EMPTY, **(old if isinstance(old, dict) else {})}
            rec.update(last_success=now, failing_since=None, consecutive_failures=0,
                       blocked_until=None, last_error=None)
            if old != rec:
                data[site] = rec
                changed = True
        if changed:
            self.store.write_json("status.json", data)

    def fail(self, site: str, error: str) -> None:
        now = fmt(self.clock())

        def f(r):
            if not r["failing_since"]:
                r["failing_since"] = now
            r["consecutive_failures"] = int(r["consecutive_failures"] or 0) + 1
            r["last_failure"] = now
            r["last_error"] = error
        self._update(site, f)

    def blocked(self, site: str, error: str) -> None:
        self.fail(site, error)
        until = fmt(self.clock() + timedelta(minutes=BLOCK_MINUTES))
        self._update(site, lambda r: r.update(blocked_until=until))

    def _is_blocked(self, rec: dict) -> bool:
        until = _parse(rec.get("blocked_until"))
        return until is not None and self.clock() < until

    def can_request(self, site: str) -> bool:
        return not self._is_blocked(self._all().get(site) or {})

    @staticmethod
    def _limit(site: str) -> int:
        if site in DAILY_KEYS:
            return DAILY_DELAYED_AFTER_MINUTES
        if site in HOURLY_KEYS:
            return HOURLY_DELAYED_AFTER_MINUTES
        return DELAYED_AFTER_MINUTES

    def summary(self) -> dict:
        now = self.clock()
        out = {}
        for site, rec in self._all().items():
            if not isinstance(rec, dict):
                continue
            last = _parse(rec.get("last_success"))
            if self._is_blocked(rec):
                st = "blocked"
            elif last is None or now - last > timedelta(minutes=self._limit(site)):
                st = "delayed"
            else:
                st = "ok"
            out[site] = {"status": st, "last_success": rec.get("last_success")}
        return out

    def alerts_needed(self) -> list:
        now = self.clock()
        res = []
        for site, rec in self._all().items():
            if not isinstance(rec, dict):
                continue
            since = _parse(rec.get("failing_since"))
            blocked = self._is_blocked(rec)
            # 실패 지속: 30분 이상 + 연속 2회 이상 (한 시간에 한 번 확인하는 출처의 1회 실패로 열지 않음)
            failing = (since is not None and now - since >= timedelta(minutes=ALERT_AFTER_MINUTES)
                       and int(rec.get("consecutive_failures") or 0) >= ALERT_MIN_FAILURES)
            is_open = blocked or failing
            body = (f"{site} 수집 문제입니다.\n"
                    f"- 상태: {'차단 중' if blocked else '실패 지속'}\n"
                    f"- 마지막 오류: {rec.get('last_error') or '-'}\n"
                    f"- 실패 시작: {rec.get('failing_since') or '-'}\n"
                    f"- 마지막 실패: {rec.get('last_failure') or '-'}\n"
                    f"- 마지막 성공: {rec.get('last_success') or '-'}\n"
                    f"- 차단 해제 예정: {rec.get('blocked_until') or '-'}")
            res.append({"key": f"source-{site}", "title": f"[수집 문제] {site} 30분 이상 실패",
                        "body": body, "open": is_open})
        return res
