// Multi-publisher Phase 3: the token broker of the public runner's partner job (/api/runner/*, owner host only).
// tenants + manifest + rescan (D17): proven by the job's GitHub OIDC token (repo id, workflow file, branch pinned; no stored secret).
// token: google-auth's token_uri; the proof is the manifest's ticket (google-auth cannot send OIDC). progress (D17): the
// build step's stage clock and the run's end, for the partner's lock page; the same ticket (that step has no OIDC). Refresh tokens
// never leave the vault: the job gets 1-hour access tokens for its own tenant's live rows only. FAILS CLOSED.
// Nothing here logs a token, ticket, row id, claim, email or a Google body (error type only).
//
// index.js and this file import each other: json / readCapped are only used at call time.

import { ApiError, b64urlBytes, b64urlJson, jwkMap, importJwk } from "./auth.js";
import { b64url, keyOk, sign, openSigned } from "./google.js";
import { dbReady, TENANT_ID_RE, buildAccounts, tenantRows, RUN_STEPS, RUN_ENDS } from "./tenant.js";
import { openToken, refresh, refreshScopes, configOk, rescanDue } from "./connect.js";

import { json, readCapped } from "./index.js";

export const RUNNER = { AUD: "helsy-runner", CLIENT: "helsy-runner", ISS: "https://token.actions.githubusercontent.com",
                        WORKFLOW: "/.github/workflows/partner.yml@refs/heads/main", TICKET_S: 20400, TOKEN_S: 3500 };
export const FEEDS = ["admob", "ga4", "ads"];

const GH_JWKS = RUNNER.ISS + "/.well-known/jwks";
const PREFIX = "/api/runner/";
const ROUTES = { tenants: "POST", manifest: "POST", token: "POST", rescan: "POST", progress: "POST" };
const JWKS_TTL_MS = 10 * 60 * 1000;
const REFETCH_MIN_MS = 30 * 1000;
const SKEW_S = 60;
const MAX_TOKEN_LEN = 16384;
const TIMEOUT_MS = 10000;
const REPO_ID_RE = /^\d{1,20}$/;
const KEY_RE = /^[A-Za-z0-9_-]{43}$/;
const ROW_RE = /^cn_[A-Za-z0-9_-]{16}$/;
const PROP_RE = /^properties\/\d{1,20}$/;   // the same text as connect.js (module-private there)
const ADS_ID_RE = /^\d{1,12}$/;
const LIVE_ADMOB = "SELECT DISTINCT c.tenant_id FROM connections c, json_each(c.products) j WHERE c.disconnected = 0 AND j.value = 'admob'";

