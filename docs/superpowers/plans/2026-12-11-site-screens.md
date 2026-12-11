# 사이트 화면 (2단계 계획 2) 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 리센느 차트 공개 사이트의 다섯 메뉴 화면을 만들고, 화면이 읽기 쉬운 "지금" 파일(`live/`)을 수집기가 구간마다 만들게 한다.

**Architecture:** 수집기는 구간마다 저장을 마친 뒤 탭별 "지금" 파일 `live/top100.json`, `live/predict.json`, `live/users.json`과 작은 확인용 파일 `live/version.json`을 `data` 브랜치에 함께 쓴다. 사이트는 빌드 도구 없는 정적 사이트(HTML/CSS/ES 모듈)다. 데이터 주소 설정값 하나(`DATA_BASE`)로 읽는 곳을 정한다. 로컬 개발에서는 같은 출처의 `/data/`, pages.dev에서는 깃허브 raw의 `data` 브랜치를 읽는다. R2로 바꾸는 일은 다음 계획에서 이 값 하나만 바꾼다. 화면은 5초마다 `live/version.json`만 확인하고, 바뀐 파일만 다시 받는다.

**Tech Stack:** Python 3.10 표준 라이브러리 + unittest (수집기). 바닐라 JS ES 모듈 + CSS 변수 (사이트). Node 내장 테스트 러너 `node --test` (사이트의 순수 함수). uPlot 1.6.x (MIT, 파일로 포함). SUIT Variable 폰트 (OFL, 파일로 포함).

**Spec:** `docs/specs/2026-12-11-site-design.md` (3장 화면, 5.2 사이트가 읽는 파일, 6장 실패 표시, 7장 디자인 재료). 수집 규칙은 `docs/specs/2026-12-10-chart-collector-design.md`.

## Global Constraints

- 모든 하위 작업자 지시, 보고, 진행 기록, 커밋 메시지 본문, 코드 주석, 화면 문구는 한국어로 쓴다.
- 수집기는 표준 라이브러리만 쓴다. 테스트 명령은 `python -m unittest discover -s tests -v`이며 전체가 통과해야 한다(현재 272개).
- 사이트 순수 함수 테스트 명령은 `node --test site/tests/`다. npm 패키지는 설치하지 않는다(`package.json`에 의존성 없음).
- **이번 계획의 수집기 변경은 음원사이트 요청을 하나도 늘리지 않는다.** `live/` 파일은 이미 저장된 파일만 읽어서 만든다.
- 값이 없으면 빈칸(또는 "-")으로 둔다. 0이나 다른 시각의 값으로 채우지 않는다(설계 6장).
- 폰트는 OFL만 쓴다. 본문 기본은 SUIT이고, `site/css/tokens.css`의 `--font-body` 한 곳에서 바꾼다.
- 증가와 순위 상승은 빨강, 감소와 순위 하락은 파랑이다(차트봇 관례, 설계 3.6·7장).
- 숫자는 `font-variant-numeric: tabular-nums`로 쓰고 천 단위 쉼표를 넣는다.
- 시각은 모두 한국 시각(KST, `Asia/Seoul`)으로 보여 준다. 방문자 기기의 시간대를 쓰지 않는다.
- 앨범 그림은 멜론 이미지 주소를 그대로 `<img referrerpolicy="no-referrer" loading="lazy">`로 연결한다. 우리 저장소에 복사하지 않는다.
- 비밀값(스포티파이, Cloudflare 키, 토큰)을 사이트 코드나 파일에 넣지 않는다. 이번 계획에는 비밀값이 필요한 일이 없다.
- 라이선스가 없는 저장소(kchartbot/kchart, melon-chart-observatory 등)의 코드를 복사하지 않는다. 참고 사이트(Shakuro, hadesinfo)의 로고, 그림, 배치를 베끼지 않는다.
- 루트의 참고 그림(`/*.png`)과 폰트 미리보기 HTML(`/font-*.html`)은 사이트 폴더에 넣지 않는다.
- 커밋 작성자는 `rescene-chart <rescene-chart@localhost>`다(저장소 설정 그대로). 사용자 승인 없이 push하지 않는다.
- 화면은 리센느 곡 줄을 모든 표에서 강조색(`--accent`)으로 표시한다.

## 이번 계획에서 하지 않는 것 (판단 기록)

- R2 업로드, 도메인, Cloudflare 캐시, 사용량 70%/90% 장치: 다음 계획(전달)에서 한다. `live/version.json`의 `poll_ms`가 그때 쓰일 자리다.
- 상세차트의 "일일 스트리밍 증가량"(추천 3)과 "좋아요 수"(추천 6): 설계 4.4의 출처 조사가 끝나지 않았다. 카드 자리를 만들지 않는다.
- 관리자 페이지(5A)와 "관리자 수정" 표시: 관리자 계획에서 한다.
- 메인 탭 내용: 빈 화면과 "준비 중" 문구만 둔다(설계 3.2).
- 실제 pages.dev 배포: 사용자의 Cloudflare 가입이 필요하다. 이번에는 배포 설정 파일과 안내만 만든다.

## Review Focus

1. **수집 첫 시간대·빈 기록:** `predict/`, `users/`, `five_top/` 파일이 아직 없거나 일부 시간이 빠진 상태. `live/` 생성은 실패하지 않고 해당 칸을 `null`로 둔다. 화면은 빈칸과 "기록 없음"을 보여 준다. (Task 2, 3, 6, 8 테스트)
2. **정각~:29 구간:** 이번 시간 예측 파일이 아직 없다. 멜론 차트의 "지금 듣는 사람 수"는 직전 시간 :50 값을 쓰고 그 기준 시각을 적는다. 예측순위 탭은 빈칸이고 "30분에 첫 예측" 안내를 띄운다. (Task 2 테스트)
3. **예측 배치가 덜 끝났거나 축소 모드:** `complete: false`이면 받지 못한 곡은 "받는 중", `mode: "reduced"`이면 31위 아래는 빈칸이고 축소 안내를 띄운다(설계 4.1, 6장). (Task 2, 7 테스트)
4. **날짜 경계:** 0시 직후의 "어제 같은 시각 ~ 지금" 25시간, 23시 50분 예측과 다음 날 0시 실제 순위의 적중 비교, 월이 바뀔 때의 `predict_hits/YYYY-MM.json`. (Task 2, 3 테스트)
5. **곡 정보가 없는 줄:** 앨범 그림 주소가 없는 옛 TOP100 파일(이번 계획 이전 기록), 실시간 순위표에 없는 곡. 그림 자리는 빈 회색 칸, 이름은 "-"로 둔다. (Task 1, 3, 6 테스트)

---

## 파일 구조

수집기 (Python)
- Modify `collector/sources/melon.py` — TOP100 HTML 줄의 앨범 그림 주소를 `album_img`로 저장.
- Modify `collector/status.py` — 정각에 한 번 받는 출처의 지연 판정 기준을 80분으로.
- Create `collector/live.py` — `live/` 파일 만들기와 예측 적중 기록. 이미 저장된 파일만 읽는다.
- Modify `collector/collect.py` — `run_slot`이 `latest.json` 뒤에 `write_live`를 부른다.
- Modify `README.md` — `live/`, `predict_hits/` 줄 추가, 사이트 개발 방법.
- Create `tests/test_live.py`.

