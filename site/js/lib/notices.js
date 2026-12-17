// 새 알림 계산 (순수 함수). 데이터 파일에서 "반영된 차트" 사건을 뽑고, 화면에 보일 목록을 만든다.
// 알림 대상: 30·40·50분 예측, 멜론 TOP100, 멜론 일간 순위.

export const NOTICE_LIMIT = 2;
const PREDICT_SLOTS = ["30", "40", "50"];

// "2026-12-12T23:00+09:00" -> { y, mo, d, h, mi } (KST 표기 그대로)
function parts(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(iso || ""));
  if (!m) return null;
  return { y: +m[1], mo: +m[2], d: +m[3], h: +m[4], mi: +m[5] };
}

function hourLabel(iso) {
  const p = parts(iso);
  return p ? `${p.h}시` : "";
}

// 예측 사건: 그 분의 예측이 처음 올라오기 시작하면 하나. 같은 분·같은 시각이면 같은 id.
function predictEvents(predict) {
  const out = [];
  const slots = predict && predict.slots;
  if (!slots) return out;
  for (const m of PREDICT_SLOTS) {
    const s = slots[m];
    if (!s || !s.time || !parts(s.time)) continue;
    const target = hourLabel(predict.target_time);
    out.push({
      id: `predict-${m}-${s.time}`,
      kind: "predict",
      sort: s.time,
      title: `${m}분 예측`,
      text: target ? `${target} 순위 ${m}분 예측이 올라왔습니다` : `${m}분 예측이 올라왔습니다`,
      when: s.time,
      route: "#/predict",
    });
  }
  return out;
}

function top100Event(top100) {
  const t = top100 && top100.rank_time;
  if (!parts(t)) return [];
  return [{
    id: `top100-${t}`,
    kind: "top100",
    sort: t,
    title: "멜론 TOP100",
    text: `${hourLabel(t)} 순위가 반영되었습니다`,
    when: t,
    route: "#/melon",
  }];
}

// 멜론 일간: latest.json의 곡별 melon_daily 중 가장 늦은 기준일.
function melonDailyEvent(latest) {
  const plat = latest && latest.platforms;
  if (!plat || typeof plat !== "object") return [];
  let best = null;
  for (const v of Object.values(plat)) {
    const t = v && v.melon_daily && v.melon_daily.rank_time;
    if (parts(t) && (!best || t > best)) best = t;
  }
  if (!best) return [];
  const p = parts(best);
  const day = `${best.slice(0, 10)}`;
  // 기준일 다음 날 12시쯤 반영되므로 정렬은 그 시각으로 한다.
  const next = new Date(Date.UTC(p.y, p.mo - 1, p.d + 1));
  const sort = `${next.toISOString().slice(0, 10)}T12:00+09:00`;
  return [{
    id: `melon-daily-${day}`,
    kind: "melon_daily",
    sort,
    title: "멜론 일간",
    text: `${p.mo}월 ${p.d}일 일간 순위가 반영되었습니다`,
    when: null,
    route: "#/rescene",
  }];
}

// 지금 데이터로 만들 수 있는 사건 전부 (최근 것 먼저).
export function collectEvents({ latest, top100, predict } = {}) {
  const all = [...predictEvents(predict), ...top100Event(top100), ...melonDailyEvent(latest)];
  return all.sort((a, b) => (a.sort < b.sort ? 1 : a.sort > b.sort ? -1 : 0));
}

// 화면 목록 갱신. state는 { items, seen } (처음엔 null). 본 적 없는 사건만 fresh=true로 맨 앞에 붙는다.
// 처음에는 지금 있는 사건을 모두 본 것으로 치고 최근 것만 보여 준다.
export function mergeNotices(state, events, limit = NOTICE_LIMIT) {
  if (!state) {
    return { items: events.slice(0, limit).map((e) => ({ ...e, fresh: false })), seen: events.map((e) => e.id) };
  }
  const known = new Set(state.seen);
  const added = events.filter((e) => !known.has(e.id));
  if (!added.length) return state;
  return {
    items: [...added.map((e) => ({ ...e, fresh: true })), ...state.items].slice(0, limit),
    seen: [...added.map((e) => e.id), ...state.seen].slice(0, 200),
  };
}

// "23:00" 같은 짧은 시각 표기. 없으면 "".
export function noticeTime(n) {
  const p = parts(n && n.when);
  return p ? `${String(p.h).padStart(2, "0")}:${String(p.mi).padStart(2, "0")}` : "";
}
