// D35 (T1): the team login on the owner host. A team person (D1 tm_people: never a users row) signs in through the owner
// host's Access app (the team policy TEAM_POLICY_ID, kept in step by access.js) and gets ONLY /team/ (the page code) and the
// First open team files (site/team/, built money- and company-free) of their own tm_access rows, plus GET /api/team/me.
// Everything else stays closed: today's flow refuses a person every root file, dashboard, sec/*, /t/*, /sw.js and /api/me
// (they are not a users row), and anything under /team/ or /api/team/ that is not listed below is a 404 (API 403).
// tm_people is read fresh on every request (no cache): a removal works on the next request. Partner hosts never get here
// (sections.json: team/ and /api/team/ are owner-only there → 404). Nothing here logs an email, name, key or note.

import { ApiError, verifyAccess, isAdmin } from "./auth.js";
import { REG } from "./sections.js";
import { reply } from "./google.js";
import { teamAccess, teamAccessState } from "./access.js";
import { dbReady, auditLogin, auditStmt, loginPage, assetHeaders, cleanEmail, ownerEmails, esc, LOGOUT } from "./tenant.js";
import { json, readJsonBody, normNote, readMaybeGzipJson } from "./index.js";   // used at call time only (index.js imports this file)

const FO = "firstopen";                         // the First open feature: its team/fo_<K>.json.gz files feed `me` and the composed file
const KEY_RE = /^[0-9a-f]{12}$/;
const FILE_RE = /^[0-9a-f]{12}\.json\.gz$/;     // after a registry prefix: firstopen_cc_<K>.json.gz
const RAW_RE = /^\/team\/[A-Za-z0-9._-]*$/;     // the raw path: no %, no "//", no other character ("..": refused too)
const CODE = new Set(["manifest.webmanifest", "robots.txt", "icon-180.png", "icon-192.png", "icon-512.png"]);   // S7: the root copies
const NO_STORE = { "Cache-Control": "private, no-store" };   // S3: no team data kept on a shared device
const ADMIN_PREFIX = "/api/team/admin/";

const no = (field, msg) => new ApiError(400, "bad_request", { field, msg });
const cmp = (x, y) => (x < y ? -1 : x > y ? 1 : 0);
const str = (v) => (typeof v === "string" && v ? v : null);
const moved = (status, to) => new Response(null, { status, headers: { Location: to, "Cache-Control": "no-store" } });
/** S6: a verified email that is not an active team person, on the team page: who it is + another login (no company words). */
const denied = (email) => reply(403, '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Login</title>'
  + `<p>Is email (<b>${esc(email)}</b>) ko access nahi hai. <a href="${LOGOUT}">Dusre email se login karein</a></p>`);
/** An audit row only when the statement before it in the batch changed a row (a no-op write logs nothing). */
const auditIf = (db, now, actor, action, detail) => db.prepare("INSERT INTO audit_log (at, actor, tenant_id, action, detail) SELECT ?,?,NULL,?,? WHERE changes() = 1")
  .bind(now, actor, action, JSON.stringify(detail));

// ── who ───────────────────────────────────────────────────────────────────────────────────────

/**
 * The owner host's Access login (ACCESS_AUD, as today) → {kind: "owner" | "person" (an active tm_people row, `person`) | "gone"
 * (removed) | "none", email, iat}. tm_people is read fresh (no cache). Throws ApiError 401 (no / bad login) or 5xx.
 */
export async function teamWho(request, env) {
  const { email, iat } = await verifyAccess(request, env);
  if (isAdmin(email, env)) return { kind: "owner", email, iat };
  const db = await dbReady(env);
  const person = await db.prepare("SELECT email, name, senior, money, disabled FROM tm_people WHERE email = ?").bind(email).first();
  const kind = !person ? "none" : person.disabled ? "gone" : "person";
  if (kind === "person") await auditLogin(env, email, null, "team_login", "team", iat);
  return { kind, email, iat, person };
}

// ── routing (index.js route(), owner host only, before today's identify()) ─────────────────────

