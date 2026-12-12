import { kstParts } from "./format.js";

const LABELS = {
  melon: "멜론",
  melon_top100: "멜론 TOP100",
  melon_five: "멜론 5분",
  melon_realtime: "멜론 실시간",
  melon_hot100_d100: "멜론 HOT100",
  melon_hot100_graph: "멜론 HOT100 그래프",
  melon_reports: "멜론 리포트",
  bugs: "벅스",
  bugs_realtime: "벅스 실시간",
  flo: "플로",
  flo_24h: "플로 24시간",
  genie: "지니",
  genie_realtime: "지니 실시간",
  vibe: "바이브",
  spotify: "스포티파이",
  apple: "애플뮤직",
  itunes: "아이튠즈",
  youtube: "유튜브",
};

const hhmm = (iso) => {
  const m = /T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${m[1]}:${m[2]}` : "";
};

const label = (k) => LABELS[k] || k;

export function statusLevel(latest, now) {
  if (!latest) return { level: "bad", reason: "데이터를 받지 못함" };
  const sources = latest.sources || {};
  const blocked = Object.keys(sources).filter((k) => sources[k] && sources[k].status === "blocked");
  if (blocked.length) return { level: "bad", reason: `차단 의심: ${blocked.map(label).join(", ")}` };
  const t = Date.parse(latest.updated_at);
  if (Number.isFinite(t) && now.getTime() - t > 12 * 60 * 1000) {
    return { level: "bad", reason: `수집 지연: 마지막 ${hhmm(latest.updated_at)}` };
  }
  for (const k of ["melon", "melon_reports"]) {
    if (sources[k] && sources[k].status === "delayed") {
      return { level: "bad", reason: `수집 지연: ${label(k)}` };
    }
  }
  if (kstParts(now).mi <= 2) return { level: "wait", reason: "정각 순위 기다리는 중" };
  return { level: "ok", reason: "정상" };
}

export function sourceRows(latest) {
  const sources = (latest && latest.sources) || {};
  return Object.keys(sources).map((key) => ({
    key,
    label: label(key),
    status: sources[key].status,
    last: hhmm(sources[key].last_success),
  }));
}
