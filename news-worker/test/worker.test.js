import { test } from "node:test";
import assert from "node:assert/strict";
import { ACTIVE, FEEDS, feedUrl, feedsForSlot, outletOf } from "../src/feeds.js";
import { candidates, cleanTitle, cleanYahoo, decode, fresh, maxAge, merge, parseFeed } from "../src/rss.js";
import { checkToken, makeToken, readCookie, samePassword } from "../src/auth.js";
import { addPublished, checkOriginal, removePublished, setTranslated, toPublished, toggleHidden } from "../src/publish.js";

// 구글 뉴스 RSS와 같은 모양의 작은 견본(실제 기사 아님)
const XML = `<?xml version="1.0"?><rss><channel><title>t</title>
<item><title>RESCENE、新曲で1位 &amp; 記録 - Kstyle</title><link>https://news.google.com/rss/articles/AAA?oc=5</link><guid isPermaLink="false">AAA</guid><pubDate>Wed, 16 Dec 2026 03:54:00 GMT</pubDate><source url="https://kstyle.com">Kstyle</source></item>
<item><title>別のグループの話題 - Kstyle</title><link>https://news.google.com/rss/articles/BBB?oc=5</link><guid isPermaLink="false">BBB</guid><pubDate>Wed, 16 Dec 2026 02:00:00 GMT</pubDate><source url="https://kstyle.com">Kstyle</source></item>
<item><title>リセンヌ ミナミ特集 - ELLE</title><link>https://news.google.com/rss/articles/CCC?oc=5</link><guid isPermaLink="false">CCC</guid><pubDate>Mon, 14 Dec 2026 04:55:29 GMT</pubDate><source url="https://www.elle.com">ELLE</source></item>
<item><title>リセンヌ MV公開 - ORICON NEWS</title><link>https://news.google.com/rss/articles/DDD?oc=5</link><guid isPermaLink="false">DDD</guid><pubDate>bad date</pubDate><source url="https://www.oricon.co.jp">ORICON NEWS</source></item>
</channel></rss>`;

// 구글 뉴스 검색 피드 처리 시험용(예전 일본 설정과 같은 모양). 실제 구글 피드는 차단돼 쉬고 있다.
const JP = { id: "jp", kind: "google", tab: "jp", country: "일본", q: "RESCENE OR リセンヌ", hl: "ja", gl: "JP", ceid: "JP:ja",
  outlets: [{ d: "kstyle.com", translated: true }, { d: "oricon.co.jp" }, { d: "mdpr.jp" }, { d: "wowkorea.jp" }] };

test("RSS 항목을 읽고 글자 참조를 푼다", () => {
  const items = parseFeed(XML);
  assert.equal(items.length, 4);
  assert.equal(items[0].title, "RESCENE、新曲で1位 & 記録 - Kstyle");
  assert.equal(items[0].guid, "AAA");
  assert.equal(items[0].sourceUrl, "https://kstyle.com");
  assert.equal(decode("&#12354;&#x41;<![CDATA[x]]>"), "あAx");
});

test("고른 매체 + 제목에 그룹 이름 + 4일 안 된 기사만 후보", () => {
  const c = candidates(JP, parseFeed(XML), "2026-12-18T00:00:00Z");
  // DDD는 고른 매체지만 날짜를 몰라 뺀다
  assert.deepEqual(c.map((x) => x.id), ["jp:AAA"]);
  assert.equal(c[0].title, "RESCENE、新曲で1位 & 記録");
  assert.equal(c[0].translated, true);
  assert.equal(c[0].domain, "kstyle.com");
  assert.equal(c[0].date, "2026-12-16T03:54:00.000Z");
  // 받는 시각이 4일 뒤면 빠진다
  assert.deepEqual(candidates(JP, parseFeed(XML), "2026-12-20T03:53:59Z").map((x) => x.id), ["jp:AAA"]);
  assert.deepEqual(candidates(JP, parseFeed(XML), "2026-12-20T03:54:00Z"), []);
});

test("4일 기준", () => {
  const now = Date.parse("2026-12-18T00:00:00Z");
  assert.equal(fresh("2026-12-14T00:00:01Z", now), true);
  assert.equal(fresh("2026-12-14T00:00:00Z", now), false);
  assert.equal(fresh(null, now), false);
});

test("하위 도메인은 같은 매체, 비슷한 이름은 다른 매체", () => {
  const cn = FEEDS.find((f) => f.id === "cn");
  assert.equal(outletOf(cn, "https://ent.sina.com.cn")?.d, "sina.com.cn");
  assert.equal(outletOf(cn, "https://weibo.com"), null);
  assert.equal(outletOf(JP, "https://notkstyle.com"), null);
  assert.equal(outletOf(JP, "not a url"), null);
});

