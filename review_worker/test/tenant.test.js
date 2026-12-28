// Tenant gate (tenant.js through the real Worker entry): partner hosts, owner host, legacy mode. node --test
// Synthetic only: tenants alpha / beta, hosts *.example.test, markers MK_<SECTION> inside the fake assets.
import test from "node:test";
import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { readFileSync } from "node:fs";
import {
  setup, setupPartner, partnerSite, partnerDashboard, partnerCookie, seedUser, seedOff, seedRow, siteFiles, HOST, ACCOUNTS, pub, K, D1, LABEL, SEEN,
} from "./harness.js";
import { signJwt, claims, jwksOf, TEAM, TEAMMATE, OWNER } from "./jwt.js";
import { REG } from "../src/sections.js";
import { classify, effectiveOff, meView, LOCK_REFRESH_S } from "../src/tenant.js";

const A = HOST.alpha, B = HOST.beta, O = HOST.owner;
const VIEWER_A = "viewer-a@example.test", ADMIN_A = "admin-a@example.test", VIEWER_B = "viewer-b@example.test";

/** alpha + beta partners seeded; returns their session cookies. */
async function partners(t) {
  await seedUser(t.db, { email: VIEWER_A, role: "partner_viewer", tenants: ["alpha"] });
  await seedUser(t.db, { email: ADMIN_A, role: "partner_admin", tenants: ["alpha"] });
  await seedUser(t.db, { email: VIEWER_B, role: "partner_viewer", tenants: ["beta"] });
  return {
    a: await partnerCookie(t.env, { email: VIEWER_A, host: "alpha.example.test", tenant: "alpha" }),
    admin: await partnerCookie(t.env, { email: ADMIN_A, host: "alpha.example.test", tenant: "alpha" }),
    b: await partnerCookie(t.env, { email: VIEWER_B, host: "beta.example.test", tenant: "beta" }),
  };
}
const raw = (t, base, path, cookie, opt = {}) => t.raw("GET", path, { base, token: null, cookie, ...opt });
const me = async (t, base, cookie) => (await t.call("GET", "/api/me", { base, token: null, cookie })).json;
/** Response bytes as text: gunzipped when gzip, else latin1 (an ASCII marker stays findable). */
const textOf = (bytes) => (bytes[0] === 0x1f && bytes[1] === 0x8b ? gunzipSync(bytes).toString("utf8") : Buffer.from(bytes).toString("latin1"));
const same = (a, b) => a.length === b.length && Buffer.compare(Buffer.from(a), Buffer.from(b)) === 0;
const VALUE_PATHS = ["/sec/value.json.gz", "/value_a1a1a1a1a1a1.json.gz", "/roi_a1a1a1a1a1a1.json.gz", "/source_a1a1a1a1a1a1.json.gz",
  "/roi.json.gz", "/source.json.gz"];
const REVIEW_PATHS = ["/review/index.json", "/review/days/2026-10-01.json.gz", "/api/review/me", "/api/marks"];

test("[C-D1][C-P11] a partner host serves nothing without its own Access login (a page navigation gets the login page, 401, no redirect); with it the page and /api/me work; one login row per Access login", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: VIEWER_A, role: "partner_viewer", tenants: ["alpha"] });
  const nav = await raw(t, A, "/", null, { accept: "text/html,application/xhtml+xml" });
  assert.deepEqual([nav.status, nav.headers.get("location")], [401, null], "no Google sign-in any more: the Access login is the only one");
  assert.match(textOf(nav.bytes), /Login nahi hua ya khatam ho gaya\. <a href="\/cdn-cgi\/access\/logout">Dobara login karein<\/a>/);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", null)).status, 401, "not a page navigation: 401, no page");
  const m = await t.call("GET", "/api/me", { base: A, token: null, accept: "text/html" });
  assert.deepEqual([m.status, m.json && m.json.login], [401, true], "the API never gets the page");
  const ck = await partnerCookie(t.env, { email: VIEWER_A, tenant: "alpha" });
  const page = await raw(t, A, "/", ck);
  assert.equal(page.status, 200);
  assert.ok(same(page.bytes, Buffer.from(siteFiles()["/index.html"])));
  const j = await me(t, A, ck);
  assert.deepEqual([j.email, j.role, j.tenant, j.ro, j.admin, j.admin_api], [VIEWER_A, "partner_viewer", { id: "alpha", name: "Alpha Demo" }, true, false, false]);
  // one audit row per Access login (its iat): not per request, not per isolate; a new OTP login writes the next one
  t.resetCaches();
  assert.equal((await raw(t, A, "/sec/_core.json.gz", ck)).status, 200);
  const logins = () => t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log");
  assert.deepEqual(logins(), [{ actor: VIEWER_A, tenant_id: "alpha", action: "login", detail: "partner_viewer" }]);
  const again = await partnerCookie(t.env, { email: VIEWER_A, tenant: "alpha", over: { iat: Math.floor(Date.now() / 1000) + 30 } });
  assert.equal((await raw(t, A, "/sec/_core.json.gz", again)).status, 200);
  assert.equal(logins().length, 2, "a new OTP login = a new row");
  // asset responses are never indexed, framed or kept in a shared cache
  assert.equal(page.headers.get("cache-control"), "private, no-cache");
  assert.match(page.headers.get("x-robots-tag"), /noindex/);
  assert.equal(page.headers.get("x-frame-options"), "DENY");
  assert.equal(page.headers.get("referrer-policy"), "no-referrer");
  assert.match(page.headers.get("set-cookie"), /^pm=1; /, "the partner's page marks itself so it never falls back to the owner files");
  assert.equal((await raw(t, A, "/index.html", ck)).headers.get("set-cookie") !== null, true);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", ck)).headers.get("set-cookie"), null, "only the page");
  assert.equal((await raw(t, A, "/nope.html", ck)).status, 404);
});

