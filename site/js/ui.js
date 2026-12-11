// 탭들이 함께 쓰는 작은 화면 도구.

export function flash(el) {
  el.classList.remove("flash");
  void el.offsetWidth; // 같은 클래스를 다시 붙여도 애니메이션이 다시 돈다
  el.classList.add("flash");
  setTimeout(() => el.classList.remove("flash"), 800);
}

export function albumImg(url, alt) {
  if (!url) {
    const s = document.createElement("span");
    s.className = "art empty";
    return s;
  }
  const img = document.createElement("img");
  img.className = "art";
  img.src = url;
  img.alt = alt || "";
  img.loading = "lazy";
  img.referrerPolicy = "no-referrer";
  return img;
}

// columns: [{label, cls?, render(row) -> string|Node}], rows: 객체 배열.
// opts.key(row)가 같은 줄은 다시 그릴 때 바뀐 칸만 flash.
export function renderTable(el, columns, rows, opts = {}) {
  const { rowClass, key } = opts;
  const prev = new Map();
  for (const tr of el.querySelectorAll("tbody tr[data-key]")) {
    prev.set(tr.dataset.key, [...tr.children].map((td) => td.textContent));
  }
  const table = document.createElement("table");
  table.className = "table";
  const head = table.createTHead().insertRow();
  for (const c of columns) {
    const th = document.createElement("th");
    th.textContent = c.label;
    if (c.cls) th.className = c.cls;
    head.appendChild(th);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    const k = key ? String(key(row)) : null;
    if (k !== null) tr.dataset.key = k;
    if (rowClass) {
      const rc = rowClass(row);
      if (rc) tr.className = rc;
    }
    const before = k !== null ? prev.get(k) : null;
    columns.forEach((c, i) => {
      const td = tr.insertCell();
      if (c.cls) td.className = c.cls;
      const v = c.render(row);
      if (v instanceof Node) td.appendChild(v);
      else td.textContent = v == null ? "" : String(v);
      if (before && before[i] !== td.textContent) flash(td);
    });
  }
  el.replaceChildren(table);
}

// uPlot 꺾은선. opts는 uPlot 옵션이고 data는 opts.data로 받는다(없으면 빈 그래프).
export function lineChart(el, opts) {
  const { data = [[], []], ...rest } = opts;
  const width = el.clientWidth || 600;
  const u = new globalThis.uPlot({ width, height: 220, ...rest }, data, el);
  if (typeof ResizeObserver !== "undefined") {
    if (el._ro) el._ro.disconnect(); // 같은 요소에 다시 그리면 이전 관찰을 끊는다
    const ro = new ResizeObserver(() => u.setSize({ width: el.clientWidth || width, height: u.height }));
    ro.observe(el);
    el._ro = ro;
    const destroy = u.destroy.bind(u);
    u.destroy = () => { ro.disconnect(); if (el._ro === ro) el._ro = null; destroy(); };
  }
  return u;
}
