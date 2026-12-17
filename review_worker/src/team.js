// D35 (T1) + D35b: the team login on the owner host. A team person (D1 tm_people: never a users row) signs in at /team/ with a
// login ID + password the owner's 👥 Team page made (D35b, 17 Dec: the owner's own employee-login rules, teamauth.js): a
// session cookie whose token D1 keeps only as a hash, tries counted and locked, and an office network lock (the owner's
// office-only rule). /team… is open at the edge (one Cloudflare Access bypass app for this path, R1b): this file is its only gate. A person
// gets ONLY /team/ (the page code), the First open team files (site/team/, built money- and company-free) of their own tm_access
// rows and GET /team/api/me; anything else under /team/ is 404, without a login 401 (the page: the login form, no app code).
// The rest of the owner host stays behind Access as before; /api/team/admin/* is the owner's (Access JWT + ADMIN_EMAILS).
// tm_people and tm_sessions are read fresh on every request (no cache): a removal or a new password works on the next request.
// Partner hosts never get here (sections.json: team/ and /api/team/ are owner-only there → 404; index.js: never legacy). Nothing
// here logs a login ID, a name, a key, a password or a network.

import { ApiError, verifyAccess, isAdmin } from "./auth.js";
import { REG } from "./sections.js";
import { dbReady, auditStmt, assetHeaders, esc } from "./tenant.js";
import { json, readJsonBody, normNote, readMaybeGzipJson } from "./index.js";   // used at call time only (index.js imports this file)
import { normId, newPassword, hashPassword, checkPassword, newToken, TOKEN_RE, sha256hex, cookieOf, netOf, takeTry } from "./teamauth.js";

const FO = "firstopen";                         // the First open feature: its team/fo_<K>.json.gz files feed `me` and the composed file
const KEY_RE = /^[0-9a-f]{12}$/;
const FILE_RE = /^[0-9a-f]{12}\.json\.gz$/;     // after a registry prefix: firstopen_cc_<K>.json.gz
const RAW_RE = /^\/team\/[A-Za-z0-9._-]*$/;     // the raw path: no %, no "//", no other character ("..": refused too)
const CODE = new Set(["manifest.webmanifest", "robots.txt", "icon-180.png", "icon-192.png", "icon-512.png"]);   // S7: the root copies
const NO_STORE = { "Cache-Control": "private, no-store" };   // S3: no team data kept on a shared device
const ADMIN_PREFIX = "/api/team/admin/";
// The login rules: a login lasts 30 days after the last visit (renewed at most once a day) and never more than 90 days after
// the password was typed; wrong tries in 15 minutes: one login ID from one network (the person's own lock), one login ID from
// anywhere (a backstop an outsider cannot reach by accident), one network for any ID
const COOKIE = "__Host-tm";
const SESSION_MS = 30 * 864e5, SESSION_MAX_MS = 90 * 864e5;
const PAIR_MAX = 10, ID_MAX = 100, IP_MAX = 50;
const sessionCookie = (tok, secs) => `${COOKIE}=${tok}; Path=/; Max-Age=${secs || SESSION_MS / 1000}; HttpOnly; Secure; SameSite=Lax`;
const clearCookie = () => `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax`;
const OFFICE_MSG = "Team page sirf office network (office Wi-Fi) pe khulta hai. Office me hain to office Wi-Fi se judein aur dobara try karein; phir bhi na khule to admin se baat karein.";

const no = (field, msg) => new ApiError(400, "bad_request", { field, msg });
const cmp = (x, y) => (x < y ? -1 : x > y ? 1 : 0);
const str = (v) => (typeof v === "string" && v ? v : null);
const moved = (status, to) => new Response(null, { status, headers: { Location: to, "Cache-Control": "no-store" } });
/** An audit row only when the statement before it in the batch changed a row (a no-op write logs nothing). */
const auditIf = (db, now, actor, action, detail) => db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,NULL,?,? WHERE changes() = 1")
  .bind(now, actor, action, JSON.stringify(detail));

// ── the pages /team/ answers without a login (simple pages: no app code, no outside file) ───────────────────────

const PAGE_CSS = "body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;background:#0b1220;color:#e5e9f0;margin:0;min-height:100vh;"
  + "display:grid;place-items:center;padding:16px;box-sizing:border-box}main{background:#121a2b;border:1px solid #243049;border-radius:16px;"
  + "padding:24px;width:100%;max-width:22rem;box-sizing:border-box;display:grid;gap:12px}h1{font-size:1.2rem;margin:0}p{margin:0;line-height:1.5}"
  + "form{display:grid;gap:12px}.sub{color:#9aa6b8}label{display:grid;gap:6px;font-size:.9rem;color:#c3ccd8}"
  // 16px: a smaller input makes the iPhone zoom the page on a tap
  + "input{font:inherit;font-size:16px;padding:10px 12px;border-radius:10px;"
  + "border:1px solid #2c3a55;background:#0b1220;color:#e5e9f0}button{font:inherit;font-weight:600;padding:11px;border-radius:10px;border:0;"
  + "background:#2f7cf6;color:#fff;cursor:pointer}button:disabled{opacity:.6}#msg{color:#ff8a8a;min-height:1.2em}small{color:#9aa6b8}";
