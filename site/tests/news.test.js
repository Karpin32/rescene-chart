import { test } from "node:test";
import assert from "node:assert/strict";
import { newsDate, tabCounts, tabItems, translateLink } from "../js/lib/news.js";

const DOC = {
  items: [
    { id: "a", tab: "jp", title: "옛 기사", date: "2026-12-01T00:00:00Z", link: "https://kstyle.com/a", original: true },
    { id: "b", tab: "jp", title: "새 기사", date: "2026-12-16T03:54:00Z", link: "https://news.google.com/x", original: false },
    { id: "c", tab: "kr", title: "한국", date: "2026-12-10T00:00:00Z", link: "https://newsis.com/c" },
    { id: "d", tab: "jp", title: "나쁜 주소", date: "2026-12-17T00:00:00Z", link: "javascript:alert(1)" },
    null,
  ],
};

test("탭별로 최신순, 이상한 주소는 뺀다", () => {
  assert.deepEqual(tabItems(DOC, "jp").map((x) => x.id), ["b", "a"]);
  assert.deepEqual(tabItems(DOC, "us"), []);
  assert.deepEqual(tabItems(null, "jp"), []);
  assert.deepEqual(tabCounts(DOC), { kr: 1, jp: 2, tw: 0, cn: 0, us: 0, sea: 0 });
});

test("번역 버튼: 원문이 있으면 원문 번역, 없으면 제목 번역", () => {
  const a = translateLink(DOC.items[0]);
  assert.equal(a.label, "번역해서 보기");
  assert.ok(a.href.includes("u=https%3A%2F%2Fkstyle.com%2Fa"));
  const b = translateLink(DOC.items[1]);
  assert.equal(b.label, "제목 번역");
  assert.ok(b.href.includes("text=%EC%83%88"));
});

test("한국 시각 날짜", () => {
  assert.equal(newsDate("2026-12-16T03:54:00Z"), "2026.12.16 12:54");
  assert.equal(newsDate(null), "");
});
