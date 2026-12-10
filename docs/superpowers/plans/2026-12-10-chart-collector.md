# 리센느 차트 1단계: 차트 데이터 자동 수집 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 멜론·벅스·플로 차트 9종류와 리센느 26곡·멜론 TOP3의 감상자 수·예상 순위를 5분/10분/정각 주기로 수집하고, 플랫폼별 리센느 순위(지니·바이브·애플·스포티파이·일간 차트, 유튜브는 직접 입력)를 더해 JSON 파일로 쌓는 파이썬 수집기를 이 컴퓨터에서 완성한다 (깃허브 업로드는 마지막에 사용자와 함께).

**Architecture:** 출처별 "받기"(`http.py`)와 "해석"(`sources/*.py`, 순수 함수)을 분리하고, `collect.py`가 한 5분 구간(slot)에 할 일을 정해 실행한 뒤 `store.py`가 파일로 저장한다. 해석 함수는 저장해 둔 실제 응답(fixtures)으로 테스트하고, 실제 접속은 요청 상한이 걸린 HTTP 클라이언트만 한다. 실행은 `python -m collector.run`(한 구간 또는 연속 루프)이고, 깃허브 자동 실행 파일은 마지막에 작성만 한다.

**Tech Stack:** Python 3.10 표준 라이브러리만 (테스트: `unittest`, 시간대: `datetime.timezone(timedelta(hours=9))`). 외부 패키지 없음. git.

**Spec:** `docs/specs/2026-12-10-chart-collector-design.md`

## Global Constraints

- 모든 시각은 KST(UTC+9, 서머타임 없음). `zoneinfo`는 윈도우에 시간대 DB가 없으므로 쓰지 않는다. 저장 형식은 `YYYY-MM-DDTHH:MM+09:00`.
- 외부 패키지 설치 금지. 테스트는 `python -m unittest`.
- User-Agent: `Mozilla/5.0 (Windows NT 10.0; Win64; x64)`, 요청 타임아웃 12초.
- 같은 사이트 연속 요청 사이 최소 1초 간격.
- 사이트별 1시간 요청 상한 — 운영: 멜론 130 / 벅스 10 / 플로 6 / 지니 12 / 바이브 4 / 애플 4 / 스포티파이 6 (설계상 멜론 최대 94회 + 일간 확인 + 정각 차트 재시도 여유). **개발 모드(환경변수 `COLLECTOR_DEV=1`)**: 사이트별 20 (사용자 승인 한도). 상한에 닿으면 요청하지 않고 그 작업을 건너뛴다.
- 멜론 곡별 리포트(리센느용)는 10분 구간마다 최대 10곡(1시간 60회). TOP3 조회는 이 상한에 포함하지 않는다.
- 403·429 응답은 재시도하지 않고 그 사이트를 60분 쉰다. 타임아웃·5xx는 5초, 15초 뒤 최대 2번 재시도.
- 수집 실패 시각의 값은 저장하지 않는다(0이나 다른 시각 값으로 채우지 않음).
- 라이선스 없는 `ISD-melonchart/melon-chart-observatory` 코드는 복사 금지. `bunniesnu/melon-api`(MIT)에서 가져온 설정값·코드가 있으면 `THIRD_PARTY_NOTICES.md`에 MIT 고지문을 넣는다.
- 실제 접속은 Task 15(실측 점검)와 Task 4의 예측 응답 받기에서만 한다. 나머지 테스트는 fixtures만 쓴다.
- 작업 순서: Task 1 → 16 순서대로. (Task 11~14는 플랫폼별 순위 페이지용 추가분)
- 유튜브는 자동 수집하지 않는다(설계 3장). 로봇 확인 퍼즐 우회, 비공개 키 추출 금지.
- 스포티파이 비밀값(client id/secret, refresh token)은 환경변수로만 받고 파일·로그·커밋에 절대 남기지 않는다.
- 데이터 폴더 기본값: 프로젝트 안 `data/` (깃허브에서는 데이터 전용 브랜치). `data/`는 코드 브랜치의 `.gitignore`에 넣는다.

## Review Focus

1. **새벽 시간대(01~07시)에 정각 차트가 갱신되지 않음** — 멜론 HOT100 그래프의 시간 축이 02~06시를 건너뛴다. 기대 시각 데이터가 끝까지 안 오면 "실패"가 아니라 "갱신 없음"으로 기록하고 알림을 열지 않아야 한다. → Task 9 테스트 `test_hourly_no_update_at_dawn_is_not_failure`.
2. **정각 직후 이전 시각 차트가 오는 경우** — 22:00 구간에 21:00 순위표가 오면 저장하지 않고 다음 5분 구간에 다시 시도, :15까지 안 바뀌면 그 시각을 포기. → Task 9 `test_hourly_stale_response_retried_then_given_up`.
3. **같은 곡의 두 번호(YoYo)가 동시에 차트에 있음** — 높은 순위 하나로 보여야 한다. → Task 1 `test_best_rank_picks_higher_of_two_ids`.
4. **응답 형식이 바뀜(키 누락, 빈 목록, HTML 구조 변경)** — 해석 함수가 `ParseError`를 내고 이상한 값(0위, 빈 순위표)을 저장하지 않아야 한다. → Task 4 `test_parse_errors_on_missing_keys`, Task 5 `test_bugs_parse_error_on_empty_table`.
5. **차단(403/429)이 30분 넘게 계속됨** — 그 사이트 요청을 멈추고, 다른 사이트 수집은 계속하며, 알림이 한 번만 열린다. → Task 7 `test_alert_opened_once_for_prolonged_failure`, Task 9 `test_one_source_blocked_others_continue`.

---

## File Structure

```
collector/
  __init__.py
  timeutil.py        # KST, slot 계산, 시각 문자열
  songs.json         # 리센느 26곡 (설정)
  songs.py           # 곡 목록 로드, 번호/제목 매칭, 같은 곡 묶기
  http.py            # 요청, 간격, 재시도, 차단 감지, 시간당 상한
  sources/
    __init__.py      # ParseError
    melon.py         # 멜론 응답 해석 (순수 함수)
    bugs.py          # 벅스 HTML 해석
    flo.py           # 플로 JSON 해석
  select.py          # 곡별 리포트 조회 대상 고르기
  store.py           # 파일 저장, latest.json, 보관 기간 정리
  status.py          # 출처별 상태, 차단 쉬기, 알림 판단
  alerts.py          # 깃허브 이슈 열기/닫기 (토큰 없으면 파일로)
  collect.py         # 한 구간 실행 (오케스트레이션)
  run.py             # 명령줄 실행 (--slot / --loop / --offline)
tests/
  fixtures/          # 저장해 둔 실제 응답
  test_*.py
.github/workflows/collect.yml   # Task 12에서 작성만
THIRD_PARTY_NOTICES.md
README.md
```

## 공통 데이터 형식 (여러 Task가 같이 쓰는 이름)

```python
# collector/sources/__init__.py
class ParseError(Exception): ...

# 순위표 한 줄
ChartEntry = {"rank": int, "song_id": str, "title": str, "artist": str,
              "artist_ids": list[str], "rank_change": int | None, "is_new": bool}
# 정각 순위표
ChartSnapshot = {"chart": str, "rank_time": str, "entries": list[ChartEntry]}
#   chart 키: "melon_top100" | "melon_realtime" | "melon_hot100_d100" | "bugs_realtime" | "flo_24h"
# HOT100 5분 그래프
FiveGraph = {"chart": "melon_hot100_5min", "rank_time": str,
             "songs": [{"rank": int, "song_id": str, "title": str, "artist": str,
                        "score": float, "points": list[float]}]}
# HOT100 시간 그래프 (+ TOP100 쪽 시간별 순위 ent_ranks)
HourGraph = {"chart": "melon_hot100_graph", "rank_time": str, "x_labels": list[str],
             "ent_x_labels": list[str],
             "songs": [{"rank": int, "song_id": str, "title": str, "points": list[float],
                        "ent_ranks": list[int | None], "peak_time": str | None,
                        "first_rank_count": int | None, "first_rank_serial_count": int | None}]}
# 곡별 리포트 (10분)
ChartReport = {"song_id": str, "recent_time": str, "listeners": int | None,
               "rank_history": [{"label": str, "rank": int | None}],
               "prediction": {"label": str, "rank": int} | None,
               "yesterday_daily_rank": int | None, "first_no1_date": str | None, "no1_count": int | None}
```

