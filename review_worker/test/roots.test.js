// Per-tenant roots (multi-publisher Phase 3) through the real Worker entry: the root tenant alpha is served from "/",
// the partner beta from its own tree /t/beta/ (on its host and as /t/beta/ on the owner host); owner-host staff see
// only their tenants (LP8). node --test. Synthetic only: tenants alpha / beta, hosts *.example.test, markers MK_ALPHA_…
// (root files), MK_BETA_… (beta's tree), MK_CODE (the root page code, served on every host), MK_BETA_CODE (the
// partner build's own code copies: never served).
import test from "node:test";
import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { posix } from "node:path";
import { setup, setupRoots, rootsSite, partnerSite, partnerCookie, seedTenants, seedUser, seedOff, seedRow, HOST, ACCOUNTS, ORIGIN, pub } from "./harness.js";
import { signJwt, claims } from "./jwt.js";
import { REG } from "../src/sections.js";
import { classify, CODE_FILES } from "../src/tenant.js";

const A = HOST.alpha, B = HOST.beta, O = ORIGIN;   // O: the owner host (localhost, so the test Access JWKS applies)
const ALL_BASE = { id: "all", name: "All companies", base: "/t/all" };   // plan 3b: the owner's All companies entry
const VIEWER_A = "viewer-a@example.test", VIEWER_B = "viewer-b@example.test", ADMIN_B = "admin-b@example.test";
const STAFF_A = "staff-a@example.test", STAFF_B = "staff-b@example.test", STAFF_AB = "staff-ab@example.test";
const ROOT_PATHS = Object.keys(partnerSite());
const TREE_PATHS = Object.keys(rootsSite()).filter((p) => p.startsWith("/t/beta/"));
const textOf = (bytes) => (bytes[0] === 0x1f && bytes[1] === 0x8b ? gunzipSync(bytes).toString("utf8") : Buffer.from(bytes).toString("latin1"));
const raw = (t, base, path, cookie, opt = {}) => t.raw("GET", path, { base, token: null, cookie, ...opt });
const owner = (t, path, token, opt = {}) => t.raw("GET", path, { base: O, token, ...opt });
const me = async (t, base, opt) => (await t.call("GET", "/api/me", { base, ...opt })).json;

/** Partner users + their cookies, and owner-host staff tokens. */
async function people(t) {
  await seedUser(t.db, { email: VIEWER_A, role: "partner_viewer", tenants: ["alpha"] });
  await seedUser(t.db, { email: VIEWER_B, role: "partner_viewer", tenants: ["beta"] });
  await seedUser(t.db, { email: ADMIN_B, role: "partner_admin", tenants: ["beta"] });
  await seedUser(t.db, { email: STAFF_A, role: "staff", tenants: ["alpha"] });
  await seedUser(t.db, { email: STAFF_B, role: "staff", tenants: ["beta"] });
  await seedUser(t.db, { email: STAFF_AB, role: "staff", tenants: ["alpha", "beta"] });
  const ck = (email, tenant) => partnerCookie(t.env, { email, host: tenant + ".example.test", tenant });
  return {
    a: await ck(VIEWER_A, "alpha"), b: await ck(VIEWER_B, "beta"), badmin: await ck(ADMIN_B, "beta"), bstaff: await ck(STAFF_B, "beta"),
    sa: await signJwt(t.key, claims(STAFF_A)), sb: await signJwt(t.key, claims(STAFF_B)), sab: await signJwt(t.key, claims(STAFF_AB)),
  };
}

const ADS_FOUND = { at: "2026-10-01T00:00:00.000Z", error: null, truncated: false,
  customers: [{ id: "9876500001", name: "Beta Ads", manager: false, apps: [{ store_id: "com.example.beta", store: "GOOGLE_APP_STORE" }] }] };

test("[C-D2a] roas OFF for beta (own tree): /sec/roas.json.gz and Ads Kya mila are gone on beta, ASSETS never asked for /t/beta/sec/roas.json.gz", async () => {
  const t = await setupRoots();
  const c = await people(t);
  const on = await raw(t, B, "/sec/roas.json.gz", c.b);
  assert.deepEqual([on.status, textOf(on.bytes).includes("MK_BETA_ROAS")], [200, true], "positive control: beta's own roas part");
  await seedOff(t.db, "beta", "roas");
  await seedRow(t, { tenant: "beta", products: ["admob", "ads"], found: { ads: ADS_FOUND } });
  t.resetCaches();
  const before = t.assets.calls.length;
  const r = await raw(t, B, "/sec/roas.json.gz", c.b);
  assert.equal(r.status, 404);
  assert.equal(t.assets.calls.slice(before).includes("/t/beta/sec/roas.json.gz"), false);
  const l = await t.call("GET", "/api/connect/list", { base: B, token: null, cookie: c.badmin });
  assert.equal(l.status, 200);
  assert.equal(l.text.includes("9876500001") || l.text.includes("Beta Ads"), false, "the Ads Kya mila never reaches beta's host");
  const ads = l.json.connections[0].items.find((x) => x.product === "ads");
  assert.deepEqual([ads.state, ads.found], ["ok", undefined]);
});

