#!/usr/bin/env bash
# data 브랜치 기록을 현재 파일 그대로 커밋 하나로 합쳐 강제 푸시한다.
# data/ 에 .squashed_at(마지막 정리 시각, UTC epoch 초)이 7일 안이면 건너뛴다.
# FORCE=1 이면 날짜와 관계없이 정리한다(수동 실행용).
set -eu

cd data
NOW="$(date -u +%s)"

if [ "${FORCE:-}" != "1" ] && [ -f .squashed_at ]; then
  LAST="$(tr -dc '0-9' < .squashed_at)"
  if [ -n "$LAST" ] && [ $((NOW - LAST)) -lt 604800 ]; then
    echo "마지막 정리가 7일 안이라 건너뜁니다."
    exit 0
  fi
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

git checkout -q --orphan tmp
printf '%s\n' "$NOW" > .squashed_at
git add -A
git commit -q -m "data: 주간 정리 [skip ci]"
git branch -D data
git branch -m data
git push -q -f origin data
echo "주간 정리를 마쳤습니다."
