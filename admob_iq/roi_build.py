"""📈 ROI — the build step of the Install value tab's ROI section (owner, 13 Oct 2026: "every date wise uska incremental
day wise revenue from first day of the app … delta, breakeven, % wise", "dono karo, AdMob matched, sirf google ads",
"country wise … konsa country rakhna he konsa nikalna he, konsi me jaldi roi milta he", and "taki bahot saare tab na ban
jaye": a section of 💸 Install value, never a tab of its own). It never changes anything the tab already shows: it only
READS the install-day file, the Install value engine's own scale and completeness rules, the Google Ads spend cache, the
AdMob revenue and the app's value_<key>.json.gz, and writes files of its own.

Per app, roi_<key>.json.gz (every number USD; AdMob-matched = GA4's split × the engine's AdMob ÷ GA4 scale k, the same
k the tab uses):
  * rows — EVERY install day from the GA4 history start to today:
      [X, n (GA4 new users), n_ads (Google Ads installs), spend (Google Ads, USD at that day's rate; null = unknown),
       d (cumulative revenue on day 0, 1, … of the install day — fetch.ga4_cohort, as far as observed),
       df (how many of d are final), u (users active on day 0, 1, …), t (cumulative revenue at day 0, 1, 3, 7, 14, 30,
       60, 90, 180, 365 — only when complete), s (revenue so far), sd (so far = through this day), be (the breakeven
       day: [day, exact?] or null), st (status: Worse / Watch / Better / Normal / Too early / N/A), q (≈: bit 1 = a day
       of it did not tie to the install-day read, or its D0 … D30 read kept revenue in GA4's "(other)" / was flagged
       with nothing to measure it by — fetch.ga4_cohort "lo" / "lf" —, bit 2 = a day its m used still carries revenue
       GA4 gave no install day: ages ≤ 420 on a week not read whole yet, past 420 on a week with loss there),
       spi (spend as billed), and — only on a row that has them — m (cumulative revenue at day 60, 90, 120 … every
       30 days up to the install day's age: the cohort cube, see below), mf (how many of m are final), mu (👥 users
       active on exactly each m column's day, aligned with m, null = unknown; only when one is known — below)]
       (q bit 4 = a day its m used GA4 flagged with nothing to measure it by: thresholding / sampling / a cut read —
       a day whose ages ≤ 420 come from a whole read only for its ages past 420)
  * sum — Today / Yesterday, CPI, ROAS at each age (last 7 judged install days vs the 28 before), LTV, retention,
    the payback day of the recent install days (pooled), status, data quality (GA4 coverage, the tie check);
  * life — AdMob revenue and Google Ads spend of EVERY day from the app's first day (lifetime P/L, month-wise on the
    page);
  * cty — the countries board: the engine's own country rows turned into Scale / Keep / Watch / Cut / Too little data /
    Too early, ROAS at 7 / 30 / 90 days, payback, cost per install, and what cutting the Cut countries saves; and
    every country by install month (installs, Google Ads cost, ROAS 7 / 30 / 90);
  * f4 — ⚖️ the four forms of install-day ROI at D7 / D30 / D90 (+ the payback target): blended, paid-only,
    incremental and marginal, each unmeasured input as its research range [low, central, high] (beta: the app's own
    measured range from config/roi_beta.json when there is one), the paid share (Google Ads installs ÷ GA4 installs),
    and the budget call from the marginal form (see F4_* below). Once GA4's own paid cells (IDAY_EXT cp) cover an
    age, that age uses GA4's MEASURED paid share and premium instead of the premium range (src "ga4", see _ga4p).
  * late — only when the app's cube is used: {"days" of it (folded + hot), "oth" days with revenue GA4 left
    "(other)" / gave no install day even after the country split (the cube's loss), "omax" the largest such share of a
    day's revenue (6 decimals, measured), "loss" days GA4 flagged with nothing to measure it by, "from", "till", "thru"
    the last day with every activity day from the history start read (a stalled walk: the page says the newest columns
    wait for it); only once q files exist and are used (fetch.ga4_cube q, Q_CALLS > 0 and Q_USE; below), USD × k to
    8 decimals (a measured size never written as 0 when it is not): "ql" the cube's "(other)" past age 420 on the weeks
    read whole (exact, no install day: never spread), "qn" what the whole read itself gave no install day at all
    ("(not set)", any age: in no row), "qd" days on q, "qwait" / "qwu" days with loss on the cube's cells until their
    q is read / that loss (an "fl" read not final yet — made before the day settled, or retried fewer than Q_RETRY
    times: fetch.ga4_cube.q_due — is waiting too), "qfl" / "qfu" days with loss on a week whose whole read came back
    not whole and is final ("fl" settled and retried, or "qshort" weeks: q named fewer install days than the cube
    kept) — never read again, on the cube's cells for good / that loss, "qneg" / "qpos" weeks whose whole read held more / less than the cube (beyond the cube's own measured
    loss): read-time drift, counted with its size "qdr", never loss} (the page's ≈ note); while the cube's first walk
    is still on its way: {"busy": 1, "from", "next", "at" the walk's last step (UTC day; absent before its first)}
    only (no column yet, the page says so and since when).
👥 Users on the 30-day columns' days (owner, 22 Oct 2026: "retention data already ham track nahi kar rahe he?" — GA4's
own users, never estimated; GA4_CUBE_U_USE=false: none of it, every byte as before): an All row's mu[i] (day A =
30 (i + 2)) = the install-day file's users at A (fetch.ga4_uninstall x[X].u at ULAGS: 60 / 90 / 120 / 180 / 270 — 365
is no column's day) when activity day X + A is CLEAN there (Q-B st "ok" / "empty", no thresholding flag, its window
reached A — a "q" day with "(other)" / data loss / sampling is not), else the whole no-country read's of that day
(fetch.ga4_cube u "q" "ok", A ≤ 420: the read's horizon, and A ≤ the oldest install age that read named — past it a
window that shrank: null, never 0; a hot day's only beside its own read), else null — past 420 no read is whole
(null); the file's "late" "u" = {"q" folded days with a whole read's users, "qfl" not whole, "c" days with country
users, "qou" / "qou_days" the users the whole reads ("ok") gave no install day ("(not set)", after the day: in no row,
measured — the page's note) and the days with any}.
Past day 30 (owner, 20 Oct 2026: "jitna purana app utna date"): fetch.ga4_cube (GA4_CUBE) keeps every install day's GA4
ad revenue by activity day × country from the history start (with countryId GA4 answers every install day; the
[date, firstSessionDate] shape stops at about 15 months). Per install day X its 30-day buckets B[j] (ages 30j+1 …
30j+30, j ≥ 1) = Σ over the activity months (+ the hot days) of the cube's "b"[X][j][W] micros × kf(W) — the SAME
weekly AdMob ÷ GA4 scale k as the D0 … D30 cells — and m = [base + B[1], base + B[1] + B[2], …] with base = d[30]
when final through 30, else the D30 checkpoint (as t's D60+); m[j] only while EVERY activity day of buckets 1 … j is
folded or hot (a hole stops it), final while every one is folded. WHOLE past D30 (21 Oct 2026, owner: real data only —
GA4 folds the country "(other)" before any filter, so the cube's own cells lose it): fetch.ga4_cube's q is a whole
no-country read of each activity day (ages to 427); a week inside an activity month is "on q" only when every day of it
that needs one (fetch.ga4_cube.q_need: a day of nothing does not) has a q with qs "ok", q holds no other day of it, and
q names every install day the cube kept of it (j ≤ QJ, past rounding: else "qshort", on the cube's cells) — there
buckets j ≤ QJ (13: ages ≤ 420) come from q, j > 13 from "b"; a hot day uses its q (read in the same run) when it has
one and it is whole; else everything from "b" (no q file, or q off / not used: every byte as before). On a week on q
the whole read's rows with no install day are "qn" (in no row: their size), and the cube's loss past age 420 is
ql = Σ t − Σ qt − Σ qn − Σ b[j > 13] (exact, no install day: said as its size; never more than the cube's own
measured "(other)" of the week — past it, drift: no loss counted, its size said, the week's days ≈ past 420 when it
lost anything). q bit 4 from the cube's ledger (flagged) and bit 2, both only on a day the row still takes from the
cube's cells (_late's q_bits with the row's m length). Breakeven and so far also look through m (breakeven by age: the exact days, the checkpoints
through D30 they do not cover, m, the checkpoints past m). Only with the switch on (GA4_CUBE:
start(cube=True)), the cube of the app's stream, and once its walk reached the final edge the first time (done: the
columns come in one go, never a half-read store's few; until then only the "late" busy note); with the switch off,
without a cube or with another stream's, every byte of the file is as before.
🌍 The install-day table by COUNTRY (owner, 20 Oct 2026: "manlo me USA select kru to date wise country ka aa jayega konsa
din kaha pahocha"): the same rows for ONE country, from the same cube pass (_late's visit: no extra read of the month
files) — only with the switch on, the app's cube walked through (done) and any country in it; otherwise not a byte of
the file changes. Per country (every one GA4 names, "--" = GA4's "(not set)" = "Unknown country", nothing pooled or cut):
  * 👥 u (only with the cube's users' files, fetch.ga4_cube u "c"): users active on day 0 … len(d) − 1 — day 0 = n,
    each later day GA4's own users of that country and install day where the activity day's users are kept (a day read
    with no row: 0), null where not; mu: users on each m column's day (null where not kept); a country with users
    only gets its rows; a row with no user and nothing else stays [X]; the revenue cells' q bits never change with
    users; cd "uu" = {"days" kept, "zero" days read with no row, "ou_days" / "ou" (days with users GA4 gave no install
    day or no country — "(other)", a "(not set)" install day, after the day — and those user-days: measured, never
    spread), "fl_days" (days GA4 flagged: sampling / thresholding / a cut answer / "(other)" hidden under a filter —
    how many users are missing unknown), "ou_r" / "fl_r" those days as runs [[first, last]]: the page marks a users
    cell whose activity day (install day + age) is in one};
  * n = Σ the cube's "e" u0 (that country's installs, ads + organic); d / df / m / mf / s / sd / be through _cohorts
    itself (the same code as the All row): d[L] = Σ "e" r_L × k_c(cc, month of the activity day), m from "c" buckets
    × k_c the same way as _late's "b"; completeness / finality = _late's own (every day read / folded; d stops at the
    last day every activity day from the history start was read, df at the last one folded); t at D0 … D30 from d,
    D60 / D90 / D180 from m once final; st by _statuses on the country's own rows (≥ $5 Ads and ≥ 30 installs, else N/A);
    q bits: 2 / 4 = a day of the row the cube measured loss on / GA4 flagged (the country cells are the cube's own: no
    q), 8 = a k_c outside 0.8 – 1.25, 16 = a month on the app's k, 64 = a month whose GA4 revenue without a country is
    > UNP_LIM of it (see k_c) — on a row with installs, revenue, Ads spend or Ads downloads (a row with none of them:
    no bit, nothing of it to be off). (32, a borrowed k_c, is gone with the borrowing.)
  * k_c (each country's AdMob ÷ GA4 per ACTIVITY month, like engine.value.scale): AdMob = the country report (every ad
    source) of the app's AdMob ids × (1 − deduction) — a finished month that report does not hold whole but the
    ad-unit × country history holds whole for every one of the app's ids with money in it (the same money, every ad
    source, each account's whole history: build_static.attach_country_history, _admob_hist) from that history;
    GA4 = Σ that month's "e" r + "c" of the country (every install
    age); a month is measured on its own only when both sides cover it whole (every day folded / every day with an
    AdMob row, a one-day hole between rows read as a real 0) and both ≥ K_MIN_USD ("own"); a whole month below that is
    pooled with the whole months ≤ ±KC_POOL around it ("pool"); clamped to K_CLAMP; raw outside K_OK → ≈; none — a
    thin month, or a month not whole on both sides (the current one, the history start's, a hole, a month neither the
    country report nor the ad-unit history holds whole): never another month's k_c borrowed (owner: real data only — a
    borrowed one carries other months' loss) → the app's own k of that month (its weekly kf weighted by GA4 revenue),
    "app k", ≈.
    "--" always on the app's k. GA4's revenue without a country — "(not set)" ("--") and the cube's measured "(other)"
    loss — is in no country's GA4 side, while AdMob's country report counts those users under a real country: each
    month's share of it (u, of the ledger's t) is measured and written ("kc" "unp"); a month above UNP_LIM marks its
    cells ≈ (bit 64), and the "--" row's revenue is ALSO inside the named countries' k_c (never added to them: "diff"
    says how much). Σ countries ≠ the All row exactly (All: the weekly k and another GA4 read; that u; the "--" row)
    — "diff" says by how much (D30, measured).
  * GA4: country not given ("ng"), per ACTIVITY month: All − Σ countries at the cells' source = the app's k × GA4's
    every row of the month (the ledger's t, "(other)" included) − Σ every country (k_c × its GA4 cells, "--" on the
    app's k), USD, signed — "own" when most of the month's named GA4 revenue is on an own / pooled k_c (AdMob's country
    report already placed it in the countries: ≈ 0 left), else "app" (GA4 × the app's k: that part is in no country
    row). Measured, never spread to a country.
  * spend = Google Ads by country × day (fetch.gads_geo_day, read per app: only its own stores) of the app's own spend
    store ids (value_build.app_sids), USD at that day's rate (the same FX series); a day is known only when every one
    of those stores either did not spend (spend cache) or has a committed geo day whose Σ over countries (+ "XX") ties
    to the spend cache's cost within GEO_TIE_REL / GEO_TIE_ABS, or (a day ≥ GEO_SHORT_SETTLE days before the spend
    cache's last day) falls short of it by ≤ GEO_SHORT_MAX — Google Ads' geographic report leaves some cost with no
    country: that rest is "Not split", each country its own cost ("short_days" / "short_share") — else unknown (null:
    '—', never a weekly cell spread over days; "untied_days" counts the ones with a split that did not tie, or short
    on a day still settling). Ads "XX" (unmapped) → "Not split" (its
    spend per install day; revenue none). The Ads day is the Ads ACCOUNT's day (its time zone, from the hourly store's
    accounts of the app's stores): "geo" "tzh" = hours GA4's day starts before it (null: unknown / zones mixed).
  * rows: EVERY install day from the history start to the last day read through; a day with no installs, no revenue
    and nothing else of its own is written [X] (the page makes the same row of it: _zrow).
Files: roi_<key>_c<NN>.json.gz = {"v", "b", "key", "ix", "c": {cc: rows}} (countries by installs, then spend, then
code; filled in turn up to PACK_MAX raw bytes; a bigger country alone) and in roi_<key>.json.gz "cd" = {"v", "b" (the
build of the packs: sha1-12 of every country's rows — each pack carries the same "b", so the page knows a pack of
another build from the one its index names: a pack file is served as its newest copy whatever ?v= says), "packs":
[[file, sha1-12 of its JSON]], "c": [[cc, installs, spend USD, spend as billed, pack, N/A days, revenue share on the
app's k]], "from", "to", "thru", "fthru", "newest", "kc": {own / pool / app / est months, "tzh" hours AdMob's day is
off GA4's, "unp" {month: GA4 revenue share without a country}, "unp_all" (all
months), "unp_lim"}, "geo": {"from", "till", "known_days", "unknown_days", "untied_days", "unk" ranges, "xx_share",
"cov", "short_days", "short_share", "billed", "tzh", "tzs" (Ads time zones of the app's stores)}, "loss": {"days", "max_share", "flag_days",
"usd"}, "diff" (+ "unk": the "--" row's part of "cty"), "ng": {"m": {month: [USD (6 decimals), its "unp", "own" |
"app"]}, "usd" (Σ, 6 decimals), "all" (Σ All), "rel"}}. Any failure of it: no "cd", every other byte as without it
(counted; the Ads split's read failing: every day unknown, counted too).
🧩 Whole days (owner, 12 Dec 2026: "thik se proper permantant fix kro sab kuchh ye"), before any row of a pass is made,
counted in the ROI line; a raise (but _shape's: its pass's own try): the cells as GA4 gave them, its health line:
  * _fill: GA4 gives an activity day's revenue twice (by install day; by install day × country) — the fuller read stands
    in for one that came back short. "fill" (every user's in "cd", the Google Ads users' in their own file): runs of the
    days "c" whose country cells were raised, "a" whose app-level cells were, "l" the lost days filled.
  * _fill_lost: 🕳 a day BOTH reads lost while AdMob paid as ever (_lost) takes AdMob's own revenue, shared out as the
    days beside it earned per user; its week's k is made again with that day whole for the D0 … D30 cells, and the
    install days with one in their first week are "≈" ("q"). "lost": the days nothing could fill (be_build's "data
    check").
  * _ads_step: 🧮 the Google Ads users' pass only — a day whose GA4 users are off Google Ads' own count is weighted to
    it. "adw" {cc, "*" the app: {day: [GA4 ÷ Google Ads, the usual one, ×, 1 = GA4 sampled the day, GA4's own users]}}
    (be_build: a note from ADS_OFF off; the Organic side takes GA4's own count back).
  * _shape: 📐 in a month the app's weekly AdMob ÷ GA4 moved in, the countries' cells follow it day by day.
🌍 The countries board's periods (owner, 2 Nov 2026: "period picker … default all time … jo period select kiya uska data jo
bhi ho available"): from the same country rows, roi_<key>_cp.json.gz = every period button's sums per country (_cp_sum:
installs, Ads cost of the days it is known, back on day 1, and per CP_A age the revenue / cost / installs of the days FINAL
at that age — the page's ROAS, money back and verdict are ratios of these) and roi_<key>_cpd.json.gz = every country's
board days (_cp_day), read by the page only for Custom; cd "cp" = {"file", "v", "days", "dv"} (sha1-12 of each). Both carry
the packs' "b". A failure of them: no "cp" (the page keeps the 4-week board), the rest of "cd" as it is.
The 4-week board ("cty"): a row the engine held for GA4's country split ("wait" / "gap": a window week with > 2% of its
revenue / installs in no country) gets the engine's own rule on the same numbers (engine.value._cost_verdict) and
"gap": true — the page marks it ≈ and says GA4's measured share without a country (cd "kc" "unp").
roi.json.gz — every app's summary row (with its f4), the portfolio lifetime P/L and the portfolio install days (apps
with spend), and the ranges the forms used (f4c). An app's "life" totals: [revenue $, spend $, spend as billed] + with
the build's month table [revenue ₹, each day at its month's rate] (_life_inr).
Pointer: dashboard["roi"] = {"file", "v", "apps": {app_id: {"file", "st", "r7", "u7", "pb", "lp"}}}.
⚙️ Ad setting changes (adcfg_build, before the forecast: build_static's adcfg.Source = the unit + country reports it
already read; ids = the AdMob apps on the app's Play package): the app's events kept in data/adcfg/<key>.json, the
material ones handed to the forecast (its back-tests label them; forecast_vd.AX decides whether they count, held off),
and the page block in the forecast's file as fc["acfg"] (the forecast's "why": "Ad setting badlav") — every other field
of the file exactly as without it.
⚖️ The Google Ads users' pass (owner, 16 Nov 2026: "haan sirf google ads wale users se karo · google ads and organic
dono ka alag alag dekh saku esa kar do"; start(cubep=True): GA4_CUBEP and BE_PAID, with BE_TAB on — its only reader,
be_build, runs only then — off: not a byte of anything changes; on: not a byte of any all-users output either, and its
time never counts in the forecast's budget) — per app, only after its 🌍 country part ran: the same rows from
fetch.ga4_cube_paid.MOD (the cube's own code on the store of the users whose FIRST-USER channel is Cross-network / Paid
Search: GA4's own reads of them, never a split of totals), _late's one pass with cu = that cube and its OWN
completeness (thru / fthru / full / fin / q: a day it has not folded is not final in a paid row, whatever the all-users
cube has). Country rows: _cc_rows — the 🌍 rows' own code — on the ALL-USERS scale (each country's k_c by month, else
the app's k: a property of the measurement — a k of the paid cells would undo the split) and the same Google Ads cost
by country × day (+ the days after the all-users cube's thru the spend cache knows — a raise of that split costs only
this pass —; later ones unknown). The All row — GA4_COHORTP on (start(cohortp=True)): THEIR OWN D0 … D30 read
(fetch.ga4_cohort_paid: ga4_cohort's 2-D read, date × firstSessionDate, with the same in-list — GA4's own response
metadata says it answers that shape whole where any read holding install day × country together, the paid cube's
included, comes from a sample on a busy day: owner, "pakka hi hota he aur data hota hi he") made into rows exactly as
every user's All row is made from ga4_cohort (_paid_all: _cohorts with that store, its read_today and finality rule,
the paid cube's 30-day columns on top of its D30, q bit 1 from its own "lo" / "lf"), every install day hs (or the
later day its backfill began at: none it never read) … its read_today; until its backfill is done and a refresh read
the recent days the pass is "busy" with that store's
progress. GA4_COHORTP off: the paid cube's country cells D0 … D30 summed over every country ("--" too) + its 30-day
columns, every install day hs … thru, its t past D30 and ≈ bits as a country row's (as before the switch). Either way
on the app's weekly k (as the All row's), the app's own spend, NO install-day file (xs empty: that file is every
user's, and _cohorts takes n, the checkpoints and "so far" from it; a day read with no Google Ads user is a real 0).
Files in a BUILD SCRATCH folder only (PAID_DIR, made by start and removed by the next start / off / the process's
exit: never the site, never data/ — both committed every run, and nothing on the page reads them; be_build does, in
this process; a folder a killed run left behind goes once stale): roi_<key>_p.json.gz = {"v", "key", "b" (its packs'
build), "rows" (the paid All rows, as "rows"), "packs": [[file, sha1-12]], "thru", "fthru" (its packs' edges: the
paid cube's), "newest" (the newest day of the read its All rows come from: the paid cube's — with "all" "cohort" the
D0 … D30 read's read_today, as every user's file has ga4_cohort's: the rows final through it − FINAL_LAG, none past
it; "cnew" then: the paid cube's newest day, its packs'), "loss": {"days", "share"} (its measured "(other)": days, the
largest share of a day), "unk": [[first, last]]
(inclusive runs of ISO days: THIS pass's install days hs … thru whose Google Ads cost by country is unknown — the
all-users file's, the days after its thru the split could not settle, the days after the spend cache's last one),
"billed" (true / false: the split is in the spend cache's currency, spend as billed known), "all" ("cohort": the All
rows from their own D0 … D30 read — an independent read of the packs' cube, be_build's pack gaps rule of every user's
file applies; "cube": the packs' cells summed)} and its packs roi_<key>_p<NN>.json.gz (the country
packs' format {"v", "b", "key", "ix", "c": {cc: rows}}, filled the same way). A short [X] row of a paid pack (the
format contract: be_build reads them) is _zrow(X, the paid file's "thru", "fthru", X inside ITS "unk", cc, ITS
"billed") — spend null on a day inside "unk" (and always on "--"), else 0 — never by the all-users file's "geo" "unk"
(that one ends at the all-users thru). PAID[key] = {"st": "ok", "file"} | {"st": "busy", "from", "next", "at"} (the
paid walk not at the final edge yet; GA4_COHORTP on: also their D0 … D30 read's backfill not done or no refresh yet —
its "from" / "next", none with no store of the stream) | {"st": "none"} (no paid cube of the stream, or nothing in
it) | {"st": "fail"}
(the pass raised — or, the switch on, the all-users walk or the 🌍 part it rides on raised, so it could not run: its
files removed, its health line "roi paid skipped: <Type>", counted — only the paid pass is lost, never in silence);
no entry: it did not run for a reason of its own (the switch or the cube off, the all-users walk not through, no
country named). One app at a time: nothing of it kept for the next app but its PAID entry.
One splat header rule (/roi*: the country packs too). Failure-isolated per app (counted) and as a whole; ONE
counts-only line.
"""
import atexit
import bisect
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from array import array
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from operator import add as _add

from . import stage_clock as _sc
from .db import write_gz_stable, write_json_gz_stable
from .engine import value as val
from .fetch import ga4_cohort as gco
from .fetch import ga4_cube as gcu
from .fetch import ga4_retcc as grc
from .fetch import ga4_uninstall as gu

ALL_FILE = "roi.json.gz"
PREFIX = "roi_"
FILE_RE = re.compile(r"^roi_[0-9a-f]{12}\.json\.gz$")
PACK_RE = re.compile(r"^roi_[0-9a-f]{12}_c\d{2,3}\.json\.gz$")     # 🌍 the country packs (the page checks the same)
CP_RE = re.compile(r"^roi_[0-9a-f]{12}_cpd?\.json\.gz$")            # 🌍 the countries board: period sums / install days
DV_RE = re.compile(r"^roi_[0-9a-f]{12}_dv(?:[md]_\d{4}-\d{2})?\.json\.gz$")   # 📱 Devices: buttons / a month / its days
# 📊 the Overview's Revenue card by days since install (owner, 28 Dec 2026: "dau and revenue pe day nahi lag sakte", then
# "dono me bana do"): every country's file, and one lazy file a country (_dn, finish)
DN_FILE, DN_CC = "roi_dn.json.gz", "roi_dn_%s.json.gz"
DN_RE = re.compile(r"^roi_dn(?:_[A-Z]{2})?\.json\.gz$")
DN, ZD = (0, 1, 7, 14, 30), [0] * 31        # its days, from the rows' own D0 … D30; 45 and 60: fetch.ga4_retcc's money
CP_V = 1
CP_A = (7, 14, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360)   # … its ages (days): money back looks through
                                                                    # every one; the page shows 7 / 30 / 90 / 180 / 360
HEADER_PATHS = ["/roi*"]
CD_V = 1
PACK_THREADS = min(8, os.cpu_count() or 1)  # the packs of one app compressed side by side (the same bytes)
PACK_MAX = 1_500_000                        # raw JSON bytes a country pack (a bigger country gets one of its own)
KC_POOL = 2                                 # a thin / partly covered month: pooled with the whole months ≤ ±2 around it
UNP_LIM = 0.02                              # a month whose GA4 revenue without a country ("(not set)" + "(other)") is
                                            # > 2% of it: its k_c carries that share (AdMob places those users) → ≈
GEO_TIE_REL, GEO_TIE_ABS = 0.01, 1_000_000  # a store-day's country split ties to the spend cache: within 1% or 1 unit
# 🧩 whole days (owner, 12 Dec 2026: "thik se proper permantant fix kro sab kuchh ye"): GA4 answers one number twice — an
# activity day's revenue of the installs aged 0 … 30: by install day (fetch.ga4_cohort) and by install day × country (the
# cube). On every app's whole history (≈ 10,000 app-days) the two agree within 5 %, except where one read came back short.
FILL_ON = True
FILL_SHORT = 1.05                           # the countries' sum short: the app-level read over 1.05 × it
FILL_APP = 0.9                              # the app-level read short: under 0.9 × the countries' sum
FILL_MIN = 2_000_000                        # … on a day worth ≥ $2 (micros) of them
FILL_OLD = 2                                # … read ≥ 2 calendar days after it (a day still running: two reads of
#                                             different hours, never judged)
FILL_CMAX = 5.0                             # a month's older cells raised at most this many times
FILL_WMAX = 20                              # … a cell at most this many (a crumb named of it says no country's share)
# 🕳 a LOST day: BOTH of GA4's reads kept next to nothing of one date's ad revenue — most of its users there — while
# AdMob paid as ever (two dates in a row once, on every app: 1 – 10 % left, nearly every country but the EU's; a whole-day
# answer, never healed by a read again). The day is AdMob's own revenue then, shared out as the days beside it earned per
# user.
LOST, LOST_MIN = 0.35, 5.0                  # GA4's whole day ÷ AdMob's under 0.35 × usual (÷ the lowest of AdMob's own
#                                             days under it too: _own_low), on a day worth ≥ $5 of GA4's …
LOST_WIN, LOST_DAYS, LOST_Z = 14, 7, 4.0    # … usual: the median of the days within ± 14 (≥ 7), and ≥ 4 × their own noise
LOST_KEEP = 0.5                             # a country that kept ≥ half of its usual that day stays as GA4 read it
# 🧮 Google Ads' own count (the Google Ads users' pass): a spend day bought the installs Google Ads counted, all of them.
# GA4's users of that day can be another number — its country split comes from a sample on a big app (one country's
# read 0.3 … 1.5 × what Google Ads counts), and a campaign's first or last day is cut at another hour than the Ads account's. The
# day's revenue is then weighted to Google Ads' count at the country's usual GA4 ÷ Google Ads. Measured on 7,000+
# country-days of the sampled app: closer at every size and age; its countries then add up to GA4's whole users, ± 3 %.
# A day GA4 did NOT sample, this far off: on every app's such days (4,700+) the day's ROAS was off by the same factor with
# its CPI as ever — GA4's count, not Google Ads' — and weighting cut that error from 25 … 69 % to 18 … 27 %.
SHAPE = 0.05                                # 📐 a month the app's weekly AdMob ÷ GA4 moved in (≥ 5% off the month's): its
#                                             countries' days follow it. Against AdMob's own country × day revenue (Jul –
#                                             Nov 2026, every app): a week ≥ 20% off was 34% wrong by the month's, 9% so
ADS_ON = True
ADS_WIN, ADS_DAYS, ADS_N = 30, 10, 20       # usual: the median of the other days within ± 30 (≥ 10 of ≥ 20 installs)
ADS_OFF, ADS_Z, ADS_ZN = 0.15, 2.0, 3.0     # a day GA4 did not sample: only one this far off usual, and this many times
#                                             what so few installs differ by on their own (measured on the series; ADS_ZN:
#                                             a day of < ADS_N installs — at 2 × its ROAS comes no nearer, at 3 × it does)
GEO_SHORT_MAX = 0.05                        # … or Google Ads names a country for all but ≤ 5% of it (its geographic
                                            # report leaves some cost with no country): that rest is "Not split" —
