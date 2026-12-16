// Root build on Connect (owner, 16 Dec 2026): POST /api/runner/root (refresh.yml / numbers.yml OIDC) → the root company's
// live, confirmed owner-made lines per product + a root ticket; /token with that ticket mints ONE product of such a line.
// Synthetic only: the root alpha, the partner beta, runner repo "111", fake tokens. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { setupRoots, rootsSite, seedRow, ghKey, ghJwt, mockGh, fakeToken, connRows } from "./harness.js";
import { REG } from "../src/sections.js";
import { RUNNER } from "../src/runner.js";

const SCOPE = Object.fromEntries(Object.entries(REG.connect).map(([id, c]) => [id, c.scopes[0]]));
const LOGS = [], SECRETS = new Set();
for (const k of ["log", "error", "warn", "info"]) console[k] = (...a) => void LOGS.push(a.map(String).join(" "));
const REPO = "example-org/runner";
const wf = (file, ref = "refs/heads/main") => REPO + "/.github/workflows/" + file + "@" + ref;
const payload = (ticket) => JSON.parse(Buffer.from(ticket.split(".")[0], "base64url").toString());

async function broker(tc, o = {}) {
  const t = await setupRoots(o);
  const key = await ghKey();
  t.g = mockGh(tc, key, o.routes || {});
  t.post = async (name, file = "refresh.yml", body = undefined) => {
    const r = await t.call("POST", "/api/runner/" + name, { token: null, origin: null, body,
      headers: { Authorization: "Bearer " + (await ghJwt(key, { workflow_ref: wf(file) })) } });
    if (r.json && r.json.ticket) SECRETS.add(r.json.ticket);
    return r;
  };
  t.token = (form) => t.call("POST", "/api/runner/token", { token: null, origin: null, raw: true,
    ct: "application/x-www-form-urlencoded", body: new URLSearchParams(form).toString() });
  t.seed = async (row) => {
    const tok = row.token || fakeToken("rt");
    SECRETS.add(tok);
    const id = await seedRow(t, { ...row, token: tok });
    SECRETS.add(id);
    return id;
  };
  return t;
}
const grant = (ticket, row, product) => ({ grant_type: "refresh_token", client_id: RUNNER.CLIENT, client_secret: ticket, refresh_token: row,
  ...(product === undefined ? {} : { product }) });

test("root OIDC: refresh.yml / numbers.yml on main open /root only; partner.yml, another branch → 401; refresh.yml stays refused on tenants / manifest / rescan", async (tc) => {
  const t = await broker(tc);
  for (const f of ["refresh.yml", "numbers.yml"]) assert.equal((await t.post("root", f)).status, 200, f);
  assert.equal((await t.post("root", "partner.yml")).status, 401);
  const key = await ghKey();
  const dev = await t.call("POST", "/api/runner/root", { token: null, origin: null,
    headers: { Authorization: "Bearer " + (await ghJwt(key, { workflow_ref: wf("refresh.yml", "refs/heads/dev") })) } });
  assert.equal(dev.status, 401);
  for (const [n, body] of [["tenants"], ["rescan"], ["manifest", { key: "x".repeat(43) }]]) {
    assert.equal((await t.post(n, "refresh.yml", body)).status, 401, n);
    assert.equal((await t.post(n, "numbers.yml", body)).status, 401, n);
  }
  assert.equal((await t.post("tenants", "partner.yml")).status, 200, "partner.yml's own routes as before");
});

test("root lines: only the root company's live, confirmed, owner-made lines, per product granted, created order; never a partner-made root line, a waiting or dead line, another company's line, a product not granted; the reply holds row ids and a root ticket only", async (tc) => {
  const t = await broker(tc);
  const a = await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, created_at: "2026-09-02T00:00:00.000Z" });
  const b = await t.seed({ tenant: "alpha", products: ["admob", "ga4", "ads"], owner_made: true, created_at: "2026-09-01T00:00:00.000Z" });
  const noGa4 = await t.seed({ tenant: "alpha", products: ["admob", "ga4"], owner_made: true, granted: REG.connect.admob.scopes.join(" "),
    created_at: "2026-09-03T00:00:00.000Z" });
  const skip = [
    await t.seed({ tenant: "alpha", products: ["ads"] }),                                      // the root company's own admin's
    await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, pending: true }),     // waiting for its "Haan"
    await t.seed({ tenant: "alpha", products: ["ads"], owner_made: true, disconnected: true }),
    await t.seed({ tenant: "beta", products: ["admob", "ads"], owner_made: true }),            // another company's
  ];
  const r = await t.post("root");
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(Object.keys(r.json).sort(), ["lines", "ok", "ticket"]);
  assert.deepEqual(r.json.lines, { admob: [b, noGa4], ga4: [b], ads: [b, a] });
  for (const s of skip) assert.equal(r.text.includes(s), false);
  const p = payload(r.json.ticket);
  assert.deepEqual([p.t, p.r, "o" in p], ["alpha", 1, false]);
  assert.equal(t.g.google().length, 0, "the list asks Google nothing");
});

