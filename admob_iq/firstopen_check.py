"""First open: the daily status, the weekly check and the update check of an app — pure functions (dicts in, dicts out).

The rules are the verified backtest's (D1–D9, D12: the weekly rule is its V4 at 2 points, the update check its D12 flag),
plus the build's own: a day is SETTLED when GA4 calls it final OR the country store read it 4 property days after it
(GA4_FINAL_DAYS is 7 in the build: "final" alone would leave every Friday's week without its Saturday and Sunday); a
version-number reset is a release too (D12-R); the Splash / Home screens guard (`sg`); the daily status tells "GA4 sent
no data" from "fewer users" with the installs and a third check. Every threshold is read on the UNROUNDED numbers (a printed
drop of 2.0 can be 1.996, not flagged); the output is rounded to 2 decimals.

An app's context `A` (build_ctx) holds what the rules read:
  U {date: (F, S, H, settled, {cc: (F, S, H)}, sg)}  the USABLE days of the country store (D1: three ints, S > 0, 0 ≤ H ≤ S;
      in an app with step screens only a record read the new way — hv — has a Home: any other day is no data, never a 0)
  recs {date: record}, raw_f {date: first opens of any record with three ints}, recent_at, tz, first (its first day)
  rows / sp / steps / steps_changed   the First open page rows (language / permission / intro share of the main-read Splash)
  ins {date: [play, ads_fo, ga4_paid, ga4_all]}  installs per day (None = not read)
  vv {date: {version: views}}  the screens store's views per version     ev / req {date: n}  GA4 all events / AdMob requests
The public functions (a private repro calls them one by one): settled_day, check_week, week_result, weekly, releases,
update_check, daily_status, compose, vers (step C: the version store pooled per version). Readers that take a path:
read_versions, read_events, read_requests.
No I/O elsewhere; nothing here prints. Python stdlib only."""
import gzip
import json
import math
import os
import re
import statistics
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .fetch import ga4_firstopen as gf
from .fetch import ga4_firstopen_cc as fc
from .fetch import ga4_firstopen_ver as gfv
from .fetch import ga4_uninstall as gu

DAY = timedelta(days=1)
SETTLE_AGE = 4          # a day read this many property days after it is settled
READ_H, WAIT_H = 4, 12  # "read" = read ≥ 4 h after the day's end; a day still unread 12 h after its end is late
MIN_NORMAL = 14         # usable days among the 28 before (D4, D9)
GIRA_DROP = 2           # the weekly rule: points (V4 at X = 2)
MIN_USERS_DAY = 100
UPD_DROP = 5            # the update check: points
VALID_VER = re.compile(r"\d+(\.\d+)*")
CC_OK = re.compile(r"[A-Z]{2}|--")
STEPS = ("language", "permission", "intro")
_IX = {f: i + 1 for i, f in enumerate(gf.FIELDS)}      # a page row's column of a field


def r2(x):
    return None if x is None else round(x, 2) + 0.0     # + 0.0: -0.0 → 0.0


def pct(h, s):
    return 100.0 * h / s


def days_from(start, n):
    return [start + i * DAY for i in range(n)]


def vt(v):
    """Version as an int tuple without trailing zeros: "1.0" == "1.0.0", "1.10" > "1.9"."""
    t = [int(p) for p in v.split(".")]
    while len(t) > 1 and t[-1] == 0:
        t.pop()
    return tuple(t)


def agrees(n_big, n):
    """agree ≥ 0.6 (n of n_big, exact integers), or no big country."""
    return n_big == 0 or 5 * n >= 3 * n_big


# ── time ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _zone(tz):
    try:
        return ZoneInfo(tz or "UTC")
    except Exception:
        return timezone.utc


def pday(at, tz):
    """A record's read time ("…Z") → the property's day then; None: not a time."""
    t = gu._parse_iso(str(at)) if at else None
    return None if t is None else t.astimezone(_zone(tz)).date()


def today(tz, now):
    return now.astimezone(_zone(tz)).date()


def end_of(d, tz):
    """The end of the property's day d (the next midnight there), an aware datetime."""
    return datetime.combine(d + DAY, time(0), tzinfo=_zone(tz))


def settled_day(rec, d, tz):
    """Settled = GA4 calls the day final (`fin`) OR the record was read ≥ SETTLE_AGE property days after the day."""
    if not isinstance(rec, dict):
        return False
    if rec.get("fin") is True:
        return True
    p = pday(rec.get("at"), tz)
    return p is not None and (p - d).days >= SETTLE_AGE


