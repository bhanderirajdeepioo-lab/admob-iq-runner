// D33 (owner, 16 Dec 2026: "ye sab ak hi connect dabane se ho jaye"): one Google Allow serves helsy and Darpan. Darpan's
// link (POST /api/runner/link, link.js): HMAC proof + rising ts, sealed tokens, put / del / pull on the root company's owner
// lines only; the owner's Connect on the root company asks Darpan's permissions too. Synthetic only: alpha = the root
// (ACCOUNTS), beta = a partner ([pub(3)]), fake tokens and keys, example.test Gmails. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, seedRow, seedUser, partnerCookie, mockGoogle, googleKey, connectFlow, connRows, pub, HOST, PARTNER_ENV, fakeToken } from "./harness.js";
import { signJwt } from "./jwt.js";
import { GOOGLE } from "../src/google.js";
import { REG } from "../src/sections.js";
import { openToken } from "../src/connect.js";
import { LINK_SCOPES, LINK_ACTOR, seal, open, signOf } from "../src/link.js";

const KEY = "TEST-link-key-not-real-0123456789abcdef";
const CID = PARTNER_ENV.GOOGLE_SIGNIN_CLIENT_ID;
const REG3 = Object.keys(REG.connect).flatMap((p) => REG.connect[p].scopes);
const ALL = [...REG3, ...LINK_SCOPES, "openid", "email"].join(" ");
const A = { sub: "3000000000000000001", email: "one@example.test" };
const B = { sub: "3000000000000000002", email: "two@example.test" };
const enc = new TextEncoder();

let last = 0;
const nextTs = () => String((last = Math.max(Date.now(), last + 1)));

async function world(o = {}) {
  return setupRoots({ env: o.off ? {} : { DARPAN_LINK_KEY: KEY } });
}

/** Darpan's call: signed with the link key (o.sig / o.ts / o.ct / o.raw override). */
async function link(t, body, o = {}) {
  const raw = o.raw !== undefined ? o.raw : JSON.stringify({ client: CID, ...body });
  const ts = o.ts || nextTs();
  const sig = o.sig || (await signOf({ DARPAN_LINK_KEY: KEY }, ts, enc.encode(raw)));
  return t.call("POST", "/api/runner/link", { token: null, origin: null, raw: true, body: raw, ...(o.ct ? { ct: o.ct } : {}), headers: { "X-Link-Ts": ts, "X-Link-Sig": sig } });
}

const idTok = async (who) => {
  const now = Math.floor(Date.now() / 1000);
  return signJwt(await googleKey(), { iss: GOOGLE.ISS[0], aud: CID, email_verified: true, iat: now, exp: now + 3600, ...who });
};
/** Google's refresh answer: every granted scope + an id_token of `who` (o.dead: invalid_grant). */
const google = (tc, who, scope = ALL, o = {}) => mockGoogle(tc, {
  refresh: async () => (o.dead ? new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 })
    : { access_token: fakeToken("at"), token_type: "Bearer", expires_in: 3599, scope, id_token: await idTok(who) }),
});
const gmailOf = (t, id, who) => t.db.sqlite.prepare("UPDATE connections SET google_sub = ?, google_email = ? WHERE id = ?").run(who.sub, who.email, id);
const row = (t, id) => t.db.q("SELECT * FROM connections WHERE id = ?", id)[0];
const audits = (t) => t.db.q("SELECT actor, tenant_id, action, detail FROM audit_log WHERE action IN ('connect', 'disconnect') ORDER BY rowid");
const scopeOf = async (t, qs, o = {}) => {
  const r = await t.raw("GET", "/api/connect/start?" + qs, { token: t.tokens.owner, ...o, headers: { "Sec-Fetch-Site": "same-origin" } });
  assert.equal(r.status, 302);
  return new URL(r.headers.get("location")).searchParams.get("scope");
};

