"""Uninstall engine — pure math behind the GA4 Uninstall tab (no I/O, no prints).

Input is one app's GA4 store (admob_iq.fetch.ga4_uninstall: daily totals + app_remove users by install
day × lag); output is what the tab shows and which alerts are open.

  * DAILY RATE — app_remove users that day per 1,000 28-day active users (active28DayUsers): the line
    the tab shows. It is NOT what the rate alerts judge, because most uninstalls are brand-new installs
    (D0 alone is often ~60%), so the raw rate follows ad spend. The alerts judge the day's uninstalls
    against what that day's installs make EXPECTED: uninstalls by installs of the last 28 days = those
    installs × the usual share leaving on that day after install (the 28 days before), + the usual count
    from older users. More installs raise the expectation, not the alarm. The NORMAL BAND is on the log
    of actual ÷ expected (skewed day-to-day noise is symmetric there): median of the 28 days before ±
    BAND_K sigmas (how far the 8 weeks before sat from their own normal, floored at 10% and at Poisson
    noise), shown in rate units, so it moves with installs. A day outside it is a SPIKE; a steady shift
    over ≥1 week is DRIFT.
  * COHORT CHURN — of the users whose first session was day c (n_c = newUsers that day), the CUMULATIVE
    share that uninstalled by day N after it. A cohort counts for N only once complete (c + N <= E, the
    last settled GA4 day), so per cohort the curve can only rise. Every lag is kept — no day dropped.
  * HEADLINE CURVE — per N, the 28 newest complete install days: the same count for every N, but NOT the
    same install days, so it may dip (older installs had a different mix). Only the checkpoint choice reads
    it now; the tab shows the SURVIVAL curve instead. The install-week TRIANGLE compares like with like.
  * SURVIVAL — "of 100 installs, how many still have the app N days later": a life table (chain ladder).
    h(N) = Σ uninstalls ON day N ÷ Σ users still installed when day N began, over every install day that
    reached N (settled, clean); S(N) = Π (1 − h). It never rises, never passes 100%, and every N uses all the
    data that reached it. Per app for every install day ("hamesha") and the last 90 days of installs ("abhi"),
    and a VERDICT: the newest 4 settled weeks of installs vs the 4 weeks before (the alert rules decide
    whether the gap is real). Shown only — no alert reads it.
  * CHECKPOINTS — which N to show and alert on, per app: every day while the app is new / small / still
    losing users fast, a sparse 1, 3, 7, 14, 30… ladder once it is big and stable, and daily detail again
    after a release or an alert. The curve is cumulative, so a change at a skipped N still shows at the
    next listed N (a D2 change shows at D3, a D10 change at D14).
  * RECENT-CHANGE ALERTS — at every listed N, the newest 7 complete install days vs the 4 weeks before AND
    vs all-time, both directions. Needs significance (two-proportion z, widened by how much the install
    days of the 4 weeks before really swing from day to day) AND a real effect AND (big apps) breadth +
    persistence. One condition per app and direction; alerts are EPISODES: open → notify once → close
    after 3 quiet daily evaluations → a re-open notifies again. The install days an alert was about are
    remembered per direction: the curve is cumulative, so the same bad install week shows again at D30,
    D45, D60… — that is old news and never re-alerts; only installs not alerted on yet can open a new one.
    And an alert is only ever about RECENT installs: its install window must end within ALERT_RECENT_DAYS of
    E. A far checkpoint (D180, D330…) that moved is about installs from months ago — listed as information
    ("old_changes", the tab's collapsed "Purane badlaav"), never an episode, never sent, never counted; an
    episode about such old installs that an older build left open closes at once.
  * ALERT POLICY (ALERT_POLICY, one rule set with the Active users / Install value tabs) — what becomes an alert: one
    day is never one (a spike is shown in the band; 0 uninstalls needs ≥ 2 settled days); a rate drift rests on ≥ 10
    settled days, both directions; a cohort change reads final install days only and opens after holding on
    COHORT_PERSIST daily evaluations; each is MATERIAL (≥ MAT_UNINSTALLS more / fewer uninstalls a day; good news
    GOOD_X × that); one shown, never sent, when it is back ≤ REOPEN_SEED_DAYS after it closed or an open Update impact
    alert of the same direction already tells that update. The tab's own numbers (bands, rows, arrows) are unchanged.
    The first build on these rules closes an open cohort / rate alert they would not open ("rule_tuned"), unsent.
  * LAUNCH — GA4 often holds months of a few TEST installs before an app went live (launch_day finds the first
    day of sustained real installs). Every install-day number — curves, triangle, checkpoints, alerts, verdict,
    summary — starts at the launch; the test days stay in the daily series, the cohort file, the triangle's
    "pre" rows and survival["with_test"] (the tab hides them by default, one tap shows them). No normal band is
    built from them either.
  * LATE DATA — Firebase keeps adding events for up to LATE_DAYS (~7) days (mostly app_remove, which Play
    reports late), and late data only ever ADDS. So the newest LATE_DAYS days are PROVISIONAL (S = E −
    LATE_DAYS is the last settled day): nothing that treats a LOW reading as news uses them — a "kam"
    (down) cohort alert counts install day c for N only if c + N <= S, a dip or a 0-uninstall day needs
    day <= S, a downward drift ends at S, a ▼ arrow comes from settled data, and no normal band, baseline or
    headline curve is built from them. A rise already visible in them is real (it can only grow), so "up"
    alerts may use them — their message says the newest days are still filling in (PROV_NOTE). Every "up"
    test also runs on the settled days: the provisional ones read LOW, so a moderate rise shows there only
    once its late data is in — about LATE_DAYS later, but never missed.
  * INCOMPLETE DAYS — days whose install-day cells GA4 never returned in full (the store's
    flags.incomplete_days {day: coverage}, see fetch.ga4_uninstall):
      – NEAR-COMPLETE ones (coverage ≥ IMPUTE_MIN_COVERAGE) are FILLED (fill_days): every cell of that event day (and
        its unplaced users) scaled up as one, largest-remainder rounded like the events path, so the day adds up to
        its exact total (daily un × the users-cell scale — 1 on every live app). Here, at evaluation time, not in the
        fetch: the store keeps what GA4 returned (keep_best grades raw reads; a complete re-read later simply replaces
        the day) and the threshold can move without a re-fetch. They are ESTIMATES ("andaza"), used like any other
        day — baselines, survival, triangle, comparisons — and shown: flags.estimated_days, and "≈" (est {…}) on
        every number the filling moved by ≥ EST_MARK_PP points.
      – ESTIMATE RULE: a comparison whose install days touch a filled day fires only when it ALSO fires, the same
        way, on the cells exactly as GA4 returned them (the added users taken back out, _judge_est) — the filling
        alone never makes an alert, nor the verdict's "worse / better"; an alert that fires both ways says so
        (EST_NOTE, alert["estimate"]). Rate alerts judge the exact daily totals: unaffected.
      – The rest stay EXCLUDED: they feed no baseline, no comparison counts an install day whose days 0..N touch one,
        never alerted on ("Data incomplete"). A comparison window they (or a tracking break) would leave under its
        minimum of install days (RECENT_MIN, PREV_MIN, VERDICT_MIN_DAYS) FALLS BACK to the newest EARLIER window of
        install days where the minimum holds — ONE stretch, never a few newer clean days pooled with older ones
        (_pick) — and says so (row["fallback"] — "purane installs liye — 10 Jul ka data adhoora"); "—" only when no
        such install day exists at all. Significance, persistence and the recent-only rule stay as they are: a
        fall-back row whose installs are older than ALERT_RECENT_DAYS is information only.
  * EVENTS-SCALED DAYS — old days whose install-day split GA4 keeps only for app_remove EVENTS (the store's
    cell_src: "events_scaled" — the events' split by install day, scaled to that day's users on the scale of
    the app's users cells, so an old day and a recent one compare like with like) are complete: USED like any
    other day (survival, triangle, averages, alert baselines), only counted and shown (flags.cell_days,
    "uninstall ginti (events) se andaza").
  * LATENESS — how much of a day's uninstalls / installs / active users are in at each age, measured from the fetch's
    day-to-day re-reads (store["revisions"]) — see lateness().
  * UPDATE IMPACT — every app update's before / after card (returning DAU vs expected, new users back D1 / D7, sessions
    and time per returning user, ad revenue per user, uninstall on install day, new vs old version on the same days) and
    its HOLD / HALT / WIN alerts: engine.impact (evaluate_app calls it; its episodes join the app's alerts).
  * SMALL ROLLOUTS — a new version that never reached RELEASE_SHARE (a staged / halted rollout) is no release, so it
    has no card, verdict or alert; small_rollouts() lists it anyway (detail["small_rollouts"], only when there is one)
    so the Updates lists can show it as a "Staged rollout" row — once it reaches RELEASE_SHARE it is a release.

Dates are datetime.date inside, ISO strings in and out; a date in a message says its year when it isn't
obvious (outside E's year or older than YEAR_CLEAR_DAYS: "16–22 Mar 2026"). Fractions 0–1 (5 dp), rates per
1,000 (3 dp), points = percentage points.
"""

import bisect
import math
import re
from datetime import date, timedelta

from ..alerting.rules import fingerprint
from . import attrib

LAG_DAYS = 2              # GA4 settles in ~48h (mirrors fetch.ga4.LAG_DAYS without importing requests)
LATE_DAYS = 7             # Firebase adds events (mostly app_remove) up to ~7 days late: the newest 7 days are
                          # PROVISIONAL — they can only grow (config GA4_LATE_DAYS; the build passes it in)
PROV_NOTE = " · ⏳ Not final — number aur badh sakta hai"   # on an "up" alert that uses provisional days
EST_NOTE = " · kuch din ka GA4 data adhoora tha — total ke hisaab se poora kiya (andaza)"   # an alert on filled days
IMPUTE_MIN_COVERAGE = 0.70   # an incomplete day holding ≥70% of its exact total is filled up to it (≤1.43×: at most
                             # its missing ≤30% is placed by assumption) — live short days read 0.91–0.96 (and a
                             # mass of 0.75–0.9), broken ones ~0.37: left out
EST_MARK_PP = 0.1         # a number the filling moved by under 0.1 point reads the same either way: shown plain (no ≈)
LATE_MIN_USERS = 50       # lateness: an age needs ≥50 re-read users before its share is shown (fewer is noise)
NOT_SET = {"", "(not set)", "(other)", "(none)"}

# ── daily rate + normal band ──
YOUNG_DAYS = 28           # uninstalls by installs of the last 28 days are expected from those installs (see above)
BAND_DAYS = 28            # the 4 weeks before each day: every weekday counted 4 times
BAND_MIN_DAYS = 14        # a median of fewer days is noise, so no band yet
SCALE_DAYS = 56           # the band's WIDTH = how far the 8 weeks before sat from their own normal: a 4-week
                          # spread wobbles so much that a band a third too narrow now and then made "spikes"
BAND_K = 4.0              # ±4 sigmas on log(actual ÷ expected). A year of steady synthetic data with 10–20%
                          # day-to-day noise: ~0.1–0.2 false spikes per app (±3 on a 4-week MAD gave 2–6)
SPREAD_SIGMA = 1.2533     # scales the MEAN absolute deviation to a standard deviation: it wobbles far less than
                          # the MAD (a band a third too narrow now and then is what turned noise into "spikes")
BAND_REL_FLOOR = 0.10     # spread never below 10%, so a flat series (spread 0) doesn't flag wobbles
ARROW_REL = 0.10          # arrow: pooled last-7 rate at least ±10% vs its normal level

SPIKE_LOOKBACK = 3        # the 3 settled days before the provisional ones are judged too (a missed run can't hide
                          # a spike); a rise is looked for in every provisional day as well (late data can raise one)
SPIKE_MIN_USERS = 15      # tiny apps: 3 vs 1 uninstalls is not news
ZERO_MIN_EXPECTED = 20    # 0 on a day that should have ≥20 is a tracking break, not good news
SPIKE_KEEP_DAYS = 7       # a spike alert stays up a week after its (last) day
SPIKE_MERGE_DAYS = 2      # spike days ≤2 days apart are ONE jhatka — one alert, not one per day

DRIFT_MIN_DAYS, DRIFT_MAX_DAYS = 7, 42   # a slow change lasts ≥1 week; look back ≤6 weeks for its start
DRIFT_Z = 4.0             # after vs before, the noise of BOTH counted; ~36 start days are tried, so 4 (not 3):
                          # the same synthetic year gives ~0.25 false drifts per app (3–6 before)
DRIFT_MIN_REL = 0.15                     # smaller moves sit inside the normal weekly swing
DRIFT_SIDE = 0.7                         # a steady shift, not one spike day
DRIFT_MIN_USERS = 30; DRIFT_REL_FLOOR = 0.05   # ≥30 extra (or fewer) uninstalls in total; 5% spread floor
DRIFT_PERSIST = 2                        # seen on 2 daily evaluations …
DRIFT_CONFIRM_DAYS = 3                   # … and still there with ≥3 NEW days since it was first seen (the
                                         # windows of consecutive days share all but one day — not new evidence)
DRIFT_COVER = 0.8                        # ≥80% of the drift days need a rate
STALE_HOURS = 48                         # an app whose GA4 fetch is older than this is shown as "purana"
A28_FILL = 27             # GA4's 28-day actives only count a full 28 days from the app's 28th day of data

# ── cohort curve ──
HEAD_K = 28               # 28 newest complete install days per N: every weekday 4×, same count for every N
HEAD_MIN_COHORTS = 7      # a checkpoint needs ≥1 full week of complete installs
WILSON_Z = 1.96           # 95% interval
BREAK_MIN_PP = 0.5        # a tracking break only spoils an install day if it hit a day-after-install still
                          # losing ≥0.5% of installs (later days lose ~0.1%: leaving it in costs nothing)

# ── survival ("100 me se kitne bache") ──
SURV_RECENT_DAYS = 90     # "abhi": the installs of the last 90 days — vs "hamesha": every install day
THIN_MIN_DAYS = 7         # a day N reached by fewer than a week of install days …
THIN_MIN_USERS = 300      # … or by fewer than 300 installs is "kam data": still shown (faded), never cut
VERDICT_K = 28            # the summary verdict: the newest 4 settled weeks of installs vs the 4 weeks before
VERDICT_DAYS = (7, 3, 1, 0)   # judged 7 days after install; a younger app on the latest of these both windows have
VERDICT_MIN_DAYS = 14     # each window needs ≥2 weeks of clean install days (one incomplete day costs ~8 of 28)
                          # big app: the alerts' breadth rule (BREADTH_MIN of RECENT_K) scaled to the verdict's
                          # window — ≥4/7 of its install days on the moved side (16 of 28) — and the gap must stay
                          # ≥ MIN_PP without its single biggest install day: one campaign day can't carry it
KEY_DAYS = (1, 7, 30, 90, 0, 3, 14, 60, 180, 365)   # the summary's "N din baad" days, most wanted first …
KEY_MAX = 4               # … at most 4, each one the app shows and that enough installs reached
TRI_AVG_WEEKS = 4         # the triangle's "Pichhle 4 hafte ka average" row: ONE set — the 4 newest settled full weeks,
                          # a column only where every one of them reached that day (so it never goes down)

# ── launch: GA4 often holds months of a few TEST installs before an app goes live (see launch_day) ──
LAUNCH_PEAK_DAYS = 14     # the app's scale = its best 2 weeks' typical (median) day — one spike day can't set it
LAUNCH_SHARE = 0.02       # a 7-day window is "live" with ≥2% of that scale × 7 installs, and more than testers ever
                          # install (> LAUNCH_TEST_DAY a day): a trickle is never "live", not even in a small app …
LAUNCH_SUSTAIN_DAYS = 14  # … 14 windows in a row: an era of real installs (a one-off burst of testers is not)
LAUNCH_MIN_WEEK = 7       # the trickle before an era = its typical full week (never under 7 installs: noise) …
LAUNCH_QUIET_X = 3.0      # … × 3: a week under that is test trickle. An era starts a launch only when it lifts the app
                          # above it (a tiny app's run of busier weeks does not); the launch = the first day after
                          # the last trickle week before the era (a slow ramp keeps its start) …
LAUNCH_RUN_DAYS = 3       # … that begins 3 days in a row each above that level (a lone tester day before is not it)
LAUNCH_JUMP_X = 10.0      # but a FLAT stretch there (a week within 3× the one before) followed by a week ≥10× it was a
                          # closed test / QA round, not a ramp: the launch is that jump (a ramp never jumps 10× in a week)
LAUNCH_TEST_DAY = 10      # test installs are a trickle: ≤10 a day on average before the launch — more is real users …
LAUNCH_MAX_HIDDEN = 0.10  # … and never more than 10% of an app's installs: that much before the "launch" is real history
LAUNCH_SURE_DAY = 3       # hidden installs averaging more than 3 a day may be early real users: the page says "shayad test"
YEAR_CLEAR_DAYS = 120     # a date in the data's own year and ≤~4 months old reads without its year ("12–18 Sep"); any
                          # other says it ("16–22 Mar 2026", "22–28 Oct 2025")

# ── adaptive checkpoints ──
NEW_DAYS = 30; STABLE_DAYS = 90
CI_MAX_PP = 1.0           # "big enough": 95% CI at D1/D7/D30 within ±1 point (~≥350 installs/day)
STEEP_PP = 2.0            # a day that still loses ≥2% of installs is shown on its own — that's where the curve's shape lives
STEEP_MAX_N = 30; STABLE_MAX_STEEP_N = 7   # stable = the fast part of the curve ends within the first week
STAGE_HOLD = 7            # 7 daily evaluations in a row before switching to the sparse ladder (no flapping)
LADDER_GROW = (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 14, 21, 30, 45, 60, 90, 120, 150)
LADDER_STABLE = (0, 1, 3, 7, 14, 30, 45, 60, 90, 120, 150); LADDER_STEP = 30
ZOOM_DAYS = 21; ZOOM_DENSE = 14           # 3 weeks of day-by-day detail after a release / an alert
RELEASE_SHARE = 0.05      # a version is "out" once ≥5% of that day's active users run it
UPDATE_SURGE_X = 3.0; UPDATE_MIN_USERS = 100   # app_update users ≥3× their 4-week median (and ≥100)
RELEASE_GAP_DAYS = 3      # an update surge this close to a release is that same release
ROLLOUT_MIN_USERS = 50    # a small (staged) rollout: a new version on ≥50 active users …
ROLLOUT_MIN_DAYS = 3      # … on ≥3 days — fewer is a test build / a few testers (noise): not listed
ROLLOUT_SKIP_WORDS = ("test", "debug", "qa", "internal")   # … and a name with one of these is a test build: not listed
ROLLOUT_SKIP = re.compile(r"(?<![a-z])(%s)" % "|".join(ROLLOUT_SKIP_WORDS), re.I)

