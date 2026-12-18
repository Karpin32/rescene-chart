// 리센느 뉴스 워커.
//  - 10분마다 구글 뉴스 RSS를 2개씩 돌아가며 받아, 고른 매체 기사만 후보로 저장(비공개).
//    구글 뉴스 RSS는 "개인 피드 리더에서 개인·비영리 용도"로만 쓸 수 있어 후보는 관리자 한 명만 본다.
//  - /admin: 비밀번호로 들어가 후보를 보고 올리기·내리기·숨기기.
//  - /news.json: 관리자가 올린 기사만 공개.
import { ACTIVE, FEEDS, TABS, feedUrl, feedsForSlot } from "./feeds.js";
import { parseFeed, candidates, maxAge, merge } from "./rss.js";
import { COOKIE, checkToken, makeToken, readCookie, samePassword, sessionCookie } from "./auth.js";
import { addPublished, checkOriginal, removePublished, setTranslated, toPublished, toggleHidden } from "./publish.js";
import { ADMIN_JS, adminPage, loginPage } from "./admin.js";
import { DATA_RAW, buildLog, cleanDcRows, mergeDc, timingMonths } from "./logs.js";

const UA = "Mozilla/5.0 (compatible; rescene-news/1.0)";
const LOGIN_FAIL_MAX = 10; // IP당 한 시간 실패 상한

const nowIso = () => new Date().toISOString();

async function getJson(env, key, fallback) {
  const v = await env.NEWS.get(key, "json");
  return v ?? fallback;
}

// 첫 업로드 기간인지 (KV "mode"). 처음에는 켜져 있고, 관리자가 끈다.
async function initialMode(env) {
  const m = await getJson(env, "mode", null);
  return m ? !!m.initial : true;
}

async function fetchFeed(env, feed, initial) {
  const r = await fetch(feedUrl(feed), { headers: { "User-Agent": UA, Accept: "application/rss+xml" } });
  if (!r.ok) {
    const body = (await r.text().catch(() => "")).replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 160);
    throw new Error(`${feed.id} HTTP ${r.status} ${body}`);
  }
  const now = nowIso();
  const limit = maxAge(feed, initial);
  const found = candidates(feed, parseFeed(await r.text()), now, limit);
  const key = `cand:${feed.id}`;
  const { list, changed } = merge(await getJson(env, key, []), found, Date.parse(now), limit);
  if (changed) await env.NEWS.put(key, JSON.stringify(list));
  return { feed: feed.id, found: found.length, changed };
}

// 이번 실행이 어느 데이터센터에서 돌았는지(야후가 유럽 접속을 막아 확인용으로 남긴다)
async function whereRun() {
  try {
    const t = await (await fetch("https://www.cloudflare.com/cdn-cgi/trace")).text();
    return (/^colo=(\w+)/m.exec(t) || [])[1] || null;
  } catch { return null; }
}

async function runFeeds(env, feeds) {
  const out = [];
  const [initial, colo] = await Promise.all([initialMode(env), whereRun()]);
  for (const f of feeds) {
    try { out.push(await fetchFeed(env, f, initial)); } catch (e) { out.push({ feed: f.id, error: String(e.message || e) }); }
  }
  await env.NEWS.put("last_fetch", JSON.stringify({ at: nowIso(), colo, results: out }));
  return out;
}

// 정해진 시각 실행이 자기 자신을 불러(서비스 바인딩) 도쿄 쪽에서 받게 한다. 비밀 키가 맞을 때만.
async function internalRun(req, env) {
  if (req.method !== "POST" || !env.SESSION_KEY || !(await samePassword(req.headers.get("X-Run-Key") || "", env.SESSION_KEY))) {
    return new Response("없는 주소", { status: 404 });
  }
  const { t } = await req.json().catch(() => ({}));
  return json({ ok: true, results: await runFeeds(env, feedsForSlot(Number(t) || Date.now())) });
}

function json(obj, status = 200, extra = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", ...extra },
  });
}

const ADMIN_HEADERS = {
  "Cache-Control": "no-store",
  "X-Frame-Options": "DENY",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
};

function html(body, status = 200, extra = {}) {
  return new Response(body, { status, headers: { "Content-Type": "text/html; charset=utf-8", ...ADMIN_HEADERS, ...extra } });
}

async function loggedIn(req, env) {
  return checkToken(env.SESSION_KEY, readCookie(req, COOKIE));
}

