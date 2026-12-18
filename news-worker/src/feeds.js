// 뉴스 후보를 받는 RSS 목록과 나라별로 고른 매체.
// 매체 목록은 2026-12-18 사용자와 정한 것이다(조사: reports/리센느 국가별 연예 언론사.md).
// translated: true = 한국 기사를 번역해 싣는 매체 → "한국기사 번역" 표시
//             "mixed" = 직접 쓴 기사와 번역 기사가 섞인 매체 → "번역 기사 포함" 표시 (2026-12-18 사용자 결정)
//
// kind "google": 구글 뉴스 검색 RSS. 구글이 클라우드플레어 서버 요청을 막아(503 "automated queries") 2026-12-18부터 쉰다(paused).
//   차단을 돌아가지 않는다. 다른 받는 방법을 정하면 바꾼다.
// kind "rss": 매체가 직접 내는 RSS, 또는 야후 재팬 뉴스의 매체별 RSS(via "yahoo").
//   야후 RSS는 "個人利用にのみ" 조건이 있어 구글 때처럼 후보는 관리자만 보고, 사이트에는 관리자가 고른 기사만 올린다.

export const TABS = [
  { key: "kr", name: "한국" },
  { key: "jp", name: "일본" },
  { key: "tw", name: "대만" },
  { key: "cn", name: "중국" },
  { key: "us", name: "미국" },
  { key: "sea", name: "동남아" },
];

const yahoo = (media) => `https://news.yahoo.co.jp/rss/media/${media}/all.xml`;

export const FEEDS = [
  { id: "jp-kstyle", tab: "jp", country: "일본", kind: "rss", via: "yahoo", url: yahoo("kstylens"), outlet: { d: "kstyle.com", name: "Kstyle", translated: true } },
  { id: "jp-oricon", tab: "jp", country: "일본", kind: "rss", via: "yahoo", url: yahoo("oric"), outlet: { d: "oricon.co.jp", name: "オリコン" } },
  { id: "jp-mdpr", tab: "jp", country: "일본", kind: "rss", via: "yahoo", url: yahoo("mdpr"), outlet: { d: "mdpr.jp", name: "モデルプレス" } },
  { id: "jp-danmee", tab: "jp", country: "일본", kind: "rss", url: "https://danmee.jp/feed/", outlet: { d: "danmee.jp", name: "Danmee", translated: "mixed" } },
  { id: "jp-korepo", tab: "jp", country: "일본", kind: "rss", url: "https://korepo.com/feed/", outlet: { d: "korepo.com", name: "KOREPO", translated: "mixed" } },
  { id: "kr", kind: "google", paused: true, tab: "kr", country: "한국", q: "리센느", hl: "ko", gl: "KR", ceid: "KR:ko",
    outlets: [{ d: "newsis.com" }, { d: "isplus.com" }, { d: "xportsnews.com" }, { d: "wikitree.co.kr" }, { d: "news1.kr" }] },
  { id: "tw", kind: "google", paused: true, tab: "tw", country: "대만", q: "RESCENE", hl: "zh-TW", gl: "TW", ceid: "TW:zh-Hant",
    outlets: [{ d: "ettoday.net" }, { d: "setn.com" }, { d: "koreastardaily.com" }, { d: "ltn.com.tw" }] },
  { id: "cn", kind: "google", paused: true, tab: "cn", country: "중국", q: "RESCENE", hl: "zh-CN", gl: "CN", ceid: "CN:zh-Hans",
    outlets: [{ d: "yule.com.cn" }, { d: "sina.com.cn" }, { d: "sina.cn" }, { d: "qq.com" }] },
  { id: "us", kind: "google", paused: true, tab: "us", country: "미국", q: "RESCENE", hl: "en-US", gl: "US", ceid: "US:en",
    outlets: [{ d: "soompi.com" }, { d: "allkpop.com" }, { d: "koreaboo.com" }, { d: "complex.com" }] },
  { id: "id", kind: "google", paused: true, tab: "sea", country: "인도네시아", q: "RESCENE", hl: "id", gl: "ID", ceid: "ID:id",
    outlets: [{ d: "idntimes.com" }, { d: "detik.com" }] },
  { id: "vn", kind: "google", paused: true, tab: "sea", country: "베트남", q: "RESCENE", hl: "vi", gl: "VN", ceid: "VN:vi",
    outlets: [{ d: "saostar.vn" }, { d: "kenh14.vn" }, { d: "tuoitre.vn" }] },
  { id: "th", kind: "google", paused: true, tab: "sea", country: "태국", q: "RESCENE", hl: "th", gl: "TH", ceid: "TH:th",
    outlets: [{ d: "korseries.com" }, { d: "hallyukstar.com" }, { d: "pptvhd36.com" }] },
  { id: "my", kind: "google", paused: true, tab: "sea", country: "말레이시아", q: "RESCENE", hl: "en-MY", gl: "MY", ceid: "MY:en",
    outlets: [{ d: "hype.my", translated: true }] },
];

// 제목에 그룹 이름이 있는 기사만 후보로 둔다(검색어가 본문에만 걸린 무관한 기사를 거른다).
export const KEYWORD = /rescene|리센느|リセンヌ|リセーヌ/i;

export function feedUrl(f) {
  if (f.kind === "rss") return f.url;
  const p = new URLSearchParams({ q: f.q, hl: f.hl, gl: f.gl, ceid: f.ceid });
  return `https://news.google.com/rss/search?${p}`;
}

// 주소의 호스트가 고른 매체 도메인(또는 그 하위 도메인)이면 그 매체 설정을 돌려준다.
export function outletOf(f, url) {
  if (f.kind === "rss") return f.outlet;
  let host;
  try { host = new URL(url).hostname.toLowerCase(); } catch { return null; }
  return f.outlets.find((o) => host === o.d || host.endsWith("." + o.d)) || null;
}

// 10분마다 실행되고, 한 번에 2개씩 돌아가며 받는다(무료 요금제 CPU 10ms 한도 때문).
export const ACTIVE = FEEDS.filter((f) => !f.paused);

export function feedsForSlot(t, per = 2, list = ACTIVE) {
  const slot = Math.floor(t / 600000);
  const out = [];
  for (let i = 0; i < Math.min(per, list.length); i++) out.push(list[(slot * per + i) % list.length]);
  return out;
}