test("[C-D2b] the same switch does not touch alpha (root) or beta's other sections", async () => {
  const t = await setupRoots();
  const c = await people(t);
  await seedOff(t.db, "beta", "roas");
  t.resetCaches();
  const ar = await raw(t, A, "/sec/roas.json.gz", c.a);
  assert.deepEqual([ar.status, textOf(ar.bytes).includes("MK_ALPHA_ROAS")], [200, true]);
  // (value, cpx, … need roas: they go with it; mediation and countries do not)
  for (const [p, mk] of [["/sec/mediation.json.gz", "MK_BETA_MEDIATION"], ["/sec/_core.json.gz", "MK_BETA_SHARED"], ["/sec/countries.json.gz", "MK_BETA_COUNTRIES"],
    ["/mediation_daily.json", "MK_BETA_MEDIATION"]]) {
    const r = await raw(t, B, p, c.b);
    assert.deepEqual([r.status, textOf(r.bytes).includes(mk)], [200, true], p);
  }
  assert.ok((await me(t, B, { token: null, cookie: c.b })).tabs_off.includes("roas"));
  assert.deepEqual((await me(t, A, { token: null, cookie: c.a })).tabs_off, []);
});

test("[C-L1][C-D3] no registry file or prefix starts with \"t\" (so /t/… on a partner host is null → 404) but D35's owner-only team/ (\"te\", never \"t/\")", async () => {
  const names = [...REG.shared.files, ...REG.shared.prefixes, ...REG.owner_only.files, ...REG.owner_only.prefixes, ...REG.sections.flatMap((s) => [...s.files, ...s.prefixes])];
  assert.ok(names.length > 20);
  assert.deepEqual(names.filter((n) => n.startsWith("t") && n !== "team/"), []);
  for (const p of TREE_PATHS) assert.equal(classify(p), null, p);
  const t = await setupRoots();
  const c = await people(t);
  const before = t.assets.calls.length;
  for (const p of ["/t/beta/sec/_core.json.gz", "/t/beta/", "/t/beta/_accounts.json", "/t/alpha/sec/_core.json.gz"]) {
    assert.equal((await raw(t, B, p, c.b)).status, 404, p);
  }
  assert.deepEqual(t.assets.calls.slice(before).filter((p) => p !== "/_accounts.json" && p !== "/t/beta/_accounts.json"), []);
});

test("[C-D4] beta's host reads only /t/beta/* and the root code files, plus exactly one internal read of the root /_accounts.json (baseOf, §4.2; never served: no beta response carries its bytes); every served path is strictly /t/beta/* or a CODE_FILES path; its lock reads /t/beta/_accounts.json; no tree = lock page; alpha's host asks ASSETS exactly the paths it asked before", async () => {
  const t = await setupRoots();
  const c = await people(t);
  const rootAccounts = rootsSite()["/_accounts.json"];
  let ok = 0;
  for (const p of ROOT_PATHS) {
    const r = await raw(t, B, p, c.b);
    if (r.status === 200) ok += 1;
    assert.equal(textOf(r.bytes).includes(rootAccounts) || textOf(r.bytes).includes(pub(1)), false, p);
  }
  assert.ok(ok > 20);
  const calls = t.assets.calls;
  assert.equal(calls.filter((p) => p === "/_accounts.json").length, 1, "one internal read of the root list");
  assert.ok(calls.includes("/t/beta/_accounts.json"), "the lock reads beta's own list");
  for (const p of calls.filter((x) => x !== "/_accounts.json")) assert.ok(p.startsWith("/t/beta/") || CODE_FILES.has(p), p);
  assert.ok(calls.includes("/index.html") && calls.includes("/manifest.webmanifest"), "the page code comes from the root");
  // no tree: the lock page
  const u = await setupRoots();
  const cu = await people(u);
  for (const p of Object.keys(u.assets.files)) if (p.startsWith("/t/")) delete u.assets.files[p];
  const lp = await raw(u, B, "/", cu.b, { accept: "text/html" });
  assert.equal(lp.status, 200);   // D20b: the page code (the lock card is drawn from /api/me), no data
  assert.match(Buffer.from(lp.bytes).toString("utf8"), /MK_CODE/);
  assert.equal((await raw(u, B, "/sec/_core.json.gz", cu.b)).status, 404);
  assert.equal((await me(u, B, { token: null, cookie: cu.b })).locked, true);
  // alpha (the root tenant): the paths of today, nothing under /t/
  const v = await setupRoots();
  const cv = await people(v);
  for (const p of ROOT_PATHS) await raw(v, A, p, cv.a);
  const served = ROOT_PATHS.filter((p) => { const k = classify(p); return k !== null && k !== "owner"; });
  assert.deepEqual(v.assets.calls, ["/_accounts.json", ...served]);
});

