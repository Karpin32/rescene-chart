import { test } from "node:test";
import assert from "node:assert/strict";
import { predictRows, notice, hourText, predictExpired, waitText, fixedSlots } from "../js/lib/predictview.js";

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

test("hourText: 이상한 형식도 안전", () => {
  assert.equal(hourText("2026-12-11T23:00+09:00"), "23");
  assert.equal(hourText("이상함"), "");
  assert.equal(hourText(undefined), "");
});

import { orderPredict } from "../js/lib/predictview.js";

test("orderPredict: 예측 전에는 현재 순위 순서", () => {
  const doc = { slots: { "30": null, "40": null, "50": null }, rows: [row(1), row(2), row(3)] };
  const o = orderPredict(doc);
  assert.equal(o.by, null);
  assert.deepEqual(o.rows.map((r) => [r.key, r.pos]), [["s1", 1], ["s2", 2], ["s3", 3]]);
});

test("orderPredict: 가장 최근 예측(50>40>30)으로 정렬", () => {
  const doc = { slots: { "30": slot(), "40": slot(), "50": null }, rows: [
    row(1, { p30: 2, p40: 3 }), row(2, { p30: 1, p40: 1 }), row(3, { p30: 3, p40: 2 })] };
  const o = orderPredict(doc);
  assert.equal(o.by, "40");
  assert.deepEqual(o.rows.map((r) => [r.key, r.pos]), [["s2", 1], ["s3", 2], ["s1", 3]]);
});

test("orderPredict: 예측을 다 받았는데 남는 빈자리는 알 수 없음 줄", () => {
  const doc = { slots: { "30": slot(), "40": null, "50": null }, rows: [
    row(1, { p30: 1 }), row(2, { p30: 4 }), row(3, { p30: 2 })] };
  const o = orderPredict(doc);
  const head = o.rows.slice(0, 4);
  assert.deepEqual(head.map((r) => (r.unknown ? "?" + r.pos : r.key)), ["s1", "s3", "?3", "s2"]);
  const u = head[2];
  assert.equal(u.title, "알 수 없음");
  assert.equal(u.rescene, false);
  assert.equal(u.key, "unknown-3");
  assert.equal(o.rows.length, 4);
});

test("orderPredict: 멜론이 예측을 주지 않은 곡은 알 수 없음으로 지금 순위와 가까운 빈자리에", () => {
  const doc = { slots: { "30": slot(), "40": null, "50": null }, rows: [
    row(1, { p30: 1 }), row(2), row(3, { p30: 2 }), row(4, { p30: 4 })] };
  const o = orderPredict(doc);
  assert.deepEqual(o.rows.slice(0, 4).map((r) => [r.key, r.pos, r.guess]),
    [["s1", 1, false], ["s3", 2, false], ["s2", 3, true], ["s4", 4, false]]);
});

test("orderPredict: 가까운 빈자리가 없으면 예측 없는 곡은 지금 순위 자리에 두고 빈자리 하나를 그 곡 몫으로 뺀다", () => {
  const rows = [];
  for (let i = 1; i <= 20; i++) rows.push(row(i, i === 3 ? {} : { p30: i < 3 ? i : i === 20 ? 3 : i }));
  // 20위 곡이 3위로 예측, 3위 곡은 예측 없음 -> 빈자리는 20위 하나(3위에서 17칸)
  const o = orderPredict({ slots: { "30": slot(), "40": null, "50": null }, rows });
  assert.equal(o.rows.length, 20);
  assert.equal(o.rows.filter((r) => r.unknown).length, 0);
  const g = o.rows.find((r) => r.guess);
  assert.equal(g.key, "s3");
  assert.equal(o.rows.indexOf(g), 3); // 예측 3위 곡 바로 다음
});

test("orderPredict: 받는 중이면 빈자리를 채우지 않고 예측 없는 곡은 맨 아래", () => {
  const doc = { slots: { "30": slot({ complete: false }), "40": null, "50": null }, rows: [
    row(1, { p30: 1 }), row(2), row(3, { p30: 3 })] };
  const o = orderPredict(doc);
  assert.deepEqual(o.rows.map((r) => [r.key, r.pos]), [["s1", 1], ["s3", 3], ["s2", null]]);
});

test("orderPredict: 축소 모드에서 30위 밖 곡은 알 수 없음이 아니라 맨 아래", () => {
  const rows = [row(1, { p30: 2 }), row(2, { p30: 1 }), row(31), row(3)];
  const doc = { slots: { "30": slot({ mode: "reduced" }), "40": null, "50": null }, rows };
  const o = orderPredict(doc);
  assert.deepEqual(o.rows.map((r) => [r.key, r.pos, r.guess]),
    [["s2", 1, false], ["s1", 2, false], ["s3", 3, true], ["s31", null, false]]);
});

test("orderPredict: 같은 예측 순위가 둘이면 현재 순위가 높은 곡 먼저", () => {
  const doc = { slots: { "30": slot(), "40": null, "50": null }, rows: [row(1, { p30: 2 }), row(2, { p30: 1 }), row(3, { p30: 2 })] };
  assert.deepEqual(orderPredict(doc).rows.slice(0, 3).map((r) => r.key), ["s2", "s1", "s3"]);
});

