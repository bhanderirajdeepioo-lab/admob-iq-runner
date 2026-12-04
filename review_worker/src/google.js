// Google sign-in for partner hosts + a signed, host-bound session cookie. FAILS CLOSED.
// Runtime: WebCrypto + fetch only. Nothing here logs an email, token or claim (error type only).

import { b64urlBytes, b64urlJson, jwkMap, importJwk } from "./auth.js";

export const GOOGLE = {
  AUTH_URL: "https://accounts.google.com/o/oauth2/v2/auth",
  TOKEN_URL: "https://oauth2.googleapis.com/token",
  JWKS_URL: "https://www.googleapis.com/oauth2/v3/certs",
  ISS: ["https://accounts.google.com", "accounts.google.com"],
};
export const SESSION_COOKIE = "__Host-hs", STATE_COOKIE = "__Host-hs_st";
export const SESSION_TTL_S = 43200, STATE_TTL_S = 600;
export const SIGNIN_ROLES = new Set(["partner_admin", "partner_viewer", "staff"]);   // staff only on a tenant they are assigned to (AM5)

const JWKS_TTL_MS = 10 * 60 * 1000;
const REFETCH_MIN_MS = 30 * 1000;
const SKEW_S = 60;
const MAX_TOKEN_LEN = 16384;
const EMAIL_RE = /^[^@\s]{1,64}@[^@\s]{1,190}$/;
const RETURN_RE = /^\/(?!\/)[^\\\s]{0,511}$/;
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

/** Cookie VALUE for a session of `email` on `host`, valid until unix `exp`. */
export async function signSession(env, { email, host, tenant, exp }) {
  const p = b64url(JSON.stringify({ v: 1, e: email, h: host, t: tenant, x: exp }));
  return p + "." + (await sign(env, "hs1", p));
}

/** The verified session of this request on this host, or null. The caller checks tenant + membership. */
export async function readSession(request, env, url) {
  if (!keyOk(env)) return null;
  const s = await openSigned(env, "hs1", cookieOf(request, SESSION_COOKIE));
  if (!s || s.h !== url.hostname || typeof s.x !== "number" || !(s.x > nowS()) || typeof s.e !== "string") return null;
  return { email: s.e, tenant: s.t };
}

export function reply(status, body, { cookies = [], headers = {} } = {}) {
  const h = new Headers({
    "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex", ...headers,
  });
  if (body !== null) h.set("Content-Type", "text/html; charset=utf-8");
  for (const c of cookies) h.append("Set-Cookie", c);
  return new Response(body, { status, headers: h });
}

const page = (status, text, opts) =>
  reply(status, `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Sign in</title><p>${text}</p>`, opts);
const redirect = (to, cookies) => reply(302, null, { cookies, headers: { Location: to } });
export const cookie = (name, value, maxAge) => `${name}=${value}${FLAGS}; Max-Age=${maxAge}`;
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
/** C-P3: "Access nahi hai" only when Google told us the email and it is not let in; the email (escaped) shows which
 * account was used, the reason (not_member / disabled / role) stays out of the page. */
const denied = (email) => page(403, `Is Google account (<b>${esc(email)}</b>) ko access nahi hai — owner se baat karo. `
  + '<a href="/auth/login">Dusre account se login karein</a>');
/** C-P3: the sign-in broke before Google told us who it is: say so, why, and log the reason code. Nothing goes to D1:
 * anyone can open a callback URL without signing in, so a D1 row would let them fill the table. Also used by the owner
 * host's fixed callback (D14), which refuses a bad state with 404 and links back to the partner host when it knows it. */
const GOOGLE_ERRORS = new Set(["access_denied", "admin_policy_enforced", "disallowed_useragent", "org_internal", "invalid_client",
  "invalid_request", "invalid_scope", "unauthorized_client", "unsupported_response_type", "server_error", "temporarily_unavailable",
  "interaction_required", "login_required", "consent_required", "account_selection_required"]);
const FAILED = {
  "google:access_denied": "aapne Google par Continue nahi dabaya (Cancel)", google: "Google ne login rok diya",
  state: "login link adhoora ya badla hua tha", expired: "Google par 10 minute se zyada lag gaye",
  host: "login kisi aur address se shuru hua tha",
  cookie: "browser ne login cookie wapas nahi bheja (ya dusre tab me login pehle hi ho chuka) — site naye tab me kholein",
  nonce: "ye purani ya dusre tab ki login koshish thi", code: "Google ne login code nahi bheja",
  token: "Google ka jawab jaanch me sahi nahi nikla", token_http: "Google ne login code nahi maana (purana, pehle hi use ho chuka, ya setup galat)",
  token_empty: "Google ka jawab adhoora tha", token_net: "Google se baat nahi ho payi — thodi der baad try karein",
  keys_net: "Google se baat nahi ho payi — thodi der baad try karein",
};
const hintOf = (why) => FAILED[why] || (/^token_http_5/.test(why) ? FAILED.token_net : FAILED[why.replace(/_\d+$/, "")])
  || FAILED[why.split(":")[0]];   // a Google 5xx is "try later", not a bad code
export function loginFailed(why, { status = 403, login = "/auth/login" } = {}) {
  console.log("login_failed", why);
  const next = login ? ` <a href="${esc(login)}">Dobara login karein</a>` : " Apni company ke dashboard address se dobara login karein.";
  return page(status, `Login poora nahi hua — dobara try karein.${next}<br><small>Wajah: ${esc(hintOf(why))} (${esc(why)})</small>`);
}

/** D14: the one owner host Google sends every sign-in / Connect back to (Google's redirect list has no API); null = none.
 * The FIRST real OWNER_HOSTS entry: keep the owner host (registered in Google) first in that list. */
