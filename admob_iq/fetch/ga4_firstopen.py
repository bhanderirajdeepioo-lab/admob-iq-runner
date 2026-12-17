"""🆕 First open — the hourly fetch (owner, 13 Oct 2026: "user splash screen se home screen tak kitne pahunch rahe hain for
the first time", every feature on the FULL history, and "splash se home user zyada nahi ho sakta").

GA4's funnel report (Data API v1alpha runFunnelReport, a CLOSED funnel — every step in order) per app per day:
    first_open → Splash (within 10 min) → <step> (within 60 min)
for <step> = Home, and separately Language / Permission / Intro (each its own funnel, so a step never exceeds the
Splash); and Home once more with the Splash at ANY time after first_open ("home_any": an app first run in the
background — an after-call screen, a push — and opened by the user later).

GA4 keeps event data only as long as the property's retention (2 months by default), and a funnel is built from event
data — so this store is the history: each app's days are kept here for good (data/ga4_firstopen/<key>.json.gz in the
private repo, never trimmed). Per app and run (at most MAX_CALLS calls; a property under its quota floors waits):
  * the screens: first-session users by screen class over the last 28 days (screen_view, newVsReturning == new) →
    pick_steps (generic: no app names or classes are fixed), looked at again every STEPS_DAYS days; when no screen has a
    splash-like name, one more read (entry_screens) asks GA4 which screen new users saw first;
  * a one-time backfill of what GA4 still has (BACKFILL_DAYS back, 15-day chunks broken down by date, resumable), and
    the same for the days a longer break (a login that died) left before the window, unread or not final;
  * every REFRESH_HOURS the last RECENT_DAYS (15) days again (a day younger than FINAL_LAG still changes in GA4; the
    window holds every such day and the one turning final, at any GA4_FINAL_DAYS).
Switched by the repo variable GA4_FIRSTOPEN (off by default). Never raises; never prints (log_line: counts only).

HOME = PAST THE STEPS (owner, 17 Dec 2026: "splash uske bad permission/language and uske bad home screen aata he"). In an
app with step screens (Language / Intro / Permission) the Home opens right after the Splash and the steps open ON TOP of
it, so "the first Home screen" counted users who never got past them. The Home funnels (home, home_any) of such an app
therefore ALTERNATE (funnel_body with `after`: Home → any step screen within 5 min → Home …) and final_home counts the
users whose deepest step is a Home: the ones who ended on the Home. `after` = the UNION of every step screen ever seen
(grow_after, at every look at the screens), so a weekly pick that flips between two classes changes nothing. A record
carries "hv" 2 (this method), "h1" / "ha1" (the first Home of the home / home_any funnel: the old number, audit only) and
"sg" (the method's mark, the country store's sig). A store written before this keeps its days as they are and re-reads
them newest first, only the two Home funnels, MERGED into the records ("rehome", step_app); until it has passed the
status's days the build shows that app by the old method (firstopen_build._old_mode).
Known limits (a bound, not a bug): GA4 pins each user to the FIRST step that matches, so a user with two step screens
inside one gap can count a round early (a small bound, measured with the order probe); 4 or more Home↔step rounds are not
followed (small, measured the same way); a step first opened more than 5 min after the Home counts as Home (by design).
"""
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import ga4_final
from .. import ga4_probe
from ..db import write_json_gz_stable
from . import ga4
from . import ga4_audience as gaud
from . import ga4_uninstall as gu

