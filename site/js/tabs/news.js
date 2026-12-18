// 리센느 뉴스 탭: 관리자가 골라 올린 나라별 기사. 기사 본문은 싣지 않고 원제목·매체·날짜·원문 링크만 보여준다.
// 목록은 뉴스 워커(/news.json)에서 받고, 이 화면은 2분마다 다시 읽는다.
import { NEWS_URL } from "../config.js";
import { NEWS_TABS, newsDate, tabCounts, tabItems, translateLink } from "../lib/news.js";

const REFRESH_MS = 120000;
let ctx = null;
let timer = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function link(text, href, cls) {
  const a = el("a", cls, text);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

export function mount(root) {
  root.replaceChildren();
  const card = el("section", "card news-card");
  const head = el("div", "card-head");
  head.append(el("h2", null, "리센느 뉴스"));
  const bar = el("div", "os-bar");
  const list = el("div", "news-list");
  const note = el("p", "os-note", "기사 본문은 각 언론사 사이트에서 볼 수 있습니다. 「한국기사 번역」은 한국 언론 기사를 그 나라 말로 옮겨 싣는 매체, 「번역 기사 포함」은 직접 쓴 기사와 번역 기사를 함께 싣는 매체입니다.");
  card.append(head, bar, list, note);
  root.append(el("h1", null, "리센느 뉴스"), card);
  ctx = { root, bar, list, tab: "kr", doc: null, failed: false };
  for (const t of NEWS_TABS) {
    const b = el("button", "chip", t.name);
    b.type = "button";
    b.dataset.key = t.key;
    b.addEventListener("click", () => { ctx.tab = t.key; paint(); });
    bar.append(b);
  }
  paint();
  if (timer) clearInterval(timer);
  timer = setInterval(() => {
    if (!ctx || !ctx.root.contains(list)) { clearInterval(timer); timer = null; return; }
    refresh();
  }, REFRESH_MS);
  refresh();
}

export function update() {} // 뉴스는 수집 데이터와 따로 받는다

async function refresh() {
  const c = ctx;
  try {
    const r = await fetch(NEWS_URL, { cache: "no-cache" });
    if (!r.ok) throw new Error(String(r.status));
    const doc = await r.json();
    if (c !== ctx) return;
    c.doc = doc;
    c.failed = false;
  } catch (e) {
    console.warn("뉴스 받기 실패", e);
    if (c !== ctx) return;
    c.failed = !c.doc;
  }
  paint();
}

function paint() {
  const c = ctx;
  const counts = tabCounts(c.doc);
  for (const b of c.bar.children) {
    const t = NEWS_TABS.find((x) => x.key === b.dataset.key);
    b.textContent = counts[t.key] ? `${t.name} ${counts[t.key]}` : t.name;
    b.setAttribute("aria-pressed", String(t.key === c.tab));
  }
  if (!c.doc) {
    c.list.replaceChildren(el("p", "placeholder", c.failed ? "뉴스를 불러오지 못했습니다" : "불러오는 중…"));
    return;
  }
  const items = tabItems(c.doc, c.tab);
  if (!items.length) {
    c.list.replaceChildren(el("p", "placeholder", "아직 올라온 기사가 없습니다"));
    return;
  }
  const ul = el("ul", "news-items");
  for (const it of items) {
    const li = el("li", "news-item");
    li.append(link(it.title, it.link, "news-title"));
    const meta = el("div", "news-meta");
    meta.append(el("span", "news-outlet", it.outlet || ""));
    if (it.translated) meta.append(el("span", "news-tr", it.translated === "mixed" ? "번역 기사 포함" : "한국기사 번역"));
    if (c.tab === "sea" && it.country) meta.append(el("span", "news-country", it.country));
    const d = newsDate(it.date);
    if (d) meta.append(el("span", "news-date", d));
    const btns = el("div", "news-btns");
    btns.append(link("원문 보기", it.link, "chip"));
    if (it.tab !== "kr") {
      const tr = translateLink(it);
      btns.append(link(tr.label, tr.href, "chip"));
    }
    li.append(meta, btns);
    ul.append(li);
  }
  c.list.replaceChildren(ul);
}
