"""📈 Day-wise ROI — the hourly fetch (owner, 13 Oct 2026: "every date wise uska incremental day wise revenue from first
day of the app … delta, breakeven, % wise", every feature on the FULL history).

The Install value tab's install-day file (fetch.ga4_uninstall, iday) keeps an install day's ad revenue in lag BANDS
(0, 1, 2–3, 4–7, 8–14, 15–30, …); this store keeps EVERY day of an install day's first 31 days (lag 0 … 30), so the
page can show D0, D1, D2 … D30 one by one. Beyond day 30 the page uses the iday bands (60 / 90 / 180 / 365).

GA4 runReport (v1beta, Android + the app's stream), USD:
    dimensions [date, firstSessionDate], metrics [activeUsers, totalAdRevenue]
    over a block of ACTIVITY days [a, b], firstSessionDate in-list [a − 30 … b] (GA4 refuses a numeric between)
→ cell (install day X = firstSessionDate, lag L = date − X), 0 ≤ L ≤ 30: users active on day L, ad revenue on day L.
A block holds at most BLOCK × (BLOCK + 30) rows — one page. Like the iday Q-C, the in-list hides GA4's "(other)" row
rather than avoiding it; the build ties every activity day back to the iday Q-B read (roi_build) and marks a day that
does not tie.
"(other)" (owner, 21 Oct 2026: "revenue cross check kro country wise"): a block answer with rows whose install day (or
activity day) is not a date — GA4's "(other)" —, flagged dataLossFromOtherRow (the in-list drops the "(other)" row:
the flag alone says revenue is gone), or a cut / sampled answer is dropped (counted: "blocks with (other)") and each of
its days is read alone (read_day: install days D − 30 … D, the cube's recursive split — fetch.ga4_cube split_read — by
install-day halves, no country here, a part flagged with no row split like one with it; at most DAY_CAP calls a day),
each merged as it is read (a Stop keeps the days read: the backfill's cursor, the refresh's "rn" or the history
check's "next" goes on from the next day — no block call first: a dropped block's last day is kept, the backfill's /
the check's "al", and its days go on alone). A day still flagged with no "(other)" row after the split → one call
with every install day (date × firstSessionDate, no in-list: the row shows, ≈ one row an install day — the iday Q-B
shape): when that answer is whole (no "(other)" row, not cut, sampled or flagged dataLossFromOtherRow itself) its rows
of D − 30 … D are the day's cells (nothing lost; "days with hidden (other)" in the log); else nothing measures the
gap: the day in "lf".
What is still "(other)" (a row) after the split is that day's measured loss ("lo"); a day GA4 flagged with nothing to
measure it by (thresholding — no smaller read avoids it: the block kept —, sampling, the flag above unmeasured) is in
"lf"; a day read again replaces both. roi_build marks a row using such a day ≈ (q bit 1, like a day that does not tie).

Per app and run (at most MAX_CALLS calls; the property's quota floors, the run's budget):
  * a one-time backfill from the GA4 history start, BLOCK activity days a call, resumable (backfill.next, "al");
  * every REFRESH_HOURS the last RECENT_DAYS activity days again (today included: not final, the page marks it) — from
    the first day not yet read alone when final ("fa": such a day's answer never changes; on a heavy app the refresh is
    its newest ≈ FINAL_LAG + 1 days, not RECENT_DAYS); a refresh whose block was dropped reads its days alone
    straight away for RH_DAYS ("rh"), then tries the block again (whole: blocks again). The refresh floor "rf": a
    refresh starts no later than it (days before the window first, in blocks), until one completes — set when the
    backfill completes (its last day + 1: a Stop before the first refresh never leaves a day between them unread),
    when the history check is made on a store whose backfill is done (the window an older version last read, "chk"
    covers the days before it), when another version refreshed the window since this one did ("rs" = [the
    "recent_at" this version wrote, its window's first day]: a different "recent_at" → from that day, "fa" / "rn"
    dropped — its block may have hidden "(other)") and when the last refresh lies further back than the window
    reaches (the read switched off, the app failing or deferred that long: from its read_today − FINAL_LAG + 1, the
    first day it read before that day was final);
  * once per CHK_V, the history an older version read (blocks only: what an in-list hid is missing, nothing said so)
    read again (_recheck: "chk" {"v", "next", "end", "al", "c" / "n" / "m" / "s"} → {"v", "done"}; a store with
    nothing read yet: done at once) — a block (whole: merged, the same final cells), else its days alone; at most
    CHK_CALLS calls started a run, after the backfill and the refresh, each step only with the calls and time left
    for one (the most calls a step took × the app's seconds a call: ga4_cube._room).
Cost: a light app as before (a block a refresh); a heavy one ≈ 1 call a day alone (+ 2 for a split, + 1 for a hidden
"(other)"): its first refresh after this version ≤ RECENT_DAYS days alone (≤ MAX_CALLS a run, resumed), then
≈ FINAL_LAG + 1 days a refresh; the history check ≈ app age / 30 blocks + the days of the blocks with "(other)" — at
most CHK_CALLS calls started a run (≤ CHK_CALLS + DAY_CAP + 1 made: a step started at the last allowed call finishes;
≈ 700 day reads on a 2-year heavy app: about 35 runs, once).
Stored for good in the private repo, two files so the hourly commits stay small:
    data/ga4_cohort/<key>.json.gz      the hot part: install days from the month of (today − HOT_DAYS) on
    data/ga4_cohort/<key>.old.json.gz  the older install days, and the "lo" / "lf" of the older activity days
                                       (rewritten only when the split moves a month, or by the backfill / the check)
    {"v", "app_id", "package", "property_id", "stream_id", "time_zone", "hs", "read_today", "recent_at",
     "backfill": {"from", "next", "done", "al"}, "cut", "x": {X: {"r": [31 USD micros], "u": [31 users]}},
     "lo": {D: micros still "(other)"}, "lf": {D: 1 flagged}, "rn": the next day of a refresh read day by day,
     "fa": {D: 1 final day of the refresh window read alone}, "sh": {D: times its answer came back short — SHORT},
     "rh": the day a refresh's block was dropped,
     "rf": the refresh floor, "rs": [recent_at, window start] of this version's last refresh, "chk": the history check}
     ("lo", "lf", "rn", "fa", "rh", "rf" only when there is something in them; "lo" / "lf" of activity days before
     "cut" in the older file)
Switched by GA4_COHORT (on by default in the workflow). Never raises; never prints (log_line: counts only).
"""
import json
import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import ga4_final
from .. import ga4_probe
from ..db import write_json_gz_stable
from . import ga4
from . import ga4_audience as gaud
from . import ga4_cube as gcu
from . import ga4_uninstall as gu
from .ga4_firstopen import App, Stop    # App: the GA4 client's class — a second instance of this module
#                                         (fetch.ga4_paid.instance) sets its own: fetch.ga4_cohort_paid's holds every
#                                         read to Google Ads users

