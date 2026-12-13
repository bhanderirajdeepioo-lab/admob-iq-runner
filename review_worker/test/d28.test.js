// D28 (C-U11): a Connect line waits for its "✅ Haan, jodo" — nothing is used from it until then (no AdMob account joins,
// no app is noted, the partner job never builds it — D28c: its hourly re-scan reads it, nothing joins — its token is never
// handed out); "✋ Nahi" removes it.
// Synthetic only: alpha = the root (ACCOUNTS), beta = [pub(3)], zeta / eta = partners with no account yet. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { setupRoots, rootsSite, seedTenants, seedUser, seedRow, partnerCookie, mockGoogle, mockGh, ghKey, ghJwt, connectFlow, fixture, apiOf, appId, pub, fakeToken, ACCOUNTS, OWNER } from "./harness.js";
import { b64url } from "./jwt.js";
import { REG } from "../src/sections.js";
import { API } from "../src/connect.js";
import { sign } from "../src/google.js";
import { RUNNER } from "../src/runner.js";

const Z = "https://zeta.example.test", ADMIN_Z = "admin-z@example.test";
const GATE_CONFIRM = "AdMob Connect pakka karna baaki — \"Pakka karein\" ke baad agle run (har ghante :30 IST pe) me pehla data banega.";
const mine = (t, id) => t.db.q("SELECT account_id FROM tenant_accounts WHERE tenant_id = ? ORDER BY account_id", id).map((r) => r.account_id);
const audit = (t, action) => t.db.q("SELECT actor, tenant_id, detail FROM audit_log WHERE action = ? ORDER BY id", action).map((a) => [a.actor, a.tenant_id, JSON.parse(a.detail)]);
const pend = (t, id) => (t.db.q("SELECT pending FROM connections WHERE id = ?", id)[0] || {}).pending;
const apps = (t, id) => t.db.q("SELECT COUNT(*) AS n FROM tenant_apps WHERE tenant_id = ?", id)[0].n;
const P = (t) => ({ base: Z, token: null, cookie: t.ck, origin: Z });   // zeta's partner_admin on zeta's host
const O = (t) => ({ token: t.tokens.owner });                          // the owner on the owner host
const line = (r, id) => r.json.connections.find((x) => x.id === id);
const answer = (t, how, id, as) => t.call("POST", "/api/connect/" + how, { ...as, body: { id } });
const job = async (t, key, name, body) => t.call("POST", "/api/runner/" + name, { token: null, origin: null, headers: { Authorization: "Bearer " + (await ghJwt(key)) }, body });
const tenantRow = async (t, id) => (await t.call("GET", "/api/admin/tenants", O(t))).json.tenants.find((x) => x.id === id);
const due = (t, id) => t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.admob.at', ?) WHERE id = ?")
  .run(new Date(Date.now() - 25 * 3600000).toISOString(), id);

/** Google answers three AdMob accounts: pub(9) (nobody's), pub(1) (the root build's) and pub(3) (beta's) — as d15.test.js. */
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
async function world() {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "zeta", name: "Zeta Demo", host: "zeta.example.test", accounts: [] },
    { id: "eta", name: "Eta Demo", host: "eta.example.test", accounts: [] }]);
  await seedUser(t.db, { email: ADMIN_Z, role: "partner_admin", tenants: ["zeta"] });
  t.ck = await partnerCookie(t.env, { email: ADMIN_Z, host: "zeta.example.test", tenant: "zeta" });
  return t;
}

test("[C-U11] a new Connect line waits for its \"Haan\": back from Google to its own box (?cn=ok&row=<id>); its scans run (the box shows what they found) but nothing joins, no app is noted, the partner job never builds it — its hourly re-scan reads it again once due (D28c: the box stays fresh) and still nothing joins; its marks say what Haan does", async (tc) => {
  const t = await world();
  const key = await ghKey();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob", "ga4", "ads"], confirm: false });
  const [id] = f.ids;
  assert.equal(f.callback.headers.get("location"), "/?cn=ok&row=" + id);
  assert.deepEqual(f.scans.map((r) => r.status), [200, 200, 200]);
  assert.equal(pend(t, id), 1);
  assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto"), apps(t, "zeta")], [[], [], 0], "nothing joined, no app noted");
  const c = line({ json: f.list }, id);
  assert.equal(c.pending, true);
  assert.ok(c.items.every((it) => it.state === "ok" && it.found), "every product read: the box has what it found");
  // the partner's page: the root build's account is just another company's (the root build is never named there)
  assert.deepEqual(c.marks, { [pub(9)]: "join", [pub(1)]: "other", [pub(3)]: "other" });
  // the owner's page of zeta: the same line, the root build's account said as it is
  assert.deepEqual(line(await t.call("GET", "/api/connect/list?tenant=zeta", O(t)), id).marks, { [pub(9)]: "join", [pub(1)]: "root", [pub(3)]: "other" });
  // its next step and run line: connected, its "Haan" not given yet
  assert.deepEqual((await tenantRow(t, "zeta")).run, { lines: [GATE_CONFIRM], k: "confirm" });
  // the partner job: zeta is not built; once due, its line is read again (D28c) — and still nothing joins, it still waits
  const l = await job(t, key, "tenants");
  assert.equal(l.status, 200, l.text);
  assert.equal(l.json.keys.includes(await sign(t.env, "rk1", "zeta")), false);
  due(t, id);
  const at = () => JSON.parse(t.db.q("SELECT found_json FROM connections WHERE id = ?", id)[0].found_json).admob.at;
  const was = at();
  const r = await job(t, key, "rescan");
  assert.deepEqual(r.json, { ok: true, due: 1, done: 1, failed: 0, left: 0 }, r.text);
  assert.notEqual(at(), was, "read again: the box stays fresh");
  assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto"), apps(t, "zeta"), pend(t, id)], [[], [], 0, 1], "still nothing joined, no app noted, still waiting");
  assert.equal((await job(t, key, "tenants")).json.keys.includes(await sign(t.env, "rk1", "zeta")), false, "still not built");
});

test("[C-U11] a company that already holds its account (the owner's list) still waits on its only AdMob line's Haan: not built, no app noted, run line \"pakka karna baaki\"; Haan → built, apps noted", async (tc) => {
  const t = await world();
  const key = await ghKey();
  assert.equal((await t.call("POST", "/api/admin/tenant_accounts", { ...O(t), body: { tenant: "zeta", accounts: [pub(9)] } })).status, 200);
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  assert.deepEqual(line({ json: f.list }, id).marks, { [pub(9)]: "this", [pub(1)]: "other", [pub(3)]: "other" });
  const k = await sign(t.env, "rk1", "zeta");
  assert.equal((await job(t, key, "tenants")).json.keys.includes(k), false, "its only AdMob line waits: not built");
  assert.equal((await job(t, key, "manifest", { key: k })).status, 404);
  assert.equal(apps(t, "zeta"), 0, "the waiting line's listing notes no app of the account zeta holds");
  assert.deepEqual((await tenantRow(t, "zeta")).run, { lines: [GATE_CONFIRM], k: "confirm" });
  assert.equal((await answer(t, "confirm", id, P(t))).status, 200);
  assert.ok((await job(t, key, "tenants")).json.keys.includes(k), "built from the next run");
  assert.ok(apps(t, "zeta") > 0, "its apps noted on Haan");
  assert.equal((await tenantRow(t, "zeta")).run.k, "wait");
  assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto")], [[pub(9)], []], "nothing more joined: pub(9) was its own");
});

