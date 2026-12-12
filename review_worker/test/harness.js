// Shared test setup: fake D1 + fake ASSETS (index.json and day docs) + signed tokens + request helpers.
// All data is synthetic (fake keys, "Demo …" names, example.test emails).

import { gzipSync, gunzipSync } from "node:zlib";
import worker, { _resetForTests } from "../src/index.js";
import { FakeD1 } from "./fake_d1.js";
import { makeKey, jwksOf, signJwt, claims, OWNER, TEAMMATE, TEAM, AUD } from "./jwt.js";
import { ensureSchema } from "../src/db.js";
import { GOOGLE } from "../src/google.js";
import { _setJwksForTests } from "../src/auth.js";
import { REG } from "../src/sections.js";
import { API, CONNECT_COOKIE, sealToken } from "../src/connect.js";
import { RUNNER } from "../src/runner.js";
import { CODE_FILES, CF_API } from "../src/tenant.js";

export { OWNER, TEAMMATE, TEAM, AUD };
export const TEAM2 = "team2@example.test";

export const K = {
  a: "a1a1a1a1a1a1", b: "b2b2b2b2b2b2", c: "c3c3c3c3c3c3", d: "d4d4d4d4d4d4", e: "e5e5e5e5e5e5",
};
export const D0 = "2026-10-01";   // an older snapshot day
export const D1 = "2026-10-02";   // the open day (default index)
export const D2 = "2026-10-03";
export const ORIGIN = "http://localhost";

export const LABEL = (k) => `Demo ${k.slice(0, 2).toUpperCase()} Photo · Acme Games`;

/** Synthetic day doc: only the fields the Worker reads (day, apps[].key/name/acct). */
export function makeDoc(day, keys) {
  return { v: 1, day, apps: keys.map((k) => ({ key: k, name: `Demo ${k.slice(0, 2).toUpperCase()} Photo`, acct: "Acme Games" })) };
}

export const DAY_APPS = {
  [D0]: [K.a, K.b, K.c, K.e],
  [D1]: [K.a, K.b, K.c, K.d],
  [D2]: [K.a, K.b, K.c, K.d],
};

export function makeIndex(openDay = D1, over = {}) {
  const days = Object.keys(DAY_APPS).filter((d) => d <= openDay).sort();
  return {
    v: 1, go_live: days[0] || null, today_ist: openDay, open_day: openDay, pending_today: false, retry: false,
    ready_ist: "09:00", next_snapshot: null,
    days: days.map((d) => ({ d, apps: DAY_APPS[d].length, top: 1, small: 1, file: `review/days/${d}.json.gz` })),
    open_apps: Object.fromEntries(DAY_APPS[openDay].map((k) => [k, LABEL(k)])),
    ...over,
  };
}

/** The static files the fake ASSETS binding serves. `gzip:false` serves day docs as plain JSON bytes. */
export function siteFiles({ index = makeIndex(), gzip = true } = {}) {
  const files = { "/index.html": "<!doctype html><title>dash</title>" };
  if (index !== null) files["/review/index.json"] = typeof index === "string" ? index : JSON.stringify(index);
  for (const d of Object.keys(DAY_APPS)) {
    const raw = JSON.stringify(makeDoc(d, DAY_APPS[d]));
    files[`/review/days/${d}.json.gz`] = gzip ? gzipSync(raw) : raw;
  }
  return files;
}

export function makeAssets(files) {
  const calls = [];
  return {
    calls,
    files,
    async fetch(input) {
      const u = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
      calls.push(u.pathname);
      const body = files[u.pathname === "/" ? "/index.html" : u.pathname];   // like the real binding: / is the index page
      if (body === undefined) return new Response("Not found", { status: 404 });
      return new Response(body, { status: 200 });
    },
  };
}

let KEY = null;
export async function testKey() {
  if (!KEY) KEY = await makeKey("kid-test-a");
  return KEY;
}

/** Every response the helpers saw (to assert "no Access-Control-* header anywhere"). */
export const SEEN = [];

/**
 * A fresh isolate (caches reset), a fresh D1 and helpers.
 * @param {{index?: object|null|string, gzip?: boolean, env?: object, files?: object}} o
 */
