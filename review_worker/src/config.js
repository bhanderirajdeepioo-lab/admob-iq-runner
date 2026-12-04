// Settings saves through the dashboard Worker: POST /api/config/save and GET /api/config/status.
//
// The Settings screen (account names, app names, app selection), the forecast start dates and the Baseline approvals
// commit config/<file>.json to the PRIVATE repo through here: index.js verifies the Access login (JWT), the same-origin
// JSON POST rules and the admin list, this file validates strictly and commits with the Worker's own GITHUB_TOKEN (a
// Cloudflare Secret that only the owner sets) to the repo named by the CONFIG_REPO var.
//
// The page never sends a file, only the CHANGE, and the Worker applies it to the file as it is in the repo at that
// moment (commitSave): a page's copy is from the last build (or empty when its load failed), so a whole file from it
// would undo every save made since. 💱 fx_month: {v: 1, op: {m, rate}}; the other five: {v: 1, ops: [{path, value}]}.
//
// Secrets: the token is only ever placed in the Authorization header of the GitHub request. It is never logged and
// never returned, and no GitHub response body is passed on: only a validated commit sha / commit URL and the file's own
// content are read from it (the content is validated before anything is written).

import { ApiError } from "./auth.js";

export const CONFIG_FILES = ["account_names", "app_names", "selected_apps", "approved_ranges", "forecast_starts", "fx_month"];
export const CONFIG_MAX_BYTES = 256 * 1024;        // every file, as written (JSON.stringify(obj, null, 1), UTF-8)
export const GH_USER_AGENT = "admob-iq-dashboard";
export const GH_RETRIES = 3;                       // 409 / 422 on the PUT → re-read the file, apply the change again, up to 3 times

