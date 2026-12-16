"""🆕 First open tab — the build step: of the users opening an app for the first time, how many reach the Splash and,
after it in order, the Home (and Language / Permission / Intro) — Today / Yesterday, the last 7 days vs the usual, and the
FULL history kept by fetch.ga4_firstopen (owner, 13 Oct 2026: every feature on the whole history, at a glance what is a
problem, good or normal).

ONE lazy file, site/firstopen.json.gz:
  {"v", "apps": [{key, app, app_id, steps {step: screen class}, steps_changed, first_day, final_till (the property's
                  today − FIN_LAG: a newer day is not final), td (the property's today; at GA4_FINAL_DAYS 3, the
                  rollback, final till is today − 2 and no td: the file as before the knob),
                  days: [[YYYY-MM-DD, first_open, splash, home, splash_any, home_any, language, permission, intro,
                          sample (GA4 read only this share of the events: the numbers are estimates) | null,
                          x (first_open / splash / home are the country store's — EXACT COUNTS below: 1 = exact, under 1
                          = the share of the events GA4 read for them; 0 = this read's own; only with FIRSTOPEN_EXACT
                          on)], …]}],
   "summary": [{key, app, status, why, s2h, usual, change, s2h_any, opened, opened_usual, fo_day, fo_day_usual,
                steps {language|permission|intro: [share of Splash, last 7 days], usual}, final_days,
                sample (the lowest share first_open / splash / home were read with in the 7 days; null: all exact),
                sample_other (the lowest of the 7 days, for the steps that stay sampled: splash_any, home_any,
                language, permission, intro — only with FIRSTOPEN_EXACT on)}]}
and the pointer dashboard["firstopen"] = {"file", "v", "apps": {app: {status, s2h, usual, change, fo_day, id}}} (the hub's
card and the tab's nav item read it). Every day of every store, nothing trimmed.

EXACT COUNTS (owner, 17 Nov 2026: "Haan, banao" — the All countries counts of the apps whose funnel GA4 samples):
the First open store reads 15 days a call and on the busiest apps GA4 SAMPLES every such read (it reads a share of the
events and scales them: "sample"; measured: every day of a few big apps, on some of them a small share of the events,
the day well off either way), while the country store (fetch.ga4_firstopen_cc) reads the SAME funnel one day at a
time and mostly gets it whole. A day the First open store read sampled whose country store record is whole and
unsampled — not held ("ho"), read EX_AGE days after it or later, with the screens that
day's First open read had (its last read: _day_sig, from "steps_changed"), with first opens and a Splash, no step much
in no named country, not collapsed against the First open store's count of the day or the store's own days around it
(exact_days) — takes first_open / splash /
home from that record's day total, exact, and its row says so (x = 1); its other steps (splash_any, home_any, language,
permission, intro) stay GA4's sampled estimates (the page marks those cells ≈, the day itself not), and a step's share
of Splash stays that read's own (summarize: sp). Every other day as before. The summary's "sample" is then the lowest
of the 7 days whose three are still sampled, "sample_other" the lowest of the 7 days for the other steps. Since 14 Dec
2026 the same three come from the country store, under the same checks, on two more kinds of sampled days: (1) a day GA4
sampled there too, but reading a larger share of its events (the busiest apps: 2 % here, 18 – 49 % there; the two reads'
Home ÷ Splash were up to 24 points apart on a day, 11 on 7 days) — x is then that share, the day keeps its ≈; (2) a day
not final yet, once the country store read it after the day was over (both stores read such days again every few hours;
measured on 137 reads of yesterday: Home ÷ Splash 0.2 points off its later final value there, 1.9 here; first opens 3 %
and 7 %) — so yesterday's number is the one the country table shows (not at the GA4_FINAL_DAYS rollback). Switch FIRSTOPEN_EXACT (s["firstopen_exact"]; off: every
row and the summary exactly as before — no x, no sample_other). The log line: "exact days" (all the days that took the
country store's three); a failure: "first open exact skipped: <kind>" (the rows as before). Known limit: the First
open store checks its screens and refreshes its last 15 days on clocks of their own, so for up to one refresh after a
screens change its newest days may still hold the old screens' reads while _day_sig already names the new ones (a
country day read with the new screens can be paired with such a row until that refresh reads it again).

BY COUNTRY (owner, 20 Oct 2026: "country wise bhi dekh saku esa kara do"): per app with a country store (fetch.
ga4_firstopen_cc, ≥ 1 real day) ONE more lazy file next to it, site/firstopen_cc_<key>.json.gz (key = the app's own):
  {"v", "key", "app_id", "final_till" (the app's), "first_day", "last_day" (the newest real day),
   "missing" (days of the status window final_till − 34 … final_till the store has no real day for; 0 = whole),
   "days": [[YYYY-MM-DD, first_open, splash, home (the day's total), sample | null, {cc: [first_open, splash, home]}], …]
           (every real day of the store, ascending, nothing trimmed — it can have holes; only these three steps exist
           per country),
   "summary": [{cc, status, why, s2h, usual, change, opened, opened_usual, fo_day, fo_day_usual, final_days, sample,
                share (the country's first opens ÷ the day totals', the same 7 days)}]   (EVERY country GA4 named; the
                app's own status rule, summarize() on rows in the app's row layout, fed only the UNBROKEN run of
                calendar days that ends at final_till: a hole (the backfill reads oldest / newest in turn) or a lag (a
                deferred / switched-off fetch) inside the 35 days = Too early with the why, never a window across a hole
                or weeks old; first opens of the 7 days first),
   "unnamed": {"summary": {fo_day, opened, s2h, share}}}   (the day's total − every named country: users GA4 named no
                country for; measured as is, slightly negative on sampled days, never clamped)
and the app's entry in firstopen.json.gz gets "cc": {file, v, from, last, n, days} — only when that file was written. A
failure or a too big file costs only that app's country file; stale country files are removed; the splat rule covers them.

INSTALLED BUT NEVER OPENED (owner, 2 Nov 2026: "google ads ka install bhi dikhao taki pata chale kitna open hi nahi kar
raha he user"; "google ads se aaya hua aur firebase me dikh rahaa dono"): per app with Google Ads store-days
(fetch.gads_inst_day, by its Play package) or GA4 first opens by country (fetch.ga4_newusers) ONE more lazy file,
site/firstopen_ads_<key>.json.gz:
  {"v", "key", "app_id", "first_day", "last_day", "ads_from" | null, "ga4_from" | null,
   "days": [[YYYY-MM-DD, [play, ads_fo, ga4_paid, ga4_all] (the day's totals), {cc: [play, ads_fo, ga4_paid, ga4_all]}],
            …]}   play = Google Play's installs from the app campaigns, ads_fo = Google Ads' first opens (both by the
           click day, the account's days), ga4_paid / ga4_all = GA4's first opens of Google Ads users / of everyone
           (the property's days); a part a source has not read for the day = null (never 0); "--" = no country named
           (Google Ads' unmapped ids and GA4's "(not set)"). Every day either source has, nothing trimmed.
and the app's entry gets "ads": {file, v, from, last, ads_from, ga4_from} — only when that file was written.

HOME PAST THE STEPS (owner, 17 Dec 2026: Home ÷ Splash looked like 99 %, because the Language / Permission screens open
on top of the Home): since fetch.ga4_firstopen's HOME_V 2 a record's Home = the users who END on the Home with no step
screen opened after it (record["hv"] = 2; "h1" / "ha1" = the old first-Home count). A day read the old way has no such Home
and the page never shows an old number as the new one: per app, until its First open store's re-read has passed the
status's MIN_DAYS days (not on HOME_V 2 yet, or "rehome" still at or after their first day: OLD mode, _old_mode) a day
shows its first-Home count (h1 / ha1, else what the record holds) and the exact swaps work as before; afterwards (NEW
mode; the app's "old" / "rehome" flag tells the page which line to show) a record with hv 2 — or any record of an app with no step screen (the union
fetch.ga4_firstopen.after_of is empty) — keeps its Home, every other record has home = home_any = null (a day GA4 never
answered again), and the country counts are swapped in only when their "sg" is the record's own. In the country file a
record without hv, in an app with a step screen, gets a null Home (the day, the countries, the unnamed users — the output
only, never the store). A null Home is "no data": every Home share (s2h, usual, s2h_any, the country rows, the unnamed
users) is Σ Home ÷ Σ Splash over the days that HAVE a Home, "final days" for "Too early" counts such days, and the checks
never read a null Home as a 0 or a "Gira". An app with no step screen: every number and byte as before.

THE APP'S OWN EVENTS (owner, 18 Dec 2026: "app ka event vala bhi chahiye vo bhi kar do"; new users only, by install day): per app
with a store of fetch.ga4_firstopen_ev that picked a step event — the owner's build only — the app's entry gets "ev" =
{"n": {kind: event name}, "d": [[D, first_open, splash, home, language, permission, intro], …], "ch": [days the pick
changed]} (ev_main: the users new that day who logged first_open / the app's own step events in any session, GA4's
standard report, null = no such event read that day) and its country file "ev" = [[D, [first_open, splash, home], {cc:
[first_open, splash, home]}], …] (ev_cc). The page shows them beside the screens. No events store: every byte as before.

CHECKS (owner, 16 Dec 2026: the weekly check, the update check and yesterday's status; rules and numbers in
firstopen_check): per app with a country store the summary entry gets "chk" = {td, wk (the checked week's Monday), w
(the weekly result), upd (every release of the First open span, newest first; null: no version data), day (yesterday)} —
the owner's build only (partner builds: none); no new top-level key, the pointer stays {file, v, apps}. A failure of one
app or of the step prints ONE "first open check skipped: <Type>" line (the red banner) and the file is written without
those chk. The log line adds counts only: ", checks: apps N, worse N, update worse N, update better N, failed N".

BY APP VERSION (owner, 16 Dec 2026, step C): per app with a country store AND a version store (fetch.ga4_firstopen_ver) the
app's entry in firstopen.json.gz gets "vers" = {"from", "to" (the oldest and newest usable day), "rows": [{v, on (its release
day, else its first main day), pre (already there on the first day we have: it came on or before `on`), last, days (main days), f / s / h (first opens, Splash, Home, pooled over those days), st
{language|permission|intro: [Splash, step]} (only when every main day holds it), cc {country: [f, s, h]} (the countries
big on EVERY day with a country read), cdays (how many days that is), rest ("Other countries": the version's own sums over
those days minus the shown countries; null unless 0 <= Home <= Splash), fin, smp}], newest release first} — the owner's
build only (partner builds and site/team/: none); an app with no such store: no key. Only days under today's screens and
the page's own Home (HOME PAST THE STEPS: a day still read the old way is left out, and an app in OLD mode has no "vers"), not
marked short, count. Output check: where both stores are whole and settled, Σ versions' first opens within max(20, 2 %) of the country
store's, else the day is left out and ONE "first open version skipped: DataWarning" line prints (amber); an error:
"first open version skipped: <Type>". The log line adds ", versions: apps N, rows N, failed N".

Status, per app: Splash → Home (Home ÷ Splash of the strict funnel) over the last 7 FINAL days (≤ final till: the
property's today − FIN_LAG, GA4_FINAL_DAYS) vs the 28 final days before: down ≥ 5 points Worse, ≥ 2 Watch, up ≥ 5
Better, else Normal; fewer than 35 final days Too early; fewer than 200 Splash users in the 7 days (or 400 in the 28)
N/A (too little data to judge).

run(dashboard, data_dir, out_dir, s) → the _headers no-store paths (["/firstopen*"], ONE splat rule) or [] (no store:
the file removed, no pointer). off(out_dir): the switch (FIRSTOPEN_TAB=false). Failure-isolated; ONE counts-only line.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import ga4_final
from .db import write_json_gz_stable
from .fetch import ga4_firstopen as gf
from .fetch import ga4_uninstall as gu

FILE = "firstopen.json.gz"
HEADER_PATHS = ["/firstopen*"]
V = 1
MAX_GZ = 8 * 1024 * 1024
FIELDS = gf.FIELDS
WORSE, WATCH, BETTER = -0.05, -0.02, 0.05
MIN_DAYS, MIN_SPLASH7, MIN_SPLASH28 = 35, 200, 400
SX = len(FIELDS) + 1                # a day row's sample …
XI = SX + 1                         # … and its x (EXACT COUNTS; a row without it: x = 0)
CC_PREFIX = "firstopen_cc_"
CC_MAX_GZ = MAX_GZ                  # the same guard, per country file
CC_RE = re.compile(r"^firstopen_cc_[0-9a-f]{12}\.json\.gz$")
ADS_PREFIX = "firstopen_ads_"
ADS_RE = re.compile(r"^firstopen_ads_[0-9a-f]{12}\.json\.gz$")
CC_KEEP = ("status", "why", "s2h", "usual", "change", "opened", "opened_usual", "fo_day", "fo_day_usual", "final_days",
           "sample")
LINE = None


def enabled(s):
    return bool((s or {}).get("firstopen_tab", True))


def exact_on(s):
    return bool((s or {}).get("firstopen_exact", True))


def _share(r):
    """The share of the events a row's first_open / splash / home were read with; None: exact."""
    x = r[XI] if len(r) > XI else 0
    return None if x == 1 else x or r[SX]


