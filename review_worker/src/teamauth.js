// D35b (17 Dec 2026: a user id + password for the team, and the office network lock): the team login's helpers — the same
// rules and code as the owner's other employee login. Web Crypto only, so the Worker and the plain-Node tests
// run the same code. Passwords are made here (the owner never types one) and kept only as a PBKDF2 hash; sessions are random
// tokens kept only as a SHA-256 hash, so a copy of the database gives no working password or session.
export const PBKDF2_ITER = 100000;   // the most Cloudflare Workers allow
export const PASS_LEN = 10;
const ALPHA = "abcdefghjkmnpqrstuvwxyz23456789";   // no i, l, o, 0, 1: easy to read out and type on a phone
export const ID_RE = /^[a-z][a-z0-9._-]{2,23}$/;   // login ID: 3–24 characters, starts with a letter (never an email: no "@")
const RESERVED = ["admin", "administrator", "root", "helsy", "login", "logout", "api", "test"];
export const LOCK_MS = 15 * 60e3;   // login tries are counted over 15 minutes; too many = locked for 15 minutes

const enc = new TextEncoder();
const b64 = (u8) => { let s = ""; for (const x of u8) s += String.fromCharCode(x); return btoa(s); };
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64url = (u8) => b64(u8).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

export function normId(s) {
  const t = String(s == null ? "" : s).trim().toLowerCase();
  return ID_RE.test(t) && !RESERVED.includes(t) ? t : null;
}

// random password from ALPHA without modulo bias (bytes >= 248 are thrown away; 248 = 31 * 8)
export function newPassword(len = PASS_LEN) {
  let out = "";
  while (out.length < len) {
    for (const x of crypto.getRandomValues(new Uint8Array(len * 2))) {
      if (x < 248 && out.length < len) out += ALPHA[x % ALPHA.length];
    }
  }
  return out;
}

async function pbkdf2(pass, salt, iter) {
  const key = await crypto.subtle.importKey("raw", enc.encode(pass), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: iter }, key, 256));
}
export async function hashPassword(pass) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  return `pbkdf2-sha256$${PBKDF2_ITER}$${b64(salt)}$${b64(await pbkdf2(String(pass), salt, PBKDF2_ITER))}`;
}
// false for a wrong password, a missing person or a bad stored value; the same PBKDF2 work is done in every case,
// so the answer time does not tell whether a login ID exists
export async function checkPassword(pass, stored) {
  const p = String(stored || "").split("$");
  const iter = Number(p[1]);
  const ok = p.length === 4 && p[0] === "pbkdf2-sha256" && Number.isInteger(iter) && iter >= 10000 && iter <= PBKDF2_ITER;
  let salt = new Uint8Array(16), want = null;
  if (ok) { try { salt = unb64(p[2]); want = unb64(p[3]); } catch (e) { want = null; } }
  const got = await pbkdf2(String(pass == null ? "" : pass).slice(0, 200), salt, ok ? iter : PBKDF2_ITER);
  if (!want || want.length !== got.length) return false;
  let d = 0;
  for (let i = 0; i < got.length; i++) d |= got[i] ^ want[i];
  return d === 0;
}

export const newToken = () => b64url(crypto.getRandomValues(new Uint8Array(32)));
export const TOKEN_RE = /^[A-Za-z0-9_-]{40,60}$/;
export async function sha256hex(s) {
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(String(s))));
  return Array.from(d, (x) => x.toString(16).padStart(2, "0")).join("");
}
export function cookieOf(req, name) {
  for (const part of (req.headers.get("Cookie") || "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i).trim() === name) {
      try { return decodeURIComponent(part.slice(i + 1).trim()); } catch (e) { return null; }
    }
  }
  return null;
}
// the network a try comes from: an IPv4 address, or the /64 of an IPv6 address (one home or phone holds a whole /64)
export function netOf(ip) {
  const s = String(ip || "").trim().toLowerCase().split("%")[0];
  if (!s.includes(":") || s.includes(".")) return s.slice(0, 64) || "unknown";
  const halves = s.split("::");
  if (halves.length > 2 || !/^[0-9a-f:]+$/.test(s)) return s.slice(0, 64);
  const head = halves[0] ? halves[0].split(":") : [], tail = halves.length === 2 && halves[1] ? halves[1].split(":") : [];
  const fill = halves.length === 2 ? 8 - head.length - tail.length : 0;
  const all = head.concat(Array(Math.max(0, fill)).fill("0"), tail);
  if (all.length !== 8) return s.slice(0, 64);
  return all.slice(0, 4).map((g) => g.replace(/^0+(?=.)/, "")).join(":") + "::/64";
}

// One try is taken BEFORE the password is checked, in one statement, so parallel tries cannot get past the limit (D1 tm_fail).
// ok = false while the key is locked. A good login clears the login ID + network's count (the caller does that).
export async function takeTry(db, k, max) {
  const t = Date.now(), nowIso = new Date(t).toISOString();
  const r = await db.prepare(`INSERT INTO tm_fail (k, n, first_at, until) VALUES (?1, 1, ?2, NULL)
    ON CONFLICT(k) DO UPDATE SET
      n = CASE WHEN tm_fail.first_at < ?3 AND (tm_fail.until IS NULL OR tm_fail.until <= ?2) THEN 1 ELSE tm_fail.n + 1 END,
      first_at = CASE WHEN tm_fail.first_at < ?3 AND (tm_fail.until IS NULL OR tm_fail.until <= ?2) THEN ?2 ELSE tm_fail.first_at END,
      until = CASE
        WHEN tm_fail.first_at < ?3 AND (tm_fail.until IS NULL OR tm_fail.until <= ?2) THEN NULL
        WHEN tm_fail.until IS NOT NULL AND tm_fail.until > ?2 THEN tm_fail.until
        WHEN tm_fail.n + 1 > ?4 THEN ?5
        ELSE NULL END
    RETURNING n, until`).bind(k, nowIso, new Date(t - LOCK_MS).toISOString(), max, new Date(t + LOCK_MS).toISOString()).first();
  const locked = !!(r && r.until && r.until > nowIso);
  return { ok: !locked, n: r ? r.n : 1, minutes: locked ? Math.max(1, Math.ceil((Date.parse(r.until) - t) / 60e3)) : 0 };
}
