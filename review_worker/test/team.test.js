// D35 (T1): the team login on the owner host (team.js). A team person (D1 tm_people, never a users row) gets only /team/
// (the page code) and the First open team files of their own tm_access rows, plus GET /api/team/me; the owner's 👥 Team
// API (/api/team/admin/*) and the team policy sync (access.js: the C-P14 guard + exactly one object). node --test.
// Synthetic only: example.test emails, invented names, fake 12-hex keys, markers MK_… (rootsSite: MK_ALPHA_ root files,
// MK_BETA_ beta's tree, MK_CODE the page code; here MK_TEAM_ / MK_FO_ the team build).
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { gzipSync } from "node:zlib";
import { setup, setupRoots, rootsSite, seedUser, partnerCookie, audOf, OWNER, HOST, K, ACC, mockAccess } from "./harness.js";
import { signJwt, claims, unsignedJwt, makeKey } from "./jwt.js";
import { REG } from "../src/sections.js";

const P1 = "asha@example.test", P2 = "ravi@example.test", GONE = "old-member@example.test";
const STAFF = "staff-t@example.test", PARTNER = "partner-t@example.test", NOBODY = "nobody@example.test";
const NAMES = { [K.a]: "Zeta Demo Photo", [K.b]: "Alpha Demo Notes", [K.c]: "Mid Demo Clock", [K.d]: "Other Demo Cam" };
const TD = { [K.a]: ["2026-12-16", "Asia/Kolkata"], [K.b]: ["2026-12-15", "America/Los_Angeles"], [K.c]: ["2026-12-14", "Asia/Kolkata"], [K.d]: ["2026-12-16", "Asia/Kolkata"] };
const BUILT = "2026-12-17T03:30:00Z";
const HTML = "text/html,application/xhtml+xml";
const OWNER_HOST = "owner.example.test", TEAM_NAME = "team login: " + OWNER_HOST;
const FO_FILES = (k) => [`/team/firstopen_cc_${k}.json.gz`, `/team/firstopen_ads_${k}.json.gz`];
const DENIED = (email) => '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Login</title>'
  + `<p>Is email (<b>${email}</b>) ko access nahi hai. <a href="/cdn-cgi/access/logout">Dusre email se login karein</a></p>`;

const gz = (v) => gzipSync(JSON.stringify(v));
/** team/fo_<K>.json.gz as the build writes it (T1 contract §2). */
function foOf(k) {
  const i = Object.keys(NAMES).indexOf(k);
  return { v: 1, key: k, td: TD[k][0], tz: TD[k][1], id: { name: NAMES[k], acct: "Demo Acct " + i, icon: "icon-" + k },
    app: { app_id: k, app: NAMES[k], days: [i, i + 1], mk: "MK_FO_APP_" + k }, sum: { app_id: k, first_open: 100 + i, mk: "MK_FO_SUM_" + k } };
}

/** rootsSite() + the team build: team/build.json and, for K.a–K.d, team/fo_<K> and its two First open files (K.e: none). */
function teamSite() {
  const files = rootsSite();
  files["/team/build.json"] = JSON.stringify({ v: 1, built_at: BUILT });
  for (const k of Object.keys(NAMES)) {
    files[`/team/fo_${k}.json.gz`] = gz(foOf(k));
    for (const f of FO_FILES(k)) files[f] = gz({ app_id: k, mk: "MK_TEAM_" + f.slice(6, 18) + "_" + k });
  }
  return files;
}

const addPerson = (t, email, name, { senior = null, money = 0, disabled = 0 } = {}) => t.db.sqlite.prepare(
  "INSERT INTO tm_people (email, name, senior, money, disabled, created_at, created_by) VALUES (?,?,?,?,?,?,?)")
  .run(email, name, senior, money, disabled, "2026-12-01T00:00:00Z", OWNER);
const addRow = (t, email, key, mode, feat = "firstopen", name = NAMES[key] || null) => t.db.sqlite.prepare(
  "INSERT INTO tm_access (email, app_key, feat, mode, name, set_by, set_at) VALUES (?,?,?,?,?,?,?)")
  .run(email, key, feat, mode, name, OWNER, "2026-12-01T00:00:00Z");

/**
 * setupRoots() on the team site; STAFF (staff of alpha) and PARTNER (partner_admin of alpha) are users rows; unless
 * people: false, the team: P1 (review K.a, view K.b), P2 (junior of P1: review K.c, view K.a), GONE (removed).
 * t.tokens.<p1|p2|gone|staff|partner|nobody>: owner-host Access logins.
 */
async function setupTeam(o = {}) {
  const t = await setupRoots({ files: teamSite(), ...o });
  await seedUser(t.db, { email: STAFF, role: "staff", tenants: ["alpha"] });
  await seedUser(t.db, { email: PARTNER, role: "partner_admin", tenants: ["alpha"] });
  if (o.people !== false) {
    addPerson(t, P1, "Asha Demo");
    addPerson(t, P2, "Ravi Demo", { senior: P1 });
    addPerson(t, GONE, "Old Demo", { disabled: 1 });
    addRow(t, P1, K.a, "review");
    addRow(t, P1, K.b, "view");
    addRow(t, P2, K.c, "review");
    addRow(t, P2, K.a, "view");
  }
  for (const [k, e] of Object.entries({ p1: P1, p2: P2, gone: GONE, staff: STAFF, partner: PARTNER, nobody: NOBODY })) t.tokens[k] = await signJwt(t.key, claims(e));
  return t;
}

const get = (t, who, path, o = {}) => t.call("GET", path, { token: who === null ? null : t.tokens[who], ...o });
const admin = (t, name, body, o = {}) => t.call(body === undefined ? "GET" : "POST", "/api/team/admin/" + name, { token: t.tokens.owner, body, ...o });
const teamRows = (t) => t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log WHERE action LIKE 'team%' ORDER BY id");
const said = (c) => c.method + " " + c.path.split("?")[0];
const syncRow = (t) => JSON.parse((t.db.q("SELECT v FROM rv_meta WHERE k = 'team_sync'")[0] || { v: "null" }).v);
const mk = (text) => (text.match(/MK_[A-Za-z0-9_]+/g) || []);

// every other Worker API: index.js ROUTES / CONFIG / MARKS / LEVELS, tenant.js ADMIN, connect.js and runner.js ROUTES
const APIS = [
  ["GET", "/api/me"], ["GET", "/api/review/me"], ["GET", "/api/review/day?d=2026-10-02"], ["GET", "/api/review/calendar"],
  ["POST", "/api/review/action"], ["POST", "/api/review/decide"], ["GET", "/api/config/status"], ["POST", "/api/config/save"],
  ["GET", "/api/marks"], ["POST", "/api/marks"], ["POST", "/api/marks/delete"], ["GET", "/api/levels"], ["POST", "/api/levels/act"],
  ...["tenants", "users", "seats"].map((n) => ["GET", "/api/admin/" + n]),
  ...["tenants", "tenant_accounts", "users", "users/delete", "access", "sections"].map((n) => ["POST", "/api/admin/" + n]),
  ...["start", "callback", "list"].map((n) => ["GET", "/api/connect/" + n]),
  ...["scan", "delete", "tick", "confirm"].map((n) => ["POST", "/api/connect/" + n]),
  ...["tenants", "manifest", "token", "rescan", "progress", "link", "root"].map((n) => ["POST", "/api/runner/" + n]),
  ["GET", "/api"], ["GET", "/api/x"],
];

