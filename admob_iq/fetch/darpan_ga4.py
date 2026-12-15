"""Darpan GA4 day totals (owner, 15 Dec 2026), run by .github/workflows/darpan-ga4.yml: each Android app's GA4 ad revenue
BY DAY as ONE plain read — date → totalAdRevenue, nothing else split — for the owner's portal mirror ("Darpan"), which
shows the day's GA4 ad revenue as that plain total. The build's stores read GA4 split (channel, country, ad unit) and add
the parts up, so their day total can land a little off the plain one; this keeps the plain one. Every app the GA4 logins
can see is read (a new app joins by itself). READ-ONLY: Admin API list calls and Data API runReport; the only write is
darpan/ga4_day.json in the PRIVATE repo (write_private: contents API, never a force).

Per Android stream (read with the token of the first owner that lists it, as ga4_probe.list_streams decides):
  A     date → totalAdRevenue, pinned to the stream (ga4.Ga4App: platform Android + streamId), every page
Per property, once:
  B     date × streamId → totalAdRevenue with NO filter (the whole property, each stream apart: A's yardstick)
  meta  reporting time zone + currency (ga4.property_meta): GA4's days are that zone's
Money: both reads ask currencyCode USD, as every build read of GA4 revenue does (property_meta's currency only describes
the property). A property GA4 answers with a rate / quota / server error (HTTP 429 or 5xx, RESOURCE_EXHAUSTED) gets no
more reads this run (each one left: "error": "skipped: …"), so this read never eats the build's hourly GA4 allowance.
Range: GA4's own relative dates "<n>daysAgo" .. "today" (n from DARPAN_DAYS, default DAYS), so each property counts its
days in its own zone. Output (days YYYY-MM-DD; a flag only when set):
  {"v", "kind", "at", "start", "end", "owners", "token_map_problems", "paging", "stream_errors", "stream_fallbacks",
   "props": {property id: {"name", "time_zone", "currency", "by_stream": {stream id: {day: revenue}}, "sampled",
                           "thresholded", "other_loss", "truncated", "meta_error", "error"}},
   "streams": [{"property_id", "stream_id", "package", "firebase_app_id", "owner", "days": {day: revenue},
                "sampled", "thresholded", "other_loss", "truncated", "error"}]}
A run starts no read after BUDGET_SEC (each one left: "error": "skipped: time budget") and writes what it has.
PUBLIC LOG: stage words only — no ids, names, counts or money; the details are in the private file, stderr is hidden."""
import os
import sys
import time
from datetime import datetime, timezone

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch.ga4_d1d7_probe import _dump, write_private

OUT_PATH = "darpan/ga4_day.json"
DAYS = 400                  # default range: today and the days before it, this many in all
MAX_DAYS = 3000             # GA4 starts in Aug 2015; a longer range only costs rows
BUDGET_SEC = 25 * 60        # the workflow allows 40 min: room for the write's retries
ROWS = 100000               # one runReport page (the API allows up to 250,000)
HOLD = ("HTTP 429", "HTTP 5", "RESOURCE_EXHAUSTED")     # GA4 said "too much" or failed on its side
HELD = "skipped: GA4 refused this property this run (rate, quota or server error)"


def _iso(d):
    """GA4's YYYYMMDD → YYYY-MM-DD (anything else is kept as GA4 gave it)."""
    s = str(d or "")
    return "%s-%s-%s" % (s[:4], s[4:6], s[6:]) if len(s) == 8 and s.isdigit() else s


def days_back(env):
    """DARPAN_DAYS (the dispatch input) → 1 .. MAX_DAYS; empty or not a number → DAYS."""
    try:
        n = int(str(env.get("DARPAN_DAYS") or "").strip() or DAYS)
    except ValueError:
        n = DAYS
    return max(1, min(n, MAX_DAYS))


def read_stream(ga, start, end):
    """A → ({day: revenue}, flags): the stream's plain day total, every page."""
    rows = ga.report_all({"dateRanges": [{"startDate": start, "endDate": end}], "dimensions": [{"name": "date"}],
                          "metrics": [{"name": "totalAdRevenue"}], "currencyCode": "USD"}, page_rows=ROWS)
    days = {}
    for r in rows:
        d = _iso(r.get("date"))
        days[d] = days.get(d, 0) + r.get("totalAdRevenue", 0)
    flags = {"sampled": any(m.get("samplingMetadatas") for m in ga.last_metas),
             "thresholded": bool(ga.thresholded),
             "other_loss": any(m.get("dataLossFromOtherRow") for m in ga.last_metas),
             "truncated": ga.truncated(rows)}
    return days, {k: v for k, v in flags.items() if v}


