// One-click connect (connect.js through the real Worker entry). node --test
// Google is a STRICT fetch mock (harness mockGoogle): nothing touches the network. Synthetic only: tenants alpha / beta,
// hosts *.example.test, fake tokens "rt-PLAIN-…" / "at-PLAIN-…", AdMob ids built at run time.
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import {
  setup, setupPartner, seedUser, seedOff, partnerCookie, mockGoogle, connectFlow, seedRow, connRows, fixture, apiOf, appId, pub,
  adsFailure, HOST, ORIGIN, OWNER, CN_OK
} from "./harness.js";
import { signJwt, claims } from "./jwt.js";
import { REG } from "../src/sections.js";
import { GOOGLE, sign, b64url } from "../src/google.js";
import { API, CONNECT_COOKIE, LIMITS, STATUS_TEXT, REASONS, ID_SCOPES, openToken, sealToken, matchFound } from "../src/connect.js";
import { b64urlBytes, _setJwksForTests } from "../src/auth.js";

const A = HOST.alpha, B = HOST.beta, O = HOST.owner;
const ADMIN_A = "admin-a@example.test", VIEWER_A = "viewer-a@example.test", ADMIN_B = "admin-b@example.test";
const STAFF = "staff-c@example.test";
const SC = (p) => REG.connect[p].scopes.join(" ");
const ALL = ["admob", "ga4", "ads"];
const ROUTES = [["GET", "start?p=admob"], ["GET", "callback?code=c&state=x"], ["GET", "list"], ["POST", "scan"], ["POST", "delete"]];

async function adminA(t) {
  await seedUser(t.db, { email: ADMIN_A, role: "partner_admin", tenants: ["alpha"] });
  return partnerCookie(t.env, { email: ADMIN_A, host: "alpha.example.test", tenant: "alpha" });
}
const own = (t) => ({ token: t.tokens.owner });
const pa = (cookie, base = A) => ({ base, token: null, cookie });
const ownerList = async (t, tenant = "alpha") => (await t.call("GET", "/api/connect/list?tenant=" + tenant, own(t))).json;
const scan = (t, id, product, opt = own(t)) => t.call("POST", "/api/connect/scan", { ...opt, origin: opt.base || ORIGIN, body: { id, product } });
/** A re-scan of an item made due again: its entry dropped, as the clock past DUE_OK_MS / DUE_ERR_MS would (LD3a). */
const again = (t, id, product, opt) => {
  t.db.sqlite.prepare("UPDATE connections SET found_json = json_remove(found_json, '$.' || ?) WHERE id = ?").run(product, id);
  return scan(t, id, product, opt);
};
/** Age an item's entry past DUE_OK_MS (its state kept): the entry no longer makes the item not due. */
const age = (t, id, product) => t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.' || ? || '.at', ?) WHERE id = ?")
  .run(product, new Date(Date.now() - LIMITS.DUE_OK_MS - 60000).toISOString(), id);
const del = (t, id, opt = own(t)) => t.call("POST", "/api/connect/delete", { ...opt, origin: opt.base || ORIGIN, body: { id } });
const item = (conn, p) => conn.items.find((x) => x.product === p);
// D19: a partner request writes its Access login row (C-O2); "nothing changed" means nothing else
const dump = (t) => JSON.stringify(t.db.q("SELECT * FROM connections ORDER BY id")) + JSON.stringify(t.db.q("SELECT * FROM audit_log WHERE action NOT IN ('login', 'login_denied')"));
const noAt = ({ at, ...rest }) => rest;
const adsCalls = (g) => g.calls.filter((c) => c.url.startsWith(API.ADS + "/"));
const audits = (t, action) => t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log WHERE action = ?", action);

/** The two entries of the fixture account (minus `at`). */
const ADMOB_ENTRY = () => ({ error: null, truncated: false, accounts: [{ id: pub(1), apps_total: 4, ad_units_total: 5, apps: [
  { id: appId(1), platform: "ANDROID", store_id: "com.example.alpha", name: "Alpha Studio" },
  { id: appId(2), platform: "ANDROID", store_id: "com.example.beta", name: "Beta Studio" },
  { id: appId(3), platform: "IOS", store_id: "100000003", name: "Alpha iOS" },
  { id: appId(4), platform: "ANDROID", store_id: null, name: "Manual Demo" }] }] });
const GA4_ENTRY = () => ({ error: null, truncated: false, accounts: [{ id: "accounts/1", name: "Alpha Analytics", properties: [
  { id: "properties/1", name: "Alpha App", firebase_project: "projects/111",
    streams: [{ id: "properties/1/dataStreams/11", platform: "ANDROID", package: "com.example.alpha", firebase_app: "1:111:android:a1" }] },
  { id: "properties/2", name: "Gamma App", firebase_project: null,
    streams: [{ id: "properties/2/dataStreams/21", platform: "ANDROID", package: "com.example.gamma", firebase_app: "1:222:android:c1" }] }] }] });
const GAS = (store_id) => ({ store_id, store: "GOOGLE_APP_STORE" });
const ADS_ENTRY = () => ({ error: null, truncated: false, customers: [
  { id: "1234500001", name: "Alpha Ads", manager: false, apps: [GAS("com.example.alpha"), GAS("com.example.delta")] },
  { id: "1234500002", name: "Alpha MCC", manager: true, children_total: 1, children: [
    { id: "1234500003", name: "Alpha Child", manager: false, apps: [GAS("com.example.epsilon")] }] }] });

// ── C-D7: never an Ads link or mutate call ─────────────────────────────────────────────────────

test("[C-D7] every googleads call is a read with Authorization + Content-Type only (+ login-customer-id on the child query), never developer-token", async (tc) => {
  const t = await setupPartner();
  const f = await connectFlow(t, tc, { tenant: "alpha" });
  assert.match(f.callback.headers.get("location"), CN_OK);
  assert.deepEqual(f.scans.map((r) => r.status), [200, 200, 200]);
  const ads = adsCalls(f.g);
  assert.equal(ads.length, 6, "D1 + 2 × (D2 + D3/D3m) + 1 D3c");
  for (const c of ads) {
    if (c.method === "GET") {
      assert.equal(c.url, `${API.ADS}/customers:listAccessibleCustomers`);
      assert.equal(c.body, null);
    } else {
      assert.equal(c.method, "POST");
      assert.match(c.url, /^https:\/\/googleads\.googleapis\.com\/v24\/customers\/\d+\/googleAds:searchStream$/);
      assert.deepEqual(Object.keys(JSON.parse(c.body)), ["query"]);
      assert.match(JSON.parse(c.body).query, /^SELECT /);
      assert.doesNotMatch(c.body, /mutate|INSERT|UPDATE|DELETE/i);
    }
    assert.match(c.headers.authorization, /^Bearer at-PLAIN-/);
    assert.equal(c.headers["content-type"], "application/json");
    // Google ignores a developer token since 9 Sep 2026 and a later version rejects it (LD9): never sent
    assert.deepEqual(Object.keys(c.headers).filter((h) => h !== "login-customer-id").sort(), ["authorization", "content-type"], c.url);
  }
  // the exact SELECTs of spec §7 (D2, D3 / D3c, D3m): the mock answers by the FROM table only, so check the text here
  assert.deepEqual([...new Set(ads.filter((c) => c.method === "POST").map((c) => JSON.parse(c.body).query))].sort(), [
    "SELECT customer.id, customer.descriptive_name, customer.manager FROM customer",
    "SELECT campaign.app_campaign_setting.app_id, campaign.app_campaign_setting.app_store FROM campaign "
      + "WHERE campaign.advertising_channel_type = 'MULTI_CHANNEL' AND campaign.status != 'REMOVED'",
    "SELECT customer_client.id, customer_client.descriptive_name, customer_client.manager FROM customer_client "
      + "WHERE customer_client.level = 1",
  ].sort());
  const login = ads.filter((c) => "login-customer-id" in c.headers);
  assert.deepEqual(login.map((c) => [c.url, c.headers["login-customer-id"]]),
    [[`${API.ADS}/customers/1234500003/googleAds:searchStream`, "1234500002"]]);
  assert.equal(f.g.calls.some((c) => Object.keys(c.headers).some((h) => /developer/i.test(h))), false);
  const it = item(f.list.connections[0], "ads");
  assert.deepEqual([it.state, noAt(it.found)], ["ok", ADS_ENTRY()]);
  assert.deepEqual(f.g.unexpected, []);
});

test("[C-D7] Worker source has no Ads link or mutate call", () => {
  const dir = new URL("../src/", import.meta.url);
  const bad = [":mutate", "customerManagerLinks", "customerClientLinks", "CustomerManagerLink", "CustomerClientLink", "createCustomerClient"];
  const files = readdirSync(dir).filter((f) => f.endsWith(".js") || f.endsWith(".json"));
  assert.ok(files.includes("connect.js"));
  for (const f of files) {
    const text = readFileSync(new URL(f, dir), "utf8");
    for (const s of bad) assert.equal(text.includes(s), false, `${f}: ${s}`);
  }
});

// ── C-D8@2: partner admin connects / disconnects its own; everyone else is refused ──────────────

test("[C-D8@2] partner_admin connects, scans and disconnects its own tenant from its partner host", async (tc) => {
  const t = await setupPartner();
  const ck = await adminA(t);
  const f = await connectFlow(t, tc, { base: A, cookie: ck });
  assert.equal(f.start.status, 302);
  assert.match(f.callback.headers.get("location"), CN_OK);
  const [row] = connRows(t.db);
  assert.deepEqual([row.tenant_id, row.owner_made, row.consent_by, JSON.parse(row.products)], ["alpha", 0, ADMIN_A, ALL]);
  assert.deepEqual(f.scans.map((r) => r.status), [200, 200, 200], "POST scan passes the partner read-only gate");
  assert.equal(item(f.list.connections[0], "admob").state, "ok");
  assert.equal("consent_by" in f.list.connections[0], false, "partner hosts never get consent_by");
  const d = await del(t, row.id, pa(ck));
  assert.deepEqual([d.status, d.json.deleted, d.json.connections], [200, 1, []]);
  assert.deepEqual(connRows(t.db), []);
  assert.deepEqual(audits(t, "disconnect"), [{ actor: ADMIN_A, tenant_id: "alpha", action: "disconnect", detail: JSON.stringify({ row: row.id }) }]);
});

test("[C-D8@2] partner_viewer and staff get 403 on every /api/connect route; no row, no Google call", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  await seedUser(t.db, { email: VIEWER_A, role: "partner_viewer", tenants: ["alpha"] });
  await seedUser(t.db, { email: STAFF, role: "staff", tenants: ["alpha", "beta"] });
  const viewer = await partnerCookie(t.env, { email: VIEWER_A, host: "alpha.example.test", tenant: "alpha" });
  const staffCk = await partnerCookie(t.env, { email: STAFF, host: "alpha.example.test", tenant: "alpha" });
  const staffJwt = await signJwt(t.key, claims(STAFF));
  const id = await seedRow(t, {});
  const before = dump(t);
  for (const opt of [pa(viewer), pa(staffCk), { token: staffJwt }, { token: t.tokens.team }]) {
    for (const [m, p] of ROUTES) {
      const r = await t.call(m, "/api/connect/" + p + (p === "list" && !opt.base ? "?tenant=alpha" : ""), {
        ...opt, headers: { "Sec-Fetch-Site": "same-origin" }, body: m === "POST" ? { id, product: "admob" } : undefined, origin: opt.base || ORIGIN,
      });
      assert.equal(r.status, 403, `${opt.base || "owner"} ${m} ${p}`);
      assert.equal(r.headers.getSetCookie().length, 0);
    }
  }
  assert.equal(dump(t), before);
  assert.deepEqual(g.calls, []);
});

test("[C-D8@2] partner_admin cannot reach another tenant or an owner-made row; other partner writes stay read_only", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  const beta = await seedRow(t, { tenant: "beta" });
  const ownerMade = await seedRow(t, { tenant: "alpha", owner_made: 1 });
  const before = dump(t);
  const sfs = { "Sec-Fetch-Site": "same-origin" };
  for (const p of ["start?p=admob&tenant=beta", "list?tenant=beta"]) {
    assert.equal((await t.call("GET", "/api/connect/" + p, { ...pa(ck), headers: sfs })).status, 403, p);
  }
  for (const id of [beta, ownerMade]) {
    const st = await t.raw("GET", "/api/connect/start?row=" + id, { ...pa(ck), headers: sfs });
    assert.equal(st.status, 404, "start-row " + id);
    assert.equal(st.headers.getSetCookie().length, 0);
    assert.equal((await t.call("GET", "/api/connect/list?row=" + id, pa(ck))).status, 404);
    assert.equal((await scan(t, id, "admob", pa(ck))).status, 404);
    assert.equal((await del(t, id, pa(ck))).status, 404);
  }
  assert.equal(dump(t), before, "rows byte-identical, no audit row");
  const post = (path, body) => t.call("POST", path, { ...pa(ck), body, origin: A });
  const me = await post("/api/me", {});
  assert.deepEqual([me.status, me.json.error], [403, "read_only"]);
  assert.ok([403, 404].includes((await post("/api/config/save", { file: "app_names", content: "{}" })).status));
  assert.deepEqual(g.calls, [], "neither Google nor GitHub is reached");
});

test("[C-D8@2] a disconnect that loses a race to an owner-made flip deletes nothing and audits nothing", async (tc) => {
  const t = await setupPartner();
  const ck = await adminA(t);
  const g = mockGoogle(tc);
  const id = await seedRow(t, {});
  let gone = null;   // the row a row-mode callback loses meanwhile
  const real = t.db.batch.bind(t.db);
  tc.mock.method(t.db, "batch", async (stmts) => {
    const sql = stmts.map((s) => s._sql).join("\n");
    if (sql.includes("DELETE FROM connections")) t.db.sqlite.exec(`UPDATE connections SET owner_made = 1 WHERE id = '${id}'`);
    if (sql.includes("UPDATE connections SET products")) t.db.sqlite.exec(`DELETE FROM connections WHERE id = '${gone}'`);
    return real(stmts);
  });
  const d = await del(t, id, pa(ck));
  assert.deepEqual([d.status, d.json.deleted], [200, 0]);
  assert.equal(connRows(t.db).length, 1);
  assert.deepEqual(audits(t, "disconnect"), []);
  // a row-mode callback whose UPDATE matches nothing (the row went away meanwhile)
  const id2 = await seedRow(t, {});
  gone = id2;
  t.db.sqlite.exec(`UPDATE connections SET owner_made = 0`);
  const f = await connectFlow(t, tc, { g, base: A, cookie: ck, row: id2, scan: false });
  assert.equal(f.start.status, 302);
  assert.equal(f.callback.headers.get("location"), "/?cn_err=state");
  assert.deepEqual(audits(t, "connect"), []);
});