test("[C-U11] \"✅ Haan, jodo\": the line is used from then on — what its marks said \"judega\" joins (D15 rules, audited as who said Haan), its apps are noted, the partner job builds it; a second Haan changes nothing", async (tc) => {
  const t = await world();
  const key = await ghKey();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  const r = await answer(t, "confirm", id, P(t));
  assert.equal(r.status, 200, r.text);
  assert.equal(r.json.confirmed, 1);
  assert.deepEqual(["pending" in line(r, id), "marks" in line(r, id)], [false, false]);
  assert.deepEqual(r.json.accounts, [pub(9)], "Kya mila knows which accounts are this company's now");
  assert.equal(pend(t, id), 0);
  assert.deepEqual([mine(t, "zeta"), mine(t, "beta"), mine(t, "alpha")], [[pub(9)], [pub(3)], [...ACCOUNTS].sort()]);
  assert.deepEqual(audit(t, "connect_confirm"), [[ADMIN_Z, "zeta", { row: id }]]);
  assert.deepEqual(audit(t, "accounts_auto"), [[ADMIN_Z, "zeta", { row: id, accounts: [pub(9)] }]]);
  assert.ok(apps(t, "zeta") > 0, "its apps noted (D17b)");
  // the partner job builds zeta from this line
  const k = await sign(t.env, "rk1", "zeta");
  assert.ok((await job(t, key, "tenants")).json.keys.includes(k));
  const m = await job(t, key, "manifest", { key: k });
  assert.equal(m.status, 200, m.text);
  assert.deepEqual(m.json.admob, [{ account_id: pub(9), refresh_token: id }]);
  // a second Haan: nothing more
  const again = await answer(t, "confirm", id, P(t));
  assert.deepEqual([again.status, again.json.confirmed], [200, 0]);
  assert.deepEqual([audit(t, "connect_confirm").length, audit(t, "accounts_auto").length], [1, 1]);
});

test("[C-U11] \"✋ Nahi, galti se hua — hatao\" removes the line as a Disconnect does (its audit row says it never got its Haan) and nothing joins; a box closed unanswered leaves it waiting, on every later page load too", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  for (let i = 0; i < 2; i++) assert.equal(line(await t.call("GET", "/api/connect/list", P(t)), id).pending, true, "still waiting");
  assert.deepEqual(mine(t, "zeta"), []);
  const r = await answer(t, "delete", id, P(t));
  assert.deepEqual([r.status, r.json.deleted], [200, 1], r.text);
  assert.deepEqual(t.db.q("SELECT id FROM connections WHERE tenant_id = 'zeta'"), []);
  assert.deepEqual(audit(t, "disconnect"), [[ADMIN_Z, "zeta", { row: id, pending: 1 }]]);
  assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto"), audit(t, "connect_confirm"), apps(t, "zeta")], [[], [], [], 0]);
  // a confirmed line's Disconnect: its audit row as before
  const k = await seedRow(t, { tenant: "zeta", products: ["admob"] });
  assert.equal((await answer(t, "delete", k, P(t))).status, 200);
  assert.deepEqual(audit(t, "disconnect")[1], [ADMIN_Z, "zeta", { row: k }]);
});

test("[C-U11] only who may Disconnect a line answers for it: the owner any line (D27b: its own line of a partner joins as the partner's does); a partner_admin its company's own lines — never the owner's line, never another company's; a viewer none", async (tc) => {
  const t = await world();
  const VIEW_Z = "view-z@example.test", ADMIN_B = "admin-b@example.test", B = "https://beta.example.test";
  await seedUser(t.db, { email: VIEW_Z, role: "partner_viewer", tenants: ["zeta"] });
  await seedUser(t.db, { email: ADMIN_B, role: "partner_admin", tenants: ["beta"] });
  const cv = await partnerCookie(t.env, { email: VIEW_Z, host: "zeta.example.test", tenant: "zeta" });
  const cb = await partnerCookie(t.env, { email: ADMIN_B, host: "beta.example.test", tenant: "beta" });
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const o = await connectFlow(t, tc, { g, tenant: "zeta", products: ["admob"], confirm: false });   // the owner's line of zeta
  const [oid] = o.ids;
  assert.equal(o.callback.headers.get("location"), "/?cn=ok&row=" + oid);
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const p = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });   // zeta's own line
  const [pid] = p.ids;
  assert.deepEqual([pend(t, oid), pend(t, pid)], [1, 1]);
  // zeta's partner_admin: the owner's line is not its to answer
  for (const how of ["confirm", "delete"]) assert.equal((await answer(t, how, oid, P(t))).status, 404, how);
  // a viewer (no Connect at all) and another company's admin (not its line)
  for (const [base, cookie] of [[Z, cv], [B, cb]]) {
    for (const how of ["confirm", "delete"]) {
      const r = await answer(t, how, pid, { base, token: null, cookie, origin: base });
      assert.ok([403, 404].includes(r.status), `${base} ${how}: ${r.status}`);
    }
  }
  assert.deepEqual([pend(t, oid), pend(t, pid), mine(t, "zeta"), audit(t, "connect_confirm")], [1, 1, [], []], "nothing changed");
  // zeta's own line: its partner_admin; the owner's line of zeta: the owner (joins nothing more: pub(9) is zeta's by then)
  assert.equal((await answer(t, "confirm", pid, P(t))).status, 200);
  assert.equal((await answer(t, "confirm", oid, O(t))).status, 200);
  assert.deepEqual([pend(t, oid), pend(t, pid), mine(t, "zeta")], [0, 0, [pub(9)]]);
  assert.deepEqual(audit(t, "connect_confirm"), [[ADMIN_Z, "zeta", { row: pid }], [OWNER, "zeta", { row: oid }]]);
  assert.deepEqual(audit(t, "accounts_auto"), [[ADMIN_Z, "zeta", { row: pid, accounts: [pub(9)] }]]);

  // the owner may answer for a partner's own line too (every line): here its Nahi
  const u = await world();
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const q = await connectFlow(u, tc, { g, base: Z, cookie: u.ck, products: ["admob"], confirm: false });
  const r = await answer(u, "delete", q.ids[0], O(u));
  assert.deepEqual([r.status, r.json.deleted], [200, 1]);
  assert.deepEqual(audit(u, "disconnect"), [[OWNER, "zeta", { row: q.ids[0], pending: 1 }]]);
});