test("orderPredict(want): 그 분 예측으로만 정렬하고 변동도 그 분과 비교", () => {
  const doc = { slots: { "30": slot(), "40": slot(), "50": null }, rows: [
    row(1, { p30: 2, p40: 3 }), row(2, { p30: 1, p40: 1 }), row(3, { p30: 3, p40: 2 })] };
  const o = orderPredict(doc, "30");
  assert.equal(o.by, "30");
  assert.deepEqual(o.rows.map((r) => [r.key, r.pos]), [["s2", 1], ["s1", 2], ["s3", 3]]);
  assert.deepEqual(o.rows[1].move, { text: "▼1", dir: "down" }); // 지금 1위, 30분 예측 2위
  assert.deepEqual(orderPredict(doc, "40").rows.map((r) => r.key), ["s2", "s3", "s1"]);
});

test("orderPredict(want): 그 분 예측이 아직 없으면 빈 줄", () => {
  const doc = { slots: { "30": slot(), "40": null, "50": null }, rows: [row(1, { p30: 1 })] };
  assert.deepEqual(orderPredict(doc, "50"), { by: null, rows: [] });
});

test("predictExpired: 대상 시각 + 20분부터 지운다", () => {
  const doc = { target_time: "2026-12-12T10:00+09:00" };
  const at = (s) => Date.parse(`2026-12-12T${s}+09:00`);
  assert.equal(predictExpired(doc, at("09:50:00")), false);
  assert.equal(predictExpired(doc, at("10:19:59")), false);
  assert.equal(predictExpired(doc, at("10:20:00")), true);
  assert.equal(predictExpired({}, at("10:30:00")), false);
});

test("waitText: 한국 시각 다음 정각, 자정 넘김", () => {
  assert.equal(waitText(Date.parse("2026-12-12T10:25+09:00")), "30분에 새 예측이 나옵니다 (11:00 순위 예측)");
  assert.equal(waitText(Date.parse("2026-12-12T23:25+09:00")), "30분에 새 예측이 나옵니다 (00:00 순위 예측)");
});

test("fixedSlots: 예측 전에도 1~100위 빈 자리를 깔아 둔다", () => {
  const o = fixedSlots({ slots: { "30": null }, rows: [row(1), row(2)] }, "30");
  assert.equal(o.state, "wait");
  assert.equal(o.rows.length, 100);
  assert.deepEqual(o.rows.map((r) => r.pos), Array.from({ length: 100 }, (_, i) => i + 1));
  assert.ok(o.rows.every((r) => r.empty && !r.loading));
  assert.equal(fixedSlots(null, "30").rows.length, 100);
});

test("fixedSlots: 받는 중에는 들어온 예측만 그 자리에, 나머지는 받는 중 빈 자리", () => {
  const doc = { slots: { "30": slot({ complete: false }) }, rows: [row(1, { p30: 3 }), row(2, { p30: 1 }), row(3)] };
  const o = fixedSlots(doc, "30");
  assert.equal(o.state, "loading");
  assert.equal(o.rows.length, 100);
  assert.equal(o.rows[0].key, "s2");
  assert.equal(o.rows[1].empty, true);
  assert.equal(o.rows[1].loading, true);
  assert.equal(o.rows[2].key, "s1");
  assert.ok(!o.rows.some((r) => r.key === "s3")); // 아직 예측이 없는 곡은 보이지 않는다
  assert.equal(o.rows[0].slotKey, "slot-1"); // 자리 기준 key
});

test("fixedSlots: 같은 예측 순위 둘은 그 자리 아래에 이어 붙는다", () => {
  const doc = { slots: { "30": slot({ complete: false }) }, rows: [row(4, { p30: 2 }), row(5, { p30: 2 })] };
  const o = fixedSlots(doc, "30");
  assert.equal(o.rows.length, 101);
  assert.deepEqual(o.rows.slice(1, 3).map((r) => [r.key, r.slotKey]), [["s4", "slot-2"], ["s5", "slot-2-1"]]);
  assert.equal(o.rows[3].pos, 3);
});

test("fixedSlots: 다 받으면 알 수 없음 자리를 채우고 축소 모드 30위 밖 곡은 100줄 아래", () => {
  const rows = [row(1, { p30: 1 }), row(2), row(31)];
  const doc = { slots: { "30": slot({ mode: "reduced" }) }, rows };
  const o = fixedSlots(doc, "30");
  assert.equal(o.state, "done");
  assert.equal(o.rows[1].unknown, true); // 예측 없는 2번 자리는 숫자는 두고 곡 자리에 알 수 없음
  assert.equal(o.rows[1].title, "알 수 없음");
  assert.equal(o.rows.length, 102); // 예측 없는 2위 곡과 축소 모드 31위 곡은 100줄 아래
  assert.deepEqual(o.rows.slice(100).map((r) => r.key), ["s2", "s31"]);
});

test("fixedSlots: 다 받았을 때 예측 없는 곡은 100줄 아래로, 빈자리는 알 수 없음", () => {
  // 1~9위는 예측이 1~9로 왔고 10위 곡만 예측이 없다. 11~100위 곡은 예측 2~... 대신 일부러 빈자리를 멀리(50) 둔다.
  const rows = [];
  for (let k = 1; k <= 100; k++) rows.push(row(k, { p30: k === 50 ? 100 : k === 100 ? null : k }));
  // 50번 자리가 비고, 100위 곡은 예측이 없다 → 빈자리(50)가 멀어서 100위 곡은 지금 순위 자리(100)인데 이미 차 있음
  const o = fixedSlots({ slots: { "30": slot() }, rows }, "30");
  assert.equal(o.state, "done");
  assert.equal(o.rows.length, 101);
  assert.ok(!o.rows.slice(0, 100).some((r) => r.empty));
  assert.equal(o.rows[49].unknown, true);
  assert.equal(o.rows[100].key, "s100");
  assert.equal(o.rows[100].guess, true);
});
