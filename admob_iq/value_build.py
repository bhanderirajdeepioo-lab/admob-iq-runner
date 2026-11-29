"""GA4 "💸 Install value" tab — the build step, called from uninstall_build.run_uninstall right after the Active users
step (one store in memory at a time; SPEC_AB_FINAL §3.4).

  * load_state / save_state: this tab's PRIVATE state, data/ga4_uninstall/value_state.json = {v, eval, episodes,
    closed, portfolio_shape}. Its own file (gu.load_state keeps only its own keys: a key inside state.json would be
    dropped by every refresh_all / mark_notified — every build a "first evaluation").
  * prepass: what every app needs once per build — Google Ads spend + installs per Play package (the ROAS step's raw
    spend cache, INR base micros), the dated FX series, the per-app deduction rate when the dashboard has one, the
    Google Ads country cache when GADS_GEO is on. No AdMob country revenue is read (countries use the app's scale).
  * app_step: loads the app's install-day files (data/ga4_uninstall/iday/<key>.json.gz + .old.json.gz), evaluates
    (engine.value), writes value_<key>.json.gz (deterministic, only on change) → the summary row.
  * finish: at the very end of run_uninstall — the portfolio curve shape, the state, stale files, then
    dashboard["value"] LAST. Nothing at all happens (no key, no file, no state, no log line) while no app has an
    install-day file yet: the tab then reads "Not switched on yet". On any failure dashboard["value"] is removed and ONE
    line is printed: "ga4 value skipped: <ExcName>".
  * mark_notified_value: after send_alerts, like the Active tab's, over this tab's episodes.
  * update_fx_series: the ROAS step's best-effort dated USD rate series (one range call a day at most).
  * fx_month_table / fetch_fx_finance: the ONE $→₹ rate per month (dashboard["fx_month"]; manual > finance > sheet >
    auto) and the finance site's month rates it reads; _load_fx hands the table on as fx["month"] (engine.value._fx_fn
    takes it first, so every dated number uses it).

PRIVACY: nothing here prints except the error-type line; the counts line is build_static's (log_line).
"""

import bisect
import hashlib
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone

from . import ga4_final
from .db import write_json_gz_stable
from .engine import value as val
from .fetch import ga4_uninstall as gu

STATE = "value_state.json"
PREFIX = "value_"
FILE_RE = re.compile(r"^value_[0-9a-f]{12}\.json\.gz$")
SPEND_FILE = "roas_spend_cache.json"
SPEND_OK_FILE = "roas_spend_fetch.json"   # {"ok_till": day}: the last day a Google Ads spend fetch went through
FX_FILE = "fx_series.json"
GEO_FILE = "roas_geo_cache.json"
FX_EVERY_SEC = 20 * 3600                  # the FX range call: at most once a ~day
FX_HOSTS = ("https://api.frankfurter.dev/v1/%s..%s?from=%s&to=USD",
            "https://api.frankfurter.app/%s..%s?from=%s&to=USD")
# the European Central Bank's own reference rates — frankfurter's source, so the same numbers — when both frankfurter hosts
# fail (4 Nov 2026: api.frankfurter.dev answered 522 for hours and .app redirects to it; the build's fx step failed every
# run). EUR based: USD per 1 unit = the day's USD rate ÷ its rate. The 90-day file, the full one for an older gap.
FX_ECB = ("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml",
          "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml")
FX_GAP_DAYS = 7                           # the series starting later than its start by more than this: refilled from it
FX_MONTH_CFG = "fx_month.json"            # config/ (next to data/): {"v": 1, "sheet": {M: ₹ per $}, "manual": {M: ₹ per $}}
FX_FIN_FILE = "fx_finance.json"           # data/: the finance site's month rates, its last good read {"v": 1, "at", "r"}
FX_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
FX_RATE_MIN, FX_RATE_MAX = 50.0, 200.0    # ₹ per $: a rate outside it is a typo, never used
FX_CHECK = 0.05                           # a manual / finance / sheet rate MORE than this off its month's ECB mean: kept, flagged
FIN_ENV = ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "FIN_D1_ID")
FIN_URL = "https://api.cloudflare.com/client/v4/accounts/%s/d1/database/%s/query"
FIN_SQL = ("SELECT id, json_extract(json,'$.adRate') AS a, json_extract(json,'$.metaRate') AS m FROM docs "
           "WHERE col = ? AND json_valid(json)")   # the 2 rates only; one broken row must not fail the whole read
FIN_TIMEOUT = 10                          # seconds a call; one retry
GEO_DAYS = 120                           # country cost days kept for the engine (≥ the 12-week country window)
GEO_TOL_CELLS = 250                       # the geo cache's countries a store-week at most (≈ every country / territory)


def _default():
    return {"v": 1, "eval": {}, "episodes": {}, "closed": [], "portfolio_shape": {}}


def state_path(data_dir):
    return os.path.join(data_dir, gu.DIR, STATE)


def _ep_ok(e):
    return isinstance(e, dict) and isinstance(e.get("app_id"), str) and isinstance(e.get("family"), str) \
        and isinstance(e.get("last"), dict) and isinstance(e.get("dir"), str) and isinstance(e.get("id"), str) \
        and isinstance(e.get("opened"), str)


def load_state(data_dir):
    """The private value state; a default on a missing or broken file — never crashes. Malformed entries are dropped
    (the next save heals the file)."""
    st = _default()
    try:
        with open(state_path(data_dir), encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            for k, v in raw.items():
                if k in st and isinstance(v, type(st[k])):
                    st[k] = v
    except Exception:
        pass
    st["eval"] = {k: v for k, v in st["eval"].items() if isinstance(k, str) and isinstance(v, dict)}
    st["episodes"] = {k: v for k, v in st["episodes"].items() if isinstance(k, str) and _ep_ok(v)}
    st["closed"] = [e for e in st["closed"] if _ep_ok(e) and isinstance(e.get("closed"), str)]
    st["portfolio_shape"] = {k: v for k, v in st["portfolio_shape"].items()
                             if isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)}
    return st


def save_state(data_dir, st):
    """Sorted JSON, written only when it changed. → True when written."""
    path = state_path(data_dir)
    text = json.dumps(st, ensure_ascii=False, sort_keys=True, indent=1)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    return True


