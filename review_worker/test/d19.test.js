// D19 (plan D19 · C-P11, C-P3, C-P12, C-P13, C-P14): a partner host signs in with Cloudflare Access (email one-time PIN)
// through one Access app per partner that the Worker makes and keeps in sync; the Worker checks every partner request's
// Access JWT against that app's aud and the email against D1; the owner gets a seat line from 45 of 50; the Access token
// only ever touches the app + policy the Worker made for a partner host. Synthetic only (example.test, fake ids). node --test
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import {
  setupPartner, seedTenants, seedUser, partnerCookie, mockGoogle, connectFlow, connRows, audOf, testKey, HOST, ORIGIN, OWNER,
  ACC, mockAccess,
} from "./harness.js";
import { signJwt, claims, unsignedJwt, signHs256, makeKey } from "./jwt.js";
import { ensureAccess } from "../src/access.js";
import { _setJwksForTests } from "../src/auth.js";

const V = "viewer-g@example.test";
const G = "https://gamma.example.test";
const NAME = (host) => "partner login: " + host;

const owner = (t, method, path, body) => t.call(method, "/api/admin" + path, { token: t.tokens.owner, body });
const loginAt = async (email, aud) => `CF_Authorization=${await signJwt(await testKey(), claims(email, { aud: [aud] }))}`;
const rowOf = (t, id) => t.db.q("SELECT host, app_id, policy_id, aud, sync_error FROM tenant_access WHERE tenant_id = ?", id)[0];
const emailsOf = (body) => body.include.map((r) => r.email.email);
const said = (r) => r.method + " " + r.path.split("?")[0];

test("[C-D1][C-P11][C-P14] Add partner makes its own Access app: one reusable policy (owners + its users), then the OTP app using it (30 days, not in the launcher); the host serves only that app's logins; user add / delete update the policy", async (tc) => {
  const t = await setupPartner({ env: ACC });
  const cf = mockAccess(tc);
  const add = await owner(t, "POST", "/tenants", { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" });
  assert.deepEqual([add.status, add.json.access], [200, "ok"], add.text);
  assert.deepEqual(cf.calls.map((c) => c.method + " " + c.path), ["GET apps?per_page=1000&page=1", "POST policies", "POST apps"]);
  for (const c of cf.calls) assert.equal(c.auth, "Bearer " + ACC.CF_ACCESS_TOKEN);
  const [pid] = cf.pols.keys(), [made] = cf.apps.values();
  assert.deepEqual(cf.calls[1].body, { name: NAME("gamma.example.test"), decision: "allow", include: [{ email: { email: OWNER } }] });
  assert.deepEqual(cf.calls[2].body, { type: "self_hosted", name: NAME("gamma.example.test"), domain: "gamma.example.test",
    destinations: [{ type: "public", uri: "gamma.example.test" }], session_duration: "720h", app_launcher_visible: false,
    allowed_idps: [ACC.ACCESS_OTP_IDP], auto_redirect_to_identity: true, policies: [{ id: pid, precedence: 1 }] });   // the PIN only, straight to it
  assert.deepEqual(rowOf(t, "gamma"), { host: "gamma.example.test", app_id: made.id, policy_id: pid, aud: made.aud, sync_error: null });
  // a user of gamma: the policy now lists the owners + that user
  const u = await owner(t, "POST", "/users", { email: V, role: "partner_viewer", tenants: ["gamma"] });
  assert.deepEqual(u.json.access, { ok: ["gamma"], failed: [], manual: false });
  assert.deepEqual(cf.calls.slice(3).map(said), ["GET apps/" + made.id, "GET policies/" + pid, "PUT policies/" + pid]);
  assert.deepEqual(emailsOf(cf.writes().at(-1).body), [OWNER, V].sort());
  // the host takes only gamma's own app logins
  const ck = await loginAt(V, made.aud);
  const me = await t.call("GET", "/api/me", { base: G, token: null, cookie: ck });
  assert.deepEqual([me.status, me.json.email, me.json.tenant.id], [200, V, "gamma"]);
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: await loginAt(V, audOf("alpha")) })).status, 401, "alpha's app login");
  assert.equal((await t.call("GET", "/api/me", { base: HOST.alpha, token: null, cookie: ck })).status, 401, "gamma's login on alpha");
  // delete: the email leaves the policy, and its still-valid Access login is refused at the next request
  const d = await owner(t, "POST", "/users/delete", { email: V });
  assert.deepEqual(d.json.access, { ok: ["gamma"], failed: [], manual: false });
  assert.deepEqual(emailsOf(cf.writes().at(-1).body), [OWNER]);
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: ck })).status, 403);
  // the owner's panel; nothing else asked of Cloudflare; the token never stored or answered
  const list = await owner(t, "GET", "/tenants");
  assert.equal(list.json.tenants.find((x) => x.id === "gamma").access.state, "ok");
  assert.equal(list.json.tenants.find((x) => x.id === "alpha").access.state, "ok");
  assert.deepEqual(cf.other, []);
  assert.equal(cf.apps.size, 1);
  assert.equal(JSON.stringify(t.db.q("SELECT * FROM audit_log")).includes(ACC.CF_ACCESS_TOKEN), false);
  for (const r of [add, u, d, list]) assert.equal(r.text.includes(ACC.CF_ACCESS_TOKEN), false);
});

