// D14 (plan §8, 3 Dec): a partner added from the owner dashboard. C-P1 Save attaches the partner host as a Workers Custom
// Domain; C-P2 Connect of a partner host goes through the owner host's fixed callback (D19: no Google sign-in any more).
// Synthetic only. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupPartner, partnerCookie, seedUser, HOST } from "./harness.js";
import { sign, b64url } from "../src/google.js";
import { CONNECT_COOKIE } from "../src/connect.js";
import { CF_API } from "../src/tenant.js";

const TOKEN = "cf-domains-token-TEST-not-real";
const CF_ENV = { CF_DOMAINS_TOKEN: TOKEN, CF_ACCOUNT_ID: "acct-test", WORKER_NAME: "worker-test" };
const O = HOST.owner, A = HOST.alpha;
const DOMAINS = `${CF_API}/accounts/acct-test/workers/domains`;
const owner = (t, body) => t.call("POST", "/api/admin/tenants", { token: t.tokens.owner, body });
const rows = (t) => JSON.stringify([t.db.q("SELECT * FROM tenants"), t.db.q("SELECT * FROM audit_log")]);

/** fetch mocked: Cloudflare's domains API answers `answer` (status, body); every call is kept. */
function mockCf(tc, answer = [200, { success: true, result: {} }]) {
  const calls = [];
  tc.mock.method(globalThis, "fetch", async (u, init = {}) => {
    calls.push({ url: String(u), init });
    if (String(u) !== DOMAINS) throw new Error("unexpected fetch");
    if (answer === "throw") throw new TypeError("network");
    return new Response(JSON.stringify(answer[1]), { status: answer[0] });
  });
  return calls;
}

