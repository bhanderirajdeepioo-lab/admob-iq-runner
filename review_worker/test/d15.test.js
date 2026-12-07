// D15 (plan §3, 3 Dec): one tap Connect = data. A partner's OWN Connect makes the AdMob accounts it read that partner's,
// never another company's or the root build's; (D27b, 5 Dec) the owner's Connect on a partner's line does the same, on the
// root's line nothing. Synthetic only. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import {
  setupRoots, seedTenants, seedUser, seedRow, partnerCookie, mockGoogle, mockGh, ghKey, ghJwt, connectFlow, fixture, apiOf, appId, fakeToken, pub,
  rootsSite, ACCOUNTS, OWNER, CN_OK
} from "./harness.js";
import { API, RESCAN_ACTOR } from "../src/connect.js";
import { sign } from "../src/google.js";

const Z = "https://zeta.example.test", ADMIN_Z = "admin-z@example.test";
const mine = (t, id) => t.db.q("SELECT account_id FROM tenant_accounts WHERE tenant_id = ? ORDER BY account_id", id).map((r) => r.account_id);
const autos = (t) => t.db.q("SELECT actor, tenant_id, detail FROM audit_log WHERE action = 'accounts_auto'");

/** Google answers three AdMob accounts: pub(9) (nobody's), pub(1) (the root build's) and pub(3) (beta's). */
function threeAccounts() {
  const fx = { ...fixture({ mark: "Zeta" }) };
  for (const acct of [pub(1), pub(3)]) {
    fx[`${API.ADMOB}/accounts/${acct}/apps`] = { apps: [{ appId: appId(1, acct), platform: "ANDROID", linkedAppInfo: { appStoreId: "com.example.x" + acct.slice(-1), displayName: "X" } }] };
    fx[`${API.ADMOB}/accounts/${acct}/adUnits`] = { adUnits: [] };
  }
  fx[`${API.ADMOB}/accounts`] = { account: [pub(9), pub(1), pub(3)].map((a) => ({ name: "accounts/" + a, publisherId: a, currencyCode: "USD" })) };
  return fx;
}

/** setupRoots (alpha = root with ACCOUNTS, beta = [pub(3)]) + tenants with no account: zeta (its partner_admin), eta. */
async function world(o = {}) {
  const t = await setupRoots(o);
  await seedTenants(t.db, [{ id: "zeta", name: "Zeta Demo", host: "zeta.example.test", accounts: [] },
    { id: "eta", name: "Eta Demo", host: "eta.example.test", accounts: [] }]);
  await seedUser(t.db, { email: ADMIN_Z, role: "partner_admin", tenants: ["zeta"] });
  t.ck = await partnerCookie(t.env, { email: ADMIN_Z, host: "zeta.example.test", tenant: "zeta" });
  return t;
}

test("[C-P4] a partner's own Connect makes the AdMob accounts it read that partner's, never another company's or the root's; the partner job then picks it", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });
  assert.match(f.callback.headers.get("location"), CN_OK);
  assert.deepEqual(f.scans.map((r) => r.status), [200]);
  assert.deepEqual(mine(t, "zeta"), [pub(9)], "only the account no company has");
  assert.deepEqual(mine(t, "beta"), [pub(3)], "beta keeps its account");
  assert.deepEqual(mine(t, "alpha"), [...ACCOUNTS].sort(), "the root keeps its accounts");
  assert.deepEqual(f.list.accounts, [pub(9)], "Kya mila knows which accounts are this company's");
  const a = autos(t);
  assert.equal(a.length, 1);
  assert.deepEqual([a[0].actor, a[0].tenant_id, JSON.parse(a[0].detail).accounts], [ADMIN_Z, "zeta", [pub(9)]]);

  // the partner job lists zeta with no owner step (≥ 1 account, none in the root build, a live AdMob row)
  tc.mock.restoreAll();
  const key = await ghKey();
  mockGh(tc, key);
  const r = await t.call("POST", "/api/runner/tenants", { token: null, origin: null, headers: { Authorization: "Bearer " + (await ghJwt(key)) } });
  assert.equal(r.status, 200);
  assert.ok(r.json.keys.includes(await sign(t.env, "rk1", "zeta")), "zeta is built");
});