def cfg_from(s):
    """The settings the engine and this step read (by name; defaults = SPEC_AB_FINAL §3.4)."""
    s = s or {}
    h = s.get("value_payback_days", val.H_DEFAULT)
    try:
        h = int(h)
    except (TypeError, ValueError):
        h = val.H_DEFAULT
    return {"payback_days": h if h in val.H_ALLOWED else val.H_DEFAULT, "iap": bool(s.get("value_iap", False)),
            "cpi": s.get("value_cpi") or "blended", "deduct": bool(s.get("value_deduct", True)),
            "geo": bool(s.get("gads_geo", False)),
            # VALUE_CD: C (new users by app version) and D (long-term by install month) — off: none of it is computed,
            # written, counted or exported (SPEC_CD_GEO §S.1)
            "cd": bool(s.get("value_cd", False)),
            # {Google Ads store id: AdMob app name} — the Marketing ROAS step's own join map (build_static hands it
            # over); None: the prepass rebuilds it the same way (engine.roas.store_owner)
            "store_owner": s.get("roas_store_owner") if isinstance(s.get("roas_store_owner"), dict) else None,
            # the last day this build's own Google Ads fetch went through (None: read data/roas_spend_fetch.json)
            "spend_ok_till": s.get("roas_spend_ok_till") if isinstance(s.get("roas_spend_ok_till"), str) else None}


# ── the install-day files (written by fetch.ga4_uninstall.fetch_iday / save_iday) ─────────────────

def iday_paths(data_dir, app_id):
    """(hot, old): the fetch module's own layout (gu.iday_path) — one definition, never a copy."""
    return gu.iday_path(data_dir, app_id), gu.iday_path(data_dir, app_id, old=True)


def has_iday(data_dir, app_id):
    return os.path.exists(gu.iday_path(data_dir, app_id))


def load_iday(data_dir, app_id):
    """The app's install-day data exactly as the fetch reads it back (gu.load_iday: the hot file with its frozen .old
    part merged in) → dict, or None (none yet / unreadable / an .old part of another stream or format — the fetch then
    starts that app over, so this tab never evaluates half a history). It also holds IDAY_EXT's keys c2, cp, au, d2,
    rm, xs from their own files (fetch.ga4_iday_ext.load_ext): {} each for a file written before them or without
    them — every legacy key is exactly what the iday files hold, with or without the extension."""
    got = gu.load_iday(data_dir, app_id)
    return got if isinstance(got, dict) else None


# ── the prepass: spend, FX, deductions, the country cost cache ─────────────────────────────────

def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _load_spend(data_dir, ok_till=None):
    """The spend cache → {ccy, daily, installs, first, till}. till = the last day a Google Ads fetch went through
    (data/roas_spend_fetch.json, written by the ROAS step on a good fetch — or `ok_till` handed over by this build's
    own ROAS step), never simply the newest day with spend: the cache is kept as it was when a fetch fails, and a day
    after the last good fetch is "not in yet", never $0. Without that record (a first build), the newest day with spend."""
    raw = _load_json(os.path.join(data_dir, SPEND_FILE))
    if not isinstance(raw, dict) or raw.get("error") or not isinstance(raw.get("daily"), dict):
        return None
    dates = [d for dd in raw["daily"].values() for d in (dd or {})]
    ok = ok_till
    if not ok:
        rec = _load_json(os.path.join(data_dir, SPEND_OK_FILE))
        ok = rec.get("ok_till") if isinstance(rec, dict) and isinstance(rec.get("ok_till"), str) else None
    till = ok or (max(dates) if dates else None)
    # held: {store: its own last whole day} — a store of an account the reads could not ask (merge_spend held_till)
    held = raw.get("held_till") if isinstance(raw.get("held_till"), dict) else {}
    return {"ccy": raw.get("currency_src") or "INR", "daily": raw["daily"], "installs": raw.get("installs") or {},
            "first": min(dates) if dates else None, "till": till, "till_src": "fetch" if ok else "max",
            "held": {k: v for k, v in held.items() if isinstance(v, str) and v}}


def record_spend_fetch(data_dir, today):
    """The ROAS step, after a Google Ads spend fetch that went through: the last whole day it covers (today − 1) →
    data/roas_spend_fetch.json (written only on change). → that day (iso)."""
    day = today if isinstance(today, date) else date.fromisoformat(str(today)[:10])
    ok = (day - timedelta(days=1)).isoformat()
    path = os.path.join(data_dir, SPEND_OK_FILE)
    if (_load_json(path) or {}).get("ok_till") == ok:
        return ok
    os.makedirs(data_dir, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"ok_till": ok}, f, sort_keys=True)
    os.replace(path + ".tmp", path)
    return ok


def _load_aliases(data_dir):
    raw = _load_json(os.path.join(os.path.dirname(data_dir) or ".", "config", "roas_app_aliases.json"))
    return {str(k).strip(): v for k, v in raw.items() if k and v} if isinstance(raw, dict) else {}


def _store_owner(data_dir, dashboard, aliases):
    """The ROAS join's store id → app name map, rebuilt from the same inputs (the cached app → store id list, the app
    catalog with its revenue, the aliases) when the ROAS step did not hand its own over."""
    from .engine.roas import store_owner
    raw = _load_json(os.path.join(data_dir, "app_store_ids.json")) or {}
    by_id = raw.get("by_id") if isinstance(raw, dict) else None
    return store_owner(by_id if isinstance(by_id, dict) else {}, (dashboard or {}).get("apps_catalog") or [], aliases)


