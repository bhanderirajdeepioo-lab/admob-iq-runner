// D33 (owner, 16 Dec 2026: "ye sab ak hi connect dabane se ho jaye"): ONE Google Allow serves helsy and Darpan
// (admanager), which use the same OAuth web client, so one refresh token works on both. Darpan sits behind Cloudflare Access
// (no server can call it), so Darpan makes every call: POST /api/runner/link (owner host, under the runner's Access Bypass),
// op put (Darpan's Connect: its token joins the owner line of that Gmail in the root company, or in the company `tenant`
// names, waiting for its "Haan"; D35, owner 17 Dec: with confirm: true — the owner's own Connect in Darpan — confirmed at once, as
// helsy's "Haan, jodo" would, a line of it already waiting too), del (Darpan's Disconnect: that company's owner lines of it go; never a partner-made line,
// never a revoke at Google) or pull (D34, owner 16 Dec: "all company ka ayega darpan pe bhi": every company and every line of
// every Gmail, both sides, with its state; a token for each Gmail Darpan lacks, from its first confirmed live line, the root
// owner line first; + the Gmails gone or only waiting). Proof: HMAC-SHA256 over "hdl1|ts|body"
// with the Worker Secret DARPAN_LINK_KEY (≥ 32 chars, also in Darpan's secrets.json; unset → this route is 404 and the
// Connect is as before), a strictly rising ts (rv_meta 'link_ts') within 5 min. A token travels only in a body, sealed
// (AES-256-GCM, key HKDF(link key, "hdl-seal-v1"), AAD "hdl1|<gmail>"). Nothing here logs a token, email or body.
//
// connect.js, index.js and this file import each other: everything is used at call time.

import { ApiError, b64urlBytes } from "./auth.js";
import { b64url } from "./google.js";
import { buildAccounts, dbReady, isLocked, tenantBases } from "./tenant.js";
import { configOk, importLine, openToken, rootOf } from "./connect.js";
import { json, readCapped } from "./index.js";
import { REG } from "./sections.js";

// the two permissions only Darpan uses (Cloud Storage reports, Play Console); the registry's own are sections.json's
export const LINK_SCOPES = ["https://www.googleapis.com/auth/devstorage.read_only", "https://www.googleapis.com/auth/androidpublisher"];
export const LINK_ACTOR = "darpan-link";
export const linkOn = (env) => typeof (env && env.DARPAN_LINK_KEY) === "string" && env.DARPAN_LINK_KEY.length >= 32;

const BODY_MAX = 262144;   // HAVE_MAX × the longest Gmail and consent time, with room
const SKEW_MS = 300000;
const HAVE_MAX = 500;
const PUT_MAX = 20;   // shortcut: at most this many tokens per pull answer; the rest come with Darpan's next pull (60 s)
const TS_RE = /^\d{13}$/;
const MAIL_RE = /^[^\s@]{1,200}@[^\s@]{1,100}$/;
const enc = new TextEncoder();
const keys = new Map();   // DARPAN_LINK_KEY value → {mac, aes}
const errType = (e) => (e && e.constructor && e.constructor.name) || typeof e;
const bad = (field) => new ApiError(400, "bad_request", { field });
const mail = (v) => (typeof v === "string" && MAIL_RE.test(v) ? v.toLowerCase() : null);
// D34: a company the owner host knows (tenantBases leaves out the reserved "all"); none named → the root, as before
// D34f: a partner-made line goes to Darpan only with Ads or GA4 (an AdMob-only one is no use there)
const DARPAN_SCOPES = [...REG.connect.ads.scopes, ...REG.connect.ga4.scopes];
const companyOf = async (cx, root, v) => {
  if (v === undefined) return root;
  if (typeof v !== "string" || !(await tenantBases(cx.env, cx.url)).some((t) => t.id === v)) throw bad("tenant");
  return v;
};

