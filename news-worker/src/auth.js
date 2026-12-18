// 관리자 로그인: 비밀번호는 워커 비밀값 ADMIN_PASSWORD, 세션 서명 키는 SESSION_KEY.
// 둘 다 코드·저장소에 두지 않는다.

const enc = new TextEncoder();
export const SESSION_DAYS = 7;
export const COOKIE = "rn_admin";

function b64url(buf) {
  let s = "";
  for (const b of new Uint8Array(buf)) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function hmac(key, data) {
  const k = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return b64url(await crypto.subtle.sign("HMAC", k, enc.encode(data)));
}

async function sha(data) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(data)));
}

// 길이·내용과 상관없이 같은 시간에 비교한다(해시끼리 비교).
export async function samePassword(given, real) {
  if (!real) return false;
  const a = await sha(String(given ?? ""));
  const b = await sha(String(real));
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

export async function makeToken(key, now = Date.now()) {
  const exp = String(now + SESSION_DAYS * 86400000);
  return `${exp}.${await hmac(key, exp)}`;
}

export async function checkToken(key, token, now = Date.now()) {
  if (!key || !token) return false;
  const [exp, sig] = String(token).split(".");
  if (!exp || !sig || !(Number(exp) > now)) return false;
  const want = await hmac(key, exp);
  if (want.length !== sig.length) return false;
  let diff = 0;
  for (let i = 0; i < want.length; i++) diff |= want.charCodeAt(i) ^ sig.charCodeAt(i);
  return diff === 0;
}

export function readCookie(req, name = COOKIE) {
  const raw = req.headers.get("Cookie") || "";
  for (const part of raw.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return v.join("=");
  }
  return null;
}

export function sessionCookie(token, maxAge = SESSION_DAYS * 86400) {
  return `${COOKIE}=${token}; Path=/admin; HttpOnly; Secure; SameSite=Strict; Max-Age=${maxAge}`;
}