export async function setup(o = {}) {
  _resetForTests();
  _setJwksForTests(null);   // off unless setupPartner (auth tests fetch the team JWKS themselves)
  const key = await testKey();
  const db = new FakeD1();
  const assets = makeAssets(o.files || siteFiles({ index: o.index === undefined ? makeIndex() : o.index, gzip: o.gzip !== false }));
  const env = {
    REVIEW_DB: db, ASSETS: assets, ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD, ADMIN_EMAILS: OWNER,
    ACCESS_JWKS_JSON: JSON.stringify(jwksOf(key)), ...(o.env || {}),
  };
  const tokens = {
    owner: await signJwt(key, claims(OWNER)),
    team: await signJwt(key, claims(TEAMMATE)),
    team2: await signJwt(key, claims(TEAM2)),
  };

  async function send(method, path, opt = {}) {
    const h = new Headers(opt.headers || {});
    if (opt.cookie) h.set("Cookie", opt.cookie);
    if (opt.accept) h.set("Accept", opt.accept);
    // a partner host's Access login (CF_Authorization of its own app) is the only Access JWT of that request, as on the real host
    const token = "token" in opt ? opt.token : /(?:^|;\s*)CF_Authorization=/.test(opt.cookie || "") ? null : tokens.team;
    if (token) h.set("Cf-Access-Jwt-Assertion", token);
    let body;
    if (opt.body !== undefined) {
      body = opt.raw ? opt.body : JSON.stringify(opt.body);
      const ct = "ct" in opt ? opt.ct : "application/json";
      if (ct) h.set("Content-Type", ct);
      const origin = "origin" in opt ? opt.origin : ORIGIN;
      if (origin) h.set("Origin", origin);
    }
    return worker.fetch(new Request((opt.base || ORIGIN) + path, { method, headers: h, body }), env, opt.ctx || {});
  }

  async function call(method, path, opt = {}) {
    const res = await send(method, path, opt);
    const text = await res.text();
    let json = null;
    try {
      json = JSON.parse(text);
    } catch {
      json = null;
    }
    const out = { status: res.status, headers: res.headers, json, text };
    SEEN.push(out);
    return out;
  }

  /** Like call, but the body as bytes (assets): {status, headers, bytes}. */
  async function raw(method, path, opt = {}) {
    const res = await send(method, path, opt);
    const out = { status: res.status, headers: res.headers, bytes: new Uint8Array(await res.arrayBuffer()), json: null, text: "" };
    SEEN.push(out);
    return out;
  }

  const get = (path, opt) => call("GET", "/api/review/" + path, opt);
  const post = (path, body, opt = {}) => call("POST", "/api/review/" + path, { ...opt, body });
  const act = (body, opt) => post("action", { d: D1, ...body }, opt);
  const decide = (body, opt = {}) => post("decide", body, { token: tokens.owner, ...opt });
  const day = async (d = D1, opt) => (await get(`day?d=${d}`, opt)).json;

  /** Swap the served index (e.g. the next day opens) and drop the isolate caches, keeping D1 data. */
  function setIndex(index) {
    if (index === null) delete assets.files["/review/index.json"];
    else assets.files["/review/index.json"] = typeof index === "string" ? index : JSON.stringify(index);
    _resetForTests();
  }

  /** A new isolate: JWKS / schema / index / doc caches dropped (D1 data kept). */
  const resetCaches = () => _resetForTests();

  return { db, env, assets, key, tokens, call, raw, get, post, act, decide, day, setIndex, resetCaches };
}

// ── multi-publisher (partner hosts) ─────────────────────────────────────────────────────────────

export const PARTNER_ENV = {
  OWNER_HOSTS: "localhost,owner.example.test", GOOGLE_SIGNIN_CLIENT_ID: "cid-test", GOOGLE_SIGNIN_CLIENT_SECRET: "sec-test",
  SESSION_KEY: "k".repeat(32),
};
export const TENANTS = [
  { id: "alpha", name: "Alpha Demo", host: "alpha.example.test" },
  { id: "beta", name: "Beta Demo", host: "beta.example.test" },
];
/** The AdMob accounts of the synthetic build (/_accounts.json); both test tenants own all of them unless a test says otherwise. */
// (built at run time: the privacy scan of repo.test.js rejects any pub-<10 digits> literal in the repo)
export const pub = (digit) => "pub-" + String(digit).repeat(10);
export const ACCOUNTS = [pub(1), pub(2)];
export const HOST = { alpha: "https://alpha.example.test", beta: "https://beta.example.test", owner: "https://owner.example.test" };

/** D19: the synthetic Access audience tag of a tenant's own Access app (seedTenants stores it, partnerCookie signs with it). */
export const audOf = (id) => "aud-" + id + "-0000000000000000";

export async function seedTenants(db, rows = TENANTS) {
  await ensureSchema(db);
  for (const r of rows) {
    await db.prepare("INSERT INTO tenants (id, name, host, created_at) VALUES (?,?,?,?)").bind(r.id, r.name, r.host, "2026-10-01T00:00:00Z").run();
    for (const a of r.accounts || ACCOUNTS) await db.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES (?,?)").bind(r.id, a).run();
    // D19: every test tenant is behind its own (fake) Access app unless the row says access: false
    if (r.access !== false) {
      await db.prepare("INSERT INTO tenant_access (tenant_id, host, app_id, policy_id, aud, made_at, synced_at) VALUES (?,?,?,?,?,?,?)")
        .bind(r.id, r.host, "app-" + r.id, "pol-" + r.id, audOf(r.id), "2026-10-01T00:00:00Z", "2026-10-01T00:00:00Z").run();
    }
  }
}

export async function seedUser(db, { email, role, tenants = [], disabled = false }) {
  await ensureSchema(db);
  await db.prepare("INSERT INTO users (email, role, disabled, created_at, created_by) VALUES (?,?,?,?,?)").bind(email, role, disabled ? 1 : 0, "2026-10-01T00:00:00Z", OWNER).run();
  for (const id of tenants) await db.prepare("INSERT INTO user_tenants (email, tenant_id) VALUES (?,?)").bind(email, id).run();
}

/** Switch sections OFF for a tenant (rows only; the caller drops the isolate caches with resetCaches()). */
export async function seedOff(db, tenant, ...sections) {
  await ensureSchema(db);
  for (const id of sections) await db.prepare("INSERT OR REPLACE INTO section_off (tenant_id, section, set_by, set_at) VALUES (?,?,?,?)").bind(tenant, id, OWNER, "2026-10-01T00:00:00Z").run();
}

/**
 * D19: the Cookie header value of a partner host's Access login — the CF_Authorization JWT of `tenant`'s own Access app
 * (valid 1 h unless `exp`; `over` changes claims). `env` / `host` are kept for the old call shape and not used.
 */