test("[C-P11] every partner request checks its Access JWT itself (cookie or header): a bad key, kid, aud, iss, exp, nbf, alg or email → nothing served, files or API", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: V, role: "partner_viewer", tenants: ["alpha"] });
  const key = await testKey(), A = HOST.alpha, now = Math.floor(Date.now() / 1000), mine = { aud: [audOf("alpha")] };
  const tok = (over = {}, k = key) => signJwt(k, claims(V, { ...mine, ...over }));
  const ways = [(jwt) => ({ cookie: "CF_Authorization=" + jwt }), (jwt) => ({ headers: { "Cf-Access-Jwt-Assertion": jwt } })];
  for (const how of ways) assert.equal((await t.raw("GET", "/sec/_core.json.gz", { base: A, token: null, ...how(await tok()) })).status, 200);
  const bad = {
    "same kid, other key": await tok({}, await makeKey("kid-test-a")),
    "unknown kid": await tok({}, await makeKey("kid-other")),
    "beta's aud": await tok({ aud: [audOf("beta")] }),
    "the owner host's aud": await tok({ aud: ["aud-test"] }),
    "no aud": await tok({ aud: undefined }),
    "other iss": await tok({ iss: "https://evil.example.test" }),
    expired: await tok({ exp: now - 3600 }),
    "not yet valid": await tok({ nbf: now + 3600 }),
    "no email": await tok({ email: undefined }),
    "alg none": unsignedJwt(claims(V, mine), { kid: "kid-test-a" }),
    HS256: await signHs256("secret", claims(V, mine), { kid: "kid-test-a" }),
    junk: "not-a-jwt",
  };
  for (const [why, jwt] of Object.entries(bad)) {
    for (const how of ways) {
      for (const p of ["/", "/sec/_core.json.gz", "/api/me"]) {
        const r = await t.call("GET", p, { base: A, token: null, ...how(jwt) });
        assert.equal(r.status, 401, `${why} ${p}`);
        assert.equal(r.text.includes("MK_"), false);
      }
    }
  }
  assert.equal((await t.call("GET", "/api/me", { base: A, token: null })).status, 401, "no login at all");
});