// ── the person's files ──────────────────────────────────────────────────────────────────────────

test("[C-T3] a team person gets the First open files of their own apps only: assigned K 200 (cc + ads, view too, HEAD; private no-store, no cookie); unassigned, another person's, a missing and another feature's K 404; access removed → the next request 404 (no cache)", async () => {
  const t = await setupTeam();
  for (const f of [...FO_FILES(K.a), ...FO_FILES(K.b)]) {
    const r = await t.raw("GET", f, { token: t.tokens.p1 });
    assert.equal(r.status, 200, f);
    assert.deepEqual(Buffer.from(r.bytes), Buffer.from(t.assets.files[f]), f);
    assert.equal(r.headers.get("Cache-Control"), "private, no-store");
    assert.equal(r.headers.get("Set-Cookie"), null);
    assert.equal((await t.raw("HEAD", f, { token: t.tokens.p1 })).status, 200, f);
  }
  for (const k of [K.c, K.d, K.e]) {   // P2's, nobody's, no file at all
    for (const f of FO_FILES(k)) assert.equal((await get(t, "p1", f)).status, 404, f);
  }
  // another feature (a test-only registry copy with a second team feature): its file opens only with a row of that feature
  const demo = { id: "demo", label: "Demo", money: null, prefixes: ["demo_x_"] };
  REG.team.push(demo);
  try {
    for (const k of [K.a, K.b]) t.assets.files[`/team/demo_x_${k}.json.gz`] = gz({ mk: "MK_DEMO" });
    assert.equal((await get(t, "p1", `/team/demo_x_${K.a}.json.gz`)).status, 404);
    addRow(t, P1, K.a, "view", "demo");
    assert.equal((await get(t, "p1", `/team/demo_x_${K.a}.json.gz`)).status, 200);
    assert.equal((await get(t, "p1", `/team/demo_x_${K.b}.json.gz`)).status, 404, "a firstopen row of K.b does not open its demo file");
    assert.equal((await get(t, "p2", `/team/demo_x_${K.a}.json.gz`)).status, 404, "nor P2's firstopen row of K.a");
  } finally {
    REG.team.splice(REG.team.indexOf(demo), 1);
  }
  const r = await admin(t, "access", { email: P1, key: K.a, feat: "firstopen", mode: null });
  assert.equal(r.status, 200, r.text);
  for (const f of FO_FILES(K.a)) assert.equal((await get(t, "p1", f)).status, 404, "removed: " + f);
  assert.equal((await get(t, "p1", FO_FILES(K.b)[0])).status, 200);
  assert.equal((await get(t, "p2", FO_FILES(K.a)[0])).status, 200, "P2's own view row of K.a stays");
});

test("[C-T2] GET /api/team/me and /team/firstopen.json.gz hold only the person's own apps: exact bodies (by name; fo.v = sha1 of the keys + file bytes; built_at; newest td + tz), no other email, key, name or marker", async (tc) => {
  const t = await setupTeam();
  tc.mock.method(console, "error", () => {});
  const fo = (k) => t.assets.files[`/team/fo_${k}.json.gz`];
  /** fo.v of [key, its file bytes (none: no usable file)] pairs, in key order. */
  const vOf = (...pairs) => {
    const h = createHash("sha1");
    for (const [k, bytes] of pairs) h.update(k + "\n").update(bytes || Buffer.alloc(0));
    return h.digest("hex").slice(0, 12);
  };
  const me = await get(t, "p1", "/api/team/me");
  assert.equal(me.status, 200, me.text);
  assert.equal(me.headers.get("Cache-Control"), "private, no-store");
  assert.deepEqual(me.json, {
    email: P1, name: "Asha Demo", senior: false, juniors: 1, money: 0,
    apps: [
      { key: K.b, name: NAMES[K.b], acct: "Demo Acct 1", icon: "icon-" + K.b, feats: { firstopen: "view" } },
      { key: K.a, name: NAMES[K.a], acct: "Demo Acct 0", icon: "icon-" + K.a, feats: { firstopen: "review" } },
    ],
    fo: { file: "firstopen.json.gz", v: vOf([K.a, fo(K.a)], [K.b, fo(K.b)]) }, built_at: BUILT, td: "2026-12-16", tz: "Asia/Kolkata",
  });
  const c = await get(t, "p1", "/team/firstopen.json.gz");
  assert.equal(c.status, 200);
  assert.match(c.headers.get("Content-Type"), /^application\/json/);
  assert.equal(c.headers.get("Cache-Control"), "private, no-store");
  assert.deepEqual(c.json, { v: 1, apps: [foOf(K.b).app, foOf(K.a).app], summary: [foOf(K.b).sum, foOf(K.a).sum] });
  for (const text of [me.text, c.text]) {
    for (const x of [K.c, K.d, K.e, NAMES[K.c], NAMES[K.d], "Demo Acct 2", "Demo Acct 3", P2, "Ravi Demo", GONE, OWNER, STAFF, PARTNER, "pub-"]) {
      assert.equal(text.includes(x), false, x);
    }
    assert.deepEqual(mk(text).filter((m) => !m.endsWith(K.a) && !m.endsWith(K.b)), []);
  }
  // the junior: an active senior (a bool, never the senior's email), no juniors, own apps only
  const me2 = await get(t, "p2", "/api/team/me");
  assert.deepEqual([me2.json.senior, me2.json.juniors, me2.json.apps.map((a) => a.key), me2.json.td], [true, 0, [K.c, K.a], "2026-12-16"]);
  assert.equal(me2.text.includes(P1), false);
  // a row whose app has no team file (or a file of another key): the identity kept at grant + nodata; never in the composed file
  addRow(t, P1, K.e, "view", "firstopen", "Kept Demo Name");
  t.assets.files[`/team/fo_${K.b}.json.gz`] = gz({ ...foOf(K.d), key: K.b });   // mislabelled: K.d's app inside K.b's file
  addRow(t, P1, K.d, "view", "old_feature");                                     // a feature no longer in the registry
  const me3 = await get(t, "p1", "/api/team/me");
  assert.deepEqual(me3.json.apps, [
    { key: K.b, name: NAMES[K.b], feats: { firstopen: "view" }, nodata: true },
    { key: K.e, name: "Kept Demo Name", feats: { firstopen: "view" }, nodata: true },
    { key: K.a, name: NAMES[K.a], acct: "Demo Acct 0", icon: "icon-" + K.a, feats: { firstopen: "review" } },
  ]);
  assert.deepEqual([me3.json.fo.v, me3.json.td, me3.json.tz], [vOf([K.a, fo(K.a)], [K.b], [K.e]), "2026-12-16", "Asia/Kolkata"]);
  assert.equal(me3.text.includes(NAMES[K.d]), false);
  assert.deepEqual((await get(t, "p1", "/team/firstopen.json.gz")).json, { v: 1, apps: [foOf(K.a).app], summary: [foOf(K.a).sum] });
  // the senior removed: P2's senior is false at once (live, S10); no build.json → built_at null
  assert.equal((await admin(t, "remove", { email: P1 })).status, 200);
  delete t.assets.files["/team/build.json"];
  const me4 = await get(t, "p2", "/api/team/me");
  assert.deepEqual([me4.json.senior, me4.json.built_at], [false, null]);
});

