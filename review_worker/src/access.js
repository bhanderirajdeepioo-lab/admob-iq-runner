// D19 (plan D19 · C-P11, C-P13, C-P14): every partner host sits behind its own Cloudflare Access app — the email one-time
// PIN, as the finance site — whose one reusable policy lists that partner's active users and the owners (ADMIN_EMAILS).
// Access is the first lock, never the only one: tenant.js still checks each partner request's Access JWT (this app's aud)
// and the email against D1.
//
// Secret CF_ACCESS_TOKEN (Access apps + policies write, Access users read) + vars CF_ACCOUNT_ID and ACCESS_OTP_IDP (the
// account's email one-time PIN login method: every app this file makes allows that one only, C-P11; the token cannot read
// login methods, so the id comes from config). Nothing here logs or returns the token, an email or an id: an HTTP status
// (+ Cloudflare's numeric error code), a fixed step name or an error type only.
//
// Guard (C-P14): the token can change ANY Access app of the account (Cloudflare cannot limit "make an app" to some apps), so
// this file only ever writes (1) a new app + policy for a host that is a tenant's host in D1, inside the owner host's zone and
// never an owner host, and (2) the app + policy it made for that host: same name and domain, the policy linked to that one
// app only, covering that host only, ids kept in tenant_access. Anything else (any other app covering the host — as its
// domain, another hostname, a destination with a path or a wildcard — a name, a hostname or a link that is not ours) is
// refused: nothing is written, and the reason is kept on the tenant's row for the owner's panel and logged.
// D35 widens this by exactly one object: (3) the team login policy TEAM_POLICY_ID (made and linked by the owner by hand, R1;
// never made, linked or deleted here), only ever PUT with the owners + active team people, and only after reading it back:
// name "team login: <owner host>", allow, reusable, used by one app — and that one app (of the account's every app) covers
// exactly the owner host (its domain, every hostname and every destination; no path, no other host). Else refused, the same way.

import { ApiError } from "./auth.js";
import { CF_API, ownerHosts } from "./tenant.js";   // used at call time only (tenant.js imports this file)

export const SEAT_LIMIT = 50, SEAT_WARN = 45;   // Zero Trust free plan; plan D19 (3): the owner's warning line from 45 seats
const SESSION = "720h";                         // one OTP login lasts 30 days, as the finance site (the Worker checks every request)
const PREFIX = "partner login: ";               // the name of each app and policy this file makes: "partner login: <host>"
const HOST_RE = /^[a-z0-9-]+(\.[a-z0-9-]+)+$/;
const ID_RE = /^[0-9a-f-]{32,36}$/i;            // a Cloudflare uuid
const AUD_RE = /^[A-Za-z0-9_-]{16,64}$/;        // an Access audience tag
const IDP_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;   // a login method's uuid
const SEATS_TTL_MS = 10 * 60 * 1000;

export const accessName = (host) => PREFIX + host;
export const accessOn = (env) => !!(env && env.CF_ACCESS_TOKEN && env.CF_ACCOUNT_ID);

let seatsCache = null;   // {at, used}

/** TEST ONLY: forget the seat count of this isolate. */
export function _resetAccessForTests() {
  seatsCache = null;
}

class Refused extends Error {}   // the guard said no: nothing was written

/** One Cloudflare API call under /accounts/<id>/access/ → its JSON (any 2xx: a create answers 201), else throws
 *  Error("net" | "http_<status>[:<Cloudflare error code>]") with .status. */