test("[C-U11] a confirmed line stays confirmed on its Reconnect / Update / Gmail jodo (its box: \"Theek hai\"), a waiting one stays waiting; a line joined into its Gmail's line (e2) brings its own Haan; every line made before D28 is confirmed", async (tc) => {
  const t = await world();
  const old = await seedRow(t, { tenant: "zeta", products: ["admob"] });   // made before D28: the migration's DEFAULT 0
  assert.equal("pending" in line(await t.call("GET", "/api/connect/list", P(t)), old), false);
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  let f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, row: old, confirm: false });
  assert.equal(f.callback.headers.get("location"), "/?cn=ok&row=" + old);
  assert.equal(pend(t, old), 0);
  const w = await seedRow(t, { tenant: "zeta", products: ["admob"], pending: true });
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, row: w, confirm: false });
  assert.equal(f.callback.headers.get("location"), "/?cn=ok&row=" + w);
  assert.equal(pend(t, w), 1);

  // its Gmail's line (S, the oldest) takes the consent: a Reconnect of another line (e2) or a new Connect of the same Gmail
  const S = { sub: "3000000000000000001", email: "s.one@example.test" };
  for (const [same, other, expect] of [[1, 0, 0], [1, 1, 1], [0, 1, 0], [1, null, 1], [0, null, 0]]) {
    const u = await world();
    const s = await seedRow(u, { tenant: "zeta", products: ["admob"], pending: !!same, created_at: "2026-09-01T00:00:00.000Z" });
    u.db.sqlite.prepare("UPDATE connections SET google_sub = ?, google_email = ? WHERE id = ?").run(S.sub, S.email, s);
    const r = other === null ? null : await seedRow(u, { tenant: "zeta", products: ["admob"], pending: !!other });
    tc.mock.restoreAll();
    g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
    g.ident = S;
    const x = await connectFlow(u, tc, { g, base: Z, cookie: u.ck, ...(r ? { row: r } : { products: ["admob"] }), confirm: false, scan: false });
    const tag = `same ${same}, other ${other}`;
    assert.equal(x.callback.headers.get("location"), "/?cn=ok&row=" + s, tag);
    assert.deepEqual(u.db.q("SELECT id, pending FROM connections WHERE tenant_id = 'zeta'"), [{ id: s, pending: expect }], tag);
  }
});

test("[C-U11] a Reconnect across sides with another Gmail waits for its Haan (the line's Haan was for another Google account): a partner_admin taking the owner's disconnected line, the owner Reconnecting a partner's line; the same Gmail stays confirmed; a line joined into another Gmail's waiting line (e2) never brings its Haan", async (tc) => {
  const G1 = { sub: "3000000000000000002", email: "g.one@example.test" }, G2 = { sub: "3000000000000000003", email: "g.two@example.test" };
  const gmail = (u, id, who) => u.db.sqlite.prepare("UPDATE connections SET google_sub = ?, google_email = ? WHERE id = ?").run(who.sub, who.email, id);
  const side = (u, id) => u.db.q("SELECT owner_made, pending FROM connections WHERE id = ?", id)[0];
  const run = async (u, who, o) => {
    tc.mock.restoreAll();
    const g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
    g.ident = who;
    return connectFlow(u, tc, { g, confirm: false, ...o });
  };
  // the owner's confirmed, disconnected line (Gmail G1) of zeta, Reconnected by zeta's partner_admin
  for (const [who, expect] of [[G2, 1], [G1, 0]]) {
    const u = await world();
    const a = await seedRow(u, { tenant: "zeta", products: ["admob"], owner_made: true, disconnected: true });
    gmail(u, a, G1);
    const f = await run(u, who, { base: Z, cookie: u.ck, row: a });
    assert.equal(f.callback.headers.get("location"), "/?cn=ok&row=" + a, who.email);
    assert.deepEqual(side(u, a), { owner_made: 0, pending: expect }, who.email);
    if (!expect) continue;
    assert.deepEqual([mine(u, "zeta"), audit(u, "accounts_auto")], [[], []], "nothing joins before its Haan");
    assert.equal((await answer(u, "confirm", a, P(u))).status, 200);
    assert.deepEqual(mine(u, "zeta"), [pub(9)], "its Haan joins what it found");
  }
  // a partner's confirmed line (Gmail G1) Reconnected by the owner
  for (const [who, expect] of [[G2, 1], [G1, 0]]) {
    const u = await world();
    const p = await seedRow(u, { tenant: "zeta", products: ["admob"] });
    gmail(u, p, G1);
    const f = await run(u, who, { row: p, scan: false });
    assert.equal(f.callback.headers.get("location"), "/?cn=ok&row=" + p, who.email);
    assert.deepEqual(side(u, p), { owner_made: 1, pending: expect }, who.email);
  }
  // zeta's waiting line of G2 + the owner's confirmed, disconnected line of G1: the partner_admin Reconnects the owner's
  // line and picks G2 → joined into G2's line (e2), which still waits: G1's Haan was not for G2
  const u = await world();
  const w = await seedRow(u, { tenant: "zeta", products: ["admob"], pending: true, created_at: "2026-09-01T00:00:00.000Z" });
  gmail(u, w, G2);
  const o = await seedRow(u, { tenant: "zeta", products: ["admob"], owner_made: true, disconnected: true });
  gmail(u, o, G1);
  const f = await run(u, G2, { base: Z, cookie: u.ck, row: o, scan: false });
  assert.equal(f.callback.headers.get("location"), "/?cn=ok&row=" + w);
  assert.deepEqual(u.db.q("SELECT id, pending FROM connections WHERE tenant_id = 'zeta'"), [{ id: w, pending: 1 }]);
});

test("[C-U11] a line cut for size gets its marks by list?row=; the owner's waiting line reaches the partner as status only (it waits, no Gmail, no marks); a failed marks read leaves them out (no 500); a teammate of the owner host answers no line", async (tc) => {
  const t = await world();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const p = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [pid] = p.ids;
  const MK = { [pub(9)]: "join", [pub(1)]: "other", [pub(3)]: "other" };
  const one = async (as) => { const r = await t.call("GET", "/api/connect/list?row=" + pid, as); assert.equal(r.status, 200, r.text); return r.json.connections[0]; };
  assert.deepEqual((await one(P(t))).marks, MK, "the partner's box of a cut line");
  assert.deepEqual((await one(O(t))).marks, { ...MK, [pub(1)]: "root" }, "the owner's");
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const o = await connectFlow(t, tc, { g, tenant: "zeta", products: ["admob"], confirm: false });   // the owner's line of zeta
  const [oid] = o.ids;
  const so = line(await t.call("GET", "/api/connect/list", P(t)), oid);
  assert.deepEqual([so.pending, so.owner_made, "gmail" in so, "marks" in so], [true, true, false, false]);
  // the marks' D1 read fails: the list and the row still answer, with no marks (logged)
  const batch = t.db.batch.bind(t.db), err = tc.mock.method(console, "error", () => {});
  tc.mock.method(t.db, "batch", async (st) => {
    if (st.some((s) => s._sql.includes("WHERE account_id IN (SELECT value FROM json_each(?))"))) throw new Error("D1_ERROR: boom");
    return batch(st);
  });
  const l = await t.call("GET", "/api/connect/list", P(t));
  assert.equal(l.status, 200, l.text);
  assert.equal("marks" in line(l, pid), false);
  assert.equal("marks" in (await one(P(t))), false);
  assert.ok(err.mock.calls.some((x) => x.arguments[0] === "connect: marks"));
  tc.mock.restoreAll();
  for (const how of ["confirm", "delete"]) assert.equal((await answer(t, how, pid, { token: t.tokens.team })).status, 403, how);
  assert.deepEqual([pend(t, pid), pend(t, oid)], [1, 1]);
});