async function keysOf(env) {
  let k = keys.get(env.DARPAN_LINK_KEY);
  if (!k) {
    const raw = enc.encode(env.DARPAN_LINK_KEY);
    const base = await crypto.subtle.importKey("raw", raw, "HKDF", false, ["deriveKey"]);
    k = {
      mac: await crypto.subtle.importKey("raw", raw, { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]),
      aes: await crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: new Uint8Array(32), info: enc.encode("hdl-seal-v1") },
        base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]),
    };
    keys.set(env.DARPAN_LINK_KEY, k);
  }
  return k;
}

const aadOf = (gmail) => enc.encode("hdl1|" + gmail);

/** token → {iv, ct} (b64url; ct = ciphertext ‖ 16-byte tag), bound to its Gmail. `iv`: tests only (the known-answer vector). */
export async function seal(env, gmail, token, iv = crypto.getRandomValues(new Uint8Array(12))) {
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: aadOf(gmail), tagLength: 128 }, (await keysOf(env)).aes, enc.encode(token));
  return { iv: b64url(iv), ct: b64url(ct) };
}

/** The token, or a throw on ANY failure (other key, other Gmail, damaged). */
export async function open(env, gmail, tok) {
  const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: b64urlBytes(tok.iv), additionalData: aadOf(gmail), tagLength: 128 },
    (await keysOf(env)).aes, b64urlBytes(tok.ct));
  return new TextDecoder("utf-8", { fatal: true }).decode(pt);
}

/** The X-Link-Sig of `ts` + the raw body bytes. */
export async function signOf(env, ts, buf) {
  return b64url(await crypto.subtle.sign("HMAC", (await keysOf(env)).mac, concat(ts, buf)));
}

function concat(ts, buf) {
  const h = enc.encode("hdl1|" + ts + "|"), out = new Uint8Array(h.length + buf.length);
  out.set(h);
  out.set(buf, h.length);
  return out;
}

async function verified(env, request, buf) {
  const ts = request.headers.get("X-Link-Ts") || "";
  if (!TS_RE.test(ts) || Math.abs(Date.now() - Number(ts)) > SKEW_MS) throw new ApiError(401, "unauthorized");
  const sig = b64urlBytes(request.headers.get("X-Link-Sig") || "");   // bad base64 → 401
  if (!(await crypto.subtle.verify("HMAC", (await keysOf(env)).mac, sig, concat(ts, buf)))) throw new ApiError(401, "unauthorized");
  return ts;
}

async function put(cx, root, b) {
  const gmail = mail(b.email);
  if (!gmail) throw bad("email");
  const tok = b.tok && typeof b.tok === "object" && typeof b.tok.iv === "string" && typeof b.tok.ct === "string" ? b.tok : null;
  if (!tok) throw bad("tok");
  let rt;
  try {
    rt = await open(cx.env, gmail, tok);
  } catch {
    throw bad("tok");
  }
  // D35: confirm (only the owner's own Connect in Darpan sends it; the body is signed) = that line's "Haan" too
  return { ok: true, ...(await importLine(cx, await companyOf(cx, root, b.tenant), gmail, rt, b.confirm === true)) };
}

async function del(cx, root, b) {
  const gmail = mail(b.email);
  if (!gmail) throw bad("email");
  const t = await companyOf(cx, root, b.tenant);
  const cond = "FROM connections WHERE tenant_id = ? AND owner_made = 1 AND google_email = ?";
  // one transaction: an audit row per line it removes (a waiting one too); no call to Google (a revoke would end every token)
  const r = await cx.db.batch([
    cx.db.prepare(`INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?, ?, tenant_id, 'disconnect', json_object('row', id, 'by', 'darpan') ${cond}`)
      .bind(new Date().toISOString(), LINK_ACTOR, t, gmail),
    cx.db.prepare(`DELETE ${cond}`).bind(t, gmail),
  ]);
  return { ok: true, deleted: r[1].meta.changes };
}