test("[C-D2a] a section OFF for alpha: its files, API and tab are gone; what needs it goes with it", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  await seedOff(t.db, "alpha", "value");
  t.resetCaches();
  for (const p of VALUE_PATHS) {
    const r = await raw(t, A, p, c.a);
    assert.equal(r.status, 404, p);
    assert.equal(textOf(r.bytes).includes("MK_VALUE"), false, p);
  }
  const j = await me(t, A, c.a);
  assert.equal(j.sections.includes("value"), false);
  assert.equal(j.sec.includes("value"), false);
  assert.ok(["value"].every((x) => j.tabs_off.includes(x)));
  assert.equal(j.sections.includes("review"), false, "review needs value");
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 200, "shared stays");

  const u = await setupPartner();
  const cu = await partners(u);
  await seedOff(u.db, "alpha", "uninstall");
  u.resetCaches();
  for (const p of REVIEW_PATHS) assert.equal((await raw(u, A, p, cu.a)).status, 404, p);
  assert.equal((await u.call("POST", "/api/marks", { base: A, token: null, cookie: cu.a, body: {}, origin: A })).status, 404);
  const ju = await me(u, A, cu.a);
  for (const x of ["uninstall", "review", "hubrv"]) assert.ok(ju.tabs_off.includes(x), x);
});

test("[C-D2b] the same switches do not touch beta", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  await seedOff(t.db, "alpha", "value", "uninstall");
  t.resetCaches();
  for (const [p, mk] of [["/sec/value.json.gz", "MK_VALUE"], ["/roi.json.gz", "MK_VALUE"], ["/sec/uninstall.json.gz", "MK_UNINSTALL"],
    ["/review/index.json", "MK_REVIEW"], ["/review/days/2026-10-01.json.gz", "MK_REVIEW"]]) {
    const r = await raw(t, B, p, c.b);
    assert.equal(r.status, 200, p);
    assert.ok(textOf(r.bytes).includes(mk), p);
  }
  assert.equal((await raw(t, B, "/api/config/status", c.b)).status, 200);
  // the team's review state and saved marks carry reviewer emails and private notes: never served to a partner
  for (const p of ["/api/review/me", "/api/marks"]) assert.equal((await raw(t, B, p, c.b)).status, 404, p);
  const j = await me(t, B, c.b);
  assert.ok(j.sections.includes("value") && j.sections.includes("uninstall") && j.sections.includes("review"));
  assert.deepEqual(j.tabs_off, []);
});

test("[C-D3] no switch row = every section ON; the registry decides; an unregistered file fails closed", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  const all = REG.sections.map((s) => s.id);
  for (const [base, cookie] of [[A, c.a], [B, c.b]]) {
    const j = await me(t, base, cookie);
    assert.deepEqual(j.sections, all);
    assert.deepEqual(j.tabs_off, []);
  }
  const zeta = { id: "zeta", label: "Zeta", tabs: ["zt"], keys: ["zk"], files: [], prefixes: ["zeta_"], api: [], needs: [] };
  const reg = { ...REG, sections: [...REG.sections, zeta] };
  assert.equal(classify("/zeta_a1a1a1a1a1a1.json.gz", reg), "zeta");
  assert.equal(effectiveOff([], reg).has("zeta"), false);
  assert.ok(meView(reg, effectiveOff([], reg)).sections.includes("zeta"));
  assert.ok(meView(reg, effectiveOff(["zeta"], reg)).tabs_off.includes("zt"));
  assert.equal(classify("/zeta_a1a1a1a1a1a1.json.gz"), null);
  t.assets.files["/zeta_a1a1a1a1a1a1.json.gz"] = "MK_ZETA";
  assert.equal((await raw(t, A, "/zeta_a1a1a1a1a1a1.json.gz", c.a)).status, 404);
  for (const [p, want] of JSON.parse(readFileSync(new URL("./sections_cases.json", import.meta.url), "utf8"))) {
    assert.equal(classify(p), want, p);
  }
});

test("[C-D3] needs closure: off ids pull in every section that needs them, to a fixpoint (injected registry)", () => {
  const sec = (id, needs = []) => ({ id, label: id, tabs: [], keys: [], files: [], prefixes: [], api: [], needs });
  const reg = { ...REG, sections: [sec("a"), sec("b", ["a"]), sec("c", ["b"]), sec("d", ["e"]), sec("e"), sec("f")] };
  assert.deepEqual([...effectiveOff(["a"], reg)].sort(), ["a", "b", "c"]);
  assert.deepEqual([...effectiveOff(["e"], reg)].sort(), ["d", "e"]);
  assert.deepEqual([...effectiveOff(["nope", "f"], reg)], ["f"], "unknown ids are dropped");
  assert.deepEqual([...effectiveOff([], reg)], []);
  // the real registry: every section that needs an off one is off with it
  for (const s of REG.sections) for (const n of s.needs) assert.ok(effectiveOff([n]).has(s.id), `${s.id} needs ${n}`);
});