test("[C-T1] default deny: a team person gets no root file, dashboard, sec/*, tree file, /sw.js or other API (404/403, never a marker); staff, a partner, an unknown or removed login get no team file; the owner gets them as is (QA)", async () => {
  const t = await setupTeam();
  const own = new Set([...FO_FILES(K.a), ...FO_FILES(K.b)]);
  const extra = ["/sw.js", "/t/beta", "/t/beta/", "/t/all/", "/index.html", "/dashboard.json.gz?team=1", "/team/sw.js", "/team/x.html",
    "/team/dashboard.json.gz", "/team/_accounts.json", "/team/sec/_core.json.gz", "/team/t/beta/x", "/team/review/index.json", "/team/firstopen"];
  const paths = [...Object.keys(t.assets.files).filter((p) => !own.has(p)), ...extra];
  assert.ok(paths.length > 60 && paths.some((p) => p.startsWith("/sec/")) && paths.some((p) => p.startsWith("/t/beta/")) && paths.includes("/dashboard.json.gz"));
  for (const p of paths) {
    for (const accept of [undefined, HTML]) {
      const r = await get(t, "p1", p, { accept });
      assert.ok([403, 404].includes(r.status), `${p} ${r.status}`);
      assert.deepEqual(mk(r.text), [], p);
    }
  }
  for (const [m, p] of APIS) {
    const r = await t.call(m, p, { token: t.tokens.p1, body: m === "POST" ? {} : undefined });
    // the runner API answers only GitHub's OIDC tokens: any Access login is 401 / 415 there
    assert.ok(p.startsWith("/api/runner/") ? r.status >= 400 && r.status < 500 : [403, 404].includes(r.status), `${m} ${p} ${r.status}`);
    assert.deepEqual(mk(r.text), [], p);
  }
  for (const [m, p] of [["GET", "/api/team"], ["GET", "/api/team/x"], ["POST", "/api/team/me"], ["GET", "/api/team/admin/people"], ["POST", "/api/team/admin/person"]]) {
    assert.equal((await t.call(m, p, { token: t.tokens.p1, body: m === "POST" ? {} : undefined })).status, 403, m + " " + p);
  }
  const teamFiles = [...Object.keys(t.assets.files).filter((p) => p.startsWith("/team/")), "/team/firstopen.json.gz"];
  for (const who of ["staff", "partner", "nobody", "gone"]) {
    for (const p of teamFiles) {
      const r = await get(t, who, p);
      assert.equal(r.status, 404, who + " " + p);
      assert.deepEqual(mk(r.text), [], p);
    }
  }
  for (const p of teamFiles) assert.equal((await get(t, null, p)).status, 401, "no login " + p);
  for (const p of Object.keys(t.assets.files).filter((x) => x.startsWith("/team/"))) {
    const r = await t.raw("GET", p, { token: t.tokens.owner });
    assert.deepEqual([r.status, Buffer.from(r.bytes)], [200, Buffer.from(t.assets.files[p])], "owner " + p);
  }
  assert.equal((await get(t, "owner", "/api/team/me")).status, 404);
});

test("[C-T4] Remove: the next request is refused (403 page + JSON, files 404, / back to today's flow); disabled + every row deleted in one batch; the sync PUT drops the email; team_login / team_remove / team_login_denied rows say who and when", async (tc) => {
  const t = await setupTeam({ env: ACC });
  const cf = mockAccess(tc);
  const pair = teamPair(cf);
  t.env.TEAM_POLICY_ID = pair.pol.id;
  const t0 = new Date().toISOString();
  assert.equal((await get(t, "p1", "/api/team/me")).status, 200);
  const batches = [];
  const real = t.db.batch.bind(t.db);
  t.db.batch = (stmts) => (batches.push(stmts.map((s) => s._sql)), real(stmts));
  const r = await admin(t, "remove", { email: P1 });
  assert.equal(r.status, 200, r.text);
  const one = batches.find((b) => b.some((s) => s.startsWith("UPDATE tm_people SET disabled = 1")));
  assert.ok(one.some((s) => s.startsWith("DELETE FROM tm_access")) && one.some((s) => s.startsWith("INSERT INTO audit_log")), "one batch");
  assert.deepEqual(r.json.people.find((p) => p.email === P1).access, []);
  const page = await get(t, "p1", "/team/", { accept: HTML });
  assert.deepEqual([page.status, page.text], [403, DENIED(P1)]);
  const me = await get(t, "p1", "/api/team/me");
  assert.deepEqual([me.status, me.json.error], [403, "forbidden"]);
  for (const p of [...FO_FILES(K.a), "/team/firstopen.json.gz"]) assert.equal((await get(t, "p1", p)).status, 404, p);
  const root = await get(t, "p1", "/", { accept: HTML }), nobody = await get(t, "nobody", "/", { accept: HTML });
  assert.deepEqual([root.status, root.text], [nobody.status, nobody.text]);
  assert.deepEqual(t.db.q("SELECT disabled FROM tm_people WHERE email = ?", P1), [{ disabled: 1 }]);
  assert.deepEqual(t.db.q("SELECT count(*) AS n FROM tm_access WHERE email = ?", P1), [{ n: 0 }]);
  assert.deepEqual(cf.writes().map((c) => [said(c), c.body]), [["PUT policies/" + pair.pol.id,
    { name: TEAM_NAME, decision: "allow", include: [OWNER, P2].map((email) => ({ email: { email } })) }]]);
  const rows = t.db.q("SELECT at, actor, tenant_id, action, detail FROM audit_log WHERE action LIKE 'team%' ORDER BY id");
  assert.deepEqual(rows.map(({ at, ...x }) => x), [
    { actor: P1, tenant_id: null, action: "team_login", detail: "team" },
    { actor: OWNER, tenant_id: null, action: "team_remove", detail: JSON.stringify({ email: P1, rows: [{ key: K.a, feat: "firstopen", mode: "review" }, { key: K.b, feat: "firstopen", mode: "view" }] }) },
    { actor: P1, tenant_id: null, action: "team_login_denied", detail: "disabled" },
  ]);
  for (const x of rows) assert.ok(x.at >= t0 && x.at <= new Date().toISOString(), x.at);
});