def check_week(td):
    """The Monday of the week the weekly check is about: its Sunday = the latest Sunday ≤ td − 5, so it changes on the
    property's Friday and stays for 7 days."""
    x = td - 5 * DAY
    return x - ((x.weekday() + 1) % 7) * DAY - 6 * DAY


def is_read(A, d):
    """Day d was read ≥ READ_H hours after its end: its record's `at` (no record: the store's recent_at)."""
    rec = A["recs"].get(d)
    at = rec.get("at") if isinstance(rec, dict) else (None if d in A["recs"] else A.get("recent_at"))
    t = gu._parse_iso(str(at)) if at else None
    return t is not None and t >= end_of(d, A.get("tz")) + timedelta(hours=READ_H)


# ── context ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def prep(store, tz=None, after=False, old=False):
    """A country store (data/ga4_firstopen_cc) → the context's day parts (D1). after: the app has step screens — a record
    without hv (read the old way: its Home counted a Home that Language / Permission still sat on) has no Home, so it is
    not a usable day: never a 0 Home, never a "Gira" from an old number mixed with a new one. old: the app's page still
    shows the old count (firstopen_build._old_mode) — no day has a Home here either, so the checks change method with the
    page (until then weekly and update have nothing to judge); first opens (raw_f) stay every day's."""
    tz = tz or store.get("time_zone")
    recs, U, raw_f = {}, {}, {}
    for k, rec in (store.get("days") or {}).items():
        try:
            d = date.fromisoformat(k)
        except (TypeError, ValueError):
            continue
        recs[d] = rec
        t = rec.get("t") if isinstance(rec, dict) else None
        if not (isinstance(t, list) and len(t) == 3 and all(type(x) is int for x in t)):
            continue
        raw_f[d] = t[0]
        if after and (old or (rec.get("hv") or 0) < gf.HOME_V):
            continue
        if t[1] > 0 and 0 <= t[2] <= t[1]:
            cs = {cc: tuple(v) for cc, v in sorted((rec.get("c") or {}).items())
                  if isinstance(v, list) and len(v) == 3 and all(type(x) is int for x in v)}
            U[d] = (t[0], t[1], t[2], settled_day(rec, d, tz), cs, rec.get("sg"))
    return {"tz": tz, "recs": recs, "U": U, "raw_f": raw_f, "recent_at": store.get("recent_at"),
            "first": min(recs) if recs else None}


def _iso_keys(m):
    out = {}
    for k, v in (m or {}).items():
        try:
            out[date.fromisoformat(k)] = v
        except (TypeError, ValueError):
            pass
    return out


def build_ctx(store, tz=None, rows=None, steps=None, steps_changed=None, sp=None, ins=None, vv=None, ev=None, req=None,
              after=False, old=False):
    """The context of one app: prep(store, after, old) + the other inputs (ISO-day keys are turned into dates)."""
    A = prep(store, tz, after, old)
    A.update(rows={r[0]: r for r in (rows or ()) if isinstance(r, (list, tuple)) and r}, steps=steps or {},
             steps_changed=steps_changed or [], sp=sp or {}, ins=_iso_keys(ins), vv=_iso_keys(vv), ev=_iso_keys(ev),
             req=_iso_keys(req))
    return A


# ── country maths (the backtest's) ───────────────────────────────────────────────────────────────────────────────────
def csum(U, ds):
    """Country totals [F_c, S_c, H_c] over the days ds (a country absent on a day counts 0)."""
    acc = {}
    for d in ds:
        for cc, (f, s, h) in U[d][4].items():
            a = acc.get(cc)
            if a is None:
                acc[cc] = [f, s, h]
            else:
                a[0] += f
                a[1] += s
                a[2] += h
    return acc


def big_list(fsum, n_days, base, cur):
    """Big countries (D7): the sum of F_c in fsum ≥ 100 × n_days (mean ≥ 100) and S_c > 0 in base and cur →
    [(cc, base %, cur %)]."""
    out = []
    for cc in sorted(fsum):
        b, c = base.get(cc), cur.get(cc)
        if fsum[cc][0] < 100 * n_days or not b or b[1] <= 0 or not c or c[1] <= 0:
            continue
        out.append((cc, pct(b[2], b[1]), pct(c[2], c[1])))
    return out


def mix_drop(base, cur):
    """D8: S_c(base)-weighted mean of (base %_c − cur %_c) over the countries with S_c > 0 in both (None: none)."""
    q = [(b[1], pct(b[2], b[1]) - pct(cur[cc][2], cur[cc][1]))
         for cc, b in sorted(base.items()) if b[1] > 0 and cc in cur and cur[cc][1] > 0]
    if not q:
        return None
    return math.fsum(s * x for s, x in q) / sum(s for s, _ in q)