test("[C-P4][C-U10] the owner's Connect on the root's line assigns nothing; a re-scan never takes another company's account; no root list = nothing", async (tc) => {
  const t = await world();
  // the owner's line of the root company (alpha): its build is not the partner job's, so nothing joins anywhere
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const o = await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] });
  assert.deepEqual(o.scans.map((r) => r.status), [200]);
  assert.deepEqual([mine(t, "alpha"), mine(t, "eta"), mine(t, "zeta")], [[...ACCOUNTS].sort(), [], []]);
  assert.equal(autos(t).length, 0);

  // pub(9) already eta's (as if set by the owner): zeta's Connect does not take it, and gets nothing else
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('eta', ?)").run(pub(9));
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });
  assert.deepEqual(f.scans.map((r) => r.status), [200]);
  assert.deepEqual(mine(t, "zeta"), []);
  assert.deepEqual(mine(t, "eta"), [pub(9)]);
  assert.equal(autos(t).length, 0);

  // the root build's account list unreadable: nothing is assigned (fails closed)
  t.db.sqlite.prepare("DELETE FROM tenant_accounts WHERE tenant_id = 'eta'").run();
  delete t.assets.files["/_accounts.json"];
  t.resetCaches();
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const n = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });
  assert.deepEqual(n.scans.map((r) => r.status), [200]);
  assert.deepEqual(mine(t, "zeta"), []);
  assert.equal(autos(t).length, 0);
});

test("[C-P4] Kya mila marks each AdMob account: this company's ✅ or another company's (D27b: the owner's line of a partner too); the root company's lines show no mark", () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  // (D23) cnFound + the helpers drawn before it (pills, app lines, names); an account the page has no name for is "AdMob account"
  // (numbered when the login has 2+), its id only in the login's IDs fold
  const src = html.slice(html.indexOf("const cnP="), html.indexOf("function cnBlock("));
  const ctx = { puE: (v) => String(v), cnN: (n, one, many) => n + " " + (n === 1 ? one : many), cnHas: (o, k) => !!o && k in o,
    appIconId: () => "<i></i>", appIcon: () => "<i></i>", CNS: { rows: {} }, cnRootId: () => "alpha", ME: { admin_api: true }, puTName: (id) => id };
  vm.runInNewContext(src + ";this.cnFound=cnFound;this.cnMark=cnMark;", ctx);
  const it = { product: "admob", found: { error: null, truncated: false, accounts: [{ id: pub(9), apps_total: 0, ad_units_total: 0, apps: [] },
    { id: pub(3), apps_total: 0, ad_units_total: 0, apps: [] }] } };
  for (const owner_made of [false, true]) {
    const out = ctx.cnFound(it, {}, ctx.cnMark({ owner_made }, { accounts: [pub(9)] }, "zeta"));
    assert.match(out, /<span>🏢 AdMob account 1<\/span><span class="pill p-g">✅ is company me juda<\/span>/);
    assert.match(out, /<span>🏢 AdMob account 2<\/span><span class="pill p-y">is company me nahi juda<\/span><span class="cn-why">kisi aur company ka account<\/span>/);
    assert.ok(!out.includes(pub(9)) && !out.includes(pub(3)));
  }
  assert.equal(ctx.cnMark({ owner_made: true }, { accounts: [pub(9)] }, "alpha"), null, "the root company's own line");
  assert.doesNotMatch(ctx.cnFound(it, {}, null), /company me/);
});

test("[C-P4][C-U3] a locked partner (no data yet): its partner_admin gets the page code and Connect; a viewer gets the page code only (the lock card is drawn client-side), never a data byte", async () => {
  const t = await world();
  const VIEW_Z = "view-z@example.test";
  await seedUser(t.db, { email: VIEW_Z, role: "partner_viewer", tenants: ["zeta"] });
  const cv = await partnerCookie(t.env, { email: VIEW_Z, host: "zeta.example.test", tenant: "zeta" });
  const get = (p, cookie) => t.raw("GET", p, { base: Z, token: null, cookie, accept: "text/html" });
  for (const p of ["/", "/index.html", "/manifest.webmanifest"]) assert.equal((await get(p, t.ck)).status, 200, p);
  assert.equal((await t.call("GET", "/api/connect/list", { base: Z, token: null, cookie: t.ck })).status, 200);
  for (const p of ["/sec/_core.json.gz", "/_accounts.json", "/dashboard.json.gz", "/api/config/status"]) assert.equal((await get(p, t.ck)).status, 404, p);
  assert.equal((await get("/", cv)).status, 200, "a viewer: the page code (it draws the lock card); every data file below stays closed");
  for (const p of ["/sec/_core.json.gz", "/_accounts.json", "/dashboard.json.gz"]) assert.equal((await get(p, cv)).status, 404, p);
  assert.equal((await t.call("GET", "/api/connect/list", { base: Z, token: null, cookie: cv })).status, 404);
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  assert.match(html, /if\(cnAllowed\(\)&&!ME\.admin_api\)\{ cnBoot\(true\);[^\n]*cnCard\(\); cnEnsure\(\); return; \}/, "the locked page shows Connect to a partner_admin");
});