def _load_fx(data_dir, dashboard, ccy):
    """{mode, now, series, month}: the dated series (data/fx_series.json) when there is one, else the build's one
    current rate (flag fx_one: "purane hafte aaj ke rate pe"); month = this build's one rate per month
    (dashboard["fx_month"]["r"], INR spend only) as USD per ₹ — engine.value._fx_fn takes it before the series."""
    now = None
    try:
        ui = (dashboard or {}).get("usd_inr")
        if ui and ccy == "INR":
            now = 1.0 / float(ui)
    except (TypeError, ValueError, ZeroDivisionError):
        now = None
    if now is None:
        c = _load_json(os.path.join(data_dir, "fx_cache.json")) or {}
        try:
            now = float(c.get(ccy)) if c.get(ccy) else None
        except (TypeError, ValueError):
            now = None
    raw = _load_json(os.path.join(data_dir, FX_FILE)) or {}
    ser = raw.get(ccy) if isinstance(raw, dict) else None
    ser = {k: float(v) for k, v in (ser or {}).items() if isinstance(k, str) and isinstance(v, (int, float)) and v}
    tab = (dashboard or {}).get("fx_month")
    r = tab.get("r") if isinstance(tab, dict) and ccy == "INR" else None
    month = {m: 1.0 / v for m, v in (r or {}).items()}       # fx_month_table's rates: valid by construction (50…200)
    return {"mode": "dated" if ser or month else "one", "now": now, "series": ser, "month": month}


def _ded_rates(dashboard):
    """A per-app deduction rate over the last 90 days, looked up by name (dashboard["deductions"]["by_app"] {app id or
    name: {rate_90d | rate}}). The deductions block today is per placement, not per app → {} (gross, with the note)."""
    d = (dashboard or {}).get("deductions") or {}
    by = d.get("by_app") if isinstance(d, dict) else None
    out = {}
    if isinstance(by, dict):
        for k, v in by.items():
            try:
                r = float((v or {}).get("rate_90d", (v or {}).get("rate")))
            except (TypeError, ValueError, AttributeError):
                continue
            if 0 <= r < 1:
                out[k] = {"rate": r, "src": "deductions"}
    return out


def _load_geo(data_dir):
    """The Google Ads country cache (fetch.gads_geo: data/roas_geo_cache.json.gz + its .old part, merged; week grain)
    or None (none yet / another version)."""
    from .fetch import gads_geo
    return gads_geo.load_geo(data_dir)


def prepass(data_dir, apps, revenue, dashboard, cfg, st):
    """Once per build → the shared inputs, or None on any failure (the tab is then skipped this build)."""
    try:
        spend = _load_spend(data_dir, cfg.get("spend_ok_till"))
        aliases = _load_aliases(data_dir)
        owner = cfg.get("store_owner")
        if owner is None and spend:
            owner = _store_owner(data_dir, dashboard, aliases)
        return {"data_dir": data_dir, "spend": spend, "aliases": aliases, "owner": owner or {},
                "siblings": {x["same_pkg"]: [y["app_name"] for y in apps or [] if y.get("same_pkg") == x["same_pkg"]]
                             for x in apps or [] if x.get("same_pkg")},
                "fx": _load_fx(data_dir, dashboard, (spend or {}).get("ccy") or "INR"),
                "ded": _ded_rates(dashboard) if cfg.get("deduct", True) else {},
                "geo": _load_geo(data_dir) if cfg.get("geo") else None,
                "portfolio_shape": dict(st.get("portfolio_shape") or {})}
    except Exception:
        return None


def app_sids(pre, a, store, have):
    """The Google Ads store ids (of those in `have`) whose spend is this app's — the ROAS tab's map (see app_spend)."""
    owner = (pre or {}).get("owner") or {}
    pkg = a.get("package") or (store or {}).get("package")
    names = {str(a.get("app_name") or "")} | set(((pre or {}).get("siblings") or {}).get(pkg) or [])
    sids = {sid for sid in have if owner.get(sid) in names}
    return sids | {p for p in (a.get("package"), (store or {}).get("package")) if p and p in have and p not in owner}


def app_spend(pre, a, store):
    """The app's Google Ads spend + installs — exactly the store ids the Marketing ROAS tab gives this app (its
    store id → app name map: the app's own listing, or an alias naming it) and those of a second AdMob app on the same
    Play package (one GA4 stream), plus the app's own Play package when the ROAS tab could not place it at all
    ("unmatched"). A store id the ROAS tab gives ANOTHER app is never taken. None without a spend cache (unknown)."""
    sp = (pre or {}).get("spend")
    if not sp:
        return None
    sids = app_sids(pre, a, store, sp["daily"])
    daily, inst = {}, {}
    for sid in sorted(sids):
        for d, v in (sp["daily"].get(sid) or {}).items():
            daily[d] = daily.get(d, 0) + (v or 0)
        for d, v in (sp["installs"].get(sid) or {}).items():
            inst[d] = inst.get(d, 0) + (v or 0)
    # a store of an account the last reads could not ask stops the app at its own last whole day (merge_spend)
    tills = [x for x in [sp["till"]] + [(sp.get("held") or {}).get(sid) for sid in sids] if x]
    return {"ccy": sp["ccy"], "daily": daily, "installs": inst, "first": sp["first"], "till": min(tills) if tills else None,
            "sids": len(sids)}


def _app_geo(pre, a, store, fx, till, spend=None):
    """Country cost from the Google Ads country cache (GADS_GEO only). The week cache (fetch.gads_geo, `weeks`) → the
    engine's week envelope (_app_geo_weeks). The older day-grain shape (`daily`) → cost per DAY (USD) of the GEO_DAYS
    days to `till`: {cc: {"daily": {day: [cost_usd, downloads]}}} — the engine sums exactly the days of the install
    weeks it divides by (never a 28-day cost over a 12-week install window)."""
    geo = (pre or {}).get("geo")
    if not geo or not till:
        return None
    if isinstance(geo.get("weeks"), dict):
        return _app_geo_weeks(pre, a, store, fx, till, spend)
    rows = {}
    for p in sorted(app_sids(pre, a, store, geo.get("daily") or {})):
        for d, by in ((geo.get("daily") or {}).get(p) or {}).items():
            rows.setdefault(d, {})
            for cc, v in (by or {}).items():
                c = rows[d].setdefault(cc, [0, 0])
                c[0] += v[0] or 0
                c[1] += v[1] or 0
    if not rows:
        return None
    t = date.fromisoformat(till)
    f, _ = val._fx_fn(fx, (pre.get("spend") or {}).get("ccy") or "INR")
    out = {}
    for d, by in rows.items():
        dd = date.fromisoformat(d)
        if not (t - timedelta(days=GEO_DAYS - 1) <= dd <= t):
            continue
        r = f(dd)
        if r is None:
            continue
        for cc, (cost, dl) in by.items():
            e = out.setdefault(cc, {"daily": {}})
            e["daily"][d] = [cost / 1e6 * r, float(dl)]
    return out or None


