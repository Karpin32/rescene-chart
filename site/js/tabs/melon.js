// 멜론차트 탭: TOP100 표, 5분 그래프 카드 둘, 지난 시각 보기.
import { albumImg, renderTable, lineChart } from "../ui.js";
import { basis, kstParts } from "../lib/format.js";
import { top100Rows, pastPath, fiveSeries } from "../lib/melonview.js";

const two = (n) => String(n).padStart(2, "0");

let ctx = null; // 마운트마다 새로 만든다

function nowKst() {
  const t = kstParts(new Date());
  return { date: `${t.y}-${two(t.mo)}-${two(t.d)}`, hour: t.h };
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const COLUMNS = [
  { label: "순위", cls: "c-rank", render: (r) => String(r.rank) },
  { label: "변동", cls: "c-change", render: (r) => el("span", "chg " + r.change.dir, r.change.text) },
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
  { label: "감상자", cls: "c-listen num", render: (r) => r.listeners },
];

export function mount(el0, store) {
  el0.replaceChildren();
  const h1 = el("h1", null, "멜론차트");

  const top = el("section", "card melon-card");
  const head = el("div", "card-head");
  const title = el("h2", null, "멜론 TOP100");
  const rankBasis = el("span", "basis");
  head.append(title, rankBasis);

  const now = nowKst();
  const past = el("div", "past");
  const date = el("input");
  date.type = "date";
  date.value = now.date;
  date.max = now.date;
  date.setAttribute("aria-label", "지난 날짜");
  // 자정을 넘겨 열어 둔 화면에서도 새 날짜를 고를 수 있게, 만지기 전에 max를 오늘(KST)로 갱신한다.
  const refreshMax = () => { date.max = nowKst().date; };
  date.addEventListener("focus", refreshMax);
  date.addEventListener("pointerdown", refreshMax);
  const hour = el("select");
  hour.setAttribute("aria-label", "지난 시각");
  for (let h = 0; h < 24; h++) hour.add(new Option(`${two(h)}시`, String(h)));
  hour.value = String(now.hour);
  const back = el("button", "btn", "지금으로");
  back.type = "button";
  back.hidden = true;
  const pastMsg = el("span", "past-msg");
  past.append(el("span", "past-label", "지난 시각 보기"), date, hour, back, pastMsg);

  const tableBox = el("div", "table-wrap");
  top.append(head, past, tableBox);

  const g1 = graphCard("TOP100 5분 그래프");
  const g2 = graphCard("HOT100 5분 그래프");
  const cards = el("div", "cards melon-graphs");
  cards.append(g1.card, g2.card);

  el0.append(h1, top, cards);

  ctx = {
    store, rankBasis, tableBox, pastMsg, back, date, hour,
    mode: "live", pastDoc: null, seq: 0, g1, g2,
  };

  const go = async () => {
    if (!date.value) return;
    const my = ++ctx.seq;
    const c = ctx;
    c.mode = "past";
    back.hidden = false;
    pastMsg.textContent = "불러오는 중";
    const doc = await store.load(pastPath(date.value, Number(hour.value)));
    if (ctx !== c || my !== c.seq) return;
    c.pastDoc = doc;
    pastMsg.textContent = doc ? "" : "그 시각 기록이 없습니다";
    paintTable();
  };
  date.addEventListener("change", go);
  hour.addEventListener("change", go);
  back.addEventListener("click", () => {
    ctx.seq++;
    ctx.mode = "live";
    ctx.pastDoc = null;
    back.hidden = true;
    pastMsg.textContent = "";
    const n = nowKst();
    date.value = n.date;
    date.max = n.date;
    hour.value = String(n.hour);
    paintTable();
  });

  paintTable();
  paintGraphs();
}

export function update(store) {
  if (!ctx) return;
  ctx.store = store;
  if (ctx.mode === "live") paintTable(); // 지난 시각을 보는 동안에는 표를 바꾸지 않는다
  paintGraphs();
}

function liveDoc() {
  return ctx.store.get("live/top100.json");
}

function paintTable() {
  const c = ctx;
  const live = liveDoc();
  const isPast = c.mode === "past";
  const doc = isPast ? c.pastDoc : live;
  c.rankBasis.textContent = doc ? basis(doc.rank_time, "rank") : "";
  if (!doc) {
    c.tableBox.replaceChildren(el("p", "placeholder", isPast ? "" : "아직 받은 데이터가 없습니다"));
    return;
  }
  const rows = top100Rows(doc);
  renderTable(c.tableBox, COLUMNS, rows, {
    key: (r) => r.key,
    rowClass: (r) => (r.rescene ? "row-rescene" : ""),
  });
  // 감상자 칸 머리: 기준 시각과 칸 설명(물음표)
  const th = c.tableBox.querySelector("th.c-listen");
  if (th) {
    th.append(" ");
    if (!isPast && live && live.listeners_time) th.append(el("small", "th-basis", basis(live.listeners_time, "listen")));
    const q = el("span", "help", "?");
    q.title = "10분 감상자 수, 24시간 이용자수 아님";
    q.tabIndex = 0;
    q.setAttribute("aria-label", "10분 감상자 수, 24시간 이용자수 아님");
    th.append(" ", q);
  }
}

function graphCard(name) {
  const card = el("section", "card graph-card");
  const head = el("div", "card-head");
  const b = el("span", "basis");
  head.append(el("h2", null, name), b);
  const box = el("div", "graph-box");
  card.append(head, box);
  return { card, basis: b, box, chart: null, src: undefined };
}

function paintGraphs() {
  const doc = liveDoc();
  const five = doc ? doc.five : null;
  const hot = doc ? doc.hot100_five : null;
  paintGraph(ctx.g1, five, five ? basis(five.slot, "rank") : "");
  paintGraph(ctx.g2, hot, hot ? basis(hot.rank_time, "rank") : "");
}

function cssVar(name, fallback) {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return v || fallback;
}

const theme = () => document.documentElement.dataset.theme;

function paintGraph(g, five, basisText) {
  const key = theme();
  if (g.src === five && g.theme === key) return; // 바뀐 것이 없으면 다시 그리지 않는다
  g.src = five;
  g.theme = key;
  g.basis.textContent = basisText;
  if (g.chart) { g.chart.destroy(); g.chart = null; }
  // 5분 그래프의 곡 이름이 비어 있으면 TOP100 표에서 찾아 채운다.
  const names = new Map();
  const top = liveDoc();
  if (top && Array.isArray(top.entries)) for (const e of top.entries) names.set(e.song_id, e);
  const filled = five && Array.isArray(five.songs)
    ? { ...five, songs: five.songs.map((s) => {
      const t = names.get(s.song_id) || {};
      return { ...s, title: s.title || t.title || s.song_id, artist: s.artist || t.artist, rescene_key: s.rescene_key || t.rescene_key };
    }) }
    : five;
  const { labels, series } = fiveSeries(filled);
  const hasValue = series.some((s) => s.values.some((v) => v != null));
  if (!hasValue) {
    g.box.replaceChildren(el("p", "placeholder", "기록 없음"));
    return;
  }
  g.box.replaceChildren();
  const accent = cssVar("--accent", "#6d28d9");
  const dim = cssVar("--text-dim", "#5b5670");
  const line = cssVar("--line", "#dcd9ea");
  const plain = ["#8a8fa3", "#7c9a92", "#a08f7c", "#8b86b4", "#93a37c", "#a47c8c", "#7c98a4", "#a49b7c"];
  let pi = 0;
  const opts = {
    cursor: { drag: { x: false, y: false } },
    scales: { x: { time: false } },
    axes: [
      { stroke: dim, grid: { stroke: line, width: 1 }, ticks: { stroke: line }, values: (u, v) => v.map((n) => (Number.isInteger(n) ? `${n}` : "")) },
      { stroke: dim, grid: { stroke: line, width: 1 }, ticks: { stroke: line } },
    ],
    series: [
      { label: "5분 간격" },
      ...series.map((s) => ({
        label: s.name,
        stroke: s.rescene ? accent : plain[pi++ % plain.length],
        width: s.rescene ? 3 : 1.5,
        spanGaps: false,
        points: { show: true, size: s.rescene ? 6 : 4 },
      })),
    ],
    data: [labels, ...series.map((s) => s.values)],
  };
  g.chart = lineChart(g.box, opts);
}