def read_property(token, pid, start, end):
    """B → ({stream id: {day: revenue}}, flags): the whole property's day total per stream, no filter, one page."""
    j = ga4._call("POST", "%s/properties/%s:runReport" % (ga4.DATA, pid), token,
                  body={"dateRanges": [{"startDate": start, "endDate": end}],
                        "dimensions": [{"name": "date"}, {"name": "streamId"}],
                        "metrics": [{"name": "totalAdRevenue"}], "currencyCode": "USD", "limit": ROWS})
    rows = ga4._rows(j)
    out = {}
    for r in rows:
        s = out.setdefault(str(r.get("streamId")), {})
        d = _iso(r.get("date"))
        s[d] = s.get(d, 0) + r.get("totalAdRevenue", 0)
    count = ga4._num(j["rowCount"]) if "rowCount" in j else len(rows)
    m = j.get("metadata") or {}
    flags = {"sampled": bool(m.get("samplingMetadatas")), "thresholded": bool(m.get("subjectToThresholding")),
             "other_loss": bool(m.get("dataLossFromOtherRow")), "truncated": bool(count and count > len(rows))}
    return out, {k: v for k, v in flags.items() if v}


def _held(err):
    """True for an error after which the property gets no more reads this run (rate, quota or server side)."""
    return any(h in err for h in HOLD)


def run(env, now=None, clock=time.monotonic, budget=BUDGET_SEC):
    """→ (report, None), or (None, why) without a GA4 client or token. One read's failure never costs the others."""
    cid = env.get("GA4_CLIENT_ID") or env.get("GOOGLE_CLIENT_ID")
    sec = env.get("GA4_CLIENT_SECRET") or env.get("GOOGLE_CLIENT_SECRET")
    tokens, problems = ga4_probe.owner_tokens(env)
    if not (cid and sec and tokens):
        return None, "GA4 client or refresh tokens missing"
    t0, now = clock(), now or datetime.now(timezone.utc)
    n = days_back(env)
    start, end = ("today" if n == 1 else "%ddaysAgo" % (n - 1)), "today"
    paging = {}
    owners, props, readers = ga4_probe.discover_owners(cid, sec, tokens, paging)
    streams, token_of, errors, fallbacks = ga4_probe.list_streams(props, readers, paging)
    rep = {"v": 1, "kind": "darpan_ga4_day", "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "start": start, "end": end,
           "owners": owners, "token_map_problems": problems, "paging": paging, "stream_errors": errors,
           "stream_fallbacks": fallbacks, "props": {}, "streams": []}
    names = {p["property_id"]: p.get("display_name") for p in props}
    late, held = (lambda: clock() - t0 > budget), set()
    for pid in sorted({s["property_id"] for s in streams}):
        p = rep["props"][pid] = {"name": names.get(pid)}
        if late():
            p["error"] = "skipped: time budget"
            continue
        try:
            p.update(ga4.property_meta(token_of[pid], pid))
        except Exception as e:
            p["meta_error"] = str(e)[:300]
        try:
            p["by_stream"], flags = read_property(token_of[pid], pid, start, end)
            p.update(flags)
        except Exception as e:
            p["error"] = str(e)[:300]
            if _held(p["error"]):
                held.add(pid)
        ga4._sleep(ga4.PAUSE)
    for s in streams:
        row = {k: s.get(k) for k in ("property_id", "stream_id", "package", "firebase_app_id", "owner")}
        rep["streams"].append(row)
        if late():
            row["error"] = "skipped: time budget"
            continue
        if s["property_id"] in held:
            row["error"] = HELD
            continue
        try:
            ga = ga4.Ga4App(token_of[s["property_id"]], s["property_id"], s["stream_id"])
            row["days"], flags = read_stream(ga, start, end)
            row.update(flags)
        except Exception as e:
            row["error"] = str(e)[:300]
            if _held(row["error"]):
                held.add(s["property_id"])
        ga4._sleep(ga4.PAUSE)
    return rep, None


def status(rep):
    """'ok' (every read answered), 'partial' (some did) or 'failed' (none) — a word for the public log."""
    reads = list(rep["props"].values()) + rep["streams"]
    bad = sum(1 for x in reads if x.get("error"))
    if not reads or bad == len(reads):
        return "failed"
    return "ok" if not bad and not rep["stream_errors"] else "partial"


def main(env=None):
    env = os.environ if env is None else env
    rep, why = run(env)
    if rep is None:
        sys.exit(why)                                    # stderr: hidden by the workflow step
    signed = [o for o in rep["owners"] if o.get("ok")]
    print("darpan ga4: sign-in %s" % ("ok" if len(signed) == len(rep["owners"]) else "partial" if signed else "failed"),
          flush=True)
    print("darpan ga4: read %s" % status(rep), flush=True)
    if not write_private(OUT_PATH, _dump(rep), "darpan ga4 day totals"):
        sys.exit("private repo write failed")
    print("darpan ga4: written", flush=True)
    if not signed:
        sys.exit("no GA4 login worked")


if __name__ == "__main__":
    main()
