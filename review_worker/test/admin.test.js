// Owner admin API (/api/admin/*, tenant.js) through the real Worker entry. node --test
// The owner host here is http://localhost (listed in OWNER_HOSTS, so the test Access JWKS applies). Synthetic data only.
import test from "node:test";
import assert from "node:assert/strict";
import { setup, setupPartner, partnerCookie, seedUser, HOST, ACCOUNTS, pub, TEAMMATE } from "./harness.js";
import { signJwt, claims } from "./jwt.js";
import { REG } from "../src/sections.js";
import { effectiveOff } from "../src/tenant.js";

const A = HOST.alpha;
const P = "partner@example.test";
const ROUTES = [["GET", "/api/admin/tenants"], ["POST", "/api/admin/tenants"], ["GET", "/api/admin/users"], ["POST", "/api/admin/users"],
  ["POST", "/api/admin/users/delete"], ["POST", "/api/admin/sections"], ["POST", "/api/admin/tenant_accounts"]];

// D19: a partner request writes its Access login row (C-O2), never a change: "nothing changes" leaves those out
const snapshot = (t) => ["users", "user_tenants", "section_off", "audit_log", "tenants", "tenant_accounts"].map((n) => t.db.q(`SELECT * FROM ${n}`
  + (n === "audit_log" ? " WHERE action NOT IN ('login', 'login_denied')" : "")));
const owner = (t, method, path, body, opt = {}) => t.call(method, "/api/admin" + path, { token: t.tokens.owner, body, ...opt });
const put = (t, body) => owner(t, "POST", "/users", body);
const audits = (t) => t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log ORDER BY id");

test("[C-D5] on a partner host every admin route is a 404 for partners, and nothing changes", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: P, role: "partner_admin", tenants: ["alpha"] });
  await seedUser(t.db, { email: "v@example.test", role: "partner_viewer", tenants: ["alpha"] });
  await seedUser(t.db, { email: "s@example.test", role: "staff", tenants: ["alpha"] });   // staff on the partner host too (AM5)
  const before = snapshot(t);
  for (const email of [P, "v@example.test", "s@example.test"]) {
    const cookie = await partnerCookie(t.env, { email, host: "alpha.example.test", tenant: "alpha" });
    for (const [, path] of ROUTES) {
      for (const method of ["GET", "POST"]) {
        const r = await t.call(method, path, {
          base: A, token: null, cookie, origin: A, body: method === "POST" ? { email: "x@example.test", role: "staff", tenants: [] } : undefined,
        });
        assert.equal(r.status, 404, `${method} ${path}`);
      }
    }
  }
  assert.deepEqual(snapshot(t), before);
});

test("[C-D5] on the owner host only an owner passes: staff and partner emails get 403", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: "staff@example.test", role: "staff", tenants: ["alpha", "beta"] });
  await seedUser(t.db, { email: P, role: "partner_admin", tenants: ["alpha"] });
  const before = snapshot(t);
  for (const email of ["staff@example.test", P, TEAMMATE]) {
    const token = await signJwt(t.key, claims(email));
    for (const [method, path] of ROUTES) {
      const r = await t.call(method, path, { token, body: method === "POST" ? { email: "x@example.test", role: "staff", tenants: [] } : undefined });
      assert.equal(r.status, 403, `${email} ${method} ${path}`);
    }
  }
  assert.equal((await t.call("GET", "/api/admin/users", { token: null })).status, 401);
  assert.deepEqual(snapshot(t), before);
});

test("[C-D5] no login creates a user: an Access login of a stranger or of another company is refused; /auth/* is gone", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: P, role: "partner_viewer", tenants: ["alpha"] });
  const n = () => t.db.q("SELECT COUNT(*) AS n FROM users")[0].n;
  const before = n();
  const as = async (email, tenant) => (await t.raw("GET", "/sec/_core.json.gz", { base: HOST[tenant], token: null, cookie: await partnerCookie(t.env, { email, tenant }) })).status;
  assert.equal(await as("stranger@example.test", "alpha"), 403);
  assert.equal(await as(P, "beta"), 403, "member of alpha only");
  assert.equal(await as(P, "alpha"), 200);
  for (const p of ["/auth/login", "/auth/callback", "/auth/callback?code=x&state=y", "/auth/logout", "/auth/other"]) {
    for (const m of ["GET", "POST"]) assert.equal((await t.raw(m, p, { base: A, token: null })).status, 404, m + " " + p);
  }
  assert.equal(n(), before);
  assert.deepEqual(t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log ORDER BY id"), [
    { actor: "stranger@example.test", tenant_id: "alpha", action: "login_denied", detail: "not_member" },
    { actor: P, tenant_id: "beta", action: "login_denied", detail: "not_member" },
    { actor: P, tenant_id: "alpha", action: "login", detail: "partner_viewer" },
  ]);
});

