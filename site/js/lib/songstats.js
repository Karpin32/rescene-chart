// 리센느 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { kstParts } from "./format.js";

// [실시간 키, 일간 키, 이름표]
export const PLATFORM_COLUMNS = [
  ["melon_top100", "melon_daily", "멜론"],
  ["genie_realtime", "genie_daily", "지니"],
  ["bugs_realtime", "bugs_daily", "벅스"],
  ["flo_24h", null, "플로"],
  ["vibe_today", null, "바이브"],
  ["spotify_kr_daily", null, "스포티파이"],
  ["apple_kr", null, "애플뮤직"],
  ["youtube_kr_weekly", null, "유튜브"],
];

const HOUR = 3600000;
const isNum = (n) => typeof n === "number" && Number.isFinite(n);
const rankOf = (cell) => (cell && isNum(cell.rank) ? cell.rank : null);

// platforms: latest.json.platforms. titles: {key: 곡명}(없으면 key를 쓴다).
export function entryCount(platforms, titles = {}) {
  const best = [];
  for (const [rt, daily, label] of PLATFORM_COLUMNS) {
    let found = null;
    for (const [key, cells] of Object.entries(platforms || {})) {
      for (const k of [rt, daily]) {
        const r = k && cells ? rankOf(cells[k]) : null;
        if (r !== null && (!found || r < found.rank)) found = { label, rank: r, title: titles[key] || key };
      }
    }
    if (found) best.push(found);
  }
  return { inCharts: best.length, total: PLATFORM_COLUMNS.length, best };
}

function rankRecords(records, chart) {
  return (records || [])
    .filter((r) => r && r.type === "rank" && r.chart === chart && isNum(r.rank))
    .map((r) => ({ t: Date.parse(r.time), time: r.time, rank: r.rank }))
    .filter((r) => Number.isFinite(r.t))
    .sort((a, b) => a.t - b.t);
}

// 시각은 초 단위 epoch(uPlot 시간 축). 1시간 넘게 끊긴 자리에는 null을 하나 넣는다.
export function trend(records, chart, now, days) {
  const from = now.getTime() - days * 24 * HOUR;
  const times = [];
  const ranks = [];
  let prev = null;
  for (const r of rankRecords(records, chart)) {
    if (r.t < from || r.t > now.getTime()) continue;
    if (prev !== null && r.t - prev > HOUR) {
      times.push((prev + r.t) / 2000);
      ranks.push(null);
    }
    times.push(r.t / 1000);
    ranks.push(r.rank);
    prev = r.t;
  }
  return { times, ranks };
}

export function peakAndStreak(records, chart, now) {
  const rs = rankRecords(records, chart);
  if (!rs.length) return { peak: null, peakTime: null, streakHours: 0 };
  let peak = rs[0];
  for (const r of rs) if (r.rank < peak.rank) peak = r;
  const last = rs[rs.length - 1];
  let streakHours = 0;
  if (now.getTime() - last.t <= HOUR) {
    // 정각 단위로 묶어 거꾸로 센다.
    const hours = new Set(rs.map((r) => Math.floor(r.t / HOUR)));
    let h = Math.floor(last.t / HOUR);
    while (hours.has(h)) { streakHours++; h--; }
  }
  return { peak: peak.rank, peakTime: peak.time, streakHours };
}

// top100: live/top100.json. 바로 위·아래 순위 곡과의 감상자 수 차이(양수).
export function neighborGap(top100, songId) {
  const none = { above: null, below: null };
  const entries = top100 && Array.isArray(top100.entries) ? [...top100.entries].sort((a, b) => a.rank - b.rank) : [];
  const i = entries.findIndex((e) => e.song_id === songId);
  if (i < 0 || !isNum(entries[i].listeners)) return none;
  const side = (o) => {
    if (!o || !isNum(o.listeners)) return null;
    return { title: o.title || "", gap: Math.abs(entries[i].listeners - o.listeners) };
  };
  return { above: side(entries[i - 1]), below: side(entries[i + 1]) };
}

// 시작 달부터 이번 달까지(KST) 모든 달 "YYYY-MM"을 차례로.
export function recentMonths(now, days) {
  const to = kstParts(now);
  const from = kstParts(new Date(now.getTime() - days * 24 * 3600000));
  const out = [];
  let y = from.y;
  let m = from.mo;
  while (y < to.y || (y === to.y && m <= to.mo)) {
    out.push(`${y}-${String(m).padStart(2, "0")}`);
    if (++m > 12) { m = 1; y++; }
  }
  return out;
}
