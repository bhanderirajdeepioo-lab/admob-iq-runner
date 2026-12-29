"""📈 eCPM — the FIRST SESSION against the returning ones, the hourly fetch (owner, 2 Nov 2026: "user ke first session ka
ecpm and second session ka ecpm dono ka difference chahiye taki pata chale ki first session me new user me ecpm dikkat he ya
old user me"; "ecpm first and returning session ke liye ad unit wise mil sakta he?" — yes): GA4's newVsReturning ("new" =
the user's first session, "returning" = session 2 on) with the ad revenue and impressions, per app per day, by ad unit and by
country. Measured (ga4_nvr_probe, 2 Nov 2026, 28 days): accepted on all 28 apps, every split tied to the read without it
(revenue 1.00; the biggest app's ad-unit split 0.95 of the impressions).

THREE reads a range [a, b] (READS; PARTS = the ones made, in this order), pinned to the app's Android stream
(ga4.Ga4App), every row paged (USD):
  u   date × newVsReturning × adFormat × adUnitName → totalAdRevenue, eventCount   (eventName == ad_impression)
  c   date × newVsReturning × countryId             → totalAdRevenue, eventCount   (eventName == ad_impression)
  s   date × newVsReturning                         → sessions, activeUsers
  a   date × newVsReturning                         → totalAdRevenue, eventCount   (eventName == ad_impression) — the
      WHOLE app-level read (no country): fetch.ga4_nvr_paid's only (its yardstick, below); this store never makes it
  uc  "u" by countryId too, the countries added up: only the lone read of a day whose "u" was short (the tie check, below)
The impressions are the ad_impression EVENTS (eventCount): measured 3 Nov 2026 (ga4_nvrcc_probe), equal to
publisherAdImpressions on the country read, but whole on the ad unit reads where publisherAdImpressions is not (the
biggest app's ad unit read lost a part of its impressions — and its eCPMs read high).
GA4's standard reports keep these aggregates for the property's whole life.

Store, kept for good: data/ga4_nvr/<key>.json.gz (private repo)
    {"v", "app_id", "package", "property_id", "stream_id", "time_zone", "recent_at", "upto" (only while a catch-up is cut:
     the last day it read),
     "days": {YYYY-MM-DD: {"u": [[nvr, format, ad unit, revenue, impressions], …], "c": [[nvr, cc, revenue, impressions], …],
                           "s": [[nvr, sessions, users], …], "a": [[nvr, revenue, impressions], …] (an instance with
                           "a" in PARTS)}}     (nvr: "n" new · "r" returning · "x" not set; [] = nothing)
     "mark": {YYYY-MM-DD: "s" (a read of the day came from a GA4 sample) | "t" (subject to thresholding)},
     "rr": {YYYY-MM-DD: 1} (a final day read once more alone for its sampled mark),
     "rt": {YYYY-MM-DD: 1} (a final day whose ad-unit read was SHORT of its country read: "u" read once more alone),
     "rq": {YYYY-MM-DD: [times, last read]} (a final day REREAD named, read again alone — once a day while named),
     "mp": {YYYY-MM-DD: {"u" | "c" | "s": "s" | "t"}} (EACH read's own flag; {} = all three whole; "mark" = "s" when any
           read was sampled, else "t" when any was thresholded — the Breakeven card's day 1 reads only "c"'s own),
     "backfill": {"oldest": the oldest day read, "done": reached the app's history start}}
Per app and run (at most MAX_CALLS calls; the property's quota floors as the Audience fetch's; the run's budget):
  * every REFRESH_HOURS the last RECENT_DAYS days (today … FINAL_LAG days back: GA4 still adds to them; the day turning
    FINAL_LAG old gets its final read here) — replaced whole; the days a longer outage left unread or not final are
    read first, oldest first, CHUNK_DAYS at a time and apart from the window (GA4 samples a range that still changes);
  * a day that left that window still marked "s" (GA4 sampled the still-changing range — a busy app's raw events) is read
    once more ALONE when final, newest first (whole from GA4's daily tables), "rr": {day: 1} keeping it from being asked
    twice (one that stays sampled keeps its mark); a day marked before the store kept each read's own flag ("mp") is
    read alone once more too, to learn them;
  * the backfill: CHUNK_DAYS at a time, newest first, from the day before the recent window back to the app's history
    start (the Uninstall store's). Days older than RECENT_DAYS are final in GA4 (their last read was FINAL_LAG days on),
    then any day the history still lacks (a hole, a history start that moved back), the stored days left as they are.
    A final day is not always WHOLE: on a busy app GA4 can fold a part of a day's ad units into its "(other)" row (seen in the
    same split read without the eventName filter), which that filter drops — less revenue, fewer rows, no sampling
    or thresholding flag (found 16 Nov 2026 on the first backfill chunk's newest days). So
  * the tie check, on every final day the store has: the ad-unit read's revenue against the country read's, new and
    returning apart. More than U_TOL short (u_short) → its ad units are read once more ALONE, newest first, within
    MAX_CALLS, "rt": {day: 1} keeping it from being asked twice. That read is "uc": by country too, GA4 answers from its
    raw events — sampled, but near whole (one day alone: ga4_nvrcc_probe, 3 Nov 2026; such short days: ga4_nvr_uc's
    store, 29 Dec 2026) —, while it can give the plain split from the same folded table again;
  * a part of PARTS a stored day lacks (an instance's PARTS grew: fetch.ga4_nvr_paid's "a", 11 Dec 2026) is read ALONE
    for those days, CHUNK_DAYS at a time, newest first — before the backfill, so a day read alone keeps every part.
A day read again ALONE (the sampled-mark read, REREAD's, the tie check's) keeps each stored part unless the new one is
better — whole > thresholded > sampled — except the country copy "c" of an instance that reads "a": where the stored copy
is OFF its whole read (copy_gap over CPY_TOL), the copy closer to the whole read wins, whatever its flag (owner, 8 Dec
2026: "jab tak data na aa jaye pura tab tak vo date final kyu hui ?" — a whole-flagged copy GA4 got wrong must not outrank
a copy that agrees with GA4's whole read). The ad units "u" the same way against the country copy: where one of
the two is short of it (u_short), the closer one wins (u_off), even a sampled one.
Switched by GA4_NVR. Never raises; never prints (log_line: counts only). A second instance of this module
(fetch.ga4_paid.instance: its own globals — APP, NAME, DIR, PARTS and its knobs) runs this same code on a store of its
own: fetch.ga4_nvr_paid, the "c" read of Google Ads users only.
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import ga4_final
from .. import ga4_probe
from ..db import write_json_gz_stable
from . import ga4
from . import ga4_audience as gaud
from . import ga4_firstopen as gf
from . import ga4_uninstall as gu

DIR = "ga4_nvr"
APP = None                          # the GA4 client's class (None: ga4_firstopen.App) — a second instance of this
#                                     module (fetch.ga4_paid.instance) sets its own: fetch.ga4_nvr_paid's holds every
#                                     read to Google Ads users
NAME = "ga4 nvr"                    # the log line's label (a second instance's own)
STORE_V = 2                         # 2: impressions = ad_impression events (3 Nov 2026) — a v1 store is read again
NVR = "newVsReturning"
AD = ("totalAdRevenue", "publisherAdImpressions")
EVENT = "ad_impression"
EV = ("totalAdRevenue", "eventCount")                # the ad reads: impressions = ad_impression events (EVENT)
READS = {"u": ((NVR, "adFormat", "adUnitName"), EV, EVENT),     # a part → its read: the dimensions after date, the
         "c": ((NVR, "countryId"), EV, EVENT),                  # metrics, the eventName filter (None: every event)
         "s": ((NVR,), ("sessions", "activeUsers"), None),
         "a": ((NVR,), EV, EVENT),                              # (the whole app-level read: an instance's — copy_gap)
         "uc": ((NVR, "adFormat", "adUnitName", "countryId"), EV, EVENT)}      # (a short day's "u", read alone — u_short)
PARTS = ("u", "c", "s")             # the reads made, in this order — a day's record holds exactly these parts (a second
#                                     instance's own: fetch.ga4_nvr_paid reads "c" only)
FINAL_LAG = ga4_final.lag(4)        # a day's last read is made this many days after it (on day D + FINAL_LAG): final
#                                     from then on — GA4_FINAL_DAYS, at least 4 (this store's lag before the knob)
RECENT_DAYS = max(5, FINAL_LAG + 1) # today … FINAL_LAG days back: refreshed every REFRESH_HOURS (older days are final)
REFRESH_HOURS = 1.0
CHUNK_DAYS = 90                     # one backfill read (3 calls): ≤ 90 days × 2 × ~230 countries of rows
MAX_CALLS = 15                      # per app per run (the backfill goes on next run)
BUDGET_SEC = 150
RETRY_HOURS = 3.0
PAGE_ROWS = 100000
WORKERS = 6                         # properties read side by side (each its own quota; one call at a time each)
REREAD = None                       # a list of FINAL days to read again, ALONE (data_dir-relative JSON {"days": {app key:
#                                     [day, …]}}; None: none) — fetch.ga4_nvr_paid's: be_build's input guard (the days
#                                     whose Google Ads users' first-session read disagreed with their cohort read)
REREAD_SWITCH = None                # the env switch that stops REREAD (config.switch_on: off → no re-read at all; None:
#                                     none) — fetch.ga4_nvr_paid's: BE_FSQ, the guard's own switch
RQ_GAP_H = 24.0                     # … each such day read again a day apart, as long as REREAD names it (no try cap:
#                                     the reader takes a day off its list once it agrees — "rq": {day: [times, last
#                                     read]}) …
RQ_CAP = 2                          # … and at most 2 such days an app a run (newest first)
U_TOL = 0.02                        # a day's ad-unit read is SHORT (u_short) when its revenue, in a group (new, returning),
#                                     is more than 2 % under the country read's (measured 29 Dec 2026, every app's every
#                                     final day: a whole read stays well inside, one GA4 folded falls well outside). One
#                                     side only: where the ad units hold MORE, the ad unit × country read agreed with them
#                                     nearly every time — the country read is the one that lacks there
CPY_TOL = 0.10                      # a day's country copy agrees with its whole read ("a") when its "n" revenue and
#                                     impressions summed over the countries are each within 10 % of the whole read's
#                                     (measured 11 Dec 2026, every app's every day: unflagged copies at most 7.2 % off)


def body(a, b, dims, mets):
    return {"dateRanges": [gu._rng(a, b)], "dimensions": ga4._dim("date", *dims), "metrics": ga4._dim(*mets),
            "currencyCode": "USD", "keepEmptyRows": False}


def _nvr(v):
    return {"new": "n", "returning": "r"}.get(str(v or ""), "x")


def _r4(v):
    v = round(float(v or 0), 4)
    return int(v) if v.is_integer() else v


def _mark(ga):
    metas = getattr(ga, "last_metas", None) or [getattr(ga, "last_meta", None) or {}]
    if any((m or {}).get("samplingMetadatas") for m in metas):
        return "s"
    if any((m or {}).get("subjectToThresholding") for m in metas):
        return "t"
    return None


RANK = {None: 2, "t": 1, "s": 0}   # a read's flag, better first: whole > thresholded > sampled


def _remark(mark, d, flags):
    """A day's all-in-one "mark" from its reads' own flags ({part: "s" | "t"}): "s" when any was sampled, else "t"."""
    fl = set(flags.values())
    m = "s" if "s" in fl else ("t" if "t" in fl else None)
    if m:
        mark[d] = m
    else:
        mark.pop(d, None)


def copy_gap(rec):
    """A day's record → how far its country copy is from its whole app-level read: the "c" "n" rows summed against the
    "a" "n" row, max(|revenue ratio − 1|, |impressions ratio − 1|) — None with no whole read to judge by (no "a", or its
    "n" revenue under $1 or no impressions: a few cents say nothing)."""
    if not isinstance(rec, dict):
        return None
    w = [0.0, 0]
    for k, rev, im in rec.get("a") or []:
        if k == "n":
            w = [w[0] + rev, w[1] + im]
    if w[0] < 1.0 or w[1] <= 0:
        return None
    c = [0.0, 0]
    for k, _, rev, im in rec.get("c") or []:
        if k == "n":
            c = [c[0] + rev, c[1] + im]
    return max(abs(c[0] / w[0] - 1.0), abs(c[1] / w[1] - 1.0))


def u_tie(rec):
    """A day's record → its ad-unit read's revenue ÷ its country read's, one ratio a group ("n", "r") that has $1 or more
    in the country read (a few cents say nothing); [] = nothing to judge by."""
    out = []
    for k in ("n", "r") if isinstance(rec, dict) and "u" in rec else ():
        c = sum(r[2] for r in rec.get("c") or [] if r[0] == k)
        if c >= 1.0:
            out.append(sum(r[3] for r in rec["u"] if r[0] == k) / c)
    return out


def u_short(rec, own):
    """Did GA4 drop a part of the day's ad-unit read (own: the reads' own flags)? It folds a busy day's ad units into its
    "(other)" row, the eventName filter drops that row, and no sampling / thresholding flag says so. With a sampled read
    on either side: no — its gap is the sample's noise."""
    return "s" not in (own.get("u"), own.get("c")) and any(x < 1.0 - U_TOL for x in u_tie(rec))