# ── recent-change alerts ──
RECENT_K = 7; PREV_K = 28; RECENT_MIN = 5; PREV_MIN = 21; ALL_MIN_COHORTS = 56  # all-time only when ≥8 weeks, else it equals "pehle"
ALERT_RECENT_DAYS = 60    # alerts only on installs of the last ~2 months: what can still be acted on; older = info only
Z_MIN = 3.0               # ~1 in 370 by chance (z already corrected for real day-to-day swings, see dispersion)
MIN_PP = 2.0              # smaller moves aren't worth acting on
MIN_REL = 0.10            # of the SMALLER side (uninstalled or kept): 72%→79% = 25% fewer kept → alerts; 72%→74% = 7% → no
MIN_RECENT_USERS = 300; MIN_EVENTS = 10    # normal approximation needs ≥10 on each side
BIG_RECENT_USERS = 5000; BREADTH_MIN = 4; PERSIST_BIG = 2   # big apps: one bad install day or one run can't fire it
WARN_PP = 5.0; WARN_REL = 0.25; ARROW_PP = 1.0
CLOSE_EVALS = 3           # closes after 3 daily evaluations without the condition
FRESH_EVALS = 3           # "naya" badge for 3 days after opening (notifications / other readers; never the order)
HEAD4 = (0, 1, 7, 30)     # the portfolio table's D columns
STARTED_MAX_WEEKS = 26    # "Shuru" walk-back (cohort_started): at most 26 install weeks back, then "6+ mahine se"
CLOSE_REASONS = ("recovered", "superseded", "window_end", "seed_cleanup", "rule_tuned")   # an episode's close_reason (SPEC_SIMPLIFY)
# ── the alert policy (one rule set for the three GA4 tabs: an alert rests on ≥ 10 FINAL days, is material and holds;
#    the tab's own numbers — bands, drift line, checkpoint rows — are unchanged) ──
ALERT_POLICY = True          # the rules below gate what becomes an alert (off: the alerts exactly as before them)
RULES_V = 2                  # the alert rules' version (eval[app].rules): a lower one is switched over once
SPIKE_ALERT = False          # one unusual day is never an alert (the band shows it)
ZERO_MIN_DAYS = 2            # 0 uninstalls on ≥ 2 settled days = a tracking break alert; one such day is shown only
ALERT_DRIFT_DAYS = 10        # a rate drift alert: ≥ 10 settled days, both directions (never the provisional ones)
COHORT_PERSIST = 3           # a cohort change opens once it held on 3 daily evaluations (≈ 9 install days, all final)
MAT_UNINSTALLS = 50          # material: ≥ 50 more (or fewer) uninstalls a day
GOOD_X = 2.0                 # good news: twice the floor and twice the minimum effect
REOPEN_SEED_DAYS = 14        # the same story back ≤ 14 days after it closed: shown again, never re-sent
CAUSE_BEFORE, CAUSE_AFTER = 3, 10   # a cohort / rate story starting in [R − 3, R + 10] of an open Update impact
                                    # alert's release is that update's: shown with it, never sent on its own

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SEV_ORDER = {"warning": 0, "watch": 1, "good": 2}


# ── small helpers ────────────────────────────────────────────────────────────────────────────────

def _d(s):
    return s if isinstance(s, date) else date.fromisoformat(str(s)[:10])


def _iso(d):
    return d.isoformat() if d else None


def _r(v, dp):
    return None if v is None else round(v, dp)


def z2(x1, n1, x2, n2):
    """Two-proportion z score (pooled standard error) of x1/n1 vs x2/n2; None when it can't be computed.
    A copy of fetch.ga4._z2, so the engine never imports the requests-based fetch module."""
    if not n1 or not n2:
        return None
    p = (x1 + x2) / (n1 + n2)
    se = (p * (1 - p) * (1 / n1 + 1 / n2)) ** 0.5 if 0 < p < 1 else 0
    return round((x1 / n1 - x2 / n2) / se, 2) if se else None


def wilson(x, n, z=WILSON_Z):
    """95% Wilson interval of x/n → (lo, hi); (None, None) without users. GA4 user counts are approximate
    (x can pass n) — p is clamped to 0..1 for the interval only, never in what is shown."""
    if not n:
        return None, None
    p = min(max(x / n, 0.0), 1.0)
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def spread(v, center):
    """Robust-enough standard deviation of v around its median `center`: 1.2533 × mean |x − center|."""
    return SPREAD_SIGMA * sum(abs(x - center) for x in v) / len(v) if v else 0.0


def median(v):
    v = sorted(v)
    n = len(v)
    return (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2) if n else None


def _yr(d, ref):
    """Does date d need its year next to ref (the data's last day)? Yes outside ref's year or older than
    YEAR_CLEAR_DAYS — the tab's page uses the same rule (uniYr)."""
    return ref is not None and (d.year != ref.year or (ref - d).days > YEAR_CLEAR_DAYS)


def fmt_day(d, ref=None):
    """"12 Sep"; with ref, "16 Mar 2026" when the year isn't obvious (_yr)."""
    d = _d(d)
    ref = None if ref is None else _d(ref)
    return "%d %s" % (d.day, MONTHS[d.month - 1]) + (" %d" % d.year if _yr(d, ref) else "")


def fmt_span(a, b, ref=None):
    """"12–18 Sep"; across months "28 Aug–3 Sep"; a single day "12 Sep". With ref (the data's last day) the year
    is said when it isn't obvious: "16–22 Mar 2026", "22–28 Oct 2025" — and on BOTH ends of a span that crosses a
    year ("29 Dec 2025–4 Jan 2026", "20 Aug 2025–16 Sep 2026"): "20 Aug 2025–16 Sep" reads as one month."""
    a, b = _d(a), _d(b)
    ref = None if ref is None else _d(ref)
    if a == b:
        return fmt_day(a, ref)
    if a.year != b.year and ref is not None:
        return "%s %d–%s %d" % (fmt_day(a), a.year, fmt_day(b), b.year)
    y = " %d" % b.year if _yr(a, ref) or _yr(b, ref) else ""
    if (a.year, a.month) == (b.year, b.month):
        return "%d–%d %s%s" % (a.day, b.day, MONTHS[b.month - 1], y)
    return fmt_day(a) + "–" + fmt_day(b) + y


def _minus(s):
    return s.replace("-", "−")


def fmt_pct(p, dp=1):
    """Fraction → "72%" / "4.1%" (dp decimals)."""
    return _minus("%.*f%%" % (dp, p * 100))


def fmt_pp(d):
    """Signed percentage points, trailing ".0" trimmed: +7, −2.5."""
    s = ("%.1f" % abs(d)).rstrip("0").rstrip(".")
    return ("+" if d > 0 else "−" if d < 0 else "") + s


def fmt_rate(r):
    """An uninstall rate (stored per 1,000 active users) as the % the page says: 4.2 → "0.42%" (÷ 10)."""
    x = r / 10
    return _minus(("%.2f" % x if abs(x) >= 0.01 or x == 0 else "%.3f" % x).rstrip("0").rstrip(".")) + "%"


def gone_name(n):
    """The cohort metric's English name: 0 → "same day uninstall", N → "uninstalled within N day(s)"."""
    return "same day uninstall" if n == 0 else "uninstalled within %d day%s" % (n, "" if n == 1 else "s")


def _also_names(ns):
    """The other checkpoints that moved too, in words (never D-codes): "uninstalled within 7, 30 days"."""
    ns = sorted(ns)
    out = ["same day uninstall"] if 0 in ns else []
    rest = [n for n in ns if n]
    if rest:
        out.append("uninstalled within %s day%s" % (", ".join("%d" % n for n in rest),
                                                    "" if rest == [1] else "s"))
    return " aur ".join(out)


def fmt_rel(rel):
    return ("+" if rel > 0 else "−" if rel < 0 else "") + "%d%%" % round(abs(rel) * 100)


def shown_pct(old, new):
    """(old text, new text, shown Δ points): 0 decimals when the exact move is ≥5 points, else 1; the
    shown Δ is shown new − shown old, so the message always adds up."""
    dp = 0 if abs(new - old) * 100 >= 5 else 1
    o, n = float("%.*f" % (dp, old * 100)), float("%.*f" % (dp, new * 100))
    return fmt_pct(old, dp), fmt_pct(new, dp), round(n - o, dp)


# ── daily rate, normal band, spikes, drift ──────────────────────────────────────────────────────

def daily_series(store, E=None, cd=None, late=LATE_DAYS, first=0):
    """Columnar day-by-day arrays from history_start to E: new installs, uninstalling users, the rate
    denominator (active28DayUsers, or activeUsers when the store's den is "dau"), app_update users, the
    rate per 1,000 and its normal band. A day outside every fetched range is unknown (null), never 0.
    The rate stays null for the first A28_FILL days of an app's data (28-day actives still filling up).

    Behind the band (see the module docstring): exp[i] = the uninstalls day i's installs make normal,
    zs[i] = how far the day sits from it in robust sigmas (log scale), med/lo/hi = exp and its band in
    rate units. Every step only looks at days BEFORE i. A day with NO uninstall where ≥ZERO_MIN_EXPECTED
    were expected is a tracking break (broken[i]): shown as 0 and alerted as rate_zero, but never
    counted into a band, a drift or a cohort comparison — it isn't news about users. Only BASE days —
    good, settled (not among the last `late`) and not incomplete — go into a band or a baseline:
    provisional days read low until their late data is in, an incomplete day's install-day split is wrong.
    first = the launch day's index (launch_day): the test days before it are shown, never a baseline."""
    hs, E = _d(store["history_start"]), _d(E or store["window_end"])
    n = max(0, (E - hs).days + 1)
    late = max(0, int(late or 0))
    S = n - late                                # index of the first provisional day
    inc = set()
    for k in ((store.get("flags") or {}).get("incomplete_days") or {}):
        inc.add((_d(k) - hs).days)
    covered = [(_d(a), _d(b)) for a, b in store.get("covered") or []]
    daily = store.get("daily") or {}
    dau = store.get("den") == "dau"
    fill = 0 if dau or store.get("history_capped") else A28_FILL
    new, un, den, upd, rate = [], [], [], [], []
    for i in range(n):
        d = hs + timedelta(days=i)
        r = daily.get(d.isoformat())
        if r is None and not any(a <= d <= b for a, b in covered):
            for arr in (new, un, den, upd, rate):
                arr.append(None)
            continue
        r = r or {}
        dv = r.get("a1") if dau else r.get("a28")
        new.append(r.get("new") or 0)
        un.append(r.get("un") or 0)
        den.append(dv if dv is None else int(dv))
        upd.append(r.get("upd") or 0)
        rate.append(round(un[-1] * 1000 / dv, 3) if dv and i >= fill else None)
    raw = cd["raw"] if cd is not None else _raw_lags(store, hs, n)[1]
    K = YOUNG_DAYS
    # uninstalls by installs of the last K days (from the install-day cells) and by everyone older
    young = [sum(raw[i - L].get(L, 0) for L in range(min(K - 1, i) + 1)) for i in range(n)]
    old = [None if un[i] is None else max(0, un[i] - young[i]) for i in range(n)]
    # running sums over the BASE days only (known, not a tracking break, settled, complete): per lag L, users
    # who left on day L after install (C) and those install days' installs (I) → the usual share leaving on day L
    C = [[0] * (n + 1) for _ in range(K)]
    I = [[0] * (n + 1) for _ in range(K)]
    V = [0] * (n + 1)
    q, dev, exp, zs, med, lo, hi, broken, good, base = [], [], [], [], [], [], [], [], [], []
    for i in range(n):
        a = max(0, i - BAND_DAYS)
        e0 = None
        if un[i] is not None and V[i] - V[a] >= BAND_MIN_DAYS:
            ey = 0.0
            for L in range(min(K - 1, i) + 1):
                ib = I[L][i] - I[L][a]
                if ib > 0 and new[i - L]:
                    ey += new[i - L] * (C[L][i] - C[L][a]) / ib
            e0 = ey + median([old[j] for j in range(a, i) if base[j]])
        q.append(math.log(max(un[i], 0.5) / e0) if e0 else None)     # 0.5: log of a 0-day stays finite
        prior = [q[j] for j in range(a, i) if base[j] and q[j] is not None]
        m = e = z = None
        if e0 and len(prior) >= BAND_MIN_DAYS:
            mq = median(prior)
            e = e0 * math.exp(mq)                                    # what a normal day would have had
            devs = [dev[j] for j in range(max(0, i - SCALE_DAYS), i) if base[j] and dev[j] is not None]
            sc = spread(devs, 0.0) if len(devs) >= BAND_DAYS else spread(prior, mq)
            sc = max(sc, BAND_REL_FLOOR, 1 / math.sqrt(max(e, 1)))
            z = (q[i] - mq) / sc
            if rate[i] is not None and den[i]:
                k = 1000 / den[i]
                m = (round(e * k, 3), round(e * math.exp(-BAND_K * sc) * k, 3), round(e * math.exp(BAND_K * sc) * k, 3))
        exp.append(e), zs.append(z), dev.append(q[i] - mq if z is not None else None)
        med.append(m and m[0]), lo.append(m and m[1]), hi.append(m and m[2])
        broken.append(bool(e is not None and un[i] == 0 and e >= ZERO_MIN_EXPECTED))
        good.append(un[i] is not None and not broken[i])
        base.append(good[i] and first <= i < S and i not in inc)
        V[i + 1] = V[i] + base[i]
        for L in range(K):
            c, iL = C[L], I[L]
            c[i + 1], iL[i + 1] = c[i], iL[i]
            if base[i] and i >= L and new[i - L]:
                c[i + 1] += raw[i - L].get(L, 0)
                iL[i + 1] += new[i - L]
    return {"start": hs, "end": E, "n": n, "new": new, "un": un, "den": den, "upd": upd, "rate": rate,
            "med": med, "lo": lo, "hi": hi, "broken": broken, "exp": exp, "zs": zs, "good": good,
            "base": base, "late": late, "old": old, "C": C, "I": I}


def rate_spikes(ds, n=None):
    """Sudden days (of the first n) that have a band → conditions: the SPIKE_LOOKBACK settled days before the
    provisional ones, and the provisional ones themselves. A LOW reading (a dip, or 0) counts only on a
    settled day — late data can still raise a provisional one; a HIGH one counts on any of them (late data
    only adds), marked prov when the day is still provisional."""
    out = []
    n = ds["n"] if n is None else n
    S = n - ds.get("late", 0)                   # days before index S are settled
    for i in range(max(0, S - SPIKE_LOOKBACK), n):
        r, m, x, e, z = ds["rate"][i], ds["med"][i], ds["un"][i], ds["exp"][i], ds["zs"][i]
        if r is None or m is None:
            continue
        settled = i < S
        day = ds["start"] + timedelta(days=i)
        c = {"day": day, "now": r, "before": m, "lo": ds["lo"][i], "hi": ds["hi"][i], "users": x,
             "expected": e, "z": round(z, 2), "rel": x / e - 1 if e else None, "prov": not settled}
        if x == 0 and e >= ZERO_MIN_EXPECTED:
            if settled:
                out.append(dict(c, family="rate_zero", dir="down", severity="watch"))
        elif z >= BAND_K and x - e >= SPIKE_MIN_USERS:
            out.append(dict(c, family="rate_spike", dir="up", severity="warning"))
        elif z <= -BAND_K and e - x >= SPIKE_MIN_USERS and settled:
            out.append(dict(c, family="rate_spike", dir="down", severity="good"))
    return out


def _expect_from(ds, a, s):
    """Expected uninstalls of any day from the good days [a, s−1] ALONE (the usual share leaving per day after
    install there + their median count from older users) → fn(day index) → raw expected, or None. Kept on
    `ds` per baseline, so judging day after day (rate_drift for each n) reuses what it already worked out."""
    memo = ds.setdefault("_expect", {})
    if (a, s) in memo:
        return memo[(a, s)]
    K, C, I, new = YOUNG_DAYS, ds["C"], ds["I"], ds["new"]
    h = [(C[L][s] - C[L][a]) / (I[L][s] - I[L][a]) if I[L][s] > I[L][a] else 0.0 for L in range(K)]
    eo = median([ds["old"][j] for j in range(a, s) if ds["base"][j]]) or 0
    got = {}

    def f(i):
        if i not in got:
            e = eo + sum(new[i - L] * h[L] for L in range(min(K - 1, i) + 1) if new[i - L])
            got[i] = e if e > 0 else None
        return got[i]
    f.h = h                                     # the usual share leaving per day after install (the split's per 100)
    memo[(a, s)] = f
    return f


def _sp_uc(ds, a, s, aft, cal=None):
    """The split of a daily-uninstalls change (SPEC_SPLIT F3) on ONE fixed base, exactly as rate_drift judges: the base
    days [a, s−1] and the after days `aft`, each with an expected count from _expect_from(ds, a, s) at the host's own
    calibration — cal = what that raw expectation is multiplied by (default: rate_drift's exp(median log(actual ÷
    expected)) over the base days; a rate_spike passes its band's expected ÷ the raw one), so the split's own per-install
    change (actual ÷ expected after − 1) is the alert's → ["uc", mean actual before / after, mean calibrated expected
    before / after (the calibration cancels in xa ÷ xb), the installs a day feeding the expected uninstalls (each lag
    weighted by its usual share leaving: the installs part always has their sign and is at most their change), 100 ×
    the usual share leaving within 28 days]. Read-only."""
    def build():
        f = _expect_from(ds, a, s)
        bef = [j for j in range(max(0, a), s) if ds["base"][j] and f(j)]
        af = [i for i in aft if f(i)]
        if len(bef) < BAND_MIN_DAYS or not af:
            return attrib.no("few")
        c = cal if cal is not None else math.exp(median([math.log(max(ds["un"][j], 0.5) / f(j)) for j in bef]))
        mean = lambda v: sum(v) / len(v)                                   # noqa: E731
        h, new, sh = f.h, ds["new"], sum(f.h)

        def feed(i):                                                       # the young part of f(i) ÷ Σh
            return sum((new[i - L] or 0) * h[L] for L in range(min(YOUNG_DAYS - 1, i) + 1)) / sh
        nb, na = (mean([feed(j) for j in bef]), mean([feed(i) for i in af])) if sh > 0 else (None, None)
        return attrib.uc(mean([ds["un"][j] for j in bef]), mean([ds["un"][i] for i in af]),
                         c * mean([f(j) for j in bef]), c * mean([f(i) for i in af]), nb, na, 100 * sh)
    return attrib.safe(build)


