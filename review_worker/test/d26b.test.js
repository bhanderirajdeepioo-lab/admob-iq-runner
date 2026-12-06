// D26b (C-U12): the owner's own Google Ads (MCC) lines — owner-made, with Google Ads, on the root company: the D26 road's
// lines — belong to the owner page's own card: marked owner_ads in the owner's list of the root company and left out of its
// Match; a partner host (the root company's own address too) never gets them — not in its list, not by row, no Reconnect /
// Update; the card's Connect (Google Ads only) waits for its Haan and is lent from then on (D26 itself unchanged).
// Synthetic only: alpha = the root (ACCOUNTS), beta = a partner ([pub(3)]), Ads ids 98765002NN, fake tokens. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, rootsSite, seedRow, seedUser, partnerCookie, mockGoogle, ghKey, ghJwt, connectFlow, apiOf, fixture, appId, pub, HOST, CN_OK, ACCOUNTS } from "./harness.js";
import { GOOGLE, sign } from "../src/google.js";
import { REG } from "../src/sections.js";

const AT = "2026-10-01T00:00:00.000Z", ADMIN_A = "admin-a@example.test", ADMIN_B = "admin-b@example.test", A = HOST.alpha, B = HOST.beta;
const adsFound = (customers) => ({ at: AT, error: null, truncated: false, customers });
const cust = (id, pkg) => ({ id, name: "Demo " + id, manager: false, apps: pkg ? [{ store_id: pkg, store: "GOOGLE_APP_STORE" }] : [] });
const mcc = (id, children = []) => ({ id, name: "Owner MCC " + id, manager: true, children_total: children.length, children });
const admobFound = (acct, pkgs) => ({ at: AT, error: null, truncated: false, accounts: [{ id: acct, apps_total: pkgs.length, ad_units_total: 0,
  apps: pkgs.map((p, i) => ({ id: appId(i + 1, acct), platform: "ANDROID", store_id: p, name: "Demo " + p })) }] });
const O = (t) => ({ token: t.tokens.owner });
const PA = (t) => ({ base: A, token: null, cookie: t.ck, origin: A });   // the root company's own admin, on its own address
const PB = (t) => ({ base: B, token: null, cookie: t.ckb, origin: B });   // a partner's own admin (beta), on its own address
const ids = (r) => r.json.connections.map((x) => x.id).sort();
const marked = (r) => r.json.connections.filter((x) => x.owner_ads).map((x) => x.id).sort();
const pkgs = (r) => r.json.match.apps.map((a) => a.package);
const start = (t, row) => t.raw("GET", "/api/connect/start?row=" + row, { base: A, token: null, cookie: t.ck, headers: { "Sec-Fetch-Site": "same-origin" } });

/**
 * The root alpha: the owner's Google Ads lines (Ads only; AdMob + Ads; disconnected; out of date), the owner's AdMob line (its
 * live and its disconnected one) and its own admin's Ads line; beta: the owner's Ads line on beta's line (D15 / D16: beta's).
 */
async function world(o = {}) {
  const t = await setupRoots(o);
  await seedUser(t.db, { email: ADMIN_A, role: "partner_admin", tenants: ["alpha"] });
  t.ck = await partnerCookie(t.env, { email: ADMIN_A, host: "alpha.example.test", tenant: "alpha" });
  await seedUser(t.db, { email: ADMIN_B, role: "partner_admin", tenants: ["beta"] });
  t.ckb = await partnerCookie(t.env, { email: ADMIN_B, host: "beta.example.test", tenant: "beta" });
  const s = (n, row) => seedRow(t, { created_at: "2026-10-01T00:00:0" + n + ".000Z", ...row });
  t.L = {
    mcc: await s(1, { tenant: "alpha", products: ["ads"], owner_made: true, found: { ads: adsFound([mcc("9876500201", [cust("9876500202", "com.example.mcc.only")])]) } }),
    both: await s(2, { tenant: "alpha", products: ["admob", "ads"], owner_made: true,
      found: { admob: admobFound(pub(1), ["com.example.both.admob"]), ads: adsFound([cust("9876500203", "com.example.both.ads")]) } }),
    gone: await s(3, { tenant: "alpha", products: ["ads"], owner_made: true, disconnected: true, found: { ads: adsFound([mcc("9876500204", [cust("9876500208", "com.example.gone")])]) } }),
    upd: await s(4, { tenant: "alpha", products: ["ads"], owner_made: true, granted: "", found: { ads: adsFound([mcc("9876500205")]) } }),   // needs an Update
    admob: await s(5, { tenant: "alpha", products: ["admob"], owner_made: true, found: { admob: admobFound(pub(2), ["com.example.owner.admob"]) } }),
    admobGone: await s(6, { tenant: "alpha", products: ["admob"], owner_made: true, disconnected: true }),
    rootOwn: await s(7, { tenant: "alpha", products: ["ads"], consent_by: ADMIN_A, found: { ads: adsFound([cust("9876500206", "com.example.root.own")]) } }),
    onBeta: await s(8, { tenant: "beta", products: ["ads"], owner_made: true, found: { ads: adsFound([cust("9876500207", "com.example.on.beta")]) } }),
  };
  t.OA = [t.L.mcc, t.L.both, t.L.gone, t.L.upd].sort();
  return t;
}