test("users: upsert (e-mail lower-cased), re-upsert replaces the tenants and keeps created_*, list sorted, delete", async () => {
  const t = await setupPartner();
  const r1 = await put(t, { email: "Zed@Example.test", role: "partner_viewer", tenants: ["alpha"] });
  assert.equal(r1.status, 200);
  assert.equal(r1.json.ok, true);
  assert.deepEqual([r1.json.user.email, r1.json.user.role, r1.json.user.disabled, r1.json.user.tenants, r1.json.user.created_by],
    ["zed@example.test", "partner_viewer", false, ["alpha"], "owner@example.test"]);
  await put(t, { email: "amy@example.test", role: "staff", tenants: ["beta", "alpha"] });
  const created = r1.json.user.created_at;
  const r2 = await put(t, { email: "zed@example.test", role: "partner_admin", tenants: ["beta"] });
  assert.deepEqual([r2.json.user.role, r2.json.user.tenants, r2.json.user.disabled, r2.json.user.created_at], ["partner_admin", ["beta"], false, created]);
  const list = (await owner(t, "GET", "/users")).json.users;
  assert.deepEqual(list.map((u) => [u.email, u.role, u.disabled, u.tenants]), [
    ["amy@example.test", "staff", false, ["alpha", "beta"]], ["zed@example.test", "partner_admin", false, ["beta"]]]);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM user_tenants WHERE email = 'zed@example.test'")[0].n, 1);
  assert.equal((await put(t, { email: "boss@example.test", role: "owner", tenants: [] })).json.field, "role", "the owner is ADMIN_EMAILS only");
  const d1 = await owner(t, "POST", "/users/delete", { email: "ZED@example.test" });
  assert.deepEqual(d1.json, { ok: true, deleted: 1, access: { ok: [], failed: [], manual: true } });   // D19: no Access token here
  assert.deepEqual((await owner(t, "POST", "/users/delete", { email: "zed@example.test" })).json, { ok: true, deleted: 0, access: { ok: [], failed: [], manual: false } });   // no partner list to update
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM user_tenants WHERE email = 'zed@example.test'")[0].n, 0);
});

test("users: validation → 400 with the field, nothing written", async () => {
  const t = await setupPartner();
  const ok = { email: "a@example.test", role: "partner_viewer", tenants: ["alpha"] };
  const many = Array.from({ length: 21 }, (_, i) => "t" + i);
  const cases = [
    ["email", { ...ok, email: "nope" }], ["email", { ...ok, email: 5 }], ["email", { ...ok, email: "a b@example.test" }],
    ["email", { ...ok, email: "a".repeat(250) + "@example.test" }], ["email", { ...ok, email: "owner@example.test" }],
    ["email", { ...ok, email: "OWNER@example.test" }],
    ["role", { ...ok, role: "admin" }], ["role", { ...ok, role: undefined }],
    ["tenants", { ...ok, tenants: [] }], ["tenants", { ...ok, tenants: ["alpha", "beta"] }], ["tenants", { ...ok, tenants: ["zzz"] }],
    ["tenants", { ...ok, tenants: "alpha" }], ["tenants", { ...ok, tenants: [5] }], ["tenants", { ...ok, tenants: ["alpha", "alpha"] }],
    ["role", { ...ok, role: "owner", tenants: [] }], ["tenants", { ...ok, role: "staff", tenants: many }],
    ["tenants", { ...ok, tenants: undefined }],
    ["disabled", { ...ok, disabled: "yes" }], ["disabled", { ...ok, disabled: true }], ["disabled", { ...ok, disabled: false }], ["disabled", { ...ok, disabled: null }],
  ];
  for (const [field, body] of cases) {
    const r = await put(t, body);
    assert.deepEqual([r.status, r.json.error, r.json.field], [400, "bad_request", field], JSON.stringify(body).slice(0, 80));
  }
  assert.equal((await owner(t, "POST", "/users/delete", { email: "nope" })).json.field, "email");
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM users")[0].n, 0);
  assert.deepEqual(audits(t), []);
});

