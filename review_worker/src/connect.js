// One-click Google connect (multi-publisher Phase 2, D9–D12): ONE Google consent joins the ticked products (AdMob,
// Firebase + GA4, Google Ads) of a partner through the EXISTING web client (GOOGLE_SIGNIN_CLIENT_ID / _SECRET), the
// code → token exchange runs here, and the refresh token lives in D1 only as AES-256-GCM ciphertext whose key is derived
// from the existing SESSION_KEY (no new secret). Every scope comes from the registry (sections.json "connect"), read at
// call time, so an owner edit reaches every row (LD4). Every Google call is a read (Google Ads: list / search only, never
// a link or mutate, D7; no developer token, LD9). FAILS CLOSED. Nothing here logs a token, code, email or a Google body.
//
// index.js and this file import each other: json / readJsonBody are only used at call time (link.js too: LINK_SCOPES / linkOn).

import { ApiError, b64urlBytes } from "./auth.js";
import { GOOGLE, fixedHost, b64url, keyOk, sign, openSigned, cookieOf, cookie, reply, connectIdentity } from "./google.js";
import { identify, dbReady, TENANT_ID_RE, buildAccounts, baseOf, tenantBases, lockedOf, clearCaches } from "./tenant.js";
import { CTRL_RE, githubConfig, selectApp } from "./config.js";
import { REG } from "./sections.js";
import { json, readJsonBody } from "./index.js";
import { LINK_SCOPES, linkOn } from "./link.js";

export const API = { ADMOB: "https://admob.googleapis.com/v1", GA4: "https://analyticsadmin.googleapis.com/v1beta",
                     ADS: "https://googleads.googleapis.com/v24" };   // = the runner's API_VERSION
export const CONNECT_COOKIE = "__Host-hc_st";
// FETCHES: one AdMob / Ads scan's Google fetches, the refresh included (Ads ops share the live runner's quota). GA4_FETCHES:
// one GA4 scan's (= 199 properties at 2 each; Workers Paid allows 10,000 subrequests and 1,000 D1 queries per request, the
// GA4 Admin API 600 requests a minute per user). shortcut: past it the rest are listed unread and the Connect card says
// "GA4: N of M properties read"; upgrade = the resumable scan (scale map R10) when a Gmail has more properties
// RESCAN_MAX / RESCAN_MS: one partner-job re-scan call (D17) starts at most this many item scans, none after this long;
// the rest wait for the next hourly call (the 24 h due rule leaves room for ~280 items a day)
export const LIMITS = { FETCHES: 36, GA4_FETCHES: 400, APPS_KEPT: 300, CLAIM_MS: 120000, DUE_OK_MS: 86400000, DUE_ERR_MS: 3600000,
                        LIST_FOUND_MAX: 400000, RESCAN_MAX: 12, RESCAN_MS: 60000 };
// D17: every consent also names its Google account (the id_token's sub + verified email), as the partner sign-in already does
export const ID_SCOPES = ["openid", "email"];
export const RESCAN_ACTOR = "partner-job";   // the audit actor of a D15 claim the partner job's re-scan makes
// the item texts; the two row lines ("Disconnected → Reconnect", the Update line) are drawn by the frontend
export const STATUS_TEXT = { pending: "Jod raha hai…", ok: "Jud gaya ✅", error: "Fail ❌", skipped: "Nahi juda (Google pe Allow nahi hua)" };
export const REASONS = {
  denied: "aapne Allow nahi kiya",
  state: "link purana ho gaya — dobara Connect dabao",
  google: "Google se jawab nahi mila — thodi der baad dobara try karo",
  gmail: "Wahi Gmail chuno jo line pe likha hai; naya Gmail jodna hai to upar Connect dabao",   // D17 e1
  project: "Google project me setup baaki — owner se baat karo",
  no_access: "is Google account ko access nahi mila",
  none_found: "is Google account pe koi account nahi mila",
  stopped: "jaanch poori nahi hui — 24 ghante baad apne aap dobara hogi",
  ads_2sv: "Google Ads ke liye passkey / 2-step login chahiye (naya passkey 7 din tak le sakta hai)",
};
const HINT = { admob: "AdMob↔Firebase link baaki ho sakta hai", ga4: "GA4 property ka Firebase link baaki" };

const PREFIX = "/api/connect/";
const ROUTES = { start: "GET", callback: "GET", list: "GET", scan: "POST", delete: "POST", tick: "POST", confirm: "POST" };
const ID_RE = /^cn_[A-Za-z0-9_-]{16}$/;
const PUB_RE = /^pub-\d{10,20}$/;
const APP_RE = /^ca-app-pub-(\d{10,20})~\d{1,24}$/;
const CTRL_G = new RegExp(CTRL_RE.source, "g");
const PROP_RE = /^properties\/\d{1,20}$/;
const ADS_RE = /^customers\/(\d{1,12})$/;
const ADS_ID_RE = /^\d{1,12}$/;
const STATE_TTL_S = 600;
const TIMEOUT_MS = 10000;
const BODY_MAX = 8192;
const LIST_SQL = "SELECT id, products, skipped, granted, disconnected, found_json, owner_made, consent_by, consent_at, google_email, pending "
  + "FROM connections WHERE tenant_id = ? ORDER BY created_at, id";
const SET_ENTRY = "UPDATE connections SET found_json = json_set(found_json, '$.' || ?, json(?)), scan_at = ";

const enc = new TextEncoder();
const vaultKeys = new Map();   // SESSION_KEY value → AES-GCM CryptoKey
const errType = (e) => (e && e.constructor && e.constructor.name) || typeof e;
const bad = (field) => new ApiError(400, "bad_request", { field });
const notFound = () => new ApiError(404, "not_found");
const nowS = () => Math.floor(Date.now() / 1000);
const rand = (n) => crypto.getRandomValues(new Uint8Array(n));
const str = (v) => (typeof v === "string" ? v : null);
const list = (v) => (Array.isArray(v) ? v : []);
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

/** TEST ONLY: forget the derived vault keys of this isolate. */
export function _resetConnectForTests() {
  vaultKeys.clear();
}

// ── the registry (own keys only: REG is a plain object, so `in` would accept "constructor") ─────

// the id also reaches the JSON path of a found_json write, so it must be plain
const own = (id) => typeof id === "string" && /^[a-z0-9]+$/.test(id) && Object.hasOwn(REG.connect, id);
const scopesOf = (id) => (own(id) ? list(REG.connect[id].scopes) : []);
const inReg = (ids) => Object.keys(REG.connect).filter((id) => ids.includes(id));
const scopeUnion = (ids) => [...new Set(inReg(ids).flatMap(scopesOf))];

function parse(s, fallback) {
  try {
    const v = JSON.parse(s);
    return v && typeof v === "object" && Array.isArray(v) === Array.isArray(fallback) ? v : fallback;
  } catch {
    return fallback;
  }
}
const grantedOf = (row) => new Set(String(row.granted || "").split(" ").filter(Boolean));
/** Products of the row whose registry scopes are not all granted (a new or replaced permission → "Update"). */
const needsUpdate = (row) => { const g = grantedOf(row); return inReg(parse(row.products, [])).filter((id) => scopesOf(id).some((s) => !g.has(s))); };
/** What a refresh may ask for this product: granted ∩ registry (a scope removed from the registry is never used again). */
export const refreshScopes = (row, id) => { const g = grantedOf(row); return scopesOf(id).filter((s) => g.has(s)); };

// ── the vault (C-D10, LD6) ─────────────────────────────────────────────────────────────────────

async function vaultKey(env) {
  if (!keyOk(env)) throw new ApiError(500, "misconfigured");
  let k = vaultKeys.get(env.SESSION_KEY);
  if (!k) {
    const base = await crypto.subtle.importKey("raw", enc.encode(env.SESSION_KEY), "HKDF", false, ["deriveKey"]);
    // labelled HKDF: separate from the HMAC use of the same secret
    k = await crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: new Uint8Array(32), info: enc.encode("hs-token-vault-v1") },
      base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
    vaultKeys.set(env.SESSION_KEY, k);
  }
  return k;
}

/** token → {enc, iv} (b64url), bound to `aad` ("cn1|tenant|row id"); a fresh 12-byte IV per seal. */
export async function sealToken(env, aad, token) {
  const iv = rand(12);
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: enc.encode(aad), tagLength: 128 }, await vaultKey(env), enc.encode(token));
  return { enc: b64url(ct), iv: b64url(iv) };
}

/** The token, or a throw on ANY failure (bad base64, other key, other tenant / row, damaged ciphertext). */
export async function openToken(env, aad, encText, iv) {
  const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: b64urlBytes(iv), additionalData: enc.encode(aad), tagLength: 128 },
    await vaultKey(env), b64urlBytes(encText));
  return new TextDecoder("utf-8", { fatal: true }).decode(pt);
}

