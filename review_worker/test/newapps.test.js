// D17b (C-P7, C-D8): an app a scan finds after its account's first listing is 🆕 — listed unticked, off the company's
// build — until a partner admin of that company or the owner ticks it. Through the real Worker entry. node --test
// Synthetic only: the root tenant alpha, the partners beta ([pub(3)], its own tree: it has its data) and zeta (no account,
// no tree: locked), hosts *.example.test, fake tokens. Google, GitHub's OIDC keys and GitHub's contents API are a strict
// fetch mock (nothing leaves the machine).
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, seedTenants, seedUser, seedRow, partnerCookie, mockGoogle, ghKey, ghJwt, fakeToken, appId, pub, OWNER } from "./harness.js";
import { API } from "../src/connect.js";
import { sign } from "../src/google.js";

const DAY = 86400000;
const B = "https://beta.example.test", Z = "https://zeta.example.test";
const ADMIN_B = "admin-b@example.test", VIEW_B = "view-b@example.test", ADMIN_Z = "admin-z@example.test";
const REPO = "example-owner/example-config";
const SEL_B = "t/beta/config/selected_apps.json";
const hex = (n) => n.toString(16).padStart(40, "0");

/** Google's AdMob answer for a line: t.accts (each with t.apps[acct] app numbers); t.cut: that account's apps list has a next page;
 *  t.units: its ad units have one; t.deny: its ad units are refused. */
const admobApi = (t) => (url) => {
  const u = url.split("?")[0];
  if (u === `${API.ADMOB}/accounts`) return { account: t.accts.map((a) => ({ name: "accounts/" + a, publisherId: a, currencyCode: "USD" })) };
  const m = /\/accounts\/(pub-\d+)\/(apps|adUnits)$/.exec(u);
  if (!m) return undefined;
  if (m[2] === "adUnits") return t.deny === m[1] ? new Response("{}", { status: 403 }) : t.units === m[1] ? { adUnits: [], nextPageToken: "more" } : { adUnits: [] };
  const apps = (t.apps[m[1]] || []).map((n) => ({ appId: appId(n, m[1]), platform: "ANDROID",
    linkedAppInfo: { appStoreId: "com.example.n" + n, displayName: n === 6 ? "  Demo\u0007 App 6‮  " : "Demo App " + n } }));
  return t.cut === m[1] ? { apps, nextPageToken: "more" } : { apps };
};

/** GitHub's contents API (t.gh.files: path → {sha, text}; t.gh.fail: statuses for the next PUTs), around mockGoogle's fetch. */
function github(tc) {
  const google = globalThis.fetch;
  const gh = { files: {}, calls: [], fail: [], n: 0 };
  tc.mock.method(globalThis, "fetch", async (input, init = {}) => {
    const url = String(input && input.url ? input.url : input);
    const m = /^https:\/\/api\.github\.com\/repos\/([^/]+\/[^/]+)\/contents\/(.+)$/.exec(url);
    if (!m) return google(input, init);
    assert.equal(m[1], REPO);
    const method = init.method || "GET", body = init.body ? JSON.parse(init.body) : null, f = gh.files[m[2]];
    gh.calls.push({ path: m[2], method, body });
    if (method === "GET") return f ? Response.json({ sha: f.sha, encoding: "base64", content: Buffer.from(f.text).toString("base64") }) : new Response("{}", { status: 404 });
    const st = gh.fail.shift();
    if (st === 409) gh.files[m[2]] = { ...f, sha: hex(++gh.n) };   // someone saved in between
    if (st) return new Response("{}", { status: st });
    if ((f ? f.sha : null) !== (body.sha || null)) return new Response("{}", { status: 409 });
    gh.files[m[2]] = { sha: hex(++gh.n), text: Buffer.from(body.content, "base64").toString("utf8") };
    const c = hex(++gh.n);
    return Response.json({ content: {}, commit: { sha: c, html_url: `https://github.com/${REPO}/commit/${c}` } }, { status: f ? 200 : 201 });
  });
  gh.puts = () => gh.calls.filter((c) => c.method === "PUT");
  return gh;
}