test("[C-D4] an unknown host serves nothing and never asks ASSETS; the owner host is unchanged; a beta cookie is worth nothing on alpha", async (tc) => {
  const t = await setupPartner();
  const c = await partners(t);
  const FIN = "https://finance.example.test";
  const before = t.assets.calls.length;
  for (const p of ["/", "/dashboard.json.gz", "/api/review/me", "/auth/login"]) assert.equal((await raw(t, FIN, p, c.a)).status, 404, p);
  assert.equal(t.assets.calls.length, before);
  // owner host: Access token → the page, the same bytes as legacy mode (the headers are the Worker's)
  const legacy = await setup({ files: partnerSite() });
  const lg = await legacy.raw("GET", "/", { token: legacy.tokens.owner });
  tc.mock.method(globalThis, "fetch", async (u) => {
    assert.equal(String(u), `https://${TEAM}/cdn-cgi/access/certs`);
    return new Response(JSON.stringify(jwksOf(t.key)), { status: 200 });
  });
  const ow = await raw(t, O, "/", null, { token: t.tokens.owner });
  assert.equal(ow.status, 200);
  assert.ok(same(ow.bytes, lg.bytes));
  assert.equal(ow.headers.get("cache-control"), "private, no-cache");
  assert.equal(lg.headers.get("cache-control"), null, "legacy assets are untouched");
  assert.equal((await raw(t, O, "/", null, { token: null })).status, 401, "no Access token on the owner host");
  // AM1: the owner reads the full dashboard.json.gz exactly as before; a partner never gets it (nor the account list)
  const full = await raw(t, O, "/dashboard.json.gz", null, { token: t.tokens.owner });
  assert.equal(full.status, 200);
  assert.ok(same(full.bytes, Buffer.from(partnerSite()["/dashboard.json.gz"])));
  assert.equal(textOf(full.bytes).includes("MK_VALUE"), true);
  tc.mock.restoreAll();
  // beta's cookie is worth nothing on alpha
  const r = await raw(t, A, "/sec/_core.json.gz", c.b);
  assert.equal(r.status, 401);
  assert.equal((await raw(t, A, "/", c.b, { accept: "text/html" })).status, 401, "D19: the login page, never a redirect");
  assert.equal(/^\s*(routes|route|custom_domains?|pattern)\b.*\*/m.test(readFileSync(new URL("../wrangler.example.toml", import.meta.url), "utf8")), false);
});

// The owner-host staff scope (LP8: only assigned partners, per tree) is tested in roots.test.js on separate roots; the
// harness default gives alpha and beta the same accounts, so here staff of every tenant and the partner-host rule only.
test("[C-D6] on a partner host staff need only that tenant; on the owner host staff of every tenant keep today's access", async (tc) => {
  const t = await setupPartner();
  const tok = (email) => signJwt(t.key, claims(email));
  await seedUser(t.db, { email: "staff-a@example.test", role: "staff", tenants: ["alpha"] });
  await seedUser(t.db, { email: "staff-b@example.test", role: "staff", tenants: ["beta"] });
  await seedUser(t.db, { email: "staff-ab@example.test", role: "staff", tenants: ["alpha", "beta"] });
  await seedUser(t.db, { email: "off@example.test", role: "staff", tenants: ["alpha", "beta"], disabled: true });
  const full = await tok("staff-ab@example.test");
  assert.equal((await t.raw("GET", "/", { token: full })).status, 200);
  assert.equal((await t.get("me", { token: full })).status, 200);
  const j = (await t.call("GET", "/api/me", { token: full })).json;
  assert.deepEqual([j.role, j.admin, j.admin_api, j.ro, j.tenant], ["staff", false, false, false, null]);
  assert.equal((await t.get("me", { token: await tok("off@example.test") })).status, 403, "disabled");
  assert.equal((await t.get("me", { token: await tok("nobody@example.test") })).status, 403, "unknown");
  assert.equal((await t.get("me", { token: t.tokens.owner })).status, 200, "ADMIN_EMAILS owner needs no row");
  // AM5: the partner host takes staff assigned to THAT tenant only
  const ck = (email) => partnerCookie(t.env, { email, tenant: "alpha" });   // an Access login of alpha's own app
  const on = async (email) => (await raw(t, A, "/sec/_core.json.gz", await ck(email))).status;
  assert.equal(await on("staff-a@example.test"), 200);
  assert.equal(await on("staff-ab@example.test"), 200);
  assert.equal(await on("staff-b@example.test"), 403, "staff of another tenant");
  assert.equal(await on("off@example.test"), 403, "disabled staff");
  assert.deepEqual(t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log ORDER BY id"), [
    { actor: "staff-a@example.test", tenant_id: "alpha", action: "login", detail: "staff" },
    { actor: "staff-ab@example.test", tenant_id: "alpha", action: "login", detail: "staff" },
    { actor: "staff-b@example.test", tenant_id: "alpha", action: "login_denied", detail: "not_member" },
    { actor: "off@example.test", tenant_id: "alpha", action: "login_denied", detail: "disabled" }]);
  // the login is bound to its host's own Access app
  assert.equal((await raw(t, B, "/sec/_core.json.gz", await ck("staff-a@example.test"))).status, 401);
});