DIR = "ga4_firstopen"
STORE_V = 1
ALPHA = "https://analyticsdata.googleapis.com/v1alpha"
CHUNK = 15                          # the funnel breakdown returns at most 15 values per call
FINAL_LAG = ga4_final.lag(3)        # a day is final from this many days old on — GA4_FINAL_DAYS, at least 3: the First
#                                     open page's edge (firstopen_build), == ga4_firstopen_cc.FINAL_LAG
RECENT_DAYS = max(15, FINAL_LAG + 1)    # refreshed every REFRESH_HOURS (today … 14 days back: every not-final day and
#                                         the one turning final)
BACKFILL_DAYS = 120                 # asked once, back from today (GA4 has what its retention kept)
REFRESH_HOURS = 6.0
STEPS_DAYS = 7
DISC_DAYS = 28
MAX_CALLS = 30                      # per app per run (the backfill goes on next run)
BUDGET_SEC = 150
RETRY_HOURS = 3.0
SPLASH_WITHIN = "600s"
STEP_WITHIN = "3600s"
FUNNELS = ("home", "home_any", "language", "permission", "intro")
ALT_WITHIN = "300s"                 # a step screen opened this soon after a Home: the user is not past the steps yet
HOME_V = 2                          # the Home method on a record ("hv"): 2 = the users who end on the Home past the
#                                     app's steps (owner, 17 Dec 2026: "splash uske bad permission/language and uske bad
#                                     home screen aata he"); before: the first Home screen, wherever it came
STEP_KINDS = ("language", "intro", "permission")    # the extra steps, in this order everywhere
ALT = ("home1", "step1", "home2", "step2", "home3", "step3", "home4")    # the alternating Home funnel after the Splash
REHOME_FLOOR = 0.75                 # the re-read of old days goes only while every hourly token bucket of the property is
#                                     at least this full: the later GA4 stages of the build keep their share
REHOME_CHUNKS = 3                   # … and at most this many 15-day chunks (2 calls each) per app per run: when every store
#                                     migrates at once, no app waits long for its own normal read
REHOME_SHARE = 0.5                  # … and only in this first share of the stage's clock (refresh_all): the rest is left to
#                                     every app's normal reads (yesterday never late)
FIELDS = ("first_open", "splash", "home", "splash_any", "home_any", "language", "permission", "intro")
NEW_USERS = [{"filter": {"fieldName": "newVsReturning", "stringFilter": {"matchType": "EXACT", "value": "new"}}}]
_NOT_HOME = re.compile(r"callercad|caller|audiencenetwork|adactivity|^ad[a-z]*activity$|fullscreenwebview|playcore|"
                       r"interstitial|welcome|proxy|license|about|hint|dexter|tedpermission", re.I)
# a first screen that is not the app's own: an ad, an after-call caller-ID screen, a Play dialog (a launcher may well be
# called "Welcome…", so _NOT_HOME's other words stay out)
_NOT_ENTRY = re.compile(r"callercad|caller|audiencenetwork|adactivity|^ad[a-z]*activity$|fullscreenwebview|playcore|"
                        r"interstitial", re.I)


class Stop(Exception):
    """This app's read stops here (quota floor, the run's budget, its call cap); what was read is kept."""


# ── the screens (generic) ───────────────────────────────────────────────────────────────────────────────────────────
def kind(c):
    """A screen class → its first-open step ('splash' / 'language' / 'permission' / 'intro' / 'home') or None."""
    l = (c or "").lower()
    if not l or l == "(not set)" or re.search(r"callercad|audiencenetwork|adactivity|^ad[a-z]*activity$|fullscreenwebview|"
                                             r"playcore|interstitial|welcome", l):
        return None
    if "lang" in l:
        return "language"
    if re.search(r"permission|consent|privacy", l):
        return "permission"
    if re.search(r"intro|onboard|tutorial|guide", l):
        return "intro"
    if re.search(r"splash|launch|start|gateway", l):
        return "splash"
    if re.search(r"main|home", l) and not re.search(r"search|dialog", l):
        return "home"
    return None


def pick_steps(disc, entry=None):
    """disc = [[class, first-session users], …] → {step: class}: the most-seen class of each step; Home with its own
    name (no main/home in it) = the most-seen screen that is no step, ad or caller-ID screen. A Splash with its own name
    (no splash / launch / start / gateway in it, owner 15 Dec 2026: "permanant solution kro"): `entry` = [[class, new
    users], …], the screen new users saw first after first_open (entry_screens) — its top class that is no ad or
    caller-ID screen, when that is no step's screen (an app with no screen of its own before its Home has no Splash).
    Only next to a Home found by its name: with both names unknown nothing tells the Home from the first screen."""
    best = {}
    for c, n in disc:
        k = kind(c)
        if k and (k not in best or n > best[k][1]):
            best[k] = (c, n)
    if "splash" not in best and "home" in best and entry:
        top = next(((c, n) for c, n in sorted(entry, key=lambda x: -x[1])
                    if c and c != "(not set)" and not _NOT_ENTRY.search(c)), None)
        if top and not kind(top[0]):
            best["splash"] = top
    if "home" not in best:
        rest = [(c, n) for c, n in disc if c and c != "(not set)" and not kind(c) and not _NOT_HOME.search(c)]
        if rest:
            best["home"] = max(rest, key=lambda x: x[1])
    return {k: v[0] for k, v in best.items()}


# ── the funnel ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _screen(cls):
    return {"funnelEventFilter": {"eventName": "screen_view", "funnelParameterFilterExpression": {"funnelParameterFilter": {
        "eventParameterName": "firebase_screen_class", "stringFilter": {"matchType": "EXACT", "value": cls}}}}}


def _screens(classes):
    """Any of these screen classes (one: that screen's filter)."""
    ex = [_screen(c) for c in classes]
    return ex[0] if len(ex) == 1 else {"orGroup": {"expressions": ex}}


