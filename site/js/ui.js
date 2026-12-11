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
  // 열에 group이 있으면 머리를 두 줄로: 윗줄은 같은 group끼리 묶은 칸, 아랫줄은 각 열 이름.
  // group이 없는 열은 두 줄을 한 칸으로 합친다.
  const thead = table.createTHead();
  const grouped = columns.some((c) => c.group);
  const head = thead.insertRow();
  const sub = grouped ? thead.insertRow() : null;
  for (let i = 0; i < columns.length; i++) {
    const c = columns[i];
    const th = document.createElement("th");
    if (c.cls) th.className = c.cls;
    if (!grouped) {
      th.textContent = c.label;
      head.appendChild(th);
      continue;
    }
    if (!c.group) {
      th.textContent = c.label;
      th.rowSpan = 2;
      head.appendChild(th);
      continue;
    }
    if (i === 0 || columns[i - 1].group !== c.group) {
      let span = 1;
      while (i + span < columns.length && columns[i + span].group === c.group) span++;
      const g = document.createElement("th");
      if (c.groupIcon) {
        const img = document.createElement("img");
        img.src = c.groupIcon;
        img.alt = "";
        img.className = "th-icon";
        g.append(img);
      }
      g.append(c.group);
      g.colSpan = span;
      g.className = "th-group" + (c.cls ? " " + c.cls : "");
      head.appendChild(g);
    }
    th.textContent = c.label;
    th.classList.add("th-sub");
    sub.appendChild(th);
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