test("[C-U11] a Haan given while the line's AdMob scan runs still joins (the scan claims when it saves: the line is confirmed by then); a Nahi given meanwhile joins nothing", async (tc) => {
  for (const how of ["confirm", "delete"]) {
    tc.mock.restoreAll();
    const t = await world();
    const base = apiOf(threeAccounts());
    let id = null, mid = null;
    const g = mockGoogle(tc, { api: async (u, rec) => {
      if (id && !mid && String(u).startsWith(`${API.ADMOB}/accounts`)) mid = await answer(t, how, id, P(t));
      return base(u, rec);
    } });
    const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], scan: false });
    id = f.ids[0];
    const s = await t.call("POST", "/api/connect/scan", { ...P(t), body: { id, product: "admob" } });
    assert.equal(s.status, 200, s.text);
    assert.equal(mid && mid.status, 200, how);
    if (how === "confirm") {
      assert.equal(mid.json.confirmed, 1);
      assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto")], [[pub(9)], [[ADMIN_Z, "zeta", { row: id, accounts: [pub(9)] }]]]);
      assert.ok(apps(t, "zeta") > 0);
    } else {
      assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto"), apps(t, "zeta"), t.db.q("SELECT id FROM connections")], [[], [], 0, []]);
    }
  }
});

test("[C-U11] races at Haan's write: a scan that saved just before it is claimed by the Haan (it reads the line after its own write); a line that became the owner's meanwhile is not the partner's to confirm", async (tc) => {
  const t = await world();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  const saved = t.db.q("SELECT found_json FROM connections WHERE id = ?", id)[0].found_json;   // what its scan saved
  // as Haan reads the line, its scan still runs (the claim marker); the scan saves just before Haan's write (its own claim: blocked, still waiting)
  t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.admob', json(?)) WHERE id = ?")
    .run(JSON.stringify({ at: new Date().toISOString(), error: "stopped" }), id);
  const batch = t.db.batch.bind(t.db), before = (fn) => { t.db.batch = async (stmts) => {
    if (stmts.some((x) => /^UPDATE connections SET pending = 0/.test(x._sql || ""))) fn();
    return batch(stmts);
  }; };
  before(() => t.db.sqlite.prepare("UPDATE connections SET found_json = ? WHERE id = ?").run(saved, id));
  const r = await answer(t, "confirm", id, P(t));
  t.db.batch = batch;
  assert.equal(r.json.confirmed, 1, r.text);
  assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto")], [[pub(9)], [[ADMIN_Z, "zeta", { row: id, accounts: [pub(9)] }]]], "claimed from the scan as saved");

  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const p = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [pid] = p.ids;
  before(() => t.db.sqlite.prepare("UPDATE connections SET owner_made = 1 WHERE id = ?").run(pid));   // the owner's Reconnect took it meanwhile
  const q = await answer(t, "confirm", pid, P(t));
  t.db.batch = batch;
  assert.deepEqual([q.status, q.json.confirmed, pend(t, pid)], [200, 0, 1], q.text);
  assert.deepEqual(audit(t, "connect_confirm").map((a) => a[2].row), [id], "no audit row for a Haan that changed nothing");
});

test("[C-U11] no root list: Haan changes nothing (503, the line still waits, no audit row) and the list carries no marks; the root company's own new line waits too, with no marks, and its Haan joins nothing", async (tc) => {
  const t = await world();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  delete t.assets.files["/_accounts.json"];
  t.resetCaches();
  const r = await answer(t, "confirm", id, P(t));
  assert.deepEqual([r.status, r.json.error], [503, "root_unavailable"], r.text);
  assert.deepEqual([pend(t, id), audit(t, "connect_confirm"), mine(t, "zeta")], [1, [], []]);
  const l = line(await t.call("GET", "/api/connect/list", P(t)), id);
  assert.deepEqual([l.pending, "marks" in l], [true, false], "fails closed: no mark it could not work out");

  const u = await world();
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const a = await connectFlow(u, tc, { g, tenant: "alpha", products: ["admob"], confirm: false });
  const [aid] = a.ids;
  const c = line({ json: a.list }, aid);
  assert.deepEqual([c.pending, "marks" in c], [true, false], "the root company's line: only what it found");
  const h = await answer(u, "confirm", aid, O(u));
  assert.deepEqual([h.status, h.json.confirmed], [200, 1]);
  assert.deepEqual([mine(u, "alpha"), mine(u, "zeta"), mine(u, "eta"), audit(u, "accounts_auto")], [[...ACCOUNTS].sort(), [], [], []]);
});

test("[C-U11] the marks say why an account will not join — another company's, the root build's, taken away by the owner (away), the company holding a root-build account (hold) — and Haan joins exactly the \"join\" ones", async (tc) => {
  // zeta holds pub(1), an account of the root build: nothing joins on its own (D27b)
  const t = await world();
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('zeta', ?)").run(pub(1));
  t.resetCaches();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, tenant: "zeta", products: ["admob"], confirm: false });
  assert.deepEqual(line({ json: f.list }, f.ids[0]).marks, { [pub(9)]: "hold", [pub(1)]: "this", [pub(3)]: "other" });
  assert.equal((await answer(t, "confirm", f.ids[0], O(t))).status, 200);
  assert.deepEqual([mine(t, "zeta"), audit(t, "accounts_auto")], [[pub(1)], []]);
  // eta: the owner's list gave it pub(9), then took it away
  const u = await world();
  for (const accounts of [[pub(9)], []]) assert.equal((await u.call("POST", "/api/admin/tenant_accounts", { ...O(u), body: { tenant: "eta", accounts } })).status, 200);
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const e = await connectFlow(u, tc, { g, tenant: "eta", products: ["admob"], confirm: false });
  assert.deepEqual(line({ json: e.list }, e.ids[0]).marks, { [pub(9)]: "away", [pub(1)]: "root", [pub(3)]: "other" });
  assert.equal((await answer(u, "confirm", e.ids[0], O(u))).status, 200);
  assert.deepEqual([mine(u, "eta"), audit(u, "accounts_auto")], [[], []]);
});