def pooled(U, ds):
    return pct(sum(U[d][2] for d in ds), sum(U[d][1] for d in ds))


def _median_f(A, d):
    """Median first opens of the usable days among the 28 before d (None: fewer than MIN_NORMAL)."""
    U = A["U"]
    prior = [U[x][0] for x in days_from(d - 28 * DAY, 28) if x in U]
    return statistics.median(prior) if len(prior) >= MIN_NORMAL else None


def _settled(A, d):
    """Day d has a record and it is settled (usable or not)."""
    return settled_day(A["recs"].get(d), d, A.get("tz"))


def _fvals(A, ds):
    """First opens of the days of ds that have a record: a `none` record is 0 (GA4 answered: nobody opened), a missing one
    (or one with neither three ints nor `none`) is skipped."""
    out = []
    for d in ds:
        r = A["recs"].get(d)
        if d in A["raw_f"]:
            out.append(A["raw_f"][d])
        elif isinstance(r, dict) and r.get("none"):
            out.append(0)
    return out


def _old_enough(A, d):
    """The app has 14 days of history before d (its first store day is d − 14 or older)."""
    return A["first"] is not None and A["first"] <= d - MIN_NORMAL * DAY


def _sg_same(A, ds):
    """Home % is compared only inside one Splash / Home screen pair: every usable record of ds that has an `sg` has the
    same one."""
    return len({A["U"][x][5] for x in ds if x in A["U"] and A["U"][x][5] is not None}) <= 1


# ── the weekly check ─────────────────────────────────────────────────────────────────────────────────────────────────
def _week(A, m):
    """Week m (a Monday): its facts and, when complete and with a normal, its raw numbers (nothing rounded)."""
    U = A["U"]
    wd = days_from(m, 7)
    nd = [x for x in days_from(m - 28 * DAY, 28) if x in U]
    w = {"m": m, "wd": wd, "nd": nd, "complete": all(x in U and U[x][3] for x in wd), "num": None}
    if not w["complete"] or len(nd) < MIN_NORMAL:
        return w
    sw, sn = sum(U[x][1] for x in wd), sum(U[x][1] for x in nd)
    cw, cn = csum(U, wd), csum(U, nd)
    np_, wp = pooled(U, nd), pooled(U, wd)
    big = big_list(cn, len(nd), cn, cw)
    p = np_ / 100
    num = {"np": np_, "wp": wp, "drop": np_ - wp, "mix": mix_drop(cn, cw), "tr": (sw / 7) / (sn / len(nd)),
           "ud": sum(U[x][0] for x in wd) / 7, "big": big, "cw": cw, "cn": cn, "sw": sw, "sn": sn,
           "se": 100 * math.sqrt(p * (1 - p) * (1 / sw + 1 / sn))}
    num["nb"] = len(big)
    num["n_down"] = sum(pc <= pb - 3 for _, pb, pc in big)
    w["num"] = num
    return w


def _trouble(A, wd):
    """The days of wd with a D9 'data' (F < 0.2 × its median) or 'missing' (no usable day) reason."""
    U, out = A["U"], []
    for d in wd:
        if d not in U:
            out.append(d)
            continue
        med = _median_f(A, d)
        if med is not None and 5 * U[d][0] < med:
            out.append(d)
    return out


def _explained(A, days):
    """S5: every day of `days` was a day users fell (daily status `fell`, installs fell too: rI < 0.5) — not a day GA4
    sent no data. (The caller has checked that the days are settled: an unsettled day is never explained.)"""
    for d in days:
        st = daily_status(A, d)
        if st["res"] != "fell" or st["ri"] is None or not st["ri"] < 0.5:
            return False
    return True


def _v4(num):
    """The V4 rule (refine.py): drop ≥ 2 AND (mix drop, or the drop when none) ≥ 2 AND traffic 0.5–2 AND agree ≥ 0.6 (or no
    big country) AND users/day ≥ 100 AND drop ≥ 2·se (the data-trouble guard is the caller's order)."""
    eff = num["mix"] if num["mix"] is not None else num["drop"]
    return (num["drop"] >= GIRA_DROP and eff >= GIRA_DROP and 0.5 <= num["tr"] <= 2 and agrees(num["nb"], num["n_down"])
            and num["ud"] >= MIN_USERS_DAY and bool(num["se"]) and num["drop"] >= 2 * num["se"])