test("D33 known-answer vectors: the seal and the signature Darpan's node:crypto must match", async () => {
  const env = { DARPAN_LINK_KEY: KEY };
  const s = await seal(env, "one@example.test", "rt-PLAIN-vector-1", Buffer.from("AQIDBAUGBwgJCgsM", "base64url"));
  assert.deepEqual(s, { iv: "AQIDBAUGBwgJCgsM", ct: "mQnqeCs45t-s7kckZRcGHDsCVtIdrMdOccfySWW1x9Y5" });
  assert.equal(await open(env, "one@example.test", s), "rt-PLAIN-vector-1");
  await assert.rejects(open(env, "two@example.test", s), "bound to its Gmail");
  const body = '{"op":"pull","client":"cid-made-up.apps","have":{}}';
  assert.equal(await signOf(env, "1765900000000", enc.encode(body)), "gkNLTiX-fwpmFXdAv2YODXUAm0WOSJjnbLu4u54HYbU");
});

test("D33 link off (no DARPAN_LINK_KEY, or a short one): the route is 404 and the owner's Connect asks only what was ticked", async (tc) => {
  for (const env of [{}, { DARPAN_LINK_KEY: "short-not-32" }]) {
    const t = await setupRoots({ env });
    const g = mockGoogle(tc);
    assert.equal((await link(t, { op: "pull", have: {} })).status, 404);
    assert.equal(await scopeOf(t, "p=admob&tenant=alpha"), [...REG.connect.admob.scopes, "openid", "email"].join(" "));
    assert.deepEqual(g.calls, []);
    g.mock.mock.restore();
  }
});

test("D33 proof: bad signature / stale or reused ts → 401 / 409, wrong type 415, too big 413, other client 409, bad op 400 — never a Google call or a line; no Access JWT or OIDC needed", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc);
  const ok = await link(t, { op: "pull", have: {} });
  assert.equal(ok.status, 200, ok.text);
  assert.deepEqual(ok.json, { ok: true, root: "alpha", put: [], gone: [], wait: [] });
  const raw = JSON.stringify({ client: CID, op: "pull", have: {} });
  const ts = nextTs();
  const good = await signOf({ DARPAN_LINK_KEY: KEY }, ts, enc.encode(raw));
  assert.equal((await link(t, null, { raw, ts, sig: await signOf({ DARPAN_LINK_KEY: KEY.replace("TEST", "XXXX") }, ts, enc.encode(raw)) })).status, 401, "other key");
  assert.equal((await link(t, null, { raw: raw.replace("{}", "{ }"), ts, sig: good })).status, 401, "body changed");
  assert.equal((await link(t, null, { raw, ts, sig: "not base64!" })).status, 401);
  assert.equal((await link(t, null, { raw, ts: String(Date.now() - 301000) })).status, 401, "older than 5 min");
  assert.equal((await link(t, null, { raw, ts: "12345" })).status, 401, "not 13 digits");
  assert.equal((await link(t, null, { raw, ts, sig: good })).status, 200);
  const again = await link(t, null, { raw, ts, sig: good });
  assert.deepEqual([again.status, again.json.error], [409, "replay"], "the same call twice");
  assert.equal((await link(t, null, { raw, ts: String(Number(ts) - 5) })).json.error, "replay", "a lower ts");
  assert.equal((await link(t, { op: "pull", have: {} }, { ct: "text/plain" })).status, 415);
  assert.equal((await link(t, { op: "pull", have: {}, pad: "x".repeat(17000) })).status, 413);
  const other = await link(t, { op: "pull", have: {}, client: "cid-other" });
  assert.deepEqual([other.status, other.json.error], [409, "other_client"]);
  assert.equal((await link(t, { op: "drop" })).status, 400);
  assert.equal((await link(t, null, { raw: "[1]" })).status, 400);
  assert.equal((await link(t, { op: "pull", have: { "Not-Lower@example.test": "x" } })).status, 400);
  assert.equal((await t.call("GET", "/api/runner/link", { token: null })).status, 405);
  assert.deepEqual(g.calls, []);
  assert.deepEqual(connRows(t.db), []);
});

