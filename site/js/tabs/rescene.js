// 리센느 탭: 플랫폼 진입 현황, 곡 × 플랫폼 순위표, 곡 상세 패널.
import { renderTable, lineChart, albumImg } from "../ui.js";
import { fiveHour, fiveDates } from "../lib/melonview.js";
import { num, rankChange, kstParts, basis } from "../lib/format.js";
import { PLATFORM_COLUMNS, entryCount, trend, peakAndStreak, neighborGap, recentMonths } from "../lib/songstats.js";

const two = (n) => String(n).padStart(2, "0");
const HOUR = 3600000;

const CHART_LABELS = {
  melon_top100: "멜론 TOP100",
  melon_realtime: "멜론 실시간",
  melon_hot100_d100: "멜론 HOT100",
  genie_realtime: "지니 실시간",
  bugs_realtime: "벅스 실시간",
  bugs_daily: "벅스 일간",
  flo_24h: "플로 24시간",
  vibe_today: "바이브",
  apple_kr: "애플뮤직",
  spotify_kr_daily: "스포티파이",
  youtube_kr_weekly: "유튜브",
  melon_daily: "멜론 일간",
  genie_daily: "지니 일간",
};
const CHART_ORDER = Object.keys(CHART_LABELS);
const PERIODS = [[1, "24시간"], [7, "7일"], [30, "30일"]];

let ctx = null; // 마운트마다 새로 만든다

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const songPath = (key, ym) => `songs/${encodeURIComponent(key)}/${ym}.json`;

// ---- 표 ----

function cellOf(platforms, key, k) {
  const c = platforms && platforms[key] ? platforms[key][k] : null;
  return c && typeof c.rank === "number" ? c : null;
}

function platformRows(store) {
  const latest = store.get("latest.json");
  if (!latest || !latest.platforms) return [];
  const keys = Object.keys(latest.platforms);
  const rows = keys.map((key, i) => {
    const cells = latest.platforms[key] || {};
    const entered = PLATFORM_COLUMNS.some(([rt, d]) => cellOf(latest.platforms, key, rt) || (d && cellOf(latest.platforms, key, d)));
    const melon = cellOf(latest.platforms, key, "melon_top100");
    const title = (latest.songs && latest.songs[key] && latest.songs[key].title) || key;
    return { key, title, cells, entered, melon: melon ? melon.rank : Infinity, i };
  });
  rows.sort((a, b) => (b.entered - a.entered) || (a.melon - b.melon) || (a.i - b.i));
  return rows;
}

function titles(store) {
  const latest = store.get("latest.json");
  const out = {};
  if (latest && latest.songs) for (const [k, v] of Object.entries(latest.songs)) out[k] = (v && v.title) || k;
  return out;
}

// 한 차트의 순위 칸: 순위와 변동(같으면 생략), 없으면 "-".
function platformCell(row, chartKey) {
  const box = el("div", "pcell");
  const main = row.cells[chartKey];
  if (main && typeof main.rank === "number") {
    const top = el("div", "pcell-main");
    top.append(el("span", "pcell-rank", String(main.rank)));
    if (main.rank_change != null) {
      const c = rankChange(main.rank_change, false);
      if (c.dir !== "same") top.append(el("span", "chg " + c.dir, c.text));
    }
    box.append(top);
  } else {
    box.append(el("div", "pcell-main pcell-none", "-"));
  }
  return box;
}

// 차트가 하나뿐인 곳의 종류(차트 이름 아래 줄에 적는다).
const SINGLE_KIND = {
  flo_24h: "24시간",
  vibe_today: "일간",
  spotify_kr_daily: "일간",
  apple_kr: "일간",
  youtube_kr_weekly: "주간",
};

// 차트 이름 옆 로고(site/img/logos/). 각 서비스의 상표이며 이 사이트는 제휴 관계가 아니다.
const LOGO = {
  melon_top100: "melon",
  genie_realtime: "genie",
  bugs_realtime: "bugs",
  flo_24h: "flo",
  vibe_today: "vibe",
  spotify_kr_daily: "spotify",
  apple_kr: "apple",
  youtube_kr_weekly: "youtube",
};