test("[C-U11] a waiting line feeds no build even while its company builds from another line: the manifest takes only confirmed lines (AdMob, GA4, Ads), the token route refuses the waiting one — until its Haan", async (tc) => {
  const t = await world();
  const key = await ghKey();
  let g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const a = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"] });   // confirmed (Haan given): pub(9) zeta's
  const [aid] = a.ids;
  assert.deepEqual([pend(t, aid), mine(t, "zeta")], [0, [pub(9)]]);
  tc.mock.restoreAll();
  g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const b = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob", "ga4", "ads"], confirm: false });   // another Gmail, waiting
  const [bid] = b.ids;
  assert.equal(pend(t, bid), 1);
  const k = await sign(t.env, "rk1", "zeta");
  const m = await job(t, key, "manifest", { key: k });
  assert.equal(m.status, 200, m.text);
  assert.deepEqual([m.json.admob, m.json.ga4, m.json.ga4_props, m.json.ads, m.json.ads_logins], [[{ account_id: pub(9), refresh_token: aid }], {}, [], null, []]);
  const token = (row) => t.call("POST", "/api/runner/token", { token: null, origin: null, raw: true, ct: "application/x-www-form-urlencoded",
    body: new URLSearchParams({ grant_type: "refresh_token", client_id: RUNNER.CLIENT, client_secret: m.json.ticket, refresh_token: row }).toString() });
  assert.deepEqual([(await token(aid)).status, (await token(bid)).status], [200, 400]);
  assert.equal((await token(bid)).json.error, "invalid_grant");
  // its Haan: the same build takes its GA4 / Ads now, and its token
  assert.equal((await answer(t, "confirm", bid, P(t))).status, 200);
  const m2 = await job(t, key, "manifest", { key: k });
  assert.equal(m2.status, 200, m2.text);
  assert.ok(Object.values(m2.json.ga4).includes(bid) || m2.json.ads_logins.some((x) => x.refresh_token === bid), JSON.stringify(m2.json));
  assert.equal((await token(bid)).status, 200);
});

test("[C-U11] D26 × D28: the owner's Google Ads line on the root company waits for its Haan too — while waiting no partner's manifest lends it (no ads_owner / ads_apps, no o in the ticket) and the token route mints it for no ticket, one naming it either; after its Haan it is lent (Google Ads scope); back to waiting (a Reconnect with another Gmail) → the ticket a run got meanwhile mints it no more", async (tc) => {
  const t = await setupRoots({ files: { ...rootsSite(), "/_apps.json": JSON.stringify(["com.example.alpha", "com.example.alpha2"]) } });
  const key = await ghKey();
  const g = mockGh(tc, key);
  const AT = "2026-10-01T00:00:00.000Z";
  const admob = (accounts) => ({ admob: { at: AT, error: null, truncated: false, accounts: accounts.map(([id, pkgs]) => ({ id, apps_total: pkgs.length, ad_units_total: 0,
    apps: pkgs.map((p, i) => ({ id: appId(i + 1, id), platform: "ANDROID", store_id: p, name: "Demo " + p })) })) } });
  await seedRow(t, { tenant: "alpha", products: ["admob"], owner_made: true, found: admob([[pub(1), ["com.example.alpha"]], [pub(2), ["com.example.alpha2"]]]) });
  await seedRow(t, { tenant: "beta", products: ["admob"], found: admob([[pub(3), ["com.example.beta"]]]) });
  const plain = fakeToken("rt");
  const o1 = await seedRow(t, { tenant: "alpha", products: ["ads"], owner_made: true, pending: true, token: plain, found: { ads: { at: AT, error: null, truncated: false,
    customers: [{ id: "9876500100", name: "Owner MCC", manager: true, children_total: 0, children: [] }] } } });
  const k = await sign(t.env, "rk1", "beta");
  const manifest = async () => { const m = await job(t, key, "manifest", { key: k }); assert.equal(m.status, 200, m.text); return m; };
  const body = (ticket) => JSON.parse(Buffer.from(ticket.split(".")[0], "base64url").toString());
  const token = (ticket, row) => t.call("POST", "/api/runner/token", { token: null, origin: null, raw: true, ct: "application/x-www-form-urlencoded",
    body: new URLSearchParams({ grant_type: "refresh_token", client_id: RUNNER.CLIENT, client_secret: ticket, refresh_token: row }).toString() });
  const m = await manifest();
  assert.deepEqual(["ads_owner" in m.json, "ads_apps" in m.json, "o" in body(m.json.ticket), m.text.includes(o1)], [false, false, false, false]);
  // a ticket naming it (as if a manifest bug put it there): refused, Google never asked
  const q = b64url(JSON.stringify({ ...body(m.json.ticket), o: [o1] }));
  assert.deepEqual((await token(q + "." + (await sign(t.env, "rt1", q)), o1)).json, { error: "invalid_grant" });
  assert.equal(g.google().length, 0);
  // its Haan (the owner page): lent from the next manifest on
  const h = await answer(t, "confirm", o1, O(t));
  assert.deepEqual([h.status, h.json.confirmed], [200, 1], h.text);
  const m2 = await manifest();
  assert.deepEqual([m2.json.ads_owner, m2.json.ads_apps, body(m2.json.ticket).o], [[{ refresh_token: o1, login_customer_id: "9876500100" }], ["com.example.beta"], [o1]]);
  const r = await token(m2.json.ticket, o1);
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(g.google().map((c) => [c.form.refresh_token, c.form.scope]), [[plain, REG.connect.ads.scopes[0]]], "the owner's vault token, Google Ads scope only");
  // back to waiting: that run's ticket mints it no more, the next manifest lends nothing
  t.db.sqlite.prepare("UPDATE connections SET pending = 1 WHERE id = ?").run(o1);
  assert.deepEqual((await token(m2.json.ticket, o1)).json, { error: "invalid_grant" });
  assert.equal(g.google().length, 1, "no further Google call");
  assert.equal("ads_owner" in (await manifest()).json, false);
});

