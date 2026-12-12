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


ADS = ("Cross-network", "Paid Search", "Display")
DAYS = ("2daysAgo", "yesterday", "today")


def ask(ga, day, dims, flt, mets=("sessions", "totalRevenue")):
    """One report of one day → {"dim|dim": [metrics]}; "" = no dimension."""
    rows = ga.report_all({"dateRanges": [{"startDate": day, "endDate": day}], "currencyCode": "USD",
                          "dimensions": [{"name": "date"}] + [{"name": d} for d in dims],
                          "metrics": [{"name": m} for m in mets]}, extra=list(flt))
    out = {}
    for r in rows:
        k = "|".join(str(r.get(d)) for d in dims)
        cur = out.setdefault(k, [0.0] * len(mets))
        for i, m in enumerate(mets):
            cur[i] += float(r.get(m) or 0)
    return out


def main():
    env, res = os.environ, {}
    refresh = dict(ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": env.get("GA4_REFRESH_TOKENS") or "",
                                           "GA4_REFRESH_TOKEN": env.get("GA4_REFRESH_TOKEN") or ""})[0])
    routes, toks = gu.load_state(DATA)["routes"]["by_package"], {}
    inl = ga4._in_list
    direct, ads = inl(S, ("Direct",)), inl(F, ADS)
    WAYS = {"row": ([S], []), "split": ([F], [direct]), "split_rev": ([F], [direct], ("totalRevenue",)),
            "split_ses": ([F], [direct], ("sessions",)), "split_adrev": ([F], [direct], ("totalAdRevenue",)),
            "reverse": ([S], [ads]), "nodim": ([], [direct, ads]), "nodim_direct": ([], [direct]),
            "medium": (["firstUserMedium"], [direct]), "srcmed": (["firstUserMedium"], [inl("sessionSourceMedium", ("(direct) / (none)",))]),
            "adnet": (["firstUserGoogleAdsAdNetworkType"], [direct]),
            "primary": (["firstUserPrimaryChannelGroup"], [direct]),
            "adevent": ([F], [direct, inl("eventName", ("ad_impression",))], ("eventCount", "totalAdRevenue")),
            "adevent_row": ([S], [inl("eventName", ("ad_impression",))], ("eventCount", "totalAdRevenue")),
            "hour": (["hour", F], [direct]), "users": ([F], [direct], ("activeUsers",))}
    for nm in sorted(os.listdir(os.path.join(DATA, gs.DIR))):
        s = gs.load_store(os.path.join(DATA, gs.DIR, nm)) if nm.endswith(".json.gz") else None
        r = routes.get((s or {}).get("package"))
        if not r or nm[:4] not in ("0e5b", "25a2", "f890", "7b0e"):
            continue
        own = r["owner"]
        toks[own] = toks.get(own) or ga4.access_token(env["GA4_CLIENT_ID"], env["GA4_CLIENT_SECRET"], refresh[own])
        ga = gf.App(toks[own], r["property_id"], r["stream_id"], {"quota": None, "stop": None}, max_calls=90)
        for day in DAYS:
            for w, q in WAYS.items():
                try:
                    res.setdefault(nm[:4], {}).setdefault(day, {})[w] = ask(ga, day, *q)
                except Exception as e:
                    res.setdefault(nm[:4], {}).setdefault(day, {})[w] = "%s %s" % (type(e).__name__, str(e)[:160])
    print("apps %d, reads %d" % (len(res), sum(len(d) for v in res.values() for d in v.values())), flush=True)
    if not pr.write_private("ga4/source_direct_probe.json", json.dumps(res, separators=(",", ":"), sort_keys=True),
                            "ga4 source direct probe"):
        sys.exit("private repo write failed")


if __name__ == "__main__":
    main()
