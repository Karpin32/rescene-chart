// 확인 결과를 비교하는 순수 함수.

// 해시가 달라졌거나 새로 생긴 경로 목록. prev가 없으면 모든 경로.
export function changedFiles(prevVersion, nextVersion) {
  const next = (nextVersion && nextVersion.files) || {};
  const prev = (prevVersion && prevVersion.files) || {};
  return Object.keys(next).filter((p) => prev[p] !== next[p]);
}

// 수집기가 알린 간격이 기본보다 길면 따른다. 더 짧게는 줄이지 않는다.
export function nextDelay(version, base) {
  const ms = version && version.poll_ms;
  return typeof ms === "number" && Number.isFinite(ms) && ms >= base ? ms : base;
}
