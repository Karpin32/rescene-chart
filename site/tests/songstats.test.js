import { test } from "node:test";
import assert from "node:assert/strict";
import { PLATFORM_COLUMNS, entryCount, trend, peakAndStreak, neighborGap, recentMonths } from "../js/lib/songstats.js";

const R = (rank) => ({ rank, rank_change: 0, rank_time: "2026-12-11T23:00+09:00" });
const empty = () => Object.fromEntries(PLATFORM_COLUMNS.flatMap(([a, b]) => [a, b].filter(Boolean)).map((k) => [k, null]));

test("entryCount: 일간만 있는 칸도 진입으로 센다", () => {
  const p = { a: { ...empty(), melon_daily: R(20) }, b: { ...empty(), melon_top100: R(5), genie_daily: R(9) } };
  const r = entryCount(p, { a: "A곡", b: "B곡" });
  assert.equal(r.total, 8);
  assert.equal(r.inCharts, 2);
  assert.deepEqual(r.best[0], { label: "멜론", rank: 5, title: "B곡" });
  assert.deepEqual(r.best[1], { label: "지니", rank: 9, title: "B곡" });
});

test("entryCount: 전부 null이면 0", () => {
  const r = entryCount({ a: empty() });
  assert.equal(r.inCharts, 0);
  assert.deepEqual(r.best, []);
});

const rk = (time, rank, chart = "melon_top100") => ({ type: "rank", time, chart, rank, rank_change: 0 });
const NOW = new Date("2026-12-11T23:30:00+09:00");

test("trend: 7일 밖 기록은 뺀다", () => {
  const recs = [rk("2026-12-03T23:00+09:00", 9), rk("2026-12-10T23:00+09:00", 8), rk("2026-12-11T23:00+09:00", 7)];
  const t = trend(recs, "melon_top100", NOW, 7);
  assert.deepEqual(t.ranks, [8, null, 7]);
  assert.equal(t.times[0], Date.parse("2026-12-10T23:00+09:00") / 1000);
});

test("trend: 다른 차트와 다른 type은 뺀다", () => {
  const recs = [rk("2026-12-11T22:00+09:00", 3, "bugs_realtime"), { type: "listeners", time: "2026-12-11T22:00+09:00", listeners: 5 }, rk("2026-12-11T23:00+09:00", 4)];
  assert.deepEqual(trend(recs, "melon_top100", NOW, 1).ranks, [4]);
});

test("trend: 2시간 공백에는 null 하나", () => {
  const recs = [rk("2026-12-11T20:00+09:00", 5), rk("2026-12-11T22:00+09:00", 6), rk("2026-12-11T23:00+09:00", 7)];
  const t = trend(recs, "melon_top100", NOW, 1);
  assert.deepEqual(t.ranks, [5, null, 6, 7]);
  assert.equal(t.times.length, 4);
  assert.ok(t.times[1] > t.times[0] && t.times[1] < t.times[2]);
});

test("peakAndStreak: 같은 최고 순위는 처음 시각", () => {
  const recs = [rk("2026-12-11T20:00+09:00", 5), rk("2026-12-11T21:00+09:00", 2), rk("2026-12-11T22:00+09:00", 2), rk("2026-12-11T23:00+09:00", 4)];
  const r = peakAndStreak(recs, "melon_top100", NOW);
  assert.equal(r.peak, 2);
  assert.equal(r.peakTime, "2026-12-11T21:00+09:00");
  assert.equal(r.streakHours, 4);
});

test("peakAndStreak: 중간에 끊기면 끊긴 뒤부터 센다", () => {
  const recs = [rk("2026-12-11T18:00+09:00", 5), rk("2026-12-11T19:00+09:00", 5), rk("2026-12-11T21:00+09:00", 5), rk("2026-12-11T22:00+09:00", 5), rk("2026-12-11T23:00+09:00", 5)];
  assert.equal(peakAndStreak(recs, "melon_top100", NOW).streakHours, 3);
});

test("peakAndStreak: 최신 기록이 1시간 넘게 오래됐으면 0, 기록 없으면 null", () => {
  const recs = [rk("2026-12-11T20:00+09:00", 5), rk("2026-12-11T21:00+09:00", 6)];
  const r = peakAndStreak(recs, "melon_top100", NOW);
  assert.equal(r.streakHours, 0);
  assert.equal(r.peak, 5);
  assert.deepEqual(peakAndStreak([], "melon_top100", NOW), { peak: null, peakTime: null, streakHours: 0 });
});

const top = { entries: [
  { rank: 1, song_id: "a", title: "A", listeners: 1000 },
  { rank: 2, song_id: "b", title: "B", listeners: 700 },
  { rank: 3, song_id: "c", title: "C", listeners: null },
  { rank: 4, song_id: "d", title: "D", listeners: 300 },
] };

test("neighborGap: 1위는 above null", () => {
  assert.deepEqual(neighborGap(top, "a"), { above: null, below: { title: "B", gap: 300 } });
});

test("neighborGap: 위 곡 감상자가 null이면 그쪽만 null", () => {
  const r = neighborGap(top, "d");
  assert.equal(r.above, null);
  assert.equal(r.below, null);
  assert.deepEqual(neighborGap(top, "b").above, { title: "A", gap: 300 });
  assert.equal(neighborGap(top, "b").below, null);
});

test("neighborGap: 없는 곡이면 둘 다 null", () => {
  assert.deepEqual(neighborGap(top, "zz"), { above: null, below: null });
  assert.deepEqual(neighborGap(null, "a"), { above: null, below: null });
});

test("recentMonths: 시작 달부터 이번 달까지 모든 달", () => {
  const t = (s, days) => recentMonths(new Date(s), days);
  assert.deepEqual(t("2026-03-01T03:00:00+09:00", 30), ["2026-01", "2026-02", "2026-03"]);
  assert.deepEqual(t("2026-01-31T12:00:00+09:00", 40), ["2025-12", "2026-01"]);
  assert.deepEqual(t("2026-01-15T12:00:00+09:00", 7), ["2026-01"]);
  assert.deepEqual(t("2026-02-10T12:00:00+09:00", 90), ["2025-11", "2025-12", "2026-01", "2026-02"]);
});