test("[C-P3][C-P11] the partner host's own pages: a refused email sees itself (escaped) + a link to log in with another email, never the reason; no Access app yet → 'not set up' (503); Access keys unreachable → 'try again' (503); the API gets JSON without the email", async (tc) => {
  const t = await setupPartner();
  const A = HOST.alpha, nav = { accept: "text/html,application/xhtml+xml" };
  await seedUser(t.db, { email: "off@example.test", role: "partner_viewer", tenants: ["alpha"], disabled: true });
  await seedUser(t.db, { email: "b-only@example.test", role: "partner_viewer", tenants: ["beta"] });
  const page = async (email, base = A, tenant = "alpha") => {
    const r = await t.raw("GET", "/", { base, token: null, cookie: await partnerCookie(t.env, { email, tenant }), ...nav });
    return { ...r, body: new TextDecoder().decode(r.bytes) };
  };
  for (const email of ["stranger@example.test", "off@example.test", "b-only@example.test"]) {
    const r = await page(email);
    assert.equal(r.status, 403, email);
    assert.ok(r.body.includes(`(<b>${email}</b>) ko is company ka access nahi hai — owner se baat karo.`), r.body);
    assert.ok(r.body.includes('<a href="/cdn-cgi/access/logout">Dusre email se login karein</a>'), r.body);
    assert.equal(/not_member|disabled|role/.test(r.body), false, "the reason stays hidden");
    assert.deepEqual([r.headers.get("cache-control"), r.headers.get("x-frame-options"), r.headers.getSetCookie().length], ["no-store", "DENY", 0]);
  }
  const odd = 'a<b>&"c@example.test';
  const o = await page(odd);
  assert.ok(o.body.includes("(<b>a&lt;b&gt;&amp;&quot;c@example.test</b>)") && !o.body.includes(odd), o.body);
  assert.deepEqual(t.db.q("SELECT actor, detail FROM audit_log WHERE action = 'login_denied' ORDER BY id").map((r) => r.detail),
    ["not_member", "disabled", "not_member", "not_member"], "each refusal audited with its reason (D1 only)");
  const api = await t.call("GET", "/api/me", { base: A, token: null, cookie: await partnerCookie(t.env, { email: "stranger@example.test", tenant: "alpha" }), accept: "text/html" });
  assert.deepEqual([api.status, api.json.error], [403, "forbidden"]);
  assert.equal(api.text.includes("stranger"), false);
  // no Access app made yet for a host → it stays closed ("not set up"), even for an owner's login
  await seedTenants(t.db, [{ id: "delta", name: "Delta Demo", host: "delta.example.test", access: false }]);
  t.resetCaches();
  const nr = await page(OWNER, "https://delta.example.test", "delta");
  assert.equal(nr.status, 503);
  assert.match(nr.body, /Is company ka login abhi set nahi hua — owner se baat karo\./);
  const nrApi = await t.call("GET", "/sec/_core.json.gz", { base: "https://delta.example.test", token: null });
  assert.deepEqual([nrApi.status, nrApi.json.error], [503, "not_ready"]);
  // Access's keys unreachable → "try again", nothing served
  _setJwksForTests(null);
  t.resetCaches();
  tc.mock.method(globalThis, "fetch", async () => { throw new TypeError("down"); });
  const down = await page("stranger@example.test");
  assert.equal(down.status, 503);
  assert.match(down.body, /Login abhi check nahi ho paya — thodi der baad page dobara kholo\./);
});

test("[C-P11] Google sign-in is gone: /auth/* is a 404 on partner and owner hosts (no cookie, no D1 row); the page links only to Access's logout; workers.dev and preview URLs stay off", async () => {
  const t = await setupPartner();
  const n = () => t.db.q("SELECT COUNT(*) AS n FROM audit_log")[0].n;
  const before = n();
  for (const base of [HOST.alpha, HOST.owner, ORIGIN]) {
    for (const p of ["/auth", "/auth/login", "/auth/login?r=%2F", "/auth/callback?code=c&state=s", "/auth/logout"]) {
      for (const m of ["GET", "POST"]) {
        const r = await t.raw(m, p, { base, token: null });
        assert.deepEqual([r.status, r.headers.getSetCookie().length], [404, 0], `${m} ${base}${p}`);
      }
    }
  }
  assert.equal(n(), before);
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  assert.equal(html.includes("/auth/login"), false, "no page link to the old sign-in");
  assert.ok(html.includes("/cdn-cgi/access/logout"));
  const toml = readFileSync(new URL("../wrangler.example.toml", import.meta.url), "utf8");
  assert.match(toml, /^workers_dev = false$/m);
  assert.match(toml, /^preview_urls = false$/m);
});