GEO_SHORT_SETTLE = 3                        # only on a day ≥ this many days before the spend cache's last day (a newer
                                            # day's split can be short only because its cost was still being booked
                                            # when the geo step read it: it ties once read again)
NO_CC, NOT_SPLIT = "--", "XX"               # GA4's "(not set)"; Google Ads' unmapped ("Not split")
V = 1
T = val.T                                   # 0, 1, 3, 7, 14, 30, 60, 90, 180, 365
J7 = T.index(7)
J30 = T.index(30)
LATE_STEP = 30                              # past D30 the install-day table goes on every 30 days (D60, D90 …)
N_RECENT, N_USUAL = 7, 28                   # install days: the last 7 judged vs the 28 before
MIN_SPEND, MIN_N = 5.0, 30                  # a judged install day: ≥ $5 Google Ads and ≥ 30 installs
MIN_MONTH_SPEND = 100.0                     # an install month whose curve tells the payback: ≥ $100 Google Ads
MATURE = 90                                 # … and whose curve reached day 90 (an older month is not "now")
ULAG_IX = {1: 1, 3: 2, 7: 3, 14: 4, 30: 5}  # iday u slots (fetch.ga4_uninstall.ULAGS) of those lags
WORSE, WATCH, BETTER = 0.75, 0.90, 1.15     # D7 ROAS ÷ usual
TIE_REL, TIE_ABS = 0.02, 1.0                # an activity day ties when within 2% or $1 of the install-day read
# ⚖️ The four forms of install-day ROI (owner research, Oct 2026): BLENDED = all GA4 installs' revenue ÷ spend (what
# this section shows), PAID-ONLY = the Google Ads installs' own revenue ÷ spend, INCREMENTAL = only the revenue the
# spend caused ÷ spend, MARGINAL = what the NEXT $ brings = incremental × (1 + beta) — the one that decides budget.
# The paid share s = Google Ads installs ÷ GA4 installs of the same install days (measured, capped at 1). The three
# inputs not measured yet are the research's RANGES (until GA4 paid / organic data arrives), never one number; each
# tuple is ordered so the form goes low → central → high:
F4_P = (1.15, 1.4, 3.2)                     # p: paid ÷ organic revenue per install (methods disagree: not settled);
F4_PA = 30                                  # … measured at D30 only: D7 / D90 / H assume the same range (page says so)
F4_B = (0.88, 0.47, 0.15)                   # b: share of "organic" installs that come anyway (after-stop ratios)
F4_BETA = (-0.19, -0.07, -0.03)             # beta: elasticity of ROAS to spend (pooled over the apps); an app's own
F4_BETA_FILE = "roi_beta.json"              # measured range, when there is one, in config/roi_beta.json (see _betas)
F4_AGES = (7, 30, 90)                       # the forms at these ages (+ the payback target H) where complete
F4_GAP = 0.20                               # paid-only ≥ 20% below blended (central p): flagged (organic-heavy)
F4_LIVE = 14                                # spend days: an app buys now when any of its last 14 had ≥ MIN_SPEND
# GA4's own paid / organic split (IDAY_EXT's cp cells: users whose first Google Ads campaign id is a real one): once an
# age has it, its paid share and premium p are MEASURED and replace the p range (b and beta stay ranges):
F4_PW = 4                                   # p from the newest 4 install weeks whose paid cells are whole at that age
F4_PMIN = 100                               # … with ≥ 100 paid AND ≥ 100 organic installs (else no premium: the range)
F4_SCOV = 0.5                               # the window's GA4 paid share: from ≥ half of its install days
# ⚖️ The Google Ads users' pass (start(cubep=True); see the module doc) — its files live in a BUILD SCRATCH folder only:
PAID_V = 1
PAID_DIR = None                             # tempfile.mkdtemp("roi_paid_…") made by start(cubep=True), removed by the
#                                             next start / off() / the process's exit (atexit): never out_dir, never
#                                             data_dir (both committed every run; nothing on the page reads these)
PAID = {}                                   # this build's {key: {"st": "ok" | "busy" | "none" | "fail", …}} (be_build
#                                             reads it in the same process, after finish)
PAID_STALE_H = 24                           # a scratch folder of a run that died before its exit (a kill, an OOM: no
#                                             atexit) is removed by a later start(cubep) once untouched this long
PAID_FILE_RE = re.compile(r"^roi_[0-9a-f]{12}_p(?:\d{2,3})?\.json\.gz$")    # … the only files such a folder holds
_PAID_EXIT = False                          # (the atexit hook: registered once)
LINE = None


def _paid_drop():
    """The paid pass's scratch folder removed (a new build's start, the section off, the process's exit)."""
    global PAID_DIR
    d, PAID_DIR = PAID_DIR, None
    if d:
        shutil.rmtree(d, ignore_errors=True)


def _paid_sweep(now=None):
    """Scratch folders of earlier runs that died before their exit (a kill, an OOM: no atexit — the temp folder must
    never fill up with them) → removed: only "roi_paid_*" folders in the temp folder, untouched for PAID_STALE_H hours
    (a running build writes into its own every app), holding nothing but this pass's files. Never raises."""
    try:
        root, now = tempfile.gettempdir(), time.time() if now is None else now
        for n in os.listdir(root):
            p = os.path.join(root, n)
            if (n.startswith("roi_paid_") and os.path.isdir(p) and not os.path.islink(p)
                    and now - os.path.getmtime(p) >= PAID_STALE_H * 3600
                    and all(PAID_FILE_RE.match(f) for f in os.listdir(p))):
                shutil.rmtree(p, ignore_errors=True)
    except Exception:
        pass


def enabled(s):
    return bool((s or {}).get("roi_tab", True))


def _r(v, n=4):
    return None if v is None else round(float(v), n)


def _d(s):
    return date.fromisoformat(s)


def _iso(d):
    return d.isoformat()


def _status(r, usual):
    if r is None or usual is None or usual <= 0:
        return "N/A"
    q = r / usual
    return "Worse" if q <= WORSE else "Watch" if q <= WATCH else "Better" if q >= BETTER else "Normal"


class Acc:
    """The portfolio, gathered app by app."""

    def __init__(self):
        self.apps, self.life, self.rows, self.fails, self.skipped, self.till, self.ccy = [], {}, {}, 0, 0, [], set()
        self.fc = None                              # 🔮 the forecast step's run (forecast_build), made on the first app
        self.cal = None                             # 📅 its eCPM calendar (fc_calendar.seasons), if the build made one
        self.beta = None                            # ⚖️ per-app beta ranges (config/roi_beta.json), read on the first app
        self.f4m = 0                                # ⚖️ apps whose forms use GA4's measured paid share + premium
        self.adsrc = None                           # ⚙️ the AdMob reports for the ad setting changes (adcfg.Source)
        self.ac = None                              # … their run (adcfg_build), made on the first app
        self.cube = False                           # 🧊 GA4_CUBE: the 30-day columns past D30 (fetch.ga4_cube)
        self.cmon = None                            # 🌍 AdMob by country × month (build_static.admob_country_months)
        self.adtz = None                            # … Google Ads store → its accounts' time zones (read once)
        self.packs = set()                          # … the country packs written this build (kept by _clean)
        self.cdn = {"apps": 0, "countries": 0, "packs": 0, "failed": 0, "geo_failed": 0}
        self.dvn = {"apps": 0, "rows": 0, "failed": 0, "months": 0, "cached": 0, "kb": 0, "toobig": 0, "changed": 0}
        self.dn, self.dnw = {}, []                  # 📊 _dn: {country ("": all): [(app id, its JSON)]} (None: it failed);
        #                                             each app's (day 0 money of its last 30 days, the days it has)
        self.dvf = set()                            # 📱 … the Devices files written / kept this build (kept by _clean)
        self.cubep = False                          # ⚖️ the Google Ads users' pass (GA4_CUBEP, BE_PAID, BE_TAB)
        self.cohortp = False                        # … its All row from their own D0 … D30 read (GA4_COHORTP)
        self.pdn = {"ok": 0, "busy": 0, "none": 0, "fail": 0}   # … its apps by PAID status (the ROI line)
        self.fln = {"apps": 0, "c": 0, "a": 0, "l": 0, "g": 0, "left": 0.0}   # 🧩 _fill: passes / country, app, lost
        #                       days, the lost ones nothing filled, the largest share of one no country was named for
        self.adn = {"apps": 0, "c": 0, "a": 0}      # 🧮 _ads_step: apps / country days / app days weighted
        self.shm = 0                                # 📐 _shape: app-months
        self.held = []                              # the spend days of apps a held Google Ads store stops early
        self.mix, self.mixa, self.mixt = {}, {}, []  # 📊 revenue by install month: the split, the AdMob side, the days
        self.mixs = {}                              # … and each install month's Google Ads spend (null: not all in)


def start(cal=None, adsrc=None, cube=False, cmon=None, cubep=False, cohortp=False):
    """cal: the forecast's eCPM calendar (fc_calendar.seasons, from build_static), handed to the forecast's run;
    adsrc: the ⚙️ ad setting changes' reports (engine.adcfg.Source, from build_static); cube: GA4_CUBE (off: the cube
    is never read, the file as without it); cmon: AdMob by country × month (the country filter's AdMob ÷ GA4 match);
    cubep: ⚖️ the Google Ads users' pass (uninstall_build: GA4_CUBEP and BE_PAID, with BE_TAB on — be_build, its only
    reader, runs only then) — PAID_DIR made here (a folder that cannot be made: every app's pass "fail", counted — never
    the ROI section; the stale ones a killed run left behind removed first: _paid_sweep). PAID starts empty on every
    build, the last build's folder removed. cohortp: GA4_COHORTP (uninstall_build) — the pass's All row from the Google
    Ads users' own D0 … D30 read (fetch.ga4_cohort_paid; "busy" until its backfill is done); off: the paid cube's
    country cells summed, as before it."""
    global PAID, PAID_DIR, _PAID_EXIT
    acc = Acc()
    acc.cal = cal
    acc.adsrc = adsrc
    acc.cube = bool(cube)
    acc.cmon = cmon if isinstance(cmon, dict) else None
    acc.cubep = bool(cubep)
    acc.cohortp = bool(cohortp)
    _paid_drop()
    PAID = {}
    if acc.cubep:
        _paid_sweep()
        try:
            PAID_DIR = tempfile.mkdtemp(prefix="roi_paid_")
            if not _PAID_EXIT:
                atexit.register(_paid_drop)
                _PAID_EXIT = True
        except Exception:
            PAID_DIR = None
    return acc


# ── one app ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _tie_off(ida, co_x, pr_days):
    """Activity days whose lag 0 … 29 revenue (this store) does not tie to the install-day Q-B read (ABANDS 0..2)."""
    sums = {}
    for X, c in co_x.items():
        try:
            x0 = _d(X)
        except ValueError:
            continue
        for L in range(30):
            v = (c.get("r") or [0] * 31)[L] if L < len(c.get("r") or []) else 0
            k = _iso(x0 + timedelta(days=L))
            sums[k] = sums.get(k, 0) + (v or 0)
    off, checked = set(), 0
    for D, e in (pr_days or {}).items():
        rb = e.get("rb") if isinstance(e, dict) else None
        if not isinstance(rb, list) or len(rb) < 3 or e.get("st") not in val.GOOD or D not in sums:
            continue
        checked += 1
        q = sum(int(v or 0) for v in rb[:3])
        diff = abs(sums[D] - q) / 1e6
        if diff > TIE_ABS and diff > TIE_REL * max(q / 1e6, 1e-9):
            off.add(D)
    return off, checked



SAME_SEC = 2 * 3600                         # a q read and its cube read this close: one moment (the same run)


def _same(qrec, led):
    """A day's whole read (q) and its cube read made in the same run → True; weeks apart (the history fill), or a
    time missing → False (their difference may be GA4's own change between the two reads)."""
    try:
        a = datetime.fromisoformat(str(qrec.get("at")).replace("Z", "+00:00"))
        b = datetime.fromisoformat(str(led.get("at")).replace("Z", "+00:00"))
        return abs((a - b).total_seconds()) <= SAME_SEC
    except (TypeError, ValueError, AttributeError):
        return False

def _late(data_dir, aid, sid, P, visit=None, cu=gcu, mix=None, to=None):
    """The app's cohort cube (fetch.ga4_cube, GA4_CUBE) folded month by month (one month in memory at a time, with its q
    file) + its hot days → {"B": {X: {j: USD}} the 30-day buckets (AdMob-matched with kf of each activity week; j ≤ QJ
    from q on a week read whole), "full" (lo, hi): every activity day lo … hi folded or hot, "fin" (lo, hi): every one
    folded, "q" (lo, hi, jmax=None): q bits of them (2: revenue GA4 left "(other)" / gave no install day — with jmax,
    only what the row still carries; 4: GA4 flagged with nothing to measure it by), "info" (the file's "late")}
    — None without a cube of the stream `sid` or with no day; before its walk first reached the final edge (done) only
    {"info": {"busy": 1, "from", "next", "at"}} (the page says the columns are on their way, none shown).
    visit("m", YYYY-MM, month file) / visit("h", D, hot record): the 🌍 country filter's read riding this one pass over
    the files (each month and each hot day this uses, as it uses them); a visit that raises is dropped — never these
    columns. cu: the cube whose store, knobs and rules every read here goes through (fetch.ga4_cube; ⚖️ the paid pass:
    fetch.ga4_cube_paid.MOD — the same code on the Google Ads users' store, its users off).
    mix: 📊 the install days whose ages 0 … 30 the install-day read has (a set of YYYY-MM-DD; None: none of this) — the
    result then also has "BM" {activity month: {install month: USD}} (every 30-day bucket cell above, the same USD, by
    its month file / hot day ≤ thru) and "EM" {install day: {activity month: USD}} (the cube's own ages 0 … 30 of the
    install days NOT in mix, day by day × the k of each day's week: the older installs the install-day read never has),
    both through MT (to: the last day the other reads have — the split never takes a day one of them lacks)."""
    def seen(*args):
        nonlocal visit
        if visit is not None:
            try:
                visit(*args)
            except Exception:
                try:                                # its reader knows it missed a part (never half a country)
                    visit.__self__.failed = True
                except Exception:
                    pass
                visit = None
    h = cu.load_head(data_dir, aid)
    if not h or str(h.get("stream_id") or "") != str(sid or ""):
        return None
    if not h.get("done"):
        info = {"busy": 1, "from": h.get("from"), "next": h.get("next")}
        if h.get("walk_at"):
            info["at"] = str(h["walk_at"])[:10]     # the walk's last step (UTC day): a stalled walk shows its age
        return {"info": info}
    kf, hs, tz = P["sc"]["kf"], P["hs"], h.get("time_zone")
    B, fin, hot, oth, flg, omax, ks = {}, set(), set(), set(), set(), 0.0, {}
    lb, zq, onqd = set(), set(), set()  # q: days whose loss is still on the cube's cells / days whose loss past age QL
    #                                     (or of an age the week cannot tell: drift) the rows past D420 still carry /
    #                                     days whose cells ≤ QL come from q
    qi = {"ql": 0.0, "qlb": 0.0, "qn": 0.0, "qd": 0, "qwait": 0, "qwu": 0.0, "qfl": 0, "qfu": 0.0, "qshort": 0,
          "qneg": 0, "qpos": 0, "qdr": 0.0, "on": False}
    quse = cu.Q_CALLS > 0 and cu.Q_USE     # q off (GA4_CUBE_Q_CALLS=0) or not used (GA4_CUBE_Q_USE=false): every q file
    #                                       ignored — the cube's own cells, every byte as without them
    uuse = cu.U_USE                        # 👥 users (fetch.ga4_cube u): GA4_CUBE_U_USE=false → every u file ignored
    UQ, ui = {}, {"q": 0, "qfl": 0, "c": 0, "qou": 0, "qou_days": 0, "on": False}   # All users by activity day (a whole
    uh = cu.load_uhead(data_dir, aid, sid) if uuse else None                           # read "ok"): (u, x, o)

    def uq_of(r):
        """A whole read's users record → (users at UQ_AGES, the oldest install age it named — −1: none, every age
        unknown —, users of its rows with no install day); None: not "ok" (not whole) or not this format."""
        if not isinstance(r, dict) or r.get("s") != "ok":
            return None
        u, x = r.get("u"), r.get("x")
        if not isinstance(u, list) or len(u) != len(cu.UQ_AGES):
            return None
        return u, (x if isinstance(x, int) and not isinstance(x, bool) else -1), int(r.get("o") or 0)

    def uq_put(Dd, r, fold=True):
        w = uq_of(r)
        if w is not None:
            UQ[Dd] = w
        if fold and Dd >= hs:                       # the note counts the folded days (as before)
            ui["q" if w is not None else "qfl"] += 1
            if w is not None and w[2] > 0:
                ui["qou"] += w[2]
                ui["qou_days"] += 1

    def k_of(W):
        if W not in ks:
            ks[W] = kf(_d(W))[0]
        return ks[W]

    def wk(Dd):
        return _iso(cu._mon(Dd))

    BM, BH, EM, EH = {}, {}, {}, {}         # 📊 (mix only): by activity month / hot day / install day — see the doc
    mbad = None                             # 📊 a day cell e0 could not read: the mix off (its type), nothing else

    def put(to, k, X, s):
        e = to.setdefault(k, {})
        e[X[:7]] = e.get(X[:7], 0.0) + s

    def add(b, onq=(), mk=None, to=BM):
        """The cube's cells, but a bucket j ≤ QJ of a week read whole (onq: q's cells instead). mk: 📊 their activity
        month (or hot day) for the mix — None: no mix."""
        for X, js in (b or {}).items():
            e = B.setdefault(X, {})
            for j, ws in (js or {}).items():
                jj = int(j)
                s = sum(v / 1e6 * k_of(W) for W, v in (ws or {}).items() if not (jj <= cu.QJ and W in onq))
                e[jj] = e.get(jj, 0.0) + s
                if mk and s:
                    put(to, mk, X, s)

    def add_q(q, onq, mk=None, to=BM):
        for X, js in (q or {}).items():
            for j, ws in (js or {}).items():
                jj = int(j)
                s = sum(v / 1e6 * k_of(W) for W, v in (ws or {}).items() if W in onq) if jj <= cu.QJ else 0.0
                if s:
                    e = B.setdefault(X, {})
                    e[jj] = e.get(jj, 0.0) + s
                    if mk:
                        put(to, mk, X, s)

    def e0(e, into=EM):
        """📊 A month file's (or a hot day's) ages 0 … 30 ("e": {cc: {X: [u0, r0 … r30]}}) of the install days not in
        mix, every country summed → into {X: {activity month: USD}}, each day × its week's k (the k every cell here
        takes)."""
        tot = {}
        for xs in (e or {}).values():
            for X, arr in (xs or {}).items():
                if X not in mix and arr:
                    t = tot.setdefault(X, [0] * cu.LAGS)
                    for L, v in enumerate(arr[1:cu.LAGS + 1]):
                        t[L] += v or 0
        for X, t in tot.items():
            Xd, m = _d(X), into.setdefault(X, {})
            for L, v in enumerate(t):
                if v:
                    Dd = Xd + timedelta(days=L)
                    mo = _iso(Dd)[:7]
                    m[mo] = m.get(mo, 0.0) + v / 1e6 * k_of(wk(Dd))

    def past(b):
        """{W: micros of the cube's buckets past QJ} (ages 421 + — never on q)."""
        out = {}
        for js in (b or {}).values():
            for j, ws in (js or {}).items():
                if int(j) > cu.QJ:
                    for W, v in (ws or {}).items():
                        out[W] = out.get(W, 0) + int(v or 0)
        return out

    def named(src, ws):
        """{W: {X: micros}} of buckets j ≤ QJ in the weeks ws (the cube's "b" or q's "q")."""
        out = {}
        for X, js in (src or {}).items():
            for j, wv in (js or {}).items():
                if int(j) <= cu.QJ:
                    for W, v in (wv or {}).items():
                        if v and W in ws:
                            e = out.setdefault(W, {})
                            e[X] = e.get(X, 0) + int(v)
        return out

    def tol(s):
        return (s["rows"] + s["qr"]) // 2 + 1 + s["t"] // 1_000_000     # ½ micro a row + 1 ppm: rounding

    def short(s, nb, nq):
        """q names fewer install days than the cube kept (j ≤ QJ) — a read whose window shrank, not whole: what the
        cube kept of install days q does not name, past rounding."""
        return sum(v for X, v in (nb or {}).items() if X not in (nq or {})) > tol(s)

    def sums(leds, qs):
        return {"t": sum(int(v.get("t") or 0) for v in leds), "rows": sum(int(v.get("rows") or 0) for v in leds),
                "lo": sum(int(v.get("loss") or 0) for v in leds), "qt": sum(int(v.get("qt") or 0) for v in qs),
                "qn": sum(int(v.get("qn") or 0) for v in qs), "qr": sum(int(v.get("qr") or 0) for v in qs)}

    def gap(W, s, b14, ds, hot=False, same=True):
        """A week (or a hot day) read whole, its sums s. qn (q's rows GA4 gave no install day at all, any age) is in no
        row: its size (qi "qn"). g = t − qt − qn − b (j > QJ) = the cube's "(other)" loss past age QL (exact) beyond
        rounding — never more than that loss (lo − qn): past it the two reads differ (the cube's read held more:
        "qpos"; less, g < 0: "qneg") — drift, counted with its size ("qdr"), never loss; where such a week lost anything
        its days are ≈ past QL (where that loss sits the week cannot tell). A hot day: no drift counted (GA4 still adds
        to it between its two reads). same False (a week whose whole read came weeks after its cube read — the history
        fill): the two reads are not of one moment, so g may hold drift too — its size is a bound ("qlb": at most),
        never the exact "ql"."""
        k, qn, tl = k_of(W), s["qn"], tol(s)
        g, lo = s["t"] - s["qt"] - qn - b14, max(0, s["lo"] - qn)
        if qn > 0:
            qi["qn"] += qn / 1e6 * k
        if g - lo > tl:
            if lo > tl:
                zq.update(ds)
            if not hot:
                qi["qpos"] += 1
                qi["qdr"] += (g - lo) / 1e6 * k
        elif g > tl:
            qi["ql" if same else "qlb"] += g / 1e6 * k
            zq.update(ds)
        elif g < -tl and not hot:
            qi["qneg"] += 1
            qi["qdr"] += -g / 1e6 * k

    def note(Dd, led, how=None):
        """how: "q" (its week read whole: cells ≤ QL from q), "fl" (its week's whole read came back not whole and is
        final — never read again: on the cube's cells for good), None (no q yet, or an "fl" read again once settled /
        its retry is due: on the cube's cells until it is read)."""
        nonlocal omax
        lo, t = int(led.get("loss") or 0), int(led.get("t") or 0)
        if lo > 0:
            oth.add(Dd)
            omax = max(omax, min(1.0, lo / t) if t > 0 else 1.0)
            if how != "q":
                lb.add(Dd)
                if Dd >= hs:
                    f = "qfl" if how == "fl" else "qwait"
                    qi[f] += 1
                    qi["qfu" if how == "fl" else "qwu"] += lo / 1e6 * k_of(wk(Dd))
        if how == "q":
            onqd.add(Dd)
            qi["qd"] += Dd >= hs
        if led.get("fl"):
            flg.add(Dd)
    for mk, mo in cu.months(data_dir, aid, sid):
        qm = cu.load_q(data_dir, aid, sid, mk) if quse else None    # q: the month's whole reads
        onq, held = set(), set()
        if qm is not None:
            qi["on"] = True
            qd, by, qw, cand = qm["days"], {}, {}, {}
            for D in mo["days"]:
                by.setdefault(wk(_d(D)), []).append(D)
            for D in qd:
                qw.setdefault(wk(_d(D)), set()).add(D)
            for W, ds in by.items():                # a week on q: every day of it that needs one has its q (a day of
                got = qw.get(W, set())              # nothing needs none), q holds no other day, every q "ok"
                leds = [mo["days"][D] if isinstance(mo["days"][D], dict) else {} for D in ds]
                if not got <= set(ds) or any(D not in got and cu.q_need(v) for D, v in zip(ds, leds)):
                    continue
                nok = [D for D in got if not (isinstance(qd[D], dict) and qd[D].get("qs") == "ok")]
                if nok:                             # a whole read flagged: on the cube's cells for good only when
                    if all(cu.q_final(qd[D], D, tz) for D in nok):      # every such read is final (settled, read
                        held.add(W)                 # again Q_RETRY times); else read again once settled / due:
                    continue                        # waiting, as a day not read yet
                cand[W] = sums(leds, [qd[D] for D in got])
            if cand:
                nb, nq = named(mo["b"], cand), named(qm["q"], cand)
                for W, s_ in cand.items():
                    if short(s_, nb.get(W), nq.get(W)):
                        held.add(W)
                        qi["qshort"] += 1
                    else:
                        onq.add(W)
            b14 = past(mo["b"]) if onq else {}
            for W in sorted(onq):
                gap(W, cand[W], b14.get(W, 0), {_d(D) for D in by[W]},
                    same=all(_same(qd[D], mo["days"][D]) for D in qw.get(W, ()) if D in mo["days"]))
        for D, led in mo["days"].items():
            Dd = _d(D)
            fin.add(Dd)
            W = wk(Dd)
            note(Dd, led if isinstance(led, dict) else {}, "q" if W in onq else "fl" if W in held else None)
        mx = mk if mix is not None else None            # 📊 the mix: this month file's cells by its month
        add(mo["b"], onq, mx)
        if onq:
            add_q(qm["q"], onq, mx)
        if mx:
            try:
                e0(mo.get("e"))
            except Exception as e:                      # (as the country filter's own read of "e": only the mix goes)
                mbad = mbad or type(e).__name__
        seen("m", mk, mo)
        um = cu.load_u(data_dir, aid, sid, mk) if uuse else None      # 👥 the month's users (its folded days only)
        if um is not None:
            ui["on"] = True
            h0 = _iso(hs)
            for D, r in um["q"].items():
                if D in mo["days"] and isinstance(r, dict):
                    uq_put(_d(D), r)
            cr = {D: r for D, r in um["c"].items() if D in mo["days"] and isinstance(r, dict)}
            ui["c"] += sum(1 for D in cr if D >= h0)
            seen("u", mk, cr)
            del um, cr
    for D, rec in (h.get("d") or {}).items():
        Dd = _d(D)
        if Dd in fin or not isinstance(rec, dict):
            continue
        hot.add(Dd)
        W, onq = wk(Dd), set()
        if quse and "qs" in rec:                    # a hot day's q (read in the same run as its cube cells): read
            qi["on"] = True                         # again with the next hot round when it is not whole
            if rec.get("qs") == "ok" and isinstance(rec.get("q"), dict):
                s_ = sums([rec], [rec])
                if not short(s_, named(rec.get("b"), {W}).get(W), named(rec["q"], {W}).get(W)):
                    onq = {W}
                    gap(W, s_, past(rec.get("b")).get(W, 0), {Dd}, True)
        note(Dd, rec, "q" if onq else None)
        mx = D if mix is not None else None             # 📊 a hot day: by its day (≤ thru at the end)
        add(rec.get("b"), onq, mx, BH)
        if onq:
            add_q(rec["q"], onq, mx, BH)
        if mx:
            try:
                e0(rec.get("e"), EH.setdefault(D, {}))
            except Exception as e:
                mbad = mbad or type(e).__name__
        seen("h", D, rec)
        ue = ((uh or {}).get("d") or {}).get(D)     # 👥 a hot day's users: only those of this very read ("at")
        if isinstance(ue, dict):
            ui["on"] = True
            uq, uc = ue.get("q"), ue.get("c")
            if isinstance(uq, dict) and uq.get("at") == rec.get("at"):
                uq_put(Dd, uq, False)
            if isinstance(uc, dict) and uc.get("at") == rec.get("at"):
                seen("uh", D, uc)
    have = {D for D in fin | hot if D >= hs}
    if not have:
        return None
    last = max(have)
    n = (last - hs).days + 1
    thru = hs - timedelta(days=1)                   # every activity day hs … thru read (folded or hot): the page says
    while thru + timedelta(days=1) in have:         # how far, when a stalled walk stops the newest columns there
        thru += timedelta(days=1)
    pr, pf, po, pl = [0] * (n + 1), [0] * (n + 1), [0] * (n + 1), [0] * (n + 1)
    pb, pz, pfb = [0] * (n + 1), [0] * (n + 1), [0] * (n + 1)
    for i in range(n):
        D = hs + timedelta(days=i)
        pr[i + 1] = pr[i] + (D in have)
        pf[i + 1] = pf[i] + (D in fin)
        po[i + 1] = po[i] + (D in oth)
        pl[i + 1] = pl[i] + (D in flg)
        pb[i + 1] = pb[i] + (D in lb)
        pz[i + 1] = pz[i] + (D in lb or D in zq)
        pfb[i + 1] = pfb[i] + (D in flg and D not in onqd)

    def span(lo, hi):
        i0, i1 = (lo - hs).days, (hi - hs).days
        return (i0, i1) if 0 <= i0 <= i1 < n else None

    def full(lo, hi):
        s_ = span(lo, hi)
        return bool(s_) and pr[s_[1] + 1] - pr[s_[0]] == s_[1] - s_[0] + 1

    def final(lo, hi):
        s_ = span(lo, hi)
        return bool(s_) and pf[s_[1] + 1] - pf[s_[0]] == s_[1] - s_[0] + 1

    def q_bits(lo, hi, jmax=None):
        """The ≈ bits of the activity days lo … hi: 4 = a day GA4 flagged; 2 = a day with measured loss (jmax None:
        the cube's cells — the 🌍 country rows); with jmax (an All row's m: install day X = hi − 30 (jmax + 1)) only a
        day the row still takes from the cube's cells with it: ages ≤ QL on a week still on the cube's cells (a
        flagged / lossy day there), past QL on any week (a flagged day; loss there — on the cube's cells, or ql > 0 /
        drift with loss on a week read whole)."""
        s_ = span(lo, hi)
        if not s_:
            return 0
        i0, i1 = s_
        if jmax is None:
            return (4 if pl[i1 + 1] - pl[i0] > 0 else 0) | (2 if po[i1 + 1] - po[i0] > 0 else 0)
        ic = min(i1, (hi - timedelta(days=LATE_STEP * (jmax + 1) - cu.QL) - hs).days)    # X + QL: q's last age
        a, b, j0 = ic >= i0, ic < i1, max(i0, ic + 1)
        bits = 4 if (a and pfb[ic + 1] - pfb[i0] > 0) or (b and pl[i1 + 1] - pl[j0] > 0) else 0
        if (a and pb[ic + 1] - pb[i0] > 0) or (b and pz[i1 + 1] - pz[j0] > 0):
            bits |= 2
        return bits
    info = {"days": len(have), "oth": len({D for D in oth if D >= hs}), "omax": _r(omax, 6),
            "loss": len({D for D in flg if D >= hs}), "from": _iso(min(have)), "till": _iso(last),
            "thru": _iso(thru) if thru >= hs else None}
    if qi["on"]:                                    # only with q files (without them: the file as before, byte by byte)
        info.update({f: (_r(qi[f], 8) if isinstance(qi[f], float) else qi[f]) for f in qi if f != "on"})   # USD to
        #                                   the micro (× k): a measured size never written as 0 when it is not
    if ui["on"]:                                    # 👥 only with users' files: days with All users kept (a whole read
        info["u"] = {f: ui[f] for f in ("q", "qfl", "c", "qou", "qou_days")}   # "ok" / not whole), country users, the
        #                                             "ok" reads' users with no install day (their sum / days)
    out = {"B": B, "full": full, "fin": final, "q": q_bits, "info": info, "uq": UQ}
    if mix is not None:
        # 📊 the split stops at thru and `to` — and, with a folded day past that (a hole in the walk, a read behind),
        # at the end of the month before unless it is a month's last day: a month file's 30-day buckets are by week,
        # never cut at a day. MT: that day (None: none, or a day cell e0 could not read — the health line says so)
        cut = min(thru, _d(to)) if to else thru
        if fin and max(fin) > cut and (cut + timedelta(days=1)).day != 1:
            cut = cut.replace(day=1) - timedelta(days=1)
        mt = _iso(cut) if cut >= hs and not mbad else None
        if mbad:
            print("roi mix skipped: %s" % mbad, file=sys.stderr)
        if mt:
            for D, cs in BH.items():
                if D <= mt:
                    for C, v in cs.items():
                        put(BM, D[:7], C, v)
            for D, xs in EH.items():
                if D <= mt:
                    for X, ms in xs.items():
                        m = EM.setdefault(X, {})
                        for M, v in ms.items():
                            m[M] = m.get(M, 0.0) + v
        out.update(MT=mt, BM={M: cs for M, cs in BM.items() if mt and M <= mt[:7]},
                   EM={X: {M: v for M, v in ms.items() if M <= mt[:7]} for X, ms in EM.items()} if mt else {})
    return out


