import { test } from "node:test";
import assert from "node:assert/strict";
import { changedFiles, nextDelay } from "../js/lib/poll.js";

const v = (files, extra = {}) => ({ updated_at: "x", files, ...extra });

test("해시 하나만 바뀐 경우", () => {
  const prev = v({ "latest.json": "a", "live/top100.json": "b" });
  const next = v({ "latest.json": "a", "live/top100.json": "c" });
  assert.deepEqual(changedFiles(prev, next), ["live/top100.json"]);
});

test("새 경로가 생긴 경우", () => {
  const prev = v({ "latest.json": "a" });
  const next = v({ "latest.json": "a", "live/users.json": "z" });
  assert.deepEqual(changedFiles(prev, next), ["live/users.json"]);
});

test("prev가 null이면 모든 경로", () => {
  const next = v({ "latest.json": "a", "live/top100.json": "b" });
  assert.deepEqual(changedFiles(null, next), ["latest.json", "live/top100.json"]);
});

test("바뀐 게 없으면 빈 목록", () => {
  const a = v({ "latest.json": "a" });
  assert.deepEqual(changedFiles(a, v({ "latest.json": "a" })), []);
});

test("nextDelay", () => {
  assert.equal(nextDelay(v({}, { poll_ms: 1000 }), 5000), 5000);
  assert.equal(nextDelay(v({}, { poll_ms: 8000 }), 5000), 8000);
  assert.equal(nextDelay(v({}, { poll_ms: 5000 }), 5000), 5000);
  assert.equal(nextDelay(null, 5000), 5000);
  assert.equal(nextDelay(v({}, { poll_ms: "x" }), 5000), 5000);
});