test("[C-P14] the token guard: only a partner host inside the owner's zone, and only the app + policy the Worker made for it; anything else is refused with nothing written, the reason kept for the owner's panel; logs a fixed code, never the token or an email", async (tc) => {
  const t = await setupPartner({ env: ACC });
  const cf = mockAccess(tc);
  const logs = [];
  tc.mock.method(console, "error", (...a) => void logs.push(a.join(" ")));
  const refused = async (id, why) => {
    const n = cf.writes().length;
    const r = await owner(t, "POST", "/access", { tenant: id });
    assert.deepEqual([r.status, r.json.error, r.json.why], [502, "access_failed", why], `${id} ${r.text}`);
    assert.ok(r.json.msg.length > 20 && !r.json.msg.includes(why), r.json.msg);   // the owner's Hinglish reason, not the code
    assert.equal(cf.writes().length, n, `${id} ${why}: nothing written to Cloudflare`);
    assert.equal(r.text.includes(ACC.CF_ACCESS_TOKEN), false);
  };
  // (a) a host the token must never get an app for: outside the owner's zone, an owner host (rows put straight in D1)
  await seedTenants(t.db, [{ id: "evil", name: "Evil", host: "evil.test", access: false }, { id: "own", name: "Own", host: "owner.example.test", access: false }]);
  await refused("evil", "guard_host");
  await refused("own", "guard_host");
  assert.deepEqual(cf.calls, [], "not even a read");
  // (b) another app already on the partner host (made by hand, or another tool's): never touched
  await seedTenants(t.db, [{ id: "zeta", name: "Zeta", host: "zeta.example.test", access: false }]);
  cf.put({ name: "someone's own app", domain: "zeta.example.test" });
  await refused("zeta", "guard_other_app");
  assert.deepEqual(rowOf(t, "zeta"), { host: "zeta.example.test", app_id: null, policy_id: null, aud: null, sync_error: "guard_other_app" });
  // ... or covering it another way: as its second hostname, a destination with a path, a wildcard (the account's every app read)
  await seedTenants(t.db, [{ id: "eta", name: "Eta", host: "eta.example.test", access: false },
    { id: "theta", name: "Theta", host: "theta.example.test", access: false }, { id: "iota", name: "Iota", host: "iota.wild.example.test", access: false }]);
  cf.put({ name: "two hosts", domain: "dash.example.test", self_hosted_domains: ["dash.example.test", "eta.example.test"] });
  cf.put({ name: "a path bypass", domain: "api.example.test", destinations: [{ type: "public", uri: "api.example.test" }, { type: "public", uri: "theta.example.test/api/*" }] });
  cf.put({ name: "a wildcard", domain: "*.wild.example.test" });
  for (const id of ["eta", "theta", "iota"]) await refused(id, "guard_other_app");
  // (c) a row whose app or policy is not the Worker's own any more
  const fresh = () => {
    cf.apps.clear();
    cf.pols.clear();
    const m = cf.mine("alpha.example.test");
    t.db.sqlite.prepare("UPDATE tenant_access SET host = 'alpha.example.test', app_id = ?, policy_id = ?, aud = ?, sync_error = NULL WHERE tenant_id = 'alpha'")
      .run(m.app.id, m.pol.id, m.app.aud);
    return m;
  };
  const spoilt = [
    ["guard_app", ({ app }) => { app.name = "renamed by hand"; }],
    ["guard_app", ({ app }) => { app.domain = "other.example.test"; }],
    ["guard_app", ({ app }) => { app.policies.push({ id: cf.policy({ name: "extra" }).id, precedence: 2 }); }],
    ["guard_app", ({ app }) => { app.self_hosted_domains = ["alpha.example.test", "finance.example.test"]; }],   // its list would open another site
    ["guard_app", ({ app }) => { app.destinations = [{ type: "public", uri: "alpha.example.test" }, { type: "public", uri: "learn.example.test/x" }]; }],
    ["guard_app", () => { t.db.sqlite.prepare("UPDATE tenant_access SET policy_id = ? WHERE tenant_id = 'alpha'").run(cf.policy({ name: NAME("alpha.example.test") }).id); }],
    ["guard_policy", ({ pol }) => { cf.put({ name: "another app", domain: "x.example.test", policies: [{ id: pol.id, precedence: 1 }] }); }],
    ["guard_policy", ({ pol }) => { pol.reusable = false; }],
    ["guard_policy", ({ pol }) => { pol.decision = "bypass"; }],
    ["guard_policy", ({ pol }) => { pol.name = "renamed"; }],
    ["guard_host", () => { t.db.sqlite.exec("UPDATE tenant_access SET host = 'other.example.test' WHERE tenant_id = 'alpha'"); }],
  ];
  for (const [why, spoil] of spoilt) {
    spoil(fresh());
    await refused("alpha", why);
  }
  // the panel shows each reason: alpha still logs in with its last good list, zeta stays closed
  const list = (await owner(t, "GET", "/tenants")).json.tenants;
  const st = (id) => list.find((x) => x.id === id).access;
  assert.deepEqual([st("alpha").state, st("alpha").made, st("alpha").why], ["error", true, "guard_host"]);
  assert.deepEqual([st("zeta").state, st("zeta").made, st("zeta").why], ["error", false, "guard_other_app"]);
  assert.match(st("zeta").msg, /pehle se kisi aur ka app hai/);
  // (d) an empty login list is never sent (it would lock everyone out)
  await assert.rejects(ensureAccess(t.env, t.db, "zeta", []), (e) => e.status === 502 && e.extra.why === "guard_emails");
  // (e) no id (or no uuid) of the account's one-time PIN login method in the config: no app made (it would offer the others)
  await seedTenants(t.db, [{ id: "kappa", name: "Kappa", host: "kappa.example.test", access: false }]);
  for (const idp of ["", "not-a-uuid"]) {
    const n = cf.writes().length;
    await assert.rejects(ensureAccess({ ...t.env, ACCESS_OTP_IDP: idp }, t.db, "kappa", [OWNER]),
      (e) => e.status === 502 && e.extra.why === "guard_idp" && /ACCESS_OTP_IDP/.test(e.extra.msg));
    assert.equal(cf.writes().length, n, "nothing written");
  }
  // the Worker's own pair, untouched → the update goes through
  const { pol } = fresh();
  const ok = await owner(t, "POST", "/access", { tenant: "alpha" });
  assert.deepEqual([ok.status, ok.json.access], [200, "ok"]);
  assert.equal(said(cf.writes().at(-1)), "PUT policies/" + pol.id);
  assert.equal(rowOf(t, "alpha").sync_error, null);
  // health lines: a fixed code per refusal, never an email, an id or the token
  const mine = logs.filter((l) => l.startsWith("access:"));
  assert.equal(mine.length, 20);
  for (const l of logs) assert.match(l, /^access: guard_[a-z_]+$/);
  assert.deepEqual(cf.other, []);
  // the token gone: every partner says so (🔄 cannot help), an old error included; a save touching no partner says nothing
  const tok = t.env.CF_ACCESS_TOKEN;
  delete t.env.CF_ACCESS_TOKEN;
  const off = (await owner(t, "GET", "/tenants")).json.tenants;
  assert.deepEqual([off.find((x) => x.id === "alpha").access, off.find((x) => x.id === "zeta").access], [{ state: "manual", made: true }, { state: "manual", made: false }]);
  assert.deepEqual((await owner(t, "POST", "/users", { email: "v2@example.test", role: "partner_viewer", tenants: ["alpha"] })).json.access, { ok: [], failed: [], manual: true });
  assert.equal((await owner(t, "POST", "/users", { email: "v2@example.test", role: "staff", tenants: [] })).json.access.manual, true, "alpha's list needed it");
  assert.deepEqual((await owner(t, "POST", "/users", { email: "v3@example.test", role: "staff", tenants: [] })).json.access, { ok: [], failed: [], manual: false });
  t.env.CF_ACCESS_TOKEN = tok;
});