def funnel_body(splash, cls, start, end, breakdown="date", any_time=False, after=None):
    """first_open → Splash (within SPLASH_WITHIN; any time: any_time) → screen `cls` (within STEP_WITHIN), step names
    first_open / splash / step. With `after` (the Home funnel of an app with step screens: after_of) the part after the
    Splash ALTERNATES — home1, step1, home2, step2, home3, step3, home4: a Home (within STEP_WITHIN of what came before),
    then any of the `after` screens within ALT_WITHIN of it, … — and home_rows turns the answer into the users who end
    on the Home past the steps (final_home)."""
    sp = {"name": "splash", "filterExpression": _screen(splash)}
    if not any_time:
        sp["withinDurationFromPriorStep"] = SPLASH_WITHIN
    home = lambda name: {"name": name, "withinDurationFromPriorStep": STEP_WITHIN, "filterExpression": _screen(cls)}
    if after:
        anyx = _screens(after)
        tail = [home("home1")]
        for k in (1, 2, 3):
            tail += [{"name": "step%d" % k, "withinDurationFromPriorStep": ALT_WITHIN, "filterExpression": anyx},
                     home("home%d" % (k + 1))]
    else:
        tail = [home("step")]
    return {"dateRanges": [{"startDate": start.isoformat(), "endDate": end.isoformat()}],
            "funnel": {"isOpenFunnel": False, "steps": [
                {"name": "first_open", "filterExpression": {"funnelEventFilter": {"eventName": "first_open"}}}, sp] + tail},
            "funnelBreakdown": {"breakdownDimension": {"name": breakdown}, "limit": str(CHUNK)}}


_CLAMPS = [0]                       # final_home answers clamped since the last clamps(reset=True) (log_line: never silent)


def final_home(n):
    """The alternating funnel's counts of ONE breakdown value ({step name: users}) → the users whose deepest step is a
    Home — they ended on the Home with no step screen opened after it: Σ (home_k − step_k) + home4. GA4 counts every
    step as "reached it and all before, in order", so each user adds exactly 1 (deepest step a Home) or 0. Kept within
    0 … home1 (only GA4's estimates — kam data — can step outside; such a value is counted: clamps)."""
    g = lambda k: int(n.get(k) or 0)
    tot = sum(g("home%d" % k) - g("step%d" % k) for k in (1, 2, 3)) + g("home4")
    out = max(0, min(tot, g("home1")))
    if out != tot:
        _CLAMPS[0] += 1             # (a lost count between threads only under-reports a log number)
    return out


def clamps(reset=False):
    n = _CLAMPS[0]
    if reset:
        _CLAMPS[0] = 0
    return n


def home_rows(t):
    """parse_table's {step: {value: users}} of a Home funnel of EITHER shape (3 steps: "step"; alternating: home1 …) →
    {value: [first_open, splash, home, first_home]} for every value GA4 named (its RESERVED_TOTAL row too, when there; a
    step's row GA4 left out = 0). first_home = the first Home screen after the Splash (the Home before HOME_V 2); home =
    final_home on the alternating shape, the "step" itself on the 3-step one."""
    alt = "home1" in t
    names = ("first_open", "splash") + (ALT if alt else ("step",))
    vals = set()
    for s in names:
        vals |= set(t.get(s) or {})
    out = {}
    for v in vals:
        g = lambda s: int((t.get(s) or {}).get(v, 0))
        if alt:
            n = {s: g(s) for s in ALT}
            out[v] = [g("first_open"), g("splash"), final_home(n), n["home1"]]
        else:
            out[v] = [g("first_open"), g("splash"), g("step"), g("step")]
    return out


def after_of(store):
    """The step screens the Home funnel waits on (funnel_body's `after`): the store's union "after" (grow_after), else
    its picked extra steps (a store not looked at since HOME_V 2). Empty: the app has no step screen — the 3-step funnel."""
    a = (store or {}).get("after")
    if a:
        return list(a)
    st = (store or {}).get("steps") or {}
    return [st[k] for k in STEP_KINDS if st.get(k)]


def grow_after(store, disc, steps):
    """The union of step screens grown by one look at the screens (step_app, every STEPS_DAYS): every class new users saw
    that kind() reads as a step, the picked ones and the ones picked before (steps_changed) — so a weekly pick that flips
    between two classes never changes the Home funnel, and a second screen of a kind (a permission library's own screen
    next to the app's) is a step too. Never shrinks (a screen gone from the app has no views)."""
    # shortcut: a FEATURE screen whose class reads as a step (e.g. "…Language…" in a translator app) counts as a step and
    # pulls that app's Home down; no such app today; upgrade: leave out a step-like class most new users stay on
    new = {c for c, _ in disc or [] if c and kind(c) in STEP_KINDS}
    new |= {steps[k] for k in STEP_KINDS if steps.get(k)}
    for ch in store.get("steps_changed") or []:
        new |= {v for k, v in (ch.get("from") or {}).items() if k in STEP_KINDS and v}
    store["after"] = sorted(set(store.get("after") or []) | new)
    return store["after"]


