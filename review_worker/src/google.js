// Google id_token checks for Connect (D17e) + HMAC-signed values (Connect / runner states) + small reply helpers. FAILS CLOSED.
// D19: there is no Google sign-in any more — partner hosts sign in with Cloudflare Access (tenant.js partnerWho).
// Runtime: WebCrypto + fetch only. Nothing here logs an email, token or claim (error type only).

import { b64urlBytes, b64urlJson, jwkMap, importJwk } from "./auth.js";

export const GOOGLE = {
  AUTH_URL: "https://accounts.google.com/o/oauth2/v2/auth",
  TOKEN_URL: "https://oauth2.googleapis.com/token",
  JWKS_URL: "https://www.googleapis.com/oauth2/v3/certs",
  ISS: ["https://accounts.google.com", "accounts.google.com"],
};

const JWKS_TTL_MS = 10 * 60 * 1000;
const REFETCH_MIN_MS = 30 * 1000;
const SKEW_S = 60;
const MAX_TOKEN_LEN = 16384;
const EMAIL_RE = /^[^@\s]{1,64}@[^@\s]{1,190}$/;
const FLAGS = "; Path=/; HttpOnly; Secure; SameSite=Lax";   // no Domain: host-only (__Host- prefix)

const enc = new TextEncoder();
let jwks = null;       // {fetchedAt, keys}
let inflight = null;   // one JWKS fetch at a time per isolate
const hmacKeys = new Map();

/** Test-only: forget the JWKS cache and imported HMAC keys. */
export function _resetGoogleForTests() {
  jwks = null;
  inflight = null;
  hmacKeys.clear();
}

const nowS = () => Math.floor(Date.now() / 1000);