test("[C-P1] Save attaches the partner host to this Worker (owner zone only), a failed attach saves nothing, no token = manual", async (tc) => {
  const t = await setupPartner({ env: CF_ENV });
  const logs = [];
  tc.mock.method(console, "error", (...a) => logs.push(a.join(" ")));
  const calls = mockCf(tc);
  const ok = await owner(t, { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" });
  assert.deepEqual([ok.status, ok.json.domain, ok.json.tenant.host], [200, "attached", "gamma.example.test"]);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].init.method, "PUT");
  assert.equal(calls[0].init.headers.Authorization, "Bearer " + TOKEN);
  assert.deepEqual(JSON.parse(calls[0].init.body), { hostname: "gamma.example.test", service: "worker-test", environment: "production", zone_name: "example.test" });
  assert.ok(t.db.q("SELECT 1 FROM tenants WHERE id = 'gamma'").length);
  assert.doesNotMatch(ok.text, /cf-domains-token/);

  // a host outside the owner host's zone: 400, Cloudflare never asked
  const before = rows(t);
  const out = await owner(t, { id: "zeta", name: "Zeta", host: "zeta.other.test" });
  assert.deepEqual([out.status, out.json.field], [400, "host"]);
  assert.equal(calls.length, 1);
  // Cloudflare refuses or is unreachable: 502, nothing saved, no audit row; Add can be pressed again
  for (const answer of [[403, { success: false, errors: [{ code: 10000 }] }], [200, { success: false }], "throw"]) {
    tc.mock.restoreAll();
    tc.mock.method(console, "error", (...a) => logs.push(a.join(" ")));
    mockCf(tc, answer);
    const r = await owner(t, { id: "eta", name: "Eta", host: "eta.example.test" });
    assert.deepEqual([r.status, r.json.error], [502, "domain_failed"], JSON.stringify(answer));
    assert.match(r.json.msg, /kuch save nahi hua/);
    assert.equal(rows(t), before, "D1 unchanged");
  }
  assert.ok(logs.length >= 3);
  assert.ok(logs.every((l) => !l.includes(TOKEN) && !l.includes("eta.example.test")), "the token (or host) is never logged");
  // a partner or staff never reaches it (the admin API is owner-only, C-D5): no Cloudflare call
  tc.mock.restoreAll();
  const c2 = mockCf(tc);
  await seedUser(t.db, { email: "pa@example.test", role: "partner_admin", tenants: ["alpha"] });
  const ck = await partnerCookie(t.env, { email: "pa@example.test", host: "alpha.example.test", tenant: "alpha" });
  const p = await t.call("POST", "/api/admin/tenants", { base: A, token: null, cookie: ck, origin: A, body: { id: "theta", name: "T", host: "theta.example.test" } });
  assert.equal(p.status, 404);
  assert.equal(c2.length, 0);

  // no token (as today): saved, "manual", no fetch at all
  const t2 = await setupPartner();
  tc.mock.restoreAll();
  const c3 = mockCf(tc);
  const m = await owner(t2, { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" });
  assert.deepEqual([m.status, m.json.domain], [200, "manual"]);
  assert.equal(c3.length, 0);
});

/** A signed state as the Worker writes it (label st1 = sign-in, cn1 = Connect). */
async function state(t, label, p) {
  const q = b64url(JSON.stringify({ v: 1, n: "nonce-test-000000000001", x: Math.floor(Date.now() / 1000) + 300, ...p }));
  return encodeURIComponent(q + "." + (await sign(t.env, label, q)));
}

test("[C-P2] a partner host's Connect uses the owner host's fixed callback; the owner host only relays a signed state back to that partner host; D19: no /auth/* sign-in on any host", async (tc) => {
  const t = await setupPartner();
  const fetches = [];
  tc.mock.method(globalThis, "fetch", async (u) => { fetches.push(String(u)); throw new Error("unexpected fetch"); });
  // D19: Google is no sign-in any more (the partner host is behind its own Access app): /auth/* is a 404 everywhere
  for (const [base, p] of [[A, "/auth/login?r=%2F"], [A, "/auth/callback?code=c&state=x"], [O, "/auth/callback?code=c&state=x"], [O, "/auth/login"]]) {
    const r = await t.raw("GET", p, { base, token: null });
    assert.equal(r.status, 404, base + p);
    assert.equal(r.headers.getSetCookie().length, 0);
  }
  // Connect: the owner host relays code + state unchanged to the partner host; it sets no cookie and exchanges nothing
  const cn = await state(t, "cn1", { h: "alpha.example.test", t: "alpha", p: ["admob"] });
  const rc = await t.raw("GET", "/api/connect/callback?code=c&state=" + cn, { base: O, token: null });
  assert.equal(rc.status, 302);
  assert.equal(rc.headers.get("location"), A + "/api/connect/callback?code=c&state=" + cn);
  assert.equal(rc.headers.getSetCookie().length, 0);
  // a Google error comes back with the state too: relayed, the partner host shows it
  const re = await t.raw("GET", "/api/connect/callback?error=access_denied&state=" + cn, { base: O, token: null });
  assert.equal(re.headers.get("location"), A + "/api/connect/callback?error=access_denied&state=" + cn);
  // never relayed: unsigned / the old sign-in label / expired / no host / a host that is not a partner (owner, unknown, other
  // domain) → the owner's own Connect callback (Access), 401 without it, as before
  const bad = ["x.y", await state(t, "st1", { h: "alpha.example.test", t: "alpha" }), await state(t, "cn1", { h: "alpha.example.test", t: "alpha", x: 1 }),
    await state(t, "cn1", {}), await state(t, "cn1", { h: "owner.example.test" }), await state(t, "cn1", { h: "nope.example.test" }),
    await state(t, "cn1", { h: "evil.test" })];
  for (const s of bad) {
    const x = await t.raw("GET", "/api/connect/callback?code=c&state=" + s, { base: O, token: null });
    assert.deepEqual([x.status, x.headers.get("location"), x.headers.getSetCookie().length], [401, null, 0], s);
  }
  // the partner host takes only a state that names itself: alpha's state on beta's host (beta's partner admin) → cn_err=state
  await seedUser(t.db, { email: "admin-b@example.test", role: "partner_admin", tenants: ["beta"] });
  const ckB = await partnerCookie(t.env, { email: "admin-b@example.test", tenant: "beta" });
  const cross = await state(t, "cn1", { h: "alpha.example.test", t: "beta", p: ["admob"] });
  const x = await t.raw("GET", "/api/connect/callback?code=c&state=" + cross,
    { base: HOST.beta, token: null, cookie: `${ckB}; ${CONNECT_COOKIE}=nonce-test-000000000001.verifier-test-000000000000000000000000001` });
  assert.deepEqual([x.status, x.headers.get("location")], [302, "/?cn_err=state"]);
  assert.equal(fetches.length, 0, "no token exchange, nothing fetched");
});
