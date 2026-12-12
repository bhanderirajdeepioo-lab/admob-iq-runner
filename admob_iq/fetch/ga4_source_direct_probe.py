"""One-off (branch only): fetch.ga4_source_direct + source_build's split, the REAL code on a read-only clone of the private
data: every app's whole history, the build's check of it (days off), an hour later the re-read of those days by both
stores, and the build's check again. Then what the users of a first channel "Display" came from (source / medium / Google
Ads network). Results go to the PRIVATE repo as one file (ga4/source_direct_probe.json); the public log gets counts and
shares only."""
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

from admob_iq import source_build as sb
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_paid
from admob_iq import ga4_probe
from admob_iq.fetch import ga4_source as gs
from admob_iq.fetch import ga4_source_direct as gd
from admob_iq.fetch import ga4_uninstall as gu

DATA = "_private/data"


def build(out, now):
    sb.run({}, DATA, out, {}, now)
    print(sb.pop_line(), flush=True)
    return gs.load_again(DATA)


def display_sources(cfg, stores):
    """The users whose first channel is Display: {key: {"source / medium / Ads network": [sessions, revenue]}} of the last
    400 days; the public line: the money's share that is google / cpc."""
    res, refresh = {}, dict(ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": cfg.get("refresh_tokens") or "",
                                                    "GA4_REFRESH_TOKEN": cfg.get("refresh_token") or ""})[0])
    routes = gu.load_state(DATA)["routes"]["by_package"]
    for key, st in sorted(stores.items()):
        if not any("Display" in (g or {}) for g in st["days"].values()):
            continue
        r = routes[st["package"]]
        tok = ga4.access_token(cfg["client_id"], cfg["client_secret"], refresh[r["owner"]])
        ga = gf.App(tok, r["property_id"], r["stream_id"], {"quota": None, "stop": None}, max_calls=4)
        rows = ga.report_all({"dateRanges": [{"startDate": "400daysAgo", "endDate": "yesterday"}], "currencyCode": "USD",
                              "dimensions": [{"name": "firstUserSource"}, {"name": "firstUserMedium"},
                                             {"name": "firstUserGoogleAdsAdNetworkType"}],
                              "metrics": [{"name": "sessions"}, {"name": "totalRevenue"}]},
                             extra=[ga4._in_list(ga4_paid.CHANNEL, ("Display",))])
        res[key] = {" / ".join((x["firstUserSource"], x["firstUserMedium"], x["firstUserGoogleAdsAdNetworkType"])):
                    [x["sessions"], x["totalRevenue"]] for x in rows}
        t = sum(float(v[1] or 0) for v in res[key].values())
        g = sum(float(v[1] or 0) for k, v in res[key].items() if k.startswith("google / cpc / "))
        print("display first channel: rows %d, google cpc share of its money %.1f%%" % (len(rows), 100 * g / t if t else 0),
              flush=True)
    return res


def main():
    env, apps = os.environ, []
    for nm in sorted(os.listdir(os.path.join(DATA, gs.DIR))):
        if nm.endswith(".json.gz"):
            s = gs.load_store(os.path.join(DATA, gs.DIR, nm))
            if s and s.get("app_id"):
                apps.append({"app_id": s["app_id"], "package": s["package"]})
    cfg = {"client_id": env.get("GA4_CLIENT_ID"), "client_secret": env.get("GA4_CLIENT_SECRET"),
           "refresh_tokens": env.get("GA4_REFRESH_TOKENS"), "refresh_token": env.get("GA4_REFRESH_TOKEN")}
    now = datetime.now(timezone.utc)
    tmp = tempfile.mkdtemp()
    print(gs.log_line(gs.refresh_all(cfg, DATA, apps, now, budget=600)), flush=True)
    for i in range(3):
        st = gd.refresh_all(cfg, DATA, apps, now, budget=900)
        print(gd.log_line(st), flush=True)
        if "deferred" not in st["apps"].values():
            break
    first = build(tmp, now)
    later = now + timedelta(hours=1, minutes=1)
    print("an hour later:", flush=True)
    print(gs.log_line(gs.refresh_all(cfg, DATA, apps, later, budget=600)), flush=True)
    print(gd.log_line(gd.refresh_all(cfg, DATA, apps, later, budget=600)), flush=True)
    second = build(tmp, later)
    null, seen, worst = {}, 0, 0.0
    for a in apps:
        st, sp = gs.load_store(gs.store_path(DATA, a["app_id"])), gd.MOD.load_store(gd.MOD.store_path(DATA, a["app_id"]))
        if not st or not sp:
            continue
        today = sb._today(st, later)
        for d, rec in st["days"].items():
            row = (rec or {}).get("Direct")
            if not row or not row[3]:
                continue
            age = (today - gu._d(d)).days
            got = sum(x[3] for x in (sp["days"].get(d) or {}).values())
            gap = abs(got - row[3])
            seen += 1
            if gap > 1 and age < 8:
                worst = max(worst, gap / row[3])
            if gap > max(1.0, sb.DG_MAX * row[3]):
                null[min(age, 8)] = null.get(min(age, 8), 0) + 1
    print("split days: seen %d, not shown %d (by age %s), worst gap of a running day %.1f%%" % (
        seen, sum(null.values()), sorted(null.items()), 100 * worst), flush=True)
    out = {"again1": first, "again2": second, "direct": {}, "source": {}}
    for a in apps:
        k = gu.file_key(a["app_id"])
        out["direct"][k] = gd.MOD.load_store(gd.MOD.store_path(DATA, a["app_id"]))
        days = (gs.load_store(gs.store_path(DATA, a["app_id"])) or {}).get("days") or {}
        out["source"][k] = {d: days[d] for d in (first.get(a["app_id"]) or {}) if d in days}
    try:
        out["display"] = display_sources(cfg, {k: v for k, v in out["direct"].items() if v})
    except Exception as e:
        print("display sources: %s" % type(e).__name__, flush=True)
    if not pr.write_private("ga4/source_direct_probe.json", json.dumps(out, separators=(",", ":"), sort_keys=True),
                            "ga4 source direct probe"):
        sys.exit("private repo write failed")


if __name__ == "__main__":
    main()