export async function partnerCookie(env, { email, tenant, exp, over = {} }) {
  const c = claims(email, { aud: [audOf(tenant)], ...(exp ? { exp } : {}), ...over });
  return `CF_Authorization=${await signJwt(await testKey(), c)}`;
}

const MK = (id) => "MK_" + id.toUpperCase();

/** The whole synthetic dashboard: every shared key holds MK_SHARED, every section key holds its MK_<ID>. */
export function partnerDashboard() {
  const d = {};
  for (const k of REG.shared.keys) d[k] = "MK_SHARED";
  for (const s of REG.sections) for (const k of s.keys) d[k] = MK(s.id);
  return d;
}

/**
 * Fake ASSETS files of a split site, all marked: the owner's full dashboard.json.gz (every marker), the partner core
 * sec/_core.json.gz (shared only), _accounts.json, and one file per section file / prefix / sec part.
 */
export function partnerSite() {
  const gz = (v) => gzipSync(typeof v === "string" ? v : JSON.stringify(v));
  const files = siteFiles();
  files["/review/index.json"] = JSON.stringify({ ...makeIndex(), mk: MK("review") });
  for (const d of Object.keys(DAY_APPS)) files[`/review/days/${d}.json.gz`] = gz({ ...makeDoc(d, DAY_APPS[d]), mk: MK("review") });
  const shared = Object.fromEntries(REG.shared.keys.map((k) => [k, "MK_SHARED"]));
  for (const f of REG.shared.files) if (!files["/" + f]) files["/" + f] = f.endsWith(".gz") ? gz(`"MK_SHARED"`) : "MK_SHARED";
  for (const n of ["dashboard", "dashboard_new", "dashboard_old_0123456789ab"]) files[`/${n}.json.gz`] = gz(partnerDashboard());
  files["/sec/_core.json.gz"] = gz(shared);
  files["/_accounts.json"] = JSON.stringify(ACCOUNTS);
  for (const s of REG.sections) {
    if (s.keys.length) files[`/sec/${s.id}.json.gz`] = gz(Object.fromEntries(s.keys.map((k) => [k, MK(s.id)])));
    for (const f of s.files) files["/" + f] = f.endsWith(".gz") ? gz(`"${MK(s.id)}"`) : `"${MK(s.id)}"`;
    for (const p of s.prefixes) files[`/${p}a1a1a1a1a1a1.json.gz`] = gz(`"${MK(s.id)}"`);
  }
  return files;
}

/** setup() for the multi-publisher tests: owner host localhost + partner hosts alpha / beta, split site, tenants seeded. */
export async function setupPartner(o = {}) {
  const t = await setup({ files: partnerSite(), ...o, env: { ...PARTNER_ENV, ...(o.env || {}) } });
  _setJwksForTests(jwksOf(t.key));   // the partner hosts are not localhost: their Access JWTs use the team keys of the tests
  await seedTenants(t.db);
  return t;
}

let GKEY = null;
/** The fake Google id_token signing key (kid kid-google-test), served at GOOGLE.JWKS_URL by googleLogin and mockGoogle. */
export async function googleKey() {
  GKEY ||= await makeKey("kid-google-test");
  return GKEY;
}
// ── one-click connect (Phase 2): a strict Google mock + the synthetic test account ──────────────

let TOKN = 0;
/** An obviously fake token (never Google's refresh / access token shapes). */
export const fakeToken = (kind = "rt") => `${kind}-PLAIN-${(++TOKN).toString(36)}x${Math.random().toString(36).slice(2, 12)}`;
/** A synthetic AdMob app id (built at run time: the privacy scan rejects a pub-<10 digits> literal). */
export const appId = (n, acct = pub(1)) => "ca-app-" + acct + "~" + n;

/**
 * The synthetic test account, as Google API path → JSON. AdMob: 1 account, apps com.example.alpha + com.example.beta
 * (Android), 1 iOS app, 1 unlinked app, 5 ad units. GA4: 1 account; properties/1 = Android stream com.example.alpha + a
 * web stream + Firebase link projects/111; properties/2 = Android stream com.example.gamma, no link. Google Ads:
 * 1234500001 "Alpha Ads" (app campaigns com.example.alpha + "2:com.example.delta" + "2:com.example.alpha", the same app twice) and the manager 1234500002 "Alpha MCC"
 * with one child 1234500003 "Alpha Child" (com.example.epsilon); searchStream keys are `url|<table after FROM>`.
 * `props` replaces the GA4 properties; `mark` is appended to every name / package and switches the AdMob account to
 * pub(9) and the Ads ids to 98765000NN (never a repdigit: pub(d) would contain it); `adsChildren: n` = D1 lists only the
 * manager, with n children.
 */