FIN_LAG = ga4_final.page_lag(2, gf.FINAL_LAG)    # a day is final from this many days old on (GA4_FINAL_DAYS: the
#                                     First open store's final lag, == fetch.ga4_firstopen_cc's; at the rollback the
#                                     page's edge before the knob, 2): final till = today − FIN_LAG
EX_AGE = 2                          # a country read of a final day counts when made this many property days after it or
#                                     later (measured on 160 reads made then: first opens 0.3 % off their later final
#                                     value, a sampled read 5 %) — never only the reads made once it was final: the day
#                                     would drop back to the sampled read from its property's midnight to the next one
EDGES = not ga4_final.rollback()    # the app's "td" in the file; at the rollback the file as before the knob
EX_NB = 7                           # the country store's own whole days within ± this many of a day judge it …
EX_NB_MIN = 3                       # … when there are at least this many of them (same screens)
EX_STEP = 0.5                       # Splash ÷ first opens, or Home ÷ Splash, under this × its median: collapsed too
EX_FLOOR = 0.2                      # … and first opens under this × the First open store's own (sampled) count of the
#                                     day (REF_MIN or more): collapsed (measured: a whole day never far under it)
EX_HALF = 0.5                       # first opens under this × EVERY reference there is (that count, the days around):
#                                     collapsed (one reference alone may be off: a sampled count, a real drop — both
#                                     reads low is the day itself, its spend cut: used)


def _day_sig(store, d, sig):
    """The screens the First open store's LAST read of day d was made with — it reads a day again while it is
    RECENT_DAYS − 1 (14) days old or less: the "from" of the first screens change dated after that, else the current
    ones — as sig() makes them (Splash and Home)."""
    lim = (date.fromisoformat(d) + timedelta(days=gf.RECENT_DAYS - 1)).isoformat()
    for ch in store.get("steps_changed") or []:
        if isinstance(ch, dict) and str(ch.get("at") or "") > lim and isinstance(ch.get("from"), dict):
            return sig(ch["from"])
    return sig(store.get("steps") or {})


def _hv(rec):
    """The record's Home is the new method's (HOME_V 2: the users who end on the Home past the step screens)."""
    return isinstance(rec, dict) and (rec.get("hv") or 0) >= gf.HOME_V