test("[C-D4] owner host: /t/beta → 301 /t/beta/; /t/beta/ and /t/beta/index.html serve the root page; /t/beta/manifest.webmanifest returns the root MK_CODE bytes", async () => {
  const t = await setupRoots();
  const own = t.tokens.owner;
  const r = await owner(t, "/t/beta", own);
  assert.deepEqual([r.status, r.headers.get("location")], [301, "/t/beta/"]);
  assert.equal((await owner(t, "/t/beta", null)).status, 401, "the Access login first");
  for (const p of ["/t/beta/", "/t/beta/index.html"]) {
    const before = t.assets.calls.length;
    const x = await owner(t, p, own);
    assert.deepEqual([x.status, Buffer.from(x.bytes).toString("utf8")], [200, rootsSite()["/index.html"]], p);
    assert.deepEqual(t.assets.calls.slice(before), ["/"], p);
  }
  const m = await owner(t, "/t/beta/manifest.webmanifest", own);
  assert.deepEqual([m.status, Buffer.from(m.bytes).toString("utf8")], [200, "MK_CODE"]);
  const core = await owner(t, "/t/beta/sec/_core.json.gz", own);
  assert.deepEqual([core.status, textOf(core.bytes).includes("MK_BETA_SHARED")], [200, true]);
  assert.equal(t.assets.calls.some((p) => /^\/t\/beta\/(index\.html|manifest|robots|icon-)/.test(p)), false, "the tree's own code copies are never asked");
});

test("[C-D4] non-JSON tree files fail closed: /t/beta/x.html, /t/beta/sec/x.svg, /t/beta/review/x.html on the owner host and /review/x.html on beta's host → 404, ASSETS never asked for them", async () => {
  const t = await setupRoots();
  const c = await people(t);
  for (const p of ["/t/beta/x.html", "/t/beta/sec/x.svg", "/t/beta/review/x.html"]) assert.equal((await owner(t, p, t.tokens.owner)).status, 404, p);
  const r = await raw(t, B, "/review/x.html", c.b);
  assert.equal(r.status, 404);
  assert.equal(textOf(r.bytes).includes("MK_BETA_X"), false);
  assert.equal(t.assets.calls.some((p) => /x\.(html|svg)$/.test(p)), false);
});

test("[C-D4] legacy mode: /t and /t/beta/* → 404, ASSETS never asked; every other path as before", async () => {
  const t = await setup({ files: rootsSite() });
  for (const p of ["/t", "/t/", "/t/beta/", "/t/beta/sec/_core.json.gz", "/t/beta/x.html", "/t/beta/manifest.webmanifest"]) {
    assert.equal((await t.raw("GET", p, { token: null })).status, 404, p);
  }
  assert.deepEqual(t.assets.calls, []);
  for (const p of ROOT_PATHS) {
    const r = await t.raw("GET", p, { token: null });
    const want = rootsSite()[p];
    assert.equal(r.status, 200, p);
    assert.equal(Buffer.compare(Buffer.from(r.bytes), Buffer.from(want)), 0, p);
  }
  assert.deepEqual(t.assets.calls, ROOT_PATHS);
});

test("[C-D4] encoded tree paths: /t/%62eta/x.html, /t/beta%2Fx.html, /%74/beta/x.html, //t/beta/…, /%2Ft/beta/…, /t//beta/…, /T/beta/…, /t/BETA/… on the owner host (admin and root staff), in legacy mode and on alpha's host, and /sec/..%2F..%2Fgamma%2Fx.json on beta's host → 404, ASSETS never asked (the assertion is \"never asked\": the exact-match mock would answer 404 anyway)", async () => {
  const ENC = ["/t/%62eta/x.html", "/t/beta%2Fx.html", "/%74/beta/x.html", "/t/%62eta/sec/_core.json.gz", "/%74/beta/sec/_core.json.gz",
    "//t/beta/sec/_core.json.gz", "/%2Ft/beta/sec/_core.json.gz", "/t//beta/sec/_core.json.gz", "/\\t/beta/sec/_core.json.gz", "///t/beta/x.html", "/T/beta/sec/_core.json.gz", "/t/BETA/sec/_core.json.gz", "/T/BETA/x.html", "/%54/beta/x.html"];
  const t = await setupRoots();
  const c = await people(t);
  const asked = (x) => x.assets.calls.filter((p) => p !== "/_accounts.json" && !p.endsWith("/_accounts.json"));
  for (const token of [t.tokens.owner, c.sa]) for (const p of ENC) assert.equal((await owner(t, p, token)).status, 404, p);
  for (const p of ENC) assert.equal((await raw(t, A, p, c.a)).status, 404, "alpha " + p);
  assert.equal((await raw(t, B, "/sec/..%2F..%2Fgamma%2Fx.json", c.b)).status, 404);
  assert.deepEqual(asked(t), []);
  const l = await setup({ files: rootsSite() });
  for (const p of ENC) assert.equal((await l.raw("GET", p, { token: null })).status, 404, "legacy " + p);
  assert.deepEqual(l.assets.calls, []);
});

