// 뉴스 후보를 받는 구글 뉴스 검색 RSS 목록과 나라별로 고른 매체.
// 매체 목록은 2026-12-18 사용자와 정한 것이다(조사: reports/리센느 국가별 연예 언론사.md).
// translated: 한국 기사를 번역·재구성해 싣는 매체 → 사이트에 "(한국기사 번역)" 표시.

export const TABS = [
  { key: "kr", name: "한국" },
  { key: "jp", name: "일본" },
  { key: "tw", name: "대만" },
  { key: "cn", name: "중국" },
  { key: "us", name: "미국" },
  { key: "sea", name: "동남아" },
];

export const FEEDS = [
  { id: "kr", tab: "kr", country: "한국", q: "리센느", hl: "ko", gl: "KR", ceid: "KR:ko",
    outlets: [{ d: "newsis.com" }, { d: "isplus.com" }, { d: "xportsnews.com" }, { d: "wikitree.co.kr" }, { d: "news1.kr" }] },
  { id: "jp", tab: "jp", country: "일본", q: "RESCENE OR リセンヌ", hl: "ja", gl: "JP", ceid: "JP:ja",
    outlets: [{ d: "kstyle.com", translated: true }, { d: "oricon.co.jp" }, { d: "mdpr.jp" }, { d: "wowkorea.jp" }] },
  { id: "tw", tab: "tw", country: "대만", q: "RESCENE", hl: "zh-TW", gl: "TW", ceid: "TW:zh-Hant",
    outlets: [{ d: "ettoday.net" }, { d: "setn.com" }, { d: "koreastardaily.com" }, { d: "ltn.com.tw" }] },
  { id: "cn", tab: "cn", country: "중국", q: "RESCENE", hl: "zh-CN", gl: "CN", ceid: "CN:zh-Hans",
    outlets: [{ d: "yule.com.cn" }, { d: "sina.com.cn" }, { d: "sina.cn" }, { d: "qq.com" }] },
  { id: "us", tab: "us", country: "미국", q: "RESCENE", hl: "en-US", gl: "US", ceid: "US:en",
    outlets: [{ d: "soompi.com" }, { d: "allkpop.com" }, { d: "koreaboo.com" }, { d: "complex.com" }] },
  { id: "id", tab: "sea", country: "인도네시아", q: "RESCENE", hl: "id", gl: "ID", ceid: "ID:id",
    outlets: [{ d: "idntimes.com" }, { d: "detik.com" }] },
  { id: "vn", tab: "sea", country: "베트남", q: "RESCENE", hl: "vi", gl: "VN", ceid: "VN:vi",
    outlets: [{ d: "saostar.vn" }, { d: "kenh14.vn" }, { d: "tuoitre.vn" }] },
  { id: "th", tab: "sea", country: "태국", q: "RESCENE", hl: "th", gl: "TH", ceid: "TH:th",
    outlets: [{ d: "korseries.com" }, { d: "hallyukstar.com" }, { d: "pptvhd36.com" }] },
  { id: "my", tab: "sea", country: "말레이시아", q: "RESCENE", hl: "en-MY", gl: "MY", ceid: "MY:en",
    outlets: [{ d: "hype.my", translated: true }] },
];

// 제목에 그룹 이름이 있는 기사만 후보로 둔다(검색어가 본문에만 걸린 무관한 기사를 거른다).
export const KEYWORD = /rescene|리센느|リセンヌ|リセーヌ/i;

export function feedUrl(f) {
  const p = new URLSearchParams({ q: f.q, hl: f.hl, gl: f.gl, ceid: f.ceid });
  return `https://news.google.com/rss/search?${p}`;
}

// 주소의 호스트가 고른 매체 도메인(또는 그 하위 도메인)이면 그 매체 설정을 돌려준다.
export function outletOf(f, url) {
  let host;
  try { host = new URL(url).hostname.toLowerCase(); } catch { return null; }
  return f.outlets.find((o) => host === o.d || host.endsWith("." + o.d)) || null;
}

// 10분마다 실행되고, 한 번에 2개씩 돌아가며 받는다(무료 요금제 CPU 10ms 한도 때문).
export function feedsForSlot(t, per = 2) {
  const slot = Math.floor(t / 600000);
  const out = [];
  for (let i = 0; i < per; i++) out.push(FEEDS[(slot * per + i) % FEEDS.length]);
  return out;
}
