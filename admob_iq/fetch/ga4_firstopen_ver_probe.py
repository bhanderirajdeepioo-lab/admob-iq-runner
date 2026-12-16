"""One-off probe for step B of 🆕 First open (BY APP VERSION), run by .github/workflows/ga4-firstopen-ver-probe.yml.
It asks, on the real properties and before anything is built, whether GA4's funnel accepts `appVersion` as a breakdown and
as a step-1 filter, and what that costs.

NO NEW PERMISSION, NO NEW API (from the code): the only GA4 scope is analytics.readonly (fetch/authorize.py GA4_SCOPES);
the access tokens come from the same refresh tokens as the country probe (ga4_probe.owner_tokens → ga4.access_token); every
call goes through gf.App.funnel = POST …/v1alpha/properties/{id}:runFunnelReport, the method the hourly First open fetch
already uses, with its stream filter and quota gate (gaud.quota_stop). Only body fields differ: the breakdown dimension
(appVersion instead of date / countryId) and one funnelFieldFilter on appVersion in step 1 (the cc fetch already filters
countryId there).

Apps are picked by rule, never by id: the biggest by first opens over 28 days · the most extra steps · the First open store
that starts latest. Days (property time zone): 3 back, 30 back, and each picked app's OLDEST day in the country store.
  P1  Home funnel by appVersion vs the same funnel by date: Σ versions (no RESERVED_TOTAL) within max(20, 2 %) of the date
      total on whole reads, fewer than 15 values (15 = maybe cut), sampling. appVersion refused → P1 fails (status only).
  P2  one extra-step funnel (splash → that step) by appVersion
  P3  one country-group call with appVersion EXACT in step 1: Σ countries ≤ that version's first opens
  P4  the oldest-day answers (non-empty)
  P5  tokens and seconds per call (pass: ≤ 100 tokens per call)

Writes ga4/firstopen_ver_probe.json in the PRIVATE repo only (never data/ or site/). This repo's Actions log is PUBLIC: one
counts line (pass/fail per P1-P5, call and token counts), no app ids, names, versions, dates or values.
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc
from admob_iq.fetch import ga4_uninstall as gu

OUT_PATH = "ga4/firstopen_ver_probe.json"
DATA_DIR = "_private"
BUDGET_SEC = 22 * 60
DAYS_BACK = (3, 30)                   # property-tz days before today; the oldest cc-store day is added per app
DIM = "appVersion"
RT = "RESERVED_TOTAL"
EXTRA = ("language", "permission", "intro")
TOK_MAX = 100                         # P5: tokens per call
MAX_CALLS = 60                        # per app: 3 days x (2 + 1 + 1 + a few) is far below


def tol(total):
    return max(20, 0.02 * total)


def version_body(steps, k, day):
    """splash → step k funnel (k = "home" or an extra step) for ONE day, by appVersion."""
    return gf.funnel_body(steps["splash"], steps[k], day, day, DIM)


def country_group_body(steps, day, ccs, version):
    """The cc fetch's group call + step 1 limited to one appVersion (EXACT)."""
    b = fc.group_body(steps["splash"], steps["home"], day, ccs)
    b["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"].append(
        {"funnelFieldFilter": {"fieldName": DIM, "stringFilter": {"matchType": "EXACT", "value": version}}})
    return b


def split(j):
    """A funnel answer → ({value: [first_open, splash, step]} without RT, RT row [3], sampling)."""
    t = gf.parse_table(j)
    keys = (set(t.get("first_open") or {}) | set(t.get("splash") or {}) | set(t.get("step") or {}))
    row = lambda v: [(t.get(s) or {}).get(v, 0) for s in ("first_open", "splash", "step")]
    return {v: row(v) for v in keys - {RT}}, row(RT), gf.sampling(j)


class Calls:
    """One App + its call log: every call's tokens and seconds (P5)."""

    def __init__(self, ga, clock):
        self.ga, self.clock, self.log = ga, clock, []

    def run(self, body):
        t0, k0 = self.clock(), self.ga.tok
        j = self.ga.funnel(body)
        self.log.append([self.ga.tok - k0, round(self.clock() - t0, 2)])
        return j


def err_of(e):
    return {"stop": str(e)} if isinstance(e, gf.Stop) else pr._err(e)


