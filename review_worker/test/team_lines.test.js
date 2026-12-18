// D35 T2: the team's lines (team.js "T2", spec §3): the build's Gira check weeks / fell releases of a held app become lines on
// read; the review holder answers (✅ Theek / 🔻 Gira after every part), the senior weighs, the owner decides; the owner's counts.
// Synthetic only: invented login IDs and names, fake 12-hex keys, days relative to today. node --test.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import { gzipSync } from "node:zlib";
import { setupRoots, rootsSite, OWNER, K } from "./harness.js";
import { signJwt, claims } from "./jwt.js";
import { hashPassword } from "../src/teamauth.js";
import { istDay } from "../src/db.js";

const P1 = "asha", P2 = "ravi", P3 = "neha", P4 = "mohan", GONE = "old-member";   // login IDs (P2 + P4: juniors of P1)
const NAMES = { [K.a]: "Zeta Demo Photo", [K.b]: "Alpha Demo Notes", [K.c]: "Mid Demo Clock", [K.d]: "Other Demo Cam" };
const HASH = await hashPassword("test-pass-23");
const DAY = 864e5, IST = 330 * 60000;
const iso = (ms) => new Date(ms).toISOString();
const add = (d, n) => new Date(Date.parse(d + "T00:00:00Z") + n * DAY).toISOString().slice(0, 10);
const TODAY = istDay(iso(Date.now()));
const due = (d) => `${add(d, 2)}T18:29:59.999Z`;                     // 23:59:59.999 IST two days after d
const WK0 = add(TODAY, -12), WK1 = add(WK0, -7), WK2 = add(WK0, -14), WK3 = add(WK0, -21);   // the check week: its line day = yesterday
const G = (drop, ud) => ({ res: "gira", np: 60, wp: 60 - drop, drop, mix: drop - 0.2, tr: 1.1, ag: 1, nb: 2, ud, se: 0.5, n: 1, st: "permission", std: 3.1, cc: "IN", ccd: 4.2 });
const R = (res) => ({ res, n: 0, st: null, std: null, cc: null, ccd: null, np: 60, wp: 59, drop: 1 });
const U = (v, d, res) => ({ v, d, res, b: 60, a: res === "fell" ? 52 : 61, dl: res === "fell" ? -8 : 1, tr: 1, ag: 1, nb: 2, fin: true });
const UPD = [U("2.1.0", add(TODAY, -5), "fell"), U("2.0.9", add(TODAY, -9), "rose"), U("2.0.8", add(TODAY, -12), "normal"), U("2.0.7", add(TODAY, -1), "wait"),
  { v: "2.0.6", d: add(TODAY, -20), res: "na", why: "traffic" }, U("1.0.0", add(TODAY, -40), "fell")];
// K.a: Gira this week and the week before (+ every other result, every update result); K.b: Gira but nobody's Review; K.c: no
// Gira week, the week rules' other results; K.d: Gira a week ago (its holder got the app today)
const CHK = {
  [K.a]: [G(5, 300), [{ wk: WK1, w: G(3, 1000) }, { wk: WK2, w: R("theek") }, { wk: WK3, w: R("data") }], UPD],
  [K.b]: [G(4, 500), [], null],
  [K.c]: [R("new"), [{ wk: WK1, w: R("small") }, { wk: WK2, w: R("screens") }, { wk: WK3, w: R("fell") }], [U("3.0.0", add(TODAY, -6), "rose")]],
  [K.d]: [R("traffic"), [{ wk: WK1, w: G(2.5, 200) }], null],
};
const gz = (v) => gzipSync(JSON.stringify(v));
function teamSite() {
  const files = rootsSite();
  files["/team/build.json"] = JSON.stringify({ v: 1, built_at: "2026-12-17T03:30:00Z" });
  for (const k of Object.keys(NAMES)) {
    const [w, wks, upd] = CHK[k];
    files[`/team/fo_${k}.json.gz`] = gz({ v: 1, key: k, td: TODAY, tz: "Asia/Kolkata", id: { name: NAMES[k], acct: "Demo Acct", icon: "icon-" + k },
      app: { app_id: k, app: NAMES[k], days: [] }, sum: { app_id: k, chk: { td: TODAY, wk: WK0, w, upd, day: {} } }, wks });
    for (const f of ["cc", "ads"]) files[`/team/firstopen_${f}_${k}.json.gz`] = gz({ app_id: k });
  }
  return files;
}
const person = (t, id, name, o = {}) => t.db.sqlite.prepare("INSERT INTO tm_people (email, name, senior, money, disabled, created_at, created_by, pass_hash) VALUES (?,?,?,0,?,?,?,?)")
  .run(id, name, o.senior || null, o.disabled || 0, "2026-11-01T00:00:00Z", OWNER, HASH);
