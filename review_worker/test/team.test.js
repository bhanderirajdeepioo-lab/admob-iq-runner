// D35 (T1) + D35b: the team login on the owner host (team.js + teamauth.js). A team person (D1 tm_people, never a users row)
// logs in at /team/ with a login ID + a password the 👥 Team page made (PBKDF2 hash, a session cookie kept
// as a hash, tries locked for 15 minutes, the office network) and gets only /team/ (the page code), the First open team files
// of their own tm_access rows and GET /team/api/me; the owner's 👥 Team API (/api/team/admin/*) stays behind Access. node --test.
// Synthetic only: invented login IDs and names, example.test emails, fake 12-hex keys, documentation networks (RFC 5737 / 3849),
// markers MK_… (rootsSite: MK_ALPHA_ root files, MK_BETA_ beta's tree, MK_CODE the page code; here MK_TEAM_ / MK_FO_ the team build).
import test from "node:test";
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { gzipSync } from "node:zlib";
import { setup, setupRoots, rootsSite, seedUser, partnerCookie, OWNER, HOST, K, SEEN } from "./harness.js";
import { signJwt, claims } from "./jwt.js";
import { REG } from "../src/sections.js";
import { hashPassword } from "../src/teamauth.js";

const P1 = "asha", P2 = "ravi", GONE = "old-member";   // login IDs
const STAFF = "staff-t@example.test", PARTNER = "partner-t@example.test", NOBODY = "nobody@example.test";
const NAMES = { [K.a]: "Zeta Demo Photo", [K.b]: "Alpha Demo Notes", [K.c]: "Mid Demo Clock", [K.d]: "Other Demo Cam" };
const TD = { [K.a]: ["2026-12-16", "Asia/Kolkata"], [K.b]: ["2026-12-15", "America/Los_Angeles"], [K.c]: ["2026-12-14", "Asia/Kolkata"], [K.d]: ["2026-12-16", "Asia/Kolkata"] };
const BUILT = "2026-12-17T03:30:00Z";
const HTML = "text/html,application/xhtml+xml";
const FO_FILES = (k) => [`/team/firstopen_cc_${k}.json.gz`, `/team/firstopen_ads_${k}.json.gz`];
const PW = "test-pass-23";                                 // every test person's password (one PBKDF2 hash, made once)
const HASH = await hashPassword(PW);
const PASS_RE = /^[a-hjkmnp-z2-9]{10}$/;                   // a password the website makes (no i, l, o, 0, 1)
const ID_MSG = "User id: 3–24 akshar, pehla akshar a–z, phir a–z 0–9 . _ - (admin, test jaise naam nahi)";

const gz = (v) => gzipSync(JSON.stringify(v));
const sha = (s) => createHash("sha256").update(s).digest("hex");
const iso = (ms) => new Date(ms).toISOString();
const DAY = 864e5;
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
  "INSERT INTO tm_people (email, name, senior, money, disabled, created_at, created_by, pass_hash) VALUES (?,?,?,?,?,?,?,?)")
  .run(email, name, senior, money, disabled, "2026-12-01T00:00:00Z", OWNER, HASH);
const addRow = (t, email, key, mode, feat = "firstopen", name = NAMES[key] || null) => t.db.sqlite.prepare(
  "INSERT INTO tm_access (email, app_key, feat, mode, name, set_by, set_at) VALUES (?,?,?,?,?,?,?)")
  .run(email, key, feat, mode, name, OWNER, "2026-12-01T00:00:00Z");
/** A session row as a login makes it (or with its times moved: created / renewed / expires) → its Cookie header. */
function sessionFor(t, email, o = {}) {
  const tok = randomBytes(32).toString("base64url"), now = Date.now();
  t.db.sqlite.prepare("INSERT INTO tm_sessions (token_hash, email, created_at, expires_at, renewed_at) VALUES (?,?,?,?,?)")
    .run(sha(tok), email, o.created || iso(now), o.expires || iso(now + 30 * DAY), o.renewed || iso(now));
  return "__Host-tm=" + tok;
}

/**
 * setupRoots() on the team site; STAFF (staff of alpha) and PARTNER (partner_admin of alpha) are users rows; unless
 * people: false, the team: P1 (review K.a, view K.b), P2 (junior of P1: review K.c, view K.a), GONE (removed), each with
 * the password PW; t.cookies.<p1|p2|gone>: a session each (GONE's left over); t.tokens.<staff|partner|nobody>: Access logins.
 */
async function setupTeam(o = {}) {
  const t = await setupRoots({ files: teamSite(), ...o });
  await seedUser(t.db, { email: STAFF, role: "staff", tenants: ["alpha"] });
  await seedUser(t.db, { email: PARTNER, role: "partner_admin", tenants: ["alpha"] });
  t.cookies = {};
  if (o.people !== false) {
    addPerson(t, P1, "Asha Demo");
    addPerson(t, P2, "Ravi Demo", { senior: P1 });
    addPerson(t, GONE, "Old Demo", { disabled: 1 });
    addRow(t, P1, K.a, "review");
    addRow(t, P1, K.b, "view");
    addRow(t, P2, K.c, "review");
    addRow(t, P2, K.a, "view");
    for (const [k, id] of Object.entries({ p1: P1, p2: P2, gone: GONE })) t.cookies[k] = sessionFor(t, id);
  }
  for (const [k, e] of Object.entries({ staff: STAFF, partner: PARTNER, nobody: NOBODY })) t.tokens[k] = await signJwt(t.key, claims(e));
  return t;
}

const TEAM_WHO = new Set(["p1", "p2", "gone"]);
/** The request options of a login: a team person = their cookie only (no Access login), null = nobody, else an Access login. */
const as = (t, who) => (who === null ? { token: null } : TEAM_WHO.has(who) ? { token: null, cookie: t.cookies[who] } : { token: t.tokens[who] });
const get = (t, who, path, o = {}) => t.call("GET", path, { ...as(t, who), ...o });
const login = (t, id, password, o = {}) => t.call("POST", "/team/api/login", { token: null, body: { id, password }, ...o });
const cookieOf = (r) => (r.headers.get("Set-Cookie") || "").split(";")[0];
const net = (ip) => ({ headers: { "CF-Connecting-IP": ip } });
const admin = (t, name, body, o = {}) => t.call(body === undefined ? "GET" : "POST", "/api/team/admin/" + name, { token: t.tokens.owner, body, ...o });
const teamRows = (t) => t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log WHERE action LIKE 'team%' ORDER BY id");
const mk = (text) => (text.match(/MK_[A-Za-z0-9_]+/g) || []);
const isLoginForm = (r) => r.status === 200 && /<form id="f" novalidate><label>User id<input id="uid"/.test(r.text) && mk(r.text).length === 0;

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
  ["GET", "/api"], ["GET", "/api/x"], ["GET", "/api/team"], ["GET", "/api/team/me"], ["GET", "/api/team/admin/people"], ["POST", "/api/team/admin/person"],
];

// ── the person's files ───────────────────────────────────────────────────────────────────

