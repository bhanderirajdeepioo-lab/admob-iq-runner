// Daily App Review API — Cloudflare Worker entry.
//
//   /api/review/*   → this API (Access JWT verified here, then D1 binding REVIEW_DB)
//   /api/config/*   → Settings saves (Access JWT, admins only; commits config/<file>.json with the GITHUB_TOKEN
//                     secret — see config.js), audited in D1 (config_log)
//   /api/marks      → 📌 saved dates of "compare any date" (Access JWT; GET all, POST add; /api/marks/delete: the
//                     author or an admin) in D1 (cmp_marks, audited in cmp_marks_log — see db.js) — and the saved
//                     CUSTOM compares (two ranges; a POST with before_* / after_*, a delete with kind "compare") in
//                     cmp_ranges / cmp_ranges_log, listed beside the marks as `compares`
//   /api/connect/*  → one-click Google connect of a partner's accounts (connect.js; owner + partner_admin)
//   /api/runner/*   → the partner job's token broker (runner.js; owner host, GitHub OIDC / a ticket, no Access JWT);
//                     link (link.js: Darpan, HMAC; D33 one Connect for both sites, D34 every company)
//                     root (the root build's own Connect lines: refresh.yml / numbers.yml OIDC, one product a token)
//   /api/levels     → 📉 CPI vs eCPM level actions (Access JWT, admins; a partner's ?t=<id>: + its staff; GET the actions, POST /api/levels/act
//                     appends ONE action to config/cpi_levels.json with the GITHUB_TOKEN secret — see levels.js),
//                     audited in D1 (lv_log)
//   /api/checks     → 🔎 Check now answers (the owner only; GET all, POST /api/checks/mark → config/check_marks.json — checks.js)
//   /team/*, /api/team/* → the team login (team.js, D35; owner host only, partner hosts 404 them)
//   other /api/*    → 404 JSON
//   everything else → the static dashboard (env.ASSETS), exactly as without this Worker
//
// Security model (see README): the host is behind Cloudflare Access at the edge AND every API request is
// re-verified here (RS256 JWT, iss, aud, exp). POSTs need JSON + a same-origin Origin header (CSRF). No CORS
// headers are ever sent. Nothing logs emails, notes, app names or money: errors log their TYPE only.

import { ApiError, _resetAuthForTests } from "./auth.js";
import {
  FEATS, ensureSchema, ensureStore, storeDb, getRev, getDayState, getAppView, getStates, getCalendar, getNote, applyAction, decideFlag,
  _resetSchemaForTests, validateMark, validateDeleteAny, listMarks, addMark, deleteMark,
  isCompareBody, validateCompare, listCompares, addCompare, deleteCompare,
} from "./db.js";
import { CFG_MSG, CONFIG_MAX_BYTES, serverSaveReady, githubConfig, validateSave, commitSave, auditSave } from "./config.js";
import { levelsList, levelsAct, auditLevel, _resetLevelsForTests } from "./levels.js";
import { checksList, checksMark, _resetChecksForTests } from "./checks.js";
import { openSigned, _resetGoogleForTests } from "./google.js";
import {
  classify, resolveSite, identify, partnerWho, partnerView, loginPage, hMe as meApi, adminApi, assetHeaders, CODE_FILES, TENANT_ID_RE, ALL_ID,
  tenantBases, _resetTenantForTests,
} from "./tenant.js";
import { _resetAccessForTests } from "./access.js";
import { connectApi, _resetConnectForTests } from "./connect.js";
import { runnerApi, _resetRunnerForTests } from "./runner.js";
import { teamRoute } from "./team.js";
import { SW } from "./sw.js";

export { ApiError };

const PREFIX = "/api/review/";
const ROUTES = { me: "GET", day: "GET", calendar: "GET", action: "POST", decide: "POST" };
const CONFIG_PREFIX = "/api/config/";
const CONFIG_ROUTES = { status: "GET", save: "POST" };
const MARKS_PATH = "/api/marks";
const MARKS_ROUTES = { "": ["GET", "POST"], "/delete": ["POST"] };   // /api/marks · /api/marks/delete
const LEVELS_PATH = "/api/levels";
const LEVELS_ROUTES = { "": "GET", "/act": "POST" };                    // /api/levels · /api/levels/act
const CHECKS_PATH = "/api/checks";
const CHECKS_ROUTES = { "": "GET", "/mark": "POST" };                   // /api/checks · /api/checks/mark
const CONNECT_WRITES = new Set(["/api/connect/scan", "/api/connect/delete", "/api/connect/tick", "/api/connect/confirm"]);   // the only partner writes (D8: own connections; D17b: a 🆕 app's tick; D28: its line's "Haan")
const MAX_BODY = 8192;
const CONFIG_MAX_BODY = CONFIG_MAX_BYTES + 8192;   // {file, content}: the change (one Approve all ≈ 100 KiB) + the envelope
const NOTE_MAX = 600;
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
const KEY_RE = /^[0-9a-f]{12}$/;
const ACTS = new Set(["ok", "note", "note_edit", "kal", "flag", "unflag", "undo", "snooze", "unsnooze", "bulk_ok"]);
const FIX_ACTS = new Set(["ok", "note", "note_edit", "undo", "bulk_ok"]);   // admin corrections allowed on older days
const DECISIONS = new Set(["theek", "kaam", "band", "done"]);
const INDEX_TTL_MS = 60 * 1000;
const INDEX_MISS_TTL_MS = 15 * 1000;
const DOC_LRU = 5;

const HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Robots-Tag": "noindex",
  // never framed (clickjacking): the page's static _headers say the same for the dashboard itself
  "X-Frame-Options": "DENY",
  "Content-Security-Policy": "frame-ancestors 'none'",
};

const SERVER_MSG = "Server me dikkat — thodi der baad try karo";
const MSG = {
  bad_request: "Galat request",
  unauthorized: "Login zaroori — page reload karo",
  forbidden: "Ye kaam allowed nahi",
  admin_only: "Sirf admin faisla kar sakta hai",
  read_only: "Sirf dekh sakte ho — badlav owner karega",
  day_closed: "Ye din band ho chuka — sirf admin sudhaar kar sakta hai",
  not_found: "Nahi mila",
  method_not_allowed: "Galat method",
  review_not_started: "Review abhi shuru nahi hua",
  payload_too_large: "Note bahut lamba hai",
  unsupported_media_type: "Galat format",
  server_error: SERVER_MSG,
  misconfigured: SERVER_MSG,
  auth_unavailable: SERVER_MSG,
  db_unavailable: SERVER_MSG,
};
const CONFLICT_MSG = {
  flagged: "Ye card 🚩 Re-review me hai — admin ke faisle tak aise hi rahega",
  already_flagged: "Ye pehle se 🚩 Re-review me hai",
  not_open: "Ye 🚩 ab khula nahi hai",
  not_kaam: "Ye 🚩 abhi kaam me nahi hai",
  already_decided: "Is 🚩 pe faisla ho chuka hai",
  day_moved: "Naye din ke cards aa gaye — upar “Open” dabao",
  note_gone: "Ye note ab nahi raha — kisi ne hata diya",
};
const NOT_AUTHOR_MSG = "Ye note sirf jisne likha wo (ya admin) badal sakta hai";

// ── per-isolate caches (test-only reset below) ──────────────────────────────────────────────────
let indexCache = new Map();   // base → {at, val} ("" = the root tenant's review/index.json, "/t/<id>" a partner's)
let docCache = new Map();     // base|day → Map key→label (LRU, DOC_LRU entries)

/** TEST ONLY: clear the JWKS, schema, index and day-doc caches of this isolate. */
export function _resetForTests() {
  _resetAuthForTests();
  _resetSchemaForTests();
  _resetLevelsForTests();
  _resetChecksForTests();
  _resetTenantForTests();
  _resetGoogleForTests();
  _resetConnectForTests();
  _resetRunnerForTests();
  _resetAccessForTests();
  indexCache = new Map();
  docCache = new Map();
}

// ── responses ───────────────────────────────────────────────────────────────────────────────────

export function json(status, body, extraHeaders) {
  return new Response(JSON.stringify(body), { status, headers: { ...HEADERS, ...(extraHeaders || {}) } });
}

function errorResponse(e) {
  const x = e.extra || {};
  let msg = MSG[e.error] || SERVER_MSG;
  if (e.error === "bad_request") msg = `Galat request (${x.field || "body"})`;
  if (e.error === "conflict") msg = CONFLICT_MSG[x.why] || "Ye abhi nahi ho sakta";
  if (x.msg) msg = x.msg;                             // config saves carry their own Hinglish reason
  const body = { error: e.error, msg };
  if (x.why) body.why = x.why;
  if (x.field) body.field = x.field;
  if (x.login) body.login = true;
  if (x.gh_status !== undefined) body.gh_status = x.gh_status;   // the GitHub HTTP status only, never its body
  if (x.flag_id) body.flag_id = x.flag_id;
  if (x.open_day) body.open_day = x.open_day;
  return json(e.status, body, x.allow ? { Allow: x.allow } : null);
}

const bad = (field) => new ApiError(400, "bad_request", { field });

/** Whose Review / 📌 / 📅 / levels store an owner-host request is for: no ?t= → "" (the root tenant: today's store);
 *  ?t=<id> → that partner, only a tenant with its own tree (base "/t/<id>"), and only while a tenant covers the root;
 *  anything else (?t=, a bare ?t, two t's, an unknown or root id) → 400 t. */
async function storeOf(env, url, rc, allOk = false) {
  const ts = url.searchParams.getAll("t"), t = ts[0];
  if (!ts.length) return "";
  if (ts.length > 1 || rc.site.mode !== "owner" || !TENANT_ID_RE.test(t)) throw bad("t");
  const all = await tenantBases(env, url);
  // plan 3b: All companies' own 📌/📅 store ("t_all__" tables), for its '*' marks only; marksApi passes allOk for an admin
  if (t === ALL_ID && allOk && all.some((x) => x.base === "")) return t;
  // no tenant on base "": the root tenant's own id would get "/t/<id>" and a second root store (hMe hides the dropdown then)
  if (!all.some((x) => x.base === "") || !all.some((x) => x.id === t && x.base !== "")) throw bad("t");
  return t;
}

function errType(e) {
  return (e && e.constructor && e.constructor.name) || typeof e;
}

// ── validation helpers ──────────────────────────────────────────────────────────────────────────