export function fixture({ props = null, mark = "", adsChildren = 0 } = {}) {
  const acct = mark ? pub(9) : pub(1);
  const r = {};
  r[`${API.ADMOB}/accounts`] = { account: [{ name: "accounts/" + acct, publisherId: acct, currencyCode: "USD" }] };
  r[`${API.ADMOB}/accounts/${acct}/apps`] = { apps: [
    { appId: appId(1, acct), platform: "ANDROID", linkedAppInfo: { appStoreId: "com.example.alpha" + mark, displayName: "Alpha Studio" + mark } },
    { appId: appId(2, acct), platform: "ANDROID", linkedAppInfo: { appStoreId: "com.example.beta" + mark, displayName: "Beta Studio" + mark } },
    { appId: appId(3, acct), platform: "IOS", linkedAppInfo: { appStoreId: "100000003", displayName: "Alpha iOS" + mark } },
    { appId: appId(4, acct), platform: "ANDROID", manualAppInfo: { displayName: "Manual Demo" + mark } },
  ] };
  r[`${API.ADMOB}/accounts/${acct}/adUnits`] = { adUnits: [1, 2, 3, 4, 5].map((i) => ({ adUnitId: appId(1, acct) + "/" + i, displayName: "Unit " + i })) };
  const ps = props || [
    { id: 1, name: "Alpha App" + mark, streams: [{ id: 11, pkg: "com.example.alpha" + mark, app: "1:111:android:a1" }, { id: 12, web: true }], project: "projects/111" },
    { id: 2, name: "Gamma App" + mark, streams: [{ id: 21, pkg: "com.example.gamma" + mark, app: "1:222:android:c1" }], project: null },
  ];
  r[`${API.GA4}/accountSummaries`] = { accountSummaries: [{ name: "accountSummaries/1", account: "accounts/1", displayName: "Alpha Analytics" + mark,
    propertySummaries: ps.map((p) => ({ property: "properties/" + p.id, displayName: p.name })) }] };
  for (const p of ps) {
    r[`${API.GA4}/properties/${p.id}/dataStreams`] = { dataStreams: p.streams.map((x) => (x.web
      ? { name: `properties/${p.id}/dataStreams/${x.id}`, type: "WEB_DATA_STREAM", webStreamData: { defaultUri: "https://alpha.example.test" } }
      : { name: `properties/${p.id}/dataStreams/${x.id}`, type: "ANDROID_APP_DATA_STREAM", androidAppStreamData: { firebaseAppId: x.app, packageName: x.pkg } })) };
    r[`${API.GA4}/properties/${p.id}/firebaseLinks`] = { firebaseLinks: p.project ? [{ name: `properties/${p.id}/firebaseLinks/1`, project: p.project }] : [] };
  }
  const ads = (n) => (mark ? "98765" : "12345") + String(n).padStart(5, "0");
  const ss = (id, table) => `${API.ADS}/customers/${id}/googleAds:searchStream|${table}`;
  const cust = (id, name, manager) => [{ results: [{ customer: { resourceName: "customers/" + id, id, descriptiveName: name + mark, manager } }] }];
  const camp = (...pkgs) => [{ results: pkgs.map((p) => ({ campaign: { appCampaignSetting: { appId: p + mark, appStore: "GOOGLE_APP_STORE" } } })) }];
  const kids = adsChildren ? Array.from({ length: adsChildren }, (_, i) => [ads(1001 + i), "Child " + (i + 1), "com.example.c" + (i + 1)])
    : [[ads(3), "Alpha Child", "com.example.epsilon"]];
  r[`${API.ADS}/customers:listAccessibleCustomers`] = { resourceNames: (adsChildren ? [ads(2)] : [ads(1), ads(2)]).map((id) => "customers/" + id) };
  r[ss(ads(1), "customer")] = cust(ads(1), "Alpha Ads", false);
  r[ss(ads(1), "campaign")] = camp("com.example.alpha", "2:com.example.delta", "2:com.example.alpha");
  r[ss(ads(2), "customer")] = cust(ads(2), "Alpha MCC", true);
  r[ss(ads(2), "customer_client")] = [{ results: kids.map(([id, name]) => ({ customerClient: { resourceName: `customers/${ads(2)}/customerClients/${id}`, id, descriptiveName: name + mark, manager: false } })) }];
  for (const [id, , pkg] of kids) r[ss(id, "campaign")] = camp(pkg);
  return r;
}

/** fixture map → the `api` route of mockGoogle (query string ignored; an unknown path is unexpected). */
export const apiOf = (fx) => (url) => fx[url.split("?")[0]];

/** A GoogleAdsFailure error body (the googleads wire shape; `wrap` = the array form a searchStream error may carry). */
export const adsFailure = (status, category, value, { message = "", wrap = false } = {}) => {
  const b = { error: { code: status, status: status === 401 ? "UNAUTHENTICATED" : status === 429 ? "RESOURCE_EXHAUSTED" : "PERMISSION_DENIED", message,
    details: [{ "@type": "type.googleapis.com/google.ads.googleads.v24.errors.GoogleAdsFailure", errors: [{ errorCode: { [category]: value }, message }] }] } };
  return new Response(JSON.stringify(wrap ? [b] : b), { status, headers: { "content-type": "application/json" } });
};

/**
 * A STRICT fetch mock: answers GOOGLE.TOKEN_URL (by grant_type: routes.code / routes.refresh) and the AdMob / GA4 /
 * Google Ads API prefixes (routes.api(key, rec) → JSON value or Response; undefined = unexpected; key = the url, for a
 * searchStream `url|<table after FROM in its query>`). Anything else is recorded in `unexpected` and throws. Every Google
 * call is recorded as {url, method, headers, body, form, redirect}. `access: true` also answers the Access team JWKS
 * (counted in `access`, not in `calls`); Google's id_token JWKS is always answered (counted in `jwks`), and `gh` (a
 * GitHub OIDC key) answers the partner job's JWKS too. Defaults: the code grant mints a fake refresh + access token (both
 * kept in `minted`), grants `g.grant` and, with `g.ident` set, adds an id_token; the refresh grant mints an access token.
 */
