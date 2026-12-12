"""🧩 Whole days in roi_build (owner, 12 Dec 2026: "thik se proper permantant fix kro sab kuchh ye") on a made-up app
(tests/test_roi_build.py's country world): _fill — the fuller of GA4's two reads of one activity day stands in for the
one that came back short, at its thresholds, a day whose reads agree never touched; _lost / _fill_lost — a day both
reads lost while AdMob paid as ever is found (never a campaign that stopped, never a real outage) and takes AdMob's own
revenue; _ads_x / _ads_step — a Google Ads users' day far off Google Ads' own count is weighted to it; each a raise
leaves the cells as GA4 gave them and prints its health line; through app_step the rows of a build with such days equal
those of the build whose GA4 answered whole, for every user and for the Google Ads users. SYNTHETIC values only."""
import copy
import gzip
import json
import os
from datetime import date, timedelta

import pytest

from admob_iq import roi_build as rb
from admob_iq.engine import value as val
from admob_iq.fetch import ga4_cohort_paid as cop
from admob_iq.fetch import ga4_cube_paid as cp
from tests.test_roi_build import CHS, CTODAY, _cc_cube, _cc_world, _P, _pack_rows, _stub_app
from tests.test_roi_paid import KEY, _co_store

INST = {"AA": 40, "BB": 6, "CC": 4, "--": 2}             # (even: half of a day is a whole number)
RATE = {"AA": 100000, "BB": 40000, "CC": 20000, "--": 10000}
DAY = date(2026, 9, 20)
ONE = timedelta(days=1)


def _iso(d):
    return d.isoformat()


def _cv(root, **kw):
    """The made-up cube read as the build reads it → the pass's country cells."""
    _cc_cube(root, **dict({"inst": INST, "rate": RATE}, **kw))
    P = _P(CHS, CTODAY - 6 * ONE)
    cv = rb._Cty(CHS)
    rb._late(str(root), "a~1", "222", P, visit=cv.visit)
    assert not cv.failed
    return cv


def _co(cut=None):
    """The app-level read of the same users; cut: {D: ×} — an activity day it came back short on."""
    x, X = {}, CHS
    while X <= CTODAY:
        n = min(30, (CTODAY - X).days) + 1
        x[_iso(X)] = {"r": [int(sum(RATE.values()) * (cut or {}).get(X + L * ONE, 1)) for L in range(n)],
                      "u": [sum(INST.values()) if X not in (cut or {}) else 1] + [0] * (n - 1)}
        X += ONE
    return {"read_today": _iso(CTODAY), "recent_at": _iso(CTODAY) + "T06:00:00Z", "stream_id": "222", "x": x}


def _state(cv, co):
    pad = lambda xs: {cc: {X: list(a) + [0] * (31 - len(a)) for X, a in by.items()} for cc, by in xs.items()}   # noqa: E731
    return {"E": pad(cv.E), "N": copy.deepcopy(cv.N), "C": {cc: {X: list(a) for X, a in by.items()} for cc, by in
                                                            cv.C.items()}, "G": copy.deepcopy(cv.G),
            "x": {X: {f: list(v[f]) + [0] * (31 - len(v[f])) for f in ("r", "u")} for X, v in co["x"].items()}}


@pytest.fixture(scope="module")
def whole(tmp_path_factory):
    return _state(_cv(tmp_path_factory.mktemp("whole")), _co())


# ── 🧩 _fill ────────────────────────────────────────────────────────────────────────────────────────────────────────

def test_two_reads_that_agree_are_never_touched(tmp_path, whole):
    cv, co = _cv(tmp_path), _co()
    assert rb._fill(cv, co) == {"c": [], "a": [], "left": 0.0} and _state(cv, co) == whole


def test_a_day_the_countries_lost_half_of_is_whole_again(tmp_path, whole):
    """Half of the day went to "(other)": revenue and installs of every country × 2, its month's GA4 total with them."""
    cv, co = _cv(tmp_path, cut={DAY: (0.5, 0.5)}), _co()
    assert cv.E["AA"][_iso(DAY)][0] == 50000 and cv.N["AA"][_iso(DAY)] == 20
    got = rb._fill(cv, co)
    assert got["c"] == [_iso(DAY)] and got["a"] == [] and got["left"] == 0.0
    now = _state(cv, co)
    assert now["E"] == whole["E"] and now["N"] == whole["N"] and now["x"] == whole["x"]


def test_the_months_older_cells_take_what_its_whole_total_leaves(tmp_path, whole):
    """A short day's cells past day 30 have no day of their own: the month's × (the month's whole total, ledger "t" with
    its "(other)", − the ages 0 … 30) ÷ what its older cells hold."""
    old = sum(sum(v[1::2]) for by in whole["C"].values() for X, v in by.items())
    cut = {DAY: (0.5, 0.5)}
    d31 = (DAY - CHS).days - 30                             # the install days past day 30 on that date
    lost = sum(RATE.values()) // 2 * ((DAY - CHS).days + 1)  # what GA4 left under "(other)" that day, every age
    cv, co = _cv(tmp_path, cut=cut, loss={DAY: lost}), _co()
    was = _state(cv, co)
    assert sum(sum(v[1::2]) for by in was["C"].values() for X, v in by.items()) == old - d31 * sum(RATE.values()) // 2
    rb._fill(cv, co)
    now = _state(cv, co)
    assert sum(sum(v[1::2]) for by in now["C"].values() for X, v in by.items()) == pytest.approx(old, rel=1e-6)
    assert {cc: g["2026-09"] for cc, g in now["G"].items()} == \
        pytest.approx({cc: g["2026-09"] for cc, g in whole["G"].items()}, rel=1e-6)
    assert now["G"]["AA"]["2026-08"] == whole["G"]["AA"]["2026-08"]      # (another month: not a cent)