def u_off(rec, own):
    """How far a day's ad-unit read is off its country read, the gaps of both groups added up: what it lacks, and in a
    sampled read what it has over too (a whole one that holds more: the country read is the one that lacks)."""
    return sum(abs(1.0 - x) if own.get("u") == "s" else max(1.0 - x, 0.0) for x in u_tie(rec))


def _merge(cur, own, new, nfl):
    """A day read again ALONE (new: its parts — all of PARTS or some —, nfl: their own flags) into the stored record
    (cur / own: its parts and their flags, changed in place): each part the new read unless the stored one is better
    (whole > thresholded > sampled) — but a stored country copy "c" OFF its whole read "a" (copy_gap over CPY_TOL; the
    whole read the new one, else the stored one, never a sampled one) gives way to a copy closer to it, whatever the
    flags (a tie: the better flag, the new one if as good); the ad units "u" the same way against the country copy kept,
    when either copy is short of it (u_short; u_off)."""
    yard = next((r for r, f in ((new, nfl), (cur, own)) if "a" in r and f.get("a") != "s"), None)
    for p in sorted(p for p in PARTS if p in new):      # ("c" before "u": its yardstick)
        off = False                                     # (a copy off its yardstick: the closer one stays)
        if p == "c" and yard is not None and p in cur:
            gs, gn = copy_gap(dict(yard, c=cur["c"])), copy_gap(dict(yard, c=new["c"]))
            off = gs is not None and gn is not None and gs > CPY_TOL
        elif p == "u" and p in cur:
            it, nf = dict(cur, u=new["u"]), dict(own, u=nfl.get("u"))
            gs, gn = u_off(cur, own), u_off(it, nf)
            off = u_short(cur, own) or u_short(it, nf)
        if off:
            take = gn < gs or gn == gs and RANK[nfl.get(p)] >= RANK[own.get(p)]    # (a tie: the better flag, the new
            #                                                                        one if as good)
        else:
            take = p not in cur or RANK[nfl.get(p)] >= RANK[own.get(p)]
        if take:
            cur[p] = new[p]
            if nfl.get(p):
                own[p] = nfl[p]
            else:
                own.pop(p, None)