test("[C-T3] a team person gets the First open files of their own apps only: assigned K 200 (cc + ads, view too, HEAD; private no-store, no cookie); unassigned, another person's, a missing and another feature's K 404; access removed → the next request 404", async () => {
  const t = await setupTeam();
  for (const f of [...FO_FILES(K.a), ...FO_FILES(K.b)]) {
    const r = await t.raw("GET", f, as(t, "p1"));
    assert.equal(r.status, 200, f);
    assert.deepEqual(Buffer.from(r.bytes), Buffer.from(t.assets.files[f]), f);
    assert.equal(r.headers.get("Cache-Control"), "private, no-store");
    assert.equal(r.headers.get("Set-Cookie"), null);
    assert.equal((await t.raw("HEAD", f, as(t, "p1"))).status, 200, f);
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

test("[C-T2] GET /team/api/me and /team/firstopen.json.gz hold only the person's own apps: exact bodies (by name; fo.v = sha1 of the keys + file bytes; built_at; newest td + tz), no other login, key, name or marker", async (tc) => {
  const t = await setupTeam();
  tc.mock.method(console, "error", () => {});
  const fo = (k) => t.assets.files[`/team/fo_${k}.json.gz`];
  /** fo.v of [key, its file bytes (none: no usable file)] pairs, in key order. */
  const vOf = (...pairs) => {
    const h = createHash("sha1");
    for (const [k, bytes] of pairs) h.update(k + "\n").update(bytes || Buffer.alloc(0));
    return h.digest("hex").slice(0, 12);
  };
  const me = await get(t, "p1", "/team/api/me");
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
    for (const x of [K.c, K.d, K.e, NAMES[K.c], NAMES[K.d], "Demo Acct 2", "Demo Acct 3", P2, "Ravi Demo", GONE, OWNER, STAFF, PARTNER, "pub-", "pbkdf2"]) {
      assert.equal(text.includes(x), false, x);
    }
    assert.deepEqual(mk(text).filter((m) => !m.endsWith(K.a) && !m.endsWith(K.b)), []);
  }
  // the junior: an active senior (a bool, never the senior's login ID), no juniors, own apps only
  const me2 = await get(t, "p2", "/team/api/me");
  assert.deepEqual([me2.json.senior, me2.json.juniors, me2.json.apps.map((a) => a.key), me2.json.td], [true, 0, [K.c, K.a], "2026-12-16"]);
  assert.equal(me2.text.includes(P1), false);
  // a row whose app has no team file (or a file of another key): the identity kept at grant + nodata; never in the composed file
  addRow(t, P1, K.e, "view", "firstopen", "Kept Demo Name");
  t.assets.files[`/team/fo_${K.b}.json.gz`] = gz({ ...foOf(K.d), key: K.b });   // mislabelled: K.d's app inside K.b's file
  addRow(t, P1, K.d, "view", "old_feature");                                     // a feature no longer in the registry
  const me3 = await get(t, "p1", "/team/api/me");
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
  const me4 = await get(t, "p2", "/team/api/me");
  assert.deepEqual([me4.json.senior, me4.json.built_at], [false, null]);
});

// ── who gets in (C-T1, C-T4, C-T5, C-T7) ───────────────────────────────────────────────────

test("[C-T1] default deny: a team login (its session cookie, no Access login) gets nothing outside /team/ — root files, dashboard, sec/*, tree files, /sw.js, every API (401, never a marker) — and under /team/ nothing but the page code, its own files and me (404)", async () => {
  const t = await setupTeam();
  const own = new Set([...FO_FILES(K.a), ...FO_FILES(K.b)]);
  const out = [...Object.keys(t.assets.files).filter((p) => !p.startsWith("/team/")), "/sw.js", "/t/beta", "/t/beta/", "/t/all/", "/dashboard.json.gz?team=1"];
  assert.ok(out.length > 40 && out.some((p) => p.startsWith("/sec/")) && out.some((p) => p.startsWith("/t/beta/")) && out.includes("/dashboard.json.gz"));
  for (const p of out) {
    for (const accept of [undefined, HTML]) {
      const r = await get(t, "p1", p, { accept });
      assert.equal(r.status, 401, `${p} ${r.status}`);
      assert.deepEqual(mk(r.text), [], p);
    }
  }
  const inTeam = [...Object.keys(t.assets.files).filter((p) => p.startsWith("/team/") && !own.has(p)), "/team/sw.js", "/team/x.html", "/team/dashboard.json.gz",
    "/team/_accounts.json", "/team/sec/_core.json.gz", "/team/t/beta/x", "/team/review/index.json", "/team/firstopen", "/team/api/", "/team/api/x", "/team/api/admin/people"];
  assert.ok(inTeam.includes(`/team/fo_${K.a}.json.gz`) && inTeam.includes("/team/build.json"));
  for (const p of inTeam) {
    const r = await get(t, "p1", p);
    assert.equal(r.status, 404, p);
    assert.deepEqual(mk(r.text), [], p);
  }
  for (const [m, p] of APIS) {
    const r = await t.call(m, p, { ...as(t, "p1"), body: m === "POST" ? {} : undefined });
    // the runner API answers only GitHub's OIDC tokens (401 / 415 there); an unknown API path is 404 for everyone; every other
    // API needs the owner host's Access login
    assert.ok(p.startsWith("/api/runner/") ? r.status >= 400 && r.status < 500 : r.status === (p === "/api/x" ? 404 : 401), `${m} ${p} ${r.status}`);
    assert.deepEqual(mk(r.text), [], p);
  }
});

test("[C-T1] without a team session (no login, the owner, staff, a partner, an unknown login): /team/ is the login form only — no app code, its own CSP with a new nonce, no-store, no frames — /team → 301 /team/, every other /team/ path 401 (login: true); nothing logged", async () => {
  const t = await setupTeam();
  const files = [...Object.keys(t.assets.files).filter((p) => p.startsWith("/team/")), "/team/firstopen.json.gz", "/team/api/me", "/team/manifest.webmanifest", "/team/x"];
  const nonces = new Set();
  for (const who of [null, "owner", "staff", "partner", "nobody"]) {
    for (const p of ["/team/", "/team/index.html"]) {
      const r = await get(t, who, p, { accept: HTML });
      assert.ok(isLoginForm(r), `${who} ${p} ${r.status}`);
      assert.deepEqual([r.headers.get("Cache-Control"), r.headers.get("X-Frame-Options"), r.headers.get("Set-Cookie")], ["no-store", "DENY", null]);
      const csp = r.headers.get("Content-Security-Policy"), nonce = csp.match(/script-src 'nonce-([A-Za-z0-9_-]{24})'/)[1];
      assert.ok(r.text.includes(`<script nonce="${nonce}">`) && !/unsafe|\*/.test(csp) && /frame-ancestors 'none'/.test(csp) && /default-src 'none'/.test(csp), csp);
      assert.equal(/<script(?! nonce=)|src=|href=/.test(r.text), false, "no other script, no outside file");
      nonces.add(nonce);
      assert.equal((await t.call("HEAD", p, { ...as(t, who), accept: HTML })).status, 200);
    }
    for (const p of files) {
      const r = await get(t, who, p);
      assert.deepEqual([r.status, r.json && r.json.login], [401, true], who + " " + p);
      assert.deepEqual(mk(r.text), [], p);
    }
    const r = await get(t, who, "/team", { accept: HTML });
    assert.deepEqual([r.status, r.headers.get("Location"), r.headers.get("Cache-Control")], [301, "/team/", "no-store"]);
  }
  assert.equal(nonces.size, 10, "a new nonce on every load");
  assert.deepEqual(teamRows(t), []);
});

test("[C-T1] legacy mode (no OWNER_HOSTS) never serves a byte under /team, however spelled (the edge lets /team through without Access): 404 with any login or none", async () => {
  const t = await setup({ files: teamSite() });
  const f = `firstopen_cc_${K.a}.json.gz`;
  for (const p of ["/team", "/team/", "/team/index.html", "/team/" + f, "/team/build.json", `/team/fo_${K.a}.json.gz`, "/TEAM/" + f, "/Team/", "/%74eam/" + f,
    "/team%2f" + f, "//team/" + f, "/team/api/me", "/team/api/login", "/tEaM"]) {
    for (const token of [t.tokens.team, t.tokens.owner, null]) {
      const r = await t.call("GET", p, { token });
      assert.equal(r.status, 404, p);
      assert.deepEqual(mk(r.text), [], p);
    }
  }
  assert.equal((await login(t, P1, PW)).status, 404);
  assert.equal((await t.call("GET", "/api/me", { token: t.tokens.team })).status, 200, "the rest stays as before");
});

test("[C-T4] a new password or a Remove ends the person's logins at once (the next request 401, the page the login form): the old password no longer logs in, the new one does; each one batch; team_login / team_password / team_remove rows say who and when", async () => {
  const t = await setupTeam();
  const t0 = new Date().toISOString();
  const l1 = await login(t, P1, PW);
  assert.equal(l1.status, 200, l1.text);
  const c1 = cookieOf(l1);
  assert.equal((await t.call("GET", "/team/api/me", { token: null, cookie: c1 })).status, 200);
  const batches = [];
  const real = t.db.batch.bind(t.db);
  t.db.batch = (stmts) => (batches.push(stmts.map((s) => s._sql)), real(stmts));
  const np = await admin(t, "password", { email: P1 });
  assert.equal(np.status, 200, np.text);
  assert.match(np.json.password, PASS_RE);
  const b1 = batches.find((b) => b.some((s) => s.startsWith("UPDATE tm_people SET pass_hash")));
  assert.ok(b1.some((s) => s.startsWith("DELETE FROM tm_sessions WHERE email")) && b1.some((s) => s.startsWith("INSERT INTO audit_log")), "one batch");
  const dead = async (cookie, why) => {
    const me = await t.call("GET", "/team/api/me", { token: null, cookie });
    assert.deepEqual([me.status, me.json.login], [401, true], why);
    for (const p of [...FO_FILES(K.a), "/team/firstopen.json.gz"]) assert.equal((await t.call("GET", p, { token: null, cookie })).status, 401, why + " " + p);
    assert.ok(isLoginForm(await t.call("GET", "/team/", { token: null, cookie, accept: HTML })), why);
  };
  await dead(c1, "new password: the login made with the old one");
  await dead(t.cookies.p1, "new password: every other login of the person");
  assert.equal((await get(t, "p2", "/team/api/me")).status, 200, "another person's login stays");
  assert.equal((await login(t, P1, PW)).status, 401);
  const l2 = await login(t, P1, np.json.password);
  assert.equal(l2.status, 200);
  batches.length = 0;
  const r = await admin(t, "remove", { email: P1 });
  assert.equal(r.status, 200, r.text);
  const b2 = batches.find((b) => b.some((s) => s.startsWith("UPDATE tm_people SET disabled = 1")));
  assert.ok(["DELETE FROM tm_access", "DELETE FROM tm_sessions", "INSERT INTO audit_log"].every((x) => b2.some((s) => s.startsWith(x))), "one batch");
  t.db.batch = real;
  assert.deepEqual(r.json.people.find((p) => p.email === P1).access, []);
  await dead(cookieOf(l2), "removed");
  assert.equal((await login(t, P1, np.json.password)).status, 401);
  assert.deepEqual(t.db.q("SELECT disabled FROM tm_people WHERE email = ?", P1), [{ disabled: 1 }]);
  assert.deepEqual(t.db.q("SELECT (SELECT count(*) FROM tm_access WHERE email = ?1) AS rows, (SELECT count(*) FROM tm_sessions WHERE email = ?1) AS logins", P1), [{ rows: 0, logins: 0 }]);
  const rows = t.db.q("SELECT at, actor, tenant_id, action, detail FROM audit_log WHERE action LIKE 'team%' ORDER BY id");
  assert.deepEqual(rows.map(({ at, ...x }) => x), [
    { actor: P1, tenant_id: null, action: "team_login", detail: "team" },
    { actor: OWNER, tenant_id: null, action: "team_password", detail: JSON.stringify({ email: P1 }) },
    { actor: P1, tenant_id: null, action: "team_login", detail: "team" },
    { actor: OWNER, tenant_id: null, action: "team_remove", detail: JSON.stringify({ email: P1, rows: [{ key: K.a, feat: "firstopen", mode: "review" }, { key: K.b, feat: "firstopen", mode: "view" }] }) },
  ]);
  for (const x of rows) assert.ok(x.at >= t0 && x.at <= new Date().toISOString(), x.at);
});

test("[C-T5] a wrong, forged or ended session → 401 (the page: the login form): unknown or malformed token, another cookie name, 30 days unused, past the 90 days, a removed person's; a login is renewed (the same token, 30 days, at most once a day, never past the 90 days)", async () => {
  const t = await setupTeam();
  const now = Date.now();
  const bad = {
    unknown: "__Host-tm=" + randomBytes(32).toString("base64url"),
    malformed: "__Host-tm=" + "x".repeat(10),
    other_name: t.cookies.p1.replace("__Host-tm=", "tm="),
    unused: sessionFor(t, P1, { created: iso(now - 31 * DAY), renewed: iso(now - 31 * DAY), expires: iso(now - 1000) }),
    old: sessionFor(t, P1, { created: iso(now - 91 * DAY), renewed: iso(now - DAY / 2), expires: iso(now + 10 * DAY) }),
    removed: t.cookies.gone,
  };
  for (const [k, cookie] of Object.entries(bad)) {
    const me = await t.call("GET", "/team/api/me", { token: null, cookie });
    assert.deepEqual([me.status, me.json.login], [401, true], k);
    assert.equal((await t.call("GET", FO_FILES(K.a)[0], { token: null, cookie })).status, 401, k);
    assert.ok(isLoginForm(await t.call("GET", "/team/", { token: null, cookie, accept: HTML })), k);
  }
  // renewed: 30 more days with the same token, the cookie too, then not again that day
  const c = sessionFor(t, P1, { created: iso(now - 10 * DAY), renewed: iso(now - 2 * DAY), expires: iso(now + 28 * DAY) });
  const r1 = await t.call("GET", "/team/api/me", { token: null, cookie: c });
  assert.deepEqual([r1.status, r1.headers.get("Set-Cookie")], [200, `${c}; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax`]);
  const [row] = t.db.q("SELECT expires_at, renewed_at FROM tm_sessions WHERE token_hash = ?", sha(c.slice(10)));
  assert.ok(Date.parse(row.expires_at) > now + 29.9 * DAY && Date.parse(row.renewed_at) >= now, JSON.stringify(row));
  const r2 = await t.raw("GET", FO_FILES(K.a)[0], { token: null, cookie: c });
  assert.deepEqual([r2.status, r2.headers.get("Set-Cookie")], [200, null], "once a day");
  // the page load (the usual first request of a day) carries it too; near the 90-day end only up to it
  const c2 = sessionFor(t, P1, { created: iso(now - 89.5 * DAY), renewed: iso(now - 2 * DAY), expires: iso(now + 5 * DAY) });
  const r3 = await t.raw("GET", "/team/", { token: null, cookie: c2, accept: HTML });
  assert.equal(r3.status, 200);
  const age = +r3.headers.get("Set-Cookie").match(/^__Host-tm=[A-Za-z0-9_-]{43}; Path=\/; Max-Age=(\d+); HttpOnly; Secure; SameSite=Lax$/)[1];
  assert.ok(age > 43000 && age <= 43200, String(age));
});

test("[C-T5] POST /team/api/login: the right ID + password → a session cookie (__Host-, HttpOnly, Secure, SameSite=Lax, 30 days; D1 keeps only its SHA-256; this browser's earlier login ends) + {ok, name}; a wrong password, an unknown, removed or malformed ID → the same 401; 10 wrong tries for one ID from one network (an IPv6 /64 is one) → 15 minutes locked, the right password too (the last 3 say how many are left), another network still logs in, a good login starts the count again; 100 for one ID or 50 from one network lock too; the password is a PBKDF2 hash only, in no answer or log", async (tc) => {
  const logs = [];
  for (const k of ["log", "warn", "error", "info"]) tc.mock.method(console, k, (...a) => logs.push(a.join(" ")));
  const t = await setupTeam();
  const seen0 = SEEN.length;
  const ok = await login(t, " Asha ", PW, net("203.0.113.9"));
  assert.equal(ok.status, 200, ok.text);
  assert.deepEqual(ok.json, { ok: true, name: "Asha Demo" });
  assert.equal(ok.headers.get("Cache-Control"), "private, no-store");
  const sc = ok.headers.get("Set-Cookie");
  assert.match(sc, /^__Host-tm=[A-Za-z0-9_-]{43}; Path=\/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax$/);
  const tok = cookieOf(ok).slice(10);
  assert.deepEqual(t.db.q("SELECT email FROM tm_sessions WHERE token_hash = ?", sha(tok)), [{ email: P1 }]);
  assert.equal(JSON.stringify(t.db.q("SELECT * FROM tm_sessions")).includes(tok), false, "the token itself is never kept");
  const again = await login(t, P2, PW, { cookie: cookieOf(ok) });   // the same browser, now someone else
  assert.equal(again.status, 200);
  assert.deepEqual(t.db.q("SELECT count(*) AS n FROM tm_sessions WHERE token_hash = ?", sha(tok)), [{ n: 0 }]);
  const W = (r) => [r.status, r.json.error];
  for (const [id, pw] of [[P1, "wrong-pass"], ["nobody-here", PW], [GONE, PW], ["ab", PW], ["admin", PW], ["x@example.test", PW], [P1, ""], [P1, "x".repeat(201)], [7, PW], [P1, 7]]) {
    const r = await login(t, id, pw, net("198.51.100.77"));
    assert.deepEqual([...W(r), r.headers.get("Set-Cookie")], [401, "wrong", null], JSON.stringify([id, pw]));
  }
  // the person's own lock: 10 wrong tries for one ID from one network
  const H = net("192.0.2.10");
  for (let i = 1; i <= 10; i++) {
    const r = await login(t, P1, "wrong-" + i, H);
    assert.deepEqual([r.status, r.json.left], [401, i >= 7 ? 10 - i : undefined], "try " + i);
  }
  const locked = await login(t, P1, PW, H);
  assert.deepEqual([locked.status, locked.json, locked.headers.get("Set-Cookie")], [429, { error: "locked", minutes: 15 }, null]);
  assert.equal((await login(t, P1, PW, net("192.0.2.11"))).status, 200, "another network: still logs in");
  t.db.sqlite.prepare("UPDATE tm_fail SET first_at = ?, until = ? WHERE k = ?").run(iso(Date.now() - 16 * 60e3), iso(Date.now() - 60e3), "pair:asha|192.0.2.10");
  assert.equal((await login(t, P1, PW, H)).status, 200, "15 minutes later");
  for (let i = 1; i <= 10; i++) assert.equal((await login(t, P1, "wrong", H)).status, 401, "a good login starts the count again: " + i);
  assert.equal((await login(t, P1, PW, H)).status, 429);
  // an IPv6 /64 (one home or phone) is one network
  for (let i = 1; i <= 10; i++) assert.equal((await login(t, P2, "wrong", net(`2001:db8:1:2:aaaa::${i}`))).status, 401);
  assert.equal((await login(t, P2, PW, net("2001:db8:1:2:bbbb::9"))).status, 429);
  assert.equal((await login(t, P2, PW, net("2001:db8:1:3::9"))).status, 200);
  // the backstops: 100 tries for one ID from anywhere, 50 from one network for any ID
  t.db.sqlite.prepare("INSERT OR REPLACE INTO tm_fail (k, n, first_at, until) VALUES (?, 100, ?, NULL)").run("id:ravi", iso(Date.now()));
  assert.deepEqual(W(await login(t, P2, PW, net("192.0.2.30"))), [429, "locked"]);
  t.db.sqlite.prepare("INSERT OR REPLACE INTO tm_fail (k, n, first_at, until) VALUES (?, 50, ?, NULL)").run("ip:192.0.2.40", iso(Date.now()));
  assert.deepEqual(W(await login(t, P1, PW, net("192.0.2.40"))), [429, "locked"]);
  // the password: only its PBKDF2 hash in D1, never in an answer or a log line (the one answer that made a password shows it once)
  assert.match(t.db.q("SELECT pass_hash FROM tm_people WHERE email = ?", P1)[0].pass_hash, /^pbkdf2-sha256\$100000\$[A-Za-z0-9+/]{22}==\$[A-Za-z0-9+/]{43}=$/);
  const made = await admin(t, "password", { email: P2 });
  const answers = SEEN.slice(seen0).filter((x) => x !== made).map((x) => x.text).join("\n");
  for (const x of [PW, made.json.password, "pbkdf2", "pass_hash", HASH.split("$")[3]]) {
    assert.equal(answers.includes(x), false, x);
    assert.equal(logs.join("\n").includes(x), false, "log: " + x);
  }
  assert.equal(logs.join("\n").includes(P1), false, "no login ID in a log line");
});

test("[C-T7] office network: none saved → no lock; once one is saved, a login and every /team/ request from another network is 403 (the page: an office page, no app code) unless the owner allowed the person outside; IPv6 by /64; the owner's list of tries from outside (one row per network + person, at most once a minute, 30 days); remove → open again; a list that cannot be read = outside", async (tc) => {
  tc.mock.method(console, "error", () => {});
  const t = await setupTeam();
  const OFFICE = net("198.51.100.20"), HOME = net("203.0.113.9");
  assert.equal((await get(t, "p1", "/team/api/me", HOME)).status, 200, "none saved: no lock");
  let r = await admin(t, "office", { act: "add", net: "198.51.100.20", label: " Office <Wi-Fi> " }, OFFICE);
  assert.equal(r.status, 200, r.text);
  assert.deepEqual({ ...r.json.office, nets: r.json.office.nets.map((n) => ({ ...n, added_at: "T" })) },
    { on: true, here: "198.51.100.20", here_org: "", nets: [{ net: "198.51.100.20", label: "Office Wi-Fi", org: "", added_at: "T", added_by: OWNER }], tries: [] });
  assert.equal((await get(t, "p1", "/team/api/me", OFFICE)).status, 200);
  for (const p of ["/team/api/me", FO_FILES(K.a)[0], "/team/firstopen.json.gz", "/team/manifest.webmanifest"]) {
    const x = await get(t, "p1", p, HOME);
    assert.deepEqual([x.status, x.json && x.json.error], [403, "office"], p);
  }
  const page = await get(t, "p1", "/team/", { ...HOME, accept: HTML });
  assert.deepEqual([page.status, mk(page.text), /Team page sirf office network pe khulta hai/.test(page.text)], [403, [], true]);
  for (const pw of [PW, "wrong"]) {   // refused before the password is looked at: a wrong one gets the same answer
    const l = await login(t, P1, pw, HOME);
    assert.deepEqual([l.status, l.json.error, l.headers.get("Set-Cookie")], [403, "office", null]);
  }
  assert.equal((await login(t, P1, PW, OFFICE)).status, 200);
  // the newest first (two rows of one millisecond: by network, then who)
  const tries = async () => (await admin(t, "people")).json.office.tries.map(({ first_at, last_at, ...x }) => x).sort((a, b) => (a.who < b.who ? -1 : 1));
  assert.deepEqual(await tries(), [{ net: "203.0.113.9", who: P1, n: 1, org: "" }, { net: "203.0.113.9", who: "login: asha", n: 1, org: "" }]);
  t.db.sqlite.prepare("UPDATE tm_office_block SET last_at = ? WHERE who = ?").run(iso(Date.now() - 120e3), P1);
  await get(t, "p1", "/team/api/me", HOME);
  await get(t, "p1", "/team/api/me", HOME);
  assert.deepEqual(t.db.q("SELECT n FROM tm_office_block WHERE who = ?", P1), [{ n: 2 }], "at most once a minute");
  // one person allowed outside the office, then back to office only
  r = await admin(t, "office", { act: "free", email: P1, on: true });
  assert.equal(r.json.people.find((p) => p.email === P1).office_free, 1);
  assert.equal((await get(t, "p1", "/team/api/me", HOME)).status, 200);
  assert.equal((await login(t, P1, PW, HOME)).status, 200);
  assert.equal((await get(t, "p2", "/team/api/me", HOME)).status, 403, "only that person");
  assert.equal((await login(t, P2, PW, HOME)).status, 403);
  assert.equal((await admin(t, "office", { act: "free", email: P1, on: false })).status, 200);
  assert.equal((await get(t, "p1", "/team/api/me", HOME)).status, 403);
  // IPv6: a /64
  assert.equal((await admin(t, "office", { act: "add", net: "2001:db8:abcd:12::/64" })).status, 200);
  assert.equal((await get(t, "p1", "/team/api/me", net("2001:db8:abcd:12:ffff:0:0:1"))).status, 200, "the same /64");
  assert.equal((await get(t, "p1", "/team/api/me", net("2001:db8:abcd:13::1"))).status, 403, "another /64");
  // "Add as office" from the tries list: the network's company comes from the list, its rows leave it
  t.db.sqlite.prepare("UPDATE tm_office_block SET org = 'Demo ISP' WHERE net = ?").run("203.0.113.9");
  r = await admin(t, "office", { act: "add", net: "203.0.113.9", label: "" }, OFFICE);
  const added = r.json.office.nets.find((n) => n.net === "203.0.113.9");
  assert.deepEqual([added.label, added.org, r.json.office.tries.filter((x) => x.net === "203.0.113.9")], ["Office", "Demo ISP", []]);
  assert.equal((await get(t, "p2", "/team/api/me", HOME)).status, 200);
  for (const bad of ["", "x", "192.0.2", "192.0.2.4/8", "192.0.2.256", "192.0.2.04", "2001:db8::1", "2001:db8::/48", "2001:0db8:abcd:12::/64", "a".repeat(70), null, 7]) {
    const x = await admin(t, "office", { act: "add", net: bad });
    assert.deepEqual([x.status, x.json.field, x.json.msg], [400, "net", "Ye network sahi nahi"], String(bad));
  }
  assert.equal((await admin(t, "office", { act: "nope", net: "192.0.2.1" })).json.field, "act");
  for (const n of ["198.51.100.20", "2001:db8:abcd:12::/64", "203.0.113.9"]) assert.equal((await admin(t, "office", { act: "remove", net: n })).status, 200);
  r = await admin(t, "people");
  assert.deepEqual([r.json.office.on, r.json.office.nets], [false, []]);
  assert.equal((await get(t, "p2", "/team/api/me", net("192.0.2.99"))).status, 200, "none saved: open again");
  // a list that cannot be read: outside, even in the office
  assert.equal((await admin(t, "office", { act: "add", net: "198.51.100.20" })).status, 200);
  const prep = t.db.prepare.bind(t.db);
  t.db.prepare = (sql) => {
    if (sql === "SELECT net FROM tm_office_net") throw new Error("D1 down");
    return prep(sql);
  };
  try {
    assert.equal((await get(t, "p1", "/team/api/me", OFFICE)).status, 403);
    assert.equal((await login(t, P1, PW, OFFICE)).status, 403);
  } finally {
    t.db.prepare = prep;
  }
  // tries older than 30 days leave the list
  t.db.sqlite.prepare("UPDATE tm_office_block SET last_at = ?").run(iso(Date.now() - 31 * DAY));
  assert.deepEqual(await tries(), []);
  const office = teamRows(t).filter((x) => x.action === "team_office" || x.action === "team_free").map((x) => [x.actor, x.action, JSON.parse(x.detail)]);
  assert.deepEqual(office, [
    [OWNER, "team_office", { act: "add", net: "198.51.100.20", label: "Office Wi-Fi" }],
    [OWNER, "team_free", { email: P1, on: true }], [OWNER, "team_free", { email: P1, on: false }],
    [OWNER, "team_office", { act: "add", net: "2001:db8:abcd:12::/64", label: "Office" }],
    [OWNER, "team_office", { act: "add", net: "203.0.113.9", label: "Office" }],
    ...["198.51.100.20", "2001:db8:abcd:12::/64", "203.0.113.9"].map((n) => [OWNER, "team_office", { act: "remove", net: n }]),
    [OWNER, "team_office", { act: "add", net: "198.51.100.20", label: "Office" }],
  ]);
});

test("[C-T6] team rows change nothing for anyone else: the owner, staff, a partner (its host) and an unknown login get byte-identical answers with and without the team (/api/me, /, root, tree and code files); a partner host 404s every team path", async () => {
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
  const add = await admin(t, "person", { email: P1, name: "Asha Demo", senior: null, money: 0 });
  assert.equal(add.status, 200);
  assert.equal((await admin(t, "access", { email: P1, key: K.a, feat: "firstopen", mode: "review" })).status, 200);
  addPerson(t, GONE, "Old Demo", { disabled: 1 });
  const l = await login(t, P1, add.json.password);
  assert.equal(l.status, 200);
  assert.equal((await t.call("GET", "/team/api/me", { token: null, cookie: cookieOf(l) })).status, 200);
  assert.deepEqual(await snap(), before);
  const teamPaths = ["/team", "/team/", "/team/index.html", "/team/firstopen.json.gz", FO_FILES(K.a)[0], `/team/fo_${K.a}.json.gz`, "/team/build.json",
    "/team/manifest.webmanifest", "/team/api/me", "/team/api/login", "/api/team", "/api/team/me", "/api/team/admin/people"];
  for (const cookie of [...Object.values(ck), `${Object.values(ck)[0]}; ${cookieOf(l)}`]) {
    for (const p of teamPaths) {
      const r = await t.call("GET", p, { base: HOST.alpha, token: null, cookie, accept: HTML });
      assert.equal(r.status, 404, p);
      assert.deepEqual(mk(r.text), [], p);
    }
    for (const [p, body] of [["/api/team/admin/person", { email: "x-new", name: "X", senior: null, money: 0 }], ["/team/api/login", { id: P1, password: add.json.password }]]) {
      const w = await t.call("POST", p, { base: HOST.alpha, token: null, cookie, origin: HOST.alpha, body });
      assert.deepEqual([w.status, w.headers.get("Set-Cookie")], [404, null], p);
    }
  }
  assert.deepEqual(t.db.q("SELECT email FROM tm_people ORDER BY email"), [{ email: P1 }, { email: GONE }]);
});

test("one migration on a live database: the first request after the deploy (a cold isolate on a version 11 database: the schema check + migration 12 + the request) stays inside the D1 Free budget (50 statements) for every team request and /api/me", async () => {
  const t = await setupTeam();
  const v11 = () => {   // the live database before this deploy: no migration 12 objects, version 11
    for (const x of ["tm_sessions", "tm_fail", "tm_office_net", "tm_office_block"]) t.db.sqlite.exec(`DROP TABLE ${x}`);
    for (const c of ["pass_hash", "office_free"]) t.db.sqlite.exec(`ALTER TABLE tm_people DROP COLUMN ${c}`);
    t.db.sqlite.exec("UPDATE rv_meta SET v = '11' WHERE k = 'schema_version'");
  };
  const cost = async (fn) => {
    v11();
    t.resetCaches();
    const n0 = t.db.statements.length, r = await fn();
    assert.ok(r.status < 500, r.text);
    t.db.sqlite.exec("UPDATE tm_people SET pass_hash = ?1".replace("?1", `'${HASH}'`));   // migration 12 made no password: put one back
    return t.db.statements.length - n0;
  };
  const calls = {
    "GET /api/me": () => t.call("GET", "/api/me", { token: t.tokens.owner }),
    "GET people": () => admin(t, "people"),
    "POST person": () => admin(t, "person", { email: "neha", name: "Neha Demo", senior: P1, money: 0 }),
    "POST password": () => admin(t, "password", { email: P2 }),
    "POST office": () => admin(t, "office", { act: "add", net: "192.0.2.1" }),
    "login": () => login(t, P1, PW),
    "the page": () => t.call("GET", "/team/", { token: null, accept: HTML }),
  };
  for (const [name, fn] of Object.entries(calls)) {
    const n = await cost(fn);
    assert.ok(n <= 50, `${name} used ${n} D1 statements`);
    t.db.sqlite.exec("DELETE FROM tm_people WHERE email = 'neha'");
  }
});

// ── the page, the login row, paths ─────────────────────────────────────────────────────────

test("the team page code (with a session): /team/, /team/index.html = the root index.html, and the root copies of the manifest, robots and icons under /team/ (S7) — private no-cache, no cookie; HEAD works, other methods 404", async () => {
  const t = await setupTeam();
  const code = [["/team/", "/index.html"], ["/team/index.html", "/index.html"], ...["manifest.webmanifest", "robots.txt", "icon-180.png", "icon-192.png", "icon-512.png"].map((n) => ["/team/" + n, "/" + n])];
  for (const [p, root] of code) {
    const r = await t.raw("GET", p, { ...as(t, "p1"), accept: HTML });
    assert.equal(r.status, 200, p);
    assert.equal(Buffer.from(r.bytes).toString(), String(t.assets.files[root]), p);
    assert.deepEqual([r.headers.get("Cache-Control"), r.headers.get("Set-Cookie"), r.headers.get("X-Frame-Options")], ["private, no-cache", null, "DENY"], p);
    assert.equal((await t.raw("HEAD", p, as(t, "p1"))).status, 200, p);
  }
  for (const m of ["POST", "PUT", "DELETE"]) {
    for (const p of ["/team/", FO_FILES(K.a)[0], "/team/firstopen.json.gz"]) assert.equal((await t.call(m, p, as(t, "p1"))).status, 404, m + " " + p);
  }
  const l = await t.call("GET", "/team/api/login", { token: null });
  assert.deepEqual([l.status, l.headers.get("Allow")], [405, "POST"]);
});

test("one team_login row per password login (not per request; none for a refused try); logout ends this browser's login only (JSON + same Origin)", async () => {
  const t = await setupTeam();
  const l = await login(t, P1, PW);
  const c = cookieOf(l);
  for (let i = 0; i < 3; i++) assert.equal((await t.call("GET", "/team/api/me", { token: null, cookie: c })).status, 200);
  await login(t, P1, "wrong");
  await login(t, "nobody-x", PW);
  assert.deepEqual(teamRows(t), [{ actor: P1, tenant_id: null, action: "team_login", detail: "team" }]);
  assert.ok((await admin(t, "people")).json.people.find((p) => p.email === P1).last_login);
  assert.equal((await t.call("POST", "/team/api/logout", { token: null, cookie: c, body: {}, origin: "https://evil.example.test" })).status, 403);
  assert.equal((await t.call("GET", "/team/api/me", { token: null, cookie: c })).status, 200, "a refused logout changes nothing");
  const out = await t.call("POST", "/team/api/logout", { token: null, cookie: c, body: {} });
  assert.deepEqual([out.status, out.headers.get("Set-Cookie")], [200, "__Host-tm=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"]);
  assert.equal((await t.call("GET", "/team/api/me", { token: null, cookie: c })).status, 401);
  assert.equal((await get(t, "p1", "/team/api/me")).status, 200, "the person's other login stays");
  assert.equal(teamRows(t).length, 1);
});

test("raw-path hardening: %, .., //, ;, upper case, a trailing / or . and a second path part never reach a team file — under /team/ 404 for the person, another spelling is not /team/ to the Worker (the owner host's Access login: 401)", async () => {
  const t = await setupTeam();
  const f = `firstopen_cc_${K.a}.json.gz`;
  const bad = [`/team/%66${f.slice(1)}`, `/team/${f.replace(".json", "..json")}`, `/team//${f}`, `/team/${f};x`, `/team/${f}/`, `/team/${f}.`,
    `/team/${f.toUpperCase()}`, `/team/${f}%00`, `/team/..%2f${f}`, `/team/firstopen_cc_${K.a.toUpperCase()}.json.gz`, `/TEAM/${f}`, `/Team/${f}`,
    `/team/x/${f}`, `//team/${f}`, `/team/%2e%2e/dashboard.json.gz`, `/team/fo_${K.a}.json.gz`, "/team/build.json", `/team/firstopen_cc_${K.a}.json`];
  const team = (p) => new URL("http://localhost" + p).pathname.startsWith("/team/");
  for (const p of bad) {
    const r = await get(t, "p1", p);
    assert.equal(r.status, team(p) ? 404 : 401, p);
    assert.deepEqual(mk(r.text), [], p);
    const o = await get(t, "owner", p);   // the owner has no team login: under /team/ 401, elsewhere today's flow (never a team file)
    if (team(p)) assert.equal(o.status, 401, "owner " + p);
    else assert.deepEqual(mk(o.text).filter((m) => /^MK_(TEAM|FO)_/.test(m)), [], "owner " + p);
  }
  assert.equal((await get(t, "p1", "/team/" + f)).status, 200);
});

// ── the owner's 👥 Team API ──────────────────────────────────────────────────────────

test("👥 Team API (owner): add (a password made here, in that answer only), grant, change, remove, add again (a new password) — each write one audit row (tenant NULL), the answer is the whole list; GET people: people (has_pw, office_free, never the hash; access with the app identity kept at grant, last login, log), office, login_url, feats", async () => {
  const t = await setupTeam({ people: false });
  const N = "neha";
  let r = await admin(t, "person", { email: " Neha ", name: "  Neha \n Demo ", senior: null, money: 0 });
  assert.equal(r.status, 200, r.text);
  assert.equal(r.headers.get("Cache-Control"), "private, no-store");
  assert.deepEqual(Object.keys(r.json).sort(), ["feats", "login_url", "office", "ok", "password", "people"]);
  assert.match(r.json.password, PASS_RE);
  const pw1 = r.json.password;
  assert.deepEqual([r.json.feats, r.json.login_url, r.json.office], [[{ id: "firstopen", label: "First open", money: null }], "http://localhost/team/",
    { on: false, here: "local", here_org: "", nets: [], tries: [] }]);
  assert.equal((await login(t, N, pw1)).status, 200, "the password logs in");
  const ok = async (name, body) => {
    const x = await admin(t, name, body);
    assert.equal(x.status, 200, name + " " + x.text);
    return x.json;
  };
  assert.match((await ok("person", { email: P2, name: "Ravi Demo", senior: N, money: 1 })).password, PASS_RE);
  await ok("access", { email: N, key: K.a, feat: "firstopen", mode: "review" });
  r = await admin(t, "access", { email: P2, key: K.a, feat: "firstopen", mode: "review" });
  assert.deepEqual([r.status, r.json.msg], [400, "ye app-feature pehle se Neha Demo ke paas hai"]);
  await ok("access", { email: P2, key: K.a, feat: "firstopen", mode: "view" });
  await ok("access", { email: N, key: K.a, feat: "firstopen", mode: "view" });
  await ok("access", { email: P2, key: K.a, feat: "firstopen", mode: "review" });
  const edit = await ok("person", { email: N, name: "Neha Two", senior: "", money: 0 });
  assert.equal("password" in edit, false, "an edit makes no new password");
  assert.equal((await login(t, N, pw1)).status, 200, "nor changes the old one");
  await ok("remove", { email: N });
  const out = await ok("person", { email: N, name: "Neha Demo", senior: null, money: 0 });
  const { ok: done, password, ...shape } = out;
  assert.deepEqual([done, await ok("people")], [true, shape], "GET people = a write's answer without ok and the password");
  assert.ok(PASS_RE.test(password) && password !== pw1);
  assert.equal(JSON.stringify(out).includes("pbkdf2"), false);
  const add = (n, name, senior, money) => JSON.stringify({ email: n, name, senior, money });
  const acc = (n, mode) => JSON.stringify({ email: n, key: K.a, feat: "firstopen", mode });
  const rm = JSON.stringify({ email: N, rows: [{ key: K.a, feat: "firstopen", mode: "view" }] });
  assert.deepEqual(teamRows(t), [
    { actor: OWNER, tenant_id: null, action: "team_add", detail: add(N, "Neha Demo", null, 0) },
    { actor: N, tenant_id: null, action: "team_login", detail: "team" },
    { actor: OWNER, tenant_id: null, action: "team_add", detail: add(P2, "Ravi Demo", N, 1) },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(N, "review") },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(P2, "view") },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(N, "view") },
    { actor: OWNER, tenant_id: null, action: "team_access", detail: acc(P2, "review") },
    { actor: OWNER, tenant_id: null, action: "team_set", detail: add(N, "Neha Two", null, 0) },
    { actor: N, tenant_id: null, action: "team_login", detail: "team" },
    { actor: OWNER, tenant_id: null, action: "team_remove", detail: rm },
    { actor: OWNER, tenant_id: null, action: "team_add", detail: add(N, "Neha Demo", null, 0) },
  ]);
  const at = (x) => ({ ...x, at: typeof x.at === "string" ? "T" : x.at });
  const people = out.people.map((p) => ({ ...p, created_at: "T", last_login: p.last_login && "T", access: p.access.map((a) => ({ ...a, set_at: "T" })), log: p.log.map(at) }));
  const L = (action, detail, actor = OWNER) => ({ at: "T", actor, action, detail });
  assert.deepEqual(people, [
    { email: N, name: "Neha Demo", senior: null, money: 0, disabled: 0, office_free: 0, has_pw: 1, created_at: "T", created_by: OWNER, last_login: "T", access: [], log: [
      L("team_add", add(N, "Neha Demo", null, 0)), L("team_remove", rm), L("team_login", "team", N), L("team_set", add(N, "Neha Two", null, 0)),
      L("team_access", acc(N, "view")), L("team_access", acc(N, "review")), L("team_login", "team", N), L("team_add", add(N, "Neha Demo", null, 0))] },
    { email: P2, name: "Ravi Demo", senior: N, money: 1, disabled: 0, office_free: 0, has_pw: 1, created_at: "T", created_by: OWNER, last_login: null,
      access: [{ key: K.a, feat: "firstopen", mode: "review", name: NAMES[K.a], acct: "Demo Acct 0", icon: "icon-" + K.a, set_at: "T" }],
      log: [L("team_access", acc(P2, "review")), L("team_access", acc(P2, "view")), L("team_add", add(P2, "Ravi Demo", N, 1))] },
  ]);
  assert.equal((await login(t, N, pw1)).status, 401, "back with a new password: the old one is gone");
  assert.equal((await login(t, N, password)).status, 200);
  assert.deepEqual(t.db.q("SELECT set_by FROM tm_access"), [{ set_by: OWNER }]);
});

