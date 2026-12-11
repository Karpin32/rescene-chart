import { test } from "node:test";
import assert from "node:assert/strict";
import { statusLevel, sourceRows } from "../js/lib/status.js";

const at = (s) => new Date(`2026-12-11T${s}+09:00`);
const latest = (extra = {}) => ({
  updated_at: "2026-12-11T20:35+09:00",
  sources: { melon_top100: { status: "ok", last_success: "2026-12-11T20:35+09:00" } },
  ...extra,
});

test("latest가 null이면 bad", () => {
  const r = statusLevel(null, at("20:40:00"));
  assert.equal(r.level, "bad");
  assert.equal(r.reason, "데이터를 받지 못함");
});

test("blocked가 있으면 bad", () => {
  const l = latest({ sources: { melon_top100: { status: "blocked" }, bugs: { status: "ok" } } });
  const r = statusLevel(l, at("20:40:00"));
  assert.equal(r.level, "bad");
  assert.match(r.reason, /^차단 의심: /);
  assert.match(r.reason, /멜론 TOP100/);
});

test("12분 넘게 오래되면 bad", () => {
  const r = statusLevel(latest(), at("20:47:01"));
  assert.equal(r.level, "bad");
  assert.equal(r.reason, "수집 지연: 마지막 20:35");
  assert.equal(statusLevel(latest(), at("20:47:00")).level, "ok");
});

test("melon 또는 melon_reports가 delayed면 bad", () => {
  for (const k of ["melon", "melon_reports"]) {
    const l = latest({ sources: { [k]: { status: "delayed" } } });
    assert.equal(statusLevel(l, at("20:40:00")).level, "bad");
  }
  const other = latest({ sources: { bugs: { status: "delayed" } } });
  assert.equal(statusLevel(other, at("20:40:00")).level, "ok");
});

test("정각 :00~:02:59는 wait, :03:00은 ok", () => {
  const l = latest({ updated_at: "2026-12-11T20:00+09:00" });
  const w = statusLevel(l, at("20:02:59"));
  assert.equal(w.level, "wait");
  assert.equal(w.reason, "정각 순위 기다리는 중");
  assert.equal(statusLevel(l, at("20:00:00")).level, "wait");
  assert.equal(statusLevel(l, at("20:03:00")).level, "ok");
});

test("그 밖에는 ok", () => {
  assert.equal(statusLevel(latest(), at("20:40:00")).level, "ok");
});

test("sourceRows", () => {
  const rows = sourceRows(latest({ sources: {
    melon_top100: { status: "ok", last_success: "2026-12-11T20:35+09:00" },
    mystery: { status: "delayed" },
  } }));
  assert.deepEqual(rows[0], { key: "melon_top100", label: "멜론 TOP100", status: "ok", last: "20:35" });
  assert.deepEqual(rows[1], { key: "mystery", label: "mystery", status: "delayed", last: "" });
  assert.deepEqual(sourceRows(null), []);
});