const enc = new TextEncoder();
const errType = (e) => (e && e.constructor && e.constructor.name) || typeof e;
const unauthorized = () => new ApiError(401, "unauthorized");
const nowS = () => Math.floor(Date.now() / 1000);
const list = (v) => (Array.isArray(v) ? v : []);
const ctOf = (request) => (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
function parse(s, fallback) {
  try {
    const v = JSON.parse(s);
    return v && typeof v === "object" && Array.isArray(v) === Array.isArray(fallback) ? v : fallback;
  } catch {
    return fallback;
  }
}

let jwks = null;       // {at, keys}
let inflight = null;   // one JWKS fetch at a time per isolate

/** TEST ONLY: forget the GitHub JWKS of this isolate. */
export function _resetRunnerForTests() {
  jwks = null;
  inflight = null;
}

// ── GitHub OIDC (tenants, manifest) ────────────────────────────────────────────────────────────

function loadJwks() {
  inflight ||= (async () => {
    let body;
    try {
      const res = await fetch(GH_JWKS, { headers: { accept: "application/json" }, redirect: "manual", signal: AbortSignal.timeout(TIMEOUT_MS) });
      if (res.status !== 200) throw new RangeError("status");
      body = await res.json();
    } catch (e) {
      console.error("runner: jwks", errType(e));
      throw new ApiError(503, "auth_unavailable");
    }
    const keys = jwkMap(body);
    if (!keys.size) throw new ApiError(503, "auth_unavailable");
    return (jwks = { at: Date.now(), keys });
  })().finally(() => { inflight = null; });
  return inflight;
}

async function ghKey(kid) {
  let c = jwks;
  if (!c || Date.now() - c.at >= JWKS_TTL_MS) c = await loadJwks();
  let e = c.keys.get(kid);
  if (!e && Date.now() - c.at >= REFETCH_MIN_MS) {   // rotation: one forced refetch per 30 s
    c = await loadJwks();
    e = c.keys.get(kid);
  }
  if (!e) throw unauthorized();
  return (e.key ||= await importJwk(e.jwk));
}

/** The partner job's own GitHub OIDC token (Authorization: Bearer), else 401 / 503; no D1 read. */
async function verifyOidc(request, env) {
  const m = /^Bearer ([^\s]+)$/.exec(request.headers.get("Authorization") || "");
  const tok = m ? m[1] : "";
  if (!tok || tok.length > MAX_TOKEN_LEN) throw unauthorized();
  const parts = tok.split(".");
  if (parts.length !== 3 || parts.some((x) => !x)) throw unauthorized();
  const h = b64urlJson(parts[0]);
  if (h.alg !== "RS256" || typeof h.kid !== "string" || !h.kid || h.kid.length > 256 || h.crit !== undefined) throw unauthorized();
  const c = b64urlJson(parts[1]);
  const sig = b64urlBytes(parts[2]);
  const key = await ghKey(h.kid);
  let ok = false;
  try {
    ok = await crypto.subtle.verify({ name: "RSASSA-PKCS1-v1_5" }, key, sig, enc.encode(parts[0] + "." + parts[1]));
  } catch {
    ok = false;
  }
  if (!ok) throw unauthorized();
  const now = nowS();
  // another repo or fork (repository_id), a branch or PR (ref), another workflow file or a caller of one (workflow_ref)
  if (c.iss !== RUNNER.ISS || c.aud !== RUNNER.AUD || typeof c.exp !== "number" || !(c.exp > now - SKEW_S)
    || typeof c.nbf !== "number" || !(c.nbf <= now + SKEW_S) || c.repository_id !== env.RUNNER_REPO_ID
    || typeof c.repository !== "string" || c.workflow_ref !== c.repository + RUNNER.WORKFLOW || c.ref !== "refs/heads/main") {
    throw unauthorized();
  }
}

// ── opaque keys, tickets ───────────────────────────────────────────────────────────────────────

const keyOf = (env, t) => sign(env, "rk1", t);   // 43 chars, no tenant id inside

async function ticketOf(env, t, x) {
  const q = b64url(JSON.stringify({ v: 1, t, x }));
  return q + "." + (await sign(env, "rt1", q));
}

/** The ticket's {t, x} (tenant id, expiry: also its run's mark), or null (bad signature, shape or expired). */
async function ticketOpen(env, ticket) {
  if (!keyOk(env)) return null;
  const p = await openSigned(env, "rt1", ticket);
  return p && typeof p.t === "string" && TENANT_ID_RE.test(p.t) && typeof p.x === "number" && p.x > nowS() ? p : null;
}
const ticketTenant = async (env, ticket) => ((await ticketOpen(env, ticket)) || {}).t || null;

// ── tenants, manifest ──────────────────────────────────────────────────────────────────────────

/** A D1 error after the schema check → 503 db_unavailable (§3.8), never a 500. */
async function d1(f) {
  try {
    return await f();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    console.error("runner: d1", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
}

/**
 * The tenants a partner job may build: none of their accounts in the root build (the root tenant is never listed),
 * ≥ 1 assigned account, ≥ 1 live AdMob row. The root list fails closed: unreadable or empty → 503, no tenant.
 */
async function eligible(env, url) {
  const root = await buildAccounts(env, url);
  if (!root) throw new ApiError(503, "root_unavailable");
  const rows = await d1(() => tenantRows(env));
  const db = await dbReady(env);
  const live = new Set((await d1(() => db.prepare(LIVE_ADMOB).all())).results.map((r) => r.tenant_id));
  return rows.filter((t) => t.accounts.size > 0 && !root.some((a) => t.accounts.has(a)) && live.has(t.id));
}

async function hTenants(c) {
  const keys = await Promise.all((await eligible(c.env, c.url)).map((t) => keyOf(c.env, t.id)));
  return json(200, { ok: true, keys: keys.sort() });
}

/** D17: the job's first call — the due Connect items of every partner looked at again (counts only; nothing else returned). */
async function hRescan(c) {
  return json(200, { ok: true, ...(await rescanDue(c.env, c.url, c.ctx)) });
}

const products = (r) => parse(r.products, []);
const FOUND = new WeakMap();   // one parse per row read: found_json reaches ~160 KB and the route runs on a 10 ms CPU budget
const found = (r) => { if (!FOUND.has(r)) FOUND.set(r, parse(r.found_json, {})); return FOUND.get(r); };
const okEntry = (r, p) => { const e = found(r)[p]; return e && typeof e === "object" && !e.error ? e : null; };
/** The scan entry of AdMob account `acc` in row `r`, when that scan succeeded and the account was read. */
const accEntry = (r, acc) => { const e = okEntry(r, "admob"); return (e && list(e.accounts).find((x) => x && x.id === acc && !x.err)) || null; };

async function hManifest(c) {
  const { env, request } = c;
  if (ctOf(request) !== "application/json") throw new ApiError(415, "unsupported_media_type");
  const buf = await readCapped(request, 1024);
  if (buf === null) throw new ApiError(413, "payload_too_large");
  let b;
  try {
    b = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buf));
  } catch {
    b = null;
  }
  if (!b || typeof b !== "object" || Array.isArray(b) || typeof b.key !== "string" || !KEY_RE.test(b.key)) {
    throw new ApiError(400, "bad_request", { field: "key" });
  }
  let tenant = null;
  for (const t of await eligible(env, c.url)) if ((await keyOf(env, t.id)) === b.key) tenant = t;
  if (!tenant) throw new ApiError(404, "not_found");
  const db = await dbReady(env);
  // a partner-made row wins; an owner-made one (the owner's Gmail also sees the root's accounts) only where none serves
  const rows = (await d1(() => db.prepare("SELECT id, products, owner_made, found_json FROM connections WHERE tenant_id = ? AND disconnected = 0 "
    + "ORDER BY owner_made, created_at, id").bind(tenant.id).all())).results;
  const admobRows = rows.filter((r) => products(r).includes("admob"));
  if (!admobRows.length) throw new ApiError(404, "not_found");
  const used = [...tenant.accounts].sort().map((acc) => ({ acc, row: admobRows.find((r) => accEntry(r, acc)) || admobRows[0] }));
  if (await d1(() => db.prepare("SELECT 1 AS x FROM tenant_accounts WHERE tenant_id != ? AND account_id IN (SELECT value FROM json_each(?))")
    .bind(tenant.id, JSON.stringify(used.map((u) => u.acc))).first())) throw new ApiError(409, "account_taken");
  // P: the Android packages of the assigned accounts' apps (never shown, stored or sent)
  const P = new Set(used.flatMap(({ acc, row }) => list((accEntry(row, acc) || {}).apps))
    .filter((a) => a && a.platform === "ANDROID" && typeof a.store_id === "string" && a.store_id).map((a) => a.store_id));
  const own = rows.filter((r) => !r.owner_made);
  const ga4 = {}, props = new Set();
  for (const r of own) {
    const e = products(r).includes("ga4") && okEntry(r, "ga4");
    if (!e) continue;
    const hit = list(e.accounts).flatMap((a) => list(a && a.properties)).filter((p) => p && PROP_RE.test(p.id || "")
      && list(p.streams).some((s) => s && s.platform === "ANDROID" && P.has(s.package)));
    if (!hit.length) continue;
    ga4[r.id] = r.id;
    for (const p of hit) props.add(p.id.slice("properties/".length));
  }
  // D16: every own Ads login whose app campaigns (its own or a child account's) match the AdMob apps, each login id once
  // (the first row that reads it). `ads` stays the first one (the build's one-login settings); the build asks every
  // customer through the first login that lists it, so an account under an MCC and also direct is counted once.
  const adsLogins = [];
  for (const r of own) {
    const e = products(r).includes("ads") && okEntry(r, "ads");
    for (const cu of e ? list(e.customers) : []) {
      if (cu && !cu.err && ADS_ID_RE.test(cu.id || "") && !adsLogins.some((x) => x.login_customer_id === cu.id)
        && [cu, ...list(cu.children)].some((y) => list(y && y.apps).some((a) => a && a.store === "GOOGLE_APP_STORE" && P.has(a.store_id)))) {
        adsLogins.push({ refresh_token: r.id, login_customer_id: cu.id });
      }
    }
  }
  // D17b: the 🆕 apps of these accounts (not ticked yet): the build keeps them off every view and lists them unticked
  const newApps = (await d1(() => db.prepare("SELECT app_id, account_id, name FROM tenant_apps WHERE tenant_id = ? AND state = 'new' "
    + "AND account_id IN (SELECT value FROM json_each(?)) ORDER BY account_id, app_id").bind(tenant.id, JSON.stringify(used.map((u) => u.acc))).all())).results;
  // D17 (C-P10): this run starts here (the partner's lock page shows it); a failed write never stops the build
  const x = nowS() + RUNNER.TICKET_S, at = new Date().toISOString();
  try {
    await db.prepare("INSERT INTO partner_runs (tenant_id, run, started_at, state, step, updated_at) VALUES (?,?,?,'running',NULL,?) ON CONFLICT (tenant_id) "
      + "DO UPDATE SET run = excluded.run, started_at = excluded.started_at, state = 'running', step = NULL, updated_at = excluded.updated_at")
      .bind(tenant.id, x, at, at).run();
  } catch (e) {
    console.error("runner: run", errType(e));
  }
  return json(200, {
    ok: true, tenant: tenant.id, ticket: await ticketOf(env, tenant.id, x),
    admob: used.map(({ acc, row }) => ({ account_id: acc, refresh_token: row.id })),
    ga4, ga4_props: [...props].sort((x, y) => x.length - y.length || (x < y ? -1 : x > y ? 1 : 0)),
    ads: adsLogins[0] || null, ads_logins: adsLogins, new_apps: newApps,
  });
}

// ── token (google-auth's token_uri; RFC 6749 §5.2 error bodies) ────────────────────────────────

async function hToken(c) {
  const { env, request } = c;
  const fail = (status, error) => json(status, { error });
  if (ctOf(request) !== "application/x-www-form-urlencoded") return fail(415, "unsupported_media_type");
  const buf = await readCapped(request, 4096);
  if (buf === null) return fail(413, "payload_too_large");
  const f = new URLSearchParams(new TextDecoder().decode(buf));
  if (f.get("grant_type") !== "refresh_token") return fail(400, "unsupported_grant_type");
  const tenant = f.get("client_id") === RUNNER.CLIENT ? await ticketTenant(env, f.get("client_secret")) : null;
  if (!tenant) return fail(401, "invalid_client");
  const id = f.get("refresh_token");
  if (!ROW_RE.test(id || "")) return fail(400, "invalid_grant");
  let db, row;
  try {
    db = await dbReady(env);
    row = await db.prepare("SELECT * FROM connections WHERE id = ? AND tenant_id = ? AND disconnected = 0").bind(id, tenant).first();
  } catch (e) {
    console.error("runner: token", errType(e));
    return fail(503, "temporarily_unavailable");
  }
  if (!row) return fail(400, "invalid_grant");
  // an owner-made row feeds AdMob only (LP5); a refresh asks only for granted ∩ registry scopes
  const feeds = row.owner_made ? ["admob"] : FEEDS;
  const scopes = [...new Set(products(row).filter((p) => feeds.includes(p)).flatMap((p) => refreshScopes(row, p)))];
  if (!scopes.length) return fail(400, "invalid_scope");
  if (!configOk(env)) return fail(503, "temporarily_unavailable");
  let r;
  try {
    r = await refresh(env, await openToken(env, "cn1|" + tenant + "|" + row.id, row.enc_token, row.iv), scopes);
  } catch {
    r = { dead: true };   // key changed, row damaged or copied: Reconnect
  }
  if (r.token) return json(200, { access_token: r.token, expires_in: RUNNER.TOKEN_S, token_type: "Bearer" });
  if (!r.dead) return fail(503, "temporarily_unavailable");
  // tied to the token as read: a Reconnect that replaced it is never marked
  try {
    await db.prepare("UPDATE connections SET disconnected = 1 WHERE id = ? AND enc_token = ?").bind(row.id, row.enc_token).run();
  } catch (e) {
    console.error("runner: token", errType(e));
    return fail(503, "temporarily_unavailable");   // unmarked: the next build's refresh marks it
  }
  return fail(400, "invalid_grant");
}

// ── progress (D17, C-P10): a build stage or the run's end, for this run only ────────────────────────

// what a report may follow: a stage only while the run builds; built after that; pushed or failed after either
const AFTER = { step: "'running'", built: "'running'", pushed: "'running','built'", failed: "'running','built'" };

async function hProgress(c) {
  const { env, request } = c;
  const a = request.headers.get("Authorization") || "";
  const tk = a.startsWith("Bearer ") ? await ticketOpen(env, a.slice(7)) : null;
  if (!tk) throw unauthorized();
  if (ctOf(request) !== "application/x-www-form-urlencoded") throw new ApiError(415, "unsupported_media_type");
  const buf = await readCapped(request, 256);
  if (buf === null) throw new ApiError(413, "payload_too_large");
  const f = new URLSearchParams(new TextDecoder().decode(buf));
  const step = f.get("step"), state = f.get("state");
  // exactly one field: a stage clock name or an end, nothing else
  // (RUN_STEPS read at call time: tenant.js and this file import each other through index.js)
  const kind = [...f.keys()].length !== 1 ? null : RUN_STEPS.some((x) => x[0] === step) ? "step" : RUN_ENDS.includes(state) ? state : null;
  if (!kind) throw new ApiError(400, "bad_request");
  const db = await dbReady(env);
  const r = await d1(() => db.prepare(`UPDATE partner_runs SET ${kind === "step" ? "step" : "state"} = ?, updated_at = ? WHERE tenant_id = ? AND run = ? `
    + `AND state IN (${AFTER[kind]})`).bind(kind === "step" ? step : state, new Date().toISOString(), tk.t, tk.x).run());
  if (!r.meta.changes) throw new ApiError(409, "not_this_run");   // an older run's ticket, or after its end: nothing saved
  return json(200, { ok: true });
}

const HANDLERS = { tenants: hTenants, manifest: hManifest, token: hToken, rescan: hRescan, progress: hProgress };

/** /api/runner/{tenants,manifest,token,rescan,progress} POST — the owner host only (a partner host classifies it owner → 404). */
export async function runnerApi(request, env, url, rc, ctx) {
  if (rc.site.mode !== "owner") throw new ApiError(404, "not_found");   // before any D1 or env read
  const name = url.pathname.slice(PREFIX.length);
  if (!Object.hasOwn(ROUTES, name)) throw new ApiError(404, "not_found");
  if (request.method !== ROUTES[name]) throw new ApiError(405, "method_not_allowed", { allow: ROUTES[name] });
  if (name !== "token" && name !== "progress") {
    if (typeof env.RUNNER_REPO_ID !== "string" || !REPO_ID_RE.test(env.RUNNER_REPO_ID) || !keyOk(env)) throw new ApiError(500, "misconfigured");
    await verifyOidc(request, env);
  }
  return HANDLERS[name]({ request, env, url, ctx });
}
