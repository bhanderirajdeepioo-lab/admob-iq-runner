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
run_worker_first = true

[[d1_databases]]
binding = "REVIEW_DB"
database_name = "admob-review"
database_id = "REVIEW_DB_ID"

[vars]
ACCESS_TEAM_DOMAIN = "ACCESS_TEAM_DOMAIN"     # e.g. <team>.cloudflareaccess.com (no https://)
ACCESS_AUD = "ACCESS_AUD"                     # the Access application's AUD tag
ADMIN_EMAILS = "owner@example.test"           # comma list; only these can decide 🚩 flags and save Settings
CONFIG_REPO = "owner/private-repo"            # Settings saves: the PRIVATE repo ("owner/name") that holds config/*.json
OWNER_HOSTS = "OWNER_HOSTS"                   # comma list of the Access-protected owner hosts; no valid host = legacy mode
GOOGLE_SIGNIN_CLIENT_ID = "GOOGLE_SIGNIN_CLIENT_ID"   # the EXISTING Google OAuth web client id (never a new client)
RUNNER_REPO_ID = "RUNNER_REPO_ID"             # numeric id of the public runner repo, quoted (a string: a bare number → 500 misconfigured); GitHub OIDC pins it (a var, not a secret)

# GITHUB_TOKEN, GOOGLE_SIGNIN_CLIENT_SECRET and SESSION_KEY are Secrets, set only by the owner in the Cloudflare
# dashboard — NEVER in this file. DARPAN_LINK_KEY (optional Secret, D33 below) too.
```

`wrangler.example.toml` holds the same block with comments. The refresh robot copies `review_worker/src/` into the
private repo's `worker/` folder on every run (only when `src/package.json` is there, every file passes
`node --check` — without that file newer Node versions let a broken ES module pass the check — and `index.js` really
imports, so a missing module or export never reaches the Workers build); until the private
`wrangler.toml` has `main = "worker/index.js"` that code is inert. `run_worker_first = true` is required for partner
hosts: the Worker must gate every asset, not only `/api/*` (each asset hit is one Worker request). Partner trees
(`site/t/<id>/`) need `run_worker_first = true` too: without it they would be served without any gate.

### Owner hosts, partner hosts, legacy mode

- **Legacy mode** — `OWNER_HOSTS` has no valid hostname (empty, a placeholder, junk): the Worker behaves exactly as
  before partner hosts existed. No tenant lookups in D1, assets pass through untouched, `/api/admin/*` is 404 and
  `/api/me` has `admin_api: false`, so the live page shows no Partners & Users panel until `OWNER_HOSTS` is set.
  Legacy relies on Cloudflare Access at the edge, so it must never serve a partner host: once partner sign-in is
  configured (`SESSION_KEY` or `GOOGLE_SIGNIN_CLIENT_SECRET` set, or a real client id) and `OWNER_HOSTS` has no valid
  host, every request answers 500 `misconfigured`. Set the real `OWNER_HOSTS` before the secrets.
- **Owner host** (listed in `OWNER_HOSTS`): behind Cloudflare Access. `ADMIN_EMAILS` are the only owners (every
  tenant). Other people need a D1 `users` row with role `staff`: while at least one of their assigned tenants exists
  they get the page code, `/api/me` and the trees of those tenants (`/t/<id>/`); staff with none, or only a removed one,
  get 404 for pages and 403 for the API, as before Phase 3 (once any tenant exists); the root tenant's files, review, marks, levels and Settings status only as staff of
  the root tenant (or of every tenant while no tenant covers the root); their own partner's review, marks and CPI levels with
  `?t=<id>` (the root's levels stay admin-only). Anyone else gets 404 for pages and 403 for the API.
  `/t/<id>/` (301 from `/t/<id>`) is that partner's dashboard: the root page code, the tree's data files only; `/api/me`
  carries `bases: [{id, name, base}]` (admin: every tenant; staff: theirs; the root tenant first, then tenant id order) for the partner dropdown, only while some
  tenant covers the root. An admin with 2+ bases also gets `{id: "all", name: "All companies (HELSY)", base: "/t/all"}` on top (plan 3b):
  `/t/all/` is the root page code, which joins every company's own files in the browser; there is no `t/all` tree (its data
  paths are 404), `all` is a reserved tenant id (`POST tenants` → `400 id`) and staff get 404 there. `/api/me` tells the page its role and sections; `/api/admin/*`
  (owner only: tenants list and add, users, section switches, a partner's AdMob accounts) runs here. The owner host
  reads the full `dashboard.json.gz` exactly as before.
- **Partner host** (a `tenants.host` row, an explicit Custom Domain, never a wildcard route): D19 — its own Cloudflare
  Access application (email one-time PIN, 30 days) that the Worker makes at Add (`src/access.js`, row `tenant_access`):
  one reusable policy lists the owners (`ADMIN_EMAILS`) and that tenant's active users, updated on every user add /
  change / delete and by the panel's 🔄 (`POST /api/admin/access {tenant}`). The Worker still checks every request's
  Access JWT itself (that app's `aud`, iss, exp, signature) and the email against D1; a host with no app yet serves
  nothing ("login abhi set nahi hua", 503). There is no Google sign-in: `/auth/*` is 404 on every host, and the
  partner's Logout is Access's `/cdn-cgi/access/logout`. A refused email gets a page with that email and a link to log
  in with another one (403; the reason only in the D1 audit). `partner_admin` / `partner_viewer` members of that tenant
  get in, and so does `staff` assigned to THAT tenant (all sections: OFF applies to the partner only). The owner
  (`ADMIN_EMAILS`, D13) logs in on every partner host with no member row and gets exactly that tenant's
  `partner_viewer` view (audit detail `owner`, one row per Access login; every change stays on the owner host). Everyone is read-only, except a partner_admin's own connect writes
  (`/api/connect/scan`, `/api/connect/delete`, D8). Every path is classified by
  `src/sections.json`; a section switched off (or needing one that is) and every unclassified path answers 404. The
  full `dashboard.json.gz` and `_accounts.json` are owner-only: a partner reads `sec/_core.json.gz` plus its `sec/<id>`
  parts (the strip payload inside a part is opaque to the Worker). **Data lock:** the build writes `_accounts.json`
  (every AdMob account in it); the Worker reads it through `ASSETS` (60 s cache) and serves a partner only while
  every one of those accounts is in that tenant's `tenant_accounts` rows. A missing, unreadable or empty list, or one
  foreign account, locks the tenant (fail closed): every data path and API answers 404, `/api/me` says
  `locked: true` with no sections, and `/` shows a short "Data abhi ready nahi" page (503). Set the accounts with
  `POST /api/admin/tenant_accounts {tenant, accounts: ["pub-…"]}`; `GET /api/admin/tenants` lists them with `locked`. The
  review state and saved marks APIs (`/api/review/`, `/api/marks`) are owner-only: they carry the team's emails and
  private notes. An unknown host answers 404 before `ASSETS` is asked. Section switches reach other isolates within 30 s.
  **Per-tenant roots:** the root tenant (the one whose accounts cover the root `/_accounts.json`) is served from `/`;
  every other tenant from its own tree `site/t/<id>/` (built by the partner job), locked by that tree's own
  `_accounts.json`. A partner host serves only its tree's `.json` / `.json.gz` files plus the root's page code
  (`index.html`, manifest, icons, robots.txt); anything else is 404. A percent-encoded or doubled-slash tree path (`/t/%62eta/…`,
  `//t/…`, `/%2Ft/…`), or an upper-case `/T/…` or `/t/<ID>/…` spelling, is 404 before `ASSETS` is asked, on every host. So is any asset path whose decoded form has a character outside `[A-Za-z0-9._/-]` or a segment that ends in `.` (an allow-list: `.`, `..`, `;`, spaces, `%`, `\` and non-ASCII are all refused; every file the site builds passes, `tests/test_asset_guard_names.py`). One AdMob account = one tenant: `POST /api/admin/tenant_accounts` answers 409
  `account_taken` for an account another tenant holds.
- Secrets: `GOOGLE_SIGNIN_CLIENT_SECRET`, `SESSION_KEY` (at least 32 characters); var `GOOGLE_SIGNIN_CLIENT_ID`
  (Connect's Google client: never create a new client or project). D19: `CF_ACCESS_TOKEN` (Access: Apps and Policies
  Write + Access: Users Read, this account only) with vars `CF_ACCOUNT_ID` and `ACCESS_OTP_IDP` (the id of the account's
  "One-time PIN" login method: every partner app allows that one only, straight to the PIN screen). The token can change
  any Access app of the account, so `src/access.js` only makes an app for a tenant host inside the owner host's zone
  (never an owner host) that no other app covers in any way (domain, another hostname, a destination with a path, a
  wildcard: the account's every app is read first), and only changes the app + policy it made for that host (same name
  `partner login: <host>`, domain, that host alone, one policy used by that app alone); anything else is refused,
  nothing written, the reason kept on the tenant's row and logged as a fixed code. Each sync re-reads the app, so a stale
  `aud` in D1 heals and an app deleted by hand is made again. Without the token a new partner host stays closed and an
  existing one keeps its old list (the panel and every user save say so). An owner added to `ADMIN_EMAILS` reaches a
  partner host once its list is synced again (🔄 in the panel, or any user change of that partner). `GET /api/admin/seats` counts the
  account's Zero Trust seats (every Access app, not only partners'); from 45 of the free 50 the owner's page shows a
  line, and a count that cannot be read shows a red line.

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

### One-click connect (`/api/connect/*`, `src/connect.js`)

A partner's AdMob, Firebase + GA4 and Google Ads accounts are joined with ONE Google consent of the EXISTING web client
(`GOOGLE_SIGNIN_CLIENT_ID` / `GOOGLE_SIGNIN_CLIENT_SECRET`): no new client, project, scope or secret. Who: the owner on
the owner host (any tenant, `tenant` param) and a `partner_admin` on its own partner host; everyone else 403, legacy
mode 404. A partner's connect writes (`scan`, `delete`) are its only writes; every other partner write stays 403.

| Method | Path | What |
|---|---|---|
| GET | `/api/connect/start?p=admob&p=ga4&p=ads[&tenant=<id>]` or `?row=<id>` | 302 to Google's consent (only the ticked products' scopes, `access_type=offline`, PKCE S256, signed state bound to the `__Host-hc_st` cookie). Needs `Sec-Fetch-Site: same-origin`. `row` = Reconnect, or Update with `include_granted_scopes=true` |
| GET | `/api/connect/callback` | code → token exchange in the Worker; joined = ticked ∩ granted; 302 `/?cn=ok` or `/?cn_err=<code>` |
| GET | `/api/connect/list[?tenant=<id>]` or `?row=<id>` | rows, per-product status, "Kya mila", the package match + hints |
| POST | `/api/connect/scan {id, product}` | one product's "Kya mila" (read-only AdMob / GA4 Admin / Google Ads calls; Ads: the accounts, a manager's direct children, their app campaigns' apps). Only a `due` item (new, or its last look older than 24 h; 1 h after a fail, but 24 h after a stopped scan, whose fetches already went out); else 409 `not_due`, no Google call: the API quotas are the project's, shared with the live runner. The scan runs under `ctx.waitUntil`, so a closed tab does not stop it |
| POST | `/api/connect/delete {id}` | Disconnect: deletes the ciphertext, audit row `disconnect` |

- **Permissions live in ONE place:** `src/sections.json` key `connect` (product → label + scopes). Edit it, run
  `python -m admob_iq.sections --write-js`, push: every connection of every partner follows. A new scope shows
  "Naye feature ke liye permission chahiye → Update" (one tap + Google's Allow); a removed scope is never asked again
  on refresh.
- **Redirect URI:** add the path `/api/connect/callback` of each host (owner host and every partner host, exact match,
  no wildcard) to the existing web client's Authorized redirect URIs.
- **Vault:** the refresh token is stored only as AES-256-GCM ciphertext (AAD = tenant + row id); its key is derived
  (HKDF) from `SESSION_KEY`. Rotating `SESSION_KEY` = every connection shows "Disconnected → Reconnect" (and every
  partner session ends).
- **Disconnect never revokes at Google:** a revoke removes the account's whole grant to the client, live runner tokens
  included. The grant stays until the account removes it at myaccount.google.com/permissions (never do that for an
  account whose token feeds the live dashboard).
- **Google Ads:** reads only (list accessible customers, `googleAds:searchStream` SELECTs; never a link or mutate), with
  no developer token (Google ignores it since 9 Sep 2026; access comes from the Cloud project that owns the web
  client). Partner Ads reads need the Google Ads API enabled, with Explorer access or higher, on that project. With the `roas` section OFF for a partner, its Ads "Kya mila" never reaches its host.
- Google keeps at most 100 refresh tokens per Gmail per client and silently drops the oldest; every Connect, Reconnect
  or Update mints one.
- Quota risk (no code, connections stay unlimited): one Google project quota is shared by every partner and the runner;
  many deliberate consents could still use it up. If that ever happens, a per-project daily Ads-op budget limits
  operations, not connections (needs the owner's yes).
- Workers Logs, if turned on, record callback URLs (the code is single-use and PKCE-bound; logs stay owner-only).
  The Worker itself logs error types only, never a token, code, email or Google body.

### Partner job token broker (`/api/runner/*`, `src/runner.js`)

The public runner's partner job (`partner.yml`, one job per partner, dispatched hourly by cron-worker) gets its
Google access here, on the owner host only (legacy mode and partner hosts: 404). No partner refresh token and no
Google secret ever reaches the runner: they stay in the vault, the job gets 1-hour access tokens.

| Method | Path | What |
|---|---|---|
| POST | `/api/runner/tenants` | GitHub OIDC → `{ok, keys}`: an opaque 43-character key per partner to build (none of its accounts in the root build, ≥ 1 assigned account, ≥ 1 live AdMob row). Root `/_accounts.json` unreadable or empty → 503 `root_unavailable` |
| POST | `/api/runner/manifest {key}` | GitHub OIDC → that partner's row ids (AdMob per assigned account; GA4 / Ads only from its own rows matched to its apps), `ga4_props` and a ticket (≤ 340 min). Never a token, name, email or "Kya mila" entry; an account another tenant holds → 409 `account_taken` |
| POST | `/api/runner/token` | google-auth's `token_uri`: `client_id=helsy-runner`, the ticket as `client_secret`, a row id as `refresh_token` → `{access_token, expires_in: 3500, token_type}` for that tenant's live row only (owner-made rows: AdMob scope only). A dead vault token marks the row Disconnected |

- **GitHub OIDC:** RS256 against GitHub's JWKS (10 min cache, an unknown kid refetches at most once per 30 s); `iss`,
  `aud` `helsy-runner`, `exp`/`nbf`, `repository_id` = the var `RUNNER_REPO_ID`, `workflow_ref` = that repo's
  `.github/workflows/partner.yml@refs/heads/main`, `ref` = `refs/heads/main`.
- **Cloudflare Access:** one extra self-hosted Access application, path `<owner host>/api/runner/*`, policy Bypass
  (Everyone); the host-wide application stays as it is. Every other owner path still needs the Access login.
- Rotating `SESSION_KEY` kills every runner ticket and every vault token: every connection must then Reconnect; the
  last-resort answer to a leaked ticket.
- **Root build on Connect (`POST /api/runner/root`, 16 Dec 2026):** GitHub OIDC of `refresh.yml` or `numbers.yml` (on
  main; partner.yml is refused there, and they stay refused on tenants / manifest / rescan) → `{ok, ticket, lines}`:
  `lines` = per product (`admob`, `ga4`, `ads`) the row ids of the root company's live, confirmed, owner-made lines that
  grant it, created order. A root ticket (`r: 1`) on `/token` needs `product=<one of them>` and mints only that product's
  scopes of such a line (else `invalid_scope` / `invalid_grant`); `progress` refuses it. The build
  (`admob_iq/fetch/connect_root.py`) switches a product only when a line reads all its GitHub token reads, and falls back
  to its GitHub tokens on any failure. Repo variable `ROOT_CONNECT`: unset = `admob,ga4` (Google Ads stays on GitHub),
  `true` = all three, `false` = off.

### D33 Darpan link (`POST /api/runner/link`, `src/link.js`)

One Google Allow serves helsy and Darpan (admanager), which use the same OAuth web client. On only while the Secret
`DARPAN_LINK_KEY` (≥ 32 characters; the same value as Darpan's `helsy.link_secret`) is set; else 404 and nothing changes.

- **Scopes:** the owner's Connect on any company (owner host; D34) asks every registry scope plus `devstorage.read_only`
  and `androidpublisher` (`LINK_SCOPES`, Darpan's), whatever was ticked; products still join only as ticked, and
  `granted` keeps registry scopes only. Partner hosts ask as before (their Gmails still reach Darpan, without those two).
- **Proof:** `X-Link-Ts` (ms, 13 digits, within 5 min, strictly rising: `rv_meta` `link_ts`, else 409 `replay`) and
  `X-Link-Sig` = b64url HMAC-SHA256(key, `hdl1|<ts>|<raw body>`); JSON ≤ 256 KiB; `client` must be
  `GOOGLE_SIGNIN_CLIENT_ID` (else 409 `other_client`). No Access JWT or OIDC; the runner's Access Bypass covers it.
- **Tokens** travel only in a body, sealed: AES-256-GCM, key HKDF-SHA256(link key, 32 zero bytes, `hdl-seal-v1`),
  AAD `hdl1|<gmail>`, `tok = {iv, ct}` (b64url).
- **Ops** (D34, owner 16 Dec: "all company ka ayega darpan pe bhi": every company comes to Darpan; root unclear → 503
  `root_unavailable`; `tenant` absent = the root company, unknown or `all` → 400 `{field: "tenant"}`):
  `put {email, tok, tenant?, confirm?}` → Google refresh with no scope (its id_token must name that Gmail) → the line of that Gmail as a
  callback would save it (actor `darpan-link`; a new line waits for its "Haan"; a live line that already covers it keeps
  its own token: `same`, as does a live line whose products the new token does not fully grant; D35, owner 17 Dec: with
  `confirm: true` — sent only for the owner's own Connect in Darpan — that line, new or already waiting, is confirmed as
  "Haan, jodo" would (its AdMob accounts claimed, audit `connect_confirm` by `darpan-link`; root list unclear → it still
  waits); absent or not `true` → as before) · `del {email, tenant?}` → that company's owner-made lines of that Gmail deleted and audited
  (never a partner-made line), **never a revoke at Google** · `pull {have: {gmail: consent_at}}` (≤ 500) → `companies`
  (`[{id, name, base, locked}]`, every company), `lines` (`{gmail: [{tenant, owner_made, state: live|wait|off}]}`, every
  line of every company, both sides), `put` (per Gmail its first confirmed live line that opens, the root owner line first, when
  Darpan lacks that consent; a partner-made line without Ads or GA4 sends none; sealed, ≤ 20), `gone` (Gmails of `have` with no line in any company), `wait` (Gmails with a
  waiting line and no live one).
- **If the key leaks:** with it and the OAuth client secret (Darpan's `secrets.json` holds both) anyone can pull every
  company's confirmed tokens (partner-made ones too) and delete owner-made lines; set a new key on both sides at once.

### Team login (D35 + D35b: `/team/`, `/api/team/*`, `src/team.js`, `src/teamauth.js`)

- **A team person** = an active `tm_people` row (its `email` column holds the login ID: 3–24 `a–z 0–9 . _ -`, never an
  email), never a `users` row. They log in at `/team/` with that ID and a password the owner's 👥 Team page made — the
  owner's employee-login rules: the password shown to the owner once and kept only as a PBKDF2 hash; a session
  cookie (`__Host-tm`, HttpOnly, Secure, SameSite=Lax) whose token D1 keeps only as a SHA-256 hash, 30 days after the last
  visit (renewed at most once a day) and never more than 90 days after the password was typed; wrong tries in 15 minutes
  locked for 15 minutes (login ID + network 10, login ID 100, network 50).
- **Office network** (office-only access): with at least one office network saved on the 👥 Team page, a person
  logs in and opens `/team/` only from those networks (an IPv4 address or an IPv6 /64, from `CF-Connecting-IP`), unless the
  owner allowed them outside; a list that cannot be read = outside. Tries from outside are listed for 30 days.
- **What a person gets:** `/team/` (the root page code; the manifest, robots and icons as `/team/<name>`),
  `GET /team/api/me`, `GET /team/firstopen.json.gz` (composed from `site/team/fo_<K>.json.gz` of their own apps),
  `/team/firstopen_cc_<K>.json.gz` and `/team/firstopen_ads_<K>.json.gz` for a K of their own rows. Everything else under
  `/team/` is 404; without a login `/team/` is the login form (no app code) and the rest 401. `tm_people` and `tm_sessions`
  are read on every request: a Remove or a new password works on the next request.
- **Cloudflare:** `/team` is open at the edge — one Access application for that path with a Bypass policy (the owner makes it
  by hand); every other path of the owner host stays behind Access. Legacy mode never serves `/team*` (404).
- **The owner:** `/api/team/admin/` `people`, `person` (a new person's password in the answer, once), `password` (a new one,
  once; every login with the old one ends), `access`, `remove`, `office` (save / remove a network, allow a person outside),
  behind Access as before; every write → an `audit_log` `team_*` row, tenant NULL. Staff and partners get 403.

## Database

- **No manual migration:** the Worker creates its tables (`rv_meta`, `rv_state`, `rv_actions`, `rv_notes`,
  `rv_flags`, `rv_snoozes`, `config_log`, `cmp_marks`, `cmp_marks_log`, `cmp_ranges`, `cmp_ranges_log`, `lv_log`,
  `tenants`, `users`, `user_tenants`, `section_off`, `audit_log`, `tenant_accounts`, `connections`) on the
  first request of each isolate (`CREATE … IF NOT EXISTS`, idempotent) and records `schema_version` (now 11). A new database
  gets the current DDL directly; an older one is upgraded by `MIGRATIONS` in `db.js` (2: `rv_flags.dec_day` /
  `done_day`, the review day of a flag decision; 3: `config_log`, the audit of Settings saves; 4: `cmp_marks` +
  `cmp_marks_log`, the 📌 saved dates and their audit; 5: `cmp_ranges` + `cmp_ranges_log`, the saved custom compares
  — new tables only; 6: `lv_log`, the audit of the CPI level actions; 7: the six tenant tables and `connections`, one Google consent per row; 8–10: the Gmail columns, `partner_runs` +
  `tenant_apps`, `tenant_access`, `connections.pending`; 11: `tm_people` + `tm_access`, the team login; 12: the team's password login + office network). Every migration only adds: the review, config and saved-date data stay as they are.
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

**Partner-wise stores** (owner host only): a partner's Review / 📌 / 📅 rows live in D1 tables `"t_<id>__rv_*"` /
`"t_<id>__cmp_*"` (named copies of the root's tables, created on first use; the root tenant keeps today's tables and
SQL). The `/t/<id>/` page sends `?t=<id>` on `/api/review/*`, `/api/marks*` and `/api/levels*`; only a tenant with its
own tree is accepted, anything else (`?t=`, two `t`, an unknown or the root tenant's id, legacy mode) is `400 t`. One exception:
`/api/marks*?t=all` from an admin is All companies' own store (`"t_all__cmp_*"`), for `'*'` marks only (an app's → `400 app_id`). Staff
need that tenant assigned (else `403`). CPI level actions go to `t/<id>/config/cpi_levels.json` (`lv_log.act` =
`<id>/<act>`). Rules are the root's. A partner's levels: the owner + that partner's staff; the root's stay admin-only. `/api/me` on the owner host says `stores: true`. Partner hosts
never reach them (the three APIs stay owner-only, 404).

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

- **A partner's Settings:** `save?t=<id>` (sent by a `/t/<id>/` page) commits `t/<id>/config/<file>.json` instead; an
  unknown tenant → 400 `t`. The audit row's file is `<id>/<file>`.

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

The 📉 CPI vs eCPM screen's History tab lists every level (each one the exact value of named days) and lets the owner
(an admin) change them; a partner store's levels (`?t=<id>`) are changed by the owner and that partner's assigned staff,
and the root's stay admin-only (plan §8, O2 "Team bhi"). One click = one action appended to `config/cpi_levels.json`
(a partner's: `t/<id>/config/cpi_levels.json`) in `CONFIG_REPO` (the same `GITHUB_TOKEN` Secret as Settings);
the next build applies it (`admob_iq/cpi_build.py`, ≈ 1–1½ hours). The file is append-only and is **not**
one of the Settings files (a whole-file save could rewrite the action log).

| Method | Path | What |
|---|---|---|
| GET | `/api/levels` | admin (a partner's store `?t=<id>`: + its staff): `{actions: [{id, at, by, act, app, fam, …}], me, admin, server_save}` — the file through the contents API, cached 30 s per isolate; anyone else `403` (the page then shows the history read-only) |
| POST | `/api/levels/act` | admin (a partner's store `?t=<id>`: + its staff): one action → `{ok: true, action, actions, commit_url?}`; `by` = the verified Access email (never the body), `at` = server time, `id` = `a-<12 random hex>` |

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