def _small(A, w):
    """Both the 28 normal days and the week's days average under 100 first opens (a `none` day is 0, a missing one skipped)."""
    nv, wv = _fvals(A, days_from(w["m"] - 28 * DAY, 28)), _fvals(A, w["wd"])
    return sum(nv) < 100 * len(nv) and sum(wv) < 100 * len(wv)         # (an empty list: 0 < 0, never small)


def _res(A, w):
    """Week → (res, trouble days). First match wins: data (a day not settled) → new (under 14 days of history) → small (both
    means < 100) → data (a day not usable, or D9) → data (under 14 usable normal days) → screens → small (users/day) →
    traffic → gira (V4) / theek. A `data` week where every such day was fewer users, installs too, is `fell` (S5)."""
    bad = [x for x in w["wd"] if not _settled(A, x)]
    if bad:
        return "data", bad
    if not _old_enough(A, w["m"]):
        return "new", []
    if _small(A, w):
        return "small", []
    bad = _trouble(A, w["wd"])
    if bad:
        return ("fell" if _explained(A, bad) else "data"), bad
    num = w["num"]
    if num is None:
        return "data", []
    if not _sg_same(A, days_from(w["m"] - 28 * DAY, 35)):
        return "screens", []
    if num["ud"] < MIN_USERS_DAY:
        return "small", []
    if not 0.5 <= num["tr"] <= 2:
        return "traffic", []
    return ("gira" if _v4(num) else "theek"), []


def week_result(A, m):
    """One app-week → {"res", and when the week is complete with a normal: np, wp, drop, mix, tr, ag, nb, ud, se}
    (rounded to 2; ag = the share of big countries 3 points down, None without a big country)."""
    w = _week(A, m)
    res, _ = _res(A, w)
    out = {"res": res}
    num = w["num"]
    if num is not None:
        out.update(np=r2(num["np"]), wp=r2(num["wp"]), drop=r2(num["drop"]), mix=r2(num["mix"]), tr=r2(num["tr"]),
                   ag=r2(num["n_down"] / num["nb"]) if num["nb"] else None, nb=num["nb"], ud=r2(num["ud"]), se=r2(num["se"]))
    return out


def _changes(A, k, lo, hi):
    """The steps_changed entries dated in [lo, hi] change step k (an entry i changes k iff its `from` has another
    class for k than the next entry's `from`, the last one's than the current steps). An entry with no date counts."""
    ch = [c for c in A.get("steps_changed") or [] if isinstance(c, dict)]
    for i, c in enumerate(ch):
        try:
            at = date.fromisoformat(str(c.get("at"))[:10])
        except ValueError:
            at = None
        if at is not None and not lo <= at <= hi:
            continue
        nxt = ch[i + 1].get("from") if i + 1 < len(ch) else A.get("steps")
        if (c.get("from") or {}).get(k) != (nxt or {}).get(k):
            return True
    return False


def worst_step(A, w):
    """The step with the largest fall (points) in its share of the main-read Splash, week vs the normal days: Home's own
    drop, language / permission / intro the app has. A step is skipped when a row of the window has null for it, or its
    screen class changed in [Monday − 28, Sunday + 14]. → (step, points) or (None, None) when nothing fell."""
    num, m = w["num"], w["m"]
    cand = [("home", num["drop"])]
    rows, sp = A.get("rows") or {}, A.get("sp") or {}
    wk = [rows.get(d.isoformat()) for d in w["wd"]]
    nm = [rows.get(d.isoformat()) for d in w["nd"]]
    wk, nm = [r for r in wk if r], [r for r in nm if r]

    def den(rs):
        return sum(int(sp.get(r[0], r[_IX["splash"]]) or 0) for r in rs)
    for k in STEPS:
        if not (A.get("steps") or {}).get(k) or not wk or not nm or any(r[_IX[k]] is None for r in wk + nm) \
                or _changes(A, k, m - 28 * DAY, m + 20 * DAY):
            continue
        dw, dn = den(wk), den(nm)
        if dw and dn:
            cand.append((k, 100 * (sum(int(r[_IX[k]]) for r in nm) / dn - sum(int(r[_IX[k]]) for r in wk) / dw)))
    k, v = max(cand, key=lambda x: x[1])      # (the first of equals: Home, language, permission, intro)
    return (k, v) if v > 0 else (None, None)