// 차트 이름 아래 줄에 종류를 적는다. 실시간·일간이 다 있는 곳은 "실시간 | 일간" 두 열.
function platformColumns([rt, daily, label]) {
  const g = { group: label, groupIcon: LOGO[rt] ? `img/logos/${LOGO[rt]}.png` : null };
  if (!daily) return [{ ...g, label: SINGLE_KIND[rt] || "", cls: "c-plat", render: (r) => platformCell(r, rt) }];
  return [
    { ...g, label: "실시간", cls: "c-plat", render: (r) => platformCell(r, rt) },
    { ...g, label: "일간", cls: "c-plat c-daily", render: (r) => platformCell(r, daily) },
  ];
}

function columns() {
  return [
    {
      label: "곡",
      cls: "c-song",
      render: (r) => {
        const a = el("a", "song-link", r.title);
        a.href = `#/rescene/${encodeURIComponent(r.key)}`;
        return a;
      },
    },
    ...PLATFORM_COLUMNS.flatMap(platformColumns),
  ];
}

function paintEntry() {
  const c = ctx;
  const latest = c.store.get("latest.json");
  c.entryBox.replaceChildren();
  if (!latest || !latest.platforms) {
    c.entryBox.append(el("p", "placeholder", "아직 받은 데이터가 없습니다"));
    return;
  }
  const r = entryCount(latest.platforms, titles(c.store));
  c.entryBox.append(el("div", "entry-count", `${r.total}개 차트 중 ${r.inCharts}개 진입`));
  if (!r.best.length) {
    c.entryBox.append(el("p", "placeholder", "지금 차트에 든 리센느 곡이 없습니다"));
    return;
  }
  const ul = el("ul", "entry-list");
  for (const b of r.best) {
    const li = el("li");
    li.append(el("span", "entry-label", b.label), el("span", "entry-rank", `${b.rank}위`), el("span", "entry-title", b.title));
    ul.append(li);
  }
  c.entryBox.append(ul);
}

function paintTable() {
  const c = ctx;
  const all = platformRows(c.store);
  if (!all.length) {
    c.tableBox.replaceChildren(el("p", "placeholder", "아직 받은 데이터가 없습니다"));
    return;
  }
  // 지금 어느 차트에도 없는 곡은 숨긴다. 하나라도 진입하면 다음 갱신 때 다시 나타난다.
  const rows = all.filter((r) => r.entered);
  if (!rows.length) {
    c.tableBox.replaceChildren(el("p", "placeholder", "지금 차트에 든 리센느 곡이 없습니다"));
    return;
  }
  renderTable(c.tableBox, columns(), rows, {
    key: (r) => r.key,
    rowClass: (r) => (r.key === c.key ? "row-selected" : ""),
  });
}

// ---- 상세 ----