test("[C-D6] staff on a partner host see every section (OFF is the partner's), read-only, and the lock still applies", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: "staff-a@example.test", role: "staff", tenants: ["alpha"] });
  await seedUser(t.db, { email: VIEWER_A, role: "partner_viewer", tenants: ["alpha"] });
  const st = await partnerCookie(t.env, { email: "staff-a@example.test", host: "alpha.example.test", tenant: "alpha" });
  const pv = await partnerCookie(t.env, { email: VIEWER_A, host: "alpha.example.test", tenant: "alpha" });
  await seedOff(t.db, "alpha", "value", "uninstall");
  t.resetCaches();
  const all = REG.sections.map((x) => x.id);
  const js = await me(t, A, st);
  assert.deepEqual([js.role, js.ro, js.admin, js.admin_api, js.tenant, js.locked, js.sections, js.tabs_off], ["staff", true, false, false, { id: "alpha", name: "Alpha Demo" }, false, all, []]);
  assert.deepEqual((await me(t, A, pv)).sections.includes("value"), false, "the partner's own user still has value OFF");
  for (const p of ["/sec/value.json.gz", "/roi.json.gz", "/review/index.json", "/sec/_core.json.gz"]) assert.equal((await raw(t, A, p, st)).status, 200, p);
  assert.equal((await raw(t, A, "/sec/value.json.gz", pv)).status, 404);
  // nothing owner-only, nothing writable
  for (const p of ["/dashboard.json.gz", "/_accounts.json", "/api/admin/users", "/api/review/me", "/api/marks", "/api/config/save"]) {
    assert.equal((await raw(t, A, p, st)).status, 404, p);
  }
  const w = await t.call("POST", "/api/me", { base: A, token: null, cookie: st, body: {}, origin: A });
  assert.deepEqual([w.status, w.json.error], [403, "read_only"]);
  // lock: one build account is not alpha's
  t.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'alpha' AND account_id = '" + ACCOUNTS[1] + "'");
  t.resetCaches();
  assert.equal((await raw(t, A, "/sec/_core.json.gz", st)).status, 404);
  const lk = await me(t, A, st);
  assert.deepEqual([lk.locked, lk.sections, lk.sec, lk.role], [true, [], [], "staff"]);
});

test("[C-D6] a staff session dies when the owner unassigns the user from the tenant", async (tc) => {
  const t = await setupPartner();
  const staff = "staff-a@example.test";
  await seedUser(t.db, { email: staff, role: "staff", tenants: ["alpha"] });
  const c = await partnerCookie(t.env, { email: staff, host: "alpha.example.test", tenant: "alpha" });
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c)).status, 200);
  const r = await t.call("POST", "/api/admin/users", { token: t.tokens.owner, body: { email: staff, role: "staff", tenants: ["beta"] } });
  assert.equal(r.status, 200);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c)).status, 403, "the next request, same Access login");
  assert.equal((await raw(t, A, "/sec/_core.json.gz", await partnerCookie(t.env, { email: staff, tenant: "alpha" }))).status, 403, "a new OTP login too");
});

test("[C-O1] the owner signs in on a partner host and gets exactly its viewer's view: read-only, nothing owner-only, worth nothing elsewhere", async (tc) => {
  const t = await setupPartner();
  await seedUser(t.db, { email: VIEWER_A, role: "partner_viewer", tenants: ["alpha"] });
  await seedOff(t.db, "alpha", "value");
  t.resetCaches();
  const pv = await partnerCookie(t.env, { email: VIEWER_A, host: "alpha.example.test", tenant: "alpha" });
  const oc = await partnerCookie(t.env, { email: OWNER, tenant: "alpha" });   // D19: the owner's OTP login on alpha's own Access app
  const jo = await me(t, A, oc), jv = await me(t, A, pv);
  assert.deepEqual([jo.email, jo.role, jo.tenant, jo.ro, jo.admin, jo.admin_api], [OWNER, "partner_viewer", { id: "alpha", name: "Alpha Demo" }, true, false, false]);
  for (const k of ["sections", "tabs_off", "sec", "locked"]) assert.deepEqual(jo[k], jv[k], k);   // the viewer's view, OFF included
  let compared = 0;
  for (const p of Object.keys(partnerSite())) {   // every file the partner site has: what the viewer gets, byte for byte
    const a = await raw(t, A, p, oc), b = await raw(t, A, p, pv);
    assert.equal(a.status, b.status, p);
    if (a.status === 200) { assert.ok(same(a.bytes, b.bytes), p); compared++; }
  }
  assert.ok(compared > 10, `only ${compared} files compared`);
  for (const p of ["/dashboard.json.gz", "/_accounts.json", "/sec/value.json.gz", "/api/admin/users", "/api/admin/tenants", "/api/review/me", "/api/marks"]) {
    assert.equal((await raw(t, A, p, oc)).status, 404, p);
  }
  const w = await t.call("POST", "/api/me", { base: A, token: null, cookie: oc, body: {}, origin: A });
  assert.deepEqual([w.status, w.json.error], [403, "read_only"]);
  for (const p of ["/api/config/save", "/api/admin/users", "/api/connect/start", "/api/marks"]) {
    const x = await t.call("POST", p, { base: A, token: null, cookie: oc, body: {}, origin: A });
    assert.ok(x.status === 403 || x.status === 404, `${p} ${x.status}`);
  }
  assert.equal((await raw(t, B, "/sec/_core.json.gz", oc)).status, 401, "alpha's owner cookie is nothing on beta");
  assert.ok([401, 404].includes((await raw(t, O, "/", oc)).status), "the owner host still needs Access");
  assert.deepEqual(t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log WHERE action LIKE 'login%' AND actor = ?", OWNER), [
    { actor: OWNER, tenant_id: "alpha", action: "login", detail: "owner" }]);
});