test("[C-D8@2] a partner Reconnect that loses a race to the owner's Reconnect of the same row keeps the owner's token", async (tc) => {
  const t = await setupPartner();
  const ck = await adminA(t);
  const g = mockGoogle(tc);
  const id = await seedRow(t, { products: ["admob"], owner_made: 1, disconnected: true });
  const ownerNew = await sealToken(t.env, `cn1|alpha|${id}`, "rt-PLAIN-owner-new");
  const mint = g.routes.code;
  let snap = null;
  g.routes.code = (form, rec) => {
    // the owner reconnects the row while the partner's code is being exchanged: healthy and owner-made again
    t.db.sqlite.prepare("UPDATE connections SET disconnected = 0, enc_token = ?, iv = ? WHERE id = ?").run(ownerNew.enc, ownerNew.iv, id);
    snap = dump(t);
    return mint(form, rec);
  };
  const f = await connectFlow(t, tc, { g, base: A, cookie: ck, row: id, scan: false });
  assert.equal(f.start.status, 302, "a disconnected owner-made row may be reconnected by the partner");
  assert.equal(f.callback.headers.get("location"), "/?cn_err=state");
  assert.equal(dump(t), snap, "the owner's row and audit_log byte-identical");
  assert.deepEqual([connRows(t.db)[0].owner_made, connRows(t.db)[0].enc_token], [1, ownerNew.enc]);
});

test("[C-D8@2] cross-origin or non-JSON POST to scan or delete is refused (403 / 415)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  const id = await seedRow(t, {});
  const before = dump(t);
  for (const path of ["/api/connect/scan", "/api/connect/delete"]) {
    for (const opt of [pa(ck), own(t)]) {
      const base = opt.base || ORIGIN;
      const body = { id, product: "admob" };
      assert.equal((await t.call("POST", path, { ...opt, body, origin: "https://evil.example.test" })).status, 403, path);
      assert.equal((await t.call("POST", path, { ...opt, body, origin: null })).status, 403, path);
      assert.equal((await t.call("POST", path, { ...opt, body: JSON.stringify(body), raw: true, ct: "text/plain", origin: base })).status, 415, path);
    }
  }
  assert.equal(dump(t), before);
  assert.deepEqual(g.calls, []);
});

// ── C-D9: Connect works on both dashboards ─────────────────────────────────────────────────────

test("[C-D9] start and callback work on the owner host for any tenant and on the partner host for partner_admin", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const o = await connectFlow(t, tc, { g, tenant: "alpha", scan: false });
  assert.equal(o.start.status, 302);
  assert.ok(o.start.headers.get("location").startsWith("https://accounts.google.com/o/oauth2/v2/auth"));
  assert.match(o.start.headers.getSetCookie()[0], /^__Host-hc_st=/);
  assert.match(o.callback.headers.get("location"), CN_OK);
  assert.equal(o.loc.searchParams.has("tenant"), false);
  const ck = await adminA(t);
  const p = await connectFlow(t, tc, { g, base: A, cookie: ck, scan: false });
  assert.ok(p.start.headers.get("location").startsWith(GOOGLE.AUTH_URL));
  assert.match(p.start.headers.getSetCookie()[0], /^__Host-hc_st=/);
  assert.match(p.callback.headers.get("location"), CN_OK);
  // by id, not list order: two rows made in the same millisecond sort by their random ids
  const made = (id) => connRows(t.db).filter((r) => r.id === id).map((r) => [r.tenant_id, r.owner_made]);
  assert.deepEqual([connRows(t.db).length, ...made(o.ids[0]), ...made(p.ids[0])], [2, ["alpha", 1], ["alpha", 0]]);
  // staff (assigned to every tenant) on the owner host: 403
  await seedUser(t.db, { email: STAFF, role: "staff", tenants: ["alpha", "beta"] });
  const staff = await t.raw("GET", "/api/connect/start?p=admob&tenant=alpha", { token: await signJwt(t.key, claims(STAFF)), headers: { "Sec-Fetch-Site": "same-origin" } });
  assert.equal(staff.status, 403);
  // legacy (OWNER_HOSTS unset): 404 before any D1 call
  const L = await setup();
  const n = L.db.calls;
  for (const [m, path] of ROUTES) {
    const r = await L.call(m, "/api/connect/" + path, { token: L.tokens.owner, body: m === "POST" ? {} : undefined });
    assert.equal(r.status, 404, path);
  }
  assert.equal(L.db.calls, n);
});

// ── C-D10: the vault ───────────────────────────────────────────────────────────────────────────

test("[C-D10] the refresh token is stored only as AES-256-GCM ciphertext bound to tenant|row id", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  await connectFlow(t, tc, { g, tenant: "alpha" });
  await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] });
  const tables = t.db.q("SELECT name FROM sqlite_master WHERE type = 'table'").map((r) => r.name);
  const all = tables.map((n) => JSON.stringify(t.db.q(`SELECT * FROM "${n}"`))).join("\n");
  const rts = g.minted.filter((v) => v.startsWith("rt-"));
  assert.equal(rts.length, 2);
  for (const v of g.minted) {
    for (const form of [v, Buffer.from(v).toString("base64"), Buffer.from(v).toString("base64url")]) assert.equal(all.includes(form), false, form);
  }
  const rows = connRows(t.db).sort((x, y) => JSON.parse(y.products).length - JSON.parse(x.products).length);   // the first connect: 3 products
  assert.equal(await openToken(t.env, `cn1|alpha|${rows[0].id}`, rows[0].enc_token, rows[0].iv), rts[0]);
  await assert.rejects(openToken(t.env, `cn1|beta|${rows[0].id}`, rows[0].enc_token, rows[0].iv));
  await assert.rejects(openToken(t.env, `cn1|alpha|${rows[1].id}`, rows[0].enc_token, rows[0].iv));
  assert.equal(b64urlBytes(rows[0].iv).length, 12);
  assert.notEqual(rows[0].iv, rows[1].iv);
});

test("[C-D10] no plain token in any response, header, cookie, audit row or console line", async (tc) => {
  const t = await setupPartner();
  const lines = [];
  for (const k of ["log", "error", "warn", "info"]) tc.mock.method(console, k, (...a) => lines.push(a.map(String).join(" ")));
  const g = mockGoogle(tc);
  const fx = fixture();
  g.routes.api = (url) => (url.startsWith(`${API.GA4}/properties/2/`) ? Promise.reject(new TypeError("net")) : apiOf(fx)(url));
  const seen = [];
  const keep = (r) => { seen.push(r.text || Buffer.from(r.bytes || []).toString("latin1"), JSON.stringify([...r.headers])); return r; };
  const f = await connectFlow(t, tc, { g, tenant: "alpha" });
  keep(f.start); keep(f.callback);
  for (const r of f.scans) keep(r);
  const id = f.ids[0];
  keep(await t.call("GET", "/api/connect/list?tenant=alpha", own(t)));
  keep(await t.call("GET", "/api/connect/list?row=" + id, own(t)));
  keep(await scan(t, id, "admob"));
  keep(await del(t, id));
  seen.push(JSON.stringify(t.db.q("SELECT * FROM audit_log")));
  const text = seen.join("\n") + "\n" + lines.join("\n");
  assert.ok(g.minted.length >= 4);
  for (const v of g.minted) assert.equal(text.includes(v), false, v);
  assert.equal(lines.join("\n").includes("c-test"), false, "the code is never logged");
  assert.ok(lines.length > 0 && lines.every((l) => /^connect: [a-z]+ [A-Za-z]+$/.test(l)), lines.join("|"));
  const keys = new Set();
  const walk = (v) => { if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) { keys.add(k); walk(x); } };
  for (const r of f.scans) walk(r.json);
  walk(f.list);
  for (const k of ["enc_token", "iv", "granted", "scan_at", "refresh_token", "access_token"]) assert.equal(keys.has(k), false, k);
});

test("[C-D10] the vault key comes from SESSION_KEY: short key → 500 misconfigured and no row touched; other key or damaged row → Disconnected", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const a = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  const b = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  const key = t.env.SESSION_KEY;
  const before = dump(t);
  t.env.SESSION_KEY = "short";
  const r = await scan(t, a, "admob");
  assert.deepEqual([r.status, r.json.error], [500, "misconfigured"]);
  assert.equal(dump(t), before, "row byte-identical");
  t.env.SESSION_KEY = "z".repeat(32);
  const other = await scan(t, a, "admob");
  assert.equal(other.status, 200);
  assert.equal(other.json.connections.find((c) => c.id === a).disconnected, true);
  t.env.SESSION_KEY = key;
  const row = connRows(t.db).find((x) => x.id === b);
  const flip = row.enc_token.slice(0, 5) + (row.enc_token[5] === "A" ? "B" : "A") + row.enc_token.slice(6);
  t.db.sqlite.prepare("UPDATE connections SET enc_token = ? WHERE id = ?").run(flip, b);
  const damaged = await scan(t, b, "admob");
  assert.equal(damaged.json.connections.find((c) => c.id === b).disconnected, true);
  assert.equal(g.refreshes().length, 0, "no refresh with an unreadable token");
});

test("[C-D10] no client id, client secret or SESSION_KEY → start and callback answer 500 misconfigured: no cookie, no Google call, no row", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const sfs = { ...own(t), headers: { "Sec-Fetch-Site": "same-origin" } };
  // a state + cookie made while the config was whole, so only the guard stops the callback's exchange
  const ok = await t.raw("GET", "/api/connect/start?p=admob&tenant=alpha", sfs);
  assert.equal(ok.status, 302);
  const state = new URL(ok.headers.get("location")).searchParams.get("state");
  const stCookie = ok.headers.getSetCookie()[0].split(";")[0];
  const before = dump(t);
  for (const k of ["GOOGLE_SIGNIN_CLIENT_ID", "GOOGLE_SIGNIN_CLIENT_SECRET", "SESSION_KEY"]) {
    const keep = t.env[k];
    delete t.env[k];
    const s = await t.call("GET", "/api/connect/start?p=admob&tenant=alpha", sfs);
    assert.deepEqual([s.status, s.json && s.json.error, s.headers.getSetCookie(), s.headers.get("location")], [500, "misconfigured", [], null], k);
    const cb = await t.call("GET", "/api/connect/callback?code=c-test&state=" + encodeURIComponent(state), { ...own(t), cookie: stCookie });
    assert.deepEqual([cb.status, cb.json && cb.json.error, cb.headers.get("location")], [500, "misconfigured", null], k);
    t.env[k] = keep;
  }
  assert.deepEqual(g.calls, []);
  assert.equal(dump(t), before);
});

// ── C-D11: exactly the ticked products' permissions ──────────────────────────────────────────

test("[C-D11][C-P2] start asks exactly the ticked products' scopes + openid email (D17: the line's Gmail), include_granted_scopes, offline, PKCE S256; a partner host's redirect is the owner host's fixed callback", async (tc) => {
  const t = await setupPartner();
  mockGoogle(tc);
  const ck = await adminA(t);
  for (const [opt, host] of [[{ ...own(t) }, "localhost"], [pa(ck), "alpha.example.test"]]) {
    for (const ps of [["admob"], ["ga4", "ads"], ALL, ["ads", "admob", "admob"]]) {
      const qs = ps.map((p) => "p=" + p).join("&") + (opt.base ? "" : "&tenant=alpha");
      const r = await t.raw("GET", "/api/connect/start?" + qs, { ...opt, headers: { "Sec-Fetch-Site": "same-origin" } });
      assert.equal(r.status, 302, qs);
      const loc = new URL(r.headers.get("location"));
      const q = loc.searchParams;
      assert.equal(loc.origin + loc.pathname, GOOGLE.AUTH_URL);
      assert.equal(q.get("scope"), [...ALL.filter((p) => ps.includes(p)).map(SC), "openid", "email"].join(" "));
      assert.equal(q.get("include_granted_scopes"), "true", "a Gmail that connects again: its line's earlier products stay covered");
      assert.doesNotMatch(r.headers.get("location"), /login_hint|userinfo|profile/);
      assert.deepEqual([q.get("client_id"), q.get("response_type"), q.get("access_type"), q.get("prompt"), q.get("code_challenge_method")],
        ["cid-test", "code", "offline", "consent select_account", "S256"]);
      const back = host === "localhost" ? host : "owner.example.test";
      assert.equal(q.get("redirect_uri"), `https://${back}/api/connect/callback`);
      const [c] = r.headers.getSetCookie();
      assert.match(c, /^__Host-hc_st=[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}; Path=\/; HttpOnly; Secure; SameSite=Lax; Max-Age=600$/);
      const verifier = c.split(";")[0].split("=")[1].split(".")[1];
      assert.equal(q.get("code_challenge"), b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
      const st = JSON.parse(Buffer.from(q.get("state").split(".")[0], "base64url").toString());
      assert.deepEqual(Object.keys(st).sort(), ["h", "n", "p", "t", "v", "x"], "no email in the state");
      assert.equal(st.h, host, "the state names the host Connect started on");
    }
  }
});

test("[C-D11] only AdMob ticked → only AdMob joined, even when Google also returns earlier grants", async (tc) => {
  const t = await setupPartner();
  const f = await connectFlow(t, tc, { tenant: "alpha", products: ["admob"], grant: [SC("admob"), SC("ga4"), "openid"].join(" ") });
  assert.match(f.callback.headers.get("location"), CN_OK);
  const [row] = connRows(t.db);
  assert.deepEqual([JSON.parse(row.products), JSON.parse(row.skipped), row.granted], [["admob"], [], SC("admob")]);
  assert.deepEqual(f.list.connections[0].items.map((x) => x.product), ["admob"]);
  assert.deepEqual(f.scans.map((r) => r.status), [200]);
  const n = f.g.calls.length;
  const r = await scan(t, row.id, "ga4");
  assert.deepEqual([r.status, r.json.field], [400, "product"]);
  assert.equal(f.g.calls.length, n);
});

test("[C-D11] a product unticked on Google's screen is not joined and shows Nahi juda; nothing granted → denied, no row", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const f = await connectFlow(t, tc, { g, tenant: "alpha", grant: [SC("admob"), SC("ads")].join(" ") });
  const [row] = connRows(t.db);
  assert.deepEqual([JSON.parse(row.products), JSON.parse(row.skipped)], [["admob", "ads"], ["ga4"]]);
  const ga4 = item(f.list.connections[0], "ga4");
  assert.deepEqual(ga4, { product: "ga4", state: "skipped", error: null, text: "Nahi juda (Google pe Allow nahi hua)", due: false });
  assert.equal(g.apis().some((c) => c.url.startsWith(API.GA4)), false);
  const t2 = await setupPartner();
  const none = await connectFlow(t2, tc, { g, tenant: "alpha", grant: "" });
  assert.equal(none.callback.headers.get("location"), "/?cn_err=denied");
  assert.deepEqual(connRows(t2.db), []);
  // a product with two registry scopes is joined only when Google granted both (LD1)
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  REG.connect.admob.scopes = [...orig, "https://www.googleapis.com/auth/admob.example-extra"];
  const t3 = await setupPartner();
  const n = g.calls.length;
  const part = await connectFlow(t3, tc, { g, tenant: "alpha", products: ["admob", "ga4"], grant: [...orig, SC("ga4")].join(" ") });
  const [r3] = connRows(t3.db);
  assert.deepEqual([JSON.parse(r3.products), JSON.parse(r3.skipped), r3.granted], [["ga4"], ["admob"], SC("ga4")]);
  assert.deepEqual(item(part.list.connections[0], "admob"),
    { product: "admob", state: "skipped", error: null, text: "Nahi juda (Google pe Allow nahi hua)", due: false });
  assert.equal(g.calls.slice(n).some((c) => c.url.startsWith(API.ADMOB) || (c.form && orig.some((x) => String(c.form.scope).includes(x)))), false,
    "no AdMob scan");
});