let autoN = 0;   // the default Google accounts: new in every mock of the process (a test may make several)
export function mockGoogle(tc, routes = {}, { access = false, gh = null } = {}) {
  const g = { calls: [], unexpected: [], minted: [], access: 0, jwks: 0, grant: null, ident: null, auto: null, idTokens: [],
    routes: { api: apiOf(fixture()), ...routes } };
  const mint = (kind) => { const v = fakeToken(kind); g.minted.push(v); return v; };
  // D17: every code exchange also sends an id_token (kept in idTokens) of a Google account: g.ident = {sub, email, …claims}
  // when a test sets one (false: none sent), else g.auto (connectFlow: a Reconnect's own Gmail), else a new account each time
  const idToken = async () => {
    const now = Math.floor(Date.now() / 1000), n = ++autoN;
    const who = g.ident || g.auto || { sub: "2000000000000000" + String(n).padStart(4, "0"), email: `auto.${n}@example.test` };
    const v = await signJwt(await googleKey(), { iss: GOOGLE.ISS[0], aud: PARTNER_ENV.GOOGLE_SIGNIN_CLIENT_ID, email_verified: true, iat: now, exp: now + 3600, ...who });
    g.idTokens.push(v);
    return v;
  };
  g.routes.code ||= async () => ({ access_token: mint("at"), refresh_token: mint("rt"), scope: g.grant ?? "", token_type: "Bearer", expires_in: 3599,
    ...(g.ident === false ? {} : { id_token: await idToken() }) });
  g.routes.refresh ||= () => ({ access_token: mint("at"), token_type: "Bearer", expires_in: 3599 });
  const certs = `https://${TEAM}/cdn-cgi/access/certs`;
  const asRes = (v) => (v instanceof Response ? v : Response.json(v));
  g.mock = tc.mock.method(globalThis, "fetch", async (input, init = {}) => {
    const url = String(input && input.url ? input.url : input);
    if (access && url === certs) {
      g.access += 1;
      return Response.json(jwksOf(await testKey()));
    }
    if (url === GOOGLE.JWKS_URL) {   // the id_token keys (counted, not in calls)
      g.jwks += 1;
      return Response.json(jwksOf(await googleKey()));
    }
    if (gh && url === GH_JWKS_URL) return Response.json(jwksOf(gh));   // `gh`: the partner job's OIDC key (runner routes)
    const body = typeof init.body === "string" ? init.body : null;
    const rec = { url, method: init.method || "GET", headers: Object.fromEntries(new Headers(init.headers || {})), body,
      form: body ? Object.fromEntries(new URLSearchParams(body)) : null, redirect: init.redirect };
    g.calls.push(rec);
    if (url === GOOGLE.TOKEN_URL) {
      const h = rec.form && (rec.form.grant_type === "authorization_code" ? g.routes.code : rec.form.grant_type === "refresh_token" ? g.routes.refresh : null);
      if (h) return asRes(await h(rec.form, rec));
    } else if ([API.ADMOB, API.GA4, API.ADS].some((p) => url.startsWith(p + "/"))) {
      const from = url.endsWith(":searchStream") ? / FROM (\w+)/.exec(JSON.parse(body || "{}").query || "") : null;
      const v = g.routes.api ? await g.routes.api(from ? url + "|" + from[1] : url, rec) : undefined;
      if (v !== undefined) return asRes(v);
    }
    g.unexpected.push(url);
    throw new TypeError("unexpected fetch");
  });
  g.refreshes = () => g.calls.filter((c) => c.url === GOOGLE.TOKEN_URL && c.form && c.form.grant_type === "refresh_token");
  g.apis = () => g.calls.filter((c) => c.url !== GOOGLE.TOKEN_URL);
  return g;
}

/** Every connections row (all columns), oldest first. */
export const connRows = (db) => db.q("SELECT * FROM connections ORDER BY created_at, id");

/**
 * start → Google (mocked) → callback → every due item of the new (or `row`) connection scanned, one at a time.
 * o: {g, base (default the owner host ORIGIN), cookie (partner) | token, products (default all three) | row, tenant,
 *     grant (the scopes Google grants; default = what start asked), sfs (Sec-Fetch-Site), scan (false = no scans)}.
 * → {start, loc, stCookie, callback, scans, list, ids, g, calls, db}
 */