export const fixedHost = (env) => String((env && env.OWNER_HOSTS) || "").split(",").map((h) => h.trim().toLowerCase())
  .find((h) => /^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(h)) || null;

const safeReturn = (r) => (typeof r === "string" && RETURN_RE.test(r) && !r.startsWith("/auth/") ? r : "/");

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

/** Lower-cased verified email of a Google id_token. Throws: .status 503 (Google unreachable), else treated as 403. */
async function verifyIdToken(token, env) {
  return (await idPayload(token, env)).email.toLowerCase();
}

const SUB_RE = /^[A-Za-z0-9_-]{1,255}$/;
/**
 * D17: the Google account a Connect consent came from — {sub, email} of the id_token the token endpoint sent with it,
 * checked exactly as a sign-in's — or null (none sent, or a failed check: the callback then saves nothing, D17 e3).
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

/** /auth/login, /auth/callback, /auth/logout for a partner host. See deps in the spec. */
export async function authRoute(request, env, url, site, deps) {
  try {
    if (request.method !== "GET") return reply(405, null, { headers: { Allow: "GET" } });
    const path = url.pathname;
    if (path === "/auth/logout") {
      return page(200, 'Logout ho gaya. <a href="/auth/login">Login</a>', { cookies: [cookie(SESSION_COOKIE, "", 0)] });
    }
    if (path !== "/auth/login" && path !== "/auth/callback") return page(404, "Not found");
    if (!env.GOOGLE_SIGNIN_CLIENT_ID || !env.GOOGLE_SIGNIN_CLIENT_SECRET || !keyOk(env)) return page(500, "Misconfigured");

    const back = fixedHost(env) || url.hostname;   // D14: one fixed callback on the owner host, relayed back here
    const redirectUri = `https://${back}/auth/callback`;
    if (path === "/auth/login") {
      const nonce = b64url(crypto.getRandomValues(new Uint8Array(16)));
      const q = b64url(JSON.stringify({ v: 1, n: nonce, h: url.hostname, r: safeReturn(url.searchParams.get("r")), x: nowS() + STATE_TTL_S }));
      const state = q + "." + (await sign(env, "st1", q));
      const to = `${GOOGLE.AUTH_URL}?client_id=${encodeURIComponent(env.GOOGLE_SIGNIN_CLIENT_ID)}`
        + `&redirect_uri=${encodeURIComponent(redirectUri)}&response_type=code&scope=openid%20email`
        + `&state=${encodeURIComponent(state)}&prompt=select_account`;
      return redirect(to, [cookie(STATE_COOKIE, nonce, STATE_TTL_S)]);
    }

    // /auth/callback
    const gErr = url.searchParams.get("error");
    if (gErr !== null) return loginFailed("google:" + (GOOGLE_ERRORS.has(gErr) ? gErr : "other"));   // never echo free text
    const st = await openSigned(env, "st1", url.searchParams.get("state"));
    if (!st) return loginFailed("state");
    if (typeof st.x !== "number" || !(st.x > nowS())) return loginFailed("expired");
    if (st.h !== url.hostname) return loginFailed("host");
    const nonce = cookieOf(request, STATE_COOKIE);
    if (!nonce) return loginFailed("cookie");
    if (st.n !== nonce) return loginFailed("nonce");
    const code = url.searchParams.get("code");
    if (!code) return loginFailed("code");

    let tokenRes;
    try {
      tokenRes = await fetch(GOOGLE.TOKEN_URL, {
        method: "POST",
        headers: { "content-type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          code, client_id: env.GOOGLE_SIGNIN_CLIENT_ID, client_secret: env.GOOGLE_SIGNIN_CLIENT_SECRET,
          redirect_uri: redirectUri, grant_type: "authorization_code",
        }).toString(),
      });
    } catch {
      return loginFailed("token_net", { status: 503 });
    }
    let idToken;
    try {
      idToken = tokenRes.status === 200 ? (await tokenRes.json()).id_token : null;
    } catch {
      idToken = null;
    }
    if (!idToken) return loginFailed(tokenRes.status === 200 ? "token_empty" : "token_http_" + tokenRes.status, { status: 503 });

    let email;
    try {
      email = await verifyIdToken(idToken, env);
    } catch (e) {
      if (e && e.status === 503) return loginFailed("keys_net", { status: 503 });
      return loginFailed("token");
    }

    const tenantId = site.tenant.id;
    // D13: the owner (ADMIN_EMAILS) signs in on every partner host, no member row; partnerWho gives the viewer's view
    const owner = deps.isOwner?.(email) === true;
    const m = owner ? null : await deps.member(email, tenantId);
    const why = owner ? null : !m ? "not_member"
      : !(m.disabled === 0 || m.disabled === false) ? "disabled"
        : !SIGNIN_ROLES.has(m.role) ? "role" : null;   // AM5: staff assigned to this tenant may sign in too
    if (why) {
      await deps.audit({ actor: email, tenant_id: tenantId, action: "login_denied", detail: why });
      return denied(email);
    }
    await deps.audit({ actor: email, tenant_id: tenantId, action: "login", detail: owner ? "owner" : m.role });
    const v = await signSession(env, { email, host: url.hostname, tenant: tenantId, exp: nowS() + SESSION_TTL_S });
    return redirect(safeReturn(st.r), [cookie(SESSION_COOKIE, v, SESSION_TTL_S), cookie(STATE_COOKIE, "", 0)]);
  } catch (e) {
    console.error("auth_error", (e && e.name) || "Error");
    return page(500, "Kuch gadbad ho gayi");
  }
}
