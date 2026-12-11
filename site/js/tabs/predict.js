// 예측(30분·40분·50분) 탭: TOP100 100곡의 예측 표와 예측 적중 기록 카드.
import { albumImg, renderTable } from "../ui.js";
import { basis } from "../lib/format.js";
import { orderPredict, notice, hitText, hitRows, hourText } from "../lib/predictview.js";

const SHOW = 10; // 적중 카드에서 처음 보여 주는 줄 수

let ctx = null; // 마운트마다 새로 만든다

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function predictCell(m, by) {
  return {
    label: `${m}분`,
    cls: "c-pred num" + (m === by ? " c-by" : ""),
    render: (r) => {
      const v = r["p" + m];
      if (v !== null) return String(v);
      return r.pending[m] ? el("span", "pending", "받는 중") : "";
    },
  };
}

// by: 정렬 기준 분("30"|"40"|"50") 또는 null(예측 전, 현재 순위 순서)
const columns = (by) => [
  ...(by ? [{ label: `${by}분 예측`, cls: "c-rank c-pos", render: (r) => (r.guess ? el("span", "pos-unknown", "알 수 없음") : r.pos == null ? "-" : String(r.pos)) }] : []),
  { label: "현재", cls: "c-rank", render: (r) => (r.rank == null ? "-" : String(r.rank)) },
  predictCell("30", by),
  predictCell("40", by),
  predictCell("50", by),
  { label: "변동", cls: "c-change", render: (r) => el("span", "chg " + r.move.dir, r.move.text) },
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

const HIT_COLUMNS = [
  { label: "곡명", cls: "c-song", render: (r) => el("div", "song-title", r.title) },
  { label: "예측", cls: "num", render: (r) => r.predictedText },
  { label: "실제", cls: "num", render: (r) => r.actualText },
  { label: "차이", cls: "c-change", render: (r) => el("span", "chg " + r.diff.dir, r.diff.text) },
];

export function mount(el0, store) {
  el0.replaceChildren();
  const h1 = el("h1", null, "예측(30분·40분·50분)");
  const note = el("p", "predict-notice");
  note.hidden = true;

  const main = el("section", "card predict-card");
  const head = el("div", "card-head");
  const predBasis = el("span", "basis");
  head.append(el("h2", null, "멜론 TOP100 예측"), predBasis);
  const tableBox = el("div", "table-wrap");
  main.append(head, tableBox);

  const hits = el("section", "card hits-card");
  const hhead = el("div", "card-head");
  const hitsBasis = el("span", "basis");
  hhead.append(el("h2", null, "예측 적중 기록"), hitsBasis);
  const lastBox = el("div", "hits-last");
  const summary = el("dl", "hits-summary");
  const rule = el("p", "hits-rule", "정확 = 예측과 실제 순위가 같음, ±1 = 한 계단 이내로 맞음. 차이 ▲: 실제 순위가 예측보다 높음");
  hits.append(hhead, lastBox, summary, rule);

  const layout = el("div", "predict-layout");
  layout.append(main, hits);
  el0.append(h1, note, layout);

  ctx = { store, note, predBasis, tableBox, hitsBasis, lastBox, summary, expanded: false, hits };
  paint();
}

export function update(store) {
  if (!ctx) return;
  ctx.store = store;
  paint();
}

function paint() {
  const c = ctx;
  const doc = c.store.get("live/predict.json");
  if (!doc) {
    c.note.hidden = true;
    c.predBasis.textContent = "";
    c.tableBox.replaceChildren(el("p", "placeholder", "아직 받은 데이터가 없습니다"));
    c.hitsBasis.textContent = "";
    c.lastBox.replaceChildren(el("p", "placeholder", "기록 없음"));
    c.summary.replaceChildren();
    return;
  }
  const msg = notice(doc);
  c.note.textContent = msg;
  c.note.hidden = !msg;
  c.predBasis.textContent = doc.target_time ? basis(doc.target_time, "predict") : "";
  const o = orderPredict(doc);
  renderTable(c.tableBox, columns(o.by), o.rows, {
    key: (r) => r.key,
    rowClass: (r) => (r.unknown ? "row-unknown" : r.rescene ? "row-rescene" : ""),
  });
  paintHits(doc);
}

function paintHits(doc) {
  const c = ctx;
  const h = doc.hits || {};
  const last = h.last;
  c.hitsBasis.textContent = last && last.hour ? basis(last.hour, "rank").replace("기준", "실제") : "";
  const box = c.lastBox;
  const title = el("h3", "hits-sub", last && last.hour ? `${hourText(last.hour)}:00 실제 vs 직전 50분 예측` : "직전 시각 실제 vs 50분 예측");
  if (!last || !last.total) {
    box.replaceChildren(title, el("p", "placeholder", "기록 없음"));
  } else {
    box.replaceChildren(title, el("p", "hits-line", hitText({ ...last, hours: 1 })));
    const rows = hitRows(doc, last);
    const tableBox = el("div", "table-wrap");
    const draw = () => {
      renderTable(tableBox, HIT_COLUMNS, c.expanded ? rows : rows.slice(0, SHOW), {
        key: (r) => r.key,
        rowClass: (r) => (r.rescene ? "row-rescene" : ""),
      });
    };
    draw();
    box.append(tableBox);
    if (rows.length > SHOW) {
      const more = el("button", "btn btn-more");
      more.type = "button";
      const label = () => (more.textContent = c.expanded ? "접기" : `더 보기 (${rows.length - SHOW}곡)`);
      label();
      more.addEventListener("click", () => {
        c.expanded = !c.expanded;
        label();
        draw();
      });
      box.append(more);
    }
  }
  const item = (name, text) => {
    const d = el("div", "hits-item");
    d.append(el("dt", null, name), el("dd", null, text));
    return d;
  };
  c.summary.replaceChildren(item("최근 24시간", hitText(h.h24)), item("최근 7일", hitText(h.d7)));
}
