// D17b: the partner job's hourly re-scan (POST /api/runner/rescan, GitHub OIDC) through the real Worker entry. node --test
// Synthetic only: the root tenant alpha, the partners beta / zeta, hosts *.example.test, fake tokens (fakeToken), the
// fixture's AdMob account pub(9) (nobody's). GitHub's JWKS, Google's token endpoint and the APIs are a strict fetch mock.
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, seedTenants, seedRow, seedOff, mockGoogle, ghKey, ghJwt, fixture, apiOf, fakeToken, pub } from "./harness.js";
import { API, LIMITS, RESCAN_ACTOR } from "../src/connect.js";
import { REG } from "../src/sections.js";

const H = 3600000, DAY = 24 * H;
const ago = (ms) => new Date(Date.now() - ms).toISOString();
const okAt = (at) => ({ at, error: null, truncated: false, accounts: [] });

/** setupRoots (alpha = the root, beta = [pub(3)]) + zeta (a new partner, no account) + the mock; t.seed names each row's token. */
async function world(tc, api) {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "zeta", name: "Zeta Demo", host: "zeta.example.test", accounts: [] }]);
  const key = await ghKey();
  t.g = mockGoogle(tc, { api: api || apiOf(fixture({ mark: "Zeta" })) }, { gh: key });
  t.rescan = async (auth = true) => t.call("POST", "/api/runner/rescan",
    { token: null, origin: null, headers: auth ? { Authorization: "Bearer " + (await ghJwt(key)) } : {} });
  const names = {};
  t.seed = async (name, row) => {
    const token = fakeToken("rt");
    names[token] = name;
    return seedRow(t, { ...row, token });
  };
  t.order = () => t.g.refreshes().map((c) => [names[c.form.refresh_token], c.form.scope]);
  return t;
}
const SC = (p) => REG.connect[p].scopes.join(" ");
const autos = (t) => t.db.q("SELECT actor, tenant_id, detail FROM audit_log WHERE action = 'accounts_auto'");

test("[C-P7] rescan scans every due item of every partner's live line, oldest look first; a new AdMob account joins as in D15 (actor partner-job); never the root's lines, a disconnected line, a not-due item or a section turned off", async (tc) => {
  const t = await world(tc);
  await t.seed("root", { tenant: "alpha", products: ["admob"], owner_made: true });   // the root company: its build is not the job's
  const zid = await t.seed("zeta", { tenant: "zeta", products: ["admob"] });         // never looked at → first
  const bid = await t.seed("beta", { tenant: "beta", products: ["admob", "ga4"], found: { admob: okAt(ago(12 * H)), ga4: okAt(ago(2 * DAY)) } });
  await t.seed("beta-owner", { tenant: "beta", products: ["ga4"], owner_made: true,   // the owner's line for a partner: due 1 h after a fail
    found: { ga4: { at: ago(2 * H), error: "network", truncated: false, accounts: [] } } });
  await t.seed("off", { tenant: "beta", products: ["ads"] });                        // its section (roas) is off for beta: its page never scans it
  await seedOff(t.db, "beta", REG.connect.ads.section);
  await t.seed("gone", { tenant: "zeta", products: ["admob"], disconnected: true });
  const before = Object.fromEntries(t.db.q("SELECT id, found_json FROM connections").map((r) => [r.id, JSON.parse(r.found_json)]));

  const r = await t.rescan();
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(r.json, { ok: true, due: 3, done: 3, failed: 0, left: 0 });
  assert.deepEqual(t.order(), [["zeta", SC("admob")], ["beta", SC("ga4")], ["beta-owner", SC("ga4")]], "oldest look first, only due items");
  const found = (id) => JSON.parse(t.db.q("SELECT found_json FROM connections WHERE id = ?", id)[0].found_json);
  assert.deepEqual(found(bid).admob, before[bid].admob, "a not-due item is left alone");
  assert.notEqual(found(bid).ga4.at, before[bid].ga4.at);
  assert.deepEqual(found(zid).admob.accounts.map((a) => a.id), [pub(9)]);
  // D15: the account nobody has becomes zeta's, the audit actor is the job
  assert.deepEqual(t.db.q("SELECT account_id FROM tenant_accounts WHERE tenant_id = 'zeta'"), [{ account_id: pub(9) }]);
  assert.deepEqual(autos(t).map((a) => [a.actor, a.tenant_id, JSON.parse(a.detail)]), [[RESCAN_ACTOR, "zeta", { row: zid, accounts: [pub(9)] }]]);
  assert.equal(RESCAN_ACTOR, "partner-job");
  assert.deepEqual(t.g.unexpected, []);

  // an hour later nothing is due: no Google call at all
  const n = t.g.calls.length;
  const again = await t.rescan();
  assert.deepEqual(again.json, { ok: true, due: 0, done: 0, failed: 0, left: 0 });
  assert.equal(t.g.calls.length, n);
});

