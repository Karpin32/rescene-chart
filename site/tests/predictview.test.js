import { test } from "node:test";
import assert from "node:assert/strict";
import { predictRows, notice, hitText, hitRows, hourText } from "../js/lib/predictview.js";

const row = (rank, o = {}) => ({ rank, song_id: "s" + rank, title: "곡" + rank, artist: "가수", album_img: null, rescene_key: null, p30: null, p40: null, p50: null, ...o });
const slot = (o = {}) => ({ time: "t", mode: "full", complete: true, requested: 100, targets: 100, failed: 0, ...o });

test("move: 50분이 없고 40분만 있으면 40분과 비교", () => {
  const doc = { slots: { "30": slot(), "40": slot(), "50": null }, rows: [row(5, { p30: 9, p40: 3 })] };
  const [r] = predictRows(doc);
  assert.deepEqual(r.move, { text: "▲2", dir: "up" }); // rank - p = 5 - 3
  assert.equal(r.p40, 3);
  assert.equal(r.key, "s5");
});

test("move: 50분이 있으면 50분 기준, 내려가면 down", () => {
  const doc = { slots: { "30": slot(), "40": slot(), "50": slot() }, rows: [row(5, { p30: 1, p40: 1, p50: 8 })] };
  assert.deepEqual(predictRows(doc)[0].move, { text: "▼3", dir: "down" });
});

test("move: 예측이 없으면 빈 글자", () => {
  const doc = { slots: { "30": null, "40": null, "50": null }, rows: [row(1)] };
  assert.deepEqual(predictRows(doc)[0].move, { text: "", dir: "same" });
});

test("pending: complete false에서 빈 칸만 받는 중", () => {
  const doc = { slots: { "30": slot({ complete: false }), "40": null, "50": null }, rows: [row(1, { p30: 2 }), row(2)] };
  const rows = predictRows(doc);
  assert.deepEqual(rows[0].pending, { "30": false, "40": false, "50": false });
  assert.deepEqual(rows[1].pending, { "30": true, "40": false, "50": false });
});

test("pending: 축소 모드 31위 아래는 받는 중이 아니고 값은 null", () => {
  const doc = { slots: { "30": slot({ mode: "reduced", complete: false }), "40": null, "50": null }, rows: [row(30), row(31)] };
  const rows = predictRows(doc);
  assert.equal(rows[0].pending["30"], true);
  assert.equal(rows[1].pending["30"], false);
  assert.equal(rows[1].p30, null);
});

test("rescene 판정", () => {
  const doc = { slots: {}, rows: [row(1, { rescene_key: "k" }), row(2, { artist: "RESCENE (리센느)" }), row(3)] };
  assert.deepEqual(predictRows(doc).map((r) => r.rescene), [true, true, false]);
});

test("notice: 슬롯이 모두 null이면 첫 예측 안내", () => {
  const doc = { target_time: "2026-12-11T21:00+09:00", slots: { "30": null, "40": null, "50": null } };
  assert.equal(notice(doc), "30분에 첫 예측이 나옵니다 (21:00 순위 예측)");
});

test("notice: 축소 모드 안내, 첫 예측 안내가 우선, 정상이면 빈 글자", () => {
  const t = "2026-12-11T21:00+09:00";
  assert.equal(notice({ target_time: t, slots: { "30": slot({ mode: "reduced" }), "40": null, "50": null } }), "접속 보호를 위해 상위 30곡만 예측을 받았습니다");
  assert.equal(notice({ target_time: t, slots: { "30": slot(), "40": null, "50": null } }), "");
});

test("hitText", () => {
  assert.equal(hitText({ total: 97, exact: 60, within1: 88, hours: 24 }), "정확 61.9% · ±1 90.7% (24시간, 97곡)");
  assert.equal(hitText({ total: 0, exact: 0, within1: 0, hours: 24 }), "기록 없음");
  assert.equal(hitText(null), "기록 없음");
});

test("hitRows: 리센느 곡 먼저, 그다음 원래 순서, 차이 계산", () => {
  const doc = { rows: [row(1), row(2, { rescene_key: "k" })] };
  const last = { rows: [
    { song_id: "s1", title: "곡1", predicted: 3, actual: 4 },
    { song_id: "s2", title: "곡2", predicted: 5, actual: 2 },
    { song_id: "zz", title: "곡3", predicted: 7, actual: 7 },
  ] };
  const r = hitRows(doc, last);
  assert.deepEqual(r.map((x) => x.key), ["s2", "s1", "zz"]);
  assert.equal(r[0].rescene, true);
  assert.deepEqual(r[0].diff, { text: "▲3", dir: "up" }); // predicted - actual: 실제가 더 위
  assert.deepEqual(r[1].diff, { text: "▼1", dir: "down" });
  assert.deepEqual(r[2].diff, { text: "일치", dir: "same" });
});

test("hitRows: 차트 밖(actual null) 줄은 가짜 변동 없이 '-'", () => {
  const r = hitRows({ rows: [] }, { rows: [{ song_id: "q", title: "빠진곡", predicted: 95, actual: null }, { song_id: "w", title: "x", predicted: null, actual: 3 }] });
  assert.deepEqual(r[0].diff, { text: "-", dir: "same" });
  assert.equal(r[0].actualText, "차트 밖");
  assert.equal(r[0].predictedText, "95");
  assert.equal(r[1].predictedText, "");
  assert.deepEqual(r[1].diff, { text: "-", dir: "same" });
});

test("hourText: 이상한 형식도 안전", () => {
  assert.equal(hourText("2026-12-11T23:00+09:00"), "23");
  assert.equal(hourText("이상함"), "");
  assert.equal(hourText(undefined), "");
});
