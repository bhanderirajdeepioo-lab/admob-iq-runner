"""GA4 Uninstall tab — the build step (build_static.build calls run_uninstall in live mode).

run_uninstall, in this order:
  1. fetch what is due from GA4 for every SELECTED app (fetch.ga4_uninstall.refresh_all — at most once per
     ~20h per app, so most hourly runs make no GA4 call at all; a failure there never stops the build),
  2. evaluate each app's stored data (engine.uninstall), one app at a time, and save the private state
     (open alert episodes, checkpoint stage, fetch bookkeeping) in data/ga4_uninstall/state.json,
  3. write the lazy site assets — uninstall.json.gz (every app's detail) and uninstall_c_<key>.json.gz
     (each app's raw install-day × lag cells) — deterministic, rewritten only when they change,
  4. only then put the small summary (alerts, badge counts, one row per app) into dashboard["uninstall"].

UPDATE IMPACT (engine.impact): every app update's before / after card rides in each app's detail (detail["impact"]) and
summary row (row["updates"]); its HOLD / HALT / WIN alerts are uninstall alerts like any other (family "impact"). Its
ARPDAU row needs the AdMob revenue build_static passes in (`revenue`, per AdMob app — summed over every selected AdMob
app of the same Play package, since they are one GA4 stream).

The notifications go through build_static.send_alerts like every other alert; mark_notified then records
which uninstall alerts went out (their channel answered OK), so each one is sent ONCE and a failed send is
tried again next run (a dry run counts as sent: switching NOTIFY_DRY_RUN off never dumps a backlog).

PRIVACY: the Actions log of this public repo is world-readable, so this prints exactly ONE line — counts
only. App names, packages, ids, owner emails and GA4 error texts stay in the private state / site files.
"""

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from . import ga4_probe
from . import stage_clock as _sc
from .db import write_json_gz_stable
from .engine import attrib
from .engine import impact as imp
from .engine import uninstall as eng
from .fetch import ga4_uninstall as gu

ASSET = "uninstall.json.gz"
COHORT_PREFIX = "uninstall_c_"
COHORT_V = 2                  # bump when the cohort file format changes (forces a rewrite) — 2: near-complete days
                              # filled (engine fill_days), like every other number of the tab
NO_GA4_TEXT = {
    "no_package": "Play Store package nahi mila — AdMob me app ka store link jodo",
    "no_stream": "Kisi bhi GA4 account me is app ka Android stream nahi mila",
    "stream_list_failed": "GA4 ki stream list poori nahi padh paye — agle run me phir try hoga",
    "not_fetched_yet": "GA4 data abhi aana baaki hai — agle robot run me aayega",
    "fetch_failed": "GA4 se data lene me dikkat aayi — thodi der baad phir try hoga",
    "same_package": "Ye aur '%s' ek hi Play Store app hain — iska GA4 data '%s' me dikhta hai",
}


def ga4_cfg(s):
    """The GA4 settings the uninstall step needs, or None when GA4 is switched off or not configured."""
    if not s.get("ga4_enabled"):
        return None
    tokens = (s.get("ga4_refresh_tokens") or "").strip() or (s.get("ga4_refresh_token") or "").strip()
    if not (s.get("ga4_client_id") and s.get("ga4_client_secret") and tokens):
        return None
    return {"client_id": s["ga4_client_id"], "client_secret": s["ga4_client_secret"],
            "refresh_tokens": s.get("ga4_refresh_tokens") or "", "refresh_token": s.get("ga4_refresh_token") or "",
            "min_hours": s.get("ga4_min_hours", 20.0), "retry_hours": s.get("ga4_retry_hours", 3.0),
            "refetch_days": s.get("ga4_refetch_days", 14), "rebuild_days": s.get("ga4_rebuild_days", 28),
            "late_days": s.get("ga4_late_days", eng.LATE_DAYS),
            "max_history_days": s.get("ga4_max_history_days", 1300),
            "run_budget_sec": s.get("ga4_run_budget_sec", 900),
            "streams_ttl_hours": s.get("ga4_streams_ttl_hours", 168.0),
            "iday": bool(s.get("ga4_iday", False)),              # the Install value tab's install-day fetch
            "impact_windows": bool(s.get("impact_windows", True)),  # the update card's 14 / 30 / 60-day windows
            "iday_max_calls": s.get("iday_max_calls", 120), "iday_cty_days": s.get("iday_cty_days", 400),
            "iday_ext": bool(s.get("iday_ext", False))}      # its extension (late ages, paid, ad units, by country)


def _selected_apps(dashboard, data_dir):
    """Every SELECTED app → {app_id, app_name (the dashboard's display name), package|None, same_as|None}.
    Two selected apps with ONE Play package are one GA4 stream: only the app catalog_from picks for that
    package keeps it (fetched and alerted once); the other gets package None + same_as = that app's name
    (listed under "GA4 data nahi", never fetched — no double quota, no duplicate alerts) + same_pkg = the package
    (its AdMob revenue joins the fetched app's ARPDAU: one GA4 stream, one set of active users)."""
    try:
        with open(os.path.join(data_dir, "app_store_ids.json"), encoding="utf-8") as f:
            by_id = (json.load(f) or {}).get("by_id") or {}
    except Exception:
        by_id = {}
    by_pkg, pkg_of, selected = ga4_probe.catalog_from(by_id, dashboard)
    out = []
    for aid, name in sorted(selected.items()):
        pkg = pkg_of.get(aid)
        first = by_pkg.get(pkg) if pkg else None
        if first and first["app_id"] != aid:
            out.append({"app_id": aid, "app_name": str(name or aid), "package": None,
                        "same_as": str(first.get("app_name") or first["app_id"]), "same_pkg": pkg})
        else:
            out.append({"app_id": aid, "app_name": str(name or aid), "package": pkg})
    return out


