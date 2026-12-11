# 수집기 추가분 (2단계 계획 1/3) 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**목표:** 사이트 화면에 필요한 멜론 데이터 세 가지를 1단계 수집기에 더한다.
1. 1~3위 24시간 이용자수와 실시간 그래프 (매시간)
2. TOP100 5분 그래프 (5분마다)
3. TOP100 100곡의 30·40·50분 예측과 감상자 수

**구조:** 기존 `collector/collect.py`의 구간 실행(`_Run`)에 작업을 더한다. 해석은 `collector/sources/melon.py`의 순수 함수로, 저장은 `collector/store.py`로 한다. 1단계의 원칙을 그대로 쓴다: 재확인, 갱신 시점 기록, 상태 기록, 차단 시 쉬기, 실패 시 비우기.

**기술:** Python 3.10, 표준 라이브러리만, `unittest`.

**설계 문서:** `docs/specs/2026-12-11-site-design.md` 4장 (4.1~4.3). 바탕은 1단계 설계 `docs/specs/2026-12-10-chart-collector-design.md`.

**계획 묶음:**
- 계획 1 (이 문서): 수집기 추가분.
- 계획 2: R2 전달과 사이트 화면. Cloudflare 준비 뒤에 쓴다.
- 계획 3: 관리자 페이지.
- 설계 4.4(일일 스트리밍 정확한 출처, 좋아요 수)는 출처 조사가 먼저라서 여기서 다루지 않는다.

## Global Constraints