test("👥 Team API refusals: 400 + a Hinglish msg for each rule, nothing written (people, rows, logins, networks, audit)", async () => {
  const t = await setupTeam();
  const state = () => ["tm_people", "tm_access", "tm_sessions", "tm_office_net", "audit_log"].map((x) => t.db.q(`SELECT * FROM ${x} ORDER BY 1, 2`));
  const before = state();
  const no = async (name, body, msg) => {
    const r = await admin(t, name, body);
    assert.deepEqual([r.status, r.json.error, r.json.msg], [400, "bad_request", msg], name + " " + JSON.stringify(body));
  };
  const X = "x-new", pp = (o) => ({ email: X, name: "X Demo", senior: null, money: 0, ...o });
  for (const email of ["", "ab", "1abc", "a".repeat(25), "x@example.test", "admin", "test", "Ram Kumar", null, 7]) await no("person", pp({ email }), ID_MSG);
  for (const name of ["", "   ", "a".repeat(61), undefined]) await no("person", pp({ name }), "Naam likhein (60 akshar tak)");
  for (const money of [2, "1", null, undefined, true]) await no("person", pp({ money }), "💰 haan (1) ya na (0) chunein");
  await no("person", pp({ senior: X }), "Banda khud apna senior nahi ho sakta");
  for (const senior of [GONE, "nobody-x"]) await no("person", pp({ senior }), "Senior team ka active banda hona chahiye");
  await no("person", pp({ senior: 7 }), "Senior sahi nahi");
  await no("person", { email: P1, name: "Asha Demo", senior: P2, money: 0 }, "Isse senior ka ghera ban jayega (A ka senior B, B ka A) — doosra senior chunein");
  const ac = (o) => ({ email: P1, key: K.d, feat: "firstopen", mode: "view", ...o });
  for (const email of [GONE, "nobody-x"]) await no("access", ac({ email }), "Ye banda team me active nahi hai");
  await no("access", ac({ email: NOBODY }), ID_MSG);
  for (const key of [K.a.toUpperCase(), "a1a1", 12, "../a1a1a1a1a1"]) await no("access", ac({ key }), "App ki key sahi nahi");
  await no("access", ac({ key: K.e }), "Is app ki team file nahi mili — agli build ke baad dobara try karein");
  for (const feat of ["revenue", "", undefined]) await no("access", ac({ feat }), "Ye feature team ke liye nahi hai");
  for (const mode of ["edit", "", undefined]) await no("access", ac({ mode }), "— / View / Review me se chunein");
  await no("access", ac({ email: P2, key: K.a, mode: "review" }), "ye app-feature pehle se Asha Demo ke paas hai");
  await no("remove", { email: "nobody-x" }, "Ye user id team me nahi hai");
  for (const email of [GONE, "nobody-x"]) await no("password", { email }, "Ye banda team me active nahi hai");
  await no("office", { act: "free", email: GONE, on: true }, "Ye banda team me active nahi hai");
  await no("office", { act: "free", email: P1, on: "yes" }, "Haan (true) ya na (false)");
  assert.deepEqual(state(), before);
  // the edges that pass: 60 characters, a key whose file is there, the same review again
  assert.equal((await admin(t, "person", pp({ name: "a".repeat(60) }))).status, 200);
  assert.equal((await admin(t, "access", ac({ key: K.a, mode: "review" }))).status, 200);
});

