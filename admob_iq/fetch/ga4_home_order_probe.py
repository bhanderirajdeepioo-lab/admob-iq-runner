"""One-off probe: WHERE does the 🆕 First open "Home" step sit among an app's first screens? Run by
.github/workflows/ga4-home-order-probe.yml. The owner, 17 Dec 2026: "splash me 100 user ho aur language permission then
home aata he home me manlo 80 event he to splash to home 100% to 80% hua right? lekin dikha raha he 100% to 99% jesa".

The page's Home % = GA4 funnel first_open → Splash (≤10 min) → Home screen (≤60 min) ÷ Splash. In several apps more new
users see the Home screen than the Language or Permission screen that should come before it: the Home screen may open
first (under those screens) and count users who never get past them. Per app with a Splash and a Home (the First open
store's own steps), over DAYS final days (property time zone), one funnel call each:
  base   first_open → Splash → Home, next action = screen class (what follows the Splash, what follows the Home)
  H>X    first_open → Splash → Home → X       for each extra step X (language / intro / permission) the app has
  X>H    first_open → Splash → X → Home
  onb    first_open → Splash → any extra step
  onb>H  first_open → Splash → any extra step → Home
  chain  first_open → Splash → each extra step in the order language, intro, permission → Home   (2+ extra steps)
  ev     the app's own events with "home" in the name (new users, by event name; ads and caller-ID events left out) and
  ev>H   first_open → Splash → any of them (the developer's own "home" event)
ROUND 2 (17 Dec, after round 1 showed the Home screen opening right after the Splash and the steps on top of it in a few
apps): only `base` and the alternating funnel the fix needs, per app with an extra step —
  alt<W>  first_open → Splash → Home → any step (≤W) → Home → any step (≤W) → Home → any step (≤W) → Home, for W = 300 s
          and 3600 s: a user whose deepest step is a Home ended on the Home with no step left after it, so
          Σ (Home_k − step_k) = the users who got past the steps to the Home (round 1's report stays as it was).
Read-only against GA4; the only write is ga4/home_order_probe2.json (round 1: home_order_probe.json) in the PRIVATE repo. This repo's Actions log is PUBLIC:
one counts line, error types only (stderr hidden by the workflow step).
"""
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_uninstall as gu

OUT_PATH = "ga4/home_order_probe2.json"
ROUND = 2
ALT_WITHIN = ("300s", "3600s")      # a step after a Home: within this of it
DATA_DIR = "_private"
BUDGET_SEC = 22 * 60
DAYS = 14
END_BACK = 3                          # the newest day read is this many days old: final in GA4
MAX_CALLS = 16                        # per app: 1 + 2 x 3 + 2 + 1 + 2 = 12 at most
EXTRA = ("language", "intro", "permission")
NEXT = 5                              # GA4 refuses a next action's limit above 5
EV_TOP = 10
_HOME_EV = re.compile(r"home", re.I)
_NOT_EV = re.compile(r"caller|cad|native|banner|inter|reward|open_?ad|_req$|_load|_fail|_show|_click|_imp|_no_int|"
                     r"_disable|_empty", re.I)
FO = {"name": "first_open", "filterExpression": {"funnelEventFilter": {"eventName": "first_open"}}}


def _step(name, expr, within):
    return {"name": name, "withinDurationFromPriorStep": within, "filterExpression": expr}


def _any(exprs):
    return exprs[0] if len(exprs) == 1 else {"orGroup": {"expressions": list(exprs)}}


def _event(name):
    return {"funnelEventFilter": {"eventName": name}}