DIR = "ga4_cohort"
NAME = "ga4 cohort"                 # the log line's label (a second instance's own)
STORE_V = 1
LAGS = 31                           # lag 0 … 30
BLOCK = 30                          # activity days a call (in-list ≤ 60 install days, ≤ 1,800 rows)
REFRESH_HOURS = 6.0
FINAL_LAG = ga4_final.lag(3)        # an activity day is final once ≤ the property's today − FINAL_LAG (GA4_FINAL_DAYS;
#                                     3, as the iday reads, at least)
RECENT_DAYS = max(35, FINAL_LAG + 1)    # refreshed every REFRESH_HOURS (today … 34 days back): never fewer than the
#                                     days not final + the one turning final
HOT_DAYS = 45                       # the hot file: install days from the month of (today − 45) on
MAX_CALLS = 60                      # per app per run (the backfill goes on next run)
DAY_CAP = 16                        # GA4 calls a day read alone may take (the split by install-day halves)
CHK_V = 1                           # the check of the history an older version read (store "chk")
CHK_CALLS = 20                      # calls a run may start that check with (after the backfill and the refresh)
RH_DAYS = 7                         # a refresh whose block was dropped goes day by day this many days, then tries again
SHORT, SHORT_TRIES = 0.5, 8         # a SHORT answer (owner, 12 Dec 2026: "proper permanent fix"): GA4 answered one day of
#                                     a big app with next to nothing — read as final, so never again. A day's answer under
#                                     half of what the store holds of it never replaces it; a final day read alone under
#                                     half of the days around it is not taken as final: read again at the next refreshes,
#                                     at most this many times a day ("sh"), then it stands
BUDGET_SEC = 150
RETRY_HOURS = 3.0
METS = ("activeUsers", "totalAdRevenue")