사이트 (`site/`, Cloudflare Pages의 배포 폴더)
- `site/index.html` — 공통 틀 하나. 탭은 해시 주소(`#/`, `#/rescene`, `#/melon`, `#/predict`, `#/users`).
- `site/css/tokens.css` (색·폰트·간격 변수, 라이트/다크), `site/css/app.css` (틀과 공통 부품), `site/css/tabs.css` (탭별).
- `site/js/config.js` — `DATA_BASE`, 기본 확인 간격.
- `site/js/lib/` — DOM을 쓰지 않는 순수 함수(테스트 대상): `format.js`, `status.js`, `poll.js`, `songstats.js`, `users.js`.
- `site/js/app.js` (틀, 시계, 테마, 주소 전환), `site/js/data.js` (받기·ETag·확인 주기), `site/js/ui.js` (표 그리기, 반짝임, 그래프 공용 함수).
- `site/js/tabs/` — `main.js`, `rescene.js`, `melon.js`, `predict.js`, `users.js`. 각 파일은 `mount(el, store)`와 `update(store)`를 낸다.
- `site/vendor/uplot/` (`uPlot.iife.min.js`, `uPlot.min.css`, `LICENSE`), `site/fonts/` (`SUIT-Variable.woff2`, `OFL.txt`).
- `site/package.json` (`{"type":"module","private":true,"scripts":{"test":"node --test tests/"}}`), `site/tests/*.test.js`.
- `site/_headers` — Cloudflare Pages 캐시 설정.
- `tools/dev_site.py` — 로컬 개발 서버(사이트 + `/data/`).

---

### Task 1: TOP100 앨범 그림 주소와 정각 출처 지연 기준

**Files:**
- Modify: `collector/sources/melon.py:93-131` (`parse_top100_html`)
- Modify: `collector/status.py:10-14, 77-92`
- Test: `tests/test_melon.py`, `tests/test_status_alerts.py`

**Interfaces:**
- Produces: `parse_top100_html(...)["entries"][i]["album_img"]: str | None`. 값은 줄 안 첫 `<img ... src="https://cdnimg.melon.co.kr/...">`의 주소 그대로다. 없으면 `None`이고 ParseError를 내지 않는다.
- Produces: `status.HOURLY_KEYS`, `status.HOURLY_DELAYED_AFTER_MINUTES = 80`.

- [ ] **Step 1: 실패하는 테스트 쓰기** (`tests/test_melon.py`)

```python
def test_top100_album_img(self):
    snap = melon.parse_top100_html(read_fixture("melon_top100.html"))
    first = snap["entries"][0]
    self.assertEqual(first["album_img"],
        "https://cdnimg.melon.co.kr/cm2/album/images/137/44/621/13744621_20260617115134_500.jpg/melon/resize/120/quality/80/optimize")
    self.assertTrue(all(e["album_img"].startswith("https://cdnimg.melon.co.kr/") for e in snap["entries"]))

def test_top100_album_img_missing_is_none(self):
    html = read_fixture("melon_top100.html")
    html = re.sub(r'<img onerror="WEBPOCIMG[^>]*>', "", html, count=1)
    self.assertIsNone(melon.parse_top100_html(html)["entries"][0]["album_img"])
```

(`read_fixture`와 import는 파일에 이미 있는 방식을 따른다.)

- [ ] **Step 2: 실패하는 테스트 쓰기** (`tests/test_status_alerts.py`)

정각 출처(`melon_realtime`)가 마지막 성공 후 35분이면 `"ok"`, 81분이면 `"delayed"`. 5분 출처(`melon`)가 21분이면 `"delayed"`(기존 기준 유지). 테스트 이름: `test_summary_hourly_keys_use_80_minutes`.

- [ ] **Step 3: 테스트가 실패하는지 확인**

Run: `python -m unittest tests.test_melon tests.test_status_alerts -v`
Expected: 새 테스트 3개 FAIL (`KeyError: 'album_img'`, `'delayed' != 'ok'`)

- [ ] **Step 4: 구현**

- `parse_top100_html`: 줄 본문에서 `re.search(r'<img [^>]*src="(https://cdnimg\.melon\.co\.kr/[^"]+)"', body)`로 찾아 `album_img`에 넣는다.
- `status.py`: `HOURLY_KEYS = frozenset({"melon_top100", "melon_realtime", "melon_hot100_d100", "melon_hot100_graph", "melon_chart_graph", "genie_realtime", "bugs_realtime", "flo_24h"})`, `HOURLY_DELAYED_AFTER_MINUTES = 80`. `summary()`의 기준 선택을 일간 → 정각 → 기본(20분) 순서로 한다. `alerts_needed()`는 바꾸지 않는다.

- [ ] **Step 5: 전체 테스트 통과 확인**

Run: `python -m unittest discover -s tests -v`
Expected: 전체 OK (275개 안팎)

- [ ] **Step 6: 커밋**

```bash
git add collector/sources/melon.py collector/status.py tests/test_melon.py tests/test_status_alerts.py
git commit -m "feat: TOP100 앨범 그림 주소 저장, 정각 출처 지연 기준 80분"
```

---

### Task 2: `live/top100.json`, `live/predict.json`, 예측 적중 기록

**Files:**
- Create: `collector/live.py`
- Test: `tests/test_live.py`

**Interfaces:**
- Consumes: `Store.read_json(rel, default)`, `Store.write_json(rel, obj)`, `Store.latest_snapshot(chart)`, `collector.timeutil.fmt`, `collector.songs.match_entry`. 저장된 파일 모양: `charts/melon_top100/D/HH.json` (`entries[].album_img`는 Task 1부터), `predict/D/HH-MM.json` (`slot, mode, complete, requested, targets, failed, top100_time, rows[{rank, song_id, listeners, prediction, recent_time}]`), `five_top/D/HH.json` (`five_time, slot, songs[{rank, song_id, score, points}]`), `five/D.json` (HOT100 5분 그래프 목록, 마지막이 최신).
- Produces (Task 3과 사이트가 쓴다):
  - `build_top100(slot, store, songs) -> dict | None` (TOP100 순위표가 하나도 없으면 None)
  - `build_predict(slot, store, songs) -> dict | None`
  - `record_hits(slot, store) -> None`
  - `listeners_doc(slot, store) -> dict | None` (Step 3 규칙으로 고른 예측 파일)

`live/top100.json` 모양:

```json
{"updated_at": "2026-12-11T20:35+09:00",
 "rank_time": "2026-12-11T20:00+09:00",
 "listeners_time": "2026-12-11T20:30+09:00",
 "entries": [{"rank": 1, "song_id": "602290711", "title": "…", "artist": "…",
              "rank_change": 0, "is_new": false, "album_img": "https://…" ,
              "listeners": 3905, "rescene_key": null}],
 "five": {"five_time": "21", "slot": "2026-12-11T20:35+09:00",
          "songs": [{"rank": 1, "song_id": "…", "title": "…", "artist": "…", "score": 3.63, "points": [3.95]}]},
 "hot100_five": {"rank_time": "…", "songs": [{"rank": 1, "song_id": "…", "title": "…", "artist": "…", "score": 5.39, "points": [5.68]}]}}
```

`live/predict.json` 모양:

