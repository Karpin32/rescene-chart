import { test } from "node:test";
import assert from "node:assert/strict";
import { num, signed, rankChange, kstParts, clock, basis, pct } from "../js/lib/format.js";

test("num", () => {
  assert.equal(num(1234567), "1,234,567");
  assert.equal(num(0), "0");
  assert.equal(num(null), "");
});

test("signed", () => {
  assert.equal(signed(312), "+312");
  assert.equal(signed(-5), "-5");
  assert.equal(signed(0), "0");
  assert.equal(signed(null), "");
  assert.equal(signed(1234), "+1,234");
});

test("rankChange", () => {
  assert.deepEqual(rankChange(3, false), { text: "▲3", dir: "up" });
  assert.deepEqual(rankChange(-2, false), { text: "▼2", dir: "down" });
  assert.deepEqual(rankChange(0, false), { text: "-", dir: "same" });
  assert.deepEqual(rankChange(null, true), { text: "NEW", dir: "new" });
  assert.deepEqual(rankChange(null, false), { text: "-", dir: "same" });
});

test("kstParts / clock는 기기 시간대와 무관", () => {
  const d = new Date("2026-12-11T09:52:07Z");
  assert.deepEqual(kstParts(d), { y: 2026, mo: 12, d: 11, h: 18, mi: 52, s: 7 });
  assert.equal(clock(d), "2026.12.11 18:52:07");
  assert.equal(clock(new Date("2026-12-11T15:00:00Z")), "2026.12.12 00:00:00");
});

test("basis", () => {
  assert.equal(basis("2026-12-11T18:00+09:00", "rank"), "18:00 기준");
  assert.equal(basis("2026-12-11T18:50+09:00", "predict"), "18:50 예측");
  assert.equal(basis("2026-12-11T18:50+09:00", "listen"), "18:50 기준");
  assert.equal(basis(null, "rank"), "");
});

test("pct", () => {
  assert.equal(pct(1, 8), "12.5%");
  assert.equal(pct(1, 0), "");
  assert.equal(pct(1, null), "");
  assert.equal(pct(null, 10), "");
});