def _d(s):
    return date.fromisoformat(s)


def _ymd(d):
    return d.strftime("%Y%m%d")


def _iso8(s):
    s = str(s or "")
    return "%s-%s-%s" % (s[:4], s[4:6], s[6:]) if len(s) == 8 and s.isdigit() else None


def body(a, b):
    """The block [a, b]: every install day a − 30 … b at every activity day of the block."""
    return {"dateRanges": [{"startDate": a.isoformat(), "endDate": b.isoformat()}],
            "dimensions": ga4._dim("date", "firstSessionDate"), "metrics": ga4._dim(*METS),
            "currencyCode": "USD", "keepEmptyRows": False}


def in_list(a, b):
    n = (b - a).days + LAGS
    return [_ymd(b - timedelta(days=i)) for i in range(n)]


def _cells(rows):
    """Rows → ({X: {L: [users, micros]}} for every row with 0 ≤ L ≤ 30, rows whose install / activity day is not a
    date — GA4's "(other)" — and their micros)."""
    out, oth, om = {}, 0, 0
    for r in rows:
        D, X = _iso8(r.get("date")), _iso8(r.get("firstSessionDate"))
        v = int(round(float(r.get("totalAdRevenue") or 0) * 1e6))
        if not D or not X:
            oth += 1
            om += v
            continue
        L = (_d(D) - _d(X)).days
        if 0 <= L < LAGS:
            out.setdefault(X, {})[L] = [int(r.get("activeUsers") or 0), v]
    return out, oth, om


def read_block(ga, a, b, info=None):
    """One block → {X: {L: [users, micros]}} for every row with 0 ≤ L ≤ 30 (and the X's GA4 answered). info: "oth"
    rows GA4 left "(other)" (or with an activity day that is not a date), "om" their micros, "fl" GA4's flags."""
    rows = ga.report_all(body(a, b), extra=[ga4._in_list("firstSessionDate", in_list(a, b))],
                         page_rows=gu.UNI_PAGE_ROWS)
    out, oth, om = _cells(rows)
    if info is not None:
        info.update(oth=oth, om=om, fl=gcu._flags(ga, rows))
    return out


def read_day(ga, D, info=None):
    """Activity day D alone, install days D − 30 … D, through the cube's split (install-day halves) → its cells; info:
    "loss" (micros still "(other)": the rows GA4 left "(other)" in the final parts), "fl" (1: GA4 flagged a part with
    nothing to measure it by), "calls", "hid" (1: the in-list hid "(other)"). The in-list hides GA4's "(other)" row:
    a part flagged dataLossFromOtherRow is split again like one that shows it, and one still hidden at the end is read
    again with the day's every install day (dimensions date × firstSessionDate, no in-list: the row shows, about one
    row an install day) — when that answer is whole (no "(other)" row, not cut, sampled or flagged itself: GA4 can
    flag a read with no filter too) and holds more than the parts, its rows of D − 30 … D ARE the day's cells
    (nothing lost); else nothing measures the gap: the day is flagged ("fl" → "lf"). Raises Stop (nothing of the day
    kept)."""
    xs = [(D - timedelta(days=i)).isoformat() for i in range(LAGS)]
    keep, whole = {_ymd(_d(x)) for x in xs}, {}

    def total(ga, D):
        rows = ga.report_all(body(D, D), page_rows=gu.UNI_PAGE_ROWS)
        if gcu._flags(ga, rows) & gcu.RETRY or gcu._other(rows):
            return None
        whole["rows"] = [r for r in rows if str(r.get("firstSessionDate") or "") in keep]
        return gcu._micros(whole["rows"])
    rows, si = gcu.split_read(ga, D, DAY_CAP, xs=xs, dims=("date", "firstSessionDate"), total=total)
    if si["hid"]:                                           # only from a total that came back whole (its rows kept)
        rows = whole["rows"]                                # the whole day's answer: every cell, nothing lost
    out, _, om = _cells(rows)
    if info is not None:
        info.update(loss=om, fl=1 if si["flag"] else 0, calls=si["calls"], hid=1 if si["hid"] else 0)
    return out