const grant = (t, id, key, mode, at = iso(Date.now() - 30 * DAY)) => t.db.sqlite.prepare(
  "INSERT OR REPLACE INTO tm_access (email, app_key, feat, mode, name, set_by, set_at) VALUES (?,?,'firstopen',?,?,?,?)").run(id, key, mode, NAMES[key] || null, OWNER, at);
const sha = (s) => createHash("sha256").update(s).digest("hex");
function sessionFor(t, id) {
  const tok = randomBytes(32).toString("base64url");
  t.db.sqlite.prepare("INSERT INTO tm_sessions (token_hash, email, created_at, expires_at, renewed_at) VALUES (?,?,?,?,?)")
    .run(sha(tok), id, iso(Date.now()), iso(Date.now() + 30 * DAY), iso(Date.now()));
  return "__Host-tm=" + tok;
}
/** P1 (review K.a, view K.b; senior of P2 and P4), P2 (review K.c, view K.a), P3 (review K.d from today), P4 (no app), GONE (removed). */
async function setupLines() {
  const t = await setupRoots({ files: teamSite() });
  person(t, P1, "Asha Demo");
  person(t, P2, "Ravi Demo", { senior: P1 });
  person(t, P3, "Neha Demo");
  person(t, P4, "Mohan Demo", { senior: P1 });
  person(t, GONE, "Old Demo", { disabled: 1 });
  grant(t, P1, K.a, "review");
  grant(t, P1, K.b, "view");
  grant(t, P2, K.c, "review");
  grant(t, P2, K.a, "view");
  grant(t, P3, K.d, "review", iso(Date.now()));
  t.c = Object.fromEntries([P1, P2, P3, P4].map((p) => [p, sessionFor(t, p)]));
  t.tokens.staff = await signJwt(t.key, claims("staff-t@example.test"));
  return t;
}
const tm = (t, p, method, path, body) => t.call(method, "/team/api/" + path, { token: null, cookie: t.c[p], ...(body === undefined ? {} : { body }) });
const admin = (t, name, body, token = t.tokens.owner) => t.call(body === undefined ? "GET" : "POST", "/api/team/admin/" + name, { token, body });
const rows = (t, where = "1") => t.db.q(`SELECT * FROM tm_lines WHERE ${where} ORDER BY id`);
const acts = (t, a) => t.db.sqlite.prepare("SELECT actor, act, line_id, detail FROM tm_actions WHERE act = ? ORDER BY id").all(a);
const PARTS = ["card", "week", "screens", "countries"];
const SNAP = { ck: [60, 55, -5], lo: WK0, hi: add(WK0, 6), rows: [["ALL", 1200, 55.1], ["IN", 700, 52.3], ["--", 500, 59]] };
const ans = (line, o = {}) => ({ line, ans: "theek", note: "", parts: PARTS, secs: 75, snap: SNAP, ...o });
const lineOf = (t, name) => t.db.sqlite.prepare("SELECT id FROM tm_lines WHERE line = ?").get(name).id;

test("[C-T8] lines = the held apps' Gira check weeks (this one + the 3 before) and fell releases of the last 28 days; idempotent; sorted", async () => {
  const t = await setupLines();
  const r = await tm(t, P1, "GET", "lines");
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("Cache-Control"), "private, no-store");
  // weekly by drop × users/day (3 × 1000 before 5 × 300), then the update line; nothing for theek / data weeks, rose / normal /
  // wait / na releases, a fell release older than 28 days, K.b (nobody's Review), K.c (no Gira)
  assert.deepEqual(r.json.lines.map((l) => [l.kind, l.ref, l.day, l.due, l.late]), [
    ["week", WK1, add(WK1, 11), due(add(TODAY, -8)), true],
    ["week", WK0, add(WK0, 11), due(add(TODAY, -1)), false],
    ["upd", "2.1.0", add(TODAY, -2), due(add(TODAY, -2)), false]]);
  assert.deepEqual(r.json.lines[1], { id: r.json.lines[1].id, key: K.a, name: NAMES[K.a], acct: "Demo Acct", icon: "icon-" + K.a, kind: "week", ref: WK0,
    day: add(TODAY, -1), due: due(add(TODAY, -1)), sys: { res: "gira", st: "permission", cc: "IN", np: 60, wp: 55, drop: 5, mix: 4.8, tr: 1.1, ag: 1, nb: 2, ud: 300, se: 0.5, n: 1, std: 3.1, ccd: 4.2 }, late: false });
  assert.deepEqual(r.json.lines[2].sys, { res: "fell", v: "2.1.0", d: add(TODAY, -5), fin: true, b: 60, a: 52, dl: -8, tr: 1, ag: 1, nb: 2 });
  assert.deepEqual(rows(t).map((l) => [l.line, l.email, l.feat, l.test]), [[`u:${K.a}:2.1.0`, P1, "firstopen", 0], [`w:${K.a}:${WK1}`, P1, "firstopen", 0], [`w:${K.a}:${WK0}`, P1, "firstopen", 0]]);
  // read again (and by others, and the owner's page): the same lines, no second "made"
  for (const p of [P1, P2, P1]) assert.equal((await tm(t, p, "GET", "lines")).status, 200);
  assert.equal((await admin(t, "lines")).status, 200);
  assert.equal(rows(t).length, 4, "+ K.d's Gira week, made by the owner's read");
  assert.equal(acts(t, "made").length, 4);
  assert.deepEqual((await tm(t, P1, "GET", "lines")).json.lines.map((l) => l.id), r.json.lines.map((l) => l.id));
  // P2 (K.c: no Gira; K.a: view only) has no line; P4 (no app) neither
  assert.deepEqual((await tm(t, P2, "GET", "lines")).json.lines, []);
  assert.deepEqual((await tm(t, P4, "GET", "lines")).json.lines, []);
});