test("[C-D11] refresh asks only the scopes the row was granted for that product", async (tc) => {
  const t = await setupPartner();
  const f = await connectFlow(t, tc, { tenant: "alpha" });
  // the code exchange first: the start's redirect_uri and the cookie's PKCE verifier, whose S256 is the start's challenge
  const verifier = f.stCookie.split("=")[1].split(".")[1];
  const ex = f.g.calls.filter((c) => c.url === GOOGLE.TOKEN_URL && c.form && c.form.grant_type === "authorization_code");
  assert.equal(ex.length, 1);
  assert.deepEqual(ex[0].form, { code: "c-test", client_id: "cid-test", client_secret: "sec-test",
    redirect_uri: f.loc.searchParams.get("redirect_uri"), grant_type: "authorization_code", code_verifier: verifier });
  assert.equal(b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))), f.loc.searchParams.get("code_challenge"));
  assert.deepEqual(f.g.refreshes().map((c) => c.form.scope), [SC("admob"), SC("ga4"), SC("ads")]);
  for (const c of f.g.refreshes()) {
    assert.deepEqual([c.form.client_id, c.form.client_secret, c.form.grant_type], ["cid-test", "sec-test", "refresh_token"]);
    assert.match(c.form.refresh_token, /^rt-PLAIN-/);
  }
});

test("[C-D11] a product id that is not an own registry key is refused", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = await seedRow(t, {});
  const before = dump(t);
  for (const p of ["constructor", "toString", "__proto__", "hasOwnProperty"]) {
    const r = await t.call("GET", `/api/connect/start?p=${p}&tenant=alpha`, { ...own(t), headers: { "Sec-Fetch-Site": "same-origin" } });
    assert.deepEqual([r.status, r.json.field], [400, "product"], p);
    assert.equal(r.headers.getSetCookie().length, 0);
    const s = await scan(t, id, p);
    assert.deepEqual([s.status, s.json.field], [400, "product"], p);
  }
  assert.equal(dump(t), before);
  assert.deepEqual(g.calls, []);
});

// ── C-D12: status, "Kya mila", Update, Disconnected ───────────────────────────────────────────

test("[C-D12] Kya mila per product equals the test account fixture", async (tc) => {
  const t = await setupPartner();
  const f = await connectFlow(t, tc, { tenant: "alpha" });
  const c = f.list.connections[0];
  assert.deepEqual(noAt(item(c, "admob").found), ADMOB_ENTRY());
  assert.deepEqual(noAt(item(c, "ga4").found), GA4_ENTRY());
  assert.deepEqual(noAt(item(c, "ads").found), ADS_ENTRY(), "Ads: accounts, the manager's direct child, their app campaigns' apps");  assert.match(item(c, "admob").found.at, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);
  assert.deepEqual(c.items.map((x) => [x.product, x.state, x.text, x.due]),
    [["admob", "ok", "Jud gaya ✅", false], ["ga4", "ok", "Jud gaya ✅", false], ["ads", "ok", "Jud gaya ✅", false]]);
  assert.deepEqual([c.consent_by, c.owner_made, c.disconnected, c.needs_update], [OWNER, true, false, []]);
  assert.deepEqual(f.list.products, [{ id: "admob", label: "AdMob" }, { id: "ga4", label: "Firebase + GA4" }, { id: "ads", label: "Google Ads" }]);
  assert.deepEqual(f.list.reasons, REASONS);
  assert.deepEqual(f.g.unexpected, []);
});

test("[C-D12] Kya mila: Ads apps are de-duplicated by store id; a web-only GA4 property lists streams [] with no firebaseLinks call", async (tc) => {
  const t = await setupPartner();
  const props = [{ id: 1, name: "Alpha App", streams: [{ id: 11, pkg: "com.example.alpha", app: "1:111:android:a1" }], project: "projects/111" },
    { id: 3, name: "Web Only", streams: [{ id: 31, web: true }], project: null }];
  const fx = fixture({ props });
  const g = mockGoogle(tc, { api: apiOf(fx) });
  const f = await connectFlow(t, tc, { g, tenant: "alpha", products: ["ga4", "ads"] });
  const c = f.list.connections[0];
  // the fixture's 1234500001 has 3 app campaigns, two of them the same app ("2:" + the same package)
  assert.equal(fx[`${API.ADS}/customers/1234500001/googleAds:searchStream|campaign`][0].results.length, 3);
  assert.deepEqual(item(c, "ads").found.customers[0].apps, [GAS("com.example.alpha"), GAS("com.example.delta")]);
  assert.deepEqual(f.list.match.apps.find((a) => a.package === "com.example.alpha").ads, ["1234500001"]);
  assert.deepEqual(item(c, "ga4").found.accounts[0].properties[1], { id: "properties/3", name: "Web Only", firebase_project: null, streams: [] });
  assert.deepEqual(g.apis().filter((x) => x.url.startsWith(API.GA4)).map((x) => x.url.slice(API.GA4.length)).sort(), [
    "/accountSummaries?pageSize=200", "/properties/1/dataStreams?pageSize=200", "/properties/1/firebaseLinks", "/properties/3/dataStreams?pageSize=200"]);
  assert.deepEqual(f.list.match.hints, []);
  assert.deepEqual(g.unexpected, []);
});

test("[C-D12] match pairs apps by package and names the missing Firebase links", async (tc) => {
  const t = await setupPartner();
  const f = await connectFlow(t, tc, { tenant: "alpha" });
  const m = f.list.match;
  assert.deepEqual(m.apps.find((a) => a.package === "com.example.alpha"),
    { package: "com.example.alpha", admob: [appId(1)], ga4: ["properties/1"], firebase: ["1:111:android:a1"], ads: ["1234500001"] });
  assert.deepEqual(m.apps.map((a) => a.package), ["com.example.alpha", "com.example.beta", "com.example.delta", "com.example.epsilon", "com.example.gamma"]);
  assert.deepEqual(m.apps.find((a) => a.package === "com.example.epsilon").ads, ["1234500003"]);
  assert.deepEqual(m.apps.find((a) => a.package === "com.example.delta").ads, ["1234500001"]);
  assert.ok(m.apps.every((a) => Array.isArray(a.ads)), "every app has an ads key");
  assert.deepEqual(m.hints, [
    { code: "admob_no_firebase", text: "AdMob↔Firebase link baaki ho sakta hai", package: "com.example.beta" },
    { code: "ga4_no_firebase", text: "GA4 property ka Firebase link baaki", property: "properties/2" }]);
  assert.equal(m.partial, false);
  assert.deepEqual(matchFound([]), { apps: [], hints: [] });
  // Ads apps join only from GOOGLE_APP_STORE (an App Store id is no package)
  const ads = { ads: { error: null, customers: [{ id: "1234500001", apps: [{ store_id: "100000003", store: "APPLE_APP_STORE" }, GAS("com.example.alpha")] }] } };
  assert.deepEqual(matchFound([ads]).apps, [{ package: "com.example.alpha", admob: [], ga4: [], firebase: [], ads: ["1234500001"] }]);
  // a GA4 property whose streams were not read (refused id, failed read, past the budget): no AdMob↔Firebase guess
  const admob = { error: null, accounts: [{ apps: [{ id: appId(1), platform: "ANDROID", store_id: "com.example.alpha" }] }] };
  const ga4 = (p) => ({ error: null, truncated: false, accounts: [{ properties: [p] }] });
  for (const p of [{ id: "properties/1", err: "no_access" }, { id: "properties/1", name: "A", err: "google" }, { id: "properties/1", name: "A" }]) {
    assert.deepEqual(matchFound([{ admob, ga4: ga4(p) }]).hints, [], JSON.stringify(p));
  }
  assert.deepEqual(matchFound([{ admob, ga4: ga4({ id: "properties/1", firebase_project: "projects/1", streams: [] }) }]).hints.map((h) => h.code), ["admob_no_firebase"]);
  // another login's GA4 read failed: its streams are unknown, so no guess from the GA4 that was read; none_found is complete data
  const beta = { error: null, accounts: [{ apps: [{ id: appId(2), platform: "ANDROID", store_id: "com.example.beta" }] }] };
  const read = ga4({ id: "properties/1", firebase_project: "projects/1",
    streams: [{ id: "properties/1/dataStreams/11", platform: "ANDROID", package: "com.example.alpha", firebase_app: "1:111:android:a1" }] });
  for (const error of ["google", "project", "no_access", "stopped"]) {
    assert.deepEqual(matchFound([{ admob, ga4: read }, { admob: beta, ga4: { error } }]).hints, [], error);
  }
  assert.deepEqual(matchFound([{ admob, ga4: read }, { admob: beta, ga4: { error: "none_found" } }]).hints.map((h) => [h.code, h.package]),
    [["admob_no_firebase", "com.example.beta"]]);
  // a truncated GA4 read (a nextPageToken) is missing properties even when every listed one has streams: no guess
  assert.deepEqual(matchFound([{ admob: beta, ga4: read }]).hints.map((h) => h.code), ["admob_no_firebase"]);
  assert.deepEqual(matchFound([{ admob: beta, ga4: { ...read, truncated: true } }]).hints, []);
  // app streams whose firebaseLinks read failed: the link is unknown, so no "GA4 property ka Firebase link baaki"
  const unlinked = { id: "properties/2", name: "G", firebase_project: null,
    streams: [{ id: "properties/2/dataStreams/21", platform: "ANDROID", package: "com.example.gamma", firebase_app: "1:222:android:c1" }] };
  assert.deepEqual(matchFound([{ ga4: ga4(unlinked) }]).hints.map((h) => h.code), ["ga4_no_firebase"]);
  assert.deepEqual(matchFound([{ ga4: ga4({ ...unlinked, err: "google" }) }]).hints, []);
});

test("[C-D12] a GA4 item not read yet (pending, or Disconnected before its scan) is missing data: no AdMob↔Firebase guess", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const at = new Date().toISOString();
  const admob = { at, error: null, truncated: false, accounts: [{ id: pub(1), apps_total: 1, ad_units_total: 0,
    apps: [{ id: appId(2), platform: "ANDROID", store_id: "com.example.beta", name: "Beta Studio" }] }] };
  const guesses = async () => (await ownerList(t)).match.hints.filter((h) => h.code === "admob_no_firebase").map((h) => h.package);
  await seedRow(t, { products: ["ga4"], found: { ga4: { at, ...GA4_ENTRY() } } });   // another login's GA4, read: no beta stream
  const id = await seedRow(t, { products: ["admob", "ga4"], found: { admob } });
  assert.deepEqual(await guesses(), [], "its GA4 still pending");
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(id);
  assert.deepEqual(await guesses(), [], "Disconnected before its GA4 scan");
  // once that GA4 was read (none found there either) the guess is made
  t.db.sqlite.prepare("UPDATE connections SET found_json = ? WHERE id = ?")
    .run(JSON.stringify({ admob, ga4: { at, error: "none_found", truncated: false, accounts: [] } }), id);
  assert.deepEqual(await guesses(), ["com.example.beta"]);
  assert.deepEqual(g.calls, []);
});

test("[C-D12] status texts are exactly the D12 strings", async (tc) => {
  assert.equal(STATUS_TEXT.pending, "Jod raha hai\u2026");
  assert.equal(STATUS_TEXT.ok, "Jud gaya \u2705");
  assert.equal(STATUS_TEXT.error, "Fail \u274C");
  assert.equal(STATUS_TEXT.skipped, "Nahi juda (Google pe Allow nahi hua)");
  assert.deepEqual(Object.keys(STATUS_TEXT), ["pending", "ok", "error", "skipped"], "the two row lines are the frontend's");
  // spec \u00a77, the 8 codes (stopped: LD3b) + D17 e1's gmail (the plan's words)
  assert.deepEqual(REASONS, {
    denied: "aapne Allow nahi kiya",
    state: "link purana ho gaya \u2014 dobara Connect dabao",
    google: "Google se jawab nahi mila \u2014 thodi der baad dobara try karo",
    gmail: "Wahi Gmail chuno jo line pe likha hai; naya Gmail jodna hai to upar Connect dabao",
    project: "Google project me setup baaki \u2014 owner se baat karo",
    no_access: "is Google account ko access nahi mila",
    none_found: "is Google account pe koi account nahi mila",
    stopped: "jaanch poori nahi hui \u2014 24 ghante baad apne aap dobara hogi",
    ads_2sv: "Google Ads ke liye passkey / 2-step login chahiye (naya passkey 7 din tak le sakta hai)",
  });
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const fx = fixture();
  fx[`${API.ADMOB}/accounts`] = { account: [] };
  g.routes.api = apiOf(fx);
  const f = await connectFlow(t, tc, { g, tenant: "alpha", grant: [SC("admob"), SC("ga4")].join(" "), scan: false });
  const pend = (await ownerList(t)).connections[0];
  assert.deepEqual(pend.items.map((x) => x.text), ["Jod raha hai\u2026", "Jod raha hai\u2026", "Nahi juda (Google pe Allow nahi hua)"]);
  const s = (await scan(t, f.ids[0], "admob")).json.connections[0];
  assert.deepEqual([item(s, "admob").state, item(s, "admob").error, item(s, "admob").text],
    ["error", "none_found", "Fail \u274C (is Google account pe koi account nahi mila)"]);
});