def _app_geo_weeks(pre, a, store, fx, till, spend=None):
    """The week envelope (SPEC_CD_GEO §G.8) for every Monday W of [Monday(till − GEO_DAYS), Monday(till)], or None
    when the app has no spend object (`spend` = app_spend(...), made here when not handed over):
      {"v": 2, "ccy", "first", "till" (the geo cache's), "stores": the app's spend store ids, "in_cache": those of
       them with any week in the geo cache,
       "weeks": {W: {"whole", "cov", "spend", "geo", "rate", "dl_ok", "by": {cc: [usd, dl | null]}}}}
    Only the app's own spend store ids (app_sids over the spend cache — the set app_spend uses) are read. rate = the
    week's spend-weighted USD rate (Σ spend·f(d) ÷ Σ spend; the mean of f over the 7 days without spend; None when f
    has no rate → not whole), so Σ countries in USD = cov × the week's USD spend exactly. cov = Σ country cost ÷ Σ
    campaign cost (base micros): 1.0 when both are 0; None when there is country cost without spend, or when a store of
    the app has spend in W but no committed week in the cache. whole = W ≥ max(geo.first, spend.first) and
    W + 6 ≤ min(geo.till, spend.till)."""
    from .fetch.gads_geo import GEO_MICROS_Q                # the cache's cell rounding (1/100 of the currency)
    geo, sp = pre["geo"], pre.get("spend")
    if spend is None:
        spend = app_spend(pre, a, store)
    if not spend or not sp:
        return None
    gw = geo.get("weeks") or {}
    sids = sorted(app_sids(pre, a, store, sp["daily"]))
    ccy = sp.get("ccy") or "INR"
    f, _ = val._fx_fn(fx, ccy)
    t = date.fromisoformat(till)
    W = t - timedelta(days=GEO_DAYS)
    W -= timedelta(days=W.weekday())
    last = t - timedelta(days=t.weekday())
    firsts = [x for x in (geo.get("first"), spend.get("first")) if x]
    tills = [x for x in (geo.get("till"), spend.get("till")) if x]
    lo = max(firsts) if len(firsts) == 2 else None
    hi = min(tills) if len(tills) == 2 else None
    weeks = {}
    while W <= last:
        wk = W.isoformat()
        days = [(W + timedelta(days=i)).isoformat() for i in range(7)]
        per = {sid: sum(float((sp["daily"].get(sid) or {}).get(d) or 0) for d in days) for sid in sids}
        byday = [sum(float((sp["daily"].get(sid) or {}).get(d) or 0) for sid in sids) for d in days]
        fs = [f(W + timedelta(days=i)) for i in range(7)]
        tot = sum(byday)
        if any(r is None for r in fs):
            rate = None
        elif tot > 0:
            rate = sum(v * r for v, r in zip(byday, fs)) / tot
        else:
            rate = sum(fs) / 7.0
        g, by, dl_ok, missing, ncell = 0, {}, True, False, 0
        for sid in sids:
            cells = (gw.get(sid) or {}).get(wk)
            if cells is None:
                missing = missing or per[sid] > 0
                continue
            ncell += max(len(cells), GEO_TOL_CELLS) if (cells or per[sid] > 0) else 0
            for cc, (cost, dl) in sorted(cells.items()):
                g += cost or 0
                e = by.setdefault(cc, [0, 0.0])
                e[0] += cost or 0
                if dl is None or e[1] is None:
                    e[1] = None
                    dl_ok = False
                else:
                    e[1] += dl
        cov = None if missing or (tot == 0 and g > 0) else 1.0 if tot == 0 else g / tot
        usd = (lambda m: m * rate / 1e6) if rate is not None else (lambda m: None)
        # tol: what the cache's rounding alone can make the country total miss by (every cell of a committed store-week
        # keeps 1/100 of the currency — half a unit at most — and a country rounded to 0 is not stored at all: at most
        # GEO_TOL_CELLS countries a store); by[cc][2]: the cost in the billed currency (the ₹ view's own amount)
        weeks[wk] = {"whole": bool(rate is not None and lo and hi and wk >= lo and days[-1] <= hi), "cov": cov,
                     "spend": usd(tot), "geo": usd(g), "rate": rate, "dl_ok": dl_ok,
                     "tol": usd(ncell * GEO_MICROS_Q / 2),
                     "by": {cc: [usd(c), None if d is None else round(d, 2), c / 1e6]
                            for cc, (c, d) in sorted(by.items())}}
        W += timedelta(days=7)
    return {"v": 2, "ccy": ccy, "first": geo.get("first"), "till": geo.get("till"), "stores": len(sids),
            "in_cache": sum(1 for sid in sids if gw.get(sid)), "weeks": weeks}


# ── one app ─────────────────────────────────────────────────────────────────────────────────────

def _slice(st, aid):
    return {"eval": (st.get("eval") or {}).get(aid),
            "episodes": {k: e for k, e in (st.get("episodes") or {}).items() if e.get("app_id") == aid},
            "closed": [e for e in st.get("closed") or [] if e.get("app_id") == aid]}


def _put(st, aid, new):
    if new.get("eval") is None:
        st.setdefault("eval", {}).pop(aid, None)
    else:
        st.setdefault("eval", {})[aid] = new["eval"]
    st["episodes"] = dict({k: e for k, e in (st.get("episodes") or {}).items() if e.get("app_id") != aid},
                          **new["episodes"])
    st["closed"] = [e for e in st.get("closed") or [] if e.get("app_id") != aid] + list(new["closed"])


def snapshot(st, aid):
    return json.dumps(_slice(st, aid), sort_keys=True)


def restore_app(st, aid, snap):
    if snap is None:
        drop_app(st, aid)
        return
    _put(st, aid, json.loads(snap))


def drop_app(st, aid):
    """Forget one app's value state (its next evaluation is a first one: seeded, never a flood)."""
    _put(st, aid, {"eval": None, "episodes": {}, "closed": []})


def _sig(obj):
    return hashlib.sha1(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                        .encode("utf-8")).hexdigest()[:12]


