// 뉴스 RSS 읽기(구글 뉴스·야후·매체 RSS). 워커에는 DOMParser가 없어 문자열로 읽는다.
import { KEYWORD, outletOf } from "./feeds.js";

const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };

export function decode(s) {
  return String(s)
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => {
      if (e[0] === "#") {
        const n = e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
        return Number.isFinite(n) ? String.fromCodePoint(n) : m;
      }
      return ENT[e.toLowerCase()] ?? m;
    })
    .trim();
}

function tag(block, name) {
  const a = block.indexOf(`<${name}`);
  if (a < 0) return null;
  const open = block.indexOf(">", a);
  const close = block.indexOf(`</${name}>`, open);
  if (open < 0 || close < 0) return null;
  return { attrs: block.slice(a + name.length + 1, open), text: block.slice(open + 1, close) };
}

export function parseFeed(xml) {
  const items = [];
  let i = 0;
  for (;;) {
    const a = xml.indexOf("<item>", i);
    if (a < 0) break;
    const b = xml.indexOf("</item>", a);
    if (b < 0) break;
    const block = xml.slice(a + 6, b);
    i = b + 7;
    const title = tag(block, "title");
    const link = tag(block, "link");
    const guid = tag(block, "guid");
    const pub = tag(block, "pubDate");
    const src = tag(block, "source");
    if (!title || !link) continue;
    const m = src && /url="([^"]*)"/.exec(src.attrs);
    items.push({
      guid: decode(guid ? guid.text : link.text),
      title: decode(title.text),
      link: decode(link.text),
      pubDate: pub ? decode(pub.text) : null,
      source: src ? decode(src.text) : "",
      sourceUrl: m ? decode(m[1]) : "",
    });
  }
  return items;
}

// 제목 끝의 " - 매체명"을 뗀다.
export function cleanTitle(title, source) {
  const t = String(title);
  if (source && t.endsWith(` - ${source}`)) return t.slice(0, -(source.length + 3)).trim();
  return t;
}

// 받는 시각 기준 4일 이상 지난 기사(또는 날짜를 모르는 기사)는 후보에서 뺀다 (2026-12-18 결정).
// 첫 업로드 기간(관리자 화면에서 끔)에는 국내 2주, 해외 한 달까지 받는다.
const DAY = 86400000;
export const MAX_AGE_MS = 4 * DAY;

export function maxAge(feed, initial) {
  if (!initial) return MAX_AGE_MS;
  return feed.tab === "kr" ? 14 * DAY : 30 * DAY;
}

export function fresh(date, nowMs, limit = MAX_AGE_MS) {
  const t = Date.parse(date || "");
  return Number.isFinite(t) && nowMs - t < limit;
}

// 야후 RSS 제목 끝의 "(매체명)"을 뗀다.
export function cleanYahoo(title, name) {
  const t = String(title).trim();
  return name && t.endsWith(`(${name})`) ? t.slice(0, -(name.length + 2)).trim() : t;
}

// 고른 매체 + 제목에 그룹 이름이 있고 4일이 안 된 기사만 후보로 만든다.
export function candidates(feed, items, now, limit = MAX_AGE_MS) {
  const out = [];
  for (const it of items) {
    const o = outletOf(feed, it.sourceUrl);
    if (!o) continue;
    const title = feed.kind === "rss" ? (feed.via === "yahoo" ? cleanYahoo(it.title, o.name) : it.title) : cleanTitle(it.title, it.source);
    if (!KEYWORD.test(title)) continue;
    const t = Date.parse(it.pubDate || "");
    if (!Number.isFinite(t) || !fresh(new Date(t).toISOString(), Date.parse(now), limit)) continue;
    out.push({
      id: `${feed.id}:${it.guid}`,
      feed: feed.id,
      tab: feed.tab,
      country: feed.country,
      title,
      outlet: o.name || it.source || o.d,
      domain: o.d,
      link: it.link,
      date: new Date(t).toISOString(),
      translated: o.translated === "mixed" ? "mixed" : !!o.translated,
      seen_at: now,
    });
  }
  return out;
}

// 새 후보를 기존 목록에 합친다. 같은 id는 처음 본 시각을 지킨다. 4일 지난 후보는 지운다. 날짜 최신순, 최대 keep개.
export function merge(old, incoming, nowMs, limit = MAX_AGE_MS, keep = 100) {
  const map = new Map();
  for (const c of old || []) if (fresh(c.date, nowMs, limit)) map.set(c.id, c);
  let changed = false;
  for (const c of incoming) {
    const prev = map.get(c.id);
    if (!prev) { map.set(c.id, c); changed = true; continue; }
    if (prev.title !== c.title || prev.date !== c.date) {
      map.set(c.id, { ...c, seen_at: prev.seen_at });
      changed = true;
    }
  }
  const list = [...map.values()].sort((a, b) => (b.date || "").localeCompare(a.date || "")).slice(0, keep);
  if (list.length !== (old || []).length) changed = true;
  return { list, changed };
}