export async function connectFlow(t, tc, o = {}) {
  const g = o.g || mockGoogle(tc);
  const base = o.base || ORIGIN;
  const auth = o.cookie ? { token: null, cookie: o.cookie } : { token: o.token === undefined ? t.tokens.owner : o.token };
  const qs = o.row ? "row=" + o.row
    : [...(o.products || ["admob", "ga4", "ads"]).map((p) => "p=" + p), ...(o.tenant && !o.cookie ? ["tenant=" + o.tenant] : [])].join("&");
  const out = { g, calls: g.calls, db: t.db, scans: [] };
  out.start = await t.raw("GET", "/api/connect/start?" + qs, { base, ...auth, headers: { "Sec-Fetch-Site": o.sfs || "same-origin" } });
  const to = out.start.headers.get("location") || "";
  if (out.start.status !== 302 || !to.startsWith(GOOGLE.AUTH_URL)) return out;
  out.loc = new URL(to);
  out.stCookie = out.start.headers.getSetCookie().find((c) => c.startsWith(CONNECT_COOKIE + "=")).split(";")[0];
  g.grant = o.grant !== undefined ? o.grant : out.loc.searchParams.get("scope");
  const before = new Set(connRows(t.db).map((r) => r.id));
  // D17: a Reconnect / Update picks its line's own Gmail (e1), unless the test set g.ident
  const mine = o.row ? t.db.q("SELECT google_sub AS sub, google_email AS email FROM connections WHERE id = ?", o.row)[0] : null;
  g.auto = mine && mine.sub ? { sub: mine.sub, email: mine.email } : null;
  out.callback = await t.raw("GET", "/api/connect/callback?code=c-test&state=" + encodeURIComponent(out.loc.searchParams.get("state")),
    { base, token: auth.token, cookie: [auth.cookie, out.stCookie].filter(Boolean).join("; ") });
  g.auto = null;
  out.ids = o.row ? [o.row] : connRows(t.db).map((r) => r.id).filter((id) => !before.has(id));
  if (o.scan === false) return out;
  const lq = o.cookie ? "" : "?tenant=" + (o.tenant || "alpha");
  let list = (await t.call("GET", "/api/connect/list" + lq, { base, ...auth })).json;
  for (const id of out.ids) {
    const c = list && list.connections && list.connections.find((x) => x.id === id);
    for (const it of (c && c.items) || []) {
      if (!it.due) continue;
      const r = await t.call("POST", "/api/connect/scan", { base, ...auth, origin: base, body: { id, product: it.product } });
      out.scans.push(r);
      if (r.status === 200) list = r.json;
    }
  }
  // D28: the box's "✅ Haan, jodo" on each new line still waiting for it (o.confirm === false: the box left unanswered)
  out.confirms = [];
  for (const id of o.confirm === false ? [] : out.ids) {
    const c = list && list.connections && list.connections.find((x) => x.id === id);
    if (!c || !c.pending) continue;
    const r = await t.call("POST", "/api/connect/confirm", { base, ...auth, origin: base, body: { id } });
    out.confirms.push(r);
    if (r.status === 200) list = r.json;
  }
  out.list = list;
  return out;
}

/** D28: a Connect's way back from Google: "/?cn=ok&row=<its line>" (the page opens that line's box). */
export const CN_OK = /^\/\?cn=ok&row=cn_[A-Za-z0-9_-]{16}$/;

/** Insert a connection row directly (its refresh token sealed with the env's SESSION_KEY; o.pending: waiting for its "Haan"); returns its id. */
export async function seedRow(t, o = {}) {
  const id = o.id || "cn_" + Buffer.from(crypto.getRandomValues(new Uint8Array(12))).toString("base64url");
  const tenant = o.tenant || "alpha";
  const products = o.products || ["admob", "ga4"];
  const granted = o.granted !== undefined ? o.granted : products.flatMap((p) => REG.connect[p].scopes).join(" ");
  const s = await sealToken(t.env, `cn1|${tenant}|${id}`, o.token || fakeToken("rt"));
  await ensureSchema(t.db);
  t.db.sqlite.prepare("INSERT INTO connections (id, tenant_id, products, skipped, granted, enc_token, iv, disconnected, found_json, owner_made, "
    + "created_at, consent_by, consent_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)").run(id, tenant, JSON.stringify(products), JSON.stringify(o.skipped || []),
    granted, s.enc, s.iv, o.disconnected ? 1 : 0, typeof o.found === "string" ? o.found : JSON.stringify(o.found || {}), o.owner_made ? 1 : 0,
    o.created_at || "2026-10-01T00:00:00.000Z", o.consent_by || OWNER, "2026-10-01T00:00:00.000Z");
  if (o.pending) t.db.sqlite.prepare("UPDATE connections SET pending = 1 WHERE id = ?").run(id);
  return id;
}

// ── Phase 3: the partner job's broker (GitHub OIDC) and per-tenant roots ────────────────────────

export const RUNNER_ENV = { RUNNER_REPO_ID: "111" };
export const GH_JWKS_URL = RUNNER.ISS + "/.well-known/jwks";

let GHKEY = null;
/** The fake GitHub OIDC signing key (kid gh-kid-1). */
export async function ghKey() {
  GHKEY ||= await makeKey("gh-kid-1");
  return GHKEY;
}

/** A GitHub-OIDC-like token of the partner job: runner repo "111", partner.yml on main; `over` as jwt.js claims, `header` extends it. */
export function ghJwt(key, over = {}, header = {}) {
  const now = Math.floor(Date.now() / 1000);
  const c = {
    iss: RUNNER.ISS, aud: RUNNER.AUD, iat: now, nbf: now, exp: now + 300, sub: "repo:example-org/runner:ref:refs/heads/main",
    repository: "example-org/runner", repository_id: "111", repository_owner: "example-org", ref: "refs/heads/main",
    workflow_ref: "example-org/runner" + RUNNER.WORKFLOW, event_name: "workflow_dispatch", runner_environment: "github-hosted",
  };
  for (const [k, v] of Object.entries(over)) {
    if (v === undefined) delete c[k];
    else c[k] = v;
  }
  return signJwt(key, c, header);
}

/**
 * A STRICT fetch mock for the broker: the GitHub JWKS URL (routes.jwks() → Response / JSON; default the key's set) and
 * GOOGLE.TOKEN_URL (routes.refresh(form, rec); default a fake access token, kept in `minted`). Any other URL throws.
 * Every call is recorded as {url, method, headers, form}; `gh()` counts JWKS fetches, `google()` the token calls.
 */