def releases(udet):
    """The uninstall detail's releases, each with the Update impact block it belongs to (key: the "After vX" chip
    opens it), as the Active tab links them."""
    from .engine import impact as imp
    ups = ((udet or {}).get("impact") or {}).get("updates") or []
    out = []
    for r in (udet or {}).get("releases") or []:
        try:
            k = imp.rel_key(r)
            blk = next((u.get("key") for u in ups if k in (u.get("rel_keys") or [])), None)
        except Exception:
            blk = None
        out.append({"date": r.get("date"), "version": r.get("version"), "kind": r.get("kind"), "key": blk})
    return out


def release_impact(udet):
    """Each app version's Update impact verdict, for C's ver_ret (an alert the Update impact block already told the
    owner is shown, never sent again): {version: {"worse": [row keys], "better": [row keys], "key": block key}} from
    the uninstall detail's impact updates (newest first; a version's newest block wins). Any failure → {}."""
    out = {}
    try:
        for u in ((udet or {}).get("impact") or {}).get("updates") or []:
            vd = u.get("verdict") or {}
            for v in u.get("versions") or []:
                if v is None or str(v) in out:
                    continue
                out[str(v)] = {"worse": [str(k) for k in vd.get("worse") or []],
                               "better": [str(k) for k in vd.get("better") or []], "key": u.get("key")}
    except Exception:
        return {}
    return out


def app_step(store, a, udet, key, st, now_iso, rev, pre, cfg, out_dir, act_alerts=None, market=None):
    """One app: its install-day files → evaluate → value_<key>.json.gz → its summary row (alerts under "_alerts",
    its curve shape under "_shape": finish takes them off). An app without the files yet: a "wait" row, no file,
    its state untouched."""
    aid = a["app_id"]
    ida = load_iday(pre["data_dir"], aid)
    if ida is None:
        row = val._wait_row(aid, a["app_name"], key, None, None)
        row["_has"] = False
        return row
    spend = app_spend(pre, a, store)
    geo = _app_geo(pre, a, store, pre.get("fx"), ida.get("to"), spend=spend) if cfg.get("geo") else None
    ded = (pre.get("ded") or {}).get(aid) or (pre.get("ded") or {}).get(a["app_name"])
    kw = {"impact": release_impact(udet)} if cfg.get("cd") else {}
    detail, row, new = val.evaluate_app(store, ida, rev, spend, pre.get("fx"), releases(udet),
                                        _slice(st, aid), pre.get("portfolio_shape") or {}, cfg, now_iso,
                                        app_id=aid, app=a["app_name"], key=key, act_alerts=act_alerts, geo=geo,
                                        ded=ded, market=market, **kw)
    row["_has"] = True
    if detail is None:                                  # the file is there but holds no folded day yet
        row.setdefault("_alerts", [])
        return row
    detail["no_ads"] = spend is None or not spend.get("sids")
    try:                                                # the All-apps lists (SPEC_SIMPLIFY; shown only — a failure
        row["_info"] = val.compact_info(detail)         # costs them, never the app)
        row["_closed"] = val.recent_closed(row.get("_closed"), detail.get("settled_till"))
    except Exception:
        row["_info"], row["_closed"] = [], []
    name = PREFIX + key + ".json.gz"
    write_json_gz_stable(os.path.join(out_dir, name), detail)
    row.update(file=name, sig=_sig(detail))
    row["cty"]["gap_weeks"] = ((detail.get("countries") or {}).get("gap_weeks") or 0)
    row["organic"] = detail["no_ads"]
    if cfg.get("geo"):                                  # counts.geo's reason (taken off in finish)
        row["cty"]["geo_why"] = (detail.get("countries") or {}).get("geo_why")
    if cfg.get("cd"):                                   # counts.ver / counts.long (taken off in finish)
        row["_cd"] = {k: (detail.get(k) or {}).get("state") if isinstance(detail.get(k), dict) else None
                      for k in ("by_version", "long")}
    _put(st, aid, new)
    return row


def error_row(a, key):
    """The row of an app whose value step failed (its state as before): shown as an error card."""
    return {"app_id": a["app_id"], "app": a["app_name"], "key": key, "file": None, "sig": None, "status": "error",
            "settled_till": None, "iday": None, "pay": None, "rpi": None, "cpi": None, "cty": None,
            "alerts": {"warning": 0, "watch": 0, "good": 0},
            "summary": {"kind": "error", "text": "Is app ka Install value hisaab abhi nahi ban paya — agle run me phir try hoga"},
            "s": {"spend4": None, "spend4_src": None, "n4": None, "nw": None, "rev7_4": None, "spend7_4": None,
                  "n7_4": None, "rev30_4": None, "n30_4": None, "spend30_4": None},
            "_has": True}


# ── the end of the step ─────────────────────────────────────────────────────────────────────────

def consts(cfg):
    """The page's constants. With GADS_GEO and VALUE_CD off they are exactly as before (asset_v too): the geo gate's
    own only with GADS_GEO on; `cd` (and C / D's own table) only with VALUE_CD on; `iday_late` only off the rollback
    of GA4_FINAL_DAYS (admob_iq.ga4_final)."""
    out = dict(val.CONSTS)
    out.update(horizon=cfg["payback_days"], iap_in_payback=cfg["iap"], cpi_main=cfg["cpi"], deduct=cfg["deduct"],
               geo=cfg["geo"])
    if cfg.get("geo"):
        out.update(geo_cov_min=val.GEO_COV_MIN, geo_cov_max=val.GEO_COV_MAX, geo_cov_abs=val.GEO_COV_ABS,
                   geo_days=GEO_DAYS, geo_dl_min=val.GEO_DL_MIN, geo_paid_min=val.GEO_PAID_MIN,
                   geo_xx_noads=val.GEO_XX_NOADS, geo_back_rel=val.GEO_BACK_REL,
                   geocost_dedup_days=val.GEOCOST_DEDUP_DAYS)
        out["reopen_seed_days"] = dict(val.REOPEN_SEED_DAYS)            # geo_cost's 42 days (and the rest, as ever)
    if cfg.get("cd"):
        from .engine import value_cd
        out.update(value_cd.CONSTS)
        out["cd"] = True
    if not ga4_final.rollback():     # the install-day reads' lag (GA4_FINAL_DAYS) for the page's "~N din baad" words;
        out["iday_late"] = gu.IDAY_LATE   # at the rollback none: the page's fallback is the old lag, the file as before
    return out


