// D26 (plan §8, 5 Dec): the owner's Google Ads lines — Connect on the root company's line — go to every partner job with
// apps: ads_owner (each login once, none a partner's own line gives) + ads_apps (its Android packages, the build's filter)
// + the ticket's o; the token endpoint mints such a line only for a run whose ticket names it, Google Ads scope only.
// Synthetic only: the root alpha, the partner beta, Ads ids 98765001NN, fake tokens. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, rootsSite, seedRow, seedTenants, ghKey, ghJwt, mockGh, fakeToken, appId, pub, connRows } from "./harness.js";
import { b64url } from "./jwt.js";
import { REG } from "../src/sections.js";
import { sign } from "../src/google.js";
import { RUNNER } from "../src/runner.js";

const AT = "2026-10-01T00:00:00.000Z";
const SCOPE = Object.fromEntries(Object.entries(REG.connect).map(([id, c]) => [id, c.scopes[0]]));
const LOGS = [];
for (const k of ["log", "error", "warn", "info"]) console[k] = (...a) => void LOGS.push(a.map(String).join(" "));

const admobFound = (accounts) => ({ at: AT, error: null, truncated: false, accounts: accounts.map(([id, pkgs]) => ({
  id, apps_total: pkgs.length, ad_units_total: 0,
  apps: pkgs.map((p, i) => ({ id: appId(i + 1, id), platform: "ANDROID", store_id: p, name: "Demo " + p })).concat([{ id: appId(99, id), platform: "IOS", store_id: "100000099", name: "iOS" }]),
})) });
const adsFound = (customers) => ({ at: AT, error: null, truncated: false, customers });
const cust = (id, pkg, o = {}) => ({ id, name: "Demo " + id, manager: false, apps: pkg ? [{ store_id: pkg, store: "GOOGLE_APP_STORE" }] : [], ...o });
const mcc = (id, children = []) => ({ id, name: "Owner MCC " + id, manager: true, children_total: children.length, children });
const payload = (ticket) => JSON.parse(Buffer.from(ticket.split(".")[0], "base64url").toString());

// the root build's Android packages (/_apps.json): com.example.alpha3 is in none of the root's line scans
const ROOT_APPS = JSON.stringify(["com.example.alpha", "com.example.alpha2", "com.example.alpha3"]);
async function broker(tc, apps = ROOT_APPS) {
  const t = await setupRoots({ files: { ...rootsSite(), ...(apps === null ? {} : { "/_apps.json": apps }) } });
  const key = await ghKey();
  t.g = mockGh(tc, key);
  t.manifest = async (k) => t.call("POST", "/api/runner/manifest", { token: null, origin: null,
    headers: { Authorization: "Bearer " + (await ghJwt(key)) }, body: { key: k } });
  t.token = (ticket, row) => t.call("POST", "/api/runner/token", { token: null, origin: null, raw: true, ct: "application/x-www-form-urlencoded",
    body: new URLSearchParams({ grant_type: "refresh_token", client_id: RUNNER.CLIENT, client_secret: ticket, refresh_token: row }).toString() });
  t.keyOf = (id) => sign(t.env, "rk1", id);
  t.seed = (row) => seedRow(t, row);
  t.alphaRow = await t.seed({ tenant: "alpha", products: ["admob"], owner_made: true, found: { admob: admobFound(ACCT_ALPHA) } });
  return t;
}
const ACCT_ALPHA = [[pub(1), ["com.example.alpha"]], [pub(2), ["com.example.alpha2"]]];