def _walk(late, X):
    """Install day X's 30-day columns past D30: (how many — while every activity day of buckets 1 … j is read —, how
    many of them final, their q bits). Only X and the cube's days decide it, never a row's cells."""
    j = 1
    while late["full"](X + timedelta(days=LATE_STEP * j + 1), X + timedelta(days=LATE_STEP * (j + 1))):
        j += 1
    n, mf = j - 1, 0
    if not n:
        return 0, 0, 0
    while mf < n and late["fin"](X + timedelta(days=gco.LAGS), X + timedelta(days=LATE_STEP * (mf + 2))):
        mf += 1
    return n, mf, late["q"](X + timedelta(days=gco.LAGS), X + timedelta(days=LATE_STEP * (n + 1)), n)


def _walk_memo():
    """_walk once per install day for every country of one app (its cube's days are the same for all of them)."""
    memo = {}

    def walk(late, X):
        w = memo.get(X)
        if w is None:
            w = memo[X] = _walk(late, X)
        return w
    return walk


def _cohorts(P, spend, fxf, co, today, late=None, edge=None):
    """Every install day → its row (see the module doc) — oldest first. late: _late's buckets (None: no m). edge: the
    last day every exact cell is final through (None: read_today − FINAL_LAG — the exact store's own rule; the 🌍
    country rows: the cube's last day folded through, read_today being the last day read through)."""
    pr, kf, xs, S, hs = P["pre"], P["sc"]["kf"], P["xs"], P["S"], P["hs"]
    kd = P["sc"].get("kd")                      # 🌍 a country's rows: kf's k of each day from hs, looked up (the same
    nkd = len(kd) if kd is not None else 0      # numbers, read once per day instead of once per cell)
    walk = (late or {}).get("walk") or _walk    # … and the 30-day walk of an install day (the same for every country)
    co_x = (co or {}).get("x") or {}
    newest = _d(co["read_today"]) if co and co.get("read_today") else None
    C = newest - timedelta(days=gco.FINAL_LAG) if newest else None
    if edge is not None:
        C = edge
    keys = {X for X in xs} | {_d(k) for k in co_x if k >= _iso(hs)}
    if newest:
        keys = {X for X in keys if X <= newest}
    sp_first = _d(spend["first"]) if spend and spend.get("first") else None
    sp_till = _d(spend["till"]) if spend and spend.get("till") else None
    rows = []
    for X in sorted(keys):
        Xi = _iso(X)
        e, c = xs.get(X), co_x.get(Xi)
        n = e["n"] if e else (int((c.get("u") or [0])[0] or 0) if c else 0)
        sp = spi = None
        n_ads = None
        if spend and sp_first and sp_till and sp_first <= X <= sp_till:
            spi = (spend["daily"].get(Xi) or 0) / 1e6               # as billed (the spend cache's own currency)
            sp = spi * (fxf(X) or 0)                                 # USD at that day's rate
            n_ads = spend["installs"].get(Xi)
        d = u = None
        df = 0
        if c and newest:
            obs = min(gco.LAGS - 1, (newest - X).days)
            if obs >= 0:
                d, u, cum = [], [], 0.0
                r, uu = c.get("r") or [], c.get("u") or []
                i0 = (X - hs).days
                if kd is not None and 0 <= i0 and i0 + obs < nkd:
                    ks = kd[i0:i0 + obs + 1]
                else:
                    ks = [kf(X + timedelta(days=L))[0] for L in range(obs + 1)]
                nr, nu = len(r), len(uu)
                for L in range(obs + 1):                # (cum is a float: round() is _r's own rounding)
                    cum += (r[L] if L < nr else 0) / 1e6 * ks[L]
                    d.append(round(cum, 4))
                    u.append(int(uu[L] if L < nu else 0))
                df = max(0, min(obs, (C - X).days) + 1)
        t = [None] * len(T)
        for j, a in enumerate(T):
            if a <= 30 and d is not None and a < df:
                t[j] = d[a]
            elif e and pr.all(pr.g, X, X + timedelta(days=a)) and pr.win_ok(X, X, X + timedelta(days=a)):
                if a <= 30:
                    t[j] = _r(e["R"][j])
                else:
                    base = d[30] if (d is not None and df > 30) else e["R"][5]
                    t[j] = _r(base + e["R"][j] - e["R"][5])
        # past day 30, every 30 days (the cohort cube): from the row's own D30 on, while every activity day is there
        m, mf, qo = None, 0, 0
        if late is not None:
            base = d[30] if (d is not None and df > 30) else (e["R"][J30] if t[J30] is not None else None)
            if base is not None:
                nj, wf, wq = walk(late, X)
                B, vals, cum = late["B"].get(Xi) or {}, [], base
                for j in range(1, nj + 1):
                    cum += B.get(j, 0.0)
                    vals.append(_r(cum))
                if vals:
                    m, mf, qo = vals, wf, wq
        # so far: the read that reaches furthest (the install-day read through S, this store through `newest`)
        s = sd = None
        if e and X <= S:
            base = d[30] if (d is not None and df > 30) else None
            s = _r(base + e["R"][9] - e["R"][5]) if base is not None else _r(e["R"][9])
            sd = _iso(S)
        if d is not None and (sd is None or X + timedelta(days=len(d) - 1) > _d(sd)):
            s, sd = d[-1], _iso(X + timedelta(days=len(d) - 1))
        if m:                                       # … or m's last column (the install-day read stops at day 365)
            mA = X + timedelta(days=LATE_STEP * (len(m) + 1))
            if sd is None or mA > min(_d(sd), X + timedelta(days=T[-1])):
                s, sd = m[-1], _iso(mA)
        be = None
        if sp and sp > 0:                           # by age: the exact days, the checkpoints through D30 they do not
            for L, v in enumerate(d or []):         # cover, the 30-day columns, the checkpoints past them
                if v is not None and v >= sp:
                    be = [L, L < df]
                    break
            lim = max(LATE_STEP * (len(m) + 1) if m else -1, LATE_STEP)
            ts = [a for j, a in enumerate(T) if t[j] is not None and t[j] >= sp and not (d is not None and a < len(d))]
            if be is None and ts and ts[0] <= LATE_STEP:
                be = [ts[0], False]
            if be is None and m:                    # the first 30-day column ≥ spend: "≤ that day"
                for i, v in enumerate(m):
                    if v is not None and v >= sp:
                        be = [LATE_STEP * (i + 2), False]
                        break
            if be is None:
                ts = [a for a in ts if a > lim]
                be = [ts[0], False] if ts else None
        iu = {L: int(e["u"][i]) for L, i in ULAG_IX.items()
              if e and pr.all(pr.g, X, X + timedelta(days=L))} if e else {}
        row = {"X": X, "n": n, "na": n_ads, "sp": sp, "spi": spi, "d": d, "df": df, "u": u, "t": t, "s": s,
               "sd": sd, "be": be, "e": e, "iu": iu}
        if m:
            row.update(m=m, mf=mf, qo=qo)
        rows.append(row)
    return rows


def _judged(r):
    return r["sp"] is not None and r["sp"] >= MIN_SPEND and r["n"] >= MIN_N


def _win(rows, j, recent=True):
    """The newest N_RECENT judged install days complete at age T[j] (recent) or the N_USUAL before them (usual)."""
    have = [r for r in rows if _judged(r) and r["t"][j] is not None]
    return have[-N_RECENT:] if recent else have[-(N_RECENT + N_USUAL):-N_RECENT]


def _pool(rows, j, recent=True):
    """ROAS and LTV at age T[j] over _win — ratios of sums."""
    have = _win(rows, j, recent)
    if not have:
        return None
    sp, rv, n = sum(r["sp"] for r in have), sum(r["t"][j] for r in have), sum(r["n"] for r in have)
    return {"roas": _r(rv / sp) if sp else None, "ltv": _r(rv / n, 6) if n else None, "n": len(have),
            "from": _iso(have[0]["X"]), "to": _iso(have[-1]["X"])}


def _statuses(rows):
    """Each install day's status: its D7 ROAS vs the pooled D7 ROAS of the N_USUAL judged install days before it."""
    prev = []
    for r in rows:
        if not _judged(r):
            r["st"] = "N/A"
        elif r["t"][J7] is None:
            r["st"] = "Too early"
        else:
            base = prev[-N_USUAL:]
            sp = sum(x["sp"] for x in base)
            usual = (sum(x["t"][J7] for x in base) / sp) if len(base) >= 7 and sp else None
            r["st"] = _status(r["t"][J7] / r["sp"], usual) if usual else "Too early"
            prev.append(r)


def _months(rows):
    """Install months: [month, installs, spend, revenue at each age, days, days with spend] — an age's revenue only
    when EVERY install day of the month is complete at that age (one set of install days per curve: it never dips)."""
    g = {}
    for r in rows:
        m = _iso(r["X"])[:7]
        e = g.setdefault(m, {"n": 0, "sp": 0.0, "spi": 0.0, "spk": True, "t": [0.0] * len(T), "ok": [True] * len(T),
                             "days": 0, "dsp": 0})
        e["n"] += r["n"]
        e["days"] += 1
        if r["sp"] is None:
            e["spk"] = False
        else:
            e["sp"] += r["sp"]
            e["spi"] += r.get("spi") or 0
            e["dsp"] += 1 if r["sp"] > 0 else 0
        for j in range(len(T)):
            if r["t"][j] is None:
                e["ok"][j] = False
            else:
                e["t"][j] += r["t"][j]
    return [[m, e["n"], _r(e["sp"]) if e["spk"] else None,
             [(_r(e["t"][j]) if e["ok"][j] else None) for j in range(len(T))], e["days"], e["dsp"],
             _r(e["spi"], 2) if e["spk"] else None]
            for m, e in sorted(g.items())]


def _payback(curve):
    """[(age, roas)] ascending → the first age the pooled ROAS reaches 100% (linear between ages), else None."""
    last = (0, 0.0)
    for a, v in curve:
        if v is None:
            continue
        if v >= 1.0:
            a0, v0 = last
            return round(a0 + (a - a0) * (1.0 - v0) / (v - v0)) if v > v0 else a
        last = (a, v)
    return None


def _ret(rows, lag, recent=True):
    """Users still active on day `lag` per 100 installs (exact store), pooled over the newest judged install days."""
    def users(r):
        if r["u"] is not None and lag < r["df"]:
            return r["u"][lag]
        return r["iu"].get(lag)
    have = [r for r in rows if r["n"] and users(r) is not None]
    have = have[-N_RECENT:] if recent else have[-(N_RECENT + N_USUAL):-N_RECENT]
    n = sum(r["n"] for r in have)
    return _r(sum(users(r) for r in have) / n, 4) if n else None