export function mockGh(tc, key, routes = {}) {
  const g = { calls: [], unexpected: [], minted: [] };
  const asRes = (v) => (v instanceof Response ? v : Response.json(v));
  g.mock = tc.mock.method(globalThis, "fetch", async (input, init = {}) => {
    const url = String(input && input.url ? input.url : input);
    const body = typeof init.body === "string" ? init.body : null;
    const rec = { url, method: init.method || "GET", headers: Object.fromEntries(new Headers(init.headers || {})),
      form: body ? Object.fromEntries(new URLSearchParams(body)) : null, redirect: init.redirect };
    g.calls.push(rec);
    if (url === GH_JWKS_URL) return asRes(routes.jwks ? await routes.jwks(rec) : jwksOf(key));
    if (url === GOOGLE.TOKEN_URL) {
      if (routes.refresh) return asRes(await routes.refresh(rec.form, rec));
      const at = fakeToken("at");
      g.minted.push(at);
      return Response.json({ access_token: at, token_type: "Bearer", expires_in: 3599 });
    }
    g.unexpected.push(url);
    throw new TypeError("unexpected fetch");
  });
  g.gh = () => g.calls.filter((c) => c.url === GH_JWKS_URL).length;
  g.google = () => g.calls.filter((c) => c.url !== GH_JWKS_URL);
  return g;
}

/** Every file of `files` with `from` replaced by `to` (gzip files decoded and gzipped again). */
function remark(files, from, to) {
  return Object.fromEntries(Object.entries(files).map(([p, b]) => {
    const gz = typeof b !== "string" && b[0] === 0x1f && b[1] === 0x8b;
    const text = (gz ? gunzipSync(b).toString("utf8") : String(b)).replaceAll(from, to);
    return [p, gz ? gzipSync(text) : text];
  }));
}

/**
 * Two roots: the root tenant's site (partnerSite marked MK_ALPHA_…, /_accounts.json = ACCOUNTS) and beta's tree under
 * /t/beta/ (the same set marked MK_BETA_…, /t/beta/_accounts.json = [pub(3)]). The CODE_FILES at the root hold MK_CODE;
 * the partner build's own copies under /t/beta/ hold MK_BETA_CODE (never served). Non-JSON tree files exist too.
 */
export function rootsSite() {
  const base = partnerSite();
  const files = remark(base, "MK_", "MK_ALPHA_");
  for (const p of CODE_FILES) if (p !== "/") files[p] = p === "/index.html" ? "<!doctype html><title>dash</title>MK_CODE" : "MK_CODE";
  for (const [p, b] of Object.entries(remark(base, "MK_", "MK_BETA_"))) files["/t/beta" + p] = CODE_FILES.has(p) ? "MK_BETA_CODE" : b;
  files["/t/beta/_accounts.json"] = JSON.stringify([pub(3)]);
  for (const p of ["/t/beta/x.html", "/t/beta/sec/x.svg", "/t/beta/review/x.html"]) files[p] = "MK_BETA_X";
  return files;
}

/** setup() with two roots: alpha = the root tenant (ACCOUNTS), beta = a partner with its own tree ([pub(3)]). */
export async function setupRoots(o = {}) {
  const t = await setup({ files: rootsSite(), ...o, env: { ...PARTNER_ENV, ...RUNNER_ENV, ...(o.env || {}) } });
  _setJwksForTests(jwksOf(t.key));   // as setupPartner: the partner hosts' Access JWTs
  await seedTenants(t.db, [{ ...TENANTS[0], accounts: ACCOUNTS }, { ...TENANTS[1], accounts: [pub(3)] }]);
  return t;
}

// ── Δ2: partner-wise Review / 📌 / 📅 / levels stores ───────────────────────────────────────────

export const STAFF_A = "staff-a@example.test", STAFF_B = "staff-b@example.test";
export const BETA_LABEL = "Beta Demo · Beta Co";

/**
 * setupRoots() + review files per store: the root's siteFiles() index (open day D1) and day docs; beta's own index
 * (open day D2, open card K.e = BETA_LABEL) with a D1 doc (K.e) and a D0 doc (K.e, "Beta Demo" / "Beta Co"); a third
 * tenant gamma ([pub(4)], its own tree, a review index with no apps); staff of beta (STAFF_B) and of the root (STAFF_A)
 * with Access tokens (t.tokens.sb / t.tokens.sa).
 */
export async function setupStores(o = {}) {
  const files = rootsSite();
  for (const [p, b] of Object.entries(siteFiles())) if (p.startsWith("/review/")) files[p] = b;   // the root's plain review files
  for (const p of Object.keys(files)) if (p.startsWith("/t/beta/review/days/")) delete files[p];
  const gz = (v) => gzipSync(JSON.stringify(v));
  files["/t/beta/review/index.json"] = JSON.stringify(makeIndex(D2, { open_apps: { [K.e]: BETA_LABEL },
    days: [D0, D1, D2].map((d) => ({ d, apps: 1, top: 1, small: 1, file: "review/days/" + d + ".json.gz" })) }));
  files[`/t/beta/review/days/${D1}.json.gz`] = gz(makeDoc(D1, [K.e]));
  files[`/t/beta/review/days/${D0}.json.gz`] = gz({ v: 1, day: D0, apps: [{ key: K.e, name: "Beta Demo", acct: "Beta Co" }] });
  files["/t/gamma/_accounts.json"] = JSON.stringify([pub(4)]);
  files["/t/gamma/review/index.json"] = JSON.stringify(makeIndex(D1, { open_apps: {}, days: [] }));
  const t = await setupRoots({ ...o, files: o.files || files });
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  await seedUser(t.db, { email: STAFF_B, role: "staff", tenants: ["beta"] });
  await seedUser(t.db, { email: STAFF_A, role: "staff", tenants: ["alpha"] });
  t.tokens.sb = await signJwt(t.key, claims(STAFF_B));
  t.tokens.sa = await signJwt(t.key, claims(STAFF_A));
  return t;
}

