// cron-worker/worker.js (the hourly dispatcher): the :00 tick of the */30 cron also dispatches partner.yml; the :30
// tick and the Worker URL only refresh.yml. GitHub is a fake (fetch mocked); the token is synthetic. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import cron from "../../cron-worker/worker.js";

const ENV = { GH_TOKEN: "fake-gh-token-for-tests" };
// sha256 of the root refresh dispatch URL as worker.js has it today: pins the repo path without writing it here
const REFRESH_URL_SHA256 = "FhAK8abu8bECPvNEN-XY7RXhXuFF8PSK0HMvL7YCc9c";   // base64url

function fakeGitHub(tc) {
  const g = { calls: [], logs: [] };
  tc.mock.method(globalThis, "fetch", async (u, init = {}) => {
    const h = new Headers(init.headers);
    g.calls.push({ url: String(u), method: init.method, body: init.body, auth: h.get("authorization"), headers: Object.fromEntries(h) });
    return new Response(null, { status: 204 });
  });
  tc.mock.method(console, "log", (...a) => void g.logs.push(a.join(" ")));
  return g;
}

async function tick(iso) {
  const work = [];
  await cron.scheduled({ scheduledTime: Date.parse(iso), cron: "*/30 * * * *" }, ENV, { waitUntil: (p) => void work.push(p) });
  await Promise.all(work);
}

test("cron: the :00 tick dispatches refresh.yml and partner.yml; the :30 tick and the fetch() handler only refresh.yml", async (tc) => {
  const g = fakeGitHub(tc);
  await tick("2026-11-30T05:00:00.000Z");
  assert.equal(g.calls.length, 2);
  assert.ok(g.calls[0].url.endsWith("/actions/workflows/refresh.yml/dispatches"), g.calls[0].url);
  assert.ok(g.calls[1].url.endsWith("/actions/workflows/partner.yml/dispatches"), g.calls[1].url);
  assert.equal(g.calls[0].url.replace("refresh.yml", "partner.yml"), g.calls[1].url, "the same repo path");
  for (const c of g.calls) assert.deepEqual([c.method, JSON.parse(c.body), c.auth], ["POST", { ref: "main" }, "token " + ENV.GH_TOKEN]);
  assert.equal(new URL(g.calls[0].url).origin, "https://api.github.com");
  assert.match(new URL(g.calls[0].url).pathname, /^\/repos\/[^/]+\/[^/]+\/actions\/workflows\/refresh\.yml\/dispatches$/);
  assert.equal(createHash("sha256").update(g.calls[0].url).digest("base64url"), REFRESH_URL_SHA256, "the root refresh URL is unchanged");
  for (const c of g.calls) assert.deepEqual(c.headers, { authorization: "token " + ENV.GH_TOKEN, accept: "application/vnd.github+json",
    "user-agent": "admob-iq-cron-worker", "content-type": "application/json" });
  assert.deepEqual(g.logs, ["refresh triggered OK", "partners triggered OK"]);

  g.calls.length = 0;
  g.logs.length = 0;
  await tick("2026-11-30T05:30:00.000Z");
  assert.deepEqual(g.calls.map((c) => c.url.split("/").slice(-2).join("/")), ["refresh.yml/dispatches"]);
  assert.deepEqual(g.logs, ["refresh triggered OK"]);

  g.calls.length = 0;
  g.logs.length = 0;
  const res = await cron.fetch(new Request("https://cron.example.test/"), ENV, {});
  assert.equal(await res.text(), "AdMob IQ refresh triggered OK");
  assert.deepEqual(g.calls.map((c) => c.url.split("/").slice(-2).join("/")), ["refresh.yml/dispatches"]);
  assert.deepEqual(g.logs, ["refresh triggered OK"]);
});