def weekly(A, m):
    """week_result + n (consecutive `gira` weeks ending at m; 0 when m is not gira) + worst step and worst country (only
    for a `gira` week)."""
    w = _week(A, m)
    out = week_result(A, m)
    out.update(n=0, st=None, std=None, cc=None, ccd=None)
    if out["res"] != "gira":
        return out
    k = m - 7 * DAY
    out["n"] = 1
    while week_result(A, k)["res"] == "gira":      # (a week before the app's first day has no records: `data`, the walk stops)
        out["n"] += 1
        k -= 7 * DAY
    st, std = worst_step(A, w)
    cc, ccd = worst_country(A, w)
    out.update(st=st, std=r2(std), cc=cc if cc is None or CC_OK.fullmatch(cc) else None, ccd=r2(ccd))
    return out


def worst_country(A, w):
    num = w["num"]
    if not num["nb"]:
        return None, None
    U = A["U"]
    codes = [cc for cc, _, _ in num["big"]]
    cand = [(cc, pb - pc) for cc, pb, pc in num["big"]]
    part = []
    for ds, cs in ((w["nd"], num["cn"]), (w["wd"], num["cw"])):
        t = [sum(U[d][i] for d in ds) for i in range(3)]
        part.append([t[i] - sum(cs[c][i] for c in codes) for i in range(3)])
    (_, sn, hn), (_, sw, hw) = part
    if 0 < sn and 0 < sw and 0 <= hn <= sn and 0 <= hw <= sw:     # S6: "Other countries" only when it is a real share
        cand.append(("--", pct(hn, sn) - pct(hw, sw)))
    cc, v = max(cand, key=lambda x: x[1])
    return (cc, v) if v > 0 else (None, None)


# ── releases (D12-R) and the update check ────────────────────────────────────────────────────────────────────────────
def releases(vv):
    """D12-R: [(day, version)] ascending from {day: {version: views}} (the caller keeps the days from the First open span
    on; a day with no valid views is not in it). Baseline = the versions with ≥ 5 % of the first day's views. A later
    version is released the first day it has ≥ 5 % AND ≥ 20 views and is higher than the last release (the baseline's
    highest before any) — or a lower one (a numbering reset) with ≥ 20 % — and was never released; two on one day: in
    ascending order."""
    out, rel, top = [], set(), None
    for i, d in enumerate(sorted(vv)):
        views = vv[d]
        tot = sum(views.values())
        if i == 0:
            rel = {vt(v) for v, n in views.items() if 20 * n >= tot}
            top = max(rel, default=None)
            continue
        for v in sorted(views, key=lambda x: (vt(x), x)):
            n = views[v]
            if 20 * n >= tot and n >= 20 and vt(v) not in rel and (top is None or vt(v) > top or 5 * n >= tot):
                out.append((d, v))
                rel.add(vt(v))
                top = vt(v)
    return out


def update_check(A, d, v, now=None):
    """The update check of release v on day d → {"v", "d", "res": wait|na|fell|rose|normal, "why" (na: before | after |
    screens | traffic), and for fell / rose / normal / na-traffic: b, a, dl, tr, ag, nb, fin}. before = pooled Home % of
    d − 7 … d − 1 (≥ 5 usable days), after = d … d + 2 (all 3 usable)."""
    U = A["U"]
    out = {"v": v, "d": d.isoformat()}
    ad = days_from(d, 3)
    bd = [x for x in days_from(d - 7 * DAY, 7) if x in U]
    if not is_read(A, ad[-1]):          # the third day was not read ≥ 4 h after its end: wait, until it is late (S6)
        late = now is None or now >= end_of(ad[-1], A.get("tz")) + timedelta(hours=WAIT_H)
        return dict(out, res="na", why="after") if late else dict(out, res="wait")
    if not all(x in U for x in ad):
        return dict(out, res="na", why="after")
    if len(bd) < 5:
        return dict(out, res="na", why="before")
    if not _sg_same(A, days_from(d - 7 * DAY, 10)):
        return dict(out, res="na", why="screens")
    before, after = pooled(U, bd), pooled(U, ad)
    delta = after - before
    tr = (sum(U[x][1] for x in ad) / 3) / (sum(U[x][1] for x in bd) / len(bd))
    cb = csum(U, bd)
    big = big_list(cb, len(bd), cb, csum(U, ad))
    n_ag = sum((pc <= pb - 3) if delta < 0 else (pc >= pb + 3) for _, pb, pc in big)
    fin = all(x in U and U[x][3] for x in days_from(d - 7 * DAY, 10))
    out.update(b=r2(before), a=r2(after), dl=r2(delta), tr=r2(tr), ag=r2(n_ag / len(big)) if big else None, nb=len(big),
               fin=fin)
    if not 0.5 <= tr <= 2:
        return dict(out, res="na", why="traffic")
    ok = agrees(len(big), n_ag)
    return dict(out, res="fell" if delta <= -UPD_DROP and ok else "rose" if delta >= UPD_DROP and ok else "normal")