def _note(store, D, lo, fl):
    """Day D's measured "(other)" loss and GA4's flag (a day read again: replaced; nothing: the key goes)."""
    k = D.isoformat()
    for key, v in (("lo", lo), ("lf", 1 if fl else 0)):
        m = store.get(key)
        if v:
            if not isinstance(m, dict):
                m = store[key] = {}
            m[k] = v
        elif isinstance(m, dict):
            m.pop(k, None)
            if not m:
                store.pop(key)


def _days(a, b):
    while a <= b:
        yield a
        a += timedelta(days=1)


def _sum(store, D):
    """Ad revenue (micros) the store holds of activity day D (install days D − 30 … D)."""
    x, v = store.get("x") or {}, 0
    for L in range(LAGS):
        r = (x.get((D - timedelta(days=L)).isoformat()) or {}).get("r") or ()
        v += r[L] if L < len(r) else 0
    return v


def _short(store, D, v, near=False):
    """Did activity day D's revenue v (micros) come back short (SHORT)? Under half of what the store holds of it — near:
    or of the 3 days on each side (their lower median) —, ≥ $1 of it, with a try left."""
    if (store.get("sh") or {}).get(D.isoformat(), 0) >= SHORT_TRIES:
        return False
    ref = _sum(store, D)
    if near:
        ref = max(ref, sorted(_sum(store, D + timedelta(days=i)) for i in (-3, -2, -1, 1, 2, 3))[2])
    return ref >= 1_000_000 and v < SHORT * ref


def _put(store, got, a, b, info, near=False):
    """A read's activity days a … b into the store (merge) — but a day that came back short (_short) is counted ("sh") and,
    where the store holds more of it, stays as it is → those short days."""
    v, bad = {}, set()
    for X, by in got.items():
        for L, c in by.items():
            D = _d(X) + timedelta(days=L)
            v[D] = v.get(D, 0) + c[1]
    for D in _days(a, b):
        n = v.get(D, 0)
        if _short(store, D, n, near):
            sh = store.setdefault("sh", {})
            sh[D.isoformat()] = sh.get(D.isoformat(), 0) + 1
            info["short"] += 1
            bad.add(D)
            if n < _sum(store, D):
                continue
        merge(store, got, D, D)
    return bad


def _read(ga, store, a, b, info, alone=False, skip=(), fin=None, mark=None):
    """Activity days a … b into the store → yields each day merged (a generator: a Stop keeps every day merged; a
    block: its last day). One block call; an answer with "(other)" rows, flagged dataLossFromOtherRow (the in-list
    hides the row), cut or sampled → each day alone (alone: straight away). skip: days not read alone (final days read
    alone already); fin: a day ≤ it read alone goes in "fa" — not one that came back short (_put: read again at the next
    refresh); mark(b): called when a block's answer is dropped."""
    if not alone:
        bi = {}
        got = read_block(ga, a, b, bi)
        if not (bi["oth"] or bi["fl"] & gcu.RETRY):
            bad = _put(store, got, a, b, info)
            fl = bool(bi["fl"] & gcu.F_THR)                     # thresholding: no smaller read avoids it
            for D in _days(a, b):
                if D not in bad:
                    _note(store, D, 0, fl)
            info["flagged"] += fl * ((b - a).days + 1)
            yield b
            return
        info["oth_blocks"] += 1
        del got
        if mark is not None:
            mark(b)
    for D in _days(a, b):
        if D.isoformat() in skip:
            continue
        di = {}
        g = read_day(ga, D, di)
        bad = _put(store, g, D, D, info, near=fin is not None and D <= fin)
        if not bad:
            _note(store, D, di["loss"], di["fl"])
            if fin is not None and D <= fin:
                store.setdefault("fa", {})[D.isoformat()] = 1
        info["alone"] += 1
        info["loss_days"] += bool(di["loss"])
        info["flagged"] += di["fl"]
        info["hidden"] += di["hid"]
        yield D