test("[C-P15] D26 manifest: every Google Ads login of the owner's live lines on the root company (owner-made; the root company's own admin's line never, another partner's line the owner made never) goes to a partner with apps — ads_owner (row order, each login once), ads_apps (its Android packages), the ticket's o; a login the partner's own line gives stays its own; a disconnected or failed line, a customer with err, names, the root's AdMob line never; no owner Ads line or no Android app → the manifest and ticket as before", async (tc) => {
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta", "com.example.beta2"]]]) } });
  const own = await t.seed({ tenant: "beta", products: ["ads"], found: { ads: adsFound([cust("9876500001", "com.example.beta")]) } });
  const o1 = await t.seed({ tenant: "alpha", products: ["admob", "ads"], owner_made: true, created_at: "2026-09-01T00:00:00.000Z", found: { ads: adsFound([
    mcc("9876500100", [cust("9876500101", "com.example.beta"), cust("9876500102", "com.example.other")]),
    cust("9876500001", "com.example.beta"),                       // the partner's own line gives it: theirs
    cust("9876500103", null), { id: "9876500104", err: "no_access" }, cust("x9876", "com.example.beta")]) } });
  const o2 = await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, created_at: "2026-09-02T00:00:00.000Z",
    found: { ads: adsFound([mcc("9876500200"), mcc("9876500100")]) } });   // a login o1 gave already: once
  await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, disconnected: true, found: { ads: adsFound([mcc("9876500300")]) } });
  // the root company's own admin's line (its partner host: not owner-made) — the root company's own, never an owner line
  const gazOwn = await t.seed({ tenant: "alpha", products: ["ads"], created_at: "2026-08-01T00:00:00.000Z", found: { ads: adsFound([mcc("9876500600")]) } });
  // another partner's line the owner made (from the owner page, on that partner's line): that partner's, never an owner line
  const otherOwn = await t.seed({ tenant: "delta", products: ["ads"], owner_made: true, created_at: "2026-08-02T00:00:00.000Z", found: { ads: adsFound([mcc("9876500800")]) } });
  await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, created_at: "2026-09-03T00:00:00.000Z", found: { ads: { at: AT, error: "stopped" } } });
  const m = await t.manifest(await t.keyOf("beta"));
  assert.equal(m.status, 200, m.text);
  assert.deepEqual(m.json.ads_logins, [{ refresh_token: own, login_customer_id: "9876500001" }]);
  assert.deepEqual(m.json.ads, m.json.ads_logins[0], "the partner's own first login, as before");
  assert.deepEqual(m.json.ads_owner, [{ refresh_token: o1, login_customer_id: "9876500100" }, { refresh_token: o1, login_customer_id: "9876500103" },
    { refresh_token: o2, login_customer_id: "9876500200" }]);
  assert.deepEqual(m.json.ads_apps, ["com.example.beta", "com.example.beta2"], "Android packages only (the iOS app never)");
  assert.deepEqual(payload(m.json.ticket).o, [o1, o2]);
  for (const s of [t.alphaRow, gazOwn, otherOwn, "Owner MCC", "Demo", "9876500101", "9876500102", "9876500104", "9876500300", "9876500600", "9876500800", "x9876", "100000099"]) {
    assert.equal(m.text.includes(s), false, s);
  }
  // no owner Ads line (only the root's AdMob line) → the manifest's keys and the ticket exactly as before D26
  const u = await broker(tc);
  await u.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const x = await u.manifest(await u.keyOf("beta"));
  assert.deepEqual(Object.keys(x.json).sort(), ["admob", "ads", "ads_logins", "ga4", "ga4_props", "new_apps", "ok", "tenant", "ticket"]);
  assert.deepEqual(Object.keys(payload(x.json.ticket)).sort(), ["t", "v", "x"]);
  // an owner Ads line but no Android app of the partner's (its account has an iOS app only) → none either
  const v = await broker(tc);
  await v.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), []]]) } });
  await v.seed({ tenant: "alpha", products: ["ads"], owner_made: true, found: { ads: adsFound([mcc("9876500100", [cust("9876500101", "com.example.beta")])]) } });
  const y = await v.manifest(await v.keyOf("beta"));
  assert.equal(y.status, 200, y.text);
  assert.deepEqual(["ads_owner" in y.json, "ads_apps" in y.json, "o" in payload(y.json.ticket)], [false, false, false]);
  for (const z of [t, u, v]) assert.equal(z.g.calls.some((c) => /googleads|oauth2/.test(c.url)), false, "the manifest asks Google nothing");
});