test("[C-P14] a failed Cloudflare call: the new policy is deleted again when the app cannot be made; the partner is still added but closed, the reason on its row; a later 🔄 makes it; a lost row finds the Worker's own app again (never a second one)", async (tc) => {
  const t = await setupPartner({ env: ACC });
  let failApps = true;
  let failPut = false;
  const cf = mockAccess(tc, { fail: (m, p) => ((failApps && m === "POST" && p === "apps") || (failPut && m === "PUT") ? 500 : 0) });
  tc.mock.method(console, "error", () => {});
  const add = await owner(t, "POST", "/tenants", { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" });
  assert.deepEqual([add.status, add.json.access], [200, "failed"]);
  assert.deepEqual(cf.calls.map(said).slice(0, 3), ["GET apps", "POST policies", "POST apps"]);
  assert.match(said(cf.calls[3]), /^DELETE policies\/[0-9a-f-]{36}$/);
  assert.equal(cf.pols.size, 0, "the new policy was deleted again");
  assert.deepEqual(rowOf(t, "gamma"), { host: "gamma.example.test", app_id: null, policy_id: null, aud: null, sync_error: "make:http_500:1000" });
  const panel = (await owner(t, "GET", "/tenants")).json.tenants.find((x) => x.id === "gamma").access;
  assert.deepEqual([panel.state, panel.made, panel.why], ["error", false, "make:http_500:1000"]);   // + Cloudflare's error code
  assert.match(panel.msg, /OTP login set\/update nahi hua \(make:http_500:1000\) — 🔄 dobara dabao/);
  assert.equal((await t.raw("GET", "/", { base: G, token: null, accept: "text/html" })).status, 503, "closed: no Access app");
  // 🔄 once Cloudflare works again
  failApps = false;
  const r = await owner(t, "POST", "/access", { tenant: "gamma" });
  assert.deepEqual([r.status, r.json.access], [200, "ok"]);
  const [app] = cf.apps.values();
  assert.equal(rowOf(t, "gamma").aud, app.aud);
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: await loginAt(OWNER, app.aud) })).status, 200, "open for its logins");
  // the row is lost (or an Add was cut short after Cloudflare made the app): 🔄 adopts the Worker's own app, PUT only
  t.db.sqlite.exec("DELETE FROM tenant_access WHERE tenant_id = 'gamma'");
  const n = cf.calls.length;
  const again = await owner(t, "POST", "/access", { tenant: "gamma" });
  assert.deepEqual([again.status, again.json.access], [200, "ok"]);
  const pid = app.policies[0].id;
  assert.deepEqual(cf.calls.slice(n).map(said), ["GET apps", "GET apps/" + app.id, "GET policies/" + pid, "PUT policies/" + pid]);
  assert.equal(cf.apps.size, 1, "never a second app");
  assert.deepEqual(rowOf(t, "gamma"), { host: "gamma.example.test", app_id: app.id, policy_id: pid, aud: app.aud, sync_error: null });
  // a stale aud in D1 (a row made by hand, an app made again by hand): the host refuses the app's real logins until a sync
  // re-reads the app — which heals the row (never a lock-out that 🔄 cannot fix)
  t.db.sqlite.exec("UPDATE tenant_access SET aud = 'aud-stale-0000000000000000' WHERE tenant_id = 'gamma'");
  t.resetCaches();
  const ck = await loginAt(OWNER, app.aud);
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: ck })).status, 401, "the row's aud is the one checked");
  assert.equal((await owner(t, "POST", "/access", { tenant: "gamma" })).json.access, "ok");
  assert.equal(rowOf(t, "gamma").aud, app.aud);
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: ck })).status, 200, "healed");
  // the same with Cloudflare failing the list update: the aud is written first, so the logins heal anyway; the panel shows the error
  t.db.sqlite.exec("UPDATE tenant_access SET aud = 'aud-stale-0000000000000000' WHERE tenant_id = 'gamma'");
  t.resetCaches();
  failPut = true;
  const bad = await owner(t, "POST", "/access", { tenant: "gamma" });
  assert.deepEqual([bad.status, bad.json.why], [502, "sync:http_500:1000"]);
  assert.deepEqual([rowOf(t, "gamma").aud, rowOf(t, "gamma").sync_error], [app.aud, "sync:http_500:1000"]);
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: ck })).status, 200, "healed though the PUT failed");
  failPut = false;
  // the app deleted by hand in Cloudflare: 🔄 makes a new one (and its policy) and the row takes the new ids
  cf.apps.clear();
  const m = cf.calls.length;
  assert.equal((await owner(t, "POST", "/access", { tenant: "gamma" })).json.access, "ok");
  assert.deepEqual(cf.calls.slice(m).map(said), ["GET apps/" + app.id, "GET apps", "POST policies", "POST apps"]);
  const [app2] = cf.apps.values();
  assert.equal(cf.apps.size, 1);
  assert.deepEqual(rowOf(t, "gamma"), { host: "gamma.example.test", app_id: app2.id, policy_id: app2.policies[0].id, aud: app2.aud, sync_error: null });
  assert.equal((await t.call("GET", "/api/me", { base: G, token: null, cookie: await loginAt(OWNER, app2.aud) })).status, 200);
  assert.deepEqual(t.db.q("SELECT actor, tenant_id, detail FROM audit_log WHERE action = 'access_sync'"),
    [OWNER, OWNER, OWNER, OWNER].map((a) => ({ actor: a, tenant_id: "gamma", detail: JSON.stringify({ result: "ok" }) })));
  assert.deepEqual(cf.other, []);
});

