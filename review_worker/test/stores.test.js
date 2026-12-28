// Partner-wise Review / 📌 / 📅 / CPI level stores (plan §8 30 Nov, "Partner-wise alag") through the real Worker entry:
// the owner host picks a partner's store with ?t=<id>; its rows live in D1 tables "t_<id>__rv_*" / "t_<id>__cmp_*",
// its level actions in t/<id>/config/cpi_levels.json; the root tenant's store stays today's. node --test.
// Synthetic only: tenants alpha (the root) / beta / gamma, hosts *.example.test, markers MK_ROOT_… / MK_BETA_….
import test from "node:test";
import assert from "node:assert/strict";
import {
  setup, setupStores, partnerCookie, seedUser, seedTenants, TENANTS, makeIndex, K, D0, D1, D2, ORIGIN, HOST, ACCOUNTS, LABEL, BETA_LABEL, pub,
} from "./harness.js";
import { storeDb, istDay } from "../src/db.js";
import { signJwt, claims } from "./jwt.js";
import { todayIst } from "../src/levels.js";

const O = ORIGIN;   // the owner host (localhost)
const REPO = "example-owner/example-config";
const GH_ENV = { GITHUB_TOKEN: "ghp_TEST" + "only" + "z".repeat(24), CONFIG_REPO: REPO };
const CONTENTS = `https://api.github.com/repos/${REPO}/contents/`;
const LV_APP = "ca-app-pub-1001~11";
const addD = (d, n) => new Date(Date.parse(d + "T00:00:00Z") + n * 86400000).toISOString().slice(0, 10);
const TODAY = () => istDay(new Date().toISOString());
const MD = () => addD(TODAY(), -10);
const LV_FROM = () => addD(todayIst(new Date().toISOString()), -2);
const STORE_TABLES = ["rv_state", "rv_actions", "rv_notes", "rv_flags", "rv_snoozes", "cmp_marks", "cmp_marks_log", "cmp_ranges", "cmp_ranges_log"];
const b64 = (s) => Buffer.from(s, "utf8").toString("base64");
const unb64 = (s) => Buffer.from(s, "base64").toString("utf8");

let SHA_N = 0;
const newSha = () => (++SHA_N).toString(16).padStart(40, "c");

/** A fake GitHub contents API keyed by path (Map path → {text, sha}); every call recorded. Any other URL throws. */
function fakeGitHub(tc) {
  const gh = { files: new Map(), calls: [] };
  tc.mock.method(globalThis, "fetch", async (input, init = {}) => {
    const url = String(typeof input === "string" ? input : input.url);
    const method = init.method || "GET";
    gh.calls.push({ url, method });
    if (!url.startsWith(CONTENTS)) throw new TypeError("unexpected fetch");
    const path = url.slice(CONTENTS.length);
    const cur = gh.files.get(path);
    if (method === "GET") {
      if (!cur) return new Response(JSON.stringify({ message: "Not Found" }), { status: 404 });
      return new Response(JSON.stringify({ sha: cur.sha, encoding: "base64", content: b64(cur.text) }), { status: 200 });
    }
    if (method === "PUT") {
      const body = JSON.parse(init.body);
      if ((cur ? cur.sha : null) !== (body.sha || null)) return new Response("{}", { status: 409 });
      const sha = newSha(), commit = newSha();
      gh.files.set(path, { text: unb64(body.content), sha });
      return new Response(JSON.stringify({ content: { sha }, commit: { sha: commit, html_url: `https://github.com/${REPO}/commit/${commit}` } }),
        { status: cur ? 200 : 201 });
    }
    return new Response("{}", { status: 405 });
  });
  gh.puts = () => gh.calls.filter((c) => c.method === "PUT").map((c) => c.url.slice(CONTENTS.length));
  return gh;
}

/** path + "?t=<id>" (or "&t=<id>"); t null → the path unchanged (the root store). */
const tq = (path, t) => (t === null || t === undefined ? path : path + (path.includes("?") ? "&" : "?") + "t=" + t);

async function stores(tc, o = {}) {
  const gh = fakeGitHub(tc);
  const t = await setupStores({ env: GH_ENV, ...o });
  const opt = (tok) => ({ token: tok === undefined ? t.tokens.owner : tok });
  t.gh = gh;
  t.rv = (path, st, tok) => t.call("GET", tq("/api/review/" + path, st), opt(tok));
  t.rvPost = (path, body, st, tok) => t.call("POST", tq("/api/review/" + path, st), { ...opt(tok), body });
  t.marks = (st, tok) => t.call("GET", tq("/api/marks", st), opt(tok));
  t.mark = (body, st, tok) => t.call("POST", tq("/api/marks", st), { ...opt(tok), body });
  t.unmark = (body, st, tok) => t.call("POST", tq("/api/marks/delete", st), { ...opt(tok), body });
  t.levels = (st, tok) => t.call("GET", tq("/api/levels", st), opt(tok));
  t.level = (body, st, tok) => t.call("POST", tq("/api/levels/act", st), { ...opt(tok), body });
  t.rows = (tbl) => t.db.q(`SELECT * FROM "${tbl}" ORDER BY rowid`);
  t.tNames = (prefix = "t_") => t.db.q("SELECT name FROM sqlite_master WHERE name LIKE ? ESCAPE '\\' ORDER BY name", prefix.replace(/_/g, "\\_") + "%").map((r) => r.name);
  return t;
}