/** An asset server that decodes (until stable), folds NFKC, reads "\" as "/" and resolves dot segments: the guard must not trust it. */
function resolvingAssets(t) {
  t.assets.fetch = async (input) => {
    const u = new URL(typeof input === "string" ? input : input.url);
    t.assets.calls.push(u.pathname);
    let p = u.pathname, q;
    while ((q = (() => { try { return decodeURIComponent(p); } catch { return p; } })()) !== p) p = q;
    p = posix.normalize(p.normalize("NFKC").replace(/\\/g, "/"));
    const body = t.assets.files[p === "/" ? "/index.html" : p];
    return body === undefined ? new Response("Not found", { status: 404 }) : new Response(body, { status: 200 });
  };
}
const DOTTED = ["/x/..%2Ft%2Fbeta%2Fsec%2F_core.json.gz", "/sec/%2e%2e%2ft%2fbeta%2fsec%2f_core.json.gz", "/%EF%BD%94/beta/sec/_core.json.gz",
  "/sec/..%5Ct%5Cbeta%5Csec%5C_core.json.gz", "/sec/%252e%252e/t/beta/sec/_core.json.gz", "/sec/%00/x", "/.%2Ft%2Fbeta%2Fsec%2F_core.json.gz",
  "/.%2Ft/beta/sec/_core.json.gz", "/t%7F/beta/sec/_core.json.gz"];
/** The resolving asset server plus two more quirks: ";params" stripped from each segment, trailing dots/spaces trimmed. */
function quirkyAssets(t) {
  t.assets.fetch = async (input) => {
    const u = new URL(typeof input === "string" ? input : input.url);
    t.assets.calls.push(u.pathname);
    let p = u.pathname, q;
    while ((q = (() => { try { return decodeURIComponent(p); } catch { return p; } })()) !== p) p = q;
    p = p.normalize("NFKC").replace(/\\/g, "/").split("/").map((s) => s.replace(/;.*/, "")).map((s) => (/^[. ]+$/.test(s) ? s.trim() : s.replace(/[. ]+$/, ""))).join("/");
    p = posix.normalize(p);
    const body = t.assets.files[p === "/" ? "/index.html" : p];
    return body === undefined ? new Response("Not found", { status: 404 }) : new Response(body, { status: 200 });
  };
}
// LP22: round 4's probe spellings (each maps to another tree's file under quirkyAssets) and root-style names with ~ @ +
const PROBE = ["/t;x/beta/sec/_core.json.gz", "/t./beta/sec/_core.json.gz", "/t%20/beta/sec/_core.json.gz", "/sec/..;/t/beta/sec/_core.json.gz",
  "/sec/..%20%2Ft%2Fbeta%2Fsec%2F_core.json.gz", "/t/beta;x/sec/_core.json.gz", "/t/beta/..;/..;/sec/_core.json.gz", "/t/beta/x.html;.json",
  "/sec/_core~.json.gz", "/sec/@_core.json.gz", "/sec/_core+x.json.gz", "/t/beta.", "/t/beta..", "/sec/_core.json.gz."];
// the exact set: each printable ASCII character outside [A-Za-z0-9._/-] once, in a root-style name (encoded where a URL would carry it)
const ODD = [...Array(0x5F)].map((_, i) => String.fromCharCode(0x20 + i)).filter((c) => !/[A-Za-z0-9._\/-]/.test(c)).map((c) => "/sec/_core" + encodeURIComponent(c) + ".json.gz");
const REFUSED = [...DOTTED, ...PROBE, ...ODD];

