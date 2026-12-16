"""🆕 First open BY APP VERSION — the hourly fetch (step B; GA4_FIRSTOPEN_VER, on by default in the workflows).

The same strict GA4 funnel as fetch.ga4_firstopen (first_open → Splash ≤ 10 min → Home ≤ 60 min), per app per day, broken
down by `appVersion` instead of `date`. No new permission, no new API: the same token, the same `runFunnelReport`
(through gf.App: stream filter, quota gate, call cap, token count), only the breakdown / one step-1 filter differ (probe:
GA4 accepts appVersion in both; Σ versions = the date total).
Per app and day (property time zone):
  1. Home by version → {version: [first_open, splash, home]} (GA4's RESERVED_TOTAL dropped; "(not set)" kept);
  2. each extra screen step the app has (language / permission / intro), splash → step by version → {version: [splash,
     step]}, only for the days from the day after the last screens change that changed that step;
  3. countries: per MAIN version (≥ 5 % of the day's valid-version first opens and ≥ 20) the same Home funnel by country
     with step 1 limited to that version (appVersion EXACT), in groups of ≤ 15 BIG countries (the country store's
     big countries of the 28 days before) → {version: {country: [first_open, splash, home]}}.
Store, private, kept for good: data/ga4_firstopen_ver/<key>.json.gz (+ state.json next to it)
    {"v", "app_id", "package", "property_id", "stream_id", "time_zone",
     "days": {D: {"h": {ver: [F, S, H]}, "st": {step: {ver: [S, X]}}, "c": {ver: {cc: [F, S, H]}} | null (too big for a
                  fresh run), "big": [cc …], "n": versions in the answer, "smp": share GA4 read | null, "fin", "sg": the
                  screens' signature, "kg": {step: sha1(class)[:6]}, "at"}
               | {"none": true, "why": "ga4", "n": empty answers, "fin", "at"}      (gone: asked GONE_CONFIRM times)
               | {"none": true, "why": "young", "at"}}}      (a young empty day's back-off stub: no data, step C never reads it)
A day is stored only whole (a Stop in the middle stores nothing).
Days: from the first day of the country store's newest unbroken run with the CURRENT screens signature (never earlier:
before that the screens were other ones) to yesterday; never a day the First open store counts 0 first opens. Per app and
run: at most MAX_CALLS calls and TOKENS_RUN tokens (the property's last tokens per call × the calls a day needs must fit;
the first day of a run always starts). Due order: the days AT_RISK_DAYS or more old without a record (GA4 deletes the oldest
next) · yesterday, once the property's clock is LATE_HOURS past its end · days read before the final lag, now final · short
days read again · the rest, oldest first. A day too big for even a fresh run (countries included) is stored without
countries ("c": null) and counted.
Guards, as the country store's (fetch.ga4_firstopen_cc): an empty answer for a day younger than AT_RISK_DAYS stores a back-off
stub ("young": asked again REFRESH_HOURS later, at once from AT_RISK_DAYS on); an older one is "gone" only after GONE_CONFIRM
empty answers; the final read of a day read before whose
answer collapsed (or came back empty) keeps the earlier read, final, marked "ho"; a final day whose Σ versions' first opens
are under SHORT × the country store's count of the day (REF_MIN or more) is read again with a doubling wait, at most RR_MAX
times, and the new answer replaces it only when it is better (no part under the most the day ever held beyond GA4's noise).
Properties run side by side (each has its own quota); the property whose apps waited longest first.
The Home step is "past the steps" (17 Dec 2026), as in the First open and country stores: for an app with step screens
(language / intro / permission — the main store's union, ga4_firstopen.after_of) the Home funnel alternates Home / step /
Home … and the Home is the users who END on the Home (gf.home_rows → final_home, per version and per country; a total
over values is the sum of the values' Homes). The extra-step funnels ("st") stay as they were. Every record read carries
"hv": 2 and "sg" = fc.sig(steps, after) (the method marker). The days read before (a funnel record with no "hv", in an app
with step screens, read with today's Splash / Home classes) are read again AFTER every normal read of the run, newest first, inside the run's own MAX_CALLS /
TOKENS_RUN, none while an hourly quota bucket of the property is under HOUR_KEEP, each day RS_MAX tries REFRESH_HOURS apart
("rs", "rsat"). A re-read GA4 answers empty / gone / with its first opens collapsed — or SHORT where the old record was
not — keeps the old record (never "ho": the migration makes no held or short day); any other answer replaces it. The run
follows the country store: a country day still on the old method (no "hv") stops the run there, until the country store
has read it again or gave up (RS_MAX tries: then it is skipped like a day with no country).
Known limits (as the country store's): GA4 pins a step to the FIRST matching event, so a Home or step later than the probe
gap (300 s / 3600 s) is read at that gap (a small bound, measured with the order probe); a user with 4 or more Home / step rounds is cut at 3 (small, measured the same way); a step first opened more than 5 minutes after the Home counts as Home (by design).
Never raises; never prints (log_line: counts only).
"""
import hashlib
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import ga4_final
from .. import ga4_probe
from ..db import write_json_gz_stable
from . import ga4
from . import ga4_audience as gaud
from . import ga4_firstopen as gf
from . import ga4_firstopen_cc as fc
from . import ga4_uninstall as gu