def rate_drift(ds, n=None, want=None, min_days=DRIFT_MIN_DAYS):
    """A slow, steady change that ends at day n−1 (default E) → {since, before, now, rel, z, dir, …} or
    None. For every start s 7–42 days back, the days since s are judged against what the 4 weeks before
    s make expected (so the new level can't leak into its own baseline, and installs are allowed for):
    z = mean log(actual ÷ expected) after vs its median before, with the noise of BOTH. The largest |z|
    wins (ties: the earlier s). before / now = rate per 1,000 expected at the old level vs actual.
    want = "up" / "down": only a change that way (see drift_now)."""
    n, best = ds["n"] if n is None else n, None
    for L in range(min_days, DRIFT_MAX_DAYS + 1):
        s = n - L
        if s < BAND_MIN_DAYS:
            break
        a = max(0, s - BAND_DAYS)
        bef = [j for j in range(a, s) if ds["base"][j]]
        aft = [i for i in range(s, n) if ds["good"][i] and ds["rate"][i] is not None and ds["den"][i]]
        if len(aft) < DRIFT_COVER * L or len(bef) < BAND_MIN_DAYS:
            continue
        f = _expect_from(ds, a, s)
        eb = [(j, f(j)) for j in bef]
        ea = [(i, f(i)) for i in aft]
        rb = [math.log(max(ds["un"][j], 0.5) / e) for j, e in eb if e]
        ra = [math.log(max(ds["un"][i], 0.5) / e) for i, e in ea if e]
        if len(rb) < BAND_MIN_DAYS or len(ra) < DRIFT_COVER * L:
            continue
        mb = median(rb)
        su = sum(ds["un"][i] for i, e in ea if e)
        se_ = sum(e * math.exp(mb) for i, e in ea if e)              # expected at the old level
        sd = sum(ds["den"][i] for i, e in ea if e)
        pois = 1 / math.sqrt(max(se_ / len(ra), 1))
        sc = max(spread(rb, mb), DRIFT_REL_FLOOR, pois)
        shift = sum(ra) / len(ra) - mb               # a MEAN after: a start too early dilutes it (the true start wins)
        z = shift / (sc * math.sqrt(1 / len(ra) + 1.571 / len(rb)))        # 1.571: a median's extra noise
        rel = su / se_ - 1 if se_ else 0.0
        side = sum(1 for x in ra if (x > mb if shift > 0 else x < mb)) / len(ra)
        extra = abs(su - se_)
        if want and (rel > 0) != (want == "up"):
            continue
        if (abs(z) >= DRIFT_Z and abs(rel) >= DRIFT_MIN_REL and (rel > 0) == (shift > 0) and side >= DRIFT_SIDE
                and extra >= DRIFT_MIN_USERS):
            if best is None or abs(z) >= abs(best["z"]):              # >= : a longer window = an earlier s
                best = {"since": ds["start"] + timedelta(days=s), "before": se_ * 1000 / sd, "now": su * 1000 / sd,
                        "rel": rel, "z": round(z, 2), "dir": "up" if rel > 0 else "down", "days": L, "users": su,
                        "extra": round(extra), "base_from": ds["start"] + timedelta(days=a),
                        "base_to": ds["start"] + timedelta(days=s - 1), "_win": (a, s, [i for i, e in ea if e])}
    if best is not None:                         # the split of the change it reports (read-only, SPEC_SPLIT F3)
        sp = _sp_uc(ds, *best.pop("_win"))
        if sp is not None:
            best["sp"] = sp
    return best


def drift_now(ds, n=None):
    """The drift at day n−1 (default E): a RISE may end on the provisional days (late data only adds
    uninstalls — a rise already visible is real; marked prov; drift windows run up to 6 weeks, so the few
    provisional days still reading low barely dilute it), a FALL is judged on settled days only, ending at
    the last settled day. A rise wins over a fall (the bad news is the one to act on)."""
    n = ds["n"] if n is None else n
    late = ds.get("late", 0)
    up = rate_drift(ds, n, "up")
    if up:
        return dict(up, prov=late > 0)
    down = rate_drift(ds, n - late, "down")
    return dict(down, prov=False) if down else None


def alert_drift(ds, n=None):
    """The drift an ALERT may rest on (the policy): ≥ ALERT_DRIFT_DAYS settled days in either direction (never the
    provisional ones), material (≥ MAT_UNINSTALLS more / fewer a day; fewer — good news — needs GOOD_X × that and
    |z| ≥ GOOD_X × DRIFT_Z / 2). A rise wins over a fall. → the drift_now-shaped dict or None."""
    n = ds["n"] if n is None else n
    S = n - ds.get("late", 0)
    for want in ("up", "down"):
        d = rate_drift(ds, S, want, ALERT_DRIFT_DAYS)
        if not d:
            continue
        per_day = d["extra"] / max(1, d["days"])
        good = want == "down"
        if per_day >= (GOOD_X if good else 1.0) * MAT_UNINSTALLS and (not good or abs(d["z"]) >= GOOD_X * DRIFT_Z / 2
                                                                      and abs(d["rel"]) >= GOOD_X * DRIFT_MIN_REL):
            return dict(d, prov=False)
    return None


def cohort_material(c):
    """Is a cohort condition material? ≥ MAT_UNINSTALLS more uninstalls a day by its installs (fewer — good news —
    GOOD_X × that, and ≥ GOOD_X × MIN_PP points)."""
    try:
        days = (_d(c["installs_to"]) - _d(c["installs_from"])).days + 1
    except (TypeError, ValueError):
        return False
    per_day = abs(c["now"] - c["before"]) * (c.get("users") or 0) / max(1, days)
    if c["dir"] == "down":
        return per_day >= GOOD_X * MAT_UNINSTALLS and abs(c["delta_pp"] or 0) >= GOOD_X * MIN_PP
    return per_day >= MAT_UNINSTALLS


def _story_start(x):
    last = x.get("last") or {}
    v = x.get("since") or last.get("since") or x.get("installs_from") or last.get("installs_from") or x.get("day")
    return _d(v) if v else None


def policy_seed(c, eps_before, closed_before, E):
    """Should a NEW cohort / rate_drift episode be shown but never sent? — the same story closed ≤ REOPEN_SEED_DAYS
    ago (not by a rule change), or an open Update impact alert of the same direction whose release is in
    [start − CAUSE_AFTER, start + CAUSE_BEFORE] (one cause, one alert)."""
    a = _story_start(c)
    for e in closed_before:
        if (e.get("family") == c["family"] and e.get("dir") == c["dir"] and e.get("closed")
                and e.get("close_reason") != "rule_tuned" and (_d(E) - _d(e["closed"])).days <= REOPEN_SEED_DAYS):
            return True
    for e in eps_before:
        rel = (e.get("last") or {}).get("release") or {}
        if e.get("family") in ("impact", "impact_late") and e.get("dir") == c["dir"] and rel.get("date") and a:
            R = _d(rel["date"])
            if R - timedelta(days=CAUSE_BEFORE) <= a <= R + timedelta(days=CAUSE_AFTER):
                return True
    return False


# ── incomplete days: the near-complete ones filled up to their exact total ─────────────────────────

def _lr_scale(items, ratio):
    """[(key, users)] → {key: users × ratio}, rounded by largest remainder so they add up to round(Σ × ratio) — whole
    users, ties by key (deterministic). fetch.ga4_uninstall._scale_day's rule (copied: the engine never imports the
    requests-based fetch module)."""
    want = int(round(sum(u for _, u in items) * ratio))
    raw = [(k, u * ratio) for k, u in items]
    got = {k: int(x) for k, x in raw}
    for k, x in sorted(raw, key=lambda kx: (int(kx[1]) - kx[1], str(kx[0])))[:max(0, want - sum(got.values()))]:
        got[k] += 1
    return got


