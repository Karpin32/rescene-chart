#!/usr/bin/env bash
# 구간 처리가 끝날 때마다 data/ 를 data 브랜치에 커밋·푸시한다.
# 실패해도 종료 코드 1만 돌려주며, 수집 루프는 계속 돈다.
# 연속 푸시 실패 횟수는 data 밖 파일(러너 임시 폴더)에 세고, 6회 연속이면 이슈를 한 번 연다.
set -u

FAIL_FILE="${PUSH_FAIL_FILE:-${RUNNER_TEMP:-/tmp}/push-fail-count}"
ALERT_AT=6
ALERT_TITLE="[수집 문제] data 브랜치 푸시 연속 실패"
ALERT_BODY="data 브랜치 푸시가 연속 ${ALERT_AT}회 실패했습니다. 수집은 계속되며, 올리지 못한 커밋은 쌓여 있다가 푸시가 되면 함께 올라갑니다. Actions의 \"수집\" 실행 로그를 확인하세요."

open_alert() {
  if [ -z "${GITHUB_REPOSITORY:-}" ] || ! command -v gh > /dev/null 2>&1; then
    echo "알림을 열 수 없습니다(gh 또는 저장소 정보 없음)."
    return 0
  fi
  export GH_TOKEN="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
  titles="$(gh issue list --repo "$GITHUB_REPOSITORY" --state open --limit 100 --json title --jq '.[].title' 2>/dev/null)" || titles=""
  if printf '%s\n' "$titles" | grep -Fxq "$ALERT_TITLE"; then
    echo "같은 제목의 열린 이슈가 있어 새로 만들지 않습니다."
    return 0
  fi
  if gh issue create --repo "$GITHUB_REPOSITORY" --title "$ALERT_TITLE" --body "$ALERT_BODY" > /dev/null 2>&1; then
    echo "푸시 연속 실패 알림을 열었습니다."
  else
    echo "푸시 연속 실패 알림을 열지 못했습니다."
  fi
}

push_ok() {
  rm -f "$FAIL_FILE"
  exit 0
}

push_failed() {
  n=""
  if [ -f "$FAIL_FILE" ]; then
    n="$(tr -dc '0-9' < "$FAIL_FILE")"
  fi
  n=$(( ${n:-0} + 1 ))
  printf '%s\n' "$n" > "$FAIL_FILE"
  echo "푸시 실패(연속 ${n}회): 이번 구간 커밋은 다음 구간에 함께 올립니다."
  if [ "$n" -eq "$ALERT_AT" ]; then
    open_alert
  fi
  exit 1
}

cd data || exit 1

# 실행 중 잠금 파일과, 쓰는 도중의 임시 파일(먼저 올리기가 수집과 동시에 돌 때)은 커밋하지 않는다.
if [ ! -f .gitignore ]; then
  printf '.lock\n' > .gitignore
fi
grep -qxF '*.tmp' .gitignore || printf '*.tmp\n' >> .gitignore

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

git add -A
if git diff --cached --quiet; then
  # 새 변경이 없어도 앞서 올리지 못한 커밋이 있으면 푸시한다 (마지막 재시도 단계용).
  HEAD_SHA="$(git rev-parse -q --verify HEAD 2>/dev/null)" || HEAD_SHA=""
  REMOTE_SHA="$(git rev-parse -q --verify refs/remotes/origin/data 2>/dev/null)" || REMOTE_SHA=""
  if [ -z "$HEAD_SHA" ] || [ "$HEAD_SHA" = "$REMOTE_SHA" ]; then
    echo "바뀐 내용이 없습니다."
    exit 0
  fi
  echo "새 변경은 없지만 아직 올리지 못한 커밋을 올립니다."
else
  # 반영 기록(log/reflect.json): 이번 커밋에 어느 시각 데이터가 들어가는지 남긴다. 실패해도 커밋은 한다.
  if (cd .. && python -m collector.reflect --data data); then
    git add -A
  else
    echo "반영 기록을 남기지 못했습니다(커밋은 계속)."
  fi
  NOW="$(TZ=Asia/Seoul date '+%Y-%m-%dT%H:%M')"
  git commit -q -m "data: ${NOW} [skip ci]" || exit 1
fi

if git push -q origin HEAD:data; then
  push_ok
fi
echo "푸시 실패: 원격 변경을 가져와 다시 시도합니다."
if ! git pull -q --rebase origin data; then
  # 충돌 등으로 리베이스가 멈췄으면 되돌려 다음 구간에 다시 시도한다.
  git rebase --abort > /dev/null 2>&1 || true
fi
if git push -q origin HEAD:data; then
  push_ok
fi
push_failed