test("[C-T5] an expired, forged, other-audience, unsigned or partner-host Access JWT (or none) on the team paths: 401 — the API says login: true, the page shows today's login page; nothing logged as a team login", async () => {
  const t = await setupTeam();
  const now = Math.floor(Date.now() / 1000);
  const bad = {
    expired: await signJwt(t.key, claims(P1, { iat: now - 7200, nbf: now - 7200, exp: now - 3600 })),
    forged: await signJwt(await makeKey("kid-test-a"), claims(P1)),   // the right kid, another key
    other_aud: await signJwt(t.key, claims(P1, { aud: ["aud-other-0000000000000000"] })),
    partner_host: await signJwt(t.key, claims(P1, { aud: [audOf("alpha")] })),
    unsigned: unsignedJwt(claims(P1)),
    none: null,
  };
  for (const [k, token] of Object.entries(bad)) {
    for (const p of ["/api/team/me", "/api/team/admin/people"]) {
      const r = await t.call("GET", p, { token });
      assert.deepEqual([r.status, r.json.error, r.json.login], [401, "unauthorized", true], k + " " + p);
    }
    const page = await t.call("GET", "/team/", { token, accept: HTML });
    assert.equal(page.status, 401, k);
    assert.match(page.text, /Login nahi hua ya khatam ho gaya\. <a href="\/cdn-cgi\/access\/logout">Dobara login karein<\/a>/, k);
    for (const p of [FO_FILES(K.a)[0], "/team/firstopen.json.gz"]) {
      const r = await t.call("GET", p, { token });
      assert.deepEqual([r.status, r.json.login], [401, true], k + " " + p);
    }
  }
  const cookie = await partnerCookie(t.env, { email: P1, tenant: "alpha" });   // the partner host's own login, sent to the owner host
  const r = await t.call("GET", "/api/team/me", { token: null, cookie });
  assert.deepEqual([r.status, r.json.login], [401, true]);
  assert.deepEqual(teamRows(t), []);
});

test("[C-T6] team rows change nothing for anyone else: the owner, staff, a partner (its host) and an unknown login get byte-identical answers with and without the team (/api/me, /, root, tree and code files); a partner host 404s every /team* and /api/team* path", async () => {
  const t = await setupTeam({ people: false });
  const ck = { partner: await partnerCookie(t.env, { email: PARTNER, tenant: "alpha" }), owner: await partnerCookie(t.env, { email: OWNER, tenant: "alpha" }) };
  const ownerPaths = ["/", "/index.html", "/api/me", "/api/admin/users", "/api/review/me", "/sw.js", "/dashboard.json.gz", "/sec/_core.json.gz",
    "/_accounts.json", "/review/index.json", "/manifest.webmanifest", "/t/beta/", "/t/beta/sec/_core.json.gz"];
  const partnerPaths = ["/", "/api/me", "/sec/_core.json.gz", "/manifest.webmanifest"];
  const snap = async () => {
    const out = [];
    const run = async (who, base, paths, o) => {
      for (const p of paths) {
        for (const accept of [undefined, HTML]) {
          const r = await t.raw("GET", p, { base, accept, ...o });
          const body = Buffer.from(r.bytes).toString("latin1").replace(/"server_time":"[^"]*"/, '"server_time":"T"');   // the clock, not the team
          out.push([who, p, accept || "", r.status, [...r.headers].sort().join("|"), body]);
        }
      }
    };
    for (const who of ["owner", "staff", "nobody"]) await run(who, undefined, ownerPaths, { token: t.tokens[who] });
    await run("none", undefined, ownerPaths, { token: null });
    for (const [who, cookie] of Object.entries(ck)) await run("partner-host " + who, HOST.alpha, partnerPaths, { token: null, cookie });
    return out;
  };
  await snap();   // first logins written (the owner's user list shows them), so both runs below see the same state
  const before = await snap();
  assert.equal((await admin(t, "person", { email: P1, name: "Asha Demo", senior: null, money: 0 })).status, 200);
  assert.equal((await admin(t, "access", { email: P1, key: K.a, feat: "firstopen", mode: "review" })).status, 200);
  addPerson(t, GONE, "Old Demo", { disabled: 1 });
  assert.equal((await get(t, "p1", "/api/team/me")).status, 200);
  assert.deepEqual(await snap(), before);
  const teamPaths = ["/team", "/team/", "/team/index.html", "/team/firstopen.json.gz", FO_FILES(K.a)[0], `/team/fo_${K.a}.json.gz`, "/team/build.json",
    "/team/manifest.webmanifest", "/api/team", "/api/team/me", "/api/team/admin/people"];
  for (const cookie of Object.values(ck)) {
    for (const p of teamPaths) {
      const r = await t.call("GET", p, { base: HOST.alpha, token: null, cookie, accept: HTML });
      assert.equal(r.status, 404, p);
      assert.deepEqual(mk(r.text), [], p);
    }
    const w = await t.call("POST", "/api/team/admin/person", { base: HOST.alpha, token: null, cookie, origin: HOST.alpha, body: { email: NOBODY, name: "X", senior: null, money: 0 } });
    assert.equal(w.status, 404);
  }
  assert.deepEqual(t.db.q("SELECT email FROM tm_people ORDER BY email"), [{ email: P1 }, { email: GONE }]);
});

// ── redirects, the page, refusals ────────────────────────────────────────────────────────────

test("redirects: a team person's / → 302 /team/ and /team → 301 /team/; the owner's /team, /team/, /team/index.html → 302 /#team; a removed person's / is today's (as an unknown login's)", async () => {
  const t = await setupTeam();
  for (const accept of [HTML, undefined]) {
    const r = await get(t, "p1", "/", { accept });
    assert.deepEqual([r.status, r.headers.get("Location"), r.headers.get("Set-Cookie"), r.headers.get("Cache-Control")], [302, "/team/", null, "no-store"]);
  }
  const r = await get(t, "p1", "/team", { accept: HTML });
  assert.deepEqual([r.status, r.headers.get("Location")], [301, "/team/"]);
  for (const p of ["/team", "/team/", "/team/index.html"]) {
    const o = await get(t, "owner", p, { accept: HTML });
    assert.deepEqual([o.status, o.headers.get("Location")], [302, "/#team"], p);
  }
  const unknown = await get(t, "nobody", "/", { accept: HTML }), gone = await get(t, "gone", "/", { accept: HTML });
  assert.deepEqual([gone.status, gone.text], [unknown.status, unknown.text]);
  assert.notEqual(unknown.status, 302);
  for (const who of ["owner", "staff"]) {
    const x = await t.raw("GET", "/", { token: t.tokens[who], accept: HTML });
    assert.deepEqual([x.status, Buffer.from(x.bytes).toString()], [200, t.assets.files["/index.html"]], who);
  }
});

test("the team page code: /team/, /team/index.html = the root index.html, and the root copies of the manifest, robots and icons under /team/ (S7) — private no-cache, never the pm cookie; HEAD works, other methods 404", async () => {
  const t = await setupTeam();
  const code = [["/team/", "/index.html"], ["/team/index.html", "/index.html"], ...["manifest.webmanifest", "robots.txt", "icon-180.png", "icon-192.png", "icon-512.png"].map((n) => ["/team/" + n, "/" + n])];
  for (const [p, root] of code) {
    const r = await t.raw("GET", p, { token: t.tokens.p1, accept: HTML });
    assert.equal(r.status, 200, p);
    assert.equal(Buffer.from(r.bytes).toString(), String(t.assets.files[root]), p);
    assert.deepEqual([r.headers.get("Cache-Control"), r.headers.get("Set-Cookie"), r.headers.get("X-Frame-Options")], ["private, no-cache", null, "DENY"], p);
    assert.equal((await t.raw("HEAD", p, { token: t.tokens.p1 })).status, 200, p);
  }
  for (const m of ["POST", "PUT", "DELETE"]) {
    for (const p of ["/team/", FO_FILES(K.a)[0], "/team/firstopen.json.gz"]) assert.equal((await t.call(m, p, { token: t.tokens.p1 })).status, 404, m + " " + p);
  }
});

