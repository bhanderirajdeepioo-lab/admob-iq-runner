// 📱 The installed app's start from the phone itself: GET /sw.js (the owner's host only), the page's own tag (X-Page), and the script run
// against a fake phone (its store, its network). Synthetic only. node --test
import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { setup, setupPartner, partnerCookie, seedUser, HOST } from "./harness.js";
import { SW } from "../src/sw.js";

const A = HOST.alpha, O = HOST.owner, EM = "viewer-a@example.test";
const get = (t, base, path, o = {}) => t.raw(o.method || "GET", path, { base, token: null, ...o });

test("/sw.js: the owner's signed-in host only; a partner's host, an unsigned visit and the legacy mode get none", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: EM, role: "partner_viewer", tenants: ["alpha"] });
  const r = await get(t, O, "/sw.js", { token: t.tokens.owner });
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("Content-Type"), "text/javascript; charset=utf-8");
  assert.equal(r.headers.get("Cache-Control"), "private, no-cache");
  assert.equal(Buffer.from(r.bytes).toString(), SW);
  assert.equal((await get(t, O, "/sw.js")).status, 401);
  assert.equal((await get(t, A, "/sw.js", { cookie: await partnerCookie(t.env, { email: EM, host: "alpha.example.test", tenant: "alpha" }) })).status, 404);
  assert.equal((await get(await setup(), undefined, "/sw.js")).status, 404);
});

test("X-Page: the page's own ETag under our name, on GET and HEAD, for the owner and a partner; never on a data file or without an ETag", async () => {
  const t = await setupPartner();
  await seedUser(t.db, { email: EM, role: "partner_viewer", tenants: ["alpha"] });
  const cookie = await partnerCookie(t.env, { email: EM, host: "alpha.example.test", tenant: "alpha" }), real = t.env.ASSETS.fetch;
  let tag = '"abc"';
  t.env.ASSETS.fetch = async (x) => { const r = await real.call(t.env.ASSETS, x), p = new URL(typeof x === "string" ? x : x.url).pathname, h = new Headers(r.headers);
    if (tag) h.set("ETag", tag); h.set("Content-Type", p === "/" ? "text/html" : "application/gzip"); return new Response(r.body, { status: r.status, headers: h }); };
  for (const method of ["GET", "HEAD"]) {
    assert.equal((await get(t, O, "/", { method, token: t.tokens.owner })).headers.get("X-Page"), '"abc"', method);
    assert.equal((await get(t, A, "/", { method, cookie })).headers.get("X-Page"), '"abc"', method);
  }
  assert.equal((await get(t, O, "/dashboard.json.gz", { token: t.tokens.owner })).headers.get("X-Page"), null);
  tag = null;
  assert.equal((await get(t, O, "/", { token: t.tokens.owner })).headers.get("X-Page"), null);
});

test("the script: the app's own address from the phone's copy; anything else, no copy or no store = the network, untouched", async () => {
  const on = {}, net = [];
  let copy = "PHONE", broken = false;
  vm.runInNewContext(SW, { URL, addEventListener: (k, f) => { on[k] = f; }, skipWaiting: () => "skip", clients: { claim: () => "claim" },
    caches: { open: async (n) => { assert.equal(n, "iq-page"); if (broken) throw new Error("SecurityError"); return { match: async (u) => (u === "/" ? copy : undefined) }; } },
    fetch: async (r) => { net.push(r.url); return "NET"; } });
  const ask = async (url, mode = "navigate") => { let a = "left alone"; on.fetch({ request: { url: O + url, mode }, respondWith: (p) => { a = p; } }); return a; };
  assert.equal(await ask("/"), "PHONE");
  assert.equal(await ask("/#home/all/overview"), "PHONE");
  for (const [u, m] of [["/?in"], ["/t/beta/"], ["/cdn-cgi/access/logout"], ["/", "cors"], ["/", "same-origin"], ["/dashboard_new.json.gz", "cors"], ["/api/me", "cors"]]) assert.equal(await ask(u, m), "left alone", u + " " + m);
  assert.deepEqual(net, []);
  copy = undefined;
  assert.equal(await ask("/"), "NET");
  broken = true;
  assert.equal(await ask("/"), "NET");
  assert.equal(net.length, 2);
  let w; on.activate({ waitUntil: (p) => { w = p; } });
  assert.deepEqual([on.install(), w], ["skip", "claim"]);
});