def parse_table(j):
    """The funnel table → {step name: {breakdown value: activeUsers}} (step names without GA4's '1. ' prefix)."""
    t = (j or {}).get("funnelTable") or {}
    dims = [h.get("name") for h in t.get("dimensionHeaders") or []]
    mets = [h.get("name") for h in t.get("metricHeaders") or []]
    out = {}
    for r in t.get("rows") or []:
        dv = [x.get("value") for x in r.get("dimensionValues") or []]
        mv = [x.get("value") for x in r.get("metricValues") or []]
        row = dict(zip(dims, dv))
        step = re.sub(r"^\d+\.\s*", "", str(row.get("funnelStepName") or ""))
        b = next((row[d] for d in dims if d != "funnelStepName"), "")
        try:
            out.setdefault(step, {})[str(b)] = int(float(dict(zip(mets, mv)).get("activeUsers") or 0))
        except ValueError:
            continue
    return out


def sampling(j):
    """GA4's sampling of a funnel answer → the share of events it read (0 … 1), or None (not sampled / not said)."""
    best = None
    for m in (((j or {}).get("funnelTable") or {}).get("metadata") or {}).get("samplingMetadatas") or []:
        try:
            r = float(m.get("samplesReadCount")) / float(m.get("samplingSpaceSize"))
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if 0 < r < 1:
            best = round(r if best is None else min(best, r), 4)
    return best


def _chunks(start, end, n=CHUNK):
    out, a = [], start
    while a <= end:
        b = min(end, a + timedelta(days=n - 1))
        out.append((a, b))
        a = b + timedelta(days=1)
    return out