export function isDay(s) {
  if (typeof s !== "string" || !DAY_RE.test(s)) return false;
  const t = Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
  return new Date(t).toISOString().slice(0, 10) === s;
}

function dayDiff(a, b) {
  return Math.round((Date.parse(b + "T00:00:00Z") - Date.parse(a + "T00:00:00Z")) / 86400000);
}

/** NFC, no \r, no control chars (except \n \t), no bidi overrides, trimmed; ≤ 600 code points. */
export function normNote(v, field = "note") {
  if (v === undefined || v === null) return "";
  if (typeof v !== "string") throw bad(field);
  if (v.length > NOTE_MAX * 8) throw bad(field);
  const s = v.normalize("NFC")
    .replace(/\r/g, "")
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F\u202A-\u202E\u2066-\u2069]/g, "")
    .trim();
  if ([...s].length > NOTE_MAX) throw bad(field);
  return s;
}

function posInt(v) {
  return typeof v === "number" && Number.isSafeInteger(v) && v > 0;
}

export async function readCapped(request, max) {
  if (!request.body) return new Uint8Array(0);
  const reader = request.body.getReader();
  const chunks = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > max) {
      try {
        await reader.cancel();
      } catch {
        /* ignore */
      }
      return null;
    }
    chunks.push(value);
  }
  const out = new Uint8Array(total);
  let o = 0;
  for (const c of chunks) {
    out.set(c, o);
    o += c.byteLength;
  }
  return out;
}

/** POST guard: JSON media type → same-origin Origin → ≤ `max` bytes (8 KiB) → a JSON object. */
export async function readJsonBody(request, url, max = MAX_BODY, tooLarge = null) {
  const ct = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (ct !== "application/json") throw new ApiError(415, "unsupported_media_type");
  const origin = request.headers.get("Origin");
  if (!origin || origin !== url.origin) throw new ApiError(403, "forbidden");
  const len = Number(request.headers.get("Content-Length"));
  if (Number.isFinite(len) && len > max) throw new ApiError(413, "payload_too_large", tooLarge);
  const buf = await readCapped(request, max);
  if (buf === null) throw new ApiError(413, "payload_too_large", tooLarge);
  let obj;
  try {
    obj = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(buf));
  } catch {
    throw bad("body");
  }
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw bad("body");
  return obj;
}

// ── the open day, from the static site (same file the page reads) ─────────────────────────────────

function cleanIndex(j) {
  if (!j || typeof j !== "object" || j.v !== 1) return null;
  const days = new Set();
  if (Array.isArray(j.days)) for (const x of j.days) if (x && isDay(x.d)) days.add(x.d);
  const openApps = new Map();
  if (j.open_apps && typeof j.open_apps === "object" && !Array.isArray(j.open_apps)) {
    for (const [k, v] of Object.entries(j.open_apps)) {
      if (KEY_RE.test(k)) openApps.set(k, typeof v === "string" ? v.slice(0, 300) : "");
    }
  }
  return {
    open_day: isDay(j.open_day) ? j.open_day : null,
    go_live: isDay(j.go_live) ? j.go_live : null,
    days,
    openApps,
  };
}

/** site/review/index.json (a partner's: <base>/review/index.json) through the ASSETS binding; per-isolate cache 60 s
 *  per base. Missing / invalid → null. */
export async function getIndex(env, request, base = "") {
  const now = Date.now();
  const hit = indexCache.get(base);
  if (hit && now - hit.at < (hit.val ? INDEX_TTL_MS : INDEX_MISS_TTL_MS)) return hit.val;
  let val = null;
  try {
    if (env.ASSETS && typeof env.ASSETS.fetch === "function") {
      const res = await env.ASSETS.fetch(new URL(base + "/review/index.json", request.url).toString());
      if (res && res.status === 200) val = cleanIndex(JSON.parse(await res.text()));
    }
  } catch {
    val = null;
  }
  indexCache.set(base, { at: now, val });
  return val;
}

export async function readMaybeGzipJson(res) {
  const buf = new Uint8Array(await res.arrayBuffer());
  let text;
  if (buf.length > 2 && buf[0] === 0x1f && buf[1] === 0x8b) {
    const stream = new Response(buf).body.pipeThrough(new DecompressionStream("gzip"));
    text = await new Response(stream).text();
  } else {
    text = new TextDecoder().decode(buf);
  }
  return JSON.parse(text);
}

/** Map key → app label ("name · acct") for snapshot day d, or null if that day's cards cannot be read. */
// shortcut: one 5-entry LRU for every store, so partner older-day docs can push out the root tenant's (an extra ASSETS read); per-base LRUs if that shows
async function dayApps(env, request, idx, d, base = "") {
  if (d === idx.open_day && idx.openApps.size) return idx.openApps;
  if (!idx.days.has(d)) return null;
  const key = base + "|" + d;
  if (docCache.has(key)) {
    const hit = docCache.get(key);
    docCache.delete(key);
    docCache.set(key, hit);
    return hit;
  }
  let map = null;
  try {
    const res = await env.ASSETS.fetch(new URL(base + "/review/days/" + d + ".json.gz", request.url).toString());
    if (res && res.status === 200) {
      const doc = await readMaybeGzipJson(res);
      if (doc && doc.day === d && Array.isArray(doc.apps)) {
        map = new Map();
        for (const a of doc.apps) {
          if (!a || !KEY_RE.test(String(a.key))) continue;
          const name = typeof a.name === "string" ? a.name : "";
          const acct = typeof a.acct === "string" ? a.acct : "";
          map.set(a.key, (acct ? `${name} · ${acct}` : name).slice(0, 300));
        }
      }
    }
  } catch {
    map = null;
  }
  if (map) {
    docCache.set(key, map);
    while (docCache.size > DOC_LRU) docCache.delete(docCache.keys().next().value);
  }
  return map;
}