test("[C-P13] seats: the whole account's Zero Trust seats (an Access or a WARP seat), every page read; ≥ 45 → warn, < 45 → none; kept 10 minutes; owner only", async (tc) => {
  const users = [...Array.from({ length: 30 }, (_, i) => ({ email: `a${i}@example.test`, access_seat: true, gateway_seat: false })),
    ...Array.from({ length: 5 }, (_, i) => ({ email: `n${i}@example.test`, access_seat: false, gateway_seat: false })),
    ...Array.from({ length: 15 }, (_, i) => ({ email: `w${i}@example.test`, access_seat: false, gateway_seat: true }))];
  const t = await setupPartner({ env: ACC });
  const cf = mockAccess(tc, { users, maxPer: 20 });
  const s = await owner(t, "GET", "/seats");
  assert.deepEqual([s.status, s.json], [200, { used: 45, limit: 50, warn: true }]);
  assert.deepEqual(cf.calls.map((c) => c.path), [1, 2, 3].map((p) => "users?per_page=1000&page=" + p));
  assert.equal((await owner(t, "GET", "/seats")).json.used, 45);
  assert.equal(cf.calls.length, 3, "kept 10 minutes in the isolate");
  users.splice(0, 1);
  t.resetCaches();
  assert.deepEqual((await owner(t, "GET", "/seats")).json, { used: 44, limit: 50, warn: false });
  assert.equal(s.text.includes("@"), false, "a count only, never a user");
  assert.equal((await t.call("GET", "/api/admin/seats", { base: HOST.alpha, token: null, cookie: await partnerCookie(t.env, { email: OWNER, tenant: "alpha" }) })).status, 404);
  assert.equal((await t.call("GET", "/api/admin/seats", { token: t.tokens.team })).status, 403);
});