def test_what_the_fill_placed_is_no_longer_without_a_country(tmp_path):
    """The month's measured "(other)" (cv.loss) is less by exactly what the countries took of it: all of the short day's;
    of a day under FILL_SHORT only its installs past day 30 (the month's older cells) — its ages 0 … 30 stay without one."""
    ages = lambda D: (D - CHS).days + 1                                  # noqa: E731
    few, t = DAY + ONE, sum(RATE.values())
    cv = _cv(tmp_path, cut={DAY: (0.5, 0.5), few: (0.96, 1)}, loss={DAY: t // 2 * ages(DAY), few: int(t * 0.04) * ages(few)})
    assert cv.loss == {"2026-09": t // 2 * ages(DAY) + int(t * 0.04) * ages(few)}
    rb._fill(cv, _co())
    assert cv.loss["2026-09"] == pytest.approx(int(t * 0.04) * 31, rel=1e-3)


def test_only_install_days_the_app_level_read_holds_are_compared_and_filled(tmp_path, whole):
    """The app-level read began after the cube's first install days (those take the cube's ages 0 … 30 elsewhere): two reads
    that agree on the rest are no short day, and a short one never makes a row it did not have."""
    cv, co = _cv(tmp_path), _co()
    late = [X for X in co["x"] if X < _iso(CHS + 20 * ONE)]
    for X in late:
        del co["x"][X]
    assert rb._fill(cv, co) == {"c": [], "a": [], "left": 0.0} and not set(late) & set(co["x"])
    D = CHS + 35 * ONE
    for i in range(16):                                                  # … D short on the install days it holds
        co["x"][_iso(D - i * ONE)]["r"][i] = 1
    assert rb._fill(cv, co)["a"] == [_iso(D)] and not set(late) & set(co["x"])
    assert all(co["x"][_iso(D - i * ONE)]["r"][i] == sum(RATE.values()) for i in range(16))


def test_a_filled_app_level_day_takes_its_users_of_every_age(tmp_path):
    cv, co = _cv(tmp_path), _co({DAY: 0.01})
    cv.uon, cv.U = True, {cc: {_iso(DAY - L * ONE): [7] * 31 for L in range(31)} for cc in ("AA", "BB")}
    rb._fill(cv, co)
    assert [co["x"][_iso(DAY - L * ONE)]["u"][L] for L in range(31)] == [sum(INST.values())] + [14] * 30


def test_the_small_shortage_of_other_days_is_never_put_on_the_older_cells(tmp_path, whole):
    """Eight days beside the short one are 4 % short — under FILL_SHORT, left as read: the month's older cells still take
    only their own (the month's whole total less the app-level read's ages 0 … 30), never those days' 4 %; a month whose
    app-level read is the lower one by as little: as if the two agreed."""
    old = sum(sum(v[1::2]) for by in whole["C"].values() for X, v in by.items())
    few = [DAY + i * ONE for i in range(1, 9)]
    ages = lambda D: (D - CHS).days + 1                                  # noqa: E731
    cv = _cv(tmp_path, cut={DAY: (0.5, 0.5), **{D: (0.96, 1) for D in few}},
             loss={DAY: sum(RATE.values()) // 2 * ages(DAY), **{D: int(sum(RATE.values()) * 0.04) * ages(D) for D in few}})
    assert rb._fill(cv, _co())["c"] == [_iso(DAY)]
    now = _state(cv, _co())
    assert now["E"]["AA"][_iso(few[0])][0] == 96000
    assert sum(sum(v[1::2]) for by in now["C"].values() for X, v in by.items()) == pytest.approx(old, rel=1e-6)
    cv = _cv(tmp_path / "b", cut={DAY: (0.5, 0.5)}, loss={DAY: sum(RATE.values()) // 2 * ages(DAY)})
    rb._fill(cv, _co({D: 0.96 for D in few}))
    assert sum(sum(v[1::2]) for by in cv.C.values() for X, v in by.items()) == pytest.approx(old, rel=1e-6)


def test_a_day_the_app_level_read_came_back_near_empty_is_the_countries_sum(tmp_path, whole):
    cv, co = _cv(tmp_path), _co({DAY: 0.01})
    assert rb._fill(cv, co) == {"c": [], "a": [_iso(DAY)], "left": 0.0} and _state(cv, co) == whole


@pytest.mark.parametrize("k,side", [(1.05, None), (1.06, "c"), (0.9, None), (0.89, "a")])
def test_the_thresholds_of_a_short_read(tmp_path, k, side):
    """The app-level read ÷ the countries' sum that day: over FILL_SHORT the countries are short, under FILL_APP it is."""
    cv, co = _cv(tmp_path), _co({DAY: k})
    got = rb._fill(cv, co)
    assert (got["c"], got["a"]) == ([_iso(DAY)] if side == "c" else [], [_iso(DAY)] if side == "a" else [])


def test_a_small_day_and_a_day_read_too_early_are_never_judged(tmp_path, monkeypatch, whole):
    early = CTODAY - ONE                                     # read the day after: GA4 was still counting
    cv, co = _cv(tmp_path), _co({DAY: 0.1, early: 0.1})
    assert _iso(early) not in cv.old
    was = _state(cv, co)
    monkeypatch.setattr(rb, "FILL_MIN", 31 * sum(RATE.values()) + 1)
    assert rb._fill(cv, co)["a"] == [] and _state(cv, co) == was         # (under FILL_MIN)
    co2 = _co({DAY: 1.5})                                                # … the countries' short as well
    monkeypatch.setattr(rb, "FILL_MIN", 1.5 * 31 * sum(RATE.values()) + 1)
    assert rb._fill(cv, co2)["c"] == []
    monkeypatch.setattr(rb, "FILL_MIN", 31 * sum(RATE.values()))
    assert rb._fill(cv, co)["a"] == [_iso(DAY)] and rb._fill(cv, co2)["c"] == [_iso(DAY)]       # (never `early`)


def test_a_country_crumb_is_no_countrys_share(tmp_path):
    """A cell whose app-level read is > FILL_WMAX × what its countries name stays as it is; its part is "left"."""
    cv, co = _cv(tmp_path), _co()
    for cc in cv.E:                                          # ages 0 and 1: a crumb a country (4 micros of 170,000)
        cv.E[cc][_iso(DAY)][0] = cv.E[cc][_iso(DAY - ONE)][1] = 1
    got = rb._fill(cv, co)
    assert got["c"] == [_iso(DAY)] and got["left"] == pytest.approx(2 / 31) and cv.E["AA"][_iso(DAY)][0] == 1


def test_a_fill_that_raises_leaves_every_cell_and_says_so(tmp_path, capsys):
    cv, co = _cv(tmp_path, cut={DAY: (0.5, 0.5)}), _co()
    co["x"][_iso(DAY - ONE)]["r"][1] = "bad"
    was = {cc: {X: list(a) for X, a in by.items()} for cc, by in cv.E.items()}
    acc = rb.start(cube=True)
    assert rb._fill_step(acc, cv, co, tag=" paid") is None and acc.fln["apps"] == 0
    assert {cc: {X: list(a) for X, a in by.items()} for cc, by in cv.E.items()} == was
    assert capsys.readouterr().err == "roi fill paid skipped: ValueError\n"
    f = rb._fill_step(acc, cv, co, lost={DAY - 10 * ONE: 1.0}, M=M1)                     # (a lost day: its own step)
    assert f == {"l": [[_iso(DAY - 10 * ONE)] * 2]} and capsys.readouterr().err == "roi fill skipped: ValueError\n"


def test_a_lost_day_that_raises_leaves_every_cell_and_the_fills_own_note(tmp_path, capsys):
    """Two lost days, the second without AdMob's: not a cell of the first changed (all worked out first); the short day
    _fill made whole stays filled and named."""
    cv, co = _cv(tmp_path, cut={DAY: (0.5, 0.5)}), _co()
    two = [DAY - 10 * ONE, DAY - 9 * ONE]
    _lose(cv, co, two)
    was = cv.E["AA"][_iso(two[0])][0]
    acc = rb.start(cube=True)
    f = rb._fill_step(acc, cv, co, lost=dict.fromkeys(two, 1.0), M={D: v for D, v in M1.items() if D != two[1]})
    assert f == {"c": [[_iso(DAY)] * 2]} and cv.E["AA"][_iso(DAY)][0] == RATE["AA"]
    assert cv.E["AA"][_iso(two[0])][0] == was < RATE["AA"] and capsys.readouterr().err == "roi lost days skipped: KeyError\n"


# ── 🕳 _lost / _fill_lost ───────────────────────────────────────────────────────────────────────────────────────────

def _sc(n=40, g=100.0, m=120.0, **by):
    """GA4's whole day and AdMob's (USD) of n days; by: d<index> = (GA4, AdMob)."""
    days = [CHS + i * ONE for i in range(n)]
    G, M = dict.fromkeys(days, g), dict.fromkeys(days, m)
    for k, (a, b) in by.items():
        G[days[int(k[1:])]], M[days[int(k[1:])]] = a, b
    return {"G": G, "M": M}


def _lost(sc, low=None):
    return rb._lost(sc, low or (lambda D: sc["M"][D]))        # (AdMob and GA4 in one time zone: its day is AdMob's own)


def test_a_lost_day_is_ga4s_alone():
    D = CHS + 20 * ONE
    assert _lost(_sc()) == {}
    assert _lost(_sc(d20=(5.0, 120.0))) == {D: pytest.approx(100.0)}       # what GA4 usually counts of AdMob's day
    assert _lost(_sc(d20=(5.0, 60.0))) == {D: pytest.approx(50.0)}         # (of a smaller day: its own)
    assert _lost(_sc(d20=(5.0, 6.0))) == {}                               # both down: a stop or an outage, true
    assert _lost({"kf": None}) == {} and _lost({"G": {D: 1.0}, "M": {}}) == {}        # (no ledger: nothing said)


def test_the_thresholds_of_a_lost_day():
    D = CHS + 20 * ONE
    assert _lost(_sc(d20=(34.9, 120.0))) and not _lost(_sc(d20=(35.0, 120.0)))         # under 0.35 × usual
    assert _lost(_sc(g=5.0, m=6.0, d20=(0.0, 6.0))) == {D: pytest.approx(5.0)}            # a day worth ≥ $5
    assert not _lost(_sc(g=4.9, m=6.0, d20=(0.0, 6.0)))
    assert _lost(_sc(8, d0=(5.0, 120.0))) and not _lost(_sc(7, d0=(5.0, 120.0)))       # ≥ 7 days beside it
    noisy = {"d%d" % i: (100.0 if i % 2 else 45.0, 120.0) for i in range(40) if i != 20}     # a share that moves by
    assert not _lost(_sc(d20=(20.0, 120.0), **noisy))                                    # half from day to day


def test_several_lost_days_in_a_row_are_never_their_own_usual():
    by = {"d%d" % i: (4.0, 120.0) for i in range(18, 24)}
    assert set(_lost(_sc(**by))) == {CHS + i * ONE for i in range(18, 24)}


def test_the_day_before_a_campaign_starts_is_never_lost():
    """AdMob's days in another time zone than GA4's: GA4's day takes 5.5 hours of AdMob's next one, 20 × as big — several
    times what was paid, yet GA4 counted all of it. Held against AdMob's own days it is no loss; a real one still is."""
    own, D = {}, CHS + 20 * ONE
    for i in range(41):
        own[_iso(CHS + i * ONE)] = [(10 if i <= 20 else 200) * 1_000_000, 1]
    ida = {"days": {X: {"rev": v[0]} for X, v in own.items()}}
    rev = {"tz": "Asia/Kolkata", "all_days": own, "till": _iso(CHS + 40 * ONE)}
    sc, low = val.scale(ida, rev, "Etc/GMT", CHS, CHS + 39 * ONE), rb._own_low(rev, "Etc/GMT")
    assert sc["M"][D] == pytest.approx(10 * 18.5 / 24 + 200 * 5.5 / 24) and low(D) == 10 and low(D + ONE) == 200
    assert list(_lost(sc)) == [D] and _lost(sc, low) == {}
    sc["G"][D + 9 * ONE] = 10.0
    assert list(_lost(sc, low)) == [D + 9 * ONE]
    sc["G"][D] = 0.35 * 10 - 0.01                             # … and that day itself, when GA4 kept < 0.35 of the least paid
    assert list(_lost(sc, low)) == [D, D + 9 * ONE]


def test_admobs_own_days_under_a_ga4_day():
    rev = {"tz": "Asia/Kolkata", "all_days": {"2026-09-20": [8_000_000, 1], "2026-09-21": [2_000_000, 1], "2026-09-22": None}}
    low = rb._own_low(rev, "Etc/GMT", 0.25)
    assert low(DAY) == 1.5 and low(DAY + ONE) == 0 and low(DAY - 9 * ONE) == 0     # (the deduction as value.scale's; no row: $0)
    assert rb._own_low(rev, "Asia/Kolkata")(DAY) == 8 and rb._own_low({"days": {"2026-09-20": [3e6, 1]}}, "UTC")(DAY) == 3
    assert rb._own_low(None, "UTC")(DAY) == 0


def _lose(cv, co, days, k=0.05, keep=()):
    """Both reads of these days (one month's) × k (their users whole), but the countries in `keep`; the month's cells past
    day 30 without these days' part."""
    for D in days:
        for L in range(31):
            X = _iso(D - L * ONE)
            for cc, by in cv.E.items():
                if X in by and L < len(by[X]) and cc not in keep:
                    v = int(by[X][L] * k)
                    cv._g(cc, _iso(D)[:7], v - by[X][L])
                    by[X][L] = v
            if X in co["x"]:
                co["x"][X]["r"][L] = sum(by[X][L] for by in cv.E.values() if X in by and L < len(by[X]))
    rb._older(cv, {_iso(days[0])[:7]: 1 - len(days) * (1 - k) / 30})


def _is(cv, co, whole):
    """As the whole reads: the ages 0 … 30, users and the app level to the cent; past day 30 and the months' totals but
    for rounding."""
    now = _state(cv, co)
    assert all(now[k] == whole[k] for k in ("E", "N", "x"))
    for cc in whole["G"]:
        assert now["G"][cc] == pytest.approx(whole["G"][cc], rel=1e-4)
        for X, a in whole["C"].get(cc, {}).items():
            assert now["C"][cc][X][::2] == a[::2] and now["C"][cc][X][1::2] == pytest.approx(a[1::2], rel=2e-3), (cc, X)


M1 = {CHS + i * ONE: 100.0 for i in range((CTODAY - CHS).days + 1)}


def test_a_lost_day_takes_admobs_revenue_as_the_days_beside_it_earned(tmp_path, whole):
    """AdMob as ever, every install day alike: the day back to the cent — each country, the app level; the month's cells
    past day 30 (no day of their own) and its total with it."""
    cv, co = _cv(tmp_path), _co()
    _lose(cv, co, [DAY])
    assert co["x"][_iso(DAY)]["r"][0] == 0.05 * sum(RATE.values())
    assert rb._fill_lost(cv, co, {DAY: 1.0}, M1) == [DAY]
    _is(cv, co, whole)


def test_a_lost_day_is_as_big_as_admobs_and_shared_by_its_own_users(tmp_path, whole):
    """AdMob paid twice as much that day: every cell × 2; a country with twice the users of an install day takes twice
    of it — of the same day's total."""
    cv, co = _cv(tmp_path), _co()
    _lose(cv, co, [DAY])
    rb._fill_lost(cv, co, {DAY: 1.0}, {**M1, DAY: 200.0})
    assert all(cv.E[cc][_iso(DAY - L * ONE)][L] == 2 * RATE[cc] for cc in RATE for L in range(31))
    assert co["x"][_iso(DAY)]["r"][0] == 2 * sum(RATE.values())
    cv, co = _cv(tmp_path / "n"), _co()
    _lose(cv, co, [DAY])
    cv.N["AA"][_iso(DAY)] = 80
    rb._fill_lost(cv, co, {DAY: 1.0}, M1)
    assert cv.E["AA"][_iso(DAY)][0] == pytest.approx(2 * cv.E["AA"][_iso(DAY - 2 * ONE)][2], abs=2)
    assert sum(cv.E[cc][_iso(DAY - L * ONE)][L] for cc in RATE for L in range(31)) == \
        pytest.approx(31 * sum(RATE.values()), rel=1e-5)
    assert sum(a[0] for a in (cv.E[cc][_iso(DAY)] for cc in RATE)) == co["x"][_iso(DAY)]["r"][0]


def test_a_country_ga4_kept_stays_as_read_and_the_rest_fill_up_to_admobs(tmp_path, whole):
    cv, co = _cv(tmp_path), _co()
    _lose(cv, co, [DAY], keep=("CC",))
    rb._fill_lost(cv, co, {DAY: 1.0}, {**M1, DAY: 200.0})
    assert all(cv.E["CC"][_iso(DAY - L * ONE)][L] == RATE["CC"] for L in range(31))
    tot = sum(cv.E[cc][_iso(DAY - L * ONE)][L] for cc in RATE for L in range(31))
    assert tot == pytest.approx(2 * 31 * sum(RATE.values()), rel=1e-5)


def test_a_lost_day_beside_another_takes_the_next_day_that_is_whole(tmp_path, whole):
    cv, co = _cv(tmp_path), _co()
    days = [DAY + i * ONE for i in range(3)]
    _lose(cv, co, days)
    assert rb._fill_lost(cv, co, dict.fromkeys(days, 1.0), M1) == days
    _is(cv, co, whole)


def test_a_lost_day_with_no_whole_day_beside_it_is_not_filled(tmp_path):
    cv, co = _cv(tmp_path), _co()
    days = [DAY + i * ONE for i in range(-rb.LOST_DAYS, rb.LOST_DAYS + 1)]
    _lose(cv, co, days)
    was = _state(cv, co)
    assert rb._fill_lost(cv, co, {DAY: 1.0, **dict.fromkeys(days, 1.0)}, {DAY: 100.0}) == [] and _state(cv, co) == was


# ── 🧮 _ads_x / _ads_step ───────────────────────────────────────────────────────────────────────────────────────────

LIM = CHS + 50 * ONE


def _ser(d=400.0, r=1.0, **by):
    """61 install days: Google Ads' installs and GA4's users (r of them); by: d<index> = GA4's users."""
    days = [CHS + i * ONE for i in range(61)]
    n, dl = dict.fromkeys(days, int(d * r)), dict.fromkeys(days, d)
    n.update({days[int(k[1:])]: v for k, v in by.items()})
    return n, dl


def _hit(n, dl, **kw):
    return {(X - CHS).days: tuple(round(v, 4) for v in t) for X, t in rb._ads_x(n, dl, LIM, **kw).items()}


def test_a_day_off_google_ads_count_is_weighted_to_the_usual_ratio():
    assert _hit(*_ser()) == {}
    assert _hit(*_ser(r=0.9, d20=270)) == {20: (round(360 / 270, 4), 0.675, 0.9)}     # its users × 1.333: 360 of 400
    assert _hit(*_ser(d20=600)) == {20: (0.6667, 1.5, 1.0)}                           # (too many: down)


def test_the_thresholds_of_a_day_off_google_ads_count():
    assert _hit(*_ser(d20=340)) and not _hit(*_ser(d20=341))                 # ≥ ADS_OFF (0.15) off
    assert _hit(*_ser(d=100.0, d20=79)) and not _hit(*_ser(d=100.0, d20=81))  # … and ≥ 2 × the chance of 100 installs
    noisy = {"d%d" % i: 400 + (100 if i % 2 else -100) for i in range(61) if i != 20}
    assert not _hit(*_ser(d20=250, **noisy))                                 # (a ratio that moves this much by itself)
    for k, hit in ((23, False), (28, True)):                                 # 16 installs (< ADS_N): ≥ 3 × (28 ÷ 16: × 1.75,
        n, dl = _ser(d20=k)                                                  # 3.0 σ; 23 ÷ 16: 1.75 σ …
        dl[CHS + 20 * ONE] = 16.0
        assert (20 in _hit(n, dl)) is hit
    n, dl = _ser(d20=26)
    dl[CHS + 20 * ONE] = 16.0
    assert _hit(n, dl) == {} and set(_hit(n, dl, sampled=lambda X: X == CHS + 20 * ONE)) == {20}     # … 2.5 σ: not, but a
    #                                                                          day GA4 sampled always)
    few = {CHS + i * ONE: 400.0 for i in range(rb.ADS_DAYS)}                 # ADS_DAYS days: 9 beside any, nothing usual
    assert rb._ads_x({X: 200 if X == CHS else 400 for X in few}, few, LIM) == {}
    few[CHS + rb.ADS_DAYS * ONE] = 400.0                                     # … one more: a usual
    assert set(rb._ads_x({X: 200 if X == CHS else 400 for X in few}, few, LIM)) == {CHS}


def test_a_sampled_day_is_always_weighted_any_other_never_on_the_newest_day():
    n, dl = _ser(d20=396, d50=200, d51=200)
    assert _hit(n, dl) == {}                                                 # LIM: Google Ads' own count still filling in
    S = {CHS + i * ONE for i in (20, 50, 51)}
    assert set(_hit(n, dl, sampled=lambda X: X in S)) == {20, 50}            # sampled: LIM too; past it never


OLD = date(2026, 8, 20)                                       # (its users lived past day 30: older cells too)


def _paid_cells(tmp_path):
    """The pass's parts with one unsampled day OLD whose GA4 counted half of AA's users."""
    cv, co = _cv(tmp_path), _co()
    cost = {"AA": {X: (1.0, 40.0) for X in M1}, "BB": {X: (1.0, 6.0) for X in M1}, "--": {X: (1.0, 2.0) for X in M1},
            "XX": {X: (1.0, None) for X in M1}}
    cv.N["AA"][_iso(OLD)] = 20
    cv.E["AA"][_iso(OLD)] = rb.array("q", [50000] * len(cv.E["AA"][_iso(OLD)]))
    a = cv.C["AA"][_iso(OLD)]
    assert len(a) > 1
    for i in range(1, len(a), 2):
        a[i] //= 2
    co["x"][_iso(OLD)]["u"][0] = 32
    late = {"q": lambda a, b: 0, "B": {_iso(OLD): {60: 8.0}, _iso(OLD - ONE): {60: 8.0}}}
    return cv, co, cost, late, {"installs": {_iso(X): 52 for X in M1}}


def test_the_paid_pass_weights_a_countrys_day_and_the_apps(tmp_path, whole):
    cv, co, cost, late, spend = _paid_cells(tmp_path)
    acc = rb.start(cube=True)
    note = rb._ads_step(acc, cv, co, late, cost, spend)
    k = _iso(OLD)
    assert note == {"AA": {k: [0.5, 1.0, 2.0, 0, 20]}, "*": {k: [pytest.approx(32 / 52, abs=1e-3), 1.0, 1.625, 0, 32]}}
    now = _state(cv, co)
    assert all(now[f] == whole[f] for f in ("N", "E", "C"))                  # users, ages 0 … 30 and the older cells × 2
    assert co["x"][k]["u"][0] == 52 and co["x"][k]["r"][0] == round(sum(RATE.values()) * 1.625)
    assert late["B"] == {k: {60: 13.0}, _iso(OLD - ONE): {60: 8.0}}          # (its 30-day columns with it)
    assert acc.adn == {"apps": 1, "c": 1, "a": 1}


def test_a_count_step_that_raises_leaves_every_cell_and_says_so(tmp_path, capsys):
    cv, co, cost, late, spend = _paid_cells(tmp_path)
    was, acc = _state(cv, co), rb.start(cube=True)
    cost["CC"] = {OLD: None}
    assert rb._ads_step(acc, cv, co, late, cost, {"installs": {}}) is None
    assert _state(cv, co) == was and acc.adn["apps"] == 0 and capsys.readouterr().err.startswith("roi ads count skipped: ")


# ── through the build: both passes ──────────────────────────────────────────────────────────────────────────────────

SHORT, EMPTY = date(2026, 9, 8), date(2026, 9, 28)           # the countries' read short / the app-level one near empty
PAID = {"AA": 10, "BB": 2, "CC": 2, "--": 2}
PRT = {"AA": 25000, "BB": 1000, "CC": 5000, "--": 2000}


def _build(tmp_path, monkeypatch, name, low=None, short=False):
    """app_step + finish; AdMob pays 1.2 × what GA4 counts on a whole day; low {D: ×}: every read of GA4 kept that part of
    the date's revenue (its users whole)."""
    low = low or {}
    monkeypatch.setattr(val, "K_MIN_USD", 1.0)                # (a few cents a day: each country's month on its own AdMob)
    cut = {D: (k, 1) for D, k in low.items()}
    half = {"cut": {SHORT: (0.5, 0.5)}, "loss": {SHORT: sum(RATE.values()) // 2 * ((SHORT - CHS).days + 1)}}
    km = {"AA": {"2026-08": 1.5, "2026-09": 1.0, "2026-10": 1.0}, "CC": dict.fromkeys(("2026-08", "2026-09", "2026-10"), 1.5)}
    data, P, pre, spend, acc0 = _cc_world(tmp_path / name, km, inst=INST, rate=RATE, **(half if short else {"cut": cut}))
    _cc_cube(data, cube_mod=cp.MOD, inst=PAID, rate=PRT, cut=cut)
    _co_store(data)
    sp = cop.MOD.store_path(str(data), "a~1")
    st = json.load(gzip.open(sp, "rt"))
    for X, v in st["x"].items():                              # the paid app-level read: the paid cube's own users
        v["r"] = [int(sum(PRT.values()) * low.get(date.fromisoformat(X) + L * ONE, 1)) if r else 0 for L, r in enumerate(v["r"])]
        v["u"][0] = sum(PAID.values())
    with gzip.open(sp, "wt") as f:
        json.dump(st, f)
    young = lambda D: sum(RATE.values()) * min(30, (D - CHS).days + 1)       # noqa: E731  (ages 0 … 29 of the date)
    co = _co({**low, **({EMPTY: 0.01} if short else {})})
    for D in low:
        co["x"][_iso(D)]["u"][0] = sum(INST.values())
    days, adm, D = {}, {}, CHS
    while D <= CTODAY:
        t = sum(RATE.values()) * ((D - CHS).days + 1)
        k = low.get(D, 1)
        days[_iso(D)] = {"rev": int(t * k), "rb": [int(young(D) * k), 0, 0], "st": "ok"}
        adm[_iso(D)] = [int(t * 1.2), 1]
        D += ONE
    ida, rev = {"days": days}, {"tz": "UTC", "all_days": adm, "till": _iso(CTODAY)}
    P["sc"] = val.scale(ida, rev, "UTC", CHS, P["S"])
    _stub_app(monkeypatch, P, co, spend)
    from admob_iq import value_build
    monkeypatch.setattr(value_build, "load_iday", lambda d, aid: ida)
    out = tmp_path / name / "out"
    out.mkdir()
    acc = rb.start(cube=True, cmon=acc0.cmon, cubep=True, cohortp=True)
    rb.app_step(acc, {"history_start": _iso(CHS), "stream_id": "222"}, {"app_id": "a~1", "app_name": "Alpha"}, KEY, rev,
                pre, {}, str(out), str(data), ids=["a~1"])
    assert not acc.fails
    rb.finish(acc, {}, str(out))
    rd = lambda p: json.load(gzip.open(p, "rt"))                              # noqa: E731
    body, paid = rd(out / ("roi_%s.json.gz" % KEY)), rd(os.path.join(rb.PAID_DIR, "roi_%s_p.json.gz" % KEY))
    return {"body": body, "paid": paid, "cty": _pack_rows(out, body["cd"]), "line": rb.pop_line(),
            "pcty": {cc: rows for n, _ in paid["packs"] for cc, rows in rd(os.path.join(rb.PAID_DIR, n))["c"].items()}}


def _cells(rows):
    """{install day: [n, its D0 … D30, its 30-day columns]}."""
    return {r[0]: [r[1], r[4], [v for v in (r[14] if len(r) > 14 else None) or [] if v is not None]] for r in rows if len(r) > 4}


def _same(a, b, rel=1e-4):
    assert set(a) == set(b)
    for X in a:
        assert a[X][0] == b[X][0] and a[X][1] == pytest.approx(b[X][1], rel=rel, abs=2e-4), X
        assert a[X][2] == pytest.approx(b[X][2], rel=0.02), X     # (past day 30 a month's days share its mean: …
    assert sum(sum(v[2]) for v in a.values()) == pytest.approx(sum(sum(v[2]) for v in b.values()), rel=0.008)   # … right in sum)


@pytest.fixture(scope="module")
def truth(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        return _build(tmp_path_factory.mktemp("truth"), mp, "t")


def test_a_build_whose_ga4_answered_whole_has_none_of_it(truth):
    assert "fill" not in truth["body"]["cd"] and not {"fill", "adw", "lost"} & set(truth["paid"])
    assert "lost" not in truth["body"] and "short days" not in truth["line"] and "Google Ads' count" not in truth["line"]


def test_a_build_with_a_lost_day_has_the_rows_of_one_whose_ga4_answered_whole(tmp_path, monkeypatch, truth, capsys):
    """DAY lost in all four reads (users whole): every row's D0 … D30 of both passes, app and countries, as if GA4 had
    counted it — its week's k too —; the install days with it in their first week "≈"; the files name the day."""
    r = _build(tmp_path, monkeypatch, "lost", low={DAY: 0.05})
    run = [[_iso(DAY), _iso(DAY)]]
    assert r["body"]["cd"]["fill"] == {"l": run} == r["paid"]["fill"]
    assert "lost" not in r["body"] and "lost" not in r["paid"] and ", lost days 2 (not filled 0)," in r["line"]
    _same(_cells(r["body"]["rows"]), _cells(truth["body"]["rows"]))
    _same(_cells(r["paid"]["rows"]), _cells(truth["paid"]["rows"]))
    for a, b in ((r["cty"], truth["cty"]), (r["pcty"], truth["pcty"])):
        for cc in ("AA", "BB", "CC"):
            _same(_cells(a[cc]), _cells(b[cc]), 4e-3)             # (past day 30 the month's days count alike — here
            #                                                       they grow; without that part: 1.4 % off)
    a, b = r["body"]["cd"]["ng"], truth["body"]["cd"]["ng"]          # (All − the countries, a month: the day in both)
    assert a["all"] == pytest.approx(b["all"], rel=1e-3) and \
        {M: v[0] for M, v in a["m"].items()} == pytest.approx({M: v[0] for M, v in b["m"].items()}, abs=1e-3 * b["all"])
    q = {x[0]: x[12] & 1 for x in r["body"]["rows"]}
    assert all(q[_iso(DAY - i * ONE)] for i in range(7)) and not q[_iso(DAY - 7 * ONE)] and not q[_iso(DAY + ONE)]
    assert capsys.readouterr().err == ""


def test_a_lost_day_nothing_fills_is_named_in_both_files(tmp_path, monkeypatch):
    monkeypatch.setattr(rb, "FILL_ON", False)
    r = _build(tmp_path, monkeypatch, "off", low={DAY: 0.05})
    assert r["body"]["lost"] == r["paid"]["lost"] == [_iso(DAY)] and "fill" not in r["body"]["cd"]
    assert ", short days filled: passes 0, country days 0, app days 0, lost days 0 (not filled 1)," in r["line"]


def test_a_day_ga4_was_still_counting_is_never_called_lost(tmp_path, monkeypatch):
    """The newest days' ledger and cube are read while GA4 still counts them: no verdict there."""
    real, seen = rb._lost, []
    monkeypatch.setattr(rb, "_lost", lambda sc, low: (seen.append((low(DAY), sc["M"][DAY])), {**real(sc, low), CTODAY - ONE: 5.0})[1])
    r = _build(tmp_path, monkeypatch, "new")
    assert seen[0][0] == pytest.approx(seen[0][1]) and seen[0][0] > 0             # (AdMob's own day goes in)
    assert "lost" not in r["body"] and "lost" not in r["paid"] and "fill" not in r["body"]["cd"]


def test_a_build_with_short_days_has_the_rows_of_a_whole_one(tmp_path, monkeypatch, truth):
    """SHORT: GA4 named a country for half of the day only; EMPTY: its app-level read came back near empty."""
    r = _build(tmp_path, monkeypatch, "short", short=True)
    assert r["body"]["cd"]["fill"] == {"c": [[_iso(SHORT)] * 2], "a": [[_iso(EMPTY)] * 2]} and "fill" not in r["paid"]
    assert ", short days filled: passes 1, country days 1, app days 1, lost days 0 (not filled 0), unnamed max 0.0%" in r["line"]
    k, t = r["body"]["cd"]["kc"]["unp"], truth["body"]["cd"]["kc"]["unp"]
    assert k == pytest.approx(t, abs=1e-5) and r["body"]["cd"]["loss"]["usd"] < 0.01     # (its "(other)": in the countries)
    assert [[x[0], x[12] & 64] for x in r["cty"]["AA"] if len(x) > 12] == [[x[0], x[12] & 64] for x in truth["cty"]["AA"] if len(x) > 12]
    _same(_cells(r["body"]["rows"]), _cells(truth["body"]["rows"]))
    assert not any(x[12] & 1 for x in r["body"]["rows"])                     # (D0 … D30: nothing left "≈")
    for cc in ("AA", "BB", "CC"):
        _same(_cells(r["cty"][cc]), _cells(truth["cty"][cc]), 1e-3)


# ── 📐 _shape ───────────────────────────────────────────────────────────────────────────────────────────────────────

WEEK = {date(2026, 9, 14) + i * ONE: 0.65 for i in range(7)}


def test_a_week_ga4_counted_less_of_keeps_every_countrys_rows(tmp_path, monkeypatch, truth):
    """14 – 20 Sep: every read holds 0.65 × what it usually holds of AdMob's day (no lost day, no short read): the app's
    rows follow its week's k, and so do the countries' — every user's and the Google Ads users' — each month still
    AdMob's; by the month's k alone a country's cells of that week were 30 % low."""
    r = _build(tmp_path, monkeypatch, "wk", low=WEEK)
    assert "fill" not in r["body"]["cd"] and "lost" not in r["body"]
    assert ", countries by the week's k: app-months 1" in r["line"] and "week's k" not in truth["line"]
    _same(_cells(r["body"]["rows"]), _cells(truth["body"]["rows"]))
    _same(_cells(r["paid"]["rows"]), _cells(truth["paid"]["rows"]))
    for a, b in ((r["cty"], truth["cty"]), (r["pcty"], truth["pcty"])):
        for cc in ("AA", "BB", "CC"):
            _same(_cells(a[cc]), _cells(b[cc]), 1e-3)
    monkeypatch.setattr(rb, "SHAPE", 9.0)
    off = _cells(_build(tmp_path, monkeypatch, "mo", low=WEEK)["cty"]["CC"])
    t, k = _cells(truth["cty"]["CC"]), "2026-09-14"
    assert off[k][1][0] / t[k][1][0] == pytest.approx(0.7, abs=0.02)         # (0.65 × the month's k, a little higher for it)


def test_only_a_month_the_weekly_k_moved_in_is_shaped(tmp_path, whole):
    """A day's k SHAPE (5 %) off the month's: every country's cells of each day of THAT month × the day's ÷ the month's,
    G with them; under it, and every other month: not a cell."""
    wk = lambda f: {"sc": {"kf": lambda D: (f if D in WEEK else 1.2, "ok", False, 1.2)}}     # noqa: E731
    appk = {"2026-08": 1.2, "2026-09": 1.2, "2026-10": 1.2}
    cv = _cv(tmp_path)
    rb._shape(cv, wk(1.2 * 1.049), appk)
    assert _state(cv, _co()) == whole
    rb._shape(cv, wk(1.2 * 1.05), appk)
    now = _state(cv, _co())
    for cc, by in now["E"].items():
        for X, a in by.items():
            for L, v in enumerate(a):
                w = 1.05 if date.fromisoformat(X) + L * ONE in WEEK else 1
                assert v == pytest.approx(whole["E"][cc][X][L] * w, abs=0.51), (cc, X, L)
    old = {cc: sum(sum(v[1::2]) for v in by.values()) for cc, by in now["C"].items()}
    assert now["C"] == whole["C"] and now["N"] == whole["N"]
    assert all(sum(g.values()) == sum(sum(a) for a in now["E"][cc].values()) + old.get(cc, 0) for cc, g in now["G"].items())
    assert all(now["G"][cc][M] == whole["G"][cc][M] for cc in now["G"] for M in ("2026-08", "2026-10"))