test("[C-T8] the due rule: line day + 2, 23:59:59 IST — or from the day the holder got the app (never late on an older line)", async () => {
  const t = await setupLines();
  const r = await tm(t, P3, "GET", "lines");
  // K.d's Gira week ended 8 days ago, P3 got the app today: due = today + 2 days, not late
  assert.deepEqual(r.json.lines.map((l) => [l.ref, l.day, l.due, l.late]), [[WK1, add(TODAY, -8), due(TODAY), false]]);
  assert.match(due("2026-12-18"), /^2026-12-20T18:29:59\.999Z$/);
  assert.equal(new Date(Date.parse(due("2026-12-18")) + IST).toISOString(), "2026-12-20T23:59:59.999Z", "23:59:59.999 IST");
});

test("[C-T8] a holder change moves only the open lines (the new holder's clock starts today; late stays the old holder's); no holder → nobody", async () => {
  const t = await setupLines();
  await tm(t, P1, "GET", "lines");
  const up = lineOf(t, `u:${K.a}:2.1.0`);
  assert.equal((await tm(t, P1, "POST", "answer", ans(up))).status, 200);
  t.db.sqlite.prepare("DELETE FROM tm_access WHERE email = ? AND app_key = ?").run(P1, K.a);
  grant(t, P3, K.a, "review", iso(Date.now()));
  const r = await tm(t, P3, "GET", "lines");
  assert.deepEqual(r.json.lines.map((l) => [l.key, l.ref, l.due, l.late]), [
    [K.a, WK1, due(TODAY), false], [K.a, WK0, due(TODAY), false], [K.d, WK1, due(TODAY), false]]);
  assert.deepEqual(acts(t, "moved").map((a) => [a.line_id, JSON.parse(a.detail)]), [
    [lineOf(t, `w:${K.a}:${WK1}`), { from: P1, to: P3, late: 1 }], [lineOf(t, `w:${K.a}:${WK0}`), { from: P1, to: P3, late: 0 }]]);
  assert.deepEqual(rows(t, `id = ${up}`).map((l) => [l.email, l.ans_by]), [[P1, P1]], "an answered line stays where it was answered");
  assert.equal((await tm(t, P1, "GET", "lines")).json.lines.length, 0, "P1 lost K.a: its lines (even the answered one) leave P1's list");
  t.db.sqlite.prepare("DELETE FROM tm_access WHERE email = ? AND app_key = ?").run(P3, K.a);
  const o = await admin(t, "lines");
  assert.deepEqual(rows(t, `app_key = '${K.a}' AND ans IS NULL`).map((l) => l.email), [null, null]);
  assert.equal(o.json.today.nobody, 2);
  assert.deepEqual(o.json.lines.filter((l) => l.key === K.a && !l.ans).map((l) => [l.ref, l.tag, l.who]).sort(), [[WK0, "nobody", ""], [WK1, "nobody", ""]].sort());
});

test("[C-T8] a person whose last Review app turns View sees none of its lines; that read moves the open lines away (nobody)", async () => {
  const t = await setupLines();
  await tm(t, P1, "GET", "lines");
  const open = rows(t, `app_key = '${K.a}' AND ans IS NULL`).length;
  assert.ok(open >= 2 && rows(t, `app_key = '${K.a}' AND ans IS NULL`).every((l) => l.email === P1));
  t.db.sqlite.prepare("UPDATE tm_access SET mode = 'view' WHERE email = ? AND app_key = ?").run(P1, K.a);   // K.a was P1's only Review app
  assert.deepEqual((await tm(t, P1, "GET", "lines")).json.lines, [], "view-only: no lines");
  assert.deepEqual(rows(t, `app_key = '${K.a}' AND ans IS NULL`).map((l) => l.email), Array(open).fill(null), "moved to nobody on this read");
});

