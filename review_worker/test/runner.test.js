// The partner job's token broker (/api/runner/*, runner.js) through the real Worker entry. node --test
// Synthetic only: the root tenant alpha, the partners beta / gamma / delta, hosts *.example.test, runner repo "111",
// a fake GitHub OIDC key, fake tokens (fakeToken), Ads ids 98765000NN. GitHub's JWKS and Google's token endpoint are a
// strict fetch mock (anything else throws).
import test from "node:test";
import assert from "node:assert/strict";
import {
  setup, setupRoots, seedRow, seedUser, partnerCookie, connRows, ghKey, ghJwt, mockGh, fakeToken, appId, pub, ACCOUNTS, HOST, ORIGIN, PARTNER_ENV,
  rootsSite,
} from "./harness.js";
import { makeKey, signHs256, unsignedJwt, b64url } from "./jwt.js";
import { REG } from "../src/sections.js";
import { sign } from "../src/google.js";
import { RUNNER } from "../src/runner.js";
import { _resetTenantForTests } from "../src/tenant.js";

const B = HOST.beta;
const AT = "2026-10-01T00:00:00.000Z";
const SCOPE = Object.fromEntries(Object.entries(REG.connect).map(([id, c]) => [id, c.scopes[0]]));

// every console line of this file, checked at the end for any seeded token, ticket or row id
const LOGS = [], SECRETS = new Set();
for (const k of ["log", "error", "warn", "info"]) console[k] = (...a) => void LOGS.push(a.map(String).join(" "));

const admobFound = (accounts) => ({ at: AT, error: null, truncated: false, accounts: accounts.map(([id, pkgs]) => ({
  id, apps_total: pkgs.length, ad_units_total: 0,
  apps: pkgs.map((p, i) => ({ id: appId(i + 1, id), platform: "ANDROID", store_id: p, name: "Demo " + p })).concat([{ id: appId(99, id), platform: "IOS", store_id: "100000099", name: "iOS" }]),
})) });
const ga4Found = (props) => ({ at: AT, error: null, truncated: false, accounts: [{ id: "accounts/1", name: "Demo Analytics",
  properties: props.map(([n, pkg]) => ({ id: "properties/" + n, name: "Demo " + n, firebase_project: null,
    streams: [{ id: `properties/${n}/dataStreams/1`, platform: "ANDROID", package: pkg, firebase_app: null }] })) }] });
const adsFound = (customers) => ({ at: AT, error: null, truncated: false, customers });
const cust = (id, pkg, o = {}) => ({ id, name: "Demo " + id, manager: false, apps: pkg ? [{ store_id: pkg, store: "GOOGLE_APP_STORE" }] : [], ...o });

/** setupRoots + the GitHub / Google mock + helpers: alpha (root) has an owner-made row, beta a partner-made one. */
async function broker(tc, o = {}) {
  const t = await setupRoots(o);
  const key = await ghKey();
  t.g = mockGh(tc, key, o.routes || {});
  t.jwt = (over, header) => ghJwt(key, over, header);
  t.post = async (name, opt = {}) => {
    const jwt = "jwt" in opt ? opt.jwt : await t.jwt();
    const headers = jwt ? { Authorization: "Bearer " + jwt } : {};
    const r = await t.call("POST", "/api/runner/" + name, { token: null, origin: null, headers, ...opt });
    for (const s of [r.json && r.json.ticket, ...((r.json && r.json.admob) || []).map((x) => x.refresh_token)]) if (s) SECRETS.add(s);
    return r;
  };
  t.manifest = (k, opt = {}) => t.post("manifest", { body: { key: k }, ...opt });
  t.token = (form, opt = {}) => t.call("POST", "/api/runner/token", { token: null, origin: null, raw: true,
    ct: "application/x-www-form-urlencoded", body: new URLSearchParams(form).toString(), ...opt });
  t.keyOf = (id) => sign(t.env, "rk1", id);
  t.seed = async (row) => {
    const tok = row.token || fakeToken("rt");
    SECRETS.add(tok);
    const id = await seedRow(t, { ...row, token: tok });
    SECRETS.add(id);
    return id;
  };
  t.alphaRow = await t.seed({ tenant: "alpha", products: ["admob"], owner_made: true, found: { admob: admobFound(ACCOUNTS.map((a) => [a, ["com.example.alpha"]])) } });
  return t;
}
const grant = (t, ticket, row) => ({ grant_type: "refresh_token", client_id: RUNNER.CLIENT, client_secret: ticket, refresh_token: row });

// ── GitHub OIDC ────────────────────────────────────────────────────────────────────────────────