test("[C-D12] invalid_grant → Disconnected → Reconnect; Reconnect replaces the token of the same row; an API 401 does not disconnect", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const f = await connectFlow(t, tc, { g, tenant: "alpha" });
  const id = f.ids[0];
  const old = connRows(t.db)[0];
  g.routes.refresh = () => new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
  const d = await again(t, id, "admob");
  const c = d.json.connections[0];
  assert.deepEqual([c.disconnected, c.items.every((x) => !x.due)], [true, true]);
  // the claim is undone: no "stopped … dobara hogi" under the Disconnected line, the other entries kept
  assert.deepEqual([item(c, "admob").state, item(c, "ga4").state, "admob" in JSON.parse(connRows(t.db)[0].found_json)], ["pending", "ok", false]);
  // a Reconnect where Google grants none of the row's scopes: denied, the row stays as it was
  const snap = dump(t);
  const none = await connectFlow(t, tc, { g, row: id, tenant: "alpha", grant: "", scan: false });
  assert.equal(none.callback.headers.get("location"), "/?cn_err=denied");
  assert.equal(dump(t), snap, "row and audit_log byte-identical");
  g.routes.refresh = () => ({ access_token: "at-PLAIN-reco", token_type: "Bearer" });
  const r = await connectFlow(t, tc, { g, row: id, tenant: "alpha" });
  // D17: a Reconnect too (its consent may join its Gmail's other line, whose products the token must still cover)
  assert.equal(r.loc.searchParams.get("include_granted_scopes"), "true");
  assert.match(r.callback.headers.get("location"), CN_OK);
  const now = connRows(t.db);
  assert.equal(now.length, 1);
  assert.equal(now[0].id, id);
  assert.notEqual(now[0].enc_token, old.enc_token);
  assert.equal(now[0].disconnected, 0);
  assert.deepEqual(r.scans.map((x) => x.status), [200, 200, 200], "found_json was reset, so all three are scanned again");
  // a GA4 401 right after a good refresh: that product's error, never the row's
  const fx = fixture();
  g.routes.api = (url) => (url.startsWith(`${API.GA4}/accountSummaries`) ? new Response("{}", { status: 401 }) : apiOf(fx)(url));
  const s = (await again(t, id, "ga4")).json.connections[0];
  assert.deepEqual([s.disconnected, item(s, "ga4").state, item(s, "ga4").error, item(s, "admob").state], [false, "error", "no_access", "ok"]);
});

test("[C-D12] a Reconnect where a product is unticked on Google's screen lists it Nahi juda", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob", "ga4"] })).ids[0];
  t.db.sqlite.exec("UPDATE connections SET disconnected = 1");
  const n = g.calls.length;
  const r = await connectFlow(t, tc, { g, row: id, tenant: "alpha", grant: SC("admob") });
  assert.equal(r.loc.searchParams.get("scope"), [SC("admob"), SC("ga4"), ...ID_SCOPES].join(" "));
  const [row] = connRows(t.db);
  assert.deepEqual([row.id, JSON.parse(row.products), JSON.parse(row.skipped), row.granted], [id, ["admob"], ["ga4"], SC("admob")]);
  const c = r.list.connections[0];
  assert.deepEqual(item(c, "ga4"), { product: "ga4", state: "skipped", error: null, text: "Nahi juda (Google pe Allow nahi hua)", due: false });
  assert.deepEqual(c.needs_update, []);
  assert.equal(g.calls.slice(n).some((x) => x.url.startsWith(API.GA4) || (x.form && x.form.scope === SC("ga4"))), false, "no GA4 scan");
});

test("[C-D12] a replaced registry scope shows Update, not Nahi juda", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] })).ids[0];
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  const NEW = "https://www.googleapis.com/auth/admob.example-test";
  REG.connect.admob.scopes = [NEW];
  age(t, id, "admob");   // only the empty refresh set (granted ∩ registry) can make it not due now
  const c = (await ownerList(t)).connections[0];
  assert.deepEqual(c.needs_update, ["admob"]);
  assert.deepEqual([item(c, "admob").state, item(c, "admob").due, item(c, "admob").text], ["ok", false, "Jud gaya ✅"]);
  const n = g.calls.length;
  const s = await scan(t, id, "admob");
  assert.deepEqual([s.status, s.json.error], [409, "not_due"]);
  assert.equal(g.calls.length, n, "nothing to refresh with: no Google call");
  const r = await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false });
  assert.equal(r.loc.searchParams.get("scope"), [NEW, ...ID_SCOPES].join(" "));
  assert.equal(r.loc.searchParams.get("include_granted_scopes"), "true");
  assert.match(r.callback.headers.get("location"), CN_OK);
  const [row] = connRows(t.db);
  assert.deepEqual([row.id, JSON.parse(row.products), row.granted], [id, ["admob"], NEW]);
  assert.deepEqual((await ownerList(t)).connections[0].needs_update, []);
});

test("[C-D12] callback failures redirect with a reason code (and clear the state cookie)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const startOnce = async () => {
    const r = await t.raw("GET", "/api/connect/start?p=admob&tenant=alpha", { ...own(t), headers: { "Sec-Fetch-Site": "same-origin" } });
    const state = new URL(r.headers.get("location")).searchParams.get("state");
    const ck = r.headers.getSetCookie()[0].split(";")[0];
    return { state, ck, nonce: ck.split("=")[1].split(".")[0] };
  };
  const cb = async (qs, cookie) => {
    const r = await t.raw("GET", "/api/connect/callback?" + qs, { ...own(t), cookie });
    assert.equal(r.status, 302);
    assert.ok(r.headers.getSetCookie().some((c) => c.startsWith(CONNECT_COOKIE + "=;") && c.endsWith("Max-Age=0")), qs);
    return new URL(r.headers.get("location"), ORIGIN).searchParams.get("cn_err");
  };
  const s = await startOnce();
  assert.equal(await cb("error=access_denied&state=" + encodeURIComponent(s.state), s.ck), "denied");
  assert.equal(await cb("error=server_error", s.ck), "google");
  const flip = s.state.slice(0, -2) + (s.state.endsWith("AA") ? "BB" : "AA");
  assert.equal(await cb("code=c&state=" + encodeURIComponent(flip), s.ck), "state");
  assert.equal(await cb("code=c&state=" + encodeURIComponent(s.state), undefined), "state");
  assert.equal(await cb("code=c&state=" + encodeURIComponent(s.state), `${CONNECT_COOKIE}=other.x`), "state");
  for (const ck of [`${CONNECT_COOKIE}=${s.nonce}`, `${CONNECT_COOKIE}=${s.nonce}.`]) {   // the right nonce, no PKCE verifier
    assert.equal(await cb("code=c&state=" + encodeURIComponent(s.state), ck), "state", ck);
  }
  assert.equal(await cb("state=" + encodeURIComponent(s.state), s.ck), "state", "no code");
  const q = b64url(JSON.stringify({ v: 1, n: s.nonce, t: "alpha", p: ["admob"], x: Math.floor(Date.now() / 1000) - 1 }));
  assert.equal(await cb("code=c&state=" + encodeURIComponent(q + "." + (await sign(t.env, "cn1", q))), s.ck), "state", "expired");
  const st1 = b64url(JSON.stringify({ v: 1, n: s.nonce, t: "alpha", p: ["admob"], x: Math.floor(Date.now() / 1000) + 60 }));
  assert.equal(await cb("code=c&state=" + encodeURIComponent(st1 + "." + (await sign(t.env, "st1", st1))), s.ck), "state", "a login state");
  assert.equal(g.calls.length, 0, "no exchange for any of these");
  for (const res of [() => new Response("{}", { status: 500 }), () => ({ access_token: "at-PLAIN-x", scope: SC("admob") }),
    () => new Response(null, { status: 302, headers: { Location: "https://evil.example.test/" } }), () => new Response("not json", { status: 200 })]) {
    g.routes.code = res;
    assert.equal(await cb("code=c&state=" + encodeURIComponent(s.state), s.ck), "google");
  }
  assert.deepEqual(connRows(t.db), []);
  assert.deepEqual(g.unexpected, []);
});

test("[C-D12] Google errors map to the 8 reason codes", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", scan: false })).ids[0];
  const fx = fixture();
  const cases = [
    [403, JSON.stringify({ error: { status: "PERMISSION_DENIED", details: [{ reason: "SERVICE_DISABLED" }] } }), "project"],
    [403, JSON.stringify({ error: { message: "AdMob API has not been used in project 0 before or it is disabled." } }), "project"],
    [403, JSON.stringify({ error: { status: "PERMISSION_DENIED" } }), "no_access"],
    [401, "{}", "no_access"], [404, "{}", "no_access"], [429, "{}", "google"], [503, "{}", "google"], [200, "[]", "google"],
  ];
  for (const product of ["admob", "ga4"]) {
    const top = product === "admob" ? `${API.ADMOB}/accounts` : `${API.GA4}/accountSummaries`;
    for (const [status, body, code] of cases) {
      g.routes.api = (url) => (url.split("?")[0] === top ? new Response(body, { status }) : apiOf(fx)(url));
      const c = (await again(t, id, product)).json.connections[0];
      assert.deepEqual([item(c, product).state, item(c, product).error], ["error", code], `${product} ${status} ${body}`);
      assert.equal(item(c, product).text, `Fail ❌ (${REASONS[code]})`);
      assert.equal(c.disconnected, false);
    }
    g.routes.api = (url) => (url.split("?")[0] === top ? (product === "admob" ? { account: [] } : { accountSummaries: [] }) : apiOf(fx)(url));
    assert.equal(item((await again(t, id, product)).json.connections[0], product).error, "none_found");
  }
  // Google Ads: D1 answered with the GoogleAdsFailure wire body
  const d1 = `${API.ADS}/customers:listAccessibleCustomers`;
  const adsCases = [
    [() => adsFailure(401, "authenticationError", "NOT_ADS_USER"), "none_found"],
    [() => adsFailure(401, "authenticationError", "TWO_STEP_VERIFICATION_NOT_ENROLLED"), "ads_2sv"],
    ...["ACTION_NOT_PERMITTED", "CLOUD_PROJECT_NOT_APPROVED_FOR_PRODUCTION", "PROJECT_DISABLED", "MISSING_TOS", "AUTHORIZATION_ERROR",
      "DEVELOPER_TOKEN_NOT_APPROVED"].map((v) => [() => adsFailure(403, "authorizationError", v), "project"]),
    [() => adsFailure(403, "authorizationError", "ACTION_NOT_PERMITTED_FOR_SUSPENDED_ACCOUNT"), "no_access"],
    [() => adsFailure(429, "quotaError", "RESOURCE_EXHAUSTED"), "google"],
    [() => adsFailure(403, "quotaError", "RESOURCE_EXHAUSTED"), "google"],   // the body rule, not only the status
    [() => new Response("[]", { status: 200 }), "google"],   // D1 answers an object
    [() => ({}), "none_found"],
  ];
  for (const [answer, code] of adsCases) {
    g.routes.api = (url) => (url === d1 ? answer() : apiOf(fx)(url));
    const c = (await again(t, id, "ads")).json.connections[0];
    assert.deepEqual([item(c, "ads").state, item(c, "ads").error, c.disconnected], ["error", code, false], code);
    assert.equal(item(c, "ads").text, `Fail ❌ (${REASONS[code]})`);
  }
  // a D2 error in the searchStream array form marks that customer, never the entry
  g.routes.api = (url) => (url === `${API.ADS}/customers/1234500001/googleAds:searchStream|customer`
    ? adsFailure(403, "authorizationError", "ACTION_NOT_PERMITTED", { wrap: true }) : apiOf(fx)(url));
  const w = item((await again(t, id, "ads")).json.connections[0], "ads");
  assert.deepEqual([w.state, w.found.error, w.found.customers[0]], ["ok", null, { id: "1234500001", err: "project" }]);
  assert.deepEqual(w.found.customers[1].children[0].apps, [{ store_id: "com.example.epsilon", store: "GOOGLE_APP_STORE" }]);
  // a failed per-item call marks that item, never the entry
  g.routes.api = (url) => (url.includes("/apps?") ? new Response("{}", { status: 403 }) : apiOf(fx)(url));
  const e = item((await again(t, id, "admob")).json.connections[0], "admob");
  assert.deepEqual([e.state, e.found.error, e.found.accounts[0].err, e.found.accounts[0].ad_units_total], ["ok", null, "no_access", 5]);
  // the refresh: invalid_grant (other test) / unauthorized_client (below) = dead, another 4xx = project, 429 / 5xx = google
  for (const [status, code] of [[400, "project"], [429, "google"], [500, "google"]]) {
    g.routes.refresh = () => new Response(JSON.stringify({ error: "invalid_scope" }), { status });
    assert.equal(item((await again(t, id, "ga4")).json.connections[0], "ga4").error, code);
  }
  // a failed refresh keeps each product's entry shape (§7: Ads lists customers)
  assert.deepEqual(noAt(item((await again(t, id, "ads")).json.connections[0], "ads").found), { error: "google", truncated: false, customers: [] });
  assert.equal(connRows(t.db)[0].disconnected, 0);
  assert.equal(connRows(t.db)[0].found_json.includes("PERMISSION_DENIED"), false, "Google's text is never stored");
  g.routes.refresh = () => new Response(JSON.stringify({ error: "unauthorized_client" }), { status: 401 });
  assert.equal((await again(t, id, "ga4")).json.connections[0].disconnected, true, "unauthorized_client = Disconnected");
});