const cmpBody = (name) => ({ app_id: "*", name, before_from: addD(TODAY(), -30), before_to: addD(TODAY(), -20), after_from: addD(TODAY(), -10), after_to: addD(TODAY(), -1) });
const lvBody = (note) => ({ act: "auto", app: LV_APP, fam: "CPI", from: LV_FROM(), note });

/** Every read of one store, as admin: review me / day D0–D2 / calendar, marks, levels → their texts. */
async function reads(t, st) {
  const out = [];
  for (const p of ["me", `day?d=${D0}`, `day?d=${D1}`, `day?d=${D2}`, `calendar?from=${D0}&to=${D2}`]) {
    const r = await t.rv(p, st);
    assert.equal(r.status, 200, `${st} ${p}: ${r.text}`);
    out.push(r.text);
  }
  for (const r of [await t.marks(st), await t.levels(st)]) {
    assert.equal(r.status, 200, `${st}: ${r.text}`);
    out.push(r.text);
  }
  return out.join("\n");
}

test("[C-L1][C-L2] partner stores are apart: beta's review note, state, 🚩, 📌, 📅 and level action never show in the root's or gamma's answers, nor the root's in beta's", async (tc) => {
  const t = await stores(tc);
  // beta's writes (its open day D2, its card K.e), then the root's (open day D1, card K.a)
  for (const [st, d, app, mk] of [["beta", D2, K.e, "MK_BETA_"], [null, D1, K.a, "MK_ROOT_"]]) {
    for (const body of [{ act: "note", note: mk + "NOTE" }, { act: "flag", note: mk + "FLAG" }]) {
      const r = await t.rvPost("action", { d, app, live: true, ...body }, st);
      assert.equal(r.status, 200, r.text);
    }
    const m = await t.mark({ app_id: "*", date: MD(), name: mk + "MARK" }, st);
    assert.deepEqual([m.status, m.json.mark.id], [200, 1], "the first 📌 of each store has id 1");
    assert.equal((await t.mark(cmpBody(mk + "CMP"), st)).status, 200);
    const lv = await t.level(lvBody(mk + "LV"), st);
    assert.equal(lv.status, 200, lv.text);
  }
  assert.equal(t.rows("t_beta__rv_flags")[0].id, 1);
  assert.equal(t.rows("rv_flags")[0].id, 1, "the first 🚩 of each store has id 1");
  // one identical neutral mark and compare in both stores: each is new in each store (beta first for the mark, root first for the compare)
  for (const [fn, body, order] of [["mark", { app_id: "*", date: MD(), name: "SAME" }, ["beta", null]], ["mark", cmpBody("SAME"), [null, "beta"]]]) {
    for (const st of order) {
      const r = await t[fn](body, st);
      assert.deepEqual([r.status, r.json.dup], [200, false], `${st} ${r.text}`);
    }
  }
  for (const [tbl, pre] of [["cmp_marks", ""], ["cmp_ranges", ""], ["cmp_marks", "t_beta__"], ["cmp_ranges", "t_beta__"]]) {
    assert.equal(t.db.q(`SELECT COUNT(*) AS n FROM "${pre}${tbl}" WHERE name = 'SAME' AND deleted_at IS NULL`)[0].n, 1, pre + tbl);
  }
  // gamma reads first (its store is created empty), then every read of every store
  const g = await reads(t, "gamma"), root = await reads(t, null), beta = await reads(t, "beta");
  for (const mk of ["NOTE", "FLAG", "MARK", "CMP", "LV"]) {
    assert.ok(root.includes("MK_ROOT_" + mk), "positive control: the root's " + mk);
    assert.ok(beta.includes("MK_BETA_" + mk), "positive control: beta's " + mk);
  }
  assert.equal(root.includes("MK_BETA_"), false, "the root's answers hold no beta byte");
  assert.equal(beta.includes("MK_ROOT_"), false, "beta's answers hold no root byte");
  assert.equal(g.includes("MK_BETA_") || g.includes("MK_ROOT_"), false, "gamma's answers hold neither");
  assert.ok(beta.includes(`"open_day":"${D2}"`) && root.includes(`"open_day":"${D1}"`));
  // D1: each store's tables hold only its own rows; gamma's none
  const appsOf = (tbl) => [...new Set(t.rows(tbl).map((r) => r.app))];
  for (const tbl of ["rv_actions", "rv_notes", "rv_flags", "rv_state"]) {
    assert.deepEqual(appsOf("t_beta__" + tbl).filter((a) => a !== K.e), [], "t_beta__" + tbl);
    assert.deepEqual(appsOf(tbl).filter((a) => a !== K.a), [], tbl);
  }
  for (const tbl of ["cmp_marks", "cmp_ranges"]) {
    assert.deepEqual(t.rows("t_beta__" + tbl).map((r) => r.name).sort(), ["MK_BETA_" + (tbl === "cmp_marks" ? "MARK" : "CMP"), "SAME"]);
    assert.deepEqual(t.rows(tbl).map((r) => r.name).sort(), ["MK_ROOT_" + (tbl === "cmp_marks" ? "MARK" : "CMP"), "SAME"]);
  }
  for (const tbl of STORE_TABLES) assert.equal(t.rows("t_gamma__" + tbl).length, 0, "t_gamma__" + tbl);
  // GitHub: each store's level file only
  assert.deepEqual(t.gh.puts(), ["t/beta/config/cpi_levels.json", "config/cpi_levels.json"]);
  assert.ok(t.gh.files.get("t/beta/config/cpi_levels.json").text.includes("MK_BETA_LV"));
  assert.equal(t.gh.files.get("t/beta/config/cpi_levels.json").text.includes("MK_ROOT_"), false);
  assert.equal(t.gh.files.get("config/cpi_levels.json").text.includes("MK_BETA_"), false);
  // the levels cache is one slot per dir: root GET → beta GET + write → root GET: no GitHub call for the root, its own actions
  const rootIds = JSON.parse(t.gh.files.get("config/cpi_levels.json").text).actions.map((a) => a.id);
  t.resetCaches();
  assert.deepEqual((await t.levels(null)).json.actions.map((a) => a.id), rootIds);
  const n0 = t.gh.calls.length;
  assert.equal((await t.levels("beta")).status, 200);
  assert.equal((await t.level(lvBody("MK_BETA_LV2"), "beta")).status, 200);
  const r2 = await t.levels(null);
  assert.deepEqual(r2.json.actions.map((a) => a.id), rootIds, "the root's actions right after a beta write");
  assert.equal(t.gh.calls.slice(n0).some((c) => c.url === CONTENTS + "config/cpi_levels.json"), false, "the root's slot served it");
  assert.equal(r2.text.includes("MK_BETA_"), false);
  // lv_log is shared: a partner's act carries its id
  assert.deepEqual(t.db.q("SELECT act FROM lv_log ORDER BY id").map((r) => r.act), ["beta/auto", "auto", "beta/auto"]);
  // same ids, other store: decide / delete / note_edit on #1 touch only the named store
  const snap = (pre) => Object.fromEntries(["rv_flags", "cmp_marks", "rv_notes"].map((x) => [x, t.rows(pre + x)]));
  const root0 = snap("");
  assert.equal((await t.rvPost("decide", { flag_id: 1, decision: "theek" }, "beta")).status, 200);
  assert.equal((await t.unmark({ id: 1 }, "beta")).status, 200);
  assert.equal((await t.rvPost("action", { d: D2, act: "note_edit", app: K.e, note_id: 1, note: "MK_BETA_EDIT" }, "beta")).status, 200);
  assert.deepEqual(snap(""), root0, "beta's #1 writes leave the root's rows as they were");
  assert.equal(t.rows("rv_flags")[0].status, "open");
  assert.notEqual(t.rows("t_beta__rv_flags")[0].status, "open");
  assert.ok(t.rows("t_beta__cmp_marks")[0].deleted_at);
  assert.equal(t.rows("cmp_marks")[0].deleted_at, null);
  const beta0 = snap("t_beta__");
  assert.equal((await t.rvPost("decide", { flag_id: 1, decision: "theek" })).status, 200);
  assert.equal((await t.unmark({ id: 1 })).status, 200);
  assert.equal((await t.rvPost("action", { d: D1, act: "note_edit", app: K.a, note_id: 1, note: "MK_ROOT_EDIT" })).status, 200);
  assert.deepEqual(snap("t_beta__"), beta0, "the root's #1 writes leave beta's rows as they were");
  assert.notEqual(t.rows("rv_flags")[0].status, "open");
  assert.equal(t.rows("t_beta__rv_notes").some((r) => r.text.includes("MK_ROOT_")), false);
});