test("[C-L1][C-D6] decoded dot segments, \\, % and non-ASCII on the owner host (root staff and admin) and in legacy mode: /x/..%2Ft%2Fbeta%2F…, /sec/%2e%2e%2ft%2fbeta%2f…, a single-dot /.%2Ft/beta/…, full-width /%EF%BD%94/beta/…, %5C, %252e%252e, %00, %7F → 404, ASSETS never asked, no beta byte even from an asset server that resolves dots, NFKC and \\ after decoding; /, /index.html, /sec/_core.json.gz, //sec/_core.json.gz, /sec/%5Fcore.json.gz still serve the root bytes", async () => {
  const t = await setupRoots();
  const c = await people(t);
  const asked = () => t.assets.calls.filter((p) => !p.endsWith("/_accounts.json"));
  for (const token of [t.tokens.owner, c.sa]) for (const p of DOTTED) assert.equal((await owner(t, p, token)).status, 404, p);
  assert.deepEqual(asked(), []);
  resolvingAssets(t);
  for (const token of [t.tokens.owner, c.sa]) {
    for (const p of DOTTED) {
      const r = await owner(t, p, token);
      assert.deepEqual([r.status, /MK_BETA/.test(textOf(r.bytes))], [404, false], "resolving " + p);
    }
    for (const [p, mk] of [["/", "MK_CODE"], ["/index.html", "MK_CODE"], ["/sec/_core.json.gz", "MK_ALPHA_SHARED"], ["//sec/_core.json.gz", "MK_ALPHA_SHARED"],
      ["/sec/%5Fcore.json.gz", "MK_ALPHA_SHARED"]]) {
      const r = await owner(t, p, token);
      assert.deepEqual([r.status, textOf(r.bytes).includes(mk)], [200, true], "root " + p);
    }
  }
  const ROOT = ["/", "/index.html", "/sec/_core.json.gz", "//sec/_core.json.gz", "/sec/%5Fcore.json.gz"];
  assert.deepEqual(asked(), [...ROOT, ...ROOT], "ASSETS saw only the root paths");
  const l = await setup({ files: rootsSite() });   // legacy mode: the same guard
  resolvingAssets(l);
  for (const p of DOTTED) {
    const r = await l.raw("GET", p, { token: null });
    assert.deepEqual([r.status, /MK_BETA/.test(textOf(r.bytes))], [404, false], "legacy " + p);
  }
  assert.deepEqual(l.assets.calls, [], "legacy: ASSETS never asked");
});

test("[C-L1][C-D6] allow-list (LP22): ;x, trailing dot, %20, ..;, ..%20, beta;x, ..;/..;, x.html;.json and root names with ~ @ + on the owner host (admin, root staff, beta-only staff) and in legacy mode → 404, ASSETS never asked; against an asset server that also strips ;params and trims trailing dots/spaces no MK_BETA byte for root staff or legacy, no MK_ALPHA byte for beta-only staff; every LP21 spelling still 404; /, /index.html, /sec/_core.json.gz, //sec/_core.json.gz, /sec/%5Fcore.json.gz still 200", async () => {
  const t = await setupRoots();
  const c = await people(t);
  const asked = () => t.assets.calls.filter((p) => !p.endsWith("/_accounts.json"));
  quirkyAssets(t);
  for (const [who, token, cross] of [["admin", t.tokens.owner, null], ["root staff", c.sa, /MK_BETA/], ["beta staff", c.sb, /MK_ALPHA/]]) {
    for (const p of REFUSED) {
      const r = await owner(t, p, token);
      assert.equal(r.status, 404, who + " " + p);
      if (cross) assert.equal(cross.test(textOf(r.bytes)), false, who + " cross-tree byte " + p);
    }
  }
  assert.deepEqual(asked(), [], "ASSETS never asked for a refused spelling");
  const ROOT = [["/", "MK_CODE"], ["/index.html", "MK_CODE"], ["/sec/_core.json.gz", "MK_ALPHA_SHARED"], ["//sec/_core.json.gz", "MK_ALPHA_SHARED"],
    ["/sec/%5Fcore.json.gz", "MK_ALPHA_SHARED"]];
  for (const token of [t.tokens.owner, c.sa]) for (const [p, mk] of ROOT) {
    const r = await owner(t, p, token);
    assert.deepEqual([r.status, textOf(r.bytes).includes(mk)], [200, true], "root " + p);
  }
  const l = await setup({ files: rootsSite() });   // legacy mode: the same guard
  quirkyAssets(l);
  for (const p of REFUSED) {
    const r = await l.raw("GET", p, { token: null });
    assert.deepEqual([r.status, /MK_BETA/.test(textOf(r.bytes))], [404, false], "legacy " + p);
  }
  assert.deepEqual(l.assets.calls, [], "legacy: ASSETS never asked");
  for (const [p, mk] of ROOT) {
    const r = await l.raw("GET", p, { token: null });
    assert.deepEqual([r.status, textOf(r.bytes).includes(mk)], [200, true], "legacy root " + p);
  }
});

