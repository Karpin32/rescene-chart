import { clock } from "./lib/format.js";
import { DATA_BASE } from "./config.js";

const ROUTES = {
  "/": { key: "main", title: "메인" },
  "/rescene": { key: "rescene", title: "리센느" },
  "/melon": { key: "melon", title: "멜론차트" },
  "/predict": { key: "predict", title: "예측(30분·40분·50분)" },
  "/users": { key: "users", title: "이용자" },
};

const store = {}; // Task 5의 데이터 저장소 자리
const view = document.getElementById("view");
let current = null;

async function show() {
  const path = location.hash.replace(/^#/, "") || "/";
  const route = ROUTES[path];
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
  const mod = await import(`./tabs/${route.key}.js`);
  current = mod;
  view.replaceChildren();
  mod.mount(view, store);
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
  for (const b of document.querySelectorAll("[data-theme-toggle]")) b.textContent = themeLabel();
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

// 하단 안내 문구: latest.json의 notice가 있으면 바꾼다. 실패하면 기본 문구를 둔다.
fetch(DATA_BASE + "latest.json", { cache: "no-store" })
  .then((r) => (r.ok ? r.json() : null))
  .then((j) => {
    if (j && typeof j.notice === "string" && j.notice) {
      document.getElementById("notice").textContent = j.notice;
    }
  })
  .catch(() => {});

window.addEventListener("hashchange", show);
show();