- 외부 패키지 금지. 표준 라이브러리만 쓴다. 테스트 실행: `python -m unittest discover -s tests -v`
- 모든 시각은 KST이고, 저장 형식은 `fmt()`를 쓴다 (`YYYY-MM-DDTHH:MM+09:00`).
- 수집 실패 값은 비운다(`None` 또는 행 없음). 0이나 다른 시각 값으로 채우지 않는다.
- 멜론 요청 사이 최소 1초 (`http.MIN_GAP = 1.0`, 이미 사이트별 적용). 동시 요청 금지.
- 403·429는 기존대로 멜론 전체 60분 쉼(`status.BLOCK_MINUTES = 60`).
- 라이선스 없는 저장소(`kchartbot/kchart`, `melon-chart-observatory`)의 코드는 쓰지 않는다. 주소만 참고한다.
- 새 주소의 키 값(`cpKey=17LNM9`, `14LNM3`)은 1단계와 같은 MIT 출처(`bunniesnu/melon-api`)의 값이다.
- 새 두 응답(`hourlyChartGraph`, `fiveChartGraph`)의 **곡 이름 글자가 깨져 온다** (2026-12-11 실측, 응답 안에 U+FFFD). **곡 이름은 이 응답에서 쓰지 않는다.** 곡 번호(`SONGID`)만 저장하고, 이름은 다른 차트 순위표에서 번호로 찾는다.
- 이 PC에서 실제 멜론 접속은 시간당 20회 이하다(`COLLECTOR_DEV=1`). 테스트는 저장해 둔 응답(fixtures)으로 한다.
- 커밋 작성자는 `rescene-chart <rescene-chart@localhost>`이다. 커밋 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`를 붙인다.
- 깃허브 푸시와 운영 실행 재시작은 사용자 확인 뒤에만 한다 (Task 6).

## Review Focus

1. **깨진 곡 이름:** 새 응답의 `SONGNAME`이 깨져 있어도 저장 값에는 깨진 글자가 없어야 한다. 이름 칸은 아예 두지 않는다. → Task 1 테스트
2. **TOP100 순위표가 없거나 오래된 경우:** 처음 실행이나 정각 차트 실패 때를 말한다. 이때 30·40·50분 예측 작업은 오류 없이 리센느 곡과 TOP3만 받는다. → Task 4 테스트
3. **100곡을 받는 도중 차단(403):** 남은 곡은 요청하지 않는다. 받은 곡까지만 `complete: false`로 저장하고, 축소 상태를 기록한다. → Task 5 테스트
4. **배치가 오래 걸리는 경우:** 구간 시작부터 `PREDICT_BUDGET_SECONDS`가 지나면 멈춘다. 다음 5분 구간의 작업이 밀리지 않게 하기 위해서다. → Task 4 테스트
5. **예측이 없는 응답:** 새벽이나 예측 값 ≤ 0인 경우다. 행은 저장하되 `prediction`은 `None`이다. 감상자 수만 있어도 저장한다. → Task 4 테스트

---

### Task 1: 새 응답 두 가지 해석

**Files:**
- Create: `tests/fixtures/melon_chart_graph.json` (스크래치 `C:\Users\user\AppData\Local\Temp\claude\s\073454006142\scratchpad\probe\hourtop.json`을 그대로 복사)
- Create: `tests/fixtures/melon_top_five.json` (같은 폴더의 `fivetop.json` 복사)
- Modify: `collector/sources/melon.py` (주소 상수 2개, 해석 함수 2개)
- Test: `tests/test_melon.py`

**Interfaces:**
- Produces:
  - `melon.CHART_GRAPH = "https://m2.melon.com/chart/hourly/hourlyChartGraph.json?appVer=5.0.4&cpId=IS40&cpKey=17LNM9&resolution=2&v=4.0"`
  - `melon.TOP_FIVE = "https://m.app.melon.com/chart/hourly/fiveChartGraph.json?cpId=AS40&cpKey=14LNM3&v=4.0"`
  - `melon.parse_chart_graph(data: dict) -> dict` →
    - 반환: `{"chart": "melon_chart_graph", "rank_time": fmt(RANKDAY RANKHOUR), "x_labels": [str], "songs": [...]}`
    - `songs`의 각 항목:
      - `rank`: `int(GRAPHCHARTINFO.CURRANK)`
      - `song_id`: `str`
      - `users`: `CHARTSTATIC.SUMMCNT`, 정수 또는 `None`
      - `female`, `male`: 비율, 실수 또는 `None`
      - `ages`: `{"10": 실수|None, …, "60": …}`
      - `points`: `[실수|None]`, `GRAPHDATA[].VAL`
      - `album_img`: `str` 또는 `None`
  - `melon.parse_top_five(data: dict) -> dict` →
    - 반환: `{"chart": "melon_top_five", "songs": [...]}`
    - `songs`의 각 항목:
      - `rank`: `GRAPHRANK + 1`. 이 응답은 0부터 센다.
      - `song_id`
      - `score`: `float(LSTGRPCURSCORE)`
      - `points`: `[실수|None]`
    - 기준 시각은 응답에 쓸 만한 값이 없다(`FIVETIME`의 뜻이 불분명함). 그래서 호출 측이 구간 시각으로 정한다.
- 둘 다 `@wrap_errors`를 쓴다. `GRAPHDATALIST`가 비면 `ParseError`다. 숫자 변환은 기존 `_float_or_none`과 `_int_or_none`을 쓴다.

- [ ] **Step 1: 실패하는 테스트 작성** (`tests/test_melon.py`에 `ChartGraphTest`, `TopFiveTest` 추가)

```python
def test_chart_graph_users_and_ratios(self):
    g = melon.parse_chart_graph(read_json("melon_chart_graph.json"))
    self.assertEqual(g["rank_time"], "2026-12-11T18:00+09:00")
    self.assertEqual([s["rank"] for s in g["songs"]], [1, 2, 3])
    self.assertEqual([s["users"] for s in g["songs"]], [265964, 201487, 186768])
    self.assertEqual(g["songs"][0]["song_id"], "602290711")
    self.assertEqual(g["songs"][0]["female"], 50.6)
    self.assertEqual(g["songs"][0]["ages"]["30"], 34.0)
    self.assertNotIn("title", g["songs"][0])          # 깨진 이름은 저장하지 않는다
    self.assertNotIn("\ufffd", json.dumps(g, ensure_ascii=False))

def test_chart_graph_missing_static_is_none(self):
    d = read_json("melon_chart_graph.json")
    d["response"]["GRAPHDATALIST"][1]["CHARTSTATIC"] = None
    g = melon.parse_chart_graph(d)
    self.assertIsNone(g["songs"][1]["users"])
    self.assertIsNone(g["songs"][1]["female"])

