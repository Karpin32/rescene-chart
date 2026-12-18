// 올리기·내리기·숨기기. 저장 형식:
//   cand:<feed>  후보 목록 (비공개, 관리자만 봄)
//   pub          올린 기사 {updated_at, items:[...]} (공개 /news.json)
//   hidden       숨긴 후보 id 목록

export const PUB_MAX = 300;
export const HIDDEN_MAX = 1000;

// 원문 주소: http(s)이고 그 후보 매체 도메인(또는 하위 도메인)이어야 한다. 빈 값이면 null.
export function checkOriginal(url, domain) {
  const s = String(url ?? "").trim();
  if (!s) return { ok: true, url: null };
  let u;
  try { u = new URL(s); } catch { return { ok: false, error: "주소 형식이 아닙니다" }; }
  if (u.protocol !== "https:" && u.protocol !== "http:") return { ok: false, error: "http(s) 주소만 됩니다" };
  const host = u.hostname.toLowerCase();
  if (host !== domain && !host.endsWith("." + domain)) {
    return { ok: false, error: `${domain} 주소가 아닙니다` };
  }
  return { ok: true, url: u.toString() };
}

// translated: 관리자가 기사를 읽고 "번역 기사"에 체크했는지(2026-12-18 사용자 결정: 기사마다 관리자가 정한다).
export function toPublished(c, original, now, translated = false) {
  return {
    id: c.id,
    tab: c.tab,
    country: c.country,
    title: c.title,
    outlet: c.outlet,
    date: c.date,
    link: original || c.link,
    original: !!original,
    translated: translated === true,
    published_at: now,
  };
}

export function addPublished(pub, item) {
  const items = (pub?.items || []).filter((x) => x.id !== item.id);
  items.push(item);
  items.sort((a, b) => (b.date || "").localeCompare(a.date || ""));
  return { updated_at: item.published_at, items: items.slice(0, PUB_MAX) };
}

// 올린 뒤에도 번역 표시를 바꿀 수 있게
export function setTranslated(pub, id, on, now) {
  const items = (pub?.items || []).map((x) => (x.id === id ? { ...x, translated: !!on } : x));
  return { updated_at: now, items };
}

export function removePublished(pub, id, now) {
  const items = (pub?.items || []).filter((x) => x.id !== id);
  return { updated_at: now, items };
}

export function toggleHidden(hidden, id, on) {
  const set = new Set(hidden || []);
  if (on) set.add(id); else set.delete(id);
  return [...set].slice(-HIDDEN_MAX);
}