def _old_mode(store, final_till=None):
    """The store still shows the OLD Home method: it is not on HOME_V 2 yet (the fetch moves it at its next turn — a run's
    clock can leave an app for the next run), or its re-read ("rehome", newest first) has not yet passed the first of the
    status's MIN_DAYS days ending final_till (None: while any re-read goes on). The status, its 7 days and the usual change
    method in one step, never "—" inside them for days a re-read is about to fill; an older day the re-read has not reached
    yet shows "—" until it does (the app's "rehome": the page says so); a day GA4 cannot give again (past the property's
    retention, a collapsed answer, other screens) stays "—"."""
    if (store.get("hv") or 0) < gf.HOME_V:
        return True
    rh = store.get("rehome")
    if not rh or final_till is None:
        return bool(rh)
    ws = (date.fromisoformat(final_till) - timedelta(days=MIN_DAYS - 1)).isoformat()
    return str(rh.get("next") or "9999-12-31") >= ws         # (rehome.next = the newest day not re-read yet)


def _homes(rec, after, old_mode):
    """The (home, home_any, nulled) the page shows for one main-store record. after: the app's union of step screens
    (empty: the Home never had a step to wait for — as stored). old_mode: its store is still re-reading its days (the
    "rehome" key) — every day shows the OLD method, so the first-Home counts (h1 / ha1) where the record has them.
    Otherwise a record of the new method keeps its Home and any other has none: (None, None, True)."""
    if not after:
        return rec.get("home"), rec.get("home_any"), False
    if old_mode:
        h1, a1 = rec.get("h1"), rec.get("ha1")
        return (rec.get("home") if h1 is None else h1), (rec.get("home_any") if a1 is None else a1), False
    if _hv(rec):
        return rec.get("home"), rec.get("home_any"), False
    return None, None, True


def _pday(at, tz):
    """A record's read time ("…Z") → the property's day then; None: not a time."""
    t = gu._parse_iso(str(at)) if at else None
    if t is None:
        return None
    try:
        z = ZoneInfo(tz or "UTC")
    except Exception:
        z = timezone.utc
    return t.astimezone(z).date()


def _low_all(v, refs, k):
    """v under k × every reference of refs that is there (None: not there) — and at least one is."""
    r = [x for x in refs if x is not None]
    return bool(r) and all(v < k * x for x in r)


def _med(v):
    v = sorted(v)
    n = len(v)
    return None if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2)


def exact_days(data_dir, store, counts=None, till=None, old_mode=None):
    """The days of an app's First open store GA4 read SAMPLED whose country store record holds the same funnel's day
    better (module doc: EXACT COUNTS) → {D: [first_open, splash, home, x]}, x = 1 (exact) or the larger share of the
    events GA4 read there. A record counts when it is whole (not "none", not held "ho", "t" three ints), unsampled
    ("smp" null) or read with a larger share than the day's First open read, read EX_AGE property days or more after its
    day — a day after till (the app's final till: not final yet) any time after it —, with the
    screens that day's First open read had (_day_sig), with first opens and a Splash, no step much in no named country
    (the country store's own NONAME / REF_MIN rule), and not collapsed: first opens under EX_FLOOR × the First open
    store's own count of the day (REF_MIN or more), or under EX_HALF × every one there is of that count and the median of
    the store's own whole same-screens days within EX_NB (at least EX_NB_MIN of them); Splash ÷ first opens
    or Home ÷ Splash under EX_STEP × every one there is of the days' median rate and the First open read's own rate
    (each only with REF_MIN or more users under it). {} when there are none; on a failure {} and its kind in
    counts["exact_err"] (the build prints its skipped line). Never raises."""
    try:
        from .fetch import ga4_firstopen_cc as fc
        cc = fc.load_store(fc.store_path(data_dir, str(store.get("app_id") or "")))
        ccd = (cc or {}).get("days") or {}
        if not ccd:
            return {}
        tz, good = store.get("time_zone"), {}
        for d, c in ccd.items():
            t = c.get("t") if isinstance(c, dict) else None
            if not (isinstance(t, list) and len(t) == 3 and all(type(v) is int and v >= 0 for v in t)) \
                    or c.get("none") or c.get("ho"):
                continue
            rd = _pday(c.get("at"), tz)
            age = None if rd is None else (rd - date.fromisoformat(d)).days
            if age is not None and age >= (1 if till is not None and d > till else EX_AGE):
                good[d] = c
        out = {}
        after = gf.after_of(store)
        om = _old_mode(store) if old_mode is None else old_mode       # (the build passes the app's: _old_mode(store, final_till))
        strict = bool(after) and not om                     # NEW mode of an app with step screens: the record's own "sg"
        for d, rec in (store.get("days") or {}).items():
            smp = (rec or {}).get("sample")
            c = good.get(d)
            want = (rec or {}).get("sg") if strict else _day_sig(store, d, fc.sig)     # (OLD mode / no step: as before)
            if c is None or type(smp) not in (int, float) or not smp < 1 or want is None or c.get("sg") != want:
                continue
            x = 1 if c.get("smp") is None else round(float(c["smp"]), 4)
            if not x > smp:
                continue
            t, p, ref = c["t"], fc._parts(c), int((rec or {}).get("first_open") or 0)
            if t[0] <= 0 or t[1] <= 0 or any(p[j] - p[j + 3] >= max(fc.REF_MIN, fc.NONAME * p[j]) for j in range(3)) \
                    or ref >= fc.REF_MIN and t[0] < EX_FLOOR * ref:
                continue
            d0 = date.fromisoformat(d)
            nb = [good[k]["t"] for k in ((d0 + timedelta(days=i)).isoformat() for i in range(-EX_NB, EX_NB + 1) if i)
                  if k in good and good[k].get("sg") == c.get("sg") and good[k]["t"][0] > 0 and good[k]["t"][1] > 0]
            m0 = mo = ms = None                         # the days around: first opens, Splash ÷ them, Home ÷ Splash
            if len(nb) >= EX_NB_MIN:                    # (a rate only with REF_MIN or more users under it)
                m0 = _med(x[0] for x in nb)
                if _med(x[1] for x in nb) >= fc.REF_MIN:
                    mo = _med(x[1] / x[0] for x in nb)
                if _med(x[2] for x in nb) >= fc.REF_MIN:
                    ms = _med(x[2] / x[1] for x in nb)
            hm = _homes(rec or {}, after, om)[0]            # (the Home the page would show: one method)
            f, sp_, h = int((rec or {}).get("first_open") or 0), int((rec or {}).get("splash") or 0), int(hm or 0)
            so = sp_ / f if sp_ >= fc.REF_MIN and f > 0 else None      # … and the First open read's own rates
            sh = h / sp_ if hm is not None and h >= fc.REF_MIN and sp_ > 0 else None
            if _low_all(t[0], [ref if ref >= fc.REF_MIN else None, m0], EX_HALF) \
                    or _low_all(t[1] / t[0], [mo, so], EX_STEP) or _low_all(t[2] / t[1], [ms, sh], EX_STEP):
                continue
            out[d] = list(t) + [x]
        return out
    except Exception as e:
        if counts is not None:
            counts["exact_err"] = type(e).__name__
        return {}


def _names(dashboard):
    out = {}
    for c in dashboard.get("apps_catalog") or []:
        if c.get("app_id") and c.get("app_name"):
            out.setdefault(str(c["app_id"]), c["app_name"])
    for k in ("uninstall", "active", "value"):
        for a in ((dashboard.get(k) or {}).get("apps") or []):
            if a.get("app_id") and a.get("app"):
                out[str(a["app_id"])] = a["app"]
    return out


def _today(store, now):
    try:
        return now.astimezone(ZoneInfo(store.get("time_zone") or "UTC")).date()
    except Exception:
        return now.date()