test("sections: on / off round trip with the needs closure; validation", async () => {
  const t = await setupPartner();
  // the closure itself is pinned in tenant.test.js; here the API must report whatever the registry says
  const eff = (...ids) => REG.sections.map((s) => s.id).filter((id) => effectiveOff(ids).has(id));
  const off = await owner(t, "POST", "/sections", { tenant: "alpha", section: "roas", on: false });
  assert.deepEqual(off.json, { ok: true, tenant: { id: "alpha", off: ["roas"], eff_off: eff("roas") } });
  assert.ok(eff("roas").length > 1, "something needs roas");
  await owner(t, "POST", "/sections", { tenant: "alpha", section: "deductions", on: false });
  const tn = (await owner(t, "GET", "/tenants")).json;
  assert.deepEqual(tn.tenants.map((x) => [x.id, x.name, x.host, x.off, x.eff_off]), [
    ["alpha", "Alpha Demo", "alpha.example.test", ["deductions", "roas"], eff("deductions", "roas")],
    ["beta", "Beta Demo", "beta.example.test", [], []]]);
  assert.deepEqual(tn.sections.map((s) => s.id), REG.sections.map((s) => s.id));
  const cpx = REG.sections.find((s) => s.id === "cpx");
  assert.deepEqual(tn.sections.find((s) => s.id === "cpx"), { id: "cpx", label: cpx.label, needs: cpx.needs });
  const on = await owner(t, "POST", "/sections", { tenant: "alpha", section: "roas", on: true });
  assert.deepEqual(on.json.tenant.off, ["deductions"]);
  assert.deepEqual(on.json.tenant.eff_off, eff("deductions"));
  assert.equal((await owner(t, "POST", "/sections", { tenant: "alpha", section: "roas", on: true })).status, 200, "idempotent");
  for (const [field, body] of [["tenant", { tenant: "nope", section: "roas", on: true }], ["tenant", { section: "roas", on: true }],
    ["section", { tenant: "alpha", section: "nope", on: true }], ["section", { tenant: "alpha", section: 3, on: true }],
    ["on", { tenant: "alpha", section: "roas", on: "no" }], ["on", { tenant: "alpha", section: "roas" }]]) {
    const r = await owner(t, "POST", "/sections", body);
    assert.deepEqual([r.status, r.json.field], [400, field]);
  }
});