test("[C-L1] OIDC: wrong iss/aud/repository_id/workflow_ref (other file, other branch)/ref, expired, nbf in the future, alg none/HS256, unknown kid, crit, > 16 KiB, no header → 401 with 0 D1 statements; JWKS unreachable → 503 auth_unavailable; two verifies within 10 min make one JWKS fetch; an unknown kid less than 30 s after a fetch makes no refetch; after the clock moves ≥ 30 s past the last fetch an unknown kid makes exactly one refetch and a second unknown kid within the next 30 s none", async (tc) => {
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"] });
  const now = Math.floor(Date.now() / 1000);
  const other = await makeKey("gh-kid-other");
  const repo = "example-org/runner";
  const bad = {
    iss: await t.jwt({ iss: "https://token.actions.example.test" }), aud: await t.jwt({ aud: "other" }), audList: await t.jwt({ aud: [RUNNER.AUD] }),
    repoId: await t.jwt({ repository_id: "222" }), repoIdNum: await t.jwt({ repository_id: 111 }),
    otherFile: await t.jwt({ workflow_ref: repo + "/.github/workflows/refresh.yml@refs/heads/main" }),
    otherBranch: await t.jwt({ workflow_ref: repo + "/.github/workflows/partner.yml@refs/heads/dev" }),
    caller: await t.jwt({ workflow_ref: "example-org/other/.github/workflows/partner.yml@refs/heads/main" }),
    ref: await t.jwt({ ref: "refs/heads/dev" }), refPr: await t.jwt({ ref: "refs/pull/1/merge" }),
    expired: await t.jwt({ exp: now - 120 }), noExp: await t.jwt({ exp: undefined }), nbf: await t.jwt({ nbf: now + 120 }), noNbf: await t.jwt({ nbf: undefined }),
    none: unsignedJwt({ iss: RUNNER.ISS }, { kid: "gh-kid-1" }, "AAAA"), hs256: await signHs256("secret", { iss: RUNNER.ISS }, { kid: "gh-kid-1" }),
    crit: await t.jwt({}, { crit: ["exp"] }), noKid: await t.jwt({}, { kid: undefined }), big: await t.jwt({ pad: "x".repeat(17000) }),
    otherKey: await ghJwt(other, {}), forged: (await t.jwt()).slice(0, -6) + "AAAAAA", twoParts: "a.b",
  };
  const before = t.db.statements.length;
  for (const [name, jwt] of Object.entries(bad)) {
    for (const route of ["tenants", "manifest"]) {
      const r = await t.post(route, { jwt, body: route === "manifest" ? { key: "x".repeat(43) } : undefined });
      assert.deepEqual([r.status, r.json.error], [401, "unauthorized"], `${name} ${route}`);
    }
  }
  assert.deepEqual((await t.post("tenants", { jwt: null })).status, 401, "no header");
  assert.equal((await t.call("POST", "/api/runner/tenants", { token: t.tokens.owner, origin: null })).status, 401, "an Access JWT is not a runner token");
  assert.equal(t.db.statements.length, before, "0 D1 statements");
  assert.equal(t.g.gh(), 1, "one JWKS fetch for all of them (unknown kids inside 30 s: no refetch)");
  // cache: a valid token within 10 min → no new fetch
  assert.equal((await t.post("tenants")).status, 200);
  assert.equal((await t.post("tenants")).status, 200);
  assert.equal(t.g.gh(), 1);
  tc.mock.timers.tick(31000);
  assert.equal((await t.post("tenants", { jwt: await ghJwt(other, {}) })).status, 401);
  assert.equal(t.g.gh(), 2, "one refetch for an unknown kid ≥ 30 s after the last fetch");
  tc.mock.timers.tick(10000);
  assert.equal((await t.post("tenants", { jwt: await ghJwt(await makeKey("gh-kid-third"), {}) })).status, 401);
  assert.equal(t.g.gh(), 2, "none within the next 30 s");
  tc.mock.timers.tick(10 * 60 * 1000);
  assert.equal((await t.post("tenants")).status, 200);
  assert.equal(t.g.gh(), 3, "the 10 min cache expired");
  assert.deepEqual(t.g.calls.map((c) => [c.url, c.redirect]).slice(0, 1), [[RUNNER.ISS + "/.well-known/jwks", "manual"]]);
  // JWKS unreachable / broken / empty
  for (const jwks of [() => { throw new TypeError("down"); }, () => new Response("x", { status: 500 }), () => ({ keys: [] }), () => new Response("not json")]) {
    const u = await broker(tc, { routes: { jwks } });
    const r = await u.post("tenants");
    assert.deepEqual([r.status, r.json.error], [503, "auth_unavailable"]);
  }
  assert.deepEqual(t.g.unexpected, []);
});

test("[C-L1] /api/runner/* in legacy mode → 404; on a partner host → 401 {login:true} without a partner session, 404 with one; 405 on GET", async (tc) => {
  const t = await broker(tc);
  for (const name of ["tenants", "manifest", "token"]) {
    const g = await t.call("GET", "/api/runner/" + name, { token: null });
    assert.deepEqual([g.status, g.headers.get("allow")], [405, "POST"], name);
    assert.equal((await t.post(name, { base: B })).json.login, true, "partner host, no session: " + name);
    assert.equal((await t.post(name, { base: B })).status, 401);
  }
  await seedUser(t.db, { email: "pa@example.test", role: "partner_admin", tenants: ["beta"] });
  const cookie = await partnerCookie(t.env, { email: "pa@example.test", host: "beta.example.test", tenant: "beta" });
  for (const name of ["tenants", "manifest", "token"]) {
    assert.equal((await t.post(name, { base: B, cookie })).status, 404, name);
    assert.equal((await t.call("GET", "/api/runner/" + name, { base: B, token: null, cookie })).status, 404, name);
  }
  for (const p of ["/api/runner/", "/api/runner/x", "/api/runner/tenants/", "/api/runner/constructor"]) {
    assert.equal((await t.call("POST", p, { token: null, origin: null })).status, 404, p);
  }
  const l = await setup({ env: { RUNNER_REPO_ID: "111" } });
  const before = l.db.statements.length;
  for (const name of ["tenants", "manifest", "token"]) assert.equal((await l.call("POST", "/api/runner/" + name, { token: null, origin: null })).status, 404, name);
  assert.equal(l.db.statements.length, before);
  // misconfigured: no or bad RUNNER_REPO_ID, no SESSION_KEY → 500 before any D1 read or GitHub fetch
  for (const env of [{ RUNNER_REPO_ID: undefined }, { RUNNER_REPO_ID: "abc" }, { RUNNER_REPO_ID: "RUNNER_REPO_ID" }, { RUNNER_REPO_ID: 111 }, { SESSION_KEY: undefined }]) {
    const u = await broker(tc);
    Object.assign(u.env, env);
    const n = u.db.statements.length, gh = u.g.gh();
    const r = await u.post("tenants");
    assert.deepEqual([r.status, r.json.error, u.db.statements.length, u.g.gh()], [500, "misconfigured", n, gh], JSON.stringify(env));
  }
});

// ── tenants ────────────────────────────────────────────────────────────────────────────────────