```json
{"updated_at": "2026-12-11T20:45+09:00",
 "target_time": "2026-12-11T21:00+09:00",
 "top100_time": "2026-12-11T20:00+09:00",
 "slots": {"30": {"time": "2026-12-11T20:30+09:00", "mode": "full", "complete": true,
                  "requested": 100, "targets": 100, "failed": 0},
           "40": null, "50": null},
 "rows": [{"rank": 1, "song_id": "…", "title": "…", "artist": "…", "album_img": "…",
           "rescene_key": null, "p30": 1, "p40": null, "p50": null}],
 "hits": {"last": {"hour": "2026-12-11T20:00+09:00", "total": 97, "exact": 60, "within1": 88,
                   "rows": [{"song_id": "…", "title": "…", "predicted": 3, "actual": 4}]},
          "h24": {"hours": 1, "total": 97, "exact": 60, "within1": 88},
          "d7": {"hours": 1, "total": 97, "exact": 60, "within1": 88}}}
```

`predict_hits/YYYY-MM.json` (월별 목록, 한 시간에 한 줄):

```json
[{"hour": "2026-12-11T20:00+09:00", "total": 97, "exact": 60, "within1": 88,
  "rows": [{"song_id": "…", "predicted": 3, "actual": 4}]}]
```

- [ ] **Step 1: 실패하는 테스트 쓰기** (`tests/test_live.py`, 임시 폴더 `Store`에 파일을 직접 써서 준비)

```python
def test_top100_joins_listeners_and_rescene(self):
    # 20시 TOP100 (2곡, 1곡은 songs.json의 리센느 곡 번호) + predict/…/20-30.json
    doc = live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS)
    self.assertEqual(doc["rank_time"], "2026-12-11T20:00+09:00")
    self.assertEqual(doc["listeners_time"], "2026-12-11T20:30+09:00")
    self.assertEqual(doc["entries"][0]["listeners"], 3905)
    self.assertEqual(doc["entries"][1]["rescene_key"], "meme")

def test_listeners_before_30_use_previous_hour_50(self):
    # 20:05, 20시 예측 파일 없음, 19-50 있음
    doc = live.build_top100(kst(2026, 12, 11, 20, 5), self.store, SONGS)
    self.assertEqual(doc["listeners_time"], "2026-12-11T19:50+09:00")

def test_listeners_missing_song_is_none(self):
    # 예측 파일 rows에 없는 곡 -> listeners None, 0 아님
    ...
    self.assertIsNone(doc["entries"][1]["listeners"])

def test_old_snapshot_without_album_img(self):
    # entries에 album_img 키가 없는 TOP100 -> album_img None
    ...

def test_top100_none_when_no_snapshot(self):
    self.assertIsNone(live.build_top100(kst(2026, 12, 11, 20, 35), self.store, SONGS))

def test_predict_before_30_has_empty_slots(self):
    doc = live.build_predict(kst(2026, 12, 11, 20, 10), self.store, SONGS)
    self.assertEqual(doc["target_time"], "2026-12-11T21:00+09:00")
    self.assertEqual(doc["slots"], {"30": None, "40": None, "50": None})
    self.assertTrue(all(r["p30"] is None for r in doc["rows"]))

def test_predict_merges_30_40(self):
    # 20-30 (곡 A 예측 2), 20-40 (곡 A 예측 1, complete False, 곡 B 없음)
    doc = live.build_predict(kst(2026, 12, 11, 20, 45), self.store, SONGS)
    a = doc["rows"][0]
    self.assertEqual((a["p30"], a["p40"], a["p50"]), (2, 1, None))
    self.assertFalse(doc["slots"]["40"]["complete"])
    self.assertIsNone(doc["rows"][1]["p40"])

def test_record_hits_counts_exact_within1_and_dropped(self):
    # 19-50 예측: A=1, B=3, C=50, D=None ; 20시 실제: A=1, B=4, C 없음(차트 밖)
    live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
    rec = self.store.read_json("predict_hits/2026-12.json", [])
    self.assertEqual(rec[0]["hour"], "2026-12-11T20:00+09:00")
    self.assertEqual((rec[0]["total"], rec[0]["exact"], rec[0]["within1"]), (3, 1, 2))
    self.assertIn({"song_id": "C", "predicted": 50, "actual": None}, rec[0]["rows"])

def test_record_hits_once_per_hour(self):
    live.record_hits(kst(2026, 12, 11, 20, 5), self.store)
    live.record_hits(kst(2026, 12, 11, 20, 10), self.store)
    self.assertEqual(len(self.store.read_json("predict_hits/2026-12.json", [])), 1)

def test_record_hits_midnight_uses_previous_day_2350(self):
    # predict/2026-12-31/23-50.json + charts/melon_top100/2027-01-01/00.json
    live.record_hits(kst(2027, 1, 1, 0, 5), self.store)
    self.assertEqual(len(self.store.read_json("predict_hits/2027-01.json", [])), 1)

def test_record_hits_skips_without_files(self):
    live.record_hits(kst(2026, 12, 11, 20, 5), self.store)  # 아무 파일 없음
    self.assertEqual(self.store.read_json("predict_hits/2026-12.json", None), None)

def test_predict_hits_summary_24h_7d(self):
    # predict_hits 두 달(11월 말·12월)에 걸친 기록 -> h24는 최근 24시간, d7은 최근 168시간 합
    ...
```

- [ ] **Step 2: 테스트 실패 확인**

Run: `python -m unittest tests.test_live -v`
Expected: FAIL (`ModuleNotFoundError: collector.live`)

- [ ] **Step 3: `collector/live.py` 구현**

규칙 (테스트가 정하지 않는 부분):
- 기준 TOP100: `store.latest_snapshot("melon_top100")`. 곡 정보(제목, 가수, 그림)는 모두 이 순위표에서 가져온다.
- `listeners_doc(slot, store)`: `slot` 시각의 시간 H에서 `predict/D/H-50`, `H-40`, `H-30` 가운데 분이 `slot` 이하인 것을 내림차순으로 찾는다. 없으면 H-1시의 `-50`, `-40`, `-30` 순서로 찾는다. 처음 읽히는 파일을 쓴다. 두 시간 안에 없으면 None이다. `listeners_time`은 그 파일의 `slot`이다.
- `build_predict`: `target_time`은 다음 정각이다. `slots`와 `p30/p40/p50`은 **이번 시간 H**의 `-30/-40/-50` 파일만 쓴다(직전 시간 값은 쓰지 않는다). `rows`의 순서와 곡 정보는 기준 TOP100을 따른다. 예측 파일의 `rows`에서 곡 번호로 찾는다.
- `rescene_key`: `match_entry(songs, entry, "melon")`의 `key`. 없으면 None.
- `five`: `five_top/` 가운데 가장 최근 파일(오늘 폴더, 없으면 어제 폴더의 가장 큰 HH). 제목과 가수는 기준 TOP100에서 곡 번호로 붙이고, 없으면 None이다. `hot100_five`: `five/D.json`(오늘, 없으면 어제) 목록의 마지막 항목에서 `rank_time`과 `songs`만 남긴다.
- `record_hits(slot, store)`: H = `slot`의 정각. `charts/melon_top100/D(H)/HH(H).json`과 `predict/D(H-1)/HH(H-1)-50.json`이 둘 다 있을 때만 기록한다. 이미 H 줄이 있으면 아무것도 하지 않는다. `prediction`이 None인 줄은 세지 않는다. `actual`은 H 순위표의 순위이고, 없으면 None(빗나감으로 셈)이다. `within1`은 `abs(predicted - actual) <= 1`이며 정확히 맞은 것을 포함한다.
- `hits`: `last`는 가장 최근 기록 줄이다. `rows`에 기준 TOP100의 제목을 붙이고, 없으면 None이다. `h24`와 `d7`은 `slot` 기준 최근 24시간과 168시간 안의 줄을 합친다(이번 달과 지난달 파일을 읽는다). 기록이 없으면 `{"hours": 0, "total": 0, "exact": 0, "within1": 0}`이다.
- 시각 계산은 `collector.timeutil`의 KST 함수를 쓴다. 날짜 문자열은 `%Y-%m-%d`, 시간 파일명은 `%H`다.