def read(ga, a, b, parts=None):
    """[a, b] → ({YYYY-MM-DD: {"u": [...], "c": [...], "s": [...]}} for every day of the range — the parts of PARTS
    (or `parts`), read in that order —, {day: "s" | "t"} when a page of any read was sampled / thresholded, {day: {part: "s" | "t"}}
    — EACH read's own flag ({} = all of them whole): one sampled read never stands for the others (owner, 16 Nov 2026:
    "sample data de esa ho hi nhi sakta … proper check kro" — the busiest app's country read came whole while its
    ad-unit read of the same day was sampled))."""
    parts = parts or PARTS
    days = {(a + timedelta(days=i)).isoformat(): {p: [] for p in parts} for i in range((b - a).days + 1)}
    part_mk = {}
    for part in parts:
        dims, mets, ev = READS[part]
        rows = ga.report_all(body(a, b, dims, mets), event=ev, page_rows=PAGE_ROWS)
        for r in rows:
            d = ga4._d(r.get("date"))
            if d is None or not (a <= d <= b):
                continue
            k = _nvr(r.get(NVR))
            if part in ("u", "uc"):
                rec = [k, str(r.get("adFormat") or ""), str(r.get("adUnitName") or ""), _r4(r.get("totalAdRevenue")),
                       int(float(r.get("eventCount") or 0))]
            elif part == "c":
                cc = str(r.get("countryId") or "")
                rec = [k, cc if len(cc) == 2 and cc.isalpha() else "--", _r4(r.get("totalAdRevenue")),
                       int(float(r.get("eventCount") or 0))]
            elif part == "s":
                rec = [k, int(float(r.get("sessions") or 0)), int(float(r.get("activeUsers") or 0))]
            else:                                       # "a": the whole app-level read
                rec = [k, _r4(r.get("totalAdRevenue")), int(float(r.get("eventCount") or 0))]
            days[d.isoformat()][part].append(rec)
        m = _mark(ga)
        if m:
            part_mk[part] = m
    fl = set(part_mk.values())
    mark = "s" if "s" in fl else ("t" if "t" in fl else None)     # (a sample outranks a threshold: never hidden by it)
    for v in days.values():
        for part in v:
            v[part].sort()
    return days, ({d: mark for d in days} if mark else {}), {d: dict(part_mk) for d in days}