test("staff, a partner, an unknown login and a removed person on the team page: a fixed 403 page (their email + another login, no company words); /api/team/* 403 JSON; other /team/* 404; one team_login_denied per login on team paths only (S2: also across isolates)", async () => {
  const t = await setupTeam();
  for (const [who, email, why] of [["staff", STAFF, "not_member"], ["partner", PARTNER, "not_member"], ["nobody", NOBODY, "not_member"], ["gone", GONE, "disabled"]]) {
    await get(t, who, "/", { accept: HTML });   // "/" writes no team row
    assert.equal(teamRows(t).filter((x) => x.actor === email).length, 0, who);
    for (const p of ["/team", "/team/", "/team/index.html"]) {
      const r = await get(t, who, p, { accept: HTML });
      assert.deepEqual([r.status, r.text], [403, DENIED(email)], who + " " + p);
      assert.match(r.headers.get("Content-Type"), /^text\/html/);
      assert.equal(/company|owner|helsy|partner/i.test(r.text.replace(email, "")), false);
      t.resetCaches();   // a new isolate: the dedupe is D1's
    }
    for (const p of ["/api/team/me", "/api/team/admin/people", "/api/team"]) {
      const r = await get(t, who, p);
      assert.deepEqual([r.status, r.json.error, r.json.msg], [403, "forbidden", "Is email ko access nahi hai"], who + " " + p);
    }
    for (const p of [FO_FILES(K.a)[0], "/team/firstopen.json.gz", `/team/fo_${K.a}.json.gz`, "/team/manifest.webmanifest"]) {
      assert.equal((await get(t, who, p)).status, 404, who + " " + p);
    }
    assert.deepEqual(teamRows(t).filter((x) => x.actor === email), [{ actor: email, tenant_id: null, action: "team_login_denied", detail: why }], who);
  }
  assert.equal(t.db.q("SELECT count(*) AS n FROM audit_log WHERE action = 'team_login'")[0].n, 0);
});

test("S2: one team_login row per Access login (its iat) — on / and the team paths, also across isolates (tenant_id IS NULL in the dedupe); a newer login writes a new row", async () => {
  const t = await setupTeam();
  for (let i = 0; i < 3; i++) {
    assert.equal((await get(t, "p1", "/api/team/me")).status, 200);
    assert.equal((await get(t, "p1", "/")).status, 302);
    t.resetCaches();
  }
  assert.deepEqual(teamRows(t), [{ actor: P1, tenant_id: null, action: "team_login", detail: "team" }]);
  const later = await signJwt(t.key, claims(P1, { iat: Math.floor(Date.now() / 1000) + 2 }));
  assert.equal((await t.call("GET", "/api/team/me", { token: later })).status, 200);
  assert.equal(teamRows(t).length, 2);
});

test("raw-path hardening: %, .., //, ;, upper case, a trailing / or . and a second path part never reach a team file (404) — for the person and the owner", async () => {
  const t = await setupTeam();
  const f = `firstopen_cc_${K.a}.json.gz`;
  const bad = [`/team/%66${f.slice(1)}`, `/team/${f.replace(".json", "..json")}`, `/team//${f}`, `/team/${f};x`, `/team/${f}/`, `/team/${f}.`,
    `/team/${f.toUpperCase()}`, `/team/${f}%00`, `/team/..%2f${f}`, `/team/firstopen_cc_${K.a.toUpperCase()}.json.gz`, `/TEAM/${f}`, `/Team/${f}`,
    `/team/x/${f}`, `//team/${f}`, `/team/%2e%2e/dashboard.json.gz`, `/team/fo_${K.a}.json.gz`, "/team/build.json", `/team/firstopen_cc_${K.a}.json`];
  for (const p of bad) {
    const r = await get(t, "p1", p);
    assert.equal(r.status, 404, p);
    assert.deepEqual(mk(r.text), [], p);
  }
  for (const p of bad.slice(0, 14)) assert.equal((await get(t, "owner", p)).status, 404, "owner " + p);
  assert.equal((await get(t, "p1", "/team/" + f)).status, 200);
});

// ── the owner's 👥 Team API ─────────────────────────────────────────────────────────────────────

test("👥 Team API (owner): add, grant, change, remove, add again — each write one audit row (tenant NULL), the answer is the whole list; GET people: people (access with the app identity kept at grant, last login, own last log), sync line, registry features", async () => {
  const t = await setupTeam({ people: false });
  const N = "neha@example.test";
  let r = await admin(t, "person", { email: " Neha@Example.test ", name: "  Neha \n Demo ", senior: null, money: 0 });
  assert.equal(r.status, 200, r.text);
  assert.equal(r.headers.get("Cache-Control"), "private, no-store");
  assert.deepEqual(Object.keys(r.json).sort(), ["feats", "ok", "people", "sync"]);
  assert.deepEqual(r.json.feats, [{ id: "firstopen", label: "First open", money: null }]);
  assert.deepEqual(r.json.sync, { state: "off", msg: "Team login band hai (Cloudflare policy nahi juda)" });
  const ok = async (name, body) => {
    const x = await admin(t, name, body);
    assert.equal(x.status, 200, name + " " + x.text);
    return x.json;
  };
  await ok("person", { email: P2, name: "Ravi Demo", senior: N, money: 1 });
  await ok("access", { email: N, key: K.a, feat: "firstopen", mode: "review" });
  r = await admin(t, "access", { email: P2, key: K.a, feat: "firstopen", mode: "review" });
  assert.deepEqual([r.status, r.json.msg], [400, "ye app-feature pehle se Neha Demo ke paas hai"]);
  await ok("access", { email: P2, key: K.a, feat: "firstopen", mode: "view" });
  await ok("access", { email: N, key: K.a, feat: "firstopen", mode: "view" });
  await ok("access", { email: P2, key: K.a, feat: "firstopen", mode: "review" });
  await ok("person", { email: N, name: "Neha Two", senior: "", money: 0 });
  assert.equal((await t.call("GET", "/api/team/me", { token: await signJwt(t.key, claims(N)) })).status, 200);
  await ok("remove", { email: N });
  const out = await ok("person", { email: N, name: "Neha Demo", senior: null, money: 0 });
  const { ok: done, ...shape } = out;
  assert.deepEqual([done, await ok("people")], [true, shape], "GET people = a write's answer without ok");
  const add = (n, name, senior, money) => JSON.stringify({ email: n, name, senior, money });
  const acc = (n, mode) => JSON.stringify({ email: n, key: K.a, feat: "firstopen", mode });
  assert.deepEqual(teamRows(t), [
    { actor: OWNER, tenant_id: null, action: "team_add", detail: add(N, "Neha Demo", null, 0) },
    { actor: OWNER, tenant_id: null, action: "team_add", detail: add(P2, "Ravi Demo", N, 1) },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(N, "review") },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(P2, "view") },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(N, "view") },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(P2, "review") },
    { actor: OWNER, tenant_id: null, action: "team_set", detail: add(N, "Neha Two", null, 0) },
    { actor: N, tenant_id: null, action: "team_login", detail: "team" },
    { actor: OWNER, tenant_id: null, action: "team_remove", detail: JSON.stringify({ email: N, rows: [{ key: K.a, feat: "firstopen", mode: "view" }] }) },
    { actor: OWNER, tenant_id: null, action: "team_add", detail: add(N, "Neha Demo", null, 0) },
  ]);
  const at = (x) => ({ ...x, at: typeof x.at === "string" ? "T" : x.at });
  const people = out.people.map((p) => ({ ...p, created_at: "T", last_login: p.last_login && "T", access: p.access.map((a) => ({ ...a, set_at: "T" })), log: p.log.map(at) }));
  const L = (action, detail, actor = OWNER) => ({ at: "T", actor, action, detail });
  assert.deepEqual(people, [
    { email: N, name: "Neha Demo", senior: null, money: 0, disabled: 0, created_at: "T", created_by: OWNER, last_login: "T", access: [], log: [
      L("team_add", add(N, "Neha Demo", null, 0)), L("team_remove", JSON.stringify({ email: N, rows: [{ key: K.a, feat: "firstopen", mode: "view" }] })),
      L("team_login", "team", N), L("team_set", add(N, "Neha Two", null, 0)), L("team_access", acc(N, "view")), L("team_access", acc(N, "review")),
      L("team_add", add(N, "Neha Demo", null, 0))] },
    { email: P2, name: "Ravi Demo", senior: N, money: 1, disabled: 0, created_at: "T", created_by: OWNER, last_login: null,
      access: [{ key: K.a, feat: "firstopen", mode: "review", name: NAMES[K.a], acct: "Demo Acct 0", icon: "icon-" + K.a, set_at: "T" }],
      log: [L("team_access", acc(P2, "review")), L("team_access", acc(P2, "view")), L("team_add", add(P2, "Ravi Demo", N, 1))] },
  ]);
  assert.deepEqual(t.db.q("SELECT set_by FROM tm_access"), [{ set_by: OWNER }]);
});