test("tm_holder: a review grant racing another (both passed the read) gets the same answer, nothing written; a Remove racing a grant or an edit leaves nothing behind; 💰 (test-only registry copy with a money feature): a grant needs money 1, money 1 → 0 is refused while a 💰 row is held, and money 0 hides the file", async () => {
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
  // a Remove racing an edit: the edit never brings the person back (nor leaves them a password-less row)
  t.db.batch = async (stmts) => {
    if (stmts[0]._sql.startsWith("INSERT INTO tm_people")) {
      t.db.batch = real;
      t.db.sqlite.prepare("UPDATE tm_people SET disabled = 1 WHERE email = ?").run(P1);
    }
    return real(stmts);
  };
  const edit = await admin(t, "person", { email: P1, name: "Asha Edit", senior: null, money: 0 });
  assert.deepEqual([edit.status, edit.json.msg], [400, "Ye banda abhi hataya gaya — page dobara kholein"]);
  assert.deepEqual(t.db.q("SELECT name, disabled, pass_hash FROM tm_people WHERE email = ?", P1), [{ name: "Asha Demo", disabled: 1, pass_hash: HASH }]);
  t.db.sqlite.prepare("UPDATE tm_people SET disabled = 0 WHERE email IN (?, ?)").run(P1, P2);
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
    assert.deepEqual((await get(t, "p1", "/team/api/me")).json.apps.find((a) => a.key === K.a).feats, { firstopen: "review", paisa: "view" });
    const x2 = await admin(t, "person", { email: P1, name: "Asha Demo", senior: null, money: 0 });
    assert.deepEqual([x2.status, x2.json.msg], [400, "Is bande ke paas 💰/💸 wala access hai — pehle wo hatayein, phir 💰 band karein"]);
    assert.deepEqual(t.db.q("SELECT money FROM tm_people WHERE email = ?", P1), [{ money: 1 }]);
    assert.equal(teamRows(t).filter((x) => x.action === "team_set").length, 1, "only the 0 → 1 change");
    t.db.sqlite.prepare("UPDATE tm_people SET money = 0 WHERE email = ?").run(P1);   // behind the API's back
    assert.equal((await get(t, "p1", `/team/paisa_x_${K.a}.json.gz`)).status, 404);
    assert.deepEqual((await get(t, "p1", "/team/api/me")).json.apps.find((a) => a.key === K.a).feats, { firstopen: "review" });
  } finally {
    REG.team.splice(REG.team.indexOf(money), 1);
  }
});