test("[C-L1] a store's cards are its own: on ?t=beta an app key only on the root's cards (K.a) → 400 app, K.e → 200; on the root K.e → 400 app; every review handler on ?t=beta reads /t/beta/review/index.json, even with the root's index cached", async (tc) => {
  const t = await stores(tc);
  const betaAssets = [];
  const asBeta = async (fn) => {
    const a0 = t.assets.calls.length;
    const r = await fn();
    betaAssets.push(...t.assets.calls.slice(a0));
    return r;
  };
  // the root's slot warm, then beta right after (no resetCaches between)
  assert.equal((await t.rv("me", null)).json.open_day, D1);
  assert.equal((await asBeta(() => t.rv("me", "beta"))).json.open_day, D2);
  assert.equal((await t.rv(`day?d=${D1}`, null)).json.open_day, D1);
  assert.equal((await asBeta(() => t.rv(`day?d=${D1}`, "beta"))).json.open_day, D2);
  assert.equal((await t.rvPost("action", { d: D1, act: "ok", app: K.a, live: true }, null)).status, 200);
  const ok = await asBeta(() => t.rvPost("action", { d: D2, act: "ok", app: K.e, live: true }, "beta"));
  assert.equal(ok.status, 200, ok.text);
  assert.deepEqual(t.rows("t_beta__rv_state").map((r) => [r.day, r.app]), [[D2, K.e]]);
  // app keys are checked against the store's own cards
  const ka = await asBeta(() => t.rvPost("action", { d: D2, act: "ok", app: K.a, live: true }, "beta"));
  assert.deepEqual([ka.status, ka.json.field], [400, "app"]);
  const ke = await t.rvPost("action", { d: D1, act: "ok", app: K.e, live: true }, null);
  assert.deepEqual([ke.status, ke.json.field], [400, "app"]);
  // decide: the log day is the store's open day
  assert.equal((await t.rvPost("action", { d: D1, act: "flag", app: K.b }, null)).status, 200);
  assert.equal((await asBeta(() => t.rvPost("action", { d: D2, act: "flag", app: K.e }, "beta"))).status, 200);
  assert.equal((await t.rvPost("decide", { flag_id: 1, decision: "theek" }, null)).status, 200);
  assert.equal((await asBeta(() => t.rvPost("decide", { flag_id: 1, decision: "theek" }, "beta"))).status, 200);
  assert.equal(t.rows("rv_flags")[0].dec_day, D1);
  assert.equal(t.rows("t_beta__rv_flags")[0].dec_day, D2);
  assert.ok(betaAssets.includes("/t/beta/review/index.json"));
  assert.deepEqual(betaAssets.filter((p) => !p.startsWith("/t/beta/") && p !== "/_accounts.json"), [], "beta's requests read only beta's tree (+ the root list)");
  // the day-doc cache is per store (older-day admin fixes on D0)
  const fix = (st, app, body = { act: "ok" }) => t.rvPost("action", { d: D0, app, ...body }, st);
  const label = (tbl) => t.rows(tbl).filter((r) => r.day === D0).map((r) => r.app_label);
  assert.equal((await fix(null, K.a)).status, 200, "fills the root's D0 doc in the cache");
  const bka = await fix("beta", K.a);
  assert.deepEqual([bka.status, bka.json.field], [400, "app"]);
  assert.equal((await fix("beta", K.e)).status, 200);
  assert.equal((await fix("beta", K.e, { act: "note", note: "n1" })).status, 200);
  assert.deepEqual(label("t_beta__rv_notes"), [BETA_LABEL], "beta's own label, never the root's");
  t.resetCaches();
  assert.equal((await fix("beta", K.e, { act: "note", note: "n2" })).status, 200);
  assert.equal((await fix(null, K.e, { act: "note", note: "n3" })).status, 200);
  assert.deepEqual(label("t_beta__rv_notes"), [BETA_LABEL, BETA_LABEL]);
  assert.deepEqual(label("rv_notes"), [LABEL(K.e)], "the root's K.e takes the root's label");
});

