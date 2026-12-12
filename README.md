# 리센느 차트 수집기

리센느(RESCENE) 음원 순위를 멜론·벅스·플로·지니·바이브·애플 뮤직·스포티파이에서 모아(유튜브는 수동 입력) JSON 파일로 저장하는 수집기입니다. 파이썬 3.10 이상, 표준 라이브러리만 사용합니다(설치할 패키지 없음).

## 출처 표시와 라이선스

- 이 저장소의 데이터와 사이트는 **멜론·벅스·플로·지니·바이브·애플 뮤직·스포티파이·유튜브(수동 입력)의 데이터이며 각 서비스와 제휴 관계가 아닙니다.**
- 비영리로 운영하며, 음원사이트가 중단을 요청하면 바로 멈춥니다.
- 외부 코드 고지는 `THIRD_PARTY_NOTICES.md`를 보세요.

## 실행 방법

```
# 한 구간만 실행 (now = 지금 시각을 5분 단위로 내림)
python -m collector.run --slot now
python -m collector.run --slot 2026-12-10T22:00

# 연속 실행: 다음 5분 구간 시작 + 3초마다 실행, N분이 지나면 종료
python -m collector.run --loop --minutes 50

# 실제 접속 없이 tests/fixtures로 확인 (개발용)
python -m collector.run --slot 2026-12-10T22:00 --offline --data data-offline
```

- 지난 구간을 직접 실행하면 시간 예산(200초)이 이미 지나 예측 배치는 받지 않습니다.
- 30·40·50분 예측 배치는 10곡(리센느·1~3위)과 30곡을 받을 때 `--after-slot` 명령으로 먼저 올리고(올리는 동안에도 곡은 계속 받음), 끝에서 예측이 빈 곡(멜론이 갱신 직후 잠깐 예측 칸 없이 주는 경우)을 최대 10곡 다시 받습니다. 멜론 요청 간격은 0.5초입니다.
- 정각 구간은 정각 차트를 먼저 올린 뒤, 멜론 TOP100이 아직 이전 시각이면 정각 뒤 50초·1분 10초·1분 30초·2분·3분에 다시 확인해 바뀌면 바로 올리고, 1~3위 이용자수 그래프를 4분부터 15초 간격으로 최대 4번 확인해 새 값이 오면 바로 올립니다(못 받으면 :05 구간이 이어서 받음).
- `--data DIR`: 데이터 폴더 (기본값: 프로젝트 안 `data/`)
- 시각은 모두 KST이며 저장 형식은 `YYYY-MM-DDTHH:MM+09:00`입니다.
- 같은 `--data`에서는 한 번에 한 실행만 됩니다. 데이터 폴더의 `.lock` 파일(PID와 마지막 갱신 시각)로 막으며, 이미 실행 중이면 안내를 내고 종료 코드 2로 끝납니다. 루프는 구간마다 시각을 갱신하고, 마지막 갱신이 2시간 넘은 잠금은 무시합니다.
- `--after-slot "명령"`: 구간 처리가 끝날 때마다 셸 명령을 실행합니다(`--slot` 한 번 실행에서는 끝에 한 번). 실패해도 종료 코드만 알리고 계속합니다.
- 테스트: `python -m unittest discover -v` (실제 접속 없음)

## 환경변수

| 이름 | 설명 |
|---|---|
| `COLLECTOR_DEV` | `1`이면 개발 모드. 사이트별 1시간 접속 상한이 20회로 낮아집니다. |
| `GITHUB_TOKEN` | 관리자 알림(깃허브 이슈)용 토큰. 없으면 알림을 열지 않습니다. 파일·로그에 남기지 않습니다. |
| `GITHUB_REPOSITORY` | 알림을 열 저장소 (`소유자/저장소`). |

## 개발 중 접속 한도

