// D31 (plan §3, 8 Dec): the owner's Connect on a partner's line counts as that partner's own Connect — AdMob (D27b) and now
// GA4 + Google Ads, through the owner road only: a GA4 property only when every Android stream of it is one of the partner's
// apps no other company's AdMob lists (the root's included), Google Ads only as an owner line (ads_owner + ads_apps, D26).
// Synthetic only: the root alpha, the partners beta / gamma, Ads ids 98765004NN, fake tokens. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, rootsSite, seedRow, seedTenants, ghKey, ghJwt, mockGh, appId, pub } from "./harness.js";
import { REG } from "../src/sections.js";
import { sign } from "../src/google.js";
import { RUNNER } from "../src/runner.js";

const AT = "2026-10-01T00:00:00.000Z";
const SCOPE = Object.fromEntries(Object.entries(REG.connect).map(([id, c]) => [id, c.scopes[0]]));
for (const k of ["log", "error", "warn", "info"]) console[k] = () => {};

const admobFound = (accounts) => ({ at: AT, error: null, truncated: false, accounts: accounts.map(([id, pkgs]) => ({
  id, apps: pkgs.map((p, i) => ({ id: appId(i + 1, id), platform: "ANDROID", store_id: p, name: "Demo " + p })) })) });
// a property: [number, streams]; a stream "pkg" is Android, "ios:pkg" iOS; null = its streams not read
const ga4Found = (props, o = {}) => ({ at: AT, error: null, truncated: false, ...o, accounts: [{ id: "accounts/9", name: "Demo Analytics",
  properties: props.map(([n, ss]) => ({ id: "properties/" + n, name: "Demo property " + n, firebase_project: null,
    ...(ss ? { streams: ss.map((x, i) => ({ id: `properties/${n}/dataStreams/${i}`, platform: x.startsWith("ios:") ? "IOS" : "ANDROID",
      package: x.replace(/^ios:/, ""), firebase_app: null })) } : {}) })) }] });
const adsFound = (customers) => ({ at: AT, error: null, truncated: false, customers });
const cust = (id, ...pkgs) => ({ id, name: "Demo " + id, manager: false, apps: pkgs.map((p) => ({ store_id: p, store: "GOOGLE_APP_STORE" })) });
const mcc = (id, children) => ({ id, name: "Demo MCC " + id, manager: true, children });
const payload = (ticket) => JSON.parse(Buffer.from(ticket.split(".")[0], "base64url").toString());

const ROOT_APPS = ["com.example.alpha", "com.example.alpha2"];   // the root build's own apps (/_apps.json)
const BETA = ["com.example.beta", "com.example.beta2", "com.example.shared"];   // beta's AdMob; "shared": gamma's too

async function broker(tc, { apps = ROOT_APPS } = {}) {
  const t = await setupRoots({ files: { ...rootsSite(), ...(apps ? { "/_apps.json": JSON.stringify(apps) } : {}) } });
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(5)] }]);
  const key = await ghKey();
  t.g = mockGh(tc, key);
  t.manifest = async (k) => (await t.call("POST", "/api/runner/manifest", { token: null, origin: null,
    headers: { Authorization: "Bearer " + (await ghJwt(key)) }, body: { key: await sign(t.env, "rk1", k) } }));
  t.token = (ticket, row) => t.call("POST", "/api/runner/token", { token: null, origin: null, raw: true, ct: "application/x-www-form-urlencoded",
    body: new URLSearchParams({ grant_type: "refresh_token", client_id: RUNNER.CLIENT, client_secret: ticket, refresh_token: row }).toString() });
  t.seed = (row) => seedRow(t, row);
  // gamma (another partner) lists com.example.shared too — a whole scan: every company's apps are known
  t.gamma = await t.seed({ tenant: "gamma", products: ["admob"], found: { admob: admobFound([[pub(5), ["com.example.shared", "com.example.gamma"]]]) } });
  return t;
}