async function world(tc) {
  const t = await setupRoots({ env: { GITHUB_TOKEN: fakeToken("gh"), CONFIG_REPO: REPO } });
  await seedTenants(t.db, [{ id: "zeta", name: "Zeta Demo", host: "zeta.example.test", accounts: [] }]);
  t.ck = {};
  for (const [email, role, tenant] of [[ADMIN_B, "partner_admin", "beta"], [VIEW_B, "partner_viewer", "beta"], [ADMIN_Z, "partner_admin", "zeta"]]) {
    await seedUser(t.db, { email, role, tenants: [tenant] });
    t.ck[email] = await partnerCookie(t.env, { email, host: tenant + ".example.test", tenant });
  }
  t.accts = [pub(3), pub(1)];   // pub(1) is in the root build: never beta's
  t.apps = { [pub(3)]: [1, 2], [pub(1)]: [7] };
  const key = await ghKey();
  t.g = mockGoogle(tc, { api: admobApi(t) }, { gh: key });
  t.gh = github(tc);
  const oidc = async () => ({ token: null, origin: null, headers: { Authorization: "Bearer " + (await ghJwt(key)) } });
  t.rescan = async () => t.call("POST", "/api/runner/rescan", await oidc());
  t.manifest = async (id) => t.call("POST", "/api/runner/manifest", { ...(await oidc()), body: { key: await sign(t.env, "rk1", id) } });
  t.rows = (id) => t.db.q("SELECT app_id, account_id, name, state, ticked_by FROM tenant_apps WHERE tenant_id = ? ORDER BY app_id", id);
  t.due = (id) => t.db.sqlite.prepare("UPDATE connections SET found_json = json_set(found_json, '$.admob.at', ?) WHERE id = ?")
    .run(new Date(Date.now() - 2 * DAY).toISOString(), id);
  // the partner admin / viewer on its own host, the owner on the owner host
  t.as = (who) => (who === "owner" ? { token: t.tokens.owner } : { base: who === ADMIN_Z ? Z : B, token: null, cookie: t.ck[who], origin: who === ADMIN_Z ? Z : B });
  t.tick = (who, app, q = "") => t.call("POST", "/api/connect/tick" + q, { ...(who ? t.as(who) : { base: B, token: null, origin: B }), body: { app } });
  return t;
}
const row = (app, acct, name, state, by = null) => ({ app_id: app, account_id: acct, name, state, ticked_by: by });
const audits = (t) => t.db.q("SELECT actor, tenant_id, detail FROM audit_log WHERE action = 'app_tick' ORDER BY id").map((a) => [a.actor, a.tenant_id, JSON.parse(a.detail)]);