test("[C-P15] D26 token: a run's ticket mints the owner line its manifest gave — Google Ads scope only (the line holds AdMob too), the root company's vault token; refused with no token minted: a ticket without it (an earlier run), a line disconnected since, another partner's row named in o (one the owner made too), the root company's own admin's line, a root line without Google Ads; nothing logged", async (tc) => {
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const before = (await t.manifest(await t.keyOf("beta"))).json.ticket;          // no owner line yet: no o
  const plain = fakeToken("rt");
  const o1 = await t.seed({ tenant: "alpha", products: ["admob", "ads"], owner_made: true, token: plain, found: { ads: adsFound([mcc("9876500100")]) } });
  const ticket = (await t.manifest(await t.keyOf("beta"))).json.ticket;
  const r = await t.token(ticket, o1);
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(r.json, { access_token: t.g.minted[0], expires_in: 3500, token_type: "Bearer" });
  const [c] = t.g.google();
  assert.deepEqual([c.form.refresh_token, c.form.scope], [plain, SCOPE.ads], "the owner's vault token, Google Ads scope only");
  const n = t.g.google().length;
  // a ticket the Worker signed with o naming rows it must still refuse (as if a manifest bug put them there)
  const forge = async (o) => { const p = { ...payload(ticket), o }; const q = b64url(JSON.stringify(p)); return q + "." + (await sign(t.env, "rt1", q)); };
  // not the root's: another partner's line the owner made (on its line, from the owner page) — owner-made, yet never an owner line
  const other = await t.seed({ tenant: "delta", products: ["ads"], owner_made: true, found: { ads: adsFound([mcc("9876500400")]) } });
  const gazOwn = await t.seed({ tenant: "alpha", products: ["ads"], found: { ads: adsFound([mcc("9876500700")]) } });   // the root's own admin's
  assert.deepEqual((await t.token(before, o1)).json, { error: "invalid_grant" }, "a run whose manifest did not give it");
  assert.deepEqual((await t.token(await forge([other]), other)).json, { error: "invalid_grant" }, "a row that is not the root company's");
  assert.deepEqual((await t.token(await forge([gazOwn]), gazOwn)).json, { error: "invalid_grant" }, "the root company's own admin's line (not the owner's)");
  assert.deepEqual((await t.token(await forge([t.alphaRow]), t.alphaRow)).json, { error: "invalid_scope" }, "a root line without Google Ads");
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(o1);
  assert.deepEqual((await t.token(ticket, o1)).json, { error: "invalid_grant" }, "disconnected since the manifest");
  assert.equal(t.g.google().length, n, "no further Google call");
  assert.equal(connRows(t.db).find((x) => x.id === t.alphaRow).disconnected, 0);
  for (const s of [plain, o1, other, gazOwn, ticket, t.g.minted[0]]) assert.equal(LOGS.some((l) => l.includes(s)), false, "never logged");
});