---

### Task 1: 프로젝트 뼈대, fixtures, 리센느 곡 목록

**Files:**
- Create: `collector/__init__.py`, `collector/songs.json`, `collector/songs.py`, `tests/__init__.py`, `tests/test_songs.py`, `.gitignore`, `tests/fixtures/*`

**Interfaces:**
- Produces:
  - `Song` = dict `{"key": str, "title": str, "album": str, "issue_date": "YYYY-MM-DD", "melon_ids": list[str], "bugs_ids": list[str], "flo_ids": list[str]}`
  - `load_songs(path: str | None = None) -> list[Song]` (기본 `collector/songs.json`)
  - `song_by_melon_id(songs: list[Song]) -> dict[str, Song]`
  - `normalize_title(title: str) -> str` — 소문자, 공백·괄호 안 부제 제거 전 비교용 (예: `"백화요란 (Inside Out)"` → `"백화요란"`, `"LOVE ATTACK"` → `"loveattack"`)
  - `match_entry(songs: list[Song], entry: ChartEntry, platform: str) -> Song | None` — 번호(`{platform}_ids`) 우선, 없으면 아티스트에 `리센느` 또는 `RESCENE` 포함 + `normalize_title` 일치
  - `best_rank(songs_entries: list[ChartEntry]) -> ChartEntry` — 같은 곡 여러 줄 중 순위가 가장 높은(숫자가 작은) 것
  - `RESCENE_ARTIST_ID = "3709231"`

- [ ] **Step 1: git 저장소 만들기와 fixtures 복사**

```bash
cd "c:/Users/user/Desktop/리센느 차트" && git init
mkdir -p tests/fixtures
cp "C:/Users/user/AppData/Local/Temp/claude/s/073454006142/scratchpad/probe/"{five.json,report.json,realtime.json,hot100d100.json,hourgraph.json,flo.json,bugs.html,melon_top.html} tests/fixtures/
```
fixture 이름을 바꾼다: `melon_five.json`, `melon_report.json`, `melon_realtime.json`, `melon_hot100_d100.json`, `melon_hourgraph.json`, `flo_chart.json`, `bugs_realtime.html`, `melon_top100.html`. `.gitignore`에 `data/`, `__pycache__/`.

- [ ] **Step 2: `collector/songs.json` 작성** — 설계 문서 부록 A의 26곡 그대로. 앨범명·발매일은 설계 문서 4장 표와 멜론 목록 기준. YoYo는 `"melon_ids": ["37264967", "37348528"]`, `issue_date`는 앞선 것(`2024-02-29`). `bugs_ids`, `flo_ids`는 빈 목록.

- [ ] **Step 3: 실패하는 테스트 작성** (`tests/test_songs.py`)

```python
def test_loads_26_songs(self):
    self.assertEqual(len(load_songs()), 26)
def test_yoyo_has_two_melon_ids(self):
    m = song_by_melon_id(load_songs())
    self.assertIs(m["37264967"], m["37348528"])
def test_best_rank_picks_higher_of_two_ids(self):
    a = {"rank": 40, "song_id": "37264967", ...}; b = {"rank": 12, "song_id": "37348528", ...}
    self.assertEqual(best_rank([a, b])["rank"], 12)
def test_match_by_title_when_no_platform_id(self):
    e = {"rank": 5, "song_id": "999", "title": "LOVE ATTACK", "artist": "RESCENE (리센느)", "artist_ids": [], ...}
    self.assertEqual(match_entry(load_songs(), e, "bugs")["key"], "love-attack")
def test_no_match_for_other_artist_same_title(self):
    e = {... "title": "Mood", "artist": "다른가수" ...}
    self.assertIsNone(match_entry(load_songs(), e, "flo"))
def test_normalize_title_drops_subtitle(self):
    self.assertEqual(normalize_title("백화요란 (Inside Out)"), "백화요란")
```

- [ ] **Step 4: 실패 확인** — Run: `python -m unittest tests.test_songs -v` / Expected: ImportError 또는 FAIL

- [ ] **Step 5: `collector/songs.py` 구현** (위 Interfaces 그대로)

- [ ] **Step 6: 통과 확인** — Run: `python -m unittest tests.test_songs -v` / Expected: 6 tests OK

- [ ] **Step 7: Commit** — `git add -A && git commit -m "feat: 프로젝트 뼈대와 리센느 곡 목록"`

---

### Task 2: 시간과 구간(slot) 계산

**Files:** Create `collector/timeutil.py`, `tests/test_timeutil.py`

**Interfaces:**
- Produces:
  - `KST = timezone(timedelta(hours=9))`
  - `now_kst() -> datetime`
  - `floor_slot(dt: datetime) -> datetime` — 5분 단위 내림, 초 0
  - `fmt(dt: datetime) -> str` — `"2026-12-10T22:05+09:00"`
  - `parse_melon_time(day: str, hour: str) -> datetime` — `("2026.12.10", "22:05")` → KST datetime
  - `due_jobs(slot: datetime) -> set[str]` — 값: `"five"`(매 5분), `"reports"`(분 % 10 == 0), `"hourly"`(분 < 20, 즉 :00~:15 구간; 정각 차트는 Task 9가 이미 받았으면 건너뜀)

- [ ] **Step 1: 실패하는 테스트**