test("[C-T9] an answer: own open line, every part, Gira = screen + country, note ≤ 500, snap ≤ 2 KB of fixed keys; one tm_actions row", async () => {
  const t = await setupLines();
  await tm(t, P1, "GET", "lines");
  await admin(t, "lines");
  const [w0, w1, up, wd] = [`w:${K.a}:${WK0}`, `w:${K.a}:${WK1}`, `u:${K.a}:2.1.0`, `w:${K.d}:${WK1}`].map((x) => lineOf(t, x));
  const bad = async (body, status, field, who = P1) => {
    const r = await tm(t, who, "POST", "answer", body);
    assert.equal(r.status, status, JSON.stringify(body).slice(0, 80) + " → " + r.text);
    if (field) assert.equal(r.json.field, field);
  };
  await bad(ans(w0, { ans: "maybe" }), 400, "ans");
  await bad(ans(w0, { parts: ["card", "week", "screens"] }), 400, "parts");
  await bad(ans(w0, { parts: [...PARTS, "version"] }), 400, "parts");
  await bad(ans(w0, { note: "x".repeat(501) }), 400, "note");
  await bad(ans(w0, { ans: "gira" }), 400, "screen");
  await bad(ans(w0, { ans: "gira", screen: "permission" }), 400, "cc");
  await bad(ans(w0, { ans: "gira", screen: "<img src=x>", cc: "IN" }), 400, "screen");
  await bad(ans(w0, { ans: "gira", screen: "home", cc: "in" }), 400, "cc");
  await bad(ans(w0, { screen: "home" }), 400, "screen");
  await bad(ans(w0, { snap: { ...SNAP, extra: 1 } }), 400, "snap");
  await bad(ans(w0, { snap: { ...SNAP, rows: [["<b>", 1, 2]] } }), 400, "snap");
  await bad(ans(w0, { snap: { ...SNAP, ck: ["55%"] } }), 400, "snap");
  const snapBytes = (n) => {   // a snap of the right shape, exactly n bytes
    const x = { ck: [0, 0, 0], lo: WK0, hi: add(WK0, 6), rows: [] }, len = () => Buffer.byteLength(JSON.stringify(x));
    while (len() + 60 < n) x.rows.push(["IN", 1e20, 1e20]);
    for (let i = 0; i < 3 && len() < n; i++) x.ck[i] = 10 ** Math.min(20, n - len());
    assert.equal(len(), n);
    return x;
  };
  await bad(ans(w0, { snap: snapBytes(2049) }), 400, "snap");
  await bad(ans(wd), 403, null);                                    // another person's line
  await bad(ans(999), 404, null);
  await bad(ans(w0), 403, null, P2);                                // P2 views K.a only
  await bad(ans(w0), 403, null, P4);
  assert.equal(acts(t, "answer").length, 0);
  // a 500-character note is fine; Gira with its screen + country
  const g = await tm(t, P1, "POST", "answer", ans(w0, { ans: "gira", screen: "permission", cc: "IN", note: "ण".repeat(500) }));
  assert.equal(g.status, 200, g.text);
  await bad(ans(w0), 409, null);                                    // closed
  assert.equal((await tm(t, P1, "POST", "answer", ans(w1, { ans: "gira", screen: "home", cc: "--", snap: snapBytes(2048) }))).status, 200);
  assert.equal((await tm(t, P1, "POST", "answer", ans(up))).status, 200);
  const L = rows(t, `id = ${w0}`)[0];
  assert.deepEqual([L.ans, L.ans_by, L.ans_note.length, JSON.parse(L.ans_extra)], ["gira", P1, 500, { screen: "permission", cc: "IN", parts: PARTS, secs: 75, snap: SNAP }]);
  assert.deepEqual(acts(t, "answer").map((a) => [a.actor, a.line_id, JSON.parse(a.detail)]), [[P1, w0, { ans: "gira", secs: 75 }], [P1, w1, { ans: "gira", secs: 75 }], [P1, up, { ans: "theek", secs: 75 }]]);
  // My list: the answered lines (newest first), with what was said
  const my = (await tm(t, P1, "GET", "lines")).json.lines;
  assert.deepEqual(my.map((l) => [l.ref, l.ans, l.screen, l.cc]), [["2.1.0", "theek", null, null], [WK1, "gira", "home", "--"], [WK0, "gira", "permission", "IN"]]);
  assert.equal(my[1].late, true, "answered after its due");
  // a view-only person: no lines anywhere, and a GET on answer is 405
  assert.equal((await tm(t, P1, "GET", "answer")).status, 405);
  // the review row gone between the read and the answer: nothing saved
  t.db.sqlite.prepare("DELETE FROM tm_access WHERE email = ? AND app_key = ?").run(P3, K.d);
  await bad(ans(wd), 403, null, P3);
});