test("root unclear (no /_accounts.json) → 503 root_unavailable", async (tc) => {
  const files = rootsSite();
  delete files["/_accounts.json"];
  const t = await broker(tc, { files });
  const r = await t.post("root");
  assert.deepEqual([r.status, r.json.error], [503, "root_unavailable"]);
});

test("root ticket on /token: one product a request, that product's scope only; no / an unknown / an ungranted product → invalid_scope (no Google call); a partner-made root row or another tenant's row → invalid_grant; a dead vault token marks the line Disconnected; progress refuses it; nothing logged", async (tc) => {
  const t = await broker(tc);
  const plain = fakeToken("rt");
  const both = await t.seed({ tenant: "alpha", products: ["admob", "ads"], owner_made: true, token: plain });
  const own = await t.seed({ tenant: "alpha", products: ["ads"] });
  const beta = await t.seed({ tenant: "beta", products: ["ads"], owner_made: true });
  const ticket = (await t.post("root")).json.ticket;
  for (const p of [undefined, "", "play", "ADS"]) assert.deepEqual((await t.token(grant(ticket, both, p))).json, { error: "invalid_scope" }, String(p));
  assert.deepEqual((await t.token(grant(ticket, both, "ga4"))).json, { error: "invalid_scope" }, "a product the line does not grant");
  assert.equal(t.g.google().length, 0);
  const ok = await t.token(grant(ticket, both, "ads"));
  assert.equal(ok.status, 200, ok.text);
  SECRETS.add(ok.json.access_token);
  assert.deepEqual([t.g.google()[0].form.refresh_token, t.g.google()[0].form.scope], [plain, SCOPE.ads], "Google Ads scope only");
  assert.equal((await t.token(grant(ticket, both, "admob"))).status, 200);
  assert.equal(t.g.google()[1].form.scope, SCOPE.admob);
  for (const row of [own, beta]) assert.deepEqual((await t.token(grant(ticket, row, "ads"))).json, { error: "invalid_grant" });
  const pr = await t.call("POST", "/api/runner/progress", { token: null, origin: null, raw: true, ct: "application/x-www-form-urlencoded",
    headers: { Authorization: "Bearer " + ticket }, body: "step=setup" });
  assert.equal(pr.status, 401);
  // a dead vault token: Disconnected, invalid_grant
  const u = await broker(tc, { routes: { refresh: () => new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 }) } });
  const dead = await u.seed({ tenant: "alpha", products: ["ads"], owner_made: true });
  const tk = (await u.post("root")).json.ticket;
  assert.deepEqual((await u.token(grant(tk, dead, "ads"))).json, { error: "invalid_grant" });
  assert.equal(connRows(u.db).find((x) => x.id === dead).disconnected, 1);
  for (const s of SECRETS) assert.equal(LOGS.some((l) => l.includes(s)), false, "never logged");
});

test("a partner ticket sending product=ads: the field is ignored, every product of its own row is minted as before", async (tc) => {
  const t = await broker(tc);
  const row = await t.seed({ tenant: "beta", products: ["admob", "ads"] });
  const { sign } = await import("../src/google.js");
  const q = Buffer.from(JSON.stringify({ v: 1, t: "beta", x: Math.floor(Date.now() / 1000) + 600 })).toString("base64url");
  const ticket = q + "." + (await sign(t.env, "rt1", q));
  const r = await t.token(grant(ticket, row, "ads"));
  assert.equal(r.status, 200, r.text);
  assert.deepEqual(t.g.google()[0].form.scope.split(" ").sort(), [SCOPE.admob, SCOPE.ads].sort());
});
