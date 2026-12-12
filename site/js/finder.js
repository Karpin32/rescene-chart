// "메뉴 찾기" 창. 여는 버튼은 index.html의 [data-finder-open](PC 왼쪽 메뉴, 휴대폰 더보기 안). 질문은 브라우저 안에서만 처리한다(lib/guide.js).
import { findGuide, EXAMPLES } from "./lib/guide.js";

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

export function mountFinder() {
  const openers = [...document.querySelectorAll("[data-finder-open]")];
  let lastOpener = openers[0] || null;

  const box = el("section", "finder");
  box.id = "finder";
  box.hidden = true;
  box.setAttribute("aria-label", "메뉴 찾기");

  const head = el("div", "finder-head");
  const close = el("button", "finder-close", "×");
  close.type = "button";
  close.setAttribute("aria-label", "메뉴 찾기 닫기");
  head.append(el("h2", null, "무엇을 찾으세요?"), close);

  const form = el("form", "finder-form");
  const input = el("input");
  input.type = "text";
  input.maxLength = 60;
  input.placeholder = "예: 실시간 차트 어디서 봐?";
  input.setAttribute("aria-label", "질문");
  const go = el("button", "btn", "찾기");
  go.type = "submit";
  form.append(input, go);

  const chips = el("div", "finder-chips");
  for (const q of EXAMPLES) {
    const c = el("button", "chip", q);
    c.type = "button";
    c.addEventListener("click", () => { input.value = q; answer(q); });
    chips.append(c);
  }

  const out = el("div", "finder-out");
  out.setAttribute("aria-live", "polite");
  box.append(head, form, chips, out);
  document.body.append(box);

  function answer(q) {
    const r = findGuide(q);
    out.replaceChildren(el("p", "finder-lead", r.matched ? "여기서 볼 수 있어요." : "잘 모르겠어요. 메뉴 전체를 보여 드릴게요."));
    for (const g of r.items) {
      const item = el("div", "finder-item");
      item.append(el("strong", null, g.title), el("p", null, g.desc));
      if (g.route) {
        const a = el("a", "finder-go", "바로가기 →");
        a.href = g.route;
        a.addEventListener("click", () => setOpen(false));
        item.append(a);
      }
      out.append(item);
    }
  }

  function setOpen(open) {
    box.hidden = !open;
    for (const b of openers) b.setAttribute("aria-expanded", String(open));
    if (open) input.focus();
  }

  for (const b of openers) {
    b.addEventListener("click", (e) => {
      e.stopPropagation(); // 더보기 창 바깥 클릭으로 처리되지 않게
      lastOpener = b;
      const sheet = b.closest(".more-sheet"); // 휴대폰 더보기 안에서 눌렀으면 더보기는 닫는다
      if (sheet) {
        sheet.hidden = true;
        document.getElementById("more-btn")?.setAttribute("aria-expanded", "false");
      }
      setOpen(box.hidden);
    });
  }
  const back = () => { if (lastOpener && lastOpener.offsetParent) lastOpener.focus(); };
  close.addEventListener("click", () => { setOpen(false); back(); });
  form.addEventListener("submit", (e) => { e.preventDefault(); answer(input.value); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !box.hidden) { setOpen(false); back(); }
  });
}