test("[C-T10] the senior: only their juniors' answered lines (names, never login IDs), the app viewable only while the line waits; their word once, with a note", async () => {
  const t = await setupLines();
  await tm(t, P1, "GET", "lines");
  // P2 (junior of P1) gets K.d's line by a move, answers it Gira; P3 has no senior: their answer goes to the owner at once
  t.db.sqlite.prepare("DELETE FROM tm_access WHERE email = ?").run(P3);
  grant(t, P2, K.d, "review", iso(Date.now()));
  const wd = (await tm(t, P2, "GET", "lines")).json.lines[0].id;
  // the senior cannot view K.d before the answer
  assert.equal((await t.call("GET", `/team/firstopen_cc_${K.d}.json.gz`, { token: null, cookie: t.c[P1] })).status, 404);
  assert.equal((await tm(t, P2, "POST", "answer", ans(wd, { ans: "gira", screen: "language", cc: "BR", note: "<script>alert(1)</script>" }))).status, 200);
  const s = await tm(t, P1, "GET", "senior");
  assert.equal(s.status, 200);
  assert.deepEqual(s.json.lines.map((l) => [l.id, l.key, l.who, l.ans, l.screen, l.cc, l.note, l.sen]), [[wd, K.d, "Ravi Demo", "gira", "language", "BR", "<script>alert(1)</script>", null]]);
  assert.ok(!s.text.includes(P2) && !s.text.includes(`"${P1}"`), "no login ID in the senior's answer");
  assert.deepEqual(s.json.lines[0].snap, SNAP);
  // derived view: K.d's First open files + K.d in me / the composed file, as view
  assert.equal((await t.call("GET", `/team/firstopen_cc_${K.d}.json.gz`, { token: null, cookie: t.c[P1] })).status, 200);
  const me = (await tm(t, P1, "GET", "me")).json;
  assert.deepEqual(me.apps.map((a) => [a.key, a.feats.firstopen]), [[K.b, "view"], [K.d, "view"], [K.a, "review"]]);
  assert.equal((await tm(t, P2, "GET", "senior")).json.lines.length, 0, "P2 has no junior");
  assert.equal((await tm(t, P3, "POST", "senior", { line: wd, sen: "raj", note: "x" })).status, 403, "not their junior");
  assert.equal((await tm(t, P2, "POST", "senior", { line: wd, sen: "raj", note: "x" })).status, 403, "never one's own line");
  for (const [b, f] of [[{ line: wd, sen: "raj", note: "" }, "note"], [{ line: wd, sen: "later", note: "x" }, "sen"], [{ line: wd, sen: "raj", note: "y".repeat(501) }, "note"]]) {
    const r = await tm(t, P1, "POST", "senior", b);
    assert.equal(r.status, 400);
    assert.equal(r.json.field, f);
  }
  assert.equal((await tm(t, P1, "POST", "senior", { line: wd, sen: "normal", note: "Ye app me aksar hota hai" })).status, 200);
  assert.equal((await tm(t, P1, "POST", "senior", { line: wd, sen: "raj", note: "again" })).status, 409);
  assert.deepEqual(acts(t, "senior").map((a) => [a.actor, a.line_id, JSON.parse(a.detail)]), [[P1, wd, { sen: "normal" }]]);
  // after the word: the derived view ends; the line stays in the senior's list (own word, 14 days)
  assert.equal((await t.call("GET", `/team/firstopen_cc_${K.d}.json.gz`, { token: null, cookie: t.c[P1] })).status, 404);
  assert.deepEqual((await tm(t, P1, "GET", "senior")).json.lines.map((l) => [l.id, l.sen, l.sen_note]), [[wd, "normal", "Ye app me aksar hota hai"]]);
  // the owner: senior said normal but the person Gira → "alag jawab" (information), not at the owner
  const o = (await admin(t, "lines")).json;
  assert.deepEqual(o.lines.filter((l) => l.id === wd).map((l) => [l.tag, l.who, l.sname]), [["alag", "Ravi Demo", "Asha Demo"]]);
  // no senior → at the owner at once; a removed senior → at the owner
  const w0 = lineOf(t, `w:${K.a}:${WK0}`);
  assert.equal((await tm(t, P1, "POST", "answer", ans(w0))).status, 200);
  assert.ok((await admin(t, "lines")).json.lines.some((l) => l.id === w0 && l.tag === "raj"), "P1 has no senior");
  t.db.sqlite.prepare("UPDATE tm_people SET senior = ? WHERE email = ?").run(P3, P4);
  t.db.sqlite.prepare("DELETE FROM tm_access WHERE email = ? AND app_key = ?").run(P1, K.a);
  grant(t, P4, K.a, "review", iso(Date.now()));
  const w1 = (await tm(t, P4, "GET", "lines")).json.lines.find((l) => l.ref === WK1).id;
  assert.equal((await tm(t, P4, "POST", "answer", ans(w1, { ans: "gira", screen: "home", cc: "--" }))).status, 200);
  assert.ok(!(await admin(t, "lines")).json.lines.some((l) => l.id === w1 && l.tag === "raj"), "P4's senior P3 is live: not at the owner yet");
  t.db.sqlite.prepare("UPDATE tm_people SET disabled = 1 WHERE email = ?").run(P3);
  assert.ok((await admin(t, "lines")).json.lines.some((l) => l.id === w1 && l.tag === "raj"), "P4's senior removed: at the owner");
});