def summarize(app, key, rows, final_till, sp=None):
    """One app's rows (days ascending) → its summary entry (the status rule above). sp: {D: Splash} of the rows whose
    three are the country store's exact ones (EXACT COUNTS) — the Splash of the First open read their other steps come
    from, so a step's share of Splash stays one read's (a sampled step ÷ an exact Splash is neither)."""
    fin = [r for r in rows if r[0] <= final_till]
    w7, p28 = fin[-7:], fin[-35:-7]
    ix = {f: i + 1 for i, f in enumerate(FIELDS)}

    def s(rs, f):
        return sum(int(r[ix[f]] or 0) for r in rs)

    def hs(rs, h, d):
        """(Σ h, Σ d, days) over the days of rs that HAVE h — a null Home is no data, never a 0 (HOME PAST THE STEPS)."""
        z = [r for r in rs if r[ix[h]] is not None]
        return sum(int(r[ix[h]]) for r in z), sum(int(r[ix[d]] or 0) for r in z), len(z)
    h7, s7, _ = hs(w7, "home", "splash")
    h28, s28, _ = hs(p28, "home", "splash")
    nfin = hs(fin, "home", "splash")[2]                 # the final days that have a Home
    s2h = h7 / s7 if s7 else None
    usual = h28 / s28 if s28 else None
    change = s2h - usual if s2h is not None and usual is not None else None
    if nfin < MIN_DAYS:
        status, why = "Too early", "history %d final days" % nfin
    elif s7 < MIN_SPLASH7 or s28 < MIN_SPLASH28:
        status, why = "N/A", "low data"
    elif change <= WORSE:
        status, why = "Worse", ""
    elif change <= WATCH:
        status, why = "Watch", ""
    elif change >= BETTER:
        status, why = "Better", ""
    else:
        status, why = "Normal", ""
    sp7, sp28 = s(w7, "splash"), s(p28, "splash")
    f7, f28 = s(w7, "first_open"), s(p28, "first_open")
    ha7, sa7, _ = hs(w7, "home_any", "splash_any")
    steps = {}
    sp = sp or {}

    def ss(rs):
        return sum(int(sp.get(r[0], r[ix["splash"]]) or 0) for r in rs)
    d7, d28 = ss(w7), ss(p28)
    for k in ("language", "permission", "intro"):
        if any(r[ix[k]] is not None for r in rows):
            steps[k] = [s(w7, k) / d7 if d7 else None, s(p28, k) / d28 if d28 else None]
    r6 = lambda v: None if v is None else round(v, 6)
    out = {"key": key, "app": app, "status": status, "why": why, "s2h": r6(s2h), "usual": r6(usual), "change": r6(change),
            "s2h_any": r6(ha7 / sa7) if sa7 else None, "opened": r6(sp7 / f7) if f7 else None,
            "opened_usual": r6(sp28 / f28) if f28 else None, "fo_day": r6(f7 / len(w7)) if w7 else 0,
            "fo_day_usual": r6(f28 / len(p28)) if p28 else None,
            "steps": {k: [r6(a), r6(b)] for k, (a, b) in steps.items()}, "final_days": nfin,
            "sample": min([v for v in map(_share, w7) if v is not None], default=None)}
    if any(len(r) > XI for r in rows):                  # EXACT COUNTS on: the steps that stay sampled
        out["sample_other"] = min([r[SX] for r in w7 if r[SX] is not None], default=None)
    return out


def build_data(dashboard, data_dir, now, counts, exact=False):
    from .fetch import ga4_newusers as gn
    names = _names(dashboard)
    d = os.path.join(data_dir, gf.DIR)
    if not os.path.isdir(d):
        return None
    apps, summary = [], []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".json.gz"):
            continue
        store = gf.load_store(os.path.join(d, fn))
        if not store or not store.get("days") or not (store.get("steps") or {}).get("home"):
            counts["skipped"] = counts.get("skipped", 0) + 1
            continue
        aid = str(store.get("app_id") or "")
        # a day nobody opened the app (GA4's own daily report: 0): 0, not "funnel abhi nahi"
        gf.fill_zero_days(store["days"], store["steps"], gn.zero_days(gn.load_store(gn.store_path(data_dir, aid))))
        app = names.get(aid) or store.get("package") or aid
        key = gu.file_key(aid)
        td = _today(store, now)
        final_till = (td - timedelta(days=FIN_LAG)).isoformat()
        # (at the rollback no till: only days read EX_AGE days after them, as before the knob)
        after, old_mode = gf.after_of(store), _old_mode(store, final_till)
        rows, sp, ex = [], {}, exact_days(data_dir, store, counts, till=final_till if EDGES else None,
                                          old_mode=old_mode) if exact else {}
        counts.setdefault("_after", {})[key] = bool(after)      # (the country file and the checks: a null Home)
        counts.setdefault("_old", {})[key] = bool(after) and old_mode     # (country file + checks: no Home while the page is OLD)
        for day in sorted(store["days"]):
            rec = store["days"][day] or {}
            home, home_any, nulled = _homes(rec, after, old_mode)
            vals = dict(rec, home=home, home_any=home_any)
            row = [day] + [vals.get(f) if vals.get(f) is not None else (0 if f in ("first_open", "splash") or f == "home" and not nulled
                                                                         else None) for f in FIELDS] + [rec.get("sample")]
            if exact:                                   # EXACT COUNTS: the country store's exact three, said so
                e = ex.get(day)
                if e is not None:
                    sp[day] = row[2]                    # (the steps' own read's Splash: summarize)
                    row[1:4] = e[:3]
                    if nulled:
                        row[5] = None                   # (an old-method day: home_any stays null, swap or not)
                row.append(e[3] if e is not None else 0)
            rows.append(row)
        counts["exact"] = counts.get("exact", 0) + len(ex)
        if store.get("package"):
            counts.setdefault("_pkg", {})[key] = str(store["package"])
        counts.setdefault("_tz", {})[key] = store.get("time_zone")
        counts.setdefault("_sp", {})[key] = sp              # the main-read Splash of the exact rows (attach_checks)
        apps.append({"key": key, "app": app, "app_id": aid, "steps": store.get("steps"),
                     "steps_changed": store.get("steps_changed") or [], "first_day": rows[0][0], "final_till": final_till,
                     "days": rows})
        if after and old_mode:
            apps[-1]["old"] = True           # OLD mode: the page says this app's Home is still the first-Home count
        elif after and store.get("rehome"):
            apps[-1]["rehome"] = True        # NEW mode, older days still being re-read: their "—" fills in as they are read,
                                             # except days GA4 cannot give again (the page says so)
        if EDGES:
            apps[-1]["td"] = td.isoformat()
        summary.append(summarize(app, key, rows, final_till, sp))
    if not apps:
        return None
    counts["apps"] = len(apps)
    counts["days"] = sum(len(a["days"]) for a in apps)
    for x in summary:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    return {"apps": apps, "summary": summary}


# ── by country ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _r6(v):
    return None if v is None else round(v, 6)


def cc_file(key):
    return "%s%s.json.gz" % (CC_PREFIX, key)


def cc_days(store, zero=(), after=False, old=False):
    """The country store's real days, ascending → [[D, first_open, splash, home, sample | null, {cc: [three]}], …]. A day
    that is neither {"none": true} nor a whole record raises (that app's country part fails, nothing else). zero: the
    days the app's own funnel has 0 first opens — GA4 named no country those days because nobody opened the app, so
    they are real days of zeros, never a day still to be read. after: the app has step screens — a record without hv
    (read the old way, its Home counted a Home that Language / Permission still sat on) has a null Home, in the total and
    in every country: output only, the store is never touched. old: the app's page is still on the OLD method
    (_old_mode) — every Home is null, so the country table changes method with the app's page, in one step."""
    out = []
    days = store.get("days") or {}
    for d in sorted(days):
        rec = days[d]
        if not isinstance(rec, dict):
            raise ValueError("day")
        if rec.get("none"):
            if d in zero and rec.get("why") != "ga4":
                out.append([d, 0, 0, 0, None, {}])
            continue
        date.fromisoformat(d)
        t, c, smp = rec.get("t"), rec.get("c"), rec.get("smp")
        if not (isinstance(t, list) and len(t) == 3 and isinstance(c, dict)):
            raise ValueError("day")
        cs = {}
        for k, v in c.items():
            if not (isinstance(k, str) and k and isinstance(v, list) and len(v) == 3):
                raise ValueError("country")
            cs[k] = [int(x) for x in v]
        if after and (old or not _hv(rec)):
            for v in cs.values():
                v[2] = None
            out.append([d, int(t[0]), int(t[1]), None, None if smp is None else float(smp), cs])
            continue
        out.append([d, int(t[0]), int(t[1]), int(t[2]), None if smp is None else float(smp), cs])
    return out