test("[C-P15] D26 manifest: an app another live company's AdMob lists too (the root's, another partner's) is nobody's on the owner road — left out of ads_apps, counted in ads_apps_left; none left → no owner line and no o; another partner's own Google Ads line is never an owner line; a disconnected line's last scan still claims its company's apps, a scan that is not JSON claims nothing; a failed read gives no owner line (ads_apps_unread)", async (tc) => {
  const t = await broker(tc);
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  // beta's AdMob: its own two apps + the root's com.example.alpha; gamma (a partner) lists com.example.beta2 too
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta", "com.example.beta2", "com.example.alpha"]]]) } });
  const g = await t.seed({ tenant: "gamma", products: ["admob", "ads"], found: { admob: admobFound([[pub(4), ["com.example.beta2"]]]),
    ads: adsFound([mcc("9876500500", [cust("9876500501", "com.example.beta")])]) } });
  await t.seed({ tenant: "gamma", products: ["admob"], found: "not json" });                  // a scan that is not JSON: claims nothing
  const o1 = await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, found: { ads: adsFound([mcc("9876500100")]) } });
  const m = await t.manifest(await t.keyOf("beta"));
  assert.equal(m.status, 200, m.text);
  assert.deepEqual([m.json.ads_owner, m.json.ads_apps, m.json.ads_apps_left],
    [[{ refresh_token: o1, login_customer_id: "9876500100" }], ["com.example.beta"], 2]);
  assert.deepEqual(payload(m.json.ticket).o, [o1], "the ticket names the root's line only");
  for (const s of [g, "9876500500", "9876500501", "com.example.alpha", "com.example.beta2"]) assert.equal(m.text.includes(s), false, s);
  // gamma's row disconnected: its last scan still lists gamma's apps (they stay gamma's) — com.example.beta2 stays out
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(g);
  const m2 = (await t.manifest(await t.keyOf("beta"))).json;
  assert.deepEqual([m2.ads_apps, m2.ads_apps_left, "ads_apps_unread" in m2], [["com.example.beta"], 2, false]);
  // the read of the other companies' apps fails → no owner line this run (never an app that may be another's)
  const prep = t.db.prepare.bind(t.db);
  t.db.prepare = (sql) => { if (/json_each\(c\.f/.test(sql)) throw new Error("D1_ERROR: MK_TAKEN"); return prep(sql); };
  const before = LOGS.length;
  const m3 = await t.manifest(await t.keyOf("beta"));
  t.db.prepare = prep;
  assert.equal(m3.status, 200, m3.text);
  assert.deepEqual(["ads_owner" in m3.json, "ads_apps" in m3.json, "ads_apps_left" in m3.json, m3.json.ads_apps_unread, "o" in payload(m3.json.ticket)],
    [false, false, false, 1, false]);
  assert.deepEqual(LOGS.slice(before), ["runner: taken Error"]);
  // every app of beta's listed by another company → no owner line, no o; the count still comes (the build's line)
  const u = await broker(tc);
  await u.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.alpha"]]]) } });
  await u.seed({ tenant: "alpha", products: ["ads"], owner_made: true, found: { ads: adsFound([mcc("9876500100")]) } });
  const y = (await u.manifest(await u.keyOf("beta"))).json;
  assert.deepEqual(["ads_owner" in y, "ads_apps" in y, y.ads_apps_left, "o" in payload(y.ticket)], [false, false, 1, false]);
  for (const z of [t, u]) assert.equal(z.g.calls.some((c) => /googleads|oauth2/.test(c.url)), false, "the manifest asks Google nothing");
});

