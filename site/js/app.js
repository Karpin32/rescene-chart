import { clock } from "./lib/format.js";
import { DATA_BASE, DEFAULT_POLL_MS, RAW_POLL_MS } from "./config.js";
import { createStore } from "./data.js";
import { statusLevel, sourceRows } from "./lib/status.js";
import { mountFinder } from "./finder.js";
import { mountNotices } from "./notices.js";

const ROUTES = {
  "/": { key: "main", title: "메인" },
  "/rescene": { key: "rescene", title: "리센느" },
  "/melon": { key: "melon", title: "멜론차트" },
  "/predict": { key: "predict", title: "예측(30분·40분·50분)" },
  "/users": { key: "users", title: "이용자" },
  "/overseas": { key: "overseas", title: "해외차트" },
  "/news": { key: "news", title: "리센느 뉴스" },
};

const isLocal = DATA_BASE.startsWith("/");
const store = createStore({ base: DATA_BASE, pollMs: isLocal ? DEFAULT_POLL_MS : RAW_POLL_MS });
const view = document.getElementById("view");
let current = null;
let currentKey = null;
let seq = 0; // 마지막 화면 요청만 반영하려는 번호

async function show() {
  const path = location.hash.replace(/^#/, "") || "/";
  // 곡 상세 주소: #/rescene/<key>. 리센느 탭으로 보내고 key를 넘긴다.
  const detail = /^\/rescene\/(.+)$/.exec(path);
  let param = null;
  if (detail) {
    try { param = decodeURIComponent(detail[1]); } catch (e) { param = null; }
  }
  const route = detail && param ? ROUTES["/rescene"] : ROUTES[path];
  if (!route) {
    location.replace("#/");
    return;
  }
  for (const a of document.querySelectorAll("[data-route]")) {
    if (a.dataset.route === route.key) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.title = route.key === "main" ? "리센느 차트" : `${route.title} · 리센느 차트`;
  closeMore();
  // 탭이 그대로이고 상세만 바뀌면 다시 그리지 않고 상세만 연다.
  if (current && currentKey === route.key && typeof current.open === "function") {
    seq++;
    current.open(param);
    return;
  }
  const my = ++seq;
  let mod;
  try {
    mod = await import(`./tabs/${route.key}.js`);
  } catch (e) {
    if (my !== seq) return;
    console.warn("화면 불러오기 실패", e);
    current = null;
    currentKey = null;
    view.replaceChildren();
    const p = document.createElement("p");
    p.className = "placeholder";
    p.textContent = "화면을 불러오지 못했습니다";
    view.appendChild(p);
    return;
  }
  if (my !== seq) return; // 그 사이 다른 탭으로 바뀌었다
  current = mod;
  currentKey = route.key;
  view.replaceChildren();
  mod.mount(view, store, param);
}

// 시계
const clockEl = document.getElementById("clock");
function tick() {
  const now = new Date();
  clockEl.textContent = clock(now);
  clockEl.dateTime = now.toISOString();
}
tick();
setInterval(tick, 1000);

// 테마
const root = document.documentElement;
function themeLabel() {
  return root.dataset.theme === "dark" ? "☀ 라이트 모드" : "☾ 다크 모드";
}
function paintThemeButtons() {
  const label = themeLabel();
  for (const b of document.querySelectorAll("[data-theme-toggle]")) {
    // 작은 단추(data-compact)는 그림 글자만 보이고, 이름은 읽기용으로 둔다.
    b.textContent = "compact" in b.dataset ? label.split(" ")[0] : label;
    b.setAttribute("aria-label", label.replace(/^\S+ /, ""));
    b.title = label.replace(/^\S+ /, "");
  }
}
for (const b of document.querySelectorAll("[data-theme-toggle]")) {
  b.addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) { /* 저장 불가여도 이번 화면은 바뀐다 */ }
    paintThemeButtons();
  });
}
paintThemeButtons();

// 더보기
const moreBtn = document.getElementById("more-btn");
const moreSheet = document.getElementById("more-sheet");
function closeMore() {
  moreSheet.hidden = true;
  moreBtn.setAttribute("aria-expanded", "false");
}
moreBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const open = moreSheet.hidden;
  moreSheet.hidden = !open;
  moreBtn.setAttribute("aria-expanded", String(open));
});
document.addEventListener("click", (e) => {
  if (!moreSheet.hidden && !moreSheet.contains(e.target)) closeMore();
});

// 상태 점과 창
const dot = document.getElementById("status-dot");
let pop = null;

function paintStatus() {
  const latest = store.get("latest.json");
  const s = statusLevel(latest, new Date());
  if (dot.dataset.state !== s.level) dot.dataset.state = s.level;
  if (dot.title !== s.reason) dot.title = s.reason;
  if (pop) paintPop(latest, s);
}

function paintPop(latest, s) {
  pop.replaceChildren();
  const h = document.createElement("h2");
  h.textContent = s.reason;
  const sub = document.createElement("div");
  sub.className = "sub";
  sub.textContent = latest && latest.updated_at ? `마지막 갱신 ${latest.updated_at.replace("T", " ").replace(/\+.*$/, "")}` : "마지막 갱신 없음";
  const ul = document.createElement("ul");
  for (const r of sourceRows(latest)) {
    const li = document.createElement("li");
    const d = document.createElement("span");
    d.className = "dot";
    d.dataset.s = r.status;
    const name = document.createElement("span");
    name.textContent = r.label;
    const last = document.createElement("span");
    last.className = "last";
    last.textContent = r.last;
    li.append(d, name, last);
    ul.appendChild(li);
  }
  pop.append(h, sub, ul);
}

function closePop() {
  if (pop) { pop.remove(); pop = null; }
}
dot.addEventListener("click", (e) => {
  e.stopPropagation();
  if (pop) { closePop(); return; }
  pop = document.createElement("div");
  pop.className = "status-pop";
  pop.setAttribute("role", "dialog");
  pop.setAttribute("aria-label", "수집 상태");
  pop.addEventListener("click", (ev) => ev.stopPropagation());
  document.body.appendChild(pop);
  paintStatus();
});
document.addEventListener("click", closePop);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closePop(); });

store.on(() => {
  paintStatus();
  if (current && typeof current.update === "function") current.update(store);
});
setInterval(paintStatus, 10000); // 시간 때문에 바뀌는 상태(정각 대기, 수집 지연)
paintStatus();
store.start();

window.addEventListener("hashchange", show);
show();

// 메뉴 찾기
mountFinder();

// 새로운 알림
mountNotices(store);