def merge(store, got, a, b):
    """Cells of activity days a … b: set from the read; a cell the read did not return is 0 (nobody / no revenue)."""
    x = store.setdefault("x", {})
    X = a - timedelta(days=LAGS - 1)
    while X <= b:
        k = X.isoformat()
        g = got.get(k) or {}
        e = x.get(k)
        for L in range(LAGS):
            D = X + timedelta(days=L)
            if D < a or D > b:
                continue
            v = g.get(L)
            if e is None and not v:
                continue
            if e is None:
                e = x[k] = {"r": [0] * LAGS, "u": [0] * LAGS}
            e["u"][L], e["r"][L] = (v or [0, 0])
        X += timedelta(days=1)


def _blocks(start, end, n=BLOCK):
    out, a = [], start
    while a <= end:
        b = min(end, a + timedelta(days=n - 1))
        out.append((a, b))
        a = b + timedelta(days=1)
    return out


INFO = ("oth_blocks", "alone", "loss_days", "flagged", "hidden", "checked", "short")


def _day(s):
    """A stored day (YYYY-MM-DD) → date; None: none, or not a day."""
    try:
        return _d(s) if s else None
    except (TypeError, ValueError):
        return None


def _floor(store, D):
    """The refresh floor "rf": the next refresh starts no later than day D (the earliest asked for is kept)."""
    rf = _day(store.get("rf"))
    if rf is None or D < rf:
        store["rf"] = D.isoformat()


def _chk(store, hs, recent):
    """The check of the history an older version read (blocks whose in-list could hide "(other)" with nothing to say
    so) → store "chk": {"v", "next", "end"} (read again from "next" through "end", "al": the last day of a block being
    read day by day), {"v", "done"} once through — made once per CHK_V, before the backfill moves (a store with nothing
    read yet: done at once). Its backfill done: the window that version refreshed (the days from "end" + 1 on) is the
    refresh's to read again — the floor "rf" (whenever the first refresh of this version runs, on whatever day)."""
    c = store.get("chk")
    if isinstance(c, dict) and c.get("v") == CHK_V:
        return c
    bf = store.get("backfill") or {}
    if not bf.get("next") and not bf.get("done"):
        c = {"v": CHK_V, "done": True}
    else:
        try:
            a = max(hs, _d(bf.get("from") or hs.isoformat()))
            e = (recent if bf.get("done") or not bf.get("next") else _d(bf["next"])) - timedelta(days=1)
        except ValueError:
            a, e = hs, recent - timedelta(days=1)
        c = {"v": CHK_V, "next": a.isoformat(), "end": e.isoformat()}
        if bf.get("done"):
            _floor(store, e + timedelta(days=1))
    store["chk"] = c
    return c


def _recheck(ga, store, recent, info):
    """The history check (store "chk"): blocks again from its "next" (a block that comes back whole: merged — the same
    final cells; else its days alone, split and measured), at most CHK_CALLS calls started a run, a step (a block, or
    a day alone) started only with the calls and time left for one (its calls a step so far "c" / "n", the most
    "m", the app's seconds a call "s": ga4_cube._room) → True when a day was read."""
    c = store.get("chk") or {}
    if c.get("done"):
        return False
    c0, did = ga.calls, False

    def mark(b):
        c["al"] = b.isoformat()

    def room():
        return ga.calls - c0 < CHK_CALLS and gcu._room(ga, c, first=1, least=1)
    try:
        end = min(_d(c["end"]), recent - timedelta(days=1))
        nxt = _d(c["next"])
        while nxt <= end and room():
            al = _d(c["al"]) if c.get("al") else None
            if al is not None and nxt <= al:
                b, alone = min(al, end), True               # a block dropped earlier: on with its days alone
            else:
                c.pop("al", None)
                b, alone = min(end, nxt + timedelta(days=BLOCK - 1)), False
            last = ga.calls
            for D in _read(ga, store, nxt, b, info, alone, mark=mark):
                info["checked"] += (D - _d(c["next"])).days + 1
                c["next"] = (D + timedelta(days=1)).isoformat()
                did = True
                gcu._took(ga, c, ga.calls - last)
                last = ga.calls
                if not room():
                    break
            if _d(c["next"]) <= nxt:                        # nothing read (never expected): no loop
                break
            nxt = _d(c["next"])
    except (KeyError, ValueError):
        nxt, end = None, None
    if nxt is None or nxt > end:
        store["chk"] = {"v": CHK_V, "done": True}
    return did


