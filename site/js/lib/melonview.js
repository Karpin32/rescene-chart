// 멜론차트 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { num, rankChange, kstParts } from "./format.js";

const RESCENE_ARTIST_ID = "3709231"; // collector/songs.py의 RESCENE_ARTIST_ID

// 줄(또는 5분 그래프의 곡) 하나가 리센느 곡인지.
export function isRescene(entry) {
  if (!entry) return false;
  if (entry.rescene_key) return true;
  if (Array.isArray(entry.artist_ids) && entry.artist_ids.map(String).includes(RESCENE_ARTIST_ID)) return true;
  const a = typeof entry.artist === "string" ? entry.artist.toLowerCase() : "";
  return a.includes("리센느") || a.includes("rescene");
}

// doc: live/top100.json 또는 charts/melon_top100/D/HH.json.
export function top100Rows(doc) {
  const entries = doc && Array.isArray(doc.entries) ? doc.entries : [];
  return entries.map((e) => ({
    key: e.song_id,
    rank: e.rank,
    change: rankChange(e.rank_change, !!e.is_new),
    art: e.album_img || null,
    title: e.title || "",
    artist: e.artist || "",
    listeners: num(e.listeners),
    rescene: isRescene(e),
  }));
}

const two = (n) => String(n).padStart(2, "0");

export function pastPath(dateStr, hour) {
  return `charts/melon_top100/${dateStr}/${two(hour)}.json`;
}

// five: {songs:[{song_id, title, points:[...]}]}. 곡마다 점 개수가 달라도 같은 길이로 맞춘다(모자란 뒤쪽은 null).
export function fiveSeries(five) {
  const songs = five && Array.isArray(five.songs) ? five.songs : [];
  const len = songs.reduce((m, s) => Math.max(m, Array.isArray(s.points) ? s.points.length : 0), 0);
  const labels = Array.from({ length: len }, (_, i) => i + 1);
  const series = songs.map((s) => {
    const pts = Array.isArray(s.points) ? s.points : [];
    return {
      name: s.title || s.song_id || "",
      values: Array.from({ length: len }, (_, i) => (typeof pts[i] === "number" ? pts[i] : null)),
      rescene: isRescene(s),
    };
  });
  return { labels, series };
}

// ---- HOT100 5분 한 시간 표 (five/<날짜>.json) ----
const FIVE_MIN = 5 * 60000;
const pad2 = (n) => String(n).padStart(2, "0");

// 기록 시각이 속한 "그래프 시간"의 KST 시. 정각 기록은 앞 시간의 60분 값이라 5분을 빼서 센다.
function graphHour(rankTime) {
  const t = Date.parse(rankTime);
  if (!Number.isFinite(t)) return null;
  const p = kstParts(new Date(t - FIVE_MIN));
  return `${p.y}-${pad2(p.mo)}-${pad2(p.d)}T${pad2(p.h)}`;
}

// 진입 표시(0)와 숫자가 아닌 값은 비운다.
const score = (v) => (typeof v === "number" && Number.isFinite(v) && v > 0 ? v : null);

// list: 5분 기록 목록(시각 순). 가장 마지막 기록이 속한 시간 안에서 5위 안에 든 적 있는 곡을 모두 모은다.
// 곡마다 그 곡이 들어 있던 가장 늦은 기록의 점들을 쓴다. 지금 5위 안이면 rank, 빠졌으면 null.
export function fiveHour(list) {
  const snaps = (Array.isArray(list) ? list : []).filter((s) => s && typeof s.rank_time === "string" && Array.isArray(s.songs));
  if (!snaps.length) return null;
  snaps.sort((a, b) => Date.parse(a.rank_time) - Date.parse(b.rank_time));
  const last = snaps[snaps.length - 1];
  const key = graphHour(last.rank_time);
  const group = snaps.filter((s) => graphHour(s.rank_time) === key);
  const seen = new Map();
  for (const s of group) for (const song of s.songs) if (song && song.song_id != null) seen.set(String(song.song_id), song);
  const nowRank = new Map(last.songs.filter((s) => s && s.song_id != null).map((s) => [String(s.song_id), s.rank]));
  const len = [...seen.values()].reduce((m, s) => Math.max(m, Array.isArray(s.points) ? s.points.length : 0), 0);
  const rows = [...seen.entries()].map(([id, s]) => {
    const pts = Array.isArray(s.points) ? s.points : [];
    const values = Array.from({ length: len }, (_, i) => score(pts[i]));
    const lastVal = [...values].reverse().find((v) => v != null) ?? null;
    return { song_id: id, title: s.title || id, artist: s.artist || "", art: s.album_img || null,
      rank: nowRank.has(id) ? nowRank.get(id) : null,
      values, lastVal, rescene: isRescene(s) };
  });
  rows.sort((a, b) => {
    if (a.rank != null && b.rank != null) return a.rank - b.rank;
    if (a.rank != null) return -1;
    if (b.rank != null) return 1;
    return (b.lastVal ?? -1) - (a.lastVal ?? -1);
  });
  return { hour: Number(key.slice(11, 13)), time: last.rank_time, cols: Array.from({ length: len }, (_, i) => i * 5), rows };
}

// 지금 받아야 할 five/<날짜>.json의 날짜들. 0시 10분 전까지는 23시 그림이 어제 파일에 있다.
export function fiveDates(now) {
  const p = kstParts(now);
  const today = `${p.y}-${pad2(p.mo)}-${pad2(p.d)}`;
  if (p.h !== 0 || p.mi >= 10) return [today];
  const y = kstParts(new Date(now.getTime() - 86400000));
  return [`${y.y}-${pad2(y.mo)}-${pad2(y.d)}`, today];
}