// ── D19: a strict fake of the Cloudflare Access API (d19.test.js, limits.test.js) ──────────────────────────────────

/** The Access settings of a test Worker: a fake token, a test account, a login method id made at run time. */
export const ACC = { CF_ACCESS_TOKEN: "cf-access-token-TEST-not-real", CF_ACCOUNT_ID: "acct-test", ACCESS_OTP_IDP: crypto.randomUUID() };
const AT = `${CF_API}/accounts/acct-test/access/`;
const hexOf = (n) => Array.from(crypto.getRandomValues(new Uint8Array(n / 2)), (b) => b.toString(16).padStart(2, "0")).join("");

/**
 * A strict fake of the Cloudflare Access API: apps, reusable policies (app_count = the apps using one), users. Lists page as
 * Cloudflare does (per_page clamped at `maxPer`, result_info.total_pages: checked against the real API 4 Dec); a create
 * answers 201. Every call is kept as {method, path (with query), body, auth}; `fail(method, path, body)` → an HTTP status
 * to answer instead (Cloudflare's error shape, code 1000); any other URL throws. put / policy / mine add state directly
 * (no call): another app, a policy, the Worker's own pair.
 */
export function mockAccess(tc, { users = [], maxPer = 1000, fail = () => 0, badPages = false } = {}) {
  const cf = { apps: new Map(), pols: new Map(), users, calls: [], other: [] };
  const appCount = (id) => [...cf.apps.values()].filter((a) => (a.policies || []).some((p) => p.id === id)).length;
  const polOut = (p) => ({ ...p, reusable: p.reusable !== false, app_count: appCount(p.id) });
  const appOut = (a) => ({ ...a, policies: (a.policies || []).map((x) => ({ ...(cf.pols.has(x.id) ? polOut(cf.pols.get(x.id)) : { id: x.id }), precedence: x.precedence })) });
  const ok = (result, extra = {}, status = 200) => Response.json({ success: true, errors: [], messages: [], result, ...extra }, { status });
  const no = (status) => Response.json({ success: false, errors: [{ code: 1000, message: "fake" }] }, { status });
  const paged = (list, q) => {
    const asked = Number(q.get("per_page")) || 25, per = Math.min(asked, maxPer), page = Number(q.get("page")) || 1, part = list.slice((page - 1) * per, page * per);
    // badPages: total_pages counted with the asked size while fewer came back (a case Cloudflare did not show on 4 Dec)
    return ok(part, { result_info: { page, per_page: per, count: part.length, total_count: list.length, total_pages: Math.ceil(list.length / (badPages ? asked : per)) } });
  };
  cf.put = (o) => {
    const a = { id: crypto.randomUUID(), aud: hexOf(64), type: "self_hosted", policies: [], ...o };
    if (a.domain && !a.self_hosted_domains) a.self_hosted_domains = [a.domain];   // as Cloudflare answers
    cf.apps.set(a.id, a);
    return a;
  };
  cf.policy = (o) => { const p = { id: crypto.randomUUID(), decision: "allow", include: [], ...o }; cf.pols.set(p.id, p); return p; };
  cf.mine = (host) => {
    const pol = cf.policy({ name: "partner login: " + host, include: [{ email: { email: OWNER } }] });
    return { pol, app: cf.put({ name: "partner login: " + host, domain: host, policies: [{ id: pol.id, precedence: 1 }] }) };
  };
  tc.mock.method(globalThis, "fetch", async (input, init = {}) => {
    const url = String(input && input.url ? input.url : input);
    if (!url.startsWith(AT)) {
      cf.other.push(url);
      throw new TypeError("unexpected fetch");
    }
    const full = url.slice(AT.length), path = full.split("?")[0], q = new URL(url).searchParams, method = init.method || "GET";
    const body = typeof init.body === "string" ? JSON.parse(init.body) : null;
    cf.calls.push({ method, path: full, body, auth: new Headers(init.headers || {}).get("Authorization") });
    const st = fail(method, path, body);
    if (st) return no(st);
    let m;
    if (path === "apps" && method === "GET") return paged([...cf.apps.values()].map(appOut), q);
    if (path === "apps" && method === "POST") return ok(appOut(cf.put(body)), {}, 201);
    if ((m = /^apps\/([^/]+)$/.exec(path)) && method === "GET") return cf.apps.has(m[1]) ? ok(appOut(cf.apps.get(m[1]))) : no(404);
    if (path === "policies" && method === "POST") return ok(polOut(cf.policy(body)), {}, 201);
    if ((m = /^policies\/([^/]+)$/.exec(path))) {
      const p = cf.pols.get(m[1]);
      if (!p) return no(404);
      if (method === "GET") return ok(polOut(p));
      if (method === "PUT") return ok(polOut(Object.assign(p, body)));
      if (method === "DELETE") {
        cf.pols.delete(m[1]);
        return ok({ id: m[1] });
      }
    }
    if (path === "users" && method === "GET") return paged(cf.users, q);
    cf.other.push(method + " " + full);
    throw new TypeError("unexpected Access call");
  });
  cf.writes = () => cf.calls.filter((c) => c.method !== "GET");
  return cf;
}
