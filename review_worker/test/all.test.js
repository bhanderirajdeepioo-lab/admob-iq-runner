// All companies (plan 3b): the owner's /t/all/ page through the real Worker entry. All has no tree of its own; the Worker only
// lists it for the owner, reserves its id and keeps one store of All's own '*' 📌/📅 marks. node --test.
// Synthetic only: tenants alpha (the root) / beta (its own tree), hosts *.example.test.
import test from "node:test";
import assert from "node:assert/strict";
import { setup, setupRoots, rootsSite, partnerCookie, seedTenants, seedUser, HOST, ORIGIN, PARTNER_ENV, TENANTS, ACCOUNTS, pub } from "./harness.js";
import { signJwt, claims } from "./jwt.js";
import { istDay } from "../src/db.js";

const O = ORIGIN, B = HOST.beta;
const ALL = { id: "all", name: "All companies (HELSY)", base: "/t/all" };
const me = async (t, opt) => (await t.call("GET", "/api/me", opt)).json;
const owner = (t, path, token) => t.raw("GET", path, { base: O, token });
const DAY = () => istDay(new Date().toISOString());

async function staff(t, email, tenants) {
  await seedUser(t.db, { email, role: "staff", tenants });
  return signJwt(t.key, claims(email));
}

test("[C-A5][C-A16] /api/me: All companies on top only for the owner with 2+ dashboards; staff, one dashboard and partner hosts never get it", async () => {
  const t = await setupRoots();
  const j = await me(t, { token: t.tokens.owner });
  assert.deepEqual(j.bases[0], ALL);
  assert.deepEqual(j.bases.map((x) => x.id), ["all", "alpha", "beta"]);
  assert.equal(j.ro, false);
  const sab = await staff(t, "staff-ab@example.test", ["alpha", "beta"]);
  assert.deepEqual((await me(t, { token: sab })).bases.map((x) => x.id), ["alpha", "beta"], "staff of every company: no All");
  await seedUser(t.db, { email: "viewer-b@example.test", role: "partner_viewer", tenants: ["beta"] });
  const ck = await partnerCookie(t.env, { email: "viewer-b@example.test", host: "beta.example.test", tenant: "beta" });
  assert.equal("bases" in (await me(t, { base: B, token: null, cookie: ck })), false, "a partner host: no dropdown at all");
  // the root tenant alone: one dashboard, nothing to join
  const one = await setup({ files: rootsSite(), env: PARTNER_ENV });
  await seedTenants(one.db, [{ ...TENANTS[0], accounts: ACCOUNTS }]);
  assert.deepEqual((await me(one, { token: one.tokens.owner })).bases.map((x) => x.id), ["alpha"]);
});

test("[C-A5] POST tenants refuses the id 'all' (400 id); any other free id still works", async () => {
  const t = await setupRoots();
  const add = (id) => t.call("POST", "/api/admin/tenants", { token: t.tokens.owner, body: { id, name: "X Demo", host: id + "-x.example.test" } });
  const r = await add("all");
  assert.deepEqual([r.status, r.json.field], [400, "id"]);
  assert.equal(t.db.q("SELECT id FROM tenants WHERE id = 'all'").length, 0);
  assert.equal((await add("allx")).status, 200);
});

test("[C-A5][C-A18] owner host /t/all/: the owner gets the page code and no data file (no All tree); staff get 404 everywhere under /t/all/", async () => {
  const t = await setupRoots();
  const page = await owner(t, "/t/all/", t.tokens.owner);
  assert.equal(page.status, 200);
  assert.equal(Buffer.from(page.bytes).toString("utf8"), rootsSite()["/index.html"]);
  assert.equal((await owner(t, "/t/all", t.tokens.owner)).status, 301);
  for (const p of ["/t/all/dashboard.json.gz", "/t/all/selected_apps.json", "/t/all/review/index.json", "/t/all/_accounts.json"]) {
    assert.equal((await owner(t, p, t.tokens.owner)).status, 404, "owner " + p);
  }
  const sab = await staff(t, "staff-ab@example.test", ["alpha", "beta"]);
  for (const p of ["/t/all/", "/t/all/index.html", "/t/all/dashboard.json.gz", "/t/all/sec/_core.json.gz"]) {
    assert.equal((await owner(t, p, sab)).status, 404, "staff " + p);
  }
});

