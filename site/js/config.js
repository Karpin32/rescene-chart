// 데이터 주소와 확인 간격.
const local = ["localhost", "127.0.0.1"].includes(globalThis.location?.hostname);

export const DATA_BASE = local
  ? "/data/"
  : "https://raw.githubusercontent.com/Karpin32/rescene-chart/data/";
export const DEFAULT_POLL_MS = 5000;
export const RAW_POLL_MS = 30000; // 깃허브 raw는 캐시가 길어 30초로 확인