```python
def test_floor_slot(self): self.assertEqual(floor_slot(dt(22, 7, 41)), dt(22, 5, 0))
def test_due_jobs_on_hour(self): self.assertEqual(due_jobs(dt(22, 0)), {"five", "reports", "hourly"})
def test_due_jobs_at_35(self): self.assertEqual(due_jobs(dt(22, 35)), {"five"})
def test_due_jobs_at_15(self): self.assertEqual(due_jobs(dt(22, 15)), {"five", "hourly"})
def test_due_jobs_at_20(self): self.assertEqual(due_jobs(dt(22, 20)), {"five", "reports"})
def test_parse_melon_time(self): self.assertEqual(fmt(parse_melon_time("2026.12.10", "22:05")), "2026-12-10T22:05+09:00")
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_timeutil -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 6 tests OK
- [ ] **Step 5: Commit** — `"feat: KST 구간 계산"`

---

### Task 3: HTTP 클라이언트 (간격, 재시도, 차단, 시간당 상한)

**Files:** Create `collector/http.py`, `tests/test_http.py`

**Interfaces:**
- Consumes: `timeutil.now_kst`
- Produces:
  - `class BlockedError(Exception)` (403/429), `class FetchError(Exception)` (재시도 후에도 실패), `class CapReached(Exception)`
  - `SITE_OF(url: str) -> str` — 호스트 → `"melon"` | `"bugs"` | `"flo"` | `"genie"` | `"vibe"` | `"apple"` | `"spotify"` (`melon.com`, `m2.melon.com`, `m.app.melon.com` 모두 `"melon"`; `music.bugs.co.kr`, `m.bugs.co.kr`는 `"bugs"`; `apis.naver.com`은 `"vibe"`; `*.spotify.com`은 `"spotify"`)
  - `post_form(self, url: str, data: dict, headers: dict | None = None) -> bytes` — `application/x-www-form-urlencoded` POST. 상한·간격·재시도·차단 규칙은 `get`과 같다. `get(self, url, headers=None)`도 추가 헤더를 받는다(바이브 `Accept: application/json`, 스포티파이 `Authorization`).
  - `class Client:`
    - `__init__(self, state_path: str, transport=None, sleep=time.sleep, clock=now_kst, dev: bool | None = None)` — `transport(url, headers, timeout) -> (status:int, body:bytes)`, 기본은 `urllib.request`. `dev` 기본값은 환경변수 `COLLECTOR_DEV == "1"`.
    - `get(self, url: str) -> bytes` — 상한 확인 → 같은 사이트 마지막 요청과 1초 간격 → 요청 → 403/429면 `BlockedError` (재시도 안 함) → 타임아웃·5xx면 5초, 15초 뒤 재시도, 그래도 실패면 `FetchError`
    - `get_json(self, url: str) -> dict` — `get` 후 UTF-8 JSON 해석
    - `requests_this_hour(self, site: str) -> int`
  - 상한: `CAPS = {"melon": 130, "bugs": 10, "flo": 6, "genie": 12, "vibe": 4, "apple": 4, "spotify": 6}`, 개발 모드 `DEV_CAP = 20`. 시간당 횟수는 `state_path` JSON에 `{"melon": {"hour": "2026-12-10T22", "count": 7}, ...}`로 저장해 프로세스가 바뀌어도 유지.
  - 멜론 JSON 주소에는 `_=<밀리초 타임스탬프>`를 붙이지 않는다(캐시 회피 불필요). 헤더는 User-Agent만.

- [ ] **Step 1: 실패하는 테스트** (가짜 transport, 가짜 sleep으로)

```python
def test_403_raises_blocked_without_retry(self):  # transport 호출 1번
def test_timeout_retried_twice_then_fetch_error(self):  # 호출 3번, sleep 인자 [5, 15] 포함
def test_dev_cap_20_per_hour(self):  # dev=True, 20번 성공 후 21번째 CapReached, transport 호출 20번
def test_cap_counter_persists_across_clients(self):  # 같은 state_path로 새 Client → 횟수 이어짐
def test_cap_resets_next_hour(self):  # clock을 다음 시로 → 다시 허용
def test_min_spacing_one_second_same_site(self):  # 연속 2회 → sleep(≈1.0) 호출
def test_site_of_hosts(self):
    self.assertEqual(SITE_OF("https://m.app.melon.com/chart/x"), "melon")
    self.assertEqual(SITE_OF("https://music.bugs.co.kr/chart"), "bugs")
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_http -v`
- [ ] **Step 3: 구현** — `urllib.request.Request(url, headers={"User-Agent": UA})`, `urlopen(timeout=12)`, `HTTPError.code`로 상태 판별
- [ ] **Step 4: 통과 확인** — 7 tests OK
- [ ] **Step 5: Commit** — `"feat: 요청 간격·재시도·차단·시간당 상한이 있는 HTTP 클라이언트"`

---

### Task 4: 멜론 응답 해석

**Files:** Create `collector/sources/__init__.py`, `collector/sources/melon.py`, `tests/test_melon.py`, `tests/fixtures/melon_report_predicted.json`

**Interfaces:**
- Consumes: `timeutil.parse_melon_time, fmt`, `ParseError`
- Produces (모두 순수 함수, 입력은 응답 원문):
  - 주소 상수: `TOP100_HTML = "https://www.melon.com/chart/index.htm"`, `REALTIME = "https://m.app.melon.com/chart/hourly/hourlyChartList.json?cpId=AS40&cpKey=14LNM3&v=4.0&resolution=2&appVer=4.1.0.1&osVersion=11&isRecom=N&pageSize=100"`, `HOT100_D100 = "https://m2.melon.com/m6/chart/hot100/list.json?chartType=D100&cpId=IS40&cpKey=17LNM9&appVer=6.22.1"`, `HOUR_GRAPH = "https://m2.melon.com/m6/chart/hour/graph.json?v=4.0&cpId=IS40&cpKey=17LNM9"`, `five_graph_url(minute: int) -> str` (`https://m2.melon.com/m6/chart/hour/five/graph.json?v=4.0&minute={minute}`), `report_url(song_id: str) -> str` (`https://m2.melon.com/m6/chart/song/chartReport.json?appVer=6.6.2.1&songId={song_id}`)
  - `parse_top100_html(html: str) -> ChartSnapshot` — `class="year"`(YYYY.MM.DD) + `class="hour"`(HH:00)으로 `rank_time`, `tr[data-song-no]` 행 100개. 100개가 아니면 `ParseError`.
  - `parse_song_list(data: dict, chart: str, list_key: str) -> ChartSnapshot` — 실시간(`CHARTLIST`)과 HOT100(`SONGLIST`) 공용. `rank_time` = `RANKDAY`+`RANKHOUR`. `rank_change`는 `RANKTYPE`(`UP`/`DOWN`/`NONE`/`NEW`)과 `RANKGAP`으로: UP → +gap, DOWN → −gap, NEW → None + `is_new=True`.
  - `parse_five_graph(data: dict) -> FiveGraph` — `rank_time` = `RANKDAY` + `RANKHOUR`, 곡별 `score = LSTGRPCURSCORE`, `points = [float(VAL) ...]`, `rank = GRAPHCHARTINFO.CURRANK`
  - `parse_hour_graph(data: dict) -> HourGraph` — `x_labels = XCATE`, `ent_x_labels = ENTCHARTXCATE`, `points`는 `GRAPHDATA[].VAL`, `ent_ranks`는 `ENTGRAPHDATA[].RANK`(빈 값은 None), `peak_time = PEEKTIME`, `first_rank_count = FIRSTRANKCOUNT`, `first_rank_serial_count = FIRSTRANKSERIALCOUNT`
  - `parse_report(data: dict) -> ChartReport` — `listeners = int(LISTENERCHART.TITLE.VALUE에서 쉼표 제거)`, 값이 없거나 숫자가 아니면 None. `rank_history`는 `RANKCHART.XLABELS[i].XLABEL`과 `DATA`의 `XINDEX == i` 값 짝짓기. 예측은 `RANKCHART`에 `PREDICTEDDATA`가 있거나 마지막 라벨이 `"예측"`일 때만 `{"label", "rank"}`, 아니면 None. `yesterday_daily_rank`, `first_no1_date`(`YESTERCHARTINFO.FIRSTINFOVALUE`, `YYYY.MM.DD`), `no1_count`(`SECONDINFOVALUE`의 숫자, 예 `"27회"` → 27)
  - 공통: 응답 최상위에 `response`가 없거나 필요한 키가 없으면 `ParseError`

- [ ] **Step 1: 예측이 들어 있는 리포트 응답 받기 (실제 접속 1회)** — 매시 30~50분 사이에, `COLLECTOR_DEV=1`로 `Client`를 써서 현재 TOP100 1위 곡의 `report_url`을 1번 받아 `tests/fixtures/melon_report_predicted.json`으로 저장. `RANKCHART`의 마지막 라벨과 `PREDICTEDDATA` 구조를 열어 보고, 위 예측 규칙과 다르면 이 Task의 `parse_report` 예측 규칙을 실제 구조에 맞게 고친다(바꾼 내용을 커밋 메시지에 적기). 30~50분이 아니면 그 시간까지 다른 Step을 먼저 진행한다.

- [ ] **Step 2: 실패하는 테스트** (`tests/test_melon.py`, fixtures 사용)