개발하면서 실제 사이트에 접속할 때는 반드시 `COLLECTOR_DEV=1`을 켭니다. 사이트당 **1시간에 20회**까지만 요청하고, 한도에 닿으면 그 작업을 건너뜁니다(운영 한도: 멜론 500 / 벅스 10 / 플로 6 / 지니 12 / 바이브 4 / 애플 40 / 아이튠즈 40 / 스포티파이 6). 사용 횟수는 `<data>/http_state.json`에 기록됩니다. 403·429 응답을 받으면 그 사이트는 60분 쉽니다.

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
  http_state.json          사이트별 시간당 접속 횟수, 이번 시간 재확인 횟수(_polls)
  daily_state.json         날짜 없는 일간(멜론·지니)의 직전 관측 시각과 내용 지문
  timing/YYYY-MM.json      항목별 갱신 시점 기록(갱신 전 마지막 확인 ~ 새 값 첫 확인, 초 단위). 재확인 시점 조정 근거
  timing_state.json        위 기록의 진행 상태
  discovered_ids.json      차트에서 발견한 플랫폼별 곡 번호(벅스·플로·지니·바이브·애플·스포티파이), _unmatched(사람이 확인할 리센느 곡)
  unregistered.json        미등록 리센느 곡
  .gitignore               data 브랜치에서 .lock 제외
  .squashed_at             마지막 주간 정리 시각 (깃허브 운영)
  charts/<차트>/YYYY-MM-DD/HH.json   정각 순위표 (melon_top100, melon_realtime, melon_hot100_d100, bugs_realtime, flo_24h, genie_realtime)
  charts/<차트>/YYYY-MM-DD/daily.json  일간 순위표 (melon_daily, genie_daily, vibe_today, bugs_daily, apple_kr, spotify_kr_daily). 날짜는 차트 기준일
  manual/youtube_kr_weekly/<종료일>.json  유튜브 주간 순위 (직접 입력)
  hour_graph/YYYY-MM-DD/HH.json      멜론 HOT100 시간 그래프
  users/YYYY-MM-DD/HH.json  멜론 실시간 차트 1~3위 24시간 이용자수·성비·연령대·시간 그래프 (계속 보관)
  five/YYYY-MM-DD.json     멜론 HOT100 5분 그래프 (01:00~06:55는 멜론이 제공하지 않아 받지 않음)
  five_top/YYYY-MM-DD/HH.json  멜론 TOP100 5분 그래프, 파일 시 = FIVETIME(다음 정각) 기준 (30일)
  predict/YYYY-MM-DD/HH-MM.json  30·40·50분 TOP100 예측·감상자 수 (30일, 이후 :50만)
  live/                    사이트용 지금 파일 (top100·predict·users·version), 구간마다 덮어씀
  predict_hits/YYYY-MM.json  정각 예측 적중 기록
  run_events.json          수집기 실행 시작·끝·새 서버로 다시 시작 기록 (최근 300개)
  overseas/summary.json    해외차트: 나라별 애플뮤직·아이튠즈 리센느 순위 요약 (매시 :20, 애플 공식 공개 피드)
  overseas/<apple|itunes>/<나라>.json  나라별 순위표 100곡 (일본·대만·홍콩·태국·베트남·인도네시아·필리핀·말레이시아·싱가포르·중국, 중국 아이튠즈는 서비스 없음)
  overseas/history/YYYY-MM.json  순위표가 바뀔 때마다 리센느 순위 기록 (차트 밖이면 빈 목록)
  reports/<곡 번호>/YYYY-MM-DD.json  멜론 곡별 리포트 (10분)
  top3/YYYY-MM-DD.json     TOP3 곡 리포트
  songs/<곡>/YYYY-MM.json  리센느 곡별 기록 (순위·5분 점수·감상자 수·예측)
  .lock                    실행 중 잠금 (실행이 끝나면 지워짐)