test("D33 put, a new Gmail: Google asked once with no scope; a root owner line waiting for its Haan, the registry products it grants (granted = registry scopes only), its token in the vault; audited as darpan-link", async (tc) => {
  const t = await world();
  const g = google(tc, A);
  const rt = fakeToken("rt");
  const r = await link(t, { op: "put", email: A.email, tok: await seal({ DARPAN_LINK_KEY: KEY }, A.email, rt) });
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(r.json, { ok: true, result: "new", pending: true });
  const [x] = connRows(t.db);
  assert.deepEqual([x.tenant_id, x.owner_made, x.pending, x.disconnected, JSON.parse(x.products), x.granted, x.consent_by, x.google_email, x.google_sub],
    ["alpha", 1, 1, 0, ["admob", "ga4", "ads"], REG3.join(" "), LINK_ACTOR, A.email, A.sub]);
  assert.equal(await openToken(t.env, `cn1|alpha|${x.id}`, x.enc_token, x.iv), rt);
  assert.equal(g.refreshes().length, 1);
  assert.deepEqual(g.refreshes()[0].form, { grant_type: "refresh_token", refresh_token: rt, client_id: CID, client_secret: PARTNER_ENV.GOOGLE_SIGNIN_CLIENT_SECRET });
  assert.deepEqual(audits(t).map((a) => [a.actor, a.tenant_id, a.action]), [[LINK_ACTOR, "alpha", "connect"]]);
  assert.equal(r.text.includes(rt), false);
  // a token granting only Darpan's own permissions: nothing for helsy, nothing saved
  const g2 = google(tc, B, [...LINK_SCOPES, "openid", "email"].join(" "));
  const n = await link(t, { op: "put", email: B.email, tok: await seal({ DARPAN_LINK_KEY: KEY }, B.email, fakeToken("rt")) });
  assert.deepEqual(n.json, { ok: true, result: "none", pending: false });
  assert.equal(g2.refreshes().length, 1);
  assert.equal(connRows(t.db).length, 1);
});

test("D33 put errors save nothing: another Gmail's id_token 409 gmail, a dead token 409 dead, a token sealed for another Gmail 400, two root candidates 503 (before Google)", async (tc) => {
  const t = await world();
  const sealed = async (who) => seal({ DARPAN_LINK_KEY: KEY }, who.email, fakeToken("rt"));
  let g = google(tc, B);
  assert.deepEqual([(await link(t, { op: "put", email: A.email, tok: await sealed(A) })).json.error], ["gmail"]);
  g.mock.mock.restore();
  g = google(tc, A, ALL, { dead: true });
  const d = await link(t, { op: "put", email: A.email, tok: await sealed(A) });
  assert.deepEqual([d.status, d.json.error], [409, "dead"]);
  assert.equal((await link(t, { op: "put", email: A.email, tok: await sealed(B) })).status, 400);
  assert.equal((await link(t, { op: "put", email: "nope", tok: await sealed(A) })).status, 400);
  g.mock.mock.restore();
  g = google(tc, A);
  for (const a of [pub(1), pub(2)]) t.db.sqlite.prepare("INSERT INTO tenant_accounts (tenant_id, account_id) VALUES (?, ?)").run("beta", a);
  t.resetCaches();
  const two = await link(t, { op: "put", email: A.email, tok: await sealed(A) });
  assert.deepEqual([two.status, two.json.error], [503, "root_unavailable"]);
  assert.deepEqual(g.calls, []);
  assert.deepEqual(connRows(t.db), []);
});