def read_day(cl, steps, day, ccs, extra_k):
    """P1-P3 for one app-day → a dict; an exception inside a part is recorded in that part only (Stop ends the day)."""
    out = {}
    try:
        h, rt, smp = split(cl.run(version_body(steps, "home", day)))
        d, _, smp2 = split(cl.run(gf.funnel_body(steps["splash"], steps["home"], day, day, "date")))
        tot = [sum(v[i] for v in d.values()) for i in range(3)]
        sums = [sum(v[i] for v in h.values()) for i in range(3)]
        out["p1"] = {"n": len(h), "sum": sums, "total": tot, "rt": rt, "sample": [smp, smp2],
                     "whole": smp is None and smp2 is None, "answered": any(tot) or any(sums),
                     "within": all(abs(sums[i] - tot[i]) <= tol(tot[i]) for i in range(3)), "versions": h}
    except gf.Stop:
        raise
    except Exception as e:
        out["p1"] = {"err": err_of(e)}
        return out                                        # appVersion refused: P2/P3 would only repeat the error
    if extra_k:
        try:
            x, _, s = split(cl.run(version_body(steps, extra_k, day)))
            out["p2"] = {"n": len(x), "sum": [sum(v[i] for v in x.values()) for i in range(3)], "sample": s}
        except gf.Stop:
            raise
        except Exception as e:
            out["p2"] = {"err": err_of(e)}
    ver = max((v for v in out["p1"]["versions"] if v != "(not set)"), key=lambda v: out["p1"]["versions"][v][0], default=None)
    grp = sorted(ccs or {}, key=lambda c: (-ccs[c][0], c))[:gf.CHUNK]
    if ver and grp:
        try:
            c, _, s = split(cl.run(country_group_body(steps, day, grp, ver)))
            f = out["p1"]["versions"][ver]
            sums = [sum(v[i] for v in c.values()) for i in range(3)]
            out["p3"] = {"countries": len(c), "sum": sums, "version_f": f[0], "sample": s,
                         "ok": all(sums[i] <= f[i] for i in range(3))}
        except gf.Stop:
            raise
        except Exception as e:
            out["p3"] = {"err": err_of(e)}
    return out


def oldest_cc_day(cc):
    ds = [d for d, r in ((cc or {}).get("days") or {}).items() if isinstance(r, dict) and not r.get("none") and any(r.get("t") or [])]
    return min(ds) if ds else None


def probe_app(store, cc, token, prop, over, today_of=None, clock=time.monotonic):
    steps = store.get("steps") or {}
    res = {"steps_ok": bool(steps.get("splash") and steps.get("home")), "days": {}}
    if not res["steps_ok"] or not token:
        res["err"] = {"type": "NoSteps" if token else "NoToken"}
        return res
    tz = store.get("time_zone") or "UTC"
    today = (today_of or (lambda z: datetime.now(timezone.utc).astimezone(ZoneInfo(z)).date()))(tz)
    ga = gf.App(token, store["property_id"], store["stream_id"], prop, over=over, max_calls=MAX_CALLS)
    cl, k = Calls(ga, clock), next((x for x in EXTRA if steps.get(x)), None)
    days = {(today - timedelta(days=b)).isoformat(): ("back", b) for b in DAYS_BACK}
    old = oldest_cc_day(cc)
    if old:
        days.setdefault(old, ("oldest", (today - gu._d(old)).days))
    try:
        for d, (kind, back) in sorted(days.items(), reverse=True):
            ccs = (((cc or {}).get("days") or {}).get(d) or {}).get("c")
            r = read_day(cl, steps, gu._d(d), ccs, k)
            r.update(kind=kind, back=back)
            res["days"][d] = r
        res["complete"] = True
    except gf.Stop as e:
        res["stopped"] = str(e)
    except Exception as e:
        res["err"] = err_of(e)
    res.update(calls=ga.calls, tokens=ga.tok, extra_step=bool(k), log=cl.log)
    return res


