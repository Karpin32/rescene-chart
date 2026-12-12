// 예측 탭: 30분·40분·50분 예측을 각각 따로 표 3개로 보여 준다.
// 예측은 대상 시각 + 20분(예: 10:00 예측은 10:20)까지 보여 주고 지운다. 30분에 새 예측이 나온다.
import { albumImg, renderTable } from "../ui.js";
import { basis } from "../lib/format.js";
import { orderPredict, notice, predictExpired, waitText } from "../lib/predictview.js";

const MINUTES = ["30", "40", "50"];
const TICK_MS = 15000; // 20분이 되면 데이터가 안 바뀌어도 지워야 해서 스스로 다시 그린다

let ctx = null; // 마운트마다 새로 만든다
let timer = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const columns = (m) => [
  {
    label: "예측",
    cls: "c-rank c-pos",
    render: (r) => {
      if (r.guess) return el("span", "pos-unknown", "알 수 없음");
      if (r.pos != null) return String(r.pos);
      return r.pending[m] ? el("span", "pending", "받는 중") : "-";
    },
  },
  { label: "현재", cls: "c-rank", render: (r) => (r.rank == null ? "-" : String(r.rank)) },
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

export function mount(el0, store) {
  el0.replaceChildren();
  const h1 = el("h1", null, "예측(30분·40분·50분)");
  const note = el("p", "predict-notice");
  note.hidden = true;
  const layout = el("div", "predict-layout");
  const cards = {};
  for (const m of MINUTES) {
    const card = el("section", "card predict-card");
    const head = el("div", "card-head");
    const b = el("span", "basis");
    head.append(el("h2", null, `${m}분 예측`), b);
    const box = el("div", "table-wrap");
    card.append(head, box);
    layout.append(card);
    cards[m] = { basis: b, box };
  }
  el0.append(h1, note, layout);

  ctx = { store, root: el0, note, cards };
  if (timer) clearInterval(timer);
  timer = setInterval(() => {
    if (!ctx || !ctx.root.isConnected || !ctx.root.contains(layout)) {
      clearInterval(timer);
      timer = null;
      return;
    }
    paint();
  }, TICK_MS);
  paint();
}

export function update(store) {
  if (!ctx) return;
  ctx.store = store;
  paint();
}

function placeholder(box, text) {
  box.replaceChildren(el("p", "placeholder", text));
}

function paint() {
  const c = ctx;
  const doc = c.store.get("live/predict.json");
  const now = Date.now();
  const gone = !doc || predictExpired(doc, now);
  const msg = !doc ? "" : gone ? waitText(now) : notice(doc);
  c.note.textContent = msg;
  c.note.hidden = !msg;
  for (const m of MINUTES) {
    const card = c.cards[m];
    if (gone) {
      card.basis.textContent = "";
      placeholder(card.box, doc ? `매시 ${m}분에 나옵니다` : "아직 받은 데이터가 없습니다");
      continue;
    }
    const o = orderPredict(doc, m);
    const slot = doc.slots && doc.slots[m];
    card.basis.textContent = o.by && doc.target_time ? basis(doc.target_time, "predict") : "";
    if (!o.by) {
      placeholder(card.box, slot ? "받는 중" : `${m}분에 나옵니다`);
      continue;
    }
    renderTable(card.box, columns(m), o.rows, {
      key: (r) => r.key,
      rowClass: (r) => (r.unknown ? "row-unknown" : r.rescene ? "row-rescene" : ""),
    });
  }
}