function sameOrigin(req) {
  const o = req.headers.get("Origin");
  return o && o === new URL(req.url).origin;
}

async function login(req, env) {
  const ip = req.headers.get("CF-Connecting-IP") || "unknown";
  const hourKey = `fail:${ip}:${new Date().toISOString().slice(0, 13)}`;
  const fails = Number(await env.NEWS.get(hourKey)) || 0;
  if (fails >= LOGIN_FAIL_MAX) return html(loginPage("잠시 후 다시 시도하세요 (실패가 많습니다)"), 429);
  const form = await req.formData();
  if (await samePassword(form.get("password"), env.ADMIN_PASSWORD) && env.SESSION_KEY) {
    const token = await makeToken(env.SESSION_KEY);
    return new Response(null, { status: 303, headers: { Location: "/admin", "Set-Cookie": sessionCookie(token), ...ADMIN_HEADERS } });
  }
  await env.NEWS.put(hourKey, String(fails + 1), { expirationTtl: 3700 });
  return html(loginPage("비밀번호가 맞지 않습니다"), 401);
}

async function state(env) {
  const [hidden, pub, last] = await Promise.all([getJson(env, "hidden", []), getJson(env, "pub", { items: [] }), getJson(env, "last_fetch", null)]);
  const lists = await Promise.all(FEEDS.map((f) => getJson(env, `cand:${f.id}`, [])));
  const published = new Set(pub.items.map((x) => x.id));
  const hid = new Set(hidden);
  const cands = lists.flat().map((c) => ({ ...c, published: published.has(c.id), hidden: hid.has(c.id) }));
  cands.sort((a, b) => (b.date || "").localeCompare(a.date || ""));
  return { initial: await initialMode(env), tabs: TABS, feeds: FEEDS.map((f) => ({ id: f.id, tab: f.tab, country: f.country })), candidates: cands, published: pub.items, last_fetch: last };
}

async function findCand(env, id) {
  const feedId = String(id || "").split(":")[0];
  if (!FEEDS.some((f) => f.id === feedId)) return null;
  const list = await getJson(env, `cand:${feedId}`, []);
  return list.find((c) => c.id === id) || null;
}

// PC 기록기가 모은 디시 글 시각을 받는다(임시 비교용). 비밀 키(DC_UPLOAD_KEY)가 맞을 때만.
const DC_BODY_MAX = 300000;
async function dcUpload(req, env) {
  if (req.method !== "POST") return json({ error: "잘못된 요청" }, 405);
  const auth = req.headers.get("Authorization") || "";
  const key = auth.startsWith("Bearer ") ? auth.slice(7) : "";
  if (!env.DC_UPLOAD_KEY || !(await samePassword(key, env.DC_UPLOAD_KEY))) return json({ error: "키가 맞지 않습니다" }, 401);
  const text = await req.text();
  if (text.length > DC_BODY_MAX) return json({ error: "너무 큽니다" }, 413);
  let body;
  try { body = JSON.parse(text); } catch { return json({ error: "잘못된 요청" }, 400); }
  const rows = cleanDcRows(body.rows);
  const doc = await getJson(env, "dc", { rows: [], last: null });
  doc.rows = mergeDc(doc.rows, rows, Date.now());
  doc.last = { at: nowIso(), found: rows.length, from: "pc", pc_error: body.error ? String(body.error).slice(0, 200) : null };
  await env.NEWS.put("dc", JSON.stringify(doc));
  return json({ ok: true, kept: doc.rows.length });
}

async function rawJson(path) {
  try {
    const r = await fetch(DATA_RAW + path, { headers: { "User-Agent": UA }, cf: { cacheTtl: 60 } });
    return r.ok ? await r.json() : null;
  } catch { return null; }
}

async function collectLog(env) {
  const now = Date.now();
  const months = timingMonths(now);
  const [reflect, runs, dc, ...timing] = await Promise.all([
    rawJson("log/reflect.json"), rawJson("run_events.json"), getJson(env, "dc", { rows: [], last: null }),
    ...months.map((m) => rawJson(`timing/${m}.json`)),
  ]);
  const log = buildLog({ reflect, timing: timing.flatMap((t) => (Array.isArray(t) ? t : [])), dc: dc.rows, nowMs: now });
  return { ...log, runs: Array.isArray(runs) ? runs.slice(-50).reverse() : [], dc_last: dc.last, generated_at: new Date(now).toISOString() };
}