test("[C-U12] D26b lists: the owner's own Google Ads lines of the root company are marked owner_ads for the owner page's card and kept out of the company's Match (an AdMob part too); its other lines and the owner's Ads line on a partner's line stay as they were; the root company's own address never gets them — not in its list (not even as status), not by row, no Reconnect / Update (a disconnected or out-of-date one too), no Disconnect / Pakka / scan", async () => {
  const t = await world(), L = t.L;
  const o = await t.call("GET", "/api/connect/list?tenant=alpha", O(t));
  assert.equal(o.status, 200, o.text);
  assert.deepEqual(ids(o), [L.mcc, L.both, L.gone, L.upd, L.admob, L.admobGone, L.rootOwn].sort());
  assert.deepEqual(marked(o), t.OA);
  assert.deepEqual(pkgs(o), ["com.example.owner.admob", "com.example.root.own"], "the Match: the company's other lines only");
  // by its row (a line the list cut for size loads so): marked too; a line of the company's own: not
  assert.equal((await t.call("GET", "/api/connect/list?row=" + L.mcc, O(t))).json.connections[0].owner_ads, true);
  assert.equal("owner_ads" in (await t.call("GET", "/api/connect/list?row=" + L.admob, O(t))).json.connections[0], false);
  // a partner's line the owner made with Google Ads (D15 / D16): that partner's as before — in its list and its Match, unmarked
  const b = await t.call("GET", "/api/connect/list?tenant=beta", O(t));
  assert.deepEqual([ids(b), marked(b), pkgs(b)], [[L.onBeta], [], ["com.example.on.beta"]]);
  const pb = await t.call("GET", "/api/connect/list", PB(t));   // and on beta's own address: status only (D16), as before
  assert.deepEqual([pb.status, ids(pb), Object.keys(pb.json.connections[0]).sort()], [200, [L.onBeta], ["disconnected", "id", "items", "needs_update", "owner_made"]]);
  // the root company's own address: the card's lines nowhere; the rest as before (the owner's AdMob line: status only)
  const p = await t.call("GET", "/api/connect/list", PA(t));
  assert.equal(p.status, 200, p.text);
  assert.deepEqual(ids(p), [L.admob, L.admobGone, L.rootOwn].sort());
  assert.deepEqual(Object.keys(p.json.connections.find((x) => x.id === L.admob)).sort(), ["disconnected", "id", "items", "needs_update", "owner_made"]);
  for (const s of [...t.OA, "owner_ads", "9876500201", "9876500202", "9876500203", "9876500204", "9876500205", "com.example.mcc.only", "com.example.both"]) {
    assert.equal(p.text.includes(s), false, s);
  }
  for (const id of t.OA) {
    assert.equal((await t.call("GET", "/api/connect/list?row=" + id, PA(t))).status, 404, id);
    for (const how of ["delete", "confirm"]) assert.equal((await t.call("POST", "/api/connect/" + how, { ...PA(t), body: { id } })).status, 404, how + " " + id);
    assert.equal((await t.call("POST", "/api/connect/scan", { ...PA(t), body: { id, product: "ads" } })).status, 404, id);
  }
  // a disconnected / out-of-date line of the card: no Reconnect / Update from the partner side (before D26b its token could be swapped in)
  for (const id of [L.gone, L.upd]) assert.equal((await start(t, id)).status, 404, id);
  // control: the owner's disconnected AdMob line of the root company — its Reconnect stays the partner's to make (SEC3-01, as before)
  const r = await start(t, L.admobGone);
  assert.equal(r.status, 302);
  assert.ok(r.headers.get("location").startsWith(GOOGLE.AUTH_URL));
  assert.equal(t.db.q("SELECT COUNT(*) AS n FROM connections WHERE owner_made = 1")[0].n, 7, "nothing changed");
});