test("[C-T11] the owner decides (Theek / Kaam / Band; Kaam and Band with a note) only lines at the owner; only the owner", async () => {
  const t = await setupLines();
  await tm(t, P1, "GET", "lines");
  const w0 = lineOf(t, `w:${K.a}:${WK0}`), w1 = lineOf(t, `w:${K.a}:${WK1}`);
  assert.equal((await tm(t, P1, "POST", "answer", ans(w0, { ans: "gira", screen: "home", cc: "IN" }))).status, 200);
  for (const [b, f] of [[{ line: w0, dec: "kaam", note: "" }, "note"], [{ line: w0, dec: "band" }, "note"], [{ line: w0, dec: "maybe", note: "x" }, "dec"], [{ line: w1, dec: "theek" }, "line"]]) {
    const r = await admin(t, "decide", b);
    assert.equal(r.status, 400, JSON.stringify(b));
    assert.equal(r.json.field, f);
  }
  assert.equal((await admin(t, "decide", { line: w0, dec: "kaam" }, t.tokens.staff)).status, 403, "staff");
  assert.equal((await t.call("POST", "/api/team/admin/decide", { token: null, cookie: t.c[P1], body: { line: w0, dec: "theek" } })).status, 401, "a team login");
  const r = await admin(t, "decide", { line: w0, dec: "kaam", note: "Dev ko Permission screen dikhao" });
  assert.equal(r.status, 200);
  assert.deepEqual(r.json.lines.filter((l) => l.id === w0).map((l) => [l.tag, l.dec, l.dec_note]), [["done", "kaam", "Dev ko Permission screen dikhao"]]);
  assert.equal((await admin(t, "decide", { line: w0, dec: "theek" })).status, 400, "decided once");
  // a junior's answer waits for their live senior first: not the owner's yet (400 line) — after the senior sends it, it is
  const u0 = lineOf(t, `u:${K.a}:2.1.0`);
  t.db.sqlite.prepare("UPDATE tm_lines SET ans = 'gira', ans_by = ?, ans_at = ?, ans_extra = '{}', email = ? WHERE id = ?").run(P2, iso(Date.now()), P2, u0);
  const early = await admin(t, "decide", { line: u0, dec: "theek" });
  assert.deepEqual([early.status, early.json.field], [400, "line"], "waiting for the senior");
  assert.equal((await tm(t, P1, "POST", "senior", { line: u0, sen: "raj", note: "Raj dekhein" })).status, 200);
  assert.equal((await admin(t, "decide", { line: u0, dec: "kaam", note: "Owner only: Language text badlo" })).status, 200, "sent to the owner");
  // the senior still sees the line they sent (14 days), never the owner's decision or note
  const sl = await tm(t, P1, "GET", "senior"), su = sl.json.lines.find((l) => l.id === u0);
  assert.ok(su && su.sen === "raj" && !("dec" in su) && !("dec_note" in su) && !("dec_at" in su) && !sl.text.includes("Owner only"), "the owner's word stays the owner's");
  assert.deepEqual(acts(t, "decide").map((a) => [a.actor, a.line_id, JSON.parse(a.detail)]), [[OWNER, w0, { dec: "kaam" }], [OWNER, u0, { dec: "kaam" }]]);
});