// ── Google (every fetch: no redirect followed, 10 s timeout) ───────────────────────────────────

async function gfetch(url, init) {
  // Workers has no redirect:"error"; any 3xx is an error and is never followed
  const res = await fetch(url, { ...init, redirect: "manual", signal: AbortSignal.timeout(TIMEOUT_MS) });
  if (res.type === "opaqueredirect" || (res.status >= 300 && res.status < 400)) throw new RangeError("redirect");
  return res;
}

const head = async (res) => {
  try {
    return (await res.text()).slice(0, BODY_MAX);   // read for the match only, then dropped
  } catch {
    return "";
  }
};

const tokenForm = (env, fields) => ({
  method: "POST",
  headers: { "content-type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({ ...fields, client_id: env.GOOGLE_SIGNIN_CLIENT_ID, client_secret: env.GOOGLE_SIGNIN_CLIENT_SECRET }).toString(),
});

/** `scopes` = ALL_SCOPES (only importLine, D33): Google's answer holds every granted scope; anything else must be an array. */
export const ALL_SCOPES = null;

/** {token, scope, idToken} | {dead: true} (invalid_grant / unauthorized_client) | {err: code}. */
export async function refresh(env, rt, scopes) {
  let res;
  try {
    res = await gfetch(GOOGLE.TOKEN_URL, tokenForm(env, { grant_type: "refresh_token", refresh_token: rt, ...(scopes === ALL_SCOPES ? {} : { scope: scopes.join(" ") }) }));
  } catch (e) {
    console.error("connect: refresh", errType(e));
    return { err: "google" };
  }
  if (res.status === 200) {
    try {
      const j = await res.json();
      if (j && typeof j.access_token === "string" && j.access_token) return { token: j.access_token, scope: String(j.scope || ""), idToken: j.id_token };
    } catch {
      /* below */
    }
    return { err: "google" };
  }
  if (res.status >= 400 && res.status < 500 && res.status !== 429) {
    const code = String(parse(await head(res), {}).error || "");
    return code === "invalid_grant" || code === "unauthorized_client" ? { dead: true } : { err: "project" };
  }
  return { err: "google" };
}

// a 4xx body → reason, top-down; Ads codes as exact quoted values (so ACTION_NOT_PERMITTED_FOR_SUSPENDED_ACCOUNT is no_access)
const PROJECT_RE = /"(CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION|ACTION_NOT_PERMITTED|PROJECT_DISABLED|MISSING_TOS|AUTHORIZATION_ERROR|DEVELOPER_TOKEN_[A-Z_]*)"|SERVICE_DISABLED|has not been used/;
const reason4xx = (body) => (body.includes('"RESOURCE_EXHAUSTED"') ? "google"
  : body.includes('"TWO_STEP_VERIFICATION_NOT_ENROLLED"') ? "ads_2sv"
    : PROJECT_RE.test(body) ? "project"
      : body.includes('"NOT_ADS_USER"') ? "none_found" : "no_access");

/**
 * {j} | {err}: network / 3xx / 429 / 5xx → google; any 4xx (401 too) by its body (reason4xx). `init` adds method, body
 * and headers over the Authorization. A 200 body is an array exactly for a searchStream call, else an object.
 */
async function apiGet(url, token, init = {}) {
  let res;
  try {
    res = await gfetch(url, { ...init, headers: { Authorization: "Bearer " + token, ...init.headers } });
  } catch (e) {
    console.error("connect: api", errType(e));
    return { err: "google" };
  }
  if (res.status === 429 || res.status >= 500) return { err: "google" };
  if (res.status >= 400) return { err: reason4xx(await head(res)) };
  if (res.status === 200) {
    try {
      const j = await res.json();
      if (j && typeof j === "object" && Array.isArray(j) === url.endsWith(":searchStream")) return { j };
    } catch {
      /* below */
    }
  }
  return { err: "google" };
}

/** Reserve `n` fetches of the scan budget before an item's first fetch; out of budget → the entry is truncated. */
function take(b, entry, n) {
  if (b.left < n) {
    entry.truncated = true;
    return false;
  }
  b.left -= n;
  return true;
}

// ── "Kya mila": one product per scan (D12) ─────────────────────────────────────────────────────

async function scanAdmob(token, b, at) {
  const e = { at, error: null, truncated: false, accounts: [] };
  take(b, e, 1);
  const top = await apiGet(`${API.ADMOB}/accounts?pageSize=20`, token);
  if (top.err) return { ...e, error: top.err };
  const accounts = list(top.j.account);
  if (top.j.nextPageToken) e.truncated = true;
  if (!accounts.length) return { ...e, error: "none_found" };
  const one = async (id) => {
    const [ap, au] = await Promise.all([
      apiGet(`${API.ADMOB}/accounts/${id}/apps?pageSize=1000`, token),
      apiGet(`${API.ADMOB}/accounts/${id}/adUnits?pageSize=1000`, token),
    ]);
    const o = { id, apps_total: 0, ad_units_total: 0, apps: [] };
    if (ap.err || au.err) o.err = ap.err || au.err;
    if (!ap.err) {
      const apps = list(ap.j.apps);
      if (ap.j.nextPageToken || apps.length > LIMITS.APPS_KEPT) e.truncated = o.cut = true;   // o.cut: this account's apps list (D17b)
      o.apps_total = apps.length;
      o.apps = apps.slice(0, LIMITS.APPS_KEPT).map((x) => {
        const l = (x && x.linkedAppInfo) || {}, m = (x && x.manualAppInfo) || {};
        return { id: str(x && x.appId), platform: str(x && x.platform), store_id: str(l.appStoreId), name: str(l.displayName) || str(m.displayName) || "" };
      });
    }
    if (!au.err) {
      o.ad_units_total = list(au.j.adUnits).length;
      if (au.j.nextPageToken) e.truncated = true;
    }
    return o;
  };
  e.accounts = await Promise.all(accounts.map((a) => {
    const id = str(a && a.publisherId) || "";
    if (!PUB_RE.test(id)) return { id, err: "no_access" };   // never put an unchecked id into a URL
    return take(b, e, 2) ? one(id) : { id };
  }));
  return e;
}

async function scanGa4(token, b, at) {
  const e = { at, error: null, truncated: false, accounts: [] };
  take(b, e, 1);
  const top = await apiGet(`${API.GA4}/accountSummaries?pageSize=200`, token);
  if (top.err) return { ...e, error: top.err };
  const summaries = list(top.j.accountSummaries);
  if (top.j.nextPageToken) e.truncated = true;
  if (!summaries.length) return { ...e, error: "none_found" };
  const one = async (o) => {
    const ds = await apiGet(`${API.GA4}/${o.id}/dataStreams?pageSize=200`, token);
    if (ds.err) {
      o.err = ds.err;
      return;
    }
    if (ds.j.nextPageToken) e.truncated = true;
    o.firebase_project = null;
    o.streams = list(ds.j.dataStreams).flatMap((s) => {   // web streams are not read
      const a = s && s.type === "ANDROID_APP_DATA_STREAM" && s.androidAppStreamData;
      const i = s && s.type === "IOS_APP_DATA_STREAM" && s.iosAppStreamData;
      if (a) return [{ id: str(s.name), platform: "ANDROID", package: str(a.packageName), firebase_app: str(a.firebaseAppId) }];
      if (i) return [{ id: str(s.name), platform: "IOS", package: str(i.bundleId), firebase_app: str(i.firebaseAppId) }];
      return [];
    });
    if (!o.streams.length) return;
    const fl = await apiGet(`${API.GA4}/${o.id}/firebaseLinks`, token);
    if (fl.err) o.err = fl.err;
    else o.firebase_project = str((list(fl.j.firebaseLinks)[0] || {}).project);
  };
  const jobs = [];
  e.accounts = summaries.map((a) => ({
    id: str(a && a.account), name: str(a && a.displayName),
    properties: list(a && a.propertySummaries).map((p) => {
      const o = { id: str(p && p.property), name: str(p && p.displayName) };
      if (!PROP_RE.test(o.id || "")) o.err = "no_access";
      else if (take(b, e, 2)) jobs.push(() => one(o));   // past the budget: listed without streams
      return o;
    }),
  }));
  // six at a time: a Worker keeps six connections open and each fetch's timeout starts when it is called, not when it is sent
  for (let k = 0; k < jobs.length; k += 6) await Promise.all(jobs.slice(k, k + 6).map((f) => f()));
  return e;
}

const ADS_Q = {
  customer: "SELECT customer.id, customer.descriptive_name, customer.manager FROM customer",
  apps: "SELECT campaign.app_campaign_setting.app_id, campaign.app_campaign_setting.app_store FROM campaign "
    + "WHERE campaign.advertising_channel_type = 'MULTI_CHANNEL' AND campaign.status != 'REMOVED'",
  children: "SELECT customer_client.id, customer_client.descriptive_name, customer_client.manager FROM customer_client "
    + "WHERE customer_client.level = 1",
};
/** An Ads app id → bare store id: trim, strip a leading "<digit>:" (the runner's google_ads._norm_store). */
const normStore = (v) => { const s = String(v || "").trim(); return s.length > 2 && s[1] === ":" && /[0-9]/.test(s[0]) ? s.slice(2) : s; };

async function scanAds(token, b, at) {
  const e = { at, error: null, truncated: false, customers: [] };
  // access = the web client's Cloud project; login-customer-id only when reached through a manager
  const headers = (login) => ({ "Content-Type": "application/json", ...(login ? { "login-customer-id": login } : {}) });
  const search = (id, query, login) => apiGet(`${API.ADS}/customers/${id}/googleAds:searchStream`, token,
    { method: "POST", headers: headers(login), body: JSON.stringify({ query }) });
  const rows = (r) => list(r.j).flatMap((x) => list(x && x.results));
  const apps = (r) => {
    const seen = new Map();
    for (const x of rows(r)) {
      const s = (x && x.campaign && x.campaign.appCampaignSetting) || {};
      const id = normStore(s.appId);
      if (id && !seen.has(id)) seen.set(id, { store_id: id, store: str(s.appStore) });
    }
    if (seen.size > LIMITS.APPS_KEPT) e.truncated = true;
    return [...seen.values()].slice(0, LIMITS.APPS_KEPT);
  };
  const child = async (o, login) => {
    const a = await search(o.id, ADS_Q.apps, login);
    if (a.err) o.err = a.err;
    else o.apps = apps(a);
    return o;
  };
  const one = async (id) => {
    const c = await search(id, ADS_Q.customer);
    const cu = c.err ? null : (rows(c)[0] || {}).customer;
    if (!cu) return { id, err: c.err || "no_access" };   // D2 with no row: no access to that customer
    const o = { id, name: str(cu.descriptiveName), manager: cu.manager === true };
    if (!o.manager) return child(o);
    const k = await search(id, ADS_Q.children);
    if (k.err) return { ...o, err: k.err };
    const kids = rows(k).map((x) => (x && x.customerClient) || {});
    o.children_total = kids.length;
    o.children = await Promise.all(kids.map((x) => {
      const ch = { id: str(x.id) || "", name: str(x.descriptiveName), manager: x.manager === true };
      if (!ADS_ID_RE.test(ch.id)) return { ...ch, err: "no_access" };   // never put an unchecked id into a URL
      return ch.manager || !take(b, e, 1) ? ch : child(ch, id);   // past the budget, or a manager: listed without apps
    }));
    return o;
  };
  take(b, e, 1);
  const top = await apiGet(`${API.ADS}/customers:listAccessibleCustomers`, token, { headers: headers() });
  if (top.err) return { ...e, error: top.err };
  const names = list(top.j.resourceNames);
  if (!names.length) return { ...e, error: "none_found" };
  e.customers = await Promise.all(names.map((n) => {
    const m = ADS_RE.exec(typeof n === "string" ? n : "");
    if (!m) return { id: str(n), err: "no_access" };
    return take(b, e, 2) ? one(m[1]) : { id: m[1] };
  }));
  return e;
}

const DISCOVERY = { admob: scanAdmob, ga4: scanGa4, ads: scanAds };
const discovers = (id) => Object.hasOwn(DISCOVERY, id);

/** Apps joined by Android package across the found entries (pure); two "ho sakta hai" hints. */
export function matchFound(rows) {
  const apps = new Map(), hints = new Map(), admobPkgs = new Set(), ga4Pkgs = new Set();
  const app = (pkg) => apps.get(pkg) || apps.set(pkg, { package: pkg, admob: [], ga4: [], firebase: [], ads: [] }).get(pkg);
  const add = (arr, v) => { if (v && !arr.includes(v)) arr.push(v); };
  let ga4Ok = false, ga4Cut = false, adsOk = false;
  for (const f of rows) {
    const a = f && f.admob, g = f && f.ga4, d = f && f.ads;
    if (d && !d.error) {
      adsOk = true;
      for (const cu of list(d.customers)) for (const x of [cu, ...list(cu.children)]) for (const ap of list(x.apps)) {
        if (ap.store === "GOOGLE_APP_STORE" && ap.store_id) add(app(ap.store_id).ads, x.id);
      }
    }
    if (a && !a.error) {
      for (const acc of list(a.accounts)) for (const x of list(acc.apps)) {
        if (x.platform === "ANDROID" && x.store_id) { add(app(x.store_id).admob, x.id); admobPkgs.add(x.store_id); }
      }
    }
    if (g && g.error && g.error !== "none_found") ga4Cut = true;   // a failed GA4 read is missing data, not "no stream"
    if (g && !g.error) {
      ga4Ok = true;
      // a property whose streams were not read (past the budget, a refused id, a failed read): never guess a missing link from it
      ga4Cut ||= !!g.truncated || list(g.accounts).some((acc) => list(acc.properties).some((p) => !Array.isArray(p.streams)));
      for (const acc of list(g.accounts)) for (const p of list(acc.properties)) {
        for (const s of list(p.streams)) {
          if (s.platform === "ANDROID" && s.package) { const o = app(s.package); add(o.ga4, p.id); add(o.firebase, s.firebase_app); ga4Pkgs.add(s.package); }
        }
        if (list(p.streams).length && !p.firebase_project && !p.err) hints.set("g|" + p.id, { code: "ga4_no_firebase", text: HINT.ga4, property: p.id });
      }
    }
  }
  if (ga4Ok && !ga4Cut) {
    for (const pkg of admobPkgs) if (!ga4Pkgs.has(pkg)) hints.set("a|" + pkg, { code: "admob_no_firebase", text: HINT.admob, package: pkg });
  }
  return {
    // the ads key only when some row sent an Ads entry (none, or hidden on a partner host → no Google Ads column)
    apps: [...apps.values()].map(({ ads, ...o }) => (adsOk ? { ...o, ads } : o)).sort((x, y) => cmp(x.package, y.package)),
    hints: [...hints.values()].sort((x, y) => cmp(x.code, y.code) || cmp(x.package || x.property, y.package || y.property)),
  };
}

// ── the list payload ───────────────────────────────────────────────────────────────────────────

/** Partner host: a product whose registry section is OFF for this partner (Ads with roas OFF) is status only (D2, C-D2a). */
const hidden = (c, id) => c.partner && own(id) && typeof REG.connect[id].section === "string" && c.rc.off.has(REG.connect[id].section);
const entryOf = (found, p) => (found[p] && typeof found[p] === "object" ? found[p] : null);
/**
 * The page's auto-scan rule, also the scan route's gate (LD3a): new, or the last look older than 24 h (1 h after a fail).
 * A "stopped" scan already sent its Google fetches, so it waits 24 h too (LD3b); other fails cost ≤ 1 op.
 */
const dueOf = (r, p, e, now) => !r.disconnected && refreshScopes(r, p).length > 0
  && (!e || !(now - Date.parse(e.at) < (e.error && e.error !== "stopped" ? LIMITS.DUE_ERR_MS : LIMITS.DUE_OK_MS)));

function rowOut(c, r, statusOnly, cut) {
  const products = parse(r.products, []), skipped = parse(r.skipped, []), found = parse(r.found_json, {});
  const disconnected = !!r.disconnected, now = Date.now(), sent = {};
  const items = inReg([...products, ...skipped]).map((p) => {
    if (skipped.includes(p)) return { product: p, state: "skipped", error: null, text: STATUS_TEXT.skipped, due: false };
    if (!discovers(p) || hidden(c, p)) return { product: p, state: "ok", error: null, text: STATUS_TEXT.ok, due: false };
    const e = entryOf(found, p);
    const state = !e ? "pending" : e.error ? "error" : "ok";
    const error = state === "error" ? String(e.error) : null;
    const due = dueOf(r, p, e, now);
    const it = { product: p, state, error, text: error ? `${STATUS_TEXT.error} (${REASONS[error] || error})` : STATUS_TEXT[state], due };
    if (e && cut) it.truncated = true;
    else if (e) sent[p] = it.found = e;
    else sent[p] = { error: "pending" };   // not read yet (or Disconnected before its scan): missing data, so matchFound guesses no link from it
    return it;
  });
  // D28: a line waiting for its "Haan" says so (status only too: the partner sees the owner's line wait, the owner confirms it)
  const out = { id: r.id, owner_made: !!r.owner_made, disconnected, needs_update: needsUpdate(r), ...(r.pending ? { pending: true } : {}) };
  // an owner-made row on a partner host: status only (what the owner's login found never reaches the partner, LD7)
  if (statusOnly) return { row: { ...out, items: items.map(({ product, state, error, text }) => ({ product, state, error, text })) }, found: null };
  // D17: the Gmail the consent came from (the owner's own Gmail never reaches a partner host: status only above)
  out.gmail = typeof r.google_email === "string" && r.google_email ? r.google_email : null;
  if (!c.partner) Object.assign(out, { consent_by: r.consent_by, consent_at: r.consent_at });
  return { row: { ...out, items }, found: cut ? null : sent };
}

/**
 * rows → {connections, match}; `first` (a scanned row) is taken first by the size rule, the array keeps its order. `oa`: the
 * owner's own Google Ads lines among them (D26b, ownerAds) — marked owner_ads for the owner page's card, never in the Match.
 */
function view(c, rows, first = null, oa = new Set()) {
  const order = first ? [...rows.filter((r) => r.id === first), ...rows.filter((r) => r.id !== first)] : rows;
  const byId = new Map(), founds = [];
  let sum = 0, partial = false;
  for (const r of order) {
    const statusOnly = c.partner && !!r.owner_made;
    const cut = !statusOnly && sum > LIMITS.LIST_FOUND_MAX;   // a CPU guard only: a cut row loads by list?row=<id>
    partial ||= cut && !oa.has(r.id);   // a cut card line (D26b) is never in this Match: it leaves it whole
    const o = rowOut(c, r, statusOnly, cut);
    if (oa.has(r.id)) o.row.owner_ads = true;
    byId.set(r.id, o.row);
    if (o.found) {
      sum += JSON.stringify(o.found).length;   // ~what this viewer is sent (a hidden entry adds 0, a pending marker a few bytes)
      if (!oa.has(r.id)) founds.push(o.found);
    }
  }
  const m = matchFound(founds);
  return { connections: rows.map((r) => byId.get(r.id)), match: { apps: m.apps, hints: partial ? [] : m.hints, partial } };
}

async function listOut(c, tenant, first = null) {
  const [rows, mine] = await Promise.all([c.db.prepare(LIST_SQL).bind(tenant).all(),
    c.db.prepare("SELECT account_id FROM tenant_accounts WHERE tenant_id = ? ORDER BY account_id").bind(tenant).all()]).then((x) => [x[0].results, x[1].results]);
  const oa = await ownerAds(c, tenant, rows);
  const v = view(c, c.partner ? rows.filter((r) => !oa.has(r.id)) : rows, first, oa);
  await markPending(c, tenant, v.connections);
  return {
    ok: true, tenant, accounts: mine.map((x) => x.account_id), products: Object.keys(REG.connect).map((id) => ({ id, label: REG.connect[id].label })),
    ...v, reasons: REASONS,
  };
}

/**
 * D26b (owner, 6 Dec: "google ads muje ak owner level pe chahiye"): the ids of the owner's own Google Ads lines among `rows` —
 * owner-made, with Google Ads, on the root company as the D26 road finds it (runner.js rootTenant: the one company whose
 * accounts cover the root build): the lines it lends to every partner. The owner page draws them in a card of their own, never
 * in a company's line or its Match; a partner host (the root company's own address too) never gets them. No such one company
 * (no root list, or two companies cover the root build; the road lends nothing then): the owner page marks none — each stays in
 * its company's line — and a partner host fails closed: any owner-made Google Ads line may be the owner's MCC line, none is shown.
 */
async function ownerAds(c, tenant, rows) {
  const cand = rows.filter((r) => r.owner_made && parse(r.products, []).includes("ads"));
  if (!cand.length) return new Set();
  const root = await rootOf(c);
  return (root ? root === tenant : !!c.partner) ? new Set(cand.map((r) => r.id)) : new Set();
}

/** The root company (runner.js rootTenant's rule: the one company whose accounts cover the root build), else null. */
export async function rootOf(c) {
  const roots = (await tenantBases(c.env, c.url)).filter((x) => x.base === "");
  return roots.length === 1 ? roots[0].id : null;
}

/**
 * D28: each line waiting for its "Haan" gets `marks` {AdMob account id → what Haan does with it} (claimPlan; a partner host never
 * hears of the root build: "other"). None when nothing would join at all (the root company, or the root list unreadable).
 */
async function markPending(c, tenant, conns) {
  const ids = (x) => { const it = (x.items || []).find((i) => i.product === "admob" && i.found);
    return it ? list(it.found.accounts).filter((a) => a && !a.err && PUB_RE.test(a.id || "")).map((a) => a.id) : []; };
  const wait = conns.filter((x) => x.pending && ids(x).length);
  if (!wait.length) return;
  // a read that fails leaves the marks out (as no root list does): never a 500 on an action that already happened
  const plan = await claimPlan(c, tenant, [...new Set(wait.flatMap(ids))]).catch((e) => { console.error("connect: marks", errType(e)); return null; });
  if (!plan) return;
  for (const x of wait) x.marks = Object.fromEntries(ids(x).map((a) => [a, c.partner && plan[a] === "root" ? "other" : plan[a]]));
}

// ── gates ──────────────────────────────────────────────────────────────────────────────────────

export const configOk = (env) => !!(env.GOOGLE_SIGNIN_CLIENT_ID && env.GOOGLE_SIGNIN_CLIENT_SECRET && keyOk(env));
function needConfig(env) {
  if (!configOk(env)) throw new ApiError(500, "misconfigured");
}

/** start (new) / list: owner host → the `tenant` param (must exist); partner host → its own tenant only. */
async function tenantOf(c) {
  const t = c.url.searchParams.get("tenant");
  if (c.partner) {
    if (t !== null && t !== c.rc.site.tenant.id) throw new ApiError(403, "forbidden");
    return c.rc.site.tenant.id;
  }
  if (typeof t !== "string" || !TENANT_ID_RE.test(t) || !(await c.db.prepare("SELECT 1 AS x FROM tenants WHERE id = ?").bind(t).first())) throw bad("tenant");
  return t;
}

/**
 * The row rule: the connection this viewer may act on, else 400 `field` / 404. Partner host: its tenant only, and only
 * rows it made — except `start` (Reconnect / Update), which may take an owner-made row of its tenant while that row is
 * disconnected or needs an Update (a healthy one is never swapped for the partner's token, SEC3-01).
 */
async function rowOf(c, id, field, { start = false, tenant = c.partner ? c.rc.site.tenant.id : null } = {}) {
  if (typeof id !== "string" || !ID_RE.test(id)) throw bad(field);
  let sql = "SELECT * FROM connections WHERE id = ?";
  const args = [id];
  if (tenant !== null) { sql += " AND tenant_id = ?"; args.push(tenant); }
  if (c.partner && !start) sql += " AND owner_made = 0";
  const r = await c.db.prepare(sql).bind(...args).first();
  if (!r || (c.partner && start && r.owner_made && !r.disconnected && !needsUpdate(r).length)) throw notFound();
  // D26b: the owner's own Google Ads line is never a partner's to Reconnect / Update (the root company's admin included)
  if (c.partner && r.owner_made && (await ownerAds(c, r.tenant_id, [r])).size) throw notFound();
  return r;
}

// ── routes ─────────────────────────────────────────────────────────────────────────────────────

// D14: a partner host's consent comes back through the owner host's fixed callback (relayed here by index.js)
const redirectUri = (c) => { const host = (c.partner && fixedHost(c.env)) || c.url.hostname; return `https://${host}/api/connect/callback`; };
const back = (q, cookies = [cookie(CONNECT_COOKIE, "", 0)]) => reply(302, null, { cookies, headers: { Location: "/?" + q } });

async function hStart(c) {
  const { env, url } = c;
  // CSRF: only this site's own Connect form / Reconnect link starts a consent
  if (c.request.headers.get("Sec-Fetch-Site") !== "same-origin") return back("cn_err=state", []);
  needConfig(env);
  const n = b64url(rand(16)), verifier = b64url(rand(32)), x = nowS() + STATE_TTL_S;
  const ps = url.searchParams.getAll("p");
  let payload, scopes, extra = "";
  if (url.searchParams.has("row") && !ps.length) {
    const row = await rowOf(c, url.searchParams.get("row"), "row", { start: true });
    scopes = scopeUnion(parse(row.products, []));
    if (!scopes.length) throw bad("row");
    payload = { v: 1, n, h: url.hostname, t: row.tenant_id, r: row.id, x };
  } else {
    if (!ps.length || !ps.every(own)) throw bad("product");
    const p = inReg(ps);
    payload = { v: 1, n, h: url.hostname, t: await tenantOf(c), p, x };
    scopes = scopeUnion(p);
  }
  // D33 (owner, 16 Dec: "ye sab ak hi connect dabane se ho jaye") / D34 ("all company ka ayega darpan pe bhi"): the owner's
  // Connect on any company asks every permission helsy and Darpan use, whatever was ticked (products still join only as
  // ticked); link.js hands it to Darpan. A partner host asks only what was ticked (its Gmail still reaches Darpan)
  if (!c.partner && linkOn(env)) scopes = [...new Set([...scopeUnion(Object.keys(REG.connect)), ...LINK_SCOPES])];
  // D17: any consent may join the line its Gmail already has (an Update: the new permission on top of the old), whose
  // earlier products the new token must still cover
  extra = "&include_granted_scopes=true";
  const q = b64url(JSON.stringify(payload));
  const state = q + "." + (await sign(env, "cn1", q));   // label cn1: a login state (st1) cannot be replayed here
  const challenge = b64url(await crypto.subtle.digest("SHA-256", enc.encode(verifier)));
  const to = `${GOOGLE.AUTH_URL}?client_id=${encodeURIComponent(env.GOOGLE_SIGNIN_CLIENT_ID)}`
    + `&redirect_uri=${encodeURIComponent(redirectUri(c))}&response_type=code&scope=${encodeURIComponent([...scopes, ...ID_SCOPES].join(" "))}`
    + `&access_type=offline&prompt=${encodeURIComponent("consent select_account")}&state=${encodeURIComponent(state)}`
    + `&code_challenge=${challenge}&code_challenge_method=S256${extra}`;
  return reply(302, null, { cookies: [cookie(CONNECT_COOKIE, n + "." + verifier, STATE_TTL_S)], headers: { Location: to } });
}

async function hCallback(c) {
  const { env, url, db } = c;
  needConfig(env);
  const err = url.searchParams.get("error");
  if (err !== null) return back("cn_err=" + (err === "access_denied" ? "denied" : "google"));
  const st = await openSigned(env, "cn1", url.searchParams.get("state"));
  const [nonce, verifier] = String(cookieOf(c.request, CONNECT_COOKIE) || "").split(".");
  const code = url.searchParams.get("code");
  if (!st || typeof st.x !== "number" || !(st.x > nowS()) || !nonce || !verifier || st.n !== nonce || !code
    || st.h !== url.hostname || typeof st.t !== "string" || !TENANT_ID_RE.test(st.t)) return back("cn_err=state");
  // the tenant comes from the signed state only, and must be this host's (partner) or exist (owner)
  if (c.partner ? st.t !== c.rc.site.tenant.id : !(await db.prepare("SELECT 1 AS x FROM tenants WHERE id = ?").bind(st.t).first())) {
    return back("cn_err=state");
  }
  let row = null, ticked = null;
  if (st.r !== undefined) {
    try {
      row = await rowOf(c, st.r, "row", { start: true, tenant: st.t });
    } catch (e) {
      if (e instanceof ApiError) return back("cn_err=state");
      throw e;
    }
  } else {
    ticked = Array.isArray(st.p) ? inReg(st.p) : [];
    if (!ticked.length) return back("cn_err=state");
  }

  let res;
  try {
    res = await gfetch(GOOGLE.TOKEN_URL, tokenForm(env, { code, redirect_uri: redirectUri(c), grant_type: "authorization_code", code_verifier: verifier }));
  } catch (e) {
    console.error("connect: exchange", errType(e));
    return back("cn_err=google");
  }
  let j = null;
  try {
    j = res.status === 200 ? await res.json() : null;
  } catch {
    j = null;
  }
  const rt = j && typeof j.refresh_token === "string" ? j.refresh_token : "";
  if (!rt) return back("cn_err=google");
  // D17 e3: the Google account of this consent; none confirmed → nothing saved (never a line without its Gmail)
  const gid = await connectIdentity(j.id_token, env);
  if (!gid) return back("cn_err=google");
  const k = await keepConsent(c, st.t, row, ticked, rt, gid, new Set(String(j.scope || "").split(" ").filter(Boolean)));
  return back(k.err ? "cn_err=" + k.err : "cn=ok&row=" + k.id);   // D28: the page opens this line's box (what it found; Haan / Nahi while it waits)
}

/**
 * The save step of a consent (the callback's; D33: link.js's import of a Darpan token too): the refresh token `rt` of Google
 * account `gid` joins its Gmail's line of company `t` (or `row`, a Reconnect / Update) or makes a new one (waiting for its
 * "Haan"). → {id} | {err} (nothing saved). `c`: {env, db, url, partner, who}.
 */
async function keepConsent(c, t, row, ticked, rt, gid, granted) {
  const { env, db } = c;
  // stored once per consent: an owner consent is owner-made (status only on the partner host), a partner one is not
  const ownerMade = c.partner ? 0 : 1;
  // D17 e1: a Reconnect / Update of this side's own line keeps its Gmail: another Gmail saves nothing
  if (row && (row.owner_made ? 1 : 0) === ownerMade && row.google_sub && row.google_sub !== gid.sub) return { err: "gmail" };
  // D17: one line per Gmail in a company, per side (partner / owner): its line (the oldest) takes this consent; a line
  // consented again (a Reconnect, an Update, "Gmail jodo") is then joined into it and removed (e2)
  const same = await db.prepare("SELECT * FROM connections WHERE tenant_id = ? AND owner_made = ? AND google_sub = ? AND id != ? "
    + "ORDER BY created_at, id LIMIT 1").bind(t, ownerMade, gid.sub, row ? row.id : "").first();
  // a ticked product is joined only when the token covers every registry scope of it; an unticked one never is, whatever
  // earlier grants the token also carries (`granted`: Google's answer)
  let products, skipped;
  if (row) {
    const rp = inReg(parse(row.products, []));
    if (!scopeUnion(rp).some((s) => granted.has(s))) return { err: "denied" };   // the row stays as it was
    products = rp.filter((p) => scopesOf(p).some((s) => granted.has(s)));
    skipped = inReg([...parse(row.skipped, []), ...rp.filter((p) => !products.includes(p))]);   // unticked on Google's screen
  } else {
    products = ticked.filter((p) => scopesOf(p).every((s) => granted.has(s)));
    skipped = ticked.filter((p) => !products.includes(p));
    if (!products.length) return { err: "denied" };   // a matching line stays as it was
  }
  if (same) {
    // its earlier products stay while the new token still covers them (as a Reconnect keeps a row's); the rest: Nahi juda
    const sp = inReg(parse(same.products, []));
    products = inReg([...sp.filter((p) => scopesOf(p).some((s) => granted.has(s))), ...products]);
    skipped = inReg([...parse(same.skipped, []), ...skipped, ...sp]).filter((p) => !products.includes(p));
  }
  const into = same || row;   // the line this consent updates; none → a new line
  const gone = same && row;   // e2: the line consented again, joined into its Gmail's line
  const keep = scopeUnion(products).filter((s) => granted.has(s)).join(" ");
  const id = into ? into.id : "cn_" + b64url(rand(12));
  const sealed = await sealToken(env, `cn1|${t}|${id}`, rt);
  const at = new Date().toISOString(), actor = c.who.email;
  const P = JSON.stringify(products), S = JSON.stringify(skipped), detail = JSON.stringify({ row: id, products, ...(gone ? { joined: gone.id } : {}) });
  // D26b (C-U12: no partner gets it before its Haan): a line that only now becomes the owner's Google Ads line, lent to every
  // partner — the card's Connect joined into this Gmail's line without Google Ads (e.g. the owner's AdMob line of the root
  // company) — waits for its own Haan, as a new line does; one already lent after its Haan (a disconnected one too) does not
  const card = async (ls) => (await ownerAds(c, t, ls)).size > 0;
  const fresh = !!into && !!ownerMade && (await card([{ id, owner_made: 1, products: P }])) && !(await card([into, gone].filter((l) => l && !l.pending)));
  if (into) {
    // tied to the rows as read: a Reconnect that landed during the exchange (e.g. the owner's) is never overwritten, a
    // joined line is removed only with this update (the new token in place)
    const both = gone ? " AND EXISTS (SELECT 1 FROM connections WHERE id = ? AND enc_token = ?)" : "";
    // D28: a line already confirmed stays confirmed (its box only says "Theek hai"); a line joined into it (e2) brings its own "Haan".
    // A Haan holds for its Gmail only: another Gmail on the line (a Reconnect across sides skips e1) waits again, and a
    // joined line of another Gmail brings none (SET reads the row as it was: google_sub here is the old Gmail); `fresh` above
    const r = await db.batch([
      db.prepare("UPDATE connections SET products=?, skipped=?, granted=?, enc_token=?, iv=?, disconnected=0, found_json='{}', scan_at=NULL, "
        + "owner_made=?, consent_by=?, consent_at=?, google_sub=?, google_email=?, "
        + "pending = CASE WHEN ? = 1 THEN 1 WHEN google_sub IS NOT NULL AND google_sub != ? THEN 1 WHEN pending = 1 AND COALESCE((SELECT pending FROM "
        + "connections WHERE id = ? AND (google_sub IS NULL OR google_sub = ?)), 1) = 1 THEN 1 ELSE 0 END "
        + "WHERE id=? AND tenant_id=? AND enc_token=?" + both)
        .bind(P, S, keep, sealed.enc, sealed.iv, ownerMade, actor, at, gid.sub, gid.email, fresh ? 1 : 0, gid.sub, gone ? gone.id : "", gid.sub, id, t,
          into.enc_token, ...(gone ? [gone.id, gone.enc_token] : [])),
      ...(gone ? [db.prepare("DELETE FROM connections WHERE id = ? AND tenant_id = ? AND enc_token = ? AND EXISTS "
        + "(SELECT 1 FROM connections WHERE id = ? AND enc_token = ?)").bind(gone.id, t, gone.enc_token, id, sealed.enc)] : []),
      db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,?,?,? WHERE EXISTS "
        + "(SELECT 1 FROM connections WHERE id = ? AND enc_token = ?)").bind(at, actor, t, "connect", detail, id, sealed.enc),
    ]);
    if (!r[0].meta.changes) return { err: "state" };
  } else {
    // a line of this Gmail that landed during the exchange (another tab's consent) → nothing saved; the retry updates it.
    // D28: a new line waits for its "Haan, jodo" (pending): nothing is used from it until then
    const r = await db.batch([
      db.prepare("INSERT INTO connections (id, tenant_id, products, skipped, granted, enc_token, iv, disconnected, found_json, owner_made, "
        + "created_at, consent_by, consent_at, google_sub, google_email, pending) SELECT ?,?,?,?,?,?,?,0,'{}',?,?,?,?,?,?,1 WHERE NOT EXISTS "
        + "(SELECT 1 FROM connections WHERE tenant_id = ? AND owner_made = ? AND google_sub = ?)")
        .bind(id, t, P, S, keep, sealed.enc, sealed.iv, ownerMade, at, actor, at, gid.sub, gid.email, t, ownerMade, gid.sub),
      db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,?,?,? WHERE EXISTS "
        + "(SELECT 1 FROM connections WHERE id = ? AND enc_token = ?)").bind(at, actor, t, "connect", detail, id, sealed.enc),
    ]);
    if (!r[0].meta.changes) return { err: "state" };
  }
  return { id };
}