- [ ] **Step 4: 테스트 통과 확인**

Run: `python -m unittest tests.test_live -v`
Expected: 전부 OK

- [ ] **Step 5: 커밋**

```bash
git add collector/live.py tests/test_live.py
git commit -m "feat: 사이트용 live TOP100·예측 파일과 예측 적중 기록"
```

---

### Task 3: `live/users.json`, `live/version.json`, 구간 실행에 연결

**Files:**
- Modify: `collector/live.py`
- Modify: `collector/collect.py:497-519` (`run_slot`)
- Modify: `README.md` (데이터 폴더 설명에 `live/`, `predict_hits/` 줄)
- Test: `tests/test_live.py`, `tests/test_collect.py`

**Interfaces:**
- Consumes: Task 2의 `build_top100`, `build_predict`, `record_hits`. 저장된 `users/D/HH.json` (`rank_time, x_labels, songs[{rank, song_id, users, female, male, ages{"10".."60"}, points, album_img}]`), `charts/melon_realtime/D/HH.json`, `charts/melon_top100/D/HH.json`.
- Produces:
  - `build_users(slot, store) -> dict | None` (users 파일이 하나도 없으면 None)
  - `write_live(slot, store, songs) -> list[str]` — 쓴 파일 경로 목록. `live/version.json`은 항상 마지막에 쓴다.
  - `users_peak.json` = `{song_id: {"users": int, "time": iso}}` (기록 시작 이후 최고, `build_users`가 갱신)

`live/users.json` 모양:

```json
{"updated_at": "2026-12-11T21:10+09:00",
 "rank_time": "2026-12-11T21:00+09:00",
 "songs": [{"rank": 1, "song_id": "602290711", "title": "…", "artist": "…", "album_img": "…",
            "female": 55, "male": 45, "ages": {"10": 10, "20": 40, "30": 25, "40": 15, "50": 7, "60": 3},
            "peak": {"users": 269401, "time": "2026-12-11T20:00+09:00"},
            "hours": [{"time": "2026-12-11T21:00+09:00", "rank": 1, "t100": 1, "users": 270100},
                      {"time": "2026-12-10T21:00+09:00", "rank": 5, "t100": 4, "users": null}]}],
 "by_rank": [{"rank": 1, "now": 270100, "yesterday": 251000}]}
```

`live/version.json` 모양:

```json
{"updated_at": "2026-12-11T21:10+09:00", "poll_ms": 5000,
 "files": {"latest.json": "3f2a9c1b0d4e", "live/top100.json": "…", "live/predict.json": "…", "live/users.json": "…"}}
```

- [ ] **Step 1: 실패하는 테스트 쓰기**

```python
def test_users_25_hours_newest_first(self):
    # users/2026-12-11/21.json 과 2026-12-10/21.json, 2026-12-11/20.json 만 있음
    doc = live.build_users(kst(2026, 12, 11, 21, 10), self.store)
    hours = doc["songs"][0]["hours"]
    self.assertEqual(len(hours), 25)
    self.assertEqual(hours[0]["time"], "2026-12-11T21:00+09:00")
    self.assertEqual(hours[-1]["time"], "2026-12-10T21:00+09:00")
    self.assertIsNone(hours[5]["users"])          # 파일 없는 시간은 비움

def test_users_rank_and_t100_outside_top3(self):
    # 곡이 그 시간 users 파일 1~3위에 없지만 실시간 5위·TOP100 4위
    self.assertEqual((h["rank"], h["t100"], h["users"]), (5, 4, None))

def test_users_title_from_realtime_snapshot(self):
    # users 파일엔 이름이 없음 -> 같은 시간 charts/melon_realtime 의 title·artist
    ...

def test_users_peak_since_start(self):
    # 21시 값이 기존 users_peak.json 보다 크면 갱신, 작으면 유지
    ...

def test_users_by_rank_yesterday(self):
    # by_rank[0] = {"rank": 1, "now": 270100, "yesterday": 251000}; 어제 파일 없으면 yesterday None
    ...

def test_users_before_first_file_is_none(self):
    self.assertIsNone(live.build_users(kst(2026, 12, 11, 21, 10), self.store))

def test_write_live_writes_version_last_with_hashes(self):
    paths = live.write_live(kst(2026, 12, 11, 20, 35), self.store, SONGS)
    self.assertEqual(paths[-1], "live/version.json")
    v = self.store.read_json("live/version.json", None)
    self.assertEqual(v["poll_ms"], 5000)
    self.assertRegex(v["files"]["live/top100.json"], r"^[0-9a-f]{12}$")

def test_write_live_skips_missing_parts(self):
    # users 파일이 없으면 live/users.json 을 쓰지 않고 version.files 에도 넣지 않음
    ...
```

`tests/test_collect.py`에 `test_run_slot_live_failure_does_not_stop_alerts`: `collector.live.write_live`를 예외로 바꿔도 `run_slot`이 끝나고 `failed`에 `"live"`가 들어간다.

- [ ] **Step 2: 테스트 실패 확인**

Run: `python -m unittest tests.test_live tests.test_collect -v`
Expected: 새 테스트 FAIL

- [ ] **Step 3: 구현**

- `build_users`: 대상 곡은 가장 최근 `users/` 파일(`slot` 이하, 오늘과 어제 폴더에서 찾음)의 1~3위다. `hours`는 그 파일의 시각부터 1시간씩 24번 거슬러 올라간 25칸이다. 칸마다 `rank`는 그 시간의 `melon_realtime` 순위표, `t100`은 `melon_top100` 순위표, `users`는 그 시간 `users` 파일에 곡이 있을 때의 값이다. 순위표 파일이 없거나 곡이 없으면 None이다. `title/artist`는 가장 최근 시간부터 찾아 처음 나오는 실시간 순위표 값이다. `by_rank`의 `yesterday`는 24시간 전 `users` 파일에서 같은 순위의 값이다.
- `write_live`: `record_hits` → `build_top100` → `build_predict` → `build_users`. None이 아닌 것만 `live/…`에 쓴다. 그다음 `latest.json`과 쓴 파일의 내용 해시(`hashlib.sha1(파일 바이트).hexdigest()[:12]`)로 `live/version.json`을 쓴다. `poll_ms`는 상수 `POLL_MS = 5000`이다.
- `run_slot`: `store.write_latest(...)` 바로 뒤에서 `write_live(slot, store, songs)`를 `try/except Exception`으로 감싸 부른다. 실패하면 `run.res["failed"].append("live")`.
- README의 데이터 폴더 표에 `live/` (사이트용 지금 파일, 구간마다 덮어씀)와 `predict_hits/YYYY-MM.json` (정각 예측 적중 기록) 두 줄을 넣는다.

- [ ] **Step 4: 전체 테스트 통과 확인**

Run: `python -m unittest discover -s tests -v`
Expected: 전체 OK

- [ ] **Step 5: 실제 기록으로 한 번 만들어 보기 (요청 없음)**