```python
def test_top100_html_has_100_and_time(self):
    s = parse_top100_html(read("melon_top100.html"))
    self.assertEqual(len(s["entries"]), 100); self.assertEqual(s["rank_time"], "2026-12-10T21:00+09:00")
    self.assertEqual(s["entries"][0]["rank"], 1)
def test_realtime_parse(self):
    s = parse_song_list(read_json("melon_realtime.json"), "melon_realtime", "CHARTLIST")
    self.assertEqual(len(s["entries"]), 100); self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")
def test_hot100_d100_parse(self):  # SONGLIST 100개, 1위 rank_change == 0
def test_five_graph_top5(self):
    g = parse_five_graph(read_json("melon_five.json"))
    self.assertEqual(len(g["songs"]), 5); self.assertEqual(g["rank_time"], "2026-12-10T22:05+09:00")
    self.assertAlmostEqual(g["songs"][0]["score"], 11.63939)
def test_hour_graph_ent_ranks(self):
    h = parse_hour_graph(read_json("melon_hourgraph.json"))
    self.assertEqual(h["songs"][0]["ent_ranks"][:3], [3, 4, 3]); self.assertEqual(h["songs"][0]["first_rank_serial_count"], 7)
def test_report_listeners_and_no1(self):
    r = parse_report(read_json("melon_report.json"))
    self.assertEqual(r["listeners"], 2953); self.assertEqual(r["no1_count"], 27)
    self.assertEqual(r["first_no1_date"], "2026.11.13"); self.assertIsNone(r["prediction"])
def test_report_prediction_present(self):
    r = parse_report(read_json("melon_report_predicted.json"))
    self.assertIsInstance(r["prediction"]["rank"], int)
def test_parse_errors_on_missing_keys(self):
    with self.assertRaises(ParseError): parse_five_graph({"response": {}})
    with self.assertRaises(ParseError): parse_song_list({"response": {"CHARTLIST": []}}, "melon_realtime", "CHARTLIST")
    with self.assertRaises(ParseError): parse_top100_html("<html></html>")
```

- [ ] **Step 3: 실패 확인** — `python -m unittest tests.test_melon -v`
- [ ] **Step 4: 구현** — HTML은 `re`로 `tr` 단위를 잘라 해석(표준 라이브러리만). 순위표 길이 규칙: TOP100·실시간·HOT100은 정확히 100줄, 아니면 `ParseError`.
- [ ] **Step 5: 통과 확인** — 8 tests OK
- [ ] **Step 6: Commit** — `"feat: 멜론 응답 해석"` (bunniesnu/melon-api의 주소·cpId 값을 썼으므로 `THIRD_PARTY_NOTICES.md`에 MIT 고지문 추가해 함께 커밋)

---

### Task 5: 벅스·플로 해석

**Files:** Create `collector/sources/bugs.py`, `collector/sources/flo.py`, `tests/test_bugs_flo.py`

**Interfaces:**
- Produces:
  - `bugs.URL = "https://music.bugs.co.kr/chart/track/realtime/total"`
  - `bugs.parse_realtime(html: str) -> ChartSnapshot` (`chart="bugs_realtime"`) — 기준 시각은 첫 `<time datetime="YYYY.MM.DD HH:MM">`. 행은 `<tr ... trackId="…" rowType="track">`, 순위 `div.ranking strong`, 제목 `p.title a` 텍스트, 아티스트 `p.artist a` 텍스트, `artist_ids`는 `tr`의 `artistId`. 등락은 `p.change`의 클래스(`up`/`down`/`none`/`new`)와 `em` 숫자. 100줄이 아니면 `ParseError`.
  - `flo.URL = "https://www.music-flo.com/api/display/v1/browser/chart/1/track/list?size=100"`
  - `flo.parse_chart(data: dict, fetched_at: datetime) -> ChartSnapshot` (`chart="flo_24h"`) — `data.trackList` 100곡, 순위는 목록 순서(1부터), `song_id = str(id)`, 제목 `name`, 아티스트 `representationArtist.name`, `artist_ids`는 `artistList[].id`. 기준 시각은 `basedOnUpdate`의 `(NN시 기준)`에서 시를 뽑아 `fetched_at` 날짜와 합침(뽑은 시가 `fetched_at` 시보다 크면 전날). 등락: `rank.rankBadge`(양수 상승, 음수 하락), `rank.newYn == "Y"`면 `is_new`.

- [ ] **Step 1: 실패하는 테스트**

```python
def test_bugs_100_rows_and_time(self):
    s = bugs.parse_realtime(read("bugs_realtime.html"))
    self.assertEqual(len(s["entries"]), 100); self.assertEqual(s["rank_time"], "2026-12-10T21:00+09:00")
    self.assertEqual(s["entries"][0]["song_id"], "33972776")
def test_bugs_parse_error_on_empty_table(self):
    with self.assertRaises(ParseError): bugs.parse_realtime("<table></table>")
def test_flo_100_and_hour(self):
    s = flo.parse_chart(read_json("flo_chart.json"), datetime(2026, 12, 10, 22, 7, tzinfo=KST))
    self.assertEqual(len(s["entries"]), 100); self.assertEqual(s["rank_time"], "2026-12-10T22:00+09:00")
def test_flo_hour_before_midnight_uses_previous_day(self):
    # basedOnUpdate "(23시 기준)", fetched_at 2026-12-11 00:03 → "2026-12-10T23:00+09:00"
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_bugs_flo -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 4 tests OK
- [ ] **Step 5: Commit** — `"feat: 벅스·플로 해석"`

---

### Task 6: 저장 (파일 구조, latest.json, 보관 기간 정리)

**Files:** Create `collector/store.py`, `tests/test_store.py`

**Interfaces:**
- Consumes: 공통 데이터 형식, `songs.Song`, `timeutil.fmt`
- Produces:
  - `class Store: __init__(self, root: str)` — 모든 쓰기는 임시 파일에 쓴 뒤 바꿔치기(중간에 끊겨도 깨진 JSON이 남지 않게). JSON은 `ensure_ascii=False`, UTF-8.
  - `save_snapshot(self, snap: ChartSnapshot) -> bool` → `charts/<chart>/<YYYY-MM-DD>/<HH>.json`에 쓰고 True. 이미 있으면 덮어쓰지 않고 False.
  - `has_snapshot(self, chart: str, hour: datetime) -> bool`
  - `latest_snapshot(self, chart: str) -> ChartSnapshot | None`
  - `append_five(self, g: FiveGraph)` → `five/<YYYY-MM-DD>.json` (리스트, 같은 `rank_time` 중복 무시)
  - `save_hour_graph(self, g: HourGraph)` → `hour_graph/<YYYY-MM-DD>/<HH>.json`
  - `append_report(self, r: ChartReport, slot: datetime)` → `reports/<song_id>/<YYYY-MM-DD>.json` (리스트, 항목에 `"slot": fmt(slot)` 추가, 같은 slot 중복 무시)
  - `append_top3(self, slot: datetime, rows: list[dict])` → `top3/<YYYY-MM-DD>.json`; 행 = `{"slot", "rank", "song_id", "title", "artist", "listeners", "prediction"}`
  - `append_song_record(self, key: str, record: dict)` → `songs/<key>/<YYYY-MM>.json`; 레코드 종류: `{"type": "rank", "time", "chart", "rank", "rank_change"}`, `{"type": "listeners", "time", "listeners"}`, `{"type": "prediction", "time", "rank"}`, `{"type": "five", "time", "score", "rank"}`
  - `write_latest(self, latest: dict)` → `latest.json`; `write_json(self, rel: str, obj)` / `read_json(self, rel: str, default)`
  - `prune(self, today: date, keep_days: int = 30)` — `reports/`·`five/`의 날짜 파일 중 `today - keep_days`보다 오래된 것 삭제. `songs/<key>/<YYYY-MM>.json` 중 그 이전 달 파일은 `listeners`·`five` 레코드를 정각(:00) 것만 남기고 줄임. `charts/`, `hour_graph/`, `top3/`는 계속 보관.
- `latest.json` 형식 (Task 9가 채움):
```json
{"updated_at": "...", "songs": {"<key>": {"title": "...", "ranks": {"melon_top100": {"rank": 12, "rank_change": 3, "time": "..."}, "melon_realtime": null}, "listeners": {"value": 2953, "time": "..."}, "prediction": {"rank": 10, "time": "..."}, "five": {"score": 3.1, "rank": 4, "time": "..."}}},
 "top3": [{"rank": 1, "song_id": "...", "title": "...", "artist": "...", "listeners": 2953, "time": "..."}],
 "sources": {"<site>": {"status": "ok|delayed|blocked", "last_success": "..."}},
 "unregistered": [{"song_id": "...", "title": "...", "first_seen": "..."}],
 "platforms": {"<key>": {"<차트 키>": {"rank": 6, "rank_change": 2, "rank_time": "...", "period": "2026-11-27~2026-12-03 (유튜브만)"} }},
 "notice": "멜론·벅스·플로의 데이터이며 각 서비스와 제휴 관계가 아닙니다."}
