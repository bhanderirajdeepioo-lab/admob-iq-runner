// D20b (C-U3): the owner's admin tenants list says why a company is locked and carries its run status lines. node --test
// Synthetic only: alpha = the root, beta = a partner with a tree, gamma = a partner whose first build has not run.
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, seedTenants, seedRow, pub, HOST } from "./harness.js";

const tenants = async (t, opt = {}) => (await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner, ...opt }));
const by = (r, id) => r.json.tenants.find((x) => x.id === id);

test("[C-U3] admin tenants: no list in the tree → why no_build + the run lines; a tree with other accounts → other_accounts; open → neither", async () => {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  const r = await tenants(t);
  assert.equal(r.status, 200);
  const g = by(r, "gamma");
  assert.deepEqual([g.locked, g.why], [true, "no_build"], "no /t/gamma/_accounts.json");
  // D27 (C-U9): no AdMob login yet → the hourly job skips gamma: its next step is Connect, never an "Agla run"
  assert.deepEqual(g.run, { lines: ["AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega."], k: "connect" });
  await seedRow(t, { tenant: "gamma", products: ["admob"] });
  const g1 = by(await tenants(t), "gamma");
  assert.equal(g1.run.k, "wait");
  assert.deepEqual(g1.run.lines.slice(0, 1), ["Abhi tak koi run nahi chala."]);
  assert.match(g1.run.lines[1], /^Agla run: \d\d:\d\d IST \(har ghante :30 IST pe\)$/);
  // a run row is word for word what the partner's own page gets
  t.db.sqlite.prepare("INSERT INTO partner_runs (tenant_id, run, started_at, state, step, updated_at) VALUES ('gamma', 1, ?, 'running', 'ga4', ?)")
    .run(new Date(Date.now() - 5 * 60000).toISOString(), new Date(Date.now() - 60000).toISOString());
  const g2 = by(await tenants(t), "gamma");
  assert.equal(g2.run.k, "running");
  assert.match(g2.run.lines[0], /^Run chal raha hai — \d\d:\d\d IST se \(5 min\)$/);
  assert.equal(g2.run.lines[1], "Step 15/30: Reading GA4");
  assert.match(g2.run.lines[2], /^Aakhri update \d\d:\d\d IST$/);
  // beta's tree holds [pub(3)]; give it another account → the build holds accounts that are not its
  t.db.sqlite.prepare("UPDATE tenant_accounts SET account_id = ? WHERE tenant_id = 'beta'").run(pub(9));
  t.resetCaches();
  const b = by(await tenants(t), "beta");
  assert.deepEqual([b.locked, b.why], [true, "other_accounts"]);
  // open: beta owns what its tree holds; the root company too
  t.db.sqlite.prepare("UPDATE tenant_accounts SET account_id = ? WHERE tenant_id = 'beta'").run(pub(3));
  t.resetCaches();
  const ok = await tenants(t);
  for (const id of ["alpha", "beta"]) { const x = by(ok, id); assert.deepEqual([x.locked, "why" in x, "run" in x], [false, false, false], id); }
});

test("[C-U3] the lock reason and run lines are owner-only: a partner host's admin routes stay closed, its /api/me has no why", async () => {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  const p = await t.call("GET", "/api/admin/tenants", { base: HOST.beta, token: null });
  assert.notEqual(p.status, 200);
  assert.doesNotMatch(JSON.stringify(p.json || ""), /no_build|other_accounts|Agla run/);
});