def bodies(steps, events, start, end):
    """→ [(test name, funnel body)] for one app; steps = the store's {step: screen class}, events = home event names."""
    sp = _step("splash", gf._screen(steps["splash"]), gf.SPLASH_WITHIN)
    scr = lambda k, name=None: _step(name or k, gf._screen(steps[k]), gf.STEP_WITHIN)
    xs = [k for k in EXTRA if steps.get(k)]
    dr = [{"startDate": start.isoformat(), "endDate": end.isoformat()}]
    f = lambda st: {"dateRanges": dr, "funnel": {"isOpenFunnel": False, "steps": [FO, sp] + st}}
    out = [("base", dict(f([scr("home")]), funnelNextAction={"nextActionDimension": {"name": "unifiedScreenClass"},
                                                              "limit": str(NEXT)}))]
    for x in xs:
        out.append(("H>" + x, f([scr("home"), scr(x)])))
        out.append((x + ">H", f([scr(x), scr("home")])))
    if xs:
        onb = _step("onb", _any([gf._screen(steps[x]) for x in xs]), gf.STEP_WITHIN)
        out.append(("onb", f([onb])))
        out.append(("onb>H", f([onb, scr("home")])))
    if len(xs) > 1:
        out.append(("chain", f([scr(x) for x in xs] + [scr("home")])))
    if events:
        out.append(("ev>H", f([_step("ev", _any([_event(e) for e in events]), gf.STEP_WITHIN)])))
    if ROUND == 2:
        out = [x for x in out if x[0] == "base"]
        if xs:
            anyx = _any([gf._screen(steps[x]) for x in xs])
            for w in ALT_WITHIN:
                alt = [scr("home", "home1")]
                for k in (1, 2, 3):
                    alt += [_step("step%d" % k, anyx, w), scr("home", "home%d" % (k + 1))]
                out.append(("alt" + w[:-1], f(alt)))
    return out


def final_home(n):
    """An alternating funnel's counts → the users whose deepest step is a Home: Σ (home_k − step_k), within 0 … home1."""
    tot = sum(int(n.get("home%d" % k) or 0) - int(n.get("step%d" % k) or 0) for k in (1, 2, 3)) + int(n.get("home4") or 0)
    return max(0, min(tot, int(n.get("home1") or 0)))


def home_events(rows):
    """runReport rows (eventName, activeUsers) → the EV_TOP names that say home and are no ad / caller-ID event."""
    ev = [(r.get("eventName") or "", int(float(r.get("activeUsers") or 0))) for r in rows]
    ev = [(n, u) for n, u in ev if _HOME_EV.search(n) and not _NOT_EV.search(n) and u > 0]
    return [list(x) for x in sorted(ev, key=lambda x: (-x[1], x[0]))[:EV_TOP]]


def _sub(t):
    t = t or {}
    return {"dims": [h.get("name") for h in t.get("dimensionHeaders") or []],
            "rows": [[[v.get("value") for v in r.get("dimensionValues") or []],
                      [v.get("value") for v in r.get("metricValues") or []]] for r in (t.get("rows") or [])[:60]]}


def counts_of(j):
    """A funnel answer without a breakdown → {step name: users}."""
    return {s: max(v.values()) for s, v in gf.parse_table(j).items() if v}


def probe_app(store, token, prop, over, today_of=None):
    steps = store.get("steps") or {}
    res = {"steps": steps, "tests": {}}
    if not (steps.get("splash") and steps.get("home")) or not token:
        res["err"] = {"type": "NoSteps" if token else "NoToken"}
        return res
    tz = store.get("time_zone") or "UTC"
    today = (today_of or (lambda z: datetime.now(timezone.utc).astimezone(ZoneInfo(z)).date()))(tz)
    end = today - timedelta(days=END_BACK)
    start = end - timedelta(days=DAYS - 1)
    res.update(start=start.isoformat(), end=end.isoformat())
    ga = gf.App(token, store["property_id"], store["stream_id"], prop, over=over, max_calls=MAX_CALLS)
    try:
        try:
            if ROUND == 2:
                raise LookupError("round 2 reads no events")
            rows = ga.report({"dateRanges": [{"startDate": start.isoformat(), "endDate": end.isoformat()}],
                              "dimensions": [{"name": "eventName"}], "metrics": [{"name": "activeUsers"}],
                              "orderBys": [{"metric": {"metricName": "activeUsers"}, "desc": True}], "limit": 500},
                             extra=gf.NEW_USERS)
            res["events"] = home_events(rows)
        except gf.Stop:
            raise
        except LookupError:
            pass
        except Exception as e:
            res["events_err"] = pr._err(e)
        for name, body in bodies(steps, [n for n, _ in res.get("events") or []], start, end):
            try:
                j = ga.funnel(body)
                t = {"n": counts_of(j), "sample": gf.sampling(j)}
                if name.startswith("alt"):
                    t["final"] = final_home(t["n"])
                if name == "base":
                    t["next"] = _sub(j.get("funnelVisualization"))
                res["tests"][name] = t
            except gf.Stop:
                raise
            except Exception as e:
                res["tests"][name] = {"err": pr._err(e), "msg": str(e)[:300]}
        res["complete"] = True
    except gf.Stop as e:
        res["stopped"] = str(e)
    res.update(calls=ga.calls, tokens=ga.tok)
    return res


