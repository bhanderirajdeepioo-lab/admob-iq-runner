"""One-off GA4 FIRST-SCREEN probe, run by .github/workflows/ga4-entry-probe.yml. The owner, 15 Dec 2026, on an app whose
First open tab stayed empty: "ye kyu nahi he data? permanant solution kro". The First open fetch finds the Splash only by
its class NAME (splash / launch / start / gateway): an app whose first screen has another name gets no funnel at all.
This asks GA4 which read names an app's FIRST screen — the one a new user sees right after first_open — whatever it is
called. Per GA4 app, over the last DAYS days, five reads, each kept as its top rows (the known Splash / Home are joined
offline from the First open stores):
  A  first_open events by screen class
  B  session_start users by screen class, new users only
  C  funnel [first_open] with the next action = screen class (Data API v1alpha)
  D  funnel [first_open → any screen_view within 10 min] broken down by screen class
  E  screen_view users by screen class, new users only (the First open fetch's own discover read)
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

    def rep(metric, event, extra=None):
        return app.report({"dateRanges": dr, "dimensions": [{"name": "unifiedScreenClass"}],
                           "metrics": [{"name": metric}], "orderBys": [{"metric": {"metricName": metric}, "desc": True}],
                           "limit": TOP}, event=event, extra=extra)

    def fun(body):
        j = app.funnel(dict(body, dateRanges=dr))
        return {"table": _sub(j.get("funnelTable")), "viz": _sub(j.get("funnelVisualization"))}

    tests = (("A", lambda: rep("eventCount", "first_open")),
             ("B", lambda: rep("activeUsers", "session_start", NEW)),
             ("C", lambda: fun({"funnel": {"isOpenFunnel": False, "steps": [FIRST]},
                                "funnelNextAction": {"nextActionDimension": {"name": "unifiedScreenClass"},
                                                     "limit": str(TOP)}})),
             ("D", lambda: fun({"funnel": {"isOpenFunnel": False, "steps": [FIRST, ANY_SCREEN]},
                                "funnelBreakdown": {"breakdownDimension": {"name": "unifiedScreenClass"},
                                                    "limit": str(TOP)}})),
             ("E", lambda: rep("activeUsers", "screen_view", NEW)))
    try:
        for k, f in tests:
            try:
                res[k] = f()
            except pr.Stop:
                raise
            except Exception as e:
                res[k] = {"err": pr._err(e)}
        res["complete"] = True
    except pr.Stop as e:
        res["stopped"] = str(e)
    res["calls"] = app.calls
    return res


def counts(apps):
    a = list(apps.values())
    return {"apps": len(a), "complete": sum(1 for x in a if x.get("complete")),
            "test_errors": sum(1 for x in a for k in "ABCDE" if isinstance(x.get(k), dict) and x[k].get("err")),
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