def _betas(data_dir):
    """An app's own measured beta range (config/roi_beta.json next to data/: {app id: [low, central, high]}, e.g. from
    a clean spend-step study of that app). Only well-formed ranges are kept: three numbers in −1 … +0.5, low ≤ central
    ≤ high. Missing / unreadable file or app → the pooled F4_BETA."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(data_dir)), "config", F4_BETA_FILE),
                  encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (raw if isinstance(raw, dict) else {}).items():
        try:
            t = tuple(float(x) for x in v)
        except (TypeError, ValueError):
            continue
        if len(t) == 3 and all(-1.0 < x <= 0.5 for x in t) and t[0] <= t[1] <= t[2]:
            out[str(k)] = t
    return out


def _f4(bl, s, beta=F4_BETA, prem=F4_P):
    """Blended ROAS + paid share → the other three forms (and the blended-over-paid gap), each [low, central, high]:
    every unmeasured input at its own end of its range, so low / high are the worst / best case over all of them.
    prem: the premium range, or (p, p, p) once GA4 measured it (paid-only and the gap are then one number)."""
    paid = [bl * p * s / (p * s + 1 - s) for p in prem]
    inc = [bl - b * (bl - x) for b, x in zip(F4_B, paid)]          # the organic part times (1 − the part that comes anyway)
    mar = [v * (1 + be) for v, be in zip(inc, beta)]
    gap = [(1 - s) / (p * s + 1 - s) for p in reversed(prem)]     # 1 − paid ÷ blended: smallest at the highest p
    return {"paid": [_r(v) for v in paid], "inc": [_r(v) for v in inc], "mar": [_r(v) for v in mar],
            "gap": [_r(v) for v in gap]}


def _ga4p(ida, ages):
    """⚖️ GA4's own paid / organic split from IDAY_EXT's paid cells (fetch.ga4_iday_ext: cp = the users whose first
    Google Ads campaign id is a real one, read from the same full Q-C read as the legacy country cells c) →
    {"share": {install day: GA4 paid share of its new users (the d2 ledger's cpn)},
     "prem": {age: {p: paid ÷ organic revenue per install, s, rs (paid share of installs / of revenue), np, no, w,
                    from, to}}} — p over the newest F4_PW install weeks whose every activity day (the week + the age)
    has BOTH reads folded (cpst and the legacy cst), Σ every country slot (the gap row left out on both sides); None
    when the app has no paid cells yet. Ages 180 / 365 (the legacy cells stop at 90): every install's revenue adds
    IDAY_EXT's late cells (c2: ages 91–180, 181–365), whose days must be folded too (c2st); off a band edge: no p."""
    cp, d2 = ida.get("cp") or {}, ida.get("d2") or {}
    if not isinstance(cp, dict) or not isinstance(d2, dict) or not d2:
        return None
    c, days, c2 = ida.get("c") or {}, ida.get("days") or {}, ida.get("c2") or {}
    fold = ("ok", "smp", "gap")                     # ga4_iday_ext.FOLDED / engine.value.CGOOD

    def whole(D, i=0, lt=False):                    # i: the day from the week's start; lt: the late cells are used
        k = _iso(D)                                 # (their days — ages ≥ 91 — need c2st, the legacy ones cst)
        e = d2.get(k) or {}
        return (e.get("cpst") in fold and (i > 96 or (days.get(k) or {}).get("cst") in fold)
                and (not lt or i < 91 or e.get("c2st") in fold))
    share = {}
    for D, r in d2.items():
        if isinstance(r, dict) and r.get("cpst") in fold and isinstance(r.get("cpn"), (int, float)):
            share[D] = min(1.0, max(0.0, float(r["cpn"])))

    def tot(slots, nb):
        n = rv = 0
        for k, v in (slots or {}).items():
            if k != "gap" and isinstance(v, dict):
                n += int(v.get("n") or 0)
                rv += sum(int(x or 0) for x in (v.get("r") or [])[:nb])
        return n, rv

    def late(slots, k):                             # Σ c2 r2 of the first k late bands (the gap row left out)
        return sum(int(x or 0) for kk, v in (slots or {}).items() if kk != "gap" and isinstance(v, dict)
                   for x in (v.get("r2") or [])[:k])
    prem = {}
    for a in ages:
        nb = [i + 1 for i, (lo, hi) in enumerate(val.CBANDS) if hi == a]
        nl = {180: 1, 365: 2}.get(a, 0)            # late bands of every install's revenue (c2), cp: bands to a
        if not nb and not nl:
            continue
        nbp = nb[0] if nb else len(val.CBANDS) + nl
        weeks = []
        for W in sorted(set(cp) & set(c), reverse=True):
            try:
                w0 = _d(W)
            except ValueError:
                continue
            if all(whole(w0 + timedelta(days=i), i, nl > 0) for i in range(7 + a)):
                weeks.append(W)
                if len(weeks) >= F4_PW:
                    break
        if not weeks:
            continue
        np_ = na_ = rp = ra = 0
        for W in weeks:
            n1, r1 = tot(cp[W], nbp)
            n2, r2 = tot(c[W], nb[0] if nb else len(val.CBANDS))
            r2 += late(c2.get(W), nl) if nl else 0
            np_, rp, na_, ra = np_ + n1, rp + r1, na_ + n2, ra + r2
        no, ro = na_ - np_, ra - rp
        if np_ < F4_PMIN or no < F4_PMIN or rp <= 0 or ro <= 0:
            continue
        prem[str(a)] = {"p": _r((rp / np_) / (ro / no), 3), "s": _r(np_ / na_), "rs": _r(rp / ra), "np": np_,
                        "no": no, "w": len(weeks), "from": weeks[-1], "to": weeks[0]}
    return {"share": share, "prem": prem} if (share or prem) else None


def _decide(by, H):
    """Budget from the MARGINAL form at the payback target H: up (even its low end ≥ 100%), down (even its high end
    < 100%), mixed (100% inside the range); when H is not complete yet a shorter age whose low end is already ≥ 100%
    still says up (revenue only grows with age), else early. na = no paid share (no Google Ads install count) on any
    age."""
    if by and not any(e.get("mar") for e in by.values()):
        return {"a": H, "v": "na", "mar": None}
    e = by.get(str(H))
    if e is not None:
        m = e.get("mar")
        if not m:
            return {"a": H, "v": "na", "mar": None}
        return {"a": H, "v": "up" if m[0] >= 1 else "down" if m[2] < 1 else "mixed", "mar": m}
    for a in sorted((int(k) for k in by), reverse=True):
        m = by[str(a)].get("mar")
        if a < H and m and m[0] >= 1:
            return {"a": a, "v": "up", "mar": m}
    return {"a": H, "v": "early", "mar": None}


def _live(rows):
    """Does the app buy installs now? (a paused app gets no "raise / cut" call, only what its last spend days said)"""
    return any(v >= MIN_SPEND for v in [r["sp"] for r in rows if r["sp"] is not None][-F4_LIVE:])


def _forms(rows, H, beta=None, gp=None):
    """⚖️ The four forms at F4_AGES (+ H): over the SAME install days as the section's own ROAS (_win: newest
    N_RECENT judged, complete at that age), so blended equals the D7 / D30 / D90 ROAS shown. The paid share s = Google
    Ads installs ÷ GA4 installs of the days of them that have a Google Ads install count (always kept, "s"). gp (_ga4p):
    an age with a GA4-measured premium AND the GA4 paid share of ≥ F4_SCOV of its install days uses those two
    (src "ga4", "m": what was measured) instead of the premium range and s; else src "range". beta: the app's own range
    (_betas), else the pooled one."""
    bt = tuple(beta) if beta else F4_BETA
    by = {}
    for a in sorted(set(F4_AGES) | ({H} if H in T else set())):
        have = _win(rows, T.index(a))
        sp = sum(r["sp"] for r in have)
        if not have or sp <= 0:
            continue
        rv = sum(r["t"][T.index(a)] for r in have)
        e = {"bl": _r(rv / sp), "sp": _r(sp), "spi": _r(sum(r.get("spi") or 0 for r in have), 2), "rev": _r(rv),
             "n": sum(r["n"] for r in have), "days": len(have), "from": _iso(have[0]["X"]), "to": _iso(have[-1]["X"])}
        wa = [r for r in have if r["na"] is not None]
        n = sum(r["n"] for r in wa)
        if wa and n > 0:
            e.update(s=_r(min(1.0, sum(r["na"] for r in wa) / n)), na=_r(sum(r["na"] for r in wa), 1), nn=n,
                     days_na=len(wa))
        mp = ((gp or {}).get("prem") or {}).get(str(a))
        cov = [r for r in have if _iso(r["X"]) in ((gp or {}).get("share") or {})] if mp else []
        cn = sum(r["n"] for r in cov)
        if mp and cn > 0 and len(cov) >= F4_SCOV * len(have):
            sm = sum(gp["share"][_iso(r["X"])] * r["n"] for r in cov) / cn
            e.update(src="ga4", m=dict(mp, sw=_r(sm), days=len(cov)), **_f4(rv / sp, sm, bt, (mp["p"],) * 3))
        elif "s" in e:
            e.update(src="range", **_f4(rv / sp, e["s"], bt))
        by[str(a)] = e
    return {"h": H, "by": by, "dec": dict(_decide(by, H), live=_live(rows)), "beta": list(bt),
            "bsrc": "app" if beta else "pool"}


def f4_consts():
    """The ranges the forms used (the page prints these, so a number on screen always names its range)."""
    return {"p": list(F4_P), "b": list(F4_B), "beta": list(F4_BETA), "ages": list(F4_AGES), "gap": F4_GAP,
            "live": F4_LIVE, "pw": F4_PW, "pmin": F4_PMIN, "pa": F4_PA}


def _summary(rows, P, co_off, tie_checked, today):
    pools = {str(a): {"r": _pool(rows, j), "u": _pool(rows, j, False)} for j, a in enumerate(T)}
    # payback: the newest install month (≥ $100 Google Ads, spend on ≥ 80% of its days) whose own curve crossed 100% —
    # but never past the newest MATURE month (its curve reached day 90): if that one has not crossed, "not by day N"
    pb = best = pbm = nb = None
    for m, n, sp, t, days, dsp, _spi in reversed(_months(rows)):
        if not sp or sp < MIN_MONTH_SPEND or dsp < days * 0.8:
            continue
        curve = [(a, (t[j] / sp) if t[j] is not None else None) for j, a in enumerate(T)]
        seen = [(a, v) for a, v in curve if v is not None]
        if best is None and seen:
            best = (seen[-1][0], _r(seen[-1][1]), m)
        p = _payback(curve)
        if p is not None:
            pb, pbm = p, m
            break
        if seen and seen[-1][0] >= MATURE:
            nb = [seen[-1][0], _r(seen[-1][1]), m]
            break
    jud = [r for r in rows if _judged(r)]
    rec = jud[-N_RECENT:]
    cpi = cpi_src = None
    if rec:
        n = sum(r["n"] for r in rec)
        cpi = _r(sum(r["sp"] for r in rec) / n, 6) if n else None
        cpi_src = _r(sum(r.get("spi") or 0 for r in rec) / n, 4) if n else None
    r7, u7 = (pools[str(7)]["r"] or {}).get("roas"), (pools[str(7)]["u"] or {}).get("roas")
    if not jud:
        st = "N/A"
    elif r7 is None or u7 is None:
        st = "Too early"
    else:
        st = _status(r7, u7)
    k = P["sc"]
    cov = None
    try:                                            # GA4 ÷ AdMob over the last 4 whole weeks (the tab's own scale)
        ws = [w for w in (k.get("weeks") or []) if isinstance(w, dict) and w.get("ga4") is not None
              and w.get("admob")][-4:]
        g, m = sum(float(w["ga4"]) for w in ws), sum(float(w["admob"]) for w in ws)
        cov = _r(g / m, 3) if m else None
    except Exception:
        cov = None
    last = rows[-2:] if rows else []
    return {"st": st, "r7": r7, "u7": u7, "pools": pools, "pb": pb, "pbm": pbm, "nb": nb,
            "best": list(best) if best else None,
            "cpi": cpi, "cpi_src": cpi_src, "ret": {str(L): {"r": _ret(rows, L), "u": _ret(rows, L, False)} for L in (1, 3, 7, 14, 30)},
            "cov": cov, "tie": {"checked": tie_checked, "off": len(co_off)},
            "today": [_row_out(r) for r in last]}


def _row_out(r):
    out = [_iso(r["X"]), r["n"], _r(r["na"], 2), _r(r["sp"]), r["d"], r["df"], r["u"], r["t"], r["s"], r["sd"],
           r["be"], r.get("st"), (1 if r.get("q") else 0) | (r.get("qo") or 0), _r(r.get("spi"), 2)]
    if r.get("m"):                                  # the 30-day columns past D30: new trailing fields only
        out += [r["m"], r["mf"]]
        if r.get("mu") is not None:                 # 👥 users active on exactly each column's day (null: unknown)
            out.append(r["mu"])
    return out


def _mu_all(rows, P, late, days=None):
    """👥 Every All row with 30-day columns → its "mu": users active on exactly each column's day (age 60, 90 …,
    aligned with m), GA4's own users, never estimated: the install-day file's (fetch.ga4_uninstall x[X].u at ULAGS —
    60 / 90 / 120 / 180 / 270; 365 is no column's day) when that activity day's Q-B read is CLEAN there (st "ok" /
    "empty" — not "q": "(other)", data loss, sampling or low coverage —, no thresholding flag in `days`, the install-day
    ledger, and its window reached the age), else a whole no-country read's (fetch.ga4_cube u "q" "ok": ages ≤ 420,
    the read's horizon, and ≤ the oldest install age it named — past it a window that shrank, never 0), else null
    (unknown — past 420 no read is whole). A row with no known value gets none (its file as before)."""
    pr, UQ, a0, dd = P["pre"], (late or {}).get("uq") or {}, 2 * LATE_STEP, days or {}

    def thr(D):
        v = dd.get(_iso(D))
        return isinstance(v, dict) and bool(v.get("thr"))
    for r in rows:
        m = r.get("m")
        if not m:
            continue
        X, e, mu = r["X"], P["xs"].get(r["X"]), []
        for i in range(len(m)):
            A = LATE_STEP * (i + 2)
            D = X + timedelta(days=A)
            k = gu.UL_IX.get(A)
            if k is not None and e is not None and pr.all(pr.ok, D, D) and not thr(D) and pr.win_ok(X, D, D):
                mu.append(int(e["u"][k]))
                continue
            w = UQ.get(D) if A <= gcu.QL else None
            mu.append(int(w[0][(A - a0) // LATE_STEP]) if w is not None and A <= w[1] else None)
        if any(v is not None for v in mu):
            r["mu"] = mu


def _life(rev, spend, fxf, ded_rate):
    """[[day, AdMob revenue (USD), Google Ads spend (USD at that day's rate), spend as billed]] for every day either has."""
    out = {}
    days = (rev or {}).get("all_days") or (rev or {}).get("days") or {}
    f = 1.0 - float(ded_rate or 0)
    for d, v in days.items():
        if v and v[0]:
            out.setdefault(d, [0.0, 0.0, 0.0])[0] += v[0] / 1e6 * f
    if spend:
        for d, v in (spend.get("daily") or {}).items():
            if v:
                try:
                    e = out.setdefault(d, [0.0, 0.0, 0.0])
                    e[1] += v / 1e6 * (fxf(_d(d)) or 0)
                    e[2] += v / 1e6
                except ValueError:
                    continue
    return [[d, _r(v[0]), _r(v[1]), _r(v[2], 2)] for d, v in sorted(out.items())]


def _life_inr(life, month):
    """[the revenue of these life rows in ₹, each day at its month's rate] — the 4th element of an app's lifetime totals
    (the page's ₹ P/L). month: {YYYY-MM: USD per ₹} (the build's fx_month table, value_build._load_fx). [] without a
    table, or when a day with revenue falls in a month it has not (the page then converts as before)."""
    if not month:
        return []
    try:
        return [_r(sum(x[1] / month[x[0][:7]] for x in life if x[1]), 2)]
    except KeyError:
        return []


def _mix(rows, late, life, hs=None, sw=None):
    """📊 Revenue by install month (owner, 27 Nov 2026: "this month ka total revenue … usme past month ka kitna %
    revenue … month wise … sab month ke"): each calendar month's revenue split by the month its users were installed,
    AdMob-matched (k) like every number here, over the activity days the cube's walk is through (late "MT").
    Ages 0 … 30: the install-day read (the rows' d, day by day) where an install day has it, else the cube's own cells
    (late "EM"); ages 31 +: the cube's 30-day buckets, q on a week read whole (late "BM") — the cells the 30-day
    columns sum. hs: GA4's history start (AdMob's days before it are in no month's split — nor in its "adm"). →
    {"till": thru, "m": {month: {install month: USD}}, "adm": {month: AdMob USD hs … till}, "from": hs (only when not
    a month's 1st: that month's row starts there), "sp": {install month: [Google Ads USD, as billed]} (only with any)}
    (what a month's AdMob revenue has beyond its split: GA4 gave it no install day — the page's "Unknown"), or None
    without the cube's cells (no cube, its first walk on its way, no day through). sp (owner, 27 Nov 2026: "spending add
    karo, fir % spending ke against dikhao"): life's Google Ads spend on the install days the split holds — hs … till,
    an install row's day (the install-month P/L's own days) or a cube day cell's (EM); a spend day GA4 has neither for
    is in neither. sw: the spend data's (first, last) day (None: no spend data — no "sp"); a month with such a day
    outside them is null — its spend not all in, never a part passed off as the whole."""
    till = (late or {}).get("MT")
    if not till:
        return None
    m = {}

    def put(M, C, v):
        if v:
            e = m.setdefault(M, {})
            e[C] = e.get(C, 0.0) + v
    for M, cs in late["BM"].items():
        for C, v in cs.items():
            put(M, C, v)
    for X, ms in late["EM"].items():                    # (folded months only: every day of them ≤ thru)
        for M, v in ms.items():
            put(M, X[:7], v)
    for r in rows:                                      # d: cumulative by age, so a day's revenue is its step
        C, prev = _iso(r["X"])[:7], 0.0
        for L, v in enumerate(r.get("d") or ()):
            D = _iso(r["X"] + timedelta(days=L))
            if D > till:
                break
            put(D[:7], C, v - prev)
            prev = v
    adm = {}
    for x in life or ():
        if (not hs or x[0] >= hs) and x[0] <= till and x[1]:
            adm[x[0][:7]] = adm.get(x[0][:7], 0.0) + x[1]
    sp, unk = {}, set()
    if sw:
        lv = {x[0]: x for x in life or ()}
        for X in sorted({_iso(r["X"]) for r in rows} | set(late["EM"])):    # (sorted: the same sums every build)
            if (hs and X < hs) or X > till:
                continue
            if (sw[0] and X < sw[0]) or (sw[1] and X > sw[1]):   # a day the spend data does not cover
                unk.add(X[:7])
            elif X in lv and lv[X][2]:
                e = sp.setdefault(X[:7], [0.0, 0.0])
                e[0] += lv[X][2]
                e[1] += lv[X][3] or 0
    sp = {C: [_r(v[0]), _r(v[1], 2)] for C, v in sp.items()}
    sp.update((C, None) for C in unk)
    out = {"till": till, "m": {M: {C: _r(v) for C, v in sorted(cs.items())} for M, cs in sorted(m.items())},
           "adm": {M: _r(v) for M, v in sorted(adm.items())}}
    if hs and not hs.endswith("-01"):
        out["from"] = hs
    if sp:
        out["sp"] = dict(sorted(sp.items()))
    return out


def _rev_last(rev):
    """AdMob's last day with revenue (rev's days), or None."""
    days = (rev or {}).get("all_days") or (rev or {}).get("days") or {}
    return max((d for d, v in days.items() if v and v[0]), default=None)


def _life_till(rev, spend):
    """The last day both AdMob revenue and Google Ads spend are in (the lifetime totals stop there; later days: live)."""
    a = _rev_last(rev)
    b = (spend or {}).get("till")
    return min(x for x in (a, b) if x) if (a or b) else None


DEC = {"costly": "Cut", "slow": "Watch", "few": "Too little data", "wait": "Too early", "late": "Too early",
       "top": "Better", "low": "Worse", "avg": "Normal"}


def _countries(detail, H):
    c = (detail or {}).get("countries") or {}
    rows = []
    for r in c.get("rows") or []:
        v = r.get("verdict")
        pay = r.get("pay") or {}
        sure, gap = r.get("sure"), False
        cp_ = r.get("cpi") or {}
        if v == "wait" and r.get("why") == "gap" and cp_.get("v") is not None and not cp_.get("thin") and pay:
            # held by the engine for GA4's country split (a window week with > 2% of its revenue / installs in no
            # country): the board says what the engine's own rule gives on the same numbers, marked ≈, with the
            # measured gap beside it (owner, 2 Nov 2026: a decision hidden behind "Too early" helped no one)
            rr = dict(r)
            v, sure, gap = val._cost_verdict(rr, H, env=True), rr.get("sure"), True
        if v == "keep":
            dec = "Scale" if (pay.get("p") is not None and pay["p"] <= H / 2 and sure) else "Keep"
        else:
            dec = DEC.get(v, "Normal")
        cp = r.get("cpi") or {}
        back = r.get("back") or {}
        rpi = r.get("rpi") or {}
        rows.append({"cc": r.get("cc"), "dec": dec, "eng": v, "n": r.get("n"), "share": r.get("share"),
                     "cpi": cp.get("v"), "cpi_ads": cp.get("ads"), "spend": cp.get("spend"), "dl": cp.get("dl"),
                     "spend_src": cp.get("spend_src"), "cpi_src": cp.get("src"),
                     "paid": cp.get("paid"),
                     "back": {k: back.get(k) for k in ("7", "30", "90")} if back else None,
                     "back_est": bool(back.get("90_est") or back.get("30_est")) if back else False,
                     "back_proj": bool(back.get("90_proj")) if back else False,
                     "rpi": {k: (rpi.get(k) or {}).get("v") for k in ("1", "7", "30", "90")},
                     "pay": {k: pay.get(k) for k in ("p", "lo", "hi", "never", "obs")} if pay else None,
                     "ret": {k: (r.get(k) or {}).get("v") for k in ("d1", "d7", "d30")}, "sure": bool(sure),
                     "few": bool(r.get("few"))})
        if gap:                                     # (only then: every other board byte as before)
            rows[-1]["gap"] = True
    cut = [x for x in rows if x["dec"] == "Cut" and x["spend"]]
    win = c.get("win")
    out = {"rows": rows, "win": win, "geo_why": c.get("geo_why"), "H": H,
           "cut": {"n": len(cut), "spend": _r(sum(x["spend"] for x in cut)),
                    "spend_src": _r(sum(x.get("spend_src") or 0 for x in cut), 2),
                    "rev90": _r(sum((x["rpi"].get("90") or 0) * (x["n"] or 0) for x in cut)),
                    "spend_all": _r(sum(x["spend"] or 0 for x in rows)),
                    "weeks": (win or {}).get("weeks") or (win or {}).get("size")}}
    return out


def _cut_inr(cty, ida, month):
    """💱 The ✂️ cut box's 90-day earning in ₹ (rule B: each install week at its month's rate) → cty["cut"]["rev90_inr"],
    in place: per cut country its rpi90 × installs, those installs taken at the rate of the week they were installed in
    (ida's weekly installs of that country over the board's window — a week is its Monday's month, as Install value's
    weeks). month: {YYYY-MM: USD per ₹} (the build's table); none, or a week of a month it has not → no companion (the
    page converts as before)."""
    cut, win = (cty or {}).get("cut") or {}, (cty or {}).get("win") or {}
    rows = [x for x in (cty or {}).get("rows") or [] if x["dec"] == "Cut" and x["spend"]]
    if not month or not cut.get("n") or not rows or not win.get("from") or not win.get("to"):
        return
    cset, wk = (ida or {}).get("cset") or [], (ida or {}).get("c") or {}
    tot = 0.0
    try:
        for x in rows:
            n = inr = 0.0
            for W, slots in wk.items():
                if not (win["from"] <= W <= win["to"]):
                    continue
                for sk, cell in (slots or {}).items():
                    if sk != "gap" and isinstance(cell, dict) and cset[int(sk)] == x["cc"]:
                        v = float(cell.get("n") or 0)
                        n += v
                        inr += v / month[W[:7]]
            if n <= 0:
                return
            tot += ((x["rpi"].get("90") or 0) * (x["n"] or 0)) * inr / n
    except (KeyError, ValueError, IndexError, TypeError):
        return
    cut["rev90_inr"] = _r(tot, 2)


def _cty_months(P, ida, pre, sids, fxf):
    """Every named country by install month: [month, installs (GA4), Google Ads cost, Google Ads downloads, ROAS at
    7 / 30 / 90 days, weeks, weeks complete at 7 / 30 / 90] — a ROAS is (AdMob-matched revenue ÷ cost) over the weeks
    of the month COMPLETE at that age only (null when none is); the cost of a week counts there only."""
    pr, kf = P["pre"], P["sc"]["kf"]
    cset = ida.get("cset") or []
    ages = ((7, 3), (30, 5), (90, 7))               # (days, the last CBANDS band of it)
    geo = (pre or {}).get("geo") or {}
    gw = (geo.get("weeks") or {})
    cost = {}                                       # (Monday, cc) → [USD, downloads, as billed]
    for sid in sids or ():
        for W, cs in (gw.get(sid) or {}).items():
            try:
                rate = fxf(_d(W) + timedelta(days=3)) or 0
            except ValueError:
                continue
            for cc, v in (cs or {}).items():
                if isinstance(v, list) and v:
                    e = cost.setdefault((W, cc), [0.0, 0.0, 0.0])
                    e[0] += (v[0] or 0) / 1e6 * rate
                    e[1] += float(v[1] or 0) if len(v) > 1 and v[1] is not None else 0.0
                    e[2] += (v[0] or 0) / 1e6
    out = {}
    for W, slots in (ida.get("c") or {}).items():
        try:
            w0 = _d(W)
        except ValueError:
            continue
        done = [pr.all(pr.g, w0, w0 + timedelta(days=6 + a)) and pr.all(pr.c, w0, w0 + timedelta(days=6 + a))
                for a, _ in ages]
        for sk, cell in (slots or {}).items():
            if sk == "gap" or not isinstance(cell, dict):
                continue
            try:
                cc = cset[int(sk)]
            except (ValueError, IndexError, TypeError):
                continue
            if cc in ("--", "ZZ"):
                continue
            sp, dl, spi = cost.get((W, cc), [0.0, 0.0, 0.0])
            e = out.setdefault(cc, {}).setdefault(W[:7], {"n": 0, "sp": 0.0, "spi": 0.0, "dl": 0.0, "w": 0,
                                                          "r": [0.0] * 3, "s": [0.0] * 3, "k": [0] * 3})
            e["n"] += int(cell.get("n") or 0)
            e["sp"] += sp
            e["spi"] += spi
            e["dl"] += dl
            e["w"] += 1
            r = cell.get("r") or []
            for i, (a, last) in enumerate(ages):
                if not done[i]:
                    continue
                e["k"][i] += 1
                e["s"][i] += sp
                for b in range(last + 1):
                    lo, hi = val.CBANDS[b]
                    e["r"][i] += (r[b] if b < len(r) else 0) / 1e6 * kf(w0 + timedelta(days=3 + (lo + hi) // 2))[0]
    res = {}
    for cc, ms in out.items():
        res[cc] = [[m, e["n"], _r(e["sp"]), _r(e["dl"], 1)]
                   + [(_r(e["r"][i] / e["s"][i]) if e["k"][i] and e["s"][i] > 0 else None) for i in range(3)]
                   + [e["w"]] + list(e["k"]) + [_r(e["spi"], 2)] for m, e in sorted(ms.items())]
    return res


# ── 🌍 the install-day table by country (the cohort cube's "e" / "c", each country's own AdMob match) ───────────────
ONE = timedelta(days=1)


class _Cty:
    """The country filter's read of the cohort cube, riding _late's one pass (its visit): per country the raw GA4
    micros of every install day X ≥ hs by age 0 … 30 ("e" r of every activity month added up — an age is in exactly
    one), its installs (u0), its 30-day buckets by (j, activity month) ("c": a month's k_c is known only once every
    month is read), the GA4 total per activity month (each country's AdMob ÷ GA4 match: every install day, every age),
    the folded days of each month and the measured loss (GA4 "(other)") per month. Never raises: a part it could not
    read → failed (the country filter stays off for the app, counted)."""

    def __init__(self, hs, clock=None):
        self.hs = _iso(hs)
        self.E, self.N, self.C, self.G = {}, {}, {}, {}
        self.mdays, self.loss, self.tot = {}, {}, {}  # folded days / measured loss / every row (ledger "t") a month
        self.old, self.Gc, self.wt = set(), {}, {}  # 🧩 _fill: the days it may judge, G's "c" part, every row a month
        #                                             with a hot day's whole read ("qt") where its own rows hold less
        self.mi, self.ms = {}, []                   # activity month ↔ its number in C's keys
        self.failed = False
        self.clock, self.sec = clock, 0.0           # the time its reads took (the forecast's budget never pays it)
        # 👥 users (fetch.ga4_cube u "c"): U {cc: {X: users at ages 0 … 30}}, W {cc: {X: (age, users) pairs}} (every
        # 30th day from 60), KD the activity days whose users are kept, Z the days read with no row (no user: known 0),
        # OU {D: users GA4 left "(other)"}, UF days flagged; uon: any users' record seen (else the rows as before)
        self.U, self.W, self.KD, self.Z, self.OU, self.UF = {}, {}, set(), set(), {}, set()
        self.uon = False

    def visit(self, kind, k, rec):
        if self.failed:
            return
        t0 = self.clock() if self.clock else None
        try:
            M = str(k)[:7]
            if kind in ("u", "uh"):                 # a month's users {D: record} / a hot day's
                for D, r in (rec.items() if kind == "u" else ((str(k), rec),)):
                    self._u(D, r)
                return
            if kind == "m":
                days = {D: v for D, v in (rec.get("days") or {}).items() if isinstance(v, dict)}
                self.mdays[M] = len(days)
                lo = sum(int(v.get("loss") or 0) for D, v in days.items() if D >= self.hs)
                tt = sum(int(v.get("t") or 0) for D, v in days.items() if D >= self.hs)
                self.Z.update(D for D, v in days.items() if v.get("rows") == 0)
                self.old.update(days)
                wt = tt
            else:
                lo = int(rec.get("loss") or 0) if str(k) >= self.hs else 0
                tt = int(rec.get("t") or 0) if str(k) >= self.hs else 0
                wt = max(tt, int(rec.get("qt") or 0)) if str(k) >= self.hs else 0
                at = str(rec.get("at") or "")[:10]
                if at and (_d(at) - _d(str(k))).days >= FILL_OLD:
                    self.old.add(str(k))
                if rec.get("rows") == 0:
                    self.Z.add(str(k))
            if lo:
                self.loss[M] = self.loss.get(M, 0) + lo
            if tt:
                self.tot[M] = self.tot.get(M, 0) + tt
            self.wt[M] = self.wt.get(M, 0) + wt
            self._e(M, rec.get("e") or {})
            self._c(M, rec.get("c") or {})
        except Exception:
            self.failed = True
            self.E = self.N = self.C = self.G = None
        finally:
            if t0 is not None:
                self.sec += max(0.0, self.clock() - t0)

    def _g(self, cc, M, g):
        if g:
            gm = self.G.setdefault(cc, {})
            gm[M] = gm.get(M, 0) + g

    def _u(self, D, r):
        """One activity day's users record → U / W by install day X = D − age (X ≥ hs only), KD, OU, UF."""
        if not isinstance(r, dict):
            return
        self.uon = True
        if D < self.hs:
            return
        self.KD.add(D)
        if int(r.get("ou") or 0) > 0:
            self.OU[D] = int(r["ou"])
        if r.get("fl"):
            self.UF.add(D)
        Dd, hs = _d(D), self.hs
        xl = [_iso(Dd - timedelta(days=L)) for L in range(gco.LAGS)]
        for cc, arr in (r.get("u") or {}).items():
            Uc = self.U.setdefault(cc, {})
            for L, n in enumerate((arr or [])[:gco.LAGS]):
                if not n or xl[L] < hs:
                    continue
                a = Uc.get(xl[L])
                if a is None:
                    a = Uc[xl[L]] = array("i", [0]) * gco.LAGS
                a[L] += int(n)
        for cc, ws in (r.get("w") or {}).items():
            Wc = self.W.setdefault(cc, {})
            for A, n in (ws or {}).items():
                A = int(A)
                X = _iso(Dd - timedelta(days=A))
                if not n or X < hs:
                    continue
                a = Wc.get(X)
                if a is None:
                    a = Wc[X] = array("i")
                a.append(A)
                a.append(int(n))

    def _e(self, M, e):
        hs = self.hs
        for cc, xs in e.items():
            g = 0
            Ec, Nc = self.E.setdefault(cc, {}), self.N.setdefault(cc, {})
            for X, arr in (xs or {}).items():
                if not arr:
                    continue
                r = [int(v or 0) for v in arr[1:]]
                g += sum(r)
                if X < hs:
                    continue
                if arr[0]:
                    Nc[X] = Nc.get(X, 0) + int(arr[0])
                cur = Ec.get(X)
                if cur is None:
                    Ec[X] = array("q", r)
                    continue
                if len(cur) < len(r):
                    cur.extend([0] * (len(r) - len(cur)))
                for i, v in enumerate(r):
                    if v:
                        cur[i] += v
            self._g(cc, M, g)

    def _c(self, M, c):
        """C[cc][X] = a flat array of (month number × 4096 + j, micros) pairs (a big app has millions of them)."""
        hs = self.hs
        if M not in self.mi:
            self.mi[M] = len(self.ms)
            self.ms.append(M)
        mk = self.mi[M] * 4096
        for cc, xs in c.items():
            g = 0
            Cc = self.C.setdefault(cc, {})
            for X, js in (xs or {}).items():
                for j, v in (js or {}).items():
                    v = int(v or 0)
                    if not v:
                        continue
                    g += v
                    if X >= hs:
                        cx = Cc.get(X)
                        if cx is None:
                            cx = Cc[X] = array("q")
                        cx.append(mk + int(j))
                        cx.append(v)
            self._g(cc, M, g)
            if g:
                gm = self.Gc.setdefault(cc, {})
                gm[M] = gm.get(M, 0) + g

    def pairs(self, cx):
        """C's pairs → (j, activity month, micros)."""
        for i in range(0, len(cx or ()), 2):
            yield cx[i] % 4096, self.ms[cx[i] // 4096], cx[i + 1]


def _col(xs, n=gco.LAGS):
    """Σ over the countries of {cc: {X: values at ages 0 …}} → {X: [n sums]}."""
    out = {}
    for by in xs.values():
        for X, a in by.items():
            s = out.get(X)
            if s is None:
                s = out[X] = [0] * n
            s[:len(a[:n])] = map(_add, s, a[:n])
    return out


def _fill(cv, co):
    """🧩 The fuller of GA4's two reads of one activity day stands in for the other (FILL_*), so no day is left short:
      * the countries' sum short (GA4 put part of the day under "(other)", which names no country) → every country cell
        of that day × (the app-level cell of the same install day ÷ the countries' sum of it): revenue, installs and
        users, each on its own whole read; that month's older cells ("c", past day 30: no day of their own) × what the
        month's whole total leaves for them beside the app-level read's ages 0 … 30 (its other days' small shortage too:
        never put on the older cells); G follows, so each country's AdMob ÷ GA4 is of the same cells, and the month's
        "(other)" (cv.loss) is less by what it placed;
      * the app-level read short (it came back near empty once, read as final and never again) → its cells of that day =
        the countries' sums.
    Both over the install days the app-level store holds (the cube has any other one's ages 0 … 30: _late's "EM"). A day
    whose two reads agree is not touched: an app with none keeps every byte. cv: the pass's _Cty; co: the app-level store
    (changed in place, never written back). → {"c": [days], "a": [days], "left": the largest share of a filled day no
    country was named for}. All is worked out before a cell changes (a raise leaves both as they were)."""
    x, hs = co.get("x") or {}, cv.hs
    at = str(co.get("recent_at") or co.get("read_today") or "")[:10]
    out = {"c": [], "a": [], "left": 0.0}
    if not at or not x:
        return out
    lim = min(_iso(_d(at) - timedelta(days=FILL_OLD)), str(co.get("read_today") or at))
    S, NS, zero = _col(cv.E), {}, [0] * gco.LAGS
    for xs in cv.N.values():
        for X, n in xs.items():
            NS[X] = NS.get(X, 0) + n
    short, app, near = {}, {}, {}                   # (near: what the countries still miss a month on days not filled)
    for D in sorted(cv.old):
        if not hs <= D <= lim:
            continue
        Dd = _d(D)
        cells = [(X, L) for L in range(gco.LAGS) for X in (_iso(Dd - timedelta(days=L)),) if X >= hs and X in x]
        r = [((x.get(X) or {}).get("r") or zero)[L:L + 1] for X, L in cells]
        r = [int(v[0] or 0) if v else 0 for v in r]
        s = [(S.get(X) or zero)[L] for X, L in cells]
        R, T = sum(r), sum(s)
        if R >= FILL_MIN and R > FILL_SHORT * T and T > 0:
            short[D] = [(X, L, a, b) for (X, L), a, b in zip(cells, r, s)]
            out["left"] = max(out["left"], sum(a for a, b in zip(r, s) if a > FILL_WMAX * b) / R)
        elif T >= FILL_MIN and R < FILL_APP * T:
            app[D] = [(X, L, b) for (X, L), b in zip(cells, s)]
        else:
            near[D[:7]] = near.get(D[:7], 0) + R - T
    if not short and not app:
        return out
    US = _col(cv.U) if cv.uon else {}
    WE, WN, WU, WD = {}, {}, {}, {}                 # {X: {L: ×}} / {X: ×} / {X: {L: ×}} / {D: ×}
    for D, cells in short.items():
        ua = ub = 0
        for X, L, a, b in cells:
            if 0 < a <= FILL_WMAX * b:
                WE.setdefault(X, {})[L] = a / b
            u = ((x.get(X) or {}).get("u") or zero)[L:L + 1]
            u, n = int(u[0] or 0) if u else 0, (US.get(X) or zero)[L]
            ua, ub = ua + u, ub + n
            if u > n > 0:
                WU.setdefault(X, {})[L] = u / n
            if L == 0 and u > NS.get(X, 0) > 0:
                WN[X] = u / NS[X]
        if ua > ub > 0:
            WD[D] = ua / ub
    ms, mon = {D[:7] for D in short}, {}
    for cc, xs in cv.E.items():                     # (what each country's month gains: before a cell changes)
        for X in WE.keys() & xs.keys():
            a = xs[X]
            for L, w in WE[X].items():
                if L < len(a) and a[L]:
                    M = _iso(_d(X) + timedelta(days=L))[:7]
                    g = mon.setdefault(cc, {})
                    g[M] = g.get(M, 0) + int(round(a[L] * w)) - a[L]
    fc, tot = {}, (lambda M: sum(g.get(M, 0) for g in cv.G.values()))
    was = {M: tot(M) for M in ms}
    for M in ms:
        old = sum(g.get(M, 0) for g in cv.Gc.values())
        young = was[M] - old + sum(g.get(M, 0) for g in mon.values()) + max(0, near.get(M, 0))
        if old > 0 and cv.wt.get(M, 0) - young > old:
            fc[M] = min(FILL_CMAX, (cv.wt[M] - young) / old)
    for cc, xs in cv.E.items():
        for X in WE.keys() & xs.keys():
            a = xs[X]
            for L, w in WE[X].items():
                if L < len(a) and a[L]:
                    a[L] = int(round(a[L] * w))
    for cc, g in mon.items():
        for M, v in g.items():
            cv.G[cc][M] = cv.G[cc].get(M, 0) + v
    for xs in cv.N.values():
        for X in WN.keys() & xs.keys():
            xs[X] = int(round(xs[X] * WN[X]))
    for xs in cv.U.values():
        for X in WU.keys() & xs.keys():
            a = xs[X]
            for L, w in WU[X].items():
                if L < len(a) and a[L]:
                    a[L] = int(round(a[L] * w))
    if WD:
        for xs in cv.W.values():                    # users every 30th day from 60: only the day's own ×
            for X, a in xs.items():
                for i in range(0, len(a), 2):
                    w = WD.get(_iso(_d(X) + timedelta(days=a[i])))
                    if w:
                        a[i + 1] = int(round(a[i + 1] * w))
    _older(cv, fc)
    for M in ms & cv.loss.keys():                   # (GA4's "(other)" of the month: in the countries now)
        cv.loss[M] = max(0, cv.loss[M] - (tot(M) - was[M]))
    for D, cells in app.items():
        for X, L, b in cells:
            e = x[X]
            for f, v in (("r", b), ("u", (US.get(X) or zero)[L] if L else NS.get(X, 0))):
                a = e[f] = list(e.get(f) or [])
                if v > (a[L] if L < len(a) else 0):
                    a.extend([0] * (L + 1 - len(a)))
                    a[L] = v
    out.update(c=sorted(short), a=sorted(app))
    return out


def _older(cv, fc):
    """The older cells ("c", past day 30: kept by month) of the months in fc × their factor, G and its "c" part with them."""
    fm = {cv.mi[M]: f for M, f in fc.items() if M in cv.mi}
    for cc, xs in cv.C.items() if fm else ():
        for a in xs.values():
            for i in range(0, len(a), 2):
                f = fm.get(a[i] // 4096)
                if f:
                    a[i + 1] = int(round(a[i + 1] * f))
        gm = cv.Gc.get(cc) or {}
        for M in fc.keys() & gm.keys():
            g = int(round(gm[M] * fc[M]))
            cv.G[cc][M], gm[M] = cv.G[cc][M] + g - gm[M], g


def _own_low(rev, tz, ded_rate=None):
    """fn(GA4 day) → the least AdMob paid on one of its OWN days under it (USD as value.scale's "M"). That "M" blends the
    two by their hours: on the day before a campaign starts it is several times what was paid — a step, no loss of GA4's."""
    rev = rev or {}
    src, over = rev.get("all_days") or rev.get("days") or {}, val.act._overlap_fn(rev.get("tz"), tz)
    return lambda D: min(float((src.get(_iso(e)) or [0])[0] or 0) for e in over(D)) / 1e6 * (1.0 - (ded_rate or 0.0))


def _lost(sc, low):
    """🕳 The activity days GA4 lost the app's ad revenue of (LOST_*): GA4's whole day (the ledger's, every install age) ÷
    AdMob's far under the days around it, whichever of AdMob's own days it is held against (low: _own_low) — a campaign
    that starts or stops moves both, so it is never one. sc: value.scale's → {D: the USD GA4 usually counts of what AdMob
    paid that day}."""
    M, out = sc.get("M") or {}, {}
    sh = {D: g / M[D] for D, g in (sc.get("G") or {}).items() if M.get(D, 0) > 0}
    for D, s in sh.items():
        v = sorted(sh[x] for i in range(1, LOST_WIN + 1) for x in (D - i * ONE, D + i * ONE) if x in sh)
        u = v[len(v) // 2] if len(v) >= LOST_DAYS else 0
        if s < LOST * u and u * M[D] >= LOST_MIN and s * M[D] < LOST * u * low(D) and \
                u - s >= LOST_Z * sorted(abs(x - u) for x in v)[len(v) // 2] / 0.6745:
            out[D] = u * M[D]
    return out


def _fill_lost(cv, co, lost, M):
    """🕳 Every lost day's revenue (_lost), in both reads, before any row is made: a country's cell at age L = what its
    users of that age earned each on the days beside it (the nearest one before and after that is not lost) × its users
    GA4 counted, all of them × one factor so the day earns against AdMob what those days did; a country that kept
    LOST_KEEP of that stays as GA4 read it; the app-level cells = the countries' sums. The cells past day 30 have no day
    of their own: the month's × its days ÷ (its days − the part of one GA4 lost). cv / co / M: the pass's country cells,
    app-level store (None: none) and AdMob by day → the days filled or whole in this read. All is worked out before a
    cell changes (a raise leaves both as they were)."""
    done, plan, miss, x = [], [], {}, (co or {}).get("x") or {}
    for D in sorted(lost):
        near = [next((N for i in range(1, LOST_DAYS + 1) for N in (D + s * i * ONE,)
                      if N not in lost and _iso(N) in cv.old and M.get(N, 0) > 0), None) for s in (-1, 1)]
        near = [N for N in near if N is not None]
        if not near or _iso(D) not in cv.old:
            continue
        ages = [(_iso(D - L * ONE), L, [_iso(N - L * ONE) for N in near]) for L in range(gco.LAGS)
                if _iso(D - L * ONE) >= cv.hs]
        est, kept, beside = {}, 0, 0
        for cc, xs in cv.E.items():
            n, cells, g, e = cv.N.get(cc) or {}, {}, 0, 0.0
            for X, L, Y in ages:
                a = xs.get(X) or ()
                g += a[L] if L < len(a) else 0
                r = sum(b[L] for b in (xs.get(y) or () for y in Y) if L < len(b))
                u = sum(n.get(y, 0) for y in Y)
                beside += r
                if r and u and n.get(X):
                    cells[X, L] = r / u * n[X]
                    e += cells[X, L]
            if g >= LOST_KEEP * e:
                kept += g
            else:
                est[cc] = cells
        want = M[D] * beside / sum(M[N] for N in near) - kept
        tot = sum(v for c in est.values() for v in c.values())
        if want > 0 and tot > 0:
            plan.append((_iso(D)[:7], ages, want + kept,
                         {cc: {c: int(round(v * want / tot)) for c, v in cells.items()} for cc, cells in est.items()}))
        done.append(D)
    for MD, ages, day, est in plan:
        up = 0
        for cc, cells in est.items():
            gain = 0
            for (X, L), v in cells.items():
                a = cv.E[cc].get(X)
                if a is None:
                    a = cv.E[cc][X] = array("q")
                if len(a) <= L:
                    a.extend([0] * (L + 1 - len(a)))
                gain, a[L] = gain + v - a[L], v
            cv._g(cc, MD, gain)
            up += gain
        miss[MD] = miss.get(MD, 0) + up / day
        for X, L, _ in ages:
            if X in x:
                r = x[X]["r"] = list(x[X].get("r") or [])
                r.extend([0] * (L + 1 - len(r)))
                r[L] = sum(a[L] for a in (xs.get(X) or () for xs in cv.E.values()) if L < len(a))
    n = {MD: sum(1 for D in cv.old if D[:7] == MD and D >= cv.hs) for MD in miss}
    _older(cv, {MD: n[MD] / (n[MD] - m) for MD, m in miss.items() if n[MD] - m > 0})
    return done


def _shape(cv, P, appk, old=None):
    """📐 A country's AdMob ÷ GA4 is its month's (_kc), the app's own its week's (kf). In a month that one moved (a day's ≥
    SHAPE off the month's: GA4 counts another part of AdMob's revenue from then on), every country's cells of a day × that
    day's ÷ the month's, so the countries keep to the app's row; _kc then ties each country's month to AdMob's as ever.
    The cells past day 30 have no day of their own: × the mean of their days' (a day's part of them: GA4's whole day − its
    ages 0 … 30). Any other month is not touched. → {month: that mean} (old: every user's, for the Google Ads users'
    cells — GA4's whole day is every user's)."""
    kf, W = P["sc"]["kf"], {}
    for M, k in appk.items():
        a, b = _month_days(M)
        w = {D: kf(D)[0] / k for D in (a + timedelta(days=i) for i in range((b - a).days + 1))} if k > 0 else {}
        if any(abs(v - 1) >= SHAPE for v in w.values()):
            W.update((D.toordinal(), v) for D, v in w.items())
    if not W:
        return {}
    lo, hi, o, young = min(W), max(W), {}, {}
    for cc, xs in cv.E.items():
        gain = {}
        for X, a in xs.items():
            x0 = o.get(X) or o.setdefault(X, _d(X).toordinal())
            if x0 > hi or x0 + len(a) <= lo:
                continue
            for L, v in enumerate(a):
                w = W.get(x0 + L) if v else None
                if w:
                    a[L] = int(round(v * w))
                    young[x0 + L] = young.get(x0 + L, 0) + v
                    gain[x0 + L] = gain.get(x0 + L, 0) + a[L] - v
        for D, g in gain.items():
            cv._g(cc, _mkey(date.fromordinal(D)), g)
    if old is None:
        num, den, old = {}, {}, {}
        for D, g in (P["sc"].get("G") or {}).items():
            w, M = W.get(D.toordinal()), _mkey(D)
            g = g * 1e6 - young.get(D.toordinal(), 0)
            if w and g > 0:
                num[M], den[M] = num.get(M, 0.0) + g * w, den.get(M, 0.0) + g
        old = {M: num[M] / den[M] for M in num}
    _older(cv, old)
    return old


def _ads_x(n, dl, lim, sampled=None):
    """🧮 One series (a country, or the app): GA4's new users by install day (n) against Google Ads' installs (dl) →
    {X: (× the day's revenue and users, its GA4 ÷ Google Ads, the usual one)} of the days ≤ lim to weight (ADS_*): every
    one GA4 sampled (sampled(X)), any other only when far off its usual beyond noise (and before lim: on that day
    Google Ads' own count is still filling in)."""
    b = sorted((X.toordinal(), n[X] / d, d) for X, d in dl.items() if d and d >= ADS_N and X <= lim and n.get(X, 0) > 0)
    xs = [t[0] for t in b]

    def usual(o):
        v = sorted(t[1] for t in b[bisect.bisect_left(xs, o - ADS_WIN):bisect.bisect_right(xs, o + ADS_WIN)] if t[0] != o)
        return v[len(v) // 2] if len(v) >= ADS_DAYS else None
    dev = sorted(abs(r / u - 1) * d ** 0.5 for o, r, d in b for u in (usual(o),) if u)
    if not dev:
        return {}
    phi = max(1.0, dev[len(dev) // 2] / 0.6745)     # (a median absolute deviation as a standard one; ≥ a plain count's)
    out = {}
    for X, d in dl.items():
        if not d or X > lim or n.get(X, 0) <= 0:
            continue
        u = usual(X.toordinal())
        if not u:
            continue
        q = n[X] / d / u
        if (sampled is not None and sampled(X)) or \
                (X < lim and abs(q - 1) >= ADS_OFF and abs(q - 1) * d ** 0.5 >= (ADS_Z if d >= ADS_N else ADS_ZN) * phi):
            out[X] = (1 / q, n[X] / d, u)
    return out


def _ads_step(acc, cv, cop, late, cost, spend):
    """🧮 The Google Ads users' pass: every country's day (cv) and the app's own (cop, late "B") weighted to Google Ads'
    count where _ads_x says so, before any row is made → the file's "adw" {cc, "*" the app: {day: [GA4 ÷ Google Ads,
    the usual, ×, 1 = GA4 sampled the day, GA4's own users]}}, None: none. Worked out before a cell changes; its own
    try: a raise costs only it (its health line)."""
    if not ADS_ON:
        return None
    try:
        lim = _d(str(cop.get("recent_at") or cop["read_today"])[:10]) - timedelta(days=FILL_OLD)
        flagged = {}

        def sampled(X):
            if X not in flagged:
                flagged[X] = bool(late["q"](X, X) & 4)
            return flagged[X]
        w, note = {}, {}

        def named(cc, got, n, smp):
            if got:
                note[cc] = {_iso(X): [_r(r), _r(u), _r(m, 9), int(smp(X)), n[X]] for X, (m, r, u) in got.items()}
        for cc, by in cost.items():
            if cc in (NO_CC, NOT_SPLIT) or not cv.N.get(cc):
                continue
            n = {_d(X): v for X, v in cv.N[cc].items()}
            w[cc] = _ads_x(n, {X: dl for X, (_, dl) in by.items()}, lim, sampled)
            named(cc, w[cc], n, sampled)
        x = cop.get("x") or {}
        n = {_d(X): int((v.get("u") or [0])[0] or 0) for X, v in x.items()}
        wa = _ads_x(n, {_d(X): v for X, v in ((spend or {}).get("installs") or {}).items()}, lim)
        named("*", wa, n, lambda X: False)
    except Exception as e:
        print("roi ads count skipped: %s" % type(e).__name__, file=sys.stderr)
        return None
    for cc, by in w.items():
        E, N, C = cv.E.get(cc) or {}, cv.N[cc], cv.C.get(cc) or {}
        for X, (m, _, _) in by.items():
            X = _iso(X)
            N[X] = int(round(N[X] * m))
            if E.get(X):
                E[X] = array("q", [int(round(v * m)) for v in E[X]])
            a = C.get(X) or ()
            for i in range(1, len(a), 2):
                a[i] = int(round(a[i] * m))
    for X, (m, _, _) in wa.items():
        X = _iso(X)
        e = x[X]
        for f in ("r", "u"):
            e[f] = [int(round((v or 0) * m)) for v in e.get(f) or []]
        if late["B"].get(X):
            late["B"][X] = {j: v * m for j, v in late["B"][X].items()}
    n = acc.adn
    n["apps"] += bool(wa or any(w.values()))
    n["c"] += sum(len(by) for by in w.values())
    n["a"] += len(wa)
    return note or None


def _fill_step(acc, cv, co, clock=None, tag="", lost=None, M=None):
    """🧩 _fill of one pass, then 🕳 _fill_lost (lost: _lost's days, M: AdMob by day), each in its own try (a raise costs
    only it: the cells as GA4 gave them, its health line) → the file's "fill" {"c": runs of the country days filled, "a":
    of the app-level ones, "l": of the lost days} (None: nothing filled)."""
    if not FILL_ON or cv is None or cv.failed or not co:
        return None
    t0, f = clock() if clock else None, {"c": [], "a": [], "l": [], "left": 0.0}
    try:
        f.update(_fill(cv, co))
    except Exception as e:
        print("roi fill%s skipped: %s" % (tag, type(e).__name__), file=sys.stderr)
    try:
        f["l"] = [_iso(D) for D in _fill_lost(cv, co, lost, M)] if lost else []
    except Exception as e:
        print("roi lost days%s skipped: %s" % (tag, type(e).__name__), file=sys.stderr)
    if t0 is not None:
        cv.sec += max(0.0, clock() - t0)
    if not f["c"] and not f["a"] and not f["l"]:
        return None
    n = acc.fln
    n["apps"] += 1
    for k in ("c", "a", "l"):
        n[k] += len(f[k])
    n["left"] = max(n["left"], f["left"])
    return {k: _ranges([_d(D) for D in f[k]]) for k in ("c", "a", "l") if f[k]}


def _filled(fill, k="l"):
    """The days of a "fill"'s runs (dates)."""
    return {a + i * ONE for a, b in ((_d(x), _d(y)) for x, y in (fill or {}).get(k) or []) for i in range((b - a).days + 1)}


def _mkey(d):
    return "%04d-%02d" % (d.year, d.month)


def _month_days(M):
    y, m = int(M[:4]), int(M[5:7])
    return date(y, m, 1), date(y + (m == 12), m % 12 + 1, 1) - ONE


def _month_list(a, b):
    out, M = [], _mkey(a)
    while M <= _mkey(b):
        out.append(M)
        M = _mkey(_month_days(M)[1] + ONE)
    return out


def _ranges(ds):
    """Sorted days → [[from, to]] runs (ISO)."""
    out = []
    for d in ds:
        if out and _d(out[-1][1]) + ONE == d:
            out[-1][1] = _iso(d)
        else:
            out.append([_iso(d), _iso(d)])
    return out


def _admob_side(cmon, ids, mult):
    """The app's AdMob ids (its own + the same-package ones) → ({cc: {month: USD × (1 − deduction)}}, {month: the
    days with a row, as one mask})."""
    A, mask = {}, {}
    m, dm = (cmon or {}).get("m") or {}, (cmon or {}).get("d") or {}
    for aid in ids:
        for M, by in (m.get(aid) or {}).items():
            for cc, v in (by or {}).items():
                e = A.setdefault(cc, {})
                e[M] = e.get(M, 0.0) + int(v or 0) / 1e6 * mult
        for M, b in (dm.get(aid) or {}).items():
            mask[M] = mask.get(M, 0) | int(b or 0)
    return A, mask


def _admob_hist(cmon, ids, mult):
    """The months the ad-unit × country history (build_static.attach_country_history: "h" its whole months of each
    AdMob id, "hp" the months it holds rows of but not whole) holds whole for the APP → {month: {cc: USD × (1 −
    deduction)}}: only a month every one of the app's AdMob ids with money in it — country report rows or history
    cells — holds whole there (an id with rows that month the history does not hold whole, or with report rows and no
    whole history month: the month stays as the report has it). Each id's month as a whole, summed over the ids; the
    caller takes it only where the report itself does not hold the month whole."""
    h, m = (cmon or {}).get("h") or {}, (cmon or {}).get("m") or {}
    if not h:
        return {}
    part = {aid: set((cmon.get("hp") or {}).get(aid) or ()) for aid in ids}
    out = {}
    for M in sorted(set().union(*[set(h.get(aid) or ()) for aid in ids])):
        got = {}
        for aid in ids:
            by = (h.get(aid) or {}).get(M)
            if by is None:
                if M in part[aid] or (m.get(aid) or {}).get(M):
                    got = None                          # this id's money that month is not whole in the history
                    break
                continue
            for cc, v in by.items():
                got[cc] = got.get(cc, 0.0) + int(v or 0) / 1e6 * mult
        if got:
            out[M] = got
    return out


def _admob_whole(mask, M):
    """Every day of month M known on the AdMob side: a row, or a one-day hole between two rows (a real 0 — the known-day
    rule of active._rev_series; a day after the report's last row is never known)."""
    first, last = _month_days(M)

    def has(d):
        return bool(mask.get(_mkey(d), 0) >> (d.day - 1) & 1)
    d = first
    while d <= last:
        if not has(d) and not (has(d - ONE) and has(d + ONE)):
            return False
        d += ONE
    return True


def _appk(P, months):
    """The app's own AdMob ÷ GA4 scale per month: its weekly kf weighted by the GA4 revenue of each day (no GA4 day in
    the month: kf at its middle)."""
    kf = P["sc"]["kf"]
    num, den = {}, {}
    for d, g in (P["sc"].get("G") or {}).items():
        M = _mkey(d)
        if g:
            num[M] = num.get(M, 0.0) + g * kf(d)[0]
            den[M] = den.get(M, 0.0) + g
    out = {}
    for M in months:
        if den.get(M, 0) > 0:
            out[M] = num[M] / den[M]
        else:
            a, b = _month_days(M)
            out[M] = kf(a + (b - a) / 2)[0]
    return out


def _kc(G, A, whole, months, appk):
    """{cc: {month: (k_c, src, ≈ of the raw ratio)}} — each country's AdMob ÷ GA4 per activity month (see the module
    doc): its own whole month ("own"), else a whole month pooled with the whole months ≤ ±KC_POOL ("pool"), else — a
    thin month, or one not whole on both sides (never another month's k_c borrowed: owner, 21 Oct 2026, real data only)
    — the app's k ("app", ≈); GA4's "(not set)" always the app's."""
    lo, hi = val.K_CLAMP
    okl, okh = val.K_OK
    out = {}
    for cc, g0 in G.items():
        g, a, tab = {M: v / 1e6 for M, v in g0.items()}, A.get(cc) or {}, {}
        for i, M in enumerate(months):
            raw = src = None
            if cc != NO_CC and M in whole:
                for r in range(KC_POOL + 1):
                    ms = [x for x in months[max(0, i - r):i + r + 1] if x in whole]
                    sa, sg = sum(a.get(x, 0.0) for x in ms), sum(g.get(x, 0.0) for x in ms)
                    if ms and sa >= val.K_MIN_USD and sg >= val.K_MIN_USD:
                        raw, src = sa / sg, ("own" if r == 0 else "pool")
                        break
            tab[M] = (appk[M], "app", True) if raw is None else (min(max(raw, lo), hi), src, not okl <= raw <= okh)
        out[cc] = tab
    return out


def _geo_app(geo, sids, sdaily, spend, days, has_spend=True):
    """Google Ads cost by country × install day of the app's own spend stores → ({cc: {X: (base micros, downloads |
    None)}}, the days whose split is unknown (outside the spend cache's span, a store spent that day with no committed
    geo day, or a store whose committed split does not tie to the spend cache's cost of that day — short by ≤
    GEO_SHORT_MAX on a settled day is known, the rest "Not split"), the "geo" stats)."""
    gd = (geo or {}).get("days") or {}
    first = _d(spend["first"]) if has_spend and spend and spend.get("first") else None
    till = _d(spend["till"]) if has_spend and spend and spend.get("till") else None
    cost, unk, seen = {}, [], []
    tot = xx = sp = untied = short = shortc = 0

    def gsum(ent):
        return sum(int(v[0] or 0) for v in ent.values() if isinstance(v, list) and v)

    def tie(s, k):
        """None: the store's day is known (no spend, or a split that ties); "short": known — Google Ads named a country
        for all but ≤ GEO_SHORT_MAX of the cost (its geographic report leaves some cost with no country; that rest is
        "Not split", never given to a country); "none": spent, no split; "off": a split that does not tie (a store-day
        committed {} while it spent, an account not asked, more than the spend cache, the cost restated since)."""
        c = int((sdaily.get(s) or {}).get(k) or 0)
        ent = (gd.get(s) or {}).get(k)
        if ent is None:
            return "none" if c else None
        g = gsum(ent)
        if abs(g - c) <= max(GEO_TIE_REL * abs(c), GEO_TIE_ABS):
            return None
        settled = till is not None and _d(k) <= till - timedelta(days=GEO_SHORT_SETTLE)
        return "short" if settled and 0 < g < c and c - g <= GEO_SHORT_MAX * c else "off"
    for X in days:
        k = _iso(X)
        why = {tie(s, k) for s in sids} if first and till and first <= X <= till else {"span"}
        if why - {None, "short"}:
            unk.append(X)
            untied += "off" in why
            continue
        agg, was_short = {}, False
        for s in sids:
            sp += int((sdaily.get(s) or {}).get(k) or 0)
            ent = (gd.get(s) or {}).get(k)
            if ent is None:
                continue
            seen.append(X)
            c_s, g_s = int((sdaily.get(s) or {}).get(k) or 0), gsum(ent)
            if c_s - g_s > max(GEO_TIE_REL * abs(c_s), GEO_TIE_ABS):     # "short": the rest has no country — Not split
                e = agg.setdefault(NOT_SPLIT, [0, 0.0, False])
                e[0] += c_s - g_s
                e[2] = True
                was_short = True
                shortc += c_s - g_s
            for cc, v in ent.items():
                if not isinstance(v, list) or not v:
                    continue
                e = agg.setdefault(cc, [0, 0.0, False])
                e[0] += int(v[0] or 0)
                if len(v) > 1 and v[1] is not None:
                    e[1] += float(v[1])
                else:
                    e[2] = True
        short += was_short                                      # install days (a day with two short stores: one)
        for cc, (c, dl, dln) in agg.items():
            tot += c
            xx += c if cc == NOT_SPLIT else 0
            cost.setdefault(cc, {})[X] = (c, None if dln else round(dl, 2))
    st = {"from": _iso(min(seen)) if seen else None, "till": _iso(max(seen)) if seen else None,
          "known_days": len(days) - len(unk), "unknown_days": len(unk), "untied_days": untied, "unk": _ranges(unk),
          "short_days": short, "short_share": _r(shortc / sp) if sp and short else None,
          "xx_share": _r(xx / tot) if tot else None, "cov": _r(tot / sp) if sp else None}
    return cost, set(unk), st


def _zrow(X, thru, fthru, unk, cc, billed=True):
    """The row the page makes of a short [X] (roi_frontend's zx — the same rule): a day of a country with no installs,
    no revenue and no Ads cost (spend 0 on a known day, null on an unknown one / "Unknown country"), its cells 0 as far
    as the cube read through (final as far as it folded through); "Not split": spend only. The build writes [X] only
    when the row it made is exactly this one."""
    t = [None] * len(T)
    if cc == NOT_SPLIT:
        sp = None if unk else 0.0
        return {"X": X, "n": None, "na": None, "sp": sp, "spi": sp if billed else None, "d": None, "df": 0, "u": None,
                "t": t, "s": None, "sd": None, "be": None, "st": "N/A", "q": False, "qo": 0}
    obs = min(gco.LAGS - 1, (thru - X).days)
    df = max(0, min(obs, (fthru - X).days) + 1)
    for j, a in enumerate(T):
        if a <= 30 and a < df:
            t[j] = 0.0
    m = []
    if df > 30:
        while X + timedelta(days=LATE_STEP * (len(m) + 2)) <= thru:
            m.append(0.0)
    mf = 0
    while mf < len(m) and X + timedelta(days=LATE_STEP * (mf + 2)) <= fthru:
        mf += 1
    for a in (60, 90, 180):
        if a // LATE_STEP - 2 < mf:
            t[T.index(a)] = 0.0
    sd = X + timedelta(days=obs)
    if m and X + timedelta(days=LATE_STEP * (len(m) + 1)) > min(sd, X + timedelta(days=T[-1])):
        sd = X + timedelta(days=LATE_STEP * (len(m) + 1))
    sp = None if (unk or cc == NO_CC) else 0.0
    r = {"X": X, "n": 0, "na": None, "sp": sp, "spi": sp if billed else None, "d": [0.0] * (obs + 1), "df": df,
         "u": None, "t": t, "s": 0.0, "sd": _iso(sd), "be": None, "st": "N/A", "q": False, "qo": 0}
    if m:
        r.update(m=m, mf=mf)
    return r


def _tzh(tz_a, tz_g, M):
    """Hours GA4's day starts before AdMob's (the month's middle; None: a time zone unknown)."""
    try:
        from zoneinfo import ZoneInfo
        mid = datetime(int(M[:4]), int(M[5:7]), 15, 12, tzinfo=timezone.utc)
        oa, og = mid.astimezone(ZoneInfo(tz_a)).utcoffset(), mid.astimezone(ZoneInfo(tz_g)).utcoffset()
        return round((og - oa).total_seconds() / 3600, 2)
    except Exception:
        return None


def _ads_tz(data_dir):
    """Google Ads store → the time zones of the accounts its campaigns spend from (fetch.gads_hourly's month files: the
    account's zone + campaign → store; one month in memory at a time) — the zone the Ads day (segments.date) is in."""
    from .fetch import gads_hourly as gh
    mf, out = gh.months(data_dir), {}
    for m in mf.months():
        f = mf.peek(m)
        for acct, cs in (f.get("h") or {}).items():
            tz = (f.get("tz") or {}).get(acct)
            for cid in cs or {}:
                s = (f.get("camp") or {}).get(cid)
                if s:
                    out.setdefault(s, set()).add(tz or "")
        mf.got.pop(m, None)
    return out


def _json(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _zrows(thru, fthru, billed):
    """→ zrow(X, unk, cc): (_zrow's row of a day with nothing + z=1, its _row_out) — made once per (day, unknown, "--"
    / "XX" / any other country: _zrow reads cc only as those two) for every country of one app and never changed after:
    each use takes its own dict() copy (its lists are only read)."""
    zc = {}

    def zrow(X, u, cc):
        k = (X, u, cc == NO_CC, cc == NOT_SPLIT)
        z = zc.get(k)
        if z is None:
            r = dict(_zrow(X, thru, fthru, u, cc, billed), z=1)
            z = zc[k] = (r, _row_out(r))
        return z
    return zrow


def _write_packs(jobs, write=None):
    """[(path, raw bytes)] → each written by write_gz_stable (or `write`: ⚖️ the paid pass's scratch files, _gz_fast),
    side by side (zlib lets go of the GIL while it compresses: every file's bytes are exactly a one-by-one write's).
    Raises the first failure, after every write ended."""
    write = write or write_gz_stable
    if len(jobs) <= 1 or PACK_THREADS <= 1:
        for p, raw in jobs:
            write(p, raw)
        return
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(len(jobs), PACK_THREADS)) as ex:
        futs = [ex.submit(write, p, raw) for p, raw in jobs]
    for f in futs:
        f.result()


def _gz_fast(path, raw):
    """⚖️ A scratch file of the paid pass (PAID_DIR: read once by this build's Breakeven step, never committed, never
    deployed) — gzip at level 1 (the readers' format at a fraction of level 9's time), written once a build (a fresh
    folder: nothing to compare with)."""
    with open(path, "wb") as f:
        f.write(gzip.compress(raw, compresslevel=1, mtime=0))


def _runs_of(days):
    """Sorted ISO days → [[first, last]] of each run of consecutive days."""
    out = []
    for D in days:
        if out and _d(out[-1][1]) + timedelta(days=1) == _d(D):
            out[-1][1] = D
        else:
            out.append([D, D])
    return out


def _cty_users(cv, hs, last):
    """👥 The country users' days hs … last (fetch.ga4_cube u "c", through _Cty): "known" (a day whose users are kept,
    or read with no row at all: no user) and the file's note ("info", cd "uu": days kept, days with no row, days /
    user-days with users GA4 gave no install day or no country — "(other)", a "(not set)" install day —, days flagged,
    and those days themselves as runs "ou_r" / "fl_r" [[first, last]]: the page marks a users cell whose activity day is
    in one; the ≈ bits of the revenue cells never change with users)."""
    n = (last - hs).days + 1
    known = bytearray(max(0, n))
    for i in range(max(0, n)):
        D = _iso(hs + timedelta(days=i))
        known[i] = 1 if D in cv.KD or D in cv.Z else 0
    h0 = _iso(hs)
    info = {"days": len(cv.KD), "zero": sum(1 for D in cv.Z if D >= h0 and D not in cv.KD), "ou_days": len(cv.OU),
            "ou": sum(cv.OU.values()), "fl_days": len(cv.UF), "ou_r": _runs_of(sorted(cv.OU)),
            "fl_r": _runs_of(sorted(cv.UF))}
    return {"n": max(0, n), "known": known, "info": info}


def _row_users(r, ux, Uc, Wc, hs):
    """👥 One country row → r["u"]: users active on day 0 … len(d) − 1 of its install day (day 0 = its own installs n,
    the cube's "e"; then each day whose users are kept, null where not), r["mu"]: users on each 30-day column's day
    (aligned with m; only when one is known), r["uz"]: no user past day 0 (a row with nothing else stays [X]). Never a
    revenue ≈ bit: a day whose users GA4 left with no install day / country, or flagged, is in cd "uu" ("ou_r" /
    "fl_r") — their size there, never spread."""
    d = r.get("d")
    if d is None:
        return
    i0, Xi, n = (r["X"] - hs).days, _iso(r["X"]), ux["n"]
    known = ux["known"]
    ua, u, nz = Uc.get(Xi), [int(r["n"] or 0)], False
    for L in range(1, len(d)):
        i = i0 + L
        if 0 <= i < n and known[i]:
            v = int(ua[L]) if ua is not None else 0
            nz = nz or v > 0
            u.append(v)
        else:
            u.append(None)
    r["u"] = u
    if r.get("m"):
        wd, wa = {}, Wc.get(Xi) or ()
        for j in range(0, len(wa), 2):
            wd[wa[j]] = wd.get(wa[j], 0) + wa[j + 1]
        mu = []
        for jx in range(len(r["m"])):
            i = i0 + LATE_STEP * (jx + 2)
            if 0 <= i < n and known[i]:
                v = int(wd.get(LATE_STEP * (jx + 2), 0))
                nz = nz or v > 0
                mu.append(v)
            else:
                mu.append(None)
        if any(v is not None for v in mu):
            r["mu"] = mu
    r["uz"] = not nz


def _cp_day(r, hs):
    """🌍 One country install-day row (_cohorts / _cty) → the board's day: [days since hs, installs, Google Ads USD | null
    (not known), as billed | null, users back on day 1 | null (not kept / not final), revenue at each CP_A age …
    (AdMob-matched, final only; the trailing unknown ages left out)] — or None (nothing of its own)."""
    t, m, mf = r.get("t") or [], r.get("m") or [], r.get("mf") or 0
    rev = []
    for a in CP_A:
        if a <= 30:
            v = t[T.index(a)] if t else None
        else:
            j = a // LATE_STEP - 2
            v = m[j] if (a % LATE_STEP == 0 and j < mf and j < len(m)) else None
        rev.append(None if v is None else round(v, 2))
    while rev and rev[-1] is None:
        rev.pop()
    n, sp, u = r.get("n") or 0, r.get("sp"), r.get("u")
    if not n and not sp and not any(rev):
        return None
    u1 = u[1] if (u and len(u) > 1 and u[1] is not None and (r.get("df") or 0) >= 2) else None
    spi = r.get("spi")
    return [(r["X"] - hs).days, int(n), None if sp is None else round(sp, 2), None if spi is None else round(spi, 2),
            None if u1 is None else int(u1)] + rev


def _months_back(d, k):
    """The same day k calendar months before d (the month's last day when it is shorter)."""
    y, m = d.year, d.month - k
    while m <= 0:
        y, m = y - 1, m + 12
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return date(y, m, min(d.day, (nxt - ONE).day))


def _cp_periods(first, last):
    """🌍 The board's period buttons (owner, 2 Nov 2026: "default all time … jo period select kiya uska data jo bhi ho
    available"; 3 Nov: every picker Today · Yesterday · 7 days · This month · Last month · 30 / 60 / 90 days · All time ·
    Custom — Custom on the page) → [(key, first day, last day)] inside first … last (a period wholly outside: left out)."""
    tm0 = last.replace(day=1)
    lm1 = tm0 - ONE
    out = []
    for k, lo, hi in (("today", last, last), ("yday", last - ONE, last - ONE), ("7", last - timedelta(days=6), last),
                      ("30", last - timedelta(days=29), last), ("60", last - timedelta(days=59), last),
                      ("90", last - timedelta(days=89), last), ("tm", tm0, last), ("lm", lm1.replace(day=1), lm1),
                      ("3m", _months_back(last, 3) + ONE, last), ("6m", _months_back(last, 6) + ONE, last),
                      ("all", first, last)):
        lo, hi = max(lo, first), min(hi, last)
        if lo <= hi:
            out.append((k, lo, hi))
    return out


def _cp_sum(rows, idx, i0, i1, ar):
    """One country's board days (sorted; idx = their day numbers) over install days i0 … i1 → [installs, installs of
    the days with a known Google Ads cost, that cost (USD), as billed (null: not billed), users back on day 1, installs
    of the days that count is final for, then per CP_A age: revenue, Ads cost, installs of the days FINAL at that age
    with a known cost] (the trailing empty ages left out) or None (nothing). ar: the period's first / last day used at
    each age (every country), widened here."""
    lo, hi = bisect.bisect_left(idx, i0), bisect.bisect_right(idx, i1)
    if lo >= hi:
        return None
    na = len(CP_A)
    n = nk = u1 = nu1 = 0
    sp = spi = 0.0
    spi_ok = True
    R, S, Nn = [0.0] * na, [0.0] * na, [0] * na
    for k in range(lo, hi):
        r = rows[k]
        i, rn, rsp = r[0], r[1], r[2]
        n += rn
        if r[4] is not None:
            u1 += r[4]
            nu1 += rn
        if rsp is None:
            continue
        nk += rn
        sp += rsp
        if r[3] is None:
            spi_ok = False
        else:
            spi += r[3]
        for j in range(len(r) - 5):
            v = r[5 + j]
            if v is None:
                continue
            R[j] += v
            S[j] += rsp
            Nn[j] += rn
            e = ar[j]
            if e is None:
                ar[j] = [i, i]
            elif i < e[0]:
                e[0] = i
            elif i > e[1]:
                e[1] = i
    if not n and not sp and not any(R):
        return None
    out = [n, nk, round(sp, 2), round(spi, 2) if spi_ok else None, u1, nu1]
    k = na
    while k and not (Nn[k - 1] or S[k - 1] or R[k - 1]):
        k -= 1
    for j in range(k):
        out += [round(R[j], 2), round(S[j], 2), Nn[j]]
    return out


def _cp_files(days_by_cc, hs, thru, fthru, bid, key, out_dir):
    """🌍 The countries board's two files → (names, cd["cp"]): roi_<key>_cp.json.gz = every period button's sums per
    country ({"v", "b" (the packs' build: the same rows), "key", "from", "thru", "fthru", "first" (the first day with
    installs), "A": CP_A, "P": {period: {"lo", "hi", "ar": [[first, last day used] | null per age], "c": {cc: _cp_sum}}}})
    and roi_<key>_cpd.json.gz = every country's board days (_cp_day) for Custom (read by the page only then)."""
    idx = {cc: [r[0] for r in rs] for cc, rs in days_by_cc.items()}
    f0 = min((r[0] for rs in days_by_cc.values() for r in rs if r[1]), default=None)
    P = {}
    for k, lo, hi in _cp_periods(hs, thru):
        i0, i1, ar, c = (lo - hs).days, (hi - hs).days, [None] * len(CP_A), {}
        for cc in sorted(days_by_cc):
            s = _cp_sum(days_by_cc[cc], idx[cc], i0, i1, ar)
            if s is not None:
                c[cc] = s
        while ar and ar[-1] is None:
            ar.pop()
        P[k] = {"lo": _iso(lo), "hi": _iso(hi), "c": c,
                "ar": [None if e is None else [_iso(hs + timedelta(days=e[0])), _iso(hs + timedelta(days=e[1]))]
                       for e in ar]}
    head = {"v": CP_V, "b": bid, "key": key, "from": _iso(hs), "A": list(CP_A)}
    cp = dict(head, thru=_iso(thru), fthru=_iso(fthru), P=P,
              first=_iso(hs + timedelta(days=f0)) if f0 is not None else None)
    cpd = dict(head, c={cc: rs for cc, rs in sorted(days_by_cc.items())})
    names, meta = [], {}
    jobs = []
    for nm, body, kk in (("%s%s_cp.json.gz" % (PREFIX, key), cp, ("file", "v")),
                         ("%s%s_cpd.json.gz" % (PREFIX, key), cpd, ("days", "dv"))):
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        jobs.append((os.path.join(out_dir, nm), raw))
        names.append(nm)
        meta[kk[0]], meta[kk[1]] = nm, hashlib.sha1(raw).hexdigest()[:12]
    _write_packs(jobs)
    return names, meta


def _edges(late, hs):
    """A pass's span by _late's own completeness → (thru: every activity day hs … thru read, fthru: … folded, the
    install days hs … thru, the activity months hs … the newest day read)."""
    info = late["info"]
    thru = _d(info["thru"])
    fthru = hs - ONE
    while fthru < thru and late["fin"](hs, fthru + ONE):
        fthru += ONE
    days = [hs + timedelta(days=i) for i in range((thru - hs).days + 1)]
    months = _month_list(hs, max(thru, _d(info.get("till") or info["thru"])))
    return thru, fthru, days, months


def _px(hs, edges, P, kc, appk, unp, cost, unk, billed, fxg, spend):
    """The country rows' context of one pass (_cc_rows / _cc_out / _ns_out): its span (_edges), each country's AdMob ÷
    GA4 by activity month (kc, the app's k where none: appk; unp: each month's GA4 share without a country), Google Ads
    by country × install day (cost, unk: the days not known, billed, fxg), the app's spend span, each day's month once
    (kf_c's key), and — for THIS pass's late only — the 30-day walk once per install day and the zero row once a day."""
    thru, fthru, days, months = edges
    return {"hs": hs, "thru": thru, "fthru": fthru, "days": days, "months": months, "kc": kc, "appk": appk,
            "unp": unp, "cost": cost, "unk": unk, "billed": billed, "fxg": fxg, "spend": spend, "pre": P["pre"],
            "S": P["S"], "ym": [(D.year, D.month) for D in days], "mkd": [_mkey(D) for D in days],
            "walk": _walk_memo(), "zrow": _zrows(thru, fthru, billed)}


def _cc_set(cv, cost, thru):
    """A pass's countries: every one its cube's cells name + every one Google Ads spent in through thru (Ads alone
    makes a row, never the filter)."""
    ccs = {cc for cc in set(cv.E) | set(cv.N) | set(cv.C)
           if (cv.E.get(cc) or cv.N.get(cc) or cv.C.get(cc))}
    ccs |= {cc for cc, xs in cost.items() if cc != NOT_SPLIT and any(c for X, (c, _) in xs.items() if X <= thru)}
    return ccs


def _tm(r):
    """A row with no install-day read past day 30 (xs empty: the 🌍 country rows, ⚖️ the paid All row): t at day 60 /
    90 / 180 from its 30-day columns once final there."""
    if r.get("m"):
        for a_ in (60, 90, 180):
            if a_ // LATE_STEP - 2 < r["mf"]:
                r["t"][T.index(a_)] = r["m"][a_ // LATE_STEP - 2]


def _post(r, late, kbits=None):
    """One _cohorts row of a pass's own cube cells (the 🌍 country rows, ⚖️ the paid All row), after its spend / users:
    t at day 60 / 90 / 180 from its 30-day columns once final there (_tm), and its ≈ bits — only on a row with
    something of its own to be off (never a short one): late's bits of every activity day the row uses (2: a day the
    cube measured loss on, 4: one GA4 flagged — the cells are the cube's own) | kbits(r, nd) (a country row's k_c bits;
    nd: how many of its D0 … D30 cells it has)."""
    _tm(r)
    bits = 0
    if r["n"] or (r["s"] or 0) > 0 or (r["sp"] or 0) > 0 or r["na"]:
        X, nd = r["X"], len(r["d"] or [])
        end = X + timedelta(days=max(nd - 1, LATE_STEP * (len(r["m"]) + 1) if r.get("m") else -1))
        bits = late["q"](X, end) if end >= X else 0
        if kbits is not None:
            bits |= kbits(r, nd)
    r["qo"] = bits


def _cc_rows(cc, cv, late, px, ux=None):
    """ONE country's install-day rows of a pass (see the module doc) — the all-users 🌍 rows and the ⚖️ paid pass's,
    one code: the cells of `cc` in the pass's _Cty (E / N: ages 0 … 30 and installs, C: the 30-day buckets by activity
    month; U / W: users, only with ux), each activity month on kM (the country's k_c, else the app's k), its Google Ads
    cost by install day (px "cost": spend / Ads downloads; a day in px "unk" and "Unknown country": null), _cohorts with
    `late`'s completeness (edge: px "fthru"), _post (+ bits 8 / 16 / 64 of the k_c months its revenue uses) → (every
    day hs … thru as a row — a day with nothing: the zero row, z = 1 —, its statuses; kM)."""
    hs, thru, fthru, months = px["hs"], px["thru"], px["fthru"], px["months"]
    unk, unp, mkd, spend = px["unk"], px["unp"], px["mkd"], px["spend"]
    tab, appk = px["kc"].get(cc) or {}, px["appk"]
    kM = {M: tab.get(M) or (appk[M], "app", True) for M in months}
    kfm = {(int(M[:4]), int(M[5:7])): (k[0], "ok", False, k[0]) for M, k in kM.items()}
    kl = kfm[(int(months[-1][:4]), int(months[-1][5:7]))]

    def kf_c(day, kfm=kfm, kl=kl):
        return kfm.get((day.year, day.month), kl)
    Ec, Nc, Cc = cv.E.get(cc) or {}, cv.N.get(cc) or {}, cv.C.get(cc) or {}
    co_x = {X: {"r": list(arr), "u": [Nc.get(X, 0)]} for X, arr in Ec.items()}
    for X, n in Nc.items():
        co_x.setdefault(X, {"r": [], "u": [n]})
    B = {}
    for X, cx in Cc.items():
        b = B.setdefault(X, {})
        co_x.setdefault(X, {"r": [], "u": [0]})
        for j, M, v in cv.pairs(cx):
            b[j] = b.get(j, 0.0) + v / 1e6 * (kM.get(M) or (kl[0],))[0]
    sc = (px["cost"].get(cc) or {}) if cc != NO_CC else {}
    for X in sc:
        co_x.setdefault(_iso(X), {"r": [], "u": [0]})
    Uc, Wc = (cv.U.get(cc) or {}, cv.W.get(cc) or {}) if ux is not None else ({}, {})
    for X in set(Uc) | set(Wc):                     # 👥 an install day with users only: its row too
        co_x.setdefault(X, {"r": [], "u": [0]})
    sp_c = None
    if cc != NO_CC and spend and spend.get("first") and spend.get("till"):
        sp_c = {"first": spend["first"], "till": spend["till"], "daily": {_iso(X): c for X, (c, _) in sc.items()},
                "installs": {_iso(X): dl for X, (_, dl) in sc.items() if dl is not None}}
    Pc = {"pre": px["pre"], "sc": {"kf": kf_c, "kd": [kfm.get(t, kl)[0] for t in px["ym"]]}, "xs": {}, "S": px["S"],
          "hs": hs}
    got = _cohorts(Pc, sp_c, px["fxg"], {"read_today": _iso(thru), "x": co_x}, thru,
                   {"B": B, "full": late["full"], "fin": late["fin"], "q": late["q"], "walk": px["walk"]}, edge=fthru)
    co_x = B = None

    def kbits(r, nd):                               # the k_c months the row's revenue uses: ≈ when on the app's k
        bits = 0                                    # (16), outside 0.8 – 1.25 (8), > UNP_LIM without a country (64)
        X = r["X"]
        i0, Xi, nm = (X - hs).days, _iso(X), len(r.get("m") or [])
        used = {mkd[i0 + L] for L, v in enumerate((Ec.get(Xi) or [])[:nd]) if v}
        used |= {M for j, M, v in cv.pairs(Cc.get(Xi)) if v and j <= nm}
        for M in used:
            k = kM.get(M)
            if k and k[1] == "app":
                bits |= 16
            else:
                bits |= 8 if k and k[2] else 0
            if cc != NO_CC and unp.get(M, 0) > UNP_LIM:
                bits |= 64
        return bits
    by = {}
    for r in got:
        X = r["X"]
        r["u"], r["q"] = None, False
        if ux is not None:                          # 👥 u (0 … 30) and mu (each column): never a revenue bit
            _row_users(r, ux, Uc, Wc, hs)
        if X in unk or cc == NO_CC:
            r["sp"] = r["spi"] = r["na"] = r["be"] = None
        elif not px["billed"]:
            r["spi"] = None
        _post(r, late, kbits)
        by[X] = r
    zrow = px["zrow"]
    full = [by.get(X) or dict(zrow(X, X in unk, cc)[0]) for X in px["days"]]
    _statuses(full)
    return full, kM


def _cc_out(full, px, cc):
    """One country's rows of a pass (_cc_rows) → (its pack rows — a day with nothing written [X]: exactly the row the
    page makes of it, roi_frontend's zx —, installs, Google Ads USD, as billed, any day's cost known, N/A days)."""
    zrow, unk = px["zrow"], px["unk"]
    rows_out, n_tot, sp_tot, spi_tot, known, na_days = [], 0, 0.0, 0.0, False, 0
    for r in full:
        X = r["X"]
        if r.get("z"):                              # a day the cube and Google Ads have nothing of: the page's row
            rows_out.append([_iso(X)])
        else:
            ro, zr = _row_out(r), zrow(X, X in unk, cc)[1]
            if r["n"] == 0 and r.get("uz") and ro != zr:   # 👥 no user at all on a row with nothing else: the
                ro2 = _row_out(dict(r, u=None, mu=None))    # page's [X] as before (it has nothing to show)
                ro = ro2 if ro2 == zr else ro
            rows_out.append([ro[0]] if r["n"] == 0 and ro == zr else ro)
        n_tot += r["n"] or 0
        na_days += r["st"] == "N/A"
        if r["sp"] is not None:
            known = True
            sp_tot += r["sp"]
            spi_tot += r["spi"] or 0
    return rows_out, n_tot, sp_tot, spi_tot, known, na_days


def _ns_out(px, loss):
    """"Not split" of a pass: Google Ads' unmapped cost by install day (GA4's "(other)" has no install day: the loss
    note) → (its rows, its board days, USD, as billed, any day known), or None (no unmapped cost and no loss)."""
    hs, thru, fthru, unk, billed, fxg = px["hs"], px["thru"], px["fthru"], px["unk"], px["billed"], px["fxg"]
    ns = px["cost"].get(NOT_SPLIT) or {}
    if not (ns or loss):
        return None
    rows_out, cr, sp_tot, spi_tot, known = [], [], 0.0, 0.0, False
    for X in px["days"]:
        u = X in unk
        c, dl = ns.get(X, (0, None))
        spi = None if u else c / 1e6
        sp = None if u else spi * (fxg(X) or 0)
        r = {"X": X, "n": None, "na": None if u else dl, "sp": sp, "spi": spi if billed else None, "d": None,
             "df": 0, "u": None, "t": [None] * len(T), "s": None, "sd": None, "be": None, "st": "N/A", "q": False,
             "qo": 0}
        ro = _row_out(r)
        rows_out.append([ro[0]] if ro == _row_out(_zrow(X, thru, fthru, u, NOT_SPLIT, billed)) else ro)
        x = _cp_day(r, hs)
        if x:
            cr.append(x)
        if sp is not None:
            known = True
            sp_tot += sp
            spi_tot += spi or 0
    return rows_out, cr, sp_tot, spi_tot, known


def _dn_late(data_dir, key):
    """GA4's money of a day's users who installed 45 / 60 days before (fetch.ga4_retcc) → (the activity days read, {cc ("":
    every country): {(age, activity day): micros}}). A day whose countries miss its whole ("(other)", or GA4 answered from
    a part of the users): each scaled to it, as active_build.country_step does with the users."""
    read, out = set(), {}
    for k, rec in grc.load_days(data_dir, key)[0].items():
        if "rw" not in rec:
            continue
        D = _d(k)
        read.add(D)
        for j, a in enumerate(grc.AGES[grc.R0:]):
            named = sum(v[j] for v in rec["r"].values())
            whole = rec["rw"][j] or named
            out.setdefault("", {})[a, D] = whole
            for cc, v in rec["r"].items():
                if v[j]:
                    out.setdefault(cc, {})[a, D] = v[j] * whole / named
    return read, out


def _dn(acc, cc, a, rows, late, k, cty=None, dead=()):
    """📊 One app's money ON day 0 / 1 / 7 / 14 / 30 (/ 45 / 60) of every install day (AdMob-matched, the rows' own) →
    acc.dn[cc] ("": every country, the app's last call), its JSON for finish()'s files: {app_id, app, start, r0, r1 … (one
    value an install day from `start`, to the last day read), cty (every country's file only: the newest day, `cty` at the
    latest, whose countries hold ≥ 80 % of the app's money — GA4 names a new day's countries hours after the day itself;
    none: it has no country)}. late: _dn_late's two, that last day, a Counter (the countries' money of the newest days).
    Day N = the step of the row's cumulative d into N; 45 / 60 = late's × k(day). null = not read, or a day in dead (every
    country's file only: AdMob paid, GA4 has none of it — the page takes it for the countries too), 0 = nobody; a country
    starts on its first install day with money, one with none is left out; no r45 / r60 while their history is still being
    read (the newest days first). A failure costs the card's Day choice only (acc.dn None: finish() writes none of it)."""
    if acc.dn is None or not rows or not late:
        return
    try:
        X0, (read, got, last, named), f, v, new = rows[0]["X"], late, 0, {}, Counter()
        n, got = (last - X0).days + 1, got.get(cc) or {}
        ds = [ZD] * max(0, n)                       # each install day's d (a day without a row: nobody installed)
        for r in rows:
            if r["X"] <= last:
                ds[(r["X"] - X0).days] = r["d"] or (None if r["n"] else ZD)
        for N in DN:
            w = [None if d is None or len(d) <= N or X0 + timedelta(days=i + N) in dead else d[N] - d[N - 1] if N else d[0]
                 for i, d in enumerate(ds[:max(0, n - N)])]
            v[N] = [x if x is None else round(x, 4) or 0 for x in w]
            for i in range(len(w))[-9:]:
                new[X0 + timedelta(days=i + N)] += v[N][i] or 0
        for N in grc.AGES[grc.R0:]:
            days = [X0 + timedelta(days=i + N) for i in range(max(0, n - N))]
            if not days or any(D in read for D in days[:7]):
                v[N] = [(round(got.get((N, D), 0) / 1e6 * k(D), 4) or 0) if D in read and D not in dead else None for D in days]
        if cc:
            f = min((i for w in v.values() for i, x in enumerate(w) if x), default=None)
            if f is None:
                return
            if cc != "--":
                named.update(new)                   # (a Counter's update adds)
        else:
            acc.dnw.append((sum(x or 0 for x in v[0][-30:]), set(v)))
            cty = max((_iso(D) for D in new if cty and _iso(D) <= cty and named[D] >= 0.8 * new[D]), default=None)
        e = {"app_id": a["app_id"], "app": a["app_name"], "start": _iso(X0 + timedelta(days=f)),
             **{"r%d" % N: w[f:] for N, w in v.items()}, **({"cty": cty} if cty else {})}
        acc.dn.setdefault(cc, []).append(
            (a["app_id"], json.dumps(e, ensure_ascii=False, separators=(",", ":"), sort_keys=True)))
    except Exception as e:
        acc.dn = None
        print("roi day revenue skipped: %s" % type(e).__name__, file=sys.stderr)


def _dn_write(acc, out_dir):
    """📊 finish(): the files of acc.dn → (their names, dashboard["roi"]["dn"] = {"v": one hash over them, "n": the days the card
    offers}), or (∅, None). Day 45 / 60 is offered once the apps whose history of it is read hold ≥ 98 % of the money."""
    if not acc.dn:
        return set(), None
    try:
        sig, names, jobs = hashlib.sha1(), set(), []
        for cc, xs in sorted(acc.dn.items()):
            name = DN_CC % cc if cc else DN_FILE
            if DN_RE.match(name):                   # ("--": no country the row can pick)
                raw = ('{"apps":[%s],"v":1}' % ",".join(js for _, js in sorted(xs))).encode("utf-8")
                jobs.append((os.path.join(out_dir, name), raw))
                names.add(name)
                sig.update(raw)
        _write_packs(jobs)
        tot = sum(w for w, _ in acc.dnw)
        late = [N for N in grc.AGES[grc.R0:] if sum(w for w, has in acc.dnw if N in has) >= 0.98 * tot > 0]
        return names, {"v": sig.hexdigest()[:12], "n": list(DN) + late}
    except Exception as e:
        print("roi day revenue skipped: %s" % type(e).__name__, file=sys.stderr)
        return set(), None


def _packs(out, meta, key, dir_, tag, write=None):
    """A pass's countries [(cc, its rows' JSON)] → its packs in dir_: roi_<key>_<tag><NN>.json.gz = {"v", "b", "key",
    "ix", "c": {cc: rows}} — countries by installs, then spend (meta[cc][1] / [2]), then code, filled in turn up to
    PACK_MAX raw bytes (a bigger country alone); "b" = the packs' build: sha1-12 of every country's rows (each pack says
    it too) → (that order, [[file, sha1-12 of its JSON]], the names, "b", {cc: its pack's number})."""
    order = sorted(out, key=lambda x: (-(meta[x[0]][1] or 0), -(meta[x[0]][2] or 0), x[0]))
    groups, cur, size = [], [], 0
    for cc, js in order:
        s = len(js.encode("utf-8")) + len(cc) + 4
        if cur and size + s > PACK_MAX:
            groups.append(cur)
            cur, size = [], 0
        cur.append((cc, js))
        size += s
    if cur:
        groups.append(cur)
    bh = hashlib.sha1()                             # the packs' build: every country's rows (each pack says it too)
    for cc, js in order:
        bh.update((_json(cc) + ":" + js + "\n").encode("utf-8"))
    bid = bh.hexdigest()[:12]
    packs, names, jobs, ix = [], [], [], {}
    for i, grp in enumerate(groups):
        name = "%s%s_%s%02d.json.gz" % (PREFIX, key, tag, i)
        raw = (('{"b":%s,"c":{' % _json(bid)) + ",".join(_json(cc) + ":" + js for cc, js in sorted(grp))
               + '},"ix":%d,"key":%s,"v":%d}' % (i, _json(key), CD_V)).encode("utf-8")
        jobs.append((os.path.join(dir_, name), raw))
        packs.append([name, hashlib.sha1(raw).hexdigest()[:12]])
        names.append(name)
        for cc, _ in grp:
            ix[cc] = i
    _write_packs(jobs, write)
    return order, packs, names, bid, ix


def _geo_more(geo, sids, sdaily, spend, thru, cost, unk):
    """⚖️ The paid pass's Google Ads cost by country × day: the all-users pass's (install days hs … thru) + the same
    split (_geo_app) of the days after thru up to the spend cache's last day — the paid cube may have read further
    than the all-users one; a later day is unknown (null) → {"cost", "unk", "span": the last day split}."""
    till = _d(spend["till"]) if spend and spend.get("till") else None
    if till is None or till <= thru:
        return {"cost": cost, "unk": unk, "span": thru}
    c2, u2, _ = _geo_app(geo, sids, sdaily, spend, [thru + timedelta(days=i) for i in range(1, (till - thru).days + 1)])
    both = {cc: dict(xs) for cc, xs in cost.items()}
    for cc, xs in c2.items():
        both.setdefault(cc, {}).update(xs)
    return {"cost": both, "unk": unk | u2, "span": till}


def _kept(e):
    """⚖️ An exception kept to be raised again later (the paid pass's: ctx "err") — without the frames it came through:
    their locals (the Ads split, an app's every country row) would live as long as it is kept."""
    e.__cause__ = e.__context__ = None
    return e.with_traceback(None)


def _cty(acc, cv, late, P, rows, spend, pre, a, store, rev, ded_rate, ids, key, out_dir, data_dir, ctx=None,
         dnl=None):
    """🌍 Every country's install-day rows (see the module doc) → the packs written + the file's "cd" (None: no country
    in the cube). Raises on a failure (the caller: no "cd", counted). ctx (a dict — ⚖️ the paid pass is on): filled
    with what that pass takes of this one (_paid_pass), never changing a byte of it: each country's AdMob ÷ GA4 by
    month and the app's (kc / appk) with each month's GA4 share without a country (unp), the Google Ads cost by
    country × day (cost / unk, + the days after thru the spend cache knows: _geo_more), billed, fxg. That later split
    is the paid pass's alone: a raise of it never costs this part — kept as ctx "err" (no cost / unk / span / billed /
    fxg then), _paid_pass raises it again (the paid pass "fail", its real type on the health line)."""
    from . import value_build as vb
    if cv.failed:
        raise RuntimeError("the cube's country cells were not all read")
    if not late.get("info", {}).get("thru") or not any(cv.E.values()) and not any(cv.N.values()) \
            and not any(cv.C.values()):
        return None                                 # no country GA4 named: no filter (Ads alone never makes one)
    hs, info = P["hs"], late["info"]
    edges = _edges(late, hs)
    thru, fthru, days, months = edges
    # Google Ads by country × day: only the app's own spend stores read (one month file in memory at a time), the
    # spend cache's span; nothing kept for the next app
    sp_all = (pre or {}).get("spend") or {}
    sdaily = sp_all.get("daily") or {}
    sids = sorted(vb.app_sids(pre, a, store, sdaily)) if sp_all else []
    try:
        from .fetch import gads_geo_day as gdd
        geo = (gdd.load(data_dir, keep=set(sids)) or {}) if sids else {}
    except Exception:
        geo = {}                                    # unreadable: every day a store spent on is unknown ('—'), counted
        acc.cdn["geo_failed"] += 1
    gccy = geo.get("ccy") or (spend or {}).get("ccy") or "USD"
    fxg = val._fx_fn((pre or {}).get("fx"), gccy)[0]
    billed = bool(spend) and gccy == spend.get("ccy")
    cost, unk, gst = _geo_app(geo, sids, sdaily, spend, days)
    if ctx is not None:                             # ⚖️ the paid pass: the same split, past thru too (before geo goes)
        try:                                        # — its own try: a raise there costs only the paid pass (kept for
            ctx.update(_geo_more(geo, sids, sdaily, spend, thru, cost, unk), billed=billed, fxg=fxg)
        except Exception as e:                      # it to raise again), never this part's "cd"
            ctx["err"] = _kept(e)
    geo = None
    gst["billed"] = 1 if billed else 0
    if acc.adtz is None:                            # the Ads day's time zone: the accounts of the app's stores
        try:
            acc.adtz = _ads_tz(data_dir)
        except Exception:
            acc.adtz = {}
    zs = set().union(*[acc.adtz.get(s) or set() for s in sids]) if sids else set()
    gst["tzs"] = len(zs - {""})
    gst["tzh"] = (_tzh(next(iter(zs)), P["tz"], months[-1]) if len(zs) == 1 and "" not in zs and P.get("tz")
                  else None)
    # each country's AdMob ÷ GA4 per activity month
    mult = (1.0 - ded_rate) if ded_rate else 1.0
    A, mask = _admob_side(acc.cmon, list(ids or [a["app_id"]]), mult)
    whole = set()
    for M in months:
        f0, f1 = _month_days(M)
        if f0 >= hs and cv.mdays.get(M, 0) == f1.day and _admob_whole(mask, M):
            whole.add(M)
    hist = _admob_hist(acc.cmon, list(ids or [a["app_id"]]), mult)    # a month the report does not hold whole but the
    for M in months:                                    # ad-unit × country history does, for every id of the app:
        if M in whole or M not in hist:                 # the history's whole month (the same money) — judged on the
            continue                                    # report's own masks above, so it never makes a neighbour
        f0, f1 = _month_days(M)                         # month look whole
        if f0 >= hs and cv.mdays.get(M, 0) == f1.day:
            for e in A.values():
                e.pop(M, None)                          # the report's part of the month goes: the whole one instead
            for cc, v in hist[M].items():
                A.setdefault(cc, {})[M] = v
            whole.add(M)
    hist = None
    appk = _appk(P, months)
    old = _shape(cv, P, appk)
    acc.shm += len(old)
    kc = _kc(cv.G, A, whole, months, appk)
    # GA4's revenue without a country per activity month ("(not set)" + the measured "(other)"), of every row
    unp = {}
    for M in months:
        if cv.tot.get(M, 0) > 0:
            unp[M] = min(1.0, ((cv.G.get(NO_CC) or {}).get(M, 0) + cv.loss.get(M, 0)) / cv.tot[M])
    ut = sum(cv.tot.get(M, 0) for M in unp)
    if ctx is not None:
        ctx.update(kc=kc, appk=appk, unp=unp, old=old)
    # GA4: country not given — per activity month, All (the app's k × GA4's every row of the month: the ledger's t)
    # − Σ every country row's revenue (k_c × that country's GA4 cells, "Unknown country" too), signed: in a month on
    # the countries' own AdMob match (most of its named GA4 revenue on an own / pooled k_c) AdMob's country report
    # already placed it (≈ 0 left); on the app's k it is GA4's measured "(other)" — in no country row
    ng, nga = {}, 0.0
    for M in months:
        if cv.tot.get(M, 0) <= 0:
            continue
        allm, s, named, mine = appk[M] * cv.tot[M] / 1e6, 0.0, 0, 0
        for cc in sorted(cv.G):
            g = (cv.G.get(cc) or {}).get(M, 0)
            if not g:
                continue
            k = (kc.get(cc) or {}).get(M) or (appk[M], "app", True)
            s += k[0] * g / 1e6
            if cc != NO_CC:
                named += g
                mine += g if k[1] in ("own", "pool") else 0
        ng[M] = [_r(allm - s, 6), _r(unp.get(M)), "own" if named and 2 * mine >= named else "app"]   # (to the
        #                                   micro: a small gap never written as 0)
        nga += allm
    ngs = sum(v[0] for v in ng.values())
    kst = {"own_months": 0, "pool_months": 0, "app_months": 0, "est_months": 0,
           "tzh": _tzh((rev or {}).get("tz"), P.get("tz"), months[-1]) if (rev or {}).get("tz") and P.get("tz") else None,
           "unp": {M: _r(v) for M, v in sorted(unp.items())}, "unp_lim": UNP_LIM,
           "unp_all": _r(sum(unp[M] * cv.tot[M] for M in unp) / ut) if ut else None}
    ccs = _cc_set(cv, cost, thru)
    ux = _cty_users(cv, hs, max(thru, _d(info.get("till") or info["thru"]))) if cv.uon else None   # 👥
    if ux is not None:
        ccs |= {cc for cc in set(cv.U) | set(cv.W) if cv.U.get(cc) or cv.W.get(cc)}
    allr = {r["X"]: r for r in rows}
    cpd = {}                                        # 🌍 the board's days per country (_cp_day)
    s30, n30, u30 = {}, {}, {}
    out, meta = [], {}
    px = _px(hs, edges, P, kc, appk, unp, cost, unk, billed, fxg, spend)   # the walk / the zero row: once, for
    for cc in sorted(ccs):                                                 # every country
        full, kM = _cc_rows(cc, cv, late, px, ux)
        _dn(acc, cc, a, full, dnl, lambda D, kM=kM: kM[_iso(D)[:7]][0])                             # 📊
        for M, g in (cv.G.get(cc) or {}).items():
            if g and M in kM:
                k = kM[M]
                kst[k[1] + "_months"] += 1
                kst["est_months"] += bool(k[2] and k[1] != "app")
        cr = [x for x in (_cp_day(r, hs) for r in full) if x]
        if cr:
            cpd[cc] = cr
        rows_out, n_tot, sp_tot, spi_tot, known, na_days = _cc_out(full, px, cc)
        for r in full:
            if r["df"] > 30 and r["d"]:
                X = r["X"]
                s30[X] = s30.get(X, 0.0) + r["d"][30]
                n30[X] = n30.get(X, 0) + (r["n"] or 0)
                if cc == NO_CC:
                    u30[X] = u30.get(X, 0.0) + r["d"][30]
        g = cv.G.get(cc) or {}
        gt = sum(g.values())

        def share(src, g=g, gt=gt, kM=kM):
            return _r(sum(v for M, v in g.items() if (kM.get(M) or ("", "app"))[1] == src) / gt) if gt else None
        out.append((cc, _json(rows_out)))
        meta[cc] = [cc, n_tot, _r(sp_tot) if known else None, _r(spi_tot, 2) if known and billed else None, None,
                    na_days, share("app")]
        del full, rows_out, cr
        cv.E.pop(cc, None), cv.N.pop(cc, None), cv.C.pop(cc, None)     # its cells are in its JSON now: let them go
        cv.U.pop(cc, None), cv.W.pop(cc, None)
    # "Not split": Google Ads' unmapped cost by install day (GA4's "(other)" has no install day: the loss note)
    ns = _ns_out(px, cv.loss)
    if ns is not None:
        rows_out, cr, sp_tot, spi_tot, known = ns
        if cr:
            cpd[NOT_SPLIT] = cr
        out.append((NOT_SPLIT, _json(rows_out)))
        meta[NOT_SPLIT] = [NOT_SPLIT, None, _r(sp_tot) if known else None, _r(spi_tot, 2) if known and billed else None,
                           None, None, None]
    px = ns = None
    if not out:
        return None
    # packs: by installs, then spend, then code; filled in turn up to PACK_MAX (a bigger country alone)
    order, packs, names, bid, ix = _packs(out, meta, key, out_dir, "c")
    for cc, i in ix.items():
        meta[cc][4] = i
    cpm = None
    try:                                            # 🌍 the board's period sums + days (a failure: no "cp")
        cnames, cpm = _cp_files(cpd, hs, thru, fthru, bid, key, out_dir)
        names += cnames
    except Exception as e:
        print("roi countries board skipped: %s" % type(e).__name__, file=sys.stderr)
    cpd = None
    # Σ countries vs the All row (D30, the install days both have final): the measured gap of the two k's / reads
    dd = [X for X in days if X in s30 and X + timedelta(days=30) <= fthru and X in allr
          and allr[X]["t"][J30] is not None]
    sa, sc_ = sum(allr[X]["t"][J30] for X in dd), sum(s30[X] for X in dd)
    lusd = sum(v / 1e6 * appk.get(M, 1.0) for M, v in cv.loss.items())
    cd = {"v": CD_V, "b": bid, "packs": packs, "c": [meta[cc] for cc, _ in order], "from": _iso(hs), "to": _iso(thru),
          "thru": _iso(thru), "fthru": _iso(fthru), "newest": info.get("till"), "kc": kst, "geo": gst,
          "loss": {"days": info.get("oth") or 0, "max_share": info.get("omax"), "flag_days": info.get("loss") or 0,
                   "usd": _r(lusd, 2)},
          "diff": {"age": 30, "days": len(dd), "all": _r(sa, 2), "cty": _r(sc_, 2),
                   "rel": _r(sc_ / sa - 1) if sa else None, "n_all": sum(allr[X]["n"] for X in dd),
                   "n_cty": sum(n30.get(X, 0) for X in dd), "unk": _r(sum(u30.get(X, 0.0) for X in dd), 2)},
          "ng": {"m": ng, "usd": _r(ngs, 6), "all": _r(nga, 2), "rel": _r(ngs / nga) if nga else None}}
    if cpm:
        cd["cp"] = cpm
    if ux is not None:                              # 👥 only with users' files: what the country users rest on
        cd["uu"] = ux["info"]
    acc.packs.update(names)
    acc.cdn["apps"] += 1
    acc.cdn["countries"] += len(order)
    acc.cdn["packs"] += len(packs)
    return cd


# ── ⚖️ the Google Ads users' pass (fetch.ga4_cube_paid: the paid cube) ───────────────────────────────────────────────
def _paid_all(cop, P, spend, fxf, late, walk):
    """⚖️ The Google Ads users' All rows from THEIR OWN D0 … D30 read (cop: fetch.ga4_cohort_paid's store of the app's
    stream, its backfill done — ga4_cohort's 2-D read, date × firstSessionDate, with the paid filter: the shape GA4
    answers whole where any read holding install day × country together, the paid cube's, comes from a sample on a
    busy day) — exactly as app_step makes every user's All row from ga4_cohort: _cohorts on the app's weekly k with
    that store, its read_today and its own finality rule (read_today − FINAL_LAG: edge None), the 30-day columns from
    the paid cube (late: its "B", its full / fin / q; walk: the pass's memo, the country rows' too) on top of its D30 —
    but xs EMPTY (the install-day file is every user's: _cohorts would take n, the checkpoints and "so far" from it) and
    every install day from hs — or the later day its backfill began at ("from": ga4_cohort's backfill runs once, from
    the history start it saw, and never reads before it again; a history start moved back after it leaves the days
    before unread) — … read_today: every activity day of those was read (one the read named no Google Ads user of is
    a real 0, never left out); an earlier one has no row (as app_step's All row has no D0 … D30 cell of a day
    ga4_cohort never read). q bit 1: a day of its d whose read kept revenue in
    "(other)" or GA4 flagged with nothing to measure it by (the store's own "lo" / "lf", as app_step's — the tie to
    the install-day read is every user's: nothing of theirs to tie to); the columns' bits as _cohorts gives them (only
    what the row still takes from the paid cube's cells); t at 60 / 90 / 180 from the columns once final (_tm: no
    install-day read past day 30). → the rows (_cohorts' dicts), statused."""
    hs, rt = P["hs"], _d(cop["read_today"])
    fr = (cop.get("backfill") or {}).get("from")
    D = max(hs, _d(fr)) if fr else hs               # (the first install day all of whose days the read covers)
    x = {k: v for k, v in (cop.get("x") or {}).items() if k >= _iso(D)}
    while D <= rt:
        x.setdefault(_iso(D), {"r": [], "u": [0]})
        D += ONE
    got = _cohorts({"pre": P["pre"], "sc": P["sc"], "xs": {}, "S": P["S"], "hs": hs}, spend, fxf,
                   {"read_today": _iso(rt), "x": x}, rt,
                   {"B": late["B"], "full": late["full"], "fin": late["fin"], "q": late["q"], "walk": walk})
    olo = {str(k) for f in ("lo", "lf") for k in (cop.get(f) or {})}
    for r in got:
        if r["d"]:
            r["q"] = any(_iso(r["X"] + timedelta(days=L)) in olo for L in range(len(r["d"])))
        _tm(r)
    _statuses(got)
    return got


def _paid_pass(ctx, P, spend, fxf, data_dir, aid, sid, key, cohortp=False, acc=None):
    """⚖️ One app's rows of Google Ads users only (see the module doc), after its 🌍 country part ran (ctx: what that
    part measured, _cty) → its PAID status ("ok": the files written to PAID_DIR | "busy" | "none"). Raises on a failure
    (the caller: "fail", counted) — also ctx "err", the raise of the Ads split past the all-users thru (_cty kept it):
    raised again where the pass first needs that split (a walk not through yet, or no paid cube: "busy" / "none" as
    ever). The file's "unk" / "billed": the days of its rows whose cost by country is unknown and the split's currency
    — what a short [X] row of its packs expands with (_zrow; the module doc's format contract). One app at a time: the
    paid cube's cells are let go country by country, the rows once in their files — nothing of it is kept for the next
    app but its PAID entry. cohortp (GA4_COHORTP, start): the All rows from the Google Ads users' own D0 … D30 read
    (fetch.ga4_cohort_paid's store of the stream: _paid_all) — "busy" with that store's progress until its backfill is
    done and a refresh read the recent days (no store of the stream yet: "busy", no progress); off: the paid cube's
    country cells summed, as before it. The file's "all": which of the two made its All rows ("cohort" | "cube")."""
    from .fetch import ga4_cube_paid as gcp
    if not PAID_DIR:
        raise RuntimeError("no scratch folder")
    cvp = _Cty(P["hs"])                             # (no clock: the caller's window times this whole pass)
    late = _late(data_dir, aid, sid, P, visit=cvp.visit, cu=gcp.MOD)
    if late is not None and "B" not in late:        # the paid walk has not reached the final edge yet: its progress
        info = late["info"]
        PAID[key] = dict({f: info[f] for f in ("from", "next", "at") if f in info}, st="busy")
        return "busy"
    if cvp.failed:
        raise RuntimeError("the paid cube's country cells were not all read")
    if late is None or not late["info"].get("thru") or not any(cvp.E.values()) and not any(cvp.N.values()) \
            and not any(cvp.C.values()):
        PAID[key] = {"st": "none"}                  # no paid cube of this stream, or nothing in it (no country named)
        return "none"
    cop = None
    if cohortp:                                     # their All rows from their own D0 … D30 read (GA4_COHORTP): only
        from .fetch import ga4_cohort_paid as gcop  # once its backfill is done and a refresh read the recent days
        cop = gcop.MOD.load_store(data_dir, aid)
        if cop is not None and str(cop.get("stream_id") or "") != str(sid or ""):
            cop = None                              # (another stream's: read again from the start, as ga4_cohort's)
        bf = (cop or {}).get("backfill") or {}
        if not (bf.get("done") and (cop or {}).get("read_today")):
            PAID[key] = dict({f: bf[f] for f in ("from", "next") if bf.get(f)}, st="busy")   # its progress
            return "busy"
    if ctx.get("err") is not None:                  # the Ads split past the all-users thru raised (_cty): its own type
        raise ctx.pop("err")                        # (popped: no frame of this pass held by it once it is caught)
    hs, info = P["hs"], late["info"]
    P, lost, fill, adw = ctx.get("Pc") or P, ctx.get("lost") or {}, None, None
    if acc is not None and cop is not None:         # 🧩 their own two reads (🕳), then 🧮 Google Ads' own count
        fill = _fill_step(acc, cvp, cop, tag=" paid", lost=lost, M=P["sc"].get("M"))
        adw = _ads_step(acc, cvp, cop, late, ctx["cost"], spend)
    gone = sorted(set(ctx.get("gone") or ()) | {_iso(D) for D in set(lost) - _filled(fill)})
    edges = _edges(late, hs)                        # the paid cube's OWN completeness (a day it has not folded is not
    thru, fthru, days, months = edges               # final here, whatever the all-users cube has)
    unk = ctx["unk"] | {X for X in days if X > ctx["span"]} if days[-1] > ctx["span"] else ctx["unk"]
    px = _px(hs, edges, P, ctx["kc"], _appk(P, months), ctx["unp"], ctx["cost"], unk, ctx["billed"], ctx["fxg"],
             spend)
    rnew = None                                     # (the paid D0 … D30 read's last day, when it made the All rows)
    if cop is not None:                             # the All rows: their own D0 … D30 read, as every user's (_paid_all)
        rnew = _iso(_d(cop["read_today"]))
        got = _paid_all(cop, P, spend, fxf, late, px["walk"])
        cop = late["B"] = None
    else:
        # the All row: the paid cube's country cells D0 … D30 summed over every country ("--" too) + its 30-day
        # columns (late "B": the app's weekly k, as the All row's), xs EMPTY — the install-day file is every user's:
        # _cohorts would take n, the checkpoints and "so far" from it — and every install day hs … thru (one the paid
        # cube read with no Google Ads user is a real 0, never left out)
        R, N = {}, {}
        for xs in cvp.E.values():
            for X, arr in xs.items():
                cur = R.get(X)
                if cur is None:
                    R[X] = list(arr)
                    continue
                if len(cur) < len(arr):
                    cur.extend([0] * (len(arr) - len(cur)))
                for i, v in enumerate(arr):
                    if v:
                        cur[i] += v
        for xs in cvp.N.values():
            for X, n in xs.items():
                N[X] = N.get(X, 0) + n
        x = {}
        for D in days:
            Xi = _iso(D)
            x[Xi] = {"r": R.pop(Xi, None) or [], "u": [N.get(Xi, 0)]}
        R = N = None
        Pp = {"pre": P["pre"], "sc": P["sc"], "xs": {}, "S": P["S"], "hs": hs}
        got = _cohorts(Pp, spend, fxf, {"read_today": _iso(thru), "x": x}, thru,
                       {"B": late["B"], "full": late["full"], "fin": late["fin"], "q": late["q"], "walk": px["walk"]},
                       edge=fthru)
        x = late["B"] = None
        for r in got:                               # as a country row: no users read, no install-day read to tie to
            r["u"], r["q"] = None, False
            _post(r, late)
        _statuses(got)
    rows = [_row_out(r) for r in got]
    got = None
    # the country rows: the same code as the 🌍 rows, on the all-users k_c and Google Ads cost
    _shape(cvp, P, px["appk"], ctx.get("old") or {})
    out, meta = [], {}
    for cc in sorted(_cc_set(cvp, px["cost"], thru)):
        full, _ = _cc_rows(cc, cvp, late, px)
        rows_out, n_tot, sp_tot, _spi, known, _na = _cc_out(full, px, cc)
        out.append((cc, _json(rows_out)))
        meta[cc] = [cc, n_tot, _r(sp_tot) if known else None]
        del full, rows_out
        cvp.E.pop(cc, None), cvp.N.pop(cc, None), cvp.C.pop(cc, None)   # its cells are in its JSON now: let them go
    ns = _ns_out(px, cvp.loss)
    if ns is not None:
        out.append((NOT_SPLIT, _json(ns[0])))
        meta[NOT_SPLIT] = [NOT_SPLIT, None, _r(ns[2]) if ns[4] else None]
    px = ns = cvp = None
    _, packs, _, bid, _ = _packs(out, meta, key, PAID_DIR, "p", _gz_fast)
    out = meta = None
    name = "%s%s_p.json.gz" % (PREFIX, key)
    body = {"v": PAID_V, "key": key, "b": bid, "rows": rows, "packs": packs, "thru": _iso(thru), "fthru": _iso(fthru),
            "newest": info.get("till") if rnew is None else rnew,
            "loss": {"days": info.get("oth") or 0, "share": info.get("omax")},
            "unk": _ranges(sorted(X for X in unk if X <= thru)), "billed": bool(ctx["billed"]),   # (its [X] rows')
            "all": "cohort" if rnew is not None else "cube"}
    if fill:
        body["fill"] = fill
    if adw:
        body["adw"] = adw
    if gone:
        body["lost"] = gone
    if rnew is not None:                            # "newest": the read its All rows come from — their D0 … D30
        body["cnew"] = info.get("till")             # read's read_today, as every user's file has ga4_cohort's (rows
    #                                                 final through it − FINAL_LAG, none past it: be_build's every
    #                                                 final-cell gate on it); the paid cube's newest day (its packs':
    #                                                 the Organic pass's ages) in its own field
    _gz_fast(os.path.join(PAID_DIR, name), json.dumps(body, ensure_ascii=False, separators=(",", ":"),
                                                      sort_keys=True).encode("utf-8"))
    PAID[key] = {"st": "ok", "file": name}
    return "ok"


def _paid_step(acc, ctx, P, spend, fxf, data_dir, aid, sid, key):
    """⚖️ _paid_pass of one app, failure-isolated: its status counted (the ROI line); a failure costs ONLY the paid pass
    — PAID "fail", the app's scratch files removed, its health line ("roi paid skipped: <Type>"), every other byte of
    the build as without it."""
    try:
        with _sc.stage("roi_paid"):                 # (⏱ measure only, stage_clock: summed over the apps)
            st = _paid_pass(ctx, P, spend, fxf, data_dir, aid, sid, key, cohortp=acc.cohortp, acc=acc)
    except Exception as e:
        _paid_lost(acc, key, type(e).__name__)
        return
    acc.pdn[st] += 1


def _paid_lost(acc, key, why):
    """⚖️ One app's paid pass lost — it raised (_paid_step), or the switch is on and the all-users walk or the 🌍 part
    it rides on raised (app_step: it could not run) → PAID "fail", counted, the app's scratch files removed, its health
    line ("roi paid skipped: <Type>"; why: the type's name) — never a silent no-entry (be_build would read "off")."""
    PAID[key] = {"st": "fail"}
    _paid_rm(key)
    acc.pdn["fail"] += 1
    print("roi paid skipped: %s" % why, file=sys.stderr)


def _paid_rm(key):
    """The app's paid files in PAID_DIR removed (a pass that failed half-way leaves no part of itself)."""
    try:
        for f in os.listdir(PAID_DIR or ""):
            if f.startswith("%s%s_p" % (PREFIX, key)):
                os.remove(os.path.join(PAID_DIR, f))
    except OSError:
        pass


def _appk_q(P, months):
    """The install months whose AdMob ÷ GA4 scale has no AdMob behind it (every week of the month borrowed from another
    week — "nomob" — or none at all) → {month: True}: the Devices page marks their revenue ≈ (never silently GA4's)."""
    kf = P["sc"]["kf"]
    out = {}
    for M in months:
        a, b = _month_days(M)
        flags = set()
        for d in [a + timedelta(days=i) for i in range(0, (b - a).days + 1, 7)] + [b]:   # every week of the month
            try:
                flags.add(kf(d)[1])
            except Exception:
                flags.add(None)
        out[M] = flags <= {"nomob", "none"}
    return out


def _dev(dst, P, pre, spend, sids, rows, data_dir, aid, key, out_dir, info=None):
    """📱 Devices (device_build.build_app): the app's device store (every install day since its first one) + its
    Google Ads cost by country × install day (the 🌍 Countries cost: _geo_app over its own stores, in USD at each day's
    rate) + its AdMob ÷ GA4 per install month (and which months have no AdMob match) + its own revenue curve past 30 /
    90 days → (the ROI file's "dev" stub, the Devices files written), or None."""
    from . import device_build as dvb
    from .fetch import ga4_device as gdv
    f = _d(dst["F"])
    win = gdv.windows(f)
    today = _d(dst["today"]) if dst.get("today") else f
    first = P.get("hs") if P.get("hs") else None
    lo = min([min(w[0] for w in win.values()), today - timedelta(days=gdv.RANGE_DAYS)] + ([first] if first else []))
    hi = max(max(w[1] for w in win.values()), today)
    days = [lo + timedelta(days=i) for i in range((hi - lo).days + 1)]
    cost_usd, unk = {}, set()
    if sids and spend:
        from .fetch import gads_geo_day as gdd
        geo = gdd.load(data_dir, keep=set(sids)) or {}
        fxg = val._fx_fn((pre or {}).get("fx"), geo.get("ccy") or spend.get("ccy") or "USD")[0]
        sdaily = ((pre or {}).get("spend") or {}).get("daily") or {}
        cost, unk, _ = _geo_app(geo, sids, sdaily, spend, days)
        geo = None
        for cc, byx in cost.items():
            if cc == NOT_SPLIT:
                continue
            for X, (c, _dl) in byx.items():
                cost_usd.setdefault(cc, {})[X] = c / 1e6 * (fxg(X) or 0)
    elif not sids:
        unk = set()                                     # no Google Ads store: no cost at all (the "No ads" rows)
    unk = set(unk)
    months = sorted({_mkey(d) for d in days})
    kmap = _appk(P, months)
    qmap = _appk_q(P, months)
    curve = dvb.curve_of(rows, list(T))
    return dvb.build_app(data_dir, gu.file_key(aid), cost_usd, unk, lambda X: kmap.get(_mkey(X)),
                         lambda X: qmap.get(_mkey(X)), curve, first, out_dir, info, fkey=key,
                         view=dst)                      # (the store as app_step read it: never read a second time)


def _dev_last(out_dir, key):
    """The app's Devices stub of the LAST build (its ROI file, still on disk) and every Devices file it points at, or
    None: kept as they are when this build's would be over the size limit."""
    try:
        with gzip.open(os.path.join(out_dir, PREFIX + key + ".json.gz"), "rt", encoding="utf-8") as f:
            dev = (json.load(f) or {}).get("dev")
    except (OSError, ValueError):
        return None
    if not isinstance(dev, dict) or dev.get("v") != 3 or not dev.get("file"):
        return None
    files = {n for n in os.listdir(out_dir) if n.startswith(PREFIX + key + "_dv") and DV_RE.match(n)}
    return dev, files


def app_step(acc, store, a, key, rev, pre, cfg, out_dir, data_dir, now=None, ids=None):
    """One app → roi_<key>.json.gz (+ its summary into acc). Never raises. ids: the AdMob apps on its Play package
    (the ⚙️ ad setting changes read their ad units together, as its revenue)."""
    try:
        from . import value_build as vb
        aid = a["app_id"]
        ida = vb.load_iday(data_dir, aid)
        if ida is None:
            acc.skipped += 1
            return
        hs = val._d(store["history_start"])
        S0 = val.settled_day(ida, hs)
        if S0 is None:
            acc.skipped += 1
            return
        ded = (pre.get("ded") or {}).get(aid) or (pre.get("ded") or {}).get(a["app_name"])
        ded_rate = (ded or {}).get("rate") if cfg.get("deduct", True) else None
        P = val._prep(store, ida, rev, ded_rate, S0)
        spend = vb.app_spend(pre, a, store)
        fxf = val._fx_fn(pre.get("fx"), spend["ccy"])[0] if spend else (lambda d: 1.0)
        co = gco.load_store(data_dir, aid)
        if co is not None and str(co.get("stream_id") or "") != str(store.get("stream_id") or ""):
            co = None
        now = now or datetime.now(timezone.utc)
        today = _d(co["read_today"]) if co and co.get("read_today") else P["S"]
        fclk = getattr(acc.fc, "clock", None)          # 🌍 the country filter: its read rides the cube's one pass;
        cv = _Cty(P["hs"], clock=fclk) if acc.cube else None   # its time never counts in the forecast's budget
        perr = None                                     # ⚖️ the raise that keeps the paid pass from running (its type)
        nw = co.get("read_today") if co else None       # 📊 the install days whose ages 0 … 30 the rows' d holds
        cov = {k for k in ((co or {}).get("x") or {}) if _iso(P["hs"]) <= k <= nw} if nw else set()
        mto = min([x for x in (nw, _rev_last(rev)) if x], default=None)    # … no later than that read's day and AdMob's
        try:                                            # the cohort cube (D60, D90 … the app's age; GA4_CUBE only):
            with _sc.stage("roi_cube"):                 # (⏱ measure only, stage_clock: summed over the apps)
                late = (_late(data_dir, aid, store.get("stream_id"), P, visit=cv.visit, mix=cov, to=mto)
                        if acc.cube else None)          # a bad file costs only those columns
        except Exception as e:
            late, perr = None, type(e).__name__
        old = cv.old if cv is not None else ()          # 🕳 the days GA4 lost while AdMob paid as ever (never one
        lost, Pc = {D: v for D, v in _lost(P["sc"], _own_low(rev, P["tz"], ded_rate)).items()     # GA4 was still
                    if _iso(D) in old}, P           # counting)
        fill = _fill_step(acc, cv, co, fclk, lost=lost, M=P["sc"].get("M")) if late and "B" in late else None    # 🧩
        whole = _filled(fill)                           # … before any row is made
        if whole:                                       # (a filled day's D0 … D30 cells: k as if GA4 had counted it, never
            days = dict(ida["days"])                    # spread over its week — the older buckets keep the week's own)
            for D in whole:
                k, v = _iso(D), int(round(lost[D] * 1e6))
                cv.tot[k[:7]] = cv.tot.get(k[:7], 0) + v - int(days[k].get("rev") or 0)   # … its month's total with it
                days[k] = dict(days[k], rev=v)
            Pc = dict(P, sc=val.scale(dict(ida, days=days), rev, P["tz"], P["hs"], P["S"], ded_rate))
        gone = sorted(_iso(D) for D in lost if D not in whole)
        acc.fln["g"] += len(gone)
        rows = _cohorts(Pc, spend, fxf, co, today, late if late and "B" in late else None)
        if late and "B" in late and gcu.U_USE:         # 👥 users on each 30-day column's day (GA4_CUBE_U_USE)
            _mu_all(rows, P, late, ida.get("days"))
        off, checked = _tie_off(ida, (co or {}).get("x") or {}, ida.get("days"))
        off -= {_iso(D) for D in whole}
        olo = {str(k) for f in ("lo", "lf") for k in ((co or {}).get(f) or {})}   # the D0 … D30 read's "(other)"
        for r in rows:
            if r["d"]:
                r["q"] = any(_iso(r["X"] + timedelta(days=L)) in off or _iso(r["X"] + timedelta(days=L)) in olo
                             for L in range(len(r["d"]))) or any(r["X"] + L * ONE in whole for L in range(7))
        _statuses(rows)
        summ = _summary(rows, P, off, checked, today)
        life = _life(rev, spend, fxf, ded_rate)
        try:
            with gzip.open(os.path.join(out_dir, vb.PREFIX + key + ".json.gz"), "rt", encoding="utf-8") as f:
                detail = json.load(f)
        except (OSError, ValueError):
            detail = None
        H = cfg.get("payback_days") or val.H_DEFAULT
        if acc.beta is None:
            acc.beta = _betas(data_dir)
        try:                                            # ⚖️ GA4's measured paid / organic split (a bad paid
            gp = _ga4p(ida, sorted(set(F4_AGES) | {H}))   # cell costs only it: the ranges then)
        except Exception:
            gp = None
        f4 = _forms(rows, H, acc.beta.get(aid), gp)
        if any(e.get("src") == "ga4" for e in f4["by"].values()):
            acc.f4m += 1
        cty = _countries(detail, H)
        _cut_inr(cty, ida, (pre.get("fx") or {}).get("month"))
        sids = ()
        try:
            sids = vb.app_sids(pre, a, store, (pre.get("spend") or {}).get("daily") or {}) if pre.get("spend") else ()
            cty["months"] = _cty_months(P, ida, pre, sids, fxf)
        except Exception:
            cty["months"] = {}
        dev = None
        try:                                            # 📱 Devices (GA4_DEVICE's store): its own try — a failure costs
            from . import device_build as dvb           # only this block
            from .fetch import ga4_device as gdv
            dst = gdv.load_store(gdv.store_path(data_dir, aid))
            if dst and str(dst.get("stream_id") or "") == str(store.get("stream_id") or ""):
                try:
                    with _sc.stage("roi_device"):       # (⏱ measure only, stage_clock: summed over the apps)
                        got = _dev(dst, P, pre, spend, sids, rows, data_dir, aid, key, out_dir, acc.dvn)
                except dvb.TooBigError:                 # a file over the limit: the page keeps the last good copy
                    acc.dvn["toobig"] += 1
                    got = _dev_last(out_dir, key)
                if got:
                    dev, dfiles = got
                    acc.dvf.update(dfiles)
        except Exception as e:                          # seen (the health banner) and the last good copy kept: its
            acc.dvn["failed"] += 1                      # files are not cleaned away (nor built again next time)
            print("devices skipped: %s" % type(e).__name__, file=sys.stderr)
            got = _dev_last(out_dir, key)
            dev = None
            if got:
                dev, dfiles = got
                acc.dvf.update(dfiles)
        dst = None                                      # the device store is read by nothing below: freed here
        body = {"v": V, "app_id": aid, "app": a["app_name"], "key": key, "tz": P["tz"], "cur": "USD",
                "ccy": spend["ccy"] if spend else None, "S": _iso(P["S"]), "hs": _iso(P["hs"]),
                "newest": co.get("read_today") if co else None, "spend_till": spend.get("till") if spend else None,
                "rev_till": (rev or {}).get("till"), "T": list(T), "lags": gco.LAGS,
                "rows": [_row_out(r) for r in rows], "months": _months(rows), "sum": summ, "life": life,
                "life_till": _life_till(rev, spend), "cty": cty, "f4": f4,
                "consts": {"n_recent": N_RECENT, "n_usual": N_USUAL, "min_spend": MIN_SPEND, "min_n": MIN_N,
                           "worse": WORSE, "watch": WATCH, "better": BETTER, "final_lag": gco.FINAL_LAG,
                           "f4": f4_consts()}}
        if dev:
            body["dev"] = dev
            acc.dvn["apps"] += 1
        if gone:
            body["lost"] = gone                         # (the lost days nothing could fill: be_build's "data check")
        if late is not None:
            body["late"] = late["info"]
        mix = None
        try:                                            # 📊 revenue by install month (own try: a failure costs only it)
            mix = _mix(rows, late, life, _iso(P["hs"]), (spend.get("first"), spend.get("till")) if spend else None)
        except Exception as e:
            print("roi mix skipped: %s" % type(e).__name__, file=sys.stderr)
        if mix:
            body["mix"] = mix
        dnl, cd = [set(), {}, _d(nw) - ONE if nw else P["S"], Counter()], None
        dead = {_d(D) for D in gone} | {D for D, g in (Pc["sc"].get("G") or {}).items() if not g and Pc["sc"]["M"].get(D)}
        try:                                                       # 📊 (own try: a failure costs day 45 / 60 only)
            dnl[:2] = _dn_late(data_dir, key)
            dnl[0] -= set(lost)                                    # (GA4 lost that day's ad revenue: not known)
        except Exception as e:
            print("roi day revenue late skipped: %s" % type(e).__name__, file=sys.stderr)
        if cv is not None and late is not None and "B" in late:   # 🌍 one country's install-day table (own try:
            t0 = fclk() if fclk else None                          # a failure costs only it — no "cd", counted)
            ctx = {} if acc.cubep else None                        # ⚖️ (what the paid pass takes of it)
            try:
                with _sc.stage("roi_country"):
                    cd = _cty(acc, cv, late, Pc, rows, spend, pre, a, store, rev, ded_rate, ids, key, out_dir, data_dir,
                              ctx=ctx, dnl=dnl)
                if cd:
                    body["cd"] = cd
                    if fill:
                        cd["fill"] = fill
            except Exception as e:
                acc.cdn["failed"] += 1
                perr = type(e).__name__
            if cd and ctx:                                         # ⚖️ the Google Ads users' pass (own try: a
                ctx.update(Pc=Pc, lost={D: lost[D] for D in whole}, gone=gone)
                _paid_step(acc, ctx, P, spend, fxf, data_dir, aid, store.get("stream_id"), key)   # failure costs it
            ctx = None                                             # only); its time inside the window below
            if t0 is not None:
                cv.sec += max(0.0, fclk() - t0)
        _dn(acc, "", a, rows, dnl, lambda D: Pc["sc"]["kf"](D)[0], cty=cd["thru"] if cd else None, dead=dead)     # 📊
        if perr and acc.cubep:                                     # ⚖️ the pass could not run (the all-users walk or
            _paid_lost(acc, key, perr)                             # the 🌍 part it rides on raised): "fail", counted
        if cv is not None and fclk and acc.fc is not None:          # the forecast's clock (started on the first app)
            acc.fc.t0 += cv.sec                                     # skips what the country part took: its budget,
        cv = None                                                   # its re-tunes, its numbers as without it
        fcs = None
        ares = None
        try:                                            # ⚙️ the ad setting changes (before the forecast: its back-tests
            from . import adcfg_build as acb            # label them) — a failure costs only them
            if acc.adsrc is not None:
                if acc.ac is None:
                    acc.ac = acb.start(acc.adsrc, data_dir, now)
                with _sc.stage("adcfg"):
                    ares = acb.app_step(acc.ac, aid, key, store, ids)
        except Exception:
            ares = None
        try:                                            # 🔮 the forecast (its own budget and daily cadence; a failure
            from . import forecast_build as fob         # costs only it)
            if acc.fc is None:
                acc.fc = fob.start(data_dir, now, cal=acc.cal)
            decs = {x["cc"]: x["dec"] for x in cty["rows"]}
            eng = [dict(x, dec=decs.get(x.get("cc"))) for x in (((detail or {}).get("countries") or {}).get("rows") or [])]
            fgeo, pairs = None, None
            try:                                        # Google Ads country weeks → the "Budget by country" planner
                geo = (pre or {}).get("geo") or {}
                fgeo = fob.geo_weeks(geo.get("weeks") or {}, sids, fxf) if sids else None
                pairs = fob.cs_pairs(acc.fc, geo, fxf) if fgeo else None
            except Exception:
                fgeo, pairs = None, None
            with _sc.stage("forecast"):
                body["fc"] = fob.app_step(acc.fc, aid, key, rows, P, ida, life, body["life_till"], eng,
                                          rev_cty=(rev or {}).get("cty"), unst=store, geo=fgeo, cs_pairs=pairs,
                                          acfg=(ares or {}).get("steps"))
            fcs = fc_summary(body["fc"])
        except Exception:
            body["fc"] = None
        if body["fc"] and ares:                         # ⚙️ → the forecast's "why" (a block of its own: every other
            try:                                        # number of the file as it was)
                from . import adcfg_build as acb
                from .engine import forecast_vd as _vd
                blk = acb.page(ares, body["fc"], _vd.AX)
                if blk:
                    body["fc"] = dict(body["fc"], acfg=blk)
            except Exception:
                pass
        name = PREFIX + key + ".json.gz"
        write_json_gz_stable(os.path.join(out_dir, name), body)
        if body["life_till"] and spend and spend.get("sids"):
            acc.till.append(body["life_till"])
        gt = (pre.get("spend") or {}).get("till")      # a store of an account the reads could not ask (merge_spend
        if spend and spend.get("till") and gt and spend["till"] < gt:      # held_till): All apps' lifetime totals
            acc.held.append(spend["till"])                                  # stop at its day too
        if spend and spend.get("ccy"):
            acc.ccy.add(spend["ccy"])
        lt_till = body["life_till"]                    # lifetime totals to the last day both sides are in (as the page)
        done = [x for x in life if not lt_till or x[0] <= lt_till]
        lt = [sum(x[1] or 0 for x in done), sum(x[2] or 0 for x in done), sum(x[3] or 0 for x in done)]
        lt_inr = _life_inr(done, (pre.get("fx") or {}).get("month"))
        acc.apps.append({"app_id": aid, "app": a["app_name"], "key": key, "file": name, "st": summ["st"],
                         "r7": summ["r7"], "u7": summ["u7"], "pb": summ["pb"], "pbm": summ["pbm"], "best": summ["best"],
                         "cpi": summ["cpi"],
                         "r30": (summ["pools"]["30"]["r"] or {}).get("roas"),
                         "u30": (summ["pools"]["30"]["u"] or {}).get("roas"),
                         "life": [_r(lt[0], 2), _r(lt[1], 2), _r(lt[2], 2)] + lt_inr, "cut": cty["cut"]["n"],
                         "cut_save": cty["cut"], "cpi_src": summ["cpi_src"], "nb": summ["nb"], "fc": fcs,
                         "first": life[0][0] if life else None, "ads": bool(spend and spend.get("sids")), "f4": f4,
                         "dv": dev.get("vcount") if dev else None})
        for d, rv, sp, spi in life:
            p = acc.life.setdefault(d, [0.0, 0.0, 0.0])
            p[0] += rv or 0
            p[1] += sp or 0
            p[2] += spi or 0
        # 📊 All apps' revenue by install month: each app's split + its AdMob revenue through its own day (an app
        # without a split: all of it through its last day — the page's "Unknown"), so no app is ever split past it
        mx_till = mix["till"] if mix else (life[-1][0] if life else None)
        for M, cs in ((mix or {}).get("m") or {}).items():
            e = acc.mix.setdefault(M, {})
            for C, v in cs.items():
                e[C] = e.get(C, 0.0) + v
        for M, v in (mix["adm"].items() if mix else ()):                   # (the split's own AdMob side: from hs)
            acc.mixa[M] = acc.mixa.get(M, 0.0) + v
        for C, v in ((mix or {}).get("sp") or {}).items():                 # … its spend (one app's not all in: null)
            if v is None or (C in acc.mixs and acc.mixs[C] is None):
                acc.mixs[C] = None
            else:
                e = acc.mixs.setdefault(C, [0.0, 0.0])
                e[0] += v[0]
                e[1] += v[1]
        for x in (() if mix else life):                                     # (no split: all of it Unknown, from hs too)
            if mx_till and _iso(P["hs"]) <= x[0] <= mx_till and x[1]:
                acc.mixa[x[0][:7]] = acc.mixa.get(x[0][:7], 0.0) + x[1]
        if mix:
            acc.mixt.append(mix["till"])
        for r in rows:
            if not (r["sp"] and r["sp"] > 0):
                continue
            p = acc.rows.setdefault(_iso(r["X"]), {"n": 0, "sp": 0.0, "spi": 0.0, "s": 0.0, "t": [0.0] * len(T),
                                                    "ok": [True] * len(T), "apps": 0})
            p["n"] += r["n"]
            p["sp"] += r["sp"]
            p["spi"] += r.get("spi") or 0
            p["s"] += r["s"] or 0                       # each app's install day: its revenue so far
            p["apps"] += 1
            for j in range(len(T)):
                if r["t"][j] is None:
                    p["ok"][j] = False
                else:
                    p["t"][j] += r["t"][j]
    except Exception as e:
        acc.fails += 1
        print("roi skipped for an app: %s" % type(e).__name__, file=sys.stderr)


# ── the end ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def fc_summary(fc):
    """The pointer's forecast line: next 30 / 90 / 180 days revenue (corrected), the accuracy, what is ready; + the
    verified horizon n (engine vd) with its revenue rn and accuracy en."""
    if not fc or not fc.get("f"):
        return None
    f = fc["f"]
    tot = [a + b + c for a, b, c in zip(f["old"], f["org"], f["paid"])]
    out = {"ready": fc.get("ready"), "made": fc.get("made"), "sp": (f.get("sp") or [None])[0], "spi": f.get("spi"),
           "a30": _r(sum(v or 0 for v in ((fc.get("hist") or {}).get("rev") or [])[-30:]), 2)}
    for h in (30, 90, 180):
        out["r%d" % h] = _r(sum(tot[:h]), 2) if len(tot) >= h else None
        c = (fc.get("cal") or {}).get(str(h)) or {}
        out["e%d" % h] = c.get("mape_normal") if c.get("mape_normal") is not None else c.get("mape")
    n = (fc.get("hz") or {}).get("n")                  # engine vd's verified horizon: the longest the app's data checks
    if n and len(tot) >= n:
        c = (fc.get("cal") or {}).get(str(n)) or {}
        out.update(n=n, rn=_r(sum(tot[:n]), 2),
                   en=c.get("mape_normal") if c.get("mape_normal") is not None else c.get("mape"))
    return out


def _clean(out_dir, keep):
    try:
        names = os.listdir(out_dir)
    except OSError:
        return
    for f in names:
        if (f == ALL_FILE or any(x.match(f) for x in (FILE_RE, PACK_RE, CP_RE, DV_RE, DN_RE))) and f not in keep:
            try:
                os.remove(os.path.join(out_dir, f))
            except OSError:
                pass


def finish(acc, dashboard, out_dir):
    """roi.json.gz + dashboard["roi"] → HEADER_PATHS, or [] (no app: every roi file removed, no pointer)."""
    global LINE
    dashboard.pop("roi", None)
    try:
        if not acc.apps:
            _clean(out_dir, set())
            LINE = "roi: apps 0, skipped %d, failed %d" % (acc.skipped, acc.fails)
            return []
        rows = [[d, p["n"], _r(p["sp"]), [(_r(p["t"][j]) if p["ok"][j] else None) for j in range(len(T))], p["apps"],
                 _r(p["spi"], 2), _r(p.get("s", 0.0))] for d, p in sorted(acc.rows.items())]
        months = {}
        for d, n, sp, t, k, spi, _so in rows:
            e = months.setdefault(d[:7], {"n": 0, "sp": 0.0, "spi": 0.0, "t": [0.0] * len(T), "ok": [True] * len(T),
                                          "days": 0})
            e["n"] += n
            e["sp"] += sp or 0
            e["spi"] += spi or 0
            e["days"] += 1
            for j in range(len(T)):
                if t[j] is None:
                    e["ok"][j] = False
                else:
                    e["t"][j] += t[j]
        body = {"v": V, "T": list(T), "apps": sorted(acc.apps, key=lambda x: x["app"].casefold()),
                "life": [[d, _r(v[0]), _r(v[1]), _r(v[2], 2)] for d, v in sorted(acc.life.items())], "rows": rows,
                "months": [[m, e["n"], _r(e["sp"]), [(_r(e["t"][j]) if e["ok"][j] else None) for j in range(len(T))],
                            e["days"], e["days"], _r(e["spi"], 2)] for m, e in sorted(months.items())],
                "ccy": next(iter(acc.ccy)) if len(acc.ccy) == 1 else None, "f4c": f4_consts(),
                "life_till": min([max(set(acc.till), key=lambda d: (acc.till.count(d), d))] + acc.held)
                if acc.till else None}
        if acc.mix:                                     # 📊 revenue by install month (till: the apps' usual day)
            body["mix"] = {"till": max(set(acc.mixt), key=lambda d: (acc.mixt.count(d), d)),
                           "m": {M: {C: _r(v) for C, v in sorted(cs.items())} for M, cs in sorted(acc.mix.items())},
                           "adm": {M: _r(v) for M, v in sorted(acc.mixa.items())}}
            if acc.mixs:
                body["mix"]["sp"] = {C: (None if v is None else [_r(v[0]), _r(v[1], 2)]) for C, v in sorted(acc.mixs.items())}
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        write_json_gz_stable(os.path.join(out_dir, ALL_FILE), body)
        dashboard["roi"] = {"file": ALL_FILE, "v": hashlib.sha1(raw).hexdigest()[:12], "ccy": body["ccy"],
                            "starts": {k: v.isoformat() for k, v in (acc.fc.starts if acc.fc is not None else {}).items()},
                            "apps": {x["app_id"]: {k: x.get(k) for k in ("file", "st", "r7", "u7", "pb", "nb", "life", "cut", "fc")}
                                     for x in acc.apps}}
        keys = {PREFIX + x["key"] + "_c" for x in acc.apps}     # 🌍 an app's packs live while its file does
        dkeys = {PREFIX + x["key"] + "_d" for x in acc.apps}    # 📱 … and its Devices files
        dnf, dn = _dn_write(acc, out_dir)
        if dn:
            dashboard["roi"]["dn"] = dn
        _clean(out_dir, {x["file"] for x in acc.apps} | {ALL_FILE} | dnf
               | {p for p in acc.packs if p[:len(PREFIX) + 14] in keys}
               | {p for p in acc.dvf if p[:len(PREFIX) + 14] in dkeys})
        sts = {}
        for x in acc.apps:
            sts[x["st"]] = sts.get(x["st"], 0) + 1
        LINE = ("roi: apps %d, worse %d, watch %d, better %d, normal %d, too early %d, n/a %d, skipped %d, failed %d, "
                "forms ga4 %d"
                % tuple([len(acc.apps)] + [sts.get(k, 0) for k in ("Worse", "Watch", "Better", "Normal", "Too early",
                                                                     "N/A")] + [acc.skipped, acc.fails, acc.f4m]))
        if acc.cube:                                    # 🌍 the country filter (counts only)
            c = acc.cdn
            LINE += "; countries: apps %d, countries %d, packs %d, failed %d, ads split unread %d" % (
                c["apps"], c["countries"], c["packs"], c["failed"], c["geo_failed"])
            if acc.cubep:                               # ⚖️ … and the Google Ads users' pass riding it (counts only)
                LINE += ", paid ok %d busy %d none %d fail %d" % tuple(acc.pdn[k] for k in ("ok", "busy", "none",
                                                                                            "fail"))
            if acc.fln["apps"] or acc.fln["g"]:         # 🧩 days one of GA4's two reads left short
                LINE += (", short days filled: passes %d, country days %d, app days %d, lost days %d (not filled %d), "
                         "unnamed max %.1f%%") % (acc.fln["apps"], acc.fln["c"], acc.fln["a"], acc.fln["l"], acc.fln["g"],
                                                  100 * acc.fln["left"])
            if acc.adn["apps"]:                         # 🧮 days weighted to Google Ads' own count
                LINE += ", on Google Ads' count: apps %d, country days %d, app days %d" % (
                    acc.adn["apps"], acc.adn["c"], acc.adn["a"])
            if acc.shm:                                 # 📐 months whose weekly AdMob ÷ GA4 moved
                LINE += ", countries by the week's k: app-months %d" % acc.shm
        if acc.dvn["apps"] or acc.dvn["failed"]:        # 📱 Devices (counts only)
            d = acc.dvn
            LINE += "; devices: apps %d, rows %d, months %d, cached %d, built %d, kb %d, failed %d" % (
                d["apps"], d["rows"], d["months"], d["cached"], d["changed"], d["kb"], d["failed"])
        if acc.dvn["toobig"]:                           # (also when no app's Devices block was built)
            print("devices skipped: TooBigError", file=sys.stderr)
        if acc.fc is not None:
            from . import forecast_build as fob
            fob.finish(acc.fc)
            LINE += "; " + fob.line(acc.fc)
        if acc.ac is not None:
            from . import adcfg_build as acb
            LINE += "; " + acb.line(acc.ac)
        return list(HEADER_PATHS)
    except Exception as e:
        dashboard.pop("roi", None)
        LINE = None
        print("roi skipped: %s" % type(e).__name__, file=sys.stderr)
        return []


def off(out_dir):
    global LINE, PAID
    LINE = None
    _clean(out_dir, set())
    _paid_drop()                                    # ⚖️ (no ROI section: no Google Ads users' pass either)
    PAID = {}


def pop_line():
    global LINE
    line, LINE = LINE, None
    return line
