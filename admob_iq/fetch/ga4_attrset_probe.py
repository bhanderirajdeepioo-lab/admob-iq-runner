"""One-off: a GA4 property's attribution settings (how many days a session keeps its last known channel). Read-only: one
Admin API GET an app; the only write is ga4/attrset_probe.json in the PRIVATE repo; the public log gets counts only."""
import os
import sys

import requests

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_audience_probe as ap
from admob_iq.fetch import ga4_country_probe as cp
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_shape_probe as sp

URL = "https://analyticsadmin.googleapis.com/v1alpha/properties/%s/attributionSettings"
KEEP = ("acquisitionConversionEventLookbackWindow", "otherConversionEventLookbackWindow", "reportingAttributionModel",
        "adsWebConversionDataExportScope")


def read_one(pid, token, get=requests.get):
    r = get(URL % pid, headers={"Authorization": "Bearer " + token}, timeout=30)
    j = r.json() if r.status_code == 200 else {}
    return {"http": r.status_code, **{k: j.get(k) for k in KEEP if k in j}}


def main():
    env = os.environ
    cid, sec = env.get("GA4_CLIENT_ID"), env.get("GA4_CLIENT_SECRET")
    tokens, _ = ga4_probe.owner_tokens(env)
    want = ap.wanted(ap.event_inputs(env).get("apps"))
    units = [u for u in cp.units_from_state(sp.load_state(env.get("SRCSPLIT_DATA_DIR") or "_private"))
             if want and (ap.matches(u, want) or u["key"] in want)]
    if not (cid and sec and tokens and units):
        sys.exit("no token, no app given, or none matched")
    rt, out = dict(tokens), {}
    for u in units:
        try:
            out[u["key"]] = read_one(u["property_id"], ga4.access_token(cid, sec, rt[u.get("owner") or ""]))
        except Exception as e:
            out[u["key"]] = {"crash": type(e).__name__}
    if not pr.write_private("ga4/attrset_probe.json", pr._dump({"v": 1, "apps": out}), "ga4 attribution settings probe"):
        sys.exit("private repo write failed")
    print("attrset probe: apps %d, read %d" % (len(out), sum(1 for x in out.values() if x.get("http") == 200)), flush=True)


if __name__ == "__main__":
    main()
