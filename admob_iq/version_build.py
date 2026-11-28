"""🔢 App-version-wise AdMob data — the page files (the fetch and its private store: fetch/admob_version.py). Per app the
dashboard's catalog lists (a hidden app never gets one; no catalog: no app does, and the health line says so):

  site/ver_<key>_<YYYY-MM>.json.gz   the store's month file, byte for byte (its format: fetch.admob_version), copied only
        when that month changed (its hash) or the copy is missing, and only when its bytes match the state's hash (a
        missing or damaged store month leaves that app out of this build, with its health line). What the page filters
        by version:
        (a) ad units · mediation — the "a" rows: requests, impressions, earnings per ad unit × source × day
        (b) Revenue & Ad units — the "b" rows: the ad unit's own requests, matched, impressions, clicks, earnings a day
        (c) Mediation — the "a" rows summed over the ad units: requests, matched, impressions, earnings per source × day
            (one source's requests on two ad units are two requests: they add up; only across sources they overlap)
  site/ver_<key>.json.gz   {"v": 1, "from", "to", "complete_from" (the app's account, admob_version.coverage),
        "months": [YYYY-MM, …], "h": {month: its file's hash}, "versions": [[version, first day, last day, requests], …]}
        — newest first: the higher version (natural order; a name not starting with a digit after those, "" last — an
        old version first seen late never tops the list); requests = B's (ad unit totals)
  dashboard["ver"] = {"v": 2, "from", "to", "complete_from" (over the configured accounts of those apps),
        "apps": {app name: {"idx": its index file, "months": [YYYY-MM, …]}}} — absent when the feature is off or no app
        has a stored day yet.

run() removes every other ver_ file (a hidden app, a gone app, a month emptied, a .tmp a cut-short write left); off() all
of them (VERSION_FETCH=false).
"""
import gzip
import hashlib
import os
import re
import sys

from .db import write_json_gz_stable
from .fetch import admob_version as av
from .fetch.ga4_uninstall import file_key

V = 1
FILE_RE = re.compile(r"^ver_[0-9a-f]{12}(?:_\d{4}-\d{2})?\.json\.gz(?:\.tmp)?$")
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
    """An app's state entry → [[version, first day, last day, requests], …] newest first (module doc)."""
    agg = {}
    for me in app["m"].values():
        for v, (f, l, req) in me["ver"].items():
            e = agg.setdefault(v, [f, l, 0])
            e[0], e[1], e[2] = min(e[0], f), max(e[1], l), e[2] + req
    return [[v] + e for v, e in sorted(agg.items(), key=lambda kv: (kv[0][:1].isdecimal(), av.natural(kv[0])),
                                      reverse=True)]


def _hashes(path):
    try:
        return av.read_gz(path).get("h") or {}
    except Exception:                    # none yet, or damaged: every month is copied again
        return {}


def _copy(src, dst, h):
    """The store's month file → dst (via dst.tmp), its bytes checked first against the state's hash (inflated, never
    parsed): a missing or damaged month raises."""
    with open(src, "rb") as f:
        raw = f.read()
    if hashlib.sha1(gzip.decompress(raw)).hexdigest()[:12] != h:
        raise ValueError("month file does not match its hash")
    with open(dst + ".tmp", "wb") as f:
        f.write(raw)
    os.replace(dst + ".tmp", dst)


def run(dashboard, data_dir, out_dir, today, accounts=(), hidden=()):
    """The page files and dashboard["ver"] from the store (module doc). No month file is parsed: a changed month is
    copied as bytes, the index is made from the state's summaries. No catalog with apps stored: every file removed and
    LookupError raised (the step's health line); one app's failure leaves out that app and prints the line itself."""
    state = av.load_state(data_dir)
    os.makedirs(out_dir, exist_ok=True)
    cat = {c.get("app_id"): c.get("app_name") for c in dashboard.get("apps_catalog") or () if c.get("app_id")}
    if not cat and state["apps"]:                       # fail-closed: no app is known to be shown, the hidden apps included
        off(out_dir)
        raise LookupError("no apps catalog")
    keep, apps, accts, err = set(), {}, set(), None
    for app, e in sorted(state["apps"].items()):
        if not e.get("m") or app not in cat or app in hidden:
            continue
        fr, to, cf = av.coverage(state, [e.get("acct")], today)
        if to is None:
            continue
        key = file_key(app)
        idx = "ver_%s.json.gz" % key
        had = _hashes(os.path.join(out_dir, idx))
        names = [idx]
        try:
            for m, me in sorted(e["m"].items()):
                names.append("ver_%s_%s.json.gz" % (key, m))
                dst = os.path.join(out_dir, names[-1])
                if had.get(m) != me["h"] or not os.path.exists(dst):
                    _copy(av.month_path(data_dir, app, m), dst, me["h"])
            write_json_gz_stable(os.path.join(out_dir, idx), {
                "v": V, "from": fr, "to": to, "complete_from": cf, "months": sorted(e["m"]),
                "h": {m: me["h"] for m, me in e["m"].items()}, "versions": versions(e)})
        except Exception as ex:                         # this app left out (its files go below), the others shipped
            err = err or ex
            continue
        keep.update(names)
        apps[cat.get(app) or e.get("name") or app] = {"idx": idx, "months": sorted(e["m"])}
        accts.add(e.get("acct"))
    for n in _ours(out_dir):
        if n not in keep:
            os.remove(os.path.join(out_dir, n))
    if err is not None:
        print("version files skipped: %s" % type(err).__name__, file=sys.stderr)
    conf = {a.get("account_id") for a in accounts or ()}
    fr, to, cf = av.coverage(state, list((accts & conf) or accts), today)
    if apps and to:
        dashboard["ver"] = {"v": 2, "from": fr, "to": to, "complete_from": cf, "apps": apps}
    else:
        dashboard.pop("ver", None)