const GH_API = "https://api.github.com";
const PUB_RE = /^pub-\d{1,24}$/;
const APP_RE = /^ca-app-pub-(\d{1,24})~\d{1,24}$/;
const REPO_RE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\/[A-Za-z0-9._-]{1,100}$/;
const SHA_RE = /^[0-9a-f]{40}$/;
const COMMIT_URL_RE = /^https:\/\/github\.com\/[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+\/commit\/[0-9a-f]{40}$/;
export const CTRL_RE = /[\u0000-\u001F\u007F-\u009F\u202A-\u202E\u2066-\u2069]/;
const CTRL_RE_G = new RegExp(CTRL_RE.source, "g");
const REPO_PLACEHOLDER = "owner/private-repo";   // the value in wrangler.example.toml (an unedited copy saves nothing)

/** Hinglish toast text for every config-save error (the page shows it with the HTTP status). */
export const CFG_MSG = {
  admin_only: "Sirf admin settings badal sakta hai",
  token_missing: "GitHub token abhi Cloudflare me nahi daala",
  repo_missing: "Config repo (CONFIG_REPO) abhi Cloudflare me set nahi",
  github_auth: "GitHub token expire/galat",
  github_forbidden: "Token ko repo me likhne ki permission nahi",
  github_conflict: "Kisi aur ne abhi save kiya — dobara try karo",
  github_unavailable: "GitHub se jud nahi paaye — thodi der baad try karo",
  too_large: "File bahut badi hai (256 KB tak)",
  broken: "kharab hai — kuch save nahi hua, admin ko batao",       // after "config/<file>.json "
  old_page: "Ye page purana hai — page reload karo, phir dobara save karo",
};

// ── config (vars + secret) ──────────────────────────────────────────────────────────────────────

function repoOf(env) {
  const r = String((env && env.CONFIG_REPO) || "").trim();
  return REPO_RE.test(r) && r.toLowerCase() !== REPO_PLACEHOLDER ? r : null;
}

function tokenOf(env) {
  const t = env && env.GITHUB_TOKEN;
  return typeof t === "string" && t.trim() ? t.trim() : null;
}

/** GET /api/config/status: can this Worker save (token + repo set)? */
export function serverSaveReady(env) {
  return Boolean(tokenOf(env) && repoOf(env));
}

/** {token, repo} or 503 with the Hinglish reason (token first: that is the one the owner must add). */
export function githubConfig(env) {
  const token = tokenOf(env);
  if (!token) throw new ApiError(503, "token_missing", { msg: CFG_MSG.token_missing });
  const repo = repoOf(env);
  if (!repo) throw new ApiError(503, "repo_missing", { msg: CFG_MSG.repo_missing });
  return { token, repo };
}

// ── validation (400 with a Hinglish reason; the size cap is 413) ─────────────────────────────────

const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const show = (s) => JSON.stringify(String(s).replace(CTRL_RE_G, "").slice(0, 48));
const invalid = (msg) => new ApiError(400, "bad_request", { field: "content", msg });

function checkName(v, max) {
  if (typeof v !== "string" || CTRL_RE.test(v) || !v.trim()) return false;
  const n = [...v].length;
  return n >= 1 && n <= max;
}

function vAccountNames(c) {
  if (!isObj(c)) throw invalid("account_names ek object hona chahiye: {\"pub-…\": \"naam\"}");
  for (const [k, v] of Object.entries(c)) {
    if (!PUB_RE.test(k)) throw invalid(`Account id galat: ${show(k)} (pub-<digits> hona chahiye)`);
    if (!checkName(v, 60)) throw invalid(`${show(k)} ka naam 1–60 akshar ka text hona chahiye`);
  }
}

function vAppNames(c) {
  if (!isObj(c)) throw invalid("app_names ek object hona chahiye: {\"ca-app-pub-…~…\": \"naam\"}");
  for (const [k, v] of Object.entries(c)) {
    if (!APP_RE.test(k)) throw invalid(`App id galat: ${show(k)} (ca-app-pub-<digits>~<digits> hona chahiye)`);
    if (!checkName(v, 80)) throw invalid(`${show(k)} ka naam 1–80 akshar ka text hona chahiye`);
  }
}

function vSelectedApps(c) {
  if (!isObj(c) || Object.keys(c).length !== 1 || !isObj(c.accounts)) {
    throw invalid("selected_apps me sirf \"accounts\" (object) hona chahiye");
  }
  for (const [acc, a] of Object.entries(c.accounts)) {
    if (!PUB_RE.test(acc)) throw invalid(`Account id galat: ${show(acc)} (pub-<digits> hona chahiye)`);
    const keys = isObj(a) ? Object.keys(a).sort().join(",") : "";
    if (keys !== "decided,selected" || typeof a.decided !== "boolean" || !Array.isArray(a.selected)) {
      throw invalid(`${show(acc)}: sirf decided (true/false) aur selected (app id list) chahiye`);
    }
    for (const id of a.selected) {
      const m = typeof id === "string" ? APP_RE.exec(id) : null;
      if (!m) throw invalid(`${show(acc)} me app id galat: ${show(id)}`);
      if ("pub-" + m[1] !== acc) throw invalid(`App ${show(id)} account ${show(acc)} ki nahi hai (publisher id alag)`);
    }
  }
}

const METS = ["ctr", "match", "show", "ecpm"];
const rangeOk = (r) => Array.isArray(r) && r.length === 2 && r.every((x) => typeof x === "number" && Number.isFinite(x))
  && r[0] <= r[1];

// every range approvals.py reads from d: {k: {range: [lo, hi]} | [lo, hi]} (flat: {k: [lo, hi]}); one null bound or a
// reversed pair there stops the build's whole approvals step, so it never gets written
function vRanges(where, d, flat) {
  for (const k of METS) {
    const v = d[k];
    const r = flat || Array.isArray(v) ? v : isObj(v) ? v.range : null;
    if (r && !rangeOk(r)) throw invalid(`${where} ${k}: range galat — do number chahiye, low <= high`);
    if (isObj(v)) vAt(`${where} ${k}`, v);
  }
}

// approvals.py compares approved_at with a "YYYY-MM" text: anything else stops the build's whole approvals step
function vAt(where, o) {
  if (o.approved_at != null && typeof o.approved_at !== "string") throw invalid(`${where}: approved_at galat — "YYYY-MM" text chahiye`);
}

function vApprovedRanges(c) {
  // The shape is owned by admob_iq/engine/approvals.py, old flat entries included; its ranges are checked where it reads them.
  if (!isObj(c) || Object.keys(c).length !== 1 || !isObj(c.placements)) {
    throw invalid("approved_ranges me sirf \"placements\" (object) hona chahiye");
  }
  for (const [uid, p] of Object.entries(c.placements)) {
    if (!uid || uid.length > 200 || CTRL_RE.test(uid)) throw invalid(`Placement id galat: ${show(uid)}`);
    if (!isObj(p)) throw invalid(`Placement ${show(uid)} ek object hona chahiye`);
    vAt(`Placement ${show(uid)}`, p);                // (an old flat entry's: every metric of it reads this one)
    for (const f of ["metrics", "range", "countries"]) {
      if (p[f] !== undefined && !isObj(p[f])) throw invalid(`Placement ${show(uid)}: "${f}" object hona chahiye`);
    }
    if ("metrics" in p) vRanges(`Placement ${show(uid)}`, p.metrics, false);
    else vRanges(`Placement ${show(uid)}`, p.range || {}, true);
    for (const [cc, cv] of Object.entries(p.countries || {})) {
      if (!isObj(cv)) throw invalid(`Placement ${show(uid)}: country ${show(cc)} object hona chahiye`);
      if ("metrics" in cv && !isObj(cv.metrics)) throw invalid(`Placement ${show(uid)}: country ${show(cc)} "metrics" object hona chahiye`);
      vRanges(`Placement ${show(uid)} · ${show(cc)}`, "metrics" in cv ? cv.metrics : cv, !("metrics" in cv));
    }
  }
}

const DAY_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

function vForecastStarts(c) {
  // 🔮 the start of an app's real run for the forecast (the trial days before it left out): {app id: "YYYY-MM-DD"}
  if (!isObj(c)) throw invalid("forecast_starts ek object hona chahiye: {\"ca-app-pub-…~…\": \"YYYY-MM-DD\"}");
  for (const [k, v] of Object.entries(c)) {
    if (!APP_RE.test(k)) throw invalid(`App id galat: ${show(k)} (ca-app-pub-<digits>~<digits> hona chahiye)`);
    const m = typeof v === "string" ? DAY_RE.exec(v) : null;
    const d = m ? new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])) : null;
    if (!m || !d || d.getUTCFullYear() !== +m[1] || d.getUTCMonth() !== +m[2] - 1 || d.getUTCDate() !== +m[3]
        || +m[1] < 2015 || +m[1] > 2100) {
      throw invalid(`${show(k)} ki start date galat: YYYY-MM-DD chahiye`);
    }
  }
}

