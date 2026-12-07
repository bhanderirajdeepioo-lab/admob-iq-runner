// D27c (C-U16): a partner whose build AdMob gave no rows — its run is over, nothing is publishing: its lock says so (run.k nodata),
// never "publish ho raha hai" every hour; a build still being published says that, in words true for an empty one too. node --test
// Synthetic only: alpha = the root, beta = a partner (its own tree, made empty here).
import test from "node:test";
import assert from "node:assert/strict";
import { gzipSync } from "node:zlib";
import { setupRoots, seedRow, seedUser, partnerCookie, pub, HOST } from "./harness.js";

const NODATA = ["Run poora hua, par AdMob se koi data nahi mila.", "Sahi Google account (AdMob wala) juda hai ye dekh lein."];
const PUB = "Build ho gaya — dashboard publish ho raha hai.";
const NEXT = /^Agla run: \d\d:\d\d IST \(har ghante :30 IST pe\)$/, LAST = /^Aakhri update \d\d:\d\d IST$/;
const VIEWER = "viewer-b@example.test";
const START = 10;   // the run started 10 min ago
const ago = (m) => new Date(Date.now() - m * 60000).toISOString();

async function setupBeta() {
  const t = await setupRoots();
  await seedRow(t, { tenant: "beta", products: ["admob"] });   // a live AdMob login: the hourly job builds beta (no gate)
  await seedUser(t.db, { email: VIEWER, role: "partner_viewer", tenants: ["beta"] });
  return t;
}
// beta's tree: its _accounts.json (a string as is, null: no file) and dashboard.json.gz (an object gzipped, a string / bytes as is, null: no file)
function tree(t, accounts, dash) {
  const f = t.assets.files;
  if (accounts === null) delete f["/t/beta/_accounts.json"]; else f["/t/beta/_accounts.json"] = typeof accounts === "string" ? accounts : JSON.stringify(accounts);
  if (dash === null) delete f["/t/beta/dashboard.json.gz"];
  else f["/t/beta/dashboard.json.gz"] = typeof dash === "string" || dash instanceof Uint8Array ? dash : gzipSync(JSON.stringify(dash));
  t.resetCaches();
}
const empty = (genMinAgo, o = {}) => ({ kpis: {}, empty: true, generated_at: ago(genMinAgo).replace(/\.\d+Z$/, "+00:00"), ...o });   // the engine's own seconds + offset form
const run = (t, state, step = null) => t.db.sqlite.prepare("INSERT OR REPLACE INTO partner_runs (tenant_id, run, started_at, state, step, updated_at) "
  + "VALUES ('beta', 1, ?, ?, ?, ?)").run(ago(START), state, step, ago(1));
const owner = async (t) => (await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner })).json.tenants.find((x) => x.id === "beta");
const mine = async (t) => (await t.call("GET", "/api/me", { base: HOST.beta, token: null, cookie: await partnerCookie(t.env, { email: VIEWER, tenant: "beta" }) })).json;
const isNodata = (r) => r.k === "nodata" && r.lines.length === 4 && r.lines[0] === NODATA[0] && r.lines[1] === NODATA[1] && NEXT.test(r.lines[2]) && LAST.test(r.lines[3]);
const isPub = (r) => r.k === "done" && r.lines.length === 2 && r.lines[0] === PUB && LAST.test(r.lines[1]);

test("[C-U16] this run's empty build is live (its _accounts.json [] and an empty dashboard made after the run started) → nodata on the partner's own /api/me and in the owner's list, never the publish line", async () => {
  const t = await setupBeta();
  tree(t, [], empty(START - 5));
  for (const s of ["pushed", "built"]) {   // built: the push went through, its "pushed" report did not (the job's curl never fails the run)
    run(t, s, "teardown");
    const o = await owner(t), m = await mine(t);
    assert.deepEqual([o.locked, o.why], [true, "no_build"], s);   // why stays no_build: the owner's /t/beta/ lock card keeps waiting (no reload loop)
    assert.ok(isNodata(o.run), s + " " + JSON.stringify(o.run));
    assert.equal(m.locked, true, s);
    assert.deepEqual(m.run, o.run, s + ": the partner's own page reads the same lines");
    assert.doesNotMatch(JSON.stringify([o.run, m.run]), /publish|Data aa gaya/i, s);
  }
  // made at the run's very start: still this run's
  const s0 = t.db.sqlite.prepare("SELECT started_at FROM partner_runs WHERE tenant_id = 'beta'").get().started_at;
  t.assets.files["/t/beta/dashboard.json.gz"] = gzipSync(JSON.stringify(empty(0, { generated_at: s0 })));
  assert.ok(isNodata((await owner(t)).run));
  // the reader takes a dashboard served as plain JSON too
  tree(t, [], JSON.stringify(empty(START - 5)));
  assert.ok(isNodata((await owner(t)).run));
});

