// Multi-publisher Phase 3: the token broker of the public runner's partner job (/api/runner/*, owner host only).
// tenants + manifest + rescan (D17): proven by the job's GitHub OIDC token (repo id, workflow file, branch pinned; no stored secret).
// token: google-auth's token_uri; the proof is the manifest's ticket (google-auth cannot send OIDC). progress (D17): the
// build step's stage clock and the run's end, for the partner's lock page; the same ticket (that step has no OIDC). Refresh tokens
// never leave the vault: the job gets 1-hour access tokens for its own tenant's live rows only — and (D26) for the owner's
// Google Ads lines (the root company's) its run's manifest gave, Google Ads scope only. FAILS CLOSED.
// root (16 Dec 2026): the root build (refresh.yml / numbers.yml OIDC) on the root company's own owner lines — row ids per
// product + a root ticket; /token then mints one product of such a line a request (the build falls back to its GitHub tokens).
// link (D33 / D34): Darpan's one-Connect link, every company's lines (link.js; its own HMAC proof, no OIDC).
// Nothing here logs a token, ticket, row id, claim, email or a Google body (error type only).
//
// index.js and this file import each other: json / readCapped are only used at call time.

import { ApiError, b64urlBytes, b64urlJson, jwkMap, importJwk } from "./auth.js";
import { b64url, keyOk, sign, openSigned } from "./google.js";
import { dbReady, TENANT_ID_RE, buildAccounts, tenantRows, isLocked, RUN_STEPS, RUN_ENDS, LIVE_ADMOB } from "./tenant.js";
import { openToken, refresh, refreshScopes, configOk, rescanDue } from "./connect.js";
import { linkApi } from "./link.js";

import { json, readCapped } from "./index.js";

export const RUNNER = { AUD: "helsy-runner", CLIENT: "helsy-runner", ISS: "https://token.actions.githubusercontent.com",
                        WORKFLOW: "/.github/workflows/partner.yml@refs/heads/main", TICKET_S: 20400, TOKEN_S: 3500,
                        ROOT_WORKFLOWS: ["/.github/workflows/refresh.yml@refs/heads/main", "/.github/workflows/numbers.yml@refs/heads/main"] };
export const FEEDS = ["admob", "ga4", "ads"];

const GH_JWKS = RUNNER.ISS + "/.well-known/jwks";
const PREFIX = "/api/runner/";
const ROUTES = { tenants: "POST", manifest: "POST", token: "POST", rescan: "POST", progress: "POST", link: "POST", root: "POST" };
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

/** The job's own GitHub OIDC token (Authorization: Bearer) from one of `files` (default partner.yml), else 401 / 503; no D1 read. */
async function verifyOidc(request, env, files = [RUNNER.WORKFLOW]) {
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
    || typeof c.repository !== "string" || !files.some((f) => c.workflow_ref === c.repository + f) || c.ref !== "refs/heads/main") {
    throw unauthorized();
  }
}

// ── opaque keys, tickets ───────────────────────────────────────────────────────────────────────

const keyOf = (env, t) => sign(env, "rk1", t);   // 43 chars, no tenant id inside

async function ticketOf(env, t, x, o = [], root = false) {
  // o (D26): the owner's Google Ads lines this run reads — only then in the ticket (a ticket without them is as before);
  // r (root build): /token mints one product of the root company's owner lines, nothing else
  const q = b64url(JSON.stringify(root ? { v: 1, t, x, r: 1 } : o.length ? { v: 1, t, x, o } : { v: 1, t, x }));
  return q + "." + (await sign(env, "rt1", q));
}

/** The ticket's {t, x[, o]} (tenant id, expiry: also its run's mark; the owner lines it may mint, D26), or null (bad signature, shape or expired). */
async function ticketOpen(env, ticket) {
  if (!keyOk(env)) return null;
  const p = await openSigned(env, "rt1", ticket);
  return p && typeof p.t === "string" && TENANT_ID_RE.test(p.t) && typeof p.x === "number" && p.x > nowS() ? p : null;
}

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

/** D26: the packages of ?2 (a JSON list) another company's AdMob lists too — its own accounts' apps, as its lines' scans
 * read them (a disconnected line's last one too: they stay its apps). A row whose scan is not JSON reads as none. */
