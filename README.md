# 리센느 차트 수집기

리센느(RESCENE) 음원 순위를 멜론·벅스·플로에서 모아 JSON 파일로 저장하는 수집기입니다. 파이썬 3.10 이상, 표준 라이브러리만 사용합니다(설치할 패키지 없음).

## 출처 표시와 라이선스

- 이 저장소의 데이터와 사이트는 **멜론·벅스·플로의 데이터이며 각 서비스와 제휴 관계가 아닙니다.**
- 비영리로 운영하며, 음원사이트가 중단을 요청하면 바로 멈춥니다.
- 외부 코드 고지는 `THIRD_PARTY_NOTICES.md`를 보세요.

## 실행 방법

```
# 한 구간만 실행 (now = 지금 시각을 5분 단위로 내림)
python -m collector.run --slot now
python -m collector.run --slot 2026-12-10T22:00

# 연속 실행: 다음 5분 구간 시작 + 12초마다 실행, N분이 지나면 종료
python -m collector.run --loop --minutes 50

# 실제 접속 없이 tests/fixtures로 확인 (개발용)
python -m collector.run --slot 2026-12-10T22:00 --offline --data data-offline
```

- `--data DIR`: 데이터 폴더 (기본값: 프로젝트 안 `data/`)
- 시각은 모두 KST이며 저장 형식은 `YYYY-MM-DDTHH:MM+09:00`입니다.
- 같은 `--data`에서는 한 번에 한 실행만 됩니다. 데이터 폴더의 `.lock` 파일(PID와 시작 시각)로 막으며, 이미 실행 중이면 안내를 내고 종료 코드 2로 끝납니다. 2시간이 넘은 잠금은 무시합니다.
- 테스트: `python -m unittest discover -v` (실제 접속 없음)

## 환경변수

| 이름 | 설명 |
|---|---|
| `COLLECTOR_DEV` | `1`이면 개발 모드. 사이트별 1시간 접속 상한이 20회로 낮아집니다. |
| `GITHUB_TOKEN` | 관리자 알림(깃허브 이슈)용 토큰. 없으면 알림을 열지 않습니다. 파일·로그에 남기지 않습니다. |
| `GITHUB_REPOSITORY` | 알림을 열 저장소 (`소유자/저장소`). |

## 개발 중 접속 한도

개발하면서 실제 사이트에 접속할 때는 반드시 `COLLECTOR_DEV=1`을 켭니다. 사이트당 **1시간에 20회**까지만 요청하고, 한도에 닿으면 그 작업을 건너뜁니다(운영 한도: 멜론 130 / 벅스 10 / 플로 6 / 지니 12 / 바이브 4 / 애플 4 / 스포티파이 6). 사용 횟수는 `<data>/http_state.json`에 기록됩니다. 403·429 응답을 받으면 그 사이트는 60분 쉽니다.

```
set COLLECTOR_DEV=1            (윈도우 cmd)
$env:COLLECTOR_DEV = "1"       (PowerShell)
```

## 데이터 폴더 구조

```
data/
  latest.json              사이트 첫 화면용 최신 값 (곡별 순위·등락·감상자 수·예측, 출처 상태)
  status.json              출처별 마지막 성공·실패·차단 의심 상태
  alerts.json, alerts_state.json   알림 기록
  http_state.json          접속 횟수·차단 휴식 상태
  discovered_ids.json      차트에서 발견한 벅스·플로 곡 번호
  unregistered.json        미등록 리센느 곡
  charts/<차트>/YYYY-MM-DD/HH.json   정각 순위표 (melon_top100, melon_realtime, melon_hot100_d100, bugs_realtime, flo_24h)
  hour_graph/YYYY-MM-DD/HH.json      멜론 HOT100 시간 그래프
  five/YYYY-MM-DD.json     멜론 HOT100 5분 그래프
  reports/<곡 번호>/YYYY-MM-DD.json  멜론 곡별 리포트 (10분)
  top3/YYYY-MM-DD.json     TOP3 곡 리포트
  songs/<곡>/YYYY-MM.json  리센느 곡별 기록 (순위·5분 점수·감상자 수·예측)
  .lock                    실행 중 잠금 (실행이 끝나면 지워짐)
```

5분·10분 단위 세부 기록은 최근 30일만 원본으로 두고 매일 04:00 구간에 정리합니다. 정각 순위표와 곡별 기록은 계속 보관합니다. 수집에 실패한 시각의 값은 비워 두며 0이나 다른 시각 값으로 채우지 않습니다.