DIR = "ga4_firstopen_ver"
STORE_V = 1
DIM = "appVersion"
RT = fc.RT
EXTRA = ("language", "permission", "intro")     # the First open store's extra steps (splash → step)
GROUP = gf.CHUNK                                # GA4's funnel breakdown returns at most 15 values per call
MAX_CALLS = 20                                  # per app per run
TOKENS_RUN = 2100                               # … and tokens per app per run (the property's hourly bucket is 40,000)
TPC_DEFAULT = 50                                # tokens per call before this property has shown its own
BUDGET_SEC = 120
WORKERS = 10                                    # properties side by side
RETRY_HOURS = 3.0
LATE_HOURS = 4                                  # yesterday is read once the property's clock is this far past its end
MAIN_SHARE, MAIN_MIN = 0.05, 20                 # a main version: this share of the day's valid first opens, this many
BIG_MIN, BIG_DAYS, BIG_WINDOW = 100, 14, 28     # a big country: mean first opens ≥ BIG_MIN over ≥ BIG_DAYS of BIG_WINDOW
VALID = re.compile(r"^\d+(\.\d+)*$")            # a real version name ("(not set)" and the like are not)
# the country store's guards, the same numbers
FINAL_LAG = ga4_final.lag(3)                    # GA4_FINAL_DAYS, at least 3 (== the country store's)
AT_RISK_DAYS, GONE_CONFIRM = fc.AT_RISK_DAYS, fc.GONE_CONFIRM
SHORT, REF_MIN, NOISE, SAMPLED_NOISE = fc.SHORT, fc.REF_MIN, fc.NOISE, fc.SAMPLED_NOISE
RR_MAX, REFRESH_HOURS = fc.RR_MAX, fc.REFRESH_HOURS
RS_MAX, HOUR_KEEP = fc.RS_MAX, fc.HOUR_KEEP     # the Home re-reads: tries per day, the quota share that must be left


# ── the requests (also the probe's) ─────────────────────────────────────────────────────────────────────────────────
def version_body(steps, k, day, after=None):
    """splash → step k funnel (k = "home" or an extra step) for ONE day, by appVersion. The Home funnel alternates with
    `after` (the app's step screens, gf.after_of); an extra step's funnel never does."""
    return gf.funnel_body(steps["splash"], steps[k], day, day, DIM, after=(after or None) if k == "home" else None)


def country_group_body(steps, day, ccs, version, after=None):
    """The country store's group call + step 1 limited to one appVersion (EXACT)."""
    b = fc.group_body(steps, day, ccs, after)
    b["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"].append(
        {"funnelFieldFilter": {"fieldName": DIM, "stringFilter": {"matchType": "EXACT", "value": version}}})
    return b


def split(j):
    """A funnel answer, either shape (gf.home_rows) → ({value: [first_open, splash, step]} without RT, RT row [3], sampling).
    The step is the Home past the steps for the alternating Home funnel (an extra step's funnel has one step)."""
    rows = gf.home_rows(gf.parse_table(j))
    return {v: r[:3] for v, r in rows.items() if v != RT}, rows.get(RT, [0, 0, 0, 0])[:3], gf.sampling(j)