class App(ga4.Ga4App):
    """Stream-pinned GA4 reads (runReport v1beta, runFunnelReport v1alpha) that first pass the PROPERTY's quota gate (the
    Audience fetch's floors), the run's clock and the app's call cap — raising Stop — and count tokens."""

    def __init__(self, token, property_id, stream_id, prop, over=None, max_calls=MAX_CALLS):
        super().__init__(token, property_id, stream_id)
        self.prop, self.over, self.max_calls, self.tok = prop, over, max_calls, 0
        self.f_sec = self.f_tok = None              # the slowest / costliest GROUP call this App made (funnel(…,
                                                    # measure=True), funnel_many) — batch_ok's margin: only calls of
                                                    # the shape a batch asks (a day's total is another query)

    def _post(self, method, body, measure=False):
        why = self.prop.get("stop") or (self.over() if self.over else None) or gaud.quota_stop(self.prop.get("quota"))
        if why:
            self.prop["stop"] = self.prop.get("stop") or (why if why != "budget" else None)
            raise Stop(why)
        if self.calls >= self.max_calls:
            raise Stop("calls")
        if method != "runFunnelReport":
            j = super()._post(method, body)
        else:
            if self.calls:
                ga4._sleep(ga4.PAUSE)
            self.calls += 1
            t0 = time.monotonic()
            j = ga4._call("POST", "%s/properties/%s:%s" % (ALPHA, self.property_id, method), self.token, body=body)
            if measure:
                self._measured(time.monotonic() - t0, j.get("propertyQuota"))
        q = j.get("propertyQuota")
        if q:
            self.prop["quota"] = q
            self.tok += gaud._int((q.get("tokensPerDay") or {}).get("consumed"))
        return j

    def funnel(self, body, measure=False, extra=None):
        """measure: a call of the shape funnel_many asks (its seconds and tokens size batch_ok's margin); extra: more
        filters next to the stream's (entry_screens: first sessions only)."""
        return self._post("runFunnelReport", self._funnel_body(body, extra), measure)

    def _funnel_body(self, body, extra=None):
        return dict(body, dimensionFilter=ga4.stream_filter(self.stream_id, extra=extra), returnPropertyQuota=True)

    def _measured(self, sec, q):
        self.f_sec = sec if self.f_sec is None else max(self.f_sec, sec)
        t = max(gaud._int(((q or {}).get(k) or {}).get("consumed")) for k in gu.QUOTA_CAP)
        self.f_tok = t if self.f_tok is None else max(self.f_tok, t)

    def batch_ok(self, n):
        """Would funnel() one at a time make n calls in a row from here — never Stop before the last of them? Only on what
        is known now, with room: no stop yet, the call cap; the run's clock (over.left: seconds left) past n calls of
        twice the slowest group call this App made; and the property's last quota snapshot after n − 1 calls of twice
        the costliest one (every token bucket's remaining down by that, its size up by it; a server error and two
        thresholded requests each) still clear of every floor (gaud.quota_stop). No group call measured yet (only
        funnel(…, measure=True) and funnel_many answers count — never a call of another shape): False, so an App's
        first group call always goes alone."""
        if n < 2 or self.prop.get("stop") or self.calls + n > self.max_calls or self.f_sec is None or self.f_tok is None:
            return False
        left = getattr(self.over, "left", None) if self.over else None
        if left is None or (self.over() if self.over else None):
            return False
        if left() <= n * (2.0 * self.f_sec + ga4.PAUSE) + 1.0:
            return False
        q = self.prop.get("quota")
        if not q:
            return gaud.quota_stop(q) is None
        worst, tok = {}, 2 * max(self.f_tok, 1)
        for k, b in q.items():
            if not isinstance(b, dict) or "remaining" not in b:
                worst[k] = b
            elif k in gu.QUOTA_CAP:
                worst[k] = {"consumed": gaud._int(b.get("consumed")) + n * tok,
                            "remaining": gaud._int(b["remaining"]) - (n - 1) * tok}
            else:                                   # a call that answers used ≤ 1 server error (ga4._call retries
                per = 1 if k == "serverErrorsPerProjectPerHour" else 2      # once; two fail it: raised either way)
                worst[k] = dict(b, remaining=gaud._int(b["remaining"]) - per * (n - 1))
        return gaud.quota_stop(worst) is None

    def funnel_many(self, bodies):
        """len(bodies) funnel calls of one shape (the group calls funnel(…, measure=True) asks) side by side → their
        answers in order, or None (batch_ok says no: the caller asks one at a time). Counted as one at a time: calls,
        tokens (each answer's), the property's quota snapshot (each bucket as the answer with the least left says it —
        the one GA4 counted last). A failed call raises, in order, after every call ended (the one-at-a-time read stops
        at the same call: the day is not kept either way)."""
        n = len(bodies)
        if not self.batch_ok(n):
            return None
        if self.calls:
            ga4._sleep(ga4.PAUSE)
        self.calls += n
        url = "%s/properties/%s:runFunnelReport" % (ALPHA, self.property_id)

        def one(body):
            t0 = time.monotonic()
            try:
                return ga4._call("POST", url, self.token, body=self._funnel_body(body)), None, time.monotonic() - t0
            except Exception as e:
                return None, e, time.monotonic() - t0
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=n) as ex:
            got = list(ex.map(one, bodies))
        snap = {}
        for j, e, sec in got:
            if e is not None:
                continue
            q = j.get("propertyQuota")
            self._measured(sec, q)
            if q:
                self.tok += gaud._int((q.get("tokensPerDay") or {}).get("consumed"))
                for k, b in q.items():
                    if k not in snap or (isinstance(b, dict) and isinstance(snap[k], dict) and "remaining" in b
                                         and gaud._int(b["remaining"]) < gaud._int(snap[k].get("remaining", 1 << 62))):
                        snap[k] = b
        if snap:
            self.prop["quota"] = snap
        for j, e, sec in got:
            if e is not None:
                raise e
        return [j for j, e, sec in got]


def discover(ga, today):
    rows = ga.report_all({"dateRanges": [{"startDate": (today - timedelta(days=DISC_DAYS)).isoformat(),
                                          "endDate": today.isoformat()}],
                          "dimensions": [{"name": "unifiedScreenClass"}], "metrics": [{"name": "activeUsers"}],
                          "orderBys": [{"metric": {"metricName": "activeUsers"}, "desc": True}]},
                         event="screen_view", extra=NEW_USERS)
    return [[r.get("unifiedScreenClass"), int(r.get("activeUsers") or 0)] for r in rows]


def entry_screens(ga, today):
    """[[class, new users], …]: the screen each new user saw FIRST. A funnel whose one step is any screen_view, first
    sessions only, broken down by screen class: GA4 gives each user the breakdown value of the event that took them into
    the funnel's first step — their first screen (measured 15 Dec 2026 on 28 apps: the Splash every time)."""
    j = ga.funnel({"dateRanges": [{"startDate": (today - timedelta(days=DISC_DAYS)).isoformat(),
                                   "endDate": today.isoformat()}],
                   "funnel": {"isOpenFunnel": False, "steps": [
                       {"name": "screen", "filterExpression": {"funnelEventFilter": {"eventName": "screen_view"}}}]},
                   "funnelBreakdown": {"breakdownDimension": {"name": "unifiedScreenClass"}, "limit": str(CHUNK)}},
                  extra=NEW_USERS)
    return [[c, n] for c, n in (parse_table(j).get("screen") or {}).items() if c != "RESERVED_TOTAL"]