def _clean_files(out_dir, keep):
    try:
        names = os.listdir(out_dir)
    except OSError:
        return
    for f in names:
        if FILE_RE.match(f) and f not in keep:
            try:
                os.remove(os.path.join(out_dir, f))
            except OSError:
                pass


def finish(dashboard, out_dir, rows, pre, st, data_dir, no_ga4, cfg, status=None):
    """The end of the step: the portfolio curve shape + state saved, stale files removed, then dashboard["value"] LAST.
    Never raises: a failure removes dashboard["value"] and prints the error type only. Without any install-day file
    yet nothing is written, set or printed. info / closed (SPEC_SIMPLIFY): every app's compact info rows (engine
    compact_info: ≤ 5 per app, ≤ 90 days) and its alerts closed in the last 7 days, so the All-apps lists never depend
    on the opened per-app files."""
    try:
        if not any(r.get("_has") for r in rows):
            _clean_files(out_dir, set())
            dashboard.pop("value", None)
            return
        alerts = val.sort_alerts([al for r in rows for al in (r.pop("_alerts", None) or [])])
        shapes = [r.pop("_shape", None) for r in rows]
        info = [x for r in rows for x in r.pop("_info", None) or []]            # rows keep their app order
        closed = val.act.sort_closed([a for r in rows for a in r.pop("_closed", None) or []])
        for r in rows:
            r.pop("_alerts", None)
            r.pop("_shape", None)
            r.pop("_has", None)
            r.pop("_info", None)
            r.pop("_closed", None)
        ps = val.portfolio_shape([s for s in shapes if s])
        st["portfolio_shape"] = ps or st.get("portfolio_shape") or {}
        save_state(data_dir, st)
        _clean_files(out_dir, {r["file"] for r in rows if r.get("file")})
        c = consts(cfg)
        ok = [r for r in rows if r["status"] == "ok"]
        cnt = {"apps": len(rows), "with_spend": sum(1 for r in ok if not r.get("organic")),
               "organic": sum(1 for r in ok if r.get("organic")),
               "iday": {"wait": sum(1 for r in rows if r["status"] == "wait"),
                        "filling": sum(1 for r in ok if (r.get("iday") or {}).get("state") == "filling"),
                        "whole": sum(1 for r in ok if (r.get("iday") or {}).get("state") == "whole")},
               "cty": {"sampled": sum(1 for r in ok if (r.get("cty") or {}).get("smp")),
                       "gap_weeks": sum(((r.get("cty") or {}).get("gap_weeks") or 0) for r in ok)},
               "geo": {"on": sum(1 for r in ok if (r.get("cty") or {}).get("geo")),
                       "off": sum(1 for r in ok if not (r.get("cty") or {}).get("geo"))},
               "errors": sum(1 for r in rows if r["status"] == "error")}
        if cfg.get("geo"):                              # why an app shows no country cost (GADS_GEO on only)
            why = [(r.get("cty") or {}).get("geo_why") for r in ok]
            for k in ("cov", "wait", "nostore", "noads"):
                cnt["geo"][k] = sum(1 for w in why if w == k)
        if cfg.get("cd"):                               # C / D states per app (VALUE_CD on only)
            cds = [r.get("_cd") or {} for r in ok]
            cnt["ver"] = {k: sum(1 for c in cds if c.get("by_version") == k)
                          for k in ("ok", "single", "low", "nodata", "nosplit", "error")}
            cnt["long"] = {k: sum(1 for c in cds if c.get("long") == k) for k in ("ok", "young", "low", "error")}
        for r in rows:
            r.pop("organic", None)
            r.pop("_cd", None)
            if isinstance(r.get("cty"), dict):
                r["cty"].pop("gap_weeks", None)
                r["cty"].pop("geo_why", None)
        ac = {"warning": 0, "watch": 0, "good": 0}
        for al in alerts:
            ac[al["severity"]] = ac.get(al["severity"], 0) + 1
        stl = sorted(r["settled_till"] for r in ok if r.get("settled_till"))
        if not rows:
            stt = "error"
        elif cnt["errors"] or status == "partial":
            stt = "partial"
        else:
            stt = "ok"
        asset_v = _sig({"sigs": sorted(r.get("sig") or "" for r in rows), "consts": c})
        dashboard["value"] = {"v": val.VALUE_V, "status": stt, "asset_v": asset_v, "horizon": cfg["payback_days"],
                              "spend_ccy": ((pre or {}).get("spend") or {}).get("ccy"),
                              "settled_till_min": stl[0] if stl else None, "settled_till_max": stl[-1] if stl else None,
                              "counts": cnt, "consts": c, "alerts": alerts, "alert_counts": ac,
                              "info": info, "closed": closed,
                              "no_ga4": [{"app_id": n["app_id"], "app": n["app"], "text": n["text"]}
                                         for n in no_ga4 or []],
                              "apps": rows}
    except Exception as e:
        dashboard.pop("value", None)
        print("ga4 value skipped: %s" % type(e).__name__, file=sys.stderr)


def mark_notified_value(data_dir, summary, dry, now=None, ids=None):
    """After send_alerts: the value alerts that were due and went out (`ids` = build_static.uninstall_delivered; None
    = all of them) are sent — or, in a dry run, counted as sent — and never sent again for the same episode."""
    due = {a["id"] for a in (summary or {}).get("alerts") or [] if a.get("notify")}
    ids = due if ids is None else due & set(ids)
    if not ids:
        return 0
    now_iso = gu._now_iso(now or datetime.now(timezone.utc))
    st = load_state(data_dir)
    n = 0
    for ep in st["episodes"].values():
        if ep.get("id") in ids and ep.get("notified_at") is None:
            ep["notified_at"], ep["notified_dry"] = now_iso, bool(dry)
            n += 1
    save_state(data_dir, st)
    return n


