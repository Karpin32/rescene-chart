// 예측 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { rankChange } from "./format.js";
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

const HOLD_MS = 20 * 60 * 1000; // 예측 대상 시각 + 20분까지 보여 준다

// 이 예측이 이제 지울 때(대상 시각 + 20분이 지남)인지. 시각을 읽을 수 없으면 지우지 않는다.
export function predictExpired(doc, now) {
  const t = Date.parse((doc && doc.target_time) || "");
  return Number.isFinite(t) && now >= t + HOLD_MS;
}

// 예측을 지운 동안 보여 줄 안내. now의 한국 시각 다음 정각을 예측 대상으로 적는다.
export function waitText(now) {
  const h = (new Date(now + 9 * 3600000).getUTCHours() + 1) % 24;
  return `30분에 새 예측이 나옵니다 (${String(h).padStart(2, "0")}:00 순위 예측)`;
}

export function notice(doc) {
  const slots = (doc && doc.slots) || {};
  if (MINUTES.every((m) => !slots[m])) return `30분에 첫 예측이 나옵니다 (${hh(doc && doc.target_time)}:00 순위 예측)`;
  if (MINUTES.some((m) => slots[m] && slots[m].mode === "reduced")) return "접속 보호를 위해 상위 30곡만 예측을 받았습니다";
  return "";
}

// 표 순서. want가 없을 때 예측이 나오기 전에는 현재 순위 순서.
// 예측이 나오면 가장 최근 분(50 > 40 > 30)의 예측 순위 순서로 정렬한다.
// 그 분 예측을 다 받았는데(complete) 멜론이 예측을 주지 않은 곡(신곡 등)은 "알 수 없음"(guess)으로 표시하고,
// 예측 순위의 빈자리 중 지금 순위에 가장 가까운 자리(5칸 이내, 멀면 지금 순위 자리)에 둔다. 그래도 남는 빈자리는
// 지금 TOP100 밖 곡이 들어올 자리라 "알 수 없음" 줄(unknown)로 채운다.
// 아직 받는 중이거나 축소 모드라 예측을 받지 않은 곡은 맨 아래에 현재 순위 순서로 둔다.
// 반환 {by: "30"|"40"|"50"|null, rows: [{...predictRows 줄, pos, unknown, guess}]}
// want("30"|"40"|"50")를 주면 그 분 예측으로만 정렬하고, 변동도 그 분 예측과 비교한다.
// 그 분 예측이 아직 없으면 {by: null, rows: []}.
export function orderPredict(doc, want) {
  let rows = predictRows(doc);
  const slots = (doc && doc.slots) || {};
  const ready = (m) => slots[m] && rows.some((r) => r["p" + m] !== null);
  if (want) {
    if (!ready(want)) return { by: null, rows: [] };
    rows = rows.map((r) => {
      const p = r["p" + want];
      return { ...r, move: p === null ? { text: "", dir: "same" } : rankChange(r.rank - p, false) };
    });
  }
  const by = want || ["50", "40", "30"].find(ready) || null;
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

export const SLOT_COUNT = 100;

// 1~100위 자리를 미리 깔아 둔 표. 예측이 들어오는 대로 그 예측 순위 자리에 곡을 넣는다.
// state: "wait"(그 분 예측 전) | "loading"(받는 중) | "done"(다 받음)
// 다 받은 뒤에는 orderPredict처럼 알 수 없음 자리도 채우고, 예측을 받지 않은 곡(축소 모드, 자리가 먼 알 수 없음 곡)은
// 100줄 아래에 붙인다. 그래도 비는 자리는 "알 수 없음" 줄이다.
// 같은 예측 순위가 둘이면 그 자리 바로 아래에 이어 붙인다. key는 자리 기준이라 곡이 들어오면 그 줄이 반짝인다.
export function fixedSlots(doc, want) {
  const slot = doc && doc.slots ? doc.slots[want] : null;
  const state = !slot ? "wait" : slot.complete === false ? "loading" : "done";
  const o = slot ? orderPredict(doc, want) : { by: null, rows: [] };
  const groups = new Map();
  const extra = [];
  for (const r of o.rows) {
    if (r.pos == null || r.pos < 1 || r.pos > SLOT_COUNT) {
      if (r.pos != null || state === "done") extra.push(r); // 받는 중인 곡은 예측이 오면 자리로 들어온다
      continue;
    }
    // 빈자리가 멀어 지금 순위 자리에 둔 예측 없는 곡(guess)은 그 자리에 이미 예측된 곡이 있으면 아래로 뺀다
    if (r.guess && groups.has(r.pos)) { extra.push(r); continue; }
    if (!groups.has(r.pos)) groups.set(r.pos, []);
    groups.get(r.pos).push(r);
  }
  const rows = [];
  for (let p = 1; p <= SLOT_COUNT; p++) {
    const g = groups.get(p);
    if (!g) { rows.push(state === "done" ? { ...unknownRow(p), artist: "예측을 받지 못한 자리", slotKey: "slot-" + p } : emptySlot(p, state === "loading")); continue; }
    g.forEach((r, i) => rows.push({ ...r, slotKey: i ? `slot-${p}-${i}` : `slot-${p}` }));
  }
  extra.forEach((r, i) => rows.push({ ...r, slotKey: `extra-${i}-${r.key}` }));
  return { by: o.by, state, rows };
}

function emptySlot(pos, loading) {
  return { key: "empty-" + pos, slotKey: "slot-" + pos, rank: null, p30: null, p40: null, p50: null,
    move: { text: "", dir: "same" }, art: null, title: "", artist: "", rescene: false,
    pending: { "30": false, "40": false, "50": false }, pos, unknown: false, guess: false, empty: true, loading };
}