test("[C-P4] an account the owner took away is never auto-joined again; a re-scan writes no second audit row; the root tenant's own admin joins nothing", async (tc) => {
  const t = await world();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });
  assert.deepEqual(mine(t, "zeta"), [pub(9)]);
  // the same tenant connects again: nothing new, no second audit row
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });
  assert.deepEqual([mine(t, "zeta"), autos(t).length], [[pub(9)], 1]);
  // the owner takes it away: the next Connect does not take it back
  t.db.sqlite.prepare("DELETE FROM tenant_accounts WHERE tenant_id = 'zeta'").run();
  t.resetCaches();
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });
  assert.deepEqual([mine(t, "zeta"), autos(t).length], [[], 1]);

  // the root tenant (alpha) with a partner_admin: its Connect joins nothing (its build is not the partner job's)
  const u = await world();
  const ADMIN_A = "admin-a@example.test", A = "https://" + u.db.q("SELECT host FROM tenants WHERE id = 'alpha'")[0].host;
  await seedUser(u.db, { email: ADMIN_A, role: "partner_admin", tenants: ["alpha"] });
  const ca = await partnerCookie(u.env, { email: ADMIN_A, host: new URL(A).host, tenant: "alpha" });
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(u, tc, { g, base: A, cookie: ca, products: ["admob"] });
  assert.deepEqual(f.scans.map((r) => r.status), [200]);
  assert.deepEqual([mine(u, "alpha"), mine(u, "zeta"), autos(u).length], [[...ACCOUNTS].sort(), [], 0]);
});

test("[C-U10][C-U18] the owner's Connect on a partner's line joins the AdMob accounts no company holds, as the partner's own Connect does; never another company's or the root build's; the partner job then builds it from that line — its AdMob, and (D31) its GA4 and Google Ads on the owner road", async (tc) => {
  // the root build's apps list + beta's whole scan: every other company's apps are known (D26), so the owner road is open
  const t = await world({ files: { ...rootsSite(), "/_apps.json": JSON.stringify(["com.example.alpha"]) } });
  await seedRow(t, { tenant: "beta", products: ["admob"], found: { admob: { at: "2026-10-01T00:00:00.000Z", error: null, truncated: false,
    accounts: [{ id: pub(3), apps: [{ id: appId(1, pub(3)), platform: "ANDROID", store_id: "com.example.x3", name: "X" }] }] } } });
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const o = await connectFlow(t, tc, { g, tenant: "eta", products: ["admob", "ga4", "ads"] });
  assert.deepEqual(o.scans.map((r) => r.status), [200, 200, 200]);
  assert.deepEqual([mine(t, "eta"), mine(t, "beta"), mine(t, "alpha")], [[pub(9)], [pub(3)], [...ACCOUNTS].sort()], "only the account no company has");
  const [row] = o.ids;
  assert.equal(t.db.q("SELECT owner_made FROM connections WHERE id = ?", row)[0].owner_made, 1);
  assert.deepEqual(autos(t).map((a) => [a.actor, a.tenant_id, JSON.parse(a.detail)]), [[OWNER, "eta", { row, accounts: [pub(9)] }]]);

  // the partner job picks eta with no other step and builds it from the owner's line: its AdMob; its GA4 (the property whose
  // every Android stream is eta's app) and its Ads (eta's apps' rows only: ads_owner + ads_apps), never eta's own Ads road
  tc.mock.restoreAll();
  const key = await ghKey();
  mockGh(tc, key);
  const post = async (name, body) => t.call("POST", "/api/runner/" + name, { token: null, origin: null, headers: { Authorization: "Bearer " + (await ghJwt(key)) }, body });
  const k = await sign(t.env, "rk1", "eta");
  const l = await post("tenants");
  assert.equal(l.status, 200);
  assert.ok(l.json.keys.includes(k), "eta is built");
  const m = await post("manifest", { key: k });
  assert.equal(m.status, 200, m.text);
  assert.deepEqual([m.json.admob, m.json.ga4, m.json.ga4_props, m.json.ads, m.json.ads_logins], [[{ account_id: pub(9), refresh_token: row }], { [row]: row }, ["1"], null, []]);
  assert.deepEqual([m.json.ads_owner, m.json.ads_apps], [[{ refresh_token: row, login_customer_id: "9876500001" }], ["com.example.alphaZeta", "com.example.betaZeta"]]);
});

test("[C-U10] the owner's line of a partner: an account the owner took away stays away — on the owner's next Connect and on the partner job's re-scan", async (tc) => {
  const t = await world();
  const key = await ghKey();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  await connectFlow(t, tc, { g, tenant: "eta", products: ["admob"] });
  assert.deepEqual([mine(t, "eta"), autos(t).length], [[pub(9)], 1]);
  // the owner takes it away: the owner's next Connect (another Gmail that sees it too) does not take it back
  t.db.sqlite.prepare("DELETE FROM tenant_accounts WHERE tenant_id = 'eta'").run();
  t.resetCaches();
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const o = await connectFlow(t, tc, { g, tenant: "eta", products: ["admob"] });
  assert.deepEqual(o.scans.map((r) => r.status), [200]);
  assert.deepEqual([mine(t, "eta"), autos(t).length], [[], 1]);
  // nor the partner job's hourly re-scan of both owner's lines once they are due again
  t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.admob.at', ?) WHERE tenant_id = 'eta'")
    .run(new Date(Date.now() - 25 * 3600000).toISOString());
  const r = await t.call("POST", "/api/runner/rescan", { token: null, origin: null, headers: { Authorization: "Bearer " + (await ghJwt(key)) } });
  assert.deepEqual(r.json, { ok: true, due: 2, done: 2, failed: 0, left: 0 }, r.text);
  assert.deepEqual([mine(t, "eta"), autos(t).length], [[], 1]);
});

