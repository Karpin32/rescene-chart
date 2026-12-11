// 예측 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { rankChange, pct } from "./format.js";
import { isRescene } from "./melonview.js";

const MINUTES = ["30", "40", "50"];
const REDUCED_TOP = 30; // 축소 모드에서 예측을 받는 순위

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