def _sig(steps, after):
    """The Home method's mark on a record ("sg"): the country store's sig, so a country day and a main day can be paired
    only when both were read the same way (imported here: that module imports this one)."""
    from . import ga4_firstopen_cc as fc
    return fc.sig(steps, after)


def read_chunk(ga, steps, a, b, after=None, funnels=FUNNELS):
    """Every funnel of the app for days a … b → {YYYY-MM-DD: {field: users}} (only the days GA4 answered). GA4 leaves
    out a step's row on a day nobody reached it: a day the funnel HAS (its first_open row) counts that step as 0. The
    Home funnels (home, home_any) wait on `after` (the app's step screens, after_of) — their record fields are the users
    who ended on the Home, "h1" / "ha1" the old first-Home numbers; every day also gets "hv" and "sg" (module doc).
    `funnels`: which ones to read (the re-read of old days asks only the two Home ones)."""
    days = {}

    def put(d, k, v):
        days.setdefault("%s-%s-%s" % (d[:4], d[4:6], d[6:]), {})[k] = v
    for f in funnels:
        step = "home" if f == "home_any" else f
        if step not in steps:
            continue
        j = ga.funnel(funnel_body(steps["splash"], steps[step], a, b, "date", any_time=f == "home_any",
                                  after=after if step == "home" else None))
        rows, smp = home_rows(parse_table(j)), sampling(j)
        if f == "home" and not rows:
            return days                                 # no day at all (older than GA4 keeps): the other funnels neither
        for d, (fo, sp, st, first) in rows.items():
            if not (len(d) == 8 and d.isdigit()):       # (RESERVED_TOTAL)
                continue
            put(d, f, st)
            if smp is not None:
                r = days["%s-%s-%s" % (d[:4], d[4:6], d[6:])]
                r["sample"] = min(r.get("sample", 1.0), smp)
            if f == "home":
                put(d, "first_open", fo)
                put(d, "splash", sp)
                put(d, "h1", first)
            if f == "home_any":
                put(d, "splash_any", sp)
                put(d, "ha1", first)
    if days:
        sg = _sig(steps, after)
        for r in days.values():
            r["hv"], r["sg"] = HOME_V, sg
    return days


def zero_day(steps):
    """The record of a day nobody opened the app: every field read_chunk writes for these steps, at 0 (its Home method is
    the current one: nobody opened anything)."""
    z = {"first_open": 0, "splash": 0, "splash_any": 0, "hv": HOME_V}
    z.update((f, 0) for f in FUNNELS if ("home" if f == "home_any" else f) in steps)
    return z


def fill_zero_days(days, steps, zero):
    """Every day strictly between the store's first and newest day that GA4's funnel left out AND GA4's own daily
    first-open report read as nobody (zero: fetch.ga4_newusers.zero_days) → zero_day (in place; the build step calls it
    on the store it read). GA4's funnel drops a day nobody opened the app; left out, such a day showed "funnel abhi
    nahi" and stretched "last 7 days" over 8 calendar days (owner, 15 Dec 2026: "permanant solution kro"; all 105 such
    days in 9 apps: 0 in that report). A left-out day that report did not read, or read with users (the funnel's old
    days are gone from GA4 after a fetch break longer than its retention), stays out: never a made-up 0. → how many."""
    # shortcut: 0 days after the newest day with users (an app nobody opens any more) stay out until a later day has
    # users; fill up to the final edge if such an app's page matters
    if not days:
        return 0
    lo, hi = min(days), max(days)
    new = [d for d in zero if lo < d < hi and d not in days]
    for d in new:
        days[d] = zero_day(steps)
    return len(new)


def _day_screens(store, d):
    """(Splash, Home) classes the LAST read of day d used — it reads a day again while it is RECENT_DAYS − 1 days old or
    less: the "from" of the first screens change dated after that, else the current ones (firstopen_build._day_sig)."""
    lim = (date.fromisoformat(d) + timedelta(days=RECENT_DAYS - 1)).isoformat()
    for ch in store.get("steps_changed") or []:
        if isinstance(ch, dict) and str(ch.get("at") or "") > lim and isinstance(ch.get("from"), dict):
            return ch["from"].get("splash"), ch["from"].get("home")
    st = store.get("steps") or {}
    return st.get("splash"), st.get("home")


