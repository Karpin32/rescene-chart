// "새로운 알림" 상자. [data-notices] 자리마다 같은 목록을 그린다 (PC 왼쪽 메뉴, 모바일 더보기).
import { collectEvents, mergeNotices, noticeTime } from "./lib/notices.js";

const FLASH_MS = 7000;

function events(store) {
  return collectEvents({
    latest: store.get("latest.json"),
    top100: store.get("live/top100.json"),
    predict: store.get("live/predict.json"),
  });
}

function paintBox(box, state, flash) {
  box.classList.toggle("notice-alert", flash.size > 0);
  const list = document.createElement("ul");
  list.className = "notice-list";
  if (!state || !state.items.length) {
    const li = document.createElement("li");
    li.className = "notice-empty";
    li.textContent = state ? "아직 알림이 없습니다" : "불러오는 중";
    list.appendChild(li);
  }
  for (const n of state ? state.items : []) {
    const li = document.createElement("li");
    li.className = "notice-item" + (n.fresh ? " fresh" : "") + (flash.has(n.id) ? " notice-flash" : "");
    const head = document.createElement("div");
    head.className = "notice-head";
    const title = document.createElement("strong");
    title.textContent = n.title;
    head.appendChild(title);
    const t = noticeTime(n);
    if (t) {
      const time = document.createElement("time");
      time.textContent = t;
      head.appendChild(time);
    }
    const text = document.createElement("p");
    text.textContent = n.text;
    const go = document.createElement("a");
    go.className = "notice-go";
    go.href = n.route;
    go.textContent = "바로가기 →";
    go.dataset.noticeId = n.id;
    li.append(head, text, go);
    list.appendChild(li);
  }
  const h = box.querySelector(".notice-title");
  box.replaceChildren(h, list);
}

export function mountNotices(store) {
  const boxes = [...document.querySelectorAll("[data-notices]")];
  const moreBtn = document.getElementById("more-btn");
  let state = null;
  let ready = false;
  let flash = new Set(); // 방금 들어온 알림: FLASH_MS 동안 눈에 띄게
  let flashTimer = null;

  function paint() {
    for (const b of boxes) paintBox(b, ready ? state : null, flash);
    const fresh = !!(state && state.items.some((n) => n.fresh));
    if (moreBtn) moreBtn.classList.toggle("has-notice", fresh);
  }

  function update() {
    if (!ready) return;
    const next = mergeNotices(state, events(store));
    if (next === state) return;
    const old = new Set(state ? state.items.map((n) => n.id) : []);
    for (const n of next.items) if (n.fresh && !old.has(n.id)) flash.add(n.id);
    state = next;
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => { flash = new Set(); paint(); }, FLASH_MS);
    paint();
  }

  // 바로가기를 누르면 그 알림은 새것 표시를 끈다.
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[data-notice-id]");
    if (!a || !state) return;
    const id = a.dataset.noticeId;
    if (!state.items.some((n) => n.id === id && n.fresh)) return;
    state = { ...state, items: state.items.map((n) => (n.id === id ? { ...n, fresh: false } : n)) };
    paint();
  });

  paint();
  store.on(update);
  // 첫 확인이 끝난 뒤의 데이터를 "이미 있던 것"으로 친다 (먼저 온 파일 때문에 나머지가 새것처럼 뜨지 않게).
  store.check().then(() => {
    ready = true;
    state = mergeNotices(null, events(store));
    paint();
  });
}