```bash
git worktree add ../rescene-data origin/data   # 이미 있으면 git -C ../rescene-data pull 대신 fetch 후 checkout --detach origin/data
python -c "from collector.live import write_live; from collector.store import Store; from collector.songs import load_songs; from collector.timeutil import now_kst; print(write_live(now_kst(), Store('../rescene-data'), load_songs()))"
```

Expected: `live/top100.json`, `live/predict.json`, (21:05 이후면) `live/users.json`, `live/version.json` 경로가 출력된다. 파일을 열어 위 모양과 맞는지 본다. 이 작업 폴더(`../rescene-data`)는 커밋하지 않는다. `Store` 생성 방식이 다르면 `collector/run.py`의 방식을 따른다.

- [ ] **Step 6: 커밋**

```bash
git add collector/live.py collector/collect.py README.md tests/test_live.py tests/test_collect.py
git commit -m "feat: live 이용자수·버전 파일, 구간마다 live 파일 쓰기"
```

---

### Task 4: 사이트 뼈대 — 공통 틀, 디자인 변수, 시계, 테마, 주소 전환, 개발 서버

**Files:**
- Create: `site/index.html`, `site/css/tokens.css`, `site/css/app.css`, `site/js/config.js`, `site/js/app.js`, `site/js/lib/format.js`, `site/js/tabs/main.js` (빈 화면), 나머지 네 탭의 빈 `mount/update`
- Create: `site/fonts/SUIT-Variable.woff2`, `site/fonts/OFL.txt`, `site/vendor/uplot/{uPlot.iife.min.js,uPlot.min.css,LICENSE}`
- Create: `site/package.json`, `site/tests/format.test.js`, `tools/dev_site.py`
- Modify: `.gitignore` (`site/node_modules/` 한 줄 추가. 데이터 작업 폴더 `../rescene-data`는 저장소 밖이라 줄이 필요 없음)

**Interfaces:**
- Produces `site/js/lib/format.js`:
  - `num(n: number|null) -> string` — `1234567` → `"1,234,567"`, `null` → `""`
  - `signed(n: number|null) -> string` — `312` → `"+312"`, `-5` → `"-5"`, `0` → `"0"`, `null` → `""`
  - `rankChange(change: number|null, isNew: boolean) -> {text: string, dir: "up"|"down"|"same"|"new"}` — `(3,false)` → `{text:"▲3",dir:"up"}`, `(-2,false)` → `{text:"▼2",dir:"down"}`, `(0,false)` → `{text:"-",dir:"same"}`, `(null,true)` → `{text:"NEW",dir:"new"}`
  - `kstParts(date: Date) -> {y, mo, d, h, mi, s}` (모두 숫자, Asia/Seoul 기준)
  - `clock(date: Date) -> string` — `"2026.12.11 18:52:07"`
  - `basis(iso: string|null, kind: "rank"|"predict"|"listen") -> string` — `"2026-12-11T18:00+09:00","rank"` → `"18:00 기준"`, `"…T18:50…","predict"` → `"18:50 예측"`, `null` → `""`
  - `pct(part, total) -> string` — 소수 첫째 자리 `"12.5%"`, total이 0이거나 null이면 `""`
- Produces `site/js/config.js`: `export const DATA_BASE`(로컬 주소 `localhost`/`127.0.0.1`이면 `"/data/"`, 아니면 `"https://raw.githubusercontent.com/Karpin32/rescene-chart/data/"`), `export const DEFAULT_POLL_MS = 5000`, `export const RAW_POLL_MS = 30000` (깃허브 raw는 캐시가 길어 30초로 확인).
- Produces 탭 모듈 규약: 각 `site/js/tabs/*.js`는 `export function mount(el, store)`와 `export function update(store)`를 낸다. `store`는 Task 5의 데이터 저장소다(이 Task에서는 `{}`를 넘긴다).
- Produces `tools/dev_site.py`: `python tools/dev_site.py --data ../rescene-data --port 8080` → `/`는 `site/`, `/data/…`는 `--data` 폴더를 보낸다. 표준 라이브러리 `http.server`만 쓰고, `/data/` 응답에 `Cache-Control: no-store`를 붙인다.

- [ ] **Step 1: `site/package.json`과 실패하는 테스트 쓰기** (`site/tests/format.test.js`, `node:test`와 `node:assert/strict`)

위 Interfaces의 예시 값을 그대로 단언한다. 추가로:
- `clock(new Date("2026-12-11T09:52:07Z"))` → `"2026.12.11 18:52:07"` (기기 시간대와 무관해야 하므로 테스트를 `TZ=America/New_York`에서도 돌린다: `TZ=America/New_York node --test site/tests/`)

- [ ] **Step 2: 테스트 실패 확인**

Run: `node --test site/tests/`
Expected: FAIL (모듈 없음)

- [ ] **Step 3: `format.js` 구현** — 날짜는 `Intl.DateTimeFormat("ko-KR", {timeZone: "Asia/Seoul", hourCycle: "h23", …}).formatToParts`로 나눈다.

- [ ] **Step 4: 테스트 통과 확인**

Run: `node --test site/tests/` 와 `TZ=America/New_York node --test site/tests/`
Expected: 둘 다 PASS

- [ ] **Step 5: 폰트와 그래프 라이브러리 받기**

- SUIT: 공식 저장소 `https://github.com/sun-typeface/SUIT`의 배포 파일에서 `SUIT-Variable.woff2`와 라이선스(OFL) 전문을 받아 `site/fonts/`에 둔다.
- uPlot: `https://registry.npmjs.org/uplot/-/uplot-1.6.31.tgz`(또는 그 시점 최신 1.6.x)를 받아 `dist/uPlot.iife.min.js`, `dist/uPlot.min.css`, `LICENSE`(MIT)를 `site/vendor/uplot/`에 둔다.
- 받은 파일의 라이선스 문구를 열어 OFL과 MIT인지 확인한다. 아니면 멈추고 보고한다.

- [ ] **Step 6: 틀 구현**

- `tokens.css`: `:root`(라이트)와 `[data-theme="dark"]`(다크) 두 벌. 변수 이름은 `--bg`, `--surface`, `--surface-2`, `--text`, `--text-dim`, `--line`, `--accent`(리센느 강조), `--accent-soft`(강조 줄 배경), `--up`(빨강), `--down`(파랑), `--ok`, `--wait`, `--bad`(상태 점), `--dawn`(새벽 줄 배경), `--font-body`, `--radius`, `--gap`. 두 벌 모두 본문 글자와 배경의 대비가 4.5:1 이상이다. `@font-face`는 SUIT Variable(`font-display: swap`) 하나다.
- `index.html` + `app.css`: 설계 3.1 그림대로 만든다. PC(폭 900px 이상)는 왼쪽 고정 메뉴(로고 글자 "RESCENE CHART", 메뉴 5개, 아래에 테마 버튼)와 오른쪽 위 시계 + 상태 점을 둔다. 모바일은 위 시간 막대와 아래 탭 막대를 둔다. 탭 막대는 메인·리센느·멜론·예측과 "더보기"다. "더보기"는 일간 이용자와 테마 버튼을 담은 작은 창이다. 화면 아래에 `latest.json`의 `notice` 문구 자리를 두고, 받기 전에는 설계 3.1의 문구를 쓴다. 앨범 그림이 없을 때 쓰는 회색 칸 부품(`.art.empty`)을 만든다.
- `app.js`: 해시 주소로 탭을 바꾼다. 모르는 주소는 `#/`로 보낸다. 현재 메뉴를 표시하고(`aria-current="page"`), 시계를 1초마다 고친다(`clock()`). 테마는 처음에 `prefers-color-scheme`를 따른다. 버튼을 누르면 `localStorage["theme"]`에 기억하고 `<html data-theme>`를 바꾼다.
- 메인 탭: "준비 중입니다" 한 줄만 둔다.