test("[C-U11] D28c × D26: the partner job's re-scan reads a waiting line too — a company whose only line came back waiting with no scan (another Gmail) holds up every partner's owner Ads line (ads_apps_unread) only until the job reads it; then its apps are known (one it shares with the partner is left out on the owner road) and still nothing joins from it: no account, no app noted, still waiting, not built; its grant gone → Reconnect, still waiting, nothing joined, its last scan still counts", async (tc) => {
  const t = await setupRoots({ files: { ...rootsSite(), "/_apps.json": JSON.stringify(["com.example.alpha", "com.example.alpha2"]) } });
  const key = await ghKey();
  // gamma's Google: pub(4) (gamma's: one app beta has too) and pub(9) (nobody's: a claim would take it)
  const fx = { ...fixture({ mark: "G" }) };
  fx[`${API.ADMOB}/accounts`] = { account: [pub(4), pub(9)].map((a) => ({ name: "accounts/" + a, publisherId: a, currencyCode: "USD" })) };
  fx[`${API.ADMOB}/accounts/${pub(4)}/apps`] = { apps: ["com.example.shared", "com.example.gamma"].map((s, i) => ({ appId: appId(i + 1, pub(4)), platform: "ANDROID", linkedAppInfo: { appStoreId: s, displayName: "G" + i } })) };
  fx[`${API.ADMOB}/accounts/${pub(4)}/adUnits`] = { adUnits: [] };
  const g = mockGoogle(tc, { api: apiOf(fx) }, { gh: key });
  const AT = new Date().toISOString();   // fresh: only gamma's line is due
  const admob = (accounts) => ({ admob: { at: AT, error: null, truncated: false, accounts: accounts.map(([id, pkgs]) => ({ id, apps_total: pkgs.length, ad_units_total: 0,
    apps: pkgs.map((p, i) => ({ id: appId(i + 1, id), platform: "ANDROID", store_id: p, name: "Demo " + p })) })) } });
  await seedRow(t, { tenant: "alpha", products: ["admob"], owner_made: true, found: admob([[pub(1), ["com.example.alpha"]], [pub(2), ["com.example.alpha2"]]]) });
  await seedRow(t, { tenant: "beta", products: ["admob"], found: admob([[pub(3), ["com.example.beta", "com.example.shared"]]]) });
  const o1 = await seedRow(t, { tenant: "alpha", products: ["ads"], owner_made: true, found: { ads: { at: AT, error: null, truncated: false,
    customers: [{ id: "9876500100", name: "Owner MCC", manager: true, children_total: 0, children: [] }] } } });
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  const gid = await seedRow(t, { tenant: "gamma", products: ["admob"], pending: true });   // back waiting, its scan not run
  const k = await sign(t.env, "rk1", "beta");
  const manifest = async () => { const m = await job(t, key, "manifest", { key: k }); assert.equal(m.status, 200, m.text); return m.json; };
  const lent = [[{ refresh_token: o1, login_customer_id: "9876500100" }], ["com.example.beta"], 1, false];
  const owner = (m) => [m.ads_owner, m.ads_apps, m.ads_apps_left, "ads_apps_unread" in m];
  const m = await manifest();
  assert.deepEqual(["ads_owner" in m, m.ads_apps_unread], [false, 1], "gamma's apps not known: no owner line");
  const r = await job(t, key, "rescan");
  assert.deepEqual(r.json, { ok: true, due: 1, done: 1, failed: 0, left: 0 }, r.text);
  assert.deepEqual(owner(await manifest()), lent, "gamma's apps known: the app it shares with beta is nobody's on the owner road");
  const still = async (why) => {
    assert.deepEqual([mine(t, "gamma"), apps(t, "gamma"), audit(t, "accounts_auto"), pend(t, gid)], [[pub(4)], 0, [], 1], why);
    assert.equal((await job(t, key, "tenants")).json.keys.includes(await sign(t.env, "rk1", "gamma")), false, why + ": not built");
  };
  await still("nothing joined (pub(9) is free), no app noted, still waiting");
  // its grant gone: the job's next look marks it for Reconnect, as a page load would
  due(t, gid);
  g.routes.refresh = () => new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
  const r2 = await job(t, key, "rescan");
  assert.deepEqual(r2.json, { ok: true, due: 1, done: 1, failed: 0, left: 0 }, r2.text);
  assert.equal(t.db.q("SELECT disconnected FROM connections WHERE id = ?", gid)[0].disconnected, 1);
  await still("dead grant: still waiting, nothing joined");
  assert.equal((await tenantRow(t, "gamma")).run.k, "connect");
  assert.deepEqual(owner(await manifest()), lent, "a disconnected line's last scan still says gamma's apps");
});

test("[C-U11] an answer holds for the line as its box showed it: Haan / Nahi carry the line's Gmail (and Nahi \"still waiting\") — a line changed meanwhile (another Gmail, already confirmed) is left as it is (confirmed / deleted 0, no audit row); a plain Disconnect is unchanged; a bad gmail is a 400; an older line with no Gmail answers to null", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  const gm = line({ json: f.list }, id).gmail;
  assert.ok(typeof gm === "string" && gm.includes("@"), "the box shows the line's Gmail");
  const send = (how, body, i = id) => t.call("POST", "/api/connect/" + how, { ...P(t), body: { id: i, ...body } });
  for (const v of [5, "x".repeat(321), {}, true, ["a"]]) {
    const r = await send("confirm", { gmail: v });
    assert.deepEqual([r.status, r.json.error, r.json.field], [400, "bad_request", "gmail"], JSON.stringify(v));
  }
  assert.equal((await send("delete", { gmail: 5, pending: true })).status, 400);
  const was = { confirmed: 0 };
  for (const [how, body, k] of [["confirm", { gmail: "other@example.test" }, "confirmed"], ["confirm", { gmail: null }, "confirmed"],
    ["confirm", { gmail: gm.toUpperCase() }, "confirmed"], ["delete", { gmail: "other@example.test", pending: true }, "deleted"]]) {
    const r = await send(how, body);
    assert.deepEqual([r.status, r.json[k], pend(t, id)], [200, 0, 1], how + " " + JSON.stringify(body));
    assert.equal(line(r, id).pending, true, "the answer's list repaints the line as it is");
  }
  assert.deepEqual([audit(t, "connect_confirm"), audit(t, "disconnect"), mine(t, "zeta")], [[], [], []]);
  let r = await send("confirm", { gmail: gm });
  assert.deepEqual([r.json.confirmed, pend(t, id), mine(t, "zeta")], [1, 0, [pub(9)]], "the Gmail the box showed: Haan holds");
  // a box opened before that Haan (another tab): its Nahi removes nothing from the confirmed line
  r = await send("delete", { gmail: gm, pending: true });
  assert.deepEqual([r.status, r.json.deleted, pend(t, id), audit(t, "disconnect")], [200, 0, 0, []]);
  assert.ok(line(r, id) && !("pending" in line(r, id)));
  // Settings' own Disconnect (no box: no gmail, no pending) is as before
  r = await send("delete", {});
  assert.deepEqual([r.json.deleted, pend(t, id), audit(t, "disconnect").length], [1, undefined, 1]);
  // a line saved before D17 (no Gmail: NULL, or empty): its box says "Gmail pata nahi" and sends null
  for (const [v, how, k] of [[null, "confirm", "confirmed"], ["", "delete", "deleted"], ["", "confirm", "confirmed"]]) {
    const o = await seedRow(t, { tenant: "zeta", products: ["admob"], pending: true });
    t.db.sqlite.prepare("UPDATE connections SET google_email = ? WHERE id = ?").run(v, o);
    assert.equal(line(await t.call("GET", "/api/connect/list", P(t)), o).gmail, null);
    r = await send(how, how === "delete" ? { gmail: null, pending: true } : { gmail: null }, o);
    assert.deepEqual([r.status, r.json[k]], [200, 1], JSON.stringify(v) + " " + how);
  }
});

