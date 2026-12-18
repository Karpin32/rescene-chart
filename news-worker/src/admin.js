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
.msg{color:var(--bad);min-height:1.5em}.muted{color:var(--sub)}label{display:flex;gap:6px;align-items:center}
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
<p class="muted" id="last"></p>
<div class="card" id="modeBox"><label><input type="checkbox" id="initial"> 첫 업로드 기간 (국내 2주·해외 한 달 전 기사까지 후보로 받기)</label><p class="muted" style="margin:4px 0 0">끄면 받는 시각 기준 4일 안 된 기사만 후보로 남습니다. 첫 업로드를 마치면 끄세요.</p></div>
<div class="bar" id="tabs"></div>
<div class="bar"><button type="button" id="refresh">이 탭 지금 새로 받기</button><label><input type="checkbox" id="showHidden"> 숨긴 후보도 보기</label></div>
<p class="msg" id="msg"></p>
<section class="card"><h2 style="font-size:16px;margin:0 0 6px">후보</h2><div id="cands"></div></section>
<section class="card"><h2 style="font-size:16px;margin:0 0 6px">올린 기사</h2><div id="pubs"></div></section>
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
  const lf = S.last_fetch; $("last").textContent = lf ? "마지막 자동 받기: " + fmt(lf.at) + " (" + lf.results.map((r) => r.feed + (r.error ? " 실패" : " " + r.found + "건")).join(", ") + ")" : "아직 받은 적 없음";
  $("initial").checked = !!S.initial;
  const showHidden = $("showHidden").checked;
  const box = $("cands"); box.replaceChildren();
  const list = S.candidates.filter((c) => c.tab === tab && (showHidden || !c.hidden));
  if (!list.length) box.append(el("p", "muted", "후보가 없습니다"));
  for (const c of list) {
    const it = el("div", "item");
    const t = el("div", "t"); const a = el("a", null, c.title); a.href = c.link; a.target = "_blank"; a.rel = "noopener noreferrer"; t.append(a);
    if (c.translated) t.append(badge("한국기사 번역", "b-tr"));
    if (c.published) t.append(badge("올림", "b-pub"));
    if (c.hidden) t.append(badge("숨김", "b-hid"));
    it.append(t, meta(c));
    const row = el("div", "row");
    if (!c.published) {
      const inp = el("input"); inp.type = "url"; inp.placeholder = "원문 주소 (선택, " + c.domain + ")";
      const up = el("button", "pri", "올리기"); up.type = "button";
      up.onclick = async () => { up.disabled = true; if (await call("publish", { id: c.id, original: inp.value })) await load(); up.disabled = false; };
      row.append(inp, up);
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
    if (p.translated) t.append(badge("한국기사 번역", "b-tr"));
    t.append(badge(p.original ? "원문 링크" : "구글 링크", "b-tr"));
    it.append(t, meta(p));
    const row = el("div", "row"); const d = el("button", null, "내리기"); d.type = "button";
    d.onclick = async () => { if (confirm("이 기사를 사이트에서 내릴까요?") && await call("unpublish", { id: p.id })) await load(); };
    row.append(d); it.append(row); pb.append(it);
  }
}
$("showHidden").onchange = () => S && paint();
$("initial").onchange = async (e) => { const on = e.target.checked; if (!on && !confirm("첫 업로드 기간을 끌까요? 4일 지난 후보는 다음 받기 때 지워집니다.")) { e.target.checked = true; return; } if (await call("mode", { initial: on })) await load(); };
$("refresh").onclick = async (e) => { e.target.disabled = true; e.target.textContent = "받는 중…"; if (await call("refresh", { tab })) await load(); e.target.disabled = false; e.target.textContent = "이 탭 지금 새로 받기"; };
load();
`;
