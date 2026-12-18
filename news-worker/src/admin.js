// 관리자 화면(로그인·후보 목록). 화면 글은 모두 한국어.

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const STYLE = `
:root{color-scheme:light dark;--bg:#f6f5fa;--card:#fff;--line:#e2dff0;--text:#1d1b26;--sub:#6b6880;--accent:#7b5cd6;--ok:#2e8b57;--bad:#c0392b}
@media (prefers-color-scheme:dark){:root{--bg:#15141b;--card:#1f1d28;--line:#34314a;--text:#ece9f7;--sub:#a29fb8}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,"Malgun Gothic",sans-serif;background:var(--bg);color:var(--text)}
main{max-width:920px;margin:0 auto;padding:16px}h1{font-size:20px;margin:4px 0 12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:0 0 12px}
.bar{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}
button,.btn{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--text);border-radius:8px;padding:5px 10px;cursor:pointer}
button.on{background:var(--accent);border-color:var(--accent);color:#fff}button.pri{background:var(--accent);border-color:var(--accent);color:#fff}
.item{border-top:1px solid var(--line);padding:10px 0}.item:first-child{border-top:0}
.t{font-weight:600}.t a{color:inherit}.meta{color:var(--sub);font-size:13px}
.row{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px;align-items:center}
input[type=url],input[type=password]{font:inherit;flex:1 1 260px;min-width:0;padding:5px 8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--text)}
.badge{font-size:12px;border-radius:6px;padding:1px 6px;margin-left:4px}.b-pub{background:var(--ok);color:#fff}.b-hid{background:var(--sub);color:#fff}.b-tr{border:1px solid var(--sub);color:var(--sub)}
.msg{color:var(--bad);min-height:1.5em}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-top:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}th{color:var(--sub);font-weight:600;white-space:nowrap}
tr.first td{border-top:2px solid var(--sub)}.lh{font-weight:800;white-space:nowrap}.lk{white-space:nowrap;font-weight:600}.la{font-size:12px;color:var(--sub)}.ln{color:var(--sub)}.lok{color:var(--ok);font-weight:600}.lbad{color:var(--bad);font-weight:600}.ls{white-space:nowrap;line-height:1.5}
.help{color:var(--sub);font-size:13px;margin:0 0 8px}.muted{color:var(--sub)}label{display:flex;gap:6px;align-items:center}
`;

export function loginPage(msg) {
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>뉴스 관리 · 로그인</title><style>${STYLE}</style></head><body><main>
<h1>리센느 뉴스 관리</h1><form class="card" method="post" action="/admin/login">
<p class="msg">${esc(msg || "")}</p><div class="row"><input type="password" name="password" placeholder="비밀번호" autocomplete="current-password" required autofocus><button class="pri" type="submit">들어가기</button></div>
</form></main></body></html>`;
}

export function adminPage() {
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>뉴스 관리</title><style>${STYLE}</style></head><body><main>
<div class="row" style="justify-content:space-between"><h1>리센느 뉴스 관리</h1><form method="post" action="/admin/logout"><button type="submit">나가기</button></form></div>
<div class="bar" id="views"><button type="button" id="vNews" class="on">뉴스</button><button type="button" id="vLog">수집 기록</button></div>
<div id="logView" hidden>
<section class="card"><h2 style="font-size:16px;margin:0 0 6px">수집기 실행 기록 (시작·끝·새 서버로 다시 시작)</h2>
<p class="help">수집기는 GitHub 서버에서 약 5시간 반씩 돌고 다음 실행으로 넘어갑니다. 멜론이 15분 넘게 응답하지 않으면 일찍 끝내고 새 서버에서 다시 시작하며, 그 경우 빨간색으로 남습니다.</p><div class="tw" id="runs"></div></section>
<section class="card"><div class="row" style="justify-content:space-between"><h2 style="font-size:16px;margin:0">언제 받았고 언제 사이트에 반영됐나</h2><span class="muted" id="logAt"></span></div>
<p class="help">멜론에서 받음 = 수집기가 멜론에서 새 값을 처음 받은 시각. 사이트 반영 = 그 데이터가 저장소에 올라가 사이트가 읽을 수 있게 된 시각. +분 초는 기준 시각(정각·30·40·50분)에서 지난 시간. 디시 첫 글 = 써클차트 갤러리에 그 시각 글이 처음 올라온 시각(내 PC 기록기가 켜져 있을 때 10분마다 목록 확인해 보내 줌, 며칠 비교 후 없앨 임시 기능). 리센느 곡 반영 = With·백화요란·Finest Thing이 모두 올라간 시각, 30곡 반영 = 30곡이 올라간 시각, 전체 반영 = 다 받은 시각. 빠름·느림은 디시 첫 글과 비교. 반영 시각은 반영 기록을 남기기 시작한 뒤부터 보입니다.</p>
<p class="muted" id="dcLast"></p><div class="tw" id="hours"></div></section>
</div>
<div id="newsView">
<p class="muted" id="last"></p>
<div class="card" id="modeBox"><label><input type="checkbox" id="initial"> 첫 업로드 기간 (국내 2주·해외 한 달 전 기사까지 후보로 받기)</label><p class="muted" style="margin:4px 0 0">끄면 받는 시각 기준 4일 안 된 기사만 후보로 남습니다. 첫 업로드를 마치면 끄세요.</p></div>
<div class="bar" id="tabs"></div>
<div class="bar"><button type="button" id="refresh">이 탭 지금 새로 받기</button><label><input type="checkbox" id="showHidden"> 숨긴 후보도 보기</label></div>
<p class="msg" id="msg"></p>
<section class="card"><h2 style="font-size:16px;margin:0 0 6px">후보</h2><div id="cands"></div></section>
<section class="card"><h2 style="font-size:16px;margin:0 0 6px">올린 기사</h2><div id="pubs"></div></section>
</div>
</main><script src="/admin/app.js"></script></body></html>`;
}