const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;
export const FX_MONTH_MAX = 600;                   // months a map (50 years)
const fxRateOk = (r) => typeof r === "number" && Number.isFinite(r) && r >= 50 && r <= 200;

function vFxMonth(c) {
  // 💱 one $→₹ rate per month (admob_iq/value_build.fx_month_table): {v: 1, sheet: {"YYYY-MM": ₹ per $}, manual: {…}}
  if (!isObj(c)) throw invalid("fx_month ek object hona chahiye: {\"v\": 1, \"sheet\": {…}, \"manual\": {…}}");
  for (const k of Object.keys(c)) {
    if (k !== "v" && k !== "sheet" && k !== "manual") throw invalid(`fx_month me sirf v / sheet / manual: ${show(k)} nahi`);
  }
  if (c.v !== undefined && c.v !== 1) throw invalid("fx_month: v sirf 1 ho sakta hai");
  for (const part of ["sheet", "manual"]) {
    if (c[part] === undefined) continue;
    if (!isObj(c[part])) throw invalid(`fx_month: "${part}" object hona chahiye: {"YYYY-MM": rate}`);
    const rows = Object.entries(c[part]);
    if (rows.length > FX_MONTH_MAX) throw invalid(`fx_month: "${part}" me ${FX_MONTH_MAX} mahine tak`);
    for (const [m, r] of rows) {
      if (!MONTH_RE.test(m)) throw invalid(`fx_month: mahina galat ${show(m)} (YYYY-MM chahiye)`);
      if (!fxRateOk(r)) throw invalid(`fx_month: ${show(m)} ka rate 50–200 (₹ per $) ka number hona chahiye`);
    }
  }
}

/** The Settings change: {v: 1, op: {m: "YYYY-MM", rate: ₹ per $ (50–200) | null = remove that month's manual rate}}. */
function vFxOp(c) {
  const op = isObj(c) && c.v === 1 && Object.keys(c).length === 2 && isObj(c.op) ? c.op : null;
  if (!op || Object.keys(op).sort().join(",") !== "m,rate") {
    throw invalid("fx_month: sirf ek badlav bhejo — {\"v\": 1, \"op\": {\"m\": \"YYYY-MM\", \"rate\": rate ya null}}");
  }
  if (typeof op.m !== "string" || !MONTH_RE.test(op.m)) throw invalid(`fx_month: mahina galat ${show(op.m)} (YYYY-MM chahiye)`);
  if (op.rate !== null && !fxRateOk(op.rate)) throw invalid(`fx_month: ${show(op.m)} ka rate 50–200 (₹ per $) ka number hona chahiye`);
  return { m: op.m, rate: op.rate };
}