def _rh(store, today):
    """The refresh's block was dropped within RH_DAYS: its days go alone straight away."""
    try:
        return 0 <= (today - _d(store["rh"])).days < RH_DAYS
    except (KeyError, TypeError, ValueError):
        return False


def step_app(ga, store, today, hs, now, info=None):
    """One app's run on its store → "fetched" or "fresh". Raises Stop (what was read is kept). info: the counts of
    INFO (added to)."""
    did, now_iso = False, gu._now_iso(now)
    info = info if info is not None else {}
    for k in INFO:
        info.setdefault(k, 0)
    recent = today - timedelta(days=RECENT_DAYS - 1)
    fin = today - timedelta(days=FINAL_LAG)
    _chk(store, hs, recent)                                 # before the backfill moves: what an older version read
    bf = store.setdefault("backfill", {})
    if not bf.get("done"):
        nxt = _d(bf["next"]) if bf.get("next") else hs
        bf.setdefault("from", nxt.isoformat())
        end = recent - timedelta(days=1)

        def bmark(b):
            bf["al"] = b.isoformat()
        while nxt <= end:
            al = _day(bf.get("al"))
            if al is not None and nxt <= al:
                b, alone = min(al, end), True               # a block dropped earlier: on with its days alone
            else:
                bf.pop("al", None)
                b, alone = min(end, nxt + timedelta(days=BLOCK - 1)), False
            for D in _read(ga, store, nxt, b, info, alone, mark=bmark):
                bf["next"] = (D + timedelta(days=1)).isoformat()
                did = True
            nxt = b + timedelta(days=1)
        bf.pop("al", None)
        bf["done"] = True
        _floor(store, max(hs, recent))                      # the refresh goes on from the backfill's next day (even
                                                            # when a Stop cuts it and the property's day changes)
    if gu._hours_since(store.get("recent_at"), now) >= REFRESH_HOURS:
        w = max(hs, recent)                                 # the window's own first day
        rt0 = _day(store.get("read_today"))                 # the last refresh's day: the days from its first one not
        if rt0 is not None:                                 # final then on were read before they were final — a
            g = max(hs, rt0 - timedelta(days=FINAL_LAG - 1))    # refresh more than the window after it (the read
            if g < w:                                       # switched off, the app failing or deferred that long)
                _floor(store, g)                            # reads from there (no day left unread or not final)
        rs = store.get("rs")
        if isinstance(rs, list) and len(rs) == 2 and rs[0] != store.get("recent_at"):
            if _day(rs[1]):                                 # another version refreshed the window since this one did
                _floor(store, _day(rs[1]))                  # (blocks: its in-list could hide "(other)"): from this
            store.pop("fa", None)                           # version's last window start again, nothing skipped
            store.pop("rn", None)
        rf = _day(store.get("rf"))
        a, alone = (max(hs, rf) if rf is not None and rf < w else w), False
        fa = {k: 1 for k in (store.get("fa") or {}) if a.isoformat() <= k <= fin.isoformat()
              and not _short(store, _d(k), _sum(store, _d(k)), near=True)}      # (one taken as final while short: again)
        sh = {k: n for k, n in (store.get("sh") or {}).items() if k >= w.isoformat()}
        for k, v in (("fa", fa), ("sh", sh)):
            if v:
                store[k] = v
            else:
                store.pop(k, None)
        rn = _day(store.get("rn"))
        if rn and a <= rn <= today:                         # a refresh read day by day that a Stop cut: on from there
            a, alone = rn, True
        else:
            while a <= today and a.isoformat() in fa:       # final days read alone already: not again (the same final
                a += timedelta(days=1)                      # answer) — on a heavy app the refresh is its newest days
            alone = _rh(store, today)
        ob = info["oth_blocks"]

        def mark(b):
            store["rh"] = today.isoformat()
        for x, y in _blocks(a, w - timedelta(days=1)) + [(max(a, w), today)]:   # days before the window: blocks
            for D in _read(ga, store, x, y, info, alone, skip=set(fa), fin=fin, mark=mark):
                store["rn"] = (D + timedelta(days=1)).isoformat()
                did = True
        if not alone and info["oth_blocks"] == ob:
            store.pop("rh", None)                           # the block came back whole: blocks again
        for k in ("rn", "rf"):
            store.pop(k, None)
        store["recent_at"], store["read_today"] = now_iso, today.isoformat()
        store["rs"] = [now_iso, w.isoformat()]
        did = True
    return "fetched" if _recheck(ga, store, recent, info) or did else "fresh"