def cc_window(days, final_till):
    """The country file's status window → (run, missing). run = the indices (oldest first) of the UNBROKEN run of calendar
    days that ends exactly at final_till (empty when the store has no real day for final_till); missing = the calendar days
    of final_till − (MIN_DAYS − 1) … final_till, from the store's first real day on, the store has no real day for.
    The country store is not contiguous the way the app's is (its backfill reads the oldest and the newest day in turn;
    a deferred or switched-off fetch falls behind; a {"none": true} day): a window counted over the stored days would
    straddle a hole or be weeks old while the page says "last 7 days"."""
    have = {d[0]: i for i, d in enumerate(days)}
    end = date.fromisoformat(final_till)
    run, k = [], end
    while k.isoformat() in have:
        run.append(have[k.isoformat()])
        k -= timedelta(days=1)
    run.reverse()
    lo = max(date.fromisoformat(days[0][0]), end - timedelta(days=MIN_DAYS - 1)) if days else end + timedelta(days=1)
    missing = sum(1 for i in range((end - lo).days + 1) if (lo + timedelta(days=i)).isoformat() not in have)
    return run, missing


def build_cc(store, key, aid, final_till, zero=(), after=False, old=False, ev=None):
    """One app's country store → its country file's body, or None (no real day). Every country GA4 named is kept; its
    status is the app's own rule (summarize() on rows in the app's row layout: first_open / splash / home filled, the
    other steps None) fed ONLY the unbroken calendar run ending at final_till (cc_window) — a hole or a lag inside the
    rule's 35 days leaves fewer than MIN_DAYS days, so the rule itself says Too early (why: the hole or the last day);
    the share and the unnamed users over the same 7 calendar days. What GA4 named no country for = the day's total − the
    named countries, as measured. "days" keeps every real day (nothing trimmed); "last_day" = the newest one; "missing" =
    the days the status window lacks (0 = whole); "gone" = the days GA4's funnel no longer has, "gone_fo" = their first
    opens by country from GA4's report (no funnel step: the page shows "—" there), "nobody" = the days GA4 named no
    country — so the page tells every day from the app's day 1 apart from a day still to be read."""
    days = cc_days(store, zero, after, old)
    if not days:
        return None
    ccs = sorted(set().union(*(set(d[5]) for d in days)))
    run, missing = cc_window(days, final_till)
    fin_all = [d[0] for d in days if d[0] <= final_till]
    w7 = run[-7:]
    t7 = sum(days[i][1] for i in w7)
    rest = [None] * (len(FIELDS) - 3)
    order = []
    for cc in ccs:
        rows = [[days[i][0]] + list(days[i][5].get(cc) or (0, 0, None if days[i][3] is None else 0)) + rest + [days[i][4]]
                for i in run]       # (a country absent on a day without a Home has none either: never a 0)
        x = summarize(cc, cc, rows, final_till)
        if x["status"] == "Too early" and len(fin_all) > len(run):    # the store has final days the run can not reach
            x["why"] = ("country data %s tak" % fin_all[-1] if fin_all[-1] < final_till
                        else "country data incomplete: %d din missing" % missing)
        f7 = sum(r[1] for r in rows[-7:])
        fall = sum(int((d[5].get(cc) or (0,))[0]) for d in days)
        e = {"cc": cc}
        e.update((k, x[k]) for k in CC_KEEP)
        if not w7:
            e["fo_day"] = None                                       # no day in the window: not known (never "0 / day")
        e["share"] = _r6(f7 / t7) if t7 > 0 else None
        order.append((-f7, -fall, cc, e))
    order.sort(key=lambda z: z[:3])
    un = [[d[j] - sum(v[j - 1] for v in d[5].values()) if d[j] is not None else None for j in (1, 2, 3)] for d in days]
    fu, su = (sum(un[i][j] for i in w7) for j in range(2))
    hd = [i for i in w7 if un[i][2] is not None]                 # the days that have a Home: its share's own days
    hu, sh = sum(un[i][2] for i in hd), sum(un[i][1] for i in hd)
    unnamed = {"fo_day": _r6(fu / len(w7)) if w7 else None, "opened": _r6(su / fu) if fu > 0 and su >= 0 else None,
               "s2h": _r6(hu / sh) if sh > 0 and hu >= 0 else None, "share": _r6(fu / t7) if t7 > 0 else None}
    nones = {k: v for k, v in (store.get("days") or {}).items() if isinstance(v, dict) and v.get("none")}
    gone = sorted(k for k, v in nones.items() if v.get("why") == "ga4")   # GA4's funnel has nothing left for the day
    gone_fo = {k: {str(c): int(n) for c, n in nones[k]["fo"].items()}  # … its report's first opens by country
               for k in gone if isinstance(nones[k].get("fo"), dict)}
    nobody = sorted(k for k, v in nones.items() if v.get("why") != "ga4" and k not in zero)  # GA4 named no country
    out = {"v": V, "key": key, "app_id": aid, "final_till": final_till, "first_day": days[0][0],
           "last_day": days[-1][0], "missing": missing, "days": days, "gone": gone, "gone_fo": gone_fo,
           "nobody": nobody, "summary": [z[3] for z in order], "unnamed": {"summary": unnamed}}
    evd = ev_cc(ev)
    if evd:
        out["ev"] = evd
    return out


def _cc_clean(out_dir, keep):
    try:
        names = os.listdir(out_dir)
    except OSError:
        return
    for f in names:
        if CC_RE.match(f) and f not in keep:
            try:
                os.remove(os.path.join(out_dir, f))
            except OSError:
                pass


def attach_cc(apps, data_dir, out_dir, counts):
    """Every app with a country store: its country file written, then (only then) its "cc" pointer on the app's entry.
    One app's failure (or a file over CC_MAX_GZ) costs only that app's country file; stale country files are removed.
    Never raises."""
    keep, seen = set(), set()
    counts.update(cc_apps=0, cc_kb=0, cc_failed=0, cc_big=0)
    try:
        from .fetch import ga4_firstopen_cc as fc
        for a in apps:
            try:
                store = fc.load_store(fc.store_path(data_dir, a["app_id"]))
                if not store:
                    continue
                body = build_cc(store, a["key"], a["app_id"], a["final_till"], {r[0] for r in a["days"] if r[1] == 0},
                                (counts.get("_after") or {}).get(a["key"], False), (counts.get("_old") or {}).get(a["key"], False),
                                (counts.get("_ev") or {}).get(a["key"]))
                if body is None:
                    continue
                raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
                gz = len(gzip.compress(raw, 9, mtime=0))
                if gz > CC_MAX_GZ:
                    counts["cc_big"] += 1
                    continue
                fn, names = cc_file(a["key"]), [x["cc"] for x in body["summary"]]
                ptr = {"file": fn, "v": hashlib.sha1(raw).hexdigest()[:12], "from": body["first_day"],
                       "last": body["last_day"], "n": len(names), "days": len(body["days"])}
                write_json_gz_stable(os.path.join(out_dir, fn), body)
                keep.add(fn)
                a["cc"] = ptr
                seen.update(names)
                counts["cc_apps"] += 1
                counts["cc_kb"] += gz
            except Exception:
                a.pop("cc", None)
                counts["cc_failed"] += 1
    except Exception:
        for a in apps:
            a.pop("cc", None)
        keep = set()
        counts["cc_failed"] += 1
    counts["cc_countries"] = len(seen) if keep else 0
    _cc_clean(out_dir, keep)


# ── the app's own events (fetch.ga4_firstopen_ev) ─────────────────────────────────────────────────────────────────
def _ev_days(st):
    """The events store's records, ascending, that hold a whole "t" (first_open … intro)."""
    from .fetch import ga4_firstopen_ev as fe
    return [(d, r) for d, r in sorted(((st or {}).get("days") or {}).items())
            if isinstance(r, dict) and isinstance(r.get("t"), list) and len(r["t"]) == len(fe.KINDS)]