test("[C-D6] owner host staff: staff of beta write and read beta's store with ?t=beta (action, mark, delete own mark → 200), get 403 on ?t=gamma and on the root store (no ?t=), and read and write beta's CPI levels with ?t=beta (GET, POST → 200, plan §8 O2 Team bhi; the root's levels stay admin_only); staff of the root tenant get 403 on every ?t=beta store path and today's answers without ?t=", async (tc) => {
  const t = await stores(tc);
  const sb = t.tokens.sb, sa = t.tokens.sa;
  const count = (pre) => STORE_TABLES.map((x) => t.db.q(`SELECT COUNT(*) AS n FROM sqlite_master WHERE name = ?`, pre + x)[0].n ? t.rows(pre + x).length : -1);
  const root0 = count("");
  assert.equal((await t.rv("me", "beta", sb)).status, 200);
  assert.equal((await t.rv(`day?d=${D2}`, "beta", sb)).status, 200);
  assert.equal((await t.rvPost("action", { d: D2, act: "ok", app: K.e, live: true }, "beta", sb)).status, 200);
  const m = await t.mark({ app_id: "*", date: MD(), name: "staff mark" }, "beta", sb);
  assert.equal(m.status, 200, m.text);
  assert.equal((await t.marks("beta", sb)).status, 200);
  assert.equal((await t.unmark({ id: m.json.mark.id }, "beta", sb)).status, 200);
  assert.deepEqual(t.rows("t_beta__rv_state").map((r) => r.who), ["staff-b@example.test"]);
  assert.equal(t.rows("t_beta__cmp_marks").length, 1);
  const lv = await t.levels("beta", sb);
  assert.deepEqual([lv.status, lv.json.admin, lv.json.me], [200, true, "staff-b@example.test"], lv.text);
  const la = await t.level(lvBody("MK_BETA_STAFF"), "beta", sb);
  assert.deepEqual([la.status, la.json.ok, la.json.action.by], [200, true, "staff-b@example.test"], la.text);
  assert.deepEqual(t.gh.puts(), ["t/beta/config/cpi_levels.json"], "beta's file only, never the root's");
  assert.deepEqual(t.db.q("SELECT who, act, result FROM lv_log").map((r) => [r.who, r.act, r.result]),
    [["staff-b@example.test", "beta/auto", "ok"]], "the staff email and beta's store, never a root row");
  assert.deepEqual((await t.levels(null, sb)).json.error, "forbidden", "beta's staff: the root store");
  assert.deepEqual((await t.level(lvBody("x"), null, sb)).json.error, "forbidden");
  for (const st of ["gamma", null, "", "alpha"]) {
    assert.equal((await t.levels(st, sb)).status, 403, String(st));
    assert.equal((await t.level(lvBody("x"), st, sb)).status, 403, String(st));
    assert.equal((await t.rv("me", st, sb)).status, 403, String(st));
    assert.equal((await t.rvPost("action", { d: D2, act: "ok", app: K.e }, st, sb)).status, 403, String(st));
    assert.equal((await t.marks(st, sb)).status, 403, String(st));
    assert.equal((await t.mark({ app_id: "*", date: MD(), name: "x" }, st, sb)).status, 403, String(st));
  }
  assert.equal((await t.call("GET", "/api/review/me?t", { token: sb })).status, 403, "a bare ?t names no tenant");
  const two = await t.call("GET", "/api/marks?t=beta&t=gamma", { token: sb });
  assert.deepEqual([two.status, two.json.field], [400, "t"]);
  assert.deepEqual(count(""), root0, "the root tables' rows did not change");
  assert.deepEqual(t.tNames("t_gamma__"), [], "no gamma store");
  assert.deepEqual(t.tNames("t_alpha__"), []);
  // staff of the root tenant: every ?t=beta store path 403 (and ?t=<the root's id>), today's answers without ?t=
  for (const st of ["beta", "alpha"]) {
    assert.equal((await t.rv("me", st, sa)).status, 403, st);
    assert.equal((await t.rv(`day?d=${D1}`, st, sa)).status, 403, st);
    assert.equal((await t.rv(`calendar?from=${D0}&to=${D2}`, st, sa)).status, 403, st);
    assert.equal((await t.rvPost("action", { d: D2, act: "ok", app: K.e }, st, sa)).status, 403, st);
    assert.equal((await t.rvPost("decide", { flag_id: 1, decision: "theek" }, st, sa)).status, 403, st);
    assert.equal((await t.marks(st, sa)).status, 403, st);
    assert.equal((await t.mark({ app_id: "*", date: MD(), name: "x" }, st, sa)).status, 403, st);
    assert.equal((await t.unmark({ id: 1 }, st, sa)).status, 403, st);
    assert.equal((await t.levels(st, sa)).json.error, "forbidden", st);
    assert.equal((await t.level(lvBody("x"), st, sa)).json.error, "forbidden", st);
  }
  assert.equal((await t.rv("me", null, sa)).json.open_day, D1);
  assert.equal((await t.rvPost("action", { d: D1, act: "ok", app: K.a, live: true }, null, sa)).status, 200);
  assert.equal((await t.marks(null, sa)).status, 200);
  assert.equal((await t.levels(null, sa)).json.error, "admin_only", "as today");
  const ra = await t.level(lvBody("x"), null, sa);
  assert.deepEqual([ra.status, ra.json.error], [403, "admin_only"], "the root's levels: admin-only, as today");
  assert.deepEqual(t.rows("rv_state").map((r) => [r.app, r.who]), [[K.a, "staff-a@example.test"]]);
  assert.equal(t.rows("t_beta__rv_state").length, 1, "beta's store untouched by root staff");
  assert.deepEqual(t.gh.puts(), ["t/beta/config/cpi_levels.json"], "no other level write");
  assert.deepEqual([...new Set(t.gh.calls.map((c) => c.url))], [CONTENTS + "t/beta/config/cpi_levels.json"], "every GitHub call is beta's level file");
  assert.equal(t.gh.calls.some((c) => c.url === CONTENTS + "config/cpi_levels.json"), false, "the root's level file never asked");
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM lv_log")[0].n, 1, "no other level row");
  // beta's own users on beta's host: levels stay owner-only (today's 404 not_found), with or without ?t=beta, GET and POST
  const h = HOST.beta.slice("https://".length), pck = [];
  for (const [email, role] of [["admin-b@example.test", "partner_admin"], ["viewer-b@example.test", "partner_viewer"]]) {
    await seedUser(t.db, { email, role, tenants: ["beta"] });
    pck.push(await partnerCookie(t.env, { email, host: h, tenant: "beta" }));
  }
  for (const cookie of pck) {
    for (const [method, p, body] of [["GET", "/api/levels"], ["POST", "/api/levels/act", lvBody("x")], ["GET", "/api/levels?t=beta"], ["POST", "/api/levels/act?t=beta", lvBody("x")]]) {
      const r = await t.call(method, p, { base: HOST.beta, token: null, cookie, ...(body ? { body, origin: HOST.beta } : {}) });
      assert.deepEqual([r.status, r.json.error], [404, "not_found"], `${method} ${p}: ${r.text}`);
    }
  }
  assert.deepEqual(t.gh.puts(), ["t/beta/config/cpi_levels.json"], "partner users wrote no level");
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM lv_log")[0].n, 1);
});