```

- [ ] **Step 1: 실패하는 테스트** (임시 폴더 사용)

```python
def test_snapshot_path_and_no_overwrite(self):
def test_append_report_dedup_same_slot(self):
def test_atomic_write_leaves_valid_json(self):  # 쓰기 중 예외를 흉내 내도 이전 파일 유지
def test_prune_deletes_old_detail_keeps_charts(self):
    # today=2026-12-10, reports/x/2026-11-09.json 삭제, reports/x/2026-11-10.json 유지, charts/... 유지
def test_prune_downsamples_old_song_month(self):
    # songs/k/2026-10.json 의 listeners 22:00, 22:10 → 22:00만 남음, rank 레코드는 모두 유지
def test_korean_saved_as_utf8_text(self):  # 파일 바이트에 "리센느"가 UTF-8로 그대로
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_store -v`
- [ ] **Step 3: 구현** — 바꿔치기는 `os.replace`
- [ ] **Step 4: 통과 확인** — 6 tests OK
- [ ] **Step 5: Commit** — `"feat: 수집 데이터 저장과 보관 기간 정리"`

---

### Task 7: 출처 상태와 관리자 알림

**Files:** Create `collector/status.py`, `collector/alerts.py`, `tests/test_status_alerts.py`

**Interfaces:**
- Consumes: `Store.read_json/write_json`, `timeutil`
- Produces:
  - `class Status: __init__(self, store: Store, clock=now_kst)`, 파일 `status.json`, 사이트별 `{"last_success", "last_failure", "failing_since", "consecutive_failures", "blocked_until", "last_error"}`
  - `ok(self, site: str)`, `fail(self, site: str, error: str)`, `blocked(self, site: str, error: str)` — `blocked_until = now + 60분`
  - `can_request(self, site: str) -> bool` — `blocked_until`이 지났으면 True
  - `summary(self) -> dict` — `latest.json`의 `sources`용 (`ok` / `delayed`(마지막 성공이 20분 넘음) / `blocked`)
  - `alerts_needed(self) -> list[dict]` — `{"key": "source-<site>", "title": "[수집 문제] <site> 30분 이상 실패", "body": ..., "open": bool}`; 30분 이상 실패 또는 차단 중이면 open=True, 회복되면 open=False
  - `class Alerts: __init__(self, store: Store, token: str | None, repo: str | None, transport=None)` — 토큰·저장소가 있으면 깃허브 REST(`POST /repos/{repo}/issues`, 닫기는 `PATCH state=closed` + 회복 시각 댓글), 없으면 `alerts.json`에만 기록. 열린 이슈는 `alerts_state.json`에 `key → issue number`로 기억해 **같은 key로 두 번 열지 않음**.
  - `sync(self, wanted: list[dict])`; `unregistered(self, song_id: str, title: str)` — key `"unregistered-<song_id>"`, 곡마다 한 번만 열고 자동으로 닫지 않음

- [ ] **Step 1: 실패하는 테스트**

```python
def test_blocked_site_cannot_request_for_60_min(self):
def test_alert_opened_once_for_prolonged_failure(self):
    # fail 반복 31분 → sync 2번 → 가짜 transport의 이슈 생성 호출 1번
def test_alert_closed_on_recovery(self):  # ok() 후 sync → close 호출 1번
def test_no_token_writes_alerts_json(self):
def test_unregistered_alert_once_per_song(self):
def test_summary_delayed_after_20_min(self):
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_status_alerts -v`
- [ ] **Step 3: 구현** — 깃허브 API 헤더: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`
- [ ] **Step 4: 통과 확인** — 6 tests OK
- [ ] **Step 5: Commit** — `"feat: 출처 상태 기록과 깃허브 이슈 알림"`

---

### Task 8: 곡별 리포트 조회 대상 고르기

**Files:** Create `collector/select.py`, `tests/test_select.py`

**Interfaces:**
- Consumes: `songs.match_entry`, `ChartSnapshot`
- Produces:
  - `select_report_targets(songs: list[Song], snaps: dict[str, ChartSnapshot | None], cap: int = 10) -> list[dict]` — `snaps` 키는 `melon_top100`, `melon_realtime`, `melon_hot100_d100`. 반환 `[{"song_id": str, "key": str | None, "reason": "rescene" | "top3" | "both"}]`
  - 규칙:
    1. 리센느 후보 = 세 차트 중 하나라도 들어 있는 리센느 곡. 리포트 조회 번호는 **차트에 실제로 나온 멜론 번호**(YoYo처럼 둘이면 둘 다 나온 경우 순위 높은 쪽 하나).
    2. 정렬: 발매일 최신 순 → 세 차트 중 최고 순위 순. 앞에서 `cap`개만.
    3. TOP3 = `melon_top100` 1~3위 곡(아티스트 무관). `cap`에 포함하지 않음.
    4. 같은 번호가 양쪽에 있으면 한 줄, `reason="both"`.
    5. `melon_top100`이 None이면 TOP3는 빈 목록.

- [ ] **Step 1: 실패하는 테스트**

```python
def test_rescene_in_realtime_only_is_selected(self):  # 신곡이 TOP100엔 없고 실시간에만
def test_cap_10_newest_first(self):  # 리센느 12곡 차트인 → 10곡, PULSE 곡들이 앞
def test_top3_not_counted_in_cap(self):  # 리센느 10곡 + TOP3 3곡 → 13줄
def test_rescene_in_top3_merged_as_both(self):
def test_yoyo_uses_charting_id(self):  # 37348528만 차트에 → song_id "37348528"
def test_no_top100_no_top3(self):
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_select -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 6 tests OK
- [ ] **Step 5: Commit** — `"feat: 곡별 리포트 조회 대상 선택"`

---

### Task 9: 한 구간 실행 (collect)

**Files:** Create `collector/collect.py`, `tests/test_collect.py`

**Interfaces:**
- Consumes: Task 1~8 전부
- Produces:
  - `run_slot(slot: datetime, client: Client, store: Store, status: Status, alerts: Alerts, songs: list[Song]) -> dict` — 반환 `{"done": [작업명], "skipped": [...], "failed": [...]}`
  - 순서:
    1. `due_jobs(slot)`에 `"hourly"`가 있으면: 기대 시각 `H = slot의 시 정각`. 정각 차트 6종(`melon_top100`(HTML), `melon_realtime`, `melon_hot100_d100`, `melon_hot100_graph`, `bugs_realtime`, `flo_24h`) 중 **아직 H 기록이 없는 것만** 요청. 응답 `rank_time`이 H면 저장, H보다 이전이면 "아직 갱신 전"으로 두고 다음 구간에 재시도. `slot`의 분이 15인데도 H가 아니면:
       - 이전 정각 기록과 같은 `rank_time`이고 시각이 01~07시면 `"no_update"`로 기록(`status.ok`, 알림 없음)
       - 그 외에는 `status.fail(site, "stale")`
       저장한 순위표마다 리센느 곡을 `match_entry`로 찾아 `songs/<key>` 에 `rank` 레코드, 리센느 아티스트(`artist_ids`에 `3709231` 또는 아티스트명에 `리센느`/`RESCENE`)인데 목록에 없는 곡은 `alerts.unregistered` + `latest.json`의 `unregistered`에 추가. 매칭된 벅스·플로 번호가 `songs.json`에 없으면 `data/discovered_ids.json`에 `{key: {"bugs": [...], "flo": [...]}}`로 기록(사람이 확인 후 `songs.json`에 반영).
    2. `"five"`: `five_graph_url(slot.minute)` 받아 `append_five`, 리센느 곡이면 `songs/<key>`에 `five` 레코드
    3. `"reports"`: `select_report_targets`(각 차트의 `store.latest_snapshot`)로 대상 → 대상마다 `report_url` → `append_report`; 리센느면 `listeners`·`prediction` 레코드; TOP3면 `append_top3` 행으로 모아 한 번에 저장
    4. 각 요청은 `status.can_request(site)`가 False면 건너뜀(`skipped`). `BlockedError` → `status.blocked`, `FetchError`/`ParseError` → `status.fail`, `CapReached` → `skipped`. **한 작업의 실패가 다른 작업을 멈추지 않는다.**
    5. 끝에 `latest.json` 갱신, `alerts.sync(status.alerts_needed())`, 하루 한 번(분 == 0이고 시 == 4) `store.prune(slot.date())`
- [ ] **Step 1: 실패하는 테스트** (fixtures를 돌려주는 가짜 transport와 임시 폴더로)

```python
def test_full_hour_slot_saves_all_hourly_charts(self):  # 22:00 구간 → charts/ 아래 6종 파일, latest.json 존재
def test_hourly_stale_response_retried_then_given_up(self):
    # 23:00~23:15 구간 내내 22:00 응답 → 23시 파일 없음, 23:15에 status.fail("stale")