/** beta: AdMob only through the owner's line (the live case's shape), + its own GA4 / Ads line; the owner's lines elsewhere. */
async function world(tc, o = {}) {
  const t = await broker(tc, o);
  t.om = await t.seed({ tenant: "beta", products: ["admob", "ga4", "ads"], owner_made: true, created_at: "2026-09-01T00:00:00.000Z", found: {
    admob: admobFound([[pub(3), BETA]]),
    ga4: ga4Found([
      [7101, ["com.example.beta"]],                          // beta's app (also on beta's own line): once, the own line's
      [7102, ["ios:com.example.beta2"]],                     // iOS only → nothing
      [7103, ["com.example.alpha"]],                         // the root's app → never
      [7104, ["com.example.beta2", "com.example.alpha"]],    // beta's app + the root's → never
      [7105, ["com.example.shared"]],                        // another company's AdMob lists it too → never
      [7106, ["com.example.beta2", "com.example.nobody"]],   // an app of no company here → never
      [7107, ["com.example.beta2", "ios:com.example.rootios"]],   // beta's Android app (iOS streams are never read) → yes
      [7108, null],                                           // its streams not read → nothing
    ], o.ga4),
    ads: adsFound([cust("9876500401", "com.example.beta"), cust("9876500402", "com.example.alpha"),
      mcc("9876500403", [cust("9876500404", "com.example.shared")]), cust("9876500001", "com.example.beta")]) } });
  t.own = await t.seed({ tenant: "beta", products: ["ga4", "ads"], created_at: "2026-09-02T00:00:00.000Z", found: {
    ga4: ga4Found([[7101, ["com.example.beta"]]]), ads: adsFound([cust("9876500001", "com.example.beta")]) } });
  // the owner's lines that give beta nothing: waiting for its "Haan" (D28), disconnected
  for (const x of [{ pending: true, n: 1 }, { disconnected: true, n: 2 }]) {
    await t.seed({ tenant: "beta", products: ["ga4", "ads"], owner_made: true, ...x, found: {
      ga4: ga4Found([[7200 + x.n, ["com.example.beta2"]]]), ads: adsFound([cust("98765004" + (10 + x.n), "com.example.beta")]) } });
  }
  // the owner's Connect on the root company's line: its Ads go every partner's owner road (D26) after beta's; its GA4 never
  t.root = await t.seed({ tenant: "alpha", products: ["admob", "ga4", "ads"], owner_made: true, found: {
    ga4: ga4Found([[7301, ["com.example.beta"]]]), ads: adsFound([mcc("9876500430", [])]) } });
  return t;
}

test("[C-U18] D31 manifest: the owner's line on a partner's line gives its GA4 (each property once, the partner's own line first; only a property whose every Android stream is the partner's app no other company lists) and its Google Ads on the owner road only (ads_owner + ads_apps, never ads / ads_logins / the ticket's o); a waiting or disconnected line nothing; the root's line as before", async (tc) => {
  const t = await world(tc);
  const m = await t.manifest("beta");
  assert.equal(m.status, 200, m.text);
  const j = m.json;
  assert.deepEqual(j.admob, [{ account_id: pub(3), refresh_token: t.om }], "AdMob from the owner's line (D27b)");
  assert.deepEqual([j.ga4, j.ga4_props], [{ [t.own]: t.own, [t.om]: t.om }, ["7101", "7107"]]);
  assert.deepEqual([j.ads, j.ads_logins], [{ refresh_token: t.own, login_customer_id: "9876500001" }, [{ refresh_token: t.own, login_customer_id: "9876500001" }]],
    "the partner's own Ads road as before; the owner line's same login once, through the own line");
  assert.deepEqual(j.ads_owner, [{ refresh_token: t.om, login_customer_id: "9876500401" }, { refresh_token: t.om, login_customer_id: "9876500403" },
    { refresh_token: t.root, login_customer_id: "9876500430" }], "the owner's line on beta's line first, then the root's (D26)");
  assert.deepEqual([j.ads_apps, j.ads_apps_left], [["com.example.beta", "com.example.beta2"], 1], "an app gamma lists too: nobody's on this road");
  assert.deepEqual(["ga4_unread" in j, "ads_apps_unread" in j, payload(j.ticket).o], [false, false, [t.root]]);
  for (const s of ["9876500402", "9876500404", "98765004" + "11", "98765004" + "12", "7102", "7103", "7104", "7105", "7106", "7108", "720", "7301",
    "com.example.alpha", "com.example.shared", "com.example.nobody", "rootios", "Demo", "accounts/"]) assert.equal(m.text.includes(s), false, s);
});