# ── the daily status ─────────────────────────────────────────────────────────────────────────────────────────────────
def _ref(A, y):
    """The installs reference of day y: the first of Google Play installs, Google Ads first opens, GA4's all first opens
    whose 28-day median (≥ 14 non-null days) is > 0 → (src, y's value, the median); None when there is none."""
    ins = A.get("ins") or {}
    for j, src in ((0, "play"), (1, "fo"), (3, "ga4")):
        vals = [ins[x][j] for x in days_from(y - 28 * DAY, 28) if x in ins and ins[x][j] is not None]
        if len(vals) >= MIN_NORMAL and statistics.median(vals) > 0:
            return src, (ins[y][j] if y in ins else None), statistics.median(vals)
    return None


def _ga4_hole(A, y):
    """S4 third check: GA4's all events of y under half their 28-day median while AdMob's requests of y are not (the whole
    GA4 property sent nothing). Skipped when either series has fewer than 14 days or lacks y."""
    ev, rq = A.get("ev") or {}, A.get("req") or {}
    if y not in ev or y not in rq:
        return False
    pe = [ev[x] for x in days_from(y - 28 * DAY, 28) if x in ev]
    pr = [rq[x] for x in days_from(y - 28 * DAY, 28) if x in rq]
    if len(pe) < MIN_NORMAL or len(pr) < MIN_NORMAL:
        return False
    return 2 * ev[y] < statistics.median(pe) and 2 * rq[y] >= statistics.median(pr)


def daily_status(A, y, now=None):
    """The status of day y (no alarm) → {"d", "res": new|small|wait|nodata|fell|high|ok, "why" (nodata: late | absent |
    none | ga4 | rule | base), "f", "mf", "rf", "ri", "src"}. now None: never `wait` (an old day)."""
    out = {"d": y.isoformat(), "res": None, "f": A["raw_f"].get(y), "mf": None, "rf": None, "ri": None, "src": None}
    if not _old_enough(A, y):
        return dict(out, res="new")
    fv = _fvals(A, days_from(y - 28 * DAY, 28))
    if len(fv) < MIN_NORMAL:
        return dict(out, res="nodata", why="base")
    med = statistics.median(fv)
    out["mf"] = r2(med)
    if med < 20:
        return dict(out, res="small")
    fy = A["raw_f"].get(y)
    if not is_read(A, y):
        if now is not None and now < end_of(y, A.get("tz")) + timedelta(hours=WAIT_H):
            return dict(out, res="wait")
        return dict(out, res="nodata", why="late")
    if fy is None:
        rec = A["recs"].get(y)
        return dict(out, res="nodata", why="none" if isinstance(rec, dict) and rec.get("none") else "absent")
    out["rf"] = r2(fy / med)
    ref = _ref(A, y)
    ri = None if ref is None or ref[1] is None else ref[1] / ref[2]
    if ref is not None:
        out.update(src=ref[0], ri=r2(ri))
    if _ga4_hole(A, y):
        return dict(out, res="nodata", why="ga4")
    if 5 * fy < med and (ri is None or 2 * ref[1] >= ref[2] or 2 * fy * ref[2] < med * ref[1]):
        return dict(out, res="nodata", why="rule")
    return dict(out, res="fell" if 2 * fy < med else "high" if fy > 2 * med else "ok")


# ── the composer ─────────────────────────────────────────────────────────────────────────────────────────────────────
def compose(A, now):
    """One app → its `chk` (module doc / BUILD_SPEC §2.1): {"td", "wk", "w", "upd" (None: no version data), "day"}."""
    td = today(A.get("tz"), now)
    m = check_week(td)
    rels = releases(A["vv"]) if A.get("vv") else None
    upd = None if rels is None else [update_check(A, d, v, now) for d, v in reversed(rels)]
    day = daily_status(A, td - DAY, now)
    nv = next(((d, v) for d, v in reversed(rels or ()) if d >= td - 7 * DAY), None)
    day.update(nv=nv[1] if nv else None, nd=nv[0].isoformat() if nv else None)
    return {"td": td.isoformat(), "wk": m.isoformat(), "w": weekly(A, m), "upd": upd, "day": day}


# ── First open BY APP VERSION (step C, BUILD_SPEC §4.1 + §8): the version store pooled per version ───────────────────
def _tri(x):
    """[first opens, Splash, Home] as three ints (zeros for anything else)."""
    return [gfv._int(x[i]) for i in range(3)] if isinstance(x, (list, tuple)) and len(x) >= 3 else [0, 0, 0]