function simplePage(status, title, body, script) {
  const nonce = newToken().slice(0, 24);
  const html = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    + `<meta name="robots" content="noindex"><title>${esc(title)}</title><style nonce="${nonce}">${PAGE_CSS}</style></head>`
    + `<body><main><h1>HELSY Reports</h1>${body}</main>${script ? `<script nonce="${nonce}">${script}</script>` : ""}</body></html>`;
  return new Response(html, { status, headers: {
    "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY", "Content-Security-Policy": `default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}'; `
      + "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'" } });
}
// the form posts JSON (this Origin, as every write); a good login opens /team/ again, now with the session
const LOGIN_JS = "(function(){var f=document.getElementById('f'),u=document.getElementById('uid'),w=document.getElementById('pw'),"
  + "b=document.getElementById('go'),m=document.getElementById('msg');f.addEventListener('submit',function(e){e.preventDefault();"
  + "m.textContent='';b.disabled=true;fetch('/team/api/login',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},"
  + "body:JSON.stringify({id:u.value,password:w.value})}).then(function(r){return r.json().catch(function(){return {};}).then(function(j){"
  + "if(r.ok){location.replace('/team/');return;}b.disabled=false;"
  + "if(r.status===429)m.textContent='Bahut galat koshish — '+(j.minutes||15)+' minute baad dobara karein';"
  + "else if(r.status===403&&j.error==='office')m.textContent=j.msg||'Team page sirf office network pe khulta hai';"
  + "else if(r.status===401)m.textContent='User id ya password galat hai'+(typeof j.left==='number'?' — '+j.left+' koshish baaki, phir 15 minute ka lock':'');"
  + "else m.textContent='Abhi login nahi ho paya — thodi der baad try karein';});},function(){b.disabled=false;"
  + "m.textContent='Internet nahi mila — dobara try karein';});});})();";
const loginHtml = () => simplePage(200, "Team login", '<p class="sub">Team login</p><form id="f" novalidate>'
  + '<label>User id<input id="uid" name="username" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" maxlength="24" required></label>'
  + '<label>Password<input id="pw" name="password" type="password" autocomplete="current-password" maxlength="200" required></label>'
  + '<button id="go" type="submit">Login</button><p id="msg" role="alert"></p></form><small>User id aur password admin se milte hain.</small>', LOGIN_JS);
const officeHtml = () => simplePage(403, "Office network only", "<p><b>Team page sirf office network pe khulta hai.</b></p>"
  + "<p>Office me hain to office Wi-Fi se judein aur page reload karein. Phir bhi na khule to admin se baat karein.</p>");

// ── the office network (the owner's office-only rule, for the team since 17 Dec 2026) ─────────────────────────────────────────
// When at least one office network is saved, a team person can log in and open /team/ only from those networks (unless the
// owner allowed them outside: office_free). With no saved network there is no lock (nobody is locked out before the owner saves
// the office). A network = netOf(): an IPv4 address or an IPv6 /64; Cloudflare sets CF-Connecting-IP itself (a browser cannot
// fake it). Fail closed: a list that cannot be read = outside.

const reqNet = (req) => netOf(req.headers.get("CF-Connecting-IP") || "local");
// the network's company as Cloudflare names it (an internet company's name), so the owner can tell Wi-Fi from a hotspot
const reqOrg = (req) => String((req.cf && req.cf.asOrganization) || "").replace(/[<>]/g, "").trim().slice(0, 80);
async function outside(db, req) {
  let nets;
  try {
    nets = new Set((await db.prepare("SELECT net FROM tm_office_net").all()).results.map((r) => r.net));
  } catch {
    console.error("team: office list");
    return true;
  }
  return nets.size > 0 && !nets.has(reqNet(req));
}
// one row per network and person for the owner's list (written at most once a minute per row); a failure is only logged
async function noteOutside(db, req, who) {
  const t = new Date().toISOString();
  try {
    await db.prepare("INSERT INTO tm_office_block (net, who, first_at, last_at, n, org) VALUES (?1, ?2, ?3, ?3, 1, ?5) "
      + "ON CONFLICT (net, who) DO UPDATE SET n = n + 1, last_at = ?3, org = ?5 WHERE last_at < ?4")
      .bind(reqNet(req), String(who || "?").slice(0, 40), t, new Date(Date.now() - 60e3).toISOString(), reqOrg(req)).run();
  } catch {
    console.error("team: office note");
  }
}

// ── who: a session cookie on /team/ (D35b), the owner's Access login on /api/team/admin/ ─────────────────────────────────

