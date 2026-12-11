// 일간 이용자 탭: 멜론 실시간 차트 1~3위 곡의 24시간 이용자수 카드.
import { albumImg, renderTable } from "../ui.js";
import { num, basis } from "../lib/format.js";
import { isRescene } from "../lib/melonview.js";
import { hourRows, gaps, dayChange, periodText } from "../lib/users.js";

const AGES = ["10", "20", "30", "40", "50", "60"];
let ctx = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const COLUMNS = [
  { label: "시간", cls: "c-hour", render: (r) => r.time },
  { label: "순위", cls: "num", render: (r) => r.rank },
  { label: "T100", cls: "num", render: (r) => r.t100 },
  { label: "이용자수", cls: "num", render: (r) => r.users },
  { label: "증감", cls: "num", render: (r) => el("span", "chg " + r.diff.dir, r.diff.text) },
];

const isNum = (n) => typeof n === "number" && Number.isFinite(n);

function bar(parts) {
  // parts: [{label, value, cls}] 값이 숫자인 것만 너비 %로 그린다.
  const wrap = el("div", "bar");
  for (const p of parts) {
    const seg = el("div", "bar-seg " + p.cls);
    seg.style.width = Math.max(0, Math.min(100, p.value)) + "%";
    seg.title = `${p.label} ${p.value}%`;
    wrap.append(seg);
  }
  return wrap;
}

function legend(items) {
  const ul = el("ul", "bar-legend");
  for (const it of items) {
    const li = el("li");
    li.append(el("i", "dot " + it.cls), document.createTextNode(`${it.label} ${it.value}%`));
    ul.append(li);
  }
  return ul;
}

function demographics(song) {
  const box = el("div", "demo");
  const hasGender = isNum(song.female) && isNum(song.male);
  const ages = song.ages || {};
  const hasAges = AGES.some((a) => isNum(ages[a]));
  if (!hasGender && !hasAges) {
    box.append(el("p", "demo-none", "정보 없음"));
    return box;
  }
  if (hasGender) {
    const items = [
      { label: "여", value: song.female, cls: "seg-f" },
      { label: "남", value: song.male, cls: "seg-m" },
    ];
    box.append(el("h3", null, "성비"), bar(items), legend(items));
  }
  if (hasAges) {
    const items = AGES.filter((a) => isNum(ages[a])).map((a, i) => ({ label: a + "대", value: ages[a], cls: "seg-a" + i }));
    box.append(el("h3", null, "연령"), bar(items), legend(items));
  }
  return box;
}

function songCard(song) {
  const card = el("section", "card user-card" + (isRescene(song) ? " is-rescene" : ""));
  const head = el("div", "user-head");
  const info = el("div", "user-info");
  const rank = el("span", "user-rank", song.rank + "위");
  const title = el("div", "song-title", song.title || "");
  const artist = el("div", "song-artist", song.artist || "");
  const peak = song.peak && isNum(song.peak.users) ? `최고 이용자수 ${num(song.peak.users)} (기록 시작 이후)` : "";
  info.append(rank, title, artist, el("div", "user-peak", peak), el("div", "user-period", periodText(song.hours)));
  head.append(albumImg(song.album_img, song.title), info);
  const tableBox = el("div", "table-wrap");
  renderTable(tableBox, COLUMNS, hourRows(song.hours), { rowClass: (r) => (r.dawn ? "row-dawn" : "") });
  card.append(head, tableBox, demographics(song));
  return card;
}

function summaryCard(doc) {
  const card = el("section", "card gap-card");
  const ch = el("div", "card-head");
  ch.append(el("h2", null, "순위 간 격차"));
  card.append(ch);
  const g = el("div", "gap-list");
  for (const x of gaps(doc.songs)) {
    const d = el("div", "gap-item");
    d.append(el("span", "gap-label", x.label), el("strong", null, x.value === null ? "" : num(x.value)));
    g.append(d);
  }
  card.append(g);
  const changes = dayChange(doc.by_rank);
  if (changes.length) {
    if (changes.every((c) => !c.diff)) {
      card.append(el("p", "gap-sub", "어제 기록 없음"));
    } else {
      card.append(el("h3", "gap-sub", "어제 같은 시각 대비"));
      const list = el("div", "gap-list");
      for (const c of changes) {
        const d = el("div", "gap-item");
        d.append(el("span", "gap-label", c.rank + "위"), el("strong", "chg " + c.dir, c.diff || "-"), el("span", "chg " + c.dir, c.pct));
        list.append(d);
      }
      card.append(list);
    }
  }
  return card;
}

function paint() {
  const doc = ctx.store.get("live/users.json");
  ctx.basis.textContent = doc ? basis(doc.rank_time, "rank") : "";
  if (!doc || !Array.isArray(doc.songs) || !doc.songs.length) {
    ctx.body.replaceChildren(el("p", "placeholder", "아직 받은 데이터가 없습니다"));
    return;
  }
  const cards = el("div", "user-cards");
  for (const s of doc.songs.slice(0, 3)) cards.append(songCard(s));
  ctx.body.replaceChildren(summaryCard(doc), cards);
}

export function mount(el0, store) {
  el0.replaceChildren();
  const head = el("div", "card-head");
  const b = el("span", "basis");
  head.append(el("h1", null, "일간 이용자"), b);
  const body = el("div", "users-body");
  el0.append(head, body);
  ctx = { store, basis: b, body };
  paint();
}

export function update(store) {
  if (!ctx) return;
  ctx.store = store;
  paint();
}