def log_line(summary):
    """The public build log's ONE value line — counts only (no names, ids, packages, money, countries or dates)."""
    c = summary["counts"]
    al = summary["alerts"]
    return ("ga4 value: apps %d, with ads %d, organic %d, install-day data %d (whole %d, filling %d, waiting %d), "
            "country sampled %d, country weeks not clean %d, country cost %s, open alerts %d (new %d), errors %d"
            % (c["apps"], c["with_spend"], c["organic"], c["iday"]["whole"] + c["iday"]["filling"], c["iday"]["whole"],
               c["iday"]["filling"], c["iday"]["wait"], c["cty"]["sampled"], c["cty"]["gap_weeks"],
               "on" if c["geo"]["on"] else "off", len(al), sum(1 for a in al if a.get("notify")), c["errors"]))


def files(dashboard):
    """The tab's lazy per-app files (for _headers: never served from a stale cache)."""
    return [r["file"] for r in (dashboard.get("value") or {}).get("apps", []) if r.get("file")]


# ── the dated FX series (build_static's ROAS step; best effort) ──────────────────────────────────

def _ecb_rates(get, ccy, first, today):
    """{day: USD per 1 ccy} first … today from the ECB's reference-rate XML (FX_ECB: the 90-day file, the full history for a
    gap older than ~85 days), rounded as frankfurter gives them (6 places). A day without both rates is left out."""
    import xml.etree.ElementTree as ET
    url = FX_ECB[0] if (today - first).days <= 85 else FX_ECB[1]
    root = ET.fromstring(get(url, timeout=30).content)
    out = {}
    for cube in root.iter():
        day = cube.attrib.get("time") if cube.tag.endswith("Cube") else None
        if not day or not (first.isoformat() <= day <= today.isoformat()):
            continue
        r = {c.attrib.get("currency"): float(c.attrib.get("rate")) for c in cube if c.attrib.get("currency")}
        usd, unit = r.get("USD"), (1.0 if ccy == "EUR" else r.get(ccy))
        if usd and unit:
            out[day] = round(usd / unit, 6)
    return out