def _vsum(rows):
    return [sum(r[i] for r in rows) for i in range(3)]


def _vdays(vs, cc, sg, tz):
    """The USABLE days of the version store → ({date: record}, checked, bad). Usable = a data day (no none / young / gone
    stub) read under the current screens `sg`, not marked short (held, or Σ versions' first opens under SHORT × the country
    store's count). Output check: on a day both stores hold whole (unsampled) and settled, |Σ versions' first opens − the
    country store's| ≤ max(20, 2 %); a day that fails is left out and counted in `bad`."""
    ccd = (cc or {}).get("days") or {}
    ref = {k: gfv._int(v["t"][0]) for k, v in ccd.items()
           if isinstance(v, dict) and not v.get("none") and isinstance(v.get("t"), list) and v["t"]}
    use, checked, bad = {}, 0, 0
    for k, rec in ((vs or {}).get("days") or {}).items():
        try:
            d = date.fromisoformat(k)
        except (TypeError, ValueError):
            continue
        if not (isinstance(rec, dict) and not rec.get("none") and isinstance(rec.get("h"), dict) and gfv._funnel(rec)):
            continue
        if rec.get("sg") != sg or gfv.is_short(rec, ref.get(k)):
            continue
        c = ccd.get(k)
        t = c.get("t") if isinstance(c, dict) else None
        if (isinstance(t, list) and len(t) == 3 and all(type(x) is int for x in t) and settled_day(c, d, tz)
                and settled_day(rec, d, tz) and not fc._sampled(c) and not fc._sampled(rec)):
            checked += 1
            if abs(gfv._parts(rec)[0] - t[0]) > max(20, 0.02 * t[0]):
                bad += 1
                continue
        use[d] = rec
    return use, checked, bad


def vers(vs, cc, steps, rels=(), tz=None, after=False, first=None):
    """One app's version store → ({"from", "to", "rows": [...]} | None, checked days, bad days). Rows newest `on` first (ties:
    the higher version first); every number is pooled over the version's MAIN days (≥ 5 % of the day's valid first opens and
    20+, gfv.main_versions) that are usable (_vdays):
      f, s, h = Σ first opens / Splash / Home (the Home funnel by appVersion)   days, last = main days, the newest one
      on = the version's D12-R release day (`rels` [(day, version)], matched as numbers), else its first main day. No release
           and already seen on the screens' first day (`first` (day, versions)) = that day; pre = there on the first day we
           have, so it came ON OR BEFORE `on` (a version that was big, went small and came back is not new)
      st {step: [Splash, step users]} only when EVERY main day holds that step under today's screen class, else absent
      cc {country: [f, s, h]} = the countries that were big on EVERY day with a country read (Dc), summed over Dc; cdays = |Dc|
      rest = the same sums over Dc of the version minus the shown countries ("Other countries"), only with 0 ≤ h ≤ s
      fin = every main day settled-final; smp = the lowest share GA4 read, null = all
    after: the app has step screens — its Home is the page's (HOME_V 2: past Language / Permission); that method is in `sg`, so
    a day still read the old way is never mixed in"""
    sg = fc.sig(steps or {}, after)
    use, checked, bad = _vdays(vs, cc, sg, tz)
    by = {}
    for d in sorted(use):
        for v in gfv.main_versions(use[d]["h"]):
            by.setdefault(v, []).append(d)
    rel = {}
    for d, v in rels:
        try:
            rel.setdefault(vt(v), d)
        except ValueError:
            pass
    d0, old = first or (None, ())
    old = {vt(v) for v in old}
    kcl = {k: gfv.kgroup(steps, k) for k in STEPS if (steps or {}).get(k)}
    rows = []
    for v, ds in by.items():
        recs = [use[d] for d in ds]
        f, s, h = _vsum([_tri(r["h"].get(v)) for r in recs])
        st = {}
        for k, cl in kcl.items():
            if all(isinstance(r.get("st"), dict) and isinstance(r["st"].get(k), dict) and (r.get("kg") or {}).get(k) == cl for r in recs):
                xs = [r["st"][k].get(v) for r in recs]
                st[k] = [sum(gfv._int(x[0]) for x in xs if isinstance(x, (list, tuple)) and len(x) >= 2),
                         sum(gfv._int(x[1]) for x in xs if isinstance(x, (list, tuple)) and len(x) >= 2)]
        dc = [r for r in recs if isinstance(r.get("c"), dict) and isinstance(r["c"].get(v), dict)]
        shown = {}
        if dc:
            big = set.intersection(*[set(r.get("big") or ()) for r in dc])
            shown = {c: _vsum([_tri(r["c"][v].get(c)) for r in dc]) for c in sorted(big)}
        rest = None
        if shown:
            tot = _vsum([_tri(r["h"].get(v)) for r in dc])
            rest = [tot[i] - sum(x[i] for x in shown.values()) for i in range(3)]
            rest = rest if 0 <= rest[2] <= rest[1] else None
        smp = [float(r["smp"]) for r in recs if r.get("smp") is not None]
        on, pre = rel.get(vt(v)), False                      # v is a gfv.VALID name: vt cannot raise
        if on is None:
            on, pre = (d0, True) if vt(v) in old and d0 <= ds[0] else (ds[0], ds[0] == min(use))
        rows.append({"v": v, "on": on.isoformat(), "pre": pre, "last": ds[-1].isoformat(), "days": len(ds), "f": f, "s": s, "h": h,
                     "st": st, "cc": shown, "rest": rest, "cdays": len(dc), "fin": all(r.get("fin") is True for r in recs),
                     "smp": min(smp) if smp else None})
    if not rows:
        return None, checked, bad
    rows.sort(key=lambda r: (r["on"], vt(r["v"]), r["v"]), reverse=True)
    return {"from": min(use).isoformat(), "to": max(use).isoformat(), "rows": rows}, checked, bad