test("[C-O2] the owner's partner login ends when the email leaves ADMIN_EMAILS; the owner's email is still no user; strangers still refused", async () => {
  const t = await setupPartner();
  const oc = await partnerCookie(t.env, { email: OWNER, tenant: "beta" });
  assert.equal((await raw(t, B, "/sec/_core.json.gz", oc)).status, 200, "every partner host, no setup per partner");
  const keep = t.env.ADMIN_EMAILS;
  t.env.ADMIN_EMAILS = "someone-else@example.test";
  t.resetCaches();
  assert.equal((await raw(t, B, "/sec/_core.json.gz", oc)).status, 403, "the next request");
  t.env.ADMIN_EMAILS = keep;
  t.resetCaches();
  const add = await t.call("POST", "/api/admin/users", { token: t.tokens.owner, body: { email: OWNER, role: "partner_viewer", tenants: ["beta"] } });
  assert.deepEqual([add.status, add.json.field], [400, "email"]);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM users")[0].n, 0);
  const other = await raw(t, B, "/", await partnerCookie(t.env, { email: "stranger@example.test", tenant: "beta" }), { accept: "text/html" });
  assert.equal(other.status, 403);
  assert.match(textOf(other.bytes), /\(<b>stranger@example\.test<\/b>\) ko is company ka access nahi hai/);
  assert.deepEqual(t.db.q("SELECT actor, action, detail FROM audit_log WHERE action LIKE 'login%' ORDER BY rowid"), [
    { actor: OWNER, action: "login", detail: "owner" }, { actor: OWNER, action: "login_denied", detail: "not_member" },
    { actor: "stranger@example.test", action: "login_denied", detail: "not_member" }]);
});

test("[C-D8] a partner admin is still read-only: no save, no review action, no mark", async (tc) => {
  const t = await setupPartner();
  const c = await partners(t);
  const calls = [];
  tc.mock.method(globalThis, "fetch", async (u) => {
    calls.push(String(u));
    return new Response("{}", { status: 200 });
  });
  const post = (path, body) => t.call("POST", path, { base: A, token: null, cookie: c.admin, body, origin: A });
  const save = await post("/api/config/save", { file: "app_names", content: "{}" });
  assert.ok([403, 404].includes(save.status));
  const act = await post("/api/me", {});
  assert.deepEqual([act.status, act.json.error, act.json.msg], [403, "read_only", "Sirf dekh sakte ho — badlav owner karega"]);
  for (const [p, body] of [["/api/review/action", { d: D1, act: "ok", app: K.a }], ["/api/marks", { app_id: "x", date: "2026-10-01", name: "n" }],
    ["/api/review/decide", { flag_id: 1, decision: "theek" }]]) assert.equal((await post(p, body)).status, 404, p);
  assert.equal((await post("/api/levels/act", {})).status, 404);
  assert.equal((await t.call("GET", "/api/levels", { base: A, token: null, cookie: c.admin })).status, 404);
  assert.deepEqual(calls, [], "GitHub is never reached");
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM rv_actions")[0].n, 0);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM cmp_marks")[0].n, 0);
  const st = await t.call("GET", "/api/config/status", { base: A, token: null, cookie: c.admin });
  assert.equal(st.status, 200);
  assert.equal(st.json.admin, false);
  const j = await me(t, A, c.admin);
  assert.deepEqual([j.role, j.ro, j.admin, j.admin_api], ["partner_admin", true, false, false]);
});

const API_PATHS = ["/api/me", "/api/review/me", "/api/review/day?d=" + D1, "/api/review/calendar?from=2026-10-01&to=2026-10-02", "/api/review/action",
  "/api/review/decide", "/api/config/status", "/api/config/save", "/api/marks", "/api/marks/delete", "/api/levels", "/api/levels/act", "/api/checks", "/api/checks/mark",
  "/api/admin/users", "/api/admin/tenants", "/api/admin/audit", "/api/admin/sections", "/api/admin/users/delete",
  "/api/connect/start", "/api/connect/callback", "/api/connect/list", "/api/connect/scan", "/api/connect/delete",
  "/api/runner/tenants", "/api/runner/manifest", "/api/runner/token"];

test("[C-L1] alpha's session is worth nothing on beta: no path, no API, forged or tampered cookie", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  const site = partnerSite();
  const paths = [...Object.keys(site), ...API_PATHS];
  for (const accept of [undefined, "text/html"]) {
    for (const p of paths) {
      for (const method of ["GET", "POST"]) {
        const opt = { base: B, token: null, cookie: c.a, accept, body: method === "POST" ? {} : undefined, origin: B };
        const r = await t.raw(method, p, opt);
        assert.ok(r.status < 200 || r.status > 299, `${method} ${p} → ${r.status}`);
        for (const [, bytes] of Object.entries(site)) assert.equal(same(r.bytes, Buffer.from(bytes)) && r.bytes.length > 0, false, `${method} ${p} leaked an asset`);
      }
    }
  }
  const forged = await partnerCookie(t.env, { email: VIEWER_A, host: "beta.example.test", tenant: "alpha" });
  assert.equal((await raw(t, B, "/sec/_core.json.gz", forged)).status, 401);
  const [name, val] = c.a.split("=");
  const flip = val.slice(0, -2) + (val.endsWith("AA") ? "BB" : "AA");
  assert.equal((await raw(t, A, "/sec/_core.json.gz", `${name}=${flip}`)).status, 401);
  const [h, pl, sg] = val.split(".");   // D19: the Access JWT with another email in it (signature kept)
  const evil = Buffer.from(JSON.stringify({ ...JSON.parse(Buffer.from(pl, "base64url").toString()), email: VIEWER_B })).toString("base64url");
  assert.equal((await raw(t, A, "/sec/_core.json.gz", `${name}=${h}.${evil}.${sg}`)).status, 401);
  // a valid login whose user lost the tenant, or was disabled, is out at once (caches dropped by the write path in prod)
  t.db.sqlite.exec(`UPDATE users SET disabled = 1 WHERE email = '${VIEWER_A}'`);
  t.resetCaches();
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 403);
});