/**
 * D33 / D34: a refresh token Darpan's Connect got (same OAuth client) becomes the owner line of its Gmail in company `t`
 * (the root unless Darpan named one), as the owner's own Connect there would (link.js; `cx`: {env, db, url}). Google is asked once, with no scope: its answer names
 * every granted scope and the Google account. The products are the registry ones it fully grants; a live line that already
 * holds them keeps its own token (nothing written). D35 `confirm` (the owner's Connect in Darpan): that line, new or already
 * waiting, gets its "Haan" too (confirmLine; no root list → it still waits). → {result: new | updated | same | none, pending}, else an ApiError.
 */
export async function importLine(cx, t, gmail, rt, confirm = false) {
  const r = await refresh(cx.env, rt, ALL_SCOPES);
  if (r.dead) throw new ApiError(409, "dead");
  if (r.err) throw r.err === "google" ? new ApiError(503, "google") : new ApiError(409, r.err);
  const gid = await connectIdentity(r.idToken, cx.env);
  if (!gid) throw new ApiError(409, "identity");
  if (gid.email !== gmail) throw new ApiError(409, "gmail");
  const granted = new Set(r.scope.split(" ").filter(Boolean));
  const ticked = Object.keys(REG.connect).filter((p) => scopesOf(p).length && scopesOf(p).every((s) => granted.has(s)));
  if (!ticked.length) return { result: "none", pending: false };
  const cur = await cx.db.prepare("SELECT * FROM connections WHERE tenant_id = ? AND owner_made = 1 AND google_sub = ? ORDER BY created_at, id LIMIT 1")
    .bind(t, gid.sub).first();
  // a live line keeps its own token when it already holds all this, or when the token is narrower (e.g. an older Darpan
  // login without AdMob: never a downgrade of its products)
  const same = cur && !cur.disconnected && ((!needsUpdate(cur).length && ticked.every((p) => parse(cur.products, []).includes(p)))
    || !scopeUnion(parse(cur.products, [])).every((s) => granted.has(s)));
  let id = cur && cur.id, result = "same";
  if (!same) {
    const k = await keepConsent({ ...cx, partner: false }, t, null, ticked, rt, gid, granted);
    if (k.err) throw new ApiError(409, k.err);
    [id, result] = [k.id, cur ? "updated" : "new"];
  }
  const now = await cx.db.prepare("SELECT * FROM connections WHERE id = ?").bind(id).first();
  let pending = !!(now && now.pending);
  // D35: only while the line still holds this Google account (a Reconnect meanwhile → it waits)
  if (pending && confirm && (await buildAccounts(cx.env, cx.url))) pending = !(await confirmLine({ ...cx, partner: false }, now, [" AND google_sub = ?", [gid.sub]]));
  return { result, pending };
}