async function api(req, env, action) {
  if (req.method === "GET" && action === "state") return json(await state(env));
  if (req.method === "GET" && action === "log") return json(await collectLog(env));
  if (req.method !== "POST") return json({ error: "잘못된 요청" }, 405);
  if (!sameOrigin(req)) return json({ error: "다른 곳에서 온 요청" }, 403);
  let body;
  try { body = await req.json(); } catch { return json({ error: "잘못된 요청" }, 400); }
  const now = nowIso();
  if (action === "publish") {
    const c = await findCand(env, body.id);
    if (!c) return json({ error: "후보를 찾지 못했습니다" }, 404);
    const chk = checkOriginal(body.original, c.domain);
    if (!chk.ok) return json({ error: chk.error }, 400);
    const pub = addPublished(await getJson(env, "pub", { items: [] }), toPublished(c, chk.url, now, body.translated === true));
    await env.NEWS.put("pub", JSON.stringify(pub));
    return json({ ok: true });
  }
  if (action === "translated") {
    const pub = await getJson(env, "pub", { items: [] });
    if (!pub.items.some((x) => x.id === String(body.id))) return json({ error: "올린 기사를 찾지 못했습니다" }, 404);
    await env.NEWS.put("pub", JSON.stringify(setTranslated(pub, String(body.id), body.translated === true, now)));
    return json({ ok: true });
  }
  if (action === "unpublish") {
    await env.NEWS.put("pub", JSON.stringify(removePublished(await getJson(env, "pub", { items: [] }), String(body.id), now)));
    return json({ ok: true });
  }
  if (action === "hide" || action === "unhide") {
    await env.NEWS.put("hidden", JSON.stringify(toggleHidden(await getJson(env, "hidden", []), String(body.id), action === "hide")));
    return json({ ok: true });
  }
  if (action === "mode") {
    await env.NEWS.put("mode", JSON.stringify({ initial: !!body.initial, at: now }));
    return json({ ok: true });
  }
  if (action === "refresh") {
    const feeds = ACTIVE.filter((f) => f.tab === body.tab);
    if (!feeds.length) return json({ error: "이 탭은 지금 받는 곳이 없습니다 (구글 뉴스가 막혀 쉬는 중)" }, 400);
    return json({ ok: true, results: await runFeeds(env, feeds) });
  }
  return json({ error: "없는 기능" }, 404);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const p = url.pathname;
    if (p === "/news.json") {
      if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: { "Access-Control-Allow-Origin": "*" } });
      const pub = await getJson(env, "pub", { updated_at: null, items: [] });
      return json(pub, 200, { "Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=60" });
    }
    if (p === "/dc/upload") return dcUpload(req, env);
    if (p === "/internal/run") return internalRun(req, env);
    if (p === "/admin/app.js") {
      return new Response(ADMIN_JS, { headers: { "Content-Type": "text/javascript; charset=utf-8", ...ADMIN_HEADERS } });
    }
    if (p === "/admin/login" && req.method === "POST") return login(req, env);
    if (p === "/admin" || p.startsWith("/admin/")) {
      const ok = await loggedIn(req, env);
      if (p === "/admin/logout" && req.method === "POST") {
        return new Response(null, { status: 303, headers: { Location: "/admin", "Set-Cookie": sessionCookie("", 0), ...ADMIN_HEADERS } });
      }
      if (!ok) return p.startsWith("/admin/api/") ? json({ error: "로그인이 필요합니다" }, 401) : html(loginPage(""));
      if (p.startsWith("/admin/api/")) return api(req, env, p.slice("/admin/api/".length));
      return html(adminPage());
    }
    return new Response("리센느 뉴스", { headers: { "Content-Type": "text/plain; charset=utf-8" } });
  },

  async scheduled(event, env, ctx) {
    if (!env.SELF || !env.SESSION_KEY) { ctx.waitUntil(runFeeds(env, feedsForSlot(event.scheduledTime))); return; }
    ctx.waitUntil(env.SELF.fetch("https://rescene-news.internal/internal/run", {
      method: "POST", headers: { "X-Run-Key": env.SESSION_KEY, "Content-Type": "application/json" },
      body: JSON.stringify({ t: event.scheduledTime }),
    }).catch(() => runFeeds(env, feedsForSlot(event.scheduledTime))));
  },
};