function emptyDay(d, openDay) {
  return { d, open_day: openDay, writable: false, rev: 0, states: {}, notes: [], flags: [], snoozes: [], prev: null, log: [] };
}

// ── handlers ────────────────────────────────────────────────────────────────────────────────────

async function hMe(c) {
  const idx = await getIndex(c.env, c.request, c.base);
  return json(200, {
    email: c.email, admin: c.admin, open_day: idx ? idx.open_day : null, go_live: idx ? idx.go_live : null,
    server_time: c.now,
  });
}

async function hDay(c) {
  const d = c.url.searchParams.get("d");
  if (!isDay(d)) throw bad("d");
  const idx = await getIndex(c.env, c.request, c.base);
  if (!idx || !idx.open_day) return json(200, emptyDay(d, null));
  const s = await getDayState(c.db, d, idx.open_day);
  const writable = d === idx.open_day || (c.admin && d < idx.open_day && idx.days.has(d));
  return json(200, { d, open_day: idx.open_day, writable, ...s });
}

async function hCalendar(c) {
  const from = c.url.searchParams.get("from");
  const to = c.url.searchParams.get("to");
  if (!isDay(from)) throw bad("from");
  if (!isDay(to) || to < from || dayDiff(from, to) > 400) throw bad("to");
  const idx = await getIndex(c.env, c.request, c.base);
  if (!idx || !idx.open_day) return json(200, { days: {} });
  return json(200, { days: await getCalendar(c.db, from, to) });
}

async function hAction(c) {
  const b = c.body;
  const act = b.act;
  if (typeof act !== "string" || !ACTS.has(act)) throw bad("act");
  const d = b.d;
  if (!isDay(d)) throw bad("d");
  const idx = await getIndex(c.env, c.request, c.base);
  if (!idx || !idx.open_day) throw new ApiError(409, "review_not_started");

  // `live: true` = sent from the page's "Aaj ka review" (the day it loaded). If a newer snapshot has opened since, the
  // click belongs to a day that is now closed: refuse it (409 day_moved + the new open day) instead of silently
  // turning an admin's click into an "admin sudhaar" on yesterday. History's admin corrections never send `live`.
  if (b.live !== undefined && b.live !== null && typeof b.live !== "boolean") throw bad("live");
  if (b.live === true && d < idx.open_day) throw new ApiError(409, "conflict", { why: "day_moved", open_day: idx.open_day });

  const feature = b.feature === undefined ? null : b.feature;
  if (feature !== null && (typeof feature !== "string" || !FEATS.includes(feature))) throw bad("feature");
  if ((act === "snooze" || act === "unsnooze") && feature === null) throw bad("feature");
  const note = normNote(b.note);
  if ((act === "note" || act === "note_edit") && !note) throw bad("note");
  if (act === "note_edit" && !posInt(b.note_id)) throw bad("note_id");
  if (act === "snooze" && b.days !== 7 && b.days !== 14) throw bad("days");

  // which day may be written: the open day; admins may correct an older snapshot day (ok/note/note_edit/undo/bulk_ok)
  const openDay = idx.open_day;
  let adminFix = false;
  if (d !== openDay) {
    if (c.admin && FIX_ACTS.has(act) && d < openDay && idx.days.has(d)) adminFix = true;
    else throw new ApiError(403, "day_closed");
  }
  const labels = await dayApps(c.env, c.request, idx, d, c.base);
  if (!labels) throw new ApiError(500, "server_error");

  const a = {
    act, d, openDay, feature, note, days: b.days, who: c.email, at: c.now,
    extra: adminFix ? { admin_fix: 1 } : null, app: null, apps: null, flagId: null, label: "",
  };
  if (act === "bulk_ok") {
    const apps = b.apps;
    if (!Array.isArray(apps) || apps.length < 1 || apps.length > 60) throw bad("apps");
    if (new Set(apps).size !== apps.length) throw bad("apps");
    for (const k of apps) if (typeof k !== "string" || !KEY_RE.test(k) || !labels.has(k)) throw bad("apps");
    a.apps = apps;
  } else if (act === "unflag" && b.flag_id !== undefined && b.flag_id !== null) {
    if (!posInt(b.flag_id)) throw bad("flag_id");
    a.flagId = b.flag_id;
    if (b.app !== undefined && b.app !== null) {
      if (typeof b.app !== "string" || !KEY_RE.test(b.app)) throw bad("app");
      a.app = b.app;
    }
  } else {
    if (typeof b.app !== "string" || !KEY_RE.test(b.app) || !labels.has(b.app)) throw bad("app");
    a.app = b.app;
    a.label = labels.get(b.app) || "";
  }

  if (act === "note_edit") {
    // the note must be THIS day's and THIS app's, still there; only its author or an admin may change its text
    const n = await getNote(c.db, b.note_id);
    if (!n || n.deleted || n.day !== d || n.app !== a.app) throw new ApiError(404, "not_found");
    if (n.who !== c.email && !c.admin) throw new ApiError(403, "forbidden", { why: "not_author", msg: NOT_AUTHOR_MSG });
    a.noteId = n.id;
  }

  const r = await applyAction(c.db, a);
  if (act === "bulk_ok") {
    const states = await getStates(c.db, d, a.apps);
    return json(200, { ok: true, rev: await getRev(c.db), d, changed: r.changed, states });
  }
  const v = await getAppView(c.db, d, r.app, openDay);
  return json(200, { ok: true, rev: v.rev, d, app: r.app, state: v.state, notes: v.notes, flags: v.flags, snoozes: v.snoozes });
}

