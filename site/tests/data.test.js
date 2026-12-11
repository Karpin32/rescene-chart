import { test } from "node:test";
import assert from "node:assert/strict";
import { createStore } from "../js/data.js";

function stub(responses) {
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(url);
    const q = responses[url];
    const r = typeof q === "function" ? q() : q;
    if (r === 404) return { status: 404, ok: false };
    return { status: 200, ok: true, json: async () => r };
  };
  return calls;
}
// 신호가 중단될 때까지 멈춰 있는 fetch
function hangFetch(calls) {
  globalThis.fetch = (url, opts) => {
    calls.push(url);
    return new Promise((_, reject) => {
      opts.signal.addEventListener("abort", () => reject(new Error("aborted")));
    });
  };
}
const mk = () => createStore({ base: "/d/", pollMs: 1000 });

test("load: 기본은 캐시를 쓰고 refresh면 다시 받는다", async () => {
  let n = 0;
  const calls = stub({ "/d/a.json": () => ({ n: ++n }) });
  const s = mk();
  assert.deepEqual(await s.load("a.json"), { n: 1 });
  assert.deepEqual(await s.load("a.json"), { n: 1 });
  assert.equal(calls.length, 1);
  assert.deepEqual(await s.load("a.json", { refresh: true }), { n: 2 });
  assert.deepEqual(await s.load("a.json"), { n: 2 });
});

test("load: 404는 캐시하지 않아 다음 호출에서 다시 시도한다", async () => {
  let ok = false;
  const calls = stub({ "/d/b.json": () => (ok ? { v: 1 } : 404) });
  const s = mk();
  assert.equal(await s.load("b.json"), null);
  ok = true;
  assert.deepEqual(await s.load("b.json"), { v: 1 });
  assert.equal(calls.length, 2);
});

test("check: 멈춘 fetch는 타임아웃되고 이전 값을 유지한 채 끝난다", async () => {
  const calls = [];
  hangFetch(calls);
  const s = createStore({ base: "/d/", pollMs: 1000, timeoutMs: 20 });
  const warn = console.warn;
  console.warn = () => {};
  try {
    await s.check(); // 타임아웃으로 끝나야 한다(영원히 멈추면 테스트가 실패한다)
  } finally {
    console.warn = warn;
  }
  assert.equal(calls.length, 1);
  assert.equal(s.get("live/version.json"), null);
  // 끝난 뒤에는 새 check를 시작할 수 있다.
  hangFetch(calls);
  console.warn = () => {};
  try { await s.check(); } finally { console.warn = warn; }
  assert.equal(calls.length, 2);
});

test("check: 동시에 두 번 불러도 version.json 요청은 한 번이다", async () => {
  const calls = stub({ "/d/live/version.json": { files: {} } });
  const s = mk();
  const a = s.check();
  const b = s.check();
  assert.equal(a, b);
  await Promise.all([a, b]);
  assert.equal(calls.filter((u) => u === "/d/live/version.json").length, 1);
  await s.check();
  assert.equal(calls.filter((u) => u === "/d/live/version.json").length, 2);
});