test("[C-L1] on beta's host the dotted and LP22 probe spellings still meet classify first: 404 not_found with a cookie, 401 without, ASSETS never asked; beta's own /sec/_core.json.gz still 200", async () => {
  const t = await setupRoots();
  const c = await people(t);
  quirkyAssets(t);
  for (const p of REFUSED) {
    const r = await t.call("GET", p, { base: B, token: null, cookie: c.b });
    assert.deepEqual([r.status, r.json.error], [404, "not_found"], p);
    assert.equal((await t.call("GET", p, { base: B, token: null })).status, 401, "no cookie " + p);
  }
  // names that pass classify meet the same allow-list on a partner host (every mode): 404, ASSETS never asked
  for (const p of ["/review/x;y.json", "/review/days/x~y.json", "/review/x:y.json"]) {
    const r = await t.call("GET", p, { base: B, token: null, cookie: c.b });
    assert.deepEqual([r.status, r.json.error], [404, "not_found"], "guard " + p);
  }
  assert.deepEqual(t.assets.calls.filter((p) => !p.endsWith("/_accounts.json")), []);
  const r = await raw(t, B, "/sec/_core.json.gz", c.b);
  assert.deepEqual([r.status, textOf(r.bytes).includes("MK_BETA_SHARED")], [200, true]);
});

test("[C-D6] owner host, staff of beta only: /t/beta/* 200, page code 200, /api/me bases = [beta]; the root tenant's files 404, /api/review/me /api/marks /api/levels /api/config/status 403; /t/gamma/* 404", async () => {
  const t = await setupRoots();
  const c = await people(t);
  for (const p of ["/t/beta/sec/_core.json.gz", "/t/beta/sec/value.json.gz", "/t/beta/review/index.json", "/t/beta/", "/t/beta/index.html",
    "/", "/index.html", "/manifest.webmanifest", "/icon-192.png"]) {
    assert.equal((await owner(t, p, c.sb)).status, 200, p);
  }
  assert.ok(textOf((await owner(t, "/t/beta/sec/_core.json.gz", c.sb)).bytes).includes("MK_BETA_SHARED"));
  const j = await me(t, O, { token: c.sb });
  assert.deepEqual(j.bases, [{ id: "beta", name: "Beta Demo", base: "/t/beta" }]);
  assert.deepEqual([j.role, j.admin, j.tenant], ["staff", false, null]);
  for (const p of ["/sec/_core.json.gz", "/dashboard.json.gz", "/_accounts.json", "/review/index.json", "/sec/value.json.gz"]) {
    const r = await owner(t, p, c.sb);
    assert.equal(r.status, 404, p);
    assert.equal(/MK_ALPHA/.test(textOf(r.bytes)), false, p);
  }
  for (const p of ["/api/review/me", "/api/marks", "/api/levels", "/api/config/status"]) assert.equal((await t.call("GET", p, { token: c.sb })).status, 403, p);
  for (const p of ["/t/gamma/", "/t/gamma/sec/_core.json.gz", "/t/alpha/sec/_core.json.gz"]) assert.equal((await owner(t, p, c.sb)).status, 404, p);
});

test("[C-D6] staff of the root tenant: / and root files as today, /t/beta/* 404, bases = [alpha]", async () => {
  const t = await setupRoots();
  const c = await people(t);
  for (const p of ["/", "/sec/_core.json.gz", "/dashboard.json.gz", "/review/index.json"]) assert.equal((await owner(t, p, c.sa)).status, 200, p);
  for (const p of ["/api/review/me", "/api/marks", "/api/config/status"]) assert.equal((await t.call("GET", p, { token: c.sa })).status, 200, p);
  assert.equal((await t.call("GET", "/api/levels", { token: c.sa })).json.error, "admin_only", "levels: admins only, as today");
  for (const p of ["/t/beta/", "/t/beta/sec/_core.json.gz", "/t/beta/_accounts.json"]) assert.equal((await owner(t, p, c.sa)).status, 404, p);
  assert.deepEqual((await me(t, O, { token: c.sa })).bases, [{ id: "alpha", name: "Alpha Demo", base: "" }]);
});

