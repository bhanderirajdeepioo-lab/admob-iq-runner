# Review API (Cloudflare Worker + D1)

The dashboard's **Review** tab shows one card per app per day. The cards themselves are static files built by
the refresh robot (`site/review/…`). This Worker stores what people **do** with them — `✅ Reviewed`, `📝 Note`,
`🚩 Important · Re-review` flags (per app or per feature), `🔁 Kal dobara dekho`, `💤 Pata hai` snoozes, and the
admin's decisions on flags — in a Cloudflare D1 database, so every device and every teammate sees the same state.

The same Worker also saves the dashboard's **settings** (account names, app names, the app selection and the
Baseline approvals — `config/*.json` in the private repo) for admins, with its own GitHub token, so nobody has to keep
a GitHub token in the browser any more (see [Settings saves](#settings-saves-apiconfig)).

It also keeps the team's **📌 saved dates** of the Uninstall tab's "📅 Any date" tab (compare any date: a date the
team names, e.g. "Banner ad hataya", for one app or every app) and its **saved custom compares** (two date ranges,
Pehle vs Baad) — see [Saved dates](#saved-dates-apimarks).

No runtime dependencies: WebCrypto, `fetch`, `DecompressionStream` and the D1 binding only.

```
src/index.js   routing, validation, CSRF, response headers; everything that is not /api/* goes to the static site
src/auth.js    Cloudflare Access JWT verification (fails closed)
src/db.js      D1 schema (created automatically), every query and state rule (the review and the 📌 saved dates)
src/config.js  Settings saves: strict validation of the four config files, the GitHub contents-API write, the audit row
schema.sql     the same DDL as db.js (documentation; a test keeps them equal)
test/          node:test suites, a D1 fake over node:sqlite, test-only JWT helpers, devkeys.mjs (local e2e keys)
```

## Request flow and security model

```
browser ──► Cloudflare Access (edge login) ──► Worker
                                                 ├─ /api/review/*  verify the Access JWT again → D1 (REVIEW_DB)
                                                 ├─ /api/config/*  verify the Access JWT again → admin? → GitHub (config/*.json)
                                                 │                 + one audit row in D1 (config_log)
                                                 ├─ other /api/*   404
                                                 └─ everything else → static dashboard (ASSETS), unchanged
```

- **Access at the edge is not trusted alone.** Every `/api/review/*` request must carry the Access JWT
  (`Cf-Access-Jwt-Assertion` header, else the `CF_Authorization` cookie). `auth.js` verifies it itself:
  RS256 only (no `none`/`HS*`), signature against the team JWKS (`https://<team>.cloudflareaccess.com/cdn-cgi/access/certs`,
  cached 10 min, one forced refetch per 30 s for an unknown `kid`), `iss`, `aud`, `exp`/`nbf`/`iat` (60 s skew) and
  a required `email`. Anything missing or wrong → `401`; missing config → `500`; JWKS unreachable → `503`. No data
  is ever served on any of these paths.
- **"Who"** on every action is the verified, lower-cased Access email. Nobody can act as someone else.
- **CSRF:** POSTs need `Content-Type: application/json` and an `Origin` equal to the request's own origin; bodies
  are capped at 8 KiB (`/api/config/save`: 264 KiB, for a file of up to 256 KiB). No `Access-Control-*` (CORS) header is ever sent, and `OPTIONS` → `405`.
- **Logs:** the Worker never logs emails, notes, app names or money — errors log only their type.
- Every API response: `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  `X-Robots-Tag: noindex`, `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'` (the static
  dashboard's `_headers` forbid framing too, so no other site can put the Review buttons under a clickjacking overlay).

### Why `workers_dev` and `preview_urls` stay `false`

Access protects the **custom domain**. A `*.workers.dev` URL or a preview URL would serve the same Worker (and the
same static dashboard) **without** Access in front of it. The API would still refuse requests without a valid JWT,
but the static files would be public. Without these two lines every `wrangler deploy` turns `workers_dev` back on,
so they must stay in the file.

## Configuration (private repo `wrangler.toml` — placeholders here, real values only in the private repo)

```toml
name = "admob-iq"
main = "worker/index.js"
compatibility_date = "2024-09-23"

workers_dev = false
preview_urls = false

[assets]
directory = "./site"
binding = "ASSETS"
run_worker_first = ["/api/*"]

[[d1_databases]]
binding = "REVIEW_DB"
database_name = "admob-review"
database_id = "REVIEW_DB_ID"

[vars]
ACCESS_TEAM_DOMAIN = "ACCESS_TEAM_DOMAIN"     # e.g. <team>.cloudflareaccess.com (no https://)
ACCESS_AUD = "ACCESS_AUD"                     # the Access application's AUD tag
ADMIN_EMAILS = "owner@example.test"           # comma list; only these can decide 🚩 flags and save Settings
CONFIG_REPO = "owner/private-repo"            # Settings saves: the PRIVATE repo ("owner/name") that holds config/*.json

# GITHUB_TOKEN is a Secret, set only by the owner in the Cloudflare dashboard — NEVER in this file.
```

`wrangler.example.toml` holds the same block with comments. The refresh robot copies `review_worker/src/` into the
private repo's `worker/` folder on every run (only when `src/package.json` is there, every file passes
`node --check` — without that file newer Node versions let a broken ES module pass the check — and `index.js` really
imports, so a missing module or export never reaches the Workers build); until the private
`wrangler.toml` has `main = "worker/index.js"` that code is inert. If the build system rejects the array form of
`run_worker_first`, `run_worker_first = true` is also safe: the Worker forwards every non-`/api/` request to
`ASSETS` unchanged.

- **Admins:** `ADMIN_EMAILS` (comma or space separated, case-insensitive). Only admins can decide flags
  (`👍 Theek hai` · `🛠 Kaam do` · `⛔ Band karo` · `✅ Kaam ho gaya`), correct older days and save Settings.
  Everyone the Access policy lets in can review.
- **Open day:** the Worker reads `site/review/index.json` through the `ASSETS` binding (the same file the page
  reads). Writes go to its `open_day`; other days get `403 day_closed` (admins may still fix `ok`/`note`/`note_edit`/
  `undo`/`bulk_ok` on an older snapshot day from History). The page's "Aaj ka review" sends `live: true`: if a newer
  snapshot opened while the page was open, that click gets `409 day_moved` (+ `open_day`) instead of landing on
  yesterday. With no index yet, every action POST gets `409 review_not_started`.
- **`ACCESS_JWKS_JSON` is TEST-ONLY.** It is honoured only when the request itself is for `localhost`,
  `127.0.0.1` or `[::1]` (wrangler dev, node tests); on any other host it is ignored and the real team JWKS is
  fetched. Never put it in the private `wrangler.toml`.

## Database

- **No manual migration:** the Worker creates its tables (`rv_meta`, `rv_state`, `rv_actions`, `rv_notes`,
  `rv_flags`, `rv_snoozes`, `config_log`, `cmp_marks`, `cmp_marks_log`, `cmp_ranges`, `cmp_ranges_log`, `lv_log`) on the
  first request of each isolate (`CREATE … IF NOT EXISTS`, idempotent) and records `schema_version` (now 6). A new database
  gets the current DDL directly; an older one is upgraded by `MIGRATIONS` in `db.js` (2: `rv_flags.dec_day` /
  `done_day`, the review day of a flag decision; 3: `config_log`, the audit of Settings saves; 4: `cmp_marks` +
  `cmp_marks_log`, the 📌 saved dates and their audit; 5: `cmp_ranges` + `cmp_ranges_log`, the saved custom compares
  — new tables only; 6: `lv_log`, the audit of the CPI level actions). Every migration only adds: the review, config and saved-date data stay as they are.
- `rv_actions` is append-only (the "who did what" history); every write adds its row in the same transaction.
- **Backup / undo:** D1 Time Travel can restore the database to any minute of the last 30 days (Workers Paid;
  7 days on the Free plan) with `wrangler d1 time-travel restore <db> --timestamp=…`, run by the operator.
  Rolling back the Worker (or the review feature) never deletes D1 data.
- **Stays inside the D1 Free limits:** at most ~25 D1 statements per request, cold start included (Free allows
  50 and counts every statement of a batch), whatever the group size of `✅ Sab reviewed` (`bulk_ok` expands its
  keys inside SQLite with `json_each`), and ≤ 100 bound parameters per statement. The page polls `day` every
  60 s; that read uses indexes only for the open day (`test/limits.test.js` guards the budget).

## API (all JSON, all under `/api/review/`)

| Method | Path | What |
|---|---|---|
| GET | `me` | `{email, admin, open_day, go_live, server_time}` |
| GET | `day?d=YYYY-MM-DD` | the day's states, notes, flags (incl. carried-over open ones), snoozes, `prev.kal`, log, `rev` |
| GET | `calendar?from=&to=` | per-day counts for History (≤ 400 days) |
| POST | `action` | `{d, act, app?, feature?, note?, days?, apps?, flag_id?, note_id?, live?}` — `ok, note, note_edit, kal, flag, unflag, undo, snooze, unsnooze, bulk_ok` |
| POST | `decide` | admin only: `{flag_id, decision: theek|kaam|band|done, note}` (note required for kaam / band) |

Errors: `{"error": code, "msg": "<short Hinglish>", "why"?, "field"?}` with 400 / 401 / 403 / 404 / 405 / 409 /
413 / 415 / 500 / 503.

`note_edit` (`{d, act: "note_edit", app, note_id, note}`) changes the text of one note of that day and app: only its
author or an admin (else `403 forbidden`, `why: "not_author"`), on the open day — or by an admin on an older day, as a
History admin fix. The old row is only marked deleted and the new text is a new row (the log row's `ref` is the edited
note), so no text is ever lost; a note already gone → `404`, gone between the check and the write → `409 note_gone`.

## Settings saves (`/api/config/*`)

The Settings screen (account names, the app picker, the 💱 $ rate), the ✏️ app rename, the 🔮 forecast start date and
the Baseline approvals write `config/<file>.json` in the **private** repo. The page sends only its **change** to this
Worker; the Worker applies it to the file as it is in the repo at that moment and commits it with its own token. (The
page's copy is from the last build, or empty when its load failed, so a whole file from it would undo every save made
since — a whole file is refused.) There is no browser-token path any more: a network error says
`Save fail (network) — dobara try karo`.

| Method | Path | What |
|---|---|---|
| GET | `status` | `{server_save, admin}` — `server_save` = `GITHUB_TOKEN` and `CONFIG_REPO` are set. A non-admin sees the save buttons off. |
| POST | `save` | `{file, content}` → `{ok: true, file, sha, commit_url?}` (admins only); `content` is the change (below) |

- **Who:** the same Access JWT check as the Review API, then `ADMIN_EMAILS`; anyone else gets
  `403 "Sirf admin settings badal sakta hai"`. Same CSRF rules (JSON only, same-origin `Origin`).
- **The change:** `fx_month` takes `{"v": 1, "op": {"m": "YYYY-MM", "rate": ₹ per $ | null}}`; the other five take
  `{"v": 1, "ops": [{"path": [key, …], "value": JSON | null}, …]}` — each op sets the key at `path` (1–6 non-empty
  keys of at most 200 characters, never `__proto__` / `prototype` / `constructor`; missing objects on the way are
  made) or deletes it (`null`); `"keep": true` sets it only when the key is not there yet (an Approve's country
  snapshot never replaces a country range saved since the page loaded); 1–2000 ops, applied in order, are one commit
  (one "Approve all" with its countries).
  Anything else, a whole file included, is `400` (`Ye page purana hai — page reload karo, …`).
- **Files** (`file` → `config/<file>.json`): the file as it is now must pass its own check (else
  `409 config_broken`, `config/<file>.json kharab hai — kuch save nahi hua, admin ko batao`, nothing written); the
  result of the change is validated strictly (else `400` with a Hinglish reason) and, as written
  (`JSON.stringify(file, null, 1)`), is at most 256 KiB (else `413`):
  - `account_names`: `{"pub-<digits>": "name, 1–60 characters"}`;
  - `app_names`: `{"ca-app-pub-<digits>~<digits>": "name, 1–80 characters"}`;
  - `selected_apps`: `{"accounts": {"pub-<digits>": {"decided": bool, "selected": ["ca-app-pub-<digits>~<digits>", …]}}}`
    — every selected app must belong to that publisher;
  - `approved_ranges`: `{"placements": {…}}` (the shape belongs to `admob_iq/engine/approvals.py`, old flat entries
    included); every range it reads must be two finite numbers with low ≤ high, and an `approved_at` must be text
    (one empty box saved as `null` used to stop the build's whole approvals step);
  - `forecast_starts`: `{"ca-app-pub-<digits>~<digits>": "YYYY-MM-DD"}`;
  - `fx_month`: `{"v": 1, "sheet": {"YYYY-MM": rate}, "manual": {…}}`, rates 50–200, at most 600 months each.
- **The write:** GitHub contents API on `CONFIG_REPO` with `User-Agent: admob-iq-dashboard`: GET the file (404 = a new
  file) → apply the change → PUT on that sha with the commit message `<file> — saved by <email> via dashboard`. A
  `409`/`422` answer means someone saved in between: the file is read again and the change applied to the new content,
  up to 3 times.
- **Errors** (`msg` is what the page shows, with the HTTP status):

  | Case | HTTP | `error` | `msg` |
  |---|---|---|---|
  | `GITHUB_TOKEN` not set | 503 | `token_missing` | `GitHub token abhi Cloudflare me nahi daala` |
  | `CONFIG_REPO` not set | 503 | `repo_missing` | `Config repo (CONFIG_REPO) abhi Cloudflare me set nahi` |
  | GitHub 401 | 502 | `github_auth` | `GitHub token expire/galat` |
  | GitHub 403 / 404 | 502 | `github_forbidden` | `Token ko repo me likhne ki permission nahi` |
  | still 409/422 after 3 retries | 409 | `github_conflict` | `Kisi aur ne abhi save kiya — dobara try karo` |
  | any other GitHub failure | 502 | `github_unavailable` | `GitHub se jud nahi paaye — thodi der baad try karo` |

  GitHub failures also carry `gh_status` (GitHub's HTTP status). Nothing else from a GitHub response is passed on.
- **Audit:** every admin save whose change has the right shape appends one row to D1 `config_log`
  (`who, at, file, bytes, result, commit_sha`; `result` = `ok` or the error code above).
- **The token:** `GITHUB_TOKEN` is a Cloudflare **Secret** that only the owner sets (Worker → Settings → Variables
  and Secrets → type *Secret*). Never put it in `wrangler.toml` or any file. Use a fine-grained token limited to the
  private config repo with **Contents: Read and write** only. The Worker never logs it and never returns it; a test
  checks every response and every console line.

## Saved dates (`/api/marks`)

The Uninstall tab's 📦 Update impact card compares any date the owner picks (the build precomputes every app × date).
A date can be saved with a name, for that app or for every app (`"*"`), and the whole team sees it.

| Method | Path | What |
|---|---|---|
| GET | `/api/marks` | `{marks: [{id, app_id, date, name, who, at}], compares: [{id, app_id, before_from, before_to, after_from, after_to, name, who, at}], me, admin}` — every live mark (newest date first) and saved compare (newest Baad first) |
| POST | `/api/marks` | `{app_id, date, name}` → `{ok: true, mark, dup, marks, compares}` — any logged-in user; the same app + date + name saved again (by anyone) is the same mark (`dup: true`, nothing written) |
| POST | `/api/marks` | `{app_id, name, before_from, before_to, after_from, after_to}` → `{ok: true, compare, dup, marks, compares}` — a custom compare (any `before_*` / `after_*` key makes the body one); the same rules, its own `dup` |
| POST | `/api/marks/delete` | `{id}` (a date mark — the body every older page sends) or `{id, kind: "compare"}` → `{ok: true, id, kind, marks, compares}` — its author or an admin (else `403`); gone already → `404` |

- **Same rules as the Review API:** the Access JWT verified here (`401`), JSON + same-origin `Origin` (`415` / `403`),
  ≤ 8 KiB bodies (`413`), no CORS headers.
- **Validation** (`400` with `field` and a Hinglish `msg`): `app_id` = `ca-app-pub-<digits>~<digits>` or `"*"`;
  `date` = a real calendar date of the last 400 days (IST, today included); `name` = 1–80 characters after NFC +
  trim, with no control or bidi character (refused, never silently stripped). At most 2,000 live marks (`409`).
  A compare (`field: "ranges"`): four real dates of the last 1,500 days (IST), `before_from ≤ before_to <
  after_from ≤ after_to`, each range at most 400 days; at most 2,000 live compares (`409`).
- **Backward compatible:** an older page reads `marks` only and sends the same bodies as before; `compares` and
  `kind` are new, optional fields.
- **Stored:** `cmp_marks` keeps who saved a mark and when; a delete only marks the row (`deleted_by`, `deleted_at`).
  Every add / delete appends one row to the append-only `cmp_marks_log` in the same transaction. Compares: the same in
  `cmp_ranges` / `cmp_ranges_log` (their own ids).
- The page works without this API (a static host, the Worker down): the comparison is drawn as usual, the 📌 list
  says it could not be read and 💾 Save says why it failed.

## CPI level actions (`/api/levels`)

The 📉 CPI vs eCPM screen's History tab lists every level (each one the exact value of named days) and lets an admin
change them. One click = one action appended to `config/cpi_levels.json` in `CONFIG_REPO` (the same `GITHUB_TOKEN`
Secret as Settings); the next build applies it (`admob_iq/cpi_build.py`, ≈ 1–1½ hours). The file is append-only and
is **not** one of the Settings files (a whole-file save could rewrite the action log).

| Method | Path | What |
|---|---|---|
| GET | `/api/levels` | admin: `{actions: [{id, at, by, act, app, fam, …}], me, admin, server_save}` — the file through the contents API, cached 30 s per isolate; anyone else `403` (the page then shows the history read-only) |
| POST | `/api/levels/act` | admin: one action → `{ok: true, action, actions, commit_url?}`; `by` = the verified Access email (never the body), `at` = server time, `id` = `a-<12 random hex>` |

- **Actions:** `set` (`app`, `fam`, `from`, and `days` [first, last] *or* `value`), `rollback` (`level` = an earlier
  row's `L-<10 hex>`, `from`), `reject` (`level` of an automatic acceptance; applies from the start of that alarm),
  `accept` (`proposal` {`day`, `days`}, `from`), `auto` (`from`: back to the automatic rule), `undo` (`ref` = an
  action id; unknown / already undone / an undo → `409`). `note` optional on all.
- **Validation** (`400` + `field` + Hinglish `msg`): only the act's own keys; `app` = `ca-app-pub-<digits>~<digits>`;
  `fam` one of the 9 app families; dates real `YYYY-MM-DD`, not after today (IST), not older than 1,500 days; `days`
  7–120 days, first ≤ last ≤ `from`; `value` a number > 0 and < 1e9; `note` ≤ 200 characters after NFC + trim, no
  control / bidi character (refused).
- **The write:** GET content + sha → a damaged file is `409 levels_broken` (nothing written) → append → PUT with that
  sha → on `409` / `422` re-read and append to the **new** content (a concurrent action is never lost), up to 3
  times, then `409 github_conflict`. The file after the append ≤ 256 KiB (`413`).
- **Audit:** D1 `lv_log` (schema v6, append-only): at, who, act, app, fam, action id, result, commit sha.
- Same request rules as everywhere: Access JWT (`401`), JSON + same-origin `Origin`, ≤ 8 KiB, no CORS, `OPTIONS` →
  `405`; errors reuse the Settings messages (`token_missing`, `repo_missing`, `github_auth`, …).

## Tests

```bash
cd review_worker
npm test              # = node --test "test/*.test.js"   (Node ≥ 22.5 for node:sqlite; no npm install needed)
npm run check         # node --check on every src/*.js
```

The tests run the real Worker entry against a D1 fake over `node:sqlite` and sign JWTs with an RSA key generated
in the test (valid, expired, wrong `aud`/`iss`/`kid`, bad signature, `alg` confusion, missing header, …).
`test/config.test.js` covers Settings saves against a fake GitHub (mocked `fetch`): admin only, CSRF, validation of
each file, the ops merge (applied to the file as it is now, `keep`, a whole file refused), the re-read and re-apply on
409/422, the error mapping, the audit row, and that the token never leaks.
`test/marks.test.js` covers the saved dates: auth, CSRF / body rules, validation, add / list / delete (author,
another user, admin), `"*"` marks, concurrent saves / deletes, the audit rows and the v3 → v4 migration.
`test/levels.test.js` covers the CPI level actions: admin only, CSRF / body rules, every validator, the append on a
fake GitHub, the conflict re-read + re-append, a broken file, undo rules, `by` from the login, the `lv_log` row, the
read cache and that the token never leaks.
`test/repo.test.js` also runs the robot's sync step — read straight from `.github/workflows/refresh.yml` — under
`bash -eo pipefail` in seven states (folder missing, remote-only, syntax error, parses but does not link, no
`package.json`, ok, no node) and
scans this folder for anything that looks like a private value. From the repo root:
`node --test "review_worker/test/*.test.js"` (a bare directory argument does not work on Node ≥ 22).

## Local development (no Cloudflare account, nothing remote)

```bash
node test/devkeys.mjs > devkeys.json     # throwaway key pair + tokens {owner, team, expired}; localhost only
```

Make a local `wrangler.toml` next to a built `site/` (with `site/review/…`) and a copy of `src/` as `worker/`:
use `ACCESS_TEAM_DOMAIN = "team.example.test"`, `ACCESS_AUD = "aud-test"`, `ADMIN_EMAILS = "owner@example.test"`,
a dummy `database_id`, and `ACCESS_JWKS_JSON = '<devkeys.json .jwks_line>'`. Then:

```bash
WRANGLER_SEND_METRICS=false npx wrangler@4 dev --local --port 8787 --persist-to ./.state
curl -s -H "Cf-Access-Jwt-Assertion: $(jq -r .tokens.owner devkeys.json)" localhost:8787/api/review/me
```

To try Settings saves locally, add `CONFIG_REPO` to the local `wrangler.toml` and a **throwaway** token to a
`.dev.vars` file next to it (`GITHUB_TOKEN = "…"`, wrangler's local-secrets file; without it `status` says
`server_save: false` and `save` answers 503).

Only `--local`: never `--remote`, never `wrangler deploy` from a laptop — the private repo's push deploys.
The local `wrangler.toml`, `.dev.vars`, `worker/`, `devkeys.json`, `.state/` and `.wrangler/` are git-ignored (the local D1 in
`.state/` holds whatever notes / flags / app names you clicked — never commit it). Better still, keep the whole
local setup outside this repo.