def test_hourly_no_update_at_dawn_is_not_failure(self):
    # 03:00~03:15 내내 02:00 응답 → 실패 아님, 알림 없음
def test_hourly_skips_already_saved(self):  # 22:05 구간에서는 22시 차트 요청 안 함 (transport 호출 없음)
def test_one_source_blocked_others_continue(self):  # 벅스 403 → 멜론·플로 저장됨, status bugs blocked
def test_reports_written_for_rescene_and_top3(self):  # fixtures 순위표에 리센느 곡 1개 심어 두고 검증
def test_unregistered_rescene_song_recorded(self):  # 목록에 없는 리센느 번호가 순위표에 → latest.unregistered에 1개
def test_failed_slot_writes_no_values(self):  # 5분 그래프 ParseError → five/ 파일에 그 rank_time 없음
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_collect -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 8 tests OK, 그리고 전체 `python -m unittest discover -v` 통과
- [ ] **Step 5: Commit** — `"feat: 5분 구간 단위 수집 실행"`

---

### Task 10: 명령줄 실행 (한 구간 / 연속 루프 / 오프라인)

**Files:** Create `collector/run.py`, `tests/test_run.py`, `README.md`

**Interfaces:**
- Consumes: `collect.run_slot`, `Client`, `Store`, `Status`, `Alerts`, `load_songs`
- Produces:
  - `python -m collector.run --slot now|YYYY-MM-DDTHH:MM [--data DIR] [--offline]` — 한 구간 실행 후 결과 요약 출력
  - `python -m collector.run --loop --minutes N [--data DIR]` — 다음 5분 구간 시작 + 12초에 맞춰 `run_slot` 반복, N분 지나면 종료. 같은 `--data`에 잠금 파일(`data/.lock`, 내용은 PID와 시작 시각, 2시간 넘은 잠금은 무시)로 **두 실행이 겹치지 않게** 함.
  - `--offline`: 실제 접속 대신 `tests/fixtures`를 돌려주는 transport 사용(개발용 확인)
  - 환경변수: `COLLECTOR_DEV=1`(개발 상한 20), `GITHUB_TOKEN`, `GITHUB_REPOSITORY`(알림용)
  - `README.md`: 실행 방법, 데이터 폴더 구조, 출처 고지문(설계 9장 문구), 개발 중 접속 한도

- [ ] **Step 1: 실패하는 테스트**

```python
def test_offline_slot_creates_latest(self):  # main(["--slot", "2026-12-10T22:00", "--offline", "--data", tmp]) → latest.json
def test_lock_prevents_second_run(self):
def test_stale_lock_ignored(self):
def test_loop_sleeps_until_next_slot_plus_12s(self):  # 가짜 clock 22:03:00 → sleep(132)
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_run -v`
- [ ] **Step 3: 구현** — `argparse`, `main(argv: list[str] | None = None) -> int`
- [ ] **Step 4: 통과 확인** — 4 tests OK
- [ ] **Step 5: 오프라인 실행 확인** — Run: `python -m collector.run --slot 2026-12-10T22:00 --offline --data data-offline` / Expected: `done`에 hourly 6종·five·reports, `data-offline/latest.json` 생성. 확인 후 `data-offline/` 삭제.
- [ ] **Step 6: Commit** — `"feat: 명령줄 실행과 연속 실행 잠금"`

---

### Task 11: 추가 플랫폼 해석 (지니·바이브·벅스 일간·멜론 일간·애플)

**Files:** Create `collector/sources/genie.py`, `collector/sources/vibe.py`, `collector/sources/apple.py`; Modify `collector/sources/bugs.py`, `collector/sources/melon.py`; Test `tests/test_platforms.py`; fixtures 복사

**Interfaces:**
- Consumes: `ChartSnapshot`, `ParseError`, `timeutil`
- Produces (모두 `ChartSnapshot`을 돌려주는 순수 함수; `chart` 키는 설계 3장 "플랫폼별 리센느 순위" 표의 키):
  - `genie.REALTIME_URL`, `genie.DAILY_URL`; `genie.parse_realtime(data: dict, fetched_at: datetime) -> ChartSnapshot` — `DataSet.DATA[]`, 값은 `urllib.parse.unquote`, 순위 `RANK_NO`, 이전 순위 `PRE_RANK_NO`로 등락 계산, 기준 시각은 `PageInfo.ChartTime`(HH:MM) + `fetched_at` 날짜(시가 더 크면 전날). 200줄.
  - `genie.parse_daily_page(data: dict) -> list[ChartEntry]`, `genie.merge_daily(pages: list[list[ChartEntry]], day: date) -> ChartSnapshot` — 4쪽 합쳐 100줄, 아니면 `ParseError`. 쪽 번호 파라미터 이름은 Task 15 실측에서 확인(참고 소스 기준 우선 시도).
  - `vibe.URL`; `vibe.parse_today(data: dict) -> ChartSnapshot` (`vibe_today`) — `response.result.chart.items.tracks[]`, 기준 시각 `chart.date`(밀리초) → KST, 순위 `rank.currentRank`, 등락 `rank.rankVariation`, `rank.isNew`
  - `bugs.DAILY_URL = "https://m.bugs.co.kr/api/getChartTrack"`, `bugs.DAILY_FORM = {"period_tp": "day", "svc_type": "20152", "size": "100"}`; `bugs.parse_daily(data: dict) -> ChartSnapshot` (`bugs_daily`) — `list[]`, 순위 `list_attr.rank`, 이전 `rank_last`, 기준일 `info.end_dt`(밀리초)
  - `melon.DAILY_URL = "https://m2.melon.com/m5/chart/top/daily/songChartList.json?cpId=IS40&cpKey=17LNM9&appVer=6.22.1"`; `melon_daily`는 `parse_song_list(data, "melon_daily", "CHARTLIST")` 재사용. 기준일은 `RANKDAY`(시각 없으면 00:00)
  - `apple.URL = "https://rss.marketingtools.apple.com/api/v2/kr/music/most-played/100/songs.json"`; `apple.parse_rss(data: dict) -> ChartSnapshot` (`apple_kr`) — `feed.results[]` 순서가 순위, `song_id = id`, 제목 `name`, 아티스트 `artistName`, 기준 시각 `feed.updated`(RFC 1123, UTC → KST). 등락 정보는 없음(None).

