// 🔎 Check now: the owner's answers to its lines (GET /api/checks, POST /api/checks/mark) → config/check_marks.json in the
// PRIVATE repo; the next build reads it. One entry per (app, line), the last answer wins, so the file stays bounded.
// Owner only (index.js). Audited in D1 (config_log). The GitHub token: as config.js, never logged or returned.

import { ApiError } from "./auth.js";
import { githubConfig, readConfig, putConfig, serverSaveReady, auditSave } from "./config.js";
import { realDay } from "./levels.js";

export const CHECKS_FILE = "check_marks";
export const CHECKS_MAX_BYTES = 256 * 1024;
export const CHECKS_RETRIES = 3;
export const CHECKS_CACHE_MS = 30 * 1000;

const APP_RE = /^[0-9a-f]{12}$/;
const EVENT_RE = /^e:[a-z0-9]{2,8}:(.+)$/;
const MONEY_RE = /^(?:stop|half|raise|start):(\*|(?:[A-Z]{2}|\+)(?:\.(?:[A-Z]{2}|\+)){0,39})$/;   // "+" = the small countries together
const TRIAL_RE = /^trial:([1-9]\d{1,2})$/;
const ANSWERS = ["right", "wrong", "ours", "none"];
const TRIAL_ANSWERS = ["t15", "t30", "tend", "none"];

export const CK_MSG = {
  checks_broken: "Jawab wali file kharab hai — kuch save nahi hua, admin ko batao",
  too_large: "Jawab ki file bahut badi ho gayi (256 KB tak)",
};

let cache = null;   // {at, repo, marks}

/** TEST ONLY: drop the per-isolate cache. */
export function _resetChecksForTests() {
  cache = null;
}

const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const invalid = (field) => new ApiError(400, "bad_request", { field, msg: `Galat request (${field})` });
const isTrial = (m) => String(m.line).startsWith("trial:");

function lineOk(line) {
  let m = EVENT_RE.exec(line);
  if (m) return realDay(m[1]);
  m = MONEY_RE.exec(line);
  if (m) return new Set(m[1].split(".")).size === m[1].split(".").length;
  m = TRIAL_RE.exec(line);
  return !!m && +m[1] >= 45 && +m[1] <= 720;
}

/** The request body → {app, line, ans}; strict keys. @throws {ApiError} 400 bad_request with field */
function validateMarkBody(body) {
  for (const k of Object.keys(body)) if (!["app", "line", "ans"].includes(k)) throw invalid(String(k).slice(0, 24));
  const { app, line, ans } = body;
  if (typeof app !== "string" || !APP_RE.test(app)) throw invalid("app");
  if (typeof line !== "string" || !lineOk(line)) throw invalid("line");
  if (!(isTrial(body) ? TRIAL_ANSWERS : ANSWERS).includes(ans)) throw invalid("ans");
  return { app, line, ans };
}

function parseFile(text) {
  if (text === null) return [];   // LIMIT: a GitHub 404 is "no file yet" (see config.js readConfig)
  let j;
  try {
    j = typeof text === "string" ? JSON.parse(text) : null;
  } catch {
    j = null;
  }
  if (!isObj(j) || j.v !== 1 || !Array.isArray(j.marks) || !j.marks.every(isObj)) {
    throw new ApiError(409, "checks_broken", { msg: CK_MSG.checks_broken });
  }
  return j.marks;
}

const shown = (marks) => marks.map(({ app, line, ans, at }) => ({ app, line, ans, at }));   // "by" never leaves

export async function checksList(env) {
  if (!serverSaveReady(env)) return { marks: [] };
  const cfg = githubConfig(env);
  if (!cache || cache.repo !== cfg.repo || Date.now() - cache.at >= CHECKS_CACHE_MS) {
    const marks = parseFile((await readConfig(cfg, CHECKS_FILE)).text);
    cache = { at: Date.now(), repo: cfg.repo, marks };
  }
  return { marks: shown(cache.marks) };
}

/** The new file's text. Over the cap the oldest answers go (never a trial's, never the one being saved). */
function fit(marks, keep) {
  for (;;) {
    const text = JSON.stringify({ v: 1, marks }, null, 1);
    const over = new TextEncoder().encode(text).length - CHECKS_MAX_BYTES;
    if (over <= 0) return { text, marks };
    let gone = 0;
    const rest = marks.filter((m) => {
      if (gone >= over || m === keep || isTrial(m)) return true;
      gone += JSON.stringify(m).length;
      return false;
    });
    if (rest.length === marks.length) throw new ApiError(413, "payload_too_large", { msg: CK_MSG.too_large });
    marks = rest;
  }
}

/** POST /api/checks/mark → {ok, marks}. A conflicting write re-reads the file and applies the answer to the NEW content. */
export async function checksMark({ env, email, body, now, db, onAuditError }) {
  const v = validateMarkBody(body);
  const at = now.slice(0, 19) + "Z";
  const row = { at: now, who: email, file: CHECKS_FILE, bytes: 0, result: "ok", commit_sha: null };
  try {
    const cfg = githubConfig(env);
    for (let attempt = 0; ; attempt++) {
      const cur = await readConfig(cfg, CHECKS_FILE);
      const old = parseFile(cur.text);
      let marks = old.filter((m) => m.app !== v.app || m.line !== v.line);
      if (v.ans === "none") {
        if (marks.length === old.length) return { ok: true, marks: shown(old) };   // nothing to undo: no commit
      } else {
        marks.push({ ...v, by: String(email).toLowerCase(), at });
      }
      const next = fit(marks, v.ans === "none" ? null : marks[marks.length - 1]);
      row.bytes = new TextEncoder().encode(next.text).length;
      let r;
      try {
        r = await putConfig(cfg, CHECKS_FILE, next.text, `check_marks — ${v.ans} by ${email} via dashboard`, cur.sha);
      } catch (e) {
        if (e instanceof ApiError && e.error === "github_conflict" && attempt < CHECKS_RETRIES) continue;
        throw e;
      }
      row.commit_sha = r.sha;
      cache = { at: Date.now(), repo: cfg.repo, marks: next.marks };
      await auditSave(db, row, onAuditError);
      return { ok: true, marks: shown(next.marks) };
    }
  } catch (e) {
    row.result = e instanceof ApiError ? e.error : "server_error";
    await auditSave(db, row, onAuditError);
    throw e;
  }
}