def test_top_five_ranks_from_zero_based(self):
    f = melon.parse_top_five(read_json("melon_top_five.json"))
    self.assertEqual(f["songs"][0]["rank"], 1)
    self.assertEqual(f["songs"][0]["song_id"], "602290711")
    self.assertEqual(f["songs"][0]["score"], 4.08501)
    self.assertEqual(len(f["songs"][0]["points"]), 10)
    self.assertNotIn("\ufffd", json.dumps(f, ensure_ascii=False))

def test_empty_list_is_parse_error(self):
    d = read_json("melon_chart_graph.json"); d["response"]["GRAPHDATALIST"] = []
    with self.assertRaises(ParseError):
        melon.parse_chart_graph(d)
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_melon -v` 실행. 새 테스트 4개가 `AttributeError`로 실패해야 한다.
- [ ] **Step 3: 상수 2개와 함수 2개를 `collector/sources/melon.py`에 구현한다.** 주소 주석에 "키: bunniesnu/melon-api(MIT), 주소 확인: 2026-12-11"을 적는다.
- [ ] **Step 4: 통과 확인** — 같은 명령을 실행해 전부 통과해야 한다.
- [ ] **Step 5: 커밋** — `feat: 멜론 실시간 차트 그래프(이용자수)·TOP100 5분 그래프 해석`

### Task 2: 1~3위 이용자수 그래프를 매시간 저장

**Files:**
- Modify: `collector/store.py` (`save_chart_graph`, `has_chart_graph`)
- Modify: `collector/collect.py` (`_Run.chart_graph()`, `run_slot`에 연결)
- Test: `tests/test_store.py`, `tests/test_collect.py`

**Interfaces:**
- Consumes: `melon.CHART_GRAPH`, `melon.parse_chart_graph` (Task 1)
- Produces:
  - `Store.save_chart_graph(g: dict) -> None`: `users/YYYY-MM-DD/HH.json`에 쓴다. 날짜와 시는 `g["rank_time"]` 기준이다.
  - `Store.has_chart_graph(hour: datetime) -> bool`
  - `_Run.chart_graph() -> None`
  - 상태 키와 갱신 시점 항목 이름: `"melon_chart_graph"`
- 동작:
  - `slot.minute < 20` 구간마다 실행한다. 이번 정각 파일이 이미 있으면 요청하지 않는다.
  - 응답 시각이 이번 정각이면 저장하고 `status.ok("melon_chart_graph")`를 남긴다.
  - 아직 이전 시각인데 `slot.minute >= 5`이면, 같은 구간 안에서 `POLL_GAP`초 간격으로 최대 `GRAPH_POLLS = 6`회 다시 받는다. `_can_poll()`이 거짓이면 다시 받지 않는다. 매 응답마다 `_seen("melon_chart_graph", hour, fresh)`를 남긴다.
  - `slot.minute < 5`에는 한 번만 받는다. 갱신 전이면 다음 구간으로 미룬다(pending).
  - `GIVE_UP_MINUTE`(15)이 지나도 이전 시각이면 `status.fail("melon_chart_graph", "stale")`을 남긴다. 새벽에도 같다. 1~3위 이용자수는 새벽에도 바뀐다(사용자 캡처 2~6시 값 확인).
  - 실행 순서는 `run_slot`에서 hourly → reports → **chart_graph** → five → daily_check다.
  - `attempt(..., job_key="melon_chart_graph")`로 감싼다.
  - 보관은 계속한다. `prune` 대상이 아니다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_store.py`: `test_chart_graph_saved_by_rank_hour`. 저장한 뒤 `users/2026-12-11/18.json`이 있는지, `has_chart_graph(18시)`가 참인지 확인한다.
  - `test_collect.py`: 가짜 transport를 쓴다.
    - `test_chart_graph_saved_at_05_slot`: 첫 응답은 17:00, 두 번째는 18:00이다. 18:05 구간에서 요청 2회, 파일 저장, timing 기록의 `stale_checks == 1`을 확인한다.
    - `test_chart_graph_pending_before_05`: 18:00 구간에 17:00 응답이 온다. 요청 1회, 파일 없음, `res["skipped"]`에 `"melon_chart_graph:pending"`이 있어야 한다.
    - `test_chart_graph_not_refetched_when_saved`: 파일이 이미 있으면 요청이 0회다.
    - `test_chart_graph_stale_after_15`: 18:15 구간에서 계속 17:00이면, 상태 `melon_chart_graph`의 `consecutive_failures`가 1이다.
- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_store tests.test_collect -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 전체 통과 확인** — `python -m unittest discover -s tests -v`
- [ ] **Step 5: README의 "데이터 폴더 구조"에 한 줄을 넣는다.** `users/YYYY-MM-DD/HH.json  멜론 실시간 차트 1~3위 24시간 이용자수·성비·연령대·시간 그래프 (계속 보관)`
- [ ] **Step 6: 커밋** — `feat: 1~3위 24시간 이용자수 매시간 저장`

### Task 3: TOP100 5분 그래프 저장

**Files:**
- Modify: `collector/store.py` (`save_top_five`), `collector/collect.py` (`_Run.top_five()`, `run_slot`)
- Test: `tests/test_store.py`, `tests/test_collect.py`

**Interfaces:**
- Consumes: `melon.TOP_FIVE`, `melon.parse_top_five` (Task 1)
- Produces:
  - `Store.save_top_five(slot: datetime, f: dict) -> None`: `five_top/YYYY-MM-DD/HH.json`에 `{**f, "slot": fmt(slot)}`를 **덮어쓴다**. 한 시간 동안 점이 늘어나므로 마지막 것이 그 시간 전체다.
    - 날짜와 시는 구간 시각 기준이다. 단, 구간이 정각(:00)이고 점이 12개 이상이면 직전 시간의 완성본으로 보고 직전 시 파일에 쓴다.
  - `_Run.top_five() -> None`: 상태 키 `"melon_top_five"`. 매 5분 구간 `five` 다음에 실행하고, `attempt(..., job_key="melon_top_five")`로 감싼다.