/**
 * The file as it is in the repo now (readConfig's text; null = none yet: {v: 1, sheet: {}, manual: {}}) with the one
 * month's manual rate set / removed; its sheet and every other month untouched → the text to commit.
 * @throws {ApiError} 409 config_broken (the file there is not a valid fx_month: nothing is written) · 400 (the merged
 *   file fails the same strict check, e.g. over FX_MONTH_MAX months)
 */
export function mergeFxMonth(text, op) {
  let cur = text === null ? { v: 1, sheet: {}, manual: {} } : undefined;
  if (!cur) {
    try {
      cur = JSON.parse(text);
      vFxMonth(cur);
    } catch {
      throw new ApiError(409, "config_broken", { msg: `config/fx_month.json ${CFG_MSG.broken}` });
    }
  }
  const manual = { ...(cur.manual || {}) };
  if (op.rate === null) delete manual[op.m];
  else manual[op.m] = op.rate;
  const next = { v: 1, ...cur, manual };
  vFxMonth(next);
  return JSON.stringify(next, null, 1);
}

const VALIDATORS = {
  account_names: vAccountNames, app_names: vAppNames, selected_apps: vSelectedApps, approved_ranges: vApprovedRanges,
  forecast_starts: vForecastStarts, fx_month: vFxMonth,
};

export const OPS_MAX = 2000;                       // one "Approve all": 4 metrics × ~250 countries + the placement's own 4
const PATH_BAD = new Set(["__proto__", "prototype", "constructor"]);
const EMPTY = { account_names: "{}", app_names: "{}", forecast_starts: "{}", selected_apps: '{"accounts":{}}',
  approved_ranges: '{"placements":{}}' };          // a file that does not exist yet

/** The change for the other five files: {v: 1, ops: [{path: [key, … 1–6], value: JSON | null = delete that key,
 *  keep?: true = set only when the key is not there yet; off?: see mergeOps}]}. A whole file (an old cached page) is refused:
 *  written over the newest file it would undo every save since its build. */
function vOps(c, file) {
  const ops = isObj(c) && c.v === 1 && Object.keys(c).length === 2 && Array.isArray(c.ops) ? c.ops : null;
  if (!ops) throw invalid(CFG_MSG.old_page);
  if (!ops.length || ops.length > OPS_MAX) throw invalid(`Ek save me 1–${OPS_MAX} badlav`);
  for (const op of ops) {
    const ks = isObj(op) ? Object.keys(op).sort().join(",") : "";
    const off = ks === "off,path,value" && file === "selected_apps" && Array.isArray(op.path) && op.path.length === 2 && isObj(op.value)
      && Array.isArray(op.off) && op.off.every((x) => typeof x === "string" && APP_RE.test(x));
    const p = ks === "path,value" || off || (ks === "keep,path,value" && op.keep === true && op.value !== null) ? op.path : null;
    if (!Array.isArray(p) || !p.length || p.length > 6
        || !p.every((k) => typeof k === "string" && k.length >= 1 && k.length <= 200 && !PATH_BAD.has(k))) {
      throw invalid(`Galat badlav: ${show(JSON.stringify(isObj(op) ? op.path : op) ?? "")}`);
    }
  }
  return ops;
}

/**
 * The file as it is in the repo now (readConfig's text; null = none yet) with the ops applied in order (null = delete
 * that key; missing objects on the way are made) → the text to commit; everything the ops do not name stays as it is.
 * D17b `off` (a partner's selected_apps account: the app rows that page shows unticked): an app the file selects now and
 * the page did not untick stays selected — a 🆕 app ticked after the page's build was never a row there.
 * @throws {ApiError} 409 config_broken (the file there fails its own check: nothing is written) · 400 (the result
 *   fails it) · 413 (the result is over CONFIG_MAX_BYTES)
 */