test("[C-L2] with value and uninstall OFF nothing of them (or of review) is reachable, in any body", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  await seedOff(t.db, "alpha", "value", "uninstall");
  t.resetCaches();
  const urls = [...Object.keys(partnerSite()), ...API_PATHS.filter((p) => !p.startsWith("/api/admin"))];
  const bodies = [];
  let ok = 0;
  for (const p of urls) {
    const r = await raw(t, A, p, c.a);
    if (r.status === 200) ok += 1;
    bodies.push(textOf(r.bytes));
  }
  assert.ok(ok > 8, "shared things are reachable");
  const all = bodies.join("\n");
  for (const s of ["MK_VALUE", "MK_UNINSTALL", "MK_REVIEW", ...Object.values(K), ...Object.values(K).map(LABEL)]) {
    assert.equal(all.includes(s), false, s);
  }
  assert.ok(all.includes("MK_SHARED"));
});

test("[C-L2] the owner team's emails and private notes never reach a partner (review state and marks are owner-only)", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  const note = await t.post("action", { d: D1, act: "note", app: K.a, note: "internal owner note XYZ" }, { token: t.tokens.owner });
  assert.equal(note.status, 200);
  const urls = [...Object.keys(partnerSite()), ...API_PATHS.filter((p) => !p.startsWith("/api/admin"))];
  const all = [];
  for (const p of urls) all.push(textOf((await raw(t, A, p, c.a)).bytes));
  for (const p of ["/api/review/day?d=" + D1, "/api/review/me", "/api/marks"]) assert.equal((await raw(t, A, p, c.a)).status, 404, p);
  for (const s of ["owner@example.test", TEAMMATE, "internal owner note XYZ"]) assert.equal(all.join("\n").includes(s), false, s);
});

test("[C-G1] all sections ON: the core plus every sec/ part is the whole dashboard", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  const j = await me(t, A, c.a);
  const core = JSON.parse(textOf((await raw(t, A, "/sec/_core.json.gz", c.a)).bytes));
  let merged = {};
  for (const id of j.sec) {
    const r = await raw(t, A, `/sec/${id}.json.gz`, c.a);
    assert.equal(r.status, 200, id);
    merged = { ...merged, ...JSON.parse(textOf(r.bytes)) };
  }
  assert.deepEqual({ ...merged, ...core }, partnerDashboard());
});

test("[C-L2][C-D4] the lock: one build account that is not the partner's → no data, no API, a Hinglish page; others are untouched", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  const first = await raw(t, A, "/sec/_core.json.gz", c.a);
  assert.equal(first.status, 200, "unlocked while the partner owns every build account");
  // straight in D1 (beta keeps ACCOUNTS, so the admin API would answer account_taken): this test is about the lock
  const setAlpha = (accounts) => {
    t.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'alpha'");
    for (const x of accounts) t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('alpha', ?)").run(x);
    t.resetCaches();
  };
  setAlpha([ACCOUNTS[0]]);
  for (const p of ["/sec/_core.json.gz", "/sec/value.json.gz", "/value_a1a1a1a1a1a1.json.gz", "/dashboard.json.gz", "/api/config/status",
    "/review/index.json", "/nope"]) {
    const r = await raw(t, A, p, c.a);
    assert.equal(r.status, 404, p);
    assert.equal(/MK_/.test(textOf(r.bytes)), false, p);
  }
  for (const method of ["POST", "PUT"]) assert.equal((await t.raw(method, "/api/config/save", { base: A, token: null, cookie: c.a, body: {}, origin: A })).status, 404);
  for (const p of ["/", "/index.html"]) {
    const r = await raw(t, A, p, c.a, { accept: "text/html" });
    assert.equal(r.status, 200, p);   // D20b: the page code (it draws the lock card from /api/me); never a data byte
    assert.match(Buffer.from(r.bytes).toString("utf8"), /<title>dash/);
    assert.doesNotMatch(Buffer.from(r.bytes).toString("utf8"), /MK_/);
  }
  const j = await me(t, A, c.a);
  assert.deepEqual([j.locked, j.sections, j.sec, j.email, j.role], [true, [], [], VIEWER_A, "partner_viewer"]);
  assert.ok(j.tabs_off.includes("value"));
  // a visitor without a login learns nothing about the lock (D19: the login page, 401)
  assert.equal((await raw(t, A, "/", null, { accept: "text/html" })).status, 401);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", null)).status, 401);
  // beta still owns every account: not locked
  assert.equal((await raw(t, B, "/sec/_core.json.gz", c.b)).status, 200);
  assert.equal((await me(t, B, c.b)).locked, false);
  // the accounts come back → the data comes back at once
  setAlpha([...ACCOUNTS].reverse());
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 200);
  assert.deepEqual([(await me(t, A, c.a)).locked, (await raw(t, A, "/", c.a)).status], [false, 200]);
});