def update_fx_series(data_dir, ccy, start, today, get=None, now=None):
    """Extend data/fx_series.json {ccy: {day: USD per unit}} from its last stored day (else `start`) to `today` with
    ONE frankfurter range call (both hosts down: the ECB's own feed, _ecb_rates), at most once every ~20 h. Weekends / holidays are simply absent (the engine takes the
    previous business day). A stored series starting more than FX_GAP_DAYS after `start` (the start moved earlier: the
    first AdMob day, for every month's own rate) is refilled from `start` by that same call. → the number of days
    added (0: nothing to do). Raises on a failed call (the caller prints the error type only)."""
    if not ccy or ccy == "USD" or not start:
        return 0
    path = os.path.join(data_dir, FX_FILE)
    raw = _load_json(path)
    raw = raw if isinstance(raw, dict) else {}
    ser = dict(raw.get(ccy) or {})
    t = now if now is not None else time.time()
    if ser and t - float(raw.get("_ts") or 0) < FX_EVERY_SEC:
        return 0
    s0 = date.fromisoformat(str(start)[:10])
    first = (date.fromisoformat(max(ser)) + timedelta(days=1)) if ser else s0
    if ser and (date.fromisoformat(min(ser)) - s0).days > FX_GAP_DAYS:
        first = s0
    today = today if isinstance(today, date) else date.fromisoformat(str(today)[:10])
    if first > today:
        return 0
    if get is None:
        import requests
        get = requests.get
    got, err = None, None
    for url in FX_HOSTS:
        try:
            r = get(url % (first.isoformat(), today.isoformat(), ccy), timeout=15)
            rates = (r.json() or {}).get("rates") or {}
            got = {d: float(v["USD"]) for d, v in rates.items() if isinstance(v, dict) and v.get("USD")}
            break
        except Exception as e:
            err = e
    if got is None:
        try:
            got = _ecb_rates(get, ccy, first, today)
        except Exception as e:
            err = e
    if got is None:
        raise err or RuntimeError("fx")
    n = sum(1 for d in got if d not in ser)
    ser.update(got)
    raw[ccy] = dict(sorted(ser.items()))
    raw["_ts"] = int(t)
    os.makedirs(data_dir, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(raw, f, sort_keys=True, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    return n


# ── one $→₹ rate per month (build_static: dashboard["fx_month"]; every dated number takes it through _load_fx) ─────

class FinanceEnvError(Exception):
    """The finance read's secrets (FIN_ENV) are not all set — the health line names this type, never a value."""


class FinanceHTTPError(Exception):
    """The finance D1 answered a status other than 200 (only the status is kept, never the answer)."""


class FinanceEmptyError(Exception):
    """The finance D1 answered 200 with no usable month rate: never written over the last good copy."""


def _fx_rate_ok(v):
    """A ₹-per-$ rate: a number (not a bool) in FX_RATE_MIN … FX_RATE_MAX (NaN and ±inf fail the range too)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and FX_RATE_MIN <= v <= FX_RATE_MAX


def _fx_rates(raw):
    """({month: ₹ per $} of a map's valid entries, sorted; how many entries were not valid). None: ({}, 0); anything
    else that is no map counts as one."""
    if raw is None:
        return {}, 0
    if not isinstance(raw, dict):
        return {}, 1
    ok = {m: float(v) for m, v in sorted(raw.items(), key=lambda x: str(x[0]))
          if isinstance(m, str) and FX_MONTH_RE.match(m) and _fx_rate_ok(v)}
    return ok, len(raw) - len(ok)


def _months(a, b):
    """Every month YYYY-MM from a to b, both included."""
    y, m, out = int(a[:4]), int(a[5:7]), []
    while "%04d-%02d" % (y, m) <= b:
        out.append("%04d-%02d" % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def fx_month_table(data_dir, first=None, today=None):
    """The ONE $→₹ rate of every month from the first data month (`first`, a day) to the report's current month
    (`today`; "prov": provisional) → (dashboard["fx_month"], invalid entries left out, odd months). A month's rate:
    manual > finance > sheet > auto — config/fx_month.json "manual" (Settings saves it through the Worker), the finance
    site's month rates (data/fx_finance.json: fetch_fx_finance), the same config file's "sheet" (a one-time copy kept
    in the private repo only), the mean ₹ per $ of the month's business days in data/fx_series.json (stored as USD per
    ₹: each day inverted, then averaged). A month none of them has (the current one before its first ECB day, an ECB
    gap) takes the nearest earlier month's rate, one before every covered month the first covered month's, as "auto".
    shortcut: a carried rate has no label of its own; give it one if the page must tell it apart.
    A rate counts in FX_RATE_MIN … FX_RATE_MAX, a month as YYYY-MM; anything else is left out and counted. "cfg": the
    config file's valid maps (Settings shows "Reset to source" from its manual one); "fin_at": when the finance rates were
    read. Odd months: the ones whose manual / finance / sheet rate in use is more than FX_CHECK off that month's ECB
    mean (kept as it is: the caller flags them)."""
    bad, cfg = 0, {}
    path = os.path.join(os.path.dirname(os.path.abspath(data_dir)), "config", FX_MONTH_CFG)
    if os.path.exists(path):
        cfg = _load_json(path)
        if not isinstance(cfg, dict):
            cfg, bad = {}, 1
        bad += sum(1 for k in cfg if k not in ("v", "sheet", "manual"))
    manual, b1 = _fx_rates(cfg.get("manual"))
    sheet, b2 = _fx_rates(cfg.get("sheet"))
    fraw = _load_json(os.path.join(data_dir, FX_FIN_FILE))
    fraw = fraw if isinstance(fraw, dict) else {}
    fin, b3 = _fx_rates(fraw.get("r"))
    ser = _load_json(os.path.join(data_dir, FX_FILE))
    days = {}
    for d, v in (((ser or {}).get("INR") if isinstance(ser, dict) else None) or {}).items():
        if isinstance(d, str) and isinstance(v, (int, float)) and v > 0:
            days.setdefault(d[:7], []).append(1.0 / v)
    auto, b4 = _fx_rates({m: round(sum(x) / len(x), 4) for m, x in days.items()})
    bad += b1 + b2 + b3 + b4
    prov = (today.isoformat() if isinstance(today, date) else str(today or ""))[:7]
    seen = sorted(set(manual) | set(fin) | set(sheet) | set(auto))
    lo = str(first or "")[:7] if FX_MONTH_RE.match(str(first or "")[:7]) else (seen[0] if seen else None)
    hi = prov if FX_MONTH_RE.match(prov) else (seen[-1] if seen else None)
    months = _months(lo, hi) if lo and hi and lo <= hi else []
    pick = {}
    for m in months:
        for src, tab in (("manual", manual), ("finance", fin), ("sheet", sheet), ("auto", auto)):
            if m in tab:
                pick[m] = (tab[m], src)
                break
    r, srcs = {}, {}
    if pick:
        prev = pick[min(pick)]
        for m in months:
            prev = pick.get(m) or (prev[0], "auto")
            r[m], srcs[m] = prev
    odd = sum(1 for m, (v, src) in pick.items() if src != "auto" and m in auto and abs(v - auto[m]) > FX_CHECK * auto[m])
    at = fraw.get("at")
    return {"v": 1, "r": r, "src": srcs, "prov": hi, "fin_at": at if fin and isinstance(at, str) else None,
            "cfg": {"sheet": sheet, "manual": manual}}, bad, odd


def fx_month_rate(tab):
    """dashboard["fx_month"] → fn(a day or month 'YYYY-MM…') → its month's ₹ per $ (the page's fxM: that month, else the
    nearest earlier one, before the table its first), or None without a table — the ₹ companions of amounts the page
    gets only as totals (their days / months known here, not there)."""
    r = (tab or {}).get("r") if isinstance(tab, dict) else None
    ks = sorted(m for m, v in (r or {}).items() if FX_MONTH_RE.match(str(m)) and _fx_rate_ok(v))
    if not ks:
        return None

    def rate(d):
        i = bisect.bisect_right(ks, str(d)[:7]) - 1
        return float(r[ks[max(i, 0)]])
    return rate


def fetch_fx_finance(data_dir, env=None, post=None, now=None):
    """The finance site's month rates → data/fx_finance.json {"v": 1, "at": the read's time, "r": {month: ₹ per $}}
    (on any failure the previous file stays as it was) → the number of invalid rates left out. Its D1 rows (the docs
    table, col 'months': id YYYY-MM, adRate, else metaRate — FIN_SQL reads only those two fields of each row's json)
    through Cloudflare's D1 REST API with FIN_ENV's secrets: FIN_TIMEOUT seconds a call, one retry. Raises on a missing
    secret, a failed call, an answer of another shape or one with no usable rate (FinanceEmptyError: a 200 never
    replaces the last good copy with nothing); the caller prints the type only. PRIVACY: prints nothing; an exception
    raised here never carries the token, the ids or the answer (requests' own may name the URL: only their type is
    ever printed)."""
    env = os.environ if env is None else env
    tok, acct, db = (str(env.get(k) or "").strip() for k in FIN_ENV)
    if not (tok and acct and db):
        raise FinanceEnvError()
    if post is None:
        import requests
        post = requests.post
    for attempt in (0, 1):
        try:
            res = post(FIN_URL % (acct, db), json={"sql": FIN_SQL, "params": ["months"]},
                       headers={"Authorization": "Bearer " + tok}, timeout=FIN_TIMEOUT)
            if res.status_code != 200:
                raise FinanceHTTPError(res.status_code)
            j = res.json()
            out = j.get("result") if isinstance(j, dict) and j.get("success") is True else None
            rows = out[0].get("results") if isinstance(out, list) and out and isinstance(out[0], dict) else None
            if not isinstance(rows, list):
                raise ValueError("answer shape")
            r, bad = {}, 0
            for row in rows:                            # {id, a: adRate, m: metaRate} (None: not in that row's json)
                if not isinstance(row, dict):
                    bad += 1
                    continue
                got = [row[k] for k in ("a", "m") if row.get(k) is not None]
                ok = [float(v) for v in got if _fx_rate_ok(v)]
                if ok and isinstance(row.get("id"), str) and FX_MONTH_RE.match(row["id"]):
                    r[row["id"]] = ok[0]
                elif got:                               # a month not filled in yet has no rate at all: not counted
                    bad += 1
            if not r:
                raise FinanceEmptyError()
            break
        except Exception:
            if attempt:
                raise
    t = now if now is not None else datetime.now(timezone.utc)
    path = os.path.join(data_dir, FX_FIN_FILE)
    os.makedirs(data_dir, exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"v": 1, "at": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "r": r}, f, sort_keys=True, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    return bad