test("[C-A5] a partner host: every /t/all/* path is 404", async () => {
  const t = await setupRoots();
  await seedUser(t.db, { email: "viewer-b@example.test", role: "partner_viewer", tenants: ["beta"] });
  const ck = await partnerCookie(t.env, { email: "viewer-b@example.test", host: "beta.example.test", tenant: "beta" });
  for (const p of ["/t/all/", "/t/all/index.html", "/t/all/dashboard.json.gz", "/t/all/sec/_core.json.gz", "/t/all/review/index.json"]) {
    assert.equal((await t.raw("GET", p, { base: B, token: null, cookie: ck })).status, 404, p);
  }
});

test("[C-A5] ?t=all: marks take it only from the owner and only for '*' marks (All's own t_all__ store); review / levels / config refuse it; staff 403", async () => {
  const t = await setupRoots();
  const own = { token: t.tokens.owner };
  const g = await t.call("GET", "/api/marks?t=all", own);
  assert.equal(g.status, 200);
  const star = await t.call("POST", "/api/marks?t=all", { ...own, body: { app_id: "*", date: DAY(), name: "All pin" } });
  assert.equal(star.status, 200);
  assert.deepEqual(t.db.q('SELECT app, name FROM "t_all__cmp_marks"'), [{ app: "*", name: "All pin" }]);
  assert.equal(t.db.q("SELECT 1 AS x FROM cmp_marks").length, 0, "the root store is untouched");
  const app = await t.call("POST", "/api/marks?t=all", { ...own, body: { app_id: "ca-app-" + pub(1) + "~1", date: DAY(), name: "x" } });
  assert.deepEqual([app.status, app.json.field], [400, "app_id"]);
  const del = await t.call("POST", "/api/marks/delete?t=all", { ...own, body: { id: star.json.mark.id } });
  assert.equal(del.status, 200);
  for (const p of ["/api/review/me?t=all", "/api/levels?t=all"]) assert.equal((await t.call("GET", p, own)).status, 400, p);
  const cfg = await t.call("POST", "/api/config/save?t=all", { ...own, body: { path: "config/app_names.json", content: "{}" } });
  assert.equal(cfg.status, 400);
  const sab = await staff(t, "staff-ab@example.test", ["alpha", "beta"]);
  for (const p of ["/api/marks?t=all", "/api/review/me?t=all", "/api/levels?t=all"]) assert.equal((await t.call("GET", p, { token: sab })).status, 403, "staff " + p);
});

test("[C-A5] a tenant row with the id 'all' made before the rule is left out of every base list (never a company, never a second All), with a fault log", async () => {
  const t = await setupRoots();
  await seedTenants(t.db, [{ id: "all", name: "Old All", host: "old-all.example.test", accounts: [pub(4)] }]);
  const errs = [], ce = console.error;
  console.error = (...a) => errs.push(a.join(" "));
  try {
    const j = await me(t, { token: t.tokens.owner });
    assert.deepEqual(j.bases.map((x) => [x.id, x.base]), [["all", "/t/all"], ["alpha", ""], ["beta", "/t/beta"]]);
    assert.deepEqual(j.bases[0], ALL);
    assert.equal((await t.call("GET", "/api/review/me?t=all", { token: t.tokens.owner })).status, 400, "its store is never reached through ?t=all");
  } finally {
    console.error = ce;
  }
  assert.ok(errs.some((x) => /id all is reserved/.test(x)), errs.join("\n"));
});
