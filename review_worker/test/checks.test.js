// 🔎 Check now answers through the Worker (/api/checks, /api/checks/mark): owner only (staff, viewers and partner hosts
// get 404, also for the check_<app> site files), CSRF, every validator, one entry per (app, line), undo, a conflicting
// write re-read (no answer lost), a broken file writes nothing, the size cap, "by" never leaves. Synthetic data. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupPartner, seedUser, partnerCookie, partnerSite, testKey, OWNER } from "./harness.js";
import { claims, signJwt } from "./jwt.js";
import { CK_MSG, CHECKS_MAX_BYTES } from "../src/checks.js";

const REPO = "example-owner/example-config";
const TOKEN = "ghp_TEST" + "only" + "y".repeat(20);
const GH_ENV = { GITHUB_TOKEN: TOKEN, CONFIG_REPO: REPO };
const APP = "a1a1a1a1a1a1", APP2 = "b2b2b2b2b2b2";
const FILE = "/check_" + APP + ".json.gz";
const A = "https://alpha.example.test";
const GOOD = { app: APP, line: "e:ab12:2026-01-05", ans: "right" };
const mark = (o) => ({ app: APP2, line: "stop:*", ans: "ours", by: "x@example.test", at: "2026-01-01T00:00:00Z", ...o });
const fileOf = (marks) => JSON.stringify({ v: 1, marks });

/** A fake contents API for config/check_marks.json; races[i] is written by someone else just before the i-th PUT. */
function fakeGitHub(tt, { text = null, races = [] } = {}) {
  const gh = { text, sha: text === null ? null : "a".repeat(40), puts: 0, calls: 0 };
  let n = 0;
  const newSha = () => (++n).toString(16).padStart(40, "c");
  tt.mock.method(globalThis, "fetch", async (input, init = {}) => {
    gh.calls++;
    assert.equal(String(input.url || input), `https://api.github.com/repos/${REPO}/contents/config/check_marks.json`);
    if ((init.method || "GET") === "GET") {
      if (gh.text === null) return new Response("{}", { status: 404 });
      return Response.json({ sha: gh.sha, encoding: "base64", content: Buffer.from(gh.text).toString("base64") });
    }
    gh.puts++;
    const body = JSON.parse(init.body);
    const race = races.shift();
    if (race) {
      gh.text = fileOf([...(gh.text === null ? [] : JSON.parse(gh.text).marks), race]);
      gh.sha = newSha();
    }
    if ((gh.sha || null) !== (body.sha || null)) return new Response("{}", { status: 409 });
    gh.text = Buffer.from(body.content, "base64").toString();
    gh.sha = newSha();
    return Response.json({ commit: { sha: newSha() } });
  });
  gh.marks = () => (gh.text === null ? [] : JSON.parse(gh.text).marks);
  return gh;
}

async function ck() {
  const t = await setupPartner({ env: GH_ENV, files: { ...partnerSite(), [FILE]: "MK_CHECK", ["/t/beta" + FILE]: "MK_CHECK_B" } });
  t.list = (opt = {}) => t.call("GET", "/api/checks", { token: t.tokens.owner, ...opt });
  t.send = (body, opt = {}) => t.call("POST", "/api/checks/mark", { token: t.tokens.owner, ...opt, body });
  t.log = () => t.db.q("SELECT who, file, result FROM config_log ORDER BY rowid");
  return t;
}

