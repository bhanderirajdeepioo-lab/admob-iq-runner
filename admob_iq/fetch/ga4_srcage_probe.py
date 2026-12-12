"""One-off: the GA4 REVENUE BY SOURCE × AGE probe — how many days after the install each session channel's revenue comes.

One read an activity day: session channel × first-session date (no filter, so an "(other)" row shows itself). Kept, per
activity month and channel: the revenue and the sessions by age = activity day − first-session date; per day: each
channel's totals (tied outside to the stored channel totals), the rows and GA4's loss flag. Read-only against GA4; the
only write is ga4/srcage_probe.json in the PRIVATE repo; the public log gets counts only.
"""
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from admob_iq import ga4_probe
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_audience_probe as ap
from admob_iq.fetch import ga4_country_probe as cp
from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_device_probe as dp
from admob_iq.fetch import ga4_shape_probe as sp
from admob_iq.fetch import ga4_srcsplit_probe as ss
from admob_iq.fetch import ga4_uninstall as gu
from admob_iq.fetch.ga4_d1d7_probe import Stop

CHN, FSD, METS = ss.CHN, ss.FSD, ss.METS
DIMS = (CHN, FSD)
DAYS = 450                          # activity days back when no "from" is given
MAX_AGE = 1500                      # an older "install" is a wrong phone clock (GA4 has first sessions in 1978)
MAX_CALLS = APP_CALLS = 1100
BUDGET_SEC = 35 * 60
OUT_PATH = "ga4/srcage_probe.json"
QUOTA_FRAC = 0.2                    # stop with a fifth of a bucket left: twice the hourly build's own floor


def day_list(u, now, frm=None):
    """The app's activity days, oldest first: from "from" (else DAYS back), never before its history, to its last
    settled day."""
    f = ga4.window_end_in(u["tz"], now) - timedelta(days=gu.IDAY_LATE)
    a = gu._d(frm) if frm else f - timedelta(days=DAYS - 1)
    hs = gu._d(u["history_start"]) if u.get("history_start") else None
    a = max(a, hs) if hs else a
    return [a + timedelta(days=i) for i in range((f - a).days + 1)]


def age_of(day, fsd):
    """Days from the first session to the activity day, or the name of the odd bucket it goes to."""
    s = str(fsd or "")
    if len(s) != 8 or not s.isdigit():
        return "other" if s == "(other)" else "unset"
    try:
        n = (day - datetime.strptime(s, "%Y%m%d").date()).days
    except ValueError:
        return "unset"
    return "after" if n < 0 else "old" if n > MAX_AGE else n


def add(out, day, rows):
    """One day's rows into out: "m" {month: {channel: {age | bucket: [revenue, sessions]}}}; → the day's channel totals."""
    mon, tot = out.setdefault(day.isoformat()[:7], {}), {}
    for r in rows:
        ch, k = str(r.get(CHN) or ""), age_of(day, r.get(FSD))
        v = [dp._num(r.get(m)) for m in METS]
        for box, key in ((mon.setdefault(ch, {}), k), (tot, ch)):
            c = box.setdefault(key, [0.0, 0.0])
            c[0] += v[0]
            c[1] += v[1]
    return tot


def pack(x):
    return {str(k): [round(v[0], 2), int(v[1])] for k, v in x.items()}


def probe_app(run, u, token, now, opts):
    days = day_list(u, now, opts.get("from"))
    res = {"key": u["key"], "from": days[0].isoformat() if days else None, "till": days[-1].isoformat() if days else None}
    if not token:
        return dict(res, err={"type": "auth"}, complete=False)
    prop = pr.new_prop()
    ga = cp.App(token, u["property_id"], u["stream_id"], run, prop, cap=APP_CALLS)
    m, per = {}, {}
    try:
        for d in days:
            body = dp._body(d, d, DIMS, METS)
            rec, rows = cp._read(ga, "D", lambda: ga.report_all(body, page_rows=ss.PAGE_ROWS), dp.p_rows(DIMS, METS))
            e = per[d.isoformat()] = {"ok": bool(rec.get("ok")), "loss": bool(rec.get("loss")), "rows": rec.get("rows"),
                                      "smp": bool(rec.get("sampled")), "thr": bool(rec.get("thresh"))}
            if rec.get("ok"):
                e["t"] = pack(add(m, d, rows))
            else:
                e["err"] = rec.get("err")
    except Stop as e:
        res["stopped"] = str(e)
    res["quota"] = prop.get("quota")
    res.update(m={k: {c: pack(x) for c, x in v.items()} for k, v in m.items()}, day=per, calls=ga.by_kind, tokens=ga.tok,
               sec=round(ga.sec, 1), complete="stopped" not in res and all(x["ok"] for x in per.values()))
    return res


def public_lines(apps, run):
    ds = [x for a in apps.values() for x in (a.get("day") or {}).values()]
    return ["srcage probe: apps %d, complete %d, days %d, ok %d, loss %d, sampled %d, calls %d, %ds"
            % (len(apps), sum(1 for a in apps.values() if a.get("complete")), len(ds), sum(1 for x in ds if x["ok"]),
               sum(1 for x in ds if x["loss"]), sum(1 for x in ds if x["smp"]), run.calls, run.elapsed())]


def main(env=None, now=None, clock=time.monotonic):
    env = os.environ if env is None else env
    cid = env.get("GA4_CLIENT_ID") or env.get("GOOGLE_CLIENT_ID")
    sec = env.get("GA4_CLIENT_SECRET") or env.get("GOOGLE_CLIENT_SECRET")
    tokens, _ = ga4_probe.owner_tokens(env)
    if not (cid and sec and tokens):
        sys.exit("GA4 client or refresh tokens missing")
    inputs = ap.event_inputs(env)
    want = ap.wanted(inputs.get("apps"))
    units = [u for u in cp.units_from_state(sp.load_state(env.get("SRCSPLIT_DATA_DIR") or ss.DATA_DIR))
             if want and (ap.matches(u, want) or u["key"] in want)]
    if not units:
        sys.exit("no app given, or none matched")
    run, rt, apps = ss.Run(BUDGET_SEC, clock, MAX_CALLS), dict(tokens), {}
    pr.QUOTA_FRAC = QUOTA_FRAC
    now = now or datetime.now(timezone.utc)
    with sp.Beat(run, ss.TICK_SEC):
        for u in units:
            try:
                owner = u.get("owner") or ""
                tok = ga4.access_token(cid, sec, rt[owner]) if owner in rt else None
                apps[u["key"]] = probe_app(run, u, tok, now, {"from": inputs.get("from")})
            except Exception as e:
                apps[u["key"]] = {"key": u["key"], "crash": type(e).__name__, "complete": False}
    for line in public_lines(apps, run):
        print(line, flush=True)
    rep = {"v": 1, "probe": "ga4_srcage", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "mets": list(METS),
           "apps": apps}
    if not pr.write_private(OUT_PATH, pr._dump(rep), "ga4 srcage probe"):
        sys.exit("private repo write failed")
    print("srcage probe: report written", flush=True)


if __name__ == "__main__":
    main()