test("[C-L1][C-L3] tenants lists only beta (root alpha, a tenant with no account, one with only a Disconnected row are left out); keys are 43 chars with no tenant id and change with SESSION_KEY", async (tc) => {
  const t = await broker(tc);
  for (const [id, host] of [["gamma", "gamma.example.test"], ["delta", "delta.example.test"], ["eps", "eps.example.test"]]) {
    t.db.sqlite.prepare("INSERT INTO tenants (id, name, host, created_at) VALUES (?,?,?,?)").run(id, "Demo " + id, host, AT);
  }
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('delta', ?)").run(pub(4));
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('eps', ?)").run(pub(6));
  await t.seed({ tenant: "beta", products: ["admob", "ga4"] });
  await t.seed({ tenant: "gamma", products: ["admob"] });                         // no account
  await t.seed({ tenant: "delta", products: ["admob"], disconnected: true });      // only a Disconnected row
  await t.seed({ tenant: "eps", products: ["ga4"] });                              // no AdMob row
  const r = await t.post("tenants", { body: { ignored: true } });
  assert.equal(r.status, 200);
  assert.deepEqual(Object.keys(r.json).sort(), ["keys", "ok"]);
  assert.deepEqual(r.json.keys, [await t.keyOf("beta")]);
  for (const k of r.json.keys) {
    assert.match(k, /^[A-Za-z0-9_-]{43}$/);
    for (const id of ["alpha", "beta", "gamma", "delta"]) assert.equal(k.includes(id), false);
  }
  assert.equal(r.headers.get("cache-control"), "no-store");
  // a second partner: sorted keys
  await t.seed({ tenant: "delta", products: ["admob"] });
  t.resetCaches();
  assert.deepEqual((await t.post("tenants")).json.keys, [await t.keyOf("beta"), await t.keyOf("delta")].sort());
  const old = (await t.post("tenants")).json.keys;
  t.env.SESSION_KEY = "z".repeat(32);
  const neu = (await t.post("tenants")).json.keys;
  assert.equal(neu.length, 2);
  assert.equal(neu.some((k) => old.includes(k)), false, "every key changes with SESSION_KEY");
});

test("[C-L1][C-G1] root list unreadable or empty (/_accounts.json 404, or []) → tenants and manifest 503 root_unavailable with 0 keys; alpha's root list gains one account no tenant has → alpha is still not listed; beta assigned an account that is in the root /_accounts.json → beta not listed, manifest(beta) 404", async (tc) => {
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const kb = await t.keyOf("beta");
  for (const body of [undefined, "[]", "not json", JSON.stringify([1])]) {
    if (body === undefined) delete t.assets.files["/_accounts.json"];
    else t.assets.files["/_accounts.json"] = body;
    t.resetCaches();
    const r = await t.post("tenants");
    assert.deepEqual([r.status, r.json.error, r.json.keys], [503, "root_unavailable", undefined], String(body));
    const m = await t.manifest(kb);
    assert.deepEqual([m.status, m.json.error, m.json.ticket], [503, "root_unavailable", undefined], String(body));
  }
  t.assets.files["/_accounts.json"] = JSON.stringify([...ACCOUNTS, pub(7)]);   // a new root account, not yet assigned
  t.resetCaches();
  await t.seed({ tenant: "alpha", products: ["admob"] });
  assert.deepEqual((await t.post("tenants")).json.keys, [kb], "the root tenant is never listed");
  assert.equal((await t.manifest(await t.keyOf("alpha"))).status, 404);
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('beta', ?)").run(ACCOUNTS[0]);
  t.resetCaches();
  assert.deepEqual((await t.post("tenants")).json.keys, []);
  const m = await t.manifest(kb);
  assert.deepEqual([m.status, m.json.ticket], [404, undefined]);
});

// ── manifest ───────────────────────────────────────────────────────────────────────────────────

