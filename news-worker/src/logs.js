// 관리자 페이지 "수집 기록": 언제 받았고 언제 사이트에 반영됐나 + 수집기 실행 기록 + 디시 첫 글 비교.
// 반영 시각은 수집기가 쌓는 log/reflect.json, 멜론에서 받은 시각은 timing/<월>.json, 실행 기록은 run_events.json(모두 data 브랜치).
// 디시 비교는 사용자가 며칠 비교한 뒤 지우기로 한 임시 기능(2026-12-18).
// 워커에서 디시를 받으면 403으로 막혀(우회하지 않음), 사용자 PC 기록기가 모은 제목·시각을 /dc/upload로 보내 준다.

export const DATA_RAW = "https://raw.githubusercontent.com/Karpin32/rescene-chart/data/";
export const DC_KEEP_MS = 3 * 86400000;
export const SHOW_HOURS = 48;

const ROW = /<tr class="ub-content[^"]*"[^>]*data-no="(\d+)"[^>]*>([\s\S]*?)<\/tr>/g;
const TITLE = /class="gall_tit[^"]*"[\s\S]*?<a[^>]*>([\s\S]*?)<\/a>/;
const DATE = /class="gall_date"\s+title="([^"]+)"/;
const STAMP = /^\[\d\d:\d\d\]/;
const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };
const unesc = (s) => s.replace(/&(#\d+|#x[0-9a-f]+|[a-z]+);/gi, (m, e) =>
  e[0] === "#" ? String.fromCodePoint(e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)) : ENT[e.toLowerCase()] ?? m);

// 디시 목록에서 "[HH:MM] ..." 제목 글의 번호·시각·제목만
export function parseDc(page) {
  const out = [];
  for (const m of page.matchAll(ROW)) {
    const t = TITLE.exec(m[2]);
    const d = DATE.exec(m[2]);
    if (!t || !d) continue;
    const title = unesc(t[1].replace(/<[^>]+>/g, "")).trim();
    if (STAMP.test(title)) out.push({ no: m[1], at: d[1], title: title.slice(0, 60) });
  }
  return out;
}

// "2026-12-18 13:04:05"(한국 시각) -> 밀리초
const kstMs = (s) => Date.parse(String(s).replace(" ", "T") + "+09:00");

// PC 기록기가 보낸 디시 시각만 받아들인다(모양이 다르면 버림).
const AT = /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/;
export const DC_UPLOAD_MAX = 1000;
export function cleanDcRows(rows) {
  if (!Array.isArray(rows)) return [];
  const out = [];
  for (const x of rows.slice(-DC_UPLOAD_MAX)) {
    if (!x || typeof x !== "object") continue;
    const no = String(x.no ?? ""), at = String(x.at ?? ""), title = String(x.title ?? "").trim().slice(0, 60);
    if (/^\d{1,12}$/.test(no) && AT.test(at) && STAMP.test(title)) out.push({ no, at, title });
  }
  return out;
}

export function mergeDc(old, fresh, nowMs) {
  const by = new Map();
  for (const x of old || []) by.set(x.no, x);
  for (const x of fresh) by.set(x.no, x);
  return [...by.values()].filter((x) => nowMs - kstMs(x.at) < DC_KEEP_MS).sort((a, b) => a.at.localeCompare(b.at));
}

// (날짜, 제목) -> 첫 글 시각(ISO, +09:00)
export function dcIndex(rows) {
  const out = new Map();
  for (const x of [...(rows || [])].sort((a, b) => a.at.localeCompare(b.at))) {
    const key = `${x.at.slice(0, 10)}|${x.title.trim()}`;
    if (!out.has(key)) out.set(key, x.at.replace(" ", "T") + "+09:00");
  }
  return out;
}

const pad = (n) => String(n).padStart(2, "0");

// 한국 시각 기준 시(hour) 목록: 최근 SHOW_HOURS시간
function hoursBack(nowMs, n) {
  const out = [];
  const base = Math.floor((nowMs + 9 * 3600000) / 3600000) * 3600000; // KST 정시(UTC로 계산)
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(base - i * 3600000);
    out.push({ d: `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`, hh: pad(d.getUTCHours()) });
  }
  return out;
}

// overnight_log.py와 같은 모양의 {hours:[...]}를 만든다.
export function buildLog({ reflect, timing, dc, nowMs, hours = SHOW_HOURS }) {
  const fresh = new Map();
  for (const t of timing || []) if (t && typeof t === "object") fresh.set(`${t.item}|${t.target}`, t.first_fresh);
  const dcx = dcIndex(dc);
  const rh = (reflect && reflect.hours) || {};
  const rows = [];
  for (const { d, hh } of hoursBack(nowMs, hours)) {
    const r = rh[`${d} ${hh}`] || {};
    const tgt = `${d}T${hh}:00+09:00`;
    const row = {
      hour: `${d} ${hh}시`,
      top100: { collected: fresh.get(`melon_top100|${tgt}`) || null, dc: dcx.get(`${d}|[${hh}:00] 멜론 TOP 100`) || null, reflected: r.top100 || null },
      users: { collected: fresh.get(`melon_chart_graph|${tgt}`) || null, dc: dcx.get(`${d}|[${hh}:00] 멜론 이용자수 추이`) || null, reflected: r.users || null },
      predict: {},
    };
    for (const m of ["30", "40", "50"]) {
      const p = (r.predict && r.predict[m]) || {};
      row.predict[m] = {
        collected: fresh.get(`melon_report|${d}T${hh}:${m}+09:00`) || null,
        early: p.early || null, early_rows: p.early_rows ?? null,
        full: p.full || null, full_rows: p.full_rows ?? null, complete: p.complete ?? null,
        songs: p.songs || null, songs_rank: p.songs_rank || null,
        dc: dcx.get(`${d}|[${hh}:${m}] 멜론 TOP 100 다음 순위 예측`) || null,
        rescene: p.rescene || null, at30: p.at30 || null,
      };
    }
    rows.push(row);
  }
  return { hours: rows, reflect_updated: (reflect && reflect.updated_at) || null };
}

export function timingMonths(nowMs) {
  const d = new Date(nowMs + 9 * 3600000);
  const cur = `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}`;
  const p = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - 1, 1));
  const prev = `${p.getUTCFullYear()}-${pad(p.getUTCMonth() + 1)}`;
  return d.getUTCDate() <= 2 ? [prev, cur] : [cur]; // 달이 바뀐 직후엔 지난달 파일도 본다
}