test("every write leaves an audit row (actor = the owner), and there is no audit read API", async () => {
  const t = await setupPartner();
  await t.db.exec("DELETE FROM tenants");
  await owner(t, "POST", "/tenants", { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" });
  await put(t, { email: "a@example.test", role: "partner_viewer", tenants: ["gamma"] });
  await owner(t, "POST", "/sections", { tenant: "gamma", section: "value", on: false });
  await owner(t, "POST", "/sections", { tenant: "gamma", section: "value", on: true });
  await owner(t, "POST", "/users/delete", { email: "a@example.test" });
  assert.deepEqual(audits(t).map((a) => [a.actor, a.tenant_id, a.action]), [
    ["owner@example.test", "gamma", "tenant_add"], ["owner@example.test", null, "user_set"], ["owner@example.test", "gamma", "section_off"],
    ["owner@example.test", "gamma", "section_on"], ["owner@example.test", null, "user_delete"]]);
  assert.deepEqual(JSON.parse(audits(t)[1].detail), { email: "a@example.test", role: "partner_viewer", tenants: ["gamma"] });
  assert.equal((await owner(t, "GET", "/audit")).status, 404);
  // a failed write leaves nothing behind (the audit row is in the same batch)
  const n = audits(t).length;
  assert.equal((await put(t, { email: "bad", role: "staff", tenants: [] })).status, 400);
  assert.equal(audits(t).length, n);
});

test("[C-D4][C-L1] tenants: the owner adds partners; bad or taken values are 400; a second tenant is added (no single_tenant); one AdMob account = one tenant: overlapping tenant_accounts → 409 account_taken, D1 unchanged", async () => {
  const t = await setupPartner();
  await t.db.exec("DELETE FROM tenants");                       // start empty
  const add = (body) => owner(t, "POST", "/tenants", body);
  const ok = { id: "gamma", name: " Gamma Demo ", host: "Gamma.Example.test" };
  const r = await add(ok);
  assert.deepEqual([r.status, r.json], [200, { ok: true, tenant: { id: "gamma", name: "Gamma Demo", host: "gamma.example.test" }, domain: "manual", access: "manual" }]);
  const n = t.db.q("SELECT COUNT(*) AS n FROM tenants")[0].n;
  for (const [field, body] of [["id", { ...ok, id: "Bad Id" }], ["id", { ...ok, id: "gamma", host: "new.example.test" }], ["id", { ...ok, id: 5 }],
    ["name", { ...ok, id: "d", name: "" }], ["name", { ...ok, id: "d", name: "x".repeat(81) }],
    ["host", { ...ok, id: "d", host: "nodot" }], ["host", { ...ok, id: "d", host: "localhost" }], ["host", { ...ok, id: "d", host: "gamma.example.test" }],
    ["host", { ...ok, id: "d", host: "owner.example.test" }], ["host", { ...ok, id: "d", host: "*.example.test" }]]) {
    const x = await add(body);
    assert.deepEqual([x.status, x.json.field], [400, field], JSON.stringify(body));
  }
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM tenants")[0].n, n);
  // each partner is served its own tree: a second tenant is added
  const second = await add({ id: "delta", name: "Delta Demo", host: "delta.example.test" });
  assert.deepEqual([second.status, second.json], [200, { ok: true, tenant: { id: "delta", name: "Delta Demo", host: "delta.example.test" }, domain: "manual", access: "manual" }]);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM tenants")[0].n, n + 1);
  // one AdMob account = one tenant
  assert.equal((await owner(t, "POST", "/tenant_accounts", { tenant: "gamma", accounts: [pub(5)] })).status, 200);
  const before = snapshot(t);
  const taken = await owner(t, "POST", "/tenant_accounts", { tenant: "delta", accounts: [pub(6), pub(5)] });
  assert.deepEqual([taken.status, taken.json.error, taken.json.msg], [409, "account_taken", "Ye AdMob account pehle se kisi aur partner ka hai"]);
  assert.deepEqual(snapshot(t), before, "D1 unchanged");
  assert.equal((await owner(t, "POST", "/tenant_accounts", { tenant: "delta", accounts: [pub(6)] })).status, 200);
  assert.equal((await owner(t, "POST", "/tenant_accounts", { tenant: "gamma", accounts: [pub(5), pub(5)] })).status, 200, "a tenant's own account again");
  // the new host is known at once (an unknown host was cached as unknown before the write); D19: with no Access app yet
  // (no token here) it stays closed with the "not set up" page, never served
  const g = await t.raw("GET", "/", { base: "https://gamma.example.test", token: null, accept: "text/html" });
  assert.equal(g.status, 503);
  assert.match(new TextDecoder().decode(g.bytes), /Is company ka login abhi set nahi hua/);
});

test("AM6: the admin API has no disabled input; a row disabled in D1 stays disabled through a re-upsert", async () => {
  const t = await setupPartner();
  await put(t, { email: "k@example.test", role: "partner_viewer", tenants: ["alpha"] });
  assert.equal(t.db.q("SELECT disabled FROM users WHERE email = 'k@example.test'")[0].disabled, 0, "default 0");
  t.db.sqlite.exec("UPDATE users SET disabled = 1 WHERE email = 'k@example.test'");   // the owner's kill switch is SQL only
  const r = await put(t, { email: "k@example.test", role: "partner_admin", tenants: ["alpha"] });
  assert.deepEqual([r.json.user.role, r.json.user.disabled], ["partner_admin", true]);
});

const withAccounts = (t, tenant, accounts) => owner(t, "POST", "/tenant_accounts", { tenant, accounts });

test("[C-D5] tenant_accounts: the owner replaces a partner's list (sorted, de-duplicated, audited); the lock status follows the build", async () => {
  const t = await setupPartner();
  const [a1, a2] = ACCOUNTS;
  const held = await withAccounts(t, "alpha", [a2, a1, a2]);
  assert.deepEqual([held.status, held.json.error], [409, "account_taken"], "beta (harness default) still holds the accounts");
  t.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'beta'");
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('beta', ?)").run(pub(3));   // beta keeps one row alpha does not ask for
  const r = await withAccounts(t, "alpha", [a2, a1, a2]);
  assert.deepEqual(r.json, { ok: true, tenant: { id: "alpha", accounts: [a1, a2], locked: false } });
  const one = await withAccounts(t, "alpha", [a1]);
  assert.deepEqual(one.json.tenant, { id: "alpha", accounts: [a1], locked: true }, "the build holds another account");
  assert.deepEqual(t.db.q("SELECT account_id FROM tenant_accounts WHERE tenant_id = 'alpha'"), [{ account_id: a1 }], "a replace, not an add");
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM tenant_accounts WHERE tenant_id = 'beta'")[0].n, 1, "other tenants untouched");
  const tn = (await owner(t, "GET", "/tenants")).json.tenants;
  assert.deepEqual(tn.map((x) => [x.id, x.accounts, x.locked]), [["alpha", [a1], true], ["beta", [pub(3)], true]]);
  assert.deepEqual((await withAccounts(t, "alpha", [])).json.tenant, { id: "alpha", accounts: [], locked: true });
  assert.deepEqual(audits(t).map((a) => [a.actor, a.tenant_id, a.action]), Array(3).fill(["owner@example.test", "alpha", "accounts_set"]));
  assert.deepEqual(JSON.parse(audits(t)[0].detail), { accounts: [a1, a2] });
  // a build without a readable account list locks everyone, and the panel says so
  delete t.assets.files["/_accounts.json"];
  t.resetCaches();
  assert.deepEqual((await owner(t, "GET", "/tenants")).json.tenants.map((x) => x.locked), [true, true]);
});

test("tenant_accounts: validation → 400 with the field, nothing written; at most 200", async () => {
  const t = await setupPartner();
  const id = (i) => "pub-" + String(1000000000 + i);   // 10 digits, built at run time
  const cases = [
    ["tenant", { accounts: [] }], ["tenant", { tenant: "nope", accounts: [] }], ["tenant", { tenant: 5, accounts: [] }],
    ["accounts", { tenant: "alpha" }], ["accounts", { tenant: "alpha", accounts: pub(1) }], ["accounts", { tenant: "alpha", accounts: [5] }],
    ["accounts", { tenant: "alpha", accounts: ["pub-123"] }], ["accounts", { tenant: "alpha", accounts: [pub(1).toUpperCase()] }],
    ["accounts", { tenant: "alpha", accounts: [pub(1) + " "] }], ["accounts", { tenant: "alpha", accounts: [pub(1) + "1".repeat(11)] }],
    ["accounts", { tenant: "alpha", accounts: ["ca-" + pub(1)] }], ["accounts", { tenant: "alpha", accounts: Array.from({ length: 201 }, (_, i) => id(i)) }],
  ];
  for (const [field, body] of cases) {
    const r = await owner(t, "POST", "/tenant_accounts", body);
    assert.deepEqual([r.status, r.json.error, r.json.field], [400, "bad_request", field], JSON.stringify(body).slice(0, 80));
  }
  assert.deepEqual(audits(t), []);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM tenant_accounts")[0].n, 4, "the seeded rows are untouched");
  const max = await withAccounts(t, "alpha", Array.from({ length: 200 }, (_, i) => id(i)));
  assert.equal(max.json.tenant.accounts.length, 200);
  assert.equal((await owner(t, "GET", "/tenant_accounts")).status, 405);
});

test("methods, unknown names, same-origin and JSON rules", async () => {
  const t = await setupPartner();
  const r404 = await owner(t, "GET", "/nope");
  assert.deepEqual([r404.status, r404.json.error], [404, "not_found"]);
  for (const p of ["/constructor", "/__proto__", "/users/", "/tenants/x", ""]) assert.equal((await owner(t, "GET", p)).status, 404, p);
  const r405 = await owner(t, "DELETE", "/tenants");
  assert.deepEqual([r405.status, r405.headers.get("allow")], [405, "GET, POST"]);
  assert.equal((await owner(t, "GET", "/users/delete")).headers.get("allow"), "POST");
  assert.equal((await owner(t, "DELETE", "/users")).headers.get("allow"), "GET, POST");
  assert.equal((await owner(t, "POST", "/users", { email: "a@example.test", role: "staff", tenants: [] }, { origin: "https://evil.example.test" })).status, 403);
  assert.equal((await owner(t, "POST", "/users", { email: "a@example.test", role: "staff", tenants: [] }, { origin: null })).status, 403);
  assert.equal((await owner(t, "POST", "/users", "x", { raw: true, ct: "text/plain" })).status, 415);
  assert.equal((await owner(t, "POST", "/users", "[]", { raw: true })).json.field, "body");
  assert.equal((await owner(t, "POST", "/users", { email: "a@example.test", role: "staff", tenants: [], pad: "x".repeat(9000) })).status, 413);
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM users")[0].n, 0);
  const g = await owner(t, "GET", "/users");
  assert.equal(g.headers.get("cache-control"), "no-store");
});

test("/api/me: only ADMIN_EMAILS has the admin API; a D1 row with role owner and staff do not", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: "boss@example.test", role: "owner", tenants: [] });
  await seedUser(t.db, { email: "staff@example.test", role: "staff", tenants: ["alpha", "beta"] });
  const me = (email) => signJwt(t.key, claims(email)).then((token) => t.call("GET", "/api/me", { token }));
  const o = (await me("owner@example.test")).json;
  assert.deepEqual([o.role, o.admin, o.admin_api, o.ro, o.tenant, o.sections.length, o.sec.includes("mediation"), o.tabs_off], ["owner", true, true, false, null, REG.sections.length, true, []]);
  assert.equal((await me("boss@example.test")).status, 403);
  const s = (await me("staff@example.test")).json;
  assert.deepEqual([s.role, s.admin, s.admin_api], ["staff", false, false]);
  const bossTok = await signJwt(t.key, claims("boss@example.test"));
  assert.equal((await t.call("GET", "/api/admin/users", { token: bossTok })).status, 403);
  assert.equal((await t.call("POST", "/api/me", { token: bossTok, body: {} })).status, 405);
});

