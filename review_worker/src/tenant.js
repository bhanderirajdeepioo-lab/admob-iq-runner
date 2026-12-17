// Multi-publisher gate: which site a request is for (legacy / owner / partner host), who is asking, which
// sections that host may see, /api/me and the owner's /api/admin/* panel API. FAILS CLOSED: anything unclassified
// or unknown on a partner host is a 404. Nothing here logs an email (error type only).
//
// index.js and this file import each other: everything shared (json, readJsonBody) is only used at call time.

import { ApiError, verifyAccess, isAdmin } from "./auth.js";
import { ensureSchema } from "./db.js";
import { reply } from "./google.js";
import { REG } from "./sections.js";
import { json, readJsonBody, readCapped, readMaybeGzipJson } from "./index.js";
import { ensureAccess, seatCount, accessOn, msgOf, SEAT_LIMIT, SEAT_WARN } from "./access.js";

// No D1 "owner" role: the owner is ADMIN_EMAILS only (D5: only the owner adds users).
export const ROLES = ["staff", "partner_admin", "partner_viewer"];
export const SIGNIN_ROLES = new Set(["partner_admin", "partner_viewer", "staff"]);   // staff only on a tenant they are assigned to (AM5)
const PARTNER_ROLES = new Set(["partner_admin", "partner_viewer"]);
const HOST_RE = /^[a-z0-9-]+(\.[a-z0-9-]+)+$/;
const SEC_RE = /^sec\/([a-z][a-z0-9_]{0,23})\.json\.gz$/;
export const TENANT_ID_RE = /^[a-z0-9][a-z0-9_-]{0,31}$/;
export const ALL_ID = "all";   // /t/all/ = the owner's All companies page (plan 3b)
const ACCOUNT_RE = /^pub-[0-9]{10,20}$/;
const EMAIL_RE = /^[a-z0-9._%+-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)+$/;
const ADMIN_PREFIX = "/api/admin/";
const T_RE = /^\/t\/([a-z0-9][a-z0-9_-]{0,31})(?:\/|$)/;
const STORE_RE = /^\/api\/(?:review\/|marks(?:\/|$)|levels(?:\/|$))/;   // the store APIs that take ?t=<id> (plan §8 30 Nov)
const TTL_MS = 30 * 1000;
const ACCOUNTS_TTL_MS = 60 * 1000;
const MAX_HOSTS = 200;

const bad = (field) => new ApiError(400, "bad_request", { field });
const errType = (e) => (e && e.constructor && e.constructor.name) || typeof e;

// ── registry helpers ───────────────────────────────────────────────────────────────────────────

const apiHit = (p, a) => p === a || p.startsWith(a.endsWith("/") ? a : a + "/");