test("[C-U11] the Haan is written first: a failed read after it still answers 200 with the line confirmed (logged \"connect: confirm\"), never a 500 that shows a written Haan as failed", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  const prepare = t.db.prepare.bind(t.db), err = tc.mock.method(console, "error", () => {});
  tc.mock.method(t.db, "prepare", (sql) => (sql === "SELECT * FROM connections WHERE id = ?" && pend(t, id) === 0
    ? { bind: () => ({ first: async () => { throw new Error("D1_ERROR: boom"); } }) } : prepare(sql)));
  const r = await answer(t, "confirm", id, P(t));
  assert.equal(r.status, 200, r.text);
  assert.deepEqual([r.json.confirmed, pend(t, id), audit(t, "connect_confirm").length], [1, 0, 1]);
  assert.ok(err.mock.calls.some((x) => x.arguments[0] === "connect: confirm"));
  assert.deepEqual(mine(t, "zeta"), [], "nothing claimed this time: the line's next due scan claims");
});

test("[C-U11] accounts a Haan joins reach the partner job's next call at once: a claim that takes accounts clears this isolate's tenant list cache (30 s)", async (tc) => {
  const t = await world();
  const key = await ghKey();
  const g = mockGoogle(tc, { api: apiOf(threeAccounts()) }, { gh: key });
  const f = await connectFlow(t, tc, { g, base: Z, cookie: t.ck, products: ["admob"], confirm: false });
  const [id] = f.ids;
  const k = await sign(t.env, "rk1", "zeta");
  assert.equal((await job(t, key, "tenants")).json.keys.includes(k), false, "the list read (and kept) while zeta holds nothing");
  assert.equal((await answer(t, "confirm", id, P(t))).json.confirmed, 1);
  assert.deepEqual(mine(t, "zeta"), [pub(9)]);
  assert.ok((await job(t, key, "tenants")).json.keys.includes(k), "the job's next call sees the join");
});

test("[C-U11] the page: a waiting line's AdMob account says what Haan does (judega / nahi judega + why); the root build is named only on the owner's page; a confirmed line keeps its D15 mark; the root company's lines none", () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  const src = html.slice(html.indexOf("const cnP="), html.indexOf("function cnBlock("));
  const ctx = { puE: (v) => String(v), cnN: (n, one, many) => n + " " + (n === 1 ? one : many), cnHas: (o, k) => !!o && Object.prototype.hasOwnProperty.call(o, k),
    appIconId: () => "<i></i>", appIcon: () => "<i></i>", CNS: { rows: {} }, cnRootId: () => "alpha", ME: { admin_api: true }, puTName: (id) => ({ alpha: "Alpha Demo" })[id] || id };
  vm.runInNewContext(src + ";this.cnMark=cnMark;", ctx);
  const marks = { [pub(9)]: "join", [pub(1)]: "root", [pub(3)]: "other", [pub(4)]: "away", [pub(5)]: "hold", [pub(6)]: "this", [pub(7)]: "constructor" };
  const M = ctx.cnMark({ pending: true, marks }, { accounts: [] }, "zeta");
  assert.deepEqual([pub(9), pub(1), pub(3), pub(4), pub(5), pub(6), pub(7), pub(8)].map(M), [
    '<span class="pill p-g">✅ is company me judega</span>',
    '<span class="pill p-y">nahi judega</span><span class="cn-why">Alpha Demo build ka account</span>',
    '<span class="pill p-y">nahi judega</span><span class="cn-why">kisi aur company ka account</span>',
    '<span class="pill p-y">nahi judega</span><span class="cn-why">owner ne is company se hataya tha</span>',
    '<span class="pill p-y">nahi judega</span><span class="cn-why">is company ka ek account doosri build me bhi hai</span>',
    '<span class="pill p-g">✅ is company me juda</span>',
    "", ""]);
  ctx.ME = { admin_api: false };   // a partner's page never names the owner's company
  assert.equal(ctx.cnMark({ pending: true, marks }, { accounts: [] }, "zeta")(pub(1)), '<span class="pill p-y">nahi judega</span><span class="cn-why">kisi aur company ka account</span>');
  ctx.ME = { admin_api: true }; ctx.cnRootId = () => null;   // no name for the root company: never "null build ka"
  assert.equal(ctx.cnMark({ pending: true, marks }, { accounts: [] }, "zeta")(pub(1)), '<span class="pill p-y">nahi judega</span><span class="cn-why">kisi aur company ka account</span>');
  ctx.cnRootId = () => "alpha";
  assert.equal(ctx.cnMark({ pending: true }, { accounts: [] }, "zeta"), null, "no marks from the Worker: none guessed");
  assert.equal(ctx.cnMark({ pending: true, marks }, { accounts: [] }, "alpha"), null, "the root company's line");
  assert.match(ctx.cnMark({}, { accounts: [pub(9)] }, "zeta")(pub(9)), /✅ is company me juda/);
});