test("[C-P7] a scan records the company's apps: an account's first listing as they are, an app first listed later 🆕 (new) — in the manifest, never twice; never an account's cut or failed listing (its other accounts still count), an account the company does not hold, or the root company", async (tc) => {
  const t = await world(tc);
  const bid = await seedRow(t, { tenant: "beta", products: ["admob"] });
  const aid = await seedRow(t, { tenant: "alpha", products: ["admob"], owner_made: true });   // the root company's line
  assert.equal((await t.rescan()).json.done, 1);
  const first = [row(appId(1, pub(3)), pub(3), "Demo App 1", "ok"), row(appId(2, pub(3)), pub(3), "Demo App 2", "ok"), row(pub(3), pub(3), "", "ok")];
  assert.deepEqual(t.rows("beta"), first, "the first listing: as they are (+ the account's own row)");
  assert.deepEqual((await t.manifest("beta")).json.new_apps, []);

  // an app published since → 🆕; the earlier ones untouched
  t.apps[pub(3)].push(3);
  t.due(bid);
  assert.equal((await t.rescan()).json.done, 1);
  const nw = row(appId(3, pub(3)), pub(3), "Demo App 3", "new");
  assert.deepEqual(t.rows("beta"), [first[0], first[1], nw, first[2]]);
  const m = await t.manifest("beta");
  assert.equal(m.status, 200, m.text);
  assert.deepEqual(m.json.new_apps, [{ app_id: appId(3, pub(3)), account_id: pub(3), name: "Demo App 3" }]);
  // listed again: no second row, still new
  t.due(bid);
  await t.rescan();
  assert.equal(t.rows("beta").length, 4);

  // an account whose apps list is cut (a next page) or whose read failed: nothing recorded for it (an app missing there is
  // not new); the company's other account in the same scan still counts, and ad units past one page cut no apps list
  t.accts.push(pub(5));
  t.apps[pub(5)] = [1];
  t.due(bid);
  await t.rescan();   // D15: pub(5), nobody's, is beta's now — its first listing as it is
  t.apps[pub(3)].push(4);
  t.apps[pub(5)].push(2);
  t.cut = pub(3);
  t.due(bid);
  assert.equal((await t.rescan()).json.done, 1);
  t.cut = null;
  assert.ok(!t.rows("beta").some((r) => r.app_id === appId(4, pub(3))), "cut: not recorded");
  assert.deepEqual(t.rows("beta").filter((r) => r.account_id === pub(5)).map((r) => [r.app_id, r.state]),
    [[appId(1, pub(5)), "ok"], [appId(2, pub(5)), "new"], [pub(5), "ok"]], "the other account of the same scan");
  t.deny = pub(3);
  t.due(bid);
  assert.equal((await t.rescan()).json.done, 1);
  t.deny = null;
  assert.ok(!t.rows("beta").some((r) => r.app_id === appId(4, pub(3))), "a failed read: not recorded");
  t.units = pub(3);
  t.due(bid);
  await t.rescan();
  t.units = null;
  assert.equal(t.rows("beta").find((r) => r.app_id === appId(4, pub(3))).state, "new", "ad units past one page: the apps list is whole");
  // a name keeps no control or direction character; 80 characters at most
  t.apps[pub(3)].push(6);
  t.due(bid);
  await t.rescan();
  assert.deepEqual(t.rows("beta").filter((r) => r.state === "new" && r.account_id === pub(3)).map((r) => r.name), ["Demo App 3", "Demo App 4", "Demo App 6"]);

  // the root company: its line's scan (owner host) records nothing; pub(1) (listed for beta, held by the root) never beta's
  const s = await t.call("POST", "/api/connect/scan", { token: t.tokens.owner, body: { id: aid, product: "admob" } });
  assert.equal(s.status, 200, s.text);
  assert.deepEqual(t.rows("alpha"), []);
  assert.ok(!t.rows("beta").some((r) => r.account_id === pub(1)));
  assert.deepEqual(t.g.unexpected, []);
});

test("[C-P7] while a company has no data yet (locked) its apps are recorded as they are; once its data is there, an app first listed after → 🆕; an account the company gets later: its first listing as it is", async (tc) => {
  const t = await world(tc);
  t.accts = [pub(9)];
  t.apps = { [pub(9)]: [1, 2] };
  const zid = await seedRow(t, { tenant: "zeta", products: ["admob"] });   // D15: zeta's own line takes pub(9)
  await t.rescan();
  t.apps[pub(9)].push(3);
  t.due(zid);
  await t.rescan();
  assert.deepEqual(t.db.q("SELECT account_id FROM tenant_accounts WHERE tenant_id = 'zeta'"), [{ account_id: pub(9) }]);
  assert.deepEqual(t.rows("zeta").map((r) => r.state), ["ok", "ok", "ok", "ok"], "locked: as they are (the first dashboard is not empty)");
  // zeta's first build is there (its tree holds only its own account): unlocked
  t.assets.files["/t/zeta/_accounts.json"] = JSON.stringify([pub(9)]);
  t.resetCaches();
  t.apps[pub(9)].push(4);
  t.accts = [pub(9), pub(8)];   // a second account, nobody's: D15 gives it to zeta
  t.apps[pub(8)] = [1];
  t.due(zid);
  await t.rescan();
  assert.deepEqual(t.rows("zeta").map((r) => [r.app_id, r.state]), [
    [appId(1, pub(8)), "ok"], [appId(1, pub(9)), "ok"], [appId(2, pub(9)), "ok"], [appId(3, pub(9)), "ok"], [appId(4, pub(9)), "new"], [pub(8), "ok"], [pub(9), "ok"]]);
  // an account first listed with no app: its first app is 🆕
  t.accts.push(pub(7));
  t.apps[pub(7)] = [];
  t.due(zid);
  await t.rescan();
  t.apps[pub(7)] = [1];
  t.due(zid);
  await t.rescan();
  assert.deepEqual(t.rows("zeta").filter((r) => r.account_id === pub(7)).map((r) => [r.app_id, r.state]), [[appId(1, pub(7)), "new"], [pub(7), "ok"]]);
});

