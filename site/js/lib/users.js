// 일간 이용자 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { num, signed, pct } from "./format.js";

const isNum = (n) => typeof n === "number" && Number.isFinite(n);

// "2026-12-11T21:00+09:00" -> {md: "12.11", h: "21"} (문자열 그대로 읽는다: 이미 KST)
function parts(iso) {
  const m = /^\d{4}-(\d{2})-(\d{2})T(\d{2})/.exec(iso || "");
  return m ? { md: `${m[1]}.${m[2]}`, h: m[3] } : null;
}

function dir(n) {
  return n > 0 ? "up" : n < 0 ? "down" : "same";
}

// hours: 최신 시각이 앞. 증감은 바로 아래 줄(1시간 전)과의 차이.
export function hourRows(hours) {
  const list = Array.isArray(hours) ? hours : [];
  return list.map((h, i) => {
    const p = parts(h.time);
    const prev = list[i + 1];
    let diff = { text: "", dir: "" };
    if (prev && isNum(h.users) && isNum(prev.users)) {
      const d = h.users - prev.users;
      diff = { text: signed(d), dir: dir(d) };
    }
    const hour = p ? Number(p.h) : null;
    return {
      time: p ? `${p.h}시` : "",
      rank: isNum(h.rank) ? String(h.rank) : "-",
      t100: isNum(h.t100) ? String(h.t100) : "-",
      users: num(h.users),
      diff,
      dawn: hour !== null && hour >= 1 && hour <= 7,
    };
  });
}

const now = (s) => (s && Array.isArray(s.hours) && s.hours[0] && isNum(s.hours[0].users) ? s.hours[0].users : null);

export function gaps(songs) {
  const v = [0, 1, 2].map((i) => now(songs && songs[i]));
  const g = (label, a, b) => ({ label, value: isNum(v[a]) && isNum(v[b]) ? Math.abs(v[a] - v[b]) : null });
  return [g("1↔2", 0, 1), g("2↔3", 1, 2), g("1↔3", 0, 2)];
}

export function dayChange(byRank) {
  if (!Array.isArray(byRank)) return [];
  return byRank.map((r) => {
    if (!isNum(r.now) || !isNum(r.yesterday)) return { rank: r.rank, diff: "", pct: "", dir: "" };
    const d = r.now - r.yesterday;
    const p = pct(d, r.yesterday);
    return { rank: r.rank, diff: signed(d), pct: d > 0 && p ? "+" + p : p, dir: dir(d) };
  });
}

export function periodText(hours) {
  if (!Array.isArray(hours) || hours.length < 2) return "";
  const a = parts(hours[hours.length - 1].time);
  const b = parts(hours[0].time);
  return a && b ? `${a.md} ${a.h}시 ~ ${b.md} ${b.h}시` : "";
}
