import { changedFiles, nextDelay } from "./lib/poll.js";

// 데이터 저장소. live/version.json을 주기적으로 확인해 바뀐 파일만 다시 받는다.
export function createStore({ base, pollMs, timeoutMs = 10000 }) {
  const cache = new Map();
  const listeners = [];
  let version = null;
  let legacy = false; // version.json이 없는 데이터: latest.json의 updated_at으로 확인
  let timer = null;
  let started = false;
  let checking = null; // 진행 중인 check의 Promise

  // 타임아웃 신호. AbortSignal.timeout이 없는 브라우저는 AbortController로 대신한다.
  function timeoutSignal() {
    if (typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function") {
      return { signal: AbortSignal.timeout(timeoutMs), done() {} };
    }
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), timeoutMs);
    return { signal: ctl.signal, done() { clearTimeout(t); } };
  }

  async function fetchJson(path) {
    // no-cache: 매번 ETag/If-None-Match로 확인하고 바뀌지 않았으면 304로 끝난다.
    const t = timeoutSignal();
    try {
      const r = await fetch(base + path, { cache: "no-cache", signal: t.signal });
      if (r.status === 404) return { missing: true };
      if (!r.ok) throw new Error(`${path} ${r.status}`);
      return { value: await r.json() };
    } finally {
      t.done();
    }
  }

  // opts.refresh: 캐시를 무시하고 다시 받는다. 404(null)는 캐시하지 않아 다음 호출에서 다시 시도한다.
  async function load(path, opts = {}) {
    if (!opts.refresh && cache.has(path)) return cache.get(path);
    try {
      const r = await fetchJson(path);
      if (r.missing) return null;
      cache.set(path, r.value);
      return r.value;
    } catch (e) {
      console.warn("데이터 받기 실패", path, e);
      return cache.has(path) ? cache.get(path) : null;
    }
  }

  function emit(paths) {
    for (const fn of listeners) {
      try { fn(paths); } catch (e) { console.warn("데이터 변경 처리 실패", e); }
    }
  }

  async function refresh(paths) {
    const done = [];
    await Promise.all(paths.map(async (p) => {
      try {
        const r = await fetchJson(p);
        if (!r.missing) { cache.set(p, r.value); done.push(p); }
      } catch (e) {
        console.warn("데이터 받기 실패(이전 값 유지)", p, e);
      }
    }));
    if (done.length) emit(done);
    return done;
  }

  // 한 번에 하나만 돈다. 진행 중이면 그 Promise를 돌려준다.
  function check() {
    if (!checking) checking = doCheck().finally(() => { checking = null; });
    return checking;
  }

  async function doCheck() {
    try {
      if (!legacy) {
        const r = await fetchJson("live/version.json");
        if (r.missing) legacy = true;
        else {
          const next = r.value;
          const paths = changedFiles(version, next);
          const prev = version;
          version = next;
          if (paths.length) {
            const done = await refresh(paths);
            // 받기에 실패한 파일은 다음 확인에서 다시 받도록 해시를 되돌린다.
            const files = { ...version.files };
            for (const p of paths) {
              if (done.includes(p)) continue;
              if (prev && prev.files && p in prev.files) files[p] = prev.files[p];
              else delete files[p];
            }
            version = { ...version, files };
          }
          return;
        }
      }
      // 옛 형식: latest.json만 본다.
      const r = await fetchJson("latest.json");
      if (r.missing) return;
      const old = cache.get("latest.json");
      if (!old || old.updated_at !== r.value.updated_at) {
        cache.set("latest.json", r.value);
        emit(["latest.json"]);
      }
    } catch (e) {
      console.warn("확인 실패(이전 값 유지)", e);
    }
  }

  function schedule() {
    clearTimeout(timer);
    timer = null;
    if (document.hidden) return;
    timer = setTimeout(async () => {
      await check();
      schedule();
    }, nextDelay(version, pollMs));
  }

  function start() {
    if (started) return;
    started = true;
    document.addEventListener("visibilitychange", async () => {
      if (document.hidden) {
        clearTimeout(timer);
        timer = null;
      } else {
        await check();
        schedule();
      }
    });
    check().then(schedule);
  }

  return {
    get: (path) => (cache.has(path) ? cache.get(path) : null),
    load,
    on: (fn) => { listeners.push(fn); },
    start,
    check,
  };
}