test("[C-T11] the owner's counts = a recompute over tm_lines / tm_actions (today, at the owner, late, per person's last 7 days)", async () => {
  const t = await setupLines();
  await admin(t, "lines");
  const id = (n) => lineOf(t, n);
  // seed every state: answered in time / late, senior late, senior said normal / raj, decided, overruled, a moved-late line
  const now = Date.now(), H = 36e5;
  const set = (i, o) => t.db.sqlite.prepare(`UPDATE tm_lines SET ${Object.keys(o).map((k) => k + " = ?").join(", ")} WHERE id = ?`).run(...Object.values(o), i);
  set(id(`w:${K.a}:${WK1}`), { ans: "gira", ans_by: P1, ans_at: iso(now - 50 * H), ans_extra: "{}" });
  set(id(`w:${K.a}:${WK0}`), { ans: "theek", ans_by: P1, ans_at: iso(now - 2 * H), ans_extra: "{}", dec: "band", dec_by: OWNER, dec_at: iso(now - H), dec_note: "x" });
  set(id(`u:${K.a}:2.1.0`), { ans: "gira", ans_by: P2, ans_at: iso(now - 3 * H), ans_extra: "{}", sen: "normal", sen_by: P1, sen_at: iso(now - H), sen_note: "n", email: P2 });
  set(id(`w:${K.d}:${WK1}`), { ans: "gira", ans_by: P2, ans_at: iso(now - 72 * H), ans_extra: "{}", email: P2 });
  t.db.sqlite.prepare("INSERT INTO tm_lines (line, app_key, feat, kind, ref, line_day, due_at, sys, email, made_at) VALUES (?,?,?,?,?,?,?,?,?,?)")
    .run(`w:${K.b}:${WK0}`, K.b, "firstopen", "week", WK0, add(WK0, 11), iso(now - 5 * H), "{}", null, iso(now - 30 * H));
  t.db.sqlite.prepare("INSERT INTO tm_actions (at, actor, act, line_id, detail) VALUES (?,?,?,?,?)").run(iso(now), "system", "moved", id(`w:${K.b}:${WK0}`), JSON.stringify({ from: P3, to: null, late: 1 }));
  t.db.sqlite.prepare("UPDATE tm_access SET mode = 'view' WHERE app_key = ?").run(K.d);   // K.d's line stays answered, no holder
  // three open lines held by P2 (K.c): one past its due (late), two not yet due (so "late" ≠ "not late" in number)
  for (const [v, due] of [["9.9.1", now - H], ["9.9.2", now + 30 * H], ["9.9.3", now + 40 * H]]) t.db.sqlite.prepare("INSERT INTO tm_lines (line, app_key, feat, kind, ref, line_day, due_at, sys, email, made_at) VALUES (?,?,?,?,?,?,?,?,?,?)")
    .run(`u:${K.c}:${v}`, K.c, "firstopen", "upd", v, add(WK0, 3), iso(due), "{}", P2, iso(now - 30 * H));
  const heldOpen = t.db.q("SELECT id FROM tm_lines WHERE ans IS NULL AND email IS NOT NULL ORDER BY id");
  const o = (await admin(t, "lines")).json;
  // the recompute (plain JS over the rows)
  const L = t.db.q("SELECT * FROM tm_lines WHERE test = 0"), nowIso = o.now, today = istDay(nowIso);
  const t0 = new Date(Date.parse(today + "T00:00:00Z") - IST).toISOString(), w0 = new Date(Date.parse(add(today, -6) + "T00:00:00Z") - IST).toISOString();
  const people = t.db.q("SELECT email, name, senior, disabled FROM tm_people");
  const P = Object.fromEntries(people.map((p) => [p.email, p]));
  const live = (l) => { const j = P[l.ans_by]; return !!(j && !j.disabled && j.senior && P[j.senior] && !P[j.senior].disabled); };
  const senDue = (l) => new Date(Date.parse(add(istDay(l.ans_at), 2) + "T00:00:00Z") - IST).toISOString();
  assert.deepEqual(o.today, {
    lines: L.length, made: L.filter((l) => l.made_at >= t0).length, answered: L.filter((l) => l.ans_at && l.ans_at >= t0).length,
    open: L.filter((l) => !l.ans).length, late_person: L.filter((l) => !l.ans && l.email && l.due_at < nowIso).length,
    late_senior: L.filter((l) => l.ans && !l.sen && !l.dec && live(l) && senDue(l) <= nowIso).length, nobody: L.filter((l) => !l.ans && !l.email).length });
  assert.ok(o.today.late_senior >= 1 && o.today.nobody === 1 && o.today.late_person === 1 && heldOpen.length === 3, JSON.stringify([o.today, heldOpen.length]));
  const ML = t.db.q("SELECT line_id, detail, at FROM tm_actions WHERE act = 'moved'").filter((a) => a.at >= w0).map((a) => [a.line_id, JSON.parse(a.detail)]).filter(([, d]) => d.late === 1);
  const over = (l) => (l.sen === "normal" && l.ans === "gira") || (l.sen === "raj" && l.ans === "theek") || (l.dec === "theek" && l.ans === "gira") || (["kaam", "band"].includes(l.dec) && l.ans === "theek");
  const exp = people.filter((p) => !p.disabled).sort((a, b) => (a.name < b.name ? -1 : 1)).map((p) => {
    // the last 7 IST days by event: answers in them, moves away when late in them, open lines held now (an old line answered today counts)
    const ml = (l) => ML.some(([i, d]) => i === l.id && d.from === p.email);
    const mine = L.filter((l) => l.ans_by === p.email && l.ans_at >= w0);
    const hrs = mine.map((l) => Math.max(0, (Date.parse(l.ans_at) - (Date.parse(l.due_at) + 1 - 3 * DAY)) / 36e5)).sort((a, b) => a - b);
    const m = hrs.length ? (hrs.length % 2 ? hrs[(hrs.length - 1) / 2] : (hrs[hrs.length / 2 - 1] + hrs[hrs.length / 2]) / 2) : null;
    return { name: p.name, lines: L.filter((l) => mine.includes(l) || (!l.ans && l.email === p.email) || ml(l)).length, answered: mine.length,
      late: L.filter((l) => (mine.includes(l) && l.ans_at > l.due_at) || (!l.ans && l.email === p.email && l.due_at < nowIso) || ml(l)).length,
      overruled: mine.filter(over).length, median_h: m == null ? null : Math.round(10 * m) / 10 };
  });
  assert.deepEqual(o.per, exp);
  assert.ok(o.per.filter((x) => x.overruled === 1).length === 2 && o.per.some((x) => x.late >= 1), "the seed reaches overruled and late");
  // the owner's lists: K.d (no live senior? P2's senior P1 is live → not at the owner; senior said normal + Gira → alag)
  assert.deepEqual(o.lines.map((l) => [l.ref, l.key, l.tag]).sort(), [
    ["2.1.0", K.a, "alag"], [WK0, K.a, "done"], [WK0, K.b, "nobody"], [WK1, K.a, "raj"], [WK1, K.d, "senlate"], ["9.9.1", K.c, "late"]].sort());
});

