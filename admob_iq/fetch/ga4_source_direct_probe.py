"""One-off (branch only): fetch.ga4_source_direct's REAL run on a read-only clone of the private data — every app, the whole
history — then its days tied to ga4_source's own Direct row. The stores go to the PRIVATE repo as one file
(ga4/source_direct_probe.json); the public log gets counts only."""
import gzip
import json
import os
import sys
import time

from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_source as gs
from admob_iq.fetch import ga4_source_direct as gd

DATA = "_private/data"


def main():
    env, apps, base = os.environ, [], {}
    for nm in sorted(os.listdir(os.path.join(DATA, gs.DIR))):
        if nm.endswith(".json.gz"):
            s = gs.load_store(os.path.join(DATA, gs.DIR, nm))
            if s and s.get("app_id"):
                base[nm[:-8]] = s
                apps.append({"app_id": s["app_id"], "package": s["package"]})
    cfg = {"client_id": env.get("GA4_CLIENT_ID"), "client_secret": env.get("GA4_CLIENT_SECRET"),
           "refresh_tokens": env.get("GA4_REFRESH_TOKENS"), "refresh_token": env.get("GA4_REFRESH_TOKEN")}
    t0, out = time.monotonic(), {}
    for i in range(3):                                  # (a call cap stops a long history: it goes on)
        st = gd.MOD.refresh_all(cfg, DATA, apps, budget=1500)
        print(gd.log_line(st) + ", %ds" % (time.monotonic() - t0), flush=True)
        if not any(v == "deferred" for v in st["apps"].values()):
            break
    n = off1 = off5 = miss = 0
    for key, b in base.items():
        s = gd.MOD.load_store(os.path.join(DATA, gd.MOD.DIR, key + ".json.gz"))
        if not s:
            continue
        out[key] = s
        for d, rec in b["days"].items():
            v = (rec or {}).get("Direct")
            if not v or not v[3] or d > "2026-12-04":
                continue
            g = s["days"].get(d)
            if g is None:
                miss += 1
                continue
            n += 1
            r = abs(sum(x[3] for x in g.values()) / v[3] - 1)
            off1 += r > 0.01
            off5 += r > 0.05
    print("tie: stores %d, days %d, off 1%% %d, off 5%% %d, not read %d" % (len(out), n, off1, off5, miss), flush=True)
    if not pr.write_private("ga4/source_direct_probe.json", json.dumps(out, separators=(",", ":"), sort_keys=True),
                            "ga4 source direct probe"):
        sys.exit("private repo write failed")


if __name__ == "__main__":
    main()