test("👥 Team API refusals: 400 + a Hinglish msg for each rule, nothing written (people, rows, audit)", async () => {
  const t = await setupTeam();
  const state = () => [t.db.q("SELECT * FROM tm_people ORDER BY email"), t.db.q("SELECT * FROM tm_access ORDER BY email, app_key, feat"), t.db.q("SELECT count(*) AS n FROM audit_log")];
  const before = state();
  const no = async (name, body, msg) => {
    const r = await admin(t, name, body);
    assert.deepEqual([r.status, r.json.error, r.json.msg], [400, "bad_request", msg], name + " " + JSON.stringify(body));
  };
  const X = "x-new@example.test", pp = (o) => ({ email: X, name: "X Demo", senior: null, money: 0, ...o });
  for (const email of [OWNER, STAFF, PARTNER]) await no("person", pp({ email }), "Ye email owner / partner / staff ka hai — team me nahi jud sakta");
  for (const name of ["", "   ", "a".repeat(61), undefined]) await no("person", pp({ name }), "Naam likhein (60 akshar tak)");
  for (const money of [2, "1", null, undefined, true]) await no("person", pp({ money }), "💰 haan (1) ya na (0) chunein");
  await no("person", pp({ senior: X }), "Banda khud apna senior nahi ho sakta");
  for (const senior of [GONE, NOBODY]) await no("person", pp({ senior }), "Senior team ka active banda hona chahiye");
  await no("person", pp({ senior: 7 }), "Senior sahi nahi");
  await no("person", { email: P1, name: "Asha Demo", senior: P2, money: 0 }, "Isse senior ka ghera ban jayega (A ka senior B, B ka A) — doosra senior chunein");
  await no("person", pp({ email: "not-an-email" }), "Galat request (email)");
  const ac = (o) => ({ email: P1, key: K.d, feat: "firstopen", mode: "view", ...o });
  for (const email of [GONE, NOBODY]) await no("access", ac({ email }), "Ye banda team me active nahi hai");
  for (const key of [K.a.toUpperCase(), "a1a1", 12, "../a1a1a1a1a1"]) await no("access", ac({ key }), "App ki key sahi nahi");
  await no("access", ac({ key: K.e }), "Is app ki team file nahi mili — agli build ke baad dobara try karein");
  for (const feat of ["revenue", "", undefined]) await no("access", ac({ feat }), "Ye feature team ke liye nahi hai");
  for (const mode of ["edit", "", undefined]) await no("access", ac({ mode }), "— / View / Review me se chunein");
  await no("access", ac({ email: P2, key: K.a, mode: "review" }), "ye app-feature pehle se Asha Demo ke paas hai");
  await no("remove", { email: NOBODY }, "Ye email team me nahi hai");
  assert.deepEqual(state(), before);
  // the edges that pass: 60 characters, a key whose file is there, the same review again
  assert.equal((await admin(t, "person", pp({ name: "a".repeat(60) }))).status, 200);
  assert.equal((await admin(t, "access", ac({ key: K.a, mode: "review" }))).status, 200);
});

test("tm_holder: a review grant racing another (both passed the read) gets the same answer, nothing written; 💰 (test-only registry copy with a money feature): a grant needs money 1, money 1 → 0 is refused while held, a money row with money 0 is never served", async () => {
  const t = await setupTeam();
  const real = t.db.batch.bind(t.db);
  t.db.batch = async (stmts) => {
    if (stmts.length === 2 && stmts[0]._sql.startsWith("INSERT INTO tm_access")) {
      t.db.batch = real;
      addRow(t, P1, K.d, "review");   // the other grant lands between this one's read and its write
    }
    return real(stmts);
  };
  const r = await admin(t, "access", { email: P2, key: K.d, feat: "firstopen", mode: "review" });
  assert.deepEqual([r.status, r.json.msg], [400, "ye app-feature pehle se Asha Demo ke paas hai"]);
  assert.equal(t.db.batch, real);
  assert.deepEqual(t.db.q("SELECT email, mode FROM tm_access WHERE app_key = ?", K.d), [{ email: P1, mode: "review" }]);
  // a Remove racing a grant: the person is no longer active when the write lands → no row is left behind
  t.db.batch = async (stmts) => {
    if (stmts.length === 2 && stmts[0]._sql.startsWith("INSERT INTO tm_access")) {
      t.db.batch = real;
      t.db.sqlite.prepare("UPDATE tm_people SET disabled = 1 WHERE email = ?").run(P2);
    }
    return real(stmts);
  };
  const gone = await admin(t, "access", { email: P2, key: K.b, feat: "firstopen", mode: "view" });
  assert.deepEqual([gone.status, gone.json.msg], [400, "Ye banda ab team me active nahi (ya uska 💰 band hai) — page dobara kholein"]);
  assert.deepEqual(t.db.q("SELECT count(*) AS n FROM tm_access WHERE email = ? AND app_key = ?", P2, K.b), [{ n: 0 }]);
  t.db.sqlite.prepare("UPDATE tm_people SET disabled = 0 WHERE email = ?").run(P2);
  assert.deepEqual(teamRows(t), []);
  const money = { id: "paisa", label: "Paisa demo", money: "💰", prefixes: ["paisa_x_"] };
  REG.team.push(money);
  try {
    t.assets.files[`/team/paisa_x_${K.a}.json.gz`] = gz({ mk: "MK_PAISA" });
    const x1 = await admin(t, "access", { email: P1, key: K.a, feat: "paisa", mode: "view" });
    assert.deepEqual([x1.status, x1.json.msg], [400, "Is bande ko paisa nahi dikhta — pehle 💰 haan karein"]);
    assert.deepEqual((await admin(t, "people")).json.feats, [{ id: "firstopen", label: "First open", money: null }, { id: "paisa", label: "Paisa demo", money: "💰" }]);
    assert.equal((await admin(t, "person", { email: P1, name: "Asha Demo", senior: null, money: 1 })).status, 200);
    assert.equal((await admin(t, "access", { email: P1, key: K.a, feat: "paisa", mode: "view" })).status, 200);
    assert.equal((await get(t, "p1", `/team/paisa_x_${K.a}.json.gz`)).status, 200);
    assert.deepEqual((await get(t, "p1", "/api/team/me")).json.apps.find((a) => a.key === K.a).feats, { firstopen: "review", paisa: "view" });
    const x2 = await admin(t, "person", { email: P1, name: "Asha Demo", senior: null, money: 0 });
    assert.deepEqual([x2.status, x2.json.msg], [400, "Is bande ke paas 💰/💸 wala access hai — pehle wo hatayein, phir 💰 band karein"]);
    assert.deepEqual(t.db.q("SELECT money FROM tm_people WHERE email = ?", P1), [{ money: 1 }]);
    assert.equal(teamRows(t).filter((x) => x.action === "team_set").length, 1, "only the 0 → 1 change");
    t.db.sqlite.prepare("UPDATE tm_people SET money = 0 WHERE email = ?").run(P1);   // behind the API's back
    assert.equal((await get(t, "p1", `/team/paisa_x_${K.a}.json.gz`)).status, 404);
    assert.deepEqual((await get(t, "p1", "/api/team/me")).json.apps.find((a) => a.key === K.a).feats, { firstopen: "review" });
  } finally {
    REG.team.splice(REG.team.indexOf(money), 1);
  }
});