async function hList(c) {
  const rowId = c.url.searchParams.get("row");
  if (rowId === null) return json(200, await listOut(c, await tenantOf(c)));
  const r = await rowOf(c, rowId, "row");
  const conns = view(c, [r], null, await ownerAds(c, r.tenant_id, [r])).connections;
  await markPending(c, r.tenant_id, conns);
  return json(200, { ok: true, tenant: r.tenant_id, connections: conns });
}

/**
 * D15 / D27b: what a claim by company `tenant` does with each AdMob account id — this (already its own) · root (in the root
 * build) · other (another company holds it) · away (the owner took it from this company: it stays away) · hold (the company
 * holds a root-build account, its run gate "root": the owner sorts it out by hand, nothing more joins on its own) · join.
 * null: nothing joins at all — the root company (its build is not the partner job's) or no root list (fails closed).
 */
async function claimPlan(cx, tenant, ids) {
  const root = await buildAccounts(cx.env, cx.url);
  if (!root) return null;
  const [mine, held, before] = (await cx.db.batch([
    cx.db.prepare("SELECT account_id FROM tenant_accounts WHERE tenant_id = ?").bind(tenant),
    cx.db.prepare("SELECT account_id FROM tenant_accounts WHERE account_id IN (SELECT value FROM json_each(?))").bind(JSON.stringify(ids)),
    // an account this tenant joined before (auto, or the owner's own list) and no longer holds was taken away by the owner
    cx.db.prepare("SELECT detail FROM audit_log WHERE action IN ('accounts_auto', 'accounts_set') AND tenant_id = ?").bind(tenant),
  ])).map((x) => x.results);
  const own = new Set(mine.map((x) => x.account_id)), taken = new Set(held.map((x) => x.account_id));
  if (baseOf(root, tenant, own) === "") return null;
  const away = new Set(before.flatMap((r) => list(parse(r.detail, {}).accounts))), hold = [...own].some((a) => root.includes(a));
  return Object.fromEntries(ids.map((a) => [a, own.has(a) ? "this" : root.includes(a) ? "root" : taken.has(a) ? "other"
    : away.has(a) ? "away" : hold ? "hold" : "join"]));
}

