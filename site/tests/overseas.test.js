import { test } from "node:test";
import assert from "node:assert/strict";
import { stamp, summaryRows, chartedCount, chartRows, chartPath, unavailable } from "../js/lib/overseas.js";

const summary = {
  countries: [{ code: "jp", name: "일본" }, { code: "tw", name: "대만" }, { code: "cn", name: "중국" }],
  sources: {
    apple: { jp: { rescene: [{ title: "B", rank: 40 }, { title: "A", rank: 7 }], size: 100 }, tw: { rescene: [] } },
    itunes: { jp: { rescene: [] } },
  },
};

test("stamp", () => {
  assert.equal(stamp("2026-12-12T10:24+09:00"), "12.12 10:24");
  assert.equal(stamp(null), "");
});

test("summaryRows: 순위 순 정렬, 차트 밖과 아직 못 받음 구분", () => {
  const rows = summaryRows(summary);
  assert.deepEqual(rows.map((r) => r.name), ["일본", "대만", "중국"]);
  assert.deepEqual(rows[0].cells.apple.items, [{ title: "A", rank: 7 }, { title: "B", rank: 40 }]);
  assert.equal(rows[0].cells.apple.state, "in");
  assert.equal(rows[0].cells.itunes.state, "out");
  assert.equal(rows[1].cells.apple.state, "out");
  assert.equal(rows[2].cells.apple.state, "none");
  assert.equal(chartedCount(rows, "apple"), 1);
  assert.equal(chartedCount(rows, "itunes"), 0);
});

test("summaryRows: 서비스 없는 나라", () => {
  const rows = summaryRows({ ...summary, unavailable: { itunes: ["cn"] } });
  assert.equal(rows[2].cells.itunes.state, "na");
  assert.equal(rows[2].cells.apple.state, "none");
  assert.equal(unavailable({ unavailable: { itunes: ["cn"] } }, "itunes", "cn"), true);
  assert.equal(unavailable(null, "itunes", "cn"), false);
});

test("summaryRows: 빈 문서도 안전", () => {
  assert.deepEqual(summaryRows(null), []);
  assert.deepEqual(summaryRows({}), []);
});

test("chartRows와 chartPath", () => {
  const rows = chartRows({ entries: [{ rank: 1, title: "X", artist: "RESCENE", art: "u", rescene: true }] });
  assert.deepEqual(rows[0], { key: "1-X", rank: "1", title: "X", artist: "RESCENE", art: "u", rescene: true });
  assert.deepEqual(chartRows(null), []);
  assert.equal(chartPath("itunes", "th"), "overseas/itunes/th.json");
});
