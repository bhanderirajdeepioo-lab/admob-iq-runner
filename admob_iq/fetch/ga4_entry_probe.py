"""One-off GA4 FIRST-SCREEN probe, run by .github/workflows/ga4-entry-probe.yml. The owner, 15 Dec 2026, on an app whose
First open tab stayed empty: "ye kyu nahi he data? permanant solution kro". The First open fetch finds the Splash only by
its class NAME (splash / launch / start / gateway): an app whose first screen has another name gets no funnel at all.
This asks GA4 which read names an app's FIRST screen — the one a new user sees right after first_open — whatever it is
called. Per GA4 app, over the last DAYS days (round 2: round 1's first_open / session_start carry no screen, the
next action of a one-step funnel was refused and a breakdown takes the FIRST step's value for every step):
  F  funnel [any screen_view], new users only, broken down by screen class: each user's first screen
  F2 funnel [any screen_view → any screen_view within 60 min], new users only, the same breakdown
  G  F without the new-users filter
  C2 funnel [first_open → any screen_view within 10 min], next action = screen class
  C3 the same with screen name
An answer GA4 refuses keeps its error class and message (private report only).
Read-only against GA4; the only write is ga4/entry_probe.json in the PRIVATE repo. This repo's Actions log is PUBLIC: one
line of counts only (stderr hidden by the workflow step).
"""
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_d1d7_verify as vr
from admob_iq.fetch import ga4_uninstall as gu
from admob_iq.fetch.ga4_funnel_probe import App, Run

OUT_PATH = "ga4/entry_probe.json"
DAYS = 28
TOP = 12
BUDGET_SEC = 15 * 60
NEW = [{"filter": {"fieldName": "newVsReturning", "stringFilter": {"matchType": "EXACT", "value": "new"}}}]
FIRST = {"name": "first_open", "filterExpression": {"funnelEventFilter": {"eventName": "first_open"}}}
ANY_SCREEN = {"name": "screen", "withinDurationFromPriorStep": "600s",
              "filterExpression": {"funnelEventFilter": {"eventName": "screen_view"}}}
SCREEN1 = {"name": "first_screen", "filterExpression": {"funnelEventFilter": {"eventName": "screen_view"}}}
LATER = {"name": "later", "withinDurationFromPriorStep": "3600s",
         "filterExpression": {"funnelEventFilter": {"eventName": "screen_view"}}}


def _sub(t):
    """A funnel sub report → {"dims", "mets", "rows": [[dimension values], [metric values]]} (first 60 rows)."""
    t = t or {}
    return {"dims": [h.get("name") for h in t.get("dimensionHeaders") or []],
            "mets": [h.get("name") for h in t.get("metricHeaders") or []],
            "rows": [[[v.get("value") for v in r.get("dimensionValues") or []],
                      [v.get("value") for v in r.get("metricValues") or []]] for r in (t.get("rows") or [])[:60]]}


def probe_unit(run, unit, token, prop, now=None):
    res = {"package": unit["package"], "property_id": unit["property_id"], "stream_id": unit["stream_id"],
           "app_ids": list(unit.get("app_ids") or []), "complete": False}
    if not token:
        res["err"] = "auth"
        return res
    today = (now or datetime.now(ZoneInfo(unit.get("tz") or "UTC"))).date()
    dr = [{"startDate": (today - timedelta(days=DAYS)).isoformat(), "endDate": today.isoformat()}]
    app = App(token, unit["property_id"], unit["stream_id"], run, prop)

    def fun(body, new=False):
        j = app._post("runFunnelReport", dict(body, dateRanges=dr, returnPropertyQuota=True,
                                              dimensionFilter=ga4.stream_filter(unit["stream_id"], extra=NEW if new else None)))
        return {"table": _sub(j.get("funnelTable")), "viz": _sub(j.get("funnelVisualization"))}

    by_screen = {"funnelBreakdown": {"breakdownDimension": {"name": "unifiedScreenClass"}, "limit": str(TOP)}}
    nxt = lambda d: {"funnelNextAction": {"nextActionDimension": {"name": d}, "limit": str(TOP)}}
    tests = (("F", lambda: fun(dict(by_screen, funnel={"isOpenFunnel": False, "steps": [SCREEN1]}), new=True)),
             ("F2", lambda: fun(dict(by_screen, funnel={"isOpenFunnel": False, "steps": [SCREEN1, LATER]}), new=True)),
             ("G", lambda: fun(dict(by_screen, funnel={"isOpenFunnel": False, "steps": [SCREEN1]}))),
             ("C2", lambda: fun(dict(nxt("unifiedScreenClass"), funnel={"isOpenFunnel": False, "steps": [FIRST, ANY_SCREEN]}))),
             ("C3", lambda: fun(dict(nxt("unifiedScreenName"), funnel={"isOpenFunnel": False, "steps": [FIRST, ANY_SCREEN]}))))
    try:
        for k, f in tests:
            try:
                res[k] = f()
            except pr.Stop:
                raise
            except Exception as e:
                res[k] = {"err": pr._err(e), "msg": str(e)[:400]}
        res["complete"] = True
    except pr.Stop as e:
        res["stopped"] = str(e)
    res["calls"] = app.calls
    return res


def counts(apps):
    a = list(apps.values())
    return {"apps": len(a), "complete": sum(1 for x in a if x.get("complete")),
            "test_errors": sum(1 for x in a for k in ("F", "F2", "G", "C2", "C3") if isinstance(x.get(k), dict) and x[k].get("err")),
            "calls": sum(int(x.get("calls") or 0) for x in a)}


def main(env=None, clock=time.monotonic):
    env = os.environ if env is None else env
    cid = env.get("GA4_CLIENT_ID") or env.get("GOOGLE_CLIENT_ID")
    sec = env.get("GA4_CLIENT_SECRET") or env.get("GOOGLE_CLIENT_SECRET")
    tokens, _ = ga4_probe.owner_tokens(env)
    if not (cid and sec and tokens):
        sys.exit("GA4 client or refresh tokens missing")
    units = vr.units_from_state(gu.load_state(os.path.join(env.get("ENTRY_DATA_DIR") or "_private", "data")))
    if not units:
        sys.exit("no GA4 app routes in the private state")
    run, rt, access = Run(BUDGET_SEC, clock), dict(tokens), {}
    for owner in sorted({u.get("owner") or "" for u in units}):
        try:
            access[owner] = ga4.access_token(cid, sec, rt[owner]) if owner in rt else None
        except Exception:
            access[owner] = None
    out, lock = {}, threading.Lock()
    props = {u["property_id"]: pr.new_prop() for u in units}

    def one(group):
        for u in group:
            try:
                r = probe_unit(run, u, access.get(u.get("owner") or ""), props[u["property_id"]])
            except Exception as e:
                r = {"package": u["package"], "crash": type(e).__name__, "complete": False}
            with lock:
                out[u["package"]] = r

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(one, pr._groups(units)))
    c = counts(out)
    print("entry probe: apps %(apps)d, complete %(complete)d, test errors %(test_errors)d, calls %(calls)d" % c,
          flush=True)
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "days": DAYS, "counts": c, "apps": out}
    if not pr.write_private(OUT_PATH, pr._dump(report), "ga4 first-screen probe"):
        sys.exit("private repo write failed")
    print("entry probe: report written", flush=True)


if __name__ == "__main__":
    main()