- [ ] **Step 1: fixtures 복사** — 임시 폴더의 `genie_rt.json`, `genie_day.json`, `vibe.json`, `bugs_day.json`, `melon_day.json`, `apple.json`을 `tests/fixtures/`에 `genie_realtime.json`, `genie_daily_p1.json`, `vibe_today.json`, `bugs_daily.json`, `melon_daily.json`, `apple_kr.json`으로 복사
- [ ] **Step 2: 실패하는 테스트**

```python
def test_genie_realtime_200(self):  # len 200, rank_time "2026-12-10T22:00+09:00", 1위 제목 unquote 됨
def test_genie_daily_page_25(self):  # parse_daily_page → 25줄
def test_genie_merge_daily_needs_100(self):  # 2쪽만 → ParseError
def test_vibe_today_100(self):
def test_bugs_daily_100(self):
def test_melon_daily_parse(self):  # CHARTLIST 100, chart == "melon_daily"
def test_apple_kr_100_and_kst_time(self):  # updated "Thu, 10 Dec 2026 13:35:41 +0000" → rank_time "2026-12-10T22:35+09:00"
```

- [ ] **Step 3: 실패 확인** — `python -m unittest tests.test_platforms -v`
- [ ] **Step 4: 구현**
- [ ] **Step 5: 통과 확인** — 7 tests OK
- [ ] **Step 6: Commit** — `"feat: 지니·바이브·벅스 일간·멜론 일간·애플 해석"` (MIT 고지문에 gold24park 저장소 3개 추가)

---

### Task 12: 스포티파이 연결

**Files:** Create `collector/sources/spotify.py`, `collector/spotify_auth.py`, `tests/test_spotify.py`, `tests/fixtures/spotify_kr_daily_sample.json`

**Interfaces:**
- Consumes: `Client`, `ChartSnapshot`
- Produces:
  - `spotify.TOKEN_URL = "https://accounts.spotify.com/api/token"`, `spotify.CHART_URL = "https://charts-spotify-com-service.spotify.com/auth/v0/charts/regional-kr-daily/latest"`
  - `spotify.access_token(client: Client, client_id: str, client_secret: str, refresh_token: str) -> str` — `grant_type=refresh_token` POST, Basic 인증. 401/400이면 `class AuthError(Exception)`.
  - `spotify.parse_chart(data: dict) -> ChartSnapshot` (`spotify_kr_daily`) — 응답 형식이 미확인이므로 해석은 **한 함수 안에 격리**하고, 필드 이름은 Task 15에서 실제 응답으로 확정한다. 임시 기준(참고 소스 관례): `entries[].chartEntryData.currentRank`, `previousRank`, `entries[].trackMetadata.trackName`, `trackUri`, `artists[].name`, 기준일 `displayChart.date`.
  - `python -m collector.spotify_auth` — 사용자가 한 번 실행: 환경변수 `SPOTIFY_CLIENT_ID`/`SPOTIFY_CLIENT_SECRET`로 로그인 주소를 출력하고, `http://127.0.0.1:5001/callback`으로 돌아온 코드를 받아 refresh token을 **화면에만** 출력(파일 저장 안 함). 사용자가 그 값을 깃허브 비밀 설정 `SPOTIFY_REFRESH_TOKEN`에 넣는다.
  - 수집기는 세 환경변수가 하나라도 없으면 스포티파이를 `skipped`로 두고 오류로 보지 않는다. `AuthError`면 알림 key `"spotify-auth"`로 "스포티파이 다시 로그인 필요" 이슈를 연다.

- [ ] **Step 1: 실패하는 테스트** (가짜 transport)

```python
def test_access_token_uses_refresh_grant(self):  # 보낸 form에 grant_type=refresh_token, Authorization: Basic ...
def test_access_token_401_raises_auth_error(self):
def test_parse_sample_chart(self):  # 손으로 만든 sample fixture(3곡) → 3줄, rank 1..3
def test_secrets_never_logged(self):  # access_token 실패 메시지에 refresh_token 문자열이 없음
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_spotify -v`
- [ ] **Step 3: 구현** — 콜백 서버는 `http.server` 표준 라이브러리
- [ ] **Step 4: 통과 확인** — 4 tests OK
- [ ] **Step 5: Commit** — `"feat: 스포티파이 공식 차트 연결 (응답 형식은 실측 전 임시)"`

---

### Task 13: 플랫폼별 순위 수집과 latest.platforms

**Files:** Modify `collector/timeutil.py`, `collector/collect.py`, `collector/store.py`; Test `tests/test_collect_platforms.py`

**Interfaces:**
- Consumes: Task 11, 12의 해석 함수, `match_entry`
- Produces:
  - `due_jobs`에 `"daily_check"` 추가: 분이 10인 구간(매시 :10)에만. 테스트 `test_due_jobs_at_10_has_daily_check`.
  - 정각 작업(`"hourly"`)에 `genie_realtime` 추가 (Task 9의 기대 시각 검증 규칙 그대로).
  - `"daily_check"`: `melon_daily`, `genie_daily`(1쪽 먼저 받아 기준일이 저장된 최신과 같으면 나머지 쪽 생략), `vibe_today`, `bugs_daily`, `apple_kr`, `spotify_kr_daily`를 받아 **기준일(또는 기준 시각)이 저장된 최신과 다를 때만** `save_snapshot`. 일간 차트 파일 경로는 `charts/<chart>/<YYYY-MM-DD>/daily.json`. `Store`에 `has_daily(chart, day) -> bool`, `save_daily(snap) -> bool` 추가.
  - `latest.json`의 `platforms`: 리센느 곡마다 차트 키별 최신 순위. 차트에 없으면 그 키는 `null`. 매칭은 `match_entry`(번호 → 리센느 아티스트 + 제목). 유튜브는 Task 14 파일에서 읽어 `period` 포함.
- [ ] **Step 1: 실패하는 테스트**

