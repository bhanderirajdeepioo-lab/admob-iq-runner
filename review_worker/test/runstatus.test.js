// D17 (C-P10): the run status's two fixed rules stay equal to the code they describe. node --test
// The build's stage list (admob_iq/build_static.py) and cron-worker's partner schedule (cron-worker/worker.js + wrangler.toml)
// are read as they are; GitHub's dispatch API is a fetch mock (nothing leaves the machine).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { RUN_STEPS, nextRunAt, runLines } from "../src/tenant.js";

const ROOT = new URL("../../", import.meta.url);

test("[C-P10] the Worker's stage list is the build's top-level stage clock order (build_static.py _sc.step), each with a label", () => {
  const src = readFileSync(new URL("admob_iq/build_static.py", ROOT), "utf8");
  const fn = (name) => /^def [^]*?(?=^[^\s)])/m.exec(src.slice(src.indexOf(`\ndef ${name}(`) + 1) + "\n#")[0];
  // the day files are made by a function of their own (a numbers pass makes them too): their steps stand where build() calls it
  const whole = fn("build").replace(/^ +_day_files\(/m, () => fn("_day_files"));
  const build = [...whole.matchAll(/_sc\.step\("([a-z0-9_]+)"\)/g)].map((m) => m[1]);
  assert.ok(build.length >= 20, "the build's steps were found");
  assert.deepEqual(RUN_STEPS.map((s) => s[0]), build);
  for (const [name, label] of RUN_STEPS) assert.match(label, /^[A-Z][A-Za-z0-9' ]{3,40}$/, name);
  // every name is also in the stage clock's allow-list (the only names STAGE_NOW_FILE can hold)
  const clock = readFileSync(new URL("admob_iq/stage_clock.py", ROOT), "utf8");
  const stages = clock.slice(clock.indexOf("STAGES = ("), clock.indexOf("_ALLOWED ="));
  for (const [name] of RUN_STEPS) assert.ok(stages.includes(`"${name}"`), name);
});

test("[C-P10] the next run is cron-worker's partner tick: its every-30-minutes cron dispatches partner.yml on the :00 UTC tick only; nextRunAt(now) = the first such tick after now", async (tc) => {
  const toml = readFileSync(new URL("cron-worker/wrangler.toml", ROOT), "utf8");
  assert.deepEqual(/^crons = (\[.*\])$/m.exec(toml).slice(1).map((x) => JSON.parse(x)), [["*/30 * * * *"]]);
  const sent = [];
  tc.mock.method(globalThis, "fetch", async (url) => { sent.push(String(url)); return new Response(null, { status: 204 }); });
  tc.mock.method(console, "log", () => {});
  const cron = (await import(new URL("cron-worker/worker.js", ROOT))).default;
  const t0 = Date.UTC(2026, 11, 4), M30 = 30 * 60000, ticks = [];
  for (let at = t0; at < t0 + 2 * 86400000; at += M30) {   // every tick of "*/30 * * * *" for two days
    sent.length = 0;
    const waits = [];
    await cron.scheduled({ scheduledTime: at }, {}, { waitUntil: (p) => waits.push(p) });
    await Promise.all(waits);
    if (sent.some((u) => u.endsWith("/actions/workflows/partner.yml/dispatches"))) ticks.push(at);
  }
  assert.equal(ticks.length, 48, "once an hour");
  for (let now = t0; now < t0 + 2 * 86400000 - 3600000; now += 7 * 60000 + 13000) {
    assert.equal(nextRunAt(now), ticks.find((x) => x > now), new Date(now).toISOString());
  }
  // shown in IST (:00 UTC = :30 IST)
  assert.deepEqual(runLines(null, Date.UTC(2026, 11, 4, 23, 59)), ["Abhi tak koi run nahi chala.", "Agla run: 05:30 IST (har ghante :30 IST pe)"]);
});