test("[C-D12] a cold worst-case scan stays within its budget and marks truncated (GA4: Workers Paid budget, six at a time)", async (tc) => {
  const props = Array.from({ length: 205 }, (_, i) => ({
    id: i + 1, name: "Prop " + (i + 1), streams: [{ id: (i + 1) * 10 + 1, pkg: "com.example.p" + (i + 1), app: `1:${i + 1}:android:x` }], project: "projects/" + (i + 1),
  }));
  for (const host of ["partner", "owner"]) {
    const t = await setupPartner();
    // each GA4 call stays open a tick: `peak` = the calls in flight at once (a Worker keeps six connections open)
    const base = apiOf(fixture({ props }));
    let live = 0, peak = 0;
    const api = async (u, rec) => { live += 1; peak = Math.max(peak, live); await new Promise((r) => setImmediate(r)); live -= 1; return base(u, rec); };
    const g = mockGoogle(tc, { api }, { access: true });
    _setJwksForTests(null);   // D19: both hosts check an Access JWT, so the cold scan pays the real team JWKS fetch on both
    const ck = await adminA(t);
    const opt = host === "partner" ? pa(ck) : { base: O, token: t.tokens.owner };
    const f = await connectFlow(t, tc, { g, ...(host === "partner" ? { base: A, cookie: ck } : { base: O, tenant: "alpha" }), products: ["admob", "ga4"], scan: false });
    const id = f.ids[0];
    assert.equal((await scan(t, id, "admob", opt)).status, 200);
    t.resetCaches();
    const [n0, a0, d0, j0] = [g.calls.length, t.assets.calls.length, t.db.calls, g.access];
    peak = 0;
    const r = await scan(t, id, "ga4", opt);
    assert.equal(r.status, 200, r.text);
    const google = g.calls.length - n0, platform = (t.assets.calls.length - a0) + (g.access - j0) + (t.db.calls - d0);
    assert.equal(google, LIMITS.GA4_FETCHES, host);
    // ≤ 12, + 2 (D28) for a line waiting for its "Haan" (this one): its marks read the root list and one D1 batch
    assert.ok(platform <= 14 && google + platform <= 1000, `${host}: ${google} Google + ${platform} platform (Workers Paid: 10,000 subrequests, 1,000 D1)`);
    assert.equal(peak, 6, "property reads six at a time");
    assert.equal(g.access - j0, 1, host + ": the Access JWKS fetch is real and counted");
    const e = item(r.json.connections[0], "ga4").found;
    assert.equal(e.truncated, true);
    const ps = e.accounts[0].properties;
    assert.equal(ps.length, 205);
    assert.ok(ps.slice(0, 199).every((p) => p.streams && p.firebase_project), "refresh 1 + summaries 1 + 199 × 2 = 400");
    assert.ok(ps.slice(199).every((p) => !("streams" in p)), "properties 200–205 listed without streams");
    assert.equal(r.json.match.hints.some((h) => h.code === "admob_no_firebase"), false, "no link guessed from part of the data");
    assert.deepEqual(g.unexpected, []);
  }
  // Google Ads, partner host, cold: D1 lists one manager with 40 direct children
  const t = await setupPartner();
  const g = mockGoogle(tc, { api: apiOf(fixture({ adsChildren: 40 })) });
  const ck = await adminA(t);
  const id = (await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["ads"], scan: false })).ids[0];
  t.resetCaches();
  const [n0, a0, d0] = [g.calls.length, t.assets.calls.length, t.db.calls];
  const r = await scan(t, id, "ads", pa(ck));
  assert.equal(r.status, 200, r.text);
  const google = g.calls.length - n0, platform = (t.assets.calls.length - a0) + (t.db.calls - d0);
  assert.equal(google, LIMITS.FETCHES, "refresh 1 + D1 1 + D2/D3m 2 + 32 D3c");
  assert.ok(google + platform <= 48, `ads: ${google} Google + ${platform} platform`);
  const e = item(r.json.connections[0], "ads").found;
  assert.equal(e.truncated, true);
  const kids = e.customers[0].children;
  assert.deepEqual([e.customers.length, e.customers[0].manager, e.customers[0].children_total, kids.length], [1, true, 40, 40]);
  assert.ok(kids.slice(0, 32).every((k) => k.apps && k.apps.length === 1), "children 1–32 with apps");
  assert.ok(kids.slice(32).every((k) => !("apps" in k) && !("err" in k) && k.name && k.manager === false), "children 33–40 without");
  assert.deepEqual(g.unexpected, []);
});

test("[C-D12] a nextPageToken or more than APPS_KEPT apps marks truncated; a manager child gets no D3c", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", scan: false })).ids[0];
  const fx = fixture();
  g.routes.api = apiOf(fx);
  const found = async (p) => item((await again(t, id, p)).json.connections[0], p).found;
  const MANY = LIMITS.APPS_KEPT + 1;
  for (const [p, key] of [["admob", `${API.ADMOB}/accounts`], ["ga4", `${API.GA4}/accountSummaries`]]) {
    fx[key].nextPageToken = "next-page";
    assert.equal((await found(p)).truncated, true, p + " nextPageToken");
    delete fx[key].nextPageToken;
    assert.equal((await found(p)).truncated, false, p);
  }
  const apps = `${API.ADMOB}/accounts/${pub(1)}/apps`;
  fx[apps] = { apps: Array.from({ length: MANY }, (_, i) => ({ appId: appId(i + 1), platform: "ANDROID", linkedAppInfo: { appStoreId: "com.example.n" + i } })) };
  const a = await found("admob");
  assert.deepEqual([a.truncated, a.accounts[0].apps_total, a.accounts[0].apps.length], [true, MANY, LIMITS.APPS_KEPT]);
  const camp = `${API.ADS}/customers/1234500001/googleAds:searchStream|campaign`;
  fx[camp] = [{ results: Array.from({ length: MANY }, (_, i) => ({ campaign: { appCampaignSetting: { appId: "com.example.n" + i, appStore: "GOOGLE_APP_STORE" } } })) }];
  fx[`${API.ADS}/customers/1234500002/googleAds:searchStream|customer_client`][0].results.push(
    { customerClient: { id: "1234500009", descriptiveName: "Sub MCC", manager: true } });
  const ad = await found("ads");
  assert.deepEqual([ad.truncated, ad.customers[0].apps.length], [true, LIMITS.APPS_KEPT]);
  assert.deepEqual(ad.customers[1].children[1], { id: "1234500009", name: "Sub MCC", manager: true }, "listed without apps");
  assert.equal(g.calls.some((c) => c.url.includes("customers/1234500009")), false, "a manager child gets no D3c");
  assert.deepEqual(g.unexpected, []);
});

test("[C-D12] one scan of a row at a time; a scan right after a finished scan → 409 not_due, 0 fetches; a killed scan lists as Fail (stopped) and waits 24 h", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const owner = async () => ({ token: await signJwt(t.key, claims(OWNER)) });   // the clock moves: a fresh owner JWT
  const [x, y] = await Promise.all([scan(t, id, "admob"), scan(t, id, "admob")]);
  const st = [x.status, y.status].sort();
  assert.ok(st[0] === 200 && [200, 409].includes(st[1]), "one runs; the other lost the claim or found the item no longer due: " + st);
  assert.equal(g.refreshes().length, 1, "one set of Google fetches");
  const refused = async (why) => {
    const n = g.calls.length, before = dump(t);
    const r = await scan(t, id, "admob", await owner());
    assert.deepEqual([r.status, r.json.error], [409, "not_due"], why);
    assert.equal(g.calls.length, n, why + ": 0 Google fetches");
    assert.equal(dump(t), before, why + ": no D1 write");
  };
  await refused("right after a finished scan");
  tc.mock.timers.tick(LIMITS.DUE_OK_MS - 60000);
  await refused("an ok item younger than 24 h");
  tc.mock.timers.tick(61000);
  assert.equal((await scan(t, id, "admob", await owner())).status, 200);
  assert.equal(g.refreshes().length, 2, "past DUE_OK_MS the scan runs");
  // after a fail: due again after 1 h
  g.routes.refresh = () => new Response("{}", { status: 503 });
  tc.mock.timers.tick(LIMITS.DUE_OK_MS + 1000);
  assert.equal(item((await scan(t, id, "admob", await owner())).json.connections[0], "admob").error, "google");
  await refused("a failed item younger than 1 h");
  tc.mock.timers.tick(LIMITS.DUE_ERR_MS + 1000);
  assert.equal((await scan(t, id, "admob", await owner())).status, 200);
  assert.equal(g.refreshes().length, 4, "past DUE_ERR_MS the scan runs");
  // a claim left behind (no end write): Fail (stopped); its fetches already went out, so it waits 24 h, not 1 h (LD3b)
  const now = Date.now();
  t.db.sqlite.prepare("UPDATE connections SET scan_at = ?, found_json = json_set(found_json, '$.admob', json(?))")
    .run(now, JSON.stringify({ at: new Date(now).toISOString(), error: "stopped" }));
  const c = (await t.call("GET", "/api/connect/list?tenant=alpha", await owner())).json.connections[0];
  assert.deepEqual([item(c, "admob").state, item(c, "admob").error, item(c, "admob").due],
    ["error", "stopped", false]);
  assert.equal(item(c, "admob").text, "Fail ❌ (jaanch poori nahi hui — 24 ghante baad apne aap dobara hogi)");
  await refused("a live claim");
  tc.mock.timers.tick(LIMITS.DUE_ERR_MS + 1);
  await refused("a stopped scan at DUE_ERR_MS + 1");
  assert.equal(item((await t.call("GET", "/api/connect/list?tenant=alpha", await owner())).json.connections[0], "admob").due, false);
  tc.mock.timers.tick(LIMITS.DUE_OK_MS - LIMITS.DUE_ERR_MS);   // now DUE_OK_MS + 1 after the claim
  const later = (await t.call("GET", "/api/connect/list?tenant=alpha", await owner())).json.connections[0];
  assert.equal(item(later, "admob").due, true, "due again after 24 h");
  assert.equal((await scan(t, id, "admob", await owner())).status, 200);
  assert.equal(g.refreshes().length, 5, "the old claim no longer blocks");
});

test("[C-D12] a scan right after Connect, Reconnect or Update runs; a disconnected row is not scanned", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const f = await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] });
  assert.deepEqual(f.scans.map((r) => r.status), [200], "Connect");
  const id = f.ids[0];
  assert.equal((await scan(t, id, "admob")).status, 409);
  t.db.sqlite.exec("UPDATE connections SET disconnected = 1");
  age(t, id, "admob");   // only the disconnected rule can refuse now
  assert.equal(item((await ownerList(t)).connections[0], "admob").due, false);
  assert.deepEqual([(await scan(t, id, "admob")).json.error, g.refreshes().length], ["not_due", 1], "a disconnected row");
  const r = await connectFlow(t, tc, { g, row: id, tenant: "alpha" });
  assert.deepEqual(r.scans.map((x) => x.status), [200], "Reconnect");
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  REG.connect.admob.scopes = [...orig, "https://www.googleapis.com/auth/admob.example-extra"];
  const u = await connectFlow(t, tc, { g, row: id, tenant: "alpha" });
  assert.equal(u.loc.searchParams.get("include_granted_scopes"), "true");
  assert.deepEqual(u.scans.map((x) => x.status), [200], "Update");
  assert.equal(g.refreshes().length, 3);
});

test("[C-D12] a stopped item waits DUE_OK_MS, every other failed item DUE_ERR_MS; a scan after Reconnect of a stopped item runs (LD3b)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const entry = (error, ago) => ({ admob: { at: new Date(Date.now() - ago).toISOString(), error, truncated: false, accounts: [] } });
  const others = Object.keys(REASONS).filter((k) => k !== "stopped");
  const rows = {};
  for (const code of others) rows[code] = await seedRow(t, { products: ["admob"], found: entry(code, LIMITS.DUE_ERR_MS + 60000) });
  const s1 = await seedRow(t, { products: ["admob"], found: entry("stopped", LIMITS.DUE_ERR_MS + 60000) });
  const s24 = await seedRow(t, { products: ["admob"], found: entry("stopped", LIMITS.DUE_OK_MS + 60000) });
  const fresh = await seedRow(t, { products: ["admob"], found: entry("google", LIMITS.DUE_ERR_MS - 60000) });
  const due = new Map((await ownerList(t)).connections.map((c) => [c.id, item(c, "admob").due]));
  for (const code of others) assert.equal(due.get(rows[code]), true, code + " is due again after DUE_ERR_MS");
  assert.deepEqual([due.get(s1), due.get(s24), due.get(fresh)], [false, true, false]);
  // the scan route uses the same rule
  const n = g.calls.length;
  assert.deepEqual([(await scan(t, s1, "admob")).json.error, g.calls.length], ["not_due", n], "stopped 1 h ago: 0 fetches");
  assert.equal((await scan(t, rows.google, "admob")).status, 200);
  assert.equal((await scan(t, s24, "admob")).status, 200);
  // Reconnect resets the entry, so the stopped item is scanned right away
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(s1);
  const r = await connectFlow(t, tc, { g, row: s1, tenant: "alpha" });
  assert.match(r.callback.headers.get("location"), CN_OK);
  assert.deepEqual(r.scans.map((x) => x.status), [200], "Reconnect");
  assert.equal(item(r.list.connections.find((c) => c.id === s1), "admob").state, "ok");
});

test("[C-D12] a scan whose client went away still reaches its end write: the scan runs under ctx.waitUntil (LD3b)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = await seedRow(t, { products: ["admob"] });
  const fx = apiOf(fixture());
  let open;
  const gate = new Promise((res) => { open = res; });
  g.routes.api = async (url) => { await gate; return fx(url); };
  const kept = [];
  const ctx = { waitUntil: (p) => { kept.push(p); } };
  const reply = scan(t, id, "admob", { ...own(t), ctx });   // nobody waits on this reply below until the end
  for (let i = 0; i < 2000 && !g.apis().length; i++) await new Promise((r) => setImmediate(r));
  assert.ok(g.apis().length > 0, "the scan is at Google");
  assert.equal(kept.length, 1, "handed to waitUntil before the Google fetches end");
  const mid = JSON.parse(connRows(t.db)[0].found_json).admob;
  assert.equal(mid.error, "stopped");
  open();
  await Promise.all(kept);   // only what the runtime keeps alive after the client left
  const [row] = connRows(t.db);
  assert.deepEqual([noAt(JSON.parse(row.found_json).admob), row.scan_at], [ADMOB_ENTRY(), null]);
  const r = await reply;
  assert.deepEqual([r.status, item(r.json.connections[0], "admob").state], [200, "ok"], "the reply waits on the same work");
});

test("[C-D12] a scan that read the row before another scan finished cannot claim it (the due gate is not raced)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  const real = t.db.prepare.bind(t.db);
  tc.mock.method(t.db, "prepare", (sql) => {
    // between this scan's read and its claim, another scan claims and finishes
    if (sql.includes("scan_at IS NULL OR scan_at <")) {
      t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.admob', json(?))")
        .run(JSON.stringify({ at: new Date().toISOString(), error: null, truncated: false, accounts: [] }));
    }
    return real(sql);
  });
  const n = g.calls.length;
  const r = await scan(t, id, "admob");
  assert.equal(r.status, 200);
  assert.equal(g.calls.length, n, "no Google call: the claim did not match the row it read");
  assert.deepEqual(noAt(item(r.json.connections[0], "admob").found), { error: null, truncated: false, accounts: [] });
});

