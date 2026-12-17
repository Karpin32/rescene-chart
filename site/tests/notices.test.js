import { test } from "node:test";
import assert from "node:assert/strict";
import { collectEvents, mergeNotices, noticeTime } from "../js/lib/notices.js";

const slot = (time, complete = true) => ({ time, mode: "full", complete, requested: 100, targets: 100, failed: 0 });
const predict = {
  target_time: "2026-12-12T23:00+09:00",
  slots: { "30": slot("2026-12-12T22:30+09:00"), "40": slot("2026-12-12T22:40+09:00", false), "50": null },
};
const top100 = { updated_at: "2026-12-12T23:10+09:00", rank_time: "2026-12-12T23:00+09:00" };
const latest = {
  platforms: {
    with: { melon_daily: { rank: 5, rank_time: "2026-12-11T00:00+09:00" } },
    meme: { melon_daily: { rank: 92, rank_time: "2026-12-10T00:00+09:00" } },
    yoyo: { melon_daily: null },
  },
};

test("다섯 종류 중 데이터가 있는 것만 사건이 되고 최근 것이 먼저 온다", () => {
  const ev = collectEvents({ latest, top100, predict });
  assert.deepEqual(ev.map((e) => e.id), [
    "top100-2026-12-12T23:00+09:00",
    "predict-40-2026-12-12T22:40+09:00",
    "predict-30-2026-12-12T22:30+09:00",
    "melon-daily-2026-12-11",
  ]);
  assert.deepEqual(ev.map((e) => e.route), ["#/melon", "#/predict", "#/predict", "#/rescene"]);
  assert.equal(ev[1].text, "23시 순위 40분 예측이 올라왔습니다");
  assert.equal(ev[0].text, "23시 순위가 반영되었습니다");
  assert.equal(ev[3].text, "12월 11일 일간 순위가 반영되었습니다");
});

test("빈 데이터나 이상한 값은 사건을 만들지 않는다", () => {
  assert.deepEqual(collectEvents(), []);
  assert.deepEqual(collectEvents({ latest: null, top100: { rank_time: "x" }, predict: { slots: { "30": { time: null } } } }), []);
});

test("처음에는 최근 2개만, 새것 표시 없이", () => {
  const ev = collectEvents({ latest, top100, predict });
  const first = mergeNotices(null, ev);
  assert.equal(first.items.length, 2);
  assert.ok(first.items.every((n) => n.fresh === false));
});

test("그 뒤 새로 생긴 사건만 새것으로 맨 앞에 붙는다", () => {
  const first = mergeNotices(null, collectEvents({ latest, top100, predict }));
  const p2 = { ...predict, slots: { ...predict.slots, "50": slot("2026-12-12T22:50+09:00", false) } };
  const next = mergeNotices(first, collectEvents({ latest, top100, predict: p2 }));
  assert.equal(next.items[0].id, "predict-50-2026-12-12T22:50+09:00");
  assert.equal(next.items[0].fresh, true);
  // 처음 목록에서 잘렸던 멜론 일간은 새것이 아니다
  assert.deepEqual(next.items.slice(1).map((n) => n.fresh), [false]);
  // 2개를 넘으면 가장 오래된 것(40분 예측)이 지워진다
  assert.deepEqual(next.items.map((n) => n.id), ["predict-50-2026-12-12T22:50+09:00", "top100-2026-12-12T23:00+09:00"]);
  assert.equal(next.items.length, 2);
  // 같은 데이터가 다시 오면 그대로
  assert.equal(mergeNotices(next, collectEvents({ latest, top100, predict: p2 })), next);
});

test("시각 표기", () => {
  assert.equal(noticeTime({ when: "2026-12-12T09:05+09:00" }), "09:05");
  assert.equal(noticeTime({ when: null }), "");
});
