// Google sign-in + signed session (google.js). authRoute is called directly with fake deps; fetch is mocked.
import test from "node:test";
import assert from "node:assert/strict";
import { GOOGLE, SESSION_COOKIE, STATE_COOKIE, authRoute, readSession, signSession, _resetGoogleForTests } from "../src/google.js";
import { makeKey, jwksOf, signJwt, signHs256, unsignedJwt, b64url } from "./jwt.js";

const BASE = "https://alpha.example.test";
const CID = "cid-test.example.test";
const EMAIL = "partner@example.test";
const ENV = { GOOGLE_SIGNIN_CLIENT_ID: CID, GOOGLE_SIGNIN_CLIENT_SECRET: "sec-test", SESSION_KEY: "k".repeat(32) };
const SITE = { mode: "partner", tenant: { id: "alpha", name: "Alpha", host: "alpha.example.test" } };
const now = () => Math.floor(Date.now() / 1000);

const idClaims = (over = {}) => {
  const c = { iss: "https://accounts.google.com", aud: CID, azp: CID, email: EMAIL, email_verified: true, iat: now(), exp: now() + 3600, ...over };
  for (const k of Object.keys(c)) if (c[k] === undefined) delete c[k];
  return c;
};
const MEMBER = { role: "partner_viewer", disabled: 0 };

function fakeDeps(member = MEMBER, owner = false) {
  const audits = [], asked = [];
  return { audits, asked, member: async (e) => (asked.push(e), member), isOwner: () => owner, audit: async (a) => void audits.push(a) };
}
const get = (path, cookie) => new Request(BASE + path, { headers: cookie ? { Cookie: cookie } : {} });
const setCookies = (res) => res.headers.getSetCookie();
const cookieNamed = (res, name) => setCookies(res).find((c) => c.startsWith(name + "="));

/** Start a login; return {state, nonce, cookie header for the callback}. */
async function login(r) {
  const res = await authRoute(get("/auth/login" + (r === undefined ? "" : "?r=" + encodeURIComponent(r))), ENV, new URL(BASE + "/auth/login" + (r === undefined ? "" : "?r=" + encodeURIComponent(r))), SITE, fakeDeps());
  const loc = new URL(res.headers.get("location"));
  const nonce = cookieNamed(res, STATE_COOKIE).split(";")[0].split("=")[1];
  return { res, loc, state: loc.searchParams.get("state"), nonce, cookie: `${STATE_COOKIE}=${nonce}` };
}

/** Mock Google: token endpoint returns `idToken`; JWKS returns `keys`. */
function mockGoogle(t, idToken, keys, { tokenStatus = 200 } = {}) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push({ url: String(url), init });
    if (String(url) === GOOGLE.TOKEN_URL) {
      return new Response(JSON.stringify(tokenStatus === 200 ? { id_token: idToken } : { error: "x" }), { status: tokenStatus });
    }
    if (String(url) === GOOGLE.JWKS_URL) return new Response(JSON.stringify(jwksOf(...keys)), { status: 200 });
    throw new Error("unexpected fetch");
  });
  return calls;
}