def _sig(path):
    with open(path, "rb") as f:
        return "%s:%d:%s" % (hashlib.sha1(f.read()).hexdigest()[:16], COHORT_V, eng.IMPUTE_MIN_COVERAGE)


def _reason(a, status, state):
    if a.get("same_as"):
        return "same_package"
    if not a.get("package"):
        return "no_package"
    r = ((status or {}).get("no_ga4") or {}).get(a["app_id"])
    if r:
        return r
    return "fetch_failed" if (state["fetch"].get(a["app_id"]) or {}).get("fail") else "not_fetched_yet"


def _status(details, counts, no_ga4, status, state):
    discovered = bool(state["routes"].get("fetched_at"))
    if not details and (status is None or status.get("discovery") == "failed" or not discovered):
        return "error"
    if details and all(d["stale"] for d in details):
        return "stale"
    if (counts["failed"] or counts["deferred"] or counts["stale"]
            or any(n["reason"] in ("not_fetched_yet", "fetch_failed") for n in no_ga4)):
        return "partial"
    return "ok"


def pkg_ids(a, apps, package=None):
    """The AdMob apps one fetched app's GA4 stream covers: its own + every selected app sharing its Play package
    (same_pkg; `package` = the store's when the app list lost it)."""
    pkg = a.get("package") or package
    return [a["app_id"]] + ([x["app_id"] for x in apps if x.get("same_pkg") and x["same_pkg"] == pkg] if pkg else [])


def app_revenue(revenue, a, apps, package=None, cover=False):
    """The AdMob revenue of one fetched app's GA4 stream → {tz, currency, till, days: {day: [earnings micros,
    impressions]}}: its own AdMob app (always — even when the app list lost its package; `package` = the store's) +
    every selected AdMob app sharing its Play package (same_pkg), summed, in the app's OWN account's reporting timezone
    (revenue["tz_by_app"], else revenue["tz"]). A same-package app of an account in another timezone is spread onto
    this app's days by the share of each of its days that falls in them (impact._revenue_fn: every dollar kept), never
    added day-to-day as if the days were the same. None without any. cover (Active users only): + cover_days, the days
    this app's AdMob account reported any app — a day without this app's row earned 0 (the update-impact card never
    reads it)."""
    if not revenue:
        return None
    ids = pkg_ids(a, apps, package)
    tzs, base = revenue.get("tz_by_app") or {}, revenue.get("tz") or "UTC"
    tz = tzs.get(a["app_id"]) or base

    def collect(pool):
        days = {}

        def add(d, e, n):
            cur = days.setdefault(d, [0, 0])
            cur[0], cur[1] = cur[0] + e, cur[1] + n
        for aid in ids:
            src = {d: v for d, v in ((pool or {}).get(aid) or {}).items() if v is not None}
            if not src:
                continue
            tz_x = tzs.get(aid) or base
            if tz_x == tz:
                for d, v in src.items():
                    add(d, int(v[0] or 0), int(v[1] or 0))
                continue
            lo, hi = imp._d(min(src)), imp._d(max(src))
            till = revenue.get("till") or max(src)
            pad = dict(src)                          # its span's edges earned 0 outside it: nothing cut at the ends
            pad[(lo - timedelta(days=1)).isoformat()] = [0, 0]
            if hi.isoformat() < till:
                pad[(hi + timedelta(days=1)).isoformat()] = [0, 0]
            f, _ = imp._revenue_fn({"tz": tz_x, "till": till, "days": pad}, tz)
            for d in imp._days(lo - timedelta(days=1), hi + timedelta(days=1)):
                v = f(d)
                if v is not None and (v[0] or v[1]):
                    add(d.isoformat(), int(round(v[0] * 1e6)), int(round(v[1])))
        return days
    days = collect(revenue.get("apps"))
    if not days:
        return None
    out = {"tz": tz, "currency": revenue.get("currency") or "USD",
           "till": revenue.get("till") or max(days), "days": dict(sorted(days.items()))}
    try:                                             # Active users' extras only — a failure here costs them (the Active
        if revenue.get("all_apps"):                  # tab then reads those days as unknown), never the Uninstall step;
            every = collect(revenue["all_apps"])      # the update-impact card reads days / tz / till / currency only
            if every:                                 # (every mediation source: the other-network share)
                out["all_days"] = dict(sorted(every.items()))
        if cover and all((tzs.get(x) or base) == tz for x in ids):  # the days this app's AdMob account reported any
            days_c = set()                                        # app (a day it has no row on earned 0 — not "No
            acc = _account_days(revenue)                          # ad data")
            for x in ids:
                days_c.update(acc.get(_account(x)) or ())
            if days_c:
                out["cover_days"] = sorted(days_c)
    except Exception:                                # (no print: this step's log is exactly one counts-only line)
        out.pop("all_days", None), out.pop("cover_days", None)
    try:                                             # 🔮 forecast only: {day: {country: [micros, impressions]}} of the
        pool = revenue.get("country") or {}          # newest days — summed over the same-package apps, when they all
        if pool and all((tzs.get(x) or base) == tz for x in ids):   # report in this app's timezone
            cty = {}
            for x in ids:
                for d, by in (pool.get(x) or {}).items():
                    day = cty.setdefault(d, {})
                    for cc, v in by.items():
                        cur = day.setdefault(cc, [0, 0])
                        cur[0], cur[1] = cur[0] + int(v[0] or 0), cur[1] + int(v[1] or 0)
            if cty:
                out["cty"] = dict(sorted(cty.items()))
    except Exception:
        out.pop("cty", None)
    return out