test("[C-L2][C-D4] the lock fails closed: a missing, unreadable, empty or odd _accounts.json, or an ASSETS failure", async (tc) => {
  tc.mock.method(console, "error", () => {});
  const bad = { missing: undefined, garbage: "not json", empty: "[]", object: '{"a":1}', numbers: "[1,2]", html: "<!doctype html>" };
  for (const [name, body] of Object.entries(bad)) {
    const t = await setupPartner();
    const c = await partners(t);
    if (body === undefined) delete t.assets.files["/_accounts.json"];
    else t.assets.files["/_accounts.json"] = body;
    assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 404, name);
    assert.equal((await me(t, A, c.a)).locked, true, name);
  }
  const t = await setupPartner();
  const c = await partners(t);
  const orig = t.assets.fetch;
  t.assets.fetch = async (r) => {
    if (new URL(r.url).pathname === "/_accounts.json") throw new Error("boom");
    return orig(r);
  };
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 404);
  assert.equal((await me(t, A, c.a)).locked, true);
  // a tenant without any account row is locked too
  const u = await setupPartner();
  const cu = await partners(u);
  u.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'alpha'");
  u.resetCaches();
  assert.equal((await raw(u, A, "/sec/_core.json.gz", cu.a)).status, 404);
});

test("[C-D4] the account list is read through ASSETS once a minute, in partner mode only", async (tc) => {
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const t = await setupPartner();
  const c = await partners(t);
  const reads = () => t.assets.calls.filter((p) => p === "/_accounts.json").length;
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 200);
  assert.equal((await raw(t, B, "/sec/_core.json.gz", c.b)).status, 200);
  assert.equal(reads(), 1, "one read serves every tenant");
  t.assets.files["/_accounts.json"] = JSON.stringify([...ACCOUNTS, pub(3)]);   // a new build brings a foreign account
  tc.mock.timers.tick(59000);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 200, "still cached");
  assert.equal(reads(), 1);
  tc.mock.timers.tick(2000);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 404, "re-read after 60 s: locked");
  assert.equal(reads(), 2);
  // owner host and legacy mode never look at it
  const o = await setupPartner();
  tc.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify(jwksOf(o.key)), { status: 200 }));
  assert.equal((await raw(o, O, "/", null, { token: o.tokens.owner })).status, 200);
  assert.equal(o.assets.calls.includes("/_accounts.json"), false);
  const l = await setup({ files: partnerSite() });
  assert.equal((await l.raw("GET", "/", { token: null })).status, 200);
  assert.equal(l.assets.calls.includes("/_accounts.json"), false);
});

test("[C-L2] AM1: the owner's full dashboard.json.gz and the account list are never a partner's, whatever the sections", async () => {
  const t = await setupPartner();
  const c = await partners(t);
  for (const cookie of [c.a, c.admin]) {
    for (const p of ["/dashboard.json.gz", "/dashboard_new.json.gz", "/dashboard_old_0123456789ab.json.gz", "/_accounts.json"]) assert.equal((await raw(t, A, p, cookie)).status, 404, p);
  }
  const core = await raw(t, A, "/sec/_core.json.gz", c.a);
  assert.equal(core.status, 200);
  assert.equal(/MK_(?!SHARED)/.test(textOf(core.bytes)), false, "the partner core holds shared keys only");
});

test("legacy mode (no valid OWNER_HOSTS) never reads the tenant tables and passes assets through untouched", async () => {
  for (const hosts of [undefined, "", "OWNER_HOSTS", "not a host,,x_y"]) {
    const t = await setup({ env: hosts === undefined ? {} : { OWNER_HOSTS: hosts } });
    const before = t.db.statements.length;
    const m = await t.call("GET", "/api/me", { token: t.tokens.team });
    assert.equal(m.status, 200);
    assert.deepEqual([m.json.role, m.json.admin, m.json.admin_api, m.json.tenant, m.json.ro], ["staff", false, false, null, false]);
    assert.equal(m.json.sections.length, REG.sections.length);
    assert.equal(t.db.statements.length, before, "/api/me needs no D1 in legacy mode");
    assert.equal((await t.get("me")).status, 200);
    const page = await t.raw("GET", "/", { token: null });
    assert.equal(page.status, 200);
    assert.equal(page.headers.get("cache-control"), null);
    assert.equal(t.db.statements.slice(before).some((s) => /\b(tenants|user_tenants|section_off|users)\b/.test(s) && /^\s*SELECT/i.test(s)), false);
    assert.equal((await t.call("GET", "/api/me", { token: null })).status, 401);
    assert.equal((await t.call("GET", "/api/admin/users", { token: t.tokens.team })).status, 404);
  }
});

test("partner sign-in configured but OWNER_HOSTS missing or mistyped: every host is refused, never served as legacy", async () => {
  for (const hosts of [undefined, "", "OWNER_HOSTS", "https://owner.example.test", "Owner.Example.Test:443"]) {
    const t = await setupPartner({ env: { OWNER_HOSTS: hosts } });
    const before = t.assets.calls.length;
    for (const base of [A, "https://unknown.example.test", O]) {
      for (const p of ["/", "/dashboard.json.gz", "/api/me"]) {
        const r = await raw(t, base, p, null);
        assert.equal(r.status, 500, `${hosts} ${base}${p}`);
      }
    }
    assert.equal(t.assets.calls.length, before, "ASSETS is never asked");
  }
  // an unedited config (placeholders only) is still legacy: the live site keeps working
  const t = await setup({ files: partnerSite(), env: { OWNER_HOSTS: "OWNER_HOSTS", GOOGLE_SIGNIN_CLIENT_ID: "GOOGLE_SIGNIN_CLIENT_ID" } });
  assert.equal((await t.raw("GET", "/dashboard.json.gz", { token: null })).status, 200);
});