async function cf(env, method, path, body) {
  let r, j = null;
  try {
    r = await fetch(`${CF_API}/accounts/${encodeURIComponent(env.CF_ACCOUNT_ID)}/access/${path}`, {
      method, redirect: "manual", signal: AbortSignal.timeout(15000),
      headers: { Authorization: "Bearer " + env.CF_ACCESS_TOKEN, ...(body ? { "Content-Type": "application/json" } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    j = await r.json().catch(() => null);
  } catch {
    throw new Error("net");
  }
  if (!r.ok || !j || j.success !== true) {
    const code = j && Array.isArray(j.errors) && j.errors[0] && Number.isInteger(j.errors[0].code) ? ":" + j.errors[0].code : "";
    throw Object.assign(new Error("http_" + r.status + code), { status: r.status });
  }
  return j;
}

/** Every item of a paged list (Cloudflare's result_info.total_pages; without it a short page is the last), ≤ `max` pages. */
async function every(env, path, per, max) {
  const out = [];
  for (let page = 1; page <= max; page++) {
    const j = await cf(env, "GET", `${path}?per_page=${per}&page=${page}`);
    const list = Array.isArray(j.result) ? j.result : [], pages = Number(j.result_info && j.result_info.total_pages);
    out.push(...list);
    if (pages ? page >= pages : list.length < per) {
      const total = Number(j.result_info && j.result_info.total_count);
      if (total > out.length) throw new Error("short");   // a page size cut below what was asked: never decide on part of a list
      return out;
    }
  }
  throw new Error("pages");
}

/** The hostnames app `a` covers (its domain, other hostnames, destinations), lower case, without scheme, port or path. */
const hostsOf = (a) => [a.domain, ...(Array.isArray(a.self_hosted_domains) ? a.self_hosted_domains : []),
  ...(Array.isArray(a.destinations) ? a.destinations.map((d) => d && d.uri) : [])]
  .filter((u) => typeof u === "string" && u).map((u) => u.toLowerCase().replace(/^[a-z][a-z0-9+.-]*:\/\//, "").split(/[/:?#]/)[0]);

/** Does hostname `p` (Cloudflare allows * wildcards) cover `host`? Wide on purpose: a doubt counts as covered (refused). */
function covers(p, host) {
  if (!p.includes("*")) return p === host;
  const s = p.split("*"), head = s[0], tail = s[s.length - 1];
  return host.length >= head.length + tail.length && host.startsWith(head) && host.endsWith(tail);
}

/** The host of tenant row `t`, only if it may have an Access app: a tenant host, inside the owner host's zone, not an owner host. */
function guardHost(env, t) {
  const owners = ownerHosts(env), real = owners.find((h) => h !== "localhost"), zone = real ? real.slice(real.indexOf(".") + 1) : "";
  if (!t || typeof t.host !== "string" || !HOST_RE.test(t.host) || owners.includes(t.host) || !zone || !t.host.endsWith("." + zone)) {
    throw new Refused("host");
  }
  return t.host;
}

const policyBody = (name, emails) => ({ name, decision: "allow", include: emails.map((email) => ({ email: { email } })) });

/** Throws Refused unless app `appId` is ours for `host` (covering it alone) and its one policy is `policyId`, ours and linked
 *  to it alone. → the app as Cloudflare has it now. */
async function checkOurs(env, host, appId, policyId) {
  const a = (await cf(env, "GET", "apps/" + encodeURIComponent(appId))).result || {};
  const pol = Array.isArray(a.policies) ? a.policies : [];
  if (a.name !== accessName(host) || a.domain !== host || !hostsOf(a).every((h) => h === host) || pol.length !== 1 || !pol[0]
    || pol[0].id !== policyId) throw new Refused("app");
  const p = (await cf(env, "GET", "policies/" + encodeURIComponent(policyId))).result || {};
  if (p.name !== accessName(host) || p.decision !== "allow" || p.reusable !== true || p.app_count !== 1) throw new Refused("policy");
  return a;
}

/** Our app already on `host` (a row lost, or an earlier Add cut short) → its ids; none → null; any other app covering
 *  `host` in any way → Refused (the account's every app is read: 12 on 4 Dec, one page). */
async function findOurs(env, host) {
  const hits = (await every(env, "apps", 1000, 5)).filter((a) => a && hostsOf(a).some((p) => covers(p, host)));
  if (!hits.length) return null;
  if (hits.length !== 1 || hits[0].name !== accessName(host) || hits[0].domain !== host) throw new Refused("other_app");   // never touched
  const a = hits[0], pol = Array.isArray(a.policies) ? a.policies : [];
  if (pol.length !== 1 || !pol[0] || !ID_RE.test(String(pol[0].id || ""))) throw new Refused("app");
  await checkOurs(env, host, a.id, pol[0].id);
  if (!ID_RE.test(String(a.id || "")) || !AUD_RE.test(String(a.aud || ""))) throw new Error("app_reply");
  return { app_id: a.id, policy_id: pol[0].id, aud: a.aud };
}

/** A new policy, then a new app using it (OTP login only); if the app fails, the new policy is deleted again (best effort). */
async function make(env, host, emails) {
  const idp = String(env.ACCESS_OTP_IDP || "").trim();
  if (!IDP_RE.test(idp)) throw new Refused("idp");   // C-P11: never an app that offers another login method of the account
  const p = (await cf(env, "POST", "policies", policyBody(accessName(host), emails))).result || {};
  if (!ID_RE.test(String(p.id || ""))) throw new Error("policy_reply");
  try {
    const a = (await cf(env, "POST", "apps", {
      type: "self_hosted", name: accessName(host), domain: host, destinations: [{ type: "public", uri: host }],
      session_duration: SESSION, app_launcher_visible: false, allowed_idps: [idp], auto_redirect_to_identity: true,
      policies: [{ id: p.id, precedence: 1 }],
    })).result || {};
    if (!ID_RE.test(String(a.id || "")) || !AUD_RE.test(String(a.aud || ""))) throw new Error("app_reply");
    return { app_id: a.id, policy_id: p.id, aud: a.aud };
  } catch (e) {
    await cf(env, "DELETE", "policies/" + encodeURIComponent(p.id)).catch(() => console.error("access: cleanup failed"));
    throw e;
  }
}

const MSG = {
  guard_host: "Ye address Access ke liye nahi (sirf owner wale zone ka partner address) — kuch nahi badla",
  guard_other_app: "Is address pe Cloudflare Access me pehle se kisi aur ka app hai — chhua nahi, haath se dekho",
  guard_app: "Is address ka Access app hamare banaye jaisa nahi mila (naam / address / policy) — chhua nahi, haath se dekho",
  guard_policy: "Is address ki Access policy hamari banayi jaisi nahi mili (ya kisi aur app se bhi judi hai) — chhua nahi, haath se dekho",
  guard_emails: "Login list khaali hai (ADMIN_EMAILS?) — Access ko kuch nahi bheja",
  guard_idp: "Worker config me OTP login method ka id (ACCESS_OTP_IDP) nahi — naya Access app nahi banaya",
};
export const msgOf = (why) => MSG[why] || `Cloudflare Access me OTP login set/update nahi hua (${why}) — 🔄 dobara dabao`;

/**
 * Make (or find again) the Access app of tenant `id` and set its policy to `emails` (accessEmails). Returns "ok", or "manual"
 * when there is no token (the host then stays closed: no aud). Throws ApiError 502 access_failed {why, msg}; the reason is
 * kept on the tenant's row (sync_error) for the owner's panel.
 */
export async function ensureAccess(env, db, id, emails) {
  if (!accessOn(env)) return "manual";
  const now = new Date().toISOString();
  let step = "read", host = null;
  try {
    const t = await db.prepare("SELECT id, host FROM tenants WHERE id = ?").bind(id).first();
    host = guardHost(env, t);
    if (!Array.isArray(emails) || !emails.length) throw new Refused("emails");
    const row = await db.prepare("SELECT host, app_id, policy_id, aud FROM tenant_access WHERE tenant_id = ?").bind(id).first();
    if (row && row.app_id) {
      if (row.host !== host) throw new Refused("host");
      step = "check";
      // our app deleted by hand → found / made again below; else its aud as Cloudflare has it (a stale row heals here)
      const a = await checkOurs(env, host, row.app_id, row.policy_id).catch((e) => { if (e.status === 404) return null; throw e; });
      if (a) {
        if (!AUD_RE.test(String(a.aud || ""))) throw new Error("app_reply");
        if (a.aud !== row.aud) await db.prepare("UPDATE tenant_access SET aud = ? WHERE tenant_id = ?").bind(a.aud, id).run();   // logins heal even if the PUT fails
        step = "sync";
        await cf(env, "PUT", "policies/" + encodeURIComponent(row.policy_id), policyBody(accessName(host), emails));
        await db.prepare("UPDATE tenant_access SET synced_at = ?, sync_error = NULL WHERE tenant_id = ?").bind(now, id).run();
        return "ok";
      }
    }
    step = "find";
    let ids = await findOurs(env, host);
    if (ids) {
      step = "sync";
      await cf(env, "PUT", "policies/" + encodeURIComponent(ids.policy_id), policyBody(accessName(host), emails));
    } else {
      step = "make";
      ids = await make(env, host, emails);
    }
    await db.prepare("INSERT INTO tenant_access (tenant_id, host, app_id, policy_id, aud, made_at, synced_at, sync_error) VALUES (?,?,?,?,?,?,?,NULL) "
      + "ON CONFLICT(tenant_id) DO UPDATE SET host=excluded.host, app_id=excluded.app_id, policy_id=excluded.policy_id, aud=excluded.aud, "
      + "made_at=excluded.made_at, synced_at=excluded.synced_at, sync_error=NULL")
      .bind(id, host, ids.app_id, ids.policy_id, ids.aud, now, now).run();
    return "ok";
  } catch (e) {
    const why = e instanceof Refused ? "guard_" + e.message : step + ":" + String((e && e.message) || "error").slice(0, 40);
    console.error("access:", why);   // a fixed step + reason code, never the token, an email or an id (C-P14 health line)
    if (host) {
      await db.prepare("INSERT INTO tenant_access (tenant_id, host, made_at, sync_error) VALUES (?,?,?,?) "
        + "ON CONFLICT(tenant_id) DO UPDATE SET sync_error = excluded.sync_error").bind(id, host, now, why).run()
        .catch(() => console.error("access: row"));
    }
    throw new ApiError(502, "access_failed", { why, msg: msgOf(why) });
  }
}

// ── D35: the team login policy (guard object 3 above) ──────────────────────────────────────────────
const TEAM_PREFIX = "team login: ";   // the policy's name: "team login: <owner host>" (R1, made by the owner by hand)
const TEAM_MSG = {
  off: "Team login band hai (Cloudflare policy nahi juda)",
  manual: "Team login list update nahi hoti — Worker me Cloudflare Access ka token nahi hai",
  never: "Team login list abhi Cloudflare ko nahi bheji — 🔄 dabao",
  guard_host: "Owner address (OWNER_HOSTS) nahi mila — team login list nahi bheji",
  guard_policy: "Team login ki Cloudflare policy hamari jaisi nahi mili (naam / Allow / reusable / sirf ek app) — chhua nahi, haath se dekho",
  guard_app: "Team login policy wala app sirf owner address ka nahi mila (ya ek se zyada app) — chhua nahi, haath se dekho",
  guard_emails: MSG.guard_emails,
};
const teamMsg = (why) => TEAM_MSG[why] || `Cloudflare Access me team login list update nahi hui (${why}) — 🔄 dobara dabao`;

/** The 👥 Team page's sync line {state: off | manual | ok | error, msg?, at?}: from the config, else the last sync (rv_meta team_sync). */
export async function teamAccessState(env, db) {
  if (!env.TEAM_POLICY_ID) return { state: "off", msg: TEAM_MSG.off };
  if (!accessOn(env)) return { state: "manual", msg: TEAM_MSG.manual };
  let s = null;
  try {
    s = JSON.parse(await db.prepare("SELECT v FROM rv_meta WHERE k = 'team_sync'").first("v"));
  } catch (e) {
    if (!(e instanceof SyntaxError)) throw e;
  }
  if (!s || typeof s !== "object") return { state: "error", msg: TEAM_MSG.never };
  return s.state === "ok" ? { state: "ok", at: s.at } : { state: "error", msg: teamMsg(s.why), at: s.at };
}

/**
 * Set the team login policy to `emails` (the owners + active team people) → its sync line (teamAccessState's shape); never
 * throws. Writes only PUT policies/<TEAM_POLICY_ID>, after the guard's checks; a refusal or failure writes nothing to
 * Cloudflare, keeps its reason in rv_meta team_sync and logs a fixed code (never the token, an email or an id).
 */
export async function teamAccess(env, db, emails) {
  if (!env.TEAM_POLICY_ID) return { state: "off", msg: TEAM_MSG.off };
  if (!accessOn(env)) return { state: "manual", msg: TEAM_MSG.manual };
  const id = String(env.TEAM_POLICY_ID).trim(), at = new Date().toISOString();
  let step = "read", out;
  try {
    const host = ownerHosts(env).find((h) => h !== "localhost");
    if (!host) throw new Refused("host");
    if (!ID_RE.test(id)) throw new Refused("policy");
    if (!Array.isArray(emails) || !emails.length) throw new Refused("emails");
    const p = (await cf(env, "GET", "policies/" + encodeURIComponent(id))).result || {};
    if (p.name !== TEAM_PREFIX + host || p.decision !== "allow" || p.reusable !== true || p.app_count !== 1) throw new Refused("policy");
    step = "apps";
    const apps = (await every(env, "apps", 1000, 5)).filter((a) => a && Array.isArray(a.policies) && a.policies.some((x) => x && x.id === id));
    const a = apps[0] || {};
    const names = [...(Array.isArray(a.self_hosted_domains) ? a.self_hosted_domains : []), ...(Array.isArray(a.destinations) ? a.destinations.map((d) => d && d.uri) : [])];
    if (apps.length !== 1 || a.domain !== host || !names.every((h) => h === host)) throw new Refused("app");   // exact: no path, port or other host
    step = "sync";
    await cf(env, "PUT", "policies/" + encodeURIComponent(id), policyBody(TEAM_PREFIX + host, emails));
    out = { at, state: "ok" };
  } catch (e) {
    const why = e instanceof Refused ? "guard_" + e.message : step + ":" + String((e && e.message) || "error").slice(0, 40);
    console.error("access: team", why);   // a fixed step + reason code only
    out = { at, state: "error", why };
  }
  await db.prepare("INSERT INTO rv_meta (k, v) VALUES ('team_sync', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(JSON.stringify(out)).run()
    .catch(() => console.error("access: team row"));
  return out.state === "ok" ? { state: "ok", at } : { state: "error", msg: teamMsg(out.why), at };
}

/**
 * Zero Trust seats in use (an Access login or the WARP app), for the whole account: finance, learn and the other Access
 * sites count too (C-P13). 10 min per isolate. Throws ApiError 502 seats_failed {why, msg}: the page then shows a red line.
 */
export async function seatCount(env) {
  if (seatsCache && Date.now() - seatsCache.at < SEATS_TTL_MS) return seatsCache.used;
  let why = "no_token";
  try {
    if (!accessOn(env)) throw new Error(why);
    // shortcut: stops at 20 000 users (the free plan has 50 seats); more → an error line
    const used = (await every(env, "users", 1000, 20)).filter((u) => u && (u.access_seat === true || u.gateway_seat === true)).length;
    seatsCache = { at: Date.now(), used };
    return used;
  } catch (e) {
    why = String((e && e.message) || "error").slice(0, 40);
    console.error("access: seats", why);
    throw new ApiError(502, "seats_failed", { why, msg: `Cloudflare se login seats ki ginti nahi padh paaye (${why})` });
  }
}