test("[C-T8] many lines at once (30 held apps × 4 Gira weeks + 2 fell releases): one read makes them all and every call stays inside the D1 Free budget (50 statements)", async () => {
  const keys = Array.from({ length: 30 }, (_, i) => (0xf00000000000 + i).toString(16));
  const files = teamSite();
  for (const k of keys) {
    files[`/team/fo_${k}.json.gz`] = gz({ v: 1, key: k, td: TODAY, tz: "Asia/Kolkata", id: { name: "Demo " + k }, app: { app_id: k, app: "Demo " + k, days: [] },
      sum: { app_id: k, chk: { td: TODAY, wk: WK0, w: G(3, 400), upd: [U("4.0.1", add(TODAY, -4), "fell"), U("4.0.0", add(TODAY, -9), "fell")], day: {} } },
      wks: [WK1, WK2, WK3].map((wk) => ({ wk, w: G(2.5, 300) })) });
  }
  const t = await setupRoots({ files });
  person(t, P1, "Asha Demo");
  person(t, P2, "Ravi Demo", { senior: P1 });
  for (const k of keys) grant(t, P2, k, "review");
  t.c = { [P1]: sessionFor(t, P1), [P2]: sessionFor(t, P2) };
  const cost = async (fn) => {
    t.resetCaches();
    const n0 = t.db.statements.length, r = await fn();
    assert.equal(r.status, 200, r.text);
    return [t.db.statements.length - n0, r];
  };
  const [n1, r1] = await cost(() => admin(t, "lines"));
  assert.equal(t.db.q("SELECT count(*) AS n FROM tm_lines")[0].n, 180);
  assert.equal(t.db.q("SELECT count(*) AS n FROM tm_actions WHERE act = 'made'")[0].n, 180);
  assert.equal(r1.json.today.open, 180);
  const [n2, r2] = await cost(() => tm(t, P2, "GET", "lines"));
  assert.equal(r2.json.lines.length, 180);
  t.db.sqlite.prepare("DELETE FROM tm_access WHERE email = ?").run(P2);   // every line loses its holder at once
  const [n3] = await cost(() => admin(t, "lines"));
  assert.equal(t.db.q("SELECT count(*) AS n FROM tm_actions WHERE act = 'moved'")[0].n, 180);
  const [n4] = await cost(() => tm(t, P1, "GET", "senior"));
  for (const n of [n1, n2, n3, n4]) assert.ok(n <= 50, `${n} D1 statements`);
});