test("checks: owner only — 401 without a login, 404 for staff / viewer / partner hosts / ?t=, API and site file alike", async (tt) => {
  const gh = fakeGitHub(tt);
  const t = await ck();
  const key = await testKey();
  const toks = [];
  for (const [email, role] of [["staff@example.test", "staff"], ["viewer@example.test", "partner_viewer"]]) {
    await seedUser(t.db, { email, role, tenants: ["alpha", "beta"] });
    toks.push(await signJwt(key, claims(email)));
  }
  // control: this staff login is a real one on the owner host
  assert.equal((await t.call("GET", "/api/me", { token: toks[0] })).status, 200);
  for (const token of toks) {
    for (const r of [await t.list({ token }), await t.send(GOOD, { token }), await t.call("GET", "/api/checks/mark", { token })]) {
      assert.equal(r.status, 404, r.text);
    }
    for (const p of [FILE, "/check%5F" + APP + ".json.gz", "/t/beta" + FILE]) assert.equal((await t.call("GET", p, { token })).status, 404, p);
  }
  const cookie = await partnerCookie(t.env, { email: "admin-a@example.test", host: "alpha.example.test", tenant: "alpha" });
  await seedUser(t.db, { email: "admin-a@example.test", role: "partner_admin", tenants: ["alpha"] });
  for (const [m, p] of [["GET", "/api/checks"], ["POST", "/api/checks/mark"], ["GET", FILE]]) {
    const r = await t.call(m, p, { base: A, token: null, cookie, ...(m === "POST" ? { body: GOOD, origin: A } : {}) });
    assert.equal(r.status, 404, `${m} ${p}: ${r.text}`);
  }
  assert.equal((await t.list({ token: null })).status, 401);
  assert.equal((await t.send(GOOD, { token: null })).status, 401);
  assert.equal((await t.call("GET", FILE, { token: null })).status, 401);
  assert.equal((await t.list({ token: t.tokens.team })).status, 404, "a login with no user row");
  assert.equal((await t.call("GET", "/api/checks?t=beta", { token: t.tokens.owner })).status, 404);
  assert.equal((await t.send(GOOD, { token: t.tokens.owner, origin: "https://evil.example.test" })).status, 403);
  assert.equal((await t.send(GOOD, { ct: "text/plain" })).status, 415);
  assert.equal((await t.call("GET", "/api/checks/mark", { token: t.tokens.owner })).status, 405);
  assert.equal((await t.call("GET", "/api/checks/nope", { token: t.tokens.owner })).status, 404);
  assert.equal((await t.call("GET", "/t/beta" + FILE, { token: t.tokens.owner })).status, 404, "no company tree, owner too");
  assert.equal(gh.calls, 0);
  const own = await t.call("GET", FILE, { token: t.tokens.owner });
  assert.deepEqual([own.status, own.text], [200, "MK_CHECK"]);
});

test("checks: validation — good bodies save, bad ones are 400 with the field and never reach GitHub", async (tt) => {
  const gh = fakeGitHub(tt);
  const t = await ck();
  const countries = Array.from({ length: 41 }, (_, i) => (i < 26 ? "A" : "B") + String.fromCharCode(65 + (i % 26)));
  const good = [GOOD, { ...GOOD, line: "e:abcdefgh:2024-02-29", ans: "wrong" }, { ...GOOD, line: "stop:*", ans: "ours" },
    { ...GOOD, line: "half:IN", ans: "right" }, { ...GOOD, line: "stop:DE.+", ans: "ours" }, { ...GOOD, line: "half:+", ans: "none" }, { ...GOOD, line: "start:KE.ZM", ans: "ours" }, { ...GOOD, line: "raise:" + countries.slice(0, 40).join("."), ans: "wrong" },
    { ...GOOD, line: "trial:45", ans: "t15" }, { ...GOOD, line: "trial:720", ans: "tend" }, { ...GOOD, line: "trial:90", ans: "t30" }];
  for (const b of good) assert.equal((await t.send(b)).status, 200, JSON.stringify(b));
  const puts = gh.puts;
  const bad = [
    [{ ...GOOD, by: "x@example.test" }, "by"], [{ ...GOOD, app: "A1A1A1A1A1A1" }, "app"], [{ ...GOOD, app: "a1" }, "app"],
    [{ line: GOOD.line, ans: "right" }, "app"],
    ...["e:a:2026-01-05", "e:abcdefghi:2026-01-05", "e:AB:2026-01-05", "e:ab:2026-02-30", "e:ab:2026-1-5", "stop:", "stop:in",
      "stop:IND", "stop:IN.IN", "stop:IN.", "stop:*.IN", "stop:+.+", "stop:DE+", "pause:IN", "start:", "start:ke", "raise:" + countries.join("."), "trial:44", "trial:721",
      "trial:045", "trial:60.5", "x", 5, undefined].map((line) => [{ ...GOOD, line }, "line"]),
    [{ ...GOOD, ans: "yes" }, "ans"], [{ ...GOOD, ans: "t15" }, "ans"], [{ ...GOOD, line: "trial:60", ans: "right" }, "ans"],
    [{ app: APP, line: "stop:*" }, "ans"],
  ];
  for (const [b, field] of bad) {
    const r = await t.send(b);
    assert.deepEqual([r.status, r.json.field], [400, field], JSON.stringify(b));
  }
  assert.equal(gh.puts, puts);
});

