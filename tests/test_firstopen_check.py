"""🆕 First open checks (admob_iq.firstopen_check) on made-up country stores: the settled rule, the check week (also in a
time zone that is not UTC), the weekly result (every V4 guard flipped alone, the result order, the streak, the worst step
and country, the screens guard, "users fell" instead of "data"), the releases (D12-R: span baseline, "1.0" == "1.0.0", two on
one day, a numbering reset, a version only in recent.json.gz), the update check (wait, fell, rose, normal, na before / after /
screens / traffic) and the daily status (every result, the installs fallback, the third check)."""
import gzip
import json
import os
from datetime import date, datetime, time, timedelta, timezone

import pytest

from admob_iq import firstopen_check as fck

DAY = timedelta(days=1)
MON = date(2031, 3, 3)                    # a Monday: the checked week's first day (made-up dates: no real app is meant)
FRI = MON + 11 * DAY                      # the Friday the check of that week shows from


def iso(d):
    return d.isoformat()


def stamp(d, hours=10):
    """A read time: `hours` after the end of day d (UTC)."""
    return (datetime.combine(d + DAY, time(0)) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def rec(t, c=None, fin=True, sg="s1", at=None, d=None):
    return {"t": list(t), "c": {k: list(v) for k, v in (c or {}).items()}, "fin": fin, "sg": sg, "smp": None,
            "at": at if at is not None else stamp(d)}


def put(days, first, n, t, c=None, **kw):
    for i in range(n):
        d = first + i * DAY
        days[d] = rec(t, c, d=d, **kw)
    return days


def store(days, tz="UTC", recent_at=None):
    return {"v": 1, "time_zone": tz, "recent_at": recent_at, "days": {iso(d): r for d, r in sorted(days.items())}}


# the weekly scenario: 28 normal days, then the week; countries are independent of the app's own numbers (t), which is what
# lets each guard flip alone (the real store's countries do not sum to t either)
BIG = ["AA", "BB", "CC", "DD", "EE", "FF"]


def countries(hs, n_big=6, s=10000):
    """n_big big countries (150 first opens a day) with Home hs[i] of Splash s, then G: not big (10 a day)."""
    c = {BIG[i]: (150, s, hs[i]) for i in range(n_big)}
    c["GG"] = (10, s, hs[n_big])
    return c


def week_store(t_week=(1000, 10000, 5800), t_norm=(1000, 10000, 6000), c_week=None, c_norm=None, n_big=6, mut=None,
               ndays=28, tz="UTC", **kw):
    """A made-up app: `ndays` normal days before MON (60 %), then the week MON … MON + 6 (58 %: 2 points down), then four
    more days. mut(days): a last change."""
    c_norm = c_norm if c_norm is not None else countries([6000] * (n_big + 1), n_big)
    c_week = c_week if c_week is not None else countries([5650] * 4 + [6000] * (n_big - 4 + 1), n_big)
    days = {}
    put(days, MON - ndays * DAY, ndays, t_norm, c_norm, **kw)
    put(days, MON, 7, t_week, c_week, **kw)
    put(days, MON + 7 * DAY, 4, t_week, c_week, **kw)
    if mut:
        mut(days)
    return store(days, tz)


def wk(st, m=MON, **ctx):
    return fck.weekly(fck.build_ctx(st, **ctx), m)


# ── the settled rule, the check week ─────────────────────────────────────────────────────────────────────────────────
def test_settled_day_is_fin_or_read_four_property_days_after():
    d = MON
    assert fck.settled_day({"fin": True}, d, "UTC") and fck.settled_day({"fin": True, "at": "bad"}, d, "UTC")
    assert fck.settled_day({"fin": False, "at": stamp(d + 3 * DAY, 0)}, d, "UTC")          # read on D + 4, 00:00 … (age 4)
    assert not fck.settled_day({"fin": False, "at": stamp(d + 2 * DAY, 23)}, d, "UTC")     # (D + 3, 23:00: age 3)
    assert not fck.settled_day({"fin": False}, d, "UTC") and not fck.settled_day({}, d, "UTC")
    assert not fck.settled_day({"fin": "yes", "at": "x"}, d, "UTC") and not fck.settled_day(None, d, "UTC")
    # the property's day, not the UTC day: D + 3, 20:00 UTC is D + 4, 01:30 in Kolkata
    r = {"fin": False, "at": "%sT20:00:00Z" % iso(d + 3 * DAY)}
    assert fck.settled_day(r, d, "Asia/Kolkata") and not fck.settled_day(r, d, "UTC")


@pytest.mark.parametrize("final_days_knob", [3, 7])
def test_a_week_read_at_age_four_is_complete_whatever_ga4_final_days_is(final_days, final_days_knob):
    """GA4_FINAL_DAYS 3 (the pin) marks a day `fin` 3 days after it, 7 only after 7: the check does not wait for `fin`
    (Saturday and Sunday of last week are 5 – 6 days old on a Friday) — and a `fin` day counts at once."""
    final_days(final_days_knob)
    st = week_store(fin=False)                                      # every record read 10 h after its day, not final
    for d in range(7):
        st["days"][iso(MON + d * DAY)]["at"] = stamp(MON + d * DAY, 4 * 24 - 1)    # age 4 (never `fin`)
    assert fck.week_result(fck.build_ctx(st), MON)["res"] == "gira"
    st["days"][iso(MON + 6 * DAY)]["at"] = stamp(MON + 6 * DAY, 3 * 24 - 1)        # age 3 and not `fin`: not settled
    assert fck.week_result(fck.build_ctx(st), MON) == {"res": "data"}
    st["days"][iso(MON + 6 * DAY)]["fin"] = True                                    # `fin`: settled at any age
    assert fck.week_result(fck.build_ctx(st), MON)["res"] == "gira"


def test_check_week_changes_on_friday_and_holds_seven_days():
    wk_ = {}
    for i in range(0, 30):
        wk_[MON + i * DAY] = fck.check_week(MON + i * DAY)
    assert wk_[MON + 10 * DAY] == MON - 7 * DAY                      # Thursday: still the week before
    assert [wk_[MON + i * DAY] for i in range(11, 18)] == [MON] * 7 and wk_[MON + 18 * DAY] == MON + 7 * DAY
    assert all(m.weekday() == 0 for m in wk_.values())


def test_check_week_follows_the_property_day_not_utc():
    st = week_store(tz="Asia/Kolkata")
    thu_late = datetime.combine(MON + 10 * DAY, time(20, 0), tzinfo=timezone.utc)      # Thu 20:00 UTC = Fri 01:30 in Kolkata
    chk = fck.compose(fck.build_ctx(st), thu_late)
    assert (chk["td"], chk["wk"]) == (iso(MON + 11 * DAY), iso(MON))
    chk = fck.compose(fck.build_ctx(week_store(tz="UTC")), thu_late)
    assert (chk["td"], chk["wk"]) == (iso(MON + 10 * DAY), iso(MON - 7 * DAY))


def test_prep_keeps_only_usable_days_and_never_raises_on_garbage():
    days = {iso(MON): rec((10, 10, 5), {"AA": (1, 1, 1), "BB": "x", "CC": (1, 1)}, d=MON),
            iso(MON + DAY): rec((10, 0, 0), d=MON), iso(MON + 2 * DAY): rec((10, 5, 6), d=MON),
            iso(MON + 3 * DAY): {"none": True, "at": "x"}, iso(MON + 4 * DAY): "junk", "not-a-date": rec((1, 1, 1), d=MON),
            iso(MON + 5 * DAY): {"t": [True, 1, 1]}, iso(MON + 6 * DAY): {"t": [1.5, 1, 1]}}
    A = fck.prep({"time_zone": "UTC", "days": days})
    assert list(A["U"]) == [MON] and A["U"][MON][4] == {"AA": (1, 1, 1)}
    assert A["raw_f"] == {MON: 10, MON + DAY: 10, MON + 2 * DAY: 10} and A["first"] == MON
    assert fck.prep({"days": {}})["first"] is None


# ── the weekly result ────────────────────────────────────────────────────────────────────────────────────────────────
def test_all_guards_pass_is_gira_with_its_numbers():
    r = wk(week_store())
    assert r["res"] == "gira" and r["n"] == 1
    assert (r["np"], r["wp"], r["drop"], r["mix"], r["tr"], r["ag"], r["nb"], r["ud"]) == (60.0, 58.0, 2.0, 2.0, 1.0, 0.67, 6, 1000.0)
    assert r["se"] == 0.21 and r["st"] == "home" and r["std"] == 2.0 and r["cc"] == "AA" and r["ccd"] == 3.5


def test_each_v4_guard_flipped_alone_is_not_gira():
    base = dict(t_week=(1000, 10000, 5800))
    flips = {                                                       # name → (week store arguments, expected result)
        "drop 1.99": (dict(t_week=(1000, 10000, 5801)), "theek"),
        "mix 1.99": (dict(c_week=countries([5651] * 4 + [6000] * 3)), "theek"),
        "agree 3 of 6": (dict(c_week=countries([5650] * 3 + [6000] * 3 + [3000])), "theek"),
        "traffic 0.49": (dict(t_week=(1000, 4900, 2842)), "traffic"),
        "traffic 2.01": (dict(t_week=(1000, 20100, 11658)), "traffic"),
        "drop < 2 se": (dict(t_norm=(1000, 100, 60), t_week=(1000, 100, 58)), "theek"),
        "se is 0 (normal 100 %)": (dict(t_norm=(1000, 10000, 10000), t_week=(1000, 10000, 9800)), "theek"),
    }
    for name, (kw, want) in flips.items():
        assert wk(week_store(**kw))["res"] == want, name
    # a boundary value passes: traffic 0.5 and 2.0, agree 3 of 5 (0.6), mix and drop exactly 2
    assert wk(week_store(t_week=(1000, 5000, 2900)))["res"] == "gira"
    assert wk(week_store(t_week=(1000, 20000, 11600)))["res"] == "gira"
    assert wk(week_store(n_big=5, c_week=countries([5650] * 3 + [6000] * 2 + [3000], 5)))["res"] == "gira"
    assert wk(week_store(n_big=5, c_week=countries([5650] * 2 + [6000] * 3 + [3000], 5)))["res"] == "theek"
    assert wk(week_store(**base))["res"] == "gira"
    # the drop must beat twice its noise, not once: se 1.2 → 2 se 2.4 > the drop 2.0 > se
    assert wk(week_store(t_norm=(1000, 300, 180), t_week=(1000, 300, 174)))["res"] == "theek"
    assert fck.week_result(fck.build_ctx(week_store(t_norm=(1000, 300, 180), t_week=(1000, 300, 174))), MON)["se"] == 1.2


def test_users_day_99_is_small_and_100_is_not():
    f = (100, 10000, 6000)
    assert wk(week_store(t_norm=f, t_week=(100, 10000, 5800)))["res"] == "gira"            # exactly 100 a day
    r = wk(week_store(t_norm=f, t_week=(100, 10000, 5800), mut=lambda d: d[MON + 6 * DAY]["t"].__setitem__(0, 99)))
    assert r["res"] == "small" and r["ud"] == 99.86 and r["drop"] == 2.0


def test_a_data_day_in_the_week_is_data_not_gira():
    """A day with under 0.2 × the median first opens (no installs to say users fell): the week is `data`, numbers kept."""
    r = wk(week_store(mut=lambda d: d[MON + 2 * DAY]["t"].__setitem__(0, 100)))
    assert r["res"] == "data" and r["drop"] == 2.0 and r["n"] == 0
    # 0.2 × the median exactly is not a data day
    assert wk(week_store(mut=lambda d: d[MON + 2 * DAY]["t"].__setitem__(0, 200)))["res"] == "gira"


def test_d9_median_is_the_28_days_before_the_day_not_the_day_itself():
    days = {}
    put(days, MON - 28 * DAY, 14, (1000, 10000, 6000))                    # 14 days of 1000, then 14 of 0: median 500
    put(days, MON - 14 * DAY, 14, (0, 10000, 6000))
    days[MON] = rec((50, 10000, 6000), d=MON)
    assert fck._trouble(fck.build_ctx(store(days)), [MON]) == [MON]       # 50 is under 0.2 × 500 (a window shifted by a day: 25)


def test_a_missing_or_unusable_or_unsettled_day_is_data_without_numbers():
    gone = wk(week_store(mut=lambda d: d.pop(MON + 3 * DAY)))
    assert gone == {"res": "data", "n": 0, "st": None, "std": None, "cc": None, "ccd": None}
    assert wk(week_store(mut=lambda d: d[MON + 3 * DAY].update(t=[1000, 0, 0])))["res"] == "data"
    assert wk(week_store(mut=lambda d: d[MON + 3 * DAY].update(t=[1000, 5, 9])))["res"] == "data"       # H > S
    assert wk(week_store(mut=lambda d: d[MON + 3 * DAY].update(fin=False, at=stamp(MON + 3 * DAY))))["res"] == "data"
    assert wk(week_store(mut=lambda d: d[MON + 3 * DAY].update(none=True, t=None)))["res"] == "data"


def test_new_is_by_days_of_history_not_usable_days_and_old_holes_are_data():
    assert wk(week_store(ndays=13)) == {"res": "new", "n": 0, "st": None, "std": None, "cc": None, "ccd": None}
    assert wk(week_store(ndays=14))["res"] == "gira"                                         # exactly 14 days of history
    assert wk(week_store(mut=lambda d: [d.pop(MON - i * DAY) for i in range(1, 15)]))["res"] == "gira"    # 14 of 28 usable
    # 13 usable normal days but an old app (its first day is 28 days back): `data`, not `new`
    assert wk(week_store(mut=lambda d: [d.pop(MON - i * DAY) for i in range(1, 16)]))["res"] == "data"
    assert wk(week_store(mut=lambda d: [d.pop(MON - i * DAY) for i in range(1, 25)]))["res"] == "data"
    assert wk(week_store(ndays=14))["n"] == 1                       # (the week before it is `new`: the streak stops there)


def test_result_order_first_match_wins():
    d9 = lambda d: d[MON + 2 * DAY]["t"].__setitem__(0, 10)         # a data day (F under 0.2 × the median)
    sg = lambda d: d[MON + 3 * DAY].update(sg="s2")
    unsettled = lambda d: d[MON + 3 * DAY].update(fin=False, at=stamp(MON + 3 * DAY))
    # (1) a day not settled beats everything, even new and small
    assert wk(week_store(ndays=5, mut=unsettled))["res"] == "data"
    assert wk(week_store(t_norm=(50, 10000, 6000), t_week=(50, 10000, 5800), mut=unsettled))["res"] == "data"
    # (2) new beats small, data days and screens
    assert wk(week_store(ndays=5, t_norm=(50, 10000, 6000), t_week=(50, 10000, 5800), mut=lambda d: (d9(d), sg(d))))["res"] == "new"
    # (3) small (both means under 100) beats a data day and a screens change
    f50 = dict(t_norm=(90, 10000, 6000), t_week=(90, 10000, 5800))
    assert wk(week_store(**f50, mut=lambda d: (d9(d), sg(d))))["res"] == "small"
    # (4) a data day beats screens and traffic; not-small apps
    assert wk(week_store(mut=lambda d: (d9(d), sg(d))))["res"] == "data"
    assert wk(week_store(t_week=(1000, 20100, 11658), mut=d9))["res"] == "data"
    # (5) an old app with fewer than 14 usable normal days is `data`, before screens
    holes = lambda d: [d.pop(MON - i * DAY) for i in range(1, 16)]
    assert wk(week_store(mut=lambda d: (holes(d), sg(d))))["res"] == "data"
    # (6) screens beats small (users/day) and traffic
    only_sg = week_store(t_norm=(100, 10000, 6000), t_week=(99, 20100, 11658), mut=sg)
    assert wk(only_sg)["res"] == "screens"
    # (7) small (users/day under 100, the V4 guard) beats traffic; (8) traffic beats gira
    assert wk(week_store(t_norm=(100, 10000, 6000), t_week=(99, 20100, 11658)))["res"] == "small"
    assert wk(week_store(t_week=(1000, 20100, 11658)))["res"] == "traffic"


def test_small_is_both_means_under_100_none_counts_zero_missing_is_skipped():
    def some(week_f, norm_f, mut=None):
        return wk(week_store(t_norm=(norm_f, 10000, 6000), t_week=(week_f, 10000, 5800), mut=mut))["res"]
    assert some(99, 99) == "small" and some(100, 99) == "gira"                   # the week's mean must be under 100 too
    assert some(120, 90) == "gira" and some(90, 120) == "small"                 # only one mean under 100: the users/day rule
    # a `none` day of the week counts 0: six days of 110 and one of 0 average 94: small (not data); a missing normal day does not
    none_day = lambda d: d[MON + 2 * DAY].update(none=True, t=None, c={})
    r = some(110, 99, mut=none_day)
    assert r == "small"
    assert some(160, 99, mut=none_day) == "data"                                  # mean 137: not small; the none day is not usable
    gone = lambda d: [d.pop(MON - i * DAY) for i in (3, 6, 9, 12)]               # 4 normal days missing: 24 days of 105
    assert some(105, 105, mut=gone) == "gira"
    # no record of any normal day has F: nothing to average, never small
    assert wk(week_store(ndays=14, mut=lambda d: [r.update(t=None) for k, r in d.items() if k < MON]))["res"] == "data"


def test_screens_guard_only_inside_the_window_and_ignores_records_without_sg():
    flip = lambda d: d[MON - 20 * DAY].update(sg="s2")
    assert wk(week_store(mut=flip))["res"] == "screens"                                      # a change in the 28 normal days
    assert wk(week_store(mut=lambda d: d[MON + 4 * DAY].update(sg="s2")))["res"] == "screens"     # … or in the week
    assert wk(week_store(mut=lambda d: d[MON + 6 * DAY].update(sg="s2")))["res"] == "screens"     # … even only on the Sunday
    assert wk(week_store(mut=lambda d: d[MON + 7 * DAY].update(sg="s2")))["res"] == "gira"        # after the week: not read
    assert wk(week_store(mut=lambda d: d[MON + 9 * DAY].update(sg="s2")))["res"] == "gira"
    assert wk(week_store(mut=lambda d: d[MON - 29 * DAY].update(sg="s2") if MON - 29 * DAY in d else None))["res"] == "gira"
    assert wk(week_store(mut=lambda d: d[MON - 20 * DAY].update(sg=None)))["res"] == "gira"
    nosg = lambda d: [r.pop("sg") for r in d.values()]
    assert wk(week_store(mut=nosg))["res"] == "gira"


def test_streak_counts_consecutive_gira_weeks_ending_at_the_week():
    days = {}
    put(days, MON - 28 * DAY, 28, (1000, 10000, 6000))
    for i, h in enumerate((5000, 3800, 2000)):                                            # three weeks, each lower
        put(days, MON + 7 * i * DAY, 7, (1000, 10000, h))
    put(days, MON + 21 * DAY, 4, (1000, 10000, 2000))
    A = fck.build_ctx(store(days))
    assert [fck.weekly(A, MON + 7 * i * DAY)["n"] for i in range(3)] == [1, 2, 3]
    assert fck.weekly(A, MON - 7 * DAY)["res"] == "theek" and fck.weekly(A, MON - 7 * DAY)["n"] == 0
    # a week that is not gira ends the streak: the middle week back to normal, the last one is the first of a new run
    put(days, MON + 7 * DAY, 7, (1000, 10000, 6000))
    A = fck.build_ctx(store(days))
    last = fck.weekly(A, MON + 14 * DAY)
    assert (last["res"], last["n"]) == ("gira", 1) and fck.weekly(A, MON + 7 * DAY)["n"] == 0


def step_rows(app, week_share, norm_share, n_days=35, none_for=None):
    """Page rows [D, first_open, splash, home, splash_any, home_any, language, permission, intro, sample, x]: the
    permission screen's share of Splash, week vs normal."""
    rows = []
    for i in range(-28, 11):
        d = MON + i * DAY
        sh = week_share if MON <= d < MON + 7 * DAY else norm_share
        rows.append([iso(d), 1000, 1000, 600, 1000, 600, 500, int(1000 * sh), None, None, 0])
    return rows


STEPS = {"splash": "SplashActivity", "home": "HomeActivity", "language": "LanguageActivity", "permission": "PermActivity"}


def test_worst_step_is_the_largest_fall_in_the_share_of_splash():
    rows = step_rows(None, 0.5, 0.8)                                    # permission 80 → 50 %: −30 points; language steady
    r = wk(week_store(), rows=rows, steps=STEPS)
    assert (r["st"], r["std"]) == ("permission", 30.0)
    # a steps_changed entry for permission in [Monday − 28, Sunday + 14] skips it → the next fall (Home, 2 points)
    ch = [{"at": iso(MON - 10 * DAY), "from": dict(STEPS, permission="OldPermActivity")}]
    assert wk(week_store(), rows=rows, steps=STEPS, steps_changed=ch)["st"] == "home"
    # … but one for language, or an old one for permission, does not
    ch = [{"at": iso(MON - 10 * DAY), "from": dict(STEPS, language="OldLang")}]
    assert wk(week_store(), rows=rows, steps=STEPS, steps_changed=ch)["st"] == "permission"
    ch = [{"at": iso(MON - 40 * DAY), "from": dict(STEPS, permission="Old")},
          {"at": iso(MON + 30 * DAY), "from": dict(STEPS, permission="Old2")}]
    assert wk(week_store(), rows=rows, steps=STEPS, steps_changed=ch)["st"] == "permission"
    # the window's edges: Monday − 28 … Sunday + 14 count, a day further out does not
    for off, want in ((-28, "home"), (-29, "permission"), (20, "home"), (21, "permission")):
        ch = [{"at": iso(MON + off * DAY), "from": dict(STEPS, permission="Old")}]
        assert wk(week_store(), rows=rows, steps=STEPS, steps_changed=ch)["st"] == want, off
    # a change whose class is back where it was: not a change
    ch = [{"at": iso(MON - 5 * DAY), "from": dict(STEPS)}]
    assert wk(week_store(), rows=rows, steps=STEPS, steps_changed=ch)["st"] == "permission"
    # a row with null for the step in the window skips the step; the app without the step never has it
    nul = [list(r) for r in rows]
    nul[5][7] = None
    assert wk(week_store(), rows=nul, steps=STEPS)["st"] == "home"
    assert wk(week_store(), rows=rows, steps={"splash": "S", "home": "H"})["st"] == "home"
    assert wk(week_store(), steps=STEPS)["st"] == "home" and wk(week_store())["std"] == 2.0       # no rows at all


def test_worst_step_share_is_of_the_main_read_splash():
    rows = step_rows(None, 0.5, 0.8)
    # the week's Splash was replaced by an exact count 2× larger: its share halves, from 50 % to 25 %: a 55-point fall
    sp = {r[0]: 2000 for r in rows if MON <= date.fromisoformat(r[0]) < MON + 7 * DAY}
    r = wk(week_store(), rows=rows, steps=STEPS, sp=sp)
    assert (r["st"], r["std"]) == ("permission", 55.0)


def test_worst_country_big_country_or_other_countries():
    r = wk(week_store())
    assert (r["cc"], r["ccd"]) == ("AA", 3.5)                    # four big countries fell 3.5; the first of equals
    # AA falls more
    r = wk(week_store(c_week=countries([5000, 5650, 5650, 5650, 6000, 6000, 6000])))
    assert (r["cc"], r["ccd"]) == ("AA", 10.0)
    # "--" = what the big countries leave of the app's own numbers, when it fell most and is a real share
    t_n, t_w = (3000, 30000, 18000), (3000, 30000, 17400)       # app 60 → 58 %
    cn = {"AA": (150, 10000, 6000), "BB": (150, 10000, 6000)}
    cw = {"AA": (150, 10000, 5650), "BB": (150, 10000, 5650)}
    st = week_store(t_norm=t_n, t_week=t_w, c_norm=cn, c_week=cw, n_big=2)
    st = fixed_other(st, other_week=(5000, 10000))           # the rest: 10000 Splash, 60 % → 50 %
    r = wk(st)
    assert r["res"] == "gira" and (r["cc"], r["ccd"]) == ("--", 10.0)
    # the rest with H > S (the big countries sum above the app's numbers) is not a candidate
    r = wk(week_store())
    assert r["cc"] == "AA"
    # no big country: nothing to name
    r = wk(week_store(c_week={}, c_norm={}))
    assert r["res"] == "gira" and r["cc"] is None and r["ccd"] is None and r["ag"] is None and r["nb"] == 0


def fixed_other(st, other_week):
    """Make the app's totals the two countries' plus `other_week` (Home, Splash) in the week and 6000 / 10000 before."""
    for ds, r in st["days"].items():
        d = date.fromisoformat(ds)
        h, s = other_week if d >= MON else (6000, 10000)
        c = r["c"]
        r["t"] = [3000, sum(v[1] for v in c.values()) + s, sum(v[2] for v in c.values()) + h]
    return st


def test_a_week_users_fell_is_named_only_when_installs_fell_too():
    """S5: a `data` week whose bad days are all days users fell with the installs down too (rI < 0.5) is `fell`."""
    bad = MON + 2 * DAY
    ins = {iso(d): [100, None, None, None] for d in (MON + i * DAY for i in range(-28, 11))}

    def f(play):
        i = dict(ins)
        i[iso(bad)] = [play, None, None, None]
        return i
    mut = lambda d: d[bad]["t"].__setitem__(0, 100)
    r = wk(week_store(mut=mut), ins=f(10))
    assert r["res"] == "fell" and r["drop"] == 2.0 and r["n"] == 0                        # numbers kept (complete, a normal)
    assert wk(week_store(mut=mut), ins=f(100))["res"] == "data"                           # installs normal: GA4 sent no data
    assert wk(week_store(mut=mut), ins=f(20))["res"] == "fell"                            # rI 0.2: rF 0.1 is not under half of it
    assert wk(week_store(mut=mut), ins=f(21))["res"] == "data" and wk(week_store(mut=mut), ins=f(50))["res"] == "data"
    assert wk(week_store(mut=mut))["res"] == "data"                                       # no installs at all
    # every bad day must be explained
    two = lambda d: (d[bad]["t"].__setitem__(0, 100), d[bad + DAY]["t"].__setitem__(0, 100))
    assert wk(week_store(mut=two), ins=f(10))["res"] == "data"
    # a day that is not settled is never explained (and an absent one has no installs story)
    def unsettled(d):
        d[bad].update(fin=False, at=stamp(bad), t=[100, 10000, 5800])
    assert wk(week_store(mut=unsettled), ins=f(10))["res"] == "data"
    assert wk(week_store(mut=lambda d: d.pop(bad)), ins=f(10))["res"] == "data"
    # … with installs at exactly half (rI 0.5) users did not clearly fall: not named
    def half(d):
        d[bad].update(t=[300, 0, 0])
    assert wk(week_store(mut=half), ins=f(50))["res"] == "data" and wk(week_store(mut=half), ins=f(49))["res"] == "fell"
    # a day with a Splash of 0 (not usable) and F fallen with installs: users fell
    def zero_splash(d):
        d[bad].update(t=[100, 0, 0])
    r = wk(week_store(mut=zero_splash), ins=f(10))
    assert r["res"] == "fell" and "np" not in r


def test_agree_helper_is_exact():
    assert fck.agrees(0, 0) and fck.agrees(5, 3) and not fck.agrees(5, 2) and fck.agrees(6, 4) and not fck.agrees(6, 3)


def test_agree_counts_a_big_country_only_from_three_points_down():
    """3.0 points counts, 2.5 does not (weekly n_down; the update check has its own copy of the 3)."""
    ag = lambda c_week: fck.week_result(fck.build_ctx(week_store(c_week=c_week)), MON)["ag"]
    assert ag(countries([5700] * 4 + [6000] * 3)) == 0.67                         # 4 of 6 exactly 3.0 down
    assert ag(countries([5750] * 4 + [6000] * 3)) == 0.0                          # 2.5 down: not counted
    assert ag(countries([5700] * 3 + [5750] * 3 + [6000])) == 0.5


def test_a_week_with_a_data_day_and_no_installs_is_data_when_the_day_has_a_zero_splash():
    """S5, a fallen day with no installs reference at all (ri None) is never named."""
    half = lambda d: d[MON + 2 * DAY].update(t=[300, 0, 0])                        # not usable, rF 0.3: users fell, installs unknown
    assert wk(week_store(mut=half))["res"] == "data"


def test_streak_stops_at_a_week_that_is_not_gira_or_theek_too():
    days = {}
    put(days, MON - 28 * DAY, 28, (1000, 10000, 6000))
    put(days, MON, 7, (1000, 10000, 5000))                                          # week 0: gira
    put(days, MON + 7 * DAY, 7, (1000, 10000, 5000))
    days.pop(MON + 9 * DAY)                                                         # week 1: a day missing → data
    put(days, MON + 14 * DAY, 7, (1000, 10000, 2000))                               # week 2: gira
    put(days, MON + 21 * DAY, 4, (1000, 10000, 2000))
    A = fck.build_ctx(store(days))
    assert [fck.weekly(A, MON + 7 * i * DAY)["res"] for i in range(3)] == ["gira", "data", "gira"]
    assert [fck.weekly(A, MON + 7 * i * DAY)["n"] for i in range(3)] == [1, 0, 1]


def test_big_list_mean_100_is_big_a_country_without_splash_never():
    base = {"AA": [700, 1000, 600], "BB": [699, 1000, 600], "CC": [700, 0, 0], "DD": [700, 1000, 600], "EE": [700, 1000, 600]}
    cur = {"AA": [700, 1000, 500], "BB": [700, 1000, 500], "CC": [700, 1000, 500], "DD": [700, 0, 0]}
    got = fck.big_list(base, 7, base, cur)
    assert got == [("AA", 60.0, 50.0)]               # BB 99.9 a day; CC and DD have no Splash in one period; EE is not in cur
    assert fck.big_list(base, 7, base, {}) == [] and fck.big_list(base, 7, {}, cur) == []


def test_pooled_home_share_is_weighted_by_splash():
    U = {MON: (1, 100, 50, True, {}, None), MON + DAY: (1, 900, 90, True, {}, None)}
    assert fck.pooled(U, [MON, MON + DAY]) == 14.0                                 # 140 of 1000, not the mean of 50 and 10 %


def test_worst_step_ties_go_to_the_first_in_order():
    rows = []
    for i in range(-28, 11):
        d = MON + i * DAY
        wkd = MON <= d < MON + 7 * DAY
        rows.append([iso(d), 1000, 1000, 600, 1000, 600, 250 if wkd else 500, 250 if wkd else 500, None, None, 0])
    steps = dict(STEPS)
    assert wk(week_store(), rows=rows, steps=steps)["st"] == "language"               # language = permission = 25 points


def _other_world(hn, hw, sn=100, sw=100):
    """A hand-made week: one big country AA (60 → 50 %), the rest of the app is S sn / H hn before and sw / hw in the week."""
    d0, d1 = MON - DAY, MON
    U = {d0: (200, 100 + sn, 60 + hn, True, {}, None), d1: (200, 100 + sw, 50 + hw, True, {}, None)}
    num = {"nb": 1, "big": [("AA", 60.0, 50.0)], "cn": {"AA": [100, 100, 60]}, "cw": {"AA": [100, 100, 50]}}
    return {"U": U}, {"num": num, "nd": [d0], "wd": [d1]}


def test_worst_country_other_countries_only_when_a_real_share():
    assert fck.worst_country(*_other_world(40, 0)) == ("--", 40.0)                      # the rest fell 40 → 0 %: more than AA
    assert fck.worst_country(*_other_world(40, 45)) == ("AA", 10.0)                     # the rest rose: AA is the worst
    assert fck.worst_country(*_other_world(-10, -80)) == ("AA", 10.0)                   # big countries above the totals (H < 0)
    assert fck.worst_country(*_other_world(120, 0)) == ("AA", 10.0)                     # H of the rest above its Splash
    assert fck.worst_country(*_other_world(40, 120)) == ("AA", 10.0)
    assert fck.worst_country(*_other_world(40, 0, sn=0)) == ("AA", 10.0)                # no Splash left over (S = 0)
    assert fck.worst_country(*_other_world(40, 0, sw=0)) == ("AA", 10.0)


def test_worst_country_none_when_nothing_fell_and_a_bad_code_is_dropped():
    A, w = _other_world(0, 0, sn=0, sw=0)
    w["num"]["big"], w["num"]["cw"] = [("AA", 60.0, 60.0)], {"AA": [100, 100, 60]}
    assert fck.worst_country(A, w) == (None, None)                                       # a fall of 0 is no fall
    one = lambda code, h: week_store(n_big=1, c_norm={code: (150, 10000, 6000)}, c_week={code: (150, 10000, h)})
    assert (wk(one("TR", 5650))["res"], wk(one("TR", 5650))["cc"]) == ("gira", "TR")
    for bad in ("tr", "T", "TUR", "T1", "-", "--x"):
        r = wk(one(bad, 5650))
        assert r["res"] == "gira" and r["cc"] is None, bad


# ── releases (D12-R) ─────────────────────────────────────────────────────────────────────────────────────────────────
D0 = date(2031, 5, 1)


def vv(*days):
    return {D0 + i * DAY: dict(v) for i, v in enumerate(days)}


def test_releases_span_baseline_and_same_version_names():
    # the first day's versions with 5 % or more are the baseline, not releases
    r = fck.releases(vv({"1.0.0": 900, "1.1": 100}, {"1.0": 900, "1.1": 100, "1.2": 100}))
    assert r == [(D0 + DAY, "1.2")]
    assert fck.releases(vv({"1.0.0": 1000}, {"1.0": 1000})) == []                          # "1.0" == "1.0.0"
    assert fck.releases(vv({"1.0": 920, "1.1": 80}, {"1.0": 900, "1.1": 100})) == []      # 8 % on day one: baseline
    assert fck.releases(vv({"1.9": 1000}, {"1.9": 800, "1.10": 200})) == [(D0 + DAY, "1.10")]    # numeric, not text
    assert fck.releases({}) == [] and fck.releases(vv({"1.0": 5})) == []
    # no version with 5 % on the first day (21 of them): the first qualifying one is a release
    many = {"3.%d" % i: 1 for i in range(21)}
    assert fck.releases(vv(many, {"3.1": 100})) == [(D0 + DAY, "3.1")]


def test_releases_need_five_percent_and_twenty_views():
    assert fck.releases(vv({"1.0": 1000}, {"1.0": 951, "1.1": 49})) == []                  # 4.9 %
    assert fck.releases(vv({"1.0": 1000}, {"1.0": 950, "1.1": 50})) == [(D0 + DAY, "1.1")]  # 5 % exactly
    assert fck.releases(vv({"1.0": 300}, {"1.0": 281, "1.1": 19})) == []                    # 6.3 % but 19 views
    assert fck.releases(vv({"1.0": 300}, {"1.0": 280, "1.1": 20})) == [(D0 + DAY, "1.1")]
    # a release once only: later days
    r = fck.releases(vv({"1.0": 1000}, {"1.0": 900, "1.1": 100}, {"1.0": 500, "1.1": 500}, {"1.1": 1000}))
    assert r == [(D0 + DAY, "1.1")]


def test_two_versions_on_one_day_are_both_released_in_ascending_order():
    r = fck.releases(vv({"1.0": 1000}, {"1.0": 900, "1.2": 50, "1.1": 50}))
    assert r == [(D0 + DAY, "1.1"), (D0 + DAY, "1.2")]


def test_baseline_takes_exactly_five_percent_and_a_later_release_is_above_the_highest():
    # exactly 5 % on the first day: a baseline version, never released later
    assert fck.releases(vv({"1.0": 950, "1.1": 50}, {"1.0": 500, "1.1": 500})) == []
    assert fck.releases(vv({"1.0": 951, "1.1": 49}, {"1.0": 500, "1.1": 500})) == [(D0 + DAY, "1.1")]    # 4.9 %: not baseline
    # baseline 1.0 and 2.0: a 1.5 at 10 % is below the highest baseline: no release; above it, it is
    assert fck.releases(vv({"1.0": 500, "2.0": 500}, {"1.0": 450, "2.0": 450, "1.5": 100})) == []
    assert fck.releases(vv({"1.0": 500, "2.0": 500}, {"1.0": 450, "2.0": 450, "2.5": 100})) == [(D0 + DAY, "2.5")]


def test_a_numbering_reset_is_released_at_twenty_percent_only():
    base = {"9.0": 1000}
    assert fck.releases(vv(base, {"9.0": 700, "3.1.0": 300})) == [(D0 + DAY, "3.1.0")]
    assert fck.releases(vv(base, {"9.0": 800, "3.1.0": 200})) == [(D0 + DAY, "3.1.0")]       # 20 % exactly
    assert fck.releases(vv(base, {"9.0": 810, "3.1.0": 190})) == []                           # 19 %: not a reset
    assert fck.releases(vv(base, {"9.0": 700, "3.1.0": 19})) == []
    # after the reset "higher" means higher than the reset release; the old top is never released again; a lower one is not
    days = vv(base, {"9.0": 700, "3.1.0": 300}, {"9.0": 100, "3.1.0": 800, "3.2.0": 100},
              {"9.0": 1000}, {"3.0.5": 300, "3.2.0": 700})
    assert fck.releases(days) == [(D0 + DAY, "3.1.0"), (D0 + 2 * DAY, "3.2.0"), (D0 + 4 * DAY, "3.0.5")]
    assert fck.releases(vv(base, {"9.0": 700, "3.1.0": 300}, {"9.0": 1000})) == [(D0 + DAY, "3.1.0")]   # 9.0 not again
    # a lower version under 20 % after the reset is no release, a higher one over 5 % is
    days = vv(base, {"9.0": 700, "3.1.0": 300}, {"3.1.0": 850, "3.0.9": 100, "3.2.0": 50})
    assert fck.releases(days) == [(D0 + DAY, "3.1.0"), (D0 + 2 * DAY, "3.2.0")]


# ── readers ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def wz(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(body, f)


def vday(*rows):
    return {"rV": {"r": [list(r) for r in rows], "st": "w"}}


def test_read_versions_months_then_recent_and_the_month_wins(tmp_path):
    f = str(tmp_path / "scr")
    wz(f + "/ver_2031-04.json.gz", {"days": {"2031-04-30": vday(("1.0", "Home", 600), ("1.0", "Splash", 400), ("(other)", "x", 9)),
                                              "2031-04-20": vday(("0.9", "Home", 5))}})
    wz(f + "/ver_2031-05.json.gz", {"days": {"2031-05-01": vday(("1.0", 500), ("1.1", 50)),         # two-field rows
                                              "2031-05-02": vday(("1.0", "Home", 7)),
                                              "2031-05-03": {"rV": {"r": [["(not set)", "Home", 5], ["1.x", "Home", 5]]}},
                                              "2031-05-04": {"rV": {"r": [["1.0", "Home", 0]]}}, "2031-05-05": {}}})
    wz(f + "/recent.json.gz", {"days": {"2031-05-02": vday(("1.0", "Home", 999)), "2031-05-06": vday(("1.2", "Home", 40)),
                                         "2031-05-07": {"rV": "bad"}}})
    wz(f + "/ver_2031-06.json.gz", {"days": {"2031-06-01": vday(("1.0", "Home", 7.5), ("1.1", "Home", True)),
                                              "2031-06-02": vday(("1.0", "Home", 7.0), ("1.1", "Home", 3))}})
    got = fck.read_versions(f, "2031-04-25")
    assert got == {"2031-04-30": {"1.0": 1000}, "2031-05-01": {"1.0": 500, "1.1": 50}, "2031-05-02": {"1.0": 7},
                   "2031-05-06": {"1.2": 40}, "2031-06-02": {"1.1": 3}}      # a float or a bool is not views
    assert fck.read_versions(f, "2031-05-06") == {"2031-05-06": {"1.2": 40}, "2031-06-02": {"1.1": 3}}
    assert fck.read_versions(str(tmp_path / "none"), "2031-01-01") == {}


def test_read_events_and_requests(tmp_path):
    f = str(tmp_path / "scr")
    wz(f + "/core_2031-05.json.gz", {"days": {"2031-05-01": {"t": {"ev": 500, "st": "w"}}, "2031-05-02": {"t": {"ev": "x"}},
                                               "2031-05-03": {"t": {}}, "2031-05-04": {"a": 1}}})
    wz(f + "/recent.json.gz", {"days": {"2031-05-01": {"t": {"ev": 1}}, "2031-05-06": {"t": {"ev": 70}},
                                         "2031-05-07": {"t": {"ev": -5}}, "2031-05-08": {"t": {"ev": True}},
                                         "2031-05-09": {"t": {"ev": 0}}}})
    assert fck.read_events(f, "2031-05-01") == {"2031-05-01": 500, "2031-05-06": 70, "2031-05-09": 0}
    v = str(tmp_path / "ver")
    wz(v + "/2031-04.json.gz", {"b": [[29, 0, 0, 9, 1], [30, 0, 0, 5, 1], [30, 1, 1, 7, 1]], "a": [[30, 0, 0, 0, 999]]})
    wz(v + "/2031-05.json.gz", {"b": [[1, 0, 0, 10, 0], [1, 1, 0, 2, 0], [2, 0, 0, "x", 0], ["3", 0, 0, 4, 0],
                                      [True, 0, 0, 6, 0], [4, 0, 0, True, 0]]})
    assert fck.read_requests(v, "2031-04-30") == {"2031-04-30": 12, "2031-05-01": 12}
    assert fck.read_requests(v, "2031-05-01") == {"2031-05-01": 12}
    assert fck.read_requests(str(tmp_path / "none"), "2031-01-01") == {}


# ── the update check ─────────────────────────────────────────────────────────────────────────────────────────────────
R = MON + 20 * DAY


def upd_store(before=6000, after=5000, c_before=None, c_after=None, mut=None, after_s=10000, **kw):
    c_before = c_before if c_before is not None else countries([6000] * 7)
    c_after = c_after if c_after is not None else countries([5650] * 4 + [6000] * 3)
    days = {}
    put(days, R - 30 * DAY, 30, (1000, 10000, before), c_before, **kw)
    put(days, R, 5, (1000, after_s, round(after_s * after / 10000)), c_after, **kw)
    if mut:
        mut(days)
    return store(days)


NOW = datetime.combine(R + 20 * DAY, time(12), tzinfo=timezone.utc)


def uc(st, now=NOW, v="1.1", **ctx):
    return fck.update_check(fck.build_ctx(st, **ctx), R, v, now)


def test_update_check_fell_rose_normal_with_their_numbers():
    r = uc(upd_store())                                              # 60 → 50: 10 points down, 4 of 6 big countries 3.5 down
    assert r == {"v": "1.1", "d": iso(R), "res": "fell", "b": 60.0, "a": 50.0, "dl": -10.0, "tr": 1.0, "ag": 0.67, "nb": 6, "fin": True}
    up = uc(upd_store(before=5000, after=6000, c_before=countries([5000] * 7), c_after=countries([5400] * 4 + [5000] * 3)))
    assert up["res"] == "rose" and up["dl"] == 10.0 and up["ag"] == 0.67
    assert uc(upd_store(after=5600))["res"] == "normal"                                      # −4
    assert uc(upd_store(after=5500))["res"] == "fell" and uc(upd_store(after=5501))["res"] == "normal"      # −5 exactly
    assert uc(upd_store(before=5000, after=5500, c_before=countries([5000] * 7), c_after=countries([5400] * 7)))["res"] == "rose"
    assert uc(upd_store(before=5000, after=5499, c_before=countries([5000] * 7), c_after=countries([5400] * 7)))["res"] == "normal"


def test_update_check_agree_and_no_big_country_guards():
    # the app fell 10 points but only 3 of 6 big countries 3+ down: no one calls it a fall
    assert uc(upd_store(c_after=countries([5650] * 3 + [6000] * 4)))["res"] == "normal"
    # up: the countries' direction is the delta's
    st = upd_store(before=5000, after=6000, c_before=countries([5000] * 7), c_after=countries([5000] * 4 + [5400] * 3))
    assert uc(st)["res"] == "normal"
    assert uc(upd_store(c_before={}, c_after={}))["res"] == "fell"                     # no big country: it passes
    assert uc(upd_store(c_before={}, c_after={}))["ag"] is None


def test_update_check_agree_counts_from_exactly_three_points_in_the_deltas_direction():
    down = lambda hs: uc(upd_store(c_after=countries(hs + [6000] * (7 - len(hs)))))["ag"]
    assert down([5700] * 4) == 0.67 and down([5750] * 4) == 0.0                       # 3.0 counts, 2.5 does not
    up = lambda hs: uc(upd_store(before=5000, after=6000, c_before=countries([5000] * 7),
                                 c_after=countries(hs + [5000] * (7 - len(hs)))))["ag"]
    assert up([5300] * 4) == 0.67 and up([5250] * 4) == 0.0


def test_update_check_na_why_before_after_screens_traffic():
    dd = lambda *offs: (lambda d: [d.pop(R + o * DAY) for o in offs])
    na = uc(upd_store(mut=dd(-1, -2, -3)))
    assert na == {"v": "1.1", "d": iso(R), "res": "na", "why": "before"}
    assert uc(upd_store(mut=dd(-1, -2)))["res"] == "fell"                                    # 5 before days are enough
    assert uc(upd_store(mut=dd(1)))["why"] == "after" and uc(upd_store(mut=dd(0)))["why"] == "after"
    assert uc(upd_store(mut=dd(2)))["why"] == "after"
    assert uc(upd_store(mut=lambda d: d[R + DAY].update(t=[1000, 0, 0])))["why"] == "after"            # not usable
    # the screens changed inside R − 7 … R + 2: no fall to name; outside it: no matter
    assert uc(upd_store(mut=lambda d: d[R - 3 * DAY].update(sg="s2"))) == {"v": "1.1", "d": iso(R), "res": "na", "why": "screens"}
    assert uc(upd_store(mut=lambda d: d[R + 2 * DAY].update(sg="s2")))["why"] == "screens"
    assert uc(upd_store(mut=lambda d: d[R - 8 * DAY].update(sg="s2")))["res"] == "fell"
    assert uc(upd_store(mut=lambda d: d[R + 3 * DAY].update(sg="s2")))["res"] == "fell"
    # traffic 3.4×: not a verdict, the numbers stay for the page
    t = uc(upd_store(after_s=34000))
    assert (t["res"], t["why"], t["tr"], t["b"], t["a"], t["dl"]) == ("na", "traffic", 3.4, 60.0, 50.0, -10.0)
    assert uc(upd_store(after_s=20000))["res"] == "fell" and uc(upd_store(after_s=20100))["why"] == "traffic"
    assert uc(upd_store(after_s=5000))["res"] == "fell" and uc(upd_store(after_s=4900))["why"] == "traffic"


def test_update_check_waits_until_the_third_day_is_read_then_na_after_twelve_hours():
    day3 = R + 2 * DAY
    end3 = datetime.combine(day3 + DAY, time(0), tzinfo=timezone.utc)
    early = lambda d: d[day3].update(at=stamp(day3, 3))                                      # read 3 h after its end
    assert uc(upd_store(mut=early), now=end3 + timedelta(hours=5)) == {"v": "1.1", "d": iso(R), "res": "wait"}
    assert uc(upd_store(mut=early), now=end3 + timedelta(hours=11, minutes=59))["res"] == "wait"
    assert uc(upd_store(mut=early), now=end3 + timedelta(hours=12)) == {"v": "1.1", "d": iso(R), "res": "na", "why": "after"}
    ok = lambda d: d[day3].update(at=stamp(day3, 4))                                         # 4 h: read
    assert uc(upd_store(mut=ok), now=end3 + timedelta(hours=5))["res"] == "fell"
    # no record of the third day: the store's recent_at says whether it was read; either way it is na after, never wait
    gone = lambda d: d.pop(day3)
    assert uc(upd_store(mut=gone), now=end3 + timedelta(hours=5))["res"] == "wait"
    a = fck.build_ctx(dict(upd_store(mut=gone), recent_at=stamp(day3, 5)))
    assert fck.update_check(a, R, "1.1", end3 + timedelta(hours=5))["why"] == "after"
    a = fck.build_ctx(dict(upd_store(mut=gone), recent_at=stamp(day3, 2)))
    assert fck.update_check(a, R, "1.1", end3 + timedelta(hours=5))["res"] == "wait"
    # now None: an old release, never wait
    assert uc(upd_store(mut=early), now=None)["why"] == "after"


def test_update_check_fin_is_every_one_of_the_ten_days_settled():
    unsettled = lambda d: d[R - 7 * DAY].update(fin=False, at=stamp(R - 7 * DAY, 3))
    assert uc(upd_store(mut=unsettled))["fin"] is False and uc(upd_store())["fin"] is True
    assert uc(upd_store(mut=lambda d: d[R + 2 * DAY].update(fin=False)))["fin"] is False
    gone = uc(upd_store(mut=lambda d: d.pop(R - 7 * DAY)))
    assert gone["fin"] is False and gone["res"] == "fell"


# ── the daily status ─────────────────────────────────────────────────────────────────────────────────────────────────
Y = MON + 60 * DAY


def day_ctx(fy=None, f=1000, n=28, at_h=10, kind="ok", recent_at=None, **ctx):
    fy = f if fy is None else fy
    days = {}
    put(days, Y - n * DAY, n, (f, 10000, 6000))
    if kind == "ok":
        days[Y] = rec((fy, 10000, 6000), at=stamp(Y, at_h))
    elif kind == "none":
        days[Y] = {"none": True, "at": stamp(Y, at_h)}
    return fck.build_ctx(store(days, recent_at=recent_at), **ctx)


END = datetime.combine(Y + DAY, time(0), tzinfo=timezone.utc)
LATER = END + timedelta(days=2)


def ds(A, now=LATER):
    return fck.daily_status(A, Y, now)


def test_daily_status_new_small_and_the_basic_results():
    assert ds(day_ctx(n=13))["res"] == "new" and ds(day_ctx(n=14))["res"] == "ok"
    s = ds(day_ctx(f=19))
    assert s["res"] == "small" and s["mf"] == 19.0 and ds(day_ctx(f=20))["res"] == "ok"
    s = ds(day_ctx(fy=1200))
    assert (s["res"], s["f"], s["mf"], s["rf"], s["ri"], s["src"]) == ("ok", 1200, 1000.0, 1.2, None, None)
    assert ds(day_ctx(fy=500))["res"] == "ok" and ds(day_ctx(fy=499))["res"] == "fell"        # 0.5× exactly is ok
    assert ds(day_ctx(fy=2000))["res"] == "ok" and ds(day_ctx(fy=2001))["res"] == "high"      # 2× exactly is ok
    assert ds(day_ctx(fy=200))["res"] == "fell"                                                # 0.2×: not no data
    for fy in (180, 190):                                                                      # under 0.2× (not 1/6): no data
        assert (ds(day_ctx(fy=fy))["res"], ds(day_ctx(fy=fy))["why"]) == ("nodata", "rule")
    assert ds(day_ctx(fy=0))["res"] == "nodata"


def sparse_ctx(have, f=1000, none=(), first_back=40, fy=1000):
    """An app whose store starts `first_back` days before Y, with a record only on the days Y − i for i in `have` (F = f),
    a `none` record on those in `none`, and Y itself."""
    days = {Y - first_back * DAY: rec((f, 10000, 6000), d=Y - first_back * DAY)}
    for i in have:
        days[Y - i * DAY] = rec((f, 10000, 6000), d=Y - i * DAY)
    for i in none:
        days[Y - i * DAY] = {"none": True, "at": stamp(Y - i * DAY)}
    days[Y] = rec((fy, 10000, 6000), d=Y)
    return fck.build_ctx(store(days))


def test_daily_status_new_is_by_history_and_base_is_too_few_days_in_the_last_28():
    # new: fewer than 14 days since the store's first day (13 back is new, 14 back is not)
    assert ds(sparse_ctx(range(1, 13), first_back=13))["res"] == "new" and ds(sparse_ctx(range(1, 14), first_back=14))["res"] != "new"
    assert fck.daily_status(fck.build_ctx({"days": {}}), Y, LATER)["res"] == "new"
    # an old app with 13 of the 28 days recorded (the first-day record is outside the 28): `nodata`, why base
    r = ds(sparse_ctx(range(1, 14)))
    assert (r["res"], r["why"], r["mf"], r["rf"]) == ("nodata", "base", None, None) and r["f"] == 1000
    assert ds(sparse_ctx(range(1, 15)))["res"] == "ok"                           # 14 records: enough
    assert ds(sparse_ctx(range(1, 14), none=(20,)))["res"] == "ok"               # a none record is a record too
    assert ds(sparse_ctx(range(1, 8), none=(10, 12, 14, 16, 18, 20, 22)))["res"] == "ok"
    assert ds(sparse_ctx(()))["why"] == "base"                                    # a store that went quiet long ago
    # the base check comes before the small rule, and `new` before it
    assert ds(sparse_ctx(range(1, 14), f=5))["why"] == "base"


def test_daily_status_a_none_day_is_zero_first_opens_in_the_28_days():
    r = ds(sparse_ctx(range(1, 15), none=range(15, 29)))                          # 14 real days (1000), 14 none (0): median 500
    assert (r["res"], r["mf"], r["rf"]) == ("ok", 500.0, 2.0)
    r = ds(sparse_ctx(range(1, 9), none=range(9, 29)))                            # 8 real days, 20 none: median 0
    assert (r["res"], r["mf"]) == ("small", 0.0)
    r = ds(sparse_ctx((), none=range(1, 15)))                                     # 14 none days alone are 14 records of 0
    assert (r["res"], r["mf"]) == ("small", 0.0)
    assert ds(sparse_ctx((), none=range(1, 14)))["why"] == "base"                 # … 13 are not
    # a record with neither three ints nor `none` is skipped, not 0
    st = sparse_ctx(range(1, 15))
    st["recs"].update({Y - i * DAY: {"at": "x"} for i in range(15, 29)})
    assert fck.daily_status(st, Y, LATER)["mf"] == 1000.0


def test_daily_status_wait_late_absent_none():
    early = day_ctx(at_h=3)                                                  # the record was read 3 h after the day
    assert ds(early, END + timedelta(hours=5))["res"] == "wait"
    assert ds(early, END + timedelta(hours=11, minutes=59))["res"] == "wait"
    late = ds(early, END + timedelta(hours=12))
    assert (late["res"], late["why"]) == ("nodata", "late")
    assert ds(early, None)["why"] == "late"
    assert ds(day_ctx(at_h=4), END + timedelta(hours=5))["res"] == "ok"
    none = ds(day_ctx(kind="none"))
    assert (none["res"], none["why"], none["f"]) == ("nodata", "none", None)
    assert ds(day_ctx(kind="none", at_h=2), END + timedelta(hours=5))["res"] == "wait"
    gone = day_ctx(kind="absent", recent_at=stamp(Y, 6))                     # no record, the store read it after the day
    assert ds(gone) ["why"] == "absent" and ds(gone)["res"] == "nodata"
    assert ds(day_ctx(kind="absent", recent_at=stamp(Y, 2)), END + timedelta(hours=5))["res"] == "wait"
    assert ds(day_ctx(kind="absent"), END + timedelta(hours=13))["why"] == "late"


def ins_for(y_val, base, j=0, upto=None):
    out = {}
    for i in range(1, 29):
        row = [None] * 4
        row[j] = base
        out[iso(Y - i * DAY)] = row
    row = [None] * 4
    row[j] = y_val
    out[iso(Y)] = row
    return out


def test_daily_status_installs_say_data_or_users():
    """rF under 0.2: no GA4 data unless the installs fell too (rI < 0.5 and rF not under half of rI)."""
    def s(fy, ins):
        return ds(day_ctx(fy=fy, ins=ins))
    assert (s(100, ins_for(100, 100))["res"], s(100, ins_for(100, 100))["why"]) == ("nodata", "rule")        # installs normal
    assert s(100, ins_for(50, 100))["res"] == "nodata"                                       # rI 0.5 exactly: no GA4 data
    assert s(100, ins_for(49, 100))["res"] == "nodata" and s(100, ins_for(21, 100))["res"] == "nodata"     # 0.1 < 0.5 rI
    r = s(100, ins_for(20, 100))                                                             # rI 0.2: rF 0.1 is not under 0.1
    assert (r["res"], r["rf"], r["ri"]) == ("fell", 0.1, 0.2)
    assert s(100, ins_for(19, 100))["res"] == "fell" and s(100, ins_for(0, 100))["res"] == "fell"
    assert s(100, None)["why"] == "rule" and s(100, None)["ri"] is None                      # no installs: rI null
    # rF between 0.2 and 0.5: users fell, whatever the installs
    assert s(300, ins_for(100, 100))["res"] == "fell" and s(300, ins_for(10, 100))["res"] == "fell"
    # installs with a normal day but ref(y) null: rI null
    row = ins_for(None, 100)
    assert s(100, row)["ri"] is None and s(100, row)["why"] == "rule" and s(100, row)["src"] == "play"


def test_daily_status_installs_reference_falls_back_play_fo_ga4():
    def s(**cols):
        ins = {}
        for j, key in enumerate(("play", "fo", "paid", "ga4")):
            for i, v in cols.get(key, {}).items():
                ins.setdefault(iso(Y - i * DAY), [None] * 4)[j] = v
        return ds(day_ctx(fy=300, ins=ins))
    full = lambda v, n=28: {i: v for i in range(1, n + 1)}
    r = s(play={**full(100), 0: 40}, fo={**full(50), 0: 50}, ga4={**full(9), 0: 9})
    assert (r["src"], r["ri"]) == ("play", 0.4)
    r = s(play=full(0), fo={**full(50), 0: 20}, ga4={**full(9), 0: 9})
    assert (r["src"], r["ri"]) == ("fo", 0.4)
    r = s(play=full(0), fo=full(0), ga4={**full(10), 0: 3})
    assert (r["src"], r["ri"]) == ("ga4", 0.3)
    r = s(play=full(0), fo=full(0), ga4=full(0))
    assert (r["src"], r["ri"]) == (None, None)
    r = s(play=full(100, 13), ga4={**full(10), 0: 3})                  # 13 days of play: too few: the next one
    assert r["src"] == "ga4"
    r = s(paid={**full(10), 0: 1})                                    # the paid column is never a reference
    assert r["src"] is None
    r = s(play={**full(100, 14), 0: 100})
    assert (r["src"], r["ri"]) == ("play", 1.0)


def test_daily_status_third_check_ga4_events_low_while_admob_is_not():
    def s(ev_y, rq_y, n_ev=28, n_rq=28, ev_base=1000, rq_base=1000, fy=1000):
        ev = {iso(Y - i * DAY): ev_base for i in range(1, n_ev + 1)}
        rq = {iso(Y - i * DAY): rq_base for i in range(1, n_rq + 1)}
        ev[iso(Y)], rq[iso(Y)] = ev_y, rq_y
        return ds(day_ctx(fy=fy, ev=ev, req=rq))
    r = s(100, 1000)
    assert (r["res"], r["why"], r["rf"]) == ("nodata", "ga4", 1.0)                           # even with first opens normal
    assert s(499, 500)["why"] == "ga4" and s(500, 1000)["res"] == "ok"                       # events at 0.5× exactly: fine
    assert s(100, 499)["res"] == "ok"                                                        # AdMob low too: the app is quiet
    assert s(100, 1000, n_ev=13)["res"] == "ok" and s(100, 1000, n_rq=13)["res"] == "ok"      # a series under 14 days
    assert s(100, 1000, n_ev=14)["why"] == "ga4"
    assert ds(day_ctx(ev={iso(Y - DAY * i): 1000 for i in range(1, 29)}, req={iso(Y - DAY * i): 1000 for i in range(1, 29)}))["res"] == "ok"
    # the third check comes before the installs rule, and the first opens falling too does not hide it
    assert s(100, 1000, fy=50)["why"] == "ga4"
    # not on a day that has not been read, no record or none
    ev = {iso(Y - i * DAY): 1000 for i in range(0, 29)}
    ev[iso(Y)] = 0
    assert ds(day_ctx(kind="none", ev=ev, req={iso(Y - i * DAY): 1000 for i in range(0, 29)}))["why"] == "none"


# ── the composer ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_compose_shape_newest_first_and_json_safe():
    st = week_store()
    td = FRI
    now = datetime.combine(td, time(7), tzinfo=timezone.utc)
    views = {}
    for i in range(-20, 12):
        d = MON + i * DAY
        views[iso(d)] = {"1.0": 1000} if i < 3 else {"1.0": 500, "1.1": 500} if i < 6 else {"1.0": 400, "1.1": 300, "1.2": 300}
    A = fck.build_ctx(st, vv=views)
    chk = fck.compose(A, now)
    assert set(chk) == {"td", "wk", "w", "upd", "day"} and (chk["td"], chk["wk"]) == (iso(td), iso(MON))
    assert chk["w"]["res"] == "gira" and [u["v"] for u in chk["upd"]] == ["1.2", "1.1"]
    assert [u["d"] for u in chk["upd"]] == [iso(MON + 6 * DAY), iso(MON + 3 * DAY)]
    assert chk["day"]["d"] == iso(td - DAY) and chk["day"]["res"] == "ok"
    assert (chk["day"]["nv"], chk["day"]["nd"]) == ("1.2", iso(MON + 6 * DAY))               # a release within 7 days
    json.dumps(chk, allow_nan=False)
    # an older release is not "new": td − 7 is the edge
    late = datetime.combine(MON + 6 * DAY + 8 * DAY, time(7), tzinfo=timezone.utc)
    assert fck.compose(A, late)["day"]["nv"] is None
    edge = datetime.combine(MON + 6 * DAY + 7 * DAY, time(7), tzinfo=timezone.utc)
    assert fck.compose(A, edge)["day"]["nv"] == "1.2"


def test_compose_without_version_data_is_none_and_no_release_is_empty():
    now = datetime.combine(FRI, time(7), tzinfo=timezone.utc)
    assert fck.compose(fck.build_ctx(week_store()), now)["upd"] is None
    one = {iso(MON + i * DAY): {"1.0": 1000} for i in range(10)}
    assert fck.compose(fck.build_ctx(week_store(), vv=one), now)["upd"] == []
    assert fck.compose(fck.build_ctx(week_store(), vv=one), now)["day"]["nv"] is None
    assert fck.compose(fck.build_ctx({"days": {}}), now)["w"]["res"] == "data"


# ── HOME PAST THE STEPS: a day with no Home of the new method is no data — never a 0, never a "Gira" ─────────────────────────
def test_a_null_home_day_is_no_data_never_a_gira_or_a_zero():
    st = week_store()
    assert wk(st)["res"] == "gira"                                  # (as before: no step screen, every record counts)
    assert wk(st, after=True)["res"] == "data"                      # a step screen, no record read the new way: nothing to judge
    for r in st["days"].values():
        r["hv"] = 2
    assert wk(st, after=True)["res"] == "gira"                      # every record read the new way: the same week, the same answer
    for d in range(7):                                              # the week itself read the old way: no Home that week
        st["days"][iso(MON + d * DAY)].pop("hv")
    out = wk(st, after=True)
    assert out["res"] == "data" and "wp" not in out                 # no number is made of the old Home


def test_old_days_among_the_normal_days_are_left_out_not_counted_as_zero():
    st = week_store()
    for r in st["days"].values():
        r["hv"] = 2
    base = wk(st, after=True)
    for d in range(10):                                             # 10 of the 28 normal days read the old way (a real 60 % Home)
        st["days"][iso(MON - (28 - d) * DAY)].pop("hv")
        st["days"][iso(MON - (28 - d) * DAY)]["t"][2] = 0           # (their Home would be a 0 if it were counted)
    out = wk(st, after=True)
    assert out["res"] == "gira" and out["np"] == base["np"] and out["wp"] == base["wp"]    # the 18 days with a Home judge it
    assert fck.build_ctx(st, after=True)["raw_f"] == fck.build_ctx(st)["raw_f"]            # first opens stay every day's


def test_the_update_check_and_the_daily_status_treat_an_old_day_as_missing():
    st = week_store()
    for r in st["days"].values():
        r["hv"] = 2
    d = MON + 2 * DAY
    A = fck.build_ctx(st, after=True)
    assert fck.update_check(A, d, "9.9")["res"] in ("normal", "fell", "rose")
    for k in range(-7, 3):                                          # the days before and after the release: old method
        st["days"][iso(d + k * DAY)].pop("hv")
    A = fck.build_ctx(st, after=True)
    assert fck.update_check(A, d, "9.9")["res"] == "na" and fck.update_check(A, d, "9.9")["why"] in ("before", "after")
    assert fck.daily_status(A, MON + 4 * DAY)["rf"] is not None     # a day's first-open check never reads the Home


def test_while_the_apps_page_is_old_the_checks_judge_no_home_even_a_day_read_the_new_way():
    """The page still shows the old count: weekly and update have no Home to judge, so the card never prints a new-method %
    beside an old-method table; once the page is new, the same days judge as before."""
    st = week_store()
    for r in st["days"].values():
        r["hv"] = 2
    assert wk(st, after=True)["res"] == "gira"                      # the page new: judged
    out = wk(st, after=True, old=True)
    assert out["res"] == "data" and "wp" not in out                 # the page old: no number made of the new Home
    d = MON + 2 * DAY
    assert fck.update_check(fck.build_ctx(st, after=True), d, "9.9")["res"] in ("normal", "fell", "rose")
    assert fck.update_check(fck.build_ctx(st, after=True, old=True), d, "9.9")["res"] == "na"
    assert fck.build_ctx(st, after=True, old=True)["raw_f"] == fck.build_ctx(st)["raw_f"]   # first opens stay every day's
    assert wk(st, old=True)["res"] == "gira"                        # (no step screen: one meaning of Home, never left out)