```

5분·10분 단위 세부 기록은 최근 30일만 원본으로 두고 매일 04:00 구간에 정리합니다. 정각 순위표와 곡별 기록은 계속 보관합니다. 수집에 실패한 시각의 값은 비워 두며 0이나 다른 시각 값으로 채우지 않습니다.

## 사이트

정적 사이트는 `site/` 폴더에 있습니다. 설치할 패키지나 빌드 과정이 없습니다.

### 로컬 실행

```
git worktree add ../rescene-data origin/data
python tools/dev_site.py --data ../rescene-data
```

- 주소는 http://localhost:8080/ 입니다. 다른 포트는 `--port`로 정합니다.
- 데이터를 새로 받을 때는 다음 명령을 씁니다.

```
git -C ../rescene-data fetch origin data && git -C ../rescene-data checkout --detach origin/data
```

### 테스트

```
node --test site/tests/
```

### Cloudflare Pages 설정값

| 항목 | 값 |
|---|---|
| 빌드 명령 | 없음 (비워 둡니다) |
| 출력 폴더 | `site` |
| 프로덕션 브랜치 | `main` |

- `site/_headers`는 캐시와 보안 헤더를 정합니다.
- pages.dev 사이트는 깃허브 raw의 데이터를 읽으므로, 수집 결과가 화면에 보이기까지 최대 약 5분 늦을 수 있습니다.
- 데이터 주소는 `site/js/config.js`의 `DATA_BASE` 한 곳에서 정합니다. R2 계획에서 이 값을 바꿉니다.

## 깃허브에 올려 자동으로 돌리기

수집은 깃허브 Actions가 맡습니다. 코드는 기본 브랜치에, 수집한 데이터는 `data` 브랜치에 저장됩니다. 아래 순서는 사용자의 깃허브 계정이 필요하므로 직접 진행합니다.

1. **공개 저장소 만들기**: 깃허브에서 새 공개(Public) 저장소를 만듭니다.
2. **코드 푸시**: 이 폴더의 코드를 그 저장소에 올립니다.
3. **Actions 켜기**: 저장소의 Actions 탭에서 워크플로 사용을 허용하고, Settings > Actions > General > Workflow permissions에서 **"Read and write permissions"** 를 선택해 저장합니다.
4. **Pages 켜기**: Settings > Pages에서 사이트를 켭니다(사이트는 2단계에서 만듭니다).
5. **스포티파이 비밀 설정 3개**: Settings > Secrets and variables > Actions에서 `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REFRESH_TOKEN`을 등록합니다. 없으면 스포티파이만 건너뜁니다.
6. **`collect.yml` 수동 실행**: Actions 탭 > "수집" > Run workflow.
7. **첫 실행 확인**: 로그에서 각 사이트 접속이 성공했는지 보고, `data` 브랜치에 `latest.json`이 생겼는지 확인합니다.

동작 방식:

- `collect.yml`은 330분 동안 5분 구간마다 수집하고, 구간이 끝날 때마다 `data/`를 `data` 브랜치에 커밋·푸시합니다(`.github/scripts/commit-data.sh`, 메시지 `data: <시각> [skip ci]`). 끝나기 직전에 스스로 다음 실행을 부르고, 3시간마다(`7 */3 * * *`) 도는 예약 실행이 끊긴 흐름을 다시 살립니다.
- `.lock`은 data 브랜치에 커밋하지 않습니다(`data/.gitignore`). `http_state.json`(사이트별 요청 횟수)은 커밋해서 실행이 바뀌어도 시간당 한도가 이어집니다.
- 주간 정리: 수집 실행이 시작될 때(`data` 브랜치가 이미 있을 때) `.github/scripts/squash-data.sh`가 `data/.squashed_at`(마지막 정리 시각)을 보고, 없거나 7일이 지났으면 기록을 현재 파일 그대로 커밋 하나로 합쳐 강제 푸시합니다. 수집이 쉬지 않고 이어져 같은 `concurrency` 그룹의 별도 예약 실행은 대기 중에 취소되기 때문에 수집 안에서 처리합니다.
- 수동 정리: Actions 탭 > "수집" > Run workflow에서 **`force_squash`** 를 체크해 실행하면 날짜와 관계없이 그 실행 시작 때 정리합니다. 같은 `concurrency` 그룹에서는 대기 중인 실행이 새 실행에 밀려 취소되므로, **돌고 있는 수집 실행을 먼저 Cancel한 뒤** `force_squash`로 실행하세요. 강제 푸시는 clone 시점 기준 `--force-with-lease`라 그사이 원격이 바뀌었으면 덮어쓰지 않고 정리 전 상태로 돌아갑니다. 정리 단계가 실패해도 수집은 계속됩니다.
- 이어받기: 수집 루프가 정상으로 끝나고 실행이 60분 이상 돌았을 때만 다음 실행을 부릅니다. 루프가 실패했거나 일찍 끝났으면 부르지 않고 3시간 예약 실행이 다시 시작합니다. 루프 뒤에는 올리지 못한 커밋을 한 번 더 푸시합니다.
- 새 서버로 넘기기: 멜론이 이 실행 시작 뒤로 10분 넘게 연결 오류(시간 초과 등)로만 실패하면 실행 시간과 관계없이 루프를 끝내고 다음 실행을 바로 불러 다른 서버에서 다시 시작합니다(`run_events.json`에 restart로 기록). 최근 60분 안에 3번 넘겼으면 더 넘기지 않고 그 서버에서 계속 시도합니다.
- `data` 브랜치 확인이 접속·인증 오류로 실패하면 새 브랜치를 만들지 않고 그 실행을 멈춥니다(브랜치가 정말 없을 때만 새로 만듭니다).
- 푸시가 연속 6회 실패하면 `[수집 문제] data 브랜치 푸시 연속 실패` 이슈를 한 번 엽니다(같은 제목의 열린 이슈가 있으면 새로 만들지 않음). 해결되면 이슈는 직접 닫습니다.

### 운영 중단과 다시 켜기

- **멈추기**: 저장소의 Actions 탭 > 왼쪽 목록의 **"수집"** > 오른쪽 위 `...` 메뉴 > **Disable workflow**. 예약 실행과 다음 실행 호출이 모두 멈춥니다. 지금 돌고 있는 실행도 바로 멈추려면 그 실행을 열어 **Cancel workflow run**을 누릅니다.
- **다시 켜기**: 같은 곳에서 **Enable workflow**를 누른 뒤, Run workflow로 한 번 실행하면 바로 이어집니다(실행하지 않아도 다음 3시간 예약 시각에 시작).
- 음원사이트가 중단을 요청하면 위 방법으로 바로 멈춥니다.

### 유튜브 주간 순위 입력

유튜브는 자동 수집하지 않습니다. 이 입력은 수집과 별도 그룹(`youtube-input`)이라 수집 실행 중에도 바로 돌며, 푸시가 겹치면 한 번 다시 시도합니다. Actions 탭 > **"youtube-input"**(유튜브 주간 순위 입력) > Run workflow 양식에 시작일(금요일)·종료일(목요일)·`곡=순위`를 쉼표로 적어 실행합니다.

### 사이트가 읽을 데이터 주소

```
https://raw.githubusercontent.com/<계정>/<저장소>/data/latest.json
```

이 주소는 **사이트 설정값 한 곳에서만 정합니다.** 다른 곳에 따로 적지 않습니다.

### 주의

- 공개 저장소에는 비밀값(토큰·스포티파이 키 등)을 **절대 커밋하지 않습니다.** 비밀값은 Secrets로만 넣습니다.
- 참고 캡처 PNG는 `.gitignore`로 빠져 있습니다. 올라가지 않았는지 푸시 전에 확인하세요.