test("[C-P7][C-D8] a 🆕 app is ticked by the company's partner admin (its host) or the owner (?tenant=): state ok, who + when, audit, off the manifest; a viewer, no login, another company or the root → refused, nothing saved; the partner admin's Settings save stays blocked", async (tc) => {
  const t = await world(tc);
  const put = t.db.sqlite.prepare("INSERT INTO tenant_apps (tenant_id, app_id, account_id, name, state, found_at) VALUES (?,?,?,?,?,'2026-12-01T00:00:00Z')");
  for (const n of [3, 4]) put.run("beta", appId(n, pub(3)), pub(3), "Demo App " + n, "new");
  put.run("beta", appId(1, pub(3)), pub(3), "Demo App 1", "ok");
  put.run("zeta", appId(5, pub(9)), pub(9), "Demo App 5", "new");
  const app3 = appId(3, pub(3)), app4 = appId(4, pub(3));
  await seedRow(t, { tenant: "beta", products: ["admob"] });   // a live line: the manifest is served
  assert.deepEqual((await t.manifest("beta")).json.new_apps.map((x) => x.app_id), [app3, app4]);
  const snap = () => JSON.stringify([t.db.q("SELECT * FROM tenant_apps ORDER BY tenant_id, app_id"), t.db.q("SELECT * FROM audit_log WHERE action NOT IN ('login', 'login_denied')")]);   // D19: Access login rows are not a save
  const before = snap();
  const refused = [
    [await t.tick(VIEW_B, app3), 403],                          // a viewer
    [await t.tick(null, app3), 401],                            // no login on the partner host
    [await t.tick(ADMIN_Z, app3), 404],                         // another company's partner admin: not its app
    [await t.tick(ADMIN_Z, app3, "?tenant=beta"), 403],         // … nor its company
    [await t.tick("owner", app3), 400],                         // the owner names no company
    [await t.tick("owner", app3, "?tenant=all"), 400],
    [await t.tick("owner", app3, "?tenant=zeta"), 404],         // not that company's app
    [await t.tick("owner", app3, "?tenant=alpha"), 404],        // the root company has no 🆕 app
    [await t.tick(ADMIN_B, pub(3)), 400],                       // an account's own row is no app
    [await t.tick(ADMIN_B, appId(8, pub(3))), 404],             // never listed
  ];
  assert.deepEqual(refused.map((x) => x[0].status), refused.map((x) => x[1]));
  assert.equal(snap(), before, "nothing saved");
  assert.equal(t.gh.calls.length, 0, "GitHub never reached");
  // C-D8: the partner admin's Settings save is still refused
  const cfg = await t.call("POST", "/api/config/save", { ...t.as(ADMIN_B), body: { file: "selected_apps", content: { v: 1, ops: [{ path: ["accounts", pub(3)], value: { decided: true, selected: [app3] } }] } } });
  assert.ok([403, 404].includes(cfg.status), cfg.text);

  const a = await t.tick(ADMIN_B, app3);
  assert.deepEqual([a.status, a.json], [200, { ok: true, ticked: 1 }]);
  const o = await t.tick("owner", app4, "?tenant=beta");
  assert.deepEqual([o.status, o.json], [200, { ok: true, ticked: 1 }]);
  assert.deepEqual(t.rows("beta").map((r) => [r.app_id, r.state, r.ticked_by]), [[appId(1, pub(3)), "ok", null], [app3, "ok", ADMIN_B], [app4, "ok", OWNER]]);
  assert.ok(t.db.q("SELECT ticked_at FROM tenant_apps WHERE tenant_id = 'beta' AND state = 'ok' AND ticked_by IS NOT NULL").every((r) => !Number.isNaN(Date.parse(r.ticked_at))));
  assert.deepEqual(audits(t), [[ADMIN_B, "beta", { app: app3, account: pub(3) }], [OWNER, "beta", { app: app4, account: pub(3) }]]);
  assert.deepEqual((await t.manifest("beta")).json.new_apps, [], "ticked: on the next build");
  assert.deepEqual(t.gh.calls.map((c) => [c.method, c.path]), [["GET", SEL_B], ["GET", SEL_B]], "no selection saved for beta: nothing written");
  // again, or an app that was never new: nothing changes
  const n = t.gh.calls.length;
  assert.deepEqual((await t.tick(ADMIN_B, app3)).json, { ok: true, ticked: 0 });
  assert.deepEqual((await t.tick(ADMIN_B, appId(1, pub(3)))).json, { ok: true, ticked: 0 });
  assert.equal(audits(t).length, 2);
  assert.equal(t.gh.calls.length, n);
  assert.equal(t.rows("zeta")[0].state, "new", "the other company's 🆕 app is untouched");
});