/** A Response / throws for /team, /team/…, /api/team, /api/team/… and a team person's "/"; null = today's flow, unchanged. */
export async function teamRoute(request, env, url) {
  const p = url.pathname;
  const api = p === "/api/team" || p.startsWith("/api/team/");
  const team = api || p === "/team" || p.startsWith("/team/");
  if (!team && p !== "/") return null;
  let who;
  try {
    who = await teamWho(request, env);
  } catch (e) {
    if (!team) return null;   // "/": any doubt → today's flow, exactly as before
    const nav = !api && (request.method === "GET" || request.method === "HEAD") && (request.headers.get("Accept") || "").includes("text/html");
    if (nav && e instanceof ApiError) return loginPage(e);   // today's 401 "Dobara login karein" / 5xx "thodi der baad" page
    if (e instanceof ApiError && e.status === 401) e.extra = { ...(e.extra || {}), login: true };
    throw e;
  }
  if (!team) return who.kind === "person" ? moved(302, "/team/") : null;
  const page = p === "/team" || p === "/team/" || p === "/team/index.html";
  const clean = page || (RAW_RE.test(p) && !p.includes(".."));
  if (who.kind === "owner") {
    if (p.startsWith(ADMIN_PREFIX)) return teamAdmin(request, env, url, who);
    if (api || !clean) throw new ApiError(404, "not_found");
    return page ? moved(302, "/#team") : null;   // the owner's 👥 Team page; another team file: today's flow (ASSETS as is, QA)
  }
  if (who.kind !== "person") {
    await auditLogin(env, who.email, null, "team_login_denied", who.kind === "gone" ? "disabled" : "not_member", who.iat);
    if (api) throw new ApiError(403, "forbidden", { msg: "Is email ko access nahi hai" });
    if (page) return denied(who.email);
    throw new ApiError(404, "not_found");
  }
  if (api) {
    if (p === "/api/team/me" && request.method === "GET") return json(200, await meOf(env, url, who), NO_STORE);
    throw new ApiError(403, "forbidden");
  }
  if (p === "/team") return moved(301, "/team/");
  if (!clean || (request.method !== "GET" && request.method !== "HEAD")) throw new ApiError(404, "not_found");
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

/** GET /api/team/me: the person's bootstrap (T1 contract §3). */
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

/** The Access sync with the owners + every active team person (access.js guards what it may write). */
async function syncTeam(env, db) {
  const people = (await db.prepare("SELECT email FROM tm_people WHERE disabled = 0").all()).results.map((r) => r.email);
  return teamAccess(env, db, [...new Set([...ownerEmails(env), ...people])].sort());
}

/** The review holder of (key, feat) other than `email` → the refusal naming them, or null. */
async function holder(db, key, feat, email) {
  const n = await db.prepare("SELECT p.name FROM tm_access a JOIN tm_people p ON p.email = a.email WHERE a.app_key = ? AND a.feat = ? AND a.mode = 'review' AND a.email != ?")
    .bind(key, feat, email).first("name");
  return n === null ? null : no("mode", `ye app-feature pehle se ${n} ke paas hai`);
}

const TEAM_ACTIONS = "('team_login','team_login_denied','team_add','team_set','team_access','team_remove')";

async function peopleOut(db, env) {
  const [pp, aa, ll, lg] = await db.batch([
    db.prepare("SELECT email, name, senior, money, disabled, created_at, created_by FROM tm_people ORDER BY disabled, name, email"),
    db.prepare("SELECT email, app_key AS key, feat, mode, name, acct, icon, set_at FROM tm_access ORDER BY name, app_key, feat"),
    db.prepare("SELECT actor, max(at) AS at FROM audit_log WHERE action = 'team_login' GROUP BY actor"),
    // each person's last 50 team rows (one pass over audit_log): their own logins, and the owner's writes about them (detail.email)
    db.prepare("SELECT who, at, actor, action, detail FROM (SELECT who, id, at, actor, action, detail, "
      + "row_number() OVER (PARTITION BY who ORDER BY id DESC) AS n FROM (SELECT CASE WHEN action LIKE 'team_login%' THEN actor "
      + "WHEN json_valid(detail) THEN json_extract(detail, '$.email') END AS who, id, at, actor, action, detail FROM audit_log "
      + `WHERE tenant_id IS NULL AND action IN ${TEAM_ACTIONS})) WHERE n <= 50 AND who IN (SELECT email FROM tm_people) ORDER BY who, id DESC`),
  ]);
  return {
    people: pp.results.map((r) => ({
      ...r,
      last_login: (ll.results.find((x) => x.actor === r.email) || {}).at || null,
      access: aa.results.filter((x) => x.email === r.email).map(({ email, ...x }) => x),
      log: lg.results.filter((x) => x.who === r.email).map(({ who, ...x }) => x),
    })),
    sync: await teamAccessState(env, db),
    feats: REG.team.map(({ id, label, money }) => ({ id, label, money })),
  };
}

// Every POST: its write + audit row in one batch, then the Access sync; the answer is the whole list (as GET people) + ok.
const ADMIN = {
  async "GET people"() {
    return {};
  },

  async "POST person"({ db, env, body: b, who, now }) {
    const email = cleanEmail(b.email);
    if (isAdmin(email, env) || (await db.prepare("SELECT 1 AS x FROM users WHERE email = ?").bind(email).first())) {
      throw no("email", "Ye email owner / partner / staff ka hai — team me nahi jud sakta");
    }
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
    const old = by.get(email);
    const r = await db.batch([
      db.prepare("INSERT INTO tm_people (email, name, senior, money, disabled, created_at, created_by) VALUES (?,?,?,?,0,?,?) "
        + "ON CONFLICT(email) DO UPDATE SET name = excluded.name, senior = excluded.senior, money = excluded.money, disabled = 0 "
        // S9: 💰 1 → 0 only while no 💰/💸 row is held, checked inside the write (a grant racing it cannot slip through)
        + "WHERE excluded.money = 1 OR NOT EXISTS (SELECT 1 FROM tm_access WHERE email = ? AND feat IN (SELECT value FROM json_each(?)))")
        .bind(email, name, senior, b.money, now, who.email, email, JSON.stringify(REG.team.filter((f) => f.money).map((f) => f.id))),
      auditIf(db, now, who.email, old && !old.disabled ? "team_set" : "team_add", { email, name, senior, money: b.money }),
    ]);
    if (!r[0].meta.changes) throw no("money", "Is bande ke paas 💰/💸 wala access hai — pehle wo hatayein, phir 💰 band karein");
    await syncTeam(env, db);
    return { ok: true };
  },

  async "POST access"({ db, env, url, body: b, who, now }) {
    const email = cleanEmail(b.email);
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
    await syncTeam(env, db);
    return { ok: true };
  },

  async "POST remove"({ db, env, body: b, who, now }) {
    const email = cleanEmail(b.email);
    if (!(await db.prepare("SELECT 1 AS x FROM tm_people WHERE email = ?").bind(email).first())) throw no("email", "Ye email team me nahi hai");
    const rows = (await db.prepare("SELECT app_key AS key, feat, mode FROM tm_access WHERE email = ? ORDER BY app_key, feat").bind(email).all()).results;
    await db.batch([
      db.prepare("UPDATE tm_people SET disabled = 1 WHERE email = ?").bind(email),
      db.prepare("DELETE FROM tm_access WHERE email = ?").bind(email),
      auditStmt(db, now, who.email, null, "team_remove", { email, rows }),   // the rows: a wrong Remove can be undone from the log
    ]);
    await syncTeam(env, db);
    return { ok: true };
  },

  // the 🔄: the Access sync now
  async "POST sync"({ db, env, who, now }) {
    const s = await syncTeam(env, db);
    await auditStmt(db, now, who.email, null, "team_access_sync", { result: s.state }).run();
    return { ok: true };
  },
};

/** /api/team/admin/<name> for the owner (teamRoute checks who): JSON + same Origin + ≤ 8 KiB POSTs (readJsonBody). */
async function teamAdmin(request, env, url, who) {
  const name = url.pathname.slice(ADMIN_PREFIX.length);
  const allow = Object.keys(ADMIN).filter((k) => k.endsWith(" " + name)).map((k) => k.split(" ")[0]);
  if (!allow.length) throw new ApiError(404, "not_found");
  if (!allow.includes(request.method)) throw new ApiError(405, "method_not_allowed", { allow: allow.join(", ") });
  const body = request.method === "POST" ? await readJsonBody(request, url) : null;
  const db = await dbReady(env);
  const out = await ADMIN[`${request.method} ${name}`]({ db, env, url, body, who, now: new Date().toISOString() });
  return json(200, { ...out, ...(await peopleOut(db, env)) }, NO_STORE);
}