test("[C-L1][C-L3] manifest(beta) holds no alpha row id, account, property or customer; unknown key → 404; an account also in alpha's tenant_accounts (seeded directly) → 409 account_taken; an account listed by an owner-made and a partner-made row maps to the partner-made row; an account whose only scan entry is {error:\"stopped\"} (or failed) still maps to the first live admob row, and its apps' packages are in neither ga4_props nor the ads match (fail closed, §14.17)", async (tc) => {
  const t = await broker(tc);
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('beta', ?)").run(pub(4));
  // owner-made first (created earlier): lists both accounts; its GA4 / Ads go the owner road only (D31) — the root build's
  // apps list is missing here, so another company's apps are not known: none of them (ga4_unread / ads_apps_unread)
  const om = await t.seed({ tenant: "beta", products: ["admob", "ga4", "ads"], owner_made: true, created_at: "2026-09-01T00:00:00.000Z", found: {
    admob: admobFound([[pub(3), ["com.example.beta"]], [pub(4), ["com.example.beta4"]], [ACCOUNTS[0], ["com.example.alpha"]]]),
    ga4: ga4Found([[555, "com.example.beta"]]), ads: adsFound([cust("9876500009", "com.example.beta")]) } });
  const pm = await t.seed({ tenant: "beta", products: ["admob", "ga4", "ads"], found: {
    admob: admobFound([[pub(3), ["com.example.beta"]]]),
    ga4: ga4Found([[123, "com.example.beta"], [999, "com.example.other"], [124, "com.example.beta4"]]),
    ads: adsFound([cust("9876500002", "com.example.other"), cust("9876500001", "com.example.beta")]) } });
  await t.seed({ tenant: "beta", products: ["admob"], disconnected: true, found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const r = await t.manifest(await t.keyOf("beta"));
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(Object.keys(r.json).sort(), ["admob", "ads", "ads_apps_unread", "ads_logins", "ga4", "ga4_props", "ga4_unread", "new_apps", "ok", "tenant", "ticket"]);
  assert.deepEqual([r.json.ads_apps_unread, r.json.ga4_unread], [1, 1]);
  assert.deepEqual(r.json.new_apps, [], "no 🆕 app (D17b)");
  assert.deepEqual(r.json.ads_logins, [{ refresh_token: pm, login_customer_id: "9876500001" }], "the owner-made row's Ads never on the partner's own road");
  assert.deepEqual(r.json.admob, [{ account_id: pub(3), refresh_token: pm }, { account_id: pub(4), refresh_token: om }]);
  for (const e of r.json.admob) assert.deepEqual(Object.keys(e).sort(), ["account_id", "refresh_token"]);
  assert.deepEqual([r.json.ga4, r.json.ga4_props], [{ [pm]: pm }, ["123", "124"]], "the owner-made row's GA4 not known: none; only matched properties");
  assert.deepEqual(r.json.ads, { refresh_token: pm, login_customer_id: "9876500001" });
  assert.equal(r.json.tenant, "beta");
  assert.match(r.json.ticket, /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{43}$/);
  for (const s of [t.alphaRow, ...ACCOUNTS, "9876500009", "Demo", "@", "com.example", "found", "accounts", "PLAIN"]) assert.equal(r.text.includes(s), false, s);
  // unknown / malformed keys, media type, size
  assert.equal((await t.manifest(await sign(t.env, "rk1", "nope"))).status, 404);
  assert.equal((await t.manifest(await sign(t.env, "rt1", "beta"))).status, 404, "a key of another label");
  for (const k of ["", "x".repeat(42), "x".repeat(44), "beta", 5, null]) assert.deepEqual([(await t.manifest(k)).status, (await t.manifest(k)).json.field], [400, "key"], String(k));
  assert.equal((await t.post("manifest", { body: "[]", raw: true })).json.field, "key");
  assert.equal((await t.post("manifest", { body: "key=x", raw: true, ct: "application/x-www-form-urlencoded" })).status, 415);
  assert.equal((await t.post("manifest", { body: { key: await t.keyOf("beta"), pad: "x".repeat(1100) } })).status, 413);
  // one AdMob account = one tenant: fails closed
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('alpha', ?)").run(pub(4));
  t.resetCaches();
  const taken = await t.manifest(await t.keyOf("beta"));
  assert.deepEqual([taken.status, taken.json.error, taken.json.ticket], [409, "account_taken", undefined]);
  // a stopped or failed AdMob scan: the account still maps, its packages feed nothing
  for (const admob of [{ at: AT, error: "stopped" }, { at: AT, error: "google", truncated: false, accounts: [] }]) {
    const u = await broker(tc);
    const s = await u.seed({ tenant: "beta", products: ["admob"], created_at: "2026-09-01T00:00:00.000Z", found: { admob } });
    await u.seed({ tenant: "beta", products: ["admob", "ga4", "ads"], found: { admob: { at: AT, error: "stopped" },
      ga4: ga4Found([[123, "com.example.beta"]]), ads: adsFound([cust("9876500001", "com.example.beta")]) } });
    const x = await u.manifest(await u.keyOf("beta"));
    assert.equal(x.status, 200, admob.error);
    assert.deepEqual([x.json.admob, x.json.ga4, x.json.ga4_props, x.json.ads], [[{ account_id: pub(3), refresh_token: s }], {}, [], null], admob.error);
  }
});

test("[C-D7] a partner build's Ads login is a customer of its own partner-made rows; the owner's line on its line (owner-made, D31) only on the owner road (ads_owner, never ads / ads_logins / the ticket's o); another tenant's customer never appears; the broker makes no googleads call", async (tc) => {
  const t = await broker(tc, { files: { ...rootsSite(), "/_apps.json": '["com.example.alpha"]' } });   // D26: the root build's apps list (none of beta's)
  // the owner's Ads line on the root company (alpha, owner-made): D26 gives its login as an owner line (ads_owner), never as the
  // partner's ads / ads_logins
  const root = await t.seed({ tenant: "alpha", products: ["admob", "ads"], owner_made: true, found: { ads: adsFound([cust("9876500077", "com.example.beta")]) } });
  const om = await t.seed({ tenant: "beta", products: ["admob", "ads"], owner_made: true, found: { admob: admobFound([[pub(3), ["com.example.beta"]]]),
    ads: adsFound([cust("9876500009", "com.example.beta")]) } });
  const k = await t.keyOf("beta");
  const m0 = (await t.manifest(k)).json;
  assert.equal(m0.ads, null, "an owner-made Ads entry alone gives no login of the partner's own");
  assert.deepEqual([m0.ads_logins, m0.ads_owner, m0.ads_apps], [[], [{ refresh_token: om, login_customer_id: "9876500009" },
    { refresh_token: root, login_customer_id: "9876500077" }], ["com.example.beta"]]);
  assert.deepEqual(JSON.parse(Buffer.from(m0.ticket.split(".")[0], "base64url").toString()).o, [root], "o: the root's owner line only");
  // a manager whose child holds the app; a customer with err, a bad id, an Android app of another store are skipped
  const pm = await t.seed({ tenant: "beta", products: ["ads"], found: { ads: adsFound([
    cust("9876500003", "com.example.beta", { err: "no_access" }), cust("x9876", "com.example.beta"),
    { id: "9876500004", name: "Other store", manager: false, apps: [{ store_id: "com.example.beta", store: "APPLE_APP_STORE" }] },
    { id: "9876500005", name: "MCC", manager: true, children: [cust("9876500006", "com.example.beta")] }]) } });
  const m = await t.manifest(k);
  assert.deepEqual(m.json.ads, { refresh_token: pm, login_customer_id: "9876500005" });
  // an Ads row that failed its scan, or does not feed ads: nothing
  const u = await broker(tc);
  await u.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  await u.seed({ tenant: "beta", products: ["admob"], found: { ads: adsFound([cust("9876500001", "com.example.beta")]) } });
  await u.seed({ tenant: "beta", products: ["ads"], found: { ads: { at: AT, error: "stopped" } } });
  assert.equal((await u.manifest(await u.keyOf("beta"))).json.ads, null);
  for (const x of [t, u]) assert.equal(x.g.calls.some((c) => /googleads|admob\.googleapis|analyticsadmin/.test(c.url)), false);
  assert.deepEqual([...t.g.unexpected, ...u.g.unexpected], []);
});

test("[C-P5] D16: ads_logins = every own Ads login whose apps (or a child's) match the AdMob apps — two of one Gmail, one of another — in row order, each login id once (the first row's); ads = its first; a non-matching, owner-made or failed customer never; one login → a one-item list and ads as before; none → [] and null", async (tc) => {
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta", "com.example.beta2"]]]) } });
  await t.seed({ tenant: "beta", products: ["ads"], owner_made: true, found: { ads: adsFound([cust("9876500009", "com.example.beta")]) } });
  const g1 = await t.seed({ tenant: "beta", products: ["ads"], created_at: "2026-09-01T00:00:00.000Z", found: { ads: adsFound([
    cust("9876500001", "com.example.beta"), cust("9876500002", "com.example.other"), cust("9876500003", "com.example.beta2"),
    cust("9876500004", "com.example.beta", { err: "no_access" })]) } });
  const g2 = await t.seed({ tenant: "beta", products: ["ads"], created_at: "2026-09-02T00:00:00.000Z", found: { ads: adsFound([
    cust("9876500003", "com.example.beta2"), { id: "9876500005", name: "MCC", manager: true, children: [cust("9876500001", "com.example.beta")] }]) } });
  await t.seed({ tenant: "beta", products: ["ads"], created_at: "2026-09-03T00:00:00.000Z", found: { ads: { at: AT, error: "stopped" } } });
  const m = await t.manifest(await t.keyOf("beta"));
  assert.equal(m.status, 200, m.text);
  assert.deepEqual(m.json.ads_logins, [{ refresh_token: g1, login_customer_id: "9876500001" },
    { refresh_token: g1, login_customer_id: "9876500003" }, { refresh_token: g2, login_customer_id: "9876500005" }]);
  assert.deepEqual(m.json.ads, m.json.ads_logins[0]);
  for (const e of m.json.ads_logins) assert.deepEqual(Object.keys(e).sort(), ["login_customer_id", "refresh_token"]);
  for (const s of ["9876500002", "9876500004", "9876500009", "Demo", "MCC"]) assert.equal(m.text.includes(s), false, s);
  // one login: a one-item list, `ads` exactly as before D16; none: [] and null
  const u = await broker(tc);
  await u.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const one = await u.seed({ tenant: "beta", products: ["ads"], found: { ads: adsFound([cust("9876500001", "com.example.beta")]) } });
  const x = await u.manifest(await u.keyOf("beta"));
  assert.deepEqual([x.json.ads, x.json.ads_logins], [{ refresh_token: one, login_customer_id: "9876500001" },
    [{ refresh_token: one, login_customer_id: "9876500001" }]]);
  const v = await broker(tc);
  await v.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const y = await v.manifest(await v.keyOf("beta"));
  assert.deepEqual([y.status, y.json.ads, y.json.ads_logins], [200, null, []]);
  for (const z of [t, u, v]) assert.equal(z.g.calls.some((c) => /googleads/.test(c.url)), false);
});

// ── token ──────────────────────────────────────────────────────────────────────────────────────

test("token: google-auth's refresh form → a 1-hour access token for the ticket's tenant, Cache-Control no-store; Google gets the Web client pair and the vault token", async (tc) => {
  const t = await broker(tc);
  const plain = fakeToken("rt");
  SECRETS.add(plain);
  const row = await t.seed({ tenant: "beta", products: ["admob", "ga4"], token: plain, found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const ticket = (await t.manifest(await t.keyOf("beta"))).json.ticket;
  const r = await t.token(grant(t, ticket, row), { headers: { "x-goog-api-client": "gl-python/3.11 auth/2.35.0" } });
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(r.json, { access_token: t.g.minted[0], expires_in: 3500, token_type: "Bearer" });
  assert.equal(r.headers.get("cache-control"), "no-store");
  const [c] = t.g.google();
  assert.deepEqual([c.url, c.method, c.redirect, c.headers["content-type"]], ["https://oauth2.googleapis.com/token", "POST", "manual", "application/x-www-form-urlencoded"]);
  assert.deepEqual(c.form, { grant_type: "refresh_token", refresh_token: plain, scope: [SCOPE.admob, SCOPE.ga4].join(" "),
    client_id: PARTNER_ENV.GOOGLE_SIGNIN_CLIENT_ID, client_secret: PARTNER_ENV.GOOGLE_SIGNIN_CLIENT_SECRET });
  // the route's own errors: RFC 6749 bodies, nothing asked of D1 or Google
  const n = t.db.statements.length, calls = t.g.calls.length;
  const cases = [
    [{ ...grant(t, ticket, row), grant_type: "authorization_code" }, 400, "unsupported_grant_type"],
    [{ ...grant(t, ticket, row), client_id: PARTNER_ENV.GOOGLE_SIGNIN_CLIENT_ID }, 401, "invalid_client"],
    [{ ...grant(t, ticket, row), refresh_token: plain }, 400, "invalid_grant"], [{ ...grant(t, ticket, row), refresh_token: "cn_short" }, 400, "invalid_grant"],
  ];
  for (const [form, status, error] of cases) assert.deepEqual([(await t.token(form)).status, (await t.token(form)).json], [status, { error }], error);
  assert.deepEqual((await t.token(grant(t, ticket, row), { ct: "application/json" })).json, { error: "unsupported_media_type" });
  assert.equal((await t.token({ ...grant(t, ticket, row), pad: "x".repeat(4100) })).status, 413);
  assert.deepEqual([t.db.statements.length, t.g.calls.length], [n, calls]);
});

test("[C-L1] token: beta ticket + alpha row → 400 invalid_grant with 0 Google calls; tampered/expired ticket, wrong client_id → 401; a ticket's length is the same with 1 and 200 rows", async (tc) => {
  const t = await broker(tc);
  const row = await t.seed({ tenant: "beta", products: ["admob"] });
  const ticket = (await t.manifest(await t.keyOf("beta"))).json.ticket;
  assert.deepEqual([(await t.token(grant(t, ticket, t.alphaRow))).json, t.g.google().length], [{ error: "invalid_grant" }, 0]);
  assert.equal(connRows(t.db).find((r) => r.id === t.alphaRow).disconnected, 0, "alpha's row untouched");
  const [q, s] = ticket.split(".");
  const payload = JSON.parse(Buffer.from(q, "base64url").toString());
  assert.deepEqual(Object.keys(payload).sort(), ["t", "v", "x"]);
  assert.equal(payload.x - Math.floor(Date.now() / 1000) <= RUNNER.TICKET_S && payload.x - Math.floor(Date.now() / 1000) >= RUNNER.TICKET_S - 5, true, "≤ 340 min");
  assert.equal(RUNNER.TICKET_S, 340 * 60);
  const forge = async (p, label = "rt1") => { const x = b64url(JSON.stringify(p)); return x + "." + (await sign(t.env, label, x)); };
  const bad = {
    tampered: b64url(JSON.stringify({ ...payload, t: "alpha" })) + "." + s, flipped: q + "." + s.slice(0, -2) + (s.endsWith("AA") ? "BB" : "AA"),
    expired: await forge({ ...payload, x: Math.floor(Date.now() / 1000) - 1 }), otherLabel: await forge(payload, "rk1"), v2: await forge({ ...payload, v: 2 }),
    badTenant: await forge({ ...payload, t: "Bad Id" }), noX: await forge({ v: 1, t: "beta" }), missing: "", junk: "a.b.c",
    key: await t.keyOf("beta"), state: await forge(payload, "cn1"),
  };
  for (const [name, tk] of Object.entries(bad)) assert.deepEqual((await t.token(grant(t, tk, row))).json, { error: "invalid_client" }, name);
  assert.deepEqual((await t.token({ ...grant(t, ticket, row), client_id: "other" })).json, { error: "invalid_client" });
  assert.equal(t.g.google().length, 0);
  // an expired ticket by the clock
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() + (RUNNER.TICKET_S + 1) * 1000 });
  assert.deepEqual((await t.token(grant(t, ticket, row))).json, { error: "invalid_client" });
  tc.mock.timers.reset();
  assert.equal((await t.token(grant(t, ticket, row))).status, 200);
  for (let i = 0; i < 199; i++) await seedRow(t, { tenant: "beta", products: ["admob"] });
  const big = (await t.manifest(await t.keyOf("beta"))).json;
  assert.equal(big.admob.length, 1);
  assert.equal(big.ticket.length, ticket.length);
});

test("[C-D11] the broker asks Google only for granted ∩ registry scopes of the products the row feeds: the owner's line on the partner's line (owner-made, D31) → every product it holds, as a partner-made one; partner-made admob+ga4 → both; adwords only for a row with ads", async (tc) => {
  const t = await broker(tc);
  const rows = {
    ownerAll: await t.seed({ tenant: "beta", products: ["admob", "ga4", "ads"], owner_made: true }),
    pmAdmobGa4: await t.seed({ tenant: "beta", products: ["admob", "ga4"] }),
    pmAdmobAds: await t.seed({ tenant: "beta", products: ["admob", "ads"] }),
    pmPartial: await t.seed({ tenant: "beta", products: ["admob", "ga4"], granted: SCOPE.admob }),
    pmExtra: await t.seed({ tenant: "beta", products: ["admob"], granted: [SCOPE.admob, SCOPE.ga4, SCOPE.ads, "openid"].join(" ") }),
    ownerGa4: await t.seed({ tenant: "beta", products: ["ga4"], owner_made: true }),
    pmSkipped: await t.seed({ tenant: "beta", products: ["ga4"], granted: "" }),
  };
  const ticket = (await t.manifest(await t.keyOf("beta"))).json.ticket;
  const want = { ownerAll: [SCOPE.admob, SCOPE.ga4, SCOPE.ads], ownerGa4: [SCOPE.ga4], pmAdmobGa4: [SCOPE.admob, SCOPE.ga4], pmAdmobAds: [SCOPE.admob, SCOPE.ads],
    pmPartial: [SCOPE.admob], pmExtra: [SCOPE.admob] };
  for (const [name, scopes] of Object.entries(want)) {
    const before = t.g.google().length;
    assert.equal((await t.token(grant(t, ticket, rows[name]))).status, 200, name);
    assert.equal(t.g.google().slice(before)[0].form.scope, scopes.join(" "), name);
  }
  for (const name of ["pmSkipped"]) {
    const before = t.g.google().length;
    assert.deepEqual((await t.token(grant(t, ticket, rows[name]))).json, { error: "invalid_scope" }, name);
    assert.equal(t.g.google().length, before, name);
  }
  assert.equal(t.g.google().every((c) => !/openid|userinfo|email/.test(c.form.scope)), true);
});

test("[C-D12] a dead vault token during a build → 400 invalid_grant, the row turns Disconnected (list shows it); a Reconnect in between is not marked", async (tc) => {
  let onRefresh = () => new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
  const t = await broker(tc, { routes: { refresh: (form, rec) => onRefresh(form, rec) } });
  const dead = await t.seed({ tenant: "beta", products: ["admob"] });
  const ticket = (await t.manifest(await t.keyOf("beta"))).json.ticket;
  assert.deepEqual((await t.token(grant(t, ticket, dead))).json, { error: "invalid_grant" });
  const st = (id) => connRows(t.db).find((r) => r.id === id).disconnected;
  assert.equal(st(dead), 1);
  const l = await t.call("GET", "/api/connect/list?tenant=beta", { token: t.tokens.owner });
  assert.equal(l.json.connections.find((c) => c.id === dead).disconnected, true);
  assert.deepEqual((await t.token(grant(t, ticket, dead))).json, { error: "invalid_grant" }, "a Disconnected row is never refreshed again");
  // a Reconnect lands while Google answers: the new token is not marked
  const live = await t.seed({ tenant: "beta", products: ["admob"] });
  onRefresh = () => {
    t.db.sqlite.prepare("UPDATE connections SET enc_token = 'reconnected' WHERE id = ?").run(live);
    return new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
  };
  assert.deepEqual((await t.token(grant(t, ticket, live))).json, { error: "invalid_grant" });
  assert.equal(st(live), 0);
  // a token the vault cannot open (another key, a damaged row): Disconnected, no Google call
  const broken = await t.seed({ tenant: "beta", products: ["admob"] });
  t.db.sqlite.prepare("UPDATE connections SET iv = ? WHERE id = ?").run(b64url(new Uint8Array(12)), broken);
  const before = t.g.google().length;
  assert.deepEqual((await t.token(grant(t, ticket, broken))).json, { error: "invalid_grant" });
  assert.deepEqual([st(broken), t.g.google().length], [1, before]);
  // a row marked Disconnected whose vault token would still refresh (a key put back, a transient scan error): never used
  const marked = await t.seed({ tenant: "beta", products: ["admob"] });
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(marked);
  onRefresh = () => ({ access_token: fakeToken("at"), token_type: "Bearer", expires_in: 3599 });
  const g0 = t.g.google().length;
  assert.deepEqual((await t.token(grant(t, ticket, marked))).json, { error: "invalid_grant" });
  assert.equal(t.g.google().length, g0, "no Google call for a Disconnected row");
  // Google down / a project error: 503, the row stays
  const flaky = await t.seed({ tenant: "beta", products: ["admob"] });
  for (const res of [() => new Response("x", { status: 500 }), () => { throw new TypeError("down"); }, () => new Response(JSON.stringify({ error: "invalid_client" }), { status: 401 })]) {
    onRefresh = res;
    assert.deepEqual((await t.token(grant(t, ticket, flaky))).json, { error: "temporarily_unavailable" });
  }
  assert.equal(st(flaky), 0);
  // no Web client secret → 503, no Google call
  const n = t.g.google().length;
  delete t.env.GOOGLE_SIGNIN_CLIENT_SECRET;
  assert.deepEqual((await t.token(grant(t, ticket, flaky))).json, { error: "temporarily_unavailable" });
  assert.equal(t.g.google().length, n);
});

test("[C-L1] D1 errors after the schema check → 503, never 500: tenants and manifest 503 db_unavailable (no keys, no ticket), the tenant-row batch on a cold cache included; AdMob rows read empty after the eligibility check → 404; a failing token-route row read → 503 temporarily_unavailable, no Google call; a failing dead-row UPDATE → 503 temporarily_unavailable and the row stays unmarked; no D1 error text in any reply or console line", async (tc) => {
  let onRefresh = () => new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
  const t = await broker(tc, { routes: { refresh: (form, rec) => onRefresh(form, rec) } });
  const dead = await t.seed({ tenant: "beta", products: ["admob"] });
  const k = await t.keyOf("beta");
  const ticket = (await t.manifest(k)).json.ticket;
  const MK = "MK_D1_DETAIL", boom = () => new Error("D1_ERROR: " + MK);
  const DB503 = { error: "db_unavailable", msg: "Server me dikkat — thodi der baad try karo" };
  const replies = [];
  const prep = t.db.prepare.bind(t.db), batch = t.db.batch.bind(t.db);
  const failing = (re) => {
    t.db.prepare = (sql) => {
      const s = prep(sql);
      const broke = (st) => {
        for (const m of ["first", "all", "run"]) st[m] = async () => { throw boom(); };
        const bind = st.bind.bind(st);
        st.bind = (...v) => broke(bind(...v));
        return st;
      };
      return re.test(sql) ? broke(s) : s;
    };
  };
  for (const re of [/json_each\(c\.products\)/, /FROM connections WHERE tenant_id = \? AND disconnected = 0 AND pending = 0 ORDER/, /FROM tenant_accounts WHERE tenant_id != \?/]) {
    failing(re);
    const m = await t.manifest(k);
    replies.push(m.text);
    assert.deepEqual([m.status, m.json], [503, DB503], String(re));
    t.db.prepare = prep;
  }
  // the live AdMob rows read empty after the eligibility check (a race with a disconnect) → 404, no ticket
  t.db.prepare = (sql) => {
    const s = prep(sql);
    if (!/FROM connections WHERE tenant_id = \? AND disconnected = 0 AND pending = 0 ORDER/.test(sql)) return s;
    const bind = s.bind.bind(s);
    s.bind = (...v) => Object.assign(bind(...v), { all: async () => ({ results: [], success: true, meta: {} }) });
    return s;
  };
  const gone = await t.manifest(k);
  assert.deepEqual([gone.status, gone.json.error, gone.json.ticket], [404, "not_found", undefined]);
  t.db.prepare = prep;
  t.db.failNext = boom();
  const r = await t.post("tenants");
  replies.push(r.text);
  assert.deepEqual([r.status, r.json], [503, DB503]);
  // the tenant-row batch itself (schema already ensured, its 30 s cache cleared)
  t.db.batch = async (stmts) => {
    if (stmts.some((x) => x._sql === "SELECT id, name FROM tenants ORDER BY id")) throw boom();
    return batch(stmts);
  };
  for (const go of [() => t.post("tenants"), () => t.manifest(k)]) {
    _resetTenantForTests();
    const x = await go();
    replies.push(x.text);
    assert.deepEqual([x.status, x.json], [503, DB503], "tenantRows batch");
  }
  t.db.batch = batch;
  // the token route's own row read → 503 temporarily_unavailable, Google never asked
  const g0 = t.g.google().length, n0 = LOGS.length;
  failing(/^SELECT \* FROM connections WHERE id = \? AND tenant_id = \? AND disconnected = 0 AND pending = 0$/);
  const rr = await t.token(grant(t, ticket, dead));
  replies.push(rr.text);
  assert.deepEqual([rr.status, rr.json, t.g.google().length], [503, { error: "temporarily_unavailable" }, g0], "token row read");
  assert.deepEqual(LOGS.slice(n0), ["runner: token Error"], "the row read's own line");
  t.db.prepare = prep;
  failing(/^UPDATE connections SET disconnected = 1/);
  const u = await t.token(grant(t, ticket, dead));
  replies.push(u.text);
  assert.deepEqual([u.status, u.json], [503, { error: "temporarily_unavailable" }]);
  t.db.prepare = prep;
  assert.equal(connRows(t.db).find((x) => x.id === dead).disconnected, 0);
  assert.deepEqual((await t.token(grant(t, ticket, dead))).json, { error: "invalid_grant" }, "the next try marks it");
  assert.equal(connRows(t.db).find((x) => x.id === dead).disconnected, 1);
  assert.equal(replies.some((x) => x.includes(MK)), false, "D1 error text in a reply");
  assert.equal(LOGS.some((x) => x.includes(MK)), false, "D1 error text in the console");
  assert.ok(LOGS.some((x) => x === "runner: d1 Error"), "the capture saw the d1 line");
  assert.ok(LOGS.some((x) => x === "runner: token Error"), "the capture saw the token route's line");
});

test("[C-P10] the manifest call starts the partner's run (D1); /api/runner/progress takes only this run's ticket (no OIDC): a stage clock name while it builds, then built / pushed / failed; a wrong, expired or older run's ticket, an unknown name, two fields or a late report → refused, nothing saved; a failed start write never stops the manifest", async (tc) => {
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const k = await t.keyOf("beta");
  const run = () => t.db.q("SELECT tenant_id, state, step, started_at, updated_at FROM partner_runs");
  const iso = () => new Date().toISOString();
  const post = (ticket, body, o = {}) => t.call("POST", "/api/runner/progress", { token: null, origin: null, raw: true,
    ct: "application/x-www-form-urlencoded", headers: ticket === null ? {} : { Authorization: "Bearer " + ticket }, body, ...o });
  assert.deepEqual(run(), []);
  const m1 = (await t.manifest(k)).json, s1 = iso();
  assert.deepEqual(run(), [{ tenant_id: "beta", state: "running", step: null, started_at: s1, updated_at: s1 }]);
  tc.mock.timers.tick(60000);
  const jwks = t.g.calls.length;
  let r = await post(m1.ticket, "step=admob_fetch");
  assert.deepEqual([r.status, r.json], [200, { ok: true }]);
  assert.deepEqual(run(), [{ tenant_id: "beta", state: "running", step: "admob_fetch", started_at: s1, updated_at: iso() }]);
  assert.equal(t.g.calls.length, jwks, "no GitHub OIDC check");
  // the next hour's run: its manifest starts afresh; the older run's ticket (not yet expired) is refused
  tc.mock.timers.tick(3600000);
  const m2 = (await t.manifest(k)).json, s2 = iso();
  assert.deepEqual(run(), [{ tenant_id: "beta", state: "running", step: null, started_at: s2, updated_at: s2 }]);
  let snap = JSON.stringify(run());
  assert.deepEqual([(r = await post(m1.ticket, "step=ga4")).status, r.json.error], [409, "not_this_run"]);
  // refused before D1: no or a bad ticket (401), an unknown name or an odd form (400), not a form (415), too long (413)
  const [q] = m2.ticket.split(".");
  const payload = JSON.parse(Buffer.from(q, "base64url").toString());
  const forge = async (p, label = "rt1") => { const x = b64url(JSON.stringify(p)); return x + "." + (await sign(t.env, label, x)); };
  const n = t.db.statements.length;
  const bad = [[null, "step=ga4", 401], ["junk", "step=ga4", 401], [await forge({ ...payload, x: Math.floor(Date.now() / 1000) - 1 }), "step=ga4", 401],
    [await forge(payload, "rk1"), "step=ga4", 401], [await t.keyOf("beta"), "step=ga4", 401],
    [m2.ticket, "step=not_a_stage", 400], [m2.ticket, "step=", 400], [m2.ticket, "state=running", 400], [m2.ticket, "step=ga4&state=built", 400],
    [m2.ticket, "step=ga4&step=tabs", 400], [m2.ticket, "step=ga4&x=1", 400], [m2.ticket, "", 400], [m2.ticket, "python_start", 400]];
  for (const [tk, body, status] of bad) assert.equal((await post(tk, body)).status, status, body + " " + status);
  assert.equal((await post(m2.ticket, "step=ga4", { ct: "application/json" })).status, 415);
  assert.equal((await post(m2.ticket, "step=ga4&" + "p=x&".repeat(80))).status, 413);
  assert.equal(t.db.statements.length, n, "nothing asked of D1");
  // another partner's ticket (a valid one): only its own row could change, and it has none
  assert.deepEqual([(r = await post(await forge({ ...payload, t: "gamma" }), "state=failed")).status, r.json.error], [409, "not_this_run"]);
  assert.equal(JSON.stringify(run()), snap, "nothing saved");
  // this run to its end: a stage, built (a late stage refused), pushed (a late fail refused)
  const steps = [["step=ga4", 200], ["state=built", 200], ["step=tabs", 409], ["state=pushed", 200], ["state=failed", 409], ["step=ga4", 409]];
  for (const [body, status] of steps) {
    tc.mock.timers.tick(60000);
    assert.equal((await post(m2.ticket, body)).status, status, body);
  }
  assert.deepEqual(run(), [{ tenant_id: "beta", state: "pushed", step: null, started_at: s2, updated_at: new Date(Date.now() - 2 * 60000).toISOString() }], "the pushed report (2 refused after it); built cleared the stage");
  // a run that fails while it builds
  const m3 = (await t.manifest(k)).json;
  assert.equal((await post(m3.ticket, "step=ga4")).status, 200);
  assert.equal((await post(m3.ticket, "state=failed")).status, 200);
  assert.equal((await post(m3.ticket, "state=built")).status, 409);
  assert.deepEqual([run()[0].state, run()[0].step], ["failed", "ga4"], "a failure keeps the stage it stopped at");
  // the start write fails: the manifest still answers (the build is what matters), one fixed log line
  const prep = t.db.prepare.bind(t.db);
  t.db.prepare = (sql) => { if (/INSERT INTO partner_runs/.test(sql)) throw new Error("D1_ERROR: MK_RUN"); return prep(sql); };
  const before = LOGS.length;
  const m4 = await t.manifest(k);
  assert.deepEqual([m4.status, typeof m4.json.ticket], [200, "string"]);
  assert.deepEqual(LOGS.slice(before), ["runner: run Error"]);
  t.db.prepare = prep;
  assert.equal((await post(m4.json.ticket, "step=ga4")).status, 409, "its run never started: nothing to report into");
});

test("[C-D10] the broker never returns or logs a refresh token: token reply keys are exactly access_token/expires_in/token_type; manifest has no token, name, email or found; console output across the file holds no seeded token, ticket or row id", async (tc) => {
  const t = await broker(tc);
  const plain = fakeToken("rt");
  SECRETS.add(plain);
  const row = await t.seed({ tenant: "beta", products: ["admob", "ga4", "ads"], token: plain, consent_by: "partner@example.test",
    found: { admob: admobFound([[pub(3), ["com.example.beta"]]]), ga4: ga4Found([[123, "com.example.beta"]]), ads: adsFound([cust("9876500001", "com.example.beta")]) } });
  const m = await t.manifest(await t.keyOf("beta"));
  for (const s of [plain, "PLAIN", "@", "Demo", "found", "consent", "enc_token", "iv\""]) assert.equal(m.text.includes(s), false, s);
  const r = await t.token(grant(t, m.json.ticket, row));
  assert.deepEqual(Object.keys(r.json).sort(), ["access_token", "expires_in", "token_type"]);
  assert.equal(r.text.includes(plain), false);
  // every console line of this file (failures included) holds no secret
  assert.ok(LOGS.length > 0, "the capture works (JWKS failures were logged)");
  const all = LOGS.join("\n");
  for (const s of SECRETS) assert.equal(all.includes(s), false, "a seeded secret in the console");
  assert.equal(/@|PLAIN|eyJ/.test(all), false);
});