# ── what a day needs ────────────────────────────────────────────────────────────────────────────────────────────────
def _int(v):
    return fc._int(v)


def kgroup(steps, k):
    """The short fingerprint of step k's screen class a day's `kg` holds (step C compares it with today's)."""
    return hashlib.sha1(str(steps[k]).encode("utf-8")).hexdigest()[:6]


def _funnel(rec):
    return isinstance(rec, dict) and not rec.get("none") and any(_parts(rec))


def _young(rec):
    """The back-off stub of a young day GA4 answered empty."""
    return isinstance(rec, dict) and bool(rec.get("none")) and rec.get("why") == "young"


def _parts(rec):
    """A stored day's (first opens, splash, home) summed over its versions; zeros for a day with no funnel."""
    h = rec.get("h") if isinstance(rec, dict) and not rec.get("none") else None
    out = [0, 0, 0]
    for v in (h or {}).values():
        if isinstance(v, (list, tuple)):
            for i in range(min(3, len(v))):
                out[i] += _int(v[i])
    return tuple(out)


def run_from(cc, sg):
    """The first day of the country store's newest unbroken run read with the current screens signature `sg`: from the
    newest day it holds a funnel for under `sg`, back while the days are funnels under `sg` (a day GA4 named no country
    for is a day nobody installed, nor is a day kept on the old Home method: it does not break the run, nor start it).
    None: no such run."""
    days = (cc or {}).get("days") or {}
    kept_old = lambda v: not v.get("hv") and _int(v.get("rs")) >= RS_MAX    # read again RS_MAX times, still the old method
    newest = max((k for k, v in days.items() if isinstance(v, dict) and not v.get("none") and any(v.get("t") or [])
                  and v.get("sg") == sg), default=None)
    if newest is None:
        return None
    d, first = gu._d(newest), gu._d(newest)
    while True:
        d -= timedelta(days=1)
        v = days.get(d.isoformat())
        if not isinstance(v, dict) or fc.is_gone(v):
            return first
        if v.get("none") or kept_old(v):
            continue
        if v.get("sg") != sg or not any(v.get("t") or []):
            return first
        first = d


def step_from(main, steps):
    """{step: its first day}: the day after the last screens change (the First open store's steps_changed) that changed it."""
    ch = sorted((e for e in (main or {}).get("steps_changed") or [] if isinstance(e, dict) and e.get("at")
                 and isinstance(e.get("from"), dict)), key=lambda e: str(e["at"]))
    out = {}
    for e in ch:                                        # oldest first: the last entry whose step differs from today's
        for k in EXTRA:                                 # is the last change of that step
            if e["from"].get(k) != steps.get(k):
                out[k] = gu._d(e["at"]) + timedelta(days=1)
    return out


def big_countries(cc, day):
    """The big countries of `day`: Σ first opens over the country store's usable days among day − 28 … day − 1 ≥ 100 × their
    count (the count at least 14) → [cc …], the biggest first. No store / too few days: none."""
    days = (cc or {}).get("days") or {}
    n, tot = 0, {}
    for i in range(1, BIG_WINDOW + 1):
        v = days.get((day - timedelta(days=i)).isoformat())
        if isinstance(v, dict) and not v.get("none") and any(v.get("t") or []):
            n += 1
            for c, x in (v.get("c") or {}).items():
                if isinstance(x, (list, tuple)) and x:
                    tot[c] = tot.get(c, 0) + _int(x[0])
    if n < BIG_DAYS:
        return []
    return sorted((c for c, s in tot.items() if s >= BIG_MIN * n), key=lambda c: (-tot[c], c))


def main_versions(h):
    """The day's main versions: valid names with ≥ 5 % of the valid ones' first opens and MAIN_MIN or more → [v …], biggest
    first."""
    valid = {v: x[0] for v, x in h.items() if VALID.match(v)}
    tot = sum(valid.values())
    return sorted((v for v, f in valid.items() if f >= MAIN_MIN and f >= MAIN_SHARE * tot), key=lambda v: (-valid[v], v))


