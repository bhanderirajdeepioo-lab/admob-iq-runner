"""One-off: the GA4 revenue by session channel × the user's FIRST channel, a month a read — whose money sits in a
session channel. Read-only against GA4; the only write is ga4/srcfirst_probe.json in the PRIVATE repo; the public log
gets counts only."""
import os
import sys
import time
from datetime import datetime, timezone

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_audience_probe as ap
from admob_iq.fetch import ga4_country_probe as cp
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_device_probe as dp
from admob_iq.fetch import ga4_shape_probe as sp
from admob_iq.fetch import ga4_srcage_probe as sa
from admob_iq.fetch import ga4_srcsplit_probe as ss
from admob_iq.fetch.ga4_d1d7_probe import Stop

FIRST = "firstUserDefaultChannelGroup"
DIMS = (ss.CHN, FIRST)


def months(days):
    """[(first day, last day)] of each calendar month in the day list."""
    out = {}
    for d in days:
        a = out.setdefault((d.year, d.month), [d, d])
        a[1] = d
    return [tuple(v) for v in out.values()]


def probe_app(run, u, token, now, opts):
    res = {"key": u["key"], "m": {}}
    if not token:
        return dict(res, err={"type": "auth"}, complete=False)
    ga = cp.App(token, u["property_id"], u["stream_id"], run, pr.new_prop(), cap=100)
    try:
        for a, b in months(sa.day_list(u, now, opts.get("from"))):
            body = dp._body(a, b, DIMS, ss.METS)
            rec, rows = cp._read(ga, "M", lambda: ga.report_all(body, page_rows=ss.PAGE_ROWS), dp.p_rows(DIMS, ss.METS))
            rec["rows_"] = [[str(r.get(ss.CHN) or ""), str(r.get(FIRST) or ""), round(dp._num(r.get(ss.REV)), 2),
                             int(dp._num(r.get("sessions")))] for r in rows or []]
            res["m"]["%s..%s" % (a, b)] = rec
    except Stop as e:
        res["stopped"] = str(e)
    res["complete"] = "stopped" not in res and all(r.get("ok") for r in res["m"].values())
    return res


def main(env=None, now=None, clock=time.monotonic):
    env = os.environ if env is None else env
    cid, sec = env.get("GA4_CLIENT_ID"), env.get("GA4_CLIENT_SECRET")
    tokens, _ = ga4_probe.owner_tokens(env)
    inputs = ap.event_inputs(env)
    want = ap.wanted(inputs.get("apps"))
    units = [u for u in cp.units_from_state(sp.load_state(env.get("SRCSPLIT_DATA_DIR") or ss.DATA_DIR))
             if want and (ap.matches(u, want) or u["key"] in want)]
    if not (cid and sec and tokens and units):
        sys.exit("no token, no app given, or none matched")
    run, rt, apps = ss.Run(15 * 60, clock, 400), dict(tokens), {}
    now = now or datetime.now(timezone.utc)
    for u in units:
        try:
            owner = u.get("owner") or ""
            tok = ga4.access_token(cid, sec, rt[owner]) if owner in rt else None
            apps[u["key"]] = probe_app(run, u, tok, now, {"from": inputs.get("from")})
        except Exception as e:
            apps[u["key"]] = {"key": u["key"], "crash": type(e).__name__, "complete": False}
    if not pr.write_private("ga4/srcfirst_probe.json", pr._dump({"v": 1, "apps": apps}), "ga4 srcfirst probe"):
        sys.exit("private repo write failed")
    ms = [r for a in apps.values() for r in (a.get("m") or {}).values()]
    print("srcfirst probe: apps %d, complete %d, months %d, ok %d, loss %d, sampled %d, calls %d, %ds"
          % (len(apps), sum(1 for a in apps.values() if a.get("complete")), len(ms), sum(1 for r in ms if r.get("ok")),
             sum(1 for r in ms if r.get("loss")), sum(1 for r in ms if r.get("sampled")), run.calls, run.elapsed()),
          flush=True)


if __name__ == "__main__":
    main()
