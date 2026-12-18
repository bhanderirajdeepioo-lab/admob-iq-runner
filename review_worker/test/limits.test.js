// Cloudflare D1 limits the Worker must stay inside (node --test).
// - Workers Free allows 50 D1 queries per request, and every statement inside a batch() counts.
// - At most 100 bound parameters per statement.
// Every endpoint is measured on a COLD isolate (schema check included), which is the worst case.
import test from "node:test";
import assert from "node:assert/strict";
import {
  setup, setupPartner, partnerSite, PARTNER_ENV, seedTenants, seedUser, partnerCookie, mockGoogle, seedRow, makeIndex, ACCOUNTS, K, D0, D1,
  setupStores, D2, ACC, mockAccess, TENANTS,
} from "./harness.js";
import { istDay } from "../src/db.js";
import { _setJwksForTests } from "../src/auth.js";
import { jwksOf } from "./jwt.js";

const D1_FREE_QUERIES = 50;
const MAX_PARAMS = 100;
const D1_PAID_QUERIES = 1000, PAID_SUBREQUESTS = 1000;   // Workers Paid (plan §8, 30 Nov): 1,000 D1 queries; subrequests counted at the old 1,000

// 60 synthetic keys (the API's bulk_ok maximum), all in the open day's snapshot
const KEYS = Array.from({ length: 60 }, (_, i) => (0xa00000000000 + i).toString(16));
const bigIndex = () => makeIndex(D1, { open_apps: Object.fromEntries(KEYS.map((k, i) => [k, `Demo App ${i} · Acme Games`])) });

/** Statements executed by one request on a cold isolate. */
async function cost(t, fn) {
  t.resetCaches();
  const before = t.db.statements.length;
  const r = await fn();
  return { n: t.db.statements.length - before, r };
}

test("every endpoint stays under the D1 Free budget of 50 queries per request (cold isolate)", async () => {
  const t = await setup({ index: bigIndex() });
  const [A, B, C] = KEYS;
  const own = { token: t.tokens.owner };
  const seen = {};
  const run = async (name, fn, status = 200) => {
    const { n, r } = await cost(t, fn);
    assert.equal(r.status, status, `${name}: ${r.text}`);
    assert.ok(n <= D1_FREE_QUERIES, `${name} used ${n} D1 statements`);
    seen[name] = n;
  };
  // the brand-new database's tables first (once in its life, 56 statements since migration 13; see marks.test.js): the cold
  // isolates below meet a database as old as the live one; a deploy's upgrade is measured in team.test.js
  assert.equal((await t.get("me")).status, 200);
  await run("me", () => t.get("me"));
  await run("ok", () => t.act({ act: "ok", app: A }));
  await run("kal", () => t.act({ act: "kal", app: A }));
  const nt = await t.act({ act: "note", app: A, note: "n" });
  await run("note", () => t.act({ act: "note", app: A, note: "n" }));
  await run("note_edit", () => t.act({ act: "note_edit", app: A, note_id: nt.json.notes[0].id, note: "m" }, own));
  const on = await t.act({ d: D0, act: "note", app: K.a, note: "o" }, own);   // (K.a: in the older day's snapshot)
  await run("note_edit (older day, admin)", () => t.act({ d: D0, act: "note_edit", app: K.a, note_id: on.json.notes[0].id, note: "p" }, own));
  await run("flag feature", () => t.act({ act: "flag", app: A, feature: "kamai" }));
  await run("flag conflict", () => t.act({ act: "flag", app: A, feature: "kamai" }), 409);
  await run("flag app", () => t.act({ act: "flag", app: B }));
  await run("ok on flagged", () => t.act({ act: "ok", app: B }), 409);
  await run("unflag", () => t.act({ act: "unflag", app: B, feature: null }));
  await run("snooze", () => t.act({ act: "snooze", app: C, feature: "ads", days: 7 }));
  await run("unsnooze", () => t.act({ act: "unsnooze", app: C, feature: "ads" }));
  await run("undo", () => t.act({ act: "undo", app: A }));
  await run("bulk_ok 60", () => t.act({ act: "bulk_ok", apps: KEYS }));
  const f = (await t.act({ act: "flag", app: C, feature: "ads" })).json.flags[0];
  await run("decide kaam", () => t.decide({ flag_id: f.id, decision: "kaam", note: "k" }));
  await run("decide done", () => t.decide({ flag_id: f.id, decision: "done" }));
  await run("day", () => t.get(`day?d=${D1}`));
  await run("day (older)", () => t.get("day?d=2026-10-01", own));
  await run("calendar", () => t.get("calendar?from=2025-09-01&to=2026-10-05"));
  assert.ok(Object.keys(seen).length >= 20);
});