def counts(apps):
    a = list(apps.values())
    return {"apps": len(a), "complete": sum(1 for x in a if x.get("complete")), "stopped": sum(1 for x in a if x.get("stopped")),
            "errors": sum(1 for x in a if x.get("err")),
            "test_errors": sum(1 for x in a for t in (x.get("tests") or {}).values() if t.get("err")),
            "calls": sum(int(x.get("calls") or 0) for x in a), "tokens": sum(int(x.get("tokens") or 0) for x in a)}


def public_line(c):
    return ("home order probe: apps %(apps)d, complete %(complete)d, stopped %(stopped)d, errors %(errors)d, "
            "test errors %(test_errors)d, calls %(calls)d, tokens %(tokens)d" % c)


def _size(s):
    return sum(int((v or {}).get("splash") or 0) for _, v in sorted((s.get("days") or {}).items())[-28:])


def main(env=None, clock=time.monotonic):
    env = os.environ if env is None else env
    cid = env.get("GA4_CLIENT_ID") or env.get("GOOGLE_CLIENT_ID")
    sec = env.get("GA4_CLIENT_SECRET") or env.get("GOOGLE_CLIENT_SECRET")
    tokens, _ = ga4_probe.owner_tokens(env)
    if not (cid and sec and tokens):
        sys.exit("GA4 client or refresh tokens missing")
    data_dir = os.path.join(env.get("FIRSTOPEN_DATA_DIR") or DATA_DIR, "data")
    routes = (gu.load_state(data_dir).get("routes") or {}).get("by_package") or {}
    d = os.path.join(data_dir, gf.DIR)
    stores = []
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        s = gf.load_store(os.path.join(d, fn)) if fn.endswith(".json.gz") else None
        if s and s.get("property_id") and s.get("stream_id") and (s.get("steps") or {}).get("home"):
            stores.append(s)
    stores.sort(key=lambda s: (-_size(s), s["app_id"]))              # the biggest first: the budget cuts the smallest
    t0, budget = clock(), pr._int(env.get("FIRSTOPEN_BUDGET_SEC")) or BUDGET_SEC
    over = lambda: "budget" if clock() - t0 >= budget else None
    rt, access, props, out = dict(tokens), {}, {}, {}
    for s in stores:
        owner = (routes.get(s.get("package")) or {}).get("owner")
        if owner not in access:
            try:
                access[owner] = ga4.access_token(cid, sec, rt[owner]) if owner in rt else None
            except Exception:
                access[owner] = None
        prop = props.setdefault(s["property_id"], {"quota": None, "stop": None})
        r = probe_app(s, access.get(owner), prop, over)
        r.update(app_id=s["app_id"], package=s.get("package"))
        out[s["app_id"]] = r
        e = r.get("err") or {}
        if e or r.get("stopped"):                                      # a type only: this log is public
            print("home order probe skipped: %s" % (e.get("type") or ("Stop" if r.get("stopped") else "x")), flush=True)
        if over():
            break
    c = counts(out)
    c["not_read"] = len(stores) - len(out)
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "days": DAYS, "counts": c, "apps": out}
    print(public_line(c) + ", not read %d" % c["not_read"], flush=True)
    if not pr.write_private(OUT_PATH, pr._dump(report), "ga4 first-open home order probe round %d" % ROUND):
        sys.exit("private repo write failed")
    print("home order probe: report written", flush=True)


if __name__ == "__main__":
    main()
