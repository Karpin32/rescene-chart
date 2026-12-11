// 예측 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { rankChange, pct } from "./format.js";
import { isRescene } from "./melonview.js";

const MINUTES = ["30", "40", "50"];
const REDUCED_TOP = 30; // 축소 모드에서 예측을 받는 순위
const NEAR_GAP = 5; // 예측 없는 곡을 빈자리에 넣는 최대 거리

const val = (v) => (typeof v === "number" ? v : null);

function isPending(slot, rank, value) {
  if (!slot || slot.complete !== false || value !== null) return false;
  if (slot.mode === "reduced" && rank > REDUCED_TOP) return false;
  return true;
}

// doc: live/predict.json
export function predictRows(doc) {
  const slots = (doc && doc.slots) || {};
  const rows = doc && Array.isArray(doc.rows) ? doc.rows : [];
  return rows.map((e) => {
    const p = { "30": val(e.p30), "40": val(e.p40), "50": val(e.p50) };
    const latest = [p["50"], p["40"], p["30"]].find((v) => v !== null);
    const pending = {};
    for (const m of MINUTES) pending[m] = isPending(slots[m], e.rank, p[m]);
    return {
      key: e.song_id,
      rank: e.rank,
      p30: p["30"],
      p40: p["40"],
      p50: p["50"],
      move: latest === undefined ? { text: "", dir: "same" } : rankChange(e.rank - latest, false),
      art: e.album_img || null,
      title: e.title || "",
      artist: e.artist || "",
      rescene: isRescene(e),
      pending,
    };
  });
}

export function hourText(iso) {
  const m = /T(\d{2}):/.exec(typeof iso === "string" ? iso : "");
  return m ? m[1] : "";
}
const hh = hourText;

export function notice(doc) {
  const slots = (doc && doc.slots) || {};
  if (MINUTES.every((m) => !slots[m])) return `30분에 첫 예측이 나옵니다 (${hh(doc && doc.target_time)}:00 순위 예측)`;
  if (MINUTES.some((m) => slots[m] && slots[m].mode === "reduced")) return "접속 보호를 위해 상위 30곡만 예측을 받았습니다";
  return "";
}

export function hitText(h) {
  if (!h || !h.total) return "기록 없음";
  return `정확 ${pct(h.exact, h.total)} · ±1 ${pct(h.within1, h.total)} (${h.hours}시간, ${h.total}곡)`;
}

// hits.last의 곡별 줄. 리센느 곡 먼저, 그다음 원래 순서. diff는 예측 - 실제(양수면 실제가 더 위).
export function hitRows(doc, last) {
  const byId = new Map();
  for (const e of doc && Array.isArray(doc.rows) ? doc.rows : []) byId.set(e.song_id, e);
  const rows = (last && Array.isArray(last.rows) ? last.rows : []).map((r) => {
    const hasP = typeof r.predicted === "number";
    const hasA = typeof r.actual === "number";
    const d = hasP && hasA ? r.predicted - r.actual : null;
    return {
      key: r.song_id,
      title: r.title || "",
      predicted: r.predicted,
      actual: r.actual,
      predictedText: hasP ? String(r.predicted) : "",
      actualText: hasA ? String(r.actual) : "차트 밖",
      diff: d === null ? { text: "-", dir: "same" } : d === 0 ? { text: "일치", dir: "same" } : rankChange(d, false),
      rescene: isRescene(byId.get(r.song_id)),
    };
  });
  return [...rows.filter((r) => r.rescene), ...rows.filter((r) => !r.rescene)];
}

// 표 순서. 예측이 나오기 전에는 현재 순위 순서.
// 예측이 나오면 가장 최근 분(50 > 40 > 30)의 예측 순위 순서로 정렬한다.
// 그 분 예측을 다 받았는데(complete) 멜론이 예측을 주지 않은 곡(신곡 등)은 "알 수 없음"(guess)으로 표시하고,
// 예측 순위의 빈자리 중 지금 순위에 가장 가까운 자리(5칸 이내, 멀면 지금 순위 자리)에 둔다. 그래도 남는 빈자리는
// 지금 TOP100 밖 곡이 들어올 자리라 "알 수 없음" 줄(unknown)로 채운다.
// 아직 받는 중이거나 축소 모드라 예측을 받지 않은 곡은 맨 아래에 현재 순위 순서로 둔다.
// 반환 {by: "30"|"40"|"50"|null, rows: [{...predictRows 줄, pos, unknown, guess}]}
export function orderPredict(doc) {
  const rows = predictRows(doc);
  const slots = (doc && doc.slots) || {};
  const by = ["50", "40", "30"].find((m) => slots[m] && rows.some((r) => r["p" + m] !== null)) || null;
  if (!by) return { by, rows: rows.map((r) => ({ ...r, pos: r.rank, unknown: false, guess: false })) };
  const k = "p" + by;
  const slot = slots[by];
  const fill = slot.complete !== false;
  const reduced = slot.mode === "reduced";
  const has = rows.filter((r) => r[k] !== null);
  const missing = rows.filter((r) => r[k] === null).sort((a, b) => a.rank - b.rank);
  const noPred = fill ? missing.filter((r) => !(reduced && r.rank > REDUCED_TOP)) : [];
  const rest = missing.filter((r) => !noPred.includes(r));
  const placed = has.map((r) => ({ ...r, pos: r[k], unknown: false, guess: false }));
  if (fill) {
    const taken = new Set(has.map((r) => r[k]));
    const maxHas = Math.max(0, ...has.map((r) => r[k]));
    const top = Math.min(100, Math.max(maxHas, has.length + noPred.length)); // 예측을 받아야 했던 곡 수만큼 자리
    const gaps = [];
    for (let p = 1; p <= top; p++) if (!taken.has(p)) gaps.push(p);
    for (const r of noPred) {
      if (!gaps.length) { rest.push(r); continue; }
      let best = 0;
      for (let i = 1; i < gaps.length; i++) if (Math.abs(gaps[i] - r.rank) < Math.abs(gaps[best] - r.rank)) best = i;
      // 빈자리가 멀면 그 곡이 어디로 갈지 짐작하지 않고 지금 순위 자리에 둔다 (빈자리 하나는 그 곡 몫으로 뺀다)
      const near = Math.abs(gaps[best] - r.rank) <= NEAR_GAP;
      placed.push({ ...r, pos: near ? gaps[best] : r.rank, unknown: false, guess: true });
      gaps.splice(best, 1);
    }
    for (const p of gaps) placed.push(unknownRow(p));
  }
  placed.sort((a, b) => a.pos - b.pos || a.guess - b.guess || (a.rank ?? 999) - (b.rank ?? 999));
  rest.sort((a, b) => a.rank - b.rank);
  return { by, rows: [...placed, ...rest.map((r) => ({ ...r, pos: null, unknown: false, guess: false }))] };
}

function unknownRow(pos) {
  return { key: "unknown-" + pos, rank: null, p30: null, p40: null, p50: null, move: { text: "", dir: "same" },
    art: null, title: "알 수 없음", artist: "지금 TOP100 밖 곡", rescene: false,
    pending: { "30": false, "40": false, "50": false }, pos, unknown: true, guess: false };
}
