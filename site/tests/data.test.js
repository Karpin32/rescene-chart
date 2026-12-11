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