async function pull(cx, root, b) {
  const have = b.have;
  if (!have || typeof have !== "object" || Array.isArray(have) || Object.keys(have).length > HAVE_MAX
    || Object.entries(have).some(([g, at]) => mail(g) !== g || typeof at !== "string" || at.length > 64)) throw bad("have");
  const bases = await tenantBases(cx.env, cx.url), known = new Set(bases.map((t) => t.id));
  const rows = (await cx.db.prepare("SELECT id, tenant_id, owner_made, enc_token, iv, google_email, consent_at, pending, disconnected, granted "
    + "FROM connections WHERE google_email IS NOT NULL ORDER BY (tenant_id = ? AND owner_made = 1) DESC, created_at, id").bind(root).all()).results
    .filter((r) => known.has(r.tenant_id) && mail(r.google_email) === r.google_email);   // a reserved tenant or an odd stored Gmail (it would break Darpan's next have) never goes
  const out = [], done = new Set(), lines = {};
  for (const r of rows) {
    const g = r.google_email;
    (lines[g] ||= []).push({ tenant: r.tenant_id, owner_made: !!r.owner_made, state: r.pending ? "wait" : r.disconnected ? "off" : "live" });
    if (r.pending || r.disconnected || done.has(g) || out.length >= PUT_MAX) continue;
    if (!r.owner_made && !DARPAN_SCOPES.some((s) => String(r.granted || "").split(" ").includes(s))) continue;   // listed in lines, no token
    // the first live confirmed line of a Gmail that opens, the root owner line first (one per Google account and side, D17)
    if (Object.hasOwn(have, g) && have[g] === r.consent_at) { done.add(g); continue; }
    try {
      out.push({ email: g, at: r.consent_at, tok: await seal(cx.env, g, await openToken(cx.env, `cn1|${r.tenant_id}|${r.id}`, r.enc_token, r.iv)) });
      done.add(g);
    } catch (e) {
      console.error("link: open", errType(e));   // that line needs a Reconnect on helsy; the rest still go
    }
  }
  const companies = await Promise.all(bases.map(async (t) => ({ id: t.id, name: t.name, base: t.base,
    locked: t.base !== "" && isLocked(await buildAccounts(cx.env, cx.url, t.base), t.accounts) })));
  return { ok: true, root, companies, lines, put: out,
    gone: Object.keys(have).filter((g) => !Object.hasOwn(lines, g)).sort(),
    // only waiting: Darpan forgets its have, so the token comes again after the Haan (a Gmail live elsewhere is not listed)
    wait: Object.keys(lines).filter((g) => lines[g].some((l) => l.state === "wait") && !lines[g].some((l) => l.state === "live")).sort() };
}

const OPS = { put, del, pull };

/** POST /api/runner/link — Darpan only (HMAC); runner.js routes it here without GitHub OIDC. */
export async function linkApi({ request, env, url }) {
  if (!linkOn(env)) throw new ApiError(404, "not_found");   // before any D1 or other env read
  if ((request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase() !== "application/json") throw new ApiError(415, "unsupported_media_type");
  const buf = await readCapped(request, BODY_MAX);
  if (buf === null) throw new ApiError(413, "payload_too_large");
  const ts = await verified(env, request, buf);
  if (!configOk(env)) throw new ApiError(500, "misconfigured");   // told only to a caller who proved the key
  let b;
  try {
    b = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buf));
  } catch {
    b = null;
  }
  if (!b || typeof b !== "object" || Array.isArray(b)) throw bad("body");
  if (b.client !== env.GOOGLE_SIGNIN_CLIENT_ID) throw new ApiError(409, "other_client");   // another OAuth client's token works nowhere here
  if (typeof b.op !== "string" || !Object.hasOwn(OPS, b.op)) throw bad("op");
  const db = await dbReady(env);
  // replay: every accepted call's ts is above the last one (Darpan sends one call at a time)
  const w = await db.prepare("INSERT INTO rv_meta (k, v) VALUES ('link_ts', ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v "
    + "WHERE CAST(rv_meta.v AS INTEGER) < CAST(excluded.v AS INTEGER)").bind(ts).run();
  if (!w.meta.changes) throw new ApiError(409, "replay");
  const cx = { env, db, url, who: { email: LINK_ACTOR } };
  const root = await rootOf(cx);
  if (!root) throw new ApiError(503, "root_unavailable");
  return json(200, await OPS[b.op](cx, root, b));
}
