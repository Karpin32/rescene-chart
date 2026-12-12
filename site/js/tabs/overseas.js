// 해외차트 탭: 나라별 애플뮤직·아이튠즈 순위. 위에는 리센느 곡 순위 요약, 아래에는 고른 나라의 순위표.
// 수집기가 매시 20분에 받는다(애플 공식 공개 피드). 이 화면은 1분마다 다시 읽는다.
import { albumImg, renderTable } from "../ui.js";
import { SOURCES, stamp, summaryRows, chartedCount, chartRows, chartPath, unavailable } from "../lib/overseas.js";

const SUMMARY = "overseas/summary.json";
const REFRESH_MS = 60000;

let ctx = null;
let timer = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function rankCell(cell) {
  if (cell && cell.state === "na") return el("span", "os-none", "서비스 없음");
  if (!cell || cell.state === "none") return el("span", "os-none", "-");
  if (cell.state === "out") return el("span", "os-none", "차트 밖");
  const box = el("div", "os-ranks");
  for (const it of cell.items) {
    const line = el("div", "os-rank");
    line.append(el("strong", null, `${it.rank}위`), el("span", "os-song", it.title));
    box.append(line);
  }
  return box;
}

const SUMMARY_COLUMNS = [
  { label: "나라", cls: "c-country", render: (r) => r.name },
  ...SOURCES.map((s) => ({ label: s.name, cls: "c-os", render: (r) => rankCell(r.cells[s.key]) })),
];

const CHART_COLUMNS = [
  { label: "순위", cls: "c-rank", render: (r) => r.rank },
  { label: "", cls: "c-art", render: (r) => albumImg(r.art, r.title) },
  {
    label: "곡명 / 가수",
    cls: "c-song",
    render: (r) => {
      const d = el("div", "song");
      d.append(el("div", "song-title", r.title), el("div", "song-artist", r.artist));
      return d;
    },
  },
];

export function mount(el0, store) {
  el0.replaceChildren();
  const h1 = el("h1", null, "해외차트");

  const sum = el("section", "card os-card");
  const shead = el("div", "card-head");
  const counts = el("span", "basis");
  shead.append(el("h2", null, "리센느 나라별 순위"), counts);
  const sumBox = el("div", "table-wrap");
  const note = el("p", "os-note", "애플뮤직 = 나라별 애플뮤직 인기곡, 아이튠즈 = 나라별 아이튠즈 다운로드 판매 순위. 매시 20분에 확인합니다.");
  sum.append(shead, sumBox, note);

  const chart = el("section", "card os-card");
  const chead = el("div", "card-head");
  const cbasis = el("span", "basis");
  chead.append(el("h2", null, "나라별 순위표"), cbasis);
  const srcBar = el("div", "os-bar");
  const ccBar = el("div", "os-bar");
  const chartBox = el("div", "table-wrap");
  chart.append(chead, srcBar, ccBar, chartBox);

  el0.append(h1, sum, chart);
  ctx = { store, root: el0, counts, sumBox, cbasis, srcBar, ccBar, chartBox, source: "apple", code: "jp", summary: null };

  for (const s of SOURCES) {
    const b = el("button", "chip", s.name);
    b.type = "button";
    b.dataset.key = s.key;
    b.addEventListener("click", () => { ctx.source = s.key; paintBars(); loadChart(); });
    srcBar.append(b);
  }
  if (timer) clearInterval(timer);
  timer = setInterval(() => {
    if (!ctx || !ctx.root.contains(chartBox)) { clearInterval(timer); timer = null; return; }
    refresh();
  }, REFRESH_MS);
  refresh();
}

export function update() {} // 해외차트 파일은 version.json으로 추적하지 않아 스스로 다시 읽는다

async function refresh() {
  const c = ctx;
  const doc = await c.store.load(SUMMARY, { refresh: true });
  if (c !== ctx) return;
  c.summary = doc;
  paintSummary();
  paintBars();
  loadChart();
}

function paintSummary() {
  const c = ctx;
  const rows = summaryRows(c.summary);
  if (!rows.length) {
    c.counts.textContent = "";
    c.sumBox.replaceChildren(el("p", "placeholder", "아직 받은 데이터가 없습니다 (매시 20분에 받습니다)"));
    return;
  }
  c.counts.textContent = SOURCES.map((s) => `${s.name} ${chartedCount(rows, s.key)}개국`).join(" · ");
  renderTable(c.sumBox, SUMMARY_COLUMNS, rows, {
    key: (r) => r.code,
    rowClass: (r) => (SOURCES.some((s) => r.cells[s.key].state === "in") ? "row-rescene" : ""),
  });
}

function paintBars() {
  const c = ctx;
  for (const b of c.srcBar.children) b.setAttribute("aria-pressed", String(b.dataset.key === c.source));
  const countries = (c.summary && Array.isArray(c.summary.countries)) ? c.summary.countries : [];
  const have = (c.summary && c.summary.sources && c.summary.sources[c.source]) || {};
  if (c.ccBar.dataset.list !== countries.map((x) => x.code).join(",")) {
    c.ccBar.replaceChildren();
    c.ccBar.dataset.list = countries.map((x) => x.code).join(",");
    for (const x of countries) {
      const b = el("button", "chip", x.name);
      b.type = "button";
      b.dataset.key = x.code;
      b.addEventListener("click", () => { ctx.code = x.code; paintBars(); loadChart(); });
      c.ccBar.append(b);
    }
  }
  for (const b of c.ccBar.children) {
    b.setAttribute("aria-pressed", String(b.dataset.key === c.code));
    b.classList.toggle("os-missing", !have[b.dataset.key]);
  }
}

async function loadChart() {
  const c = ctx;
  const want = chartPath(c.source, c.code);
  c.want = want;
  const doc = await c.store.load(want, { refresh: true });
  if (c !== ctx || c.want !== want) return; // 그 사이 다른 나라를 골랐다
  if (!doc) {
    c.cbasis.textContent = "";
    const na = unavailable(c.summary, c.source, c.code);
    c.chartBox.replaceChildren(el("p", "placeholder", na ? "이 나라에는 이 서비스가 없습니다" : "아직 받지 못한 나라입니다"));
    return;
  }
  const name = (SOURCES.find((s) => s.key === c.source) || {}).name || "";
  c.cbasis.textContent = `${doc.name || ""} ${name} · 애플 기준 ${stamp(doc.feed_updated)} · 받은 시각 ${stamp(doc.fetched_at)}`;
  renderTable(c.chartBox, CHART_COLUMNS, chartRows(doc), {
    key: (r) => r.key,
    rowClass: (r) => (r.rescene ? "row-rescene" : ""),
  });
}