async function hDecide(c) {
  if (!c.admin) throw new ApiError(403, "admin_only");
  const b = c.body;
  if (!posInt(b.flag_id)) throw bad("flag_id");
  if (typeof b.decision !== "string" || !DECISIONS.has(b.decision)) throw bad("decision");
  const note = normNote(b.note);
  if ((b.decision === "kaam" || b.decision === "band") && !note) throw bad("note");
  // decisions do not need a snapshot: flags live in D1 (log day = open day, else the flag's own day)
  const idx = await getIndex(c.env, c.request, c.base);
  const flag = await decideFlag(c.db, {
    flagId: b.flag_id, decision: b.decision, note, who: c.email, at: c.now,
    logDay: idx && idx.open_day ? idx.open_day : null,
  });
  return json(200, { ok: true, rev: await getRev(c.db), flag });
}

const HANDLERS = { me: hMe, day: hDay, calendar: hCalendar, action: hAction, decide: hDecide };

async function api(request, env, url, rc) {
  const name = url.pathname.slice(PREFIX.length);
  if (!Object.prototype.hasOwnProperty.call(ROUTES, name)) throw new ApiError(404, "not_found");
  const method = ROUTES[name];
  if (request.method !== method) throw new ApiError(405, "method_not_allowed", { allow: method });

  const { email, admin } = await identify(request, env, rc);
  const body = method === "POST" ? await readJsonBody(request, url) : null;
  const st = await storeOf(env, url, rc);

  const db = env.REVIEW_DB;
  if (!db || typeof db.prepare !== "function" || typeof db.batch !== "function") {
    throw new ApiError(500, "misconfigured");
  }
  try {
    await ensureStore(db, st);
  } catch (e) {
    console.error("review-api: schema", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
  return HANDLERS[name]({ request, env, url, email, admin, body, db: storeDb(db, st), base: st ? "/t/" + st : "", now: new Date().toISOString() });
}

// ── Settings saves (/api/config/*; the rules live in config.js) ───────────────────────────────────

async function hConfigStatus(c) {
  return json(200, { server_save: serverSaveReady(c.env), admin: c.admin });
}

/** Admin → strict validation → D1 audit table ready → GitHub commit (the change applied to the repo's file as it is now;
 *  re-read + retry on a conflict) → audit row → {ok, sha}. */
async function hConfigSave(c) {
  if (!c.admin) throw new ApiError(403, "admin_only", { msg: CFG_MSG.admin_only });
  const v = validateSave(c.body);
  const db = c.env.REVIEW_DB;
  if (!db || typeof db.prepare !== "function" || typeof db.batch !== "function") throw new ApiError(500, "misconfigured");
  try {
    await ensureSchema(db);
  } catch (e) {
    console.error("config-api: schema", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
  // ?t=<id>: a partner's own Settings files (t/<id>/config/), saved from its /t/<id>/ page
  const t = c.url.searchParams.get("t");
  if (t !== null && (!TENANT_ID_RE.test(t) || !(await db.prepare("SELECT 1 AS x FROM tenants WHERE id = ?").bind(t).first()))) throw bad("t");
  if (!t && v.ops) v.ops = v.ops.map(({ off, ...op }) => op);   // D17b's `off`: partner files only (the root's has no 🆕 tick)
  const row = { who: c.email, at: c.now, file: t ? t + "/" + v.file : v.file, bytes: 0, result: "ok", commit_sha: null };
  const audit = () => auditSave(db, row, (e) => console.error("config-api: audit", errType(e)));
  let r;
  try {
    const cfg = { ...githubConfig(c.env), dir: t ? "t/" + t + "/config" : "config" };
    const msg = `${v.file} — saved by ${c.email} via dashboard`;
    r = await commitSave(cfg, v, msg);
  } catch (e) {
    row.result = e instanceof ApiError ? e.error : "server_error";
    await audit();
    throw e;
  }
  row.commit_sha = r.sha;
  row.bytes = r.bytes;
  await audit();
  const out = { ok: true, file: v.file, sha: r.sha };
  if (r.commit_url) out.commit_url = r.commit_url;
  return json(200, out);
}

const CONFIG_HANDLERS = { status: hConfigStatus, save: hConfigSave };

async function configApi(request, env, url, rc) {
  const name = url.pathname.slice(CONFIG_PREFIX.length);
  if (!Object.prototype.hasOwnProperty.call(CONFIG_ROUTES, name)) throw new ApiError(404, "not_found");
  const method = CONFIG_ROUTES[name];
  if (request.method !== method) throw new ApiError(405, "method_not_allowed", { allow: method });

  const { email, admin } = await identify(request, env, rc);
  const body = method === "POST" ? await readJsonBody(request, url, CONFIG_MAX_BODY, { msg: CFG_MSG.too_large }) : null;
  return CONFIG_HANDLERS[name]({ request, env, url, email, admin, body, now: new Date().toISOString() });
}

// ── 📌 saved dates (/api/marks; the rules live in db.js) ──────────────────────────────────────

// every answer carries both lists (an older page reads `marks` only)
async function both(db) {
  return { marks: await listMarks(db), compares: await listCompares(db) };
}

async function hMarksList(c) {
  return json(200, { ...(await both(c.db)), me: c.email, admin: c.admin });
}

/** Any logged-in user: a strictly validated mark → D1 (+ its audit row) → {ok, mark, dup, marks, compares}; a body with
 *  before_* / after_* is a custom compare → {ok, compare, dup, marks, compares}. */
async function hMarksAdd(c) {
  if (isCompareBody(c.body)) {
    const v = validateCompare(c.body, c.now);
    const r = await addCompare(c.db, v, c.email, c.now);
    return json(200, { ok: true, compare: r.compare, dup: r.dup, ...(await both(c.db)) });
  }
  const m = validateMark(c.body, c.now);
  const r = await addMark(c.db, m, c.email, c.now);
  return json(200, { ok: true, mark: r.mark, dup: r.dup, ...(await both(c.db)) });
}

/** The author or an admin → marked deleted (+ its audit row) → {ok, id, kind, marks, compares}; {id} alone = a date
 *  mark (an older page's body), {id, kind: "compare"} = a saved compare. */
async function hMarksDelete(c) {
  const { id, kind } = validateDeleteAny(c.body);
  if (kind === "compare") await deleteCompare(c.db, id, c.email, c.admin, c.now);
  else await deleteMark(c.db, id, c.email, c.admin, c.now);
  return json(200, { ok: true, id, kind, ...(await both(c.db)) });
}

async function marksApi(request, env, url, rc) {
  const sub = url.pathname.slice(MARKS_PATH.length);
  if (!Object.prototype.hasOwnProperty.call(MARKS_ROUTES, sub)) throw new ApiError(404, "not_found");
  const allow = MARKS_ROUTES[sub];
  if (!allow.includes(request.method)) throw new ApiError(405, "method_not_allowed", { allow: allow.join(", ") });

  const { email, admin } = await identify(request, env, rc);
  const body = request.method === "POST" ? await readJsonBody(request, url, MAX_BODY, { msg: "Request bahut badi hai" }) : null;
  const st = await storeOf(env, url, rc, admin);
  if (st === ALL_ID && sub !== "/delete" && body && body.app_id !== "*") throw bad("app_id");   // an app's mark goes to its own company's store

  const db = env.REVIEW_DB;
  if (!db || typeof db.prepare !== "function" || typeof db.batch !== "function") {
    throw new ApiError(500, "misconfigured");
  }
  try {
    await ensureStore(db, st);
  } catch (e) {
    console.error("marks-api: schema", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
  const c = { request, env, url, email, admin, body, db: storeDb(db, st), now: new Date().toISOString() };
  if (request.method === "GET") return hMarksList(c);
  return sub === "/delete" ? hMarksDelete(c) : hMarksAdd(c);
}

// ── 📉 CPI level actions (/api/levels; the rules live in levels.js) ─────────────────────────────

async function levelsApi(request, env, url, rc) {
  const sub = url.pathname.slice(LEVELS_PATH.length);
  if (!Object.prototype.hasOwnProperty.call(LEVELS_ROUTES, sub)) throw new ApiError(404, "not_found");
  const method = LEVELS_ROUTES[sub];
  if (request.method !== method) throw new ApiError(405, "method_not_allowed", { allow: method });

  const { email, admin } = await identify(request, env, rc);
  const body = method === "POST" ? await readJsonBody(request, url, MAX_BODY, { msg: "Request bahut badi hai" }) : null;
  const st = await storeOf(env, url, rc), dir = st ? "t/" + st + "/config" : "config";   // a partner's: t/<id>/config/cpi_levels.json
  const now = new Date().toISOString();
  if (method === "GET") return json(200, await levelsList({ env, email, admin, now, dir, st }));
  if (!admin && !st) return json(403, { error: "admin_only", msg: "Sirf admin level badal sakta hai" });
  const db = env.REVIEW_DB;
  if (!db || typeof db.prepare !== "function" || typeof db.batch !== "function") throw new ApiError(500, "misconfigured");
  try {
    await ensureSchema(db);
  } catch (e) {
    console.error("levels-api: schema", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
  // lv_log is shared: a partner's rows carry act "<id>/<act>" (as config_log's file "<id>/<file>"); the root's are as today
  const audit = (row) => auditLevel(db, st ? { ...row, act: st + "/" + row.act } : row, (e) => console.error("levels-api: audit", errType(e)));
  return json(200, await levelsAct({ env, email, admin, body, now, audit, dir, st }));
}

// ── 🔎 Check now answers (/api/checks; the rules live in checks.js) ─────────────────────────────

async function checksApi(request, env, url, rc) {
  const sub = url.pathname.slice(CHECKS_PATH.length);
  // the root company only: there is no ?t= form
  if (!Object.hasOwn(CHECKS_ROUTES, sub) || url.searchParams.has("t")) throw new ApiError(404, "not_found");
  let who;
  try {
    who = await identify(request, env, rc);
  } catch (e) {
    throw e.status === 403 ? new ApiError(404, "not_found") : e;
  }
  if (!who.admin) throw new ApiError(404, "not_found");
  const method = CHECKS_ROUTES[sub];
  if (request.method !== method) throw new ApiError(405, "method_not_allowed", { allow: method });
  if (method === "GET") return json(200, await checksList(env));
  const body = await readJsonBody(request, url, MAX_BODY, { msg: "Request bahut badi hai" });
  const db = env.REVIEW_DB;
  if (!db || typeof db.prepare !== "function" || typeof db.batch !== "function") throw new ApiError(500, "misconfigured");
  try {
    await ensureSchema(db);
  } catch (e) {
    console.error("checks-api: schema", errType(e));
    throw new ApiError(503, "db_unavailable");
  }
  const onAuditError = (e) => console.error("checks-api: audit", errType(e));
  return json(200, await checksMark({ env, email: who.email, body, now: new Date().toISOString(), db, onAuditError }));
}

const DATA_RE = /\.json(\.gz)?$/;
const TREE_PAGE_RE = /^\/t\/([a-z0-9][a-z0-9_-]{0,31})(\/(?:index\.html)?)?$/;
const TREE_RE = /^\/t\/[a-z0-9][a-z0-9_-]{0,31}(\/.*)$/;
const assetAt = (path, url, request) => new Request(new URL(path, url), request);

/**
 * The request ASSETS gets (or a redirect): a partner tree serves only its data files; the page code (CODE_FILES) is
 * always the root copy. Partner host: its own tree under rc.base. Owner host: /t/<id>/ is that partner's page.
 */
function assetRequest(request, url, site, rc) {
  const p = url.pathname;
  if (site.mode === "partner") {
    if (!rc.base || CODE_FILES.has(p)) return request;
    if (!DATA_RE.test(p)) throw new ApiError(404, "not_found");
    return assetAt(rc.base + p + url.search, url, request);
  }
  if (site.mode !== "owner") return request;
  const tm = TREE_PAGE_RE.exec(p);
  if (tm && tm[2] === undefined) return new Response(null, { status: 301, headers: { Location: "/t/" + tm[1] + "/" } });
  if (tm) return assetAt("/", url, request);   // the root index.html (ASSETS maps /index.html to /)
  const tr = TREE_RE.exec(p);
  if (tr && CODE_FILES.has(tr[1])) return assetAt(tr[1], url, request);
  if (tr && !DATA_RE.test(tr[1])) throw new ApiError(404, "not_found");
  return request;
}

// D14: Google returns every partner Connect to the owner host's fixed callback; the signed state names the partner host it
// started on, which must be a partner host now, and the browser goes there unchanged (code + state). Nothing is exchanged
// here: the partner host checks its own Access login, cookie, the state and the host, exactly as before. (D19: sign-in is
// Cloudflare Access now, so there is no Google sign-in callback to relay.)
const RELAY = { "/api/connect/callback": "cn1" };
// Not relayed (null): a bad or old state, or one that does not name a partner host now → the owner's own Connect callback.
async function relay(env, url) {
  const st = await openSigned(env, RELAY[url.pathname], url.searchParams.get("state"));
  if (!st || typeof st.h !== "string" || !(st.x > Date.now() / 1000)) return null;
  const to = await resolveSite(new URL("https://" + st.h + "/"), env).catch(() => null);
  if (!to || to.mode !== "partner" || to.tenant.host !== st.h) return null;
  return new Response(null, { status: 302, headers: { Location: "https://" + st.h + url.pathname + url.search, "Cache-Control": "no-store" } });
}

/** "/team" or under it, as the asset server would read the path (each segment decoded, "//" merged) and in any case. */
const teamPath = (p) => {
  const d = p.split("/").map((x) => { try { return decodeURIComponent(x); } catch { return x; } }).join("/").replace(/\/+/g, "/").toLowerCase();
  return d === "/team" || d.startsWith("/team/");
};

async function route(request, env, ctx) {
  const url = new URL(request.url);
  const p = url.pathname;
  const site = await resolveSite(url, env);
  if (!site) throw new ApiError(404, "not_found");          // unknown host: nothing is served, ASSETS is never asked
  const rc = { site };
  // D19: no Google sign-in anywhere (partner hosts sign in with Cloudflare Access): /auth/* is gone on every host
  if (site.mode !== "legacy" && (p === "/auth" || p.startsWith("/auth/"))) throw new ApiError(404, "not_found");
  if (site.mode === "owner" && Object.hasOwn(RELAY, p) && request.method === "GET") {
    const r = await relay(env, url);
    if (r) return r;
  }
  // D35b: /team is open at the edge (one Cloudflare Access bypass app for that path, R1b) and only the owner host's team gate
  // (team.js) may answer it — legacy mode (it trusts Access in front of everything) never serves a byte under it, however spelled
  if (site.mode === "legacy" && teamPath(p)) throw new ApiError(404, "not_found");
  // D35 (team.js): /team… (the team login + a person's files) and /api/team… (the owner's admin API) on the owner host; null → today's flow
  const tr = site.mode === "owner" ? await teamRoute(request, env, url) : null;
  if (tr) return tr;
  if (site.mode === "partner") {
    let who;
    try {
      who = await partnerWho(request, env, url, site);   // D19 (C-P11): this host's Access JWT + the email in D1, every request
    } catch (e) {
      const nav = (request.method === "GET" || request.method === "HEAD") && !p.startsWith("/api/")
        && (request.headers.get("Accept") || "").includes("text/html");
      if (nav && e instanceof ApiError) return loginPage(e);
      if (e instanceof ApiError && e.status === 401) e.extra = { ...(e.extra || {}), login: true };   // the page reloads: Access asks again
      throw e;
    }
    Object.assign(rc, await partnerView(env, url, site, who));   // {locked, base, off}
    // D15 + D20b: while locked every signed-in role gets the page code (it draws the lock card with the company's name and run lines from
    // /api/me); a partner_admin also gets Connect. Every data file and every other API stays closed: no data byte while locked.
    if (rc.locked && p !== "/api/me" && !CODE_FILES.has(p) && !(who.role === "partner_admin" && p.startsWith("/api/connect/"))) throw new ApiError(404, "not_found");
    const cls = classify(p);
    if (cls === null || cls === "owner" || (cls !== "shared" && rc.off.has(cls))) throw new ApiError(404, "not_found");
    if (request.method !== "GET" && request.method !== "HEAD" && !(who.role === "partner_admin" && CONNECT_WRITES.has(p))) throw new ApiError(403, "read_only");
    rc.who = who;
  } else if (site.mode === "owner" && !p.startsWith("/api/")) {
    try {
      await identify(request, env, rc);
    } catch (e) {
      throw e.status === 401 ? e : new ApiError(404, "not_found");
    }
    if (p === "/sw.js") return assetHeaders(new Response(SW, { headers: { "Content-Type": "text/javascript; charset=utf-8" } }));
  }
  if (p.startsWith("/api/runner/")) return runnerApi(request, env, url, rc, ctx);
  if (p === "/api/me") return meApi(request, env, url, rc);
  if (p.startsWith("/api/admin/")) return adminApi(request, env, url, rc);
  if (p.startsWith("/api/connect/")) return connectApi(request, env, url, rc, ctx);
  if (p.startsWith(PREFIX)) return api(request, env, url, rc);
  if (p.startsWith(CONFIG_PREFIX)) return configApi(request, env, url, rc);
  if (p === MARKS_PATH || p.startsWith(MARKS_PATH + "/")) return marksApi(request, env, url, rc);
  if (p === LEVELS_PATH || p.startsWith(LEVELS_PATH + "/")) return levelsApi(request, env, url, rc);
  if (p === CHECKS_PATH || p.startsWith(CHECKS_PATH + "/")) return checksApi(request, env, url, rc);
  if (p === "/api" || p.startsWith("/api/")) throw new ApiError(404, "not_found");
  if (env && env.ASSETS && typeof env.ASSETS.fetch === "function") {
    const req = assetRequest(request, url, site, rc);
    if (req instanceof Response) return req;
    // the asset server decodes each path segment and merges "//", the checks above read the raw path: an encoded or doubled tree path is never asked
    const ap = new URL(req.url).pathname, dp = ap.split("/").map((s) => { try { return decodeURIComponent(s); } catch { return s; } }).join("/").replace(/\/+/g, "/");
    // case-blind on "/t/<id>": tenant ids are lower case, so a /T/… or /t/BETA/… spelling is never asked either
    const head = dp.split("/", 3).join("/"), lh = head.toLowerCase();
    if ((lh === "/t" || dp.toLowerCase().startsWith("/t/")) && (site.mode === "legacy" || dp !== ap || head !== lh)) throw new ApiError(404, "not_found");
    // allow-list, never trust the asset server: an unlisted quirk (";" params, trailing dot/space trim) can't reach another tree; C-G1 checks real file names pass
    if (/[^A-Za-z0-9._\/-]|\.(\/|$)/.test(dp)) throw new ApiError(404, "not_found");
    // check_<app>.json.gz is the owner's alone: owner-host staff never meet classify(), and no company tree serves it
    if (/\/check_/i.test(dp) && (/^\/t\//i.test(dp) || !(await identify(request, env, rc).catch(() => null))?.admin)) throw new ApiError(404, "not_found");
    let res = await env.ASSETS.fetch(req);
    // the asset server fails now and then on large files: one retry hides a transient 5xx
    if (res.status >= 500 && (req.method === "GET" || req.method === "HEAD")) { res.body?.cancel().catch(() => {}); console.warn("review-api: asset retry", res.status); res = await env.ASSETS.fetch(req); }
    return site.mode === "legacy" ? res : assetHeaders(res, site.mode === "partner" && (p === "/" || p === "/index.html"));   // legacy: untouched, as before
  }
  throw new ApiError(404, "not_found");
}

export default {
  async fetch(request, env, ctx) {
    try {
      return await route(request, env || {}, ctx);
    } catch (e) {
      if (e instanceof ApiError) return errorResponse(e);
      console.error("review-api: error", errType(e));
      return errorResponse(new ApiError(500, "server_error"));
    }
  },
};