test("bulk_ok uses the same number of D1 statements for 2 apps and for 60 apps", async () => {
  const t = await setup({ index: bigIndex() });
  await t.get("me");   // a new database's first request runs the pending migration (8) once: compare after it
  const two = await cost(t, () => t.act({ act: "bulk_ok", apps: KEYS.slice(0, 2) }));
  const sixty = await cost(t, () => t.act({ act: "bulk_ok", apps: KEYS }));
  assert.equal(two.r.status, 200);
  assert.equal(sixty.r.status, 200);
  assert.equal(two.r.json.changed.length, 2);
  assert.equal(sixty.r.json.changed.length, 58, "the 2 already reviewed are left alone");
  assert.equal(sixty.n, two.n);
  assert.equal(Object.keys(sixty.r.json.states).length, 60);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM rv_actions WHERE act = 'bulk_ok'")[0].n, 60);
});

test("no statement binds more than 100 parameters (D1 limit)", async (tt) => {
  const t = await setup({ index: bigIndex() });
  const counts = [];
  const orig = t.db.prepare.bind(t.db);
  tt.mock.method(t.db, "prepare", (sql) => {
    const st = orig(sql);
    const bind = st.bind.bind(st);
    st.bind = (...v) => {
      counts.push(v.length);
      return bind(...v);
    };
    return st;
  });
  await t.act({ act: "bulk_ok", apps: KEYS });
  await t.act({ act: "note", app: KEYS[0], note: "n" });
  await t.get(`day?d=${D1}`);
  await t.get("calendar?from=2026-01-01&to=2026-10-05");
  assert.ok(counts.length > 10);
  assert.ok(Math.max(...counts) <= MAX_PARAMS, `max params ${Math.max(...counts)}`);
});