test("[C-P15] D26 manifest: fail closed — the owner road gives a partner an app only when every other company's apps are known: the root's from its build's /_apps.json for the accounts its build reads (never its lines' scans; missing, not JSON, empty or not a list of strings → unknown) and from a whole scan for any other root account, every other partner's assigned account from a whole scan of one of its lines (no line, a failed or stopped scan, the account not in it, an error, no apps list (the scan's budget ran out), a cut list, a scan that is not JSON → unknown); unknown → no owner line, no o, ads_apps_unread 1 (the build's line)", async (tc) => {
  const unread = async (t, why) => {
    const m = await t.manifest(await t.keyOf("beta"));
    assert.equal(m.status, 200, m.text);
    assert.deepEqual(["ads_owner" in m.json, "ads_apps" in m.json, "ads_apps_left" in m.json, m.json.ads_apps_unread, "o" in payload(m.json.ticket)],
      [false, false, false, 1, false], why);
  };
  const open = async (t, apps, left, why) => {
    const m = await t.manifest(await t.keyOf("beta"));
    assert.equal(m.status, 200, m.text);
    assert.deepEqual([m.json.ads_apps, m.json.ads_apps_left, "ads_apps_unread" in m.json, payload(m.json.ticket).o.length], [apps, left, false, 1], why);
  };
  const make = async (apps) => {
    const t = await broker(tc, apps);
    await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta", "com.example.alpha3"]]]) } });
    await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, found: { ads: adsFound([mcc("9876500100")]) } });
    return t;
  };
  // the root's apps: its build's list (com.example.alpha3 is in no scan of the root's lines)
  const t = await make(ROOT_APPS);
  await open(t, ["com.example.beta"], 1, "the root build's list");
  // the accounts the root build reads need no scan (its build's list says their apps): one no line of the root's read
  // changes nothing
  const setAlpha = (f) => t.db.sqlite.prepare("UPDATE connections SET found_json = ? WHERE id = ?").run(JSON.stringify(f), t.alphaRow);
  setAlpha({ admob: admobFound([ACCT_ALPHA[0]]) });
  await open(t, ["com.example.beta"], 1, "a root build account no line read");
  // a root account its build does not read: known only from a whole scan of one of the root's lines (as any company's)
  t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES ('alpha', ?)").run(pub(6));
  t.resetCaches();
  await unread(t, "a root account its build does not read, no line read");
  setAlpha({ admob: admobFound([...ACCT_ALPHA, [pub(6), ["com.example.alpha6", "com.example.beta"]]]) });
  const both = await t.manifest(await t.keyOf("beta"));
  assert.deepEqual(["ads_owner" in both.json, both.json.ads_apps_left, "ads_apps_unread" in both.json, "o" in payload(both.json.ticket)],
    [false, 2, false, false], "its whole scan says its apps: beta's app it lists too is nobody's on the owner road");
  setAlpha({ admob: admobFound([...ACCT_ALPHA, [pub(6), ["com.example.alpha6"]]]) });
  await open(t, ["com.example.beta"], 1, "a root account its build does not read, a whole scan of it");
  for (const bad of [null, "not json", "[]", JSON.stringify({ apps: ["com.example.alpha3"] }), JSON.stringify(["com.example.alpha3", 7])]) {
    await unread(await make(bad), "root list: " + bad);
  }
  // another partner, gamma (account pub(4)): its apps are known only from a whole scan of that account
  await seedTenants(t.db, [{ id: "gamma", name: "Gamma Demo", host: "gamma.example.test", accounts: [pub(4)] }]);
  await unread(t, "gamma has no line");
  const whole = admobFound([[pub(4), ["com.example.gamma"]]]);
  const acc = whole.accounts[0];
  const g = await t.seed({ tenant: "gamma", products: ["admob"], found: { admob: { ...whole, error: "stopped" } } });
  const set = (f) => t.db.sqlite.prepare("UPDATE connections SET found_json = ? WHERE id = ?").run(typeof f === "string" ? f : JSON.stringify(f), g);
  await unread(t, "a stopped scan");
  for (const [why, a] of [["an error", { ...acc, err: "PERMISSION_DENIED" }], ["a cut list", { ...acc, cut: true }],
    ["no apps list (out of budget)", { id: pub(4) }], ["another account", { ...acc, id: pub(5) }]]) {
    set({ admob: { ...whole, accounts: [a] } });
    await unread(t, why);
  }
  set("not json");
  await unread(t, "a scan that is not JSON");
  set({ admob: whole });
  await open(t, ["com.example.beta"], 1, "gamma's whole scan");
  // a second line of gamma's with a failed scan changes nothing: one whole scan of each account is enough
  await t.seed({ tenant: "gamma", products: ["admob"], found: { admob: { at: AT, error: "google" } } });
  await open(t, ["com.example.beta"], 1, "one whole scan is enough");
  // disconnected: gamma's last scan still says what gamma's apps are
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(g);
  await open(t, ["com.example.beta"], 1, "a disconnected line's last scan");
  // the GAP read fails → unknown
  const prep = t.db.prepare.bind(t.db);
  t.db.prepare = (sql) => { if (/FROM tenant_accounts ta WHERE ta\.tenant_id != \?/.test(sql)) throw new Error("D1_ERROR: MK_GAP"); return prep(sql); };
  const before = LOGS.length;
  await unread(t, "the read fails");
  t.db.prepare = prep;
  assert.deepEqual(LOGS.slice(before), ["runner: taken Error"]);
  assert.equal(t.g.calls.some((c) => /googleads|oauth2/.test(c.url)), false, "the manifest asks Google nothing");
});