test("[C-U12] D26b fails closed: with no one root company (its build list unreadable, or two companies covering the root build) the owner page marks none — each line stays in its company's line and Match, as before D26b — and no partner host gets an owner-made Google Ads line: the root company's own address — not listed (not even as status), not by row, no Reconnect / Update — nor another partner's (its D16 status line, until one root company is known again)", async () => {
  for (const how of ["no root list", "two root companies"]) {
    const files = rootsSite();
    if (how === "no root list") delete files["/_accounts.json"];
    const t = await world({ files }), L = t.L;
    if (how === "two root companies") for (const a of ACCOUNTS) t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES (?, ?)").run("beta", a);
    const o = await t.call("GET", "/api/connect/list?tenant=alpha", O(t));
    assert.deepEqual([marked(o), o.json.match.apps.some((a) => a.package === "com.example.mcc.only")], [[], true], how);
    const p = await t.call("GET", "/api/connect/list", PA(t));
    assert.deepEqual([p.status, ids(p)], [200, [L.admob, L.admobGone, L.rootOwn].sort()], how);
    for (const x of ["9876500201", "9876500203", "9876500204", "9876500205", "com.example.mcc.only"]) assert.equal(p.text.includes(x), false, how + " " + x);
    for (const id of t.OA) assert.equal((await t.call("GET", "/api/connect/list?row=" + id, PA(t))).status, 404, how + " " + id);
    for (const id of [L.gone, L.upd]) assert.equal((await start(t, id)).status, 404, how + " " + id);
    assert.equal((await start(t, L.admobGone)).status, 302, how + ": the owner's line without Google Ads, as before (SEC3-01)");
    const b = await t.call("GET", "/api/connect/list", PB(t));
    assert.deepEqual([b.status, ids(b)], [200, []], how);
  }
});

test("[C-U12] D26b the card's Connect (Google Ads only, the root company, the owner host): a new owner line waiting for its Haan — marked for the card, no partner gets it; Haan → the next partner run's manifest lends it (D26 unchanged); the root company's own address never sees it", async (tc) => {
  const t = await world({ files: { ...rootsSite(), "/_apps.json": JSON.stringify(["com.example.alpha"]) } });
  for (const id of [t.L.mcc, t.L.both, t.L.gone, t.L.upd, t.L.onBeta]) t.db.sqlite.prepare("DELETE FROM connections WHERE id = ?").run(id);   // only the new line lends
  const key = await ghKey();
  const g = mockGoogle(tc, { api: apiOf(fixture()) }, { gh: key });
  // beta's own AdMob line: its account pub(3) runs com.example.epsilon (the fixture MCC's child account advertises it)
  await seedRow(t, { tenant: "beta", products: ["admob"], found: { admob: admobFound(pub(3), ["com.example.epsilon"]) } });
  const f = await connectFlow(t, tc, { g, products: ["ads"], tenant: "alpha", confirm: false });
  const [id] = f.ids;
  assert.match(f.callback.headers.get("location"), CN_OK);
  const c = f.list.connections.find((x) => x.id === id);
  assert.deepEqual([c.owner_ads, c.pending, c.items.map((it) => [it.product, it.state])], [true, true, [["ads", "ok"]]]);
  assert.equal(f.list.match.apps.some((a) => a.package === "com.example.epsilon"), false, "never in the root company's Match");
  const manifest = async () => t.call("POST", "/api/runner/manifest", { token: null, origin: null,
    headers: { Authorization: "Bearer " + (await ghJwt(key)) }, body: { key: await sign(t.env, "rk1", "beta") } });
  let m = await manifest();
  assert.equal(m.status, 200, m.text);
  assert.equal("ads_owner" in m.json, false, "waiting for its Haan: no partner gets it");
  const r = await t.call("POST", "/api/connect/confirm", { ...O(t), body: { id } });
  assert.deepEqual([r.status, r.json.confirmed, r.json.connections.find((x) => x.id === id).owner_ads], [200, 1, true], r.text);
  m = await manifest();
  assert.deepEqual(m.json.ads_owner, [{ refresh_token: id, login_customer_id: "1234500001" }, { refresh_token: id, login_customer_id: "1234500002" }]);
  assert.deepEqual(m.json.ads_apps, ["com.example.epsilon"]);
  const p = await t.call("GET", "/api/connect/list", PA(t));
  assert.deepEqual([p.status, p.json.connections.some((x) => x.id === id), p.text.includes("1234500002")], [200, false, false]);
});

