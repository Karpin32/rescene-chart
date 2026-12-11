"""항목별 갱신 시점(초 단위) 기록.

정각 차트·예측이 보통 몇 초에 바뀌는지 모아, 재확인 시작 시점과 간격을 정하는 근거로 쓴다.
항목·목표 시각마다 "갱신 전이었던 마지막 확인"과 "새 값을 처음 본 확인"을 남긴다. 실제 갱신은 그 사이에 있다.
- 진행 상태: timing_state.json (구간·실행이 바뀌어도 이어짐)
- 기록: timing/YYYY-MM.json (목표 시각의 달 기준)
"""
from datetime import datetime

from collector.timeutil import fmt


def _sec(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


class Timing:
    STATE = "timing_state.json"

    def __init__(self, store):
        self.store = store

    def observe(self, item: str, target: datetime, fresh: bool, at: datetime) -> None:
        """item의 target 시각 값을 at에 확인했고, 새 값이었는지(fresh)를 남긴다."""
        state = self.store.read_json(self.STATE, {})
        state = state if isinstance(state, dict) else {}
        tgt = fmt(target)
        cur = state.get(item)
        if not isinstance(cur, dict) or cur.get("target") != tgt:
            cur = {"target": tgt, "last_stale": None, "stale_checks": 0, "done": False}
        if cur.get("done"):
            return
        if not fresh:
            cur["last_stale"] = _sec(at)
            cur["stale_checks"] = int(cur.get("stale_checks") or 0) + 1
        else:
            rel = f"timing/{tgt[:7]}.json"
            recs = self.store.read_json(rel, [])
            recs = recs if isinstance(recs, list) else []
            recs.append({"item": item, "target": tgt, "last_stale": cur["last_stale"],
                         "first_fresh": _sec(at), "stale_checks": cur["stale_checks"]})
            self.store.write_json(rel, recs)
            cur["done"] = True
        state[item] = cur
        self.store.write_json(self.STATE, state)
