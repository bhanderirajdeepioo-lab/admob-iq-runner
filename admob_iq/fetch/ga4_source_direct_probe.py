"""One-off (branch only): why a RUNNING day's Direct split can miss its Direct row. Every app, the last 3 days, read one
right after the other: A the channels, B Direct by the users' first channel (the split's own read), C channel × first
channel in one report, D the first channels alone, A again. Results go to the PRIVATE repo as one file
(ga4/source_direct_probe.json); the public log gets counts and shares only."""
import json
import os
import sys

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_paid
from admob_iq.fetch import ga4_source as gs
from admob_iq.fetch import ga4_uninstall as gu

DATA = "_private/data"
S, F = "sessionDefaultChannelGroup", ga4_paid.CHANNEL


def ask(ga, dims, extra=None):
    rows = ga.report_all({"dateRanges": [{"startDate": "2daysAgo", "endDate": "today"}], "currencyCode": "USD",
                          "dimensions": [{"name": "date"}] + [{"name": d} for d in dims],
                          "metrics": [{"name": "sessions"}, {"name": "totalRevenue"}]}, **({"extra": extra} if extra else {}))
    out = {}
    for r in rows:
        out.setdefault(r["date"], {})["|".join(str(r.get(d)) for d in dims)] = [float(r["sessions"] or 0),
                                                                               float(r["totalRevenue"] or 0)]
    return out


def main():
    env, res = os.environ, {}
    refresh = dict(ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": env.get("GA4_REFRESH_TOKENS") or "",
                                           "GA4_REFRESH_TOKEN": env.get("GA4_REFRESH_TOKEN") or ""})[0])
    routes, toks = gu.load_state(DATA)["routes"]["by_package"], {}
    for nm in sorted(os.listdir(os.path.join(DATA, gs.DIR))):
        s = gs.load_store(os.path.join(DATA, gs.DIR, nm)) if nm.endswith(".json.gz") else None
        r = routes.get((s or {}).get("package"))
        if not r:
            continue
        own = r["owner"]
        toks[own] = toks.get(own) or ga4.access_token(env["GA4_CLIENT_ID"], env["GA4_CLIENT_SECRET"], refresh[own])
        ga = gf.App(toks[own], r["property_id"], r["stream_id"], {"quota": None, "stop": None}, max_calls=12)
        only = [ga4._in_list(S, ("Direct",))]
        try:
            res[nm[:12]] = {"A": ask(ga, [S]), "B": ask(ga, [F], only), "C": ask(ga, [S, F]), "D": ask(ga, [F]),
                            "B2": ask(ga, [F], only), "A2": ask(ga, [S])}
        except Exception as e:
            print("app: %s" % type(e).__name__, flush=True)
    off = 0
    for v in res.values():
        for d, ch in v["A"].items():
            row, got = (ch.get("Direct") or [0, 0])[1], sum(x[1] for x in (v["B"].get(d) or {}).values())
            off += abs(row - got) > max(1.0, 0.1 * row)
    print("apps %d, running days off %d" % (len(res), off), flush=True)
    if not pr.write_private("ga4/source_direct_probe.json", json.dumps(res, separators=(",", ":"), sort_keys=True),
                            "ga4 source direct probe"):
        sys.exit("private repo write failed")


if __name__ == "__main__":
    main()