test("[C-P13] a seat count that cannot be read is never silent: no token, Cloudflare refusing or unreachable → 502 seats_failed with a Hinglish reason (the page draws a red line)", async (tc) => {
  const logs = [];
  tc.mock.method(console, "error", (...a) => void logs.push(a.join(" ")));
  const t0 = await setupPartner();
  const r0 = await owner(t0, "GET", "/seats");
  assert.deepEqual([r0.status, r0.json.error, r0.json.msg], [502, "seats_failed", "Cloudflare se login seats ki ginti nahi padh paaye (no_token)"]);
  const t = await setupPartner({ env: ACC });
  mockAccess(tc, { fail: (m, p) => (p === "users" ? 403 : 0) });
  const r = await owner(t, "GET", "/seats");
  assert.deepEqual([r.status, r.json.error, r.json.why], [502, "seats_failed", "http_403:1000"]);
  tc.mock.method(globalThis, "fetch", async () => { throw new TypeError("down"); });
  t.resetCaches();
  assert.equal((await owner(t, "GET", "/seats")).json.why, "net");
  // fewer users came back than total_count says (a page size cut, total_pages counted with the asked one): an error, never a low count
  mockAccess(tc, { users: Array.from({ length: 30 }, (_, i) => ({ email: `s${i}@example.test`, access_seat: true })), maxPer: 20, badPages: true });
  t.resetCaches();
  assert.equal((await owner(t, "GET", "/seats")).json.why, "short");
  assert.deepEqual(logs, ["access: seats no_token", "access: seats http_403:1000", "access: seats net", "access: seats short"]);
});