test("👥 Team API is the owner's, on the owner host only (behind Access): staff, a partner, an unknown login 403; a team login (its cookie, no Access login) or none 401; a partner host 404 (the owner too); an unknown name 404 (the old /api/team/me and sync too), wrong method 405 + Allow; POST: JSON, same Origin, ≤ 8 KiB", async () => {
  const t = await setupTeam();
  for (const who of ["staff", "partner", "nobody", "p1", "gone", null]) {
    for (const [m, n] of [["GET", "people"], ["POST", "person"], ["POST", "access"], ["POST", "remove"], ["POST", "password"], ["POST", "office"]]) {
      const r = await t.call(m, "/api/team/admin/" + n, { ...as(t, who), body: m === "POST" ? { email: P2, act: "free", on: true } : undefined });
      assert.equal(r.status, ["staff", "partner", "nobody"].includes(who) ? 403 : 401, who + " " + n);
    }
  }
  assert.deepEqual(t.db.q("SELECT pass_hash, office_free, disabled FROM tm_people WHERE email = ?", P2), [{ pass_hash: HASH, office_free: 0, disabled: 0 }]);
  const oc = await partnerCookie(t.env, { email: OWNER, tenant: "alpha" });
  assert.equal((await t.call("GET", "/api/team/admin/people", { base: HOST.alpha, token: null, cookie: oc })).status, 404);
  for (const n of ["nope", "people/x", "sync"]) assert.equal((await admin(t, n)).status, 404, n);
  assert.equal((await admin(t, "sync", {})).status, 404);
  assert.equal((await get(t, "owner", "/api/team/me")).status, 404);
  const w1 = await t.call("POST", "/api/team/admin/people", { token: t.tokens.owner, body: {} });
  assert.deepEqual([w1.status, w1.headers.get("Allow")], [405, "GET"]);
  const w2 = await t.call("GET", "/api/team/admin/person", { token: t.tokens.owner });
  assert.deepEqual([w2.status, w2.headers.get("Allow")], [405, "POST"]);
  const body = { email: "x-new", name: "X Demo", senior: null, money: 0 };
  assert.equal((await admin(t, "person", body, { ct: "text/plain" })).status, 415);
  assert.equal((await admin(t, "person", body, { origin: "https://evil.example.test" })).status, 403);
  assert.equal((await admin(t, "person", body, { origin: null })).status, 403);
  assert.equal((await admin(t, "person", { ...body, pad: "x".repeat(9000) })).status, 413);
  assert.equal((await admin(t, "person", "[1]", { raw: true })).status, 400);
  for (const o of [{ ct: "text/plain" }, { origin: "https://evil.example.test" }, { origin: null }]) {   // the login too: no login from another site
    assert.ok([403, 415].includes((await login(t, P1, PW, o)).status), JSON.stringify(o));
  }
  assert.deepEqual(t.db.q("SELECT count(*) AS n FROM tm_people WHERE email = ?", body.email), [{ n: 0 }]);
  assert.deepEqual(teamRows(t), []);
});