test("👥 Team API is the owner's, on the owner host only: staff, a team person, a partner, an unknown or removed login 403; a partner host 404 (the owner too); unknown name 404, wrong method 405 + Allow; POSTs through readJsonBody (JSON only 415, same Origin 403, ≤ 8 KiB 413)", async () => {
  const t = await setupTeam();
  for (const who of ["staff", "p1", "partner", "nobody", "gone"]) {
    for (const [m, n] of [["GET", "people"], ["POST", "person"], ["POST", "access"], ["POST", "remove"], ["POST", "sync"]]) {
      const r = await t.call(m, "/api/team/admin/" + n, { token: t.tokens[who], body: m === "POST" ? { email: P2 } : undefined });
      assert.equal(r.status, 403, who + " " + n);
    }
  }
  const oc = await partnerCookie(t.env, { email: OWNER, tenant: "alpha" });
  assert.equal((await t.call("GET", "/api/team/admin/people", { base: HOST.alpha, token: null, cookie: oc })).status, 404);
  assert.equal((await admin(t, "nope")).status, 404);
  assert.equal((await admin(t, "people/x")).status, 404);
  const w1 = await t.call("POST", "/api/team/admin/people", { token: t.tokens.owner, body: {} });
  assert.deepEqual([w1.status, w1.headers.get("Allow")], [405, "GET"]);
  const w2 = await t.call("GET", "/api/team/admin/person", { token: t.tokens.owner });
  assert.deepEqual([w2.status, w2.headers.get("Allow")], [405, "POST"]);
  const body = { email: "x-new@example.test", name: "X Demo", senior: null, money: 0 };
  assert.equal((await admin(t, "person", body, { ct: "text/plain" })).status, 415);
  assert.equal((await admin(t, "person", body, { origin: "https://evil.example.test" })).status, 403);
  assert.equal((await admin(t, "person", body, { origin: null })).status, 403);
  assert.equal((await admin(t, "person", { ...body, pad: "x".repeat(9000) })).status, 413);
  assert.equal((await admin(t, "person", "[1]", { raw: true })).status, 400);
  assert.deepEqual(t.db.q("SELECT count(*) AS n FROM tm_people WHERE email = ?", body.email), [{ n: 0 }]);
  assert.deepEqual(teamRows(t).filter((x) => x.actor === OWNER), []);
});

test("POST /api/admin/users refuses an active team person's email (one email, one place); a removed one may become a user", async () => {
  const t = await setupTeam();
  const r = await t.call("POST", "/api/admin/users", { token: t.tokens.owner, body: { email: P1, role: "staff", tenants: ["alpha"] } });
  assert.deepEqual([r.status, r.json.field, r.json.msg], [400, "email", "Ye email 👥 Team me hai — pehle wahan se hatayein"]);
  assert.deepEqual(t.db.q("SELECT count(*) AS n FROM users WHERE email = ?", P1), [{ n: 0 }]);
  const g = await t.call("POST", "/api/admin/users", { token: t.tokens.owner, body: { email: GONE, role: "staff", tenants: ["alpha"] } });
  assert.equal(g.status, 200, g.text);
  const back = await admin(t, "person", { email: GONE, name: "Old Demo", senior: null, money: 0 });
  assert.deepEqual([back.status, back.json.msg], [400, "Ye email owner / partner / staff ka hai — team me nahi jud sakta"]);
});

// ── the team policy sync (access.js) ───────────────────────────────────────────────────────────

/** The owner's hand-made pair (R1) in the fake Cloudflare: the owner host's app with its own login policy + the team policy. */
function teamPair(cf, pol = {}, app = {}) {
  const own = cf.policy({ name: "owner login", include: [{ email: { email: OWNER } }] });
  const p = cf.policy({ name: TEAM_NAME, include: [{ email: { email: OWNER } }], ...pol });
  const a = cf.put({ name: "owner dashboard", domain: OWNER_HOST, destinations: [{ type: "public", uri: OWNER_HOST }],
    policies: [{ id: own.id, precedence: 1 }, { id: p.id, precedence: 2 }], ...app });
  return { pol: p, app: a, own };
}