test("제목 끝 매체명만 뗀다", () => {
  assert.equal(cleanTitle("A - B - Kstyle", "Kstyle"), "A - B");
  assert.equal(cleanTitle("A - B", "Kstyle"), "A - B");
});

test("합치기: 새 후보만 바뀜으로 보고, 처음 본 시각은 지키고, 4일 지난 후보는 지운다", () => {
  const now = Date.parse("2026-12-02T00:00:00Z");
  const a = { id: "x", title: "t", date: "2026-12-01T00:00:00Z", seen_at: "old" };
  const r1 = merge([a], [{ ...a, seen_at: "new" }], now);
  assert.equal(r1.changed, false);
  const r2 = merge([a], [{ ...a, title: "t2", seen_at: "new" }], now);
  assert.equal(r2.changed, true);
  assert.equal(r2.list[0].seen_at, "old");
  const r3 = merge([a], [], Date.parse("2026-12-05T00:00:00Z"));
  assert.equal(r3.changed, true);
  assert.deepEqual(r3.list, []);
  const many = Array.from({ length: 110 }, (_, i) => ({ id: String(i), title: "t", date: new Date(Date.parse("2026-12-01T00:00:00Z") + i * 60000).toISOString() }));
  assert.equal(merge([], many, now).list.length, 100);
});

test("10분마다 2개씩 돌아 다섯 번 안에 쉬지 않는 피드를 다 받는다", () => {
  const seen = new Set();
  for (let s = 0; s < 5; s++) for (const f of feedsForSlot(s * 600000)) seen.add(f.id);
  assert.equal(seen.size, ACTIVE.length);
  assert.ok(ACTIVE.every((f) => !f.paused) && ACTIVE.length < FEEDS.length); // 막힌 구글 피드는 받지 않는다
});

test("RSS 주소", () => {
  assert.equal(feedUrl(JP), "https://news.google.com/rss/search?q=RESCENE+OR+%E3%83%AA%E3%82%BB%E3%83%B3%E3%83%8C&hl=ja&gl=JP&ceid=JP%3Aja");
});

test("비밀번호 비교와 세션 토큰", async () => {
  assert.equal(await samePassword("abc", "abc"), true);
  assert.equal(await samePassword("abd", "abc"), false);
  assert.equal(await samePassword("abc", undefined), false);
  const t = await makeToken("k", 1000);
  assert.equal(await checkToken("k", t, 2000), true);
  assert.equal(await checkToken("other", t, 2000), false);
  assert.equal(await checkToken("k", t, 1000 + 8 * 86400000), false); // 만료
  assert.equal(await checkToken("k", t.replace(/.$/, (c) => (c === "A" ? "B" : "A")), 2000), false);
  assert.equal(await checkToken("k", "garbage", 2000), false);
  const req = { headers: new Map([["Cookie", "a=1; rn_admin=xyz.123"]]) };
  req.headers.get = req.headers.get.bind(req.headers);
  assert.equal(readCookie(req), "xyz.123");
});

test("원문 주소는 그 매체 도메인만", () => {
  assert.deepEqual(checkOriginal("", "kstyle.com"), { ok: true, url: null });
  assert.equal(checkOriginal("https://kstyle.com/article.ksn?articleNo=1", "kstyle.com").ok, true);
  assert.equal(checkOriginal("https://www.kstyle.com/a", "kstyle.com").ok, true);
  assert.equal(checkOriginal("https://evil.com/kstyle.com", "kstyle.com").ok, false);
  assert.equal(checkOriginal("javascript:alert(1)", "kstyle.com").ok, false);
  assert.equal(checkOriginal("아무거나", "kstyle.com").ok, false);
});

test("올리기·내리기·숨기기", () => {
  const c = { id: "jp:A", tab: "jp", country: "일본", title: "t", outlet: "Kstyle", date: "2026-12-16T00:00:00Z", link: "https://news.google.com/x", translated: true };
  const p1 = addPublished({ items: [] }, toPublished(c, null, "now"));
  assert.equal(p1.items[0].link, "https://news.google.com/x");
  assert.equal(p1.items[0].original, false);
  const p2 = addPublished(p1, toPublished(c, "https://kstyle.com/a", "now2"));
  assert.equal(p2.items.length, 1);
  assert.equal(p2.items[0].original, true);
  assert.equal(removePublished(p2, "jp:A", "now3").items.length, 0);
  assert.deepEqual(toggleHidden(["a"], "b", true), ["a", "b"]);
  assert.deepEqual(toggleHidden(["a", "b"], "a", false), ["b"]);
});