def pick(stores):
    """Apps by rule: biggest (28 days of first opens) · most extra steps · latest first day. → {role: store}, distinct."""
    def fo28(s):
        return sum(int((v or {}).get("first_open") or 0) for _, v in sorted((s.get("days") or {}).items())[-28:])
    rules = (("biggest", lambda s: (fo28(s),)),
             ("most_steps", lambda s: (sum(1 for x in EXTRA if (s.get("steps") or {}).get(x)), fo28(s))),
             ("latest", lambda s: (min(s.get("days") or {"": 0}), fo28(s))))
    out, used = {}, set()
    for role, key in rules:
        cands = [s for s in stores if s["app_id"] not in used]
        if not cands:
            break
        s = max(cands, key=key)
        out[role] = s
        used.add(s["app_id"])
    return out


def verdicts(apps):
    """P1-P5 → "pass" | "fail" | "na" from the per-app results (never values)."""
    days = [r for a in apps.values() for r in (a.get("days") or {}).values()]
    p = lambda k: [r[k] for r in days if k in r]
    v = {}
    p1 = p("p1")
    ok = [x for x in p1 if "err" not in x]
    v["P1"] = "pass" if (p1 and len(ok) == len(p1) and all(x["answered"] for x in ok) and all(x["n"] < 15 for x in ok)
                         and all(x["within"] for x in ok if x["whole"]) and any(x["whole"] for x in ok)) else "fail"
    p2 = p("p2")
    v["P2"] = "na" if not p2 else "pass" if all("err" not in x and x["n"] for x in p2) else "fail"
    p3 = p("p3")
    v["P3"] = "na" if not p3 else "pass" if all("err" not in x and x["ok"] for x in p3) else "fail"
    old = [r for r in days if r.get("kind") == "oldest"]
    v["P4"] = "na" if not old else "pass" if all(r.get("p1", {}).get("answered") for r in old) else "fail"
    log = [c for a in apps.values() for c in a.get("log") or []]
    v["P5"] = "na" if not log else "pass" if max(c[0] for c in log) <= TOK_MAX else "fail"
    return v


def counts(apps):
    a = list(apps.values())
    return {"apps": len(a), "complete": sum(1 for x in a if x.get("complete")), "stopped": sum(1 for x in a if x.get("stopped")),
            "errors": sum(1 for x in a if x.get("err")), "days": sum(len(x.get("days") or {}) for x in a),
            "calls": sum(int(x.get("calls") or 0) for x in a), "tokens": sum(int(x.get("tokens") or 0) for x in a),
            "verdicts": verdicts(apps)}


def public_line(c):
    return ("firstopen ver probe: apps %d, complete %d, stopped %d, errors %d, app-days %d, calls %d, tokens %d, %s" % (
        c["apps"], c["complete"], c["stopped"], c["errors"], c["days"], c["calls"], c["tokens"],
        ", ".join("%s %s" % (k, c["verdicts"][k]) for k in sorted(c["verdicts"]))))


def _skip(res):
    e = res.get("err") or ({"stop": 1} if res.get("stopped") else {})
    if e:                                                 # a type or a status only: this log is public
        print("firstopen ver probe skipped: %s" % (e.get("type") or e.get("status") or ("Stop" if "stop" in e else "HTTPError")),
              flush=True)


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
    picked = pick(stores)
    if not picked:
        print("firstopen ver probe skipped: NoApps", flush=True)
    print("firstopen ver probe: %d app(s) picked" % len(picked), flush=True)
    t0, budget = clock(), pr._int(env.get("FIRSTOPEN_BUDGET_SEC")) or BUDGET_SEC
    over = lambda: "budget" if clock() - t0 >= budget else None
    rt, access, props, out = dict(tokens), {}, {}, {}
    for role, s in picked.items():
        owner = (routes.get(s.get("package")) or {}).get("owner")
        if owner not in access:
            try:
                access[owner] = ga4.access_token(cid, sec, rt[owner]) if owner in rt else None
            except Exception:
                access[owner] = None
        prop = props.setdefault(s["property_id"], {"quota": None, "stop": None})
        cc = fc.load_store(fc.store_path(data_dir, s["app_id"]))
        out[role] = probe_app(s, cc, access.get(owner), prop, over, clock=clock)
        _skip(out[role])
        if over():
            break
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "dim": DIM, "counts": counts(out), "apps": out}
    print(public_line(report["counts"]), flush=True)
    if not pr.write_private(OUT_PATH, pr._dump(report), "ga4 first-open version probe"):
        sys.exit("private repo write failed")
    print("firstopen ver probe: report written", flush=True)


if __name__ == "__main__":
    main()