test("[C-P7] a tick in an account whose Settings selection is saved (decided) adds the app to that selection (the company's file, as it is now), then ticks; GitHub failing ticks nothing and a retry adds it once; a save in between is read again", async (tc) => {
  const t = await world(tc);
  const app1 = appId(1, pub(3)), app3 = appId(3, pub(3)), app4 = appId(4, pub(3));
  const put = t.db.sqlite.prepare("INSERT INTO tenant_apps (tenant_id, app_id, account_id, name, state, found_at) VALUES ('beta',?,?,?,'new','2026-12-01T00:00:00Z')");
  for (const a of [app3, app4]) put.run(a, pub(3), "x");
  const other = { decided: false, selected: [] };
  t.gh.files[SEL_B] = { sha: hex(9000), text: JSON.stringify({ accounts: { [pub(3)]: { decided: true, selected: [app1] }, [pub(4)]: other } }, null, 1) };
  const sel = () => JSON.parse(t.gh.files[SEL_B].text).accounts;

  t.gh.fail = [500];
  const f = await t.tick(ADMIN_B, app3);
  assert.equal(f.status, 502, f.text);
  assert.deepEqual([t.rows("beta")[0].state, audits(t).length, sel()[pub(3)].selected], ["new", 0, [app1]], "nothing ticked");
  const ok = await t.tick(ADMIN_B, app3);
  assert.deepEqual(ok.json, { ok: true, ticked: 1 });
  assert.deepEqual(sel(), { [pub(3)]: { decided: true, selected: [app1, app3] }, [pub(4)]: other }, "added once; the rest of the file as it was");
  const [p] = t.gh.puts().slice(-1);
  assert.equal(p.body.message, `selected_apps — new app ticked by ${ADMIN_B} via dashboard`);
  assert.match(audits(t)[0][2].commit, /^[0-9a-f]{40}$/);

  // the owner's tick when another save lands in between (409): read again, added on top of that save
  t.gh.fail = [409];
  const o = await t.tick("owner", app4, "?tenant=beta");
  assert.deepEqual(o.json, { ok: true, ticked: 1 });
  assert.deepEqual(sel()[pub(3)].selected, [app1, app3, app4]);
  // already in the selection: no commit, still ticked
  put.run(appId(5, pub(3)), pub(3), "x");
  t.gh.files[SEL_B] = { ...t.gh.files[SEL_B], text: JSON.stringify({ accounts: { [pub(3)]: { decided: true, selected: [app1, app3, app4, appId(5, pub(3))] } } }) };
  const puts = t.gh.puts().length;
  assert.deepEqual((await t.tick(ADMIN_B, appId(5, pub(3)))).json, { ok: true, ticked: 1 });
  assert.equal(t.gh.puts().length, puts);
  assert.equal(audits(t)[2][2].commit, undefined);
  // no GitHub token: 503 with the Settings message, nothing ticked
  put.run(appId(6, pub(3)), pub(3), "x");
  delete t.env.GITHUB_TOKEN;
  const nt = await t.tick(ADMIN_B, appId(6, pub(3)));
  assert.deepEqual([nt.status, nt.json.error], [503, "token_missing"]);
  assert.equal(t.db.q("SELECT state FROM tenant_apps WHERE app_id = ?", appId(6, pub(3)))[0].state, "new");
});