export function mount(el0, store, param) {
  el0.replaceChildren();
  const h1 = el("h1", null, "리센느");
  const entry = el("section", "card entry-card");
  const eh = el("div", "card-head");
  eh.append(el("h2", null, "플랫폼 진입 현황"));
  const entryBox = el("div");
  entry.append(eh, entryBox);

  const tcard = el("section", "card melon-card");
  const th = el("div", "card-head");
  th.append(el("h2", null, "곡 × 플랫폼 순위"), el("span", "basis", "곡을 누르면 상세가 열립니다"));
  const tableBox = el("div", "table-wrap rescene-table");
  tcard.append(th, tableBox);

  const fcard = el("section", "card melon-card five-card");
  const fh = el("div", "card-head");
  const fiveBasis = el("span", "basis", "");
  fh.append(el("h2", null, "HOT100 5분"), fiveBasis);
  const fiveGraph = el("div", "graph-box");
  const fiveTable = el("div", "table-wrap five-table");
  const fiveHelp = el("p", "five-help", "멜론 HOT100 5분 그래프의 점수입니다. 5분 동안 얼마나 많이 들었는지를 나타내며 클수록 많이 들은 것입니다. 계산 방법은 멜론이 공개하지 않습니다.");
  fcard.append(fh, fiveHelp, fiveGraph, fiveTable);

  const main = el("div", "rescene-main");
  main.append(entry, tcard, fcard);

  const backdrop = el("div", "detail-backdrop");
  backdrop.hidden = true;
  const panel = el("aside", "detail");
  panel.hidden = true;
  panel.setAttribute("aria-label", "곡 상세");
  const layout = el("div", "rescene-layout");
  layout.append(main, panel);
  el0.append(h1, layout, backdrop);

  ctx = { store, entryBox, tableBox, layout, panel, backdrop, key: null, det: null, seq: 0,
    five: { basis: fiveBasis, help: fiveHelp, graph: fiveGraph, table: fiveTable, chart: null, at: null, data: null, seq: 0, off: null } };
  const c = ctx;
  backdrop.addEventListener("click", () => closeDetail());
  c.tableBox.addEventListener("click", (e) => {
    if (e.target.closest("a")) return;
    const tr = e.target.closest("tr[data-key]");
    if (tr) location.hash = `#/rescene/${encodeURIComponent(tr.dataset.key)}`;
  });
  paintEntry();
  paintTable();
  loadFive();
  open(param || null);
}

export function update(store) {
  if (!ctx) return;
  ctx.store = store;
  paintEntry();
  paintTable();
  loadFive();
  // 갱신 시각의 "시"가 바뀌면 기록과 리포트를 다시 받는다.
  const latestDoc = store.get("latest.json");
  const hour = latestDoc && typeof latestDoc.updated_at === "string" ? latestDoc.updated_at.slice(0, 13) : null;
  const hourChanged = hour !== null && hour !== ctx.hour;
  if (hour !== null) ctx.hour = hour;
  if (ctx.key) {
    const latest = store.get("latest.json");
    const known = latest && latest.songs && latest.songs[ctx.key];
    if (known && ctx.titleEl) ctx.titleEl.textContent = known.title || ctx.key;
    if (ctx.unknownEl) ctx.unknownEl.hidden = !!known || !latest;
    paintLive(hourChanged);
    if (hourChanged) loadRecords(ctx.key, true);
    else {
      paintGraph();
      paintPeaks();
    }
  }
}

function closeDetail() {
  if (location.hash.startsWith("#/rescene/")) location.hash = "#/rescene";
  else open(null);
}

export function open(key) {
  if (!ctx) return;
  const c = ctx;
  c.seq++;
  c.key = key;
  c.det = null;
  document.body.classList.toggle("detail-open", !!key);
  c.layout.classList.toggle("has-detail", !!key);
  c.panel.hidden = !key;
  c.backdrop.hidden = !key;
  paintTable();
  if (!key) {
    c.panel.replaceChildren();
    return;
  }
  const latest = c.store.get("latest.json");
  const known = latest && latest.songs && latest.songs[key];
  const title = known ? known.title || key : key;
  const lt = c.store.get("latest.json");
  c.hour = lt && typeof lt.updated_at === "string" ? lt.updated_at.slice(0, 13) : null;
  c.reportDone = null;
  c.det = { records: null, chart: null, days: 1, chartObj: null, graphSrc: null };
  buildPanel(title, !!known);
  paintLive(true);
  loadRecords(key, true);
}