def ev_main(st):
    """An events store → the app entry's "ev": {"n": {kind: event name} (the current pick, the page's note), "d": [[D,
    first_open, splash, home, language, permission, intro], …] (users new that day, any session; null = no such event
    read that day), "ch": [the days the pick changed] (only when it did)}, or None (no pick, no day)."""
    from .fetch import ga4_firstopen_ev as fe
    n, rows = (st or {}).get("events") or {}, _ev_days(st)
    if not n or not rows:
        return None
    out = {"n": {k: n[k] for k in fe.KINDS if n.get(k)}, "d": [[d] + list(r["t"]) for d, r in rows]}
    ch = [str(c.get("at")) for c in (st.get("events_changed") or []) if isinstance(c, dict) and c.get("at")]
    if ch:
        out["ch"] = ch
    return out


def ev_cc(st):
    """An events store → the country file's "ev": [[D, [first_open, splash, home] (the day's total), {country: [first_open,
    splash, home]}], …] (every day, ascending; GA4's "(not set)" is in the total only), or None."""
    from .fetch import ga4_firstopen_ev as fe
    if not (st or {}).get("events"):
        return None
    out = [[d, list(r["t"][:fe.CC_N]), {str(c): list(v) for c, v in sorted((r["c"] if isinstance(r.get("c"), dict) else {}).items())
                                        if isinstance(v, list) and len(v) == fe.CC_N}] for d, r in _ev_days(st)]
    return out or None


def attach_ev(apps, data_dir, counts):
    """Every app with an events store that picked a step event: its "ev" (ev_main); the store kept in counts["_ev"] for
    the country file (attach_cc). One app's failure costs only its "ev". Never raises."""
    counts.update(ev_apps=0, ev_failed=0, _ev={})
    try:
        from .fetch import ga4_firstopen_ev as fe
        for a in apps:
            try:
                st = fe.load_store(fe.store_path(data_dir, a["app_id"]))
                e = ev_main(st)
                if e:
                    a["ev"] = e
                    counts["_ev"][a["key"]] = st
                    counts["ev_apps"] += 1
            except Exception:
                a.pop("ev", None)
                counts["ev_failed"] += 1
    except Exception:
        counts["ev_failed"] += 1


# ── installed but never opened ─────────────────────────────────────────────────────────────────────────────────────
def ads_file(key):
    return "%s%s.json.gz" % (ADS_PREFIX, key)


def _n2(v):
    v = round(float(v), 2)
    return int(v) if v.is_integer() else v


def build_ads(key, aid, ads, nu):
    """One app's Google Ads store-days ({day: {cc: [play, fo]}}, fetch.gads_inst_day) and GA4 first-open store
    (fetch.ga4_newusers: days {day: {"a": {cc: n}, "p": {cc: n}}}) → its ads file body, or None (neither has a day)."""
    ad = ads if isinstance(ads, dict) else {}
    gd = {d: v for d, v in ((nu or {}).get("days") or {}).items() if isinstance(v, dict)}
    days = sorted(set(ad) | set(gd))
    if not days:
        return None
    cc_ = lambda c: "--" if c in ("XX", "--", "", None) else str(c)
    out = []
    for d in days:
        a_, g = ad.get(d), gd.get(d)
        base = [0 if a_ is not None else None] * 2 + [0 if g is not None else None] * 2
        cells = {}
        for c, v in (a_ or {}).items():
            e = cells.setdefault(cc_(c), list(base))
            e[0] += float(v[0] or 0)
            e[1] += float(v[1] or 0)
        for j, part in ((2, "p"), (3, "a")):
            for c, n in ((g or {}).get(part) or {}).items():
                e = cells.setdefault(cc_(c), list(base))
                e[j] += int(n or 0)
        tot = [None if base[j] is None else sum(e[j] for e in cells.values()) for j in range(4)]
        fix = lambda e: [None if x is None else (_n2(x) if j < 2 else int(x)) for j, x in enumerate(e)]
        out.append([d, fix(tot), {c: fix(e) for c, e in sorted(cells.items())}])
    first = lambda src: next((d for d in days if src.get(d) is not None), None)
    return {"v": V, "key": key, "app_id": aid, "first_day": days[0], "last_day": days[-1], "ads_from": first(ad),
            "ga4_from": first(gd), "days": out}


def _ads_clean(out_dir, keep):
    try:
        names = os.listdir(out_dir)
    except OSError:
        return
    for f in names:
        if ADS_RE.match(f) and f not in keep:
            try:
                os.remove(os.path.join(out_dir, f))
            except OSError:
                pass


def attach_ads(apps, pkgs, data_dir, out_dir, counts):
    """Every app with Google Ads store-days or GA4 first opens by country: its ads file written, then (only then) its
    "ads" pointer. One app's failure (or a file over CC_MAX_GZ) costs only that app's file; stale files removed. Never
    raises."""
    keep = set()
    counts.update(ads_apps=0, ads_kb=0, ads_failed=0, ads_big=0)
    try:
        from .fetch import gads_inst_day as gi
        from .fetch import ga4_newusers as gn
        ads_all = gi.load_all(data_dir)
        for a in apps:
            try:
                nu = gn.load_store(gn.store_path(data_dir, a["app_id"]))
                body = build_ads(a["key"], a["app_id"], ads_all.get((pkgs or {}).get(a["key"]) or ""), nu)
                if body is None:
                    continue
                counts.setdefault("_ins", {})[a["key"]] = {r[0]: r[1] for r in body["days"]}   # (attach_checks)
                raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
                gz = len(gzip.compress(raw, 9, mtime=0))
                if gz > CC_MAX_GZ:
                    counts["ads_big"] += 1
                    continue
                fn = ads_file(a["key"])
                write_json_gz_stable(os.path.join(out_dir, fn), body)
                keep.add(fn)
                a["ads"] = {"file": fn, "v": hashlib.sha1(raw).hexdigest()[:12], "from": body["first_day"],
                            "last": body["last_day"], "ads_from": body["ads_from"], "ga4_from": body["ga4_from"]}
                counts["ads_apps"] += 1
                counts["ads_kb"] += gz
            except Exception:
                a.pop("ads", None)
                counts["ads_failed"] += 1
    except Exception:
        for a in apps:
            a.pop("ads", None)
        keep = set()
        counts["ads_failed"] += 1
    _ads_clean(out_dir, keep)