/**
 * D15: the AdMob accounts a partner's Connect read become that partner's (no owner step) — its own line and (D27b) the
 * owner's line of that partner alike: every "join" of claimPlan; first come keeps it. (D28) Only a confirmed line's: one
 * waiting for its "Haan" joins nothing (its Haan claims), checked in the same transaction, so a Haan or Nahi given meanwhile
 * always wins. No root list = nothing this time (the next due scan tries again).
 */
async function claimAccounts(c, row, entry, at) {
  const ids = [...new Set(list(entry.accounts).filter((a) => a && !a.err && PUB_RE.test(a.id || "")).map((a) => a.id))];
  const plan = ids.length ? await claimPlan(c, row.tenant_id, ids) : null;
  const add = JSON.stringify(plan ? ids.filter((a) => plan[a] === "join").sort() : []);
  if (add === "[]") return;
  // no company holds it, and the line is (still) there and confirmed
  const free = "FROM json_each(?) WHERE value NOT IN (SELECT account_id FROM tenant_accounts) AND EXISTS (SELECT 1 FROM connections WHERE id = ? AND pending = 0)";
  // one transaction: the audit row names exactly the accounts the insert takes (none free → no row)
  const w = await c.db.batch([
    c.db.prepare(`INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?, ?, ?, 'accounts_auto', json_object('row', ?, 'accounts', json_group_array(value)) ${free} HAVING count(*) > 0`)
      .bind(at, c.who.email, row.tenant_id, row.id, add, row.id),
    c.db.prepare(`INSERT OR IGNORE INTO tenant_accounts (tenant_id, account_id) SELECT ?, value ${free}`).bind(row.tenant_id, add, row.id),
  ]);
  // the tenant list (30 s cache) has the join at once: the partner job's tenants call comes right after its re-scan
  if (w[1].meta.changes) clearCaches();
}