const TAKEN = "SELECT DISTINCT json_extract(app.value, '$.store_id') AS s FROM (SELECT tenant_id, CASE WHEN json_valid(found_json) "
  + "THEN found_json ELSE '{}' END AS f FROM connections WHERE tenant_id != ?) c "
  + "JOIN tenant_accounts ta ON ta.tenant_id = c.tenant_id JOIN json_each(c.f, '$.admob.accounts') acc "
  + "ON acc.type = 'object' AND json_extract(acc.value, '$.id') = ta.account_id JOIN json_each(acc.value, '$.apps') app "
  + "WHERE json_extract(c.f, '$.admob.error') IS NULL AND json_extract(acc.value, '$.err') IS NULL AND app.type = 'object' "
  + "AND json_extract(app.value, '$.platform') = 'ANDROID' AND json_extract(app.value, '$.store_id') IN (SELECT value FROM json_each(?))";

/** D26: how many AdMob accounts of the other companies (not ?1, the one asking; of ?2, the root, only the ones its build
 * does not read: ?3, its /_accounts.json — the others' apps are its build's list) no line of theirs holds a whole scan of —
 * its scan failed, was stopped or never ran, the account was not read (an error, or the scan's budget ran out: an entry with
 * no apps list) or its apps list was cut: that company's apps are not known (then TAKEN cannot say which apps are shared). */
const GAP = "SELECT COUNT(*) AS n FROM tenant_accounts ta WHERE ta.tenant_id != ? AND (ta.tenant_id != ? OR ta.account_id NOT IN "
  + "(SELECT value FROM json_each(?))) AND NOT EXISTS (SELECT 1 FROM connections c "
  + "JOIN json_each(CASE WHEN json_valid(c.found_json) THEN c.found_json ELSE '{}' END, '$.admob.accounts') acc "
  + "WHERE c.tenant_id = ta.tenant_id AND acc.type = 'object' AND json_extract(acc.value, '$.id') = ta.account_id "
  + "AND json_extract(acc.value, '$.err') IS NULL AND COALESCE(json_extract(acc.value, '$.cut'), 0) = 0 AND json_type(acc.value, '$.apps') = 'array' "
  + "AND json_extract(CASE WHEN json_valid(c.found_json) THEN c.found_json ELSE '{}' END, '$.admob.error') IS NULL)";

/** D26: the root build's Android packages (/_apps.json, owner-only: the apps its own AdMob read lists + its ROAS aliases),
 * or null (none yet, unreadable, empty: the root company always has apps — an empty list is a broken read, never "none").
 * The apps of the accounts the root build reads never come from a line's scan (its line may hold none, or not every
 * account); an account of the root company's that its build does not read is known only from a whole scan (GAP). */
async function rootApps(env, url) {
  try {
    const res = await env.ASSETS.fetch(new Request(new URL("/_apps.json", url)));
    const j = res.status === 200 ? await res.json() : null;
    return Array.isArray(j) && j.length && j.every((a) => typeof a === "string") ? j : null;
  } catch (e) {
    console.error("runner: apps", errType(e));
    return null;
  }
}

