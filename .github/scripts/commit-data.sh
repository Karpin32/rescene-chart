#!/usr/bin/env bash
# 구간 처리가 끝날 때마다 data/ 를 data 브랜치에 커밋·푸시한다.
# 실패해도 종료 코드 1만 돌려주며, 수집 루프는 계속 돈다.
set -u

cd data || exit 1

# 실행 중 잠금 파일은 커밋하지 않는다.
if [ ! -f .gitignore ]; then
  printf '.lock\n' > .gitignore
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

git add -A
if git diff --cached --quiet; then
  echo "바뀐 내용이 없습니다."
  exit 0
fi

NOW="$(TZ=Asia/Seoul date '+%Y-%m-%dT%H:%M')"
git commit -q -m "data: ${NOW} [skip ci]" || exit 1

if git push -q origin HEAD:data; then
  exit 0
fi
echo "푸시 실패: 원격 변경을 가져와 다시 시도합니다."
git pull -q --rebase origin data || true
if git push -q origin HEAD:data; then
  exit 0
fi
echo "푸시 실패: 이번 구간 커밋은 다음 구간에 함께 올립니다."
exit 1