// 관리자 화면 스크립트. 글은 모두 textContent로 넣는다(기사 제목에 HTML이 섞여도 실행되지 않게).
export const ADMIN_JS = `
"use strict";
const $ = (id) => document.getElementById(id);
let S = null, tab = "kr";
const fmt = (iso) => { if (!iso) return "날짜 없음"; const d = new Date(iso); return d.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }); };
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
async function call(action, body) {
  $("msg").textContent = "";
  const r = await fetch("/admin/api/" + action, { method: body ? "POST" : "GET", headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 401) { location.reload(); return null; }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { $("msg").textContent = j.error || ("오류 " + r.status); return null; }
  return j;
}
async function load() { const j = await call("state"); if (j) { S = j; paint(); } }
function badge(text, cls) { return el("span", "badge " + cls, text); }
function meta(c) { return el("div", "meta", c.country + " · " + c.outlet + " · " + fmt(c.date)); }
function paint() {
  const tb = $("tabs"); tb.replaceChildren();
  for (const t of S.tabs) { const n = S.candidates.filter((c) => c.tab === t.key && !c.hidden && !c.published).length; const b = el("button", t.key === tab ? "on" : "", t.name + (n ? " (" + n + ")" : "")); b.type = "button"; b.onclick = () => { tab = t.key; paint(); }; tb.append(b); }
  const lf = S.last_fetch; $("last").textContent = lf ? "마지막 자동 받기: " + fmt(lf.at) + (lf.colo ? " · " + lf.colo + " 서버" : "") + " (" + lf.results.map((r) => r.feed + (r.error ? " 실패" : " " + r.found + "건")).join(", ") + ")" : "아직 받은 적 없음";
  $("initial").checked = !!S.initial;
  const showHidden = $("showHidden").checked;
  const box = $("cands"); box.replaceChildren();
  const list = S.candidates.filter((c) => c.tab === tab && (showHidden || !c.hidden));
  if (!list.length) box.append(el("p", "muted", "후보가 없습니다"));
  for (const c of list) {
    const it = el("div", "item");
    const t = el("div", "t"); const a = el("a", null, c.title); a.href = c.link; a.target = "_blank"; a.rel = "noopener noreferrer"; t.append(a);
    if (c.translated) t.append(badge(c.translated === "mixed" ? "번역 섞인 매체" : "번역 매체", "b-tr"));
    if (c.published) t.append(badge("올림", "b-pub"));
    if (c.hidden) t.append(badge("숨김", "b-hid"));
    it.append(t, meta(c));
    const row = el("div", "row");
    if (!c.published) {
      const inp = el("input"); inp.type = "url"; inp.placeholder = "원문 주소 (선택, " + c.domain + ")";
      const tr = el("label"); const cb = el("input"); cb.type = "checkbox"; cb.checked = c.translated === true; tr.append(cb, document.createTextNode("번역 기사"));
      const up = el("button", "pri", "올리기"); up.type = "button";
      up.onclick = async () => { up.disabled = true; if (await call("publish", { id: c.id, original: inp.value, translated: cb.checked })) await load(); up.disabled = false; };
      row.append(inp, tr, up);
    }
    const h = el("button", null, c.hidden ? "숨김 풀기" : "숨기기"); h.type = "button";
    h.onclick = async () => { if (await call(c.hidden ? "unhide" : "hide", { id: c.id })) await load(); };
    row.append(h); it.append(row); box.append(it);
  }
  const pb = $("pubs"); pb.replaceChildren();
  const pubs = S.published.filter((p) => p.tab === tab);
  if (!pubs.length) pb.append(el("p", "muted", "올린 기사가 없습니다"));
  for (const p of pubs) {
    const it = el("div", "item");
    const t = el("div", "t"); const a = el("a", null, p.title); a.href = p.link; a.target = "_blank"; a.rel = "noopener noreferrer"; t.append(a);
    if (p.translated) t.append(badge("번역 기사", "b-tr"));
    t.append(badge(p.original ? "원문 링크" : "구글 링크", "b-tr"));
    it.append(t, meta(p));
    const row = el("div", "row");
    const tr = el("label"); const cb = el("input"); cb.type = "checkbox"; cb.checked = p.translated === true; tr.append(cb, document.createTextNode("번역 기사"));
    cb.onchange = async () => { if (await call("translated", { id: p.id, translated: cb.checked })) await load(); else cb.checked = !cb.checked; };
    row.append(tr);
    const d = el("button", null, "내리기"); d.type = "button";
    d.onclick = async () => { if (confirm("이 기사를 사이트에서 내릴까요?") && await call("unpublish", { id: p.id })) await load(); };
    row.append(d); it.append(row); pb.append(it);
  }
}
$("showHidden").onchange = () => S && paint();
$("initial").onchange = async (e) => { const on = e.target.checked; if (!on && !confirm("첫 업로드 기간을 끌까요? 4일 지난 후보는 다음 받기 때 지워집니다.")) { e.target.checked = true; return; } if (await call("mode", { initial: on })) await load(); };
$("refresh").onclick = async (e) => { e.target.disabled = true; e.target.textContent = "받는 중…"; if (await call("refresh", { tab })) await load(); e.target.disabled = false; e.target.textContent = "이 탭 지금 새로 받기"; };

// ---- 수집 기록 ----
let logTimer = null;
const hms = (s) => (typeof s === "string" && s.length >= 19 ? s.slice(11, 19) : "");
function after(s, hh, mm) {
  if (!hms(s)) return "";
  const [h, m, sec] = hms(s).split(":").map(Number);
  let d = (h * 3600 + m * 60 + sec) - (Number(hh) * 3600 + Number(mm) * 60);
  if (d < -43200) d += 86400;
  if (d < 0) return "";
  return "+" + Math.floor(d / 60) + "분 " + (d % 60) + "초";
}
const mmss = (sec) => { const m = Math.floor(sec / 60); return m ? m + "분 " + (sec % 60) + "초" : sec + "초"; };
const diffSec = (a, b) => (!hms(a) || !hms(b) ? null : Math.round((Date.parse(a) - Date.parse(b)) / 1000));
function timeBox(s, hh, mm) { const d = el("div"); d.append(el("div", null, hms(s)), el("div", "la", after(s, hh, mm))); return d; }
function timeCell(s, hh, mm) { return s ? timeBox(s, hh, mm) : el("span", "ln", "없음"); }
function cmpCell(at, r, why) {
  if (!at) return el("span", "ln", why);
  const box = timeBox(at, r.hh, r.mm);
  const d = r.dc ? diffSec(at, r.dc) : null;
  if (d === null) box.append(el("div", "ln", "디시 글 없음"));
  else if (d === 0) box.append(el("div", "lok", "디시와 같음"));
  else box.append(el("div", d < 0 ? "lok" : "lbad", d < 0 ? mmss(-d) + " 빠름" : mmss(d) + " 느림"));
  return box;
}
const isPast = (r) => Date.parse(r.date + "T" + r.hh + ":" + r.mm + ":00+09:00") + 600000 < Date.now();
const waitText = (r) => (r.collected || isPast(r) ? "없음" : "아직");
function dcCell(r) { return r.dc ? timeBox(r.dc, r.hh, r.mm) : el("span", "ln", r.reflected || r.collected || isPast(r) ? "디시 글 없음" : "아직"); }
function allCell(r) {
  const box = cmpCell(r.reflected, r, waitText(r));
  if (r.reflected && r.fullRows != null) box.append(el("div", "la", r.fullRows + "곡" + (r.complete === false ? " (다 못 받음)" : "")));
  return box;
}
function songsCell(p) {
  if (!p.songs) return el("span", "ln", p.collected ? "받는 중" : "없음");
  const box = el("div", "ls");
  for (const [name, v] of Object.entries(p.songs)) {
    const ok = typeof v === "number"; const now = p.songs_rank && p.songs_rank[name];
    const t = v === "없음" ? "TOP100 밖" : ok ? "예측 " + v + "위" : "예측 안 옴";
    box.append(el("div", ok ? "lok" : v === "없음" ? "ln" : "lbad", name + ": " + t + (now ? " (지금 " + now + "위)" : "")));
  }
  return box;
}
function hourRows(doc) {
  const rows = [];
  for (const h of [...(doc.hours || [])].reverse()) {
    const hh = (h.hour.match(/(\\d{2})시/) || [])[1] || "00"; const date = h.hour.slice(0, 10);
    rows.push({ first: true, hour: h.hour, kind: "멜론 TOP100 (정각)", date, hh, mm: "00", collected: h.top100.collected, reflected: h.top100.reflected, dc: h.top100.dc });
    rows.push({ hour: "", kind: "이용자수", date, hh, mm: "00", collected: h.users.collected, reflected: h.users.reflected, dc: h.users.dc });
    for (const m of ["30", "40", "50"]) {
      const p = h.predict[m] || {};
      rows.push({ hour: "", kind: m + "분 예측", date, hh, mm: m, collected: p.collected, reflected: p.full, fullRows: p.full_rows, complete: p.complete, predict: p, dc: p.dc });
    }
  }
  return rows;
}
const COLS = [
  ["시각", "lh", (r) => r.hour], ["항목", "lk", (r) => r.kind],
  ["멜론에서 받음", "", (r) => timeCell(r.collected, r.hh, r.mm)], ["디시 첫 글", "", dcCell],
  ["리센느 곡 반영", "", (r) => (r.predict ? cmpCell(r.predict.rescene, r, r.predict.full ? "리센느 곡 없음" : waitText(r)) : "")],
  ["30곡 반영", "", (r) => (r.predict ? cmpCell(r.predict.at30, r, r.predict.full ? r.fullRows + "곡만 받음" : waitText(r)) : "")],
  ["전체 반영", "", allCell],
  ["With · 백화요란 · Finest Thing 예측", "", (r) => (r.predict ? songsCell(r.predict) : "")],
];
function table(cols, rows, rowCls) {
  const t = el("table"); const hr = el("tr");
  for (const [label] of cols) hr.append(el("th", null, label));
  const th = el("thead"); th.append(hr); const tb = el("tbody");
  for (const r of rows) {
    const tr = el("tr", rowCls ? rowCls(r) : "");
    for (const [, cls, f] of cols) { const td = el("td", cls); const v = f(r); if (v instanceof Node) td.append(v); else td.textContent = v == null ? "" : String(v); tr.append(td); }
    tb.append(tr);
  }
  t.append(th, tb); return t;
}
const EVENT_TEXT = { start: "실행 시작", end: "실행 끝 (정상 교대)", restart: "새 서버로 다시 시작", update: "새 코드로 교대" };
async function loadLog() {
  const j = await call("log"); if (!j) { $("logAt").textContent = "불러오지 못했습니다"; return; }
  $("logAt").textContent = fmt(j.generated_at) + " 기준";
  const dl = j.dc_last;
  $("dcLast").textContent = dl ? "디시 시각 마지막으로 받음(내 PC 기록기): " + fmt(dl.at) + " (" + dl.found + "건" + (dl.pc_error ? ", PC에서 디시 확인 실패: " + dl.pc_error : "") + ")" : "디시 시각을 아직 받지 못했습니다 (PC에서 수집 기록기를 켜야 10분마다 옵니다)";
  const runs = j.runs || [];
  $("runs").replaceChildren(runs.length ? table([
    ["시각", "lh", (e) => (e.at || "").replace("T", " ").slice(0, 19)],
    ["내용", "lk", (e) => el("span", e.event === "restart" ? "lbad" : "", EVENT_TEXT[e.event] || e.event)],
    ["자세히", "", (e) => e.detail || ""], ["실행 번호", "", (e) => e.run || ""],
  ], runs) : el("p", "muted", "아직 기록이 없습니다"));
  $("hours").replaceChildren(table(COLS, hourRows(j), (r) => (r.first ? "first" : "")));
}
function view(v) {
  $("vNews").className = v === "news" ? "on" : ""; $("vLog").className = v === "log" ? "on" : "";
  $("newsView").hidden = v !== "news"; $("logView").hidden = v !== "log";
  clearInterval(logTimer); logTimer = null;
  if (v === "log") { loadLog(); logTimer = setInterval(() => { if (!document.hidden) loadLog(); }, 60000); }
}
$("vNews").onclick = () => view("news");
$("vLog").onclick = () => view("log");
load();
`;