export function b64url(input) {
  const bytes = typeof input === "string" ? enc.encode(input) : new Uint8Array(input);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export const keyOk = (env) => typeof (env && env.SESSION_KEY) === "string" && env.SESSION_KEY.length >= 32;

async function hmacKey(env) {
  let k = hmacKeys.get(env.SESSION_KEY);
  if (!k) {
    k = await crypto.subtle.importKey("raw", enc.encode(env.SESSION_KEY), { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]);
    hmacKeys.set(env.SESSION_KEY, k);
  }
  return k;
}

export const sign = async (env, label, p) =>
  b64url(await crypto.subtle.sign("HMAC", await hmacKey(env), enc.encode(label + "|" + p)));

/** "p.s" → payload object, only if the HMAC (constant time, via subtle.verify) and shape are valid, else null. */
export async function openSigned(env, label, value) {
  try {
    if (typeof value !== "string" || value.length > 2048) return null;
    const parts = value.split(".");
    if (parts.length !== 2) return null;
    const ok = await crypto.subtle.verify("HMAC", await hmacKey(env), b64urlBytes(parts[1]), enc.encode(label + "|" + parts[0]));
    if (!ok) return null;
    const p = b64urlJson(parts[0]);
    return p.v === 1 ? p : null;
  } catch {
    return null;
  }
}

export function cookieOf(request, name) {
  for (const part of (request.headers.get("Cookie") || "").split(";")) {
    const i = part.indexOf("=");
    if (i >= 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return null;
}

export function reply(status, body, { cookies = [], headers = {} } = {}) {
  const h = new Headers({
    "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex", ...headers,
  });
  if (body !== null) h.set("Content-Type", "text/html; charset=utf-8");
  for (const c of cookies) h.append("Set-Cookie", c);
  return new Response(body, { status, headers: h });
}

export const cookie = (name, value, maxAge) => `${name}=${value}${FLAGS}; Max-Age=${maxAge}`;
/** D14: the one owner host Google sends every Connect back to (Google's redirect list has no API); null = none.
 * The FIRST real OWNER_HOSTS entry: keep the owner host (registered in Google) first in that list. */
export const fixedHost = (env) => String((env && env.OWNER_HOSTS) || "").split(",").map((h) => h.trim().toLowerCase())
  .find((h) => /^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(h)) || null;

async function jwksKey(kid) {
  const load = async () => {
    if (!inflight) {
      inflight = (async () => {
        let body;
        try {
          const res = await fetch(GOOGLE.JWKS_URL, { headers: { accept: "application/json" } });
          if (!res || !res.ok) throw 0;
          body = await res.json();
        } catch {
          throw Object.assign(new Error("jwks"), { status: 503 });
        }
        const keys = jwkMap(body);
        if (!keys.size) throw Object.assign(new Error("jwks"), { status: 503 });
        return (jwks = { fetchedAt: Date.now(), keys });
      })().finally(() => { inflight = null; });
    }
    return inflight;
  };
  let c = jwks;
  if (!c || Date.now() - c.fetchedAt >= JWKS_TTL_MS) c = await load();
  let entry = c.keys.get(kid);
  if (!entry && Date.now() - c.fetchedAt >= REFETCH_MIN_MS) {   // rotation: one forced refetch per 30 s
    c = await load();
    entry = c.keys.get(kid);
  }
  if (!entry) throw Object.assign(new Error("kid"), { status: 403 });
  return (entry.key ||= await importJwk(entry.jwk));
}

const SUB_RE = /^[A-Za-z0-9_-]{1,255}$/;
/**
 * D17: the Google account a Connect consent came from — {sub, email} of the id_token the token endpoint sent with it,
 * fully checked (idPayload) — or null (none sent, or a failed check: the callback then saves nothing, D17 e3).
 * Only the two claims leave this function; the id_token itself is never stored or logged.
 */
export async function connectIdentity(token, env) {
  try {
    const p = await idPayload(token, env);
    if (typeof p.sub !== "string" || !SUB_RE.test(p.sub)) throw new Error("sub");
    return { sub: p.sub, email: p.email.toLowerCase() };
  } catch (e) {
    // a fixed check name (or the error's type), never a claim or a piece of the token
    console.error("connect: idtoken", e && ID_CHECKS.has(e.message) ? e.message : (e && e.constructor && e.constructor.name) || "error");
    return null;
  }
}
const ID_CHECKS = new Set(["token", "header", "sig", "kid", "jwks", "aud", "iss", "exp", "iat", "unverified", "email", "sub"]);

/** The checked claims of a Google id_token: signature (Google's keys), audience, issuer, time, verified email. */
async function idPayload(token, env) {
  if (typeof token !== "string" || token.length > MAX_TOKEN_LEN) throw new Error("token");
  const parts = token.split(".");
  if (parts.length !== 3 || parts.some((x) => !x)) throw new Error("token");
  const header = b64urlJson(parts[0]);
  if (header.alg !== "RS256" || typeof header.kid !== "string" || !header.kid || header.kid.length > 256 || header.crit !== undefined) {
    throw new Error("header");
  }
  const payload = b64urlJson(parts[1]);
  const sig = b64urlBytes(parts[2]);
  const key = await jwksKey(header.kid);
  if (!(await crypto.subtle.verify({ name: "RSASSA-PKCS1-v1_5" }, key, sig, enc.encode(parts[0] + "." + parts[1])))) {
    throw new Error("sig");
  }
  const cid = env.GOOGLE_SIGNIN_CLIENT_ID, now = nowS();
  const auds = typeof payload.aud === "string" ? [payload.aud] : Array.isArray(payload.aud) ? payload.aud : [];
  if (!auds.includes(cid) || (payload.azp !== undefined && payload.azp !== cid)) throw new Error("aud");
  if (!GOOGLE.ISS.includes(payload.iss)) throw new Error("iss");
  if (typeof payload.exp !== "number" || !(payload.exp > now - SKEW_S)) throw new Error("exp");
  if (typeof payload.iat !== "number" || !(payload.iat <= now + SKEW_S)) throw new Error("iat");
  if (payload.email_verified !== true) throw new Error("unverified");
  if (typeof payload.email !== "string" || !EMAIL_RE.test(payload.email)) throw new Error("email");
  return payload;
}