- [ ] **Step 7: 눈으로 확인**

Run: `python tools/dev_site.py --data ../rescene-data --port 8080` 후 브라우저에서 `http://localhost:8080/#/melon` 열기
Expected: 콘솔 오류 없음. 메뉴 다섯 개가 전환된다. 시계가 흐른다. 테마 전환이 새로고침 뒤에도 유지된다. 창 폭을 400px로 줄이면 아래 탭 막대로 바뀐다.

- [ ] **Step 8: 커밋**

```bash
git add site tools/dev_site.py .gitignore
git commit -m "feat: 사이트 뼈대 (공통 틀, 시계, 테마, 주소 전환, 개발 서버)"
```

- [ ] **Step 9: 사용자 확인 지점 (실행 담당자가 처리)**

이 Task가 끝나면 실행 담당자는 사용자에게 PC와 모바일 폭 화면 캡처, 또는 로컬 실행 방법을 보여 준다. 색, 폰트, 배치 의견을 받는다. 의견이 있으면 Task 5 전에 `tokens.css`와 `app.css`만 고친다. 이후 Task는 이 변수를 그대로 쓴다.

---

### Task 5: 데이터 받기·5초 확인·상태 점

**Files:**
- Create: `site/js/data.js`, `site/js/lib/poll.js`, `site/js/lib/status.js`, `site/js/ui.js`
- Modify: `site/js/app.js` (데이터 저장소를 만들어 탭에 넘김, 상태 점 연결, 아래 안내 문구를 `latest.notice`로)
- Test: `site/tests/poll.test.js`, `site/tests/status.test.js`

**Interfaces:**
- Produces `lib/poll.js`: `changedFiles(prevVersion: object|null, nextVersion: object) -> string[]` — `files`에서 해시가 달라졌거나 새로 생긴 경로 목록. `prevVersion`이 null이면 `nextVersion.files`의 모든 경로.
  `nextDelay(version: object|null, base: number) -> number` — `version.poll_ms`가 숫자이고 `base` 이상이면 그 값, 아니면 `base`.
- Produces `lib/status.js`: `statusLevel(latest: object|null, now: Date) -> {level: "ok"|"wait"|"bad", reason: string}`. 규칙:
  - `latest`가 null이면 `bad`("데이터를 받지 못함")
  - `sources` 중 `status === "blocked"`가 있으면 `bad`("차단 의심: <출처들>")
  - `updated_at`이 `now`보다 12분 넘게 오래됐으면 `bad`("수집 지연: 마지막 HH:MM")
  - `sources.melon` 또는 `sources.melon_reports`가 `delayed`면 `bad`
  - 지금이 매 정각 :00~:02분 59초이면 `wait`("정각 순위 기다리는 중")
  - 그 밖에는 `ok`
  `sourceRows(latest) -> [{key, label, status, last}]` — 상태 창에 쓰는 줄. `label`은 한국어 이름표(예: `melon_top100` → "멜론 TOP100")이고, 표에 없는 키는 키 그대로 쓴다.
- Produces `data.js`: `createStore({base, pollMs}) -> store`.
  - `store.get(path) -> object|null`: 받아 둔 값을 준다.
  - `store.load(path) -> Promise<object|null>`: 지난 기록 파일을 한 번 받는다. 메모리에 둔다. 404면 null을 준다.
  - `store.on(fn)`: `fn(changedPaths)`를 등록한다.
  - `store.start()`: 시작하면 `live/version.json`을 받는다. 바뀐 파일만 다시 받은 뒤 `on` 함수들을 부른다. `document.hidden`이면 확인을 멈추고, 다시 보이면 바로 한 번 확인한다. 요청에는 `cache: "no-cache"`를 쓴다. 이렇게 하면 브라우저가 ETag/If-None-Match로 다시 확인한다. 받기 실패는 콘솔 경고만 남기고 이전 값을 유지한다.
  - `live/version.json`이 없으면(수집기 Task 3 이전 데이터) `latest.json`의 `updated_at`이 바뀌었는지로 대신 확인한다.
- Produces `ui.js`: `flash(el)` (숫자가 바뀐 칸에 0.8초 반짝임 클래스), `albumImg(url, alt) -> HTMLElement` (url이 없으면 `.art.empty`), `renderTable(el, columns, rows, {rowClass, key})` (같은 `key` 줄의 바뀐 칸만 `flash`), `lineChart(el, opts) -> uPlot`.

- [ ] **Step 1: 실패하는 테스트 쓰기**

`status.test.js`: 위 규칙마다 하나씩 쓴다. 정각 경계는 `20:02:59`가 `wait`, `20:03:00`이 `ok`다. `updated_at` 20:35에 `now` 20:47:01이면 `bad`다. `poll.test.js`: 해시 하나만 바뀐 경우, 새 경로가 생긴 경우, prev가 null인 경우, `poll_ms: 1000`이고 base 5000이면 5000인 경우.

- [ ] **Step 2: 실패 확인** — Run: `node --test site/tests/` → 새 테스트 FAIL

- [ ] **Step 3: 구현** (Interfaces 그대로)

- [ ] **Step 4: 테스트 통과** — Run: `node --test site/tests/` → PASS

- [ ] **Step 5: 상태 점 연결과 눈 확인**

상태 점(●)에 `--ok/--wait/--bad` 색을 칠한다. 누르면 `sourceRows`를 마지막 갱신 시각과 함께 작은 창으로 보여 준다. 개발 서버에서 `../rescene-data/live/version.json`의 해시 한 글자를 손으로 바꾼다. 그러면 5초 안에 다시 받는 요청이 개발자 도구 네트워크 탭에 보여야 한다.

- [ ] **Step 6: 커밋**

```bash
git add site
git commit -m "feat: 사이트 데이터 받기, 5초 확인, 상태 점"
```

---

### Task 6: 멜론 차트 탭

**Files:**
- Create: `site/js/tabs/melon.js`, `site/css/tabs.css`(멜론 부분)
- Create: `site/js/lib/melonview.js`, `site/tests/melonview.test.js`

**Interfaces:**
- Consumes: `live/top100.json` (Task 2 모양), `charts/melon_top100/D/HH.json` (지난 시각), Task 5의 `store`, `ui`, `format`.
- Produces `lib/melonview.js`:
  - `top100Rows(doc) -> [{key, rank, change:{text,dir}, art, title, artist, listeners: string, rescene: boolean}]` — `listeners`는 `num()` 결과이고 없으면 `""`.
  - `pastPath(dateStr: "YYYY-MM-DD", hour: number) -> string` — `"charts/melon_top100/2026-12-11/09.json"`.
  - `fiveSeries(five) -> {labels: number[], series: [{name, values: number[], rescene: boolean}]}` — 점 목록이 곡마다 길이가 다르면 짧은 곡을 null로 채운다.

- [ ] **Step 1: 실패하는 테스트** — `top100Rows`: 리센느 줄 `rescene: true`, NEW 곡 `{text:"NEW",dir:"new"}`, 감상자 null → `""`, `album_img` 없는 줄 → `art: null`. `pastPath(…, 9)` → 두 자리 시. `fiveSeries`: 길이 8과 5인 두 곡 → 둘 다 8칸, 뒤 3칸 null.