test("[C-D8] beta's partner_admin and partner_viewer holding an owner-host Access login get 403 forbidden on ?t=beta for GET and POST /api/levels and every /api/review/*, /api/marks* path (identify lets only staff into a partner's store); no GitHub PUT, no lv_log row, no store row", async (tc) => {
  const t = await stores(tc);
  const toks = [];
  for (const [email, role] of [["admin-b@example.test", "partner_admin"], ["viewer-b@example.test", "partner_viewer"]]) {
    await seedUser(t.db, { email, role, tenants: ["beta"] });
    toks.push(await signJwt(t.key, claims(email)));
  }
  const PATHS = [["GET", "/api/levels"], ["POST", "/api/levels/act", lvBody("MK_PARTNER_LV")], ["GET", "/api/review/me"],
    ["GET", `/api/review/day?d=${D2}`], ["GET", `/api/review/calendar?from=${D0}&to=${D2}`],
    ["POST", "/api/review/action", { d: D2, act: "ok", app: K.e, live: true }], ["POST", "/api/review/decide", { flag_id: 1, decision: "theek" }],
    ["GET", "/api/marks"], ["POST", "/api/marks", { app_id: "*", date: MD(), name: "x" }], ["POST", "/api/marks/delete", { id: 1 }]];
  const s0 = t.db.statements.length;
  for (const tok of toks) {
    for (const [method, p, body] of PATHS) {
      const r = await t.call(method, tq(p, "beta"), { token: tok, ...(body ? { body } : {}) });
      assert.deepEqual([r.status, r.json.error], [403, "forbidden"], `${method} ${p}: ${r.text}`);
    }
  }
  assert.deepEqual(t.gh.puts(), [], "no GitHub PUT");
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM lv_log")[0].n, 0, "no lv_log row");
  const written = t.db.statements.slice(s0).filter((s) => /^\s*(INSERT|UPDATE|DELETE)/i.test(s) && /(?:rv_(?!meta\b)|cmp_|lv_log)/i.test(s));
  assert.deepEqual(written, [], "no store row is written");
  assert.deepEqual(t.tNames(), [], "no t_ table is created");
  // control: beta's staff, same paths → through
  assert.equal((await t.levels("beta", t.tokens.sb)).status, 200);
  assert.equal((await t.level(lvBody("x"), "beta", t.tokens.sb)).status, 200);
  assert.equal((await t.rv("me", "beta", t.tokens.sb)).status, 200);
});