/** The person behind the session cookie (fresh D1 read; renewed at most once a day: who.setCookie), or null = no login. */
async function sessionOf(request, db) {
  const tok = cookieOf(request, COOKIE);
  if (!tok || !TOKEN_RE.test(tok)) return null;
  const h = await sha256hex(tok);
  const r = await db.prepare("SELECT s.email, s.created_at, s.expires_at, s.renewed_at, p.name, p.senior, p.money, p.disabled, p.office_free "
    + "FROM tm_sessions s JOIN tm_people p ON p.email = s.email WHERE s.token_hash = ?").bind(h).first();
  const ms = Date.now(), t = new Date(ms).toISOString(), end = r ? Date.parse(r.created_at) + SESSION_MAX_MS : 0;
  if (!r || r.disabled || r.expires_at <= t || end <= ms) return null;
  const who = { kind: "person", email: r.email, person: r };
  if (Date.parse(r.renewed_at) < ms - 864e5) {   // 30 more days, within the 90-day end
    const until = Math.min(ms + SESSION_MS, end);
    await db.prepare("UPDATE tm_sessions SET expires_at = ?, renewed_at = ? WHERE token_hash = ?").bind(new Date(until).toISOString(), t, h).run();
    who.setCookie = sessionCookie(tok, Math.round((until - ms) / 1000));
  }
  return who;
}

let CLEAN_AT = 0;
/** POST /team/api/login {id, password}: a try is taken before any check. */
async function login(request, env, url) {
  if (request.method !== "POST") throw new ApiError(405, "method_not_allowed", { allow: "POST" });
  const b = await readJsonBody(request, url, 2048);
  const db = await dbReady(env), t0 = Date.now(), t = new Date(t0).toISOString();
  if (t0 - CLEAN_AT > 60e3) {   // housekeeping at most once a minute: old sessions and old try counts
    CLEAN_AT = t0;
    await db.batch([db.prepare("DELETE FROM tm_sessions WHERE expires_at < ?").bind(t),
      db.prepare("DELETE FROM tm_fail WHERE first_at < ? AND (until IS NULL OR until < ?)").bind(new Date(t0 - 864e5).toISOString(), t)])
      .catch(() => console.error("team: cleanup"));
  }
  const net = reqNet(request);
  const ipTry = await takeTry(db, "ip:" + net, IP_MAX);
  if (!ipTry.ok) return json(429, { error: "locked", minutes: ipTry.minutes }, NO_STORE);
  const id = normId(b.id), pass = typeof b.password === "string" ? b.password : "";
  // outside the office: refused before any password check (an outside try still uses up the network's tries), unless the owner
  // allowed this login ID outside the office; then the usual checks follow
  if ((await outside(db, request)) && !(id && (await db.prepare("SELECT 1 AS x FROM tm_people WHERE email = ? AND disabled = 0 AND office_free = 1").bind(id).first()))) {
    await noteOutside(db, request, "login: " + String(b.id == null ? "" : b.id).toLowerCase().replace(/[^a-z0-9._-]/g, "").slice(0, 24));
    return json(403, { error: "office", msg: OFFICE_MSG }, NO_STORE);
  }
  if (!id || !pass || pass.length > 200) {
    await checkPassword("x", null);   // the same work as a real check
    return json(401, { error: "wrong" }, NO_STORE);
  }
  const pairKey = "pair:" + id + "|" + net;
  const [pairTry, idTry] = await Promise.all([takeTry(db, pairKey, PAIR_MAX), takeTry(db, "id:" + id, ID_MAX)]);
  if (!pairTry.ok || !idTry.ok) return json(429, { error: "locked", minutes: Math.max(pairTry.minutes, idTry.minutes) }, NO_STORE);
  const u = await db.prepare("SELECT email, name, disabled, pass_hash FROM tm_people WHERE email = ?").bind(id).first();
  if (!(await checkPassword(pass, u && !u.disabled ? u.pass_hash : null))) {
    const left = PAIR_MAX - pairTry.n;
    return json(401, left <= 3 ? { error: "wrong", left: Math.max(0, left) } : { error: "wrong" }, NO_STORE);
  }
  const tok = newToken(), stmts = [
    // a good login: this person's own count starts again, and the try does not count against the ID or the network
    db.prepare("DELETE FROM tm_fail WHERE k = ?").bind(pairKey),
    db.prepare("UPDATE tm_fail SET n = n - 1 WHERE k IN (?, ?) AND n > 0").bind("id:" + id, "ip:" + net),
    db.prepare("INSERT INTO tm_sessions (token_hash, email, created_at, expires_at, renewed_at) VALUES (?,?,?,?,?)")
      .bind(await sha256hex(tok), id, t, new Date(t0 + SESSION_MS).toISOString(), t),
  ];
  const old = cookieOf(request, COOKIE);   // this browser's earlier login (maybe someone else's on a shared computer) ends now
  if (old && TOKEN_RE.test(old)) stmts.push(db.prepare("DELETE FROM tm_sessions WHERE token_hash = ?").bind(await sha256hex(old)));
  // one team_login row per password login (the 👥 Team page's "last login" and the person's log)
  stmts.push(db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) VALUES (?,?,NULL,'team_login','team')").bind(t, id));
  await db.batch(stmts);
  return json(200, { ok: true, name: u.name }, { ...NO_STORE, "Set-Cookie": sessionCookie(tok) });
}

