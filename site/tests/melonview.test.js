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

import { fiveHour, fiveDates } from "../js/lib/melonview.js";

const snap = (t, songs) => ({ chart: "melon_hot100_5min", rank_time: t, songs });

test("fiveHour: 한 시간 안에 5위 안에 들었던 곡을 모두 모은다", () => {
  const list = [
    // 00:00 기록은 앞 시간(23시)의 마지막 그림이다
    snap("2026-12-12T00:00+09:00", [{ rank: 1, song_id: "old", title: "어제", points: [null, 0.0, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3] }]),
    snap("2026-12-12T00:05+09:00", [
      { rank: 1, song_id: "z", title: "ZOOM", artist: "하데스", points: [0.0, 9.9], album_img: "https://x/z.jpg" },
      { rank: 2, song_id: "w", title: "With", artist: "RESCENE (리센느)", points: [null, 0.0] },
    ]),
    snap("2026-12-12T00:10+09:00", [
      { rank: 1, song_id: "w", title: "With", artist: "RESCENE (리센느)", points: [null, 0.0, 5.1] },
      { rank: 2, song_id: "n", title: "새곡", artist: "다른", points: [null, null, 4.0] },
    ]),
  ];
  const r = fiveHour(list);
  assert.equal(r.hour, 0);
  assert.equal(r.time, "2026-12-12T00:10+09:00");
  assert.deepEqual(r.cols, [0, 5, 10]);
  assert.deepEqual(r.rows.map((x) => [x.song_id, x.rank]), [["w", 1], ["n", 2], ["z", null]]);
  const w = r.rows[0];
  assert.equal(w.rescene, true);
  assert.deepEqual(w.values, [null, null, 5.1]); // 0.0은 진입 표시라 값으로 치지 않는다
  assert.deepEqual(r.rows[2].values, [null, 9.9, null]); // 빠진 곡은 마지막으로 본 값까지만
  assert.equal(r.rows[2].rescene, false);
  assert.equal(r.rows[2].art, "https://x/z.jpg");
  assert.equal(w.art, null); // 이미지가 없던 옛 기록
});

test("fiveHour: 정각 기록은 앞 시간에 붙는다", () => {
  const r = fiveHour([
    snap("2026-12-11T23:55+09:00", [{ rank: 1, song_id: "a", title: "가", points: [0.0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2] }]),
    snap("2026-12-12T00:00+09:00", [{ rank: 1, song_id: "a", title: "가", points: [0.0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2.5] }]),
  ]);
  assert.equal(r.hour, 23);
  assert.equal(r.cols.length, 13);
  assert.equal(r.cols[12], 60);
  assert.equal(r.rows[0].values[12], 2.5);
});

test("fiveHour: 빈 입력", () => {
  assert.equal(fiveHour([]), null);
  assert.equal(fiveHour(null), null);
});

test("fiveDates: 정각~5분 전에는 어제 파일도 필요", () => {
  assert.deepEqual(fiveDates(new Date("2026-12-11T15:02:00Z")), ["2026-12-11", "2026-12-12"]);
  assert.deepEqual(fiveDates(new Date("2026-12-11T15:30:00Z")), ["2026-12-12"]);
});