test("[C-D6][C-G1] owner host, staff with no tenant or only a removed one: page code and root files 404, /api/me and the store APIs 403, as before Phase 3", async () => {
  const t = await setupRoots();
  await seedUser(t.db, { email: "staff-none@example.test", role: "staff", tenants: [] });
  await seedUser(t.db, { email: "staff-gone@example.test", role: "staff", tenants: ["gone"] });
  for (const email of ["staff-none@example.test", "staff-gone@example.test"]) {
    const tok = await signJwt(t.key, claims(email));
    for (const p of ["/", "/index.html", "/manifest.webmanifest", "/sec/_core.json.gz", "/t/beta/", "/t/beta/sec/_core.json.gz"]) {
      assert.equal((await owner(t, p, tok)).status, 404, email + " " + p);
    }
    for (const p of ["/api/me", "/api/review/me", "/api/marks", "/api/review/me?t=beta"]) assert.equal((await t.call("GET", p, { token: tok })).status, 403, email + " " + p);
  }
});

test("[C-D6][C-G1] the root list gains an account no tenant has: /api/me of root-only staff and of an admin has no bases key", async () => {
  const t = await setupRoots();
  const c = await people(t);
  t.assets.files["/_accounts.json"] = JSON.stringify([...ACCOUNTS, pub(5)]);
  t.resetCaches();
  for (const token of [c.sa, t.tokens.owner]) {
    const r = await t.call("GET", "/api/me", { base: O, token });
    assert.equal(r.status, 200);
    assert.equal("bases" in r.json, false);
  }
});

test("[C-G1] D1 failing: the admin's owner-host /api/me answers 200 with no bases key", async (tc) => {
  const lines = [];
  tc.mock.method(console, "error", (...a) => void lines.push(a.join(" ")));
  const t = await setupRoots();
  t.resetCaches();
  t.db.failNext = new Error("D1_ERROR: down");
  const r = await t.call("GET", "/api/me", { base: O, token: t.tokens.owner });
  assert.deepEqual([r.status, r.json.admin, "bases" in r.json], [200, true, false]);
  assert.ok(lines.some((l) => l.startsWith("tenant: bases")));
});

test("[C-D6] GET tenants: beta with its own covering tree → locked:false, alpha → locked:false, beta with a tree listing a foreign account → locked:true; POST tenant_accounts returns the same rule", async () => {
  const t = await setupRoots();
  const list = async () => (await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner })).json.tenants.map((x) => [x.id, x.locked]);
  assert.deepEqual(await list(), [["alpha", false], ["beta", false]]);
  t.assets.files["/t/beta/_accounts.json"] = JSON.stringify([pub(3), pub(4)]);
  t.resetCaches();
  assert.deepEqual(await list(), [["alpha", false], ["beta", true]]);
  const set = (accounts) => t.call("POST", "/api/admin/tenant_accounts", { token: t.tokens.owner, body: { tenant: "beta", accounts } });
  assert.deepEqual((await set([pub(3)])).json.tenant, { id: "beta", accounts: [pub(3)], locked: true });
  assert.deepEqual((await set([pub(3), pub(4)])).json.tenant, { id: "beta", accounts: [pub(3), pub(4)], locked: false });
  assert.deepEqual(await list(), [["alpha", false], ["beta", false]]);
});

test("[C-D6] beta's tree lists an account that is not beta's: beta staff get 404 on /t/beta/sec/* (the page /t/beta/ still 200), an admin still gets 200", async () => {
  const t = await setupRoots();
  const c = await people(t);
  t.assets.files["/t/beta/_accounts.json"] = JSON.stringify([pub(3), pub(4)]);
  t.resetCaches();
  assert.equal((await owner(t, "/t/beta/sec/_core.json.gz", c.sb)).status, 404);
  assert.equal((await owner(t, "/t/beta/", c.sb)).status, 200);
  assert.equal((await owner(t, "/t/beta/sec/_core.json.gz", t.tokens.owner)).status, 200);
  assert.equal((await raw(t, B, "/sec/_core.json.gz", c.b)).status, 404, "and on its own host, as before");
});

test("[C-L1] /api/me on beta's host (partner_admin, partner_viewer, staff) and on alpha's (root) host has no bases key; on the owner host staff get exactly their assigned tenants", async () => {
  const t = await setupRoots();
  const c = await people(t);
  for (const ck of [c.b, c.badmin, c.bstaff]) {
    const j = await me(t, B, { token: null, cookie: ck });
    assert.deepEqual([j.locked, "bases" in j, j.tenant.id], [false, false, "beta"]);
  }
  assert.equal("bases" in (await me(t, A, { token: null, cookie: c.a })), false);
  assert.deepEqual((await me(t, O, { token: c.sab })).bases.map((x) => x.id), ["alpha", "beta"]);
  assert.deepEqual((await me(t, O, { token: c.sb })).bases.map((x) => x.id), ["beta"]);
  assert.deepEqual((await me(t, O, { token: t.tokens.owner })).bases, [ALL_BASE, { id: "alpha", name: "Alpha Demo", base: "" }, { id: "beta", name: "Beta Demo", base: "/t/beta" }]);   // plan 3b: All on top, admin only
  const l = await setup({ files: rootsSite() });
  assert.equal("bases" in (await me(l, O, { token: l.tokens.owner })), false, "legacy mode");
});

