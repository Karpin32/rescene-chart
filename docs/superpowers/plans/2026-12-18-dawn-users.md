# 새벽(02~06시) 멜론 이용자 수 수집 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 02~06시에 rank_time이 01:00에 멈춘 멜론 이용자 그래프도 그 시간 값으로 저장한다.

**Architecture:** `collector/collect.py`의 두 저장 경로(`users_early`, `_chart_graph_run`)가 "이번 정각 값인가" 판단에 새벽 규칙을 더한다. 새벽 값은 rank_time을 이번 정각으로 바꾸고 원래 값을 `melon_rank_time`에 남긴 사본으로 저장한다. 사이트와 `live.build_users`는 바꾸지 않는다.

**Tech Stack:** Python 표준 라이브러리, unittest (`python -m unittest discover -s tests`).

**Spec:** `docs/superpowers/specs/2026-12-18-dawn-users-design.md`

## Global Constraints

- 대상 시: 2, 3, 4, 5, 6시 (`DAWN_USERS_HOURS = range(2, 7)`). 1시·7시는 지금처럼 rank_time이 그 시로 오므로 손대지 않는다.
- 새벽 값 조건: 받은 그래프 rank_time(시 단위)이 **같은 날 01:00**, `melon.chart_graph_complete(g)` 참, 받은 시각이 이번 정각 + 4분 이상.
- 직전 시 파일(`users/<날짜>/<HH-1>.json`)의 곡별 이용자 수(`song_id → users`)와 완전히 같으면 저장하지 않는다. 직전 시 파일이 없으면 저장한다.
- 저장 형태: 받은 dict 사본에서 `rank_time`을 이번 정각(`+09:00` 형식, 예 `2026-12-18T03:00+09:00`)으로, `melon_rank_time`에 원래 rank_time 문자열.
- 새벽에 못 받으면 `melon_chart_graph:pending`(다음 구간 재시도). 15분 이후에도 `failed`·`status.fail` 하지 않는다 (`melon_chart_graph:no_update`를 skipped에).
- 멜론 요청 한도·재확인 총량(`_can_poll`, `GRAPH_POLLS_PER_HOUR`)은 지금과 같다. 디시 접근 없음.
- 커밋 작성자 rescene-chart, 메시지 끝 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. 파일은 LF 유지.

## Review Focus

- 03:00~03:03 구간: 통계가 비어 있다(멜론이 정각 직전에 비움) → 저장하지 말고 다음 확인으로. (Task 1 테스트 `test_dawn_users_empty_stats_not_saved`)
- 정각 직후 아직 02시 값이 남은 응답(직전 시와 같은 숫자) → 03시로 저장 금지. (`test_dawn_users_same_as_previous_hour_not_saved`)
- 새벽이 아닌 시(예: 18시)에 rank_time이 그날 01:00인 응답 → 기존대로 저장 안 함. (`test_non_dawn_hour_ignores_0100_graph`)
- 새벽 15분 이후 못 받아도 실패 알림이 나지 않아야 한다. (`test_dawn_users_not_failed_after_15`)
- 다른 날 01:00(예: 어제 01:00) rank_time → 저장 금지. (`test_dawn_users_other_day_0100_ignored`)

---

### Task 1: 새벽 이용자 수 저장

**Files:**
- Modify: `collector/collect.py` (상수 부근 43~62행, `users_early` 328~360행, `_chart_graph_run` 362~392행)
- Test: `tests/test_collect.py` (이용자수 그래프 테스트 묶음, 910~1060행 부근에 추가)

**Interfaces:**
- Produces: `Run._dawn_graph(self, g: dict, hour: datetime) -> dict | None` — 새벽 규칙을 만족하면 저장할 사본, 아니면 None. 두 저장 경로가 함께 쓴다.
- 테스트 도우미 추가: `cg_users(hour, add, day="2026.12.11")` — `cg_body`와 같되 모든 곡의 이용자 수(CHARTSTATIC의 이용자 값)에 `add`를 더한 응답.