/** Full callback with the given id_token claims/header; returns the response. */
async function callback(t, { key, over, header, token, member, owner, cookie, state, tweakKeys } = {}) {
  _resetGoogleForTests();
  const k = key || (await makeKey("g1"));
  const idToken = token !== undefined ? token : await signJwt(k, idClaims(over), header);
  const calls = mockGoogle(t, idToken, tweakKeys || [k]);
  const l = await login("/dash?x=1");
  const deps = fakeDeps(member, owner);
  const qs = `?code=abc&state=${encodeURIComponent(state === undefined ? l.state : state)}`;
  const res = await authRoute(get("/auth/callback" + qs, cookie === undefined ? l.cookie : cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, deps);
  return { res, deps, calls };
}
const noSession = (res) => assert.equal(cookieNamed(res, SESSION_COOKIE), undefined);

test("[C-D1] login redirects to Google with scope openid email, same-host redirect_uri and a flagged state cookie", async () => {
  _resetGoogleForTests();
  const { res, loc } = await login("/dash");
  assert.equal(res.status, 302);
  assert.equal(loc.origin + loc.pathname, GOOGLE.AUTH_URL);
  assert.equal(loc.searchParams.get("scope"), "openid email");
  assert.ok(loc.search.includes("scope=openid%20email"));
  assert.equal(loc.searchParams.get("client_id"), CID);
  assert.equal(loc.searchParams.get("redirect_uri"), BASE + "/auth/callback");
  assert.equal(loc.searchParams.get("response_type"), "code");
  const c = cookieNamed(res, STATE_COOKIE);
  for (const f of ["Path=/", "HttpOnly", "Secure", "SameSite=Lax", "Max-Age=600"]) assert.ok(c.includes(f), f);
  assert.ok(!/Domain/i.test(c));
  assert.equal(res.headers.get("cache-control"), "no-store");
});

test("[C-D1] good callback → 302 to r, session cookie flags, readSession round-trip, state cookie cleared, audited", async (t) => {
  const { res, deps } = await callback(t);
  assert.equal(res.status, 302);
  assert.equal(res.headers.get("location"), "/dash?x=1");
  const c = cookieNamed(res, SESSION_COOKIE);
  for (const f of ["Path=/", "HttpOnly", "Secure", "SameSite=Lax", "Max-Age=43200"]) assert.ok(c.includes(f), f);
  assert.ok(!/Domain/i.test(c));
  assert.match(cookieNamed(res, STATE_COOKIE), /Max-Age=0/);
  assert.deepEqual(deps.audits.map((a) => [a.actor, a.tenant_id, a.action, a.detail]), [[EMAIL, "alpha", "login", "partner_viewer"]]);
  const val = c.split(";")[0].split("=").slice(1).join("=");
  const s = await readSession(get("/x", `${SESSION_COOKIE}=${val}`), ENV, new URL(BASE + "/x"));
  assert.deepEqual(s, { email: EMAIL, tenant: "alpha" });
});

test("[C-D1] token exchange posts the form fields; a failed exchange → 503 with no session", async (t) => {
  const { res, calls } = await callback(t);
  assert.equal(res.status, 302);
  const post = calls.find((c) => c.url === GOOGLE.TOKEN_URL);
  assert.equal(post.init.method, "POST");
  const f = new URLSearchParams(post.init.body);
  assert.deepEqual([f.get("code"), f.get("client_id"), f.get("client_secret"), f.get("redirect_uri"), f.get("grant_type")],
    ["abc", CID, "sec-test", BASE + "/auth/callback", "authorization_code"]);
  _resetGoogleForTests();
  mockGoogle(t, null, [], { tokenStatus: 400 });
  const l = await login();
  const qs = `?code=abc&state=${encodeURIComponent(l.state)}`;
  const bad = await authRoute(get("/auth/callback" + qs, l.cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, fakeDeps());
  assert.equal(bad.status, 503);
  noSession(bad);
});

test("[C-D1] id_token checks: wrong aud, wrong azp, wrong iss, expired, iat in the future are rejected", async (t) => {
  for (const over of [{ aud: "other" }, { aud: ["other"] }, { azp: "other" }, { iss: "https://evil.example.test" }, { exp: now() - 3600 }, { iat: now() + 3600 }]) {
    const { res, deps } = await callback(t, { over });
    assert.equal(res.status, 403, JSON.stringify(over));
    noSession(res);
    assert.equal(deps.audits.length, 0);
  }
  const ok = await callback(t, { over: { aud: ["x", CID], iss: "accounts.google.com" } });   // array aud + bare iss are fine
  assert.equal(ok.res.status, 302);
});

test("[C-D1] email_verified false or absent is rejected", async (t) => {
  for (const over of [{ email_verified: false }, { email_verified: undefined }, { email_verified: "true" }]) {
    const { res } = await callback(t, { over });
    assert.equal(res.status, 403);
    noSession(res);
  }
});

test("[C-D1] alg HS256 / none / unknown kid / bad signature / crit are rejected", async (t) => {
  const key = await makeKey("g1");
  const other = await makeKey("g1");   // same kid, different key → signature must fail
  const tokens = [
    await signHs256("secret", idClaims()),
    unsignedJwt(idClaims(), {}, ""),
    await signJwt(await makeKey("unknown-kid"), idClaims()),
    await signJwt(other, idClaims()),
    await signJwt(key, idClaims(), { crit: ["x"] }),
    "not-a-jwt",
  ];
  for (const token of tokens) {
    const { res } = await callback(t, { key, token });
    assert.equal(res.status, 403);
    noSession(res);
  }
});

test("[C-D1] tampered state, missing or mismatched nonce cookie are rejected", async (t) => {
  const l = await login("/dash");
  const [q, s] = l.state.split(".");
  const evil = b64url(JSON.stringify({ v: 1, n: l.nonce, r: "/evil", x: now() + 600 }));
  for (const [state, cookie] of [
    [evil + "." + s, l.cookie], [q + "." + s.slice(0, -2) + "AA", l.cookie], ["garbage", l.cookie],
    [l.state, null], [l.state, `${STATE_COOKIE}=${b64url("other-nonce-value")}`], [l.state, `${STATE_COOKIE}=`],
  ]) {
    const { res } = await callback(t, { state, cookie: cookie === null ? "" : cookie });
    assert.equal(res.status, 403);
    noSession(res);
  }
  const { res } = await callback(t, { state: "" });
  assert.equal(res.status, 403);
});

test("[C-D1] a validly signed state is rejected once older than 10 minutes", async (t) => {
  _resetGoogleForTests();
  const l = await login();
  const real = Date.now();
  t.mock.method(Date, "now", () => real + 601_000);
  const qs = `?code=abc&state=${encodeURIComponent(l.state)}`;
  const res = await authRoute(get("/auth/callback" + qs, l.cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, fakeDeps());
  assert.equal(res.status, 403);
});

test("[C-D1] callback ?error= → 403", async () => {
  _resetGoogleForTests();
  const l = await login();
  const qs = `?error=access_denied&state=${encodeURIComponent(l.state)}`;
  const res = await authRoute(get("/auth/callback" + qs, l.cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, fakeDeps());
  assert.equal(res.status, 403);
  noSession(res);
});

test("[C-D1] member null, disabled, role owner are denied and audited without the reason in the page", async (t) => {
  const cases = [[null, "not_member"], [{ role: "partner_viewer", disabled: 1 }, "disabled"],
    [{ role: "staff", disabled: 1 }, "disabled"], [{ role: "owner", disabled: 0 }, "role"]];
  for (const [member, why] of cases) {
    const { res, deps } = await callback(t, { member });
    assert.equal(res.status, 403);
    noSession(res);
    assert.deepEqual(deps.audits.map((a) => [a.action, a.detail, a.actor, a.tenant_id]), [["login_denied", why, EMAIL, "alpha"]]);
    const body = await res.text();
    assert.ok(!body.includes(why), why);   // C-P3: the reason stays out; the account used is shown
    assert.match(body, /ko access nahi hai — owner se baat karo/);
    assert.ok(body.includes(`<b>${EMAIL}</b>`) && body.includes('href="/auth/login"'));
  }
  const admin = await callback(t, { member: { role: "partner_admin", disabled: 0 } });
  assert.equal(admin.res.status, 302);
});

test("[C-O2] the owner signs in on a partner host with no member row (audited as owner); Google's checks still apply", async (t) => {
  const { res, deps } = await callback(t, { member: null, owner: true });
  assert.equal(res.status, 302);
  assert.ok(cookieNamed(res, SESSION_COOKIE));
  assert.deepEqual(deps.asked, [], "no member lookup for the owner");
  assert.deepEqual(deps.audits.map((a) => [a.actor, a.tenant_id, a.action, a.detail]), [[EMAIL, "alpha", "login", "owner"]]);
  for (const over of [{ email_verified: false }, { aud: "other-client" }, { exp: now() - 3600 }]) {
    const bad = await callback(t, { member: null, owner: true, over });
    assert.equal(bad.res.status, 403, JSON.stringify(over));
    noSession(bad.res);
  }
  const no = await callback(t, { member: null, owner: false });
  assert.equal(no.res.status, 403, "not the owner and no row: still refused");
  noSession(no.res);
});

test("[C-D6] staff assigned to this tenant (member) sign in; the login is audited with their role", async (t) => {
  const staff = await callback(t, { member: { role: "staff", disabled: 0 } });
  assert.equal(staff.res.status, 302);
  assert.deepEqual(staff.deps.audits.map((a) => [a.action, a.detail, a.tenant_id]), [["login", "staff", "alpha"]]);
});

test("[C-D1] session is host-bound; tampered or expired sessions read as null", async () => {
  _resetGoogleForTests();
  const v = await signSession(ENV, { email: EMAIL, host: "alpha.example.test", tenant: "alpha", exp: now() + 100 });
  const read = (value, host = "alpha.example.test", env = ENV) =>
    readSession(get("/", `${SESSION_COOKIE}=${value}`), env, new URL(`https://${host}/`));
  assert.deepEqual(await read(v), { email: EMAIL, tenant: "alpha" });
  assert.equal(await read(v, "beta.example.test"), null);
  const [p, s] = v.split(".");
  assert.equal(await read(p + "." + s.slice(0, -2) + (s.endsWith("AA") ? "BB" : "AA")), null);
  const p2 = b64url(JSON.stringify({ v: 1, e: "other@example.test", h: "alpha.example.test", t: "alpha", x: now() + 100 }));
  assert.equal(await read(p2 + "." + s), null);
  assert.equal(await read(await signSession(ENV, { email: EMAIL, host: "alpha.example.test", tenant: "alpha", exp: now() - 1 })), null);
  assert.equal(await read(v, "alpha.example.test", { ...ENV, SESSION_KEY: "z".repeat(32) }), null);
  assert.equal(await read(v, "alpha.example.test", { ...ENV, SESSION_KEY: "short" }), null);
  assert.equal(await readSession(get("/"), ENV, new URL(BASE + "/")), null);
});

test("[C-D1] open-redirect r values fall back to /", async () => {
  for (const r of ["//evil.example.test", "https://evil.example.test", "/auth/login", "/a\\b", "/a b", "x", "/" + "a".repeat(600)]) {
    _resetGoogleForTests();
    const l = await login(r);
    const q = JSON.parse(atob(l.state.split(".")[0].replace(/-/g, "+").replace(/_/g, "/")));
    assert.equal(q.r, "/", r);
  }
});

test("[C-D1] logout clears the cookie; routes: unknown 404, non-GET 405, missing config 500", async () => {
  const out = await authRoute(get("/auth/logout"), ENV, new URL(BASE + "/auth/logout"), SITE, fakeDeps());
  assert.equal(out.status, 200);
  assert.match(cookieNamed(out, SESSION_COOKIE), /Max-Age=0/);
  assert.match(await out.text(), /href="\/auth\/login"/);
  assert.equal((await authRoute(get("/auth/nope"), ENV, new URL(BASE + "/auth/nope"), SITE, fakeDeps())).status, 404);
  const post = await authRoute(new Request(BASE + "/auth/login", { method: "POST" }), ENV, new URL(BASE + "/auth/login"), SITE, fakeDeps());
  assert.equal(post.status, 405);
  assert.equal(post.headers.get("allow"), "GET");
  for (const env of [{ ...ENV, GOOGLE_SIGNIN_CLIENT_ID: "" }, { ...ENV, GOOGLE_SIGNIN_CLIENT_SECRET: undefined }, { ...ENV, SESSION_KEY: "k".repeat(31) }]) {
    assert.equal((await authRoute(get("/auth/login"), env, new URL(BASE + "/auth/login"), SITE, fakeDeps())).status, 500);
  }
});

test("[C-D1] JWKS: one fetch is reused, an unknown kid does not force a refetch inside 30 s, an outage → 503", async (t) => {
  const key = await makeKey("g1");
  const a = await callback(t, { key });
  assert.equal(a.calls.filter((c) => c.url === GOOGLE.JWKS_URL).length, 1);
  const bad = await callback(t, { key, token: await signJwt(await makeKey("zz"), idClaims()) });
  assert.equal(bad.res.status, 403);
  assert.equal(bad.calls.filter((c) => c.url === GOOGLE.JWKS_URL).length, 1);
  _resetGoogleForTests();
  t.mock.method(globalThis, "fetch", async (url) => {
    if (String(url) === GOOGLE.TOKEN_URL) return new Response(JSON.stringify({ id_token: await signJwt(key, idClaims()) }));
    throw new Error("down");
  });
  const l = await login();
  const qs = `?code=abc&state=${encodeURIComponent(l.state)}`;
  const res = await authRoute(get("/auth/callback" + qs, l.cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, fakeDeps());
  assert.equal(res.status, 503);
  noSession(res);
});

test("[C-D1] no console output contains the email", async (t) => {
  const logged = [];
  for (const m of ["log", "error", "warn", "info"]) t.mock.method(console, m, (...a) => void logged.push(a.join(" ")));
  await callback(t);
  await callback(t, { member: null });
  await callback(t, { over: { email_verified: false } });
  _resetGoogleForTests();
  const boom = { member: async () => { throw new Error(EMAIL); }, audit: async () => {} };
  mockGoogle(t, await signJwt(await makeKey("g1"), idClaims()), []);
  const res = await authRoute(get("/auth/callback"), ENV, new URL(BASE + "/auth/callback"), SITE, boom);
  assert.ok(res.status >= 400);
  assert.ok(!logged.join("\n").includes("example.test"), logged.join("|"));
});

// C-P3: a sign-in that broke before Google told us the email says "Login poora nahi hua" with a reason code and a login
// link, logs only "login_failed <code>", never says "Access nahi hai", writes nothing to D1 and sets no session.
const failedPage = async (res, why, status = 403) => {
  assert.equal(res.status, status, why);
  noSession(res);
  const body = await res.text();
  assert.match(body, /Login poora nahi hua — dobara try karein/, why);
  assert.ok(body.includes(`(${why})</small>`), why + " → " + body);
  assert.ok(body.includes('href="/auth/login"') && !/access nahi hai/i.test(body), why);
  return body;
};
const logLines = (t) => {
  const lines = [];
  t.mock.method(console, "log", (...a) => void lines.push(a.join(" ")));
  return lines;
};

test("[C-P3] each early failure names its own reason, logs only the code, no D1 row, no token exchange", async (t) => {
  _resetGoogleForTests();
  const fetched = [];
  t.mock.method(globalThis, "fetch", async (u) => { fetched.push(String(u)); throw new Error("unexpected fetch"); });
  const logs = logLines(t);
  const run = async (qs, cookie) => {
    const deps = fakeDeps();
    const res = await authRoute(get("/auth/callback" + qs, cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, deps);
    return { res, deps };
  };
  const l = await login("/dash");
  const st = encodeURIComponent(l.state);
  const other = await authRoute(get("/auth/login"), ENV, new URL("https://beta.example.test/auth/login"), SITE, fakeDeps());
  const stBeta = encodeURIComponent(new URL(other.headers.get("location")).searchParams.get("state"));
  const cases = [
    [`?error=access_denied&state=${st}`, l.cookie, "google:access_denied"],
    [`?error=org_internal&state=${st}`, l.cookie, "google:org_internal"],
    [`?error=%3Cscript%3Ealert(1)%3C%2Fscript%3E&state=${st}`, l.cookie, "google:other"],
    [`?error=account_blocked_call_owner&state=${st}`, l.cookie, "google:other"],
    [`?error=&state=${st}`, l.cookie, "google:other"],
    [`?code=abc&state=garbage`, l.cookie, "state"],
    [`?code=abc`, l.cookie, "state"],
    [`?code=abc&state=${stBeta}`, l.cookie, "host"],
    [`?code=abc&state=${st}`, undefined, "cookie"],
    [`?code=abc&state=${st}`, `${STATE_COOKIE}=${b64url("other-nonce-value")}`, "nonce"],
    [`?state=${st}`, l.cookie, "code"],
  ];
  for (const [qs, cookie, why] of cases) {
    const { res, deps } = await run(qs, cookie);
    const body = await failedPage(res, why);
    assert.equal(deps.audits.length, 0, why);
    assert.ok(!body.includes("<script") && !body.includes("account_blocked"), why);
    assert.equal(logs.at(-1), "login_failed " + why);
  }
  assert.match(await (await run(`?error=access_denied&state=${st}`, l.cookie)).res.text(), /Cancel/);
  const real = Date.now();
  t.mock.method(Date, "now", () => real + 601_000);
  const exp = await run(`?code=abc&state=${st}`, l.cookie);
  await failedPage(exp.res, "expired");
  assert.equal(exp.deps.audits.length, 0);
  assert.equal(fetched.length, 0);
  assert.ok(logs.every((x) => /^login_failed [a-z_:]+$/.test(x)), logs.join(" | "));
});

test("[C-P3] token step: Google refuses the code / no id_token / unreachable → 503 with reason + link; bad id_token → 403 token", async (t) => {
  const logs = logLines(t);
  for (const [status, why] of [[400, "token_http_400"], [401, "token_http_401"]]) {
    _resetGoogleForTests();
    mockGoogle(t, null, [], { tokenStatus: status });
    const l = await login();
    const qs = `?code=abc&state=${encodeURIComponent(l.state)}`;
    const deps = fakeDeps();
    await failedPage(await authRoute(get("/auth/callback" + qs, l.cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, deps), why, 503);
    assert.equal(deps.audits.length, 0);
  }
  const empty = await callback(t, { token: "" });
  await failedPage(empty.res, "token_empty", 503);
  _resetGoogleForTests();
  t.mock.method(globalThis, "fetch", async () => { throw new Error("network down"); });
  const l = await login();
  const qs = `?code=abc&state=${encodeURIComponent(l.state)}`;
  await failedPage(await authRoute(get("/auth/callback" + qs, l.cookie), ENV, new URL(BASE + "/auth/callback" + qs), SITE, fakeDeps()), "token_net", 503);
  _resetGoogleForTests();
  const k = await makeKey("g1");
  const good = await signJwt(k, idClaims());
  t.mock.method(globalThis, "fetch", async (u) => {   // Google's keys unreachable: try later, not a bad token
    if (String(u) === GOOGLE.TOKEN_URL) return new Response(JSON.stringify({ id_token: good }), { status: 200 });
    throw new Error("keys down");
  });
  const l2 = await login();
  const qs2 = `?code=abc&state=${encodeURIComponent(l2.state)}`;
  const kb = await failedPage(await authRoute(get("/auth/callback" + qs2, l2.cookie), ENV, new URL(BASE + "/auth/callback" + qs2), SITE, fakeDeps()), "keys_net", 503);
  assert.match(kb, /thodi der baad/);
  _resetGoogleForTests();
  mockGoogle(t, null, [], { tokenStatus: 502 });
  const l3 = await login();
  const qs3 = `?code=abc&state=${encodeURIComponent(l3.state)}`;
  assert.match(await failedPage(await authRoute(get("/auth/callback" + qs3, l3.cookie), ENV, new URL(BASE + "/auth/callback" + qs3), SITE, fakeDeps()), "token_http_502", 503), /thodi der baad/);
  const bad = await callback(t, { over: { aud: "other" } });
  await failedPage(bad.res, "token");
  assert.equal(bad.deps.audits.length, 0);
  assert.deepEqual(logs, ["login_failed token_http_400", "login_failed token_http_401", "login_failed token_empty",
    "login_failed token_net", "login_failed keys_net", "login_failed token_http_502", "login_failed token"]);
});

test("[C-P3] a non-member sees the escaped account email and a login link, the reason stays hidden, audit as before", async (t) => {
  const odd = "x<b>y'z@example.test";
  const { res, deps } = await callback(t, { member: null, over: { email: odd } });
  assert.equal(res.status, 403);
  const body = await res.text();
  assert.ok(body.includes("x&lt;b&gt;y&#39;z@example.test") && !body.includes("<b>y"), body);
  assert.ok(body.includes("ko access nahi hai — owner se baat karo") && body.includes('href="/auth/login"'));
  assert.ok(!body.includes("not_member") && !body.includes("Login poora nahi hua"));
  assert.deepEqual(deps.audits.map((a) => [a.action, a.detail, a.actor]), [["login_denied", "not_member", odd]]);
});