test("[C-D6] in a partner's store its staff get today's admin-only answers: a 🚩 decision → 403 admin_only, an older-day fix → 403 day_closed (that day reads writable: false), deleting another person's 📌 → 403 forbidden, nothing changed; the owner's same requests on ?t=beta → 200 (plan §8 O2)", async (tc) => {
  const t = await stores(tc);
  const sb = t.tokens.sb;
  assert.equal((await t.rvPost("action", { d: D2, act: "flag", app: K.e, live: true, note: "staff flag" }, "beta", sb)).status, 200);
  const fid = t.rows("t_beta__rv_flags")[0].id;
  const m = await t.mark({ app_id: "*", date: MD(), name: "owner mark" }, "beta");
  assert.equal(m.status, 200, m.text);
  const dec = await t.rvPost("decide", { flag_id: fid, decision: "theek" }, "beta", sb);
  assert.deepEqual([dec.status, dec.json.error], [403, "admin_only"], dec.text);
  const fix = await t.rvPost("action", { d: D1, act: "ok", app: K.e }, "beta", sb);
  assert.deepEqual([fix.status, fix.json.error], [403, "day_closed"], fix.text);
  assert.equal((await t.rv(`day?d=${D1}`, "beta", sb)).json.writable, false);
  const del = await t.unmark({ id: m.json.mark.id }, "beta", sb);
  assert.deepEqual([del.status, del.json.error], [403, "forbidden"], del.text);
  assert.deepEqual(t.rows("t_beta__rv_flags").map((f) => f.decision), [null], "the 🚩 is undecided");
  assert.deepEqual(t.rows("t_beta__rv_state").filter((r) => r.day === D1), [], "no older-day row");
  assert.deepEqual(t.rows("t_beta__cmp_marks").map((r) => r.deleted_at), [null], "the 📌 is kept");
  // control: the owner, same requests, same store
  assert.equal((await t.rv(`day?d=${D1}`, "beta")).json.writable, true);
  assert.equal((await t.rvPost("action", { d: D1, act: "ok", app: K.e }, "beta")).status, 200);
  assert.equal((await t.rvPost("decide", { flag_id: fid, decision: "theek" }, "beta")).status, 200);
  assert.equal((await t.unmark({ id: m.json.mark.id }, "beta")).status, 200);
});