test("[C-D6] owner host /api/me bases: the root tenant first, then partners in tenant id order, even when a partner id sorts before the root's (admin, staff of root + partners); staff without the root keep id order", async () => {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "aa-demo", name: "AA Demo", host: "aa-demo.example.test", accounts: [pub(4)] }]);
  await seedUser(t.db, { email: "staff-all@example.test", role: "staff", tenants: ["beta", "aa-demo", "alpha"] });
  await seedUser(t.db, { email: "staff-two@example.test", role: "staff", tenants: ["beta", "aa-demo"] });
  t.resetCaches();
  const ids = async (token) => (await me(t, O, { token })).bases.map((x) => [x.id, x.base]);
  const all = [["alpha", ""], ["aa-demo", "/t/aa-demo"], ["beta", "/t/beta"]];
  assert.deepEqual(await ids(t.tokens.owner), [["all", "/t/all"], ...all]);   // plan 3b: the owner's All companies on top
  assert.deepEqual(await ids(await signJwt(t.key, claims("staff-all@example.test"))), all);
  assert.deepEqual(await ids(await signJwt(t.key, claims("staff-two@example.test"))), all.slice(1));
});

test("[C-L1] a beta session on alpha's host and the reverse: every /t/* and every registry path → 404 or alpha's own bytes; a partner cookie on the owner host /t/beta/* → 401", async () => {
  const t = await setupRoots();
  const c = await people(t);
  for (const p of [...ROOT_PATHS, ...TREE_PATHS]) {
    assert.equal((await raw(t, A, p, c.b)).status, 401, "beta's cookie on alpha " + p);
    assert.equal((await raw(t, B, p, c.a)).status, 401, "alpha's cookie on beta " + p);
    const own = await raw(t, A, p, c.a);
    assert.ok(own.status === 404 || own.status === 200, p);
    if (p.startsWith("/t/")) assert.equal(own.status, 404, p);
    assert.equal(/MK_BETA/.test(textOf(own.bytes)), false, p);
  }
  for (const p of TREE_PATHS.slice(0, 8)) assert.equal((await owner(t, p, null, { cookie: c.b })).status, 401, p);
});

test("[C-L2] per-root byte search: no byte any beta-host response carries holds an MK_ALPHA marker or alpha's pub ids; no alpha-host byte holds MK_BETA", async () => {
  const t = await setupRoots();
  const c = await people(t);
  const apis = ["/api/me", "/api/config/status", "/api/connect/list", "/api/review/me", "/api/marks", "/api/runner/tenants"];
  const beta = [], alpha = [];
  let ok = 0;
  for (const p of [...ROOT_PATHS, ...TREE_PATHS, ...apis]) {
    for (const ck of [c.b, c.badmin, c.bstaff]) {
      const r = await raw(t, B, p, ck);
      if (r.status === 200) ok += 1;
      beta.push(textOf(r.bytes));
    }
    alpha.push(textOf((await raw(t, A, p, c.a)).bytes));
  }
  assert.ok(ok > 60, "beta's own data is reachable");
  const b = beta.join("\n"), a = alpha.join("\n");
  assert.ok(b.includes("MK_BETA_SHARED") && a.includes("MK_ALPHA_SHARED"), "positive controls");
  for (const s of ["MK_ALPHA", ...ACCOUNTS, "MK_BETA_CODE"]) assert.equal(b.includes(s), false, s);
  for (const s of ["MK_BETA", pub(3)]) assert.equal(a.includes(s), false, s);
});

test("[C-G1] alpha (root) with beta's tree present: alpha's host and the owner root ask ASSETS the same paths and return the same bytes as with no beta", async () => {
  const run = async (tree) => {
    const t = await setupRoots();
    const c = await people(t);
    if (!tree) for (const p of Object.keys(t.assets.files)) if (p.startsWith("/t/")) delete t.assets.files[p];
    const out = [];
    for (const p of ROOT_PATHS) {
      for (const r of [await raw(t, A, p, c.a), await owner(t, p, t.tokens.owner), await owner(t, p, c.sa)]) out.push([p, r.status, textOf(r.bytes)]);
    }
    return { out, calls: t.assets.calls };
  };
  const withTree = await run(true), without = await run(false);
  assert.deepEqual(withTree.calls, without.calls);
  assert.deepEqual(withTree.out, without.out);
  assert.ok(withTree.out.filter((x) => x[1] === 200).length > 60);
});