test("[C-U18] D31: another company's apps not known (no root apps list) → none of the owner's line's GA4 / Ads, a line each (ga4_unread, ads_apps_unread); the partner's own line as before", async (tc) => {
  const t = await world(tc, { apps: null });
  const j = (await t.manifest("beta")).json;
  assert.deepEqual([j.ga4, j.ga4_props, j.ga4_unread], [{ [t.own]: t.own }, ["7101"], 1]);
  assert.deepEqual(["ads_owner" in j, j.ads_apps_unread, j.ads_logins.length], [false, 1, 1]);
  // another company's account with no whole scan (gamma's scan failed): not known either
  const u = await world(tc);
  u.db.sqlite.prepare("UPDATE connections SET found_json = ? WHERE id = ?").run(JSON.stringify({ admob: { at: AT, error: "stopped" } }), u.gamma);
  const k = (await u.manifest("beta")).json;
  assert.deepEqual([k.ga4_props, k.ga4_unread, "ads_owner" in k], [["7101"], 1, false]);
});

test("[C-U18] D31: a cut GA4 scan of the owner's line gives nothing; a line whose properties the partner's own line already gives adds nothing (no line either)", async (tc) => {
  const t = await world(tc, { ga4: { truncated: true } });
  const j = (await t.manifest("beta")).json;
  assert.deepEqual([j.ga4, j.ga4_props, "ga4_unread" in j], [{ [t.own]: t.own }, ["7101"], false]);
  const u = await broker(tc, { apps: null });   // not known — but nothing new to leave out: no line
  await u.seed({ tenant: "beta", products: ["admob", "ga4"], owner_made: true, found: { admob: admobFound([[pub(3), BETA]]), ga4: ga4Found([[7101, ["com.example.beta"]]]) } });
  const own = await u.seed({ tenant: "beta", products: ["ga4"], found: { ga4: ga4Found([[7101, ["com.example.beta"]]]) } });
  const k = (await u.manifest("beta")).json;
  assert.deepEqual([k.ga4, k.ga4_props, "ga4_unread" in k], [{ [own]: own }, ["7101"], false]);
});

test("[C-U18] D31: the live shape — the owner's one line (AdMob + GA4), no line of its own → that line in ga4 and its one property; nothing else changes", async (tc) => {
  const t = await broker(tc);
  const om = await t.seed({ tenant: "beta", products: ["admob", "ga4"], owner_made: true, found: { admob: admobFound([[pub(3), BETA]]),
    ga4: ga4Found([[7101, ["com.example.beta"]]]) } });
  const j = (await t.manifest("beta")).json;
  assert.deepEqual(Object.keys(j).sort(), ["admob", "ads", "ads_logins", "ga4", "ga4_props", "new_apps", "ok", "tenant", "ticket"]);
  assert.deepEqual([j.admob, j.ga4, j.ga4_props, j.ads, j.ads_logins, "o" in payload(j.ticket)],
    [[{ account_id: pub(3), refresh_token: om }], { [om]: om }, ["7101"], null, [], false]);
});

test("[C-U18] D31 token: the owner's line on a partner's line mints every product it holds for that partner's run (as its own line); another partner's run → invalid_grant", async (tc) => {
  const t = await world(tc);
  const ticket = (await t.manifest("beta")).json.ticket;
  const before = t.g.google().length;
  assert.equal((await t.token(ticket, t.om)).status, 200);
  assert.equal(t.g.google().slice(before)[0].form.scope, [SCOPE.admob, SCOPE.ga4, SCOPE.ads].join(" "));
  const gt = (await t.manifest("gamma")).json.ticket;
  assert.deepEqual((await t.token(gt, t.om)).json, { error: "invalid_grant" });
  assert.equal(t.g.google().length, before + 1);
});