test("[C-P7] one call starts at most RESCAN_MAX (12) item scans; the rest wait for the next call; one item's failure never stops the rest", async (tc) => {
  const fx = apiOf(fixture({ mark: "Zeta" }));
  let accountsCalls = 0, t = null;
  // the 2nd scan's save fails (the next D1 call after its AdMob read): that item is counted failed, the loop goes on
  t = await world(tc, (url) => {
    if (url.split("?")[0] === `${API.ADMOB}/accounts` && ++accountsCalls === 2) t.db.failNext = new Error("D1_ERROR: test");
    return fx(url);
  });
  const lines = [];
  for (const k of ["error", "warn", "log"]) tc.mock.method(console, k, (...a) => lines.push(a.map(String).join(" ")));
  assert.equal(LIMITS.RESCAN_MAX, 12);
  for (let i = 0; i < 14; i++) await t.seed("z" + i, { tenant: "zeta", products: ["admob"], created_at: `2026-10-01T00:00:${String(i).padStart(2, "0")}.000Z` });
  const r = await t.rescan();
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(r.json, { ok: true, due: 14, done: 11, failed: 1, left: 2 });
  assert.equal(t.g.refreshes().length, 12);
  assert.deepEqual(lines, ["connect: rescan Error"], "a fixed line: no token, row or account");
  // the next call takes the two left; the failed one ("stopped") waits 24 h like a stopped page scan
  const next = await t.rescan();
  assert.deepEqual(next.json, { ok: true, due: 2, done: 2, failed: 0, left: 0 });
  assert.deepEqual((await t.rescan()).json, { ok: true, due: 0, done: 0, failed: 0, left: 0 });
});

test("[C-P7] no item scan starts after RESCAN_MS (60 s) in one call", async (tc) => {
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const fx = apiOf(fixture({ mark: "Zeta" }));
  const t = await world(tc, (url) => {
    if (url.split("?")[0] === `${API.ADMOB}/accounts`) tc.mock.timers.tick(LIMITS.RESCAN_MS + 1000);   // every scan takes over a minute
    return fx(url);
  });
  for (let i = 0; i < 3; i++) await t.seed("z" + i, { tenant: "zeta", products: ["admob"] });
  assert.deepEqual((await t.rescan()).json, { ok: true, due: 3, done: 1, failed: 0, left: 2 });
  assert.equal(t.g.refreshes().length, 1);
});

test("[C-P7] rescan without the job's OIDC token → 401; no root account list → 503 root_unavailable; GET → 405: nothing scanned either way", async (tc) => {
  const t = await world(tc);
  await t.seed("zeta", { tenant: "zeta", products: ["admob"] });
  const snap = JSON.stringify(t.db.q("SELECT * FROM connections"));
  const r = await t.rescan(false);
  assert.deepEqual([r.status, r.json.error], [401, "unauthorized"]);
  const get = await t.call("GET", "/api/runner/rescan", { token: null, origin: null });
  assert.equal(get.status, 405);
  delete t.assets.files["/_accounts.json"];
  t.resetCaches();
  const n = await t.rescan();
  assert.deepEqual([n.status, n.json.error], [503, "root_unavailable"]);
  assert.deepEqual(t.g.calls, [], "no Google call");
  assert.equal(JSON.stringify(t.db.q("SELECT * FROM connections")), snap);
});