test("[C-D6] a partner tree that lists a foreign account locks its store for its staff (403), not for an admin (200)", async (tc) => {
  const t = await stores(tc);
  assert.equal((await t.rv("me", "beta", t.tokens.sb)).status, 200, "positive control");
  assert.equal((await t.marks("beta", t.tokens.sb)).status, 200);
  t.assets.files["/t/beta/_accounts.json"] = JSON.stringify([pub(3), pub(8)]);
  t.resetCaches();
  for (const r of [await t.rv("me", "beta", t.tokens.sb), await t.marks("beta", t.tokens.sb),
    await t.rvPost("action", { d: D2, act: "ok", app: K.e }, "beta", t.tokens.sb), await t.levels("beta", t.tokens.sb)]) {
    assert.deepEqual([r.status, r.json.error], [403, "forbidden"]);
  }
  assert.equal((await t.rv("me", "beta")).status, 200, "an admin");
  assert.equal((await t.marks("beta")).status, 200);
  assert.equal((await t.rvPost("action", { d: D2, act: "ok", app: K.e }, "beta")).status, 200);
});

test("[C-L1] ?t= fails closed: an admin's ?t=nope, ?t=Bad, ?t=, a bare ?t, ?t=beta&t=gamma, ?t=<the root tenant's id>, ?t=beta while no tenant covers the root, and ?t=beta in legacy mode (no OWNER_HOSTS) → 400 field t; 0 statements on any \"t_\" table, GitHub never asked", async (tc) => {
  const t = await stores(tc);
  const paths = (qs) => [
    ["GET", "/api/review/me" + qs], ["GET", `/api/review/day${qs ? qs + "&" : "?"}d=${D1}`], ["POST", "/api/review/action" + qs, { d: D1, act: "ok", app: K.a }],
    ["POST", "/api/review/decide" + qs, { flag_id: 1, decision: "theek" }], ["GET", "/api/marks" + qs], ["POST", "/api/marks" + qs, { app_id: "*", date: MD(), name: "x" }],
    ["POST", "/api/marks/delete" + qs, { id: 1 }], ["GET", "/api/levels" + qs], ["POST", "/api/levels/act" + qs, lvBody("x")],
  ];
  const all400 = async (tt, qs, tok) => {
    for (const [m, p, body] of paths(qs)) {
      const r = await tt.call(m, p, { token: tok, ...(body ? { body } : {}) });
      assert.deepEqual([r.status, r.json && r.json.field], [400, "t"], `${m} ${p}: ${r.text}`);
    }
  };
  for (const qs of ["?t=nope", "?t=Bad", "?t=", "?t", "?t=beta&t=gamma", "?t=alpha", "?t=a%20b", "?t=" + "x".repeat(40)]) await all400(t, qs, t.tokens.owner);
  // no tenant covers the root (a foreign account in the root list): the root tenant gets "/t/alpha", beta has no root beside it
  t.assets.files["/_accounts.json"] = JSON.stringify([...ACCOUNTS, pub(8)]);
  t.resetCaches();
  for (const qs of ["?t=beta", "?t=alpha"]) await all400(t, qs, t.tokens.owner);
  assert.equal(t.db.statements.some((s) => s.includes('"t_')), false, "0 statements on any t_ table");
  assert.deepEqual(t.tNames(), [], "no t_ object");
  assert.equal(t.gh.calls.length, 0, "GitHub never asked");
  // legacy mode: no OWNER_HOSTS (a plain setup)
  const L = await setup({ env: GH_ENV });
  await seedTenants(L.db, [{ ...TENANTS[0], accounts: ACCOUNTS }, { ...TENANTS[1], accounts: [pub(3)] }]);   // so only the mode gate refuses
  L.assets.files["/_accounts.json"] = JSON.stringify(ACCOUNTS);
  for (const tok of [L.tokens.owner, L.tokens.team]) await all400(L, "?t=beta", tok);
  assert.equal(L.db.statements.some((s) => s.includes('"t_')), false);
  assert.equal(L.db.q("SELECT COUNT(*) AS n FROM sqlite_master WHERE name LIKE 't\\_%' ESCAPE '\\'")[0].n, 0);
  assert.equal(t.gh.calls.length, 0);
});