test("[C-P15] D26 a build that stopped is never silent: an open partner's last failed run → the owner's Partners list carries its run lines, with the stage it stopped at (the guard: Final checks); running / built / pushed / none → no lines; the partner's own lock page says the same stage; built clears the stage (a failed push is not a build stage)", async (tc) => {
  const t = await broker(tc);
  await t.seed({ tenant: "beta", products: ["admob"], found: { admob: admobFound([[pub(3), ["com.example.beta"]]]) } });
  const list = async () => (await t.call("GET", "/api/admin/tenants", { token: t.tokens.owner })).json.tenants.find((x) => x.id === "beta");
  const post = (ticket, body) => t.call("POST", "/api/runner/progress", { token: null, origin: null, raw: true,
    ct: "application/x-www-form-urlencoded", headers: { Authorization: "Bearer " + ticket }, body });
  assert.deepEqual([(await list()).locked, "run" in (await list())], [false, false], "no run yet");
  const m = (await t.manifest(await t.keyOf("beta"))).json;
  assert.equal("run" in (await list()), false, "running");
  assert.equal((await post(m.ticket, "step=deploy_guard")).status, 200);
  assert.equal((await post(m.ticket, "state=failed")).status, 200);
  const b = await list();
  assert.equal(b.locked, false);
  assert.deepEqual(b.run.lines.slice(0, 2), ["Pichhla run poora nahi hua.", "Ruka: Final checks"]);
  assert.match(b.run.lines[2], /^Agla run: \d\d:\d\d IST \(har ghante :30 IST pe\)$/);
  assert.match(b.run.lines[3], /^Aakhri update \d\d:\d\d IST$/);
  // review 6: the job skips it now (its AdMob line disconnected: D27's run gate) → no "Agla run", its failed run's own lines
  t.db.sqlite.exec("UPDATE connections SET disconnected = 1 WHERE tenant_id = 'beta'");
  t.resetCaches();
  const g = await list();
  assert.deepEqual([g.locked, g.run.k, g.run.lines.length, g.run.lines.slice(0, 2)], [false, "failed", 3, ["Pichhla run poora nahi hua.", "Ruka: Final checks"]]);
  assert.match(g.run.lines[2], /^Aakhri update \d\d:\d\d IST$/);
  t.db.sqlite.exec("UPDATE connections SET disconnected = 0 WHERE tenant_id = 'beta'");
  t.resetCaches();
  assert.match((await list()).run.lines[2], /^Agla run: /);
  // a failure with no stage known: the lines without one
  t.db.sqlite.exec("UPDATE partner_runs SET step = NULL");
  const n = (await list()).run.lines;
  assert.deepEqual([n[0], n[1].startsWith("Agla run:"), n.length], ["Pichhla run poora nahi hua.", true, 3]);
  // the next run: built clears the stage, so a failed push says none; built / pushed → no lines
  const m2 = (await t.manifest(await t.keyOf("beta"))).json;
  assert.equal((await post(m2.ticket, "step=tabs")).status, 200);
  assert.equal((await post(m2.ticket, "state=built")).status, 200);
  assert.deepEqual([t.db.q("SELECT step FROM partner_runs")[0].step, "run" in (await list())], [null, false]);
  assert.equal((await post(m2.ticket, "state=pushed")).status, 200);
  assert.equal("run" in (await list()), false);
  // the partner's own lock page (its tree holding another account): the same stage line
  t.db.sqlite.exec("UPDATE partner_runs SET state = 'failed', step = 'deploy_guard'");
  t.db.sqlite.prepare("UPDATE tenant_accounts SET account_id = ? WHERE tenant_id = 'beta'").run(pub(9));
  t.resetCaches();
  const l = await list();
  assert.deepEqual([l.locked, l.run.lines.slice(0, 2)], [true, ["Pichhla run poora nahi hua.", "Ruka: Final checks"]]);
});