test("checks: the last answer replaces the older one and moves to the end; none undoes; 'by' never leaves", async (tt) => {
  const gh = fakeGitHub(tt);
  const t = await ck();
  assert.deepEqual((await t.list()).json, { marks: [] });
  await t.send(GOOD);
  await t.send({ ...GOOD, app: APP2 });
  let r = await t.send({ ...GOOD, ans: "wrong" });
  assert.deepEqual(r.json.marks.map((m) => [m.app, m.ans]), [[APP2, "right"], [APP, "wrong"]]);
  assert.deepEqual(Object.keys(r.json.marks[0]), ["app", "line", "ans", "at"]);
  assert.match(r.json.marks[0].at, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/);
  assert.equal(gh.marks()[1].by, OWNER);
  const got = await t.list();
  assert.deepEqual(got.json.marks, r.json.marks);
  assert.ok(!(got.text + r.text).includes(OWNER));
  r = await t.send({ ...GOOD, ans: "none" });
  assert.deepEqual(r.json.marks.map((m) => m.app), [APP2]);
  assert.deepEqual(gh.marks().map((m) => m.app), [APP2]);
  const puts = gh.puts;
  assert.equal((await t.send({ ...GOOD, ans: "none" })).status, 200);
  assert.equal(gh.puts, puts, "nothing to undo: no commit");
  assert.deepEqual(t.log()[0], { who: OWNER, file: "check_marks", result: "ok" });
});

test("checks: a conflicting write is re-read (the other answer survives); a broken file writes nothing", async (tt) => {
  let gh = fakeGitHub(tt, { races: [mark()] });
  let t = await ck();
  const r = await t.send(GOOD);
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(gh.marks().map((m) => m.app), [APP2, APP]);
  assert.equal(gh.puts, 2);
  for (const text of ["{nope", JSON.stringify({ v: 2, marks: [] }), fileOf([1])]) {
    tt.mock.restoreAll();
    gh = fakeGitHub(tt, { text });
    t = await ck();
    const x = await t.send(GOOD);
    assert.deepEqual([x.status, x.json], [409, { error: "checks_broken", msg: CK_MSG.checks_broken }], text);
    assert.equal((await t.list()).status, 409);
    assert.deepEqual([gh.puts, gh.text], [0, text]);
    assert.equal(t.log().at(-1).result, "checks_broken");
  }
});

test("checks: over 256 KiB the oldest answers are dropped, never a trial's", async (tt) => {
  const many = [mark({ line: "trial:60", ans: "t15" })];
  for (let i = 0; i < 3000; i++) many.push(mark({ line: `e:c${i}:2026-01-01` }));
  const gh = fakeGitHub(tt, { text: fileOf(many) });
  const t = await ck();
  const r = await t.send(GOOD);
  assert.equal(r.status, 200, r.text);
  assert.ok(Buffer.byteLength(gh.text) <= CHECKS_MAX_BYTES);
  const lines = gh.marks().map((m) => m.line);
  assert.equal(lines[0], "trial:60");
  assert.equal(lines.at(-1), GOOD.line);
  assert.equal(lines.at(-2), "e:c2999:2026-01-01");
  assert.ok(!lines.includes("e:c0:2026-01-01"));
});