/** "shared" | "owner" | a section id | null (unclassified → fails closed). Same algorithm as admob_iq/sections.py. */
export function classify(pathname, reg = REG) {
  const p = pathname;
  if (typeof p !== "string" || !p.startsWith("/") || /%|\\|\.\.|\/\//.test(p)) return null;
  if (p === "/api" || p.startsWith("/api/")) {
    if (reg.owner_only.api.some((a) => apiHit(p, a))) return "owner";
    if (reg.shared.api.some((a) => apiHit(p, a))) return "shared";
    const s = reg.sections.find((x) => x.api.some((a) => apiHit(p, a)));
    return s ? s.id : null;
  }
  const rel = p.slice(1);
  if (rel === "") return "shared";
  if ((reg.owner_only.files || []).includes(rel) || (reg.owner_only.prefixes || []).some((x) => rel.startsWith(x))) return "owner";   // the full dashboard, its parts and the account list: never a partner's
  const m = SEC_RE.exec(rel);
  if (m) return reg.sections.some((s) => s.id === m[1]) ? m[1] : null;
  if (reg.shared.files.includes(rel)) return "shared";
  const f = reg.sections.find((s) => s.files.includes(rel));
  if (f) return f.id;
  let best = null, len = 0;
  const take = (prefixes, owner) => {
    for (const x of prefixes) if (rel.startsWith(x) && x.length > len) { best = owner; len = x.length; }
  };
  take(reg.shared.prefixes, "shared");
  for (const s of reg.sections) take(s.prefixes, s.id);
  return best;
}

/** The ids that are off plus every section that needs one of them (to a fixpoint). Unknown ids are dropped. */
export function effectiveOff(offIds, reg = REG) {
  const known = new Set(reg.sections.map((s) => s.id));
  const off = new Set([...offIds].filter((i) => known.has(i)));
  for (let changed = true; changed;) {
    changed = false;
    for (const s of reg.sections) {
      if (!off.has(s.id) && s.needs.some((n) => off.has(n))) { off.add(s.id); changed = true; }
    }
  }
  return off;
}

export function meView(reg, off) {
  const on = reg.sections.filter((s) => !off.has(s.id));
  return {
    sections: on.map((s) => s.id),
    sec: on.filter((s) => s.keys.length > 0).map((s) => s.id),
    tabs_off: reg.sections.filter((s) => off.has(s.id)).flatMap((s) => s.tabs),
  };
}

const inRegOrder = (set) => REG.sections.map((s) => s.id).filter((id) => set.has(id));

// ── D1 lookups (per-isolate caches, 30 s; every admin write clears them) ─────────────────────────

let hostCache = new Map();   // host → {at, site}
let userCache = new Map();   // email → {at, u: {role, disabled, tenants}}   (found users only)
let tenantRowsCache = null;  // {at, rows}
let accountsCache = new Map();   // base ("" = the root) → {at, list, empty}   (60 s)

/** Every cache of this isolate dropped: after an admin write, and (D27b) after a Connect claim took accounts. */
export function clearCaches() {
  hostCache = new Map();
  userCache = new Map();
  tenantRowsCache = null;
  accountsCache = new Map();
}

/** TEST ONLY: clear the tenant, user and host caches of this isolate. */
export function _resetTenantForTests() {
  clearCaches();
  seenLogins.clear();
}

export async function dbReady(env) {
  const db = env.REVIEW_DB;
  if (!db || typeof db.prepare !== "function" || typeof db.batch !== "function") throw new ApiError(500, "misconfigured");
  try {
    await ensureSchema(db);
  } catch (e) {
    console.error("tenant: schema", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
  return db;
}

const fresh = (c, ttl = TTL_MS) => c && Date.now() - c.at < ttl;

export function ownerHosts(env) {
  return String((env && env.OWNER_HOSTS) || "").split(",").map((s) => s.trim().toLowerCase())
    .filter((h) => h === "localhost" || HOST_RE.test(h));
}

/** null (unknown host) | {mode: "legacy"} | {mode: "owner"} | {mode: "partner", tenant: {id, name, host, aud}, off: Set, accounts: Set}. */
export async function resolveSite(url, env) {
  const owners = ownerHosts(env);
  if (!owners.length) {
    // Legacy trusts Cloudflare Access at the edge, but a partner host sits outside Access: once partner sign-in is
    // configured, a missing or mistyped OWNER_HOSTS must refuse every request, never serve the site unauthenticated.
    // (a real client id has a dot; the placeholder in the config files does not, so an unedited config stays legacy)
    // D35: so must a configured team login — Access lets the team's emails in at the edge, legacy would serve them everything
    if (env && (env.SESSION_KEY || env.GOOGLE_SIGNIN_CLIENT_SECRET || env.TEAM_POLICY_ID || String(env.GOOGLE_SIGNIN_CLIENT_ID || "").includes("."))) {
      throw new ApiError(500, "misconfigured");
    }
    return { mode: "legacy" };
  }
  const host = url.hostname;
  if (owners.includes(host)) return { mode: "owner" };
  if (!HOST_RE.test(host)) return null;
  const hit = hostCache.get(host);
  if (fresh(hit)) return hit.site;
  const db = await dbReady(env);
  const [t, o, a] = await db.batch([
    db.prepare("SELECT t.id, t.name, t.host, a.aud FROM tenants t LEFT JOIN tenant_access a ON a.tenant_id = t.id WHERE t.host = ?").bind(host),
    db.prepare("SELECT s.section FROM section_off s JOIN tenants t ON t.id = s.tenant_id WHERE t.host = ?").bind(host),
    db.prepare("SELECT a.account_id FROM tenant_accounts a JOIN tenants t ON t.id = a.tenant_id WHERE t.host = ?").bind(host),
  ]);
  const row = t.results[0];
  const site = row ? {
    mode: "partner", tenant: { id: row.id, name: row.name, host: row.host, aud: row.aud || null }, off: effectiveOff(o.results.map((r) => r.section)),
    accounts: new Set(a.results.map((r) => r.account_id)),
  } : null;
  if (hostCache.size >= MAX_HOSTS) hostCache = new Map();
  hostCache.set(host, { at: Date.now(), site });
  return site;
}

/** {role, disabled, tenants: [ids]} of a known user, else null (not cached: a new user works at once). */
async function userRow(env, email) {
  const hit = userCache.get(email);
  if (fresh(hit)) return hit.u;
  const db = await dbReady(env);
  const { results } = await db.prepare(
    "SELECT u.role, u.disabled, t.tenant_id FROM users u LEFT JOIN user_tenants t ON t.email = u.email WHERE u.email = ?",
  ).bind(email).all();
  if (!results.length) return null;
  const u = { role: results[0].role, disabled: !!results[0].disabled, tenants: results.map((r) => r.tenant_id).filter(Boolean) };
  userCache.set(email, { at: Date.now(), u });
  return u;
}

/** [{id, name, accounts: Set}] of every tenant, in id order (one batch, 30 s). */
export async function tenantRows(env) {
  if (fresh(tenantRowsCache)) return tenantRowsCache.rows;
  const db = await dbReady(env);
  const [t, a] = await db.batch([
    db.prepare("SELECT id, name FROM tenants ORDER BY id"),
    db.prepare("SELECT tenant_id, account_id FROM tenant_accounts"),
  ]);
  const rows = t.results.map((r) => ({ id: r.id, name: r.name, accounts: new Set(a.results.filter((x) => x.tenant_id === r.id).map((x) => x.account_id)) }));
  tenantRowsCache = { at: Date.now(), rows };
  return rows;
}

// ── the data lock (AM2) ────────────────────────────────────────────────────────────────────────

/** A build's _accounts.json (`base` = "" the root, "/t/<id>" a partner tree): {list} its AdMob accounts, or null when missing,
 * unreadable or empty (→ locked); (D27c) {empty} true only when the file is there and holds none (a build AdMob gave no rows). */
async function readAccounts(env, url, base) {
  const hit = accountsCache.get(base);
  if (fresh(hit, ACCOUNTS_TTL_MS)) return hit;
  let list = null, empty = false;
  try {
    const res = await env.ASSETS.fetch(new Request(new URL(base + "/_accounts.json", url)));
    const j = res.status === 200 ? await res.json() : null;
    if (Array.isArray(j) && j.length && j.every((a) => typeof a === "string")) list = j;
    empty = Array.isArray(j) && !j.length;
  } catch (e) {
    console.error("tenant: accounts", errType(e));
  }
  const v = { at: Date.now(), list, empty };
  accountsCache.set(base, v);
  return v;
}

/** The AdMob accounts a build holds, or null when missing, unreadable or empty (→ locked). */
export async function buildAccounts(env, url, base = "") {
  return (await readAccounts(env, url, base)).list;
}

/** A partner sees data only while every account in the build is theirs. */
export const isLocked = (list, mine) => !list || list.some((a) => !mine.has(a));

/** The tenant whose accounts cover the root build is the root tenant (its files at "/"); every other one has its own tree. */
export const baseOf = (rootList, id, accounts) => (isLocked(rootList, accounts) ? "/t/" + id : "");

/** [{id, name, accounts, base}] of every tenant, in id order. */
export async function tenantBases(env, url) {
  const [rows, root] = await Promise.all([tenantRows(env), buildAccounts(env, url)]);
  // "all" is the owner's All companies page (POST tenants refuses it); a row made before that rule is left out, never served as a company
  if (rows.some((t) => t.id === ALL_ID)) console.error("tenant: id all is reserved — that tenant row is left out");
  return rows.filter((t) => t.id !== ALL_ID).map((t) => ({ ...t, base: baseOf(root, t.id, t.accounts) }));
}

/** A tree is locked while it holds an account that is not the tenant's (the root tenant: today's rule). */
export async function lockedOf(env, url, id, accounts) {
  const base = baseOf(await buildAccounts(env, url), id, accounts);
  return { base, locked: base !== "" && isLocked(await buildAccounts(env, url, base), accounts) };
}

/** The page's code (one copy, from the root, on every host); a partner tree serves only its data files. */
export const CODE_FILES = new Set(["/", "/index.html", "/manifest.webmanifest", "/robots.txt", "/icon-180.png", "/icon-192.png", "/icon-512.png"]);

/** What a signed-in partner-host viewer gets: staff see every section (OFF is the partner's), the lock applies to all. */
export async function partnerView(env, url, site, who) {
  return { ...(await lockedOf(env, url, site.tenant.id, site.accounts)), off: who.role === "staff" ? new Set() : site.off };
}

// D17 (C-P8, C-P10): a partner job run's real status, for a locked partner's lock note and lock page, in place of any
// estimate: the next run (cron-worker's fixed rule), this run's start (its manifest call) and minutes, the build stage it
// is on (/api/runner/progress), publish / fail, the last update. Only what the job sent; never a guess of the time left.

/**
 * The build's top-level stages (admob_iq/build_static.py `_sc.step`, in build order), each with a simple English label.
 * "step i/n" is a stage's place in this list (a partner build skips some). test/runstatus.test.js keeps it equal to the build's.
 */
export const RUN_STEPS = [
  ["setup", "Getting ready"],
  ["admob_fetch", "Reading AdMob"],
  ["admob_backfill_accounts", "Reading past AdMob data"],
  ["admob_backfill_apps", "Reading past app data"],
  ["admob_backfill_mu", "Reading past ad unit data"],
  ["repo_flush", "Saving the data"],
  ["version_fetch", "Reading app versions"],
  ["dashboard_build", "Building the dashboard"],
  ["baseline_report", "Comparing with earlier days"],
  ["data_quality", "Checking the data"],
  ["apps_catalog", "Listing the apps"],
  ["app_icons", "Getting app icons"],
  ["google_ads", "Reading Google Ads"],
  ["usd_inr", "Getting the dollar rate"],
  ["ga4", "Reading GA4"],
  ["tabs", "Building the tabs"],
  ["version_files", "Writing version data"],
  ["intraday", "Reading today's hours"],
  ["dashboard_write", "Writing the dashboard"],
  ["baseline_write", "Saving the comparison"],
  ["mediation_daily", "Reading mediation"],
  ["mediation_units", "Reading mediation ad units"],
  ["deductions_daily", "Reading deductions"],
  ["static_files", "Writing the website files"],
  ["review", "Building the daily review"],
  ["review_studio", "Building the review pages"],
  ["headers", "Writing website settings"],
  ["alerts", "Checking alerts"],
  ["deploy_guard", "Final checks"],
  ["teardown", "Finishing"],
];
/** What the job reports after its build stages: build ok, push ok, the run failed (build or push). */
export const RUN_ENDS = ["built", "pushed", "failed"];

const H = 3600000;
/** cron-worker starts partner.yml on every :00 UTC tick (its every-30-minutes cron, minute < 30): the first one after `ms`. */
export const nextRunAt = (ms) => (Math.floor(ms / H) + 1) * H;
const hm = (ms) => new Date(ms + 19800000).toISOString().slice(11, 16) + " IST";   // the website's clock (IST has no DST)

/** The partners with a live AdMob login (the partner job builds only these: runner.js eligible); (D28) a line waiting for its "Haan" is not one. */
export const LIVE_ADMOB = "SELECT DISTINCT c.tenant_id FROM connections c, json_each(c.products) j WHERE c.disconnected = 0 AND c.pending = 0 AND j.value = 'admob'";
// D27: why the hourly job does not build a partner yet (runner.js eligible: a live AdMob login, ≥ 1 account of its own, none in the
// root build) — its lock card says that, never an "Agla run" the job would skip
const GATE = {
  connect: "AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega.",
  // D28: connected, its "Haan, jodo" not given yet (the Connect line's "Pakka karein")
  confirm: "AdMob Connect pakka karna baaki — \"Pakka karein\" ke baad agle run (har ghante :30 IST pe) me pehla data banega.",
  account: "AdMob juda hai, par uska koi account is company me nahi juda — owner se baat karo.",
  root: "Is company ka AdMob account doosri build me bhi hai — owner se baat karo.",
};
/** A partner's last run row (null: none yet) → its status lines at `now`; `gate` (runGate): why no run will build it. Fixed words,
 * times and labels only (no escaping needed). `open` (D26): an open partner's failed run — its own lines, and no next run while
 * any gate (unknown too) says the job skips it. `empty` (D27c): its built / pushed run's build is live and AdMob gave it no rows. */
export function runLines(r, now, gate = null, open = false, empty = false) {
  const last = r ? "Aakhri update " + hm(Date.parse(r.updated_at)) : null;
  if (!open && GATE[gate] && !(r && r.state === "running")) return [GATE[gate], ...(last ? [last] : [])];
  const next = "Agla run: " + hm(nextRunAt(now)) + " (har ghante :30 IST pe)";
  if (!r) return ["Abhi tak koi run nahi chala.", next];
  const i = RUN_STEPS.findIndex((s) => s[0] === r.step);   // the stage it is on (a failed build: the one it stopped at)
  if (r.state === "failed") return ["Pichhla run poora nahi hua.", ...(i < 0 ? [] : ["Ruka: " + RUN_STEPS[i][1]]), ...(gate ? [] : [next]), last];
  // built / pushed: (D27c) its empty build is live (emptyRun) — or it is being published, which may be empty too (not seen before the deploy)
  if (r.state !== "running") return empty ? [...NODATA, next, last] : ["Build ho gaya — dashboard publish ho raha hai.", last];
  const start = Date.parse(r.started_at);
  return ["Run chal raha hai — " + hm(start) + " se (" + Math.max(0, Math.floor((now - start) / 60000)) + " min)",
    ...(i < 0 ? [] : [`Step ${i + 1}/${RUN_STEPS.length}: ${RUN_STEPS[i][1]}`]), last];
}

/** D27: runner.js eligible for one partner — "unknown" (the root list cannot be read: eligible fails closed, the job builds no partner),
 * "connect" (no live AdMob login), (D28) "confirm" (only one waiting for its "Haan"), "account" (no AdMob account of its own), "root"
 * (an account the root build holds) or null: the next run builds it. */
async function runGate(env, db, tenantId, url) {
  const [live, acc] = await db.batch([
    // its live AdMob logins' least pending: null none, 1 only waiting ones, 0 a confirmed one (LIVE_ADMOB)
    db.prepare("SELECT min(c.pending) AS p FROM connections c, json_each(c.products) j WHERE c.disconnected = 0 AND j.value = 'admob' AND c.tenant_id = ?").bind(tenantId),
    db.prepare("SELECT account_id FROM tenant_accounts WHERE tenant_id = ?").bind(tenantId),
  ]);
  const root = url ? await buildAccounts(env, url) : null;
  if (!root) return "unknown";
  const p = live.results.length ? live.results[0].p : null;
  if (p !== 0) return p === 1 ? "confirm" : "connect";
  if (!acc.results.length) return "account";
  return acc.results.some((x) => root.includes(x.account_id)) ? "root" : null;
}

// D27c: a built / pushed run whose build AdMob gave no rows says so, never "publish ho raha hai" each hour (the lock card's own
// last line says the dashboard opens once data comes)
const NODATA = ["Run poora hua, par AdMob se koi data nahi mila.", "Sahi Google account (AdMob wala) juda hai ye dekh lein."];
const DASH_CAP = 64 * 1024;   // an empty build's dashboard.json.gz is ~1 KB

/** D27c: the partner tree's live build is this run's empty one — its _accounts.json is [] and its dashboard (empty) was made after
 * the run started; an older empty build means this run's build is not deployed yet. Anything unreadable: false (as before). */
async function emptyRun(env, url, tenantId, startedAt) {
  const base = "/t/" + tenantId;
  if (!(await readAccounts(env, url, base)).empty) return false;
  try {
    const res = await env.ASSETS.fetch(new Request(new URL(base + "/dashboard.json.gz", url)));
    const buf = res.status === 200 ? await readCapped(res, DASH_CAP) : null;   // by its bytes: asset responses carry no Content-Length
    if (!buf) return false;
    const d = await readMaybeGzipJson(new Response(buf));
    return d.empty === true && Date.parse(d.generated_at) >= Date.parse(startedAt);
  } catch (e) {
    console.error("tenant: empty build", errType(e));
    return false;
  }
}

/** D17 (C-P8): a locked partner's own run status {lines (runLines), k: the gate (D27) · wait · running · failed · done · (D27c) nodata},
 * or null when D1 or the root list cannot say (then none, never an error or a guessed step; a run in progress still shows). */
export async function lockLines(env, tenantId, url) {
  try {
    const db = await dbReady(env);
    const [r, gate] = await Promise.all([
      db.prepare("SELECT state, step, started_at, updated_at FROM partner_runs WHERE tenant_id = ?").bind(tenantId).first(),
      runGate(env, db, tenantId, url),
    ]);
    if (gate === "unknown" && !(r && r.state === "running")) return null;
    const k = GATE[gate] && !(r && r.state === "running") ? gate : !r ? "wait" : r.state === "failed" ? "failed" : r.state === "running" ? "running" : "done";
    const nodata = k === "done" && (await emptyRun(env, url, tenantId, r.started_at));
    return { lines: runLines(r, Date.now(), gate, false, nodata), k: nodata ? "nodata" : k };
  } catch (e) {
    console.error("tenant: run", errType(e));
    return null;
  }
}

/** D17 (C-P8): the page asks again every minute, so the dashboard opens by itself once the data is in (no-store); `lines`: the run status. */
export const LOCK_REFRESH_S = 60;
export function lockPage(lines) {
  return reply(503, '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
    + `<meta http-equiv="refresh" content="${LOCK_REFRESH_S}"><title>Data</title>`
    + "<p>Data abhi ready nahi — owner se baat karo</p><p>Ye page har 1 minute me khud dobara dekhta hai; data aate hi dashboard khul jayega.</p>"
    + (lines ? "<p>" + lines.join("<br>") + "</p>" : ""));   // runLines: fixed words, times and labels only
}

// ── who is asking ──────────────────────────────────────────────────────────────────────────────

/** {email, admin, role, ro, tenant}. Throws 401 (no/invalid Access JWT) or 403 (unknown, disabled or wrong user). */
export async function identify(request, env, rc) {
  if (rc.who) return rc.who;
  const { email } = await verifyAccess(request, env);
  const admin = isAdmin(email, env);
  if (rc.site.mode === "legacy" || admin) return { email, admin, role: admin ? "owner" : "staff", ro: false, tenant: null };
  const u = await userRow(env, email);
  if (u && !u.disabled && u.role === "staff") {
    // owner host (LP8): staff see the page code, /api/me and the trees of their tenants; the root files only as staff of
    // the root tenant (or of every tenant while none covers the root)
    const url = new URL(request.url), p = url.pathname, tq = STORE_RE.test(p) ? url.searchParams.get("t") : null;
    const m = T_RE.exec(p) || (tq !== null ? [p, tq] : null);   // ?t=<id> on a store API = that partner's tree (plan §8 30 Nov)
    const all = await tenantBases(env, url), t = m && all.find((x) => x.id === m[1]);
    const page = /^\/t\/[^/]+\/(?:index\.html)?$/.test(p);   // the root page code
    // a partner tree that still lists an account no longer that partner's is locked for staff, as on its own host
    if (m ? !!t && u.tenants.includes(t.id) && (page || !isLocked(await buildAccounts(env, url, "/t/" + t.id), t.accounts))
      : (CODE_FILES.has(p) || p === "/api/me") && all.some((x) => u.tenants.includes(x.id))   // staff with no live tenant: 403 as before
        || all.every((x) => u.tenants.includes(x.id)) || all.some((x) => x.base === "" && u.tenants.includes(x.id))) {
      return { email, admin: false, role: "staff", ro: false, tenant: null, tenants: u.tenants };
    }
  }
  throw new ApiError(403, "forbidden");
}

// D19 (C-P11): a partner host signs in with Cloudflare Access (email one-time PIN) in front of it, and this Worker checks the
// Access JWT itself on every request: the JWT of THIS host's own Access app (aud in tenant_access), then the email in D1.

export const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const LOGOUT = "/cdn-cgi/access/logout";   // Cloudflare Access's own logout on this host: the next visit asks for a new OTP

/** The page a browser gets when a partner host serves it nothing (an API call gets the JSON error). C-P3: the email shows which
 * login was used; the reason (not_member / disabled / role) stays out of the page. */
export function loginPage(e) {
  const t = e.status === 403 && e.extra && e.extra.email
    ? `Is email (<b>${esc(e.extra.email)}</b>) ko is company ka access nahi hai — owner se baat karo. <a href="${LOGOUT}">Dusre email se login karein</a>`
    : e.error === "not_ready" ? "Is company ka login abhi set nahi hua — owner se baat karo."
      : e.status === 401 ? `Login nahi hua ya khatam ho gaya. <a href="${LOGOUT}">Dobara login karein</a>`
        : "Login abhi check nahi ho paya — thodi der baad page dobara kholo.";
  return reply(e.status, `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Login</title><p>${t}</p>`);
}

const seenLogins = new Set();   // per isolate: "<action>|<email>|<tenant>|<iat>" already in audit_log
/** One audit row per Access login (its iat) and tenant, as the Google sign-in wrote one per login: another isolate may have
 * written it already (NOT EXISTS; `IS`: a team login's tenant is NULL). A failure is logged, never thrown. */
export async function auditLogin(env, email, tenantId, action, detail, iat) {
  const k = [action, email, tenantId, iat].join("|");
  if (seenLogins.has(k)) return;
  if (seenLogins.size >= 5000) seenLogins.clear();
  seenLogins.add(k);
  try {
    const db = await dbReady(env);
    await db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,?,?,? WHERE NOT EXISTS "
      + "(SELECT 1 FROM audit_log WHERE action = ? AND actor = ? AND tenant_id IS ? AND at >= ?)")
      .bind(new Date().toISOString(), email, tenantId, action, detail, action, email, tenantId, new Date((iat || 0) * 1000).toISOString()).run();
  } catch (e) {
    seenLogins.delete(k);
    console.error("tenant: audit", errType(e));
  }
}

/**
 * The partner (or staff assigned to this tenant, or the owner: D13) behind this request's Access JWT. Always read-only.
 * Throws ApiError: 503 not_ready (no Access app yet) · 401 (no / bad JWT) · 403 forbidden {email} (not let in) · 503/500.
 */
export async function partnerWho(request, env, url, site) {
  if (!site.tenant.aud) throw new ApiError(503, "not_ready", { msg: "Is company ka login abhi set nahi hua — owner se baat karo" });
  const { email, iat } = await verifyAccess(request, env, site.tenant.aud);
  const tenant = { id: site.tenant.id, name: site.tenant.name };
  // D13: the owner sees each partner's site exactly as its viewer does; every change stays on the owner host (Access)
  if (isAdmin(email, env)) {
    await auditLogin(env, email, tenant.id, "login", "owner", iat);
    return { email, admin: false, role: "partner_viewer", ro: true, tenant };
  }
  const u = await userRow(env, email);
  const why = !u || !u.tenants.includes(site.tenant.id) ? "not_member" : u.disabled ? "disabled" : !SIGNIN_ROLES.has(u.role) ? "role" : null;
  if (why) {
    await auditLogin(env, email, tenant.id, "login_denied", why, iat);
    throw new ApiError(403, "forbidden", { email });   // errorResponse never sends `email`: only loginPage shows it
  }
  await auditLogin(env, email, tenant.id, "login", u.role, iat);
  return { email, admin: false, role: u.role, ro: true, tenant };
}

/** The owners (ADMIN_EMAILS) as an OTP login list: valid emails only, lower case. */
export const ownerEmails = (env) => String((env && env.ADMIN_EMAILS) || "").split(/[,\s]+/).map((x) => x.trim().toLowerCase()).filter((x) => EMAIL_RE.test(x));

/** D19: who may get an OTP on tenant `id`'s host — its active partner users and assigned staff, and the owners (D13). */
export async function accessEmails(db, env, id) {
  const { results } = await db.prepare("SELECT u.email, u.role, u.disabled FROM users u JOIN user_tenants t ON t.email = u.email WHERE t.tenant_id = ?").bind(id).all();
  return [...new Set([...ownerEmails(env), ...results.filter((r) => !r.disabled && SIGNIN_ROLES.has(r.role)).map((r) => r.email)])].sort();
}

/** Each tenant's Access policy set to its emails now, one by one; → {ok: [ids], failed: [ids], manual} (a failure is on its row). */
async function syncAccess(env, db, ids) {
  const out = { ok: [], failed: [], manual: ids.length > 0 && !accessOn(env) };   // manual only when a partner's list needed it
  if (out.manual) return out;   // no token: nothing can be synced (the panel says so); per tenant below: 4 D1 + 3 Access API calls (Workers Paid)
  for (const id of [...new Set(ids)].sort()) {
    try {
      await ensureAccess(env, db, id, await accessEmails(db, env, id));
      out.ok.push(id);
    } catch (e) {
      if (!(e instanceof ApiError)) console.error("tenant: access", errType(e));
      out.failed.push(id);
    }
  }
  return out;
}

// ── GET /api/me ────────────────────────────────────────────────────────────────────────────────

export async function hMe(request, env, url, rc) {
  if (request.method !== "GET") throw new ApiError(405, "method_not_allowed", { allow: "GET" });
  const who = await identify(request, env, rc);
  // locked: nothing is on, so the page shows nothing and asks again later
  const off = rc.locked ? new Set(REG.sections.map((s) => s.id)) : rc.off || new Set();
  const out = {
    email: who.email, role: who.role, tenant: who.tenant, ro: who.ro, admin: who.admin, admin_api: who.admin && rc.site.mode !== "legacy",
    locked: !!rc.locked, ...meView(REG, off),
  };
  // D17 (C-P8): a locked partner gets its own run's status (never another partner's, nor on the owner host)
  if (rc.site.mode === "partner" && rc.locked) {
    const run = await lockLines(env, rc.site.tenant.id, url);
    if (run) out.run = run;
  }
  // owner host: the partner dropdown, only while some tenant covers the root (else nobody is moved); never a 503
  if (rc.site.mode === "owner") {
    out.stores = true;   // this Worker reads ?t= on the store APIs, so a /t/<id>/ page may write
    try {
      const all = await tenantBases(env, url);
      if (all.some((x) => x.base === "")) {
        out.bases = all.filter((x) => who.admin || (who.tenants || []).includes(x.id)).sort((a, b) => (a.base === "" ? 0 : 1) - (b.base === "" ? 0 : 1)).map(({ id, name, base }) => ({ id, name, base }));
        // plan 3b: the owner's "All companies" view on top; the page joins the companies' own live files (no tree of its own)
        if (who.admin && out.bases.length >= 2) out.bases.unshift({ id: ALL_ID, name: "All companies", base: "/t/" + ALL_ID });
      }
    } catch (e) {
      console.error("tenant: bases", errType(e));
    }
  }
  return json(200, out);
}

// ── /api/admin/* (owner only) ──────────────────────────────────────────────────────────────────

export const auditStmt = (db, now, actor, tenant, action, detail) =>
  db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) VALUES (?,?,?,?,?)")
    .bind(now, actor, tenant, action, JSON.stringify(detail));

export function cleanEmail(v) {
  const e = typeof v === "string" ? v.trim().toLowerCase() : "";
  if (e.length > 254 || !EMAIL_RE.test(e)) throw bad("email");
  return e;
}

const userOut = (r, tenants) => ({
  email: r.email, role: r.role, disabled: !!r.disabled, created_at: r.created_at, created_by: r.created_by, tenants,
});

async function offOf(db, tenantId) {
  const rows = (await db.prepare("SELECT section FROM section_off WHERE tenant_id = ?").bind(tenantId).all()).results;
  const off = new Set(rows.map((r) => r.section));
  return { id: tenantId, off: inRegOrder(off), eff_off: inRegOrder(effectiveOff(off)) };
}

// D14: Save attaches the partner host to this Worker as a Cloudflare Workers Custom Domain (DNS + certificate by Cloudflare).
// Secret CF_DOMAINS_TOKEN (Workers custom domains of the owner's zone only) + vars CF_ACCOUNT_ID, WORKER_NAME. No token →
// "manual" (saved, the owner attaches by hand as before). The host must sit in the owner host's zone. Never logs the token.
export const CF_API = "https://api.cloudflare.com/client/v4";   // public API host, not owner data
const zoneOf = (env) => { const h = ownerHosts(env).find((x) => x !== "localhost"); return h ? h.slice(h.indexOf(".") + 1) : null; };
async function attachDomain(env, host) {
  if (!env.CF_DOMAINS_TOKEN) return "manual";
  const zone = zoneOf(env);
  if (!zone || !host.endsWith("." + zone) || !env.CF_ACCOUNT_ID || !env.WORKER_NAME) throw bad("host");
  let ok = false;
  try {
    const r = await fetch(`${CF_API}/accounts/${encodeURIComponent(env.CF_ACCOUNT_ID)}/workers/domains`, {
      method: "PUT", redirect: "manual", signal: AbortSignal.timeout(15000),
      headers: { Authorization: "Bearer " + env.CF_DOMAINS_TOKEN, "Content-Type": "application/json" },
      body: JSON.stringify({ hostname: host, service: env.WORKER_NAME, environment: "production", zone_name: zone }),
    });
    ok = r.status === 200 && (await r.json()).success === true;
    if (!ok) console.error("tenant: domain", r.status);
  } catch (e) {
    console.error("tenant: domain", errType(e));
  }
  if (!ok) throw new ApiError(502, "domain_failed", { msg: "Partner ka address Cloudflare pe nahi juda — kuch save nahi hua. Us address ka purana DNS record ho to hatao, phir dobara Add dabao" });
  return "attached";
}

/** A tenant's OTP login state for the owner's panel: ok · error (+ why, msg; a made app keeps working) · none · manual (no token). */
function accessState(env, r) {
  if (!accessOn(env)) return { state: "manual", made: !!(r && r.app_id) };   // no token: a made app keeps its old list (said, never "on"), 🔄 cannot help
  if (r && r.sync_error) return { state: "error", made: !!r.app_id, why: r.sync_error, msg: msgOf(r.sync_error), at: r.synced_at || null };
  if (r && r.app_id) return { state: "ok", at: r.synced_at || null };
  return { state: "none" };
}

const ADMIN = {
  async "GET tenants"({ db, env, url }) {
    const [t, o, a, x, pr] = await db.batch([
      db.prepare("SELECT id, name, host, created_at FROM tenants ORDER BY id"),
      db.prepare("SELECT tenant_id, section FROM section_off"),
      db.prepare("SELECT tenant_id, account_id FROM tenant_accounts ORDER BY account_id"),
      db.prepare("SELECT tenant_id, app_id, synced_at, sync_error FROM tenant_access"),
      db.prepare("SELECT tenant_id, state, step, started_at, updated_at FROM partner_runs"),
    ]);
    return {
      tenants: await Promise.all(t.results.map(async (r) => {
        const off = new Set(o.results.filter((x) => x.tenant_id === r.id).map((x) => x.section));
        const accounts = a.results.filter((x) => x.tenant_id === r.id).map((x) => x.account_id);
        const { base, locked } = await lockedOf(env, url, r.id, new Set(accounts));
        // D20b (C-U3): why it is locked — no list in its tree yet (its first build has not run) or a tree that holds other accounts — and
        // its run status lines (lockLines, as the partner's own page shows them); both owner-only. An open one: its run lines only when
        // its last run failed (its website keeps the last good data; D26: a build that stopped is never silent)
        const pf = pr.results.find((y) => y.tenant_id === r.id && y.state === "failed");
        const lock = locked ? { why: (await buildAccounts(env, url, base)) ? "other_accounts" : "no_build", run: await lockLines(env, r.id, url) }
          : pf ? { run: { lines: runLines(pf, Date.now(), await runGate(env, db, r.id, url).catch(() => "unknown"), true), k: "failed" } } : {};
        return { ...r, off: inRegOrder(off), eff_off: inRegOrder(effectiveOff(off)), accounts, locked, ...(lock.why ? { why: lock.why } : {}), ...(lock.run ? { run: lock.run } : {}), access: accessState(env, x.results.find((y) => y.tenant_id === r.id)) };
      })),
      sections: REG.sections.map((s) => ({ id: s.id, label: s.label, needs: s.needs })),
      zone: zoneOf(env),   // D25: the domain partner addresses are attached in — the Add partner box writes <name>.<zone>
    };
  },

  async "GET users"({ db }) {
    const [u, t, l] = await db.batch([
      db.prepare("SELECT email, role, disabled, created_at, created_by FROM users ORDER BY email"),
      db.prepare("SELECT email, tenant_id FROM user_tenants ORDER BY tenant_id"),
      // D27: each user's last OTP login per company (auditLogin: a row per login; "owner" = an owner's own visit, not a user's)
      db.prepare("SELECT actor, tenant_id, max(at) AS at FROM audit_log WHERE action = 'login' AND detail != 'owner' GROUP BY actor, tenant_id"),
    ]);
    return { users: u.results.map((r) => ({ ...userOut(r, t.results.filter((x) => x.email === r.email).map((x) => x.tenant_id)),
      logins: Object.fromEntries(l.results.filter((x) => x.actor === r.email).map((x) => [x.tenant_id, x.at])) })) };
  },

  async "POST tenants"({ db, env, body: b, who, now }) {
    const id = typeof b.id === "string" ? b.id : "";
    const name = typeof b.name === "string" ? b.name.trim() : "";
    const host = typeof b.host === "string" ? b.host.trim().toLowerCase() : "";
    if (!TENANT_ID_RE.test(id) || id === ALL_ID) throw bad("id");   // "all" is the owner's All companies page, never a tenant
    if (!name || name.length > 80) throw bad("name");
    if (host.length > 253 || !HOST_RE.test(host) || ownerHosts(env).includes(host)) throw bad("host");
    if (await db.prepare("SELECT 1 AS x FROM tenants WHERE id = ?").bind(id).first()) throw bad("id");
    if (await db.prepare("SELECT 1 AS x FROM tenants WHERE host = ?").bind(host).first()) throw bad("host");
    const domain = await attachDomain(env, host);   // first: a failed attach saves nothing, so Add can simply be pressed again
    await db.batch([
      db.prepare("INSERT INTO tenants (id, name, host, created_at) VALUES (?,?,?,?)").bind(id, name, host, now),
      auditStmt(db, now, who.email, id, "tenant_add", { name, host }),
    ]);
    // D19: the new host goes behind its own Access app now; a failure keeps the partner (its host serves nothing without an
    // app) and the panel shows the reason with 🔄
    const s = await syncAccess(env, db, [id]);
    return { ok: true, tenant: { id, name, host }, domain, access: s.manual ? "manual" : s.failed.length ? "failed" : "ok" };
  },

  async "POST tenant_accounts"({ db, env, url, body: b, who, now }) {
    if (typeof b.tenant !== "string" || !(await db.prepare("SELECT id FROM tenants WHERE id = ?").bind(b.tenant).first())) throw bad("tenant");
    const a = b.accounts;
    if (!Array.isArray(a) || a.length > 200 || a.some((x) => typeof x !== "string" || !ACCOUNT_RE.test(x))) throw bad("accounts");
    const accounts = [...new Set(a)].sort();
    // one AdMob account = one tenant (a partner tree never holds another tenant's account)
    if (await db.prepare("SELECT 1 AS x FROM tenant_accounts WHERE tenant_id != ? AND account_id IN (SELECT value FROM json_each(?))")
      .bind(b.tenant, JSON.stringify(accounts)).first()) {
      throw new ApiError(409, "account_taken", { msg: "Ye AdMob account pehle se kisi aur partner ka hai" });
    }
    await db.batch([
      db.prepare("DELETE FROM tenant_accounts WHERE tenant_id = ?").bind(b.tenant),
      db.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) SELECT ?, value FROM json_each(?)").bind(b.tenant, JSON.stringify(accounts)),
      auditStmt(db, now, who.email, b.tenant, "accounts_set", { accounts }),
    ]);
    return { ok: true, tenant: { id: b.tenant, accounts, locked: (await lockedOf(env, url, b.tenant, new Set(accounts))).locked } };
  },

  async "POST users"({ db, env, body: b, who, now }) {
    const email = cleanEmail(b.email);
    if (isAdmin(email, env)) throw bad("email");
    // D35: one email, one place — an active team person (tm_people) is never also a users row (a removed one may become one)
    if (await db.prepare("SELECT 1 AS x FROM tm_people WHERE email = ? AND disabled = 0").bind(email).first()) {
      throw new ApiError(400, "bad_request", { field: "email", msg: "Ye email 👥 Team me hai — pehle wahan se hatayein" });
    }
    if (!ROLES.includes(b.role)) throw bad("role");
    const known = (await db.prepare("SELECT id FROM tenants").all()).results.map((r) => r.id);
    const t = b.tenants;
    if (!Array.isArray(t) || t.length > 20 || new Set(t).size !== t.length || t.some((x) => typeof x !== "string" || !known.includes(x))) {
      throw bad("tenants");
    }
    if (PARTNER_ROLES.has(b.role) && t.length !== 1) throw bad("tenants");
    if (b.disabled !== undefined) throw bad("disabled");   // AM6: no such control; the column keeps its default 0
    const before = (await db.prepare("SELECT tenant_id FROM user_tenants WHERE email = ?").bind(email).all()).results.map((r) => r.tenant_id);
    await db.batch([
      db.prepare("INSERT INTO users (email, role, created_at, created_by) VALUES (?,?,?,?) ON CONFLICT(email) DO UPDATE SET role=excluded.role")
        .bind(email, b.role, now, who.email),
      db.prepare("DELETE FROM user_tenants WHERE email = ?").bind(email),
      db.prepare("INSERT INTO user_tenants (email, tenant_id) SELECT ?, value FROM json_each(?)").bind(email, JSON.stringify(t)),
      auditStmt(db, now, who.email, null, "user_set", { email, role: b.role, tenants: t }),
    ]);
    const row = await db.prepare("SELECT email, role, disabled, created_at, created_by FROM users WHERE email = ?").bind(email).first();
    return { ok: true, user: userOut(row, [...t].sort()), access: await syncAccess(env, db, [...before, ...t]) };   // D19: OTP lists
  },

  async "POST users/delete"({ db, env, body: b, who, now }) {
    const email = cleanEmail(b.email);
    const before = (await db.prepare("SELECT tenant_id FROM user_tenants WHERE email = ?").bind(email).all()).results.map((r) => r.tenant_id);
    const r = await db.batch([
      db.prepare("DELETE FROM users WHERE email = ?").bind(email),
      db.prepare("DELETE FROM user_tenants WHERE email = ?").bind(email),
      auditStmt(db, now, who.email, null, "user_delete", { email }),
    ]);
    // D19: the email leaves those partners' Access lists (the Worker refuses it on the next request anyway)
    return { ok: true, deleted: r[0].meta.changes ? 1 : 0, access: await syncAccess(env, db, before) };
  },

  // D19: 🔄 — make or update one partner's Access app + policy now (after a failure, or once ADMIN_EMAILS changed)
  async "POST access"({ db, env, body: b, who, now }) {
    if (typeof b.tenant !== "string" || !(await db.prepare("SELECT id FROM tenants WHERE id = ?").bind(b.tenant).first())) throw bad("tenant");
    const r = await ensureAccess(env, db, b.tenant, await accessEmails(db, env, b.tenant));   // 502 access_failed carries its msg
    await auditStmt(db, now, who.email, b.tenant, "access_sync", { result: r }).run();
    return { ok: true, access: r };
  },

  // D19 (C-P13): Zero Trust seats of the whole account; the owner's page shows a line from SEAT_WARN
  async "GET seats"({ env }) {
    const used = await seatCount(env);   // 502 seats_failed → the page's red line
    return { used, limit: SEAT_LIMIT, warn: used >= SEAT_WARN };
  },

  async "POST sections"({ db, body: b, who, now }) {
    if (typeof b.tenant !== "string" || !(await db.prepare("SELECT id FROM tenants WHERE id = ?").bind(b.tenant).first())) throw bad("tenant");
    if (typeof b.section !== "string" || !REG.sections.some((s) => s.id === b.section)) throw bad("section");
    if (typeof b.on !== "boolean") throw bad("on");
    await db.batch([
      b.on
        ? db.prepare("DELETE FROM section_off WHERE tenant_id = ? AND section = ?").bind(b.tenant, b.section)
        : db.prepare("INSERT OR REPLACE INTO section_off (tenant_id, section, set_by, set_at) VALUES (?,?,?,?)").bind(b.tenant, b.section, who.email, now),
      auditStmt(db, now, who.email, b.tenant, b.on ? "section_on" : "section_off", { section: b.section }),
    ]);
    return { ok: true, tenant: await offOf(db, b.tenant) };
  },
};