- 보관: `Store.prune`에 `five_top` 날짜 폴더 정리를 넣는다. 30일이 지난 날짜 폴더를 지운다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_top_five_overwrites_same_hour`: 18:40과 18:45에 저장하면 파일이 하나이고, 내용은 마지막 것이다.
  - `test_top_five_full_hour_at_00_goes_to_previous_hour`: 점 12개를 19:00 구간에 저장하면 `five_top/…/18.json`에 들어가야 한다.
  - `test_prune_removes_old_five_top_days`
  - `test_collect.py`의 `test_top_five_runs_every_slot`: 요청 1회, 상태 ok, 파일 저장을 확인한다.
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현**
- [ ] **Step 4: 전체 통과 확인**
- [ ] **Step 5: README 폴더 구조에 한 줄을 넣는다.** `five_top/YYYY-MM-DD/HH.json  멜론 TOP100 5분 그래프 (30일)`
- [ ] **Step 6: 커밋** — `feat: 멜론 TOP100 5분 그래프 저장`

### Task 4: 30·40·50분 TOP100 100곡 리포트

**Files:**
- Modify: `collector/select.py` (`select_predict_targets`)
- Modify: `collector/collect.py` (`reports()`가 :30·:40·:50에 100곡 배치를 돌림, `_report_one`)
- Modify: `collector/store.py` (`save_predict`, prune 규칙)
- Modify: `collector/http.py` (`CAPS["melon"]`)
- Test: `tests/test_select.py`, `tests/test_collect.py`, `tests/test_store.py`

**Interfaces:**
- Consumes: 기존 `select_report_targets(songs, snaps, cap=10)`, `_poll_report`, `_report_one`
- Produces:
  - `select_predict_targets(songs, snaps, limit: int) -> list[dict]`
    - 기존 `select_report_targets` 결과를 앞에 두고(같은 순서와 `reason`), 그 뒤에 TOP100 순위표의 나머지 곡을 순위 순으로 붙인다. 붙는 곡의 `reason`은 `"top100"`, `key`는 리센느 곡이면 그 key이고 아니면 `None`이다.
    - 전체 길이는 앞부분 + TOP100 중 `rank <= limit`인 곡이다. 리센느 곡과 TOP3는 limit와 상관없이 늘 들어간다.
    - TOP100 순위표가 없으면 기존 결과만 돌려준다.
  - 상수 (`collect.py`):
    - `PREDICT_MINUTES = (30, 40, 50)`
    - `PREDICT_LIMIT_FULL = 100`
    - `PREDICT_LIMIT_REDUCED = 30`
    - `PREDICT_BUDGET_SECONDS = 200`: 구간 시작부터 이 시간이 지나면 남은 곡은 건너뛴다.
    - `PREDICT_RESERVE = 20`: 멜론 남은 한도가 이 값 미만이면 멈춘다.
  - `Store.save_predict(slot: datetime, doc: dict) -> None`
    - 경로: `predict/YYYY-MM-DD/HH-MM.json` (구간 시각 기준).
    - `doc` 구성: `{"slot": fmt(slot), "recent_time": str|None, "mode": "full"|"reduced", "complete": bool, "requested": int, "rows": [...]}`
    - `rows`의 각 항목: `{"rank", "song_id", "listeners", "prediction", "recent_time"}`. `rank` 순으로 정렬한다.
  - `http.CAPS["melon"] = 450`
- 동작 (`slot.minute in PREDICT_MINUTES`일 때 `reports()` 안에서):
  - 대상은 `select_predict_targets(..., limit=현재 모드의 limit)`다. 첫 곡은 기존처럼 `_poll_report`로 갱신을 확인한다.
  - TOP100에 있는 곡(이유와 상관없이)은 `rows`에 넣는다.
  - `reason == "top100"`인 곡은 `store.append_report`를 부르지 **않는다.** 곡마다 파일이 100개 생기는 것을 막기 위해서다. 리센느·TOP3 처리는 기존 그대로다.
  - 20곡마다 `save_predict(..., complete=False)`로 중간 저장한다. 끝나면 `complete=True`로 저장한다. 예산 초과, 한도 부족, 차단으로 멈추면 `complete=False`로 남긴다.
  - `PREDICT_MINUTES`가 아닌 10분 구간(:00·:10·:20)은 기존 동작 그대로다.
  - 한도 계산 메모 (`http.py` 주석에 남긴다):
    - 기존 최대: 약 94 + 재확인 35
    - 100곡 배치: 3회 × 약 95
    - 이용자수 그래프: 최대 7
    - TOP100 5분 그래프: 12
    - 합계 약 450
- 보관: `Store.prune`은 30일이 지난 `predict/<날짜>/` 안의 파일을 지운다. 단 `HH-50.json`은 남긴다. 적중 기록용 요약이다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_select.py`
    - `test_predict_targets_keep_rescene_and_top3_first`: 리센느 곡이 45위, TOP3가 있을 때 앞 4개는 기존 순서이고, 그 뒤로 4위, 5위… 순서이며 중복이 없다.
    - `test_predict_targets_reduced_limit`: `limit=30`이면 TOP100 쪽은 30위까지만 들어간다. 45위 리센느 곡은 여전히 들어간다.
    - `test_predict_targets_without_top100`: TOP100 순위표가 없으면 기존 결과와 같다.
  - `test_collect.py` (가짜 transport, 시각을 흐르게 하는 가짜 clock)
    - `test_predict_batch_full_at_30`: TOP100 순위표가 5곡짜리 가짜다. 리포트 5개를 요청하고, `predict/…/18-30.json`이 `complete: true`, `rows` 5개, 예측과 감상자가 채워졌는지 확인한다. 리센느가 아닌 곡의 `reports/<id>/` 파일은 없어야 한다.
    - `test_predict_no_prediction_row_kept`: 예측이 없는 응답은 그 행의 `prediction`이 `None`이고 `listeners`는 채워진다.
    - `test_predict_budget_stops_batch`: clock이 요청마다 60초씩 흐르면, 200초가 지난 뒤의 곡은 요청하지 않고 `complete: false`다.
    - `test_predict_reserve_stops_batch`: 멜론 남은 한도가 20 미만이 되면 멈춘다.
    - `test_reports_at_20_unchanged`: :20 구간은 기존과 같은 요청 수이고, predict 파일이 생기지 않는다.
  - `test_store.py`의 `test_prune_predict_keeps_50`
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현**
- [ ] **Step 4: 전체 통과 확인**
- [ ] **Step 5: 문서 갱신**
  - README 폴더 구조에 한 줄을 넣는다. `predict/YYYY-MM-DD/HH-MM.json  30·40·50분 TOP100 예측·감상자 수 (30일, 이후 :50만)`
  - 1단계 설계 문서 5장 "요청 상한" 문단 끝에 덧붙인다. "2026-12-11 사용자 결정으로 30·40·50분 TOP100 전체 조회 추가, 멜론 상한 450 (2단계 설계 4.1)."