test("D33 put to a Gmail that has a root owner line: covered → same (its own token kept); disconnected → updated, still confirmed; gaining Google Ads → waits for its Haan again (D26b); a partner company's line of that Gmail untouched", async (tc) => {
  const t = await world();
  google(tc, A);
  const put = async () => link(t, { op: "put", email: A.email, tok: await seal({ DARPAN_LINK_KEY: KEY }, A.email, fakeToken("rt")) });
  const mine = await seedRow(t, { tenant: "alpha", owner_made: true, products: ["admob", "ga4", "ads"] });
  const beta = await seedRow(t, { tenant: "beta", owner_made: true, products: ["admob"] });
  gmailOf(t, mine, A);
  gmailOf(t, beta, A);
  const before = row(t, mine), betaBefore = row(t, beta);
  assert.deepEqual((await put()).json, { ok: true, result: "same", pending: false });
  assert.deepEqual(row(t, mine), before, "nothing written");
  t.db.sqlite.prepare("UPDATE connections SET disconnected = 1 WHERE id = ?").run(mine);
  assert.deepEqual((await put()).json, { ok: true, result: "updated", pending: false });
  assert.deepEqual([row(t, mine).disconnected, row(t, mine).pending, row(t, mine).consent_by], [0, 0, LINK_ACTOR]);
  assert.notEqual(row(t, mine).enc_token, before.enc_token);
  // an AdMob-only confirmed line that now gains Google Ads: lent to every partner from its Haan, so it waits again
  t.db.sqlite.prepare("UPDATE connections SET products = '[\"admob\"]', granted = ? WHERE id = ?").run(REG.connect.admob.scopes.join(" "), mine);
  assert.deepEqual((await put()).json, { ok: true, result: "updated", pending: true });
  assert.deepEqual(JSON.parse(row(t, mine).products), ["admob", "ga4", "ads"]);
  assert.deepEqual(row(t, beta), betaBefore);
  assert.equal(connRows(t.db).length, 2);
});

test("D33 del: the root company's owner lines of that Gmail go (waiting or confirmed), each audited; a partner company's and a partner-made line stay; no call to Google", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc);
  const a = await seedRow(t, { tenant: "alpha", owner_made: true });
  const w = await seedRow(t, { tenant: "alpha", owner_made: true, pending: true });
  const own = await seedRow(t, { tenant: "alpha" });
  const beta = await seedRow(t, { tenant: "beta", owner_made: true });
  for (const id of [a, own, beta]) gmailOf(t, id, A);
  gmailOf(t, w, B);
  assert.deepEqual((await link(t, { op: "del", email: A.email.toUpperCase() })).json, { ok: true, deleted: 1 });
  assert.deepEqual((await link(t, { op: "del", email: B.email })).json, { ok: true, deleted: 1 });
  assert.deepEqual((await link(t, { op: "del", email: B.email })).json, { ok: true, deleted: 0 });
  assert.deepEqual(connRows(t.db).map((r) => r.id).sort(), [own, beta].sort());
  assert.deepEqual(audits(t).map((x) => [x.actor, x.tenant_id, x.action, JSON.parse(x.detail)]),
    [[LINK_ACTOR, "alpha", "disconnect", { row: a, by: "darpan" }], [LINK_ACTOR, "alpha", "disconnect", { row: w, by: "darpan" }]]);
  assert.deepEqual(g.calls, []);
});