test("a write clears the isolate caches: a section OFF and a disabled partner take effect on the very next request", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: P, role: "partner_viewer", tenants: ["alpha"] });
  const cookie = await partnerCookie(t.env, { email: P, host: "alpha.example.test", tenant: "alpha" });
  const get = (path) => t.raw("GET", path, { base: A, token: null, cookie });
  assert.equal((await get("/sec/value.json.gz")).status, 200);
  await owner(t, "POST", "/sections", { tenant: "alpha", section: "value", on: false });
  assert.equal((await get("/sec/value.json.gz")).status, 404);
  assert.equal((await get("/sec/_core.json.gz")).status, 200);
  await owner(t, "POST", "/sections", { tenant: "alpha", section: "value", on: true });
  assert.equal((await get("/sec/value.json.gz")).status, 200);
  await put(t, { email: P, role: "partner_viewer", tenants: ["beta"] });
  assert.equal((await get("/sec/_core.json.gz")).status, 403, "moved to another tenant");
  await put(t, { email: P, role: "partner_viewer", tenants: ["alpha"] });
  assert.equal((await get("/sec/_core.json.gz")).status, 200);
  await owner(t, "POST", "/users/delete", { email: P });
  assert.equal((await get("/sec/_core.json.gz")).status, 403, "D19: the Access login stays valid, the email is no user any more");
});

test("legacy mode (before OWNER_HOSTS is set): no admin API and no panel flag, so the live page does not change", async () => {
  const t = await setup();
  for (const token of [t.tokens.team, t.tokens.owner]) assert.equal((await t.call("GET", "/api/admin/tenants", { token })).status, 404);
  assert.equal((await t.call("POST", "/api/admin/tenants", { token: t.tokens.owner, body: {} })).status, 404);
  const m = (await t.call("GET", "/api/me", { token: t.tokens.owner })).json;
  assert.deepEqual([m.admin, m.admin_api], [true, false]);
});