def step_app(ga, store, today, hs, now, ask=()):
    """One app's run on its store → "fetched" (something read) or "fresh" (nothing due). Raises Stop (gf.Stop). ask: the
    days REREAD names for the app (a final day the store has is read again alone, bounded: RQ_GAP_H / RQ_CAP; a day
    not named is never read again for it)."""
    did, now_iso, one = False, gu._now_iso(now), timedelta(days=1)
    days = store.setdefault("days", {})
    mark = store.setdefault("mark", {})
    recent = today - timedelta(days=RECENT_DAYS - 1)
    first = min(hs, recent) if hs else recent
    mp = store.setdefault("mp", {})                     # each read's own flag of a day ({} = whole)

    def take(a, b):
        got, mk, pm = read(ga, a, b)
        lone = [store[k] for k in ("rr", "rt") if isinstance(store.get(k), dict)]
        for d, rec in got.items():
            days[d] = rec                               # the newest read of a still-changing day wins
            mark.pop(d, None)
            mp[d] = pm[d]
            for x in lone:                              # a day read alone before — under a shorter window
                x.pop(d, None)                          # (GA4_FINAL_DAYS raised): read alone again once it leaves
        mark.update(mk)
    if gu._hours_since(store.get("recent_at"), now) >= REFRESH_HOURS:
        lo = max(first, gu.refresh_from(store, recent, RECENT_DAYS))
        if store.get("upto"):                           # a catch-up cut in the middle: on from its last piece
            lo = max(lo, gu._d(store["upto"]) + one)
        for a, b in gf._chunks(lo, recent - one, CHUNK_DAYS):   # a longer outage: the days it left unread or not final
            take(a, b)
            store["upto"] = b.isoformat()
        take(recent, today)
        store["recent_at"] = now_iso
        store.pop("upto", None)
        did = True
    # a FINAL day still marked sampled — read while GA4 was still filling it: a busy app's newest days come back sampled
    # (GA4 answers a still-changing range from its raw events), a final day whole — is read once more, ALONE, newest
    # first (the Breakeven card's day 1 = this store's first session: owner, 16 Nov 2026, "isme bhi milna hi chahiye").
    # "rr" keeps the days read so, so one that stays sampled is never asked again — whichever of its reads was (the
    # ad-unit and sessions rows feed the eCPM tab and the CPI screen; the country rows the Breakeven card). A day whose
    # reads' own flags are not known yet ("mp": marked by the older all-in-one rule) is read alone once more too. A day
    # the window reads again leaves "rr" (above): its lone read comes again when it leaves the window.
    rr = store.setdefault("rr", {})
    edge = recent - timedelta(days=1)
    lone = set()                                        # (the days read alone in this run)
    named = {str(x) for x in ask} if ask else set()
    for d in sorted((d for d, v in mark.items() if v == "s" and first <= gu._d(d) <= edge
                     and (d not in rr or d not in mp)), reverse=True):
        got, mk, pm = read(ga, gu._d(d), gu._d(d))
        cur, own = days.get(d), mp.get(d)
        if isinstance(cur, dict) and isinstance(own, dict):
            cur, own = days[d], mp[d] = dict(cur), dict(own)     # (each part merged: a sampled lone read never
            _merge(cur, own, got[d], pm[d])                     # replaces a whole copy, nor a u_short one a closer one)
            _remark(mark, d, own)
        else:
            days[d] = got[d]
            mark.pop(d, None)
            mark.update(mk)
            mp[d] = pm[d]
        rr[d] = 1
        lone.add(d)
        if d in named:                                  # a day REREAD names: this read starts its gap clock (not a
            rq = store.setdefault("rq", {})             # try — the same final data is not asked again a run later)
            t = rq.get(d)
            n0 = t[0] if isinstance(t, list) and len(t) == 2 and isinstance(t[0], int) else 0
            rq[d] = [n0, now_iso]
        did = True
    # a final day a reader of the store found broken (REREAD: the Breakeven build's input guard — the day's country copy
    # off its whole read, or its first-session read off the cohort read of the same users) is read again alone: newest
    # first, at most RQ_CAP days a run, RQ_GAP_H hours apart, as long as the list names it ("rq": {day: [times, last
    # read]}; no try cap — GA4 gave one such day whole only after our third and last re-read: owner, 8 Dec 2026, "jab tak data
    # na aa jaye pura tab tak vo date final kyu hui ?"). A day read alone earlier in this run is not read again here; the
    # read is merged part by part (_merge: a worse-flagged part keeps the stored one, unless the stored country copy is
    # off its whole read): the try is counted all the same
    if ask:
        rq, k = store.setdefault("rq", {}), 0
        for d in sorted({str(x) for x in ask}, reverse=True):
            if k >= RQ_CAP:
                break
            try:
                dd = gu._d(d)
            except ValueError:
                continue
            if d not in days or not first <= dd <= edge or d in lone:
                continue                                # (a day the window still reads every hour, one not held, or
            #                                             one read alone already this run)
            t = rq.get(d)
            t = t if isinstance(t, list) and len(t) == 2 and isinstance(t[0], int) else [0, None]
            if gu._hours_since(t[1], now) < RQ_GAP_H:
                continue
            got, mk, pm = read(ga, dd, dd)
            cur, own = days[d], mp.get(d)
            own = dict(own) if isinstance(own, dict) else {}
            cur = days[d] = dict(cur) if isinstance(cur, dict) else {}
            _merge(cur, own, got[d], pm[d])
            mp[d] = own
            _remark(mark, d, own)
            rr[d] = 1
            rq[d] = [t[0] + 1, now_iso]
            k += 1
            did = True
    # a part the stored days lack (PARTS grew — fetch.ga4_nvr_paid's whole read "a", 11 Dec 2026): read ALONE for them,
    # CHUNK_DAYS at a time, newest first, each read's own flag kept ("mp"; the day's "mark" from all of them) — before
    # the backfill, so a day read alone has every part when a chunk reaches it
    for p in PARTS:
        need = sorted((d for d, v in days.items() if isinstance(v, dict) and p not in v), reverse=True)
        while need:
            top = gu._d(need[0])
            lo = max(gu._d(need[-1]), top - timedelta(days=CHUNK_DAYS - 1))
            got, _, pm = read(ga, lo, top, (p,))
            for d in need:
                if gu._d(d) < lo:
                    break
                days[d] = dict(days[d], **{p: got[d][p]})
                if isinstance(mp.get(d), dict):         # shortcut: a day with no flags kept (the older all-in-one rule;
                    own = dict(mp[d])                   # none in the paid stores, 11 Dec 2026) keeps its day mark and
                    if pm[d].get(p):                    # no flag of the new part — learn them if such a day appears
                        own[p] = pm[d][p]
                    else:
                        own.pop(p, None)
                    mp[d] = own
                    _remark(mark, d, own)
            need = [d for d in need if gu._d(d) < lo]
            did = True
    bf = store.setdefault("backfill", {})
    while not bf.get("done"):
        top = (gu._d(bf["oldest"]) - timedelta(days=1)) if bf.get("oldest") else recent - timedelta(days=1)
        if top < first:
            bf["done"] = True
            break
        a = max(first, top - timedelta(days=CHUNK_DAYS - 1))
        got, mk, pm = read(ga, a, top)
        for d, rec in got.items():
            cur = days.get(d)
            if d in rr and isinstance(cur, dict) and all(p in cur for p in PARTS):
                own = mp.get(d)                         # read alone already (final; "rr" never asks it again): each
                if isinstance(own, dict):               # of its reads stays, unless the chunk's is better (whole >
                    own = dict(own)                     # thresholded > sampled)
                    for p in PARTS:
                        if RANK[pm[d].get(p)] > RANK[own.get(p)]:
                            cur[p] = rec[p]
                            if pm[d].get(p):
                                own[p] = pm[d][p]
                            else:
                                own.pop(p, None)
                    mp[d] = own
                    _remark(mark, d, own)
                continue                                # (no rows kept for it: the chunk's read, whole, below)
            days[d] = rec
            mp[d] = pm[d]
            _remark(mark, d, pm[d])
        bf["oldest"] = a.isoformat()
        did = True
    for run in gu._runs([d for d in gu._days(first, recent - one) if d.isoformat() not in days], 1):
        for a, b in gf._chunks(*run, CHUNK_DAYS):       # a hole in the history: only the days it lacks
            take(a, b)
            did = True
    # a FINAL day whose ad units hold less revenue than its countries (u_short): its ad units read again ALONE (one call,
    # by country too, the countries added up), newest first, once — "rt" —; the copy closer to the country read stays,
    # even one GA4 sampled (_merge). After the backfill: every chunk's days are checked too, and none overwrites a day
    # read here
    if "u" in PARTS:
        rt = store.setdefault("rt", {})
        for d in sorted((d for d, rec in days.items() if d not in rt and first <= gu._d(d) <= edge
                         and u_short(rec, mp.get(d) or {})), reverse=True):
            got, _, pm = read(ga, gu._d(d), gu._d(d), ("uc",))
            units = {}
            for k, fm, un, rev, imps in got[d]["uc"]:
                v = units.setdefault((k, fm, un), [0, 0])
                v[0], v[1] = v[0] + rev, v[1] + imps
            cur, own = days[d], mp[d] = dict(days[d]), dict(mp.get(d) or {})
            _merge(cur, own, {"u": sorted([*k, _r4(v[0]), v[1]] for k, v in units.items())},
                   {"u": f for f in pm[d].values()})
            _remark(mark, d, own)
            rr[d] = rt[d] = 1                           # ("rr": a copy taken as a sample is not asked again for its mark)
            did = True
    return "fetched" if did else "fresh"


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