test("[C-T4] a T1 row (its key an email, no password: it never logs in) is still removable, and its Review hold goes with it", async () => {
  const t = await setupTeam();
  const OLD = "old.t1@example.test";
  t.db.sqlite.prepare("INSERT INTO tm_people (email, name, senior, money, disabled, created_at, created_by) VALUES (?,?,?,?,?,?,?)")
    .run(OLD, "T1 Demo", null, 0, 0, "2026-12-17T00:00:00Z", OWNER);
  addRow(t, OLD, K.d, "review");
  assert.equal((await admin(t, "access", { email: P1, key: K.d, feat: "firstopen", mode: "review" })).status, 400);   // its hold, as any holder's
  assert.equal((await login(t, OLD, PW)).status, 401);
  const r = await admin(t, "remove", { email: OLD });
  assert.equal(r.status, 200);
  assert.deepEqual(t.db.q("SELECT disabled, (SELECT count(*) FROM tm_access WHERE email = ?1) AS n FROM tm_people WHERE email = ?1", OLD), [{ disabled: 1, n: 0 }]);
  assert.equal((await admin(t, "access", { email: P1, key: K.d, feat: "firstopen", mode: "review" })).status, 200);   // the hold is gone
  const u = await admin(t, "remove", { email: "nobody@example.test" });
  assert.deepEqual([u.status, u.json.msg], [400, "Ye user id team me nahi hai"]);
  const n = await admin(t, "person", { email: "new@example.test", name: "New Demo", senior: null, money: 0 });
  assert.deepEqual([n.status, n.json.field], [400, "email"]);   // a new person still needs a user id
});