# ── the checks: the daily status, the weekly check, the update check ─────────────────────────────────────────────────
def attach_checks(data, data_dir, counts, now):
    """Every app with a country store: its "chk" (firstopen_check.compose) on its summary entry. One app's failure costs
    only that app's chk; a failure of the whole step costs every chk. Either prints ONE "first open check skipped: <Type>"
    line (an error type name, never a message: the log is public) and counts only; the file is written without them.
    Never raises."""
    counts.update(chk_apps=0, chk_worse=0, chk_updw=0, chk_updb=0, chk_failed=0)
    try:
        from . import firstopen_check as fck
        from .fetch import ga4_firstopen_cc as fc
        by = {x["key"]: x for x in data["summary"]}
        sp_all, ins_all = counts.get("_sp") or {}, counts.get("_ins") or {}
        for a in data["apps"]:
            try:
                store = fc.load_store(fc.store_path(data_dir, a["app_id"]))
                if not store or not store.get("days"):
                    continue
                key, first = a["key"], min(store["days"])
                since = (fck.today(store.get("time_zone"), now) - timedelta(days=46)).isoformat()   # S5 reads a day as old as td − 17 with its 28-day median
                scr, ver = (os.path.join(data_dir, "ga4_screens", key), os.path.join(data_dir, "version", key))
                vv = fck.read_versions(scr, first)
                rl = fck._iso_keys(vv)
                counts.setdefault("_rel", {})[key] = (fck.releases(rl), (min(rl), rl[min(rl)])) if rl else ((), None)   # (attach_vers)
                A = fck.build_ctx(store, rows=a["days"], steps=a.get("steps"), steps_changed=a.get("steps_changed"),
                                  sp=sp_all.get(key), ins=ins_all.get(key), vv=vv,
                                  ev=fck.read_events(scr, since), req=fck.read_requests(ver, since),
                                  after=(counts.get("_after") or {}).get(key, False),
                                  old=(counts.get("_old") or {}).get(key, False))
                chk = fck.compose(A, now)
                json.dumps(chk, allow_nan=False)            # the output check: only plain numbers, dates, strings
                by[key]["chk"] = chk
                try:   # S1 (team T2): the 3 check weeks before this one, for the team file only (a Gira week nobody opened still makes its line)
                    m = date.fromisoformat(chk["wk"])
                    wks = [{"wk": (m - timedelta(days=7 * i)).isoformat(), "w": fck.weekly(A, m - timedelta(days=7 * i))} for i in (1, 2, 3)]
                    json.dumps(wks, allow_nan=False)
                    counts.setdefault("_wks", {})[key] = wks
                except Exception as e:
                    counts.setdefault("chk_err", type(e).__name__)     # the red "first open check skipped" line: never silent
                counts["chk_apps"] += 1
                counts["chk_worse"] += chk["w"]["res"] == "gira"
                lim = (fck.today(store.get("time_zone"), now) - timedelta(days=14)).isoformat()
                for u in chk["upd"] or ():
                    if u["d"] >= lim:
                        counts["chk_updw"] += u["res"] == "fell"
                        counts["chk_updb"] += u["res"] == "rose"
            except Exception as e:
                by.get(a.get("key"), {}).pop("chk", None)
                counts["chk_failed"] += 1
                counts.setdefault("chk_err", type(e).__name__)
    except Exception as e:
        for x in (data.get("summary") if isinstance(data, dict) else None) or ():
            if isinstance(x, dict):
                x.pop("chk", None)
        counts.update(chk_apps=0, chk_worse=0, chk_updw=0, chk_updb=0)
        counts["chk_failed"] += 1
        counts.setdefault("chk_err", type(e).__name__)
    if counts.get("chk_err"):
        print("first open check skipped: %s" % counts["chk_err"], file=sys.stderr)


# ── by app version (step C): apps[i]["vers"] ─────────────────────────────────────────────────────────────────────────
def attach_vers(data, data_dir, counts):
    """Every app with a country store AND a version store (fetch.ga4_firstopen_ver): its "vers" on its entry
    (firstopen_check.vers). One app's failure costs only that app's vers; a failure of the whole step costs every vers.
    Either prints ONE "first open version skipped: <Type>" line (an error type name, never a message: the log is public);
    a day whose versions do not add up to the country store's prints ONE "first open version skipped: DataWarning" (that
    day is left out of the pooling). Needs the releases attach_checks stashed (counts["_rel"]): a missing one fails that app
    loudly (a KeyError line), never a wrong "on". Counts only; never raises."""
    counts.update(vers_apps=0, vers_rows=0, vers_failed=0, vers_bad=0)
    try:
        from . import firstopen_check as fck
        from .fetch import ga4_firstopen_cc as fc
        from .fetch import ga4_firstopen_ver as gfv
        for a in data["apps"]:
            try:
                store, vp = fc.load_store(fc.store_path(data_dir, a["app_id"])), gfv.store_path(data_dir, a["app_id"])
                vs = gfv.load_store(vp)
                if vs is None and os.path.exists(vp):
                    raise ValueError("unreadable")              # never a silent "no versions" for a damaged file
                if not store or not store.get("days") or not vs or (counts.get("_old") or {}).get(a["key"]):
                    continue                                    # (_old: the page still shows the old Home count)
                rels, first = counts["_rel"][a["key"]]          # the releases and the first day attach_checks read
                v, _, bad = fck.vers(vs, store, a.get("steps"), rels, store.get("time_zone"),
                                     after=(counts.get("_after") or {}).get(a["key"], False), first=first)
                counts["vers_bad"] += bad
                if v is None:
                    continue
                json.dumps(v, allow_nan=False)                  # the output check: only plain numbers, dates, strings
                a["vers"] = v
                counts["vers_apps"] += 1
                counts["vers_rows"] += len(v["rows"])
            except Exception as e:
                a.pop("vers", None)
                counts["vers_failed"] += 1
                counts.setdefault("vers_err", type(e).__name__)
    except Exception as e:
        apps = data.get("apps") if isinstance(data, dict) else None
        for a in apps if isinstance(apps, list) else ():
            if isinstance(a, dict):
                a.pop("vers", None)
        counts.update(vers_apps=0, vers_rows=0)
        counts["vers_failed"] += 1
        counts.setdefault("vers_err", type(e).__name__)
    if counts.get("vers_err"):
        print("first open version skipped: %s" % counts["vers_err"], file=sys.stderr)
    if counts["vers_bad"]:
        print("first open version skipped: DataWarning", file=sys.stderr)


# ── team files (T1): the owner build's money-free per-app view, site/team/ ────────────────────────────────────────────
TEAM_DIR = "team"
TEAM_STRIP = ("status", "why", "usual", "change")            # the rolling 7-vs-28 status is built out (S4)
TEAM_MONEY = frozenset("rev revenue ecpm earn earnings spend cost usd inr roi roas".split())
_LEAK_RE = re.compile(r"ca-app-pub|pub-\d|[\w.+-]+@[\w-]+\.[\w.-]+|properties/\d+", re.I)


def _company_names(data_dir):
    """Our account labels: the values of config/account_names.json (the file build_static._account_names reads)."""
    try:
        with open(os.path.join(os.path.dirname(data_dir) or ".", "config", "account_names.json"), encoding="utf-8") as f:
            return sorted({str(v).strip() for v in (json.load(f) or {}).values() if str(v or "").strip()})
    except Exception:
        return []


def _money_key(o):
    if isinstance(o, dict):
        return any(str(k).lower() in TEAM_MONEY or _money_key(v) for k, v in o.items())
    if isinstance(o, list):
        return any(_money_key(v) for v in o)
    return False


def _team_leak(bodies, name, acct, labels):
    """True when the app's team files hold an id, an email, a money key, or one of our labels outside the app's own
    name / acct (M3)."""
    text = json.dumps(bodies, ensure_ascii=False)
    if _LEAK_RE.search(text) or _money_key(bodies):
        return True
    low = text.lower()
    owns = [json.dumps(x, ensure_ascii=False)[1:-1].lower() for x in sorted({x for x in (name, acct) if x}, key=len, reverse=True)]
    for own in owns:
        low = low.replace(own, " ")
    # a label inside the app's own Play title / account name tells nothing more than that name (M3: "label hit only if the label
    # is not contained in that app's own name/acct"), e.g. a screen class named after the Play account
    return any(lb.lower() in low for lb in labels if not any(lb.lower() in o for o in owns))


