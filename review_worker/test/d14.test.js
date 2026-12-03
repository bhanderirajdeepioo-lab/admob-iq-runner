// D14 (plan §8, 3 Dec): a partner added from the owner dashboard. C-P1 Save attaches the partner host as a Workers Custom
// Domain; C-P2 sign-in + Connect of a partner host go through the owner host's fixed callbacks. Synthetic only. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupPartner, partnerCookie, seedUser, googleLogin, HOST } from "./harness.js";
import { sign, b64url, GOOGLE } from "../src/google.js";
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

test("[C-P2] a partner host's sign-in and Connect use the owner host's fixed callbacks; the owner host only relays a signed state back to that partner host", async (tc) => {
  const t = await setupPartner();
  // sign-in: Google is sent to the owner host's /auth/callback; the state names the partner host
  const login = await t.raw("GET", "/auth/login?r=%2F", { base: A, token: null });
  const loc = new URL(login.headers.get("location"));
  assert.equal(loc.searchParams.get("redirect_uri"), O + "/auth/callback");
  const st = loc.searchParams.get("state");
  assert.equal(JSON.parse(Buffer.from(st.split(".")[0], "base64url").toString()).h, "alpha.example.test");
  // the owner host relays code + state unchanged to the partner host; it sets no cookie and exchanges nothing
  const fetches = [];
  tc.mock.method(globalThis, "fetch", async (u) => { fetches.push(String(u)); throw new Error("unexpected fetch"); });
  const qs = "?code=c-test&state=" + encodeURIComponent(st);
  const r = await t.raw("GET", "/auth/callback" + qs, { base: O, token: null });
  assert.equal(r.status, 302);
  assert.equal(r.headers.get("location"), A + "/auth/callback" + qs);
  assert.equal(r.headers.getSetCookie().length, 0);
  assert.equal(fetches.length, 0);
  // Connect: same, through /api/connect/callback
  const cn = await state(t, "cn1", { h: "alpha.example.test", t: "alpha", p: ["admob"] });
  const rc = await t.raw("GET", "/api/connect/callback?code=c&state=" + cn, { base: O, token: null });
  assert.equal(rc.headers.get("location"), A + "/api/connect/callback?code=c&state=" + cn);
  // a Google error comes back with the state too: relayed, the partner host shows it
  const re = await t.raw("GET", "/api/connect/callback?error=access_denied&state=" + cn, { base: O, token: null });
  assert.equal(re.headers.get("location"), A + "/api/connect/callback?error=access_denied&state=" + cn);

  // never relayed: unsigned / wrong label / expired / no host / a host that is not a partner (owner, unknown, other domain)
  const bad = [
    ["/auth/callback", "x.y"],
    ["/auth/callback", await state(t, "cn1", { h: "alpha.example.test" })],
    ["/auth/callback", await state(t, "st1", { h: "alpha.example.test", x: 1 })],
    ["/auth/callback", await state(t, "st1", {})],
    ["/auth/callback", await state(t, "st1", { h: "owner.example.test" })],
    ["/auth/callback", await state(t, "st1", { h: "nope.example.test" })],
    ["/auth/callback", await state(t, "st1", { h: "evil.test" })],
  ];
  // C-P3: the 404 says why (and logs the code); only an expired state of a real partner host links back to its login
  const why = ["state", "state", "expired", "state", "host", "host", "host"];
  const logs = [];
  tc.mock.method(console, "log", (...a) => void logs.push(a.join(" ")));
  for (const [i, [path, s]] of bad.entries()) {
    const x = await t.raw("GET", path + "?code=c&state=" + s, { base: O, token: null });
    assert.equal(x.status, 404, s);
    assert.equal(x.headers.get("location"), null);
    assert.equal(x.headers.getSetCookie().length, 0);
    const body = new TextDecoder().decode(x.bytes);
    assert.ok(body.includes("Login poora nahi hua") && body.includes(`(${why[i]})</small>`), s + " → " + body);
    if (why[i] === "expired") assert.ok(body.includes('href="https://alpha.example.test/auth/login"'), body);
    else assert.ok(!body.includes("href=") && body.includes("Apni company ke dashboard address se"), s + " → " + body);
    assert.equal(logs.at(-1), "login_failed " + why[i]);
  }
  assert.equal(fetches.length, 0);
  // Connect without a partner host in the state: the owner's own callback (Access) as before → 401 without it, never a relay
  const own = await t.raw("GET", "/api/connect/callback?code=c&state=" + (await state(t, "cn1", { h: "evil.test", t: "alpha", p: ["admob"] })), { base: O, token: null });
  assert.equal(own.status, 401);
  assert.equal(fetches.length, 0);

  // the partner host takes only a state that names itself: alpha's state on beta → "Login poora nahi hua (host)", no token exchange
  const g = await googleLogin(t, tc, { host: "alpha.example.test", email: "nobody@example.test" });
  assert.equal(g.res.status, 403);   // full flow ran (state host = alpha ✓); a non-member is refused as before
  const stB = await t.raw("GET", "/auth/login", { base: A, token: null });
  const ckB = stB.headers.getSetCookie()[0].split(";")[0];
  const sB = new URL(stB.headers.get("location")).searchParams.get("state");
  tc.mock.restoreAll();
  const f2 = [];
  tc.mock.method(globalThis, "fetch", async (u) => { f2.push(String(u)); throw new Error("unexpected fetch"); });
  const cross = await t.raw("GET", "/auth/callback?code=c&state=" + encodeURIComponent(sB), { base: HOST.beta, token: null, cookie: ckB });
  assert.equal(cross.status, 403);
  assert.match(new TextDecoder().decode(cross.bytes), /\(host\)<\/small>/);
  assert.equal(f2.filter((u) => u === GOOGLE.TOKEN_URL).length, 0);
});