/** POST /team/api/logout: this browser's session ends (JSON + this Origin: no logout from another site). */
async function logout(request, env, url) {
  if (request.method !== "POST") throw new ApiError(405, "method_not_allowed", { allow: "POST" });
  await readJsonBody(request, url, 256);
  const tok = cookieOf(request, COOKIE);
  if (tok && TOKEN_RE.test(tok)) await (await dbReady(env)).prepare("DELETE FROM tm_sessions WHERE token_hash = ?").bind(await sha256hex(tok)).run();
  return json(200, { ok: true }, { ...NO_STORE, "Set-Cookie": clearCookie() });
}

// ── routing (index.js route(), owner host only, before today's identify()) ─────────────────────

/** A Response / throws for /team, /team/…, /api/team and /api/team/…; null = today's flow, unchanged. */
export async function teamRoute(request, env, url) {
  const p = url.pathname;
  if (p === "/api/team" || p.startsWith("/api/team/")) return ownerApi(request, env, url);
  if (p !== "/team" && !p.startsWith("/team/")) return null;
  if (p === "/team") return moved(301, "/team/");
  if (p === "/team/api/login") return login(request, env, url);
  if (p === "/team/api/logout") return logout(request, env, url);
  const get = request.method === "GET" || request.method === "HEAD";
  const page = p === "/team/" || p === "/team/index.html";
  const db = await dbReady(env);
  const who = await sessionOf(request, db);
  if (!who) {
    if (page && get) return loginHtml();
    throw new ApiError(401, "unauthorized", { login: true });
  }
  if (!who.person.office_free && (await outside(db, request))) {
    await noteOutside(db, request, who.email);
    if (page && get) return officeHtml();
    throw new ApiError(403, "office", { msg: OFFICE_MSG });
  }
  const res = await personRoute(request, env, url, who, p, page, get);
  if (!who.setCookie) return res;
  const out = new Response(res.body, res);
  out.headers.append("Set-Cookie", who.setCookie);
  return out;
}

/** /team/… for a logged-in person inside the office rule: the page code, `me`, the composed file, their own team files. */
async function personRoute(request, env, url, who, p, page, get) {
  if (p === "/team/api/me") {
    if (request.method !== "GET") throw new ApiError(405, "method_not_allowed", { allow: "GET" });
    return json(200, await meOf(env, url, who), NO_STORE);
  }
  const clean = page || (RAW_RE.test(p) && !p.includes(".."));
  if (!clean || !get || p.startsWith("/team/api/")) throw new ApiError(404, "not_found");
  const name = p.slice("/team/".length);
  if (name === "" || name === "index.html" || CODE.has(name)) {
    return assetHeaders(await asset(env, new Request(new URL("/" + (CODE.has(name) ? name : ""), url), request)));   // no pm cookie
  }
  if (name === "firstopen.json.gz") return json(200, await composed(env, url, who), NO_STORE);   // M2: plain JSON under the .gz name
  if (!(await mayRead(env, who, name))) throw new ApiError(404, "not_found");
  const res = assetHeaders(await asset(env, new Request(new URL(p, url), request)));
  res.headers.set("Cache-Control", NO_STORE["Cache-Control"]);
  return res;
}

/** /api/team/… (behind Access, as the rest of the owner host): the owner's admin API only; another login 403, no login 401. */
async function ownerApi(request, env, url) {
  let email;
  try {
    ({ email } = await verifyAccess(request, env));
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) e.extra = { ...(e.extra || {}), login: true };
    throw e;
  }
  if (!isAdmin(email, env)) throw new ApiError(403, "forbidden");
  if (!url.pathname.startsWith(ADMIN_PREFIX)) throw new ApiError(404, "not_found");
  return teamAdmin(request, env, url, { kind: "owner", email });
}

/** A team data file the person may read: <prefix><K>.json.gz of a registry team feature they have a row for (fresh D1 read). */
async function mayRead(env, who, name) {
  for (const f of REG.team) {
    if (f.money && !who.person.money) continue;   // 💰/💸: never for money 0, whatever a row says
    const pf = f.prefixes.find((x) => name.startsWith(x) && FILE_RE.test(name.slice(x.length)));
    if (!pf) continue;
    const db = await dbReady(env);
    return !!(await db.prepare("SELECT 1 AS x FROM tm_access WHERE email = ? AND app_key = ? AND feat = ?")
      .bind(who.email, name.slice(pf.length, pf.length + 12), f.id).first());
  }
  return false;
}

// ── the team files (site/team/, through ASSETS) ───────────────────────────────────────────────

async function asset(env, req) {
  let res = await env.ASSETS.fetch(req);
  // the asset server fails now and then on large files: one retry, as route() does
  if (res.status >= 500) { res.body?.cancel().catch(() => {}); res = await env.ASSETS.fetch(req); }
  return res;
}