test("첫 업로드 기간: 국내 2주, 해외 한 달", () => {
  const KR = FEEDS.find((f) => f.id === "kr");
  const DAY = 86400000;
  assert.equal(maxAge(KR, false), 4 * DAY);
  assert.equal(maxAge(KR, true), 14 * DAY);
  assert.equal(maxAge(JP, true), 30 * DAY);
  // 12-16 기사를 01-10에 받으면: 평소엔 빠지고, 한 달 기간엔 남는다
  assert.deepEqual(candidates(JP, parseFeed(XML), "2027-01-10T00:00:00Z", maxAge(JP, false)), []);
  assert.deepEqual(candidates(JP, parseFeed(XML), "2027-01-10T00:00:00Z", maxAge(JP, true)).map((x) => x.id), ["jp:AAA"]);
  // 기간을 끄면 저장된 옛 후보도 지워진다
  const old = [{ id: "a", date: "2026-12-01T00:00:00Z" }];
  assert.equal(merge(old, [], Date.parse("2026-12-20T00:00:00Z"), maxAge(JP, true)).list.length, 1);
  assert.equal(merge(old, [], Date.parse("2026-12-20T00:00:00Z"), maxAge(JP, false)).list.length, 0);
});

// 야후 재팬 매체별 RSS와 같은 모양의 견본(실제 기사 아님)
const YAHOO = `<?xml version="1.0"?><rss version="2.0"><channel><title> Kstyle - Yahoo!ニュース</title>
<item><title>RESCENE、新曲で1位(Kstyle)</title><link>https://news.yahoo.co.jp/articles/abc?source=rss</link><pubDate>Fri, 18 Dec 2026 05:36:18 GMT</pubDate></item>
<item><title>別の話題(Kstyle)</title><link>https://news.yahoo.co.jp/articles/def?source=rss</link><pubDate>Fri, 18 Dec 2026 05:27:18 GMT</pubDate></item>
</channel></rss>`;
// 매체가 직접 내는 워드프레스 RSS 견본
const WP = `<?xml version="1.0"?><rss version="2.0"><channel><title>Danmee</title>
<item><title><![CDATA[RESCENEが年内最後のランキングも制す！]]></title><link>https://danmee.jp/knews/kpop/x/</link><guid isPermaLink="false">https://danmee.jp/?p=1</guid><pubDate>Mon, 14 Dec 2026 09:06:30 +0900</pubDate></item>
</channel></rss>`;

test("야후 RSS: 제목 끝 (매체명)을 떼고, 매체·번역 표시를 붙인다", () => {
  const f = FEEDS.find((x) => x.id === "jp-kstyle");
  assert.equal(feedUrl(f), "https://news.yahoo.co.jp/rss/media/kstylens/all.xml");
  const c = candidates(f, parseFeed(YAHOO), "2026-12-18T06:00:00Z");
  assert.equal(c.length, 1);
  assert.equal(c[0].title, "RESCENE、新曲で1位");
  assert.equal(c[0].outlet, "Kstyle");
  assert.equal(c[0].domain, "kstyle.com");
  assert.equal(c[0].translated, true);
  assert.equal(c[0].id, "jp-kstyle:https://news.yahoo.co.jp/articles/abc?source=rss");
  assert.equal(cleanYahoo("A(オリコン)", "オリコン"), "A");
  assert.equal(cleanYahoo("A(メモ)", "オリコン"), "A(メモ)");
});

test("매체 RSS: 직접 쓴·번역 섞인 매체는 '번역 기사 포함'(mixed)", () => {
  const f = FEEDS.find((x) => x.id === "jp-danmee");
  const c = candidates(f, parseFeed(WP), "2026-12-16T00:00:00Z");
  assert.equal(c.length, 1);
  assert.equal(c[0].title, "RESCENEが年内最後のランキングも制す！");
  assert.equal(c[0].translated, "mixed");
  assert.equal(c[0].outlet, "Danmee");
  assert.equal(c[0].date, "2026-12-14T00:06:30.000Z");
  // 사이트의 번역 표시는 관리자가 기사마다 체크한 값만 따른다
  assert.equal(toPublished(c[0], null, "2026-12-18T06:00:00Z").translated, false);
  assert.equal(toPublished(c[0], null, "2026-12-18T06:00:00Z", true).translated, true);
  assert.equal(toPublished(c[0], null, "2026-12-18T06:00:00Z", "true").translated, false);
});

test("올린 뒤에도 번역 기사 표시를 켜고 끈다", () => {
  const pub = { items: [{ id: "a", translated: false }, { id: "b", translated: true }] };
  const on = setTranslated(pub, "a", true, "t");
  assert.deepEqual(on.items.map((x) => x.translated), [true, true]);
  assert.equal(on.updated_at, "t");
  assert.deepEqual(setTranslated(on, "b", false, "t").items.map((x) => x.translated), [true, false]);
});