export async function adminApi(request, env, url, rc) {
  // legacy mode (OWNER_HOSTS unset) must look exactly like today's site: no panel API
  if (rc.site.mode === "legacy") throw new ApiError(404, "not_found");
  const name = url.pathname.slice(ADMIN_PREFIX.length);
  const allow = Object.keys(ADMIN).filter((k) => k.endsWith(" " + name)).map((k) => k.split(" ")[0]);
  if (!allow.length) throw new ApiError(404, "not_found");
  if (!allow.includes(request.method)) throw new ApiError(405, "method_not_allowed", { allow: allow.join(", ") });
  const who = await identify(request, env, rc);
  if (!who.admin) throw new ApiError(403, "admin_only", { msg: "Sirf owner" });
  const body = request.method === "POST" ? await readJsonBody(request, url) : null;
  const db = await dbReady(env);
  const out = await ADMIN[`${request.method} ${name}`]({ db, env, url, body, who, now: new Date().toISOString() });
  if (request.method === "POST") clearCaches();
  return json(200, out);
}

// ── assets of owner / partner hosts ────────────────────────────────────────────────────────────

/** A copy of an ASSETS response that is never indexed, framed or kept in a shared cache (revalidated every time). */
export function assetHeaders(res, partnerPage) {
  const h = new Headers(res.headers);
  // the page's own tag under a name of ours: Cloudflare adds its analytics script to the HTML and takes the ETag off (the installed app's update check reads it)
  if (/^text\/html/i.test(h.get("Content-Type") || "") && h.get("ETag")) h.set("X-Page", h.get("ETag"));
  // marks the partner's page for itself: if /api/me fails there, the page must still never fall back to the owner files
  if (partnerPage) h.append("Set-Cookie", "pm=1; Path=/; Secure; SameSite=Lax");
  h.set("X-Robots-Tag", "noindex, nofollow, noarchive, nosnippet");
  h.set("Referrer-Policy", "no-referrer");
  h.set("X-Frame-Options", "DENY");
  h.set("Content-Security-Policy", "frame-ancestors 'none'");
  h.set("X-Content-Type-Options", "nosniff");
  h.set("Cache-Control", "private, no-cache");
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers: h });
}
