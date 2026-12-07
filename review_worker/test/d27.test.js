// D27 (C-U9): the owner's 🤝 Partners flow — a locked partner's next step (why the hourly job does not build it yet: runner.js
// eligible) and each user's last login per company. node --test
// Synthetic only: alpha = the root, beta = a partner with a tree, gamma = a partner whose first build has not run.
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, seedTenants, seedRow, seedUser, partnerCookie, pub, ACCOUNTS, HOST } from "./harness.js";

const GATE = {
  connect: "AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega.",
  account: "AdMob juda hai, par uska koi account is company me nahi juda — owner se baat karo.",
  root: "Is company ka AdMob account doosri build me bhi hai — owner se baat karo.",
};
const NEXT = /^Agla run: \d\d:\d\d IST \(har ghante :30 IST pe\)$/, LAST = /^Aakhri update \d\d:\d\d IST$/;
const gamma = async (t) => (await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner })).json.tenants.find((x) => x.id === "gamma");
const run = (t, state, step = null) => t.db.sqlite.prepare("INSERT OR REPLACE INTO partner_runs (tenant_id, run, started_at, state, step, updated_at) "
  + "VALUES ('gamma', 1, ?, ?, ?, ?)").run(new Date(Date.now() - 5 * 60000).toISOString(), state, step, new Date(Date.now() - 60000).toISOString());
const holds = (t, ...ids) => {
  t.db.sqlite.exec("DELETE FROM tenant_accounts WHERE tenant_id = 'gamma'");
  for (const a of ids) t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('gamma', ?)").run(a);
  t.resetCaches();
};

test("[C-U9] a locked partner's next step is the hourly job's own rule: no live AdMob login → connect; no account of its own → account; an account of the root build → root; else its run's state", async () => {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  assert.deepEqual((await gamma(t)).run, { lines: [GATE.connect], k: "connect" });
  // a disconnected AdMob login, a live login without AdMob (GA4 only), another partner's login: the job still skips gamma
  await seedRow(t, { tenant: "gamma", products: ["admob"], disconnected: true });
  await seedRow(t, { tenant: "gamma", products: ["ga4"] });
  await seedRow(t, { tenant: "beta", products: ["admob"] });
  assert.deepEqual((await gamma(t)).run, { lines: [GATE.connect], k: "connect" });
  await seedRow(t, { tenant: "gamma", products: ["admob", "ga4"] });
  const w = (await gamma(t)).run;
  assert.deepEqual([w.k, w.lines.length, w.lines[0]], ["wait", 2, "Abhi tak koi run nahi chala."]);
  assert.match(w.lines[1], NEXT);
  // no AdMob account of its own: the job skips it (eligible needs ≥ 1)
  holds(t);
  const g0 = await gamma(t);
  assert.equal(g0.locked, true);
  assert.deepEqual(g0.run, { lines: [GATE.account], k: "account" });
  // an account the root build holds (alpha's): the job skips it
  holds(t, pub(4), ACCOUNTS[0]);
  assert.deepEqual((await gamma(t)).run, { lines: [GATE.root], k: "root" });
  // a failed run under a gate: the gate's words + its last update, no "Agla run" (the next run skips it too)
  run(t, "failed", "ga4");
  const f = (await gamma(t)).run;
  assert.deepEqual([f.k, f.lines.length, f.lines[0]], ["root", 2, GATE.root]);
  assert.match(f.lines[1], LAST);
  // a run in progress is shown as it is, gate or not
  run(t, "running", "ga4");
  const r = (await gamma(t)).run;
  assert.equal(r.k, "running");
  assert.match(r.lines[0], /^Run chal raha hai — \d\d:\d\d IST se \(5 min\)$/);
  assert.equal(r.lines[1], "Step 15/30: Reading GA4");
  // eligible again: its run's own state
  holds(t, pub(4));
  run(t, "failed", "ga4");
  const f2 = (await gamma(t)).run;
  assert.deepEqual([f2.k, f2.lines.length, f2.lines[0], f2.lines[1]], ["failed", 4, "Pichhla run poora nahi hua.", "Ruka: Reading GA4"]);   // (D26: the stage it stopped at)
  assert.match(f2.lines[2], NEXT);
  assert.match(f2.lines[3], LAST);
  for (const s of ["built", "pushed"]) {
    run(t, s, "teardown");
    const d = (await gamma(t)).run;
    assert.deepEqual([d.k, d.lines[0]], ["done", "Build ho gaya — dashboard publish ho raha hai."], s);
  }
  // D1 cannot answer: no run at all (never a guessed step), the list still answers
  const prep = t.db.prepare.bind(t.db);
  t.db.prepare = (sql) => { if (/FROM connections/.test(sql)) throw new Error("D1_ERROR: test"); return prep(sql); };
  const g = await gamma(t);
  assert.deepEqual([g.locked, "run" in g], [true, false]);
});