test("[C-D12] a scan that read the row before another scan found the token dead cannot claim it (one refresh grant)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc, { refresh: () => new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 }) });
  const id = await seedRow(t, { products: ["admob"] });
  const real = t.db.prepare.bind(t.db);
  let inner = null, fired = false;
  tc.mock.method(t.db, "prepare", (sql) => {
    const st = real(sql);
    // between this scan's read and its claim, a whole other scan runs: claim, dead refresh, Disconnected (scan_at back to NULL)
    if (!fired && sql.includes("scan_at IS NULL OR scan_at <")) {
      fired = true;
      return { bind: (...a) => ({ run: async () => { inner = await scan(t, id, "admob"); return st.bind(...a).run(); } }) };
    }
    return st;
  });
  const r = await scan(t, id, "admob");
  assert.deepEqual([inner.status, inner.json.connections[0].disconnected], [200, true]);
  assert.deepEqual([r.status, r.json.connections[0].disconnected], [200, true]);
  assert.equal(g.refreshes().length, 1, "one refresh_token grant: the later claim misses a Disconnected row");
  assert.deepEqual(g.apis(), [], "no Google API call");
  const [row] = connRows(t.db);
  assert.deepEqual([row.disconnected, row.found_json, row.scan_at], [1, "{}", null]);
});

test("[C-D12] a reconnect during a scan keeps the new token", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  t.db.sqlite.exec("UPDATE connections SET disconnected = 0");
  const fx = apiOf(fixture());
  let after = null;
  g.routes.api = async (url) => {
    if (!after && url.startsWith(`${API.ADMOB}/accounts?`)) {
      const r = await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false });
      assert.match(r.callback.headers.get("location"), CN_OK);
      after = connRows(t.db)[0];
    }
    return fx(url);
  };
  const s = await scan(t, id, "admob");
  assert.equal(s.status, 200);
  const [row] = connRows(t.db);
  assert.equal(row.enc_token, after.enc_token);
  assert.equal(row.found_json, "{}", "the old scan's end write changed nothing");
  assert.equal(row.scan_at, null);
});

test("[C-D12] a scan that read the row before an Update landed cannot claim it: no refresh with the old token, and the next scan runs (LD3a)", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  REG.connect.admob.scopes = [...orig, "https://www.googleapis.com/auth/admob.example-extra"];   // needs_update
  const real = t.db.prepare.bind(t.db);
  let fired = false;
  tc.mock.method(t.db, "prepare", (sql) => {
    const st = real(sql);
    // between this scan's read and its claim, the Update lands (found_json stays '{}', only enc_token tells them apart)
    if (!fired && sql.includes("scan_at IS NULL OR scan_at <")) {
      fired = true;
      return { bind: (...a) => ({ run: async () => {
        assert.match((await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false })).callback.headers.get("location"), CN_OK);
        return st.bind(...a).run();
      } }) };
    }
    return st;
  });
  const r = await scan(t, id, "admob");
  assert.ok(fired, "the Update ran before the claim");
  assert.equal(r.status, 200);
  assert.equal(g.refreshes().length, 0, "no refresh_token grant with the old token");
  assert.equal(connRows(t.db)[0].found_json, "{}");
  const n = await scan(t, id, "admob");
  assert.deepEqual([n.status, item(n.json.connections[0], "admob").state], [200, "ok"], "the scan after the Update runs");
  assert.equal(g.refreshes().length, 1);
});

/** Scan A (admob) started and held at Google (its claim made); `open()` lets it finish. GA4 is never held. */
async function heldScan(t, g, id) {
  const fx = apiOf(fixture());
  let open;
  const gate = new Promise((res) => { open = res; });
  g.routes.api = async (url) => { if (url.startsWith(API.ADMOB + "/")) await gate; return fx(url); };
  const reply = scan(t, id, "admob");
  for (let i = 0; i < 2000 && !g.apis().length; i++) await new Promise((r) => setImmediate(r));
  assert.ok(g.apis().length > 0, "scan A is at Google");
  return { reply, open };
}

test("[C-D12] a scan that reads the row while another scan is in flight cannot claim it: 0 Google calls, and the first scan's end write lands", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = await seedRow(t, { products: ["admob", "ga4"] });
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const a = await heldScan(t, g, id);
  tc.mock.timers.tick(LIMITS.CLAIM_MS - 1000);   // A's claim is old, but younger than CLAIM_MS
  const n = g.calls.length;
  const b = await scan(t, id, "ga4");   // B reads the row after A's claim
  assert.equal(b.status, 200);
  assert.equal(g.calls.length, n, "B made 0 Google calls");
  assert.deepEqual([item(b.json.connections[0], "admob").error, item(b.json.connections[0], "ga4").state], ["stopped", "pending"]);
  a.open();
  assert.equal((await a.reply).status, 200);
  const [row] = connRows(t.db);
  const found = JSON.parse(row.found_json);
  assert.deepEqual([noAt(found.admob), "ga4" in found, row.scan_at], [ADMOB_ENTRY(), false, null], "A's end write landed");
});

test("[C-D12] a claim older than CLAIM_MS is taken over by a new scan: the old scan's end write changes nothing", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = await seedRow(t, { products: ["admob", "ga4"] });
  tc.mock.timers.enable({ apis: ["Date"], now: Date.now() });
  const a = await heldScan(t, g, id);
  tc.mock.timers.tick(LIMITS.CLAIM_MS + 1);
  const b = await scan(t, id, "ga4");
  assert.deepEqual([b.status, item(b.json.connections[0], "ga4").state], [200, "ok"], "B took the old claim over");
  const before = dump(t);
  a.open();
  assert.equal((await a.reply).status, 200);
  assert.equal(dump(t), before, "the old scan's end write changed nothing");
  const found = JSON.parse(connRows(t.db)[0].found_json);
  assert.deepEqual([found.admob.error, noAt(found.ga4)], ["stopped", GA4_ENTRY()]);
});

test("[C-D12] Google ids are checked before any URL and no fetch follows a redirect", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", scan: false })).ids[0];
  const fx = fixture();
  fx[`${API.ADMOB}/accounts`] = { account: [{ publisherId: "pub-1/../x" }, { publisherId: pub(1) }] };
  fx[`${API.GA4}/accountSummaries`].accountSummaries[0].propertySummaries.push({ property: "properties/2?x", displayName: "Bad" });
  fx[`${API.ADS}/customers:listAccessibleCustomers`].resourceNames.push("customers/1/x");
  fx[`${API.ADS}/customers/1234500002/googleAds:searchStream|customer_client`][0].results.push({ customerClient: { id: "3/x", descriptiveName: "Bad", manager: false } });
  g.routes.api = apiOf(fx);
  const a = item((await scan(t, id, "admob")).json.connections[0], "admob").found;
  const ga = item((await scan(t, id, "ga4")).json.connections[0], "ga4").found;
  const ad = item((await scan(t, id, "ads")).json.connections[0], "ads").found;
  assert.deepEqual(a.accounts[0], { id: "pub-1/../x", err: "no_access" });
  assert.equal(a.accounts[1].apps_total, 4);
  assert.deepEqual(ga.accounts[0].properties[2], { id: "properties/2?x", name: "Bad", err: "no_access" });
  assert.deepEqual(ad.customers[2], { id: "customers/1/x", err: "no_access" });
  assert.deepEqual(ad.customers[1].children[1], { id: "3/x", name: "Bad", manager: false, err: "no_access" });
  assert.equal(ad.customers[1].children[0].apps.length, 1, "the good child is still read");
  assert.equal(g.calls.some((c) => c.url.includes("pub-1/") || c.url.includes("properties/2?x") || c.url.includes("properties/2%3F")
    || c.url.includes("customers/1/") || c.url.includes("3/x") || c.url.includes("3%2Fx")), false);
  assert.ok(g.calls.length > 5 && g.calls.every((c) => c.redirect === "manual"));
  const n = g.calls.length;
  g.routes.api = (url) => (url.split("?")[0] === `${API.ADMOB}/accounts` ? new Response(null, { status: 302, headers: { Location: "https://evil.example.test/x" } }) : apiOf(fx)(url));
  const r = item((await again(t, id, "admob")).json.connections[0], "admob");
  assert.deepEqual([r.state, r.error], ["error", "google"]);
  assert.equal(g.calls.slice(n).some((c) => c.url.includes("evil")), false, "nothing sent to the redirect target");
  assert.deepEqual(g.unexpected, []);
});

test("[C-D12] disconnect deletes the ciphertext, writes an audit row and calls no Google endpoint", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha" })).ids[0];
  const n = g.calls.length;
  const d = await del(t, id);
  assert.deepEqual([d.status, d.json.deleted, d.json.connections], [200, 1, []]);
  assert.equal(g.calls.length, n, "0 fetches: no revoke at Google");
  assert.deepEqual(connRows(t.db), []);
  assert.deepEqual(audits(t, "disconnect"), [{ actor: OWNER, tenant_id: "alpha", action: "disconnect", detail: JSON.stringify({ row: id }) }]);
  assert.deepEqual(audits(t, "connect").map((r) => JSON.parse(r.detail)), [{ row: id, products: ALL }]);
  assert.equal((await del(t, id)).status, 404);
});

test("[C-D12] a registry scope change flags needs_update; Update replaces the token; a removed scope leaves the refresh request", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] })).ids[0];
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  const EXTRA = "https://www.googleapis.com/auth/admob.example-extra";
  REG.connect.admob.scopes = [...orig, EXTRA];
  const c = (await ownerList(t)).connections[0];
  assert.deepEqual([c.needs_update, item(c, "admob").state], [["admob"], "ok"]);
  const p = await again(t, id, "admob");
  assert.deepEqual([p.status, item(p.json.connections[0], "admob").state], [200, "ok"], "old features keep working before Update");
  assert.equal(g.refreshes().at(-1).form.scope, orig.join(" "), "the refresh never asks the not-yet-granted scope");
  const old = connRows(t.db)[0];
  const r = await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false });
  assert.equal(r.loc.searchParams.get("scope"), [...orig, EXTRA, ...ID_SCOPES].join(" "));
  assert.equal(r.loc.searchParams.get("include_granted_scopes"), "true");
  const [row] = connRows(t.db);
  assert.deepEqual([row.id, row.granted], [id, [...orig, EXTRA].join(" ")]);
  assert.notEqual(row.enc_token, old.enc_token);
  assert.deepEqual((await ownerList(t)).connections[0].needs_update, []);
  REG.connect.admob.scopes = [EXTRA];
  await scan(t, id, "admob");
  assert.equal(g.refreshes().at(-1).form.scope, EXTRA, "the removed scope is never asked again");
});

test("[C-D12] an Update where the new scope is unticked on Google's screen keeps the product on its old scope", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] })).ids[0];
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  REG.connect.admob.scopes = [...orig, "https://www.googleapis.com/auth/admob.example-extra"];
  const u = await connectFlow(t, tc, { g, row: id, tenant: "alpha", grant: orig.join(" ") });
  assert.match(u.callback.headers.get("location"), CN_OK);
  const [row] = connRows(t.db);
  assert.deepEqual([row.id, JSON.parse(row.products), JSON.parse(row.skipped), row.granted], [id, ["admob"], [], orig.join(" ")]);
  const c = u.list.connections[0];
  assert.deepEqual(c.needs_update, ["admob"], "the Update line stays");
  assert.deepEqual(u.scans.map((x) => x.status), [200], "old features keep working (LD4)");
  assert.deepEqual([item(c, "admob").state, item(c, "admob").text], ["ok", "Jud gaya ✅"]);
  assert.equal(g.refreshes().at(-1).form.scope, orig.join(" "));
});

test("[C-D12] past LIST_FOUND_MAX every row's Kya mila stays reachable and no hint is guessed", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const big = (i) => ({ admob: { at: new Date().toISOString(), error: null, truncated: false, accounts: [{ id: pub(1), apps_total: 120, ad_units_total: 0,
    apps: Array.from({ length: 120 }, (_, k) => ({ id: appId(k), platform: "ANDROID", store_id: `com.example.r${i}k${k}`, name: "N".repeat(200) })) }] } });
  const ids = [];
  const at = (i) => `2026-10-01T00:00:${String(i).padStart(2, "0")}.000Z`;
  // the first (never cut) row also has a GA4 property with an app stream and no Firebase link: a hint when nothing is cut
  const ga4 = { at: new Date().toISOString(), error: null, truncated: false, accounts: [{ id: "accounts/1", name: "A", properties: [{ id: "properties/2", name: "G",
    firebase_project: null, streams: [{ id: "properties/2/dataStreams/21", platform: "ANDROID", package: "com.example.gamma", firebase_app: "1:222:android:c1" }] }] }] };
  ids.push(await seedRow(t, { products: ["admob", "ga4"], found: { ...big(0), ga4 }, owner_made: 1, created_at: at(0) }));
  assert.deepEqual([(await ownerList(t)).match.hints.map((h) => h.code).includes("ga4_no_firebase"), (await ownerList(t)).match.partial], [true, false]);
  for (let i = 1; i < 22; i++) ids.push(await seedRow(t, { products: ["admob"], found: big(i), owner_made: 1, created_at: at(i) }));
  assert.ok(JSON.stringify(big(0)).length > 30000);
  const l = await ownerList(t);
  const cut = l.connections.filter((c) => item(c, "admob").truncated);
  assert.ok(cut.length > 0 && cut.length < 22);
  assert.equal(item(l.connections[0], "admob").found.accounts[0].apps.length, 120);
  assert.ok(item(l.connections[0], "ga4").found, "the row with the hint is not cut");
  for (const c of cut) assert.equal("found" in item(c, "admob"), false);
  assert.equal(l.match.partial, true);
  assert.deepEqual(l.match.hints, [], "nothing guessed once any row is cut");
  assert.equal(l.match.apps.some((a) => a.package.startsWith("com.example.r21k")), false, "a cut row is out of match");
  for (const c of cut) {
    const one = await t.call("GET", "/api/connect/list?row=" + c.id, own(t));
    const i = ids.indexOf(c.id);
    assert.deepEqual(noAt(item(one.json.connections[0], "admob").found), noAt(big(i).admob));
  }
  const last = await again(t, ids[21], "admob");
  assert.deepEqual(noAt(item(last.json.connections.find((c) => c.id === ids[21]), "admob").found), ADMOB_ENTRY());
  assert.deepEqual(last.json.connections.map((c) => c.id), ids, "the array keeps its order");
  // partner host: an owner-made row adds nothing to the size sum (its found is never sent there)
  const p = await setupPartner();
  mockGoogle(tc);
  const ck = await adminA(p);
  const huge = { admob: { ...big(0).admob, accounts: [{ ...big(0).admob.accounts[0], apps: Array.from({ length: 1700 }, (_, k) => ({ id: appId(k), platform: "ANDROID", store_id: "com.example.h" + k, name: "N".repeat(200) })) }] } };
  await seedRow(p, { products: ["admob"], found: huge, owner_made: 1, created_at: "2026-09-01T00:00:00.000Z" });
  assert.ok(JSON.stringify(huge).length > LIMITS.LIST_FOUND_MAX);
  await seedRow(p, { products: ["admob"], found: big(1), owner_made: 0 });
  const pl = (await p.call("GET", "/api/connect/list", pa(ck))).json;
  assert.equal(item(pl.connections[1], "admob").found.accounts[0].apps.length, 120);
  assert.equal(pl.match.partial, false);
  assert.equal(g.unexpected.length, 0);
});