test("console output never holds an email, even when D1 fails", async (tc) => {
  const t = await setupPartner();
  const c = await partners(t);
  const lines = [];
  tc.mock.method(console, "error", (...a) => void lines.push(a.join(" ")));
  t.resetCaches();
  t.db.failNext = new Error(`D1_ERROR: ${VIEWER_A}`);
  assert.equal((await raw(t, A, "/sec/_core.json.gz", c.a)).status, 503);
  t.resetCaches();
  const g = await raw(t, A, "/", await partnerCookie(t.env, { email: "stranger@example.test", tenant: "alpha" }), { accept: "text/html" });
  assert.equal(g.status, 403);
  assert.ok(lines.length >= 1);
  assert.equal(/@|example\.test/.test(lines.join("\n")), false);
});

test("[C-P8] the lock page and a locked partner's /api/me: asked again every minute (meta refresh 60, no-store); the run's real status — next run, start + minutes, step i/n + label, publish / fail, last update — the partner's own only; no estimate words", async (tc) => {
  tc.mock.timers.enable({ apis: ["Date"], now: Date.UTC(2026, 11, 4, 9, 47, 30) });   // 15:17:30 IST
  const t = await setupPartner();
  const c = await partners(t);
  // alpha holds an account of its own the build does not (the build's accounts are not alpha's → locked); none of the root build's,
  // so once AdMob is connected the hourly job builds it (D27: runner.js eligible)
  t.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'alpha'");
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('alpha', ?)").run(pub(7));
  t.resetCaches();
  const page = async () => {
    const r = await raw(t, A, "/", c.a, { accept: "text/html" });
    assert.equal(r.status, 200);   // D20b: the page code for a viewer too; the lock card is drawn from /api/me
    return Buffer.from(r.bytes).toString("utf8");
  };
  const both = async (lines, k) => {
    const m = await me(t, A, c.a);
    assert.equal(m.locked, true);
    assert.deepEqual(m.run, { lines, k });
    assert.deepEqual((await me(t, A, c.admin)).run, { lines, k }, "partner_admin: the same");
  };
  assert.equal(LOCK_REFRESH_S, 60);
  assert.match(await page(), /<title>dash/, "a viewer gets the page code, which asks /api/me again every minute");
  // D27: no AdMob login yet → the job skips alpha: the Connect step, never an "Agla run" no run would keep
  await both(["AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega."], "connect");
  await seedRow(t, { tenant: "alpha", products: ["admob"] });
  const NEXT = "Agla run: 15:30 IST (har ghante :30 IST pe)";
  await both(["Abhi tak koi run nahi chala.", NEXT], "wait");
  // the run: its manifest at 15:01 IST, the job's last report at 15:16 IST
  const set = (state, step) => t.db.sqlite.prepare("INSERT OR REPLACE INTO partner_runs (tenant_id, run, started_at, state, step, updated_at) VALUES "
    + "('alpha', 1, '2026-12-04T09:31:10.000Z', ?, ?, '2026-12-04T09:46:05.000Z')").run(state, step);
  set("running", null);
  await both(["Run chal raha hai — 15:01 IST se (16 min)", "Aakhri update 15:16 IST"], "running");
  set("running", "ga4");
  await both(["Run chal raha hai — 15:01 IST se (16 min)", "Step 15/30: Reading GA4", "Aakhri update 15:16 IST"], "running");
  tc.mock.timers.tick(5 * 60000);   // live: the minutes move on, the rest is what the job sent
  await both(["Run chal raha hai — 15:01 IST se (21 min)", "Step 15/30: Reading GA4", "Aakhri update 15:16 IST"], "running");
  for (const s of ["built", "pushed"]) {
    set(s, "teardown");
    await both(["Build ho gaya — dashboard publish ho raha hai.", "Aakhri update 15:16 IST"], "done");
  }
  set("failed", null);
  await both(["Pichhla run poora nahi hua.", NEXT, "Aakhri update 15:16 IST"], "failed");
  set("failed", "ga4");   // D26: the stage it stopped at
  await both(["Pichhla run poora nahi hua.", "Ruka: Reading GA4", NEXT, "Aakhri update 15:16 IST"], "failed");
  tc.mock.timers.tick(15 * 60000);   // 15:37 IST: the next run is the one after
  await both(["Pichhla run poora nahi hua.", "Ruka: Reading GA4", "Agla run: 16:30 IST (har ghante :30 IST pe)", "Aakhri update 15:16 IST"], "failed");
  // only its own run: beta's never reaches alpha; the owner host and an unlocked partner get none
  t.db.sqlite.exec("UPDATE partner_runs SET tenant_id = 'beta'");
  await both(["Abhi tak koi run nahi chala.", "Agla run: 16:30 IST (har ghante :30 IST pe)"], "wait");
  assert.equal("run" in (await me(t, B, c.b)), false, "beta is not locked: no run");
  assert.equal("run" in (await t.call("GET", "/api/me", {})).json, false, "the owner host");
  // no estimate, anywhere
  const all = (await page()) + JSON.stringify(await me(t, A, c.a));
  assert.doesNotMatch(all, /lagbhag|kuchh ghante|%|bacha|\bETA\b/);
  // D1 cannot answer: the lock page and /api/me still answer, with no status
  const prep = t.db.prepare.bind(t.db);
  t.db.prepare = (sql) => { if (/FROM partner_runs/.test(sql)) throw new Error("D1_ERROR: test"); return prep(sql); };
  assert.equal("run" in (await me(t, A, c.a)), false);
  assert.match(await page(), /<title>dash/);
});

test("no Access-Control-* header on any response seen in this file", () => {
  assert.ok(SEEN.length > 200);
  for (const r of SEEN) for (const [k] of r.headers) assert.equal(k.toLowerCase().startsWith("access-control-"), false, k);
});