def _migrate(store, today, hs=None):
    """A store without the Home method of HOME_V 2: a new one, or an app with no step screen at all (its old Home IS the
    new one), takes it at once; any other starts "rehome" (step_app) below the recent window and looks at its screens this
    run. The recent window itself is read again this run by the normal read (no "recent_at"), so the re-read starts under it.
    The backfill pointer first moves to where the recent rule had it (refresh_from: a break's not-final days included):
    "recent_at" kept it lifted, and its stored "next" is months old — without the move this run would walk those months
    with whole-record reads (old fields dropped, days of other screens overwritten) before today's days (dry run, 17 Dec)."""
    if store.get("hv") == HOME_V:
        return
    if store.get("days") and grow_after(dict(store), None, store.get("steps") or {}):     # (a copy: the union, as a look
        if store.get("recent_at"):                                                      # at the screens will make it)
            bf, hs = store.setdefault("backfill", {}), hs or date.min
            nxt = gu._d(bf.get("next") or bf.get("from") or max(hs, today - timedelta(days=BACKFILL_DAYS)))
            bf["next"] = max(nxt, hs, gu.refresh_from(store, today - timedelta(days=RECENT_DAYS - 1),
                                                      FINAL_LAG + 1)).isoformat()
        store.update(hv=HOME_V, steps_at=None,
                     rehome={"next": (today - timedelta(days=RECENT_DAYS)).isoformat()})
        store.pop("recent_at", None)
    else:
        store["hv"] = HOME_V
        for r in (store.get("days") or {}).values():    # a read with no step screen IS the new method: stamped, so a union
            if isinstance(r, dict):                     # that grows later (an update) never makes these days "old" ("—")
                r.setdefault("hv", HOME_V)


def _fell(new, rec):
    """A re-read's answer of a final day collapsed against the day's stored read: its first opens or Splash (the same
    measure in both methods) under the country store's SHORT × the stored one (REF_MIN or more) — GA4 lost the day's data
    for this call; merging it would put a wrong number over a right one for good."""
    from . import ga4_firstopen_cc as fc
    return any(int(rec.get(f) or 0) >= fc.REF_MIN and int(new.get(f) or 0) < fc.SHORT * int(rec.get(f) or 0)
               for f in ("first_open", "splash", "splash_any"))      # (the home and the home_any call)


def _rehome(ga, store, steps, after, today, go=None):
    """One run of the re-read of the days read before the new Home: at most REHOME_CHUNKS 15-day chunks NEWEST first from
    rehome.next back to the store's first day, only the two Home funnels (2 calls a chunk), MERGED into the records (the
    other fields stay). `go`: () → whether the run's clock still leaves room (None: always).
    A day the store does not hold is not added; a day GA4 does not answer keeps its record; a day read with other
    Splash / Home screens than today's is read with those (its sg names them). rehome.next moves after each whole chunk, so a Stop (calls, clock,
    quota) loses nothing; it also stops quietly while an hourly bucket of the property is under REHOME_FLOOR, or `go` says
    no. Done:
    "rehome" is deleted. → whether a chunk was read."""
    days, rh = store["days"], store["rehome"]
    if not after or not days:                           # (no step screen after all: the days stand as they are)
        store.pop("rehome", None)
        return False
    first, did, n = date.fromisoformat(min(days)), False, 0
    nxt = gu._d(rh.get("next") or today)
    while nxt >= first:
        if n >= REHOME_CHUNKS or (go and not go()) or gu._hour_low((getattr(ga, "prop", None) or {}).get("quota"), REHOME_FLOOR):
            return did
        a = max(first, nxt - timedelta(days=CHUNK - 1))
        groups = {}                                     # the chunk's days by the Splash / Home of their last read: each is
        for k in sorted(days):                          # read again with ITS screens (an app version of that time never
            if (a.isoformat() <= k <= nxt.isoformat() and isinstance(days[k], dict)       # logged today's names) — a day
                    and days[k].get("hv") != HOME_V):   # already read the new way (this run's break days, a young store's
                groups.setdefault(_day_screens(store, k), []).append(k)   # backfill) stays: _day_screens only guesses
        for (sp, hm), ks in sorted(groups.items(), key=lambda g: g[1][-1], reverse=True):
            if not sp or not hm:                        # (screens unknown: the day stays as it was)
                continue
            got = read_chunk(ga, dict(steps, splash=sp, home=hm), gu._d(ks[0]), gu._d(ks[-1]), after=after,
                             funnels=("home", "home_any"))
            for k in ks:
                new, rec = got.get(k), days[k]
                if new is None or _fell(new, rec):          # (unanswered, or GA4's answer collapsed: the day stays as it
                    continue                                # was — "—" in the new view, never a wrong number)
                smp = new.pop("sample", None)
                if smp is not None:
                    rec["sample"] = min(rec.get("sample", 1.0), smp)
                rec.update(new)
        nxt = a - timedelta(days=1)
        rh["next"] = nxt.isoformat()
        did, n = True, n + 1
    store.pop("rehome", None)
    return did


