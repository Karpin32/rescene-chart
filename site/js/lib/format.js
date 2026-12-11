// 화면에 보이는 값을 문자열로 바꾸는 순수 함수 모음. 값이 없으면 빈칸이다(0으로 채우지 않는다).

const isNum = (n) => typeof n === "number" && Number.isFinite(n);

export function num(n) {
  return isNum(n) ? n.toLocaleString("en-US") : "";
}

export function signed(n) {
  if (!isNum(n)) return "";
  if (n > 0) return "+" + num(n);
  return num(n);
}

export function rankChange(change, isNew) {
  if (isNew) return { text: "NEW", dir: "new" };
  if (!isNum(change) || change === 0) return { text: "-", dir: "same" };
  if (change > 0) return { text: "▲" + change, dir: "up" };
  return { text: "▼" + Math.abs(change), dir: "down" };
}

const KST = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  hourCycle: "h23",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

export function kstParts(date) {
  const p = {};
  for (const { type, value } of KST.formatToParts(date)) p[type] = Number(value);
  return { y: p.year, mo: p.month, d: p.day, h: p.hour, mi: p.minute, s: p.second };
}

const two = (n) => String(n).padStart(2, "0");

export function clock(date) {
  const t = kstParts(date);
  return `${t.y}.${two(t.mo)}.${two(t.d)} ${two(t.h)}:${two(t.mi)}:${two(t.s)}`;
}

export function basis(iso, kind) {
  if (!iso) return "";
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  if (!m) return "";
  return `${m[1]}:${m[2]} ${kind === "predict" ? "예측" : "기준"}`;
}

export function pct(part, total) {
  if (!isNum(part) || !isNum(total) || total === 0) return "";
  return (Math.round((part / total) * 1000) / 10).toFixed(1) + "%";
}