// ── C-L1 / C-L2 / C-D2a ────────────────────────────────────────────────────────────────────────

test("[C-L1] an alpha session never reaches /api/connect/* on beta", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  await seedUser(t.db, { email: ADMIN_B, role: "partner_admin", tenants: ["beta"] });
  const id = await seedRow(t, { tenant: "beta" });
  const before = dump(t);
  for (const [, p] of ROUTES) {
    for (const m of ["GET", "POST"]) {
      for (const qs of ["", "?tenant=beta", "?row=" + id]) {
        const r = await t.raw(m, "/api/connect/" + p.split("?")[0] + qs, { ...pa(ck, B), headers: { "Sec-Fetch-Site": "same-origin" },
          body: m === "POST" ? { id, product: "admob" } : undefined, origin: B });
        assert.ok(r.status < 200 || r.status > 399, `${m} ${p}${qs} → ${r.status}`);
      }
    }
  }
  assert.equal(dump(t), before);
  assert.deepEqual(g.calls, []);
});

test("[C-L1] start refuses a request that is not same-origin", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  for (const opt of [own(t), pa(ck)]) {
    for (const sfs of ["cross-site", "same-site", "none", null]) {
      const r = await t.raw("GET", "/api/connect/start?p=admob" + (opt.base ? "" : "&tenant=alpha"), { ...opt, headers: sfs ? { "Sec-Fetch-Site": sfs } : {} });
      assert.deepEqual([r.status, r.headers.get("location")], [302, "/?cn_err=state"], String(sfs));
      assert.equal(r.headers.getSetCookie().length, 0);
    }
  }
  assert.deepEqual(g.calls, []);
});

test("[C-L1] a validly signed callback state cannot cross tenants", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  const betaRow = await seedRow(t, { tenant: "beta" });
  const before = dump(t);
  const n = "nonce-test-0000000001", v = "verifier-test-000000000000000000000000001";
  const cookie = `${CONNECT_COOKIE}=${n}.${v}`;
  const signed = async (p, h = "alpha.example.test") => {
    const q = b64url(JSON.stringify({ v: 1, n, h, x: Math.floor(Date.now() / 1000) + 300, ...p }));
    return encodeURIComponent(q + "." + (await sign(t.env, "cn1", q)));
  };
  const loc = (r) => r.headers.get("location");
  // (i) new mode for beta on alpha's host
  const i = await t.raw("GET", "/api/connect/callback?code=c&state=" + (await signed({ t: "beta", p: ["admob"] })), { ...pa(ck), cookie: ck + "; " + cookie });
  assert.equal(loc(i), "/?cn_err=state");
  // (ii) row mode: tenant alpha, a beta row, on the owner host
  const ii = await t.raw("GET", "/api/connect/callback?code=c&state=" + (await signed({ t: "alpha", r: betaRow }, "localhost")), { ...own(t), cookie });
  assert.equal(loc(ii), "/?cn_err=state");
  // (iii) the same row-mode state on alpha's host
  const iii = await t.raw("GET", "/api/connect/callback?code=c&state=" + (await signed({ t: "alpha", r: betaRow })), { ...pa(ck), cookie: ck + "; " + cookie });
  assert.equal(loc(iii), "/?cn_err=state");
  assert.equal(dump(t), before, "beta row byte-identical, no audit row");
  assert.equal(g.calls.filter((c) => c.url === GOOGLE.TOKEN_URL).length, 0);
  // control: the same kind of state for alpha does reach the exchange
  const ok = await t.raw("GET", "/api/connect/callback?code=c&state=" + (await signed({ t: "alpha", p: ["admob"] })), { ...pa(ck), cookie: ck + "; " + cookie });
  assert.equal(loc(ok), "/?cn_err=denied");
  assert.equal(g.calls.filter((c) => c.url === GOOGLE.TOKEN_URL).length, 1);
});

test("[C-L2] an owner-made connection is status-only on the partner host", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc, { api: apiOf(fixture({ mark: "Ownerseen" })) });
  const ck = await adminA(t);
  // AdMob + GA4: here every company covers the root build, so an owner-made Google Ads line may be the owner card's (D26b), which
  // no partner host gets at all (d26b.test.js); an owner-made line on a partner's line, Google Ads too: d26b.test.js (D16)
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob", "ga4"] })).ids[0];
  const MARKS = ["Ownerseen", pub(9), OWNER];
  const full = await t.call("GET", "/api/connect/list?tenant=alpha", own(t));
  for (const s of MARKS) assert.ok(full.text.includes(s), "owner host gets it in full: " + s);
  const pl = await t.call("GET", "/api/connect/list", pa(ck));
  for (const s of MARKS) assert.equal(pl.text.includes(s), false, s);
  const c = pl.json.connections[0];
  assert.deepEqual(Object.keys(c).sort(), ["disconnected", "id", "items", "needs_update", "owner_made"]);
  assert.deepEqual(c.items[0], { product: "admob", state: "ok", error: null, text: "Jud gaya ✅" });
  assert.deepEqual(pl.json.match, { apps: [], hints: [], partial: false });
  assert.equal((await t.call("GET", "/api/connect/list?row=" + id, pa(ck))).status, 404);
  assert.equal((await scan(t, id, "admob", pa(ck))).status, 404);
  assert.equal((await del(t, id, pa(ck))).status, 404);
  // a partner Reconnect of the (now broken) owner-made row makes it partner-made with nothing the owner's login found
  t.db.sqlite.exec("UPDATE connections SET disconnected = 1");
  g.routes.api = apiOf(fixture());
  const r = await connectFlow(t, tc, { g, base: A, cookie: ck, row: id, scan: false });
  assert.match(r.callback.headers.get("location"), CN_OK);
  const [row] = connRows(t.db);
  assert.deepEqual([row.owner_made, row.found_json, row.consent_by], [0, "{}", ADMIN_A]);
  const after = await t.call("GET", "/api/connect/list", pa(ck));
  for (const s of MARKS) assert.equal(after.text.includes(s), false, s);
  // an owner Update of a partner-made row makes it owner-made: status only for the partner again
  const pid = (await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob"] })).ids[0];
  assert.match((await connectFlow(t, tc, { g, row: pid, tenant: "alpha", scan: false })).callback.headers.get("location"), CN_OK);
  const pc = (await t.call("GET", "/api/connect/list", pa(ck))).json.connections.find((x) => x.id === pid);
  assert.deepEqual([pc.owner_made, "due" in pc.items[0], "found" in pc.items[0]], [true, false, false]);
});

test("[C-L2] a token-dead result after a Reconnect / Update landed during the refresh changes nothing and leaks no owner marks to the partner", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc, { api: apiOf(fixture({ mark: "Ownerseen" })) });
  const ck = await adminA(t);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"] })).ids[0];
  const MARKS = ["Ownerseen", pub(9), OWNER];
  assert.ok(MARKS.slice(0, 2).every((s) => connRows(t.db)[0].found_json.includes(s)), "the owner's login found them");
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  REG.connect.admob.scopes = [...orig, "https://www.googleapis.com/auth/admob.example-extra"];   // needs_update: the partner may Update it
  age(t, id, "admob");
  let after = null;
  g.routes.refresh = async () => {
    // the partner's Update lands while the owner's refresh is at Google, which then answers invalid_grant
    const u = await connectFlow(t, tc, { g, base: A, cookie: ck, row: id, scan: false });
    assert.match(u.callback.headers.get("location"), CN_OK);
    after = dump(t);
    return new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
  };
  assert.equal((await scan(t, id, "admob")).status, 200);
  assert.ok(after, "the Update ran during the refresh");
  assert.equal(dump(t), after, "the token-dead write changed nothing");
  const [row] = connRows(t.db);
  assert.deepEqual([row.owner_made, row.disconnected, row.found_json, row.consent_by], [0, 0, "{}", ADMIN_A]);
  const pl = await t.call("GET", "/api/connect/list", pa(ck));
  assert.equal(pl.status, 200);
  for (const s of MARKS) assert.equal(pl.text.includes(s), false, s);
});

test("[C-D2a] roas OFF for alpha → the Ads Kya mila never reaches alpha's host", async (tc) => {
  const ADS_DATA = ["1234500001", "1234500002", "1234500003", "Alpha Ads", "Alpha MCC", "Alpha Child", "com.example.delta", "com.example.epsilon"];
  for (const off of [true, false]) {
    const t = await setupPartner();
    if (off) {
      await seedOff(t.db, "alpha", "roas");
      t.resetCaches();
    }
    const ck = await adminA(t);
    const g = mockGoogle(tc);
    const f = await connectFlow(t, tc, { g, base: A, cookie: ck });
    assert.match(f.callback.headers.get("location"), CN_OK);
    const id = f.ids[0];
    assert.deepEqual(f.scans.map((r) => r.status), off ? [200, 200] : [200, 200, 200], "Ads is due on alpha's host only with roas ON");
    if (off) {
      assert.deepEqual(item(f.list.connections[0], "ads"), { product: "ads", state: "ok", error: null, text: "Jud gaya ✅", due: false });
      const n = g.calls.length;
      const r = await scan(t, id, "ads", pa(ck));
      assert.deepEqual([r.status, r.json.field], [400, "product"]);
      assert.equal(g.calls.length, n, "no Google call (no refresh either) for a hidden product");
      assert.equal(adsCalls(g).length, 0, "no googleads fetch for a hidden product");
    }
    // the owner scans Ads of that row on the owner host: stored, and the owner host gets it
    const o = await again(t, id, "ads");
    assert.equal(o.status, 200);
    assert.ok(ADS_DATA.every((s) => o.text.includes(s)));
    assert.equal(JSON.parse(connRows(t.db)[0].found_json).ads.customers.length, 2);
    const replies = [await t.call("GET", "/api/connect/list", pa(ck)), await t.call("GET", "/api/connect/list?row=" + id, pa(ck)), await again(t, id, "admob", pa(ck))];
    for (const r of replies) {
      assert.equal(r.status, 200);
      for (const s of ADS_DATA) assert.equal(r.text.includes(s), !off, `roas ${off ? "OFF" : "ON"}: ${s}`);
    }
    for (const r of [replies[0], replies[2]]) assert.equal(r.json.match.apps.some((a) => "ads" in a), !off);
    if (!off) continue;
    // a hidden entry adds 0 to the size sum: a second alpha row keeps its found and the match does not change
    t.db.sqlite.prepare("UPDATE connections SET created_at = ? WHERE id = ?").run("2026-01-01T00:00:00.000Z", id);
    const id2 = (await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob", "ga4"] })).ids[0];
    const L0 = (await t.call("GET", "/api/connect/list", pa(ck))).json;
    assert.ok(L0.match.hints.length > 0);
    const big = { at: new Date().toISOString(), error: null, truncated: false,
      customers: Array.from({ length: 3000 }, (_, k) => ({ id: String(1234600000 + k), name: "N".repeat(200), manager: false, apps: [] })) };
    assert.ok(JSON.stringify(big).length > LIMITS.LIST_FOUND_MAX);
    t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.ads', json(?)) WHERE id = ?").run(JSON.stringify(big), id);
    const L1 = await t.call("GET", "/api/connect/list", pa(ck));
    const second = (L) => L.connections.find((c) => c.id === id2);
    assert.deepEqual(L1.json.connections.map((c) => c.id), [id, id2]);
    assert.ok(item(second(L0), "admob").found);
    assert.deepEqual(second(L1.json), second(L0));
    assert.equal(L1.json.connections.some((c) => c.items.some((x) => x.truncated)), false);
    assert.deepEqual(L1.json.match, L0.match);
    assert.equal(L1.text.includes("N".repeat(50)), false);
  }
});

// ── C-P9 (D17e): the Gmail of a line ─────────────────────────────────────────────────────────────

/** A synthetic Google account of an id_token: sub + an email (mixed case: the Worker lower-cases it); `o` adds / replaces claims. */
const GM = (n, o = {}) => ({ sub: "1000000000000000000" + n, email: `Gmail.${n}@Example.test`, ...o });
const gm = (n) => `gmail.${n}@example.test`;
const bodyOf = (r) => (r.text || Buffer.from(r.bytes || []).toString("latin1")) + JSON.stringify([...r.headers]);

test("[C-P9] a line shows the Gmail of its consent (the id_token checked like a sign-in): the owner host every line, a partner host only its own; only sub + Gmail kept, the id_token never stored, sent or logged", async (tc) => {
  const t = await setupPartner();
  const lines = [];
  for (const k of ["log", "error", "warn", "info"]) tc.mock.method(console, k, (...a) => lines.push(a.map(String).join(" ")));
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  g.ident = GM(1);
  const p = await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob"] });   // the partner's own line
  g.ident = GM(2);
  const o = await connectFlow(t, tc, { g, tenant: "alpha", products: ["ga4"] });          // the owner's line for alpha
  for (const x of [p, o]) assert.match(x.callback.headers.get("location"), CN_OK);
  const bySide = (a, b) => a[0] - b[0];
  assert.deepEqual(connRows(t.db).map((r) => [r.owner_made, r.google_sub, r.google_email]).sort(bySide), [[0, GM(1).sub, gm(1)], [1, GM(2).sub, gm(2)]]);
  assert.deepEqual((await ownerList(t)).connections.map((c) => [+c.owner_made, c.gmail]).sort(bySide), [[0, gm(1)], [1, gm(2)]]);
  const pl = await t.call("GET", "/api/connect/list", pa(ck));
  assert.deepEqual(pl.json.connections.map((c) => [+c.owner_made, c.gmail]).sort(bySide), [[0, gm(1)], [1, undefined]]);
  assert.equal(pl.text.includes("gmail.2"), false, "the owner's Gmail never reaches the partner host");
  // the id_token: nowhere in the database, a response, a header or a log line (neither whole nor its claims or signature part)
  assert.equal(g.idTokens.length, 2);
  const seen = [dump(t), lines.join("\n"), pl.text, ...[p, o].flatMap((f) => [f.start, f.callback, ...f.scans].map(bodyOf))].join("\n");
  for (const v of g.idTokens) for (const part of [v, ...v.split(".").slice(1)]) assert.equal(seen.includes(part), false);
  assert.equal(g.jwks, 1, "Google's keys fetched once, then cached");
  assert.deepEqual(g.unexpected, []);
});

test("[C-P9] the same Gmail connecting again updates its own line (one line, products joined, new token, looked at again); another Gmail, the other side or another company gets a new line; a denied consent changes nothing", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  const ID = ID_SCOPES.join(" ");
  g.ident = GM(1);
  await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob"] });
  const [r1] = connRows(t.db);
  // GA4 ticked now; Google also returns the earlier AdMob grant (include_granted_scopes)
  const f = await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["ga4"], grant: [SC("admob"), SC("ga4"), ID].join(" "), scan: false });
  assert.match(f.callback.headers.get("location"), CN_OK);
  let rows = connRows(t.db);
  assert.equal(rows.length, 1, "one line");
  assert.deepEqual([rows[0].id, rows[0].created_at, JSON.parse(rows[0].products), JSON.parse(rows[0].skipped), rows[0].google_email, rows[0].found_json],
    [r1.id, r1.created_at, ["admob", "ga4"], [], gm(1), "{}"]);
  assert.notEqual(rows[0].enc_token, r1.enc_token, "the new consent's token");
  const items = (await t.call("GET", "/api/connect/list", pa(ck))).json.connections[0].items;
  assert.deepEqual(items.map((x) => [x.product, x.due]), [["admob", true], ["ga4", true]], "both looked at again with the new token");
  assert.deepEqual(audits(t, "connect").map((a) => JSON.parse(a.detail)), [{ row: r1.id, products: ["admob"] }, { row: r1.id, products: ["admob", "ga4"] }]);
  // an earlier product the new token no longer covers: Nahi juda (as a Reconnect)
  await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["ga4"], grant: [SC("ga4"), ID].join(" "), scan: false });
  rows = connRows(t.db);
  assert.deepEqual([rows.length, JSON.parse(rows[0].products), JSON.parse(rows[0].skipped)], [1, ["ga4"], ["admob"]]);
  // nothing granted for what was ticked: denied, the matching line stays as it was
  const snap = dump(t);
  const d = await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["ads"], grant: ID, scan: false });
  assert.equal(d.callback.headers.get("location"), "/?cn_err=denied");
  assert.equal(dump(t), snap);
  // another Gmail; the owner's side with the same Gmail; another company → each its own new line; the owner again → its line
  g.ident = GM(2);
  await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob"], scan: false });
  g.ident = GM(1);
  await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false });
  await connectFlow(t, tc, { g, tenant: "beta", products: ["admob"], scan: false });
  await connectFlow(t, tc, { g, tenant: "alpha", products: ["ga4"], grant: [SC("admob"), SC("ga4"), ID].join(" "), scan: false });
  const sum = connRows(t.db).map((r) => JSON.stringify([r.tenant_id, r.owner_made, r.google_email, JSON.parse(r.products)])).sort();
  assert.deepEqual(sum, [["alpha", 0, gm(1), ["ga4"]], ["alpha", 0, gm(2), ["admob"]], ["alpha", 1, gm(1), ["admob", "ga4"]], ["beta", 1, gm(1), ["admob"]]]
    .map((x) => JSON.stringify(x)));
});