def step_app(ga, store, today, hs, now, go=None):
    """One app's run on its store → "fetched" (something read), "fresh" (nothing due) or "no_steps". Raises Stop. go: see _rehome."""
    did, now_iso = False, gu._now_iso(now)
    _migrate(store, today, hs)
    if not store.get("steps") or gu._hours_since(store.get("steps_at"), now) >= STEPS_DAYS * 24:
        disc = discover(ga, today)
        steps = pick_steps(disc)
        if "splash" not in steps and kind(steps.get("home")) == "home":   # a first screen with no splash-like name
            steps = pick_steps(disc, entry_screens(ga, today))
        if "splash" in steps and "home" in steps:
            if store.get("steps") and store["steps"] != steps:
                store.setdefault("steps_changed", []).append({"at": today.isoformat(), "from": store["steps"]})
            store["steps"] = steps
        grow_after(store, disc, store.get("steps") or {})
        store["steps_at"] = now_iso
        did = True
    steps = store.get("steps") or {}
    if "splash" not in steps or "home" not in steps:
        return "no_steps"
    after = after_of(store)
    days = store.setdefault("days", {})
    recent = today - timedelta(days=RECENT_DAYS - 1)
    bf = store.setdefault("backfill", {})
    nxt = gu._d(bf.get("next") or bf.get("from") or max(hs, today - timedelta(days=BACKFILL_DAYS)))
    bf.setdefault("from", nxt.isoformat())
    if store.get("recent_at"):                          # the window was read once: only what a break left before it, from
        nxt = max(nxt, hs, gu.refresh_from(store, recent, FINAL_LAG + 1))   # the first day not final then
    for a, b in _chunks(nxt, recent - timedelta(days=1)):
        for d, rec in read_chunk(ga, steps, a, b, after=after).items():
            days[d] = rec
        bf["next"] = (b + timedelta(days=1)).isoformat()
        did = True
    bf["done"] = True
    if gu._hours_since(store.get("recent_at"), now) >= REFRESH_HOURS:
        for d, rec in read_chunk(ga, steps, max(hs, recent), today, after=after).items():
            days[d] = rec                               # the newest read of a still-changing day wins
        store["recent_at"] = now_iso
        did = True
    if store.get("rehome"):
        did = _rehome(ga, store, steps, after, today, go) or did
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


COUNTS = ("selected", "with_ga4", "fetched", "fresh", "no_steps", "failed", "deferred", "waiting", "calls", "tokens",
          "rehome", "clamped")      # … stores still re-reading their old days; answers final_home had to clamp


def refresh_all(cfg, data_dir, apps, now=None, clock=time.monotonic, budget=BUDGET_SEC):
    """Every selected app (uninstall_build's list) → {"counts", "apps": {app id: fetched|fresh|no_steps|failed|deferred|
    waiting}}. Never raises; never prints."""
    now = now or datetime.now(timezone.utc)
    t0 = clock()
    clamps(reset=True)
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
            path = store_path(data_dir, aid)
            store = load_store(path) or {"v": STORE_V}
            ga = App(access[owner], pid, r["stream_id"], prop, over=over)
            try:
                res = step_app(ga, store, today, hs, now, lambda: clock() - t0 < budget * REHOME_SHARE)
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
                    store.update(v=STORE_V, app_id=aid, package=a["package"], property_id=pid, stream_id=r["stream_id"],
                                 time_zone=tz)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    write_json_gz_stable(path, store)
                counts["rehome"] += bool(store.get("rehome"))
                st["key"] = gu.file_key(aid)
                counts["calls"] += ga.calls
                counts["tokens"] += ga.tok
        save_state(data_dir, state)
    except Exception as e:                              # a bug here must never cost the build
        out["error"] = type(e).__name__
    counts["clamped"] = clamps()
    for v in out["apps"].values():
        if v in counts:
            counts[v] += 1
    return out


def log_line(status):
    """The build log's ONE line for this step — counts only. Stores still re-reading their old days and clamped answers
    are named only while there are some."""
    c = (status or {}).get("counts") or {}
    more = "".join(", %s %d" % (w, gaud._int(c.get(k))) for k, w in (("rehome", "re-reading"), ("clamped", "clamped"))
                   if gaud._int(c.get(k)))
    return ("ga4 first open: apps %d, with GA4 %d, fetched %d, fresh %d, no screens %d, failed %d, deferred %d, waiting %d, "
            "calls %d, tokens %d%s%s" % tuple([gaud._int(c.get(k)) for k in ("selected", "with_ga4", "fetched", "fresh",
                                                                               "no_steps", "failed", "deferred", "waiting",
                                                                               "calls", "tokens")]
                                              + [more, (", error " + status["error"]) if (status or {}).get("error") else ""]))