test("[C-U10] the partner job's re-scan of the owner's line of a partner joins as a partner's own line does (actor partner-job)", async (tc) => {
  const t = await world();
  const key = await ghKey();
  mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const id = await seedRow(t, { tenant: "zeta", products: ["admob"], owner_made: true, token: fakeToken("rt") });
  const r = await t.call("POST", "/api/runner/rescan", { token: null, origin: null, headers: { Authorization: "Bearer " + (await ghJwt(key)) } });
  assert.deepEqual(r.json, { ok: true, due: 1, done: 1, failed: 0, left: 0 }, r.text);
  assert.deepEqual([mine(t, "zeta"), mine(t, "beta"), mine(t, "alpha")], [[pub(9)], [pub(3)], [...ACCOUNTS].sort()]);
  assert.deepEqual(autos(t).map((a) => [a.actor, a.tenant_id, JSON.parse(a.detail)]), [[RESCAN_ACTOR, "zeta", { row: id, accounts: [pub(9)] }]]);
});

test("[C-U10] a company already holding a root-build account gets no more on its own; an account the owner's own list gave and then took away stays away", async (tc) => {
  // zeta holds pub(1), an account of the root build (its run gate "root": the owner sorts it out by hand): the owner's Connect on
  // zeta's line joins nothing more, not even pub(9) that no company holds
  const t = await world();
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('zeta', ?)").run(pub(1));
  t.resetCaches();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const o = await connectFlow(t, tc, { g, tenant: "zeta", products: ["admob"] });
  assert.deepEqual(o.scans.map((r) => r.status), [200]);
  assert.deepEqual([mine(t, "zeta"), mine(t, "eta"), autos(t).length], [[pub(1)], [], 0]);

  // eta: the owner's list gave it pub(9), then took it away (two accounts_set rows): the owner's next Connect does not take it back
  const u = await world();
  for (const accounts of [[pub(9)], []]) {
    const r = await u.call("POST", "/api/admin/tenant_accounts", { token: u.tokens.owner, body: { tenant: "eta", accounts } });
    assert.equal(r.status, 200, r.text);
  }
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const p = await connectFlow(u, tc, { g, tenant: "eta", products: ["admob"] });
  assert.deepEqual(p.scans.map((r) => r.status), [200]);
  assert.deepEqual([mine(u, "eta"), autos(u).length], [[], 0]);
});

test("[C-U10] Kya mila on the owner's line of a partner marks each AdMob account (this company's ✅ or another's) as on the partner's own line; the root company's lines carry none", () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  const src = html.slice(html.indexOf("const CNS="), html.indexOf("function cnCard("));
  const ctx = { puE: (v) => String(v), ME: { admin_api: true }, appIconId: () => "<i></i>", appIcon: () => "<i></i>", fmtDY: (d) => d,
    cnRootId: () => "alpha", cnOwnRoot: () => "alpha", puApi: () => null };   // (D26b: the owner card's root, as the page has it)
  vm.runInNewContext(src + ";this.cnBlock=cnBlock;this.CNS=CNS;", ctx);
  const acc = (n) => ({ id: pub(n), apps_total: 0, ad_units_total: 0, apps: [] });
  const line = (owner_made) => ({ id: "r" + Number(owner_made), gmail: "g@example.test", consent_by: OWNER, consent_at: "2026-12-05", owner_made, disconnected: false,
    items: [{ product: "admob", state: "ok", text: "ok", found: { error: null, truncated: false, accounts: [acc(9), acc(3)] } }] });
  for (const [tid, owner_made, marked] of [["zeta", true, true], ["zeta", false, true], ["alpha", true, false], ["alpha", false, false]]) {
    ctx.CNS.by[tid] = { products: [{ id: "admob", label: "AdMob" }], reasons: {}, accounts: [pub(9)], connections: [line(owner_made)] };
    const out = ctx.cnBlock(tid);
    assert.equal(out.includes("✅ is company me juda") && out.includes("is company me nahi juda"), marked, `${tid} owner_made=${owner_made}`);
    if (!marked) assert.doesNotMatch(out, /company me/);
  }
});