/** D26: the root company — the one tenant whose accounts cover the root build (the owner's side) — else null. */
async function rootTenant(env, url) {
  const root = await buildAccounts(env, url);
  const ids = root ? (await tenantRows(env)).filter((t) => !isLocked(root, t.accounts)).map((t) => t.id) : [];
  return ids.length === 1 ? ids[0] : null;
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
  // (D28) a line waiting for its "Haan" feeds nothing: not its AdMob, GA4 or Ads
  const rows = (await d1(() => db.prepare("SELECT id, products, owner_made, found_json FROM connections WHERE tenant_id = ? AND disconnected = 0 AND pending = 0 "
    + "ORDER BY owner_made, created_at, id").bind(tenant.id).all())).results;
  const admobRows = rows.filter((r) => products(r).includes("admob"));
  if (!admobRows.length) throw new ApiError(404, "not_found");
  const used = [...tenant.accounts].sort().map((acc) => ({ acc, row: admobRows.find((r) => accEntry(r, acc)) || admobRows[0] }));
  if (await d1(() => db.prepare("SELECT 1 AS x FROM tenant_accounts WHERE tenant_id != ? AND account_id IN (SELECT value FROM json_each(?))")
    .bind(tenant.id, JSON.stringify(used.map((u) => u.acc))).first())) throw new ApiError(409, "account_taken");
  // P: the Android packages of the assigned accounts' apps (never shown or stored; sent only with an owner line, D26: its filter)
  const P = new Set(used.flatMap(({ acc, row }) => list((accEntry(row, acc) || {}).apps))
    .filter((a) => a && a.platform === "ANDROID" && typeof a.store_id === "string" && a.store_id).map((a) => a.store_id));
  // D31 (8 Dec): the owner's Connect on this company's own line (owner-made) counts as the company's own Connect — its
  // AdMob above, its GA4 and Google Ads here — but only on the owner road (D26's filter below): the owner's Gmail also sees
  // the root's and the other companies' data. The company's own lines first (rows: owner_made 0 first), each item once.
  const ga4 = {}, props = new Set();
  const pid = (p) => p.id.slice("properties/".length);
  const android = (p) => list(p.streams).filter((s) => s && s.platform === "ANDROID");
  const ga4Props = (r) => { const e = products(r).includes("ga4") && okEntry(r, "ga4");
    return e ? list(e.accounts).flatMap((a) => list(a && a.properties)).filter((p) => p && PROP_RE.test(p.id || "")) : []; };
  for (const r of rows.filter((x) => !x.owner_made)) {
    const hit = ga4Props(r).filter((p) => android(p).some((s) => P.has(s.package)));
    if (!hit.length) continue;
    ga4[r.id] = r.id;
    for (const p of hit) props.add(pid(p));
  }
  // D31: an owner line's property only when every Android stream of it is one of this company's apps (a cut scan: none)
  const lent = rows.filter((r) => r.owner_made && !(okEntry(r, "ga4") || {}).truncated).map((r) => [r, ga4Props(r)
    .filter((p) => !props.has(pid(p)) && android(p).length && android(p).every((s) => P.has(s.package)))]).filter(([, h]) => h.length);
  // D16: every own Ads login whose app campaigns (its own or a child account's) match the AdMob apps, each login id once
  // (the first row that reads it). `ads` stays the first one (the build's one-login settings); the build asks every
  // customer through the first login that lists it, so an account under an MCC and also direct is counted once.
  // D31: such a login of an owner line (owner-made) goes the owner road (ads_owner: only these apps' rows, no account id)
  const adsLogins = [], adsOwner = [];
  for (const r of rows) {
    const e = products(r).includes("ads") && okEntry(r, "ads");
    for (const cu of e ? list(e.customers) : []) {
      if (cu && !cu.err && ADS_ID_RE.test(cu.id || "") && ![...adsLogins, ...adsOwner].some((x) => x.login_customer_id === cu.id)
        && [cu, ...list(cu.children)].some((y) => list(y && y.apps).some((a) => a && a.store === "GOOGLE_APP_STORE" && P.has(a.store_id)))) {
        (r.owner_made ? adsOwner : adsLogins).push({ refresh_token: r.id, login_customer_id: cu.id });
      }
    }
  }
  // D26: the owner's Google Ads lines — the owner's Connect on the root company's line (the owner host: owner-made; a line
  // the root company's own admin connects on its partner host is its own, never an owner line): every login of theirs goes to
  // every partner with apps; the build reads its accounts that run these apps (asked once a day: the owner's MCCs grow)
  // and keeps only these apps' rows, with no account id on the page (ads_apps = its filter). A login one of the partner's own
  // lines gives stays theirs (read once, through it, as before). An app another company's AdMob lists too (the root's
  // build, another partner's scans) is nobody's on this road (whose campaigns they are can't be told): left out, its count
  // in ads_apps_left (the build's line). Another company's apps not known this run: no owner line (ads_apps_unread).
  const rootId = P.size ? await d1(() => rootTenant(env, c.url)) : null;
  if (rootId && rootId !== tenant.id) {
    // (D28) only a confirmed line: the owner's new Gmail lends nothing before its "Haan"
    const mine = (await d1(() => db.prepare("SELECT id, products, found_json FROM connections WHERE tenant_id = ? AND owner_made = 1 "
      + "AND disconnected = 0 AND pending = 0 ORDER BY created_at, id").bind(rootId).all())).results;
    for (const r of mine) {
      const e = products(r).includes("ads") && okEntry(r, "ads");
      for (const cu of e ? list(e.customers) : []) {
        if (cu && !cu.err && ADS_ID_RE.test(cu.id || "") && ![...adsLogins, ...adsOwner].some((x) => x.login_customer_id === cu.id)) {
          adsOwner.push({ refresh_token: r.id, login_customer_id: cu.id });
        }
      }
    }
  }
  // the packages another company's AdMob lists (the owner road's filter), asked once, only when that road has a line;
  // null: not known (or a failed read) — then nothing of that road this run (never an app that may be another's)
  let taken;
  const takenOf = async () => {
    if (taken !== undefined) return taken;
    taken = null;
    try {
      const root = rootId && rootId !== tenant.id ? await rootApps(env, c.url) : null;
      const built = root && await buildAccounts(env, c.url);     // the accounts the root build reads (null: unknown → none)
      if (root && built && !(await db.prepare(GAP).bind(tenant.id, rootId, JSON.stringify(built)).first()).n) {
        taken = new Set([...root, ...(await db.prepare(TAKEN).bind(tenant.id, JSON.stringify([...P])).all()).results.map((r) => r.s)]);
      }
    } catch (e) {
      console.error("runner: taken", errType(e));
    }
    return taken;
  };
  let ownerApps = [], left = 0, unread = false, ga4Unread = false;
  if (adsOwner.length) {
    const tk = await takenOf();
    unread = !tk;
    ownerApps = tk ? [...P].filter((p) => !tk.has(p)).sort() : [];
    left = tk ? P.size - ownerApps.length : 0;
    if (!ownerApps.length) adsOwner.length = 0;
  }
  // D31: an owner line's GA4 property with an app another company's AdMob lists too (the root's included) never; not
  // known → none of them this run (ga4_unread: the build's line)
  if (lent.length) {
    const tk = await takenOf();
    ga4Unread = !tk;
    for (const [r, hit] of tk ? lent : []) {
      const add = hit.filter((p) => !props.has(pid(p)) && android(p).every((s) => !tk.has(s.package)));
      if (!add.length) continue;
      ga4[r.id] = r.id;
      for (const p of add) props.add(pid(p));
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
  // the ticket's o: the root company's owner lines only (the owner's line on this company's line is its own row)
  const o = [...new Set(adsOwner.map((a) => a.refresh_token))].filter((id) => !rows.some((r) => r.id === id));
  return json(200, {
    ok: true, tenant: tenant.id, ticket: await ticketOf(env, tenant.id, x, o),
    admob: used.map(({ acc, row }) => ({ account_id: acc, refresh_token: row.id })),
    ga4, ga4_props: [...props].sort((x, y) => x.length - y.length || (x < y ? -1 : x > y ? 1 : 0)),
    ads: adsLogins[0] || null, ads_logins: adsLogins, new_apps: newApps,
    ...(adsOwner.length ? { ads_owner: adsOwner, ads_apps: ownerApps } : {}),   // D26 (none: the manifest as before)
    ...(left ? { ads_apps_left: left } : {}),
    ...(unread ? { ads_apps_unread: 1 } : {}),
    ...(ga4Unread ? { ga4_unread: 1 } : {}),
  });
}

/** Root build on Connect (owner, 16 Dec 2026): the root company's live, confirmed owner-made lines per product they grant
 * (row ids only, created order) + a root ticket for /token (one product a request). OIDC: refresh.yml / numbers.yml. */
async function hRoot(c) {
  const root = await d1(() => rootTenant(c.env, c.url));
  if (!root) throw new ApiError(503, "root_unavailable");
  const db = await dbReady(c.env);
  const rows = (await d1(() => db.prepare("SELECT id, products, granted FROM connections WHERE tenant_id = ? AND owner_made = 1 "
    + "AND disconnected = 0 AND pending = 0 ORDER BY created_at, id").bind(root).all())).results;
  const lines = Object.fromEntries(FEEDS.map((p) => [p, rows.filter((r) => products(r).includes(p) && refreshScopes(r, p).length).map((r) => r.id)]));
  return json(200, { ok: true, ticket: await ticketOf(c.env, root, nowS() + RUNNER.TICKET_S, [], true), lines });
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
  const tk = f.get("client_id") === RUNNER.CLIENT ? await ticketOpen(env, f.get("client_secret")) : null;
  const tenant = tk ? tk.t : null;
  if (!tenant) return fail(401, "invalid_client");
  const p = tk.r ? f.get("product") : null;     // a root ticket: one product a request (a partner ticket ignores the field)
  if (tk.r && !FEEDS.includes(p)) return fail(400, "invalid_scope");
  const id = f.get("refresh_token");
  if (!ROW_RE.test(id || "")) return fail(400, "invalid_grant");
  let db, row, owner = false;
  try {
    db = await dbReady(env);
    // D28: never a waiting line's token — the company's own line, nor the owner's line D26 lends it
    row = await db.prepare("SELECT * FROM connections WHERE id = ? AND tenant_id = ? AND disconnected = 0 AND pending = 0"
      + (tk.r ? " AND owner_made = 1" : "")).bind(id, tenant).first();
    if (!row && Array.isArray(tk.o) && tk.o.includes(id)) {   // D26: an owner line (the owner's, on the root company) this run's manifest gave
      const root = await rootTenant(env, c.url);
      row = root && root !== tenant
        ? await db.prepare("SELECT * FROM connections WHERE id = ? AND tenant_id = ? AND owner_made = 1 AND disconnected = 0 AND pending = 0").bind(id, root).first() : null;
      owner = !!row;
    }
  } catch (e) {
    console.error("runner: token", errType(e));
    return fail(503, "temporarily_unavailable");
  }
  if (!row) return fail(400, "invalid_grant");
  // an owner line of the root company a partner reads (D26) feeds Google Ads only; a row of the company's own — the owner's
  // Connect on its line too (D31: the manifest gives that row's GA4 / Ads only through the owner road's filter) — every
  // product it holds; a refresh asks only for granted ∩ registry scopes
  const feeds = owner ? ["ads"] : p ? [p] : FEEDS;   // a root ticket: that product's scopes only (none granted → invalid_scope)
  const scopes = [...new Set(products(row).filter((p) => feeds.includes(p)).flatMap((p) => refreshScopes(row, p)))];
  if (!scopes.length) return fail(400, "invalid_scope");
  if (!configOk(env)) return fail(503, "temporarily_unavailable");
  let r;
  try {
    r = await refresh(env, await openToken(env, "cn1|" + row.tenant_id + "|" + row.id, row.enc_token, row.iv), scopes);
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
  if (!tk || tk.r) throw unauthorized();   // a root ticket is never a partner run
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
  // built clears the stage: a failure after it (the push) is not the build's last stage
  const set = kind === "step" ? "step = ?" : kind === "built" ? "state = ?, step = NULL" : "state = ?";
  const r = await d1(() => db.prepare(`UPDATE partner_runs SET ${set}, updated_at = ? WHERE tenant_id = ? AND run = ? `
    + `AND state IN (${AFTER[kind]})`).bind(kind === "step" ? step : state, new Date().toISOString(), tk.t, tk.x).run());
  if (!r.meta.changes) throw new ApiError(409, "not_this_run");   // an older run's ticket, or after its end: nothing saved
  return json(200, { ok: true });
}

const HANDLERS = { tenants: hTenants, manifest: hManifest, token: hToken, rescan: hRescan, progress: hProgress, link: linkApi, root: hRoot };

/** /api/runner/{tenants,manifest,token,rescan,progress,link,root} POST — the owner host only (a partner host classifies it owner → 404). */
export async function runnerApi(request, env, url, rc, ctx) {
  if (rc.site.mode !== "owner") throw new ApiError(404, "not_found");   // before any D1 or env read
  const name = url.pathname.slice(PREFIX.length);
  if (!Object.hasOwn(ROUTES, name)) throw new ApiError(404, "not_found");
  if (request.method !== ROUTES[name]) throw new ApiError(405, "method_not_allowed", { allow: ROUTES[name] });
  if (name !== "token" && name !== "progress" && name !== "link") {
    if (typeof env.RUNNER_REPO_ID !== "string" || !REPO_ID_RE.test(env.RUNNER_REPO_ID) || !keyOk(env)) throw new ApiError(500, "misconfigured");
    await verifyOidc(request, env, name === "root" ? RUNNER.ROOT_WORKFLOWS : undefined);   // root: refresh.yml / numbers.yml only
  }
  return HANDLERS[name]({ request, env, url, ctx });
}