test("[C-U11] the page: after Haan / Nahi the line's own copy (a line cut for size: list?row=) goes and the lists are read again — no stale \"Pakka karna baaki\" whose Nahi would remove a confirmed line; the answer carries the Gmail the box showed (Nahi: still waiting); the toast says what the Worker did; a partner on its lock card has the note read again at once; a failed answer keeps the copy", async () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  const src = html.slice(html.indexOf("async function cnAsk("), html.indexOf("// back from Google: /?cn=ok"));
  const run = async ({ own = false, status = 200, v = "1", data = {}, lock = false, gmail = "g@example.test" } = {}) => {
    const calls = [], c = { id: "cn_x", pending: true, owner_made: false, items: [], ...(gmail === undefined ? {} : { gmail }) };
    const ctx = { ME: { admin_api: own }, CNS: { by: {}, rows: { cn_x: c } }, cnLine: () => [{ products: [] }, c, "zeta"], cnMark: () => null, cnNames: () => null,
      pkWho: () => "", puTName: (x) => x, cnHas: () => false, puE: String, cnFound: () => "", pkAsk: async () => v, CN_T: "🔗 Connect",
      cnApi: async (m, p, b) => { calls.push(m + " " + p + " " + JSON.stringify(b)); return { status, data: status === 200 ? { ok: true, tenant: "zeta", connections: [], ...data } : { error: "x" } }; },
      puOk: (r) => r.status === 200, bToast: (x) => calls.push("toast " + x), puFail: () => calls.push("fail"), cnPaint: () => calls.push("paint"),
      puEnsure: () => calls.push("puEnsure"), cnEnsure: () => calls.push("cnEnsure"), lockTick: () => calls.push("lockTick"),
      document: { getElementById: (x) => (lock && x === "lock-note" ? {} : null) } };
    vm.runInNewContext(src + ";this.cnAsk=cnAsk;", ctx);
    await ctx.cnAsk("cn_x");
    return [calls, "cn_x" in ctx.CNS.rows];
  };
  const H = 'POST confirm {"id":"cn_x","gmail":"g@example.test"}', N = 'POST delete {"id":"cn_x","gmail":"g@example.test","pending":true}';
  assert.deepEqual(await run({ data: { confirmed: 1 } }), [[H, "toast ✅ Pakka ho gaya", "paint", "cnEnsure"], false], "partner: re-read here");
  assert.deepEqual(await run({ data: { confirmed: 0 } }), [[H, "toast Ye line badal chuki hai — dobara dekhein", "paint", "cnEnsure"], false], "a line changed meanwhile");
  assert.deepEqual(await run({ v: "0", data: { deleted: 1 } }), [[N, "toast ✋ Hata diya — is Gmail se kuchh nahi juda", "paint", "cnEnsure"], false]);
  assert.deepEqual(await run({ v: "0", data: { deleted: 0 } }), [[N, "toast Ye line badal chuki hai — kuchh nahi hataya", "paint", "cnEnsure"], false]);
  assert.deepEqual(await run({ own: true, lock: true, data: { confirmed: 1 } }), [[H, "toast ✅ Pakka ho gaya", "paint", "puEnsure"], false], "owner: puEnsure re-reads Connect too (its lock card has its own minute)");
  assert.deepEqual(await run({ lock: true, data: { confirmed: 1 } }), [[H, "toast ✅ Pakka ho gaya", "paint", "cnEnsure", "lockTick"], false], "a partner's lock card: its note read again at once");
  assert.deepEqual((await run({ gmail: null, data: { confirmed: 1 } }))[0][0], 'POST confirm {"id":"cn_x","gmail":null}', "a line with no Gmail: null");
  assert.deepEqual(await run({ status: 409 }), [[H, "fail", "paint", "cnEnsure"], true], "a failed answer: the copy stays");
  assert.deepEqual(await run({ v: null }), [[], true], "the box closed: nothing sent");
});

test("[C-U11] the page: lockTick reads the lock card again (its run lines and note; unlocked → reload); lockWait runs it each minute unless a Connect is busy", async () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  const src = html.slice(html.indexOf("async function lockTick("), html.indexOf("// the owner's side: the company's own lines"));
  const calls = [], el = { innerHTML: "" };
  let tick = null, me = { locked: true };
  const ctx = { SIGNOUT: false, CNS: { busy: {} }, loadMe: async () => me, location: { reload: () => calls.push("reload") }, lockRun: () => "L1<br>L2",
    lockNote: () => calls.push("note"), document: { getElementById: (x) => (x === "lock-run" ? el : null) }, setInterval: (f, ms) => { tick = [f, ms]; } };
  vm.runInNewContext(src + ";this.lockTick=lockTick;this.lockWait=lockWait;", ctx);
  await ctx.lockTick();
  assert.deepEqual([calls, el.innerHTML], [["note"], "L1<br>L2"]);
  ctx.SIGNOUT = true;
  await ctx.lockTick();
  assert.deepEqual(calls.splice(1), ["reload"], "the sign-in is over: it cannot open by itself, the reload asks for it");
  ctx.SIGNOUT = false; me = { locked: false };
  await ctx.lockTick();
  assert.deepEqual(calls, ["note", "reload"]);
  ctx.lockWait();
  assert.equal(tick[1], 60000);
  me = { locked: true };
  ctx.CNS.busy = { cn_x: 1 };
  tick[0]();
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(calls, ["note", "reload"], "a Connect busy: the minute skips");
  ctx.CNS.busy = {};
  tick[0]();
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(calls, ["note", "reload", "note"]);
});

test("[C-U11] the page: the lock card's note for a run waiting for a \"Haan\" says who gives it — the owner, when this login has no \"Pakka karein\" of its own (a viewer; a partner_admin whose only waiting line is the owner's)", () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  const src = html.slice(html.indexOf("function lockNoteTxt("), html.indexOf("function lockNote("));
  const note = (role, conns, k = "confirm") => {
    const ctx = { ME: { tenant: { id: "zeta" }, role, run: { k, lines: ["x"] } }, cnAllowed: () => role === "partner_admin", CNS: { by: conns ? { zeta: { connections: conns } } : {} },
      cnHas: (o, key) => !!o && Object.prototype.hasOwnProperty.call(o, key), CN_T: "Connect", LOCK_IDLE: [] };
    vm.runInNewContext(src + ";this.f=lockNoteTxt;", ctx);
    return ctx.f();
  };
  const AD = [{ product: "admob", state: "ok" }], OWN = { id: "a", owner_made: false, pending: true, items: AD }, OWNERS = { id: "b", owner_made: true, pending: true, items: AD };
  assert.equal(note("partner_admin", [OWNERS]), "Owner se baat karo. ");
  assert.equal(note("partner_admin", [OWNERS, OWN]), "", "its own Pakka karein is on the page");
  assert.equal(note("partner_admin", [OWNERS, { ...OWN, disconnected: true }]), "Owner se baat karo. ", "a disconnected line has no Pakka karein");
  // its own waiting line without AdMob (GA4 only, AdMob skipped): its Haan does not start the run — the owner's does
  assert.equal(note("partner_admin", [OWNERS, { ...OWN, items: [{ product: "ga4", state: "ok" }] }]), "Owner se baat karo. ");
  assert.equal(note("partner_admin", [OWNERS, { ...OWN, items: [{ product: "admob", state: "skipped" }, { product: "ga4", state: "ok" }] }]), "Owner se baat karo. ");
  assert.equal(note("partner_admin", [OWNERS, { ...OWN, items: [{ product: "admob", state: "error" }] }]), "", "an AdMob read that failed is still its Haan to give");
  assert.equal(note("partner_admin", [OWNERS, { id: "c", owner_made: false, pending: true }]), "Owner se baat karo. ", "no items: no AdMob seen");
  // right after an answer the list is newer than ME.run: a confirmed AdMob line (its own, or the owner's) means the run waits no more
  assert.equal(note("partner_admin", [OWNERS, { ...OWN, pending: false }]), "", "its own Haan just given");
  assert.equal(note("partner_admin", [{ ...OWNERS, pending: false }]), "", "the owner's line confirmed");
  assert.equal(note("partner_admin", [{ id: "g", owner_made: false, items: [{ product: "ga4", state: "ok" }] }]), "", "no AdMob line at all: not a Haan to wait for");
  assert.equal(note("partner_admin", []), "Neeche Connect se apna Google account jodo. ");
  assert.equal(note("partner_admin", null), "", "lists not read yet: nothing guessed");
  assert.equal(note("partner_admin", [OWNERS], "account"), "");
  assert.equal(note("partner_viewer", null), "Owner se baat karo. ");
  assert.equal(note("partner_viewer", null, "connect"), "Owner se baat karo. ");
  assert.equal(note("partner_viewer", null, "account"), "");
});