- [ ] **Step 2: 실패 확인** — `node --test site/tests/` FAIL

- [ ] **Step 3: 구현**

- 위 카드: "멜론 TOP100"과 `basis(rank_time,"rank")`. 표의 칸은 순위, 변동, 그림, 곡명/가수, 지금 듣는 사람 수다. 감상자 칸 머리에 `basis(listeners_time,"listen")`를 작게 쓰고, 칸 설명(물음표 표시)에 "10분 감상자 수, 24시간 이용자수 아님"을 넣는다.
- 보조 카드 둘: "TOP100 5분 그래프"(`five`)와 "HOT100 5분 그래프"(`hot100_five`). uPlot 선 그래프를 쓰고, 리센느 곡 선은 `--accent`다. 값이 null이면 "기록 없음"을 쓴다.
- 지난 시각 보기: 날짜 입력과 시(0~23) 선택. 고르면 `store.load(pastPath(...))`를 받아 같은 표로 보여 준다. 이때 감상자 칸은 빈다. 404면 "그 시각 기록이 없습니다"를 쓴다. "지금으로" 버튼을 누르면 live 표로 돌아간다.
- 지난 시각을 보는 동안에는 자동 갱신이 표를 바꾸지 않는다.

- [ ] **Step 4: 테스트 통과와 눈 확인** — `node --test site/tests/` PASS. 개발 서버 `#/melon`에서 100줄이 나와야 한다. 리센느 곡 줄이 강조되고, 다크 모드에서도 글자가 읽혀야 한다.

- [ ] **Step 5: 커밋** — `git commit -m "feat: 멜론 차트 탭"`

---

### Task 7: 멜론 예측순위 탭

**Files:**
- Create: `site/js/tabs/predict.js`, `site/js/lib/predictview.js`, `site/tests/predictview.test.js`
- Modify: `site/css/tabs.css`

**Interfaces:**
- Consumes: `live/predict.json` (Task 2 모양).
- Produces `lib/predictview.js`:
  - `predictRows(doc) -> [{key, rank, p30, p40, p50, move:{text,dir}, art, title, artist, rescene, pending: {"30":bool,"40":bool,"50":bool}}]`
    - `move`는 가장 늦게 나온 예측(50 → 40 → 30 순서로 처음 있는 값)과 현재 순위를 비교한 `rankChange(rank - p, false)`이다. 예측이 하나도 없으면 `{text:"", dir:"same"}`이다.
    - `pending[m]`은 `slots[m]`이 있고 `complete === false`이며 그 칸 값이 null인 경우 true("받는 중")다.
    - 축소 모드(`slots[m].mode === "reduced"`)에서 31위 아래 칸은 `pending=false`이고 값은 null이다.
  - `notice(doc) -> string` — `slots` 셋 다 null이면 `"30분에 첫 예측이 나옵니다 (HH:00 순위 예측)"`. 어느 칸이든 `reduced`면 `"접속 보호를 위해 상위 30곡만 예측을 받았습니다"`. 아니면 `""`.
  - `hitText(h) -> string` — `{total:97, exact:60, within1:88, hours:24}` → `"정확 61.9% · ±1 90.7% (24시간, 97곡)"`. `total`이 0이면 `"기록 없음"`.

- [ ] **Step 1: 실패하는 테스트** — 위 규칙마다 하나씩 쓴다(축소 모드 31위, `complete:false` "받는 중", 50 없고 40만 있을 때의 `move`, `slots` 전부 null일 때의 `notice`, `hitText` 0건).

- [ ] **Step 2~4:** 실패 확인 → 구현 → 통과.

화면 구성:
- 위 안내줄: `notice()`와 "HH:00 순위 예측".
- 표의 칸은 현재 순위, 30분, 40분, 50분, 변동, 그림, 곡명/가수다. "받는 중" 칸은 흐린 글자로 쓴다.
- 오른쪽(모바일은 아래) 카드 "예측 적중 기록"에 세 가지를 둔다. `hits.last`는 "HH:00 실제 vs 직전 50분 예측"이며 곡별로 예측·실제·차이를 보여 준다. 리센느 곡을 먼저 두고 최대 10줄, 나머지는 "더 보기"로 편다. `h24`와 `d7`은 `hitText`로 쓴다. 적중 기준(정확 일치, ±1 이내)은 카드 아래에 한 줄로 적는다.

- [ ] **Step 5: 커밋** — `git commit -m "feat: 멜론 예측순위 탭과 적중 기록"`

---

### Task 8: 일간 이용자 탭

**Files:**
- Create: `site/js/tabs/users.js`, `site/js/lib/users.js`, `site/tests/users.test.js`
- Modify: `site/css/tabs.css`

**Interfaces:**
- Consumes: `live/users.json` (Task 3 모양).
- Produces `lib/users.js`:
  - `hourRows(hours) -> [{time: "HH시", rank, t100, users: string, diff: {text, dir:"up"|"down"|"same"|""}, dawn: boolean}]` — `diff`는 바로 아래 줄(1시간 전)과의 차이다. 둘 중 하나라도 null이면 `{text:"",dir:""}`다. `dawn`은 01~07시면 true다.
  - `gaps(songs) -> [{label:"1↔2", value: number|null}, {label:"2↔3", …}, {label:"1↔3", …}]` — 현재 시간 `hours[0].users` 차이의 절댓값이다. 값이 없으면 null이다.
  - `dayChange(byRank) -> [{rank, diff: string, pct: string, dir}]` — `now - yesterday`에 `signed()`와 `pct()`를 쓴다. 어제 값이 없으면 빈 문자열이다.
  - `periodText(hours) -> string` — `"12.10 21시 ~ 12.11 21시"`

- [ ] **Step 1: 실패하는 테스트** — 1시간 전 null이면 증감이 비는지, 새벽 07시는 true이고 08시는 false인지, 0시 줄의 `time`이 `"00시"`인지, `gaps`에서 3위가 없는 경우, `dayChange`에서 어제가 null인 경우.

- [ ] **Step 2~4:** 실패 확인 → 구현 → 통과.

화면 구성 (설계 3.6):
- 곡 카드 1~3위를 PC에서는 가로 3열, 모바일에서는 세로로 둔다. 카드 머리에는 그림, 곡명, 가수, 순위, "최고 이용자수 N (기록 시작 이후)", `periodText`를 둔다.
- 카드 안 시간표의 칸은 시간, 순위, T100, 이용자수, 증감이다. 증가는 `--up`, 감소는 `--down`, 새벽 줄은 `--dawn` 배경이다.
- 카드 아래쪽에 성비 막대(여/남 %)와 연령 막대(10~60대 %)를 둔다. 값이 없으면 막대를 숨기고 "정보 없음"을 쓴다.
- 탭 위 요약 카드 "순위 간 격차"에는 `gaps`를 쓰고, 순위별로 "어제 같은 시각 대비" `dayChange`를 쓴다.
- 리센느 곡이 1~3위에 있으면 그 카드 테두리를 `--accent`로 칠한다.

- [ ] **Step 5: 커밋** — `git commit -m "feat: 일간 이용자 탭"`

---

### Task 9: 리센느 상세차트 탭

**Files:**
- Create: `site/js/tabs/rescene.js`, `site/js/lib/songstats.js`, `site/tests/songstats.test.js`
- Modify: `site/css/tabs.css`

