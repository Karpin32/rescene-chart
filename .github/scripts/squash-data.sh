#!/usr/bin/env bash
# data 브랜치 기록을 현재 파일 그대로 커밋 하나로 합쳐 강제 푸시한다.
# data/ 에 .squashed_at(마지막 정리 시각, UTC epoch 초)이 7일 안이면 건너뛴다.
# FORCE=1 이면 날짜와 관계없이 정리한다(collect.yml 수동 실행의 force_squash).
# 강제 푸시는 clone 시점 sha 기준 --force-with-lease라, 그사이 원격이 바뀌었으면 덮어쓰지 않는다.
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

BASE="$(git rev-parse HEAD)"  # clone 시점 sha

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

git checkout -q --orphan tmp
printf '%s\n' "$NOW" > .squashed_at
git add -A
git commit -q -m "data: 주간 정리 [skip ci]"
git branch -D data
git branch -m data
if ! git push -q --force-with-lease="data:${BASE}" origin data; then
  echo "정리 푸시 실패(원격이 clone 뒤 바뀌었거나 접속 실패). 정리 전 상태로 되돌립니다."
  git reset -q --hard "$BASE"
  exit 1
fi
echo "주간 정리를 마쳤습니다."
