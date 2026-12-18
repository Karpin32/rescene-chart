import { test } from "node:test";
import assert from "node:assert/strict";
import { buildLog, cleanDcRows, dcIndex, mergeDc, parseDc, timingMonths } from "../src/logs.js";

// 디시 목록과 같은 모양의 작은 견본(실제 글 아님)
const PAGE = `
<tr class="ub-content us-post" data-no="101" data-type="icon_txt"><td class="gall_tit ub-word"><a href="/x?no=101">[13:00] 멜론 TOP 100</a></td><td class="gall_date" title="2026-12-18 13:01:05">13:01</td></tr>
<tr class="ub-content us-post" data-no="102" data-type="icon_txt"><td class="gall_tit ub-word"><a href="/x?no=102">잡담 &amp; 질문</a></td><td class="gall_date" title="2026-12-18 13:02:00">13:02</td></tr>
<tr class="ub-content us-post" data-no="103" data-type="icon_txt"><td class="gall_tit ub-word"><a href="/x?no=103"><b>[13:40]</b> 멜론 TOP 100 다음 순위 예측</a></td><td class="gall_date" title="2026-12-18 13:41:10">13:41</td></tr>
`;

test("디시 목록에서 [HH:MM] 글의 번호·시각·제목만 읽는다", () => {
  assert.deepEqual(parseDc(PAGE), [
    { no: "101", at: "2026-12-18 13:01:05", title: "[13:00] 멜론 TOP 100" },
    { no: "103", at: "2026-12-18 13:41:10", title: "[13:40] 멜론 TOP 100 다음 순위 예측" },
  ]);
});

test("디시 기록은 번호로 합치고 3일 지난 것은 버린다", () => {
  const now = Date.parse("2026-12-18T14:00:00+09:00");
  const old = [{ no: "1", at: "2026-12-15 13:59:00", title: "[13:50] x" }, { no: "101", at: "2026-12-18 13:01:05", title: "옛 제목" }];
  const got = mergeDc(old, parseDc(PAGE), now);
  assert.deepEqual(got.map((x) => x.no), ["101", "103"]);
  assert.equal(got[0].title, "[13:00] 멜론 TOP 100");
});

test("같은 날 같은 제목은 처음 올라온 시각을 쓴다", () => {
  const idx = dcIndex([{ no: "2", at: "2026-12-18 13:03:00", title: "[13:00] 멜론 TOP 100" }, { no: "1", at: "2026-12-18 13:01:05", title: "[13:00] 멜론 TOP 100" }]);
  assert.equal(idx.get("2026-12-18|[13:00] 멜론 TOP 100"), "2026-12-18T13:01:05+09:00");
});

test("시각별 기록: 받은 시각·디시·반영 시각을 한 줄에 모은다", () => {
  const now = Date.parse("2026-12-18T13:55:00+09:00");
  const timing = [
    { item: "melon_top100", target: "2026-12-18T13:00+09:00", first_fresh: "2026-12-18T13:00:20+09:00" },
    { item: "melon_report", target: "2026-12-18T13:40+09:00", first_fresh: "2026-12-18T13:40:04+09:00" },
  ];
  const reflect = { updated_at: "x", hours: { "2026-12-18 13": { top100: "2026-12-18T13:00:40+09:00",
    predict: { 40: { full: "2026-12-18T13:41:00+09:00", full_rows: 100, complete: true, rescene: "2026-12-18T13:40:30+09:00" } } } } };
  const log = buildLog({ reflect, timing, dc: parseDc(PAGE), nowMs: now, hours: 2 });
  assert.equal(log.hours.length, 2);
  assert.equal(log.hours[0].hour, "2026-12-18 12시");
  const h = log.hours[1];
  assert.equal(h.hour, "2026-12-18 13시");
  assert.deepEqual(h.top100, { collected: "2026-12-18T13:00:20+09:00", dc: "2026-12-18T13:01:05+09:00", reflected: "2026-12-18T13:00:40+09:00" });
  assert.equal(h.users.collected, null);
  assert.equal(h.predict["40"].collected, "2026-12-18T13:40:04+09:00");
  assert.equal(h.predict["40"].dc, "2026-12-18T13:41:10+09:00");
  assert.equal(h.predict["40"].full_rows, 100);
  assert.equal(h.predict["40"].rescene, "2026-12-18T13:40:30+09:00");
  assert.equal(h.predict["30"].full, null);
  assert.equal(log.reflect_updated, "x");
});

test("반영 기록이 아직 없어도 깨지지 않는다", () => {
  const log = buildLog({ reflect: null, timing: null, dc: null, nowMs: Date.parse("2026-12-18T00:10:00+09:00"), hours: 1 });
  assert.equal(log.hours[0].hour, "2026-12-18 00시");
  assert.equal(log.hours[0].top100.reflected, null);
});

test("달이 바뀐 직후에는 지난달 수집 시각 파일도 본다", () => {
  assert.deepEqual(timingMonths(Date.parse("2026-12-18T12:00:00+09:00")), ["2026-12"]);
  assert.deepEqual(timingMonths(Date.parse("2027-01-01T00:30:00+09:00")), ["2026-12", "2027-01"]);
  assert.deepEqual(timingMonths(Date.parse("2026-12-31T23:30:00+09:00")), ["2026-12"]); // UTC로는 31일 14시30분
});

test("PC에서 보낸 디시 시각은 모양이 맞는 것만 받는다", () => {
  const got = cleanDcRows([
    { no: "101", at: "2026-12-18 13:01:05", title: "[13:00] 멜론 TOP 100" },
    { no: "x", at: "2026-12-18 13:01:05", title: "[13:00] a" },
    { no: "102", at: "어제", title: "[13:00] a" },
    { no: "103", at: "2026-12-18 13:01:05", title: "잡담" },
    null, "문자",
  ]);
  assert.deepEqual(got, [{ no: "101", at: "2026-12-18 13:01:05", title: "[13:00] 멜론 TOP 100" }]);
  assert.deepEqual(cleanDcRows("아님"), []);
});