**Interfaces:**
- Consumes: `latest.json`(`songs`, `platforms`, `sources`), `live/top100.json`(감상자 격차), `live/predict.json`(30·40·50분 예측), `songs/<key>/YYYY-MM.json`(기록 줄: `{"type":"rank","time","chart","rank","rank_change"}`, `{"type":"listeners","time","listeners"}`, `{"type":"prediction","time","rank"}`), `reports/<melon_id>/YYYY-MM-DD.json`(목록, 마지막 항목의 `yesterday_daily_rank`, `first_no1_date`, `no1_count`), `collector/songs.json`의 곡별 `melon_ids` (사이트에 `site/data/songs.json` 사본을 두지 않는다. `latest.json.songs`의 key만 쓴다. 멜론 번호는 `live/top100.json`의 `rescene_key`가 같은 줄의 `song_id`로 얻는다. TOP100 밖이면 리포트 칸을 비운다).
- Produces `lib/songstats.js`:
  - `PLATFORM_COLUMNS` — `[["melon_top100","melon_daily","멜론"], ["genie_realtime","genie_daily","지니"], ["bugs_realtime","bugs_daily","벅스"], ["flo_24h",null,"플로"], ["vibe_today",null,"바이브"], ["spotify_kr_daily",null,"스포티파이"], ["apple_kr",null,"애플뮤직"], ["youtube_kr_weekly",null,"유튜브"]]` (실시간 키, 일간 키, 이름표)
  - `entryCount(platforms) -> {inCharts: number, total: 8, best: [{label, rank, title}]}` — 8개 칸 가운데 리센느 곡이 하나라도 있는 칸 수와 칸마다 최고 순위 곡. 실시간 키나 일간 키 중 하나라도 순위가 있으면 진입으로 센다.
  - `trend(records, chart, now: Date, days: 1|7|30) -> {times: number[], ranks: (number|null)[]}` — 그 차트 `rank` 기록을 시간 순서로 낸다. 기간 밖은 뺀다. 기록이 1시간 넘게 끊긴 자리에는 null을 하나 넣어 선을 끊는다.
  - `peakAndStreak(records, chart, now: Date) -> {peak: number|null, peakTime: string|null, streakHours: number}` — 최고 순위와 그 순위를 처음 찍은 시각, 그리고 지금부터 거슬러 올라가며 끊기지 않고(정각마다 기록 있음) 이어진 시간 수다. 최신 기록이 `now`보다 1시간 넘게 오래됐으면 0이다.
  - `neighborGap(top100, songId) -> {above: {title, gap}|null, below: {title, gap}|null}` — 바로 위·아래 순위 곡과의 감상자 수 차이(양수). 어느 쪽이든 감상자 값이 null이면 그쪽은 null이다.

- [ ] **Step 1: 실패하는 테스트** — `entryCount`(일간만 있는 칸을 진입으로 세는지, 전부 null이면 0), `trend`(7일 밖 기록 제외, 2시간 공백에 null), `peakAndStreak`(같은 최고 순위가 두 번 나오면 처음 시각, 중간에 끊기면 연속이 끊긴 뒤부터, 오래된 기록이면 0), `neighborGap`(1위는 above null, 위 곡 감상자 null).

- [ ] **Step 2~4:** 실패 확인 → 구현 → 통과.

화면 구성 (설계 3.3):
- "플랫폼 진입 현황" 카드에는 "8개 차트 중 N개 진입"과 차트별 최고 순위 곡 목록을 둔다.
- 곡 × 플랫폼 표는 `latest.json.platforms`의 26곡을 쓴다. 칸마다 실시간 순위와 변동을 쓰고, 그 아래에 일간 순위를 작게 쓴다. 없으면 "-"다. 하나라도 진입한 곡을 위에 두고, 그 안에서는 멜론 TOP100 순위 순으로 정렬한다.
- 곡 줄을 누르면 곡 상세가 PC에서는 오른쪽 패널, 모바일에서는 아래에서 올라오는 창으로 열린다. 주소는 `#/rescene/<key>`이고, 뒤로 가기로 닫힌다.
  - 순위 추이 그래프: 차트 선택(멜론 TOP100, 멜론 실시간, HOT100, 그 밖에 기록에 있는 차트)과 기간(24시간·7일·30일)을 고른다. 기간이 이번 달 1일 이전까지 닿으면 지난달 파일도 받는다. y축은 순위라 뒤집는다(1이 위).
  - 최고 순위와 연속 차트인 시간은 차트별로 `peakAndStreak`를 쓴다.
  - 지금 듣는 사람 수와 앞뒤 격차는 `neighborGap`를 쓴다. TOP100 밖이면 "TOP100 밖" 안내를 쓴다.
  - 다음 순위 예측은 `live/predict.json`에서 그 곡 줄의 30·40·50분 값을 쓴다.
  - 어제 일간 순위, 첫 1위 날짜, 1위 횟수는 리포트 파일(오늘 파일, 없으면 어제 파일)의 마지막 항목에서 가져온다.

- [ ] **Step 5: 커밋** — `git commit -m "feat: 리센느 상세차트 탭"`

---

### Task 10: 배포 준비와 마무리 점검

**Files:**
- Create: `site/_headers`
- Modify: `README.md` ("사이트" 절: 로컬 실행, 테스트, Cloudflare Pages 설정값)

**Interfaces:**
- Consumes: Task 4~9의 사이트 전체.

- [ ] **Step 1: `site/_headers` 쓰기**

```
/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
/fonts/*
  Cache-Control: public, max-age=31536000, immutable
/vendor/*
  Cache-Control: public, max-age=31536000, immutable
/index.html
  Cache-Control: no-cache
/js/*
  Cache-Control: no-cache
/css/*
  Cache-Control: no-cache
```

- [ ] **Step 2: README "사이트" 절**

다음을 쓴다.
- 로컬 실행: `git worktree add ../rescene-data origin/data`, 그다음 `python tools/dev_site.py --data ../rescene-data`.
- 데이터 새로 받기: `git -C ../rescene-data fetch origin data && git -C ../rescene-data checkout --detach origin/data`.
- 테스트: `node --test site/tests/`.
- Cloudflare Pages 설정값: 빌드 명령 없음, 출력 폴더 `site`, 프로덕션 브랜치 `main`.
- pages.dev에서는 깃허브 raw를 읽으므로 반영이 최대 약 5분 늦다는 안내. R2 계획에서 `DATA_BASE`를 바꾼다는 안내도 쓴다.

- [ ] **Step 3: 전체 점검**

Run: `python -m unittest discover -s tests -v` → 전체 OK
Run: `node --test site/tests/` 와 `TZ=America/New_York node --test site/tests/` → 둘 다 PASS
Run: `grep -rnE "client_secret|refresh_token|CLOUDFLARE|R2_|@gmail" site tools` → 결과 없음
Run: 개발 서버에서 다섯 탭을 라이트와 다크로, PC 폭과 400px 폭으로 연다 → 콘솔 오류 없음, 빈 데이터 칸이 0으로 보이지 않음

- [ ] **Step 4: 커밋**

```bash
git add site/_headers README.md
git commit -m "docs: 사이트 로컬 실행과 Cloudflare Pages 설정 안내"
```

- [ ] **Step 5: 사용자 확인 지점 (실행 담당자가 처리)**

push는 사용자 승인 뒤에 한다. push해야 수집기가 `live/` 파일을 만들기 시작하고, 수집 실행을 다시 시작해야 새 코드가 쓰인다. 승인을 받으면 다음 단계(Cloudflare 가입과 Pages 연결)를 사용자에게 단계별로 안내한다.