test("[C-P9] two consents of one Gmail landing together (two tabs) never make two lines: the one that finds the other's line already there saves nothing (cn_err=state), its retry updates that line", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  g.ident = GM(1);
  // the other tab's line (same company, side and Gmail) lands after this callback looked for one, before its write
  const batch = t.db.batch.bind(t.db);
  let other = null;
  tc.mock.method(t.db, "batch", async (stmts) => {
    if (!other && stmts[0]._sql.startsWith("INSERT INTO connections")) {
      other = await seedRow(t, { products: ["ga4"] });
      t.db.sqlite.prepare("UPDATE connections SET google_sub = ?, google_email = ? WHERE id = ?").run(GM(1).sub, gm(1), other);
    }
    return batch(stmts);
  });
  const f = await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob"], scan: false });
  assert.equal(f.callback.headers.get("location"), "/?cn_err=state");
  assert.deepEqual(connRows(t.db).map((r) => r.id), [other], "one line");
  assert.deepEqual(audits(t, "connect"), []);
  const again = await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["admob"], scan: false });
  assert.match(again.callback.headers.get("location"), CN_OK);
  const rows = connRows(t.db);
  assert.deepEqual([rows.length, rows[0].id, rows[0].google_email, JSON.parse(rows[0].products)], [1, other, gm(1), ["admob"]]);
  assert.deepEqual(audits(t, "connect").map((a) => JSON.parse(a.detail).row), [other]);
});

test("[C-P9] (e3) no id_token, or one that fails a check (audience, unverified email, expired, bad sub) → cn_err=google and nothing saved, for a new Connect, a Reconnect and a Gmail jodo: never a line without its Gmail; only a fixed check name is logged", async (tc) => {
  const t = await setupPartner();
  const lines = [];
  for (const k of ["log", "error", "warn", "info"]) tc.mock.method(console, k, (...a) => lines.push(a.map(String).join(" ")));
  const g = mockGoogle(tc);
  g.ident = GM(1);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(id);
  const old = await seedRow(t, { products: ["ga4"] });   // a line from before D17: no Gmail
  const snap = dump(t);
  const cases = [[false, ["connect: idtoken token"]], [GM(1, { aud: "other-client" }), ["connect: idtoken aud"]],
    [GM(1, { email_verified: false }), ["connect: idtoken unverified"]], [GM(1, { exp: 1000 }), ["connect: idtoken exp"]],
    [GM(1, { sub: "not a sub!" }), ["connect: idtoken sub"]]];
  for (const [ident, logged] of cases) {
    for (const o of [{ products: ["admob"] }, { row: id }, { row: old }]) {
      g.ident = ident;
      lines.length = 0;
      const f = await connectFlow(t, tc, { g, tenant: "alpha", ...o, scan: false });
      assert.equal(f.callback.headers.get("location"), "/?cn_err=google", JSON.stringify(o));
      assert.deepEqual(lines, logged);
    }
  }
  assert.equal(dump(t), snap, "rows and audit_log byte-identical");
  assert.match(REASONS.google, /dobara try karo$/);
});

test("[C-P9] (e1) a Reconnect or an Update of this side's own line with another Gmail → cn_err=gmail (the plan's message), nothing saved; its own Gmail → the same line, new token: a line's Gmail never changes", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  g.ident = GM(1);
  const id = (await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false })).ids[0];      // the owner's line
  g.ident = GM(2);
  const pid = (await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["ga4"], scan: false })).ids[0];   // the partner's line
  t.db.sqlite.exec("UPDATE connections SET disconnected = 1");
  const snap = dump(t);
  g.ident = GM(2);
  const o = await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false });
  g.ident = GM(1);
  const p = await connectFlow(t, tc, { g, row: pid, base: A, cookie: ck, scan: false });
  assert.deepEqual([o.callback.headers.get("location"), p.callback.headers.get("location")], ["/?cn_err=gmail", "/?cn_err=gmail"]);
  assert.equal(dump(t), snap, "nothing saved");
  assert.equal(REASONS.gmail, "Wahi Gmail chuno jo line pe likha hai; naya Gmail jodna hai to upar Connect dabao");
  // its own Gmail: the same line, a new token, no longer Disconnected
  const row = () => connRows(t.db).find((x) => x.id === id);
  const tok0 = row().enc_token;
  g.ident = GM(1);
  assert.match((await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false })).callback.headers.get("location"), CN_OK);
  assert.deepEqual([row().disconnected, row().google_sub, row().google_email], [0, GM(1).sub, gm(1)]);
  assert.notEqual(row().enc_token, tok0, "the new consent's token");
  // an Update (a new registry scope): another Gmail refused the same way, its own taken
  const orig = REG.connect.admob.scopes;
  tc.after(() => { REG.connect.admob.scopes = orig; });
  REG.connect.admob.scopes = [...orig, "https://www.googleapis.com/auth/admob.example-extra"];
  const snap2 = dump(t);
  g.ident = GM(3);
  const u = await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false });
  assert.equal(u.loc.searchParams.get("include_granted_scopes"), "true");
  assert.equal(u.callback.headers.get("location"), "/?cn_err=gmail");
  assert.equal(dump(t), snap2);
  g.ident = GM(1);
  assert.match((await connectFlow(t, tc, { g, row: id, tenant: "alpha", scan: false })).callback.headers.get("location"), CN_OK);
  assert.deepEqual([connRows(t.db).length, row().google_email, row().granted.includes("admob.example-extra")], [2, gm(1), true]);
});

test("[C-P9] (e2) a line from before D17 (no Gmail) takes the Gmail of its Gmail jodo / Reconnect; that Gmail's line on the same side → one line (products joined, the other row removed, audit); a partner's Reconnect of the owner's closed line joins the partner's line of that Gmail, else becomes the partner's with it", async (tc) => {
  const t = await setupPartner();
  const g = mockGoogle(tc);
  const ck = await adminA(t);
  const ID = ID_SCOPES.join(" ");
  const old1 = await seedRow(t, { products: ["admob"], created_at: "2026-10-01T00:00:01.000Z" });   // the partner's, working
  const old2 = await seedRow(t, { products: ["admob"], created_at: "2026-10-01T00:00:02.000Z" });   // the partner's, working
  const own1 = await seedRow(t, { products: ["admob"], owner_made: true, disconnected: true, created_at: "2026-10-01T00:00:03.000Z" });
  const own2 = await seedRow(t, { products: ["ga4"], owner_made: true, disconnected: true, created_at: "2026-10-01T00:00:04.000Z" });
  // no Gmail: null on its own side's list (the owner host: every line; a partner host: only the partner's own)
  const gmails = (L) => Object.fromEntries(L.connections.map((c) => [c.id, c.gmail]));
  assert.deepEqual(gmails(await ownerList(t)), { [old1]: null, [old2]: null, [own1]: null, [own2]: null });
  assert.deepEqual(gmails((await t.call("GET", "/api/connect/list", pa(ck))).json), { [old1]: null, [old2]: null, [own1]: undefined, [own2]: undefined });

  // Gmail jodo on a working line, a Gmail with no line yet: the line keeps its id and products, takes the Gmail
  g.ident = GM(1);
  const j = await connectFlow(t, tc, { g, row: old1, base: A, cookie: ck, scan: false });
  assert.equal(j.loc.searchParams.get("scope"), [SC("admob"), ID].join(" "));
  assert.match(j.callback.headers.get("location"), CN_OK);
  const by = () => Object.fromEntries(connRows(t.db).map((r) => [r.id, r]));
  assert.deepEqual([by()[old1].google_email, JSON.parse(by()[old1].products), by()[old1].owner_made], [gm(1), ["admob"], 0]);

  // the partner's GA4 line of Gmail 2, then Gmail jodo on old2 with Gmail 2 (Google returns both grants): one line
  g.ident = GM(2);
  const p2 = (await connectFlow(t, tc, { g, base: A, cookie: ck, products: ["ga4"], scan: false })).ids[0];
  const k = await connectFlow(t, tc, { g, row: old2, base: A, cookie: ck, grant: [SC("admob"), SC("ga4"), ID].join(" "), scan: false });
  assert.match(k.callback.headers.get("location"), CN_OK);
  assert.equal(old2 in by(), false, "the line consented again is removed");
  assert.deepEqual([JSON.parse(by()[p2].products), JSON.parse(by()[p2].skipped), by()[p2].google_email, by()[p2].found_json], [["admob", "ga4"], [], gm(2), "{}"]);
  assert.deepEqual(JSON.parse(audits(t, "connect").at(-1).detail), { row: p2, products: ["admob", "ga4"], joined: old2 });

  // the partner reconnects the owner's closed AdMob line with Gmail 2: joined into the partner's Gmail-2 line
  const r1 = await connectFlow(t, tc, { g, row: own1, base: A, cookie: ck, grant: [SC("admob"), SC("ga4"), ID].join(" "), scan: false });
  assert.match(r1.callback.headers.get("location"), CN_OK);
  assert.equal(own1 in by(), false);
  assert.deepEqual([JSON.parse(by()[p2].products), by()[p2].owner_made], [["admob", "ga4"], 0]);
  assert.deepEqual(JSON.parse(audits(t, "connect").at(-1).detail), { row: p2, products: ["admob", "ga4"], joined: own1 });
  // … and the owner's closed GA4 line with Gmail 5 (no partner line of it): the line becomes the partner's, with Gmail 5
  g.ident = GM(5);
  assert.match((await connectFlow(t, tc, { g, row: own2, base: A, cookie: ck, scan: false })).callback.headers.get("location"), CN_OK);
  assert.deepEqual([by()[own2].owner_made, by()[own2].disconnected, by()[own2].google_email, JSON.parse(by()[own2].products)], [0, 0, gm(5), ["ga4"]]);

  // the owner side is its own: the owner's Gmail-2 Connect is a new owner line, the partner's line untouched
  g.ident = GM(2);
  const before = by()[p2];
  await connectFlow(t, tc, { g, tenant: "alpha", products: ["admob"], scan: false });
  assert.deepEqual(by()[p2], before);
  const sum = connRows(t.db).map((r) => [r.owner_made, r.google_email, JSON.parse(r.products)]);
  assert.deepEqual(sum, [[0, gm(1), ["admob"]], [0, gm(5), ["ga4"]], [0, gm(2), ["admob", "ga4"]], [1, gm(2), ["admob"]]]);
  assert.deepEqual(g.unexpected, []);
});