test("[C-D8] partner users never reach a store: on beta's host and on alpha's host (partner_admin, partner_viewer, staff cookies) every /api/review/*, /api/marks*, /api/levels* path, with and without ?t=beta, GET and POST → 404 (401 without a session); no \"t_\" table is created, no row is written, GitHub is never asked", async (tc) => {
  const t = await stores(tc);
  const ck = {};
  for (const [tenant, host] of [["alpha", HOST.alpha], ["beta", HOST.beta]]) {
    const L = tenant[0];
    await seedUser(t.db, { email: `admin-${L}@example.test`, role: "partner_admin", tenants: [tenant] });
    await seedUser(t.db, { email: `viewer-${L}@example.test`, role: "partner_viewer", tenants: [tenant] });
    const h = host.slice("https://".length);
    ck[host] = [
      await partnerCookie(t.env, { email: `admin-${L}@example.test`, host: h, tenant }),
      await partnerCookie(t.env, { email: `viewer-${L}@example.test`, host: h, tenant }),
      await partnerCookie(t.env, { email: `staff-${L}@example.test`, host: h, tenant }),
    ];
  }
  const PATHS = ["/api/review/me", `/api/review/day?d=${D1}`, `/api/review/calendar?from=${D0}&to=${D2}`, "/api/review/action", "/api/review/decide",
    "/api/marks", "/api/marks/delete", "/api/levels", "/api/levels/act", "/api/checks", "/api/checks/mark"];
  const s0 = t.db.statements.length;
  for (const base of [HOST.beta, HOST.alpha]) {
    for (const p of PATHS) {
      for (const path of [p, tq(p, "beta")]) {
        for (const method of ["GET", "POST"]) {
          const body = method === "POST" ? { body: { d: D1, act: "ok", app: K.a, app_id: "*", date: MD(), name: "x", id: 1 }, origin: base } : {};
          const none = await t.call(method, path, { base, token: null, ...body });
          assert.deepEqual([none.status, none.json.login], [401, true], `${base} ${method} ${path} (no session)`);
          for (const cookie of ck[base]) {
            const r = await t.call(method, path, { base, token: null, cookie, ...body });
            assert.equal(r.status, 404, `${base} ${method} ${path}: ${r.text}`);
          }
        }
      }
    }
    // /api/me there carries no stores key
    for (const cookie of ck[base]) {
      const me = await t.call("GET", "/api/me", { base, token: null, cookie });
      assert.equal(me.status, 200);
      assert.equal("stores" in me.json, false, base);
    }
  }
  const written = t.db.statements.slice(s0).filter((s) => /^\s*(INSERT|UPDATE|DELETE)/i.test(s) && /\b(?:rv_(?!meta\b)|cmp_|lv_log)/i.test(s));
  assert.deepEqual(written, [], "no store row is written");
  assert.equal(t.db.statements.some((s) => s.includes('"t_')), false);
  assert.deepEqual(t.tNames(), [], "no t_ table is created");
  for (const tbl of [...STORE_TABLES, "lv_log"]) assert.equal(t.rows(tbl).length, 0, tbl);
  assert.equal(t.gh.calls.length, 0, "GitHub never asked");
  // the owner host says stores: true (admin, staff of beta)
  for (const tok of [t.tokens.owner, t.tokens.sb]) assert.equal((await t.call("GET", "/api/me", { base: O, token: tok })).json.stores, true);
});

test("[C-G1] the root store is today's", async (tc) => {
  const t = await stores(tc);
  assert.equal(storeDb(t.db, ""), t.db);
  assert.equal(storeDb(t.db, null), t.db);
  const s0 = t.db.statements.length;
  assert.equal((await t.rv("me")).status, 200);
  assert.equal((await t.rv(`day?d=${D1}`)).status, 200);
  assert.equal((await t.rv(`calendar?from=${D0}&to=${D2}`)).status, 200);
  assert.equal((await t.rvPost("action", { d: D1, act: "flag", app: K.a, live: true })).status, 200);
  assert.equal((await t.rvPost("decide", { flag_id: 1, decision: "theek" })).status, 200);
  const m = await t.mark({ app_id: "*", date: MD(), name: "root" });
  assert.equal(m.status, 200);
  assert.equal((await t.mark(cmpBody("root"))).status, 200);
  assert.equal((await t.marks()).status, 200);
  assert.equal((await t.unmark({ id: m.json.mark.id })).status, 200);
  assert.equal((await t.unmark({ id: 1, kind: "compare" })).status, 200);
  assert.equal((await t.levels()).status, 200);
  assert.equal((await t.level(lvBody("root"))).status, 200);
  assert.equal(t.db.statements.slice(s0).some((s) => s.includes('"t_')), false, "no statement names a t_ table");
  assert.deepEqual(t.tNames(), []);
  assert.deepEqual([...new Set(t.gh.calls.map((c) => c.url))], [CONTENTS + "config/cpi_levels.json"]);
  assert.deepEqual(t.db.q("SELECT act FROM lv_log").map((r) => r.act), ["auto"]);
  // ASSETS: as admin exactly the review files; root staff read the root list once more (identify, as today)
  const run = async (tok, app) => {
    t.resetCaches();
    const a0 = t.assets.calls.length;
    for (const p of ["me", `day?d=${D1}`, `calendar?from=${D0}&to=${D2}`]) assert.equal((await t.rv(p, null, tok)).status, 200);
    assert.equal((await t.rvPost("action", { d: D1, act: "ok", app, live: true }, null, tok)).status, 200);
    return t.assets.calls.slice(a0);
  };
  const admin = await run(t.tokens.owner, K.b), staff = await run(t.tokens.sa, K.c);
  assert.ok(admin.length >= 1);
  assert.deepEqual(admin.filter((p) => p !== "/review/index.json" && !p.startsWith("/review/days/")), [], "admin: only the review files");
  assert.deepEqual(staff, ["/_accounts.json", ...admin]);
  assert.equal([...admin, ...staff].some((p) => p.startsWith("/t/")), false);
});