test("D33 pull: the confirmed live root owner lines Darpan lacks (sealed for it), gone = Darpan's Gmails with no line, wait = waiting Gmails; never a partner-made or other company's line, never a plain token", async (tc) => {
  const t = await world();
  const g = mockGoogle(tc);
  const W = (n) => ({ sub: "30000000000000001" + n, email: `w${n}@example.test` });
  const rtA = fakeToken("rt"), rtD = fakeToken("rt");
  const ids = {
    a: await seedRow(t, { tenant: "alpha", owner_made: true, token: rtA }),
    b: await seedRow(t, { tenant: "alpha", owner_made: true, pending: true }),
    c: await seedRow(t, { tenant: "alpha", owner_made: true, disconnected: true }),
    d: await seedRow(t, { tenant: "alpha", owner_made: true, token: rtD }),
    e: await seedRow(t, { tenant: "alpha" }),
    f: await seedRow(t, { tenant: "beta", owner_made: true }),
  };
  for (const [k, id] of Object.entries(ids)) gmailOf(t, id, W(k.charCodeAt(0) % 10));
  const mail = (k) => W(k.charCodeAt(0) % 10).email;
  const at = row(t, ids.d).consent_at;
  const r = await link(t, { op: "pull", have: { [mail("d")]: at, [mail("c")]: "old", "gone@example.test": "x" } });
  assert.equal(r.status, 200, r.text);
  assert.deepEqual([r.json.root, r.json.put.map((x) => [x.email, x.at]), r.json.gone, r.json.wait],
    ["alpha", [[mail("a"), row(t, ids.a).consent_at]], ["gone@example.test"], [mail("b")]]);
  assert.equal(await open({ DARPAN_LINK_KEY: KEY }, mail("a"), r.json.put[0].tok), rtA);
  for (const s of [rtA, rtD, mail("e"), mail("f")]) assert.equal(r.text.includes(s), false);
  // Darpan has an older copy of d: sent again
  const r2 = await link(t, { op: "pull", have: { [mail("a")]: row(t, ids.a).consent_at, [mail("d")]: "older" } });
  assert.deepEqual(r2.json.put.map((x) => x.email), [mail("d")]);
  assert.equal(await open({ DARPAN_LINK_KEY: KEY }, mail("d"), r2.json.put[0].tok), rtD);
  // a stored Gmail that is not lower case never goes out (Darpan would send it back as have, and every pull would be 400)
  gmailOf(t, await seedRow(t, { tenant: "alpha", owner_made: true }), { sub: "3000000000000000099", email: "Odd.Case@example.test" });
  const r3 = await link(t, { op: "pull", have: {} });
  assert.deepEqual(r3.json.put.map((x) => x.email).sort(), [mail("a"), mail("d")].sort());
  assert.deepEqual(g.calls, []);
});

test("D33 a broken helsy setup (short SESSION_KEY) is told only to a caller who proved the key: 401 without, 500 misconfigured with", async () => {
  const t = await world();
  t.env.SESSION_KEY = "short";
  assert.equal((await link(t, { op: "pull", have: {} }, { sig: "AAAA" })).status, 401);
  const r = await link(t, { op: "pull", have: {} });
  assert.deepEqual([r.status, r.json.error], [500, "misconfigured"]);
});

test("D33 the owner's Connect on the root company asks helsy's and Darpan's permissions whatever was ticked, and joins only the ticked products; another company and a partner host ask as before", async (tc) => {
  const t = await world();
  assert.equal(await scopeOf(t, "p=admob&tenant=alpha"), ALL);
  assert.equal(await scopeOf(t, "p=ads&tenant=beta"), [...REG.connect.ads.scopes, "openid", "email"].join(" "));
  await seedUser(t.db, { email: "admin-a@example.test", role: "partner_admin", tenants: ["alpha"] });
  const ck = await partnerCookie(t.env, { email: "admin-a@example.test", tenant: "alpha" });
  assert.equal(await scopeOf(t, "p=admob", { base: HOST.alpha, token: null, cookie: ck }), [...REG.connect.admob.scopes, "openid", "email"].join(" "));
  // the Allow grants all five: the line holds AdMob only, its granted = AdMob's registry scope only
  const f = await connectFlow(t, tc, { products: ["admob"], tenant: "alpha", scan: false });
  assert.equal(f.loc.searchParams.get("scope"), ALL);
  const [x] = connRows(t.db);
  assert.deepEqual([JSON.parse(x.products), x.granted, x.pending], [["admob"], REG.connect.admob.scopes.join(" "), 1]);
});
