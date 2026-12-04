// Google id_token checks of Connect (google.js connectIdentity, D17e) + the HMAC-signed values. D19: Google is no sign-in
// any more (partner hosts sign in with Cloudflare Access, tenant.test.js / d19.test.js), so only the Connect identity is
// checked here. fetch is mocked; synthetic keys and example.test emails only. node --test
import test from "node:test";
import assert from "node:assert/strict";
import { GOOGLE, connectIdentity, sign, openSigned, b64url, _resetGoogleForTests } from "../src/google.js";
import { makeKey, jwksOf, signJwt, signHs256, unsignedJwt } from "./jwt.js";

const CID = "cid-test.example.test";
const SUB = "200000000000000000001";
const ENV = { GOOGLE_SIGNIN_CLIENT_ID: CID, SESSION_KEY: "k".repeat(32) };
const now = () => Math.floor(Date.now() / 1000);

const idClaims = (over = {}) => {
  const c = { iss: "https://accounts.google.com", aud: CID, azp: CID, sub: SUB, email: "Partner@Example.test", email_verified: true,
    iat: now(), exp: now() + 3600, ...over };
  for (const k of Object.keys(c)) if (c[k] === undefined) delete c[k];
  return c;
};

/** Google's JWKS answers `keys` (a function = unreachable); every fetched URL is kept. */
function mockJwks(t, keys) {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    calls.push(String(url));
    if (String(url) !== GOOGLE.JWKS_URL || typeof keys === "function") throw new Error("down");
    return Response.json(jwksOf(...keys));
  });
  return calls;
}
/** connectIdentity on a fresh isolate (no cached Google keys). */
const check = async (t, token, keys) => {
  _resetGoogleForTests();
  mockJwks(t, keys);
  return connectIdentity(token, ENV);
};

test("[C-P9] a good Google id_token → its sub and the email (lower-cased), nothing else", async (t) => {
  const key = await makeKey("g1");
  assert.deepEqual(await check(t, await signJwt(key, idClaims()), [key]), { sub: SUB, email: "partner@example.test" });
  // an array aud and the bare issuer are Google's too
  assert.deepEqual(await check(t, await signJwt(key, idClaims({ aud: ["x", CID], iss: "accounts.google.com" })), [key]), { sub: SUB, email: "partner@example.test" });
});

test("[C-P9] id_token checks: wrong aud / azp / iss, expired, iat in the future, email not verified, a bad email or sub → null", async (t) => {
  const key = await makeKey("g1");
  for (const over of [{ aud: "other" }, { aud: ["other"] }, { azp: "other" }, { iss: "https://evil.example.test" }, { exp: now() - 3600 },
    { exp: undefined }, { iat: now() + 3600 }, { iat: undefined }, { email_verified: false }, { email_verified: undefined },
    { email_verified: "true" }, { email: "no-at-sign" }, { email: undefined }, { sub: undefined }, { sub: "has space" }, { sub: "x".repeat(256) }]) {
    assert.equal(await check(t, await signJwt(key, idClaims(over)), [key]), null, JSON.stringify(over));
  }
});

test("[C-P9] alg HS256 / none / unknown kid / bad signature / crit / not a JWT → null", async (t) => {
  const key = await makeKey("g1");
  const other = await makeKey("g1");   // same kid, another key → the signature fails
  const tokens = [await signHs256("secret", idClaims()), unsignedJwt(idClaims(), {}, ""), await signJwt(await makeKey("unknown-kid"), idClaims()),
    await signJwt(other, idClaims()), await signJwt(key, idClaims(), { crit: ["x"] }), "not-a-jwt", "", null, "a.b.c", "x".repeat(20000)];
  for (const token of tokens) assert.equal(await check(t, token, [key]), null, String(token).slice(0, 40));
});

test("[C-P9] Google's keys: one fetch is reused, an unknown kid does not force a refetch inside 30 s, unreachable → null", async (t) => {
  const key = await makeKey("g1");
  _resetGoogleForTests();
  const calls = mockJwks(t, [key]);
  assert.ok(await connectIdentity(await signJwt(key, idClaims()), ENV));
  assert.ok(await connectIdentity(await signJwt(key, idClaims()), ENV));
  assert.equal(await connectIdentity(await signJwt(await makeKey("zz"), idClaims()), ENV), null);
  assert.deepEqual(calls, [GOOGLE.JWKS_URL], "one fetch for all three");
  assert.equal(await check(t, await signJwt(key, idClaims()), () => {}), null);
});

test("[C-P9] console output never holds the email, the sub or a piece of the token: a fixed check name only", async (t) => {
  const logged = [];
  for (const m of ["log", "error", "warn", "info"]) t.mock.method(console, m, (...a) => void logged.push(a.join(" ")));
  const key = await makeKey("g1");
  await check(t, await signJwt(key, idClaims({ aud: "other" })), [key]);
  await check(t, await signJwt(key, idClaims({ email_verified: false })), [key]);
  await check(t, await signJwt(key, idClaims()), () => {});
  assert.deepEqual(logged, ["connect: idtoken aud", "connect: idtoken unverified", "connect: idtoken jwks"]);
});

test("signed values open only with the same key and label; a tampered, foreign or odd value → null", async () => {
  _resetGoogleForTests();
  const q = b64url(JSON.stringify({ v: 1, x: 5 }));
  const v = q + "." + (await sign(ENV, "cn1", q));
  assert.deepEqual(await openSigned(ENV, "cn1", v), { v: 1, x: 5 });
  assert.equal(await openSigned(ENV, "rk1", v), null, "another label");
  assert.equal(await openSigned({ SESSION_KEY: "j".repeat(32) }, "cn1", v), null, "another key");
  assert.equal(await openSigned(ENV, "cn1", q + "." + (await sign(ENV, "cn1", q + "x"))), null, "another payload's mac");
  for (const bad of [null, "", "x", q, v + ".x", "x".repeat(3000)]) assert.equal(await openSigned(ENV, "cn1", bad), null, String(bad).slice(0, 20));
  const q2 = b64url(JSON.stringify({ v: 2 }));
  assert.equal(await openSigned(ENV, "cn1", q2 + "." + (await sign(ENV, "cn1", q2))), null, "only version 1");
});