/** The bytes of site/team/<name>, or null when it is not there; any other failure → 503. */
async function teamFile(env, url, name) {
  const res = await asset(env, new Request(new URL("/team/" + name, url)));
  if (res.status === 404) return null;
  if (res.status !== 200) {
    console.error("team: asset", res.status);
    throw new ApiError(503, "server_error");
  }
  return new Uint8Array(await res.arrayBuffer());
}

/** A team/fo_<K>.json.gz as the build writes it (§2 of the T1 contract), or null (unreadable, or not this key's: never served). */
async function foDoc(bytes, key) {
  try {
    const d = await readMaybeGzipJson(new Response(bytes));
    if (d && d.v === 1 && d.key === key && d.id && typeof d.id.name === "string" && d.app && typeof d.app === "object"
      && d.app.app_id === key && d.sum && typeof d.sum === "object") return d;
  } catch {
    /* below */
  }
  console.error("team: bad file");
  return null;
}

/** The person's apps (registry features only; 💰/💸 only for money 1), by name then key: {key, rows, doc, bytes, id}. */
async function mine(env, url, who) {
  const db = await dbReady(env);
  const rows = (await db.prepare("SELECT app_key, feat, mode, name, acct, icon FROM tm_access WHERE email = ? ORDER BY app_key, feat").bind(who.email).all())
    .results.filter((r) => REG.team.some((f) => f.id === r.feat && (!f.money || who.person.money)));
  const apps = await Promise.all([...new Set(rows.map((r) => r.app_key))].map(async (key) => {
    const own = rows.filter((r) => r.app_key === key);
    const bytes = await teamFile(env, url, "fo_" + key + ".json.gz");
    const doc = bytes && (await foDoc(bytes, key));
    return { key, rows: own, doc, bytes: doc ? bytes : null, id: doc ? doc.id : own[0] };   // no file: the identity kept at grant
  }));
  const nm = (a) => String(a.id.name || "").toLowerCase();
  return apps.sort((a, b) => cmp(nm(a), nm(b)) || cmp(a.key, b.key));
}

const idOut = (id) => ({ name: str(id.name) || "", ...(str(id.acct) ? { acct: id.acct } : {}), ...(str(id.icon) ? { icon: id.icon } : {}) });

/** fo.v: 12 hex of sha1 over the sorted First open keys, each with its team/fo_<K> file's bytes. */
async function foV(apps) {
  const enc = new TextEncoder();
  const parts = [...apps].sort((a, b) => cmp(a.key, b.key)).flatMap((a) => [enc.encode(a.key + "\n"), a.bytes || new Uint8Array(0)]);
  const h = new Uint8Array(await crypto.subtle.digest("SHA-1", await new Blob(parts).arrayBuffer()));
  return [...h].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 12);
}

async function builtAt(bytes) {
  try {
    const j = bytes && (await readMaybeGzipJson(new Response(bytes)));
    return j && j.v === 1 && typeof j.built_at === "string" ? j.built_at : null;
  } catch {
    return null;
  }
}

/** GET /team/api/me: the person's bootstrap (T1 contract §3). */
async function meOf(env, url, who) {
  const db = await dbReady(env), me = who.person;
  const [apps, juniors, senior, build] = await Promise.all([
    mine(env, url, who),
    db.prepare("SELECT count(*) AS n FROM tm_people WHERE senior = ? AND disabled = 0").bind(who.email).first("n"),
    me.senior ? db.prepare("SELECT 1 AS x FROM tm_people WHERE email = ? AND disabled = 0").bind(me.senior).first() : null,   // S10: live
    teamFile(env, url, "build.json"),
  ]);
  const fo = apps.filter((a) => a.rows.some((r) => r.feat === FO));
  const newest = fo.filter((a) => a.doc && typeof a.doc.td === "string").sort((a, b) => cmp(b.doc.td, a.doc.td))[0];
  return {
    email: who.email, name: me.name, senior: !!senior, juniors, money: me.money ? 1 : 0,
    apps: apps.map((a) => ({ key: a.key, ...idOut(a.id), feats: Object.fromEntries(a.rows.map((r) => [r.feat, r.mode])), ...(a.doc ? {} : { nodata: true }) })),
    fo: { file: "firstopen.json.gz", v: await foV(fo) },
    built_at: await builtAt(build), td: newest ? newest.doc.td : null, tz: newest && typeof newest.doc.tz === "string" ? newest.doc.tz : null,
  };
}

/** GET /team/firstopen.json.gz: the person's First open apps only, in `me` order (keys whose team file is there). */
async function composed(env, url, who) {
  const fo = (await mine(env, url, who)).filter((a) => a.doc && a.rows.some((r) => r.feat === FO));
  return { v: 1, apps: fo.map((a) => a.doc.app), summary: fo.map((a) => a.doc.sum) };
}

// ── /api/team/admin/* (the owner's 👥 Team page; owner host only) ──────────────────────────────

