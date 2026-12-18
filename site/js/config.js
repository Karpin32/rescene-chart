// 데이터 주소와 확인 간격.
const local = ["localhost", "127.0.0.1"].includes(globalThis.location?.hostname);

export const DATA_BASE = local
  ? "/data/"
  : "https://raw.githubusercontent.com/Karpin32/rescene-chart/data/";
// 리센느 뉴스: 관리자가 올린 기사 목록 (클라우드플레어 뉴스 워커)
export const NEWS_URL = "https://rescene-news.manutd-lineup-overlay.workers.dev/news.json";
export const DEFAULT_POLL_MS = 5000;
export const RAW_POLL_MS = 30000; // 깃허브 raw는 캐시가 길어 30초로 확인