test("[C-U16] anything else after a finished build stays 'done' with words true for an empty build too: no tree yet, an older empty build, a data build's dashboard, a file missing, odd or too big", async (tc) => {
  const t = await setupBeta();
  run(t, "pushed", "teardown");
  const err = tc.mock.method(console, "error", () => {});
  const done = async (why) => { const r = (await owner(t)).run; assert.ok(isPub(r), why + " " + JSON.stringify(r)); assert.deepEqual((await mine(t)).run, r, why); };
  tree(t, null, null);
  await done("no tree yet (its first build is being deployed)");
  tree(t, [], empty(START + 50));
  await done("the last hour's empty build: this run's is not deployed yet (it may have data)");
  tree(t, [], empty(START - 5, { empty: false }));
  await done("a dashboard that is not empty");
  tree(t, [], empty(START - 5, { generated_at: undefined }));
  await done("no build time");
  tree(t, [], null);
  await done("no dashboard file");
  tree(t, "[", empty(START - 5));
  await done("an unreadable _accounts.json");
  tree(t, [1], empty(START - 5));
  await done("an odd _accounts.json (not account ids)");
  tree(t, [], new Uint8Array([0x1f, 0x8b, 1, 2, 3]));
  await done("a broken gzip");
  assert.ok(err.mock.calls.some((c) => c.arguments[0] === "tenant: empty build"), "logged (error type only)");
  assert.doesNotMatch(JSON.stringify(err.mock.calls.map((c) => c.arguments)), /@|pub-\d/, "no email or account in the log");
  // over the size cap (an empty build's dashboard is ~1 KB), with no Content-Length (as the real asset responses): not read whole
  const big = empty(START - 5, { pad: "x".repeat(64 * 1024) });
  tree(t, [], JSON.stringify(big));
  await done("a dashboard over 64 KB");
  big.pad = "x".repeat(60 * 1024);
  tree(t, [], JSON.stringify(big));
  assert.ok(isNodata((await owner(t)).run), "just under the cap: read");
});

test("[C-U16] a run going on, a failed run, a gate and a data build are as before; the partner's own page never reads another tree", async () => {
  const t = await setupBeta();
  tree(t, [], empty(START - 5));
  run(t, "running", "ga4");
  let r = (await owner(t)).run;
  assert.deepEqual([r.k, r.lines[1]], ["running", "Step 15/30: Reading GA4"]);
  run(t, "failed", "ga4");
  r = (await owner(t)).run;
  assert.deepEqual([r.k, r.lines[0], r.lines[1]], ["failed", "Pichhla run poora nahi hua.", "Ruka: Reading GA4"]);
  run(t, "pushed", "teardown");
  assert.ok(isNodata((await owner(t)).run));
  // AdMob disconnected: the hourly job skips beta — the Connect step, as before
  t.db.sqlite.exec("UPDATE connections SET disconnected = 1 WHERE tenant_id = 'beta'");
  t.resetCaches();
  assert.equal((await owner(t)).run.k, "connect");
  t.db.sqlite.exec("UPDATE connections SET disconnected = 0 WHERE tenant_id = 'beta'");
  // its first data: beta opens (no lock, no run lines)
  tree(t, [pub(3)], { kpis: {}, generated_at: ago(1) });
  const o = await owner(t), m = await mine(t);
  assert.deepEqual([o.locked, "why" in o, "run" in o, m.locked, "run" in m], [false, false, false, false, false]);
  // only beta's own tree is read for beta (the root's files are never its build)
  tree(t, [], empty(START - 5));
  t.assets.calls.length = 0;
  await mine(t);
  assert.deepEqual(t.assets.calls.filter((p) => /dashboard\.json\.gz$/.test(p)), ["/t/beta/dashboard.json.gz"]);
});