function buildPanel(title, known) {
  const c = ctx;
  const head = el("div", "detail-head");
  c.titleEl = el("h2", null, title);
  head.append(c.titleEl);
  const close = el("button", "detail-close", "닫기");
  close.type = "button";
  close.setAttribute("aria-label", "상세 닫기");
  close.addEventListener("click", closeDetail);
  head.append(close);

  c.live = el("div", "detail-live");
  const gcard = el("section", "detail-sec");
  gcard.append(el("h3", null, "순위 추이"));
  const ctl = el("div", "graph-ctl");
  c.chartSel = el("select");
  c.chartSel.setAttribute("aria-label", "차트 선택");
  c.chartSel.addEventListener("change", () => { c.det.chart = c.chartSel.value; paintGraph(); });
  c.periodBox = el("div", "period");
  for (const [d, label] of PERIODS) {
    const b = el("button", "chip", label);
    b.type = "button";
    b.dataset.days = String(d);
    b.addEventListener("click", () => {
      c.det.days = d;
      paintPeriod();
      loadRecords(c.key);
    });
    c.periodBox.append(b);
  }
  ctl.append(c.chartSel, c.periodBox);
  c.graphBox = el("div", "graph-box");
  gcard.append(ctl, c.graphBox);

  c.peaks = el("section", "detail-sec");
  c.report = el("section", "detail-sec");

  c.panel.replaceChildren(head);
  c.unknownEl = el("p", "placeholder", "알 수 없는 곡입니다");
  c.unknownEl.hidden = known || !c.store.get("latest.json");
  c.panel.append(c.unknownEl, c.live, gcard, c.peaks, c.report);
  paintPeriod();
}

function paintPeriod() {
  for (const b of ctx.periodBox.children) b.setAttribute("aria-pressed", String(Number(b.dataset.days) === ctx.det.days));
}


async function loadRecords(key, refresh = false) {
  const c = ctx;
  const my = c.seq;
  const now = new Date();
  const list = recentMonths(now, c.det.days);
  const docs = await Promise.all(list.map((ym) => c.store.load(songPath(key, ym), { refresh })));
  if (ctx !== c || my !== c.seq) return;
  c.det.records = docs.flatMap((d) => (Array.isArray(d) ? d : []));
  c.det.loaded = true;
  // 차트 선택 목록: 기록에 있는 차트
  const seen = new Set(c.det.records.filter((r) => r && r.type === "rank").map((r) => r.chart));
  const names = [...CHART_ORDER.filter((n) => seen.has(n)), ...[...seen].filter((n) => !CHART_ORDER.includes(n))];
  c.det.charts = names;
  if (!names.includes(c.det.chart)) c.det.chart = names.includes("melon_top100") ? "melon_top100" : names[0] || null;
  c.chartSel.replaceChildren(...names.map((n) => new Option(CHART_LABELS[n] || n, n)));
  if (c.det.chart) c.chartSel.value = c.det.chart;
  paintGraph();
  paintPeaks();
}

