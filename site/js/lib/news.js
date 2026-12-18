// 리센느 뉴스: 관리자가 올린 기사 목록(뉴스 워커 /news.json)을 탭별로 나누고 버튼 주소를 만든다.

export const NEWS_TABS = [
  { key: "kr", name: "한국" },
  { key: "jp", name: "일본" },
  { key: "tw", name: "대만" },
  { key: "cn", name: "중국" },
  { key: "us", name: "미국" },
  { key: "sea", name: "동남아" },
];

export function tabItems(doc, tab) {
  const items = doc && Array.isArray(doc.items) ? doc.items : [];
  return items
    .filter((x) => x && x.tab === tab && typeof x.title === "string" && /^https?:\/\//.test(String(x.link || "")))
    .sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));
}

export function tabCounts(doc) {
  const out = {};
  for (const t of NEWS_TABS) out[t.key] = tabItems(doc, t.key).length;
  return out;
}

// 원문 주소가 있으면 구글 번역으로 원문을 열고, 없으면(구글 뉴스 중계 주소) 제목만 번역한다.
export function translateLink(item) {
  if (item.original) {
    return { label: "번역해서 보기", href: `https://translate.google.com/translate?sl=auto&tl=ko&u=${encodeURIComponent(item.link)}` };
  }
  return { label: "제목 번역", href: `https://translate.google.com/?sl=auto&tl=ko&op=translate&text=${encodeURIComponent(item.title)}` };
}

// "2026.12.16 12:54" (한국 시각)
export function newsDate(iso) {
  const t = Date.parse(iso || "");
  if (!Number.isFinite(t)) return "";
  const d = new Date(t + 9 * 3600000);
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}.${p(d.getUTCMonth() + 1)}.${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}`;
}