/** The review holder of (key, feat) other than `email` → the refusal naming them, or null. */
async function holder(db, key, feat, email) {
  const n = await db.prepare("SELECT p.name FROM tm_access a JOIN tm_people p ON p.email = a.email WHERE a.app_key = ? AND a.feat = ? AND a.mode = 'review' AND a.email != ?")
    .bind(key, feat, email).first("name");
  return n === null ? null : no("mode", `ye app-feature pehle se ${n} ke paas hai`);
}

const TEAM_ACTIONS = "('team_login','team_add','team_set','team_access','team_remove','team_password','team_free')";
const ID_MSG = "User id: 3–24 akshar, pehla akshar a–z, phir a–z 0–9 . _ - (admin, test jaise naam nahi)";
const personId = (v) => {
  const id = normId(v);
  if (!id) throw no("email", ID_MSG);
  return id;
};

async function peopleOut(db, env, request) {
  const [pp, aa, ll, lg, nets, tries] = await db.batch([
    // pass_hash never leaves D1: only whether there is one
    db.prepare("SELECT email, name, senior, money, disabled, office_free, (pass_hash IS NOT NULL) AS has_pw, created_at, created_by FROM tm_people ORDER BY disabled, name, email"),
    db.prepare("SELECT email, app_key AS key, feat, mode, name, acct, icon, set_at FROM tm_access ORDER BY name, app_key, feat"),
    db.prepare("SELECT actor, max(at) AS at FROM audit_log WHERE action = 'team_login' GROUP BY actor"),
    // each person's last 50 team rows (one pass over audit_log): their own logins, and the owner's writes about them (detail.email)
    db.prepare("SELECT who, at, actor, action, detail FROM (SELECT who, id, at, actor, action, detail, "
      + "row_number() OVER (PARTITION BY who ORDER BY id DESC) AS n FROM (SELECT CASE WHEN action LIKE 'team_login%' THEN actor "
      + "WHEN json_valid(detail) THEN json_extract(detail, '$.email') END AS who, id, at, actor, action, detail FROM audit_log "
      + `WHERE tenant_id IS NULL AND action IN ${TEAM_ACTIONS})) WHERE n <= 50 AND who IN (SELECT email FROM tm_people) ORDER BY who, id DESC`),
    db.prepare("SELECT net, label, org, added_at, added_by FROM tm_office_net ORDER BY added_at"),
    db.prepare("SELECT net, who, first_at, last_at, n, org FROM tm_office_block ORDER BY last_at DESC, net, who LIMIT 30"),
  ]);
  return {
    people: pp.results.map((r) => ({
      ...r,
      last_login: (ll.results.find((x) => x.actor === r.email) || {}).at || null,
      access: aa.results.filter((x) => x.email === r.email).map(({ email, ...x }) => x),
      log: lg.results.filter((x) => x.who === r.email).map(({ who, ...x }) => x),
    })),
    // the office card: on = at least one saved network; here = the owner's own network now (to save it while in the office)
    office: { on: nets.results.length > 0, here: reqNet(request), here_org: reqOrg(request), nets: nets.results, tries: tries.results },
    login_url: new URL("/team/", request.url).href,
    feats: REG.team.map(({ id, label, money }) => ({ id, label, money })),
  };
}

