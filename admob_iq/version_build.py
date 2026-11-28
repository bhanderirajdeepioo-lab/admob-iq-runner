"""🔢 App-version-wise AdMob data — the page files (the fetch and its private store: fetch/admob_version.py). Per app the
dashboard lists (a hidden app never gets one):

  site/ver_<key>_<YYYY-MM>.json.gz   the store's month file, byte for byte (its format: fetch.admob_version), copied only
        when that month changed (its hash) or the copy is missing. What the page filters by version:
        (a) ad units · mediation — the "a" rows: requests, impressions, earnings per ad unit × source × day
        (b) Revenue & Ad units — the "b" rows: the ad unit's own requests, matched, impressions, clicks, earnings a day
        (c) Mediation — the "a" rows summed over the ad units: requests, matched, impressions, earnings per source × day
            (one source's requests on two ad units are two requests: they add up; only across sources they overlap)
  site/ver_<key>.json.gz   {"v": 1, "from", "to", "complete_from" (the app's account, admob_version.coverage),
        "months": [YYYY-MM, …], "h": {month: its file's hash}, "versions": [[version, first day, last day, requests], …]}
        — newest first: the latest first day, a tie the higher version (natural order); requests = B's (ad unit totals)
  dashboard["ver"] = {"v": 2, "from", "to", "complete_from" (over the configured accounts of those apps),
        "apps": {app name: {"idx": its index file, "months": [YYYY-MM, …]}}} — absent when the feature is off or no app
        has a stored day yet.

run() removes every other ver_ file (an app hidden or gone, a month emptied); off() all of them (VERSION_FETCH=false).
"""
import os
import re
import shutil

from .db import write_json_gz_stable
from .fetch import admob_version as av
from .fetch.ga4_uninstall import file_key

V = 1
FILE_RE = re.compile(r"^ver_[0-9a-f]{12}(?:_\d{4}-\d{2})?\.json\.gz$")
HEADER_PATHS = ["/ver_*"]                # ONE no-store splat rule however many apps × months


def _ours(out_dir):
    return [n for n in (os.listdir(out_dir) if os.path.isdir(out_dir) else ()) if FILE_RE.match(n)]


def paths(out_dir):
    """The _headers no-store paths while any of its files is on the site."""
    return list(HEADER_PATHS) if _ours(out_dir) else []


def off(out_dir):
    for n in _ours(out_dir):
        os.remove(os.path.join(out_dir, n))


def versions(app):
    """An app's state entry → [[version, first day, last day, requests], …] newest first."""
    agg = {}
    for me in app["m"].values():
        for v, (f, l, req) in me["ver"].items():
            e = agg.setdefault(v, [f, l, 0])
            e[0], e[1], e[2] = min(e[0], f), max(e[1], l), e[2] + req
    return [[v] + e for v, e in sorted(agg.items(), key=lambda kv: (kv[1][0], av.natural(kv[0])), reverse=True)]


def _hashes(path):
    try:
        return av.read_gz(path).get("h") or {}
    except Exception:                    # none yet, or damaged: every month is copied again
        return {}


def run(dashboard, data_dir, out_dir, today, accounts=(), hidden=()):
    """The page files and dashboard["ver"] from the store (module doc). No month file is decoded: a changed month is
    copied as bytes, the index is made from the state's summaries."""
    state = av.load_state(data_dir)
    os.makedirs(out_dir, exist_ok=True)
    cat = {c.get("app_id"): c.get("app_name") for c in dashboard.get("apps_catalog") or () if c.get("app_id")}
    keep, apps, accts = set(), {}, set()
    for app, e in sorted(state["apps"].items()):
        if app in hidden or not e.get("m") or (cat and app not in cat):
            continue
        fr, to, cf = av.coverage(state, [e.get("acct")], today)
        if to is None:
            continue
        key = file_key(app)
        idx = "ver_%s.json.gz" % key
        had = _hashes(os.path.join(out_dir, idx))
        for m, me in sorted(e["m"].items()):
            fn = "ver_%s_%s.json.gz" % (key, m)
            dst = os.path.join(out_dir, fn)
            if had.get(m) != me["h"] or not os.path.exists(dst):
                shutil.copyfile(av.month_path(data_dir, app, m), dst + ".tmp")
                os.replace(dst + ".tmp", dst)
            keep.add(fn)
        write_json_gz_stable(os.path.join(out_dir, idx), {
            "v": V, "from": fr, "to": to, "complete_from": cf, "months": sorted(e["m"]),
            "h": {m: me["h"] for m, me in e["m"].items()}, "versions": versions(e)})
        keep.add(idx)
        apps[cat.get(app) or e.get("name") or app] = {"idx": idx, "months": sorted(e["m"])}
        accts.add(e.get("acct"))
    for n in _ours(out_dir):
        if n not in keep:
            os.remove(os.path.join(out_dir, n))
    conf = {a.get("account_id") for a in accounts or ()}
    fr, to, cf = av.coverage(state, list((accts & conf) or accts), today)
    if apps and to:
        dashboard["ver"] = {"v": 2, "from": fr, "to": to, "complete_from": cf, "apps": apps}
    else:
        dashboard.pop("ver", None)