# ── store and state ─────────────────────────────────────────────────────────────────────────────────────────────────
def store_path(data_dir, app_id, old=False):
    return os.path.join(data_dir, DIR, gu.file_key(app_id) + (".old.json.gz" if old else ".json.gz"))


def load_store(data_dir, app_id):
    """The hot part with the older install days put back (a part of another format / stream: the whole store again)."""
    s = gu.load_store(store_path(data_dir, app_id))
    if not isinstance(s, dict) or s.get("v") != STORE_V:
        return None
    o = gu.load_store(store_path(data_dir, app_id, old=True))
    if isinstance(o, dict) and o.get("v") == STORE_V and o.get("stream_id") == s.get("stream_id"):
        s["x"] = dict(o.get("x") or {}, **(s.get("x") or {}))
        for f in MARKS:
            m = dict(o.get(f) or {}, **(s.get(f) or {}))
            if m:
                s[f] = m
    s.pop("cut", None)
    return s


MARKS = ("lo", "lf")                # by activity day: those before the hot cut live in the older file


def save_store(data_dir, app_id, store, today):
    """Hot part (install days from the month of today − HOT_DAYS, and the "lo" / "lf" of activity days from then) and
    the older part (the rest: a full-history check's marks never ride in every hourly hot file); the older file is
    written only when its content changed (write_json_gz_stable keeps an unchanged file as it is)."""
    cut = (today - timedelta(days=HOT_DAYS)).replace(day=1).isoformat()
    x = store.get("x") or {}
    hot = {k: v for k, v in x.items() if k >= cut}
    old = {"v": STORE_V, "stream_id": store.get("stream_id"), "x": {k: v for k, v in x.items() if k < cut}}
    os.makedirs(os.path.join(data_dir, DIR), exist_ok=True)
    head = {k: v for k, v in store.items() if k != "x" and k not in MARKS}
    for f in MARKS:
        m = store.get(f) or {}
        hm, om = {D: v for D, v in m.items() if D >= cut}, {D: v for D, v in m.items() if D < cut}
        if hm:
            head[f] = hm
        if om:
            old[f] = om
    write_json_gz_stable(store_path(data_dir, app_id), dict(head, x=hot, cut=cut))
    po = store_path(data_dir, app_id, old=True)
    if old["x"] or any(f in old for f in MARKS) or os.path.exists(po):     # (a mark cleared: never merged back)
        write_json_gz_stable(po, old)


def load_state(data_dir):
    try:
        with open(os.path.join(data_dir, DIR, "state.json"), encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict) and isinstance(raw.get("fetch"), dict):
            return raw
    except (OSError, ValueError):
        pass
    return {"v": 1, "fetch": {}}


