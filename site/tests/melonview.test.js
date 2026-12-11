import { test } from "node:test";
import assert from "node:assert/strict";
import { top100Rows, pastPath, fiveSeries } from "../js/lib/melonview.js";

const doc = {
  entries: [
    { rank: 1, song_id: "a", title: "가", artist: "나", rank_change: 0, is_new: false, album_img: "https://x/a.jpg", listeners: 3905, rescene_key: null },
    { rank: 2, song_id: "b", title: "RESCENE곡", artist: "RESCENE", rank_change: 2, is_new: false, listeners: null, rescene_key: "k" },
    { rank: 3, song_id: "c", title: "새곡", artist: "다", rank_change: 0, is_new: true, album_img: null, listeners: 10 },
  ],
};

test("top100Rows", () => {
  const rows = top100Rows(doc);
  assert.equal(rows.length, 3);
  assert.equal(rows[0].rescene, false);
  assert.equal(rows[0].listeners, "3,905");
  assert.equal(rows[0].art, "https://x/a.jpg");
  assert.equal(rows[1].rescene, true);
  assert.equal(rows[1].listeners, "");
  assert.equal(rows[1].art, null);
  assert.deepEqual(rows[1].change, { text: "▲2", dir: "up" });
  assert.deepEqual(rows[2].change, { text: "NEW", dir: "new" });
  assert.equal(rows[0].key, "a");
});

test("top100Rows: 지난 기록의 리센느 판정", () => {
  const rows = top100Rows({ entries: [
    { rank: 1, song_id: "z", title: "t", artist: "누군가", artist_ids: ["3709231"] },
    { rank: 2, song_id: "y", title: "t", artist: "RESCENE (리센느)", artist_ids: [] },
    { rank: 3, song_id: "x", title: "t", artist: "다른 가수", artist_ids: ["1"] },
  ] });
  assert.deepEqual(rows.map((r) => r.rescene), [true, true, false]);
  assert.equal(rows[0].listeners, "");
  assert.deepEqual(top100Rows(null), []);
});

test("pastPath", () => {
  assert.equal(pastPath("2026-12-11", 9), "charts/melon_top100/2026-12-11/09.json");
  assert.equal(pastPath("2026-12-11", 21), "charts/melon_top100/2026-12-11/21.json");
});

test("fiveSeries", () => {
  const five = { songs: [
    { song_id: "a", title: "A", points: [1, 2, 3, 4, 5, 6, 7, 8] },
    { song_id: "b", title: "B", points: [1, 2, 3, 4, 5], rescene_key: "k" },
  ] };
  const r = fiveSeries(five);
  assert.equal(r.labels.length, 8);
  assert.equal(r.series[0].values.length, 8);
  assert.equal(r.series[1].values.length, 8);
  assert.deepEqual(r.series[1].values.slice(5), [null, null, null]);
  assert.equal(r.series[1].rescene, true);
  assert.equal(r.series[0].rescene, false);
  assert.deepEqual(fiveSeries(null), { labels: [], series: [] });
});