test("multi-publisher endpoints stay under the D1 Free budget (cold isolate)", async (tc) => {
  const t = await setupPartner();
  const extra = Array.from({ length: 18 }, (_, i) => ({ id: "t" + String(i).padStart(2, "0"), name: "Demo " + i, host: `t${i}.example.test` }));
  await seedTenants(t.db, extra);
  const ids = ["alpha", "beta", ...extra.map((x) => x.id)];
  await seedUser(t.db, { email: "p@example.test", role: "partner_viewer", tenants: ["alpha"] });
  const cookie = await partnerCookie(t.env, { email: "p@example.test", host: "alpha.example.test", tenant: "alpha" });
  const A = "https://alpha.example.test";
  const seen = {};
  const run = async (name, fn, status = 200) => {
    const { n, r } = await cost(t, fn);
    assert.equal(r.status, status, `${name}: ${r.text}`);
    assert.ok(n <= D1_FREE_QUERIES, `${name} used ${n} D1 statements`);
    seen[name] = n;
  };
  await run("me (partner)", () => t.call("GET", "/api/me", { base: A, token: null, cookie }));
  await run("me (owner)", () => t.call("GET", "/api/me", { token: t.tokens.owner }));
  await run("partner asset", () => t.raw("GET", "/sec/_core.json.gz", { base: A, token: null, cookie }));
  const e = await setup({ files: partnerSite(), env: PARTNER_ENV });             // no tenant yet
  _setJwksForTests(jwksOf(t.key));   // setup() turned the partner hosts' test keys off: t's partner requests still need them
  // the brand-new database's tables first (once in its life, 56 statements since migration 13; see marks.test.js): the cold
  // isolate below meets a database as old as the live one
  assert.equal((await e.call("GET", "/api/me", { token: e.tokens.owner })).status, 200);
  const add = await cost(e, () => e.call("POST", "/api/admin/tenants", { token: e.tokens.owner, body: { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" } }));
  assert.equal(add.r.status, 200);
  assert.ok(add.n <= D1_FREE_QUERIES, `admin add tenant used ${add.n} D1 statements`);
  seen["admin add tenant"] = add.n;
  await run("admin users, 20 tenants", () => t.call("POST", "/api/admin/users", {
    token: t.tokens.owner, body: { email: "s@example.test", role: "staff", tenants: ids },
  }));
  await run("admin sections", () => t.call("POST", "/api/admin/sections", { token: t.tokens.owner, body: { tenant: "alpha", section: "value", on: false } }));
  await run("admin tenants", () => t.call("GET", "/api/admin/tenants", { token: t.tokens.owner }));
  await run("admin tenant_accounts, 200", () => t.call("POST", "/api/admin/tenant_accounts", {
    token: t.tokens.owner, body: { tenant: "alpha", accounts: Array.from({ length: 200 }, (_, i) => "pub-" + String(1000000000 + i)) },
  }));
  // D19 (was the Google /auth/callback): the first request of a new OTP login, cold, with its login audit row
  const fresh = await partnerCookie(t.env, { email: "p@example.test", tenant: "alpha", over: { iat: Math.floor(Date.now() / 1000) + 30 } });
  await run("first request of a login", () => t.call("GET", "/api/me", { base: A, token: null, cookie: fresh }));   // alpha is locked here (200 fake accounts): /api/me still answers
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'login' AND actor = 'p@example.test'")[0].n, 2, "its login row was written");
  // one-click connect (Google mocked strictly; nothing else is fetched); alpha owns the build again (else locked → 404),
  // set straight in D1: every other test tenant still holds these accounts (the admin API would answer account_taken)
  t.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'alpha'");
  for (const a of ACCOUNTS) t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('alpha', ?)").run(a);
  t.resetCaches();
  const g = mockGoogle(tc);
  await seedUser(t.db, { email: "pa@example.test", role: "partner_admin", tenants: ["alpha"] });
  const paCookie = await partnerCookie(t.env, { email: "pa@example.test", host: "alpha.example.test", tenant: "alpha" });
  const st = await t.raw("GET", "/api/connect/start?p=admob&p=ga4&tenant=alpha", { token: t.tokens.owner, headers: { "Sec-Fetch-Site": "same-origin" } });
  const loc = new URL(st.headers.get("location"));
  g.grant = loc.searchParams.get("scope");
  const hc = st.headers.getSetCookie()[0].split(";")[0];
  await run("connect callback", () => t.raw("GET", "/api/connect/callback?code=c&state=" + encodeURIComponent(loc.searchParams.get("state")),
    { token: t.tokens.owner, cookie: hc }), 302);
  await run("connect list", () => t.call("GET", "/api/connect/list?tenant=alpha", { token: t.tokens.owner }));
  const id = await seedRow(t, {});
  await run("connect scan (partner)", () => t.call("POST", "/api/connect/scan", { base: A, token: null, cookie: paCookie, origin: A, body: { id, product: "ga4" } }));
  for (const [m, p] of [["GET", "list"], ["POST", "scan"], ["POST", "delete"]]) {
    const r = await t.call(m, "/api/connect/" + p, { base: A, token: null, cookie, origin: A, body: m === "POST" ? { id, product: "ga4" } : undefined });
    assert.equal(r.status, 403, "partner_viewer: " + p);
  }
  assert.deepEqual(g.unexpected, []);
  assert.equal(Object.keys(seen).length, 12);
});

test("a partner store request stays under the D1 Free budget (cold isolate, existing store)", async () => {
  const day = new Date(Date.parse(istDay(new Date().toISOString()) + "T00:00:00Z") - 10 * 86400000).toISOString().slice(0, 10);
  // the first request ever on a partner's store creates its copy (17 statements in one batch): counted as Cloudflare does
  const f = await setupStores();
  f.resetCaches();                                    // cold: the schema check counts too
  const c0 = f.db.calls;
  const first = await f.call("GET", "/api/review/me?t=beta", { token: f.tokens.owner });
  assert.equal(first.status, 200);
  assert.ok(f.db.calls - c0 <= D1_FREE_QUERIES, `first ?t=beta request used ${f.db.calls - c0} D1 calls`);
  // an existing store (created once), every request on a cold isolate, as admin and as staff of beta
  const t = await setupStores();
  assert.equal((await t.call("GET", "/api/review/me?t=beta", { token: t.tokens.owner })).status, 200);
  let i = 0;
  for (const token of [t.tokens.owner, t.tokens.sb]) {
    for (const [name, m, path, body] of [
      ["me", "GET", "/api/review/me?t=beta"], ["day", "GET", `/api/review/day?d=${D1}&t=beta`],
      ["calendar", "GET", `/api/review/calendar?from=${D0}&to=${D2}&t=beta`],
      ["ok", "POST", "/api/review/action?t=beta", { d: D2, act: "ok", app: K.e, live: true }],
      ["note", "POST", "/api/review/action?t=beta", { d: D2, act: "note", app: K.e, note: "n", live: true }],
      ["mark add", "POST", "/api/marks?t=beta", { app_id: "*", date: day, name: "m" + ++i }], ["marks", "GET", "/api/marks?t=beta"],
    ]) {
      const { n, r } = await cost(t, () => t.call(m, path, { token, ...(body ? { body } : {}) }));
      assert.equal(r.status, 200, `${name}: ${r.text}`);
      assert.ok(n <= D1_FREE_QUERIES, `${name} (?t=beta) used ${n} D1 statements`);
    }
  }
});

test("[C-P14] D19 with the Access token on: a 20-partner staff save, Add and 🔄 stay inside Workers Paid (cold isolate)", async (tc) => {
  const t = await setupPartner({ env: ACC });
  const cf = mockAccess(tc);
  const extra = Array.from({ length: 18 }, (_, i) => ({ id: "t" + String(i).padStart(2, "0"), name: "Demo " + i, host: `t${i}.example.test`, access: false }));
  await seedTenants(t.db, extra);
  for (const r of [...TENANTS, ...extra]) {   // every partner behind the Worker's own (fake) Access app
    const m = cf.mine(r.host);
    t.db.sqlite.prepare("INSERT OR REPLACE INTO tenant_access (tenant_id, host, app_id, policy_id, aud, made_at) VALUES (?,?,?,?,?,?)")
      .run(r.id, r.host, m.app.id, m.pol.id, m.app.aud, "2026-10-01T00:00:00Z");
  }
  const seen = {};
  const run = async (name, fn) => {
    const c0 = cf.calls.length;
    const { n, r } = await cost(t, fn);
    assert.equal(r.status, 200, `${name}: ${r.text}`);
    const api = cf.calls.length - c0;
    assert.ok(n <= D1_PAID_QUERIES && api <= PAID_SUBREQUESTS, `${name}: ${n} D1 statements + ${api} Access calls`);
    seen[name] = { d1: n, access: api };
    return r;
  };
  const ids = [...TENANTS.map((x) => x.id), ...extra.map((x) => x.id)];
  const s = await run("admin users, 20 partners", () => t.call("POST", "/api/admin/users", {
    token: t.tokens.owner, body: { email: "s@example.test", role: "staff", tenants: ids },
  }));
  assert.deepEqual(s.json.access, { ok: [...ids].sort(), failed: [], manual: false });
  await run("admin add tenant", () => t.call("POST", "/api/admin/tenants", { token: t.tokens.owner, body: { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" } }));
  await run("🔄 one partner", () => t.call("POST", "/api/admin/access", { token: t.tokens.owner, body: { tenant: "alpha" } }));
  // per partner, one after the other: 4 D1 statements + 3 Access calls (GET app, GET policy, PUT policy) — a staff user on
  // many partners saves in ~1 s per partner; Add reads the account's apps once (one page) and makes a policy + an app
  assert.deepEqual(Object.fromEntries(Object.entries(seen).map(([k, v]) => [k, v.access])), { "admin users, 20 partners": 60, "admin add tenant": 3, "🔄 one partner": 3 });
  assert.ok(seen["admin users, 20 partners"].d1 > D1_FREE_QUERIES, "over the Free 50: this path needs Workers Paid (plan §8)");
  assert.deepEqual(cf.other, []);
});