/**
 * D17b: the apps an AdMob scan listed for the accounts this company holds (a partner company: the root's build is not the
 * partner job's). Only an account whose apps list is whole: an app missing from a cut or failed one is not new (another
 * account cut in the same scan — its ad units, the budget — does not stop the rest). An account's first
 * listing, and every listing while the company has no data yet (its lock), keep its apps as they are ('ok'); an app first
 * listed after that is 🆕 ('new'): its build hides it until a partner admin of the company or the owner ticks it. Each
 * listed account also gets its own row (app_id = the account id), so an empty first listing counts as one.
 */
async function noteApps(cx, row, entry, at) {
  const root = await buildAccounts(cx.env, cx.url);
  if (!root) return;
  const held = new Set((await cx.db.prepare("SELECT account_id FROM tenant_accounts WHERE tenant_id = ?").bind(row.tenant_id).all()).results
    .map((x) => x.account_id));
  if (baseOf(root, row.tenant_id, held) === "") return;
  // shortcut: an account with more than APPS_KEPT apps (its list cut) is not tracked — its new apps come without a tick; upgrade: page the apps list
  const accts = list(entry.accounts).filter((a) => a && !a.err && !a.cut && held.has(a.id) && Array.isArray(a.apps));
  if (!accts.length) return;
  const { locked } = await lockedOf(cx.env, cx.url, row.tenant_id, held);
  const seen = new Set((await cx.db.prepare("SELECT DISTINCT account_id FROM tenant_apps WHERE tenant_id = ?").bind(row.tenant_id).all()).results
    .map((x) => x.account_id));
  const rows = [];
  for (const a of accts) {
    const state = locked || !seen.has(a.id) ? "ok" : "new";
    rows.push({ app: a.id, acct: a.id, name: "", state: "ok" });
    for (const x of a.apps) {
      const m = x && typeof x.id === "string" ? APP_RE.exec(x.id) : null;
      if (m && "pub-" + m[1] === a.id) rows.push({ app: x.id, acct: a.id, name: String(x.name || "").replace(CTRL_G, "").trim().slice(0, 80) || x.id, state });
    }
  }
  // one statement (a batch statement each would count against the Worker's D1 query limit, ~300 apps an account); (D28) only
  // from a line that is there and confirmed (one waiting for its "Haan" notes nothing: its Haan does)
  await cx.db.prepare("INSERT OR IGNORE INTO tenant_apps (tenant_id, app_id, account_id, name, state, found_at) SELECT ?, json_extract(value, '$.app'), "
    + "json_extract(value, '$.acct'), json_extract(value, '$.name'), json_extract(value, '$.state'), ? FROM json_each(?) "
    + "WHERE EXISTS (SELECT 1 FROM connections WHERE id = ? AND pending = 0)").bind(row.tenant_id, at, JSON.stringify(rows), row.id).run();
}