def _read_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def write_team(data, dashboard, data_dir, out_dir, counts, pkgs=None, names=None):
    """site/team/: per app fo_<K> + its cc / ads files (app_id = K), and build.json. Raises on a whole-step failure
    (the caller removes the folder); one app's leak or failure drops only that app's files."""
    from .fetch import app_icons as ai
    names = ai.load_store_names(data_dir) if names is None else names
    labels, admob, icons = _company_names(data_dir), _names(dashboard), dashboard.get("app_icons") or {}
    pkgs = dict(pkgs or {})
    sums = {x["key"]: x for x in data["summary"]}
    tz = counts.get("_tz") or {}
    counts.update(team_apps=0, team_kb=0, team_noacct=0, team_leak=0, team_failed=0)
    c = counts
    files, leak = {}, False
    for a in data["apps"]:
        try:
            k, aid = a["key"], a["app_id"]
            pkg = (dashboard.get("app_store_ids") or {}).get(aid) or pkgs.get(k) or ""
            got = names.get(pkg) or {}
            name = (got.get("t") or "").strip()
            play = bool(name)   # only the Play title is public: a label inside it is allowed (M3); our own fallback name earns nothing
            if not name:
                name = admob.get(aid) or a["app"]
                head, sep, tail = name.rpartition(" · ")
                if sep and (tail.strip() in labels or tail.strip().startswith("pub-")):   # the dashboard's duplicate-name tag
                    name = head
            acct = (got.get("dev") or "").strip()
            ident = {"name": name}
            if acct:
                ident["acct"] = acct
            if icons.get(aid):
                ident["icon"] = icons[aid]
            disp = name + " · " + acct if acct else name
            sm = {kk: v for kk, v in sums[k].items() if kk not in TEAM_STRIP}
            sm["app"] = disp
            fo = {"v": 1, "key": k, "td": a.get("td"), "tz": tz.get(k), "id": ident,
                  "app": dict({kk: v for kk, v in a.items() if kk != "vers"}, app_id=k, app=disp), "sum": sm}   # (vers: the owner's page only)
            if (counts.get("_wks") or {}).get(k):
                fo["wks"] = counts["_wks"][k]          # S1: the 3 check weeks before sum.chk.wk (the Worker's line window)
            mine = {"fo_%s.json.gz" % k: fo}
            for ptr, fn in (("cc", cc_file(k)), ("ads", ads_file(k))):
                if a.get(ptr):
                    mine[fn] = dict(_read_gz(os.path.join(out_dir, a[ptr]["file"])), app_id=k)
            if _team_leak(mine, name if play else "", acct, labels):
                c["team_leak"] += 1
                leak = True
                continue
            files.update(mine)
            c["team_apps"] += 1
            c["team_noacct"] += 0 if acct else 1
        except Exception:
            c["team_failed"] += 1
    if leak:   # a guard held some apps back, nothing stopped: the amber data-check line (health.CHECK), counts only
        print("team files skipped: DataWarning (leak %d)" % c["team_leak"], file=sys.stderr)
    td = os.path.join(out_dir, TEAM_DIR)
    os.makedirs(td, exist_ok=True)
    for fn, body in files.items():
        write_json_gz_stable(os.path.join(td, fn), body)
        c["team_kb"] += os.path.getsize(os.path.join(td, fn))
    bj = os.path.join(td, "build.json")
    raw = json.dumps({"v": 1, "built_at": dashboard.get("generated_at")}, separators=(",", ":"), sort_keys=True)
    try:
        same = open(bj, encoding="utf-8").read() == raw
    except OSError:
        same = False
    if not same:
        with open(bj, "w", encoding="utf-8") as f:
            f.write(raw)
    for fn in os.listdir(td):
        if fn != "build.json" and fn not in files:
            os.remove(os.path.join(td, fn))



def _remove(out_dir):
    try:
        os.remove(os.path.join(out_dir, FILE))
    except OSError:
        pass
    _cc_clean(out_dir, set())
    _ads_clean(out_dir, set())
    shutil.rmtree(os.path.join(out_dir, TEAM_DIR), ignore_errors=True)      # (M4: never yesterday's team files)


def run(dashboard, data_dir, out_dir, s=None, now=None, names=None):
    """This build's First open file → HEADER_PATHS, or [] (no store yet / a failure: the file removed, no pointer).
    Never raises."""
    global LINE
    LINE = None
    if not isinstance(dashboard, dict):
        return []
    dashboard.pop("firstopen", None)
    try:
        counts = {}
        now = now or datetime.now(timezone.utc)
        data = build_data(dashboard, data_dir, now, counts, exact=exact_on(s))
        if data is None:
            _remove(out_dir)
            LINE = "first open: apps 0, skipped %d" % counts.get("skipped", 0)
            return []
        evs = not (s or {}).get("partner_build")           # the app's own events: the owner's build only (its fetch too)
        if evs:
            attach_ev(data["apps"], data_dir, counts)
        attach_cc(data["apps"], data_dir, out_dir, counts)
        counts.pop("_ev", None)
        pkgs = counts.pop("_pkg", {})
        attach_ads(data["apps"], pkgs, data_dir, out_dir, counts)
        checks = not (s or {}).get("partner_build")         # the owner's build only (BUILD_SPEC §0 decision 1)
        if checks:
            attach_checks(data, data_dir, counts, now)
            attach_vers(data, data_dir, counts)
        counts.pop("_sp", None), counts.pop("_ins", None), counts.pop("_after", None), counts.pop("_old", None), counts.pop("_rel", None)
        team = isinstance(s, dict) and not s.get("partner_build")       # fail closed (S12): only the explicit owner build
        body = dict(data, v=V)
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
        gz = len(gzip.compress(raw, 9, mtime=0))
        if gz > MAX_GZ:
            _remove(out_dir)
            LINE = "first open: too big (%d kb), not written" % (gz // 1024)
            return []
        write_json_gz_stable(os.path.join(out_dir, FILE), body)
        ids = {a["key"]: a["app_id"] for a in data["apps"]}
        dashboard["firstopen"] = {"file": FILE, "v": hashlib.sha1(raw).hexdigest()[:12],
                                  "apps": {x["app"]: dict({k: x[k] for k in ("status", "s2h", "usual", "change", "fo_day")},
                                                          id=ids.get(x["key"], "")) for x in data["summary"]}}
        if team:
            try:
                write_team(data, dashboard, data_dir, out_dir, counts, pkgs, names)
            except Exception as e:
                team = False
                shutil.rmtree(os.path.join(out_dir, TEAM_DIR), ignore_errors=True)
                print("team files skipped: %s" % type(e).__name__, file=sys.stderr)
        else:
            shutil.rmtree(os.path.join(out_dir, TEAM_DIR), ignore_errors=True)
        LINE = ("first open: apps %d, days %d, worse %d, watch %d, better %d, normal %d, too early %d, n/a %d, skipped %d, kb %d"
                % tuple([counts.get(k, 0) for k in ("apps", "days", "Worse", "Watch", "Better", "Normal", "Too early",
                                                    "N/A", "skipped")] + [gz // 1024]))
        LINE += ", by country: apps %d, countries %d, kb %d" % (counts["cc_apps"], counts["cc_countries"],
                                                                counts["cc_kb"] // 1024)
        if counts["cc_failed"] or counts["cc_big"]:
            LINE += ", failed %d, too big %d" % (counts["cc_failed"], counts["cc_big"])
        LINE += ", installs: apps %d, kb %d" % (counts["ads_apps"], counts["ads_kb"] // 1024)
        if counts["ads_failed"] or counts["ads_big"]:
            LINE += ", failed %d, too big %d" % (counts["ads_failed"], counts["ads_big"])
        if evs and (counts["ev_apps"] or counts["ev_failed"]):     # (no events store yet: the line as before)
            LINE += ", events: apps %d" % counts["ev_apps"] + (", failed %d" % counts["ev_failed"] if counts["ev_failed"] else "")
        if checks:                                          # counts only: no name, date or number of a user
            LINE += ", checks: apps %d, worse %d, update worse %d, update better %d, failed %d" % tuple(
                counts[k] for k in ("chk_apps", "chk_worse", "chk_updw", "chk_updb", "chk_failed"))
            LINE += ", versions: apps %d, rows %d, failed %d" % tuple(counts[k] for k in ("vers_apps", "vers_rows", "vers_failed"))
        if team:
            LINE += ", team: apps %d, kb %d, no account name %d, leak %d, failed %d" % tuple(
                counts[k] // (1024 if k == "team_kb" else 1) for k in ("team_apps", "team_kb", "team_noacct", "team_leak", "team_failed"))
        if exact_on(s):
            LINE += ", exact days %d" % counts.get("exact", 0)
            if counts.get("exact_err"):                 # never silent: the health banner's shape
                print("first open exact skipped: %s" % counts["exact_err"], file=sys.stderr)
        return list(HEADER_PATHS)
    except Exception as e:
        dashboard.pop("firstopen", None)
        _remove(out_dir)
        LINE = None
        print("first open skipped: %s" % type(e).__name__, file=sys.stderr)
        return []


def off(out_dir):
    global LINE
    LINE = None
    _remove(out_dir)


def pop_line():
    global LINE
    line, LINE = LINE, None
    return line
