// 멜론차트 탭용 순수 함수. 화면(DOM)을 만지지 않는다.
import { num, rankChange } from "./format.js";

// doc: live/top100.json 또는 charts/melon_top100/D/HH.json.
// rescueIds(선택): 리센느 곡 song_id 집합. 지난 기록 파일에는 rescene_key가 없어서 지금 표에서 가져온 값을 넘긴다.
export function top100Rows(doc, rescueIds) {
  const entries = doc && Array.isArray(doc.entries) ? doc.entries : [];
  return entries.map((e) => ({
    key: e.song_id,
    rank: e.rank,
    change: rankChange(e.rank_change, !!e.is_new),
    art: e.album_img || null,
    title: e.title || "",
    artist: e.artist || "",
    listeners: num(e.listeners),
    rescene: !!e.rescene_key || !!(rescueIds && rescueIds.has(e.song_id)),
  }));
}

const two = (n) => String(n).padStart(2, "0");

export function pastPath(dateStr, hour) {
  return `charts/melon_top100/${dateStr}/${two(hour)}.json`;
}

// five: {songs:[{song_id, title, points:[...]}]}. 곡마다 점 개수가 달라도 같은 길이로 맞춘다(모자란 뒤쪽은 null).
export function fiveSeries(five, rescueIds) {
  const songs = five && Array.isArray(five.songs) ? five.songs : [];
  const len = songs.reduce((m, s) => Math.max(m, Array.isArray(s.points) ? s.points.length : 0), 0);
  const labels = Array.from({ length: len }, (_, i) => i + 1);
  const series = songs.map((s) => {
    const pts = Array.isArray(s.points) ? s.points : [];
    return {
      name: s.title || s.song_id || "",
      values: Array.from({ length: len }, (_, i) => (typeof pts[i] === "number" ? pts[i] : null)),
      rescene: !!s.rescene_key || !!(rescueIds && rescueIds.has(s.song_id)),
    };
  });
  return { labels, series };
}
