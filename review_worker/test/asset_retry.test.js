// One retry when the asset server answers 5xx (GET/HEAD only); the retried response still gets the owner/partner headers.
import { test } from "node:test";
import assert from "node:assert/strict";
import { setup, setupRoots, ORIGIN } from "./harness.js";

/** Replace ASSETS with a scripted binding: statuses are answered in order, the last one repeats. */
function script(t, statuses) {
  const calls = [];
  t.env.ASSETS = { async fetch(input) {
    calls.push(typeof input === "string" ? input : input.url);
    const st = statuses[Math.min(calls.length - 1, statuses.length - 1)];
    return new Response(st === 200 ? "ok-bytes" : "x", { status: st });
  } };
  return calls;
}
function warns(fn) {
  const seen = [], orig = console.warn;
  console.warn = (...a) => seen.push(a);
  return fn().finally(() => { console.warn = orig; }).then((r) => ({ r, seen }));
}
const get = (t, m = "GET", path = "/dashboard.json.gz") => t.raw(m, path, { token: null });

test("500 then 200 -> 200, two asset calls, one warn with only the status", async () => {
  const t = await setup();
  const calls = script(t, [500, 200]);
  const { r, seen } = await warns(() => get(t));
  assert.equal(r.status, 200);
  assert.equal(calls.length, 2);
  assert.deepEqual(seen, [["review-api: asset retry", 500]]);
});

test("500 then 500 -> 500 after exactly two calls", async () => {
  const t = await setup();
  const calls = script(t, [500, 500]);
  const { r } = await warns(() => get(t));
  assert.equal(r.status, 500);
  assert.equal(calls.length, 2);
});

test("404 and 200 are not retried", async () => {
  for (const st of [404, 200]) {
    const t = await setup();
    const calls = script(t, [st]);
    const { r, seen } = await warns(() => get(t));
    assert.equal(r.status, st);
    assert.equal(calls.length, 1);
    assert.equal(seen.length, 0);
  }
});

test("HEAD 503 then 200 is retried", async () => {
  const t = await setup();
  const calls = script(t, [503, 200]);
  const { r } = await warns(() => get(t, "HEAD"));
  assert.equal(r.status, 200);
  assert.equal(calls.length, 2);
});

test("owner host: the retried response still carries the asset headers", async () => {
  const t = await setupRoots();
  const calls = script(t, [500, 200]);
  const { r } = await warns(() => t.raw("GET", "/dashboard.json.gz", { base: ORIGIN, token: t.tokens.owner }));
  assert.equal(r.status, 200);
  assert.equal(calls.filter((u) => u.endsWith("/dashboard.json.gz")).length, 2);
  assert.match(r.headers.get("X-Robots-Tag"), /noindex/);
});

test("a 5xx whose body stream already failed is cancelled without an unhandled rejection", async () => {
  const t = await setup();
  let n = 0;
  t.env.ASSETS = { async fetch() {
    n++;
    if (n === 1) return new Response(new ReadableStream({ start(c) { c.error(new Error("broken read")); } }), { status: 500 });
    return new Response("ok-bytes", { status: 200 });
  } };
  const unhandled = [], on = (e) => unhandled.push(e);
  process.on("unhandledRejection", on);
  try {
    const { r } = await warns(() => get(t));
    assert.equal(r.status, 200);
    await new Promise((res) => setTimeout(res, 20));   // a rejected cancel() surfaces after a tick
    assert.deepEqual(unhandled, []);
  } finally { process.off("unhandledRejection", on); }
});