/**
 * D17b: POST tick {app} — a 🆕 app of this company goes on its dashboard from the next build: the partner admin (its own
 * host) or the owner (?tenant=). An app of a decided account (its Settings selection saved) joins that selection first,
 * in the company's Settings file: a failed commit ticks nothing, and a retry adds nothing twice. Not this company's → 404.
 */
async function hTick(c) {
  const t = await tenantOf(c);
  const app = c.body.app;
  if (typeof app !== "string" || !APP_RE.test(app)) throw bad("app");
  const r = await c.db.prepare("SELECT account_id, state FROM tenant_apps WHERE tenant_id = ? AND app_id = ?").bind(t, app).first();
  if (!r) throw notFound();
  if (r.state !== "new") return json(200, { ok: true, ticked: 0 });
  const at = new Date().toISOString(), who = c.who.email;
  const sha = await selectApp({ ...githubConfig(c.env), dir: "t/" + t + "/config" }, r.account_id, app, `selected_apps — new app ticked by ${who} via dashboard`);
  const w = await c.db.batch([
    c.db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,?,'app_tick',? WHERE EXISTS "
      + "(SELECT 1 FROM tenant_apps WHERE tenant_id = ? AND app_id = ? AND state = 'new')")
      .bind(at, who, t, JSON.stringify({ app, account: r.account_id, ...(sha ? { commit: sha } : {}) }), t, app),
    c.db.prepare("UPDATE tenant_apps SET state = 'ok', ticked_by = ?, ticked_at = ? WHERE tenant_id = ? AND app_id = ? AND state = 'new'")
      .bind(who, at, t, app),
  ]);
  return json(200, { ok: true, ticked: w[1].meta.changes ? 1 : 0 });
}

async function hScan(c) {
  const { env, body } = c;
  const row = await rowOf(c, body.id, "id");
  const p = body.product;
  if (!own(p) || !discovers(p) || !parse(row.products, []).includes(p) || hidden(c, p)) throw bad("product");
  needConfig(env);
  // the API quota is the project's, shared with the live runner: a scan the page would not send is refused (LD3a)
  if (!dueOf(row, p, entryOf(parse(row.found_json, {}), p), Date.now())) throw new ApiError(409, "not_due");
  await scanItem(c, row, p, c.who.email);
  return json(200, await listOut(c, row.tenant_id, row.id));
}

/**
 * D17: the partner job's hourly look (POST /api/runner/rescan, before its tenants list): every due item of every live row
 * of a partner company — what a page load there would scan — oldest look first, one at a time, at most RESCAN_MAX item
 * scans or RESCAN_MS per call; the rest wait for the next call. Never the root company's rows (its build is not the
 * partner job's). No root list → nothing (fails closed, as a D15 claim does). One item's failure never stops the rest.
 */
export async function rescanDue(env, url, ctx) {
  needConfig(env);
  const db = await dbReady(env);
  if (!(await buildAccounts(env, url))) throw new ApiError(503, "root_unavailable");   // without it every company would look a partner
  const partners = new Set((await tenantBases(env, url)).filter((t) => t.base).map((t) => t.id));
  // the partner page's rule (hidden): a product whose section the owner turned off for that company is never scanned
  const off = new Set((await db.prepare("SELECT tenant_id, section FROM section_off").all()).results.map((x) => x.tenant_id + "|" + x.section));
  const shown = (t, p) => typeof REG.connect[p].section !== "string" || !off.has(t + "|" + REG.connect[p].section);
  const due = [], now = Date.now();
  // D28c: a line waiting for its "Haan" is read again too (its box stays fresh, and D26 knows every company's apps); nothing
  // joins from it before the Haan — claimAccounts and noteApps write only for a confirmed line (their SQL)
  for (const r of (await db.prepare("SELECT * FROM connections WHERE disconnected = 0").all()).results) {
    if (!partners.has(r.tenant_id)) continue;
    const found = parse(r.found_json, {});
    for (const p of inReg(parse(r.products, [])).filter((x) => discovers(x) && shown(r.tenant_id, x))) {
      const e = entryOf(found, p);
      if (dueOf(r, p, e, now)) due.push({ id: r.id, p, at: e ? Date.parse(e.at) || 0 : -1 });   // never looked at → first
    }
  }
  due.sort((a, b) => a.at - b.at || cmp(a.id, b.id) || cmp(a.p, b.p));
  const t0 = Date.now(), cx = { env, db, url, ctx };
  let tried = 0, done = 0, failed = 0;
  for (const d of due) {
    if (tried >= LIMITS.RESCAN_MAX || Date.now() - t0 >= LIMITS.RESCAN_MS) break;
    tried++;
    try {
      // read again: an earlier item of the same row changed its found_json (a claim is tied to the row as read)
      const r = await db.prepare("SELECT * FROM connections WHERE id = ? AND disconnected = 0").bind(d.id).first();
      if (r && parse(r.products, []).includes(d.p) && dueOf(r, d.p, entryOf(parse(r.found_json, {}), d.p), Date.now())
        && (await scanItem(cx, r, d.p, RESCAN_ACTOR))) done++;
    } catch (e) {
      failed++;
      console.error("connect: rescan", errType(e));
    }
  }
  return { due: due.length, done, failed, left: due.length - tried };
}