// Every POST: its write + audit row in one batch; the answer is the whole list (as GET people) + ok (+ a new password, once).
const ADMIN = {
  async "GET people"({ db }) {
    await db.prepare("DELETE FROM tm_office_block WHERE last_at < ?").bind(new Date(Date.now() - 30 * 864e5).toISOString()).run();
    return {};
  },

  // a new person (or a removed one back) gets a password made here, shown once in this answer (the owner never types one)
  async "POST person"({ db, body: b, who, now }) {
    const email = personId(b.email);
    const name = normNote(b.name, "name").replace(/\s+/g, " ");
    if (!name || [...name].length > 60) throw no("name", "Naam likhein (60 akshar tak)");
    if (b.money !== 0 && b.money !== 1) throw no("money", "💰 haan (1) ya na (0) chunein");
    if (b.senior != null && typeof b.senior !== "string") throw no("senior", "Senior sahi nahi");
    const all = (await db.prepare("SELECT email, senior, disabled FROM tm_people").all()).results;
    const by = new Map(all.map((r) => [r.email, r]));
    const senior = b.senior == null || !b.senior.trim() ? null : b.senior.trim().toLowerCase();   // "" = no senior
    if (senior !== null) {
      if (senior === email) throw no("senior", "Banda khud apna senior nahi ho sakta");
      if (!by.has(senior) || by.get(senior).disabled) throw no("senior", "Senior team ka active banda hona chahiye");
      // every stored link counts (a removed person may come back): the chain up from the new senior must never reach this person
      for (let s = senior, i = 0; s && i <= all.length; s = by.has(s) ? by.get(s).senior : null, i++) {
        if (s === email) throw no("senior", "Isse senior ka ghera ban jayega (A ka senior B, B ka A) — doosra senior chunein");
      }
    }
    const old = by.get(email), fresh = !old || !!old.disabled;
    const password = fresh ? newPassword() : null, hash = fresh ? await hashPassword(password) : null;
    const r = await db.batch([
      db.prepare("INSERT INTO tm_people (email, name, senior, money, disabled, created_at, created_by, pass_hash) VALUES (?,?,?,?,0,?,?,?) "
        + "ON CONFLICT(email) DO UPDATE SET name = excluded.name, senior = excluded.senior, money = excluded.money, disabled = 0, "
        + "pass_hash = CASE WHEN tm_people.disabled = 1 THEN excluded.pass_hash ELSE tm_people.pass_hash END "
        // S9: 💰 1 → 0 only while no 💰/💸 row is held, checked inside the write (a grant racing it cannot slip through); a removed
        // row comes back only with its new password (a Remove racing an edit never leaves a person without one)
        + "WHERE (excluded.money = 1 OR NOT EXISTS (SELECT 1 FROM tm_access WHERE email = ? AND feat IN (SELECT value FROM json_each(?)))) "
        + "AND (tm_people.disabled = 0 OR excluded.pass_hash IS NOT NULL)")
        .bind(email, name, senior, b.money, now, who.email, hash, email, JSON.stringify(REG.team.filter((f) => f.money).map((f) => f.id))),
      auditIf(db, now, who.email, fresh ? "team_add" : "team_set", { email, name, senior, money: b.money }),
      db.prepare("DELETE FROM tm_sessions WHERE email = ? AND ? = 1").bind(email, fresh ? 1 : 0),   // a person back: no old login
    ]);
    if (!r[0].meta.changes) {
      if (!fresh && (await db.prepare("SELECT disabled FROM tm_people WHERE email = ?").bind(email).first("disabled"))) {
        throw no("email", "Ye banda abhi hataya gaya — page dobara kholein");
      }
      throw no("money", "Is bande ke paas 💰/💸 wala access hai — pehle wo hatayein, phir 💰 band karein");
    }
    return password ? { ok: true, password } : { ok: true };
  },

  // 🔑 a new password, shown once; the old one and every login made with it stop at once
  async "POST password"({ db, body: b, who, now }) {
    const email = personId(b.email), password = newPassword();
    const r = await db.batch([
      db.prepare("UPDATE tm_people SET pass_hash = ? WHERE email = ? AND disabled = 0").bind(await hashPassword(password), email),
      auditIf(db, now, who.email, "team_password", { email }),
      db.prepare("DELETE FROM tm_sessions WHERE email = ? AND EXISTS (SELECT 1 FROM tm_people WHERE email = ? AND disabled = 0)").bind(email, email),
    ]);
    if (!r[0].meta.changes) throw no("email", "Ye banda team me active nahi hai");
    return { ok: true, password };
  },

  async "POST access"({ db, env, url, body: b, who, now }) {
    const email = personId(b.email);
    if (typeof b.key !== "string" || !KEY_RE.test(b.key)) throw no("key", "App ki key sahi nahi");
    const f = REG.team.find((x) => x.id === b.feat);
    if (!f) throw no("feat", "Ye feature team ke liye nahi hai");
    if (b.mode !== null && b.mode !== "review" && b.mode !== "view") throw no("mode", "— / View / Review me se chunein");
    const p = await db.prepare("SELECT money FROM tm_people WHERE email = ? AND disabled = 0").bind(email).first();
    if (!p) throw no("email", "Ye banda team me active nahi hai");
    const detail = { email, key: b.key, feat: f.id, mode: b.mode };
    if (b.mode === null) {
      await db.batch([db.prepare("DELETE FROM tm_access WHERE email = ? AND app_key = ? AND feat = ?").bind(email, b.key, f.id),
        auditIf(db, now, who.email, "team_access", detail)]);
    } else {
      if (f.money && !p.money) throw no("feat", "Is bande ko paisa nahi dikhta — pehle 💰 haan karein");
      const bytes = await teamFile(env, url, "fo_" + b.key + ".json.gz");
      const doc = bytes && (await foDoc(bytes, b.key));
      if (!doc) throw no("key", "Is app ki team file nahi mili — agli build ke baad dobara try karein");
      const held = b.mode === "review" && (await holder(db, b.key, f.id, email));
      if (held) throw held;
      let r;
      try {
        r = await db.batch([
          // the person still active (and 💰 for a 💰/💸 feature) inside the write: a Remove racing it leaves no row behind
          db.prepare("INSERT INTO tm_access (email, app_key, feat, mode, name, acct, icon, set_by, set_at) SELECT ?,?,?,?,?,?,?,?,? "
            + "WHERE EXISTS (SELECT 1 FROM tm_people WHERE email = ? AND disabled = 0 AND (money = 1 OR ? = 0)) "
            + "ON CONFLICT(email, app_key, feat) DO UPDATE SET mode = excluded.mode, name = excluded.name, acct = excluded.acct, "
            + "icon = excluded.icon, set_by = excluded.set_by, set_at = excluded.set_at")
            .bind(email, b.key, f.id, b.mode, doc.id.name, str(doc.id.acct), str(doc.id.icon), who.email, now, email, f.money ? 1 : 0),
          auditIf(db, now, who.email, "team_access", detail),
        ]);
      } catch (e) {
        if (!/UNIQUE constraint failed/i.test(String(e && e.message))) throw e;
        throw (await holder(db, b.key, f.id, email)) || no("mode", "ye app-feature pehle se kisi aur ke paas hai");   // S9: tm_holder caught a race
      }
      if (!r[0].meta.changes) throw no("email", "Ye banda ab team me active nahi (ya uska 💰 band hai) — page dobara kholein");
    }
    return { ok: true };
  },

  async "POST remove"({ db, body: b, who, now }) {
    // the exact key of a row: a T1 row still holds an email (no password, no login) — removable, so its Review hold can go
    const email = typeof b.email === "string" && b.email.length <= 254 ? b.email : personId(b.email);
    if (!(await db.prepare("SELECT 1 AS x FROM tm_people WHERE email = ?").bind(email).first())) throw no("email", "Ye user id team me nahi hai");
    const rows = (await db.prepare("SELECT app_key AS key, feat, mode FROM tm_access WHERE email = ? ORDER BY app_key, feat").bind(email).all()).results;
    await db.batch([
      db.prepare("UPDATE tm_people SET disabled = 1 WHERE email = ?").bind(email),
      db.prepare("DELETE FROM tm_access WHERE email = ?").bind(email),
      db.prepare("DELETE FROM tm_sessions WHERE email = ?").bind(email),   // their login stops at once
      auditStmt(db, now, who.email, null, "team_remove", { email, rows }),   // the rows: a wrong Remove can be undone from the log
    ]);
    return { ok: true };
  },

  // the office card: save / remove an office network; one person allowed outside the office (or back to office only)
  async "POST office"({ db, request, body: b, who, now }) {
    if (b.act === "free") {
      const email = personId(b.email);
      if (typeof b.on !== "boolean") throw no("on", "Haan (true) ya na (false)");
      const r = await db.batch([db.prepare("UPDATE tm_people SET office_free = ? WHERE email = ? AND disabled = 0").bind(b.on ? 1 : 0, email),
        auditIf(db, now, who.email, "team_free", { email, on: b.on })]);
      if (!r[0].meta.changes) throw no("email", "Ye banda team me active nahi hai");
      return { ok: true };
    }
    const net = String(b.net || "").trim().toLowerCase();
    const v4 = /^(?:\d{1,3}\.){3}\d{1,3}$/.test(net) && net.split(".").every((x) => String(+x) === x && +x <= 255);
    if (!v4 && !(/^[0-9a-f:]{3,40}::\/64$/.test(net) && net === netOf(net.slice(0, -3)))) throw no("net", "Ye network sahi nahi");
    if (b.act === "add") {
      const label = String(b.label || "").replace(/[<>]/g, "").trim().slice(0, 60) || "Office";
      const org = net === reqNet(request) ? reqOrg(request)
        : (await db.prepare("SELECT org FROM tm_office_block WHERE net = ? AND org <> '' ORDER BY last_at DESC LIMIT 1").bind(net).first("org")) || "";
      await db.batch([
        db.prepare("INSERT OR REPLACE INTO tm_office_net (net, label, added_at, added_by, org) VALUES (?,?,?,?,?)").bind(net, label, now, who.email, org),
        db.prepare("DELETE FROM tm_office_block WHERE net = ?").bind(net),
        auditStmt(db, now, who.email, null, "team_office", { act: "add", net, label }),
      ]);
    } else if (b.act === "remove") {
      await db.batch([db.prepare("DELETE FROM tm_office_net WHERE net = ?").bind(net),
        auditIf(db, now, who.email, "team_office", { act: "remove", net })]);
    } else {
      throw no("act", "add / remove / free");
    }
    return { ok: true };
  },
};

/** /api/team/admin/<name> for the owner (ownerApi checks who): JSON + same Origin + ≤ 8 KiB POSTs (readJsonBody). */
async function teamAdmin(request, env, url, who) {
  const name = url.pathname.slice(ADMIN_PREFIX.length);
  const allow = Object.keys(ADMIN).filter((k) => k.endsWith(" " + name)).map((k) => k.split(" ")[0]);
  if (!allow.length) throw new ApiError(404, "not_found");
  if (!allow.includes(request.method)) throw new ApiError(405, "method_not_allowed", { allow: allow.join(", ") });
  const body = request.method === "POST" ? await readJsonBody(request, url) : null;
  const db = await dbReady(env);
  const out = await ADMIN[`${request.method} ${name}`]({ db, env, url, request, body, who, now: new Date().toISOString() });
  return json(200, { ...out, ...(await peopleOut(db, env, request)) }, NO_STORE);
}