test("team policy sync: no TEAM_POLICY_ID → off, no token → manual (no Cloudflare call); else read the policy and every app, then PUT only that policy with the owners + active team people; every write syncs; 🔄 is audited", async (tc) => {
  const t = await setupTeam({ env: ACC });
  const cf = mockAccess(tc);
  let r = await admin(t, "sync", {});
  assert.deepEqual([r.status, r.json.sync], [200, { state: "off", msg: "Team login band hai (Cloudflare policy nahi juda)" }]);
  const pair = teamPair(cf);
  t.env.TEAM_POLICY_ID = pair.pol.id;
  delete t.env.CF_ACCESS_TOKEN;
  r = await admin(t, "sync", {});
  assert.deepEqual(r.json.sync, { state: "manual", msg: "Team login list update nahi hoti — Worker me Cloudflare Access ka token nahi hai" });
  assert.deepEqual(cf.calls, []);
  t.env.CF_ACCESS_TOKEN = ACC.CF_ACCESS_TOKEN;
  assert.deepEqual((await admin(t, "people")).json.sync, { state: "error", msg: "Team login list abhi Cloudflare ko nahi bheji — 🔄 dabao" });
  r = await admin(t, "sync", {});
  assert.deepEqual(r.json.sync, { state: "ok", at: syncRow(t).at });
  assert.deepEqual(syncRow(t), { at: r.json.sync.at, state: "ok" });
  assert.deepEqual(cf.calls.map(said), ["GET policies/" + pair.pol.id, "GET apps", "PUT policies/" + pair.pol.id]);
  for (const c of cf.calls) assert.equal(c.auth, "Bearer " + ACC.CF_ACCESS_TOKEN);
  const listOf = (c) => c.body.include.map((x) => x.email.email);
  assert.deepEqual(cf.writes()[0].body, { name: TEAM_NAME, decision: "allow", include: [P1, OWNER, P2].map((email) => ({ email: { email } })) });
  assert.deepEqual(cf.pols.get(pair.own.id).include, [{ email: { email: OWNER } }], "the owner's own policy is never touched");
  cf.calls.length = 0;
  assert.equal((await admin(t, "person", { email: "neha@example.test", name: "Neha Demo", senior: null, money: 0 })).status, 200);
  assert.equal((await admin(t, "access", { email: "neha@example.test", key: K.d, feat: "firstopen", mode: "view" })).status, 200);
  assert.equal((await admin(t, "remove", { email: P2 })).status, 200);
  assert.deepEqual(cf.writes().map(listOf), [[P1, "neha@example.test", OWNER, P2], [P1, "neha@example.test", OWNER, P2], [P1, "neha@example.test", OWNER]]);
  assert.deepEqual(t.db.q("SELECT actor, tenant_id, detail FROM audit_log WHERE action = 'team_access_sync' ORDER BY id"),
    ["off", "manual", "ok"].map((result) => ({ actor: OWNER, tenant_id: null, detail: JSON.stringify({ result }) })));
});

test("team policy sync guard: a policy or app that is not exactly the owner's team pair is refused — nothing written to Cloudflare, the reason kept (team_sync) and shown in Hinglish, a fixed code logged (never the token, an email or an id)", async (tc) => {
  const t = await setupTeam({ env: ACC });
  let failing = () => 0;
  const cf = mockAccess(tc, { fail: (m, p) => failing(m, p) });
  const logs = [];
  tc.mock.method(console, "error", (...a) => void logs.push(a.join(" ")));
  tc.mock.method(console, "warn", (...a) => void logs.push(a.join(" ")));
  const MSGS = {
    guard_policy: "Team login ki Cloudflare policy hamari jaisi nahi mili (naam / Allow / reusable / sirf ek app) — chhua nahi, haath se dekho",
    guard_app: "Team login policy wala app sirf owner address ka nahi mila (ya ek se zyada app) — chhua nahi, haath se dekho",
    guard_host: "Owner address (OWNER_HOSTS) nahi mila — team login list nahi bheji",
  };
  const msgOf = (why) => MSGS[why] || `Cloudflare Access me team login list update nahi hui (${why}) — 🔄 dobara dabao`;
  const cases = [
    ["policy name", { pol: { name: "team login: other.example.test" } }, "guard_policy"],
    ["partner name", { pol: { name: "partner login: " + OWNER_HOST } }, "guard_policy"],
    ["not allow", { pol: { decision: "bypass" } }, "guard_policy"],
    ["not reusable", { pol: { reusable: false } }, "guard_policy"],
    ["two apps", { more: (p) => cf.put({ name: "x", domain: "alpha.example.test", policies: [{ id: p.id, precedence: 1 }] }) }, "guard_policy"],
    ["no app", { app: { policies: [] } }, "guard_policy"],
    ["other domain", { app: { domain: "alpha.example.test", self_hosted_domains: ["alpha.example.test"], destinations: [{ type: "public", uri: "alpha.example.test" }] } }, "guard_app"],
    ["extra hostname", { app: { self_hosted_domains: [OWNER_HOST, "alpha.example.test"] } }, "guard_app"],
    ["a path", { app: { destinations: [{ type: "public", uri: OWNER_HOST + "/team" }] } }, "guard_app"],
    ["a wildcard", { app: { destinations: [{ type: "public", uri: "*.example.test" }] } }, "guard_app"],
    ["upper case", { app: { domain: OWNER_HOST.toUpperCase(), self_hosted_domains: [OWNER_HOST] } }, "guard_app"],
    ["no real owner host", { env: { OWNER_HOSTS: "localhost" } }, "guard_host"],
    ["a bad id", { id: "../apps/x" }, "guard_policy"],
    ["policy read fails", { fail: (m, p) => (m === "GET" && p.startsWith("policies/") ? 500 : 0) }, "read:http_500:1000"],
    ["apps read fails", { fail: (m, p) => (p === "apps" ? 503 : 0) }, "apps:http_503:1000"],
    ["the PUT fails", { fail: (m) => (m === "PUT" ? 500 : 0) }, "sync:http_500:1000"],
  ];
  for (const [label, c, why] of cases) {
    cf.apps.clear();
    cf.pols.clear();
    cf.calls.length = 0;
    logs.length = 0;
    const pair = teamPair(cf, c.pol, c.app);
    if (c.more) c.more(pair.pol);
    const was = JSON.stringify([...cf.pols.values()]);
    t.env.TEAM_POLICY_ID = c.id || pair.pol.id;
    const env0 = { ...t.env };
    Object.assign(t.env, c.env || {});
    failing = c.fail || (() => 0);
    const r = await admin(t, "sync", {});
    Object.assign(t.env, env0);
    assert.equal(r.status, 200, label);
    assert.deepEqual(cf.writes().filter((x) => !c.fail || x.method !== "PUT"), [], label);
    assert.equal(JSON.stringify([...cf.pols.values()]), was, label);
    assert.deepEqual(syncRow(t), { at: syncRow(t).at, state: "error", why }, label);
    assert.deepEqual(r.json.sync, { state: "error", msg: msgOf(why), at: syncRow(t).at }, label);
    assert.deepEqual(logs, ["access: team " + why], label);
    for (const x of [ACC.CF_ACCESS_TOKEN, "@", pair.pol.id, pair.app.id]) assert.equal(logs.join("\n").includes(x), false, label + ": " + x);
    if (c.id) assert.deepEqual(cf.calls, [], label + ": no Cloudflare call");
  }
});

test("[C-T1] a configured team login (TEAM_POLICY_ID) with a missing or mistyped OWNER_HOSTS refuses every request (500), never legacy", async () => {
  // Access lets the team's emails in at the edge: legacy mode would serve them the whole owner site (review NIT 2)
  for (const hosts of [undefined, "", "OWNER_HOSTS", "https://owner.example.test"]) {
    const t = await setup({ files: teamSite(), env: { TEAM_POLICY_ID: "a".repeat(32), ...(hosts === undefined ? {} : { OWNER_HOSTS: hosts }) } });
    for (const p of ["/", "/index.html", "/team/", "/api/team/me", "/api/me", "/dashboard.json.gz"]) {
      const r = await t.call("GET", p, { token: t.tokens.team });
      assert.deepEqual([r.status, r.json && r.json.error], [500, "misconfigured"], String(hosts) + " " + p);
    }
  }
  // without it (and no partner sign-in), an unedited config stays legacy as before
  const t = await setup({ files: teamSite() });
  assert.equal((await t.call("GET", "/api/me", { token: t.tokens.team })).status, 200);
});