- [ ] **Step 6: 커밋** — `feat: 30·40·50분 TOP100 100곡 예측 수집`

### Task 5: 차단 뒤 축소 모드

**Files:**
- Modify: `collector/collect.py` (모드 결정, 차단 기록)
- Test: `tests/test_collect.py`

**Interfaces:**
- Consumes: Task 4의 상수와 `save_predict`
- Produces: `data/predict_state.json` = `{"blocked_at": [fmt, …], "reduced_until": fmt|None}`
- 규칙 (설계 4.1):
  - 100곡 배치 중 `BlockedError`가 나면 `blocked_at`에 시각을 더한다. 남은 곡은 기존 `attempt`의 `can_request` 덕분에 요청하지 않는다. 지금까지 받은 것을 `complete: false`로 저장한다.
  - 모드 결정 (`_predict_mode(now) -> "full" | "reduced"`):
    - 오늘(KST) `blocked_at`이 2개 이상이면 오늘 끝까지 `reduced`다.
    - 1개면 `blocked_at + 60분(쉬는 시간) + 60분`까지 `reduced`이고, 그 뒤에는 `full`이다.
    - 없으면 `full`이다.
  - `reduced`일 때 `save_predict`의 `mode`는 `"reduced"`이고 limit는 30이다.
  - 알림은 기존 차단 알림(사이트 `melon`)을 그대로 쓴다. 새 이슈 종류는 만들지 않는다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_block_mid_batch_saves_partial_and_reduces`: 3번째 요청이 403이면 요청이 3회에서 멈추고, `complete: false`, `rows` 2개, `predict_state.blocked_at` 1개다.
  - `test_mode_reduced_window`: 차단 시각 + 90분이면 `reduced`, + 121분이면 `full`이다.
  - `test_second_block_same_day_reduced_until_midnight`: 차단이 두 번이면 23:50에도 `reduced`이고, 다음 날 00:30에는 `full`이다.
  - `test_reduced_mode_limits_to_30`: 모드가 `reduced`이면 대상이 TOP100 30위까지 + 리센느·TOP3이다.
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현**
- [ ] **Step 4: 전체 통과 확인**
- [ ] **Step 5: 커밋** — `feat: 예측 배치 차단 시 축소 모드`

### Task 6: 실측 확인과 운영 반영

**Files:**
- 코드 변경 없음. 실측에서 응답 형식이 계획과 다르면 해당 Task의 해석 함수와 테스트를 고친다.

- [ ] **Step 1: 이 PC에서 한 구간을 실제로 실행한다.** `COLLECTOR_DEV=1`(시간당 20회 상한)로, 그 시각의 정각 직후 또는 :05 구간을 돌린다. 이용자수 그래프와 TOP100 5분 그래프가 저장되는지 확인한다. 100곡 배치는 이 PC에서 돌리지 않는다. 상한 20회 안에서 끝나지 않기 때문이다. 테스트로 대신한다.
- [ ] **Step 2: 전체 테스트 통과 확인** — `python -m unittest discover -s tests -v`
- [ ] **Step 3: 사용자에게 확인을 받는다.** 묻는 내용은 "main 브랜치를 깃허브에 올리고 수집 실행을 새로 시작할까요?"이다. 승인 뒤 다음을 한다.
  - 지금 도는 실행을 취소한다.
  - 푸시한다.
  - `collect.yml`을 수동으로 실행한다.
- [ ] **Step 4: 다음 :30·:50 구간이 지나면 data 브랜치를 확인한다.**
  - `predict/…/HH-30.json`이 `complete: true`이고 rows가 약 100개인지 본다.
  - `users/…/HH.json`이 매시간 생기는지 본다.
  - `http_state.json`의 멜론 요청 수가 450 아래인지 본다.
  - `status.json`에 차단 기록이 없는지 본다.
  - 결과를 사용자에게 한국어로 보고한다.