export function mergeOps(file, text, ops) {
  let cur;
  try {
    cur = JSON.parse(text === null ? EMPTY[file] : text);
    VALIDATORS[file](cur);
  } catch {
    throw new ApiError(409, "config_broken", { msg: `config/${file}.json ${CFG_MSG.broken}` });
  }
  for (const { path, value, keep, off } of ops) {
    let o = cur;
    for (const k of path.slice(0, -1)) {
      if (!Object.hasOwn(o, k)) {
        if (value === null) {                        // deleting under a key that is not there: nothing to do
          o = null;
          break;
        }
        o[k] = {};
      }
      o = o[k];
      if (!isObj(o)) throw invalid(`Galat badlav: ${show(path.join(" › "))} ke andar object nahi hai`);
    }
    if (o === null) continue;
    const last = path[path.length - 1];
    if (value === null) delete o[last];
    else if (off && isObj(o[last]) && o[last].decided === true && Array.isArray(o[last].selected) && value.decided === true && Array.isArray(value.selected)) {
      o[last] = { ...value, selected: [...value.selected, ...o[last].selected.filter((x) => !off.includes(x) && !value.selected.includes(x))] };
    } else if (!(keep && Object.hasOwn(o, last))) o[last] = value;   // keep: a range saved since this page loaded stays
  }
  VALIDATORS[file](cur);
  const out = JSON.stringify(cur, null, 1);
  if (new TextEncoder().encode(out).length > CONFIG_MAX_BYTES) throw new ApiError(413, "payload_too_large", { msg: CFG_MSG.too_large });
  return out;
}

/**
 * The request body {file, content} → {file, op} (fx_month's one change) or {file, ops}: applied to the repo's file at
 * commit time (commitSave).
 * @throws {ApiError} 400 bad_request (Hinglish reason in msg)
 */
export function validateSave(body) {
  for (const k of Object.keys(body)) {
    if (k !== "file" && k !== "content") throw new ApiError(400, "bad_request", { field: "body" });
  }
  const file = body.file;
  if (typeof file !== "string" || !Object.prototype.hasOwnProperty.call(VALIDATORS, file)) {
    throw new ApiError(400, "bad_request", { field: "file", msg: "Galat file — " + CONFIG_FILES.join(" / ") + " me se ek" });
  }
  return file === "fx_month" ? { file, op: vFxOp(body.content) } : { file, ops: vOps(body.content, file) };
}

// ── GitHub contents API ─────────────────────────────────────────────────────────────────────────