test("[C-U9] GET /api/admin/users: each user's last OTP login per company (the login rows of the partner hosts); an owner's own visit and other actions are no login", async () => {
  const t = await setupRoots();
  const ADMIN_B = "admin-b@example.test", STAFF = "staff-x@example.test", NEW = "new-b@example.test";
  await seedUser(t.db, { email: ADMIN_B, role: "partner_admin", tenants: ["beta"] });
  await seedUser(t.db, { email: STAFF, role: "staff", tenants: ["alpha", "beta"] });
  await seedUser(t.db, { email: NEW, role: "partner_viewer", tenants: ["beta"] });
  const users = async () => {
    const r = await t.call("GET", "/api/admin/users", { token: t.tokens.owner });
    assert.equal(r.status, 200);
    return Object.fromEntries(r.json.users.map((u) => [u.email, u.logins]));
  };
  // a real OTP login on beta's host writes its row (auditLogin); the list shows its time
  const ck = await partnerCookie(t.env, { email: ADMIN_B, tenant: "beta", over: { iat: Math.floor(Date.now() / 1000) } });
  assert.equal((await t.call("GET", "/api/me", { base: HOST.beta, token: null, cookie: ck })).status, 200);
  const a1 = t.db.sqlite.prepare("SELECT at FROM audit_log WHERE actor = ? AND action = 'login'").all(ADMIN_B);
  assert.equal(a1.length, 1);
  let u = await users();
  assert.deepEqual(u[ADMIN_B], { beta: a1[0].at });
  assert.deepEqual([u[NEW], u[STAFF]], [{}, {}], "never logged in: none");
  // the latest of several, one per company; an owner's visit (detail "owner") and another action are not counted
  const ins = t.db.sqlite.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) VALUES (?,?,?,?,?)");
  ins.run("2026-11-01T10:00:00.000Z", STAFF, "beta", "login", "staff");
  ins.run("2026-11-03T10:00:00.000Z", STAFF, "beta", "login", "staff");
  ins.run("2026-11-02T10:00:00.000Z", STAFF, "alpha", "login", "staff");
  ins.run("2026-11-05T10:00:00.000Z", STAFF, "alpha", "login", "owner");
  ins.run("2026-11-06T10:00:00.000Z", STAFF, "beta", "login_denied", "off");
  u = await users();
  assert.deepEqual(u[STAFF], { alpha: "2026-11-02T10:00:00.000Z", beta: "2026-11-03T10:00:00.000Z" });
  assert.deepEqual([u[ADMIN_B], u[NEW]], [{ beta: a1[0].at }, {}]);
});

test("[C-U9] the root list unreadable (the job then builds no partner): no step and no \"Agla run\" for anyone — the root company too — while a run in progress still shows", async () => {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  await seedRow(t, { tenant: "gamma", products: ["admob"] });
  assert.equal((await gamma(t)).run.k, "wait", "readable: the next run builds it");
  delete t.assets.files["/_accounts.json"];
  t.resetCaches();
  const all = (await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner })).json.tenants;
  for (const x of all.filter((y) => y.locked)) assert.equal("run" in x, false, x.id);
  assert.ok(all.some((y) => y.id === "gamma" && y.locked) && all.some((y) => y.id === "alpha" && y.locked), "both locked (no list)");
  run(t, "running", "ga4");
  assert.equal((await gamma(t)).run.k, "running");
});
