"""🌍 Users by country — the fetch behind the Overview's Day 7 / 14 / 30 / 45 / 60 card and the row's country filter
(owner, 28 Dec 2026: "day 1 to rahega hi baki ke day 7 aur sab bhi add hoga … and same ak filter country ka bhi").

Three reads an ACTIVITY day D, pinned to the app's Android stream, one day a call (a longer range makes GA4 fold rows of
the biggest apps into "(other)"):
  u  date × countryId → activeUsers, newUsers                   (each country's users and new installs of the day)
  c  date × firstSessionDate × countryId → activeUsers, install days D − a for a in AGES   (who came back, by country)
  w  date × firstSessionDate → activeUsers, the same install days                          (the same users, whole)
Measured on every app: c is the cohort cube's users by country, w the retention store's and the cube's whole numbers (one
cohortSpec call never answers day 60), u adds up to the day's new users. On an app with more rows a day than GA4 keeps, c
misses users (its "(other)" row), the same share in every country; on the biggest app GA4 answers c from a part of the
users (F_SMP in "f": no filter or shape of install day × country comes whole there, u and w do). The build scales such a
day's countries to w (active_build.country_step).

The run, the store and its rules (hot days, the final read, held-back days, a damaged month read again, the history
newest first, the stuck rule) are fetch.ga4_cecpm's own code: MOD is a second instance of it (ga4_paid.instance) with its
own folder, ages, read and label. A day record here:
    data/ga4_retcc/<key>/<YYYY-MM>.json.gz   {D: {"st": "ok" | "cut" | "low", "f": GA4's flag bits, "at", "n": rows of c,
        "u": {cc: [users, new users]}, "c": {cc: [users back on day AGES[k]]}, "w": [whole, one an age]}}
Switched by GA4_RETCC. Never raises; never prints (log_line: counts only).
"""
import glob
import os
from datetime import timedelta

from . import ga4
from . import ga4_cecpm
from . import ga4_cube as gcu
from . import ga4_paid
from . import ga4_uninstall as gu

AGES = (1, 7, 14, 30, 45, 60)


def _body(D, dims, *mets):
    return {"dateRanges": [gu._rng(D, D)], "dimensions": ga4._dim(*dims), "metrics": ga4._dim(*mets), "keepEmptyRows": False}


def read_whole(ga, D, at):
    """The users of the install days at ({day: its place}) active on D, every country together."""
    w = [0] * len(at)
    for r in ga.report_all(_body(D, ("date", "firstSessionDate"), "activeUsers"), extra=[gcu.x_in(at)], page_rows=gu.UNI_PAGE_ROWS):
        k = at.get(gcu._real(r.get("firstSessionDate")))
        if k is not None:
            w[k] = int(r.get("activeUsers") or 0)
    return w


def read_day(ga, D, now_iso, pool=False):
    """Activity day D → its record (raises Stop as the App does: nothing is kept of a day not read to its end)."""
    at, num = {(D - timedelta(days=a)).isoformat(): k for k, a in enumerate(AGES)}, lambda r, m: int(r.get(m) or 0)
    u = {gcu._cc(r): [num(r, "activeUsers"), num(r, "newUsers")]
         for r in ga.report_all(_body(D, ("date", "countryId"), "activeUsers", "newUsers"), page_rows=gu.UNI_PAGE_ROWS)}
    rows = ga.report_all(_body(D, ga4_cecpm.DIMS, "activeUsers"), extra=[gcu.x_in(at)], page_rows=gu.UNI_PAGE_ROWS)
    c, f = {}, gcu._flags(ga, rows)
    for r in rows:
        k = at.get(gcu._real(r.get("firstSessionDate")))
        if k is not None and r.get("countryId") != gcu.OTHER:
            c.setdefault(gcu._cc(r), [0] * len(AGES))[k] += num(r, "activeUsers")
    return {"st": "cut" if f & gcu.F_CUT else "ok", "f": f, "at": now_iso, "n": len(rows), "u": u, "c": c,
            "w": read_whole(ga, D, at)}


def users(rec):
    """A record's users of the day, the countries added up (u's "(other)" row holds users the named ones have already)."""
    return sum(v[0] for cc, v in rec["u"].items() if cc != gcu.OTHER)


MOD = ga4_paid.instance(ga4_cecpm, "admob_iq.fetch._ga4_retcc_impl", DIR="ga4_retcc", AGES=AGES, NAME="ga4 users by country",
                        read_day=read_day, _day_events=users, REFRESH_HOURS=3.0, MAX_CALLS=600,
                        BUDGET_SEC=180)         # (the biggest app's five newest days take about 110 s)
refresh_all, log_line = MOD.refresh_all, MOD.log_line


def load_days(data_dir, key):
    """One app's stored days {D: record}, a final day over its hot copy, and — while its history is still being read, the
    newest first — the oldest day here (None: every day is)."""
    h = gu.load_store(MOD.head_path(data_dir, key))
    if not MOD._head_ok(h, None):
        return {}, None
    days = dict(h["hot"])
    for p in glob.glob(os.path.join(MOD.app_dir(data_dir, key), "????-??.json.gz")):
        mo = gu.load_store(p)
        if MOD._month_ok(mo, h.get("stream_id")):
            days.update(mo["days"])
    a = min(days, default="")
    return days, a if a > (h.get("hs") or "") else None