test("[C-P13][C-P14] the owner's page: the seat line (from 45 an amber line with used / 50 and the cost, below 45 nothing, unreadable a red line; a partner page never asks) and each partner's OTP login line in Partners & Users", async () => {
  const html = readFileSync(new URL("../../frontend/index.html", import.meta.url), "utf8");
  const cut = (from, to) => html.slice(html.indexOf(from), html.indexOf(to));
  const ctx = { puE: (v) => String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"), smpIst: (v) => "IST(" + v + ")" };
  vm.runInNewContext(cut("let SEATS=null", "// ---------- Connect (D9") + cut("function puAccess(", "async function puEnsure(")
    + ";this.set=(v)=>{SEATS=v};this.line=seatLineHtml;this.acc=puAccess;this.txt=puAccTxt;", ctx);
  assert.equal(ctx.line(), "", "not read yet");
  ctx.set({ used: 45, limit: 50, warn: true });
  const warn = ctx.line();
  assert.ok(warn.includes('class="banner dcheck"') && warn.includes("<b>45 / 50</b>") && warn.includes("~$7/month") && warn.includes("aap tay karein"), warn);
  ctx.set({ used: 44, limit: 50, warn: false });
  assert.equal(ctx.line(), "");
  ctx.set({ err: "Cloudflare <x>" });
  assert.equal(ctx.line(), '<div class="banner fault">⚠️ Cloudflare &lt;x></div>', "the Worker's reason, said once");
  const acc = (access) => ctx.acc({ id: "gamma", access });
  assert.match(acc({ state: "ok", at: "2026-12-04T09:00:00Z" }), /🔐 OTP login on — sirf is partner ke users \+ owner · list IST\(2026-12-04T09:00:00Z\) ko update.*data-pu-acc="gamma">🔄 OTP login update karo/);
  assert.match(acc({ state: "error", made: true, msg: "m1" }), /❌ OTP login: m1 \(login chal raha hai, purani list se\)/);
  assert.match(acc({ state: "error", made: false, msg: "m2" }), /❌ OTP login: m2 — address abhi band hai.*🔄 OTP login set karo/);
  assert.match(acc({ state: "manual" }), /token nahi hai \(address band hai\)/);
  assert.match(acc({ state: "manual", made: true }), /OTP login list update nahi hoti — Worker me Cloudflare Access ka token nahi hai \(login purani list se chal raha hai\)/);
  assert.match(acc({ state: "none" }), /OTP login abhi set nahi — address band hai/);
  assert.equal(ctx.txt({ ok: ["gamma"], failed: [], manual: false }), "");
  assert.match(ctx.txt({ ok: [], failed: ["gamma"], manual: false }), /OTP login list update nahi hui: gamma/);
  assert.match(ctx.txt({ ok: [], failed: [], manual: true }), /OTP login list update nahi hui: Worker me Cloudflare Access ka token nahi/, "a save without the token is never silent");
  // only the owner's page asks for the seat count (once); a partner page (no admin_api) never does, and draws no seat line
  const asked = [];
  const c2 = { ME: null, puE: ctx.puE, document: { getElementById: () => null },
    puApi: async (m, p) => { asked.push(m + " " + p); return { status: 200, data: { used: 46, limit: 50, warn: true } }; } };
  vm.runInNewContext(cut("let SEATS=null", "// ---------- Connect (D9") + ";this.ask=seatsEnsure;this.line=seatLineHtml;", c2);
  for (const me of [null, { admin_api: false, tenant: { id: "alpha" } }]) {
    c2.ME = me;
    await c2.ask();
  }
  assert.deepEqual([asked, c2.line()], [[], ""], "a partner page: no request, no line");
  c2.ME = { admin_api: true };
  await c2.ask();
  await c2.ask();
  assert.deepEqual(asked, ["GET seats"], "the owner's page asks once");
  assert.match(c2.line(), /46 \/ 50/);
  assert.match(html, /if\(ME&&ME\.admin_api\)\{ bn\.innerHTML\+='<div id="seatbn">'\+seatLineHtml\(\)\+'<\/div>'; seatsEnsure\(\); \}/, "the line's only place: the owner's banner");
  assert.equal(html.match(/(?<!function )seatsEnsure\(\)/g).length, 1, "asked from one place only");
});

test("[C-P12] after an OTP login, 🔗 Connect with another Gmail on Google's screen → this company's line, with that Gmail", async (tc) => {
  const t = await setupPartner();
  const ADMIN = "admin-a@example.test";
  await seedUser(t.db, { email: ADMIN, role: "partner_admin", tenants: ["alpha"] });
  const ck = await partnerCookie(t.env, { email: ADMIN, tenant: "alpha" });
  const g = mockGoogle(tc);
  g.ident = { sub: "300000000000000000001", email: "other.gmail@example.test" };
  const f = await connectFlow(t, tc, { g, base: HOST.alpha, cookie: ck, products: ["admob"] });
  assert.equal(f.callback.headers.get("location"), "/?cn=ok");
  const [r] = connRows(t.db);
  assert.deepEqual([r.tenant_id, r.consent_by, r.google_email, r.owner_made], ["alpha", ADMIN, "other.gmail@example.test", 0]);
  assert.deepEqual(f.scans.map((x) => x.status), [200]);
});