/**
 * One product scan of one row (the page's scan route and the partner job's re-scan): claim → refresh → read → save →
 * D15 claim, whose audit actor is `actor`. `cx` = {env, db, url, ctx?}. false: not claimed (another scan holds the row,
 * or it changed since it was read).
 */
async function scanItem(cx, row, p, actor) {
  const { env, db } = cx;
  const nowMs = Date.now(), at = new Date(nowMs).toISOString();
  // one scan of a row at a time, tied to the row as read (a scan that read it before another scan's claim, end write or
  // token-dead write never claims, so the caller's due check cannot be raced); a killed scan simply lists as "stopped"
  const claim = await db.prepare(SET_ENTRY + "? WHERE id = ? AND enc_token = ? AND found_json = ? AND disconnected = 0 AND (scan_at IS NULL OR scan_at < ?)")
    .bind(p, JSON.stringify({ at, error: "stopped" }), nowMs, row.id, row.enc_token, row.found_json, nowMs - LIMITS.CLAIM_MS).run();
  if (!claim.meta.changes) return false;
  // token dead: the found_json read goes back (the claim's "stopped" never lists under the Disconnected line)
  const dead = () => db.prepare("UPDATE connections SET disconnected = 1, scan_at = NULL, found_json = ? WHERE id = ? AND enc_token = ? AND scan_at = ?")
    .bind(row.found_json, row.id, row.enc_token, nowMs).run();
  const work = (async () => {
    let rt;
    try {
      rt = await openToken(env, `cn1|${row.tenant_id}|${row.id}`, row.enc_token, row.iv);
    } catch {
      return dead();   // key changed, row damaged or copied: Reconnect
    }
    const r = await refresh(env, rt, refreshScopes(row, p));
    if (r.dead) return dead();
    const entry = r.err ? { at, error: r.err, truncated: false, [p === "ads" ? "customers" : "accounts"]: [] } : await DISCOVERY[p](r.token, { left: (p === "ga4" ? LIMITS.GA4_FETCHES : LIMITS.FETCHES) - 1 }, at);
    const w = await db.prepare(SET_ENTRY + "NULL WHERE id = ? AND enc_token = ? AND scan_at = ?")
      .bind(p, JSON.stringify(entry), row.id, row.enc_token, nowMs).run();
    // the scan is saved either way; a failed claim is logged and the next due scan tries again
    if (p === "admob" && !entry.error && w.meta.changes) {
      await claimAccounts({ ...cx, who: { email: actor } }, row, entry, at).catch((e) => console.error("connect: claim", errType(e)));
    }
    // D17b: after the claim (an account it just took is the company's now); the owner's line lists the company's apps too
    if (p === "admob" && !entry.error && w.meta.changes) await noteApps(cx, row, entry, at).catch((e) => console.error("connect: apps", errType(e)));
  })();
  // a closed tab (or a dropped job call) does not stop the scan whose fetches already went out (LD3b); a direct call has no ctx
  if (cx.ctx && typeof cx.ctx.waitUntil === "function") cx.ctx.waitUntil(work);
  await work;
  return true;
}

async function hDelete(c) {
  const { db } = c;
  const row = await rowOf(c, c.body.id, "id");
  // no call to Google: a revoke would remove the account's whole grant to the client, live runner tokens included
  // D28: the box's "Nahi" (pending: true) removes the line only while it still waits, with the Gmail the box showed
  const [seen, args] = shown(c);
  const cond = "id = ? AND tenant_id = ?" + (c.partner ? " AND owner_made = 0" : "") + (c.body.pending === true ? " AND pending = 1" : "") + seen;
  const r = await db.batch([
    db.prepare(`INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,?,?,? WHERE EXISTS (SELECT 1 FROM connections WHERE ${cond})`)
      .bind(new Date().toISOString(), c.who.email, row.tenant_id, "disconnect", JSON.stringify({ row: row.id, ...(row.pending ? { pending: 1 } : {}) }), row.id, row.tenant_id, ...args),
    db.prepare(`DELETE FROM connections WHERE ${cond}`).bind(row.id, row.tenant_id, ...args),
  ]);
  return json(200, { ok: true, deleted: r[1].meta.changes ? 1 : 0, ...(await listOut(c, row.tenant_id)) });
}

/**
 * D28: POST confirm {id, gmail?} (gmail: the line's Gmail as its box showed it — another one now: nothing) — "✅ Haan, jodo" on a line waiting for it, by whoever may Disconnect it (the owner any line, a
 * partner_admin its own): confirmLine. A confirmed line changes nothing. No root list → nothing changes (503): its claim could not run.
 */
async function hConfirm(c) {
  const row = await rowOf(c, c.body.id, "id");
  let done = 0;
  if (row.pending) {
    if (!(await buildAccounts(c.env, c.url))) throw new ApiError(503, "root_unavailable");
    done = await confirmLine(c, row, shown(c));   // the Haan holds for the Gmail the box showed (a Reconnect meanwhile → nothing; the page repaints the line)
  }
  return json(200, { ok: true, confirmed: done, ...(await listOut(c, row.tenant_id)) });
}

/**
 * D28 (D35: Darpan's owner Connect too): the "Haan" of waiting line `row` while `seen` ([extra SQL, args]) still holds — from now
 * on the line is used, and its AdMob accounts join as a D15 / D27b claim of its scan as saved (a scan still running claims when
 * it saves). Audit 'connect_confirm' by c.who. → 1 confirmed, else 0. The caller checks the root list first.
 */
async function confirmLine(c, row, [seen, args]) {
  const { db } = c;
  const at = new Date().toISOString(), cond = "id = ? AND tenant_id = ? AND pending = 1" + (c.partner ? " AND owner_made = 0" : "") + seen;
  const r = await db.batch([
    db.prepare(`INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,?,?,? WHERE EXISTS (SELECT 1 FROM connections WHERE ${cond})`)
      .bind(at, c.who.email, row.tenant_id, "connect_confirm", JSON.stringify({ row: row.id }), row.id, row.tenant_id, ...args),
    db.prepare(`UPDATE connections SET pending = 0 WHERE ${cond}`).bind(row.id, row.tenant_id, ...args),
  ]);
  const done = r[1].meta.changes ? 1 : 0;
  // the Haan is written: a failed read or claim after it never makes it look failed (the line's next due scan claims)
  if (done) await (async () => {
    const cur = await db.prepare("SELECT * FROM connections WHERE id = ?").bind(row.id).first();
    const en = cur && parse(cur.products, []).includes("admob") ? entryOf(parse(cur.found_json, {}), "admob") : null;
    if (en && !en.error) {
      await claimAccounts(c, cur, en, at).catch((e) => console.error("connect: claim", errType(e)));
      await noteApps(c, cur, en, at).catch((e) => console.error("connect: apps", errType(e)));
    }
  })().catch((e) => console.error("connect: confirm", errType(e)));
  return done;
}

/** D28: the Gmail a box showed (`gmail`: an address, or null for a line with none — the list's `gmail`) as extra SQL; not sent → none. */
function shown(c) {
  const g = c.body.gmail;
  if (g === undefined) return ["", []];
  if (g !== null && (typeof g !== "string" || g.length > 320)) throw bad("gmail");
  return [" AND NULLIF(google_email, '') IS ?", [g]];
}

const HANDLERS = { start: hStart, callback: hCallback, list: hList, scan: hScan, delete: hDelete, tick: hTick, confirm: hConfirm };

/** /api/connect/{start,callback,list} GET · {scan,delete,tick,confirm} POST — the owner (owner host) or a partner_admin (its host). */
export async function connectApi(request, env, url, rc, ctx) {
  if (rc.site.mode === "legacy") throw notFound();   // before any D1 or env read
  const name = url.pathname.slice(PREFIX.length);
  if (!Object.hasOwn(ROUTES, name)) throw notFound();
  if (request.method !== ROUTES[name]) throw new ApiError(405, "method_not_allowed", { allow: ROUTES[name] });
  const who = await identify(request, env, rc);
  const partner = rc.site.mode === "partner";
  if (partner ? who.role !== "partner_admin" : !who.admin) throw new ApiError(403, "forbidden");
  const body = ROUTES[name] === "POST" ? await readJsonBody(request, url) : null;
  const db = await dbReady(env);
  return HANDLERS[name]({ request, env, url, rc, who, body, db, partner, ctx });
}