- [ ] **Step 1: 실패하는 테스트 작성** (구간은 `day=11`, 다른 차트 응답은 `Seq(fixtures("2026.12.11", "03:00"))`)

```python
def test_dawn_users_saved_at_05_slot(self):
    # 03:05 구간, 그래프 rank_time 01:00 + 통계 있음, 02시 파일과 숫자가 다름 → 03시로 저장
    self.store.save_chart_graph(melon.parse_chart_graph(cg_body("02:00")))  # 02시 파일 준비 (기본 숫자)
    q = [cg_users("01:00", 70)]
    res = self.run_at(3, 5, day=11)
    saved = self.read("users/2026-12-11/03.json")
    assert saved["rank_time"] == "2026-12-11T03:00+09:00"
    assert saved["melon_rank_time"] == "2026-12-11T01:00+09:00"
    assert "melon_chart_graph" in res["done"]
    assert self.read("users/2026-12-11/01.json") is None or unchanged  # 01시 파일을 덮어쓰지 않음

def test_dawn_users_checked_early_in_00_slot(self):
    # 03:00 구간 users_early: 첫 응답 통계 비움, 다음 응답 새 숫자 → 03.json 저장, done
def test_dawn_users_empty_stats_not_saved(self):         # 통계 비어 있으면 03.json 없음, failed 아님
def test_dawn_users_same_as_previous_hour_not_saved(self): # 02.json과 같은 숫자 → 03.json 없음, skipped에 pending
def test_dawn_users_other_day_0100_ignored(self):        # rank_time 2026.12.10 01:00 → 저장 안 함
def test_non_dawn_hour_ignores_0100_graph(self):         # 18:05 구간에 01:00 응답 → 18.json 없음 (기존 동작)
def test_dawn_users_not_failed_after_15(self):           # 03:20 구간, 계속 같은 숫자 → failed에 없음, status 오류 없음, skipped에 melon_chart_graph:no_update
def test_dawn_users_first_dawn_hour_compares_with_01(self): # 02:05, 01.json과 다른 숫자 → 02.json 저장
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_collect -k dawn -k 0100` → 새 테스트 FAIL

- [ ] **Step 3: 구현** — `DAWN_USERS_HOURS = range(2, 7)`, `Run._dawn_graph` 추가. `users_early`의 `fresh`와 `_chart_graph_run`의 저장 판단에서, 기존 조건이 거짓일 때 `_dawn_graph`가 사본을 주면 그 사본을 `store.save_chart_graph`로 저장하고 완료 처리(`status.ok("melon_chart_graph")`, `res["done"]`). `_chart_graph_run`의 재확인 루프는 새벽 사본을 얻으면 멈춘다. 새벽 시의 15분 이후 미수집은 `failed` 대신 skipped `melon_chart_graph:no_update`. 받은 시각은 `self.client.clock()`으로 판단.

- [ ] **Step 4: 통과 확인** — `python -m unittest discover -s tests` → 전체 OK (기존 350개 + 새 테스트)

- [ ] **Step 5: 커밋** — `feat: 새벽 02~06시에도 멜론 이용자 수를 그 시간 값으로 저장`

### Task 2: 오늘 빈칸 채우기와 올리기 (진행자가 직접)

- [ ] `tools/local/dawn/2026-12-18_0{2,3}_raw.json`을 `melon.parse_chart_graph`로 해석 → Task 1의 저장 형태로 바꿔 `rescene-data`의 `users/2026-12-18/02.json`, `03.json`에 넣고 `live.build_users`로 `live/users.json` 확인.
- [ ] 사이트 "N시간 전 대비" 제거 커밋 포함, 사이트 테스트 98개 통과 확인.
- [ ] **사용자 승인 후** main 푸시, data 브랜치 푸시, `feat/overnight-log`에 main 합치기.