function b64utf8(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

async function discard(res) {
  try {
    if (res && res.body) await res.body.cancel();
  } catch {
    /* ignore */
  }
}

/** Only the status of a failed GitHub call is kept (never its body). */
function ghError(status) {
  const x = { gh_status: status || 0 };
  if (status === 401) return new ApiError(502, "github_auth", { ...x, msg: CFG_MSG.github_auth });
  if (status === 403 || status === 404) return new ApiError(502, "github_forbidden", { ...x, msg: CFG_MSG.github_forbidden });
  if (status === 409 || status === 422) return new ApiError(409, "github_conflict", { ...x, msg: CFG_MSG.github_conflict });
  return new ApiError(502, "github_unavailable", { ...x, msg: CFG_MSG.github_unavailable });
}

async function gh(cfg, url, method, payload) {
  const headers = {
    Authorization: "Bearer " + cfg.token,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": GH_USER_AGENT,
  };
  if (payload) headers["Content-Type"] = "application/json";
  try {
    return await fetch(url, { method, headers, body: payload ? JSON.stringify(payload) : undefined });
  } catch {
    throw ghError(0);   // network failure; the thrown error (which could mention the request) is dropped
  }
}

/**
 * Read config/<file>.json as it is NOW → apply the change (fx_month: mergeFxMonth; the others: mergeOps) → ONE PUT on
 * that sha; a 409 / 422 (someone saved in between) re-reads it and applies the change again on the new content (up to
 * GH_RETRIES), so another save — or a sheet committed after the page's build — is never written over.
 * @returns {Promise<{sha: string|null, commit_url: string|null, bytes: number}>}
 * @throws {ApiError} as readConfig / putConfig / mergeFxMonth / mergeOps
 */
export async function commitSave(cfg, v, message) {
  for (let attempt = 0; ; attempt++) {
    const cur = await readConfig(cfg, v.file);
    const text = v.op ? mergeFxMonth(cur.text, v.op) : mergeOps(v.file, cur.text, v.ops);
    try {
      return { ...(await putConfig(cfg, v.file, text, message, cur.sha)), bytes: new TextEncoder().encode(text).length };
    } catch (e) {
      if (e instanceof ApiError && e.error === "github_conflict" && attempt < GH_RETRIES) continue;
      throw e;
    }
  }
}

/**
 * D17b: a ticked 🆕 app joins its account's `selected` list in this Settings dir when that account is decided (an
 * undecided one already shows every app that is not 🆕): the Settings file as it is now, never a page's copy; nothing to
 * add → no commit. A 409 / 422 (someone saved in between) reads it again, as commitSave does.
 * @returns {Promise<string|null>} the commit sha, or null when nothing was written
 */
export async function selectApp(cfg, account, app, message) {
  for (let attempt = 0; ; attempt++) {
    const cur = await readConfig(cfg, "selected_apps");
    const a = JSON.parse(mergeOps("selected_apps", cur.text, [])).accounts[account];   // mergeOps: the file's own check first
    if (!a || !a.decided || a.selected.includes(app)) return null;
    const text = mergeOps("selected_apps", cur.text, [{ path: ["accounts", account, "selected"], value: [...a.selected, app] }]);
    try {
      return (await putConfig(cfg, "selected_apps", text, message, cur.sha)).sha;
    } catch (e) {
      if (e instanceof ApiError && e.error === "github_conflict" && attempt < GH_RETRIES) continue;
      throw e;
    }
  }
}

/** Base64 (as the contents API returns it, with line breaks) → UTF-8 text. */
function utf8b64(b64) {
  const bin = atob(String(b64).replace(/\s+/g, ""));
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}

/**
 * Read config/<file>.json from CONFIG_REPO: {text, sha} — {text: null, sha: null} when the file does not exist yet.
 * A file the contents API cannot hand back as text (no base64 content) → {text: undefined, sha}: the caller decides.
 * @throws {ApiError} 502 github_auth / github_forbidden / github_unavailable
 */
export async function readConfig(cfg, file) {
  const url = `${GH_API}/repos/${cfg.repo}/contents/${cfg.dir || "config"}/${file}.json`;
  const res = await gh(cfg, url, "GET");
  if (res.status === 404) {
    // LIMIT: GitHub 404 is read as "no file yet"; a wrong repo / branch or a token without access answers 404 too (not told apart)
    await discard(res);
    return { text: null, sha: null };
  }
  if (res.status !== 200) {
    await discard(res);
    throw ghError(res.status);
  }
  let j = null;
  try {
    j = await res.json();
  } catch {
    j = null;
  }
  if (!isObj(j) || typeof j.sha !== "string" || !SHA_RE.test(j.sha)) throw ghError(502);
  let text;
  try {
    text = j.encoding === "base64" && typeof j.content === "string" ? utf8b64(j.content) : undefined;
  } catch {
    text = undefined;
  }
  return { text, sha: j.sha };
}

/**
 * ONE PUT of `text` to config/<file>.json against the blob sha it was built on (null = a new file). No retry here: a
 * 409 / 422 (the file changed in between) is thrown as github_conflict, so the caller can re-read and rebuild its
 * text on the new content (an append-only file is never overwritten with an older copy).
 * @returns {Promise<{sha: string|null, commit_url: string|null}>}
 */
export async function putConfig(cfg, file, text, message, sha) {
  const url = `${GH_API}/repos/${cfg.repo}/contents/${cfg.dir || "config"}/${file}.json`;
  const content = b64utf8(text);
  const res = await gh(cfg, url, "PUT", sha ? { message, content, sha } : { message, content });
  if (res.status === 200 || res.status === 201) {
    let j = null;
    try {
      j = await res.json();
    } catch {
      j = null;
    }
    const commit = isObj(j) && isObj(j.commit) ? j.commit : {};
    return {
      sha: typeof commit.sha === "string" && SHA_RE.test(commit.sha) ? commit.sha : null,
      commit_url: typeof commit.html_url === "string" && COMMIT_URL_RE.test(commit.html_url) ? commit.html_url : null,
    };
  }
  await discard(res);
  throw ghError(res.status);
}

// ── audit (D1 table config_log; created by db.js SCHEMA / MIGRATIONS[3]) ─────────────────────────

/** Append one save attempt. Never throws: a failed audit write must not hide a commit that already happened. */
export async function auditSave(db, row, onError) {
  try {
    await db.prepare("INSERT INTO config_log (who, at, file, bytes, result, commit_sha) VALUES (?, ?, ?, ?, ?, ?)")
      .bind(row.who, row.at, row.file, row.bytes, row.result, row.commit_sha || null)
      .run();
  } catch (e) {
    if (onError) onError(e);
  }
}