function fmtTime(iso) {
  const m = /^\d{4}-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${m[1]}.${m[2]} ${m[3]}:${m[4]}` : "";
}

function paintLive(refresh = false) {
  const c = ctx;
  if (!c || !c.live) return;
  const key = c.key;
  const top = c.store.get("live/top100.json");
  const entry = top && Array.isArray(top.entries) ? top.entries.find((e) => e.rescene_key === key) : null;
  const pred = c.store.get("live/predict.json");
  const prow = pred && Array.isArray(pred.rows) ? pred.rows.find((r) => r.rescene_key === key) : null;
  c.live.replaceChildren();

  const s1 = el("section", "detail-sec");
  s1.append(el("h3", null, "지금 듣는 사람"));
  if (!entry) {
    s1.append(el("p", "placeholder", top ? "멜론 TOP100 밖이라 감상자 수와 격차를 알 수 없습니다" : "아직 받은 데이터가 없습니다"));
  } else {
    const big = el("div", "big");
    big.append(el("span", "big-num", entry.listeners == null ? "-" : num(entry.listeners)), el("span", "big-unit", entry.listeners == null ? "" : "명"));
    if (top.listeners_time) big.append(el("span", "basis", basis(top.listeners_time, "listen")));
    s1.append(el("div", "rank-line", `멜론 TOP100 ${entry.rank}위`), big);
    if (entry.listeners != null) {
      const g = neighborGap(top, entry.song_id);
      const sorted = [...top.entries].sort((a, b) => a.rank - b.rank);
      const i = sorted.findIndex((e) => e.song_id === entry.song_id);
      const ul = el("ul", "gap-lines");
      const line = (pos, v, nb) => {
        const li = el("li");
        if (!nb) li.textContent = pos === "위" ? "1위라 위 곡 없음" : "마지막 순위라 아래 곡 없음";
        else if (!v) li.textContent = `${pos} 곡(${nb.title || ""}): 감상자 정보 없음`;
        else li.textContent = `${pos} 곡(${v.title})과 ${num(v.gap)}명 차이`;
        return li;
      };
      ul.append(line("위", g.above, sorted[i - 1]), line("아래", g.below, sorted[i + 1]));
      s1.append(ul);
    }
  }

  const s2 = el("section", "detail-sec");
  s2.append(el("h3", null, "다음 순위 예측"));
  if (!prow) {
    s2.append(el("p", "placeholder", top && !entry ? "멜론 TOP100 밖이라 예측이 없습니다" : "예측을 아직 받지 못했습니다"));
  } else {
    const dl = el("div", "pred-grid");
    for (const [label, v] of [["30분", prow.p30], ["40분", prow.p40], ["50분", prow.p50]]) {
      const b = el("div", "pred-item");
      b.append(el("div", "pred-label", label), el("div", v == null ? "pred-val pending" : "pred-val", v == null ? "-" : `${v}위`));
      dl.append(b);
    }
    s2.append(dl);
    if (pred.target_time) s2.append(el("div", "basis", `${fmtTime(pred.target_time).slice(6)} 정각 순위 예측`));
  }
  c.live.append(s1, s2);

  paintReport(entry, top, refresh);
}

async function paintReport(entry, top, refresh) {
  const c = ctx;
  const my = c.seq;
  c.report.replaceChildren(el("h3", null, "리포트"));
  if (!entry) {
    c.report.append(el("p", "placeholder", top ? "멜론 TOP100 밖이라 리포트가 없습니다" : "아직 받은 데이터가 없습니다"));
    return;
  }
  if (!refresh && c.reportKey === entry.song_id + ":" + my && c.reportDone) { fillReport(c.reportDone); return; }
  if (!c.reportDone) c.report.append(el("p", "placeholder", "불러오는 중"));
  else fillReport(c.reportDone);
  const now = new Date();
  const d = (t) => `${t.y}-${two(t.mo)}-${two(t.d)}`;
  const today = d(kstParts(now));
  const yday = d(kstParts(new Date(now.getTime() - 24 * HOUR)));
  let doc = await c.store.load(`reports/${entry.song_id}/${today}.json`, { refresh: true });
  if (!Array.isArray(doc) || !doc.length) doc = await c.store.load(`reports/${entry.song_id}/${yday}.json`, { refresh: true });
  if (ctx !== c || my !== c.seq) return;
  const last = Array.isArray(doc) && doc.length ? doc[doc.length - 1] : null;
  c.reportKey = entry.song_id + ":" + my;
  c.reportDone = last || {};
  fillReport(c.reportDone);
}

function fillReport(last) {
  const c = ctx;
  c.report.replaceChildren(el("h3", null, "리포트"));
  if (!last || !Object.keys(last).length) {
    c.report.append(el("p", "placeholder", "리포트 기록이 없습니다"));
    return;
  }
  const dl = el("dl", "report-list");
  const item = (k, v) => {
    const row = el("div", "report-item");
    row.append(el("dt", null, k), el("dd", null, v));
    dl.append(row);
  };
  item("어제 일간 순위", last.yesterday_daily_rank == null ? "-" : `${last.yesterday_daily_rank}위`);
  item("첫 1위 날짜", last.first_no1_date || "-");
  item("1위 횟수", last.no1_count == null ? "-" : num(last.no1_count));
  c.report.append(dl);
}

function paintPeaks() {
  const c = ctx;
  if (!c || !c.peaks) return;
  c.peaks.replaceChildren(el("h3", null, "최고 순위와 차트인"));
  const det = c.det;
  if (!det || !det.loaded) {
    c.peaks.append(el("p", "placeholder", "불러오는 중"));
    return;
  }
  if (!det.charts.length) {
    c.peaks.append(el("p", "placeholder", "기록 없음"));
    return;
  }
  const now = new Date();
  const rows = det.charts.map((n) => ({ n, ...peakAndStreak(det.records, n, now) }));
  const t = el("table", "table mini");
  const hr = t.createTHead().insertRow();
  for (const h of ["차트", "최고", "처음 찍은 때", "연속 차트인"]) hr.insertCell().textContent = h;
  const body = t.createTBody();
  for (const r of rows) {
    const tr = body.insertRow();
    tr.insertCell().textContent = CHART_LABELS[r.n] || r.n;
    tr.insertCell().textContent = r.peak == null ? "-" : `${r.peak}위`;
    tr.insertCell().textContent = fmtTime(r.peakTime);
    tr.insertCell().textContent = r.streakHours ? `${r.streakHours}시간` : "-";
  }
  c.peaks.append(el("div", "table-wrap", null), el("p", "basis", "받은 기록(이번 달, 기간에 따라 지난달 포함) 기준"));
  c.peaks.querySelector(".table-wrap").append(t);
}

function cssVar(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

function paintGraph() {
  const c = ctx;
  if (!c || !c.graphBox || !c.det) return;
  const det = c.det;
  if (!det.loaded) {
    c.graphBox.replaceChildren(el("p", "placeholder", "불러오는 중"));
    return;
  }
  const theme = document.documentElement.dataset.theme;
  const lastRec = det.records.length ? det.records[det.records.length - 1].time : "";
  const sig = [det.chart, det.days, theme, det.records.length, lastRec].join("|");
  if (det.graphSrc === sig) return;
  det.graphSrc = sig;
  if (det.chartObj) { det.chartObj.destroy(); det.chartObj = null; }
  const t = det.chart ? trend(det.records, det.chart, new Date(), det.days) : { times: [], ranks: [] };
  if (!t.ranks.some((v) => v != null)) {
    c.graphBox.replaceChildren(el("p", "placeholder", "이 기간의 기록이 없습니다"));
    return;
  }
  c.graphBox.replaceChildren();
  const accent = cssVar("--accent", "#6d28d9");
  const dim = cssVar("--text-dim", "#5b5670");
  const line = cssVar("--line", "#dcd9ea");
  det.chartObj = lineChart(c.graphBox, {
    tzDate: (ts) => globalThis.uPlot.tzDate(new Date(ts * 1000), "Asia/Seoul"),
    cursor: { drag: { x: false, y: false } },
    legend: { show: false },
    scales: {
      x: { time: true },
      y: { dir: -1, range: (u, mn, mx) => [Math.max(1, Math.floor(mn) - 1), Math.ceil(mx) + 1] },
    },
    axes: [
      {
        stroke: dim, grid: { stroke: line, width: 1 }, ticks: { stroke: line },
        values: (u, splits) => splits.map((ts) => {
          const k = kstParts(new Date(ts * 1000));
          return det.days > 1 && k.h === 0 ? `${two(k.mo)}.${two(k.d)}` : `${two(k.h)}:${two(k.mi)}`;
        }),
      },
      { stroke: dim, grid: { stroke: line, width: 1 }, ticks: { stroke: line }, values: (u, v) => v.map((n) => (Number.isInteger(n) ? `${n}` : "")) },
    ],
    series: [
      {},
      { label: "순위", stroke: accent, width: 2.5, spanGaps: false, points: { show: true, size: 5 }, value: (u, v) => (v == null ? "-" : `${v}위`) },
    ],
    data: [t.times, t.ranks],
  });
}

// ---- HOT100 5분 ----

// live/top100.json의 5분 기록 시각이 바뀌었을 때만 five/<날짜>.json을 다시 받는다.
async function loadFive() {
  const c = ctx;
  if (!c) return;
  const f = c.five;
  const top = c.store.get("live/top100.json");
  const at = top && top.hot100_five && top.hot100_five.rank_time ? top.hot100_five.rank_time : (f.at || "first");
  if (at === f.at) {
    if (f.off !== null && f.off !== fiveOff()) paintFive(); // 01시·07시를 넘으면 접기/펴기
    return;
  }
  f.at = at;
  const seq = ++f.seq;
  const docs = await Promise.all(fiveDates(new Date()).map((d) => c.store.load(`five/${d}.json`, { refresh: true })));
  if (c !== ctx || seq !== f.seq) return;
  const list = docs.flatMap((d) => (Array.isArray(d) ? d : []));
  f.data = fiveHour(list);
  paintFive();
}

// x축 눈금: 5분마다 모두 적는다. 좁은 화면은 "분"만, 넓은 화면은 "시:분".
function xLabel(hour, n) {
  if (!Number.isInteger(n)) return "";
  if (window.innerWidth < 900) return `${n}`;
  return `${two((hour + Math.floor(n / 60)) % 24)}:${two(n % 60)}`;
}

// 마우스(손가락)를 선 가까이 대면 그 곡 이름·가수·값을 보여 주고 그 선을 강조한다.
function fiveTip(u, d, colors) {
  if (u._fiveFocusing) return;
  let tip = u.over.querySelector(".five-tip");
  if (!tip) {
    tip = el("div", "five-tip");
    u.over.append(tip);
  }
  const { left, top, idx } = u.cursor;
  let best = -1;
  let bestDist = 28; // 이 거리(px) 안의 선만 잡는다
  if (idx != null && left >= 0 && top >= 0) {
    for (let i = 1; i < u.data.length; i++) {
      const v = u.data[i][idx];
      if (v == null) continue;
      const dist = Math.abs(u.valToPos(v, "y") - top);
      if (dist < bestDist) { bestDist = dist; best = i; }
    }
  }
  if (best !== u._fiveFocus) {
    u._fiveFocus = best;
    // 그래프를 다시 그리는 강조는 커서 처리 밖에서 한다(안에서 하면 커서 처리가 다시 불린다).
    cancelAnimationFrame(u._fiveRaf);
    u._fiveRaf = requestAnimationFrame(() => {
      u._fiveFocusing = true;
      u.setSeries(u._fiveFocus > 0 ? u._fiveFocus : null, { focus: u._fiveFocus > 0 });
      u._fiveFocusing = false;
    });
  }
  if (best < 0) {
    tip.hidden = true;
    return;
  }
  const r = d.rows[best - 1];
  const m = d.cols[idx];
  const when = `${two((d.hour + Math.floor(m / 60)) % 24)}:${two(m % 60)}`;
  const dot = el("span", "five-dot");
  dot.style.background = r.rescene ? colors.get(r.song_id) : "rgba(140, 140, 160, 0.8)";
  const head = el("div", "five-tip-title");
  head.append(dot, document.createTextNode(r.title));
  tip.replaceChildren(head, el("div", "five-tip-artist", r.artist),
    el("div", "five-tip-val", `${when} · ${u.data[best][idx].toFixed(5)}${r.rank != null ? ` · 지금 ${r.rank}위` : ""}`));
  tip.hidden = false;
  const x = u.valToPos(m, "x");
  const y = u.valToPos(u.data[best][idx], "y");
  const w = u.over.clientWidth;
  tip.style.left = `${Math.min(Math.max(x + 12, 0), Math.max(w - 220, 0))}px`;
  tip.style.top = `${Math.max(y - 70, 0)}px`;
}

const RS_COLORS = ["--accent", "#e0408a", "#f59e0b", "#14b8a6"];
const fmt5 = (v) => (v == null ? "-" : v.toFixed(5));

// 멜론은 01:00~06:59에 5분 그래프를 주지 않는다.
const fiveOff = () => { const h = kstParts(new Date()).h; return h >= 1 && h < 7; };

function paintFive() {
  const c = ctx;
  const f = c.five;
  const d = f.data;
  if (f.chart) { f.chart.destroy(); f.chart = null; }
  f.off = fiveOff();
  f.help.hidden = f.off;
  f.graph.classList.toggle("is-off", f.off);
  if (f.off) {
    f.basis.textContent = "";
    f.graph.replaceChildren(el("p", "five-off", "새벽 1시부터 아침 7시까지는 HOT100 5분 차트가 제공되지 않습니다."));
    f.table.replaceChildren();
    return;
  }
  if (!d || !d.rows.length) {
    f.basis.textContent = "";
    f.graph.replaceChildren(el("p", "placeholder", "아직 받은 5분 기록이 없습니다"));
    f.table.replaceChildren();
    return;
  }
  const t = kstParts(new Date(Date.parse(d.time)));
  f.basis.textContent = `${d.hour}시 · ${two(t.h)}:${two(t.mi)} 기준`;
  // 그래프: 리센느 곡은 굵은 색 선, 나머지는 흐린 회색 선
  let ri = 0;
  const colors = new Map();
  for (const r of d.rows) if (r.rescene) {
    const k = RS_COLORS[ri++ % RS_COLORS.length];
    colors.set(r.song_id, k.startsWith("--") ? cssVar(k, "#6d28d9") : k);
  }
  const dim = cssVar("--text-dim", "#5b5670");
  const line = cssVar("--line", "#dcd9ea");
  f.graph.replaceChildren();
  f.chart = lineChart(f.graph, {
    height: window.innerWidth < 900 ? 320 : 420,
    legend: { show: false },
    focus: { alpha: 0.25 },
    cursor: { drag: { x: false, y: false }, focus: { prox: -1 } },
    hooks: { setCursor: [(u) => fiveTip(u, d, colors)] },
    scales: { x: { time: false } },
    axes: [
      { stroke: dim, grid: { stroke: line, width: 1 }, ticks: { stroke: line }, splits: () => d.cols, values: (u, v) => v.map((n) => xLabel(d.hour, n)) },
      { stroke: dim, grid: { stroke: line, width: 1 }, ticks: { stroke: line } },
    ],
    series: [
      { label: "분" },
      ...d.rows.map((r) => ({
        label: r.title,
        stroke: r.rescene ? colors.get(r.song_id) : "rgba(140, 140, 160, 0.45)",
        width: r.rescene ? 3 : 1.2,
        spanGaps: false,
        points: { show: r.rescene, size: 5 },
      })),
    ],
    data: [d.cols, ...d.rows.map((r) => r.values)],
  });
  // 표: 그 시간 5위 안에 든 적 있는 곡 전부. 리센느 곡은 진하게, 나머지는 흐리게.
  const art = new Map();
  const top = c.store.get("live/top100.json");
  if (top && Array.isArray(top.entries)) for (const e of top.entries) art.set(String(e.song_id), e.album_img);
  const last = d.cols.length - 1;
  const cols = [
    { label: "", cls: "c-dot", render: (r) => { const s = el("span", "five-dot"); s.style.background = r.rescene ? colors.get(r.song_id) : "rgba(140, 140, 160, 0.6)"; return s; } },
    { label: "순위", cls: "c-rank", render: (r) => (r.rank == null ? "-" : String(r.rank)) },
    { label: "곡", cls: "c-five-song", render: (r) => {
      const box = el("div", "five-song");
      const info = el("div");
      info.append(el("div", "song-title", r.title), el("div", "song-artist", r.artist));
      box.append(albumImg(r.art || art.get(r.song_id), r.title), info);
      return box;
    } },
    ...d.cols.map((m, i) => ({ label: `${m}분`, cls: "num c-min" + (i === last ? " c-last" : ""), render: (r) => fmt5(r.values[i]) })),
  ];
  const atEnd = !f.table.firstChild || f.table.scrollLeft + f.table.clientWidth >= f.table.scrollWidth - 4;
  renderTable(f.table, cols, d.rows, { key: (r) => r.song_id, rowClass: (r) => (r.rescene ? "five-rs" : "five-dim") });
  // 화면이 좁으면 가장 최근 칸이 보이게 오른쪽 끝으로 민다(사용자가 옮겨 둔 위치는 그대로 둔다).
  if (atEnd) f.table.scrollLeft = f.table.scrollWidth;
}