# ── readers (take paths) ─────────────────────────────────────────────────────────────────────────────────────────────
def _gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _months(folder, prefix, since):
    """[path of prefix_YYYY-MM.json.gz, ascending] for the months from since (ISO day) on."""
    pat = re.compile(r"%s_(\d{4}-\d{2})\.json\.gz" % re.escape(prefix))
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    return [os.path.join(folder, f) for f in names if pat.fullmatch(f) and pat.fullmatch(f).group(1) >= since[:7]]


def _screens_days(folder, prefix, since):
    """{day: record} of the screens store: the month files from since on, then recent.json.gz for the days they lack (a day
    in both: the month's record)."""
    out = {}
    for p in _months(folder, prefix, since):
        for ds, rec in (_gz(p).get("days") or {}).items():
            if isinstance(rec, dict) and ds >= since:
                out[ds] = rec
    try:
        recent = _gz(os.path.join(folder, "recent.json.gz")).get("days") or {}
    except (OSError, ValueError):
        recent = {}
    for ds, rec in recent.items():
        if isinstance(rec, dict) and ds >= since:
            out.setdefault(ds, rec)
    return out


def read_versions(folder, since):
    """{day: {version: views}} of the days from `since` (ISO) on from data/ga4_screens/<key>: views of a version = the last
    element of each rV.r row (rows [version, screen, views] or [version, views]) whose version matches \\d+(\\.\\d+)*;
    a day with no valid views is left out."""
    out = {}
    for ds, rec in _screens_days(folder, "ver", since).items():
        rv = rec.get("rV")
        acc = {}
        for row in (rv.get("r") if isinstance(rv, dict) else None) or ():
            if isinstance(row, list) and len(row) >= 2 and isinstance(row[0], str) and type(row[-1]) is int \
                    and VALID_VER.fullmatch(row[0]):
                acc[row[0]] = acc.get(row[0], 0) + row[-1]
        if sum(acc.values()) > 0:
            out[ds] = acc
    return out


def read_events(folder, since):
    """{day: GA4 all events} (the screens store's core files and recent.json.gz: t.ev) from `since` (ISO) on."""
    out = {}
    for ds, rec in _screens_days(folder, "core", since).items():
        t = rec.get("t")
        if isinstance(t, dict) and type(t.get("ev")) is int and t["ev"] >= 0:
            out[ds] = t["ev"]
    return out


def read_requests(folder, since):
    """{day: AdMob requests} from data/version/<key>/<YYYY-MM>.json.gz (the day's `b` rows: [day of month, unit, version,
    requests, …], summed) from `since` (ISO) on."""
    out = {}
    for p in _version_files(folder, since):
        body = _gz(p)
        month = os.path.basename(p)[:7]
        acc = {}
        for row in body.get("b") or ():
            if isinstance(row, list) and len(row) >= 4 and type(row[0]) is int and type(row[3]) is int:
                acc[row[0]] = acc.get(row[0], 0) + row[3]
        for dom, n in acc.items():
            ds = "%s-%02d" % (month, dom)
            if ds >= since:
                out[ds] = n
    return out


def _version_files(folder, since):
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    return [os.path.join(folder, f) for f in names if re.fullmatch(r"\d{4}-\d{2}\.json\.gz", f) and f[:7] >= since[:7]]