class Meter:
    """The app's call and token budget for this run: tokens per call = what this property last showed (prop["tpc"]), else
    TPC_DEFAULT."""

    def __init__(self, ga, prop):
        self.ga, self.prop = ga, prop

    def call(self, body):
        t0 = self.ga.tok
        j = self.ga.funnel(body)
        if self.ga.tok > t0:
            self.prop["tpc"] = self.ga.tok - t0
        return j

    def est(self):
        return self.prop.get("tpc") or TPC_DEFAULT

    def fresh(self, n):
        """n calls fit a whole fresh run."""
        return n <= MAX_CALLS and n * self.est() <= TOKENS_RUN

    def fits(self, n):
        """n more calls fit what is left of this run."""
        return self.ga.calls + n <= MAX_CALLS and self.ga.tok + n * self.est() <= TOKENS_RUN


def _min(a, b):
    return b if a is None else a if b is None else min(a, b)


def read_day(ga, prop, steps, day, ks, big, today, now_iso, prev=None, first=False, after=None):
    """One day → its record (GA4 empty for a day too young to be gone: the "young" back-off stub). Raises Stop (the day is
    then not kept). first: the first day of the run (its token fit is waived: a run always reads one). after: the app's
    step screens (the Home funnel alternates)."""
    m = Meter(ga, prop)
    h, _, smp = split(m.call(version_body(steps, "home", day, after)))
    if not any(sum(v[i] for v in h.values()) for i in range(3)):
        if (today - day).days < AT_RISK_DAYS:
            return {"none": True, "why": "young", "at": now_iso}
        return {"none": True, "why": "ga4", "n": (_int(prev.get("n")) or 1) + 1 if fc.is_gone(prev) else 1, "fin": True,
                "at": now_iso}
    mains = main_versions(h) if big else []
    groups = -(-len(big) // GROUP)
    full = len(ks) + len(mains) * groups
    c = {} if not (big and mains) else None
    if big and mains and m.fresh(1 + full):
        if not m.fits(full):                            # (a run's first day: tokens spent = this one call = est, so it fits)
            raise gf.Stop("tokens")                     # fits a fresh run, not what is left: not kept, next run
        c = {}
    elif not (first or m.fits(len(ks))):
        raise gf.Stop("tokens")
    st, kg = {}, {}
    for k in ks:
        x, _, s = split(m.call(version_body(steps, k, day)))
        st[k] = {v: [r[1], r[2]] for v, r in x.items()}
        kg[k] = kgroup(steps, k)
        smp = _min(smp, s)
    if c is not None:
        for v in mains:
            c[v] = {}
            for i in range(0, len(big), GROUP):
                grp = big[i:i + GROUP]
                t, _, s = split(m.call(country_group_body(steps, day, grp, v, after)))
                smp = _min(smp, s)
                for cc in grp:
                    c[v][cc] = t.get(cc, [0, 0, 0])
    return {"h": h, "st": st, "c": c, "big": list(big), "n": len(h), "smp": smp, "fin": (today - day).days >= FINAL_LAG,
            "sg": fc.sig(steps, after), "hv": gf.HOME_V, "kg": kg, "at": now_iso}


# ── guards (the country store's, on Σ versions) ────────────────────────────────────────────────────────────────────
def _idx(new, old):
    """The parts two answers compare by: the first opens always; splash / home only under the same screens ("sg")."""
    same = isinstance(new, dict) and isinstance(old, dict) and bool(new.get("sg")) and new.get("sg") == old.get("sg")
    return [0, 1, 2] if same else [0]


def collapsed(new, old):
    """GA4's final answer against the day's own earlier read: a part under SHORT × the same part there (REF_MIN or more)."""
    n, o = _parts(new), _parts(old)
    return any(o[i] >= REF_MIN and n[i] < SHORT * o[i] for i in _idx(new, old))


def _floor(rec):
    p = list(_parts(rec))
    pm = rec.get("pm") if isinstance(rec, dict) else None
    return [max(a, _int(b)) for a, b in zip(p, pm)] if isinstance(pm, list) and len(pm) == 3 else p


def _noisy(new, old):
    return fc._sampled(new) or fc._sampled(old) or bool(isinstance(old, dict) and old.get("pms"))


def is_short(rec, ref):
    """A final stored day GA4 answered collapsed: held ("ho"), or Σ versions' first opens under SHORT × ref (the country
    store's count of the day; judged at REF_MIN or more)."""
    if not _funnel(rec) or not rec.get("fin"):
        return False
    if rec.get("ho"):
        return True
    return isinstance(ref, (int, float)) and ref >= REF_MIN and _parts(rec)[0] < SHORT * ref


def better(new, old):
    """GA4's new answer of a short day takes the stored day's place: no compared part under the most the stored day ever
    held beyond GA4's noise (NOISE, SAMPLED_NOISE for a sampled answer, or 1 user), and one is bigger — or the stored day
    is a held one and this is the final answer it waited for."""
    if not _funnel(new):
        return False
    idx, n, o, f = _idx(new, old), _parts(new), _parts(old), _floor(old)
    tol = SAMPLED_NOISE if _noisy(new, old) else NOISE
    if any(n[i] < f[i] - max(1, tol * f[i]) for i in idx):
        return False
    return any(n[i] > o[i] for i in idx) or bool(old.get("ho"))


def _best(new, old):
    """The "pm" the new answer takes over: the most each part ever held (None when it holds it all itself)."""
    n, f, idx = _parts(new), _floor(old), _idx(new, old)
    pm = [max(n[i], f[i]) if i in idx else n[i] for i in range(3)]
    return pm if pm != list(n) else None


def short_due(store, frm, today, now, ref):
    """The short days to read again this run, oldest first: final, younger than AT_RISK_DAYS, fewer than RR_MAX tries, their
    last try or answer rr_wait hours ago or more."""
    fin_edge, ref, out = today - timedelta(days=FINAL_LAG), ref or {}, []
    for k, v in (store.get("days") or {}).items():
        d = gu._d(k)
        if (frm <= d <= fin_edge and (today - d).days < AT_RISK_DAYS and is_short(v, ref.get(k))
                and _int(v.get("rr")) < RR_MAX and gu._hours_since(v.get("rat") or v.get("at"), now) >= fc.rr_wait(v)):
            out.append(d)
    return sorted(out)


def reread_due(store, steps, frm, today, now, after):
    """The days read on the old Home method (a funnel record with no "hv") to read again — only in an app with step screens
    (`after`; without, the old method is the new one), read with TODAY's Splash / Home classes (old-style "sg" of `steps`:
    a day read with other classes stays as it was), from `frm` on (the run's days), final (the younger ones are the normal
    reads'), fewer than RS_MAX tries, the last one REFRESH_HOURS ago or more ("rsat"); newest first."""
    if not after:
        return []
    fin_edge, sg = today - timedelta(days=FINAL_LAG), fc.sig(steps)
    return sorted((gu._d(k) for k, v in (store.get("days") or {}).items()
                   if frm <= gu._d(k) <= fin_edge and _funnel(v) and not v.get("hv") and v.get("sg") == sg
                   and _int(v.get("rs")) < RS_MAX
                   and gu._hours_since(v.get("rsat"), now) >= REFRESH_HOURS), reverse=True)


def old_left(store, after):
    """The days of an app with step screens still on the old Home method (the log's "old method left")."""
    if not after:
        return 0
    return sum(1 for v in ((store or {}).get("days") or {}).values() if _funnel(v) and not v.get("hv"))


def due(store, frm, today, now, zero=(), ref=None, tz="UTC"):
    """The days to read this run, in order, all from `frm` to yesterday and never one in `zero`: the days AT_RISK_DAYS or more
    old without a record (or gone, not yet confirmed: asked again REFRESH_HOURS after the last answer), oldest first ·
    yesterday, once the property's clock is LATE_HOURS past its end · the days read before they were final, now final ·
    the short days read again · the other days without a record, oldest first."""
    days, yday = store.get("days") or {}, today - timedelta(days=1)
    fin_edge = today - timedelta(days=FINAL_LAG)
    span, d = [], frm
    while d <= yday:
        if d.isoformat() not in zero:
            span.append(d)
        d += timedelta(days=1)
    age = lambda x: (today - x).days
    late = ((now.astimezone(ZoneInfo(tz)).replace(tzinfo=None) - datetime.combine(today, datetime.min.time()))
            >= timedelta(hours=LATE_HOURS))
    gone = [x for x in span if fc.is_gone(days.get(x.isoformat())) and _int(days[x.isoformat()].get("n") or 1) < GONE_CONFIRM
            and gu._hours_since(days[x.isoformat()].get("at"), now) >= REFRESH_HOURS]
    miss = [x for x in span if x.isoformat() not in days or _young(days[x.isoformat()]) and (
        age(x) >= AT_RISK_DAYS or gu._hours_since(days[x.isoformat()].get("at"), now) >= REFRESH_HOURS)]
    out = ([x for x in sorted(miss + gone) if age(x) >= AT_RISK_DAYS]
           + ([yday] if yday in miss and late else [])
           + [x for x in span if _funnel(days.get(x.isoformat())) and not days[x.isoformat()].get("fin") and x <= fin_edge]
           + short_due(store, frm, today, now, ref)
           + [x for x in miss if age(x) < AT_RISK_DAYS and x != yday])
    return out                                          # (the five lists share no day)


def step_app(ga, prop, store, steps, main, cc, today, now, tz="UTC", tally=None, after=None):
    """One app's run on its store → "fetched" / "fresh" / "deferred" (days due, none fit this run). Raises Stop (the days read
    so far are kept): the property's quota floor or the run's clock. The run's own end (MAX_CALLS / TOKENS_RUN) is not a Stop:
    the days left wait for the next run. tally: {"held", "reread", "healed", "no_c", "unfin", "rehome"} counted into.
    after: the app's step screens (gf.after_of(main)): the Home funnel alternates, and the days read on the old Home method
    are read again after the normal reads (reread_due), inside the same call / token caps."""
    now_iso = gu._now_iso(now)
    tally = {} if tally is None else tally
    days = store.setdefault("days", {})
    for k, v in days.items():                           # a day kept final under a shorter lag (GA4_FINAL_DAYS raised)
        if isinstance(v, dict) and v.get("fin") and not v.get("ho") and (today - gu._d(k)).days < FINAL_LAG:
            days[k] = dict(v, fin=False)
            tally["unfin"] = tally.get("unfin", 0) + 1
    frm = run_from(cc, fc.sig(steps, after))
    if frm is None:
        return "fresh"
    zero = {k for k, v in (main.get("days") or {}).items() if isinstance(v, dict) and "first_open" in v
            and not _int(v["first_open"])}
    ref = {k: _int(v["t"][0]) for k, v in ((cc or {}).get("days") or {}).items()
           if isinstance(v, dict) and not v.get("none") and v.get("t")}
    kfrom = step_from(main, steps)
    todo = due(store, frm, today, now, zero, ref, tz)
    redo = [d for d in reread_due(store, steps, frm, today, now, after) if d not in set(todo)]   # (a day read normally is read new)
    rr, did, blocked = set(short_due(store, frm, today, now, ref)), False, False
    for d in todo + redo:
        k = d.isoformat()
        old = d in redo                                 # the Home re-read of a day on the old method
        if old and gu._hour_low((prop or {}).get("quota"), HOUR_KEEP):
            break                                       # (they come last: nothing normal is left behind)
        prev = orig = days.get(k)
        ks = [x for x in EXTRA if steps.get(x) and (x not in kfrom or d >= kfrom[x])]
        big = big_countries(cc, d)
        need = 1 + len(ks) + 2 * -(-len(big) // GROUP)
        m = Meter(ga, prop)
        if not m.fresh(need):
            need = 1 + len(ks)
        first = ga.calls == 0
        if not (first or m.fits(need)):
            blocked = True
            break
        short = d in rr                                 # a short day: GA4's new answer only if it is better
        if short:
            days[k] = prev = dict(prev, rat=now_iso)    # the try's time first: one a Stop cuts waits too
        try:
            rec = read_day(ga, prop, steps, d, ks, big, today, now_iso, prev, first, after)
        except gf.Stop as e:
            if str(e) not in ("tokens", "calls"):       # the run's own end: the day waits for the next run
                raise
            if short:
                days[k] = orig
            blocked = True
            break
        if old:
            tally["rehome"] = tally.get("rehome", 0) + 1
            did = True
            r = ref.get(k)                              # empty / gone / collapsed / shorter than the old one: it stays
            if rec.get("none") or collapsed(rec, prev) or (is_short(rec, r) and not is_short(prev, r)):
                days[k] = dict(prev, rs=_int(prev.get("rs")) + 1, rsat=now_iso)
            else:
                days[k] = rec
                tally["no_c"] = tally.get("no_c", 0) + (rec.get("c") is None)
        elif short:
            n = _int(prev.get("rr")) + 1
            if better(rec, prev):
                rec["rr"] = n
                pm = _best(rec, prev)
                if pm:
                    rec["pm"] = pm
                    if _noisy(rec, prev):
                        rec["pms"] = 1
                days[k] = rec
                tally["healed"] = tally.get("healed", 0) + (not is_short(rec, ref.get(k)))
            else:
                days[k] = dict(prev, rr=n)                  # (prev carries this try's "rat")
            tally["reread"] = tally.get("reread", 0) + 1
            did = True
        elif _funnel(prev) and (rec.get("none") or collapsed(rec, prev)):    # prev: due() lists a funnel day only when it
            days[k] = dict(prev, fin=True, ho=1, rat=now_iso)   # is not final yet and FINAL_LAG old. The final answer
            tally["held"] = tally.get("held", 0) + 1            # collapsed: the earlier read stays, final
            did = True
        else:
            days[k] = rec
            tally["no_c"] = tally.get("no_c", 0) + (rec.get("c") is None and not rec.get("none"))
            did = did or rec.get("why") != "young"
    return "fetched" if did else "deferred" if blocked else "fresh"


# ── store and state ─────────────────────────────────────────────────────────────────────────────────────────────────
def store_path(data_dir, app_id):
    return os.path.join(data_dir, DIR, gu.file_key(app_id) + ".json.gz")


def load_store(path):
    s = gu.load_store(path)
    return s if isinstance(s, dict) and s.get("v") == STORE_V else None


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


def _n_days(store):
    """The days a store holds, the back-off stubs of young empty days not counted."""
    return sum(not _young(v) for v in (store.get("days") or {}).values())


COUNTS = ("selected", "fetched", "fresh", "no_steps", "failed", "deferred", "days", "no_c", "held", "reread", "calls",
          "tokens", "rehome", "old")


def _workers():
    try:
        return max(1, int(os.getenv("GA4_FIRSTOPEN_VER_WORKERS") or WORKERS))
    except ValueError:
        return WORKERS


def refresh_all(cfg, data_dir, apps, now=None, clock=time.monotonic, budget=BUDGET_SEC, workers=None):
    """Every selected app with a First open store → {"counts", "apps": {app id: fetched|fresh|no_steps|failed|deferred}};
    workers: properties side by side. Never raises; never prints."""
    now = now or datetime.now(timezone.utc)
    t0 = clock()
    gf.clamps(reset=True)                               # (final_home clamps of this stage: counted, named in log_line)
    counts = dict.fromkeys(COUNTS, 0)
    out = {"counts": counts, "apps": {}}
    lock = threading.Lock()
    try:
        state = load_state(data_dir)
        ust = gu.load_state(data_dir)
        routes = ust["routes"].get("by_package") or {}
        tokens, _ = ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": cfg.get("refresh_tokens") or "",
                                            "GA4_REFRESH_TOKEN": cfg.get("refresh_token") or ""})
        owner_rt, access = dict(tokens), {}
        now_iso = gu._now_iso(now)

        def over():
            return "budget" if clock() - t0 >= budget else None
        by_prop, mains, counted = {}, {}, set()      # (every app with a store: its old-method days counted, read or not)
        for a in apps:
            if a.get("same_as") or not a.get("package"):
                continue
            counts["selected"] += 1
            aid = a["app_id"]
            main = gf.load_store(gf.store_path(data_dir, aid))
            r = routes.get(a["package"])
            if not main or not r:
                continue
            mains[aid] = main
            steps = main.get("steps") or {}
            if not steps.get("splash") or not steps.get("home"):
                out["apps"][aid] = "no_steps"
                continue
            st = state["fetch"].setdefault(aid, {})
            if st.get("fail") and gu._hours_since(st.get("last_try"), now) < RETRY_HOURS:
                out["apps"][aid] = "failed"
                continue
            owner = r.get("owner")
            if owner not in access:
                try:
                    access[owner] = (ga4.access_token(cfg["client_id"], cfg["client_secret"], owner_rt[owner])
                                     if owner in owner_rt else None)
                except Exception:
                    access[owner] = None
            by_prop.setdefault(r["property_id"], []).append((a, st, r, steps, main))
        for xs in by_prop.values():                     # the app that waited longest goes first (no turn yet = first)
            xs.sort(key=lambda t: (t[1].get("turn") or "", t[0]["app_id"]))
        order = sorted(by_prop, key=lambda p: (min(t[1].get("turn") or "" for t in by_prop[p]), p))

        def one_prop(pid):
            prop = {"quota": None, "stop": None}
            for a, st, r, steps, main in by_prop[pid]:
                aid = a["app_id"]
                if over() or prop["stop"]:
                    with lock:
                        st["deferred"] = True
                        out["apps"][aid] = "deferred"
                    continue
                tok = access.get(r.get("owner"))
                if not tok:
                    with lock:
                        st.update(last_try=now_iso, fail="auth")
                        out["apps"][aid] = "failed"
                    continue
                tz = main.get("time_zone") or (ust["tz"].get(pid) or "UTC")
                today = now.astimezone(ZoneInfo(tz)).date()
                path = store_path(data_dir, aid)
                store = load_store(path) or {"v": STORE_V}
                n0, tally = _n_days(store), {}
                cc = fc.load_store(fc.store_path(data_dir, aid))
                ga = gf.App(tok, pid, r["stream_id"], prop, over=over, max_calls=MAX_CALLS)
                try:
                    res = step_app(ga, prop, store, steps, main, cc, today, now, tz, tally, gf.after_of(main))
                    upd = dict(last_try=now_iso, fail=None)
                    if res == "fetched":
                        upd["last_ok"] = now_iso
                except gf.Stop:
                    res, upd = "deferred", {"deferred": True}
                except Exception as e:
                    res, upd = "failed", dict(last_try=now_iso, fail=gu._fail_kind(e))
                if ga.calls or tally.get("reread") or tally.get("held") or tally.get("unfin") or tally.get("rehome"):
                    store.update(v=STORE_V, app_id=aid, package=a["package"], property_id=pid,
                                 stream_id=r["stream_id"], time_zone=tz)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    write_json_gz_stable(path, store)
                with lock:
                    if res != "deferred":
                        st.pop("deferred", None)
                    st.update(upd)
                    st["turn"] = now_iso                # it had its turn (a cut-off app goes last next time too)
                    st["key"] = gu.file_key(aid)
                    out["apps"][aid] = res
                    counts["calls"] += ga.calls
                    counts["tokens"] += ga.tok
                    counts["days"] += max(0, _n_days(store) - n0)
                    for key in ("no_c", "held", "reread", "rehome"):
                        counts[key] += tally.get(key, 0)
                    counts["old"] += old_left(store, gf.after_of(main))
                    counted.add(aid)

        with ThreadPoolExecutor(max_workers=max(1, workers or _workers())) as ex:
            list(ex.map(one_prop, order))
        save_state(data_dir, state)
        for aid, main in sorted(mains.items()):         # the apps not read this run (deferred, failed, no screens): their
            if aid not in counted:                      # old-method days stay counted — never a silent 0
                try:
                    counts["old"] += old_left(load_store(store_path(data_dir, aid)), gf.after_of(main))
                except Exception:
                    continue
    except Exception as e:                              # a bug here must never cost the build
        out["error"] = type(e).__name__
    counts["clamped"] = gf.clamps()                     # (read once, after the properties' threads joined)
    for v in out["apps"].values():
        if v in counts:
            counts[v] += 1
    return out


def log_line(status):
    """The build log's ONE line for this step — counts only."""
    c = (status or {}).get("counts") or {}
    return ("ga4 first open by version: apps %d, fetched %d, fresh %d, no screens %d, failed %d, deferred %d, new days %d, "
            "no countries %d, held %d, short read again %d, calls %d, tokens %d, home re-read %d, old method left %d%s%s"
            % tuple([gaud._int(c.get(k)) for k in COUNTS] + [(", clamped %d" % c["clamped"]) if gaud._int(c.get("clamped")) else "",
                                                             (", error " + status["error"])
                                                             if (status or {}).get("error") else ""]))