def save_state(data_dir, state):
    path = os.path.join(data_dir, DIR, "state.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps(state, ensure_ascii=False, sort_keys=True, indent=1)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


COUNTS = ("selected", "with_ga4", "fetched", "fresh", "failed", "deferred", "waiting") + INFO + ("calls", "tokens")


def refresh_all(cfg, data_dir, apps, now=None, clock=None, budget=BUDGET_SEC):
    """Every selected app (uninstall_build's list) → {"counts", "apps": {app id: fetched|fresh|failed|deferred|
    waiting}}. Never raises; never prints."""
    import time
    clock = clock or time.monotonic
    now = now or datetime.now(timezone.utc)
    t0 = clock()
    counts = dict.fromkeys(COUNTS, 0)
    out = {"counts": counts, "apps": {}}
    try:
        state = load_state(data_dir)
        ust = gu.load_state(data_dir)
        routes = ust["routes"].get("by_package") or {}
        tokens, _ = ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": cfg.get("refresh_tokens") or "",
                                            "GA4_REFRESH_TOKEN": cfg.get("refresh_token") or ""})
        owner_rt, access, props = dict(tokens), {}, {}
        now_iso = gu._now_iso(now)

        def over():
            return "budget" if clock() - t0 >= budget else None
        todo = []
        for a in apps:
            if a.get("same_as") or not a.get("package"):
                continue
            counts["selected"] += 1
            r = routes.get(a["package"])
            if not r:
                continue
            counts["with_ga4"] += 1
            aid = a["app_id"]
            um = gaud._uni_meta(ust, data_dir, aid, r)
            if not um:
                out["apps"][aid] = "waiting"
                continue
            st = state["fetch"].setdefault(aid, {})
            if st.get("fail") and gu._hours_since(st.get("last_try"), now) < RETRY_HOURS:
                out["apps"][aid] = "failed"
                continue
            todo.append((a, st, r, gu._d(um["history_start"])))
        todo.sort(key=lambda t: (not t[1].get("deferred"), t[1].get("last_ok") or "", t[0]["app_id"]))
        for a, st, r, hs in todo:
            aid, pid = a["app_id"], r["property_id"]
            prop = props.setdefault(pid, {"quota": None, "stop": None})
            if over() or prop["stop"]:
                st["deferred"] = True
                out["apps"][aid] = "deferred"
                continue
            owner = r.get("owner")
            if owner not in access:
                try:
                    access[owner] = (ga4.access_token(cfg["client_id"], cfg["client_secret"], owner_rt[owner])
                                     if owner in owner_rt else None)
                except Exception:
                    access[owner] = None
            if not access.get(owner):
                st.update(last_try=now_iso, fail="auth")
                out["apps"][aid] = "failed"
                continue
            tz = ust["tz"].get(pid) or "UTC"
            today = now.astimezone(ZoneInfo(tz)).date()
            store = load_store(data_dir, aid)
            if store is None or store.get("stream_id") != r["stream_id"]:
                store = {"v": STORE_V}
            ga = App(access[owner], pid, r["stream_id"], prop, over=over, max_calls=MAX_CALLS)
            ga.clock, ga.t_end, ga.t_app = clock, t0 + budget, clock()    # the time a check step needs (_recheck)
            info = dict.fromkeys(INFO, 0)
            try:
                res = step_app(ga, store, today, hs, now, info)
                st.pop("deferred", None)
                st.update(last_try=now_iso, fail=None)
                if res == "fetched":
                    st["last_ok"] = now_iso
                out["apps"][aid] = res
            except Stop:
                st["deferred"] = True
                out["apps"][aid] = "deferred"
            except Exception as e:
                st.update(last_try=now_iso, fail=gu._fail_kind(e))
                out["apps"][aid] = "failed"
            finally:
                if ga.calls:
                    store.update(v=STORE_V, app_id=aid, package=a["package"], property_id=pid,
                                 stream_id=r["stream_id"], time_zone=tz, hs=hs.isoformat())
                    save_store(data_dir, aid, store, today)
                st["key"] = gu.file_key(aid)
                counts["calls"] += ga.calls
                counts["tokens"] += ga.tok
                for k in INFO:
                    counts[k] += info[k]
        save_state(data_dir, state)
    except Exception as e:                              # a bug here must never cost the build
        out["error"] = type(e).__name__
    for v in out["apps"].values():
        if v in counts:
            counts[v] += 1
    return out


def log_line(status):
    """The build log's ONE line for this step — counts only."""
    c = (status or {}).get("counts") or {}
    return (NAME + ": apps %d, with GA4 %d, fetched %d, fresh %d, failed %d, deferred %d, waiting %d, blocks with "
            "(other) %d, days read alone %d, days with loss %d, flagged days %d, days with hidden (other) %d, "
            "days checked again %d, short answers %d, calls %d, tokens %d%s"
            % tuple([gaud._int(c.get(k)) for k in COUNTS]
                                  + [(", error " + status["error"]) if (status or {}).get("error") else ""]))
