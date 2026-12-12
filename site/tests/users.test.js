import { test } from "node:test";
import assert from "node:assert/strict";
import { hourRows, gaps, dayChange, periodText } from "../js/lib/users.js";

const h = (hh, users, o = {}) => ({ time: `2026-12-11T${hh}:00+09:00`, rank: 1, t100: 2, users, ...o });

test("hourRows: 증감은 바로 아래 줄(1시간 전)과의 차이", () => {
  const rows = hourRows([h("23", 1500), h("22", 1000)]);
  assert.equal(rows[0].time, "23시");
  assert.equal(rows[0].users, "1,500");
  assert.deepEqual(rows[0].diff, { text: "+500", dir: "up" });
  assert.deepEqual(rows[1].diff, { text: "", dir: "" }); // 마지막 줄은 비교 대상이 없다
});

test("hourRows: 감소와 같음", () => {
  const rows = hourRows([h("23", 900), h("22", 1000), h("21", 1000)]);
  assert.deepEqual(rows[0].diff, { text: "-100", dir: "down" });
  assert.deepEqual(rows[1].diff, { text: "0", dir: "same" });
});

test("hourRows: 1시간 전 값이 비면 값이 있는 더 이전 기록과 비교하고 몇 시간 전인지 적는다", () => {
  const rows = hourRows([h("23", 1000), h("22", null), h("21", null), h("20", 500)]);
  assert.deepEqual(rows[0].diff, { text: "+500", dir: "up", since: "3시간 전 대비" });
  assert.deepEqual(rows[1].diff, { text: "", dir: "" }); // 지금 값이 없으면 증감도 없다
  assert.equal(rows[1].users, "");
  assert.deepEqual(rows[3].diff, { text: "", dir: "" }); // 더 이전 기록이 없다
});

test("hourRows: 날짜를 넘어가도 시간 차이를 센다", () => {
  const rows = hourRows([
    { time: "2026-12-12T01:00+09:00", users: 900 },
    { time: "2026-12-11T22:00+09:00", users: 1000 },
  ]);
  assert.deepEqual(rows[0].diff, { text: "-100", dir: "down", since: "3시간 전 대비" });
});

test("hourRows: 아래 줄이 모두 비어 있으면 증감이 빈다", () => {
  const rows = hourRows([h("23", 1000), h("22", null)]);
  assert.deepEqual(rows[0].diff, { text: "", dir: "" });
});

test("hourRows: 순위와 T100이 null이면 '-'", () => {
  const [r] = hourRows([h("23", null, { rank: null, t100: null })]);
  assert.equal(r.rank, "-");
  assert.equal(r.t100, "-");
  const [s] = hourRows([h("23", 5)]);
  assert.equal(s.rank, "1");
  assert.equal(s.t100, "2");
});

test("hourRows: 새벽 01~07시는 dawn, 00시와 08시는 아니다", () => {
  const rows = hourRows([h("08", 1), h("07", 1), h("01", 1), h("00", 1)]);
  assert.deepEqual(rows.map((r) => r.dawn), [false, true, true, false]);
  assert.equal(rows[3].time, "00시");
});

const song = (users) => ({ hours: [h("23", users)] });

test("gaps: 절댓값 차이", () => {
  assert.deepEqual(gaps([song(300), song(200), song(50)]), [
    { label: "1↔2", value: 100 },
    { label: "2↔3", value: 150 },
    { label: "1↔3", value: 250 },
  ]);
});

test("gaps: 3위가 없거나 값이 null이면 null", () => {
  assert.deepEqual(gaps([song(300), song(200)]).map((g) => g.value), [100, null, null]);
  assert.deepEqual(gaps([song(300), song(null), song(10)]).map((g) => g.value), [null, null, 290]);
  assert.deepEqual(gaps([]).map((g) => g.value), [null, null, null]);
});

test("dayChange: 어제 대비 증감과 변화율", () => {
  const [a, b, c] = dayChange([
    { rank: 1, now: 1032, yesterday: 1000 },
    { rank: 2, now: 900, yesterday: 1000 },
    { rank: 3, now: 1000, yesterday: 1000 },
  ]);
  assert.deepEqual(a, { rank: 1, diff: "+32", pct: "+3.2%", dir: "up" });
  assert.deepEqual(b, { rank: 2, diff: "-100", pct: "-10.0%", dir: "down" });
  assert.deepEqual(c, { rank: 3, diff: "0", pct: "0.0%", dir: "same" });
});

test("dayChange: 어제 값이 null이면 빈 문자열", () => {
  assert.deepEqual(dayChange([{ rank: 1, now: 5, yesterday: null }]), [{ rank: 1, diff: "", pct: "", dir: "" }]);
  assert.deepEqual(dayChange(undefined), []);
});

test("periodText", () => {
  const hours = Array.from({ length: 25 }, (_, i) => h("23", 1));
  hours[0] = { ...hours[0], time: "2026-12-11T21:00+09:00" };
  hours[24] = { ...hours[24], time: "2026-12-10T21:00+09:00" };
  assert.equal(periodText(hours), "12.10 21시 ~ 12.11 21시");
  assert.equal(periodText([]), "");
});

import { periodDays, bigArt } from "../js/lib/users.js";

test("periodDays: 첫날~끝날을 요일과 함께", () => {
  const hours = [{ time: "2026-12-12T01:00+09:00" }, { time: "2026-12-11T18:00+09:00" }, { time: "2026-12-11T01:00+09:00" }];
  assert.equal(periodDays(hours), "2026.12.11(금) ~ 2026.12.12(토)");
  assert.equal(periodDays([{ time: "2026-12-11T05:00+09:00" }, { time: "2026-12-11T01:00+09:00" }]), "2026.12.11(금)");
  assert.equal(periodDays([]), "");
  assert.equal(periodDays(null), "");
});

test("bigArt: 멜론 작은 앨범 이미지를 큰 크기로", () => {
  assert.equal(bigArt("https://cdnimg.melon.co.kr/a_500.jpg/melon/resize/144/optimize/90"),
    "https://cdnimg.melon.co.kr/a_500.jpg/melon/resize/500/optimize/90");
  assert.equal(bigArt("https://x/y.jpg"), "https://x/y.jpg");
  assert.equal(bigArt(null), null);
});