test("[C-U12] D26b the card's Connect with the Gmail of the owner's confirmed line of the root company without Google Ads (D17 joins it into that line): the line, now the card's, waits for its Haan — no partner gets it before; Haan → lent; the card's Connect again with that Gmail (a line already lent) stays confirmed and lent (D28: Theek hai)", async (tc) => {
  const t = await setupRoots({ files: { ...rootsSite(), "/_apps.json": JSON.stringify(["com.example.alpha"]) } });
  const key = await ghKey();
  const g = mockGoogle(tc, { api: apiOf(fixture()) }, { gh: key });
  await seedRow(t, { tenant: "beta", products: ["admob"], found: { admob: admobFound(pub(3), ["com.example.epsilon"]) } });
  const old = await seedRow(t, { tenant: "alpha", products: ["admob"], owner_made: true, found: { admob: admobFound(pub(1), ["com.example.alpha"]) } });
  const SUB = "3000000000000000001", MAIL = "owner.main@example.test";
  t.db.sqlite.prepare("UPDATE connections SET google_sub = ?, google_email = ? WHERE id = ?").run(SUB, MAIL, old);
  g.ident = { sub: SUB, email: MAIL };
  const grant = [...REG.connect.ads.scopes, ...REG.connect.admob.scopes, "openid", "email"].join(" ");   // include_granted_scopes: the old grant too
  const manifest = async () => t.call("POST", "/api/runner/manifest", { token: null, origin: null,
    headers: { Authorization: "Bearer " + (await ghJwt(key)) }, body: { key: await sign(t.env, "rk1", "beta") } });
  const scanAds = async () => assert.equal((await t.call("POST", "/api/connect/scan", { ...O(t), body: { id: old, product: "ads" } })).status, 200);
  const row = () => t.db.q("SELECT products, pending FROM connections WHERE id = ?", old)[0];
  let f = await connectFlow(t, tc, { g, products: ["ads"], tenant: "alpha", confirm: false, grant });
  assert.deepEqual([f.callback.headers.get("location"), f.ids, row()], ["/?cn=ok&row=" + old, [], { products: '["admob","ads"]', pending: 1 }]);
  await scanAds();   // the page's due scan of the line: its box's Kya mila
  const c = (await t.call("GET", "/api/connect/list?tenant=alpha", O(t))).json.connections.find((x) => x.id === old);
  assert.deepEqual([c.owner_ads, c.pending, c.items.map((it) => [it.product, it.state])], [true, true, [["admob", "pending"], ["ads", "ok"]]]);
  let m = await manifest();
  assert.equal(m.status, 200, m.text);
  assert.equal("ads_owner" in m.json, false, "waiting for its Haan: no partner gets it");
  assert.equal((await t.call("POST", "/api/connect/confirm", { ...O(t), body: { id: old } })).status, 200);
  const lent = [{ refresh_token: old, login_customer_id: "1234500001" }, { refresh_token: old, login_customer_id: "1234500002" }];
  m = await manifest();
  assert.deepEqual([m.json.ads_owner, m.json.ads_apps], [lent, ["com.example.epsilon"]]);
  f = await connectFlow(t, tc, { g, products: ["ads"], tenant: "alpha", confirm: false, grant });
  assert.deepEqual([f.callback.headers.get("location"), row()], ["/?cn=ok&row=" + old, { products: '["admob","ads"]', pending: 0 }]);
  await scanAds();
  assert.deepEqual((await manifest()).json.ads_owner, lent);
});

test("[C-U12] D26b a card line the list cut for size leaves the root company's Match whole (never partial for it): its lines are never in that Match", async () => {
  const t = await setupRoots();
  const many = Array.from({ length: 3200 }, (_, i) => "com.example.big.app" + i);   // the company's own line first, past LIST_FOUND_MAX
  await seedRow(t, { tenant: "alpha", products: ["admob"], owner_made: true, created_at: "2026-10-01T00:00:01.000Z", found: { admob: admobFound(pub(1), many) } });
  const oa = await seedRow(t, { tenant: "alpha", products: ["ads"], owner_made: true, created_at: "2026-10-01T00:00:02.000Z",
    found: { ads: adsFound([mcc("9876500201", [cust("9876500202", "com.example.mcc.only")])]) } });
  const o = await t.call("GET", "/api/connect/list?tenant=alpha", O(t));
  const c = o.json.connections.find((x) => x.id === oa);
  assert.deepEqual([c.owner_ads, c.items.map((it) => !!it.truncated), o.json.match.partial, o.json.match.apps.length], [true, [true], false, 3200]);
});