def _account(app_id):
    """The AdMob account (publisher) of an AdMob app id: "ca-app-pub-<publisher>~<app>" → "ca-app-pub-<publisher>"."""
    return str(app_id).split("~", 1)[0]


_ACC_MEMO = {}


def _account_days(revenue):
    """{account: the AdMob days its network report has rows for (any of its apps)} — once per revenue input."""
    apps = revenue.get("apps") or {}
    hit = _ACC_MEMO.get(id(apps))
    if hit is not None and hit[0] is apps:
        return hit[1]
    out = {}
    for aid, days in apps.items():
        out.setdefault(_account(aid), set()).update(d for d, v in (days or {}).items() if v is not None)
    _ACC_MEMO.clear()
    _ACC_MEMO[id(apps)] = (apps, out)
    return out


def run_uninstall(dashboard, data_dir, out_dir, s, now=None, clock=None, revenue=None):
    """→ the site file names written for the tab (for _headers), or None when GA4 is off. Sets
    dashboard["uninstall"] last, after every file is on disk. revenue = build_static's AdMob revenue {tz, currency,
    till, apps: {AdMob app id: {day: [earnings micros, impressions]}}, tz_by_app: {AdMob app id: its account's reporting
    timezone, where it is not tz}} (the update-impact ARPDAU; None: none)."""
    cfg = ga4_cfg(s)
    if cfg is None:
        return None
    attrib.ON, attrib.FAILS = bool(s.get("split", True)), 0     # the installs vs per-user split (SPEC_SPLIT S9)
    now = now or datetime.now(timezone.utc)
    now_iso = gu._now_iso(now)
    apps = _selected_apps(dashboard, data_dir)
    try:
        with _sc.stage("ga4_uninstall_fetch"):  # ⏱ measure only (stage_clock): each GA4 step's own seconds
            status = gu.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic)
    except Exception:
        status = None                                   # carry on from what is stored
    aud_line = None
    if s.get("ga4_audience"):                           # 👥 Audience (GA4_AUDIENCE, off by default): its own GA4 reads,
        try:                                            # store and state, after the Uninstall fetch — imported only here:
            from .fetch import ga4_audience as gaud     # a failure costs that step only, never this tab
            with _sc.stage("ga4_audience"):
                aud_line = gaud.log_line(gaud.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                          budget=s.get("ga4_audience_budget_sec") or gaud.BUDGET_SEC))
        except Exception as e:
            aud_line = "ga4 audience skipped: %s" % type(e).__name__
    if s.get("ga4_firstopen"):                          # 🆕 First open (GA4_FIRSTOPEN, off by default): its own funnel
        try:                                            # reads and store, a failure costs that step only
            from .fetch import ga4_firstopen as gfo
            from .fetch import ga4_paid
            with _sc.stage("ga4_firstopen"):
                st_f = ga4_paid.streak(gfo, data_dir, gfo.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                                      budget=s.get("ga4_firstopen_budget_sec") or gfo.BUDGET_SEC), now)
                print(gfo.log_line(st_f), file=sys.stderr)
                if st_f.get("error"):                   # its own bug: the health banner's line too
                    print("ga4 first open skipped: %s" % st_f["error"], file=sys.stderr)
                elif (st_f.get("counts") or {}).get("stuck"):       # an app failing run after run: the banner too
                    print("ga4 first open skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 first open skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_firstopen") and s.get("ga4_firstopen_cc"):   # 🆕 … by country (GA4_FIRSTOPEN_CC): after the First
        try:                                            # open fetch (its screens), own store, a failure costs it only
            from .fetch import ga4_firstopen_cc as gfc
            from .fetch import ga4_paid
            with _sc.stage("ga4_firstopen_cc"):
                st_c = ga4_paid.streak(gfc, data_dir, gfc.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                                      budget=s.get("ga4_firstopen_cc_budget_sec") or gfc.BUDGET_SEC), now)
                print(gfc.log_line(st_c), file=sys.stderr)
                if st_c.get("error"):
                    print("ga4 first open by country skipped: %s" % st_c["error"], file=sys.stderr)
                elif (st_c.get("counts") or {}).get("stuck"):
                    print("ga4 first open by country skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 first open by country skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_firstopen") and s.get("ga4_firstopen_ver") and not s.get("partner_build"):
        try:                                            # 🆕 … by app version (GA4_FIRSTOPEN_VER): owner build only, after
            from .fetch import ga4_firstopen_ver as gfv     # the country step (its store sets the days), own store
            from .fetch import ga4_paid
            with _sc.stage("ga4_firstopen_ver"):
                st_v = ga4_paid.streak(gfv, data_dir, gfv.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic), now)
                print(gfv.log_line(st_v), file=sys.stderr)
                if st_v.get("error"):                   # its own bug: the health banner's line too
                    print("ga4 first open by version skipped: %s" % st_v["error"], file=sys.stderr)
                elif (st_v.get("counts") or {}).get("stuck"):       # an app failing run after run: the banner too
                    print("ga4 first open by version skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 first open by version skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_firstopen") and s.get("ga4_firstopen_ev") and not s.get("partner_build"):
        try:                                            # 🆕 … the app's own events (GA4_FIRSTOPEN_EV): owner build only,
            from .fetch import ga4_firstopen_ev as gfe      # after the First open fetch (its store: the apps, day 1)
            from .fetch import ga4_paid
            with _sc.stage("ga4_firstopen_ev"):
                st_e = ga4_paid.streak(gfe, data_dir, gfe.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic), now)
                print(gfe.log_line(st_e), file=sys.stderr)
                if st_e.get("error"):                   # its own bug: the health banner's line too
                    print("ga4 first open events skipped: %s" % st_e["error"], file=sys.stderr)
                elif (st_e.get("counts") or {}).get("stuck"):       # an app failing run after run: the banner too
                    print("ga4 first open events skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 first open events skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_source"):                             # 💰 Revenue by source (GA4_SOURCE): GA4 Traffic acquisition by
        try:                                            # session channel per app per day — own store, a failure costs
            from .fetch import ga4_source as gsr        # that step only
            with _sc.stage("ga4_source"):
                print(gsr.log_line(gsr.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_source_budget_sec") or gsr.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 source skipped: %s" % type(e).__name__, file=sys.stderr)
        try:                                            # … and whose money its Direct row is: Direct by the users'
            from .fetch import ga4_source_direct as gsx     # FIRST channel (the same switch, right after it: the two
            with _sc.stage("ga4_source_direct"):        # tie day by day) — own store, a failure costs that step only
                st_sx = gsx.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic)
                print(gsx.log_line(st_sx), file=sys.stderr)
                if st_sx.get("error"):                  # its own bug: the health banner's line too
                    print("ga4 source direct skipped: %s" % st_sx["error"], file=sys.stderr)
                elif (st_sx.get("counts") or {}).get("stuck"):      # an app failing run after run: the banner too
                    print("ga4 source direct skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 source direct skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_source_cty"):                         # 💰 Revenue by source × country (GA4_SOURCE_CTY): the session
        try:                                            # channel per app per day per country — own store, a failure
            from .fetch import ga4_source_cty as gsc    # costs that step only
            with _sc.stage("ga4_source_cty"):
                print(gsc.log_line(gsc.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_source_cty_budget_sec") or gsc.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 source by country skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_source_dev"):                         # 💰 Revenue by source × phone model (GA4_SOURCE_DEV): the session
        try:                                            # channel per model over whole windows — own store, a failure
            from .fetch import ga4_source_dev as gsd    # costs that step only
            with _sc.stage("ga4_source_dev"):
                print(gsd.log_line(gsd.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_source_dev_budget_sec") or gsd.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 source by phone skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_newusers"):                           # 🆕 First open (GA4_NEWUSERS): first opens by country × day,
        try:                                            # every user and Google Ads users — own store, a failure costs
            from .fetch import ga4_newusers as gnu      # that step only
            with _sc.stage("ga4_newusers"):
                print(gnu.log_line(gnu.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_newusers_budget_sec") or gnu.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 newusers skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_nvr"):                                # 📈 eCPM first session vs returning (GA4_NVR): ad revenue and
        try:                                            # impressions by newVsReturning per day × ad unit / country — own
            from .fetch import ga4_nvr as gnv           # store, a failure costs that step only
            with _sc.stage("ga4_nvr"):
                print(gnv.log_line(gnv.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_nvr_budget_sec") or gnv.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 nvr skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_nvr_uc"):                             # 📈 eCPM × country (GA4_NVR_UC): newVsReturning × ad unit ×
        try:                                            # country per day — own store, a failure costs that step only
            from .fetch import ga4_nvr_uc as gnc
            with _sc.stage("ga4_nvr_uc"):
                print(gnc.log_line(gnc.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_nvr_uc_budget_sec") or gnc.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 nvr by country skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_device"):                             # 📱 Devices (GA4_DEVICE): GA4 by phone model × country per
        try:                                            # install day — own store, a failure costs that step only
            from .fetch import ga4_device as gdv
            with _sc.stage("ga4_device"):
                print(gdv.log_line(gdv.refresh_all(
                    cfg, data_dir, apps, now, clock or time.monotonic,
                    budget=s.get("ga4_device_budget_sec") or gdv.BUDGET_SEC,
                    staged_dir=(s.get("device_staged_dir") or None) if s.get("ga4_device_history") else None)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 device skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_cohort"):                             # 📈 Day-wise ROI (GA4_COHORT): every day 0 … 30 of each install
        try:                                            # day's ad revenue — its own reads and store, a failure costs
            from .fetch import ga4_cohort as gco        # that step only
            with _sc.stage("ga4_cohort"):
                print(gco.log_line(gco.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_cohort_budget_sec") or gco.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 cohort skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_cube"):                               # 🧊 the cohort cube (GA4_CUBE): revenue by activity day ×
        try:                                            # install day × country, past D30 for the ROI columns — its
            from .fetch import ga4_cube as gcu          # own reads, store and budget, a failure costs that step only
            with _sc.stage("ga4_cube"):
                print(gcu.log_line(gcu.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_cube_budget_sec") or gcu.BUDGET_SEC)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 cube skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_cecpm"):                              # ⚖️ Breakeven's returning eCPM (GA4_CECPM): each install day's
        try:                                            # users by country on their later days — after the cube, before
            from .fetch import ga4_cecpm as gce         # Screens; own reads, store and budget, a failure costs it only
            with _sc.stage("ga4_cecpm"):
                st_ce = gce.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                        budget=s.get("ga4_cecpm_budget_sec") or None)
                print(gce.log_line(st_ce), file=sys.stderr)
                if st_ce.get("error"):                  # its own bug: the health banner's line too
                    print("ga4 cohort ecpm skipped: %s" % st_ce["error"], file=sys.stderr)
                elif (st_ce.get("counts") or {}).get("stuck"):      # an app failing run after run: the banner too
                    print("ga4 cohort ecpm skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 cohort ecpm skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_retcc"):                              # 🌍 the Overview's Day N card and country filter (GA4_RETCC):
        try:                                            # users by country — before Screens; own store and budget, a
            from .fetch import ga4_retcc as grc         # failure costs that step only
            with _sc.stage("ga4_retcc"):
                st_rc = grc.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                        budget=s.get("ga4_retcc_budget_sec") or None)
                print(grc.log_line(st_rc), file=sys.stderr)
                if st_rc.get("error"):                  # its own bug: the health banner's line too
                    print("ga4 users by country skipped: %s" % st_rc["error"], file=sys.stderr)
                elif (st_rc.get("counts") or {}).get("stuck"):      # an app failing run after run: the banner too
                    print("ga4 users by country skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 users by country skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_screens"):                            # 🖼️ Screens (GA4_SCREENS): views and ad impressions per screen
        try:                                            # class per day, every layer — AFTER every live GA4 step (it
            from .fetch import ga4_screens as gsn       # takes only what they leave: stricter quota floors); own store,
            with _sc.stage("ga4_screens"):              # a failure costs that step only
                print(gsn.log_line(gsn.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                                   budget=s.get("ga4_screens_budget_sec") or gsn.BUDGET_SEC,
                                                   staged_dir=s.get("screens_staged_dir") or None)),
                      file=sys.stderr)
        except Exception as e:
            print("ga4 screens skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_nvrp"):                               # ⚖️ Breakeven's Google Ads users: their first-session eCPM by
        try:                                            # country (GA4_NVRP) — ga4_nvr's country read with the paid
            from .fetch import ga4_nvr_paid as gnp      # filter, AFTER Screens (every live GA4 step first: the paid
            with _sc.stage("ga4_nvr_paid"):             # backfill takes only what they leave); own store, a failure
                st_np = gnp.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,    # costs that step only
                                        budget=s.get("ga4_nvrp_budget_sec") or gnp.BUDGET_SEC)
                print(gnp.log_line(st_np), file=sys.stderr)
                if st_np.get("error"):                  # its own bug: the health banner's line too
                    print("ga4 nvr paid skipped: %s" % st_np["error"], file=sys.stderr)
                elif (st_np.get("counts") or {}).get("stuck"):      # an app failing run after run: the banner too
                    print("ga4 nvr paid skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 nvr paid skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_cohortp"):                            # ⚖️ … and their D0 … D30 cells (GA4_COHORTP): ga4_cohort's 2-D
        try:                                            # read with the paid filter — their All row's source —, a light
            from .fetch import ga4_cohort_paid as gcop  # read: before the paid cube (its long walk never leaves this
            with _sc.stage("ga4_cohort_paid"):          # one a property under the floors); own store and budget, a
                st_op = gcop.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,   # failure costs it only
                                         budget=s.get("ga4_cohortp_budget_sec") or gcop.BUDGET_SEC)
                print(gcop.log_line(st_op), file=sys.stderr)
                if st_op.get("error"):                  # its own bug: the health banner's line too
                    print("ga4 cohort paid skipped: %s" % st_op["error"], file=sys.stderr)
                elif (st_op.get("counts") or {}).get("stuck"):      # an app failing run after run: the banner too
                    print("ga4 cohort paid skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 cohort paid skipped: %s" % type(e).__name__, file=sys.stderr)
    if s.get("ga4_cubep"):                              # ⚖️ … and their cohort cube (GA4_CUBEP): the cube's reads with
        try:                                            # the paid filter, after the light reads above; own store and
            from .fetch import ga4_cube_paid as gcp     # budget, a failure costs that step only
            with _sc.stage("ga4_cube_paid"):
                st_cp = gcp.refresh_all(cfg, data_dir, apps, now, clock or time.monotonic,
                                        budget=s.get("ga4_cubep_budget_sec") or gcp.BUDGET_SEC)
                print(gcp.log_line(st_cp), file=sys.stderr)
                if st_cp.get("error"):                  # its own bug: the health banner's line too
                    print("ga4 cube paid skipped: %s" % st_cp["error"], file=sys.stderr)
                elif (st_cp.get("counts") or {}).get("stuck"):      # an app failing run after run: the banner too
                    print("ga4 cube paid skipped: StuckAppError", file=sys.stderr)
        except Exception as e:
            print("ga4 cube paid skipped: %s" % type(e).__name__, file=sys.stderr)
    state = gu.load_state(data_dir)
    os.makedirs(out_dir, exist_ok=True)
    details, rows, no_ga4, files = [], [], [], [ASSET]
    market = None
    act_on = bool(s.get("ga4_active", True))       # the Active users tab rides this loop (its own state and files)
    if act_on:                                      # — imported only here: an Active failure (even at import) costs
        try:                                        # the Active tab only, never the Uninstall step
            from . import active_build as ab
            act_st, act_rows, act_cfg = ab.load_state(data_dir), [], ab.cfg_from(s, cfg)
            with _sc.stage("active_prepass"):
                market = ab.market_prepass(revenue, [a for a in apps if not a.get("same_as")
                                                     and os.path.exists(gu.store_path(data_dir, a["app_id"]))],
                                           app_revenue)
        except Exception as e:
            act_on = False
            print("ga4 active skipped: %s" % type(e).__name__, file=sys.stderr)
    val_on = bool(s.get("ga4_value", False))       # the Install value tab rides this loop too (its own state and
    if val_on:                                      # files) — imported only here: a failure (even at import) costs
        try:                                        # that tab only, never the Uninstall or Active step
            from . import value_build as vb
            val_cfg = vb.cfg_from(s)
            val_st, val_rows = vb.load_state(data_dir), []
            with _sc.stage("value_prepass"):
                val_pre = vb.prepass(data_dir, apps, revenue, dashboard, val_cfg, val_st)
            if val_pre is None:
                raise RuntimeError("prepass")
            val_mkt = market                        # the weeks most apps' ad rate moved together (Active's prepass;
            if not act_on:                          # with Active off, the same read here — failure-isolated)
                try:
                    from . import active_build as _ab
                    val_mkt = _ab.market_prepass(revenue, [a for a in apps if not a.get("same_as")
                                                           and os.path.exists(gu.store_path(data_dir, a["app_id"]))],
                                                 app_revenue)
                except Exception:
                    val_mkt = None
        except Exception as e:
            val_on = False
            print("ga4 value skipped: %s" % type(e).__name__, file=sys.stderr)
    roi_acc = None                                  # 📈 ROI (a section of Install value: its own files, never the
    try:                                            # tab's) — rides the value step; a failure costs only the ROI
        from . import roi_build as rb
        if val_on and rb.enabled(s):
            roi_acc = rb.start(cal=(revenue or {}).get("cal"), adsrc=(revenue or {}).get("adsrc"),
                               cube=bool(s.get("ga4_cube")),     # GA4_CUBE off: the file as without the cube
                               cmon=(revenue or {}).get("country_m"),   # AdMob by country × month (country filter)
                               cubep=bool(s.get("ga4_cubep") and s.get("be_paid")   # ⚖️ Google Ads users' pass:
                                          and s.get("be_tab", True)),   # scratch files for Breakeven — only while its
                               cohortp=bool(s.get("ga4_cohortp")))      # one reader runs (be_build.enabled: BE_TAB);
        else:                                                           # its All row from GA4_COHORTP's store when on
            rb.off(out_dir)
    except Exception as e:
        print("roi skipped: %s" % type(e).__name__, file=sys.stderr)
    late_sums = {"un": {}, "new": {}, "a1": {}, "fetches": 0}    # every app's late-data re-reads, pooled
    any_acc = None                                  # 📦 compare any date (impact_any_build: its own files, never an
    try:                                            # alert) — imported only here: a failure costs that feature only
        from . import impact_any_build as iab
        if iab.enabled(s):
            any_acc = iab.start(out_dir, s)
        else:
            iab.off(out_dir)
    except Exception as e:
        print("impact any skipped: %s" % type(e).__name__, file=sys.stderr)
    try:                                            # (a raise here unwinds the step: compare any date's queued
        for a in sorted(apps, key=lambda x: (x["app_name"].casefold(), x["app_id"])):
            aid, path = a["app_id"], gu.store_path(data_dir, a["app_id"])
            with _sc.stage("uninstall_store_load"):  # (the per-app steps below: one row each, summed over the apps)
                store = gu.load_store(path) if os.path.exists(path) and not a.get("same_as") else None
            if not store or not store.get("history_start") or not store.get("window_end"):
                r = _reason(a, status, state)
                no_ga4.append({"app_id": aid, "app": a["app_name"], "package": a.get("package"), "reason": r,
                               "text": NO_GA4_TEXT[r] % ((a["same_as"],) * 2 if r == "same_package" else ())})
                continue
            key = gu.file_key(aid)
            st = state["fetch"].setdefault(aid, {})
            st["meta"] = gu.store_meta(store)               # planning always follows the store actually on disk
            stale = gu._hours_since(store.get("fetched_at"), now) > eng.STALE_HOURS
            with _sc.stage("uninstall_eval"):
                store = eng.fill_days(store)                # near-complete days filled (≈) — the detail and the cohort
                                                            # file read the same cells; the store on disk stays raw
                # an unchecked store format (v1: its clean re-pull still pending — quota, a failure) is shown and
                # flagged, but whatever it opens is seeded, never sent: no alert from unchecked data ever goes out. A v2
                # store waiting for its repair is checked data: evaluated as ever (its incomplete days still left out)
                outdated = gu._store_v(store) < gu.CHECKED_V
                rev = app_revenue(revenue, a, apps, store.get("package"), cover=act_on)
                detail, row = eng.evaluate_app(store, aid, a["app_name"], state, now_iso, stale=stale, key=key,
                                               package=a.get("package") or store.get("package"), late=cfg["late_days"],
                                               outdated=outdated, revenue=rev, windows=cfg["impact_windows"])
            if act_on:                                      # Active users: the uninstall detail read, never changed; a
                snap = None                                 # failure costs only this app's Active row (its state kept)
                try:
                    snap = ab.snapshot(act_st, aid)
                    with _sc.stage("active_apps"):
                        act_rows.append(ab.app_step(store, a, detail, key, act_st, now_iso, rev, market, stale,
                                                    outdated, act_cfg, out_dir))
                except Exception:
                    try:
                        ab.restore_app(act_st, aid, snap)
                    except Exception:                       # its state can't be put back: this app starts over (seeded)
                        ab.drop_app(act_st, aid)
                    act_rows.append(ab.error_row(a, key))
            if val_on:                                      # Install value: after Active (an open Active return alert
                vsnap = None                                # tags the money-back ones); a failure costs only this app's
                try:                                        # value row (its value state kept)
                    vsnap = vb.snapshot(val_st, aid)
                    aal = (act_rows[-1].get("_alerts") if act_on and act_rows and act_rows[-1].get("app_id") == aid
                           else None)
                    with _sc.stage("value_apps"):
                        val_rows.append(vb.app_step(store, a, detail, key, val_st, now_iso, rev, val_pre, val_cfg,
                                                    out_dir, act_alerts=aal, market=val_mkt))
                except Exception:
                    try:
                        vb.restore_app(val_st, aid, vsnap)
                    except Exception:
                        vb.drop_app(val_st, aid)
                    val_rows.append(vb.error_row(a, key))
                if roi_acc is not None:                     # (never raises: a failure costs only this app's ROI file)
                    with _sc.stage("roi_apps"):
                        rb.app_step(roi_acc, store, a, key, rev, val_pre, val_cfg, out_dir, data_dir, now,
                                    ids=pkg_ids(a, apps, store.get("package")))
            if any_acc is not None:                         # (never raises: a failure costs only this app's file)
                with _sc.stage("impact_any"):
                    iab.app_step(any_acc, out_dir, store, a, key, path, rev, cfg["late_days"])
            with _sc.stage("cohort_files"):
                eng.revision_sums(store, late_sums)
                name = COHORT_PREFIX + key + ".json.gz"
                sig = _sig(path)
                if st.get("c_sig") != sig or not os.path.exists(os.path.join(out_dir, name)):
                    write_json_gz_stable(os.path.join(out_dir, name), eng.cohort_file(store))
                    st["c_sig"] = sig
            files.append(name)
            details.append(detail)
            rows.append(row)
            store = None                                    # one big store in memory at a time
        gu.save_state(data_dir, state)
    except BaseException as e:                      # apps settled first — the files the in-process build had
        if any_acc is not None:                     # written by then — and its pool shut down)
            iab.drain(any_acc, wait=isinstance(e, Exception))
        raise
    if any_acc is not None:                         # (its files: build_static's headers, by pattern — the list
        with _sc.stage("impact_any_finish"):        # returned here stays the tab's own)
            iab.finish(any_acc, out_dir)

    alerts = eng.sort_alerts([al for d in details for al in d["alerts"]])
    sel = {a["app_id"] for a in apps}
    sc = (status or {}).get("counts") or {}
    counts = {"selected": len(apps),
              "with_ga4": len(details) + sum(1 for n in no_ga4 if n["reason"] in ("not_fetched_yet", "fetch_failed")),
              "ready": sum(1 for r in rows if r["ready"]), "no_ga4": len(no_ga4),
              "failed": sum(1 for aid in sel if (state["fetch"].get(aid) or {}).get("fail")),
              "deferred": sc.get("deferred", 0), "stale": sum(1 for d in details if d["stale"])}
    asset = {"v": 1,
             "consts": {"lag_days": eng.LAG_DAYS, "band_days": eng.BAND_DAYS, "band_k": eng.BAND_K,
                        "recent_k": eng.RECENT_K, "prev_k": eng.PREV_K, "head_k": eng.HEAD_K, "z": eng.Z_MIN,
                        "min_pp": eng.MIN_PP, "min_rel": eng.MIN_REL, "min_recent_users": eng.MIN_RECENT_USERS,
                        "big_recent_users": eng.BIG_RECENT_USERS, "zoom_days": eng.ZOOM_DAYS,
                        "late_days": cfg["late_days"], "thin_min_days": eng.THIN_MIN_DAYS,
                        "thin_min_users": eng.THIN_MIN_USERS, "surv_recent_days": eng.SURV_RECENT_DAYS,
                        "verdict_k": eng.VERDICT_K, "tri_avg_weeks": eng.TRI_AVG_WEEKS,
                        "alert_recent_days": eng.ALERT_RECENT_DAYS, "year_clear_days": eng.YEAR_CLEAR_DAYS,
                        "impute_min_coverage": eng.IMPUTE_MIN_COVERAGE, "est_mark_pp": eng.EST_MARK_PP,
                        "impact": dict(imp.CONSTS)},
             "lateness": eng.lateness(late_sums), "apps": details, "no_ga4": no_ga4}
    with _sc.stage("uninstall_asset"):
        write_json_gz_stable(os.path.join(out_dir, ASSET), asset)
        asset_v = hashlib.sha1(json.dumps(asset, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                               .encode("utf-8")).hexdigest()[:12]
    keep = set(files)
    for f in os.listdir(out_dir):                       # an app no longer shown takes its cohort file with it
        if f.startswith(COHORT_PREFIX) and f.endswith(".json.gz") and f not in keep:
            try:
                os.remove(os.path.join(out_dir, f))
            except OSError:
                pass
    till = sorted(d["data_till"] for d in details)
    ac = {"warning": 0, "watch": 0, "good": 0}
    for al in alerts:
        ac[al["severity"]] = ac.get(al["severity"], 0) + 1
    ic = dict.fromkeys(("halt", "hold", "continue", "win", "pending"), 0)    # the All-apps "Recent updates" chips
    for r in rows:
        for u in r["updates"]:
            ic[u["level"] or "pending"] += 1
    dashboard["uninstall"] = {"v": 1, "status": _status(details, counts, no_ga4, status, state), "asset": ASSET,
                              "asset_v": asset_v, "data_till_min": till[0] if till else None,
                              "data_till_max": till[-1] if till else None, "counts": counts, "apps": rows,
                              "alerts": alerts, "alert_counts": ac, "impact_counts": ic}
    ia = [al for al in alerts if al["family"] == "impact"]
    il = [al for al in alerts if al["family"] == "impact_late"]      # the late effects (30-day window), apart
    # the 14 / 30 / 60-day windows that crashed this run (failure-isolated: counted, never silent; only when any)
    wf = sum(int((((d.get("impact") or {}).get("flags") or {}).get("windows_failed")) or 0) for d in details)
    early = sum(1 for r in rows for u in r["updates"] if u["early"])
    print("ga4 uninstall: apps %d, with GA4 %d, fetched %d (full %d, repair %d), fresh %d, failed %d, deferred %d, "
          "open alerts %d (new %d), impact updates %d (halt %d, hold %d, win %d, early %d), impact alerts %d (new %d)%s"
          % (counts["selected"], counts["with_ga4"], sc.get("fetched", 0), sc.get("full", 0), sc.get("repair", 0),
             sc.get("fresh", 0), counts["failed"], counts["deferred"], len(alerts),
             sum(1 for al in alerts if al["notify"]), sum(ic.values()), ic["halt"], ic["hold"], ic["win"], early,
             len(ia), sum(1 for al in ia if al["notify"]),
             ", impact_late alerts %d (new %d)" % (len(il), sum(1 for al in il if al["notify"]))
             + (", windows failed %d" % wf if wf else "") if cfg["impact_windows"] else ""),
          file=sys.stderr)
    if aud_line:                                        # the Audience step's ONE counts line (only when it is on)
        print(aud_line, file=sys.stderr)
    if cfg.get("iday"):                                 # the install-day fetch's ONE counts line (only when it ran)
        try:
            il = gu.iday_log_line(status)
            if il:
                print(il, file=sys.stderr)
            if cfg.get("iday_ext"):                     # … and its extension's ONE counts line
                from .fetch import ga4_iday_ext
                xl = ga4_iday_ext.iday_x_log_line(status)
                if xl:
                    print(xl, file=sys.stderr)
        except Exception:
            pass
    if act_on:                                          # dashboard["active"] last (its log line: build_static's)
        with _sc.stage("active_finish"):
            ab.finish(dashboard, out_dir, act_rows, market, act_st, data_dir, no_ga4, act_cfg,
                      dashboard["uninstall"]["status"])
    if val_on:                                          # dashboard["value"] after that (its log line: build_static's)
        with _sc.stage("value_finish"):
            vb.finish(dashboard, out_dir, val_rows, val_pre, val_st, data_dir, no_ga4, val_cfg,
                      dashboard["uninstall"]["status"])
    if roi_acc is not None:                             # dashboard["roi"] (its log line: build_static's)
        try:
            with _sc.stage("roi_finish"):
                rb.finish(roi_acc, dashboard, out_dir)
        except Exception as e:
            print("roi skipped: %s" % type(e).__name__, file=sys.stderr)
    if attrib.FAILS:                                    # a split that could not be worked out (never a verdict): counted
        print("split failed: %d" % attrib.FAILS, file=sys.stderr)          # — counts only, and only when any
    return files


def mark_notified(data_dir, summary, dry, now=None, ids=None):
    """After send_alerts: the uninstall alerts that were due and went out (`ids` = build_static.
    uninstall_delivered; None = all of them) are now sent — or, in a dry run, counted as sent — and never
    sent again for the same episode. One whose send failed stays due for the next run."""
    due = {a["id"] for a in (summary or {}).get("alerts") or [] if a.get("notify")}
    ids = due if ids is None else due & set(ids)
    if not ids:
        return 0
    now_iso = gu._now_iso(now or datetime.now(timezone.utc))
    state = gu.load_state(data_dir)
    n = 0
    for ep in state["episodes"].values():
        if ep.get("id") in ids and ep.get("notified_at") is None:
            ep["notified_at"], ep["notified_dry"] = now_iso, bool(dry)
            n += 1
    gu.save_state(data_dir, state)
    return n