def _asks(data_dir):
    """REREAD's days per app key ({} when off, missing or unreadable — never a failure of the run)."""
    if not REREAD:
        return {}
    if REREAD_SWITCH:
        from ..config import switch_on
        if not switch_on(os.environ.get(REREAD_SWITCH)):
            return {}                                   # (the guard switched off: its list is never acted on)
    try:
        with open(os.path.join(data_dir, REREAD), encoding="utf-8") as f:
            v = (json.load(f) or {}).get("days")
        return {str(k): [str(d) for d in x] for k, x in v.items() if isinstance(x, list)} if isinstance(v, dict) else {}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


COUNTS = ("selected", "with_ga4", "fetched", "fresh", "failed", "deferred", "waiting", "calls", "tokens")


def refresh_all(cfg, data_dir, apps, now=None, clock=time.monotonic, budget=BUDGET_SEC):
    """Every selected app (uninstall_build's list) → {"counts", "apps": {app id: fetched|fresh|failed|deferred|waiting}}.
    Properties one after another in the order their apps waited longest; never raises; never prints."""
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
        asks = _asks(data_dir)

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
            path = store_path(data_dir, aid)
            store = load_store(path) or {"v": STORE_V}
            ga = (APP or gf.App)(access[owner], pid, r["stream_id"], prop, over=over, max_calls=MAX_CALLS)
            try:
                res = step_app(ga, store, today, hs, now, asks.get(gu.file_key(aid)) or ())
                st.pop("deferred", None)
                st.update(last_try=now_iso, fail=None)
                if res == "fetched":
                    st["last_ok"] = now_iso
                out["apps"][aid] = res
            except gf.Stop:
                st["deferred"] = True
                out["apps"][aid] = "deferred"
            except Exception as e:
                st.update(last_try=now_iso, fail=gu._fail_kind(e))
                out["apps"][aid] = "failed"
            finally:
                if ga.calls:
                    store.update(v=STORE_V, app_id=aid, package=a["package"], property_id=pid, stream_id=r["stream_id"],
                                 time_zone=tz)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    write_json_gz_stable(path, store)
                st["key"] = gu.file_key(aid)
                counts["calls"] += ga.calls
                counts["tokens"] += ga.tok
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
    return (NAME + ": apps %d, with GA4 %d, fetched %d, fresh %d, failed %d, deferred %d, waiting %d, calls %d, "
            "tokens %d%s" % tuple([gaud._int(c.get(k)) for k in ("selected", "with_ga4", "fetched", "fresh", "failed",
                                                                 "deferred", "waiting", "calls", "tokens")]
                                  + [(", error " + status["error"]) if (status or {}).get("error") else ""]))