```python
def test_daily_saved_only_when_new_date(self):  # 같은 응답 두 번 → 파일 1개, 두 번째는 skipped
def test_genie_daily_stops_after_page1_if_same_day(self):  # transport 호출 1번
def test_platforms_in_latest(self):  # fixtures에 리센느 곡을 심어 latest.platforms[key]["genie_realtime"]["rank"] 확인
def test_spotify_missing_secrets_is_skipped_not_failed(self):
def test_due_jobs_at_10_has_daily_check(self):
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_collect_platforms -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 5 tests OK, 전체 `python -m unittest discover -v` 통과
- [ ] **Step 5: Commit** — `"feat: 플랫폼별 리센느 순위 수집"`

---

### Task 14: 유튜브 주간 순위 직접 입력

**Files:** Create `collector/manual.py`, `.github/workflows/youtube-input.yml`, `tests/test_manual.py`

**Interfaces:**
- Consumes: `load_songs`, `Store`
- Produces:
  - `python -m collector.manual youtube --start YYYY-MM-DD --end YYYY-MM-DD --ranks "With=7, LOVE ATTACK=11" [--data DIR]`
  - `parse_ranks(text: str, songs: list[Song]) -> dict[str, int]` — `곡=순위`를 쉼표로 구분. 곡 이름은 `normalize_title`로 비교해 곡 key로 바꿈. 없는 곡, 1~100 밖 순위, 같은 곡 두 번이면 `ValueError`(어떤 항목이 틀렸는지 메시지에 포함).
  - 저장: `manual/youtube_kr_weekly/<end>.json` = `{"period": "YYYY-MM-DD~YYYY-MM-DD", "entered_at": "...", "ranks": {key: rank}}`. 시작일이 금요일, 종료일이 목요일, 기간 7일이 아니면 `ValueError`.
  - `youtube-input.yml`: `workflow_dispatch` 입력값 `start`, `end`, `ranks`(설명에 예시 `With=7, LOVE ATTACK=11`) → `data` 브랜치 체크아웃 → `python -m collector.manual youtube ...` → 커밋·푸시. `concurrency` 그룹 `collect`.
- [ ] **Step 1: 실패하는 테스트**

```python
def test_parse_ranks_ok(self):  # "With=7, LOVE ATTACK=11" → {"with": 7, "love-attack": 11}
def test_unknown_song_error_names_it(self):  # "Withh=7" → ValueError 메시지에 "Withh"
def test_rank_out_of_range(self):  # "With=0"
def test_period_must_be_fri_to_thu(self):  # 2026-11-27(금)~2026-12-03(목) OK, 2026-11-28~ → ValueError
def test_saved_file_and_latest_period(self):
```

- [ ] **Step 2: 실패 확인** — `python -m unittest tests.test_manual -v`
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 5 tests OK
- [ ] **Step 5: Commit** — `"feat: 유튜브 주간 순위 직접 입력"`

---

### Task 15: 실측 점검 (이 컴퓨터, 개발 한도 안에서)

실제 음원사이트 접속은 이 Task에서만 한다(Task 4의 예측 응답 1회 제외). 반드시 `COLLECTOR_DEV=1`(사이트별 1시간 20회).

**Files:** Modify `collector/songs.json`(필요 시), `docs/specs/2026-12-10-chart-collector-design.md`(조사 결과 반영), 새 fixtures

- [ ] **Step 1: 정각 구간 1회 실측** — 정각~:10 사이에 `COLLECTOR_DEV=1 python -m collector.run --slot now --data data-live`. Expected: hourly 6종 중 갱신된 것 저장, five 1개, reports 저장, `status.json` 오류 없음. 요청 횟수를 `data-live` 상태 파일로 확인(멜론 20 이하).
- [ ] **Step 2: 30~50분 구간 1회 실측** — 예측 레코드가 `songs/` 또는 `top3/`에 생기는지 확인.
- [ ] **Step 3: 정각 갱신 시점 확인** — 다음 정각에 :00, :05, :10 구간을 각각 1회 실행하고 각 차트가 몇 분에 새 시각으로 바뀌는지 기록. :15까지 안 바뀌는 차트가 있으면 Task 2의 `"hourly"` 창(:00~:15)을 늘리고 테스트 수정.
- [ ] **Step 4: Heart Drop 등 같은 곡 다른 번호 확인** — 멜론 공식 연결 도구(Claude의 Melon 커넥터 `get_artist_contents` / 앨범 상세)로 lip bomb·Re:Scene 등 앨범 수록곡 번호를 확인해 `songs.json`의 `melon_ids`에 추가(멜론 사이트 직접 접속 아님).
- [ ] **Step 5: 미확정 2종류 조사 (시간 제한 30분, 접속은 한도 안에서)**
  - 실시간 그래프: `melon_hourgraph.json`의 `ENTGRAPHDATA`가 차트봇의 "실시간 그래프"와 같은 의미인지 판단. 맞으면 이미 `HourGraph.ent_ranks`로 저장 중이므로 설계 문서에 "출처 확인"으로 적기.
  - 멜론 5분 차트(HOT100 아닌 것): `bunniesnu/melon-api` 등 깃허브 소스에서 다른 5분 주소를 찾아보고, 있으면 1회 받아 fixture로 저장. 찾지 못하면 설계 문서에 "이번 단계 제외"로 적기. **새 수집 기능은 이 Task에서 만들지 않는다**(찾으면 사용자에게 보고 후 별도 Task).
- [ ] **Step 6: 추가 플랫폼 실측** — `:10` 구간 1회 실행으로 일간 차트 6종 저장 확인. 지니 일간 2~4쪽 파라미터 이름 확정(필요하면 Task 11 수정). 스포티파이는 사용자가 개발자 앱을 만들고 `python -m collector.spotify_auth`로 한 번 로그인한 경우에만: 실제 응답을 `tests/fixtures/spotify_kr_daily.json`으로 저장하고 `spotify.parse_chart` 필드 이름을 확정(테스트도 실제 fixture로 교체). 개발자 앱 토큰으로 차트가 거부되면 사용자에게 보고하고 멈춘다.
- [ ] **Step 7: `data-live/discovered_ids.json`의 벅스·플로·지니·바이브·애플·스포티파이 번호를 `songs.json`에 반영**, 실측 폴더 `data-live/` 삭제
- [ ] **Step 8: Commit** — `"chore: 실측 점검 결과 반영"`

---

### Task 16: 깃허브 자동 실행 파일 (작성만, 업로드는 사용자와 함께)

**Files:** Create `.github/workflows/collect.yml`, `.github/workflows/squash-data.yml`; Modify `README.md`

**Interfaces:**
- Consumes: `python -m collector.run --loop`
- Produces:
  - `collect.yml`:
    - 트리거: `workflow_dispatch`, `schedule: cron "7 */3 * * *"`(끊겼을 때 다시 살리는 용도)
    - `concurrency: {group: collect, cancel-in-progress: false}` (겹침 방지)
    - 권한: `contents: write`, `issues: write`, `actions: write`
    - 단계: 코드 체크아웃 → `data` 브랜치를 `data/`에 체크아웃(없으면 고아 브랜치 생성) → Python 3.10 → `python -m collector.run --loop --minutes 330` 실행 중 **각 구간 끝마다** `data/`를 `data` 브랜치에 커밋·푸시(메시지 `data: <slot> [skip ci]`) → 종료 직전 `gh workflow run collect.yml`로 다음 실행 호출
    - 구간마다 커밋하기 위해 `run.py`에 `--after-slot "<명령>"` 옵션을 추가한다(구간 처리 후 셸 명령 실행). 이 옵션의 테스트를 `tests/test_run.py`에 추가: `test_after_slot_command_runs_each_slot`.
  - `squash-data.yml`: 매주 일요일 04:30 KST(`cron "30 19 * * 6"`)에 `data` 브랜치를 현재 파일 그대로 새 커밋 하나로 바꿔 강제 푸시(기록 용량 관리). `concurrency` 그룹은 `collect`와 같게 해서 수집과 겹치지 않게.
  - 사이트가 읽을 데이터 주소: `https://raw.githubusercontent.com/<계정>/<저장소>/data/latest.json` — README에 "사이트 설정값 한 곳에서만 정한다"고 적기
  - `collect.yml`은 깃허브 비밀 설정 `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REFRESH_TOKEN`을 환경변수로 넘긴다(없으면 스포티파이만 건너뜀).
  - README에 업로드 절차: 공개 저장소 만들기 → 코드 푸시 → Actions·Pages 켜기 → 스포티파이 비밀 설정 3개 입력 → `collect.yml` 한 번 수동 실행 → 첫 실행에서 각 사이트 접속 성공 여부 확인. 유튜브 주간 입력 방법(Actions 탭 → "youtube-input" → 입력 양식)도 적는다.

- [ ] **Step 1: `--after-slot` 실패 테스트 작성·확인** — `python -m unittest tests.test_run -v`
- [ ] **Step 2: `run.py`에 `--after-slot` 구현, 통과 확인**
- [ ] **Step 3: 두 워크플로 파일 작성** — 문법 확인: `python -c "import json,sys"`로는 YAML을 못 읽으므로, 들여쓰기·키 이름을 README의 예시와 대조하는 체크리스트로 자체 점검(외부 패키지 설치 금지)
- [ ] **Step 4: 전체 테스트** — `python -m unittest discover -v` / Expected: 전부 OK
- [ ] **Step 5: Commit** — `"feat: 깃허브 자동 실행 파일 (업로드 전)"`

깃허브에 올리고 켜는 일은 이 계획 밖이다. 사용자의 깃허브 계정이 필요하므로 완성 후 사용자와 함께 진행한다.