def _pos(v, dflt=1.0):
    """A positive number, else dflt (a scale read from the store)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return dflt
    return v if v > 0 else dflt


def fill_days(store, min_cov=IMPUTE_MIN_COVERAGE):
    """The store as the engine reads it: each flagged incomplete event day whose cells (placed + unplaced) hold ≥
    min_cov of what a complete day holds is FILLED. A complete day holds its exact app_remove users (daily un, the
    date × eventName report) × the day's scale: the app's users-cell scale (flags.users_k) — or, for an events day,
    the scale its events were put on (cell_src k) — 1 when unknown; the target the events path scales its days to, so
    a filled day sits on the scale of its complete neighbours (live: every app's scale is 1, the day adds up to its
    exact un). Filled = every cell of that event day (and its unplaced count) scaled up as ONE (_lr_scale, the events
    path's largest-remainder rounding), so the day adds up to that total. Assumed: the users GA4 left out of the day
    sat on the install days like the ones it returned. Coverage = the cells now ÷ that total, or the fetch's own
    flagged reading when lower. A day under min_cov (or with no uninstalls to scale to) stays flagged incomplete —
    excluded as before. Never scaled down (a day already at its total is only marked).
    Non-destructive (the store keeps its raw cells and flags: a later complete re-read simply replaces them, and
    keep_best keeps grading the raw reads): a new dict that shares every untouched cell with `store`;
    flags.incomplete_days = the days still left out, and "_est" = {"days": {day: coverage} filled, "add": {install
    day: {lag: users added}}} — what takes the estimate back out. A store without a filled day comes back as it is."""
    if "_est" in store:
        return store
    fl = store.get("flags") or {}
    inc = fl.get("incomplete_days") or {}
    if not inc:
        return store
    k_app, src = _pos(fl.get("users_k")), store.get("cell_src") or {}
    at = {}
    for d in inc:
        try:
            at[_d(d).toordinal()] = d
        except ValueError:
            continue
    items = {d: [] for d in at.values()}
    cells, unpl, daily = store.get("cohorts") or {}, store.get("unplaced") or {}, store.get("daily") or {}
    for f, lags in cells.items():
        try:
            fo = _d(f).toordinal()
        except ValueError:
            continue
        for lag, u in lags.items():
            d = at.get(fo + int(lag))
            if d is not None and u:
                items[d].append(((f, lag), int(u)))
    for d in items:
        if unpl.get(d):
            items[d].append((None, int(unpl[d])))
    keep, est, add = {}, {}, {}
    new_c = new_u = None
    for d in sorted(inc):
        s = src.get(d) or {}
        k = _pos(s.get("k"), k_app) if s.get("src") == "events_scaled" else k_app
        want = int((daily.get(d) or {}).get("un") or 0) * k
        got = sum(u for _, u in items.get(d) or [])
        cov = got / want if want > 0 else 0.0
        f = inc[d]
        if isinstance(f, (int, float)) and not isinstance(f, bool):
            cov = min(cov, f)                          # the fetch's own reading counts too: the lower one decides
        if d not in items or cov < min_cov:
            keep[d] = inc[d]
            continue
        est[d] = round(cov, 4)
        if got >= want:
            continue                                   # holds its total already: marked, never trimmed
        old = dict(items[d])
        for key, v in _lr_scale(items[d], want / got).items():
            if v == old[key]:
                continue
            if key is None:
                new_u = dict(unpl) if new_u is None else new_u
                new_u[d] = v
                continue
            f, lag = key
            new_c = dict(cells) if new_c is None else new_c
            if new_c[f] is cells[f]:
                new_c[f] = dict(cells[f])
            new_c[f][lag] = v
            a = add.setdefault(f, {})
            a[int(lag)] = a.get(int(lag), 0) + v - old[key]
    if not est:
        return store
    out = dict(store, flags=dict(fl, incomplete_days=dict(sorted(keep.items()))), _est={"days": est, "add": add})
    if new_c is not None:
        out["cohorts"] = new_c
    if new_u is not None:
        out["unplaced"] = new_u
    return out


# ── cohort curve ────────────────────────────────────────────────────────────────────────────────

def cohort_data(store, E=None, broken=None):
    """Per install day c in [history_start, E] (index i = c − history_start): n[i] = new installs,
    cum[i] = cumulative uninstalling users for lags 0..age (age = E − c), raw[i] = {lag: users}.
    `broken` = daily_series' tracking-break flags (same index), see mark_breaks. A store fill_days filled also
    gives est = {event-day index: coverage} of its filled days and addc = {install-day index: cumulative users
    the filling added, by lag} — what takes the estimate back out (the cells exactly as GA4 returned them)."""
    hs, E = _d(store["history_start"]), _d(E or store["window_end"])
    H = max(0, (E - hs).days + 1)
    n, raw = _raw_lags(store, hs, H)
    fill = store.get("_est") or {}
    est, addc = {}, {}
    for k, cov in (fill.get("days") or {}).items():
        i = (_d(k) - hs).days
        if 0 <= i < H:
            est[i] = cov
    for f, lags in (fill.get("add") or {}).items():
        i = (_d(f) - hs).days
        if 0 <= i < H:
            row, run = [0] * (H - i), 0
            for lag in range(H - i):
                run += lags.get(lag, 0)
                row[lag] = run
            if run:
                addc[i] = row
    cum = []
    unplaced, over = sum((store.get("unplaced") or {}).values()), 0
    for i in range(H):
        lags, age = raw[i], H - 1 - i
        row, run = [0] * (age + 1), 0
        for lag in range(age + 1):
            run += lags.get(lag, 0)
            row[lag] = run
        if not n[i]:
            unplaced += run                    # uninstalls with no install count to sit against: shown, not used
        elif run > n[i]:
            over += 1                          # GA4 counts are approximate — shown, never clipped
        cum.append(row)
    inc = sorted(i for i in ((_d(k) - hs).days for k in (store.get("flags") or {}).get("incomplete_days") or {})
                 if 0 <= i < H)
    cd = {"hs": hs, "E": E, "H": H, "n": n, "cum": cum, "raw": raw, "inc": inc, "est": est, "addc": addc,
          "flags": {"unplaced_users": int(unplaced), "over_100": over}}
    mark_breaks(cd, broken)
    return cd


def mark_breaks(cd, broken):
    """Tracking-break days (daily_series' broken flags) → what an alert comparison leaves out. A break on
    day b hides that day's app_remove of EVERY install day, at a different day-after-install each. It only
    matters where that day still loses a real share of installs: nb[i] = the first break ≥ install day i,
    lmat = the last day-after-install (≤ STEEP_MAX_N) still losing ≥ BREAK_MIN_PP % of installs. Install
    day i is left out of checkpoint N when its break falls on day 0..min(N, lmat) after install — so one
    GA4 hiccup costs the 8 or so install days around it, not every checkpoint for months."""
    H, n, raw = cd["H"], cd["n"], cd["raw"]
    brk = [bool(broken and i < len(broken) and broken[i]) for i in range(H)]
    nb, nxt = [H] * H, H
    for i in range(H - 1, -1, -1):
        if brk[i]:
            nxt = i
        nb[i] = nxt
    lmat = 0
    for L in range(min(STEEP_MAX_N, H - 1) + 1):
        top = H - 1 - L
        on = users = 0
        for i in range(max(0, top - HEAD_K + 1), top + 1):
            if n[i] and not brk[i + L]:
                on, users = on + raw[i].get(L, 0), users + n[i]
        if users and on * 100 / users >= BREAK_MIN_PP:
            lmat = L
    cd["nb"], cd["lmat"] = nb, lmat
    cd["breaks"] = [i for i in range(H) if brk[i]]
    # incomplete days (cells GA4 never returned in full): ni[i] = the first one ≥ install day i. Unlike a
    # break it can hide a share of ANY day-after-install, so it spoils every checkpoint whose days it touches
    inc, ni, nxt = set(cd.get("inc") or []), [H] * H, H
    for i in range(H - 1, -1, -1):
        if i in inc:
            nxt = i
        ni[i] = nxt
    cd["ni"] = ni
    return cd


def launch_day(n):
    """Daily installs from history_start (n[i]; None = unknown, read as 0) → the index of the app's LAUNCH day:
    the first day of sustained real installs. GA4 often holds months of a handful of test installs before an app
    goes live; counted in, they stretch every table back years and put testers into the curves.
      1. scale = the app's best LAUNCH_PEAK_DAYS days' median day (its own size; one spike can't set it);
         live = a 7-day window with ≥ max(LAUNCH_SHARE × 7 × scale, 7 × LAUNCH_TEST_DAY) installs — more than
         testers ever install, so a trickle is never live (in a 40-a-day app neither); an ERA = LAUNCH_SUSTAIN_DAYS
         or more live windows in a row (fewer at the young end: every window left);
      2. per era, from its first window L0: quiet = max(LAUNCH_MIN_WEEK, LAUNCH_QUIET_X × the typical full week
         before L0). The era starts a launch only when there are such weeks and its own typical window (its first
         LAUNCH_SUSTAIN_DAYS) is ≥ quiet — a clear step up from what came before (no step: a busier stretch of the
         same app, never a launch). Its launch day is the first day after the last window under quiet before L0
         that begins LAUNCH_RUN_DAYS days each > quiet ÷ 7 (by L0's first live week): a slow ramp keeps its first
         days (they are above the trickle), a lone tester day followed by quiet ones is not it. Unless a flat week
         or more above the trickle then jumps ≥ LAUNCH_JUMP_X in a week (a closed test / QA round right before the
         launch — a ramp never does that): then the launch is the last such jump;
      3. only a TEST trickle is hidden: on average ≤ LAUNCH_TEST_DAY installs a day before that day and ≤
         LAUNCH_MAX_HIDDEN of all installs — else it was real history (a smaller era before a big one);
      4. the launch = the LAST era's launch day that passes 3: a burst of testers before the real launch (its own
         short era, then back to the trickle) is hidden with the trickle, while a relaunch after a pause keeps the
         first launch (the first era's real installs fail 3 for the relaunch). None passes → the first day with
         installs — nothing hidden when test and real can't be told apart (a tiny app never has a live window).
    No installs at all → 0."""
    n = [max(0, int(v or 0)) for v in n]
    H = len(n)
    first = next((i for i, v in enumerate(n) if v > 0), None)
    if first is None:
        return 0
    if H - first < 7:
        return first
    run = [0]
    for v in n:
        run.append(run[-1] + v)
    wk = [run[j + 7] - run[j] for j in range(H - 6)]           # installs of the 7 days from day j
    w = min(LAUNCH_PEAK_DAYS, H - first)
    scale = max(median(n[i - w + 1:i + 1]) for i in range(first + w - 1, H))
    hi = max(LAUNCH_SHARE * 7 * scale, 7 * LAUNCH_TEST_DAY)
    streak = [0] * (len(wk) + 1)                               # streak[j] = live windows in a row from j on
    for j in range(len(wk) - 1, -1, -1):
        streak[j] = streak[j + 1] + 1 if wk[j] >= hi else 0
    launch = first
    for L0 in range(first, len(wk)):
        if not streak[L0] or (L0 > first and streak[L0 - 1]) or streak[L0] < min(LAUNCH_SUSTAIN_DAYS, len(wk) - L0):
            continue                                           # not the first window of an era
        before = wk[first:max(first, L0 - 6)]                  # full weeks that end before L0
        if not before:
            continue                                           # live from its first week: no trickle to hide
        quiet = max(LAUNCH_MIN_WEEK, LAUNCH_QUIET_X * median(before))
        if median(wk[L0:L0 + LAUNCH_SUSTAIN_DAYS]) < quiet:
            continue                                           # no step up from the weeks before: not a launch
        q = next((j for j in range(L0 - 1, first - 1, -1) if wk[j] < quiet), None)
        start, lvl = (first if q is None else q + 1), quiet / 7
        L = next((d for d in range(start, min(H, L0 + 7))      # L0 is a WINDOW's first day: the launch is in it
                  if all(n[k] > lvl for k in range(d, min(H, d + LAUNCH_RUN_DAYS)))), L0)
        jump = [d for d in range(max(L + 7, first + 14), min(len(wk), L0 + 7))  # a flat week or more, then a jump
                if wk[d] >= LAUNCH_JUMP_X * max(wk[d - 7], 1) and wk[d - 7] <= LAUNCH_QUIET_X * max(wk[d - 14], 1)]
        L = jump[-1] if jump else L
        if L > first and run[L] <= LAUNCH_TEST_DAY * (L - first) and run[L] <= LAUNCH_MAX_HIDDEN * run[H]:
            launch = L                                         # a test trickle before it (else real users: kept)
    return launch


def cut_cohorts(cd, i0):
    """The install days from index i0 on (the launch) as cohort data of their own. Slices only: nothing is
    copied or dropped — the days before stay in `cd` (shown on request, see evaluate_app)."""
    if not i0:
        return cd
    return {"hs": cd["hs"] + timedelta(days=i0), "E": cd["E"], "H": cd["H"] - i0, "n": cd["n"][i0:],
            "cum": cd["cum"][i0:], "raw": cd["raw"][i0:], "inc": [i - i0 for i in cd["inc"] if i >= i0],
            "est": {i - i0: c for i, c in (cd.get("est") or {}).items() if i >= i0},
            "addc": {i - i0: r for i, r in (cd.get("addc") or {}).items() if i >= i0},
            "flags": cd["flags"]}


def _pool(cd, i0, i1, N, per=False, clean=False, skip=None):
    """Σ uninstalled-by-N and Σ installs over the NON-EMPTY cohorts with index in [i0, i1] that are complete
    for N → (x, n, k[, [(x_c, n_c, i)]]). clean: also skip install days with a tracking break in days
    0..min(N, lmat) or an incomplete day in days 0..N (see mark_breaks). skip: install-day indexes left out
    as well."""
    x = n = k = 0
    each = []
    nb = cd.get("nb") if clean else None
    ni = cd.get("ni") if clean else None
    reach = min(N, cd.get("lmat", N))
    for i in range(max(0, i0), min(i1, cd["H"] - 1 - N) + 1):
        nc = cd["n"][i]
        if not nc or (nb and nb[i] <= i + reach) or (ni and ni[i] <= i + N) or (skip and i in skip):
            continue
        xc = cd["cum"][i][N]
        x, n, k = x + xc, n + nc, k + 1
        if per:
            each.append((xc, nc, i))
    return (x, n, k, each) if per else (x, n, k)


def _left_out(cd, i, N):
    """Why install day i can't count for checkpoint N (_pool clean's rules): "inc" = a still-incomplete day in its
    days 0..N after install, "brk" = a tracking break in days 0..min(N, lmat) — else None."""
    ni, nb = cd.get("ni"), cd.get("nb")
    if ni and ni[i] <= i + N:
        return "inc"
    if nb and nb[i] <= i + min(N, cd.get("lmat", N)):
        return "brk"
    return None


def _pick(cd, top, K, need, N, skip=None):
    """The install days a comparison window pools for checkpoint N → (idx ascending, w0, fb). Normally the K days
    ending at `top` (w0 = top − K + 1) that have installs, can count (_left_out) and are not in `skip`. When
    still-incomplete days (or tracking breaks) leave fewer than `need` of them — and it is THEM (without them the
    window would hold `need`), or nothing is left at all — it FALLS BACK to the newest EARLIER K-day window where the
    same rule holds (≥ need such days), and on while a step back only gains install days (so the K days right before
    the spoiled ones when they are clean): the window slides back one day at a time, never past a claimed (`skip`)
    day. Always ONE stretch of K consecutive install days — never a few clean days newer than the spoiled ones pooled
    with older ones (a "recent" number made mostly of installs months older, yet dated — and judged recent — by its
    newest day); those few are left out with the spoiled ones. No such window (the history's start): only a window
    that would be EMPTY takes the fullest one it passed. w0 = the window's first day. fb = {event-day index: "inc" |
    "brk"} of the days that spoil install days from that window to `top` (None: no fall-back)."""
    n, H = cd["n"], cd["H"]
    top = min(top, H - 1 - N)
    w0 = top - K + 1

    def use(i):
        return bool(n[i]) and not _left_out(cd, i, N) and not (skip and i in skip)

    idx = [i for i in range(max(0, w0), top + 1) if use(i)]
    lost = sum(1 for i in range(max(0, w0), top + 1) if n[i] and _left_out(cd, i, N))
    if len(idx) >= need or not lost or (idx and len(idx) + lost < need):
        return idx, w0, None
    j, cnt, got, most = top, len(idx), None, (0, None)
    while j - K >= 0 and not (skip and j in skip):  # slide [j−K+1, j] one day back: j leaves, j−K comes in
        step = use(j - K) - use(j)
        if got is not None and step <= 0:
            break                                    # holds `need` and no longer only gains install days: this one
        cnt += step
        j -= 1
        if cnt >= need:
            got = j
        elif cnt > most[0]:
            most = (cnt, j)                          # the fullest window passed (the newest of equals)
    if got is None:
        if idx or most[1] is None:
            return idx, w0, None
        got = most[1]
    a = got - K + 1
    fb = {}
    for i in range(max(0, a), top + 1):
        why = _left_out(cd, i, N) if n[i] else None
        if why:
            fb[cd["ni"][i] if why == "inc" else cd["nb"][i]] = why
    return [i for i in range(max(0, a), got + 1) if use(i)], a, fb


def _sum(cd, idx, N):
    """Σ uninstalled-by-N, Σ installs over the install days `idx` (from _pick) → (x, n, k, [(x_c, n_c, i)])."""
    x = n = 0
    each = []
    for i in idx:
        xc, nc = cd["cum"][i][N], cd["n"][i]
        x, n = x + xc, n + nc
        each.append((xc, nc, i))
    return x, n, len(idx), each


def _added(cd, idx, N):
    """Users fill_days added to install days `idx` by day N → (Σ, per day): x minus these = the cells exactly as GA4
    returned them."""
    addc = cd.get("addc") or {}
    per = [addc[i][N] if i in addc else 0 for i in idx]
    return sum(per), per


def _est_of(cd, idx, N, x, added, n, pp=None):
    """How much of a pooled number (x uninstalled of n installs, by day N) rests on filled days (fill_days) → None when
    the filling moved it by under EST_MARK_PP points (it reads the same either way), else {days: the filled event days
    its install days × 0..N touch, first / last (ISO), lo / hi: their coverage, share: the users added ÷ x, pp: the
    points they added}. pp: the points to judge by instead (verdict: the more of its two numbers — pooled over both
    windows, a number the filling moved could read under EST_MARK_PP and lose its "≈")."""
    est = cd.get("est") or {}
    if not est or not idx or not added or not n:
        return None
    pp = added * 100 / n if pp is None else pp
    if pp < EST_MARK_PP:
        return None
    ev = sorted(est)
    hit = set()
    for i in idx:
        hit.update(ev[bisect.bisect_left(ev, i):bisect.bisect_right(ev, i + N)])
    if not hit:
        return None
    hs, cov = cd["hs"], [est[e] for e in hit]
    return {"days": len(hit), "first": _iso(hs + timedelta(days=min(hit))), "last": _iso(hs + timedelta(days=max(hit))),
            "lo": round(min(cov), 4), "hi": round(max(cov), 4), "share": round(added / x, 5) if x else 0.0,
            "pp": round(pp, 2)}


def _fb_out(cd, *fbs):
    """The fall-backs of a comparison's windows (_pick) → None, or what the row says: {recent, prev (which window
    fell back), n: the excluded days passed, days: the newest ≤3 of them (ISO), kind: "inc" | "brk" | "both"}."""
    if not any(fb for fb in fbs):
        return None
    ev = {}
    for fb in fbs:
        for e, why in (fb or {}).items():
            ev[e] = why if ev.get(e) in (None, why) else "both"
    kinds = set(ev.values())
    top3 = sorted(ev)[-3:]
    return {"recent": bool(fbs[0]), "prev": bool(len(fbs) > 1 and fbs[1]), "n": len(ev),
            "days": [_iso(cd["hs"] + timedelta(days=e)) for e in top3],
            "kind": kinds.pop() if len(kinds) == 1 else "both"}


def _told(cd, idx, w0, top, fb):
    """The install days a firing row TELLS (claimed once it is sent): its whole window — or, after a fall-back, only
    the days it pooled (the excluded ones it passed were not judged) → [[from, to]] ISO."""
    if not fb:
        return [list(_win(cd, w0, top))]
    return _add_ranges([], [_win(cd, i, i) for i in idx])


def _judge(xr, nr, each, xb, nb, phi, sample):
    """The recent days (xr of nr, per day `each`) vs a base (xb of nb) → (fires, z, Δ points, rel of the smaller side):
    enough users, |z| ≥ Z_MIN after the day-to-day swings (φ), ≥ MIN_PP points, ≥ MIN_REL of the smaller side, and on
    a big app ≥ BREADTH_MIN recent days on the moved side (see compare)."""
    pr, pb = xr / nr, xb / nb
    dpp = round((pr - pb) * 100, 6)              # rounded so float dust can't decide a flag at the edge
    z = z2(xr, nr, xb, nb)
    z = None if z is None else round(z / math.sqrt(phi), 2)
    small = min(pb, 1 - pb)
    relsm = abs(pr - pb) / small if small > 0 else float("inf")
    fires = (sample and xb >= MIN_EVENTS and nb - xb >= MIN_EVENTS and z is not None and abs(z) >= Z_MIN
             and abs(dpp) >= MIN_PP and relsm >= MIN_REL)
    if fires and nr >= BIG_RECENT_USERS:
        moved = sum(1 for xc, nc, _ in each if (xc / nc > pb if dpp > 0 else xc / nc < pb))
        fires = moved >= BREADTH_MIN
    return bool(fires), z, dpp, relsm


def _sample(kr, nr, xr):
    return kr >= RECENT_MIN and nr >= MIN_RECENT_USERS and xr >= MIN_EVENTS and nr - xr >= MIN_EVENTS


def headline_curve(cd, late=0):
    """For EVERY N in 0..H−1: the HEAD_K newest complete install days → p, Wilson lo/hi, users, cohorts k,
    and inc = % of installs uninstalling ON day N (how steep the curve still is). late: an install day c
    counts for N only once c + N is SETTLED (≤ E − late) — provisional days read low, and the curve (and the
    checkpoints chosen from it) must not dip because of them."""
    H = cd["H"]
    out = {k: [] for k in ("p", "lo", "hi", "users", "k", "inc")}
    for N in range(H):
        top = H - 1 - N - late
        x, n, k = _pool(cd, top - HEAD_K + 1, top, N)
        on = sum(cd["raw"][i].get(N, 0) for i in range(max(0, top - HEAD_K + 1), top + 1) if cd["n"][i])
        lo, hi = wilson(x, n)
        out["p"].append(_r(x / n, 5) if n else None)
        out["lo"].append(_r(lo, 5)), out["hi"].append(_r(hi, 5))
        out["users"].append(n), out["k"].append(k)
        out["inc"].append(round(on / n * 100, 3) if n else None)
    return out


def _win(cd, i0, i1):
    """Index window → ISO (from, to), clipped to the history."""
    i0, i1 = max(0, i0), min(i1, cd["H"] - 1)
    return _iso(cd["hs"] + timedelta(days=i0)), _iso(cd["hs"] + timedelta(days=i1))


def dispersion(cd, i0, i1, N):
    """Quasi-binomial dispersion φ of the per-install-day shares uninstalled by N over index window
    [i0, i1] (complete, non-empty days): 1 when the days differ only as much as pure chance would, more
    when real day-to-day swings (weekday, campaign / country mix) add to it — which the plain
    two-proportion z ignores, so on real data it calls noise "significant"."""
    return _phi(_pool(cd, i0, i1, N, per=True, clean=True)[3])


def _phi(each):
    """dispersion's φ of per-install-day (x_c, n_c, i) — 1 for fewer than 2 days or a share of 0 / 1."""
    x, n, k = sum(e[0] for e in each), sum(e[1] for e in each), len(each)
    p = x / n if n else 0
    if k < 2 or not 0 < p < 1:
        return 1.0
    return sum((xc - nc * p) ** 2 / (nc * p * (1 - p)) for xc, nc, _ in each) / (k - 1)


def _as_read(cd, each, N):
    """Per-install-day (x_c, n_c, i) with the users fill_days added taken back out: the cells exactly as GA4 returned
    them."""
    addc = cd.get("addc") or {}
    return [(xc - addc[i][N], nc, i) if i in addc else (xc, nc, i) for xc, nc, i in each]


def _judge_est(cd, N, r, b, phi):
    """_judge on the pooled numbers, AND — when either side's install days touch a day fill_days filled — on the
    cells exactly as GA4 returned them (the added users taken back out, _added): the ESTIMATE RULE. A comparison
    resting on filled days fires only when it fires the same way both with and without the estimate, so no alert
    is ever made by the filling alone. The day-to-day swings φ stay the filled cells' (the noise model): on the cells
    as returned, a filled day's hole alone reads as 4–10× the swings and would silence real changes near it.
    r / b = (x, n, k, each) of the recent days / the base. → (fires, z, Δ points, rel of the smaller side, the
    base's est (_est_of))."""
    xr, nr, kr, each = r
    xb, nb = b[0], b[1]
    fires, z, dpp, relsm = _judge(xr, nr, each, xb, nb, phi, _sample(kr, nr, xr))
    ar, _ = _added(cd, [e[2] for e in each], N)
    ab, _ = _added(cd, [e[2] for e in b[3]], N)
    est = _est_of(cd, [e[2] for e in b[3]], N, xb, ab, nb)
    if fires and (ar or ab):
        f2, _, d2, _ = _judge(xr - ar, nr, _as_read(cd, each, N), xb - ab, nb, phi, _sample(kr, nr, xr - ar))
        fires = f2 and (d2 > 0) == (dpp > 0)
    return fires, z, dpp, relsm, est


def compare(cd, N, skip=None, late=0):
    """Checkpoint N: the RECENT_K newest complete install days (R) vs the PREV_K before them (P) and vs
    every older install day (A, all-time). A base fires when the sample is big enough, the move is
    significant (|z| >= Z_MIN, z = two-proportion z ÷ √φ, φ = the day-to-day dispersion of the 4 weeks
    before, never below 1) AND real (>= MIN_PP points and >= MIN_REL of the smaller side), and — for a
    big app — at least BREADTH_MIN of the recent days individually sit on the moved side.
    skip: install-day indexes left out of R (the ones an alert already covered — see evaluate_app).
    late: "complete" means settled — c + N ≤ E − late (the "down" test; see the module docstring).
    FALL-BACK (_pick): when still-incomplete days (or tracking breaks) leave R under RECENT_MIN install days (P under
    PREV_MIN), it takes the newest earlier window they leave enough in instead (one stretch of install days) —
    row["fallback"] says so (_fb_out), and R / P's from / to are the days pooled. P is always the PREV_K days before
    R's window, A every day before it. A number
    resting on filled days (fill_days) carries "est" (_est_of) and fires only by the ESTIMATE RULE (_judge_est)."""
    top = cd["H"] - 1 - N - late
    ri, rw0, rfb = _pick(cd, top, RECENT_K, RECENT_MIN, N, skip)
    xr, nr, kr, each = R = _sum(cd, ri, N)
    pr = xr / nr if nr else None
    sample = _sample(kr, nr, xr)
    f, t = _win(cd, rw0, top)
    if (skip or rfb) and each:                         # the install days actually in R
        f, t = _win(cd, each[0][2], each[-1][2])
    reach = min(N, cd.get("lmat", N))
    rng = range(max(0, top - RECENT_K + 1), top + 1)
    lost = [cd["nb"][i] for i in rng if cd.get("nb") and cd["n"][i] and cd["nb"][i] <= i + reach]
    gap = [cd["ni"][i] for i in rng if cd.get("ni") and cd["n"][i] and cd["ni"][i] <= i + N]
    re_ = _est_of(cd, ri, N, xr, _added(cd, ri, N)[0], nr)
    row = {"n": N, "late": late, "recent": {"p": _r(pr, 5), "users": nr, "from": f, "to": t, "k": kr, "x": xr,
                                            "est": re_},
           "low_sample": not sample, "prev": None, "all": None,
           "break_day": _iso(cd["hs"] + timedelta(days=min(lost))) if lost else None,
           "inc_day": _iso(cd["hs"] + timedelta(days=min(gap))) if gap else None,
           "_days": ri if rfb else list(range(max(0, top - RECENT_K + 1), top + 1)), "_told": _told(cd, ri, rw0, top, rfb)}
    pi, pw0, pfb = _pick(cd, rw0 - 1, PREV_K, PREV_MIN, N)
    P = _sum(cd, pi, N)
    row["fallback"] = _fb_out(cd, rfb, pfb)
    phi = max(1.0, _phi(P[3]))
    row["phi"] = round(phi, 3)
    A = None
    for name, need in (("prev", PREV_MIN), ("all", ALL_MIN_COHORTS)):
        if name == "all":
            A = _pool(cd, 0, rw0 - 1, N, per=True, clean=True)
        xb, nb, kb, eb = B = P if name == "prev" else A
        if kb < need or not nb or pr is None:
            continue
        fires, z, dpp, relsm, est = _judge_est(cd, N, R, B, phi)
        if name == "prev":
            bf, bt = _win(cd, eb[0][2], eb[-1][2]) if pfb else _win(cd, pw0, rw0 - 1)
        else:
            bf, bt = _win(cd, 0, rw0 - 1)
        row[name] = {"p": _r(xb / nb, 5), "users": nb, "from": bf, "to": bt, "delta_pp": round(dpp, 1), "z": z,
                     "fires": bool(fires), "k": kb, "x": xb, "rel_small": relsm, "exact_pp": dpp, "est": est}
    return row


def _est_cell(cd, i0, i1, N, n):
    """Did the filling (fill_days) move a triangle cell — install days [i0, i1] (n installs) by day N — by ≥
    EST_MARK_PP points? (its "≈")"""
    addc = cd.get("addc") or {}
    if not addc or not n:
        return False
    return sum(addc[i][N] for i in range(max(0, i0), i1 + 1) if i in addc and cd["n"][i]) * 100 / n >= EST_MARK_PP


def _tri_rows(cd, lo, hi, cols, pre=False):
    """The triangle's ISO-week rows over install days [lo, hi] (dates inside cd), newest first; a week cut by lo
    or hi is a partial row. pre: the rows are from before the launch (shown on request only). est = the column
    indexes whose cell the filling moved (_est_cell: "≈")."""
    E, hs, rows = cd["E"], cd["hs"], []
    wk = hi - timedelta(days=hi.weekday())              # Monday of hi's week
    while wk + timedelta(days=6) >= lo:
        a, b = max(wk, lo), min(wk + timedelta(days=6), hi)
        i0, i1 = (a - hs).days, (b - hs).days
        p, est = [], []
        for j, N in enumerate(cols):
            if (E - b).days < N:
                p.append(None)
                continue
            x, n, _ = _pool(cd, i0, i1, N)
            p.append(_r(x / n, 5) if n else None)
            if _est_cell(cd, i0, i1, N, n):
                est.append(j)
        iso = wk.isocalendar()
        rows.append({"week": "%d-W%02d" % (iso[0], iso[1]), "from": _iso(a), "to": _iso(b), "days": i1 - i0 + 1,
                     "users": sum(cd["n"][i0:i1 + 1]), "partial": i1 - i0 + 1 < 7, "p": p, "pre": pre, "est": est})
        wk -= timedelta(days=7)
    return rows


def triangle(cd, cols, late=0, surv=None, pre=None):
    """Install ISO-week × checkpoint grid, newest week first, EVERY week. A cell is shown only when every
    install day of that week is complete for N; ref[N] = the all-time normal (the heat reference) = 1 − the
    "hamesha" survival at N (surv, default survival(cd, late)) over ref_users installs that reached N — the
    summary's "N din baad X bache" exactly, so it never goes down from one column to the next (a column pooled
    on its own mixes in a different set of install days); None past the last day the survival reached.
    avg4[N] = ONE fixed set of install days for every column — the TRI_AVG_WEEKS newest FULL weeks (Mon–Sun) whose
    days are all settled (the last Sunday ≤ E − late and the 27 days before), pooled like the cells → {p, users,
    from, to, prov}; None where not every one of those days reached day N yet (Sunday + N > E), or while the app
    (cd) is younger than those weeks. The same install days in every column, each only ever losing more users:
    the row can never go down from left to right. prov = day N of the newest ones is still provisional (kaccha).
    avg4_set = that set on its own ({from, to, users}; None while the app is younger), so a page whose columns it has
    not reached yet still names it. pre = the cohort data of the WHOLE history when cd starts at the launch (cut_cohorts): the weeks before it
    are added as rows with "pre": True — kept, shown on request."""
    E, hs, H = cd["E"], cd["hs"], cd["H"]
    surv = survival(cd, late) if surv is None else surv
    S = E - timedelta(days=late)
    b = S - timedelta(days=(S.weekday() + 1) % 7)       # the last Sunday ≤ S: the newest settled full week ends there
    a = b - timedelta(days=7 * TRI_AVG_WEEKS - 1)
    ref, ref_users, avg4 = [], [], []
    for N in cols:
        ok = N < len(surv["left"])
        ref.append(_r(1 - surv["left"][N], 5) if ok else None)
        ref_users.append(surv["n"][N] if ok else 0)
        if a < hs or b + timedelta(days=N) > E:
            avg4.append(None)
            continue
        x, n, _ = _pool(cd, (a - hs).days, (b - hs).days, N)
        avg4.append({"p": _r(x / n, 5), "users": n, "from": _iso(a), "to": _iso(b),
                     "prov": b + timedelta(days=N) > S, "est": _est_cell(cd, (a - hs).days, (b - hs).days, N, n)}
                    if n else None)
    rows = _tri_rows(cd, hs, E, cols) if H else []
    if pre is not None and pre["hs"] < hs:
        rows += _tri_rows(pre, pre["hs"], hs - timedelta(days=1), cols, pre=True)
    aset = ({"from": _iso(a), "to": _iso(b), "users": sum(cd["n"][(a - hs).days:(b - hs).days + 1])}
            if hs <= a else None)
    return {"cols": list(cols), "ref": ref, "ref_users": ref_users, "avg4": avg4, "avg4_set": aset, "rows": rows}


def lifetime(cd, ds, first=0):
    """"All time": everyone ever installed (any age) who has uninstalled by now, + the all-time median rate.
    first = the launch day's index in ds (cd already starts there): the test days before it are not the app's."""
    x = sum(cd["cum"][i][-1] for i in range(cd["H"]) if cd["n"][i])
    n = sum(cd["n"])
    rates = [r for r, b in zip(ds["rate"][first:], ds["broken"][first:]) if r is not None and not b]
    return {"p": _r(x / n, 5) if n else None, "users": n, "un": x, "rate_all_med": _r(median(rates), 3)}


def _drop_day(cd, i, late):
    """Install day i counts in a survival curve for days-after-install 0..d−1 → d. Day N must be SETTLED
    (i + N ≤ E − late), and — the rules of every alert comparison (_pool clean) — an incomplete day in i..i+N or
    a tracking break in i..i+min(N, lmat) leaves it out from that N on. Every rule only grows with N, so an
    install day that stops counting never comes back: the installs behind a day N only ever shrink."""
    H = cd["H"]
    d = H - late - i
    ni, nb, lmat = cd.get("ni"), cd.get("nb"), cd.get("lmat", 0)
    if ni and ni[i] < H:
        d = min(d, ni[i] - i)
    if nb and nb[i] < H and nb[i] - i <= lmat:
        d = min(d, nb[i] - i)
    return max(0, d)


def survival(cd, late=0, i0=0, i1=None):
    """Life table (chain ladder) of the install days [i0, i1]: of every 100 installs, how many still have the
    app N days after install. Per day N: h(N) = Σ uninstalls ON day N ÷ Σ users still installed when day N
    began (installs − uninstalls on days 0..N−1), over EVERY install day that counts for N (_drop_day);
    S(N) = Π_{k≤N} (1 − h(k)). So it never rises and never passes 100%, and each N uses all the install days
    that reached it — a day only older installs reached still sits on the same curve (when every install day
    reached N, S(N) is exactly 1 − their pooled uninstall share). GA4 counts are approximate: a day whose
    uninstalls pass the users left is taken as everyone gone (h = 1) and listed in "clipped", never hidden.
    → {from, to, installs, gap_days, gap_inc, gap_brk, x, r, n, k, left, lo, hi, gone, thin_from, clipped};
    installs = every install of [i0, i1]; gap_days = its SETTLED install days with installs that no day N counts,
    said next to the curve by name: gap_inc = those whose GA4 cells are incomplete ("data adhoora"), gap_brk = those
    with a tracking break ("data gayab", 0 uninstalls recorded) — ISO days; per N: x = uninstalls on day N,
    r = users at risk, n / k = installs / install days that reached N, left = S(N), lo / hi = its 95% range
    (Greenwood), gone = S(N−1) − S(N) as a share of the ORIGINAL installs (so the bars add up to the line);
    thin_from = the first N reached by under THIN_MIN_DAYS install days or THIN_MIN_USERS installs ("kam data"
    from there on — shown faded), None when every N has enough. Arrays end at the last N any install reached."""
    H = cd["H"]
    i0, i1 = max(0, i0), H - 1 if i1 is None else min(i1, H - 1)
    dn, dk, dgone, x = [0] * (H + 2), [0] * (H + 2), [0] * (H + 2), [0] * (H + 1)
    reach, installs, gap, ni = 0, 0, ([], []), cd.get("ni")
    for i in range(i0, i1 + 1):
        nc = cd["n"][i]
        installs += nc
        d = _drop_day(cd, i, late) if nc else 0
        if d <= 0:
            if nc and i < H - late:                          # settled, yet no day counts it: the day's own data is
                gap[0 if ni and ni[i] == i else 1].append(_iso(cd["hs"] + timedelta(days=i)))   # incomplete / a break
            continue
        reach = max(reach, d)
        dn[0], dn[d], dk[0], dk[d] = dn[0] + nc, dn[d] - nc, dk[0] + 1, dk[d] - 1
        for lag, u in cd["raw"][i].items():
            if lag < d:
                x[lag] += u
                dgone[lag + 1] += u          # gone on day `lag`: no longer at risk on days lag+1 .. d−1
                dgone[d] -= u
    f, t = _win(cd, i0, i1)
    out = {"from": f, "to": t, "installs": installs, "gap_days": len(gap[0]) + len(gap[1]), "gap_inc": gap[0],
           "gap_brk": gap[1], "thin_from": None, "clipped": []}
    cols = {k: [] for k in ("x", "r", "n", "k", "left", "lo", "hi", "gone")}
    S, gw, shown = 1.0, 0.0, 1.0
    n_run = k_run = g_run = 0
    for N in range(reach):
        n_run, k_run, g_run = n_run + dn[N], k_run + dk[N], g_run + dgone[N]
        r, xN = n_run - g_run, x[N]
        h = xN / r if r > 0 else 0.0
        if xN > 0 and (r <= 0 or xN > r):            # more uninstalls than users left (r ≤ 0 too): all gone, listed
            h = 1.0
            out["clipped"].append(N)
        S *= 1 - h
        if 0 < h < 1:
            gw += xN / (r * (r - xN))
        se = S * math.sqrt(gw)
        left = round(S, 5)
        cols["x"].append(xN), cols["r"].append(r), cols["n"].append(n_run), cols["k"].append(k_run)
        cols["left"].append(left)
        cols["lo"].append(round(max(0.0, S - WILSON_Z * se), 5)), cols["hi"].append(round(min(1.0, S + WILSON_Z * se), 5))
        cols["gone"].append(round(shown - left, 5))
        shown = left
        if out["thin_from"] is None and (k_run < THIN_MIN_DAYS or n_run < THIN_MIN_USERS):
            out["thin_from"] = N
    out.update(cols)
    return out


def verdict(cd, late=0):
    """The summary's one line: at day N (7; a younger app the latest of VERDICT_DAYS both windows have), the
    VERDICT_K newest install days whose day N is SETTLED vs the VERDICT_K before them — how many of 100 still
    have the app. Every one of those install days reached N, so this IS the survival at N (1 − the pooled
    uninstall share), judged by the alert rules (compare): enough users, |z| ≥ Z_MIN after the day-to-day
    swings of the earlier window (dispersion), ≥ MIN_PP points and ≥ MIN_REL of the smaller side, and on a big
    app the breadth rule scaled to the window: ≥ BREADTH_MIN/RECENT_K of its install days on the moved side (16
    of 28 — 4 of 28 would pass on noise alone), and the gap still ≥ MIN_PP without the biggest install day (one
    campaign day can't carry it). Settled days only, so both ways can be news. → {n, recent, prev, delta_pp
    (kept, points), z, fires, dir ("worse" = fewer kept, "better", None), low_sample, fallback, est}, or None while no
    day has both windows (each needs VERDICT_MIN_DAYS clean install days). Like compare: a window that still-incomplete
    days would empty FALLS BACK to the newest earlier window they leave enough in (_pick; fallback = _fb_out, from /
    to = the days pooled), and a verdict resting on filled days (est = _est_of over both windows, judged by the
    more-moved one) is "real" only by the ESTIMATE RULE — the same way with the filled users taken back out."""
    H = cd["H"]
    for N in VERDICT_DAYS:
        top = H - 1 - N - late
        ri, rw0, rfb = _pick(cd, top, VERDICT_K, VERDICT_MIN_DAYS, N)
        pi, pw0, pfb = _pick(cd, rw0 - 1, VERDICT_K, VERDICT_MIN_DAYS, N)
        xr, nr, kr, each = _sum(cd, ri, N)
        xb, nb, kb, eb = _sum(cd, pi, N)
        if kr < VERDICT_MIN_DAYS or kb < VERDICT_MIN_DAYS or not nr or not nb:
            continue
        phi = max(1.0, _phi(eb))
        fires, z, dpp, sample = _vjudge(xr, nr, kr, each, xb, nb, phi)
        ar, _ = _added(cd, ri, N)
        ab, _ = _added(cd, pi, N)
        if fires and (ar or ab):                       # the ESTIMATE RULE (see _judge_est)
            f2, _, d2, _ = _vjudge(xr - ar, nr, kr, _as_read(cd, each, N), xb - ab, nb, phi)
            fires = f2 and (d2 > 0) == (dpp > 0)
        pr, pb = xr / nr, xb / nb
        rf, rt = _win(cd, ri[0], ri[-1]) if rfb else _win(cd, rw0, top)
        bf, bt = _win(cd, pi[0], pi[-1]) if pfb else _win(cd, pw0, rw0 - 1)
        return {"n": N, "recent": {"from": rf, "to": rt, "users": nr, "k": kr, "left": _r(1 - pr, 5)},
                "prev": {"from": bf, "to": bt, "users": nb, "k": kb, "left": _r(1 - pb, 5)},
                "delta_pp": round((pb - pr) * 100, 1), "z": z, "fires": bool(fires),
                "dir": ("worse" if dpp > 0 else "better") if fires else None, "low_sample": not sample,
                "fallback": _fb_out(cd, rfb, pfb),
                "est": _est_of(cd, pi + ri, N, xr + xb, ar + ab, nr + nb, max(ar * 100 / nr, ab * 100 / nb))}
    return None


def _vjudge(xr, nr, kr, each, xb, nb, phi):
    """verdict's rules on one pair of windows → (fires, z, Δ points of the uninstall share, sample)."""
    pr, pb = xr / nr, xb / nb
    sample = (nr >= MIN_RECENT_USERS and min(xr, nr - xr, xb, nb - xb) >= MIN_EVENTS)
    z = z2(xr, nr, xb, nb)
    z = None if z is None else round(z / math.sqrt(phi), 2)
    dpp = round((pr - pb) * 100, 6)
    small = min(pb, 1 - pb)
    relsm = abs(pr - pb) / small if small > 0 else float("inf")
    fires = bool(sample and z is not None and abs(z) >= Z_MIN and abs(dpp) >= MIN_PP and relsm >= MIN_REL)
    if fires and nr >= BIG_RECENT_USERS:
        moved = sum(1 for xc, nc, _ in each if (xc / nc > pb if dpp > 0 else xc / nc < pb))
        xm, nm, _ = max(each, key=lambda e: e[1])              # the biggest install day, left out
        loo = ((xr - xm) / (nr - nm) - pb) * 100 if nr > nm else 0.0
        fires = (moved >= math.ceil(BREADTH_MIN * kr / RECENT_K)
                 and abs(loo) >= MIN_PP and (loo > 0) == (dpp > 0))
    return fires, z, dpp, sample


def key_days(curve, cps):
    """The summary sentence's days: at most KEY_MAX of KEY_DAYS (most wanted first), each one the app shows
    (its checkpoints) and that the curve reached with enough installs (before thin_from) — sorted. A tiny app
    whose whole curve is "kam data" (no such day) gets the days the curve reached instead — shown, marked "kam
    data" on the page, never hidden."""
    reach, cp = len(curve["left"]), set(cps)
    solid = reach if curve["thin_from"] is None else curve["thin_from"]
    got = [N for N in KEY_DAYS if N < solid and N in cp][:KEY_MAX]
    return sorted(got or [N for N in KEY_DAYS if N < reach and N in cp][:KEY_MAX])


def survival_out(cd, late, cps, whole=None):
    """The detail's "survival": every install day since the launch ("all" — hamesha), the last SURV_RECENT_DAYS
    days of installs ("recent" — abhi; None when the app is no older than that: it would be the same curve), the
    verdict, the summary's key days (from "all") and — when test installs before the launch are hidden (whole =
    the cohort data of the whole history) — the same curve WITH them ("with_test", shown on request; else None)."""
    H = cd["H"]
    curve = survival(cd, late)
    recent = survival(cd, late, H - SURV_RECENT_DAYS) if H > SURV_RECENT_DAYS else None
    return {"all": curve, "recent": recent, "verdict": verdict(cd, late), "key_days": key_days(curve, cps),
            "with_test": survival(whole, late) if whole is not None and whole is not cd else None}


def releases(store, ds):
    """Releases, oldest first: the first day a new appVersion reached RELEASE_SHARE of that day's active
    users ("version"), or an app_update surge ("update") not already explained by a nearby release."""
    vers, daily = store.get("versions") or {}, store.get("daily") or {}
    days = sorted(d for d in vers if _d(d) <= ds["end"])
    first, out = {}, []
    for d in days:
        tot = (daily.get(d) or {}).get("a1") or sum(vers[d].values())
        for v, u in vers[d].items():
            if v not in NOT_SET and v not in first and tot and u / tot >= RELEASE_SHARE:
                first[v] = d
    start = days[0] if days else None
    for v, d in first.items():
        if d != start:                                # already out on the first day we have: not a release
            out.append({"date": d, "version": v, "kind": "version"})
    near = sorted(_d(r["date"]) for r in out)
    for i in range(ds["n"]):
        u = ds["upd"][i]
        prior = [x for x in ds["upd"][max(0, i - BAND_DAYS):i] if x is not None]
        if u is None or len(prior) < BAND_MIN_DAYS or u < UPDATE_MIN_USERS or u < UPDATE_SURGE_X * median(prior):
            continue
        d = ds["start"] + timedelta(days=i)
        if any(abs((d - r).days) <= RELEASE_GAP_DAYS for r in near):
            continue                                  # the same rollout (or a version release) — not a new one
        out.append({"date": _iso(d), "version": None, "kind": "update"})
        near.append(d)
    return sorted(out, key=lambda r: (r["date"], r["kind"], r["version"] or ""))


def _share5(u, tot):
    """u ÷ tot as a share, rounded DOWN to 5 decimals (so a share just under RELEASE_SHARE never shows as it);
    None without a total."""
    return math.floor(u * 100000 / tot) / 100000 if tot else None


def small_rollouts(store, ds, rels=None):
    """Small (staged / halted) rollouts, oldest first: every appVersion that releases() does NOT list — it never
    reached RELEASE_SHARE of a day's active users — but was really out to users:
      * not on the store's first versions day at all (a version already there on it, even on a few devices, started
        before our data — its start is unknown, and an old version's tail of users would look like a rollout: not
        listed), and
      * on ≥ ROLLOUT_MIN_USERS active users on ≥ ROLLOUT_MIN_DAYS days (fewer: a test build or a few testers — noise,
        not listed), and
      * its name does not mark a test build (ROLLOUT_SKIP_WORDS — "test", "debug", "qa", "internal", any case: an
        internal / QA track, not a rollout; not listed).
    → [{date, version, kind: "rollout", max_share, last_share, days_seen, till, live, surge, newer}], measured only:
      date        the first day it ran on ≥ ROLLOUT_MIN_USERS users (a few tester devices days before are not the rollout)
      max_share   its highest share of a day's active users (releases()' own share: the version's users ÷ the day's
                  a1, else ÷ the day's versions summed), 5 decimals rounded DOWN (never shown as RELEASE_SHARE)
      last_share  its share on `till`, the newest versions day (0.0 when it is not there any more), likewise
      days_seen   the days it ran on ≥ ROLLOUT_MIN_USERS users
      newer       the first day after `date` a newer version came: a release of releases() ("version"), another small
                  rollout, or an update surge after this rollout's life (below) — None when nothing came after it
      live        it still ran on ≥ ROLLOUT_MIN_USERS users on `till` and nothing newer came (a newer version leaves a
                  tail of users who never updated: that tail is not "still rolling out")
      surge       the update surges releases() lists ("update" rows) within RELEASE_GAP_DAYS of this rollout's life —
                  from `date` to its last day on ≥ ROLLOUT_MIN_USERS users (or the day before `newer` came, if sooner):
                  a staged rollout's ramp can make one, and that row (with its own card and verdict) measured the
                  update while it ran — the page says so instead of "nothing measurable" ([] when none)
    Shown only (the Updates lists' "Staged rollout" rows): no impact card, no verdict, no alert, no zoom — releases()
    and everything it feeds are untouched. The day it reaches RELEASE_SHARE it is a release and leaves this list.
    rels: releases(store, ds) when the caller has it."""
    vers, daily = store.get("versions") or {}, store.get("daily") or {}
    days = sorted(d for d in vers if _d(d) <= ds["end"])
    if not days:
        return []
    rels = releases(store, ds) if rels is None else rels
    out_v = {r["version"] for r in rels if r.get("version")}
    start, till = days[0], days[-1]
    seen, info = set(), {}
    for d in days:
        tot = (daily.get(d) or {}).get("a1") or sum(vers[d].values())
        for v, u in vers[d].items():
            if v in NOT_SET or not u:
                continue
            if d == start:
                seen.add(v)                           # there on the first day we have: started before our data
                continue
            if v in seen or v in out_v:
                continue
            x = info.setdefault(v, {"date": None, "last": None, "max": 0.0, "n": 0, "out": False})
            if tot and u / tot >= RELEASE_SHARE:
                x["out"] = True                       # (a release: releases() lists it — never here too)
            if u >= ROLLOUT_MIN_USERS:
                x["n"] += 1
                x["date"] = x["date"] or d
                x["last"] = d
            if tot:
                x["max"] = max(x["max"], _share5(u, tot))
    keep = {v: x for v, x in info.items()
            if not x["out"] and x["n"] >= ROLLOUT_MIN_DAYS and not ROLLOUT_SKIP.search(str(v))}
    starts = [_d(r["date"]) for r in rels if r.get("kind") == "version"] + [_d(x["date"]) for x in keep.values()]
    surges = sorted(_d(r["date"]) for r in rels if r.get("kind") == "update")
    gap = timedelta(days=RELEASE_GAP_DAYS)
    tot = (daily.get(till) or {}).get("a1") or sum(vers[till].values())
    out = []
    for v, x in keep.items():
        d0 = _d(x["date"])
        nv = min((s for s in starts if s > d0), default=None)                 # a newer version came that day
        end = min(_d(x["last"]), nv - timedelta(days=1)) if nv else _d(x["last"])
        link = [s for s in surges if d0 - gap <= s <= end + gap]
        newer = min([s for s in surges if s > end + gap][:1] + ([nv] if nv else []), default=None)
        u = vers[till].get(v) or 0
        out.append({"date": x["date"], "version": v, "kind": "rollout", "max_share": x["max"],
                    "last_share": _share5(u, tot) or 0.0, "days_seen": x["n"], "till": till,
                    "live": u >= ROLLOUT_MIN_USERS and newer is None, "surge": [_iso(s) for s in link],
                    "newer": _iso(newer) if newer else None})
    return sorted(out, key=lambda r: (r["date"], r["version"]))


# ── adaptive checkpoints ────────────────────────────────────────────────────────────────────────

def checkpoints(cd, curve, H, rels, open_eps, prev_eval, advanced):
    """Which N this app shows and alerts on, and why (see the module docstring)."""
    E, nmax = cd["E"], H - HEAD_MIN_COHORTS
    ci_ns = [N for N in (1, 7, 30) if N <= nmax]
    hw = {N: (curve["hi"][N] - curve["lo"][N]) * 50 if curve["hi"][N] is not None else None for N in ci_ns}
    ci_ok = bool(ci_ns) and all(v is not None and v <= CI_MAX_PP for v in hw.values())
    dsteep = max([N for N in range(1, min(STEEP_MAX_N, nmax) + 1)
                  if curve["inc"][N] is not None and curve["inc"][N] >= STEEP_PP], default=0)
    if H < NEW_DAYS:
        raw = "naya"
    elif H >= STABLE_DAYS and ci_ok and dsteep <= STABLE_MAX_STEEP_N:
        raw = "stable"
    else:
        raw = "badh_raha"
    prev = prev_eval or {}
    if advanced:
        hold = prev.get("stable_hold", 0) + 1 if raw == "stable" else 0
        if raw == "stable" and (not prev_eval or hold >= STAGE_HOLD or prev.get("stage") == "stable"):
            stage = "stable"
        else:
            stage = "badh_raha" if raw == "stable" else raw
    else:
        hold, stage = prev.get("stable_hold", 0), prev.get("stage") or raw
    # zoom: daily detail for ZOOM_DAYS after a release, or after a cohort / drift alert opened
    cands = [(_d(r["date"]) + timedelta(days=ZOOM_DAYS), "release", r) for r in rels
             if 0 <= (E - _d(r["date"])).days <= ZOOM_DAYS]
    cands += [(_d(e["opened"]) + timedelta(days=ZOOM_DAYS), "alert", e) for e in open_eps
              if e.get("family") in ("cohort", "rate_drift")]
    zoom = None
    if cands and stage != "naya":
        until, why, src = max(cands, key=lambda c: c[0])
        if until >= E:
            what = ("Naya version %s" % src["version"] if src.get("version") else "App update") \
                if why == "release" else "Alert"
            when = fmt_day(src["date"] if why == "release" else src["opened"], E)
            zoom = {"until": _iso(until), "reason": why,
                    "label": "%s (%s) — %s tak har din" % (what, when, fmt_day(until, E))}
    if nmax < 0:
        cps = set()
    elif stage == "naya":
        cps = set(range(nmax + 1))
    else:
        ladder = LADDER_GROW if stage == "badh_raha" else LADDER_STABLE
        cps = set(ladder) | set(range(max(ladder) + LADDER_STEP, nmax + 1, LADDER_STEP)) | set(range(dsteep + 1))
        if zoom:
            cps |= set(LADDER_GROW) | set(range(ZOOM_DENSE + 1))
    cps = sorted(N for N in cps if 0 <= N <= nmax)
    per_day = round(sum(cd["n"][-28:]) / max(1, min(28, H)))
    if stage == "naya":
        why = "Sirf %d din ka data — isliye har din dekhte hain" % H
    elif stage == "stable":
        why = "%d din ka data, roz ~%d installs, %d din ke baad hatna dheema — isliye 1, 3, 7, 14, 30… din" % (
            H, per_day, dsteep)
    elif raw == "stable":
        why = "Stable ho raha hai — %d/%d din pakka, tab tak pehle hafte har din" % (hold, STAGE_HOLD)
    elif H < STABLE_DAYS:
        why = "Abhi %d din ka data — 90 din ke baad din door-door ho sakte hain" % H
    elif not ci_ok:
        why = "Roz ~%d installs — uninstall %% me ±1%% se zyada ghat-badh, isliye pehle hafte har din" % per_day
    else:
        why = "%d din tak roz 2%%+ installs hat rahe — isliye pehle hafte har din" % dsteep
    return {"stage": stage, "raw": raw, "stable_hold": hold, "list": cps, "nmax": nmax, "dsteep": dsteep,
            "ci_ok": ci_ok, "zoom": zoom, "why": why}


# ── alerts: conditions → episodes → alert objects ────────────────────────────────────────────────

def cohort_conditions(rows):
    """Group the firing checkpoints per direction into ONE condition (curves are cumulative, so one change
    shows at every later N): headline = the smallest N (newest installs, earliest signal)."""
    fired = {"up": {}, "down": {}}
    for row in rows:
        for base in ("prev", "all"):
            b = row[base]
            if b and b["fires"]:
                fired["up" if b["exact_pp"] > 0 else "down"].setdefault(row["n"], []).append(base)
    by_n = {row["n"]: row for row in rows}
    out = {}
    for dr, ns in fired.items():
        if not ns:
            continue
        N = min(ns)
        row, vs = by_n[N], ns[N]
        b = row["prev"] if "prev" in vs else row["all"]
        now, before = row["recent"]["p"], b["p"]
        _, _, sd = shown_pct(before, now)
        rel = (now - before) / before if before else 0.0
        # warning: a big move in points, or the uninstall share itself jumping by a quarter while it is the
        # SMALL side (4% → 6%). At late checkpoints the small side is the few who kept the app (~5%), where
        # 2 points is "40%" of it — that alone stays a watch, never an escalation to Telegram
        big = abs(sd) >= WARN_PP or (before < 0.5 and b["rel_small"] >= WARN_REL)
        out[dr] = {"family": "cohort", "dir": dr, "unit": "pct",
                   "severity": "good" if dr == "down" else "warning" if big else "watch",
                   "checkpoint": "D%d" % N, "n": N, "also": ["D%d" % k for k in sorted(ns) if k != N], "vs": vs,
                   "now": now, "before": before, "delta_pp": round((now - before) * 100, 1), "rel": round(rel, 4),
                   "z": b["z"], "installs_from": row["recent"]["from"], "installs_to": row["recent"]["to"],
                   "base_from": b["from"], "base_to": b["to"], "since": None, "day": None,
                   "users": row["recent"]["users"], "ns": sorted(ns),
                   # the ESTIMATE RULE held (compare): it rests on filled days — its message says so (EST_NOTE)
                   "est": bool(row["recent"].get("est") or any((row[x] or {}).get("est") for x in vs)),
                   "held": {k: by_n[k]["held"] for k in sorted(ns) if by_n[k].get("held")},
                   "told": {k: by_n[k].get("_told") for k in sorted(ns)}}
        x = _sp_ur(row["recent"], b)                 # the split of the uninstallers' count (SPEC_SPLIT F4)
        if x is not None:
            out[dr]["sp"] = x
    return out


def _sp_ur(recent, base):
    """An uninstall rate's split: the install days' installs per day, base vs recent (the rates are the host's)."""
    if not recent or not base:
        return None
    return attrib.safe(lambda: attrib.rate("ur", base["users"] / base["k"], recent["users"] / recent["k"]))


def _cohort_text(s, ref=None):
    old, new, sd = shown_pct(s["before"], s["now"])
    vs = s.get("vs") or []
    if s.get("old"):         # installs of months ago (old_changes): "pichhle 4 hafte" would read as the last 4 weeks
        span = fmt_span(s["base_from"], s["base_to"], ref)
        basis = ("usse pehle ke 4 hafte (%s) aur usse pehle ke saare installs dono" % span if len(vs) > 1 else
                 "usse pehle ke 4 hafte (%s)" % span if vs == ["prev"] else "usse pehle ke saare installs (%s)" % span)
    else:
        basis = ("pichhle 4 hafte aur all-time dono" if len(vs) > 1 else
                 "pichhle 4 hafte" if vs == ["prev"] else "all-time normal")
    also = (" · %s bhi %s" % (_also_names(int(str(x).lstrip("D")) for x in s["also"]),
                              "upar" if s["dir"] == "up" else "neeche")) if s.get("also") else ""
    n = s["n"] if s.get("n") is not None else int(str(s["checkpoint"]).lstrip("D"))
    name = gone_name(n)
    return "%s %s → %s — %s ke installs, %s se %s%s" % (
        name[:1].upper() + name[1:], old, new, fmt_span(s["installs_from"], s["installs_to"], ref), basis,
        "zyada" if s["dir"] == "up" else "kam", also)


def alert_text(family, dr, s, ref=None):
    """The Hinglish message (without the leading "{app}: "); an install alert resting on filled days says so
    (EST_NOTE — it also fired without them, compare's ESTIMATE RULE), an "up" alert that rests on provisional days
    says so (PROV_NOTE, always last) — the number can still grow, never shrink. ref = the data's last day: a date
    whose year isn't obvious says it (fmt_span)."""
    return (_alert_text(family, dr, s, ref) + (EST_NOTE if s.get("est") else "")
            + (PROV_NOTE if s.get("prov") and dr == "up" else ""))


def _alert_text(family, dr, s, ref=None):
    if family == "cohort":
        return _cohort_text(dict(s, dir=dr), ref)
    if family == "rate_spike":
        return "%s ko %s uninstalls (uninstall rate %s, normal %s–%s) — achanak %s" % (
            fmt_day(s["day"], ref), "{:,}".format(int(s["users"])), fmt_rate(s["now"]), fmt_rate(s["lo"]),
            fmt_rate(s["hi"]), "zyada" if dr == "up" else "kam")
    if family == "rate_zero":
        return "%s ko ek bhi uninstall record nahi hua (normal ~%d/day) — GA4/Firebase tracking check karo" % (
            fmt_day(s["day"], ref), round(s["expected"]))
    if family == "rate_drift":
        return "%s se uninstall rate %s → %s (%s) — dheere dheere %s" % (
            fmt_day(s["since"], ref), fmt_rate(s["before"]), fmt_rate(s["now"]), fmt_rel(s["rel"]),
            "badh raha hai" if dr == "up" else "ghat raha hai")
    return str(s.get("text") or "")


def _snap(c):
    """A condition → the JSON-safe snapshot an episode keeps (everything its alert object is built from)."""
    out = {}
    for k, v in c.items():
        if isinstance(v, date):
            v = v.isoformat()
        elif isinstance(v, float):
            v = round(v, 5)
        out[k] = v
    return out


def update_episodes(state, app_id, E, ready, advanced, first_eval, now, old_before=None, hit_out=None):
    """Open / refresh / close this app's episodes from the conditions that are READY now. Pure: it only
    changes `state`. A new key opens an episode (on the app's first-ever evaluation it is SEEDED: shown,
    not sent); spike days ≤SPIKE_MERGE_DAYS from an open spike of the same kind fold into it. Only an
    evaluation whose E moved on counts misses / closes — the hourly runs in between change nothing — except
    an install (cohort) episode not seen now whose installs ended before `old_before` (ALERT_RECENT_DAYS): it
    is old news, closed at once (never sent if it wasn't yet)."""
    eps, closed = state.setdefault("episodes", {}), state.setdefault("closed", [])
    E_iso, hit = _iso(_d(E)), set()
    for c in ready:
        seed = first_eval or bool(c.get("seed"))       # (a condition the policy shows but never sends)
        key, snap = c["key"], _snap({k: v for k, v in c.items() if k != "seed"})
        ep = eps.get(key)
        spike = c["family"] in ("rate_spike", "rate_zero")
        if ep is None and spike:
            day = _d(c["day"])
            for k, e in eps.items():
                if (e["app_id"] == app_id and e["family"] == c["family"] and e["dir"] == c["dir"]
                        and _d(e["day"]) - timedelta(days=SPIKE_MERGE_DAYS) <= day
                        <= _d(e["last_day"]) + timedelta(days=SPIKE_MERGE_DAYS)):
                    key, ep = k, e
                    break
        if ep is None:
            opened = E_iso
            ep = {"id": fingerprint(app_id, "uninstall_" + c["family"], None, c["dir"], opened),
                  "app_id": app_id, "family": c["family"], "dir": c["dir"], "opened": opened, "last_true": E_iso,
                  "misses": 0, "notified_at": now if seed else None, "notified_dry": False,
                  "seeded": bool(seed), "last": snap, "opened_at": now}   # the run that opened it (never rewritten)
            if spike:
                ep["day"] = ep["last_day"] = snap["day"]
            eps[key] = ep
        else:
            ep["last_true"], ep["misses"] = E_iso, 0
            if spike:
                ep["last_day"] = max(ep["last_day"], snap["day"])
                if snap["day"] == ep["day"]:
                    ep["last"] = snap                 # a later day of the run keeps the first day's story
            else:
                ep["last"] = snap
        hit.add(key)
    if hit_out is not None:
        hit_out.update(hit)
    if old_before is not None:
        for key in [k for k, e in eps.items() if e["app_id"] == app_id and k not in hit and e["family"] == "cohort"
                    and e["last"].get("installs_to") and _d(e["last"]["installs_to"]) < old_before]:
            closed.append(close_ep(eps.pop(key), E_iso, now, "window_end"))    # its installs aged out
    if advanced:                                     # (update-impact episodes: impact.update_impact_episodes /
        for key in [k for k, e in eps.items() if e["app_id"] == app_id and k not in hit     # update_late_episodes)
                    and e["family"] not in ("impact", "impact_late")]:
            ep = eps[key]
            if ep["family"] in ("rate_spike", "rate_zero"):
                done = (_d(E) - _d(ep["last_day"])).days > SPIKE_KEEP_DAYS
            else:
                ep["misses"] += 1
                done = ep["misses"] >= CLOSE_EVALS
            if done:
                closed.append(close_ep(eps.pop(key), E_iso, now, "recovered"))
    return [e for e in eps.values() if e["app_id"] == app_id]


def close_ep(ep, E_iso, now, reason):
    """An episode → its closed record: + closed (the data day), closed_at (the run that closed it, like opened_at) and
    close_reason (CLOSE_REASONS) — shown only, nothing decides on the last two."""
    return dict(ep, closed=E_iso, closed_at=now, close_reason=reason)


def reopen_ep(ep):
    """A closed record taken back (impact / impact_late): it is open again — its closed / closed_at / close_reason go,
    its opened / opened_at stay."""
    for k in ("closed", "closed_at", "close_reason"):
        ep.pop(k, None)
    return ep


_RUN_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def alert_at(ep):
    """When the alert itself came (shown only, nothing decides on it): the build run that opened the episode (opened_at)
    — else, for an episode opened before opened_at was kept, the run that registered it for notification (notified_at:
    the same run for a new episode, the first run for a seeded one). Only a real recorded UTC time counts ("sent" or
    a date alone is not one); none → None, never an estimate."""
    for k in ("opened_at", "notified_at"):
        v = ep.get(k)
        if isinstance(v, str) and _RUN_ISO.match(v):
            return v
    return None


# ── "Shuru": the day a change began in the data (SPEC_SIMPLIFY §1.2) — shown only, nothing decides on it ────────────

def cohort_started(cd, s, max_weeks=STARTED_MAX_WEEKS):
    """A cohort alert's (or an old_changes row's) start: walk the weekly install-cohort series back from its install week
    (installs_from) — the same checkpoint N, each week's clean complete install days pooled (_pool) — while a week's
    share is closer to the alert's `now` than to its `before`. → (the first install day of the earliest such week — the
    alert's own week when the week before is already closer to `before`, capped: True when all max_weeks weeks back were
    still closer to `now`). A week without data ends the walk; no cohort data / numbers: (installs_from, False)."""
    f = s.get("installs_from")
    N, now, before = s.get("n"), s.get("now"), s.get("before")
    if cd is None or not f or N is None or now is None or before is None or now == before:
        return f, False
    try:
        i0 = (_d(f) - cd["hs"]).days
        start = i0
        for k in range(1, max_weeks + 1):
            a = i0 - 7 * k
            x, n, _ = _pool(cd, a, a + 6, int(N), clean=True)
            if not n:
                return _iso(cd["hs"] + timedelta(days=start)), False
            p = x / n
            if not abs(p - now) < abs(p - before):
                return _iso(cd["hs"] + timedelta(days=start)), False
            start = max(a, 0)                        # (a first week the history cuts: its first day there is)
        return _iso(cd["hs"] + timedelta(days=start)), True
    except Exception:                                # shown only: a failure never costs the alert
        return f, False


def started_of(ep, cd=None):
    """An uninstall episode (open or closed) → (started ISO or None, capped): rate_drift = its since; a spike / zero day =
    the episode's first day; an update's impact = its release date; a cohort alert = cohort_started (else installs_from)."""
    s, fam = ep.get("last") or {}, ep.get("family")
    if fam == "cohort":
        return cohort_started(cd, s)
    if fam == "rate_drift":
        return s.get("since"), False
    if fam in ("rate_spike", "rate_zero"):
        return ep.get("day") or s.get("day"), False
    if fam in ("impact", "impact_late"):
        return (s.get("release") or {}).get("date") or s.get("R") or s.get("since"), False
    return s.get("since") or s.get("day") or s.get("installs_from"), False


def alert_obj(ep, app, E, cd=None):
    """Episode → the alert object the Alerts screen and the notifications read. The message is rebuilt
    every build, so a renamed app shows its new name. cd = the app's (post-launch) cohort data: a cohort alert's
    "started" walks its weekly series back (cohort_started); without it, its installs_from.
    SPEC_SIMPLIFY (shown only, nothing decides on them): started / started_cap (the day the change began in the data,
    started_of), seeded, opened_at (the run that opened it; None for an episode opened before it was kept), alert_at
    (when the alert came: opened_at, else its notified_at run — alert_at()) and, closed, closed_at / close_reason (None
    for an episode closed before they were kept)."""
    s, E = ep["last"], _d(E)
    prov = bool(s.get("prov")) and ep["dir"] == "up" and "closed" not in ep    # history: its days have settled
    text = alert_text(ep["family"], ep["dir"], dict(s, prov=prov), E)
    out = {"id": ep["id"], "source": "uninstall", "app_id": ep["app_id"], "app": app, "family": ep["family"],
           "dir": ep["dir"], "severity": s.get("severity") or "watch",
           "unit": {"cohort": "pct", "impact": "rel", "impact_late": "rel"}.get(ep["family"], "per1k"),
           "checkpoint": s.get("checkpoint"), "n": s.get("n"), "also": list(s.get("also") or []),
           "vs": list(s.get("vs") or []), "now": s.get("now"), "before": s.get("before"),
           "delta_pp": s.get("delta_pp"), "rel": s.get("rel") if s.get("rel") is not None else 0.0,
           "z": s.get("z"), "installs_from": s.get("installs_from"), "installs_to": s.get("installs_to"),
           "base_from": s.get("base_from"), "base_to": s.get("base_to"), "since": s.get("since"),
           "day": s.get("day"), "users": int(s.get("users") or 0), "opened": ep["opened"],
           "provisional": prov, "estimate": bool(s.get("est")),
           "last_seen": ep["last_true"], "fresh": (E - _d(ep["opened"])).days < FRESH_EVALS,
           "notify": ep.get("notified_at") is None, "data_till": _iso(E),
           "message": "%s: %s" % (app, text), "text": text}
    if s.get("sp") is not None and attrib.ON:        # the change's split (SPEC_SPLIT) — only when there is one
        out["sp"] = s["sp"]
    if ep["family"] == "impact":                      # an update's impact (engine.impact): which update, its level, its rows
        out.update(release=dict(s.get("release") or {}), level=s.get("level"),
                   rows={k: list((s.get("rows") or {}).get(k) or []) for k in ("worse", "better")},
                   head=s.get("head"), head_text=s.get("head_text"), inst=s.get("inst"),
                   inst_days=s.get("inst_days"))   # now / before = head's
    elif ep["family"] == "impact_late":               # a late effect (the 30-day window): + the window and the updates
        out.update(release=dict(s.get("release") or {}), level=s.get("level"),     # released inside it
                   rows={k: list((s.get("rows") or {}).get(k) or []) for k in ("worse", "told")},
                   window=s.get("window"), mixed=list(s.get("mixed") or []), head=s.get("head"), inst=s.get("inst"),
                   inst_days=s.get("inst_days"))
    st, cap = started_of(ep, cd)
    out.update(started=st, started_cap=bool(cap), seeded=bool(ep.get("seeded")), opened_at=ep.get("opened_at"),
               alert_at=alert_at(ep))
    if "closed" in ep:                                # history only: never "new", never (re)sent
        out.update(closed=ep["closed"], fresh=False, notify=False, closed_at=ep.get("closed_at"),
                   close_reason=ep.get("close_reason"))
    return out


def _started_ord(a):
    try:
        return _d(a["started"]).toordinal() if a.get("started") else 0
    except (TypeError, ValueError):
        return 0


def sort_alerts(alerts):
    """warning, watch, good; the newest start ("started") first; then app, id. Neither "fresh" nor "opened" orders it
    (SPEC_SIMPLIFY: the page asks when the change began, not when the dashboard first saw it)."""
    return sorted(alerts, key=lambda a: (SEV_ORDER.get(a["severity"], 9), -_started_ord(a), a["app"].casefold(),
                                         a["id"]))


def legacy_order(alerts):
    """The order sort_alerts gave before SPEC_SIMPLIFY (fresh first, newest opened first) — for the readers that pick
    "the first alert" of a kind (an app's one-line summary), so what they say stays exactly as before."""
    return sorted(alerts, key=lambda a: (SEV_ORDER.get(a["severity"], 9), not a["fresh"],
                                         -_d(a["opened"]).toordinal(), a["app"].casefold(), a["id"]))


# ── one app: evaluate → detail + summary ──────────────────────────────────────────────────────────

def _delta(row, head):
    """A comparison row's move in points: a portfolio D cell (head) = recent − the 4 weeks before, from the
    shown values; a checkpoint-table row = vs the 4 weeks before, else vs all-time. None without a base."""
    if row is None:
        return None
    if head:
        b, p = row["prev"], row["recent"]["p"]
        return round((p - b["p"]) * 100, 1) if b and p is not None else None
    b = row["prev"] or row["all"]
    return b["delta_pp"] if b else None


def arrow(new, settled, head=False, lit=None):
    """→ (▲ / ▼ / None, the comparison that says so — the one a cell SHOWS, so its numbers agree with the
    arrow). ▲ from the newest comparison (late data only adds uninstalls: a rise already there is real), else
    from the settled one (compare(.., late) — the newest reads low until its late data is in); ▼ only from
    the settled one. lit = (dir, late) of an open alert at this checkpoint: its direction and its data."""
    if lit:
        return lit[0], (settled if lit[1] else new)
    d = _delta(new, head)
    if d is not None and d >= ARROW_PP:
        return "up", new
    d = _delta(settled, head)
    if d is not None and abs(d) >= ARROW_PP:
        return ("up" if d > 0 else "down"), settled
    return None, new


def _unsettled(row, S):
    """Is the day N of the row's newest install day still provisional (after S, the last settled day)? The newest
    comparison's is — unless a fall-back took older installs (compare), whose day N is settled."""
    t = row["recent"]["to"]
    return bool(t) and _d(t) + timedelta(days=row["n"]) > S


def _head(up, down, lit, S):
    """One portfolio-table D cell: recent 7 install days vs the 28 before (▼ and its numbers: settled data)."""
    if up is None:
        return None
    dr, row = arrow(up, down, True, lit)
    prov = row is up and down is not up and _unsettled(row, S)   # the newest comparison: its day N still provisional
    if row["recent"]["p"] is None:
        return None
    r, b = row["recent"], row["prev"]
    fb = row.get("fallback")
    out = {"p": r["p"], "prev": b["p"] if b else None, "delta_pp": _delta(row, True), "dir": dr,
           "alert": bool(lit), "low_sample": row["low_sample"], "from": r["from"], "to": r["to"],
           "prov": prov, "est": bool(r.get("est") or (b or {}).get("est")),     # ≈: rests on filled days
           "fb": fb}              # older installs (compare's fall-back: which window, the days passed, incomplete / break)
    x = _sp_ur(r, b) if b and b.get("p") is not None and r.get("k") else None
    if x is not None:                                # the split of the cell's change (SPEC_SPLIT F4)
        out["sp"] = x
    return out


def _pooled_rate(ds, i0, i1):
    """Days [i0, i1): pooled rate vs the pooled normal level / band of the SAME days → (rate, med, lo, hi,
    rel). Days without a rate or with a tracking break are left out; once any of them has a band, only the
    days with one count — rate and "normal" always cover the same days."""
    idx = [i for i in range(max(0, i0), i1) if ds["rate"][i] is not None and not ds["broken"][i]]
    band = [i for i in idx if ds["med"][i] is not None]
    idx = band or idx
    sd = sum(ds["den"][i] for i in idx)
    rate = round(sum(ds["un"][i] for i in idx) * 1000 / sd, 3) if sd else None
    m = lo = hi = None
    if band and sd:
        m, lo, hi = (round(sum(ds[k][i] * ds["den"][i] for i in band) / sd, 3) for k in ("med", "lo", "hi"))
    return rate, m, lo, hi, ((rate - m) / m if rate is not None and m else None)


def _rate_now(ds, drift):
    """The last 7 days' pooled rate vs its normal (the UI's Rate KPI uses this same rule for any period).
    Those are the provisional days: a rise (↑, ≥ ARROW_REL) is read there; otherwise the 7 SETTLED days
    before them decide (↑ or ↓) — and then THOSE days are the ones shown (from / to, prov False). Out of
    band UNDER it (good news) only when the days shown are settled."""
    n, late = ds["n"], ds.get("late", 0)
    f, t = n - 7, n
    rate, m, lo, hi, rel = _pooled_rate(ds, f, t)
    dr = None if rel is None else "up" if rel >= ARROW_REL else "flat"
    if dr != "up" and late:
        got = _pooled_rate(ds, n - late - 7, n - late)
        if got[4] is not None and abs(got[4]) >= ARROW_REL:
            (rate, m, lo, hi, rel), f, t = got, n - late - 7, n - late
            dr = "up" if rel > 0 else "down"
    elif dr == "flat" and rel <= -ARROW_REL:
        dr = "down"
    day = lambda i: _iso(ds["start"] + timedelta(days=max(0, i))) if n else None    # noqa: E731
    prov = bool(late and t > n - late)
    sp = (_sp_uc(ds, max(0, f - BAND_DAYS), f, [i for i in range(max(0, f), t) if ds["good"][i]
                                                   and ds["rate"][i] is not None and ds["den"][i]])
          if rate is not None and f > 0 else None)
    out = {"last7": rate, "med": m, "lo": lo, "hi": hi, "dir": dr, "from": day(f), "to": day(t - 1), "prov": prov,
            # under the band is good news: never from provisional days (they read low until their late data is in)
            "out_of_band": bool(rate is not None and lo is not None and (rate > hi or (rate < lo and not prov))),
            "drift": ({"since": _iso(drift["since"]), "before": round(drift["before"], 3),
                       "now": round(drift["now"], 3), "rel": round(drift["rel"], 4), "z": drift["z"],
                       "prov": bool(drift.get("prov"))}
                      if drift else None)}
    if sp is not None:                               # the split of the shown 7 days' uninstalls (SPEC_SPLIT F3)
        out["sp"] = sp
    return out


def _fires(row, dr):
    """Does checkpoint row fire in direction dr against either base?"""
    return any(row[b] and row[b]["fires"] and (row[b]["exact_pp"] > 0) == (dr == "up") for b in ("prev", "all"))


def _claimed(cd, ranges):
    """Merged ISO install-date ranges → the install-day indexes they cover."""
    out = set()
    for a, b in ranges or []:
        out.update(range(max(0, (_d(a) - cd["hs"]).days), min((_d(b) - cd["hs"]).days, cd["H"] - 1) + 1))
    return out


def _add_ranges(ranges, add):
    """Merge ISO [from, to] ranges (adjacent days join)."""
    out = []
    for a, b in sorted((_d(a), _d(b)) for a, b in list(ranges or []) + list(add)):
        if out and a <= out[-1][1] + timedelta(days=1):
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [[_iso(a), _iso(b)] for a, b in out]


def new_cohort_rows(cd, rows, dr, claimed, is_open, late_days=0):
    """The checkpoint rows that are NEWS in direction dr. A firing row whose 7 install days include days an
    alert already covered (`claimed`) is judged again on the other days alone: still firing → news (its
    numbers are those days'); else, while the alert is still open, those days moving the same way by
    ≥ MIN_PP keep it alive (the change goes on) — and so does a row whose other days are all still
    PROVISIONAL at N (the last `late_days` days: they read low until their late data is in, so they can't
    tell yet — not a miss; row["held"] = those days: claimed like the rest, so the alert ends as it would,
    but not TOLD — see evaluate_app); else it is the old week showing again — dropped."""
    out = []
    for row in rows:
        if not _fires(row, dr):
            continue
        late, N = row.get("late", 0), row["n"]
        top = cd["H"] - 1 - N - late
        days = row.get("_days") or range(max(0, top - RECENT_K + 1), top + 1)   # its window, or the days a fall-back pooled
        if not any(i in claimed for i in days):
            out.append(row)
            continue
        fresh = compare(cd, N, skip=claimed, late=late)
        free = [i for i in days if i not in claimed and cd["n"][i]]
        if _fires(fresh, dr):
            out.append(fresh)
        elif is_open and fresh["recent"]["k"] and any(
                fresh[b] and (fresh[b]["exact_pp"] > 0) == (dr == "up") and abs(fresh[b]["exact_pp"]) >= MIN_PP
                for b in ("prev", "all")):
            out.append(row)
        elif is_open and late_days and free and all(i + N > cd["H"] - 1 - late_days for i in free):
            out.append(dict(row, held=free))
    return out


def advance_streaks(streak, since, holding, E):
    """One more daily evaluation: +1 for each condition still holding (else back to 0); `since` keeps the
    day each current run of evaluations first saw its condition."""
    for k, h in holding.items():
        streak[k] = streak.get(k, 0) + 1 if h else 0
        if not h:
            since.pop(k, None)
        elif streak[k] == 1:
            since[k] = _iso(E)


def rate_ready(ds, drift, app_id, streak, since, E, first, n=None):
    """The daily-rate conditions that are ready to be (or stay) alerts at day n−1 (default E): a drift once
    it has held for DRIFT_PERSIST evaluations AND DRIFT_CONFIRM_DAYS new days since first seen (on an
    app's first evaluation straight away — seeded, not sent), and the spike / zero days."""
    out = []
    dk = drift and "drift|" + drift["dir"]
    if drift and (first or (streak.get(dk, 0) >= DRIFT_PERSIST and since.get(dk)
                            and (_d(E) - _d(since[dk])).days >= DRIFT_CONFIRM_DAYS)):
        out.append({"key": "%s|rate_drift|%s" % (app_id, drift["dir"]), "family": "rate_drift",
                    "dir": drift["dir"], "severity": "warning" if drift["dir"] == "up" else "good",
                    "now": drift["now"], "before": drift["before"], "delta_pp": None, "rel": drift["rel"],
                    "z": drift["z"], "since": drift["since"], "day": None, "users": drift["users"],
                    "base_from": drift["base_from"], "base_to": drift["base_to"], "prov": bool(drift.get("prov")),
                    "installs_from": None, "installs_to": None, "checkpoint": None, "n": None})
        if drift.get("sp") is not None:
            out[-1]["sp"] = drift["sp"]
    for sp in rate_spikes(ds, n):
        if drift and sp["dir"] == drift["dir"] and sp["family"] == "rate_spike" and sp["day"] >= drift["since"]:
            continue                                  # part of a slow drift already in view — not "achanak"
        tail = sp["day"].isoformat()
        k = ("%s|rate_zero|%s" % (app_id, tail) if sp["family"] == "rate_zero"
             else "%s|rate_spike|%s|%s" % (app_id, sp["dir"], tail))
        out.append(dict(sp, key=k, delta_pp=None, since=None, checkpoint=None, n=None,
                        base_from=sp["day"] - timedelta(days=BAND_DAYS), base_to=sp["day"] - timedelta(days=1),
                        installs_from=None, installs_to=None))
        if sp["family"] == "rate_spike":             # the split of the day's jump (SPEC_SPLIT F3: s = the day) — at
            i = (sp["day"] - ds["start"]).days       # the band's own expected (its rel: actual ÷ that − 1)
            f0 = _expect_from(ds, max(0, i - BAND_DAYS), i)(i)
            x = _sp_uc(ds, max(0, i - BAND_DAYS), i, [i], sp["expected"] / f0 if f0 and sp.get("expected") else None)
            if x is not None:
                out[-1]["sp"] = x
    return out


def launch_out(whole, L, i0):
    """The detail's "launch": day = the launch day (i0 > 0: the test installs before it are hidden) or, with
    nothing to hide, the first day with installs; hidden = test installs are left out; pre_installs /
    pre_uninstalls = those test installs and how many of them uninstalled so far; installs = every install from
    the launch day through the last day (provisional ones too) — the summary's honest total; sure = the hidden
    installs averaged ≤ LAUNCH_SURE_DAY a day (a tester trickle for sure — more may be early real users: the page
    then says "shayad test")."""
    n = whole["n"]
    pre = sum(n[:i0])
    f = next((i for i in range(i0) if n[i]), i0)             # the first day with (test) installs
    return {"day": _iso(whole["hs"] + timedelta(days=L)), "hidden": bool(i0),
            "pre_installs": pre, "pre_uninstalls": sum(whole["cum"][i][-1] for i in range(i0) if n[i]),
            "installs": sum(n[i0:]) if i0 else sum(n), "sure": pre <= LAUNCH_SURE_DAY * (i0 - f)}


def old_changes(rows, recent_from, skip, ref, cd=None):
    """What moved at checkpoints whose newest install days ended before recent_from (ALERT_RECENT_DAYS): info for
    the "Purane badlaav" list only — never an episode, never sent, never counted. One item per firing (settled)
    row and direction, newest installs first; skip = {dir: checkpoints the alert conditions already hold}.
    + started / started_cap (SPEC_SIMPLIFY "Shuru", shown only): cohort_started over `cd`, else installs_from."""
    out = []
    for row in rows:
        t = row["recent"]["to"]
        if not t or _d(t) >= recent_from:
            continue
        for dr in ("up", "down"):
            if not _fires(row, dr) or row["n"] in skip.get(dr, ()):
                continue
            c = cohort_conditions([row])[dr]
            item = {k: c[k] for k in ("n", "checkpoint", "dir", "vs", "now", "before", "delta_pp", "z", "users",
                                      "installs_from", "installs_to", "base_from", "base_to")}
            item["text"] = alert_text("cohort", dr, dict(c, old=True), ref)
            if c.get("sp") is not None:
                item["sp"] = c["sp"]
            st, cap = cohort_started(cd, item)
            item.update(started=st, started_cap=bool(cap))
            out.append(item)
    return sorted(out, key=lambda o: (o["installs_to"], -o["n"], o["dir"]), reverse=True)


def evaluate_app(store, app_id, app, state, now, stale=False, key=None, package=None, late=LATE_DAYS,
                 outdated=False, revenue=None, windows=True):
    """Evaluate one app's store against its saved evaluation state → (detail, summary row). Updates
    state["eval"][app_id] and this app's episodes in place (pure otherwise). late = the provisional days
    (config GA4_LATE_DAYS). outdated = the store is an older format still waiting for its clean re-pull:
    shown (and flagged), but whatever it opens is seeded, never sent.
    LAUNCH (launch_day): test installs before an app went live are left out of every install-day number — the
    curves, the triangle, the checkpoints and their alerts, the summary — and kept: the daily series, the cohort
    file, survival["with_test"] and the triangle's "pre" rows still hold them (the page shows them on a tap).
    RECENT: an alert is only about installs whose window ends within ALERT_RECENT_DAYS; a checkpoint whose
    newest installs are older than that and moved is listed in "old_changes" — info, never an episode.
    INCOMPLETE DAYS: read through fill_days — the near-complete ones filled (flags.estimated_days, used everywhere,
    shown "≈"), the rest left out (flags.incomplete_days).
    UPDATE IMPACT (engine.impact): every app update's before / after card (detail["impact"], summary["updates"]); its
    HOLD / HALT / WIN episodes join the app's alerts. revenue = the app's AdMob revenue {tz, currency, till, days:
    {day: [earnings micros, impressions]}} (None: no ARPDAU row). windows (config IMPACT_WINDOWS): the card's 14 / 30 /
    60-day windows and their late-effect alerts (family "impact_late", one per app)."""
    store = fill_days(store)
    E = _d(store["window_end"])
    late = max(0, int(late or 0))
    S = E - timedelta(days=late)                     # the last settled day
    recent_from = E - timedelta(days=ALERT_RECENT_DAYS)
    prev = (state.get("eval") or {}).get(app_id)
    advanced, first = prev is None or E > _d(prev["end"]), prev is None
    pol = ALERT_POLICY
    switch = pol and not first and int(prev.get("rules") or 1) < RULES_V     # the first run on the tuned alert rules
    whole = cohort_data(store, E)
    L = launch_day(whole["n"])
    i0 = L if sum(whole["n"][:L]) else 0             # nothing to hide (only empty days before) → keep every day
    ds = daily_series(store, E, whole, late, i0)
    mark_breaks(whole, ds["broken"])
    cd = mark_breaks(cut_cohorts(whole, i0), ds["broken"][i0:]) if i0 else whole
    H = cd["H"]
    curve = headline_curve(cd, late)
    rels = releases(store, ds)
    srl = small_rollouts(store, ds, rels)            # shown only: the Updates lists' "Staged rollout" rows
    eps_before = state.get("episodes") or {}
    open_before = [e for e in eps_before.values() if e["app_id"] == app_id and not (   # an old-installs one closes now
        e["family"] == "cohort" and e["last"].get("installs_to") and _d(e["last"]["installs_to"]) < recent_from)]
    cp = checkpoints(cd, curve, H, rels, open_before, prev, advanced)
    rows = [compare(cd, N) for N in cp["list"]]                               # newest: "up" tests, ▲
    settled = [compare(cd, N, late=late) for N in cp["list"]] if late else rows   # settled only: "down", ▼
    claimed = {dr: list(r) for dr, r in ((prev or {}).get("claimed") or {}).items()}
    held = {dr: list(r) for dr, r in ((prev or {}).get("held") or {}).items()}   # claimed only while provisional
    conds = {}
    # up: the newest install days first (earliest signal), then the settled ones (the newest read low until
    # their late data is in, so a moderate rise may show only once settled); down: settled only. The alert policy
    # reads FINAL install days only, both directions (the newest pass still decides the tab's ▲ arrows)
    near = lambda r: bool(r["recent"]["to"]) and _d(r["recent"]["to"]) >= recent_from      # noqa: E731
    up_sets = ((settled, late),) if pol else ((rows, 0), (settled, late))
    for dr, sets in (("up", up_sets), ("down", ((settled, late),))):
        for rs, lt in sets[:1] if not late else sets:
            rs = [r for r in rs if near(r)]          # the install days alerts are about: the last ALERT_RECENT_DAYS
            cl = _claimed(cd, claimed.get(dr))
            if lt:                                   # settled: a HELD day (never told) can show its own rise now
                cl -= _claimed(cd, held.get(dr))
            news = new_cohort_rows(cd, rs, dr, cl, "%s|cohort|%s" % (app_id, dr) in eps_before, late)
            news = [r for r in news if near(r)]      # a row judged again without its claimed (newest) days can end
            c = cohort_conditions(news).get(dr)       # older: it must still be about recent installs
            if c and pol and not cohort_material(c):  # too small to matter (or good news that is not big): shown
                c = None                              # in the tab's rows, never an alert
            if c:
                c["late"], c["prov"] = lt, dr == "up" and _d(c["installs_to"]) + timedelta(days=c["n"]) > S
                conds[dr] = c
                break
    drift = drift_now(ds)
    adrift = alert_drift(ds) if pol else drift       # the drift an alert may rest on (≥ 10 final days, material)
    streak = dict((prev or {}).get("streak") or {})
    since = dict((prev or {}).get("since") or {})
    holding = {"cohort|up": "up" in conds, "cohort|down": "down" in conds,
               "drift|up": bool(adrift and adrift["dir"] == "up"),
               "drift|down": bool(adrift and adrift["dir"] == "down")}
    if advanced:
        advance_streaks(streak, since, holding, E)
    ready = []
    for dr, c in conds.items():
        hd = c.pop("held")                                                # {N: its held install days}
        told = c.pop("told")                   # {N: its install days — the window, or the days a fall-back pooled}
        need = PERSIST_BIG if c["users"] >= BIG_RECENT_USERS else 1      # big apps: one run can't fire it
        if pol:                                       # the policy: held on 3 daily evaluations (an open one: at once)
            need = 1 if "%s|cohort|%s" % (app_id, dr) in eps_before else COHORT_PERSIST
        if first or streak.get("cohort|" + dr, 0) >= need:
            ready.append(dict(c, key="%s|cohort|%s" % (app_id, dr)))
            claimed[dr] = _add_ranges(claimed.get(dr), [w for ws in told.values() for w in ws])   # told now —
            real = _claimed(cd, [w for N, ws in told.items() if N not in hd for w in ws])  # all but the provisional ones
            keep = (_claimed(cd, held.get(dr)) | {i for f in hd.values() for i in f}) - real   # a row only held:
            held[dr] = _add_ranges([], [_win(cd, i, i) for i in sorted(keep)])   # claimed, not told
    ready += rate_ready(ds, adrift, app_id, streak, since, E, first)
    if pol:
        ready = [c for c in ready if SPIKE_ALERT or c["family"] != "rate_spike"]      # one day is never an alert
        if sum(1 for c in ready if c["family"] == "rate_zero") < ZERO_MIN_DAYS:      # a tracking break: ≥ 2 days
            ready = [c for c in ready if c["family"] != "rate_zero"]
        closed_before = [e for e in state.get("closed") or [] if e["app_id"] == app_id]
        mine_before = [e for e in eps_before.values() if e["app_id"] == app_id]
        for c in ready:                              # shown, never sent: the switch-over run's new ones, a story back
            if c["family"] in ("cohort", "rate_drift") and c["key"] not in eps_before:   # soon after it closed, one
                c["seed"] = switch or policy_seed(c, mine_before, closed_before, E)       # an update already told
    hit = set()
    eps = update_episodes(state, app_id, E, ready, advanced, first or outdated, now, recent_from, hit)
    if switch:                                       # the tuned rules take over: an open cohort / rate alert they
        for k in [k for k, e in state["episodes"].items() if e["app_id"] == app_id    # would not open closes at once
                  and e["family"] not in ("impact", "impact_late") and k not in hit]:   # ("rule_tuned"), never sent
            state.setdefault("closed", []).append(close_ep(state["episodes"].pop(k), E.isoformat(), now, "rule_tuned"))
        eps = [e for e in eps if e["family"] in ("impact", "impact_late") or e["id"] in
               {x["id"] for x in state["episodes"].values()}]
    from . import impact as imp                      # (lazy: impact imports this module)
    impact, updates, iconds = imp.impact_app(store, ds, cd, whole, i0, rels, revenue, state, app_id, E, late, first,
                                             advanced, outdated, now, windows_on=windows)
    lcond = next((c for c in iconds if c["family"] == "impact_late"), None)
    iconds = [c for c in iconds if c["family"] == "impact"]
    # (update_episodes returned every episode of the app in state, the late one too: listed once, from its own family)
    later = [{"key": u.get("key"), "date": u.get("date"), "versions": list(u.get("versions") or [])}
             for u in impact.get("updates") or []]         # the app's updates: a close's "superseded" (shown only)
    eps = ([e for e in eps if e["family"] not in ("impact", "impact_late")]
           + imp.update_impact_episodes(state, app_id, E, iconds, advanced, now, releases=later)
           + (imp.update_late_episodes(state, app_id, E, lcond, advanced, now, releases=later) if windows else []))
    if outdated:                                     # NOTHING goes out from an older store format — not even an
        for e in eps:                                # episode opened earlier whose send failed (still due)
            if e.get("notified_at") is None:
                e.update(notified_at=now, seeded=True)
    by_block = {e["block"]: e["id"] for e in eps if e["family"] == "impact"}
    for u in impact["updates"]:
        u["alert_id"] = by_block.get(u["key"])
    if windows:                                      # the open late episode: its block opens on 30 days (the alert's
        lep = next((e for e in eps if e["family"] == "impact_late"), None)       # jump lands there), its id on it
        for u in impact["updates"]:
            if "default_window" in u:
                u["default_window"] = imp.LATE_WINDOW if lep and lep["block"] == u["key"] else imp.WIN_DAYS
            if u.get("late"):
                u["late"]["alert_id"] = lep["id"] if lep and lep["block"] == u["key"] else None
        for u in updates:
            if u.get("late"):
                u["late"]["alert_id"] = lep["id"] if lep and lep["block"] == u["key"] else None
    istate = ((state.get("eval") or {}).get(app_id) or {}).get("impact")
    state.setdefault("eval", {})[app_id] = {"end": _iso(E), "stage": cp["stage"], "stable_hold": cp["stable_hold"],
                                            "streak": streak, "since": since,
                                            "claimed": {dr: r for dr, r in sorted(claimed.items()) if r},
                                            "held": {dr: r for dr, r in sorted(held.items()) if r}}
    if istate is not None:
        state["eval"][app_id]["impact"] = istate
    if pol:
        state["eval"][app_id]["rules"] = RULES_V
    alerts = sort_alerts([alert_obj(e, app, E, cd) for e in eps])
    closed = [alert_obj(e, app, E, cd) for e in state.get("closed") or [] if e["app_id"] == app_id]
    closed.sort(key=lambda a: (a["closed"], a["opened"], a["id"]), reverse=True)
    lit = {}                                         # checkpoint → (dir, late) of its open cohort alert
    for e in eps:
        if e["family"] == "cohort":
            for N in e["last"].get("ns") or [e["last"].get("n")]:
                lit[N] = (e["dir"], e["last"].get("late") or 0)
    table = []
    for up, dn in zip(rows, settled):
        N = up["n"]
        dr, row = arrow(up, dn, False, lit.get(N))
        prov = row is up and dn is not up and _unsettled(row, S)
        table.append({"n": N, "key": "D%d" % N,
                      "head": {"p": curve["p"][N], "lo": curve["lo"][N], "hi": curve["hi"][N], "users": curve["users"][N]},
                      "recent": {k: row["recent"].get(k) for k in ("p", "users", "from", "to", "k", "est")},
                      "prev": _base_out(row["prev"]), "all": _base_out(row["all"]), "prov": prov,
                      "dir": dr, "alert": N in lit, "low_sample": row["low_sample"], "break_day": row["break_day"],
                      "inc_day": row["inc_day"], "fallback": row.get("fallback")})
        tb = row["prev"] or row["all"]                # the base its arrow shows (_delta): the split of that change
        x = _sp_ur(row["recent"], tb) if tb and row["recent"]["p"] is not None and row["recent"].get("k") else None
        if x is not None:
            table[-1]["sp"] = x
    by_n = {row["n"]: row for row in rows}
    by_s = {row["n"]: row for row in settled}

    def cell(N):
        if N > cp["nmax"]:
            return None
        up = by_n.get(N) or compare(cd, N)
        dn = (by_s.get(N) or compare(cd, N, late=late)) if late else up
        return _head(up, dn, lit.get(N), S)
    head4 = {"D%d" % N: cell(N) for N in HEAD4}
    counts = {"warning": 0, "watch": 0, "good": 0}
    for a in alerts:
        counts[a["severity"]] = counts.get(a["severity"], 0) + 1
    rn = _rate_now(ds, drift)
    sv = survival_out(cd, late, cp["list"], whole)
    fl = store.get("flags") or {}
    inc = {k: v for k, v in sorted((fl.get("incomplete_days") or {}).items()) if whole["hs"] <= _d(k) <= E}
    lo, hi = _iso(whole["hs"]), _iso(E)
    est = {k: v for k, v in sorted(((store.get("_est") or {}).get("days") or {}).items()) if lo <= k <= hi}
    evd = sorted(k for k, v in (store.get("cell_src") or {}).items()   # days whose cells are an events estimate
                 if lo <= k <= hi and (v or {}).get("src") == "events_scaled" and k not in inc and k not in est)
    detail = {"app_id": app_id, "app": app, "package": package or store.get("package"), "key": key,
              "tz": store.get("time_zone") or "UTC", "den": store.get("den") or "a28",
              "history_start": _iso(whole["hs"]), "data_till": _iso(E), "settled_till": _iso(S), "late_days": late,
              "fetched_at": store.get("fetched_at"),
              "stale": bool(stale), "history_capped": bool(store.get("history_capped")),
              "flags": {"truncated": sorted(fl.get("truncated") or []), "thresholded": bool(fl.get("thresholded")),
                        "unplaced_users": cd["flags"]["unplaced_users"], "over_100": cd["flags"]["over_100"],
                        "kept_old_before": fl.get("kept_old_before"), "incomplete_days": inc,
                        "estimated_days": est,       # {day: coverage}: incomplete, filled up to its total (≈)
                        "outdated": bool(outdated),
                        # per day of the history, where its install-day cells came from: the users report, an
                        # events estimate (used), incomplete but filled (used, ≈), or incomplete (left out)
                        "cell_days": {"users": whole["H"] - len(evd) - len(est) - len(inc), "events": len(evd),
                                      "estimated": len(est), "incomplete": len(inc)},
                        "events_span": [evd[0], evd[-1]] if evd else None},
              "daily": {"start": _iso(ds["start"]), "new": ds["new"], "un": ds["un"], "a28": ds["den"],
                        "upd": ds["upd"], "rate": ds["rate"], "med": ds["med"], "lo": ds["lo"], "hi": ds["hi"],
                        "breaks": [_iso(ds["start"] + timedelta(days=i)) for i in range(ds["n"]) if ds["broken"][i]]},
              "rate_now": rn, "stage": cp["stage"], "stage_why": cp["why"], "zoom": cp["zoom"],
              "checkpoints": cp["list"], "nmax": cp["nmax"], "curve": curve, "table": table, "head4": head4,
              "lifetime": lifetime(cd, ds, i0),
              "triangle": triangle(cd, cp["list"], late, (sv or {}).get("all"), whole if i0 else None),
              "survival": sv, "releases": rels, "launch": launch_out(whole, L, i0),
              "old_changes": old_changes(settled, recent_from, {dr: c["ns"] for dr, c in conds.items()}, E, cd),
              "lateness": lateness(revision_sums(store)), "alerts": alerts, "alerts_closed": closed,
              "impact": impact}
    if srl:                                          # (only when there is one: a detail without is byte-identical)
        detail["small_rollouts"] = srl
    summary = {"app_id": app_id, "app": app, "data_till": _iso(E), "stale": bool(stale), "ready": cp["nmax"] >= 0,
               "stage": cp["stage"], "rate7": rn["last7"], "rate_med": rn["med"], "rate_dir": rn["dir"],
               "head4": head4, "alerts": counts, "updates": updates}
    return detail, summary


# ── late data: how complete a day is at each age ──────────────────────────────────────────────────

def revision_sums(store, into=None):
    """store["revisions"] ({fetch day: {"un"|"new"|"a1": {age: [before, after]}}}, fetch.ga4_uninstall) → summed
    per metric and age {"un"|"new"|"a1": {age: [Σbefore, Σafter, re-reads]}}, added into `into` when given (the
    portfolio pools every app's)."""
    out = into if into is not None else {"un": {}, "new": {}, "a1": {}, "fetches": 0}
    for rec in (store.get("revisions") or {}).values():
        out["fetches"] = out.get("fetches", 0) + 1
        for m in ("un", "new", "a1"):
            for age, (b, a) in (rec.get(m) or {}).items():
                s = out.setdefault(m, {}).setdefault(str(age), [0, 0, 0])
                s[0], s[1], s[2] = s[0] + int(b), s[1] + int(a), s[2] + 1
    return out


def lateness(sums):
    """How much of a day's final uninstalls (un) / installs (new) / active users (a1: the update-impact card's activity —
    days ≤ E − impact.ACT_LATE_DAYS final) GA4 already shows at each age (days from
    the day to the fetch): chained back from the oldest age measured, share[a] = share[a+1] × Σbefore ÷
    Σafter of the re-reads at age a (what arrived between age a and a+1). An age with under LATE_MIN_USERS
    re-read users ends the chain (None from there down). → {"ages", "un", "new", "a1", "final_age", "fetches"},
    or None before any re-read."""
    if not sums or not sums.get("fetches"):
        return None
    ages = sorted({int(a) for m in ("un", "new", "a1") for a in (sums.get(m) or {})})
    if not ages:
        return None
    top = ages[-1] + 1                           # the oldest age a re-read reached: taken as "final"
    span = list(range(ages[0], top + 1))
    out = {"ages": span, "final_age": top, "fetches": int(sums["fetches"])}
    for m in ("un", "new", "a1"):
        got = sums.get(m) or {}
        share, v = [None] * len(span), 1.0
        share[-1] = 1.0
        for j in range(len(span) - 2, -1, -1):
            s = got.get(str(span[j]))
            if not s or s[0] < LATE_MIN_USERS or s[1] <= 0:
                break
            v *= s[0] / s[1]
            share[j] = round(v, 4)
        out[m] = share
    return out


def _base_out(b):
    if not b:
        return None
    return {k: b.get(k) for k in ("p", "users", "from", "to", "delta_pp", "z", "fires", "est")}


def _raw_lags(store, hs, H):
    """Per install day (index i = c − history_start): n[i] = new installs, raw[i] = {lag: users} for
    lags 0..age — the cells exactly as stored, nothing summed."""
    daily, cells = store.get("daily") or {}, store.get("cohorts") or {}
    n, raw = [], []
    for i in range(H):
        c = (hs + timedelta(days=i)).isoformat()
        age = H - 1 - i
        lags = {}
        for k, u in (cells.get(c) or {}).items():
            lag = int(k)
            if 0 <= lag <= age and u:
                lags[lag] = lags.get(lag, 0) + u
        n.append(int((daily.get(c) or {}).get("new") or 0)), raw.append(lags)
    return n, raw


def cohort_file(store, E=None):
    """The raw per-install-day lags for the "Saare din" triangle (§5d): nothing aggregated, nothing cut — the cells
    as the engine reads them (the build passes the fill_days store: a filled day's cells filled, like every number
    of the detail; flags.estimated_days says which)."""
    hs, E = _d(store["history_start"]), _d(E or store["window_end"])
    n, raw = _raw_lags(store, hs, max(0, (E - hs).days + 1))
    return {"v": 1, "app_id": store.get("app_id"), "start": _iso(hs), "end": _iso(E), "new": n,
            "lags": [[[lag, u] for lag, u in sorted(r.items())] for r in raw],
            "unplaced": {d: u for d, u in sorted((store.get("unplaced") or {}).items()) if u}}