test("[C-P7] the owner's Selection save from a page built before a tick (the 🆕 app no row there) keeps the ticked app selected; a row that page unticks goes; an older page (no off), an undecided account and the root's file: as sent; off only on a selected_apps account op", async (tc) => {
  const t = await world(tc);
  const app1 = appId(1, pub(3)), app2 = appId(2, pub(3)), app3 = appId(3, pub(3));
  t.db.sqlite.prepare("INSERT INTO tenant_apps (tenant_id, app_id, account_id, name, state, found_at) VALUES ('beta',?,?,'x','new','2026-12-01T00:00:00Z')").run(app3, pub(3));
  t.gh.files[SEL_B] = { sha: hex(9000), text: JSON.stringify({ accounts: { [pub(3)]: { decided: true, selected: [app1, app2] } } }) };
  const sel = () => JSON.parse(t.gh.files[SEL_B].text).accounts;
  assert.equal((await t.tick(ADMIN_B, app3)).json.ticked, 1);
  assert.deepEqual(sel()[pub(3)].selected, [app1, app2, app3]);
  const save = (acc, op, q = "?t=beta") => t.call("POST", "/api/config/save" + q, { ...t.as("owner"),
    body: { file: "selected_apps", content: { v: 1, ops: [{ path: ["accounts", acc], ...op }] } } });
  // the owner's page from before the tick: rows app1 ✓ and app2 (unticked now); app3 was 🆕 there
  const s = await save(pub(3), { value: { decided: true, selected: [app1] }, off: [app2] });
  assert.equal(s.status, 200, s.text);
  assert.deepEqual(sel()[pub(3)], { decided: true, selected: [app1, app3] }, "the tick kept; app2 off as asked");
  // a later page shows app3 as a row: unticked there → off
  assert.equal((await save(pub(3), { value: { decided: true, selected: [app1] }, off: [app2, app3] })).status, 200);
  assert.deepEqual(sel()[pub(3)].selected, [app1]);
  // an older page (no off): as sent
  t.gh.files[SEL_B] = { ...t.gh.files[SEL_B], text: JSON.stringify({ accounts: { [pub(3)]: { decided: true, selected: [app1, app3] } } }) };
  assert.equal((await save(pub(3), { value: { decided: true, selected: [app1] } })).status, 200);
  assert.deepEqual(sel()[pub(3)].selected, [app1]);
  // an account the file has not decided (or has not at all): as sent
  t.gh.files[SEL_B] = { ...t.gh.files[SEL_B], text: JSON.stringify({ accounts: { [pub(3)]: { decided: true, selected: [app1] }, [pub(4)]: { decided: false, selected: [appId(1, pub(4))] } } }) };
  for (const acc of [pub(4), pub(5)]) {
    assert.equal((await save(acc, { value: { decided: true, selected: [] }, off: [] })).status, 200);
    assert.deepEqual(sel()[acc], { decided: true, selected: [] }, acc);
  }
  // the root's file: off is not used
  const ROOT = "config/selected_apps.json", r1 = appId(1, pub(1));
  t.gh.files[ROOT] = { sha: hex(9100), text: JSON.stringify({ accounts: { [pub(1)]: { decided: true, selected: [r1] } } }) };
  assert.equal((await save(pub(1), { value: { decided: true, selected: [] }, off: [] }, "")).status, 200);
  assert.deepEqual(JSON.parse(t.gh.files[ROOT].text).accounts[pub(1)].selected, []);
  // off: app ids, on a selected_apps account op with a value — anything else is refused before GitHub
  const n = t.gh.calls.length;
  for (const [file, op] of [
    ["selected_apps", { path: ["accounts", pub(3)], value: { decided: true, selected: [] }, off: [pub(3)] }],
    ["selected_apps", { path: ["accounts", pub(3)], value: { decided: true, selected: [] }, off: "x" }],
    ["selected_apps", { path: ["accounts", pub(3)], value: null, off: [] }],
    ["selected_apps", { path: ["accounts", pub(3), "selected"], value: [], off: [] }],
    ["selected_apps", { path: null, value: {}, off: [] }],
    ["app_names", { path: [app1], value: "x", off: [] }],
  ]) {
    const x = await t.call("POST", "/api/config/save?t=beta", { ...t.as("owner"), body: { file, content: { v: 1, ops: [op] } } });
    assert.equal(x.status, 400, JSON.stringify(op));
  }
  assert.equal(t.gh.calls.length, n);
});
