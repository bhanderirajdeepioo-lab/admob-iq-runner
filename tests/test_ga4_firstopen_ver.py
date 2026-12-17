"""First open by app version (fetch.ga4_firstopen_ver): the requests, the parse, the days asked and their order, the whole-day
rule, the guards of the country store, the token budget, the quota gate, never raises / never prints, the wiring lines.
Synthetic data only (this repo is public)."""
import hashlib
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from admob_iq import stage_clock as sc
from admob_iq.config import settings
from admob_iq.db import write_json_gz_stable
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc
from admob_iq.fetch import ga4_firstopen_ver as gfv
from admob_iq.fetch import ga4_uninstall as gu

STEPS = {"splash": "SplashScreen", "home": "HomeScreen", "language": "LangScreen", "intro": "IntroScreen"}
PLAIN = {"splash": "SplashScreen", "home": "HomeScreen"}
TODAY = date(2026, 10, 20)
NOW = datetime(2026, 10, 20, 6, tzinfo=timezone.utc)
NOW_ISO = "2026-10-20T06:00:00Z"
VERS = {"1.0": (100, 90, 50), "2.0": (60, 50, 30), "3.0": (12, 10, 6), "(not set)": (7, 6, 4)}   # mains: 1.0, 2.0
CCS = {"AA": (30, 25, 12), "BB": (20, 15, 8)}
ROOT = Path(__file__).resolve().parents[1]


def iso(n):
    return (TODAY - timedelta(days=n)).isoformat()


def dt(n):
    return TODAY - timedelta(days=n)


def _table(rows, dim):
    return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": dim}],
                            "metricHeaders": [{"name": "activeUsers"}],
                            "rows": [{"dimensionValues": [{"value": "%d. %s" % (i + 1, s)}, {"value": b}],
                                      "metricValues": [{"value": str(v)}]} for i, s, b, v in rows]}}


def _cls(step):
    return step["filterExpression"]["funnelEventFilter"]["funnelParameterFilterExpression"]["funnelParameterFilter"][
        "stringFilter"]["value"]


class World:
    """What GA4 would answer for every body this fetch builds (versions, extra steps, country groups)."""

    def __init__(self, vers=None, ccs=None, smp=None, empty=(), gone_before=None, step=5):
        self.vers, self.ccs, self.smp, self.empty, self.gone_before, self.step = vers or dict(VERS), \
            dict(CCS if ccs is None else ccs), smp, set(empty), gone_before, step
        self.by_day = {}                                # day → its versions (a collapsed or a bigger day)

    def answer(self, body):
        day = date.fromisoformat(body["dateRanges"][0]["startDate"])
        if day in self.empty or (self.gone_before and day < self.gone_before):
            return {"funnelTable": {"rows": []}}
        vers = self.by_day.get(day, self.vers)
        dim = body["funnelBreakdown"]["breakdownDimension"]["name"]
        steps = body["funnel"]["steps"]
        f1, cls = steps[0]["filterExpression"], _cls(steps[2])
        if "andGroup" in f1:
            assert dim == "countryId"
            ex = f1["andGroup"]["expressions"]
            grp, v = ex[1]["funnelFieldFilter"]["inListFilter"]["values"], ex[2]["funnelFieldFilter"]["stringFilter"]["value"]
            assert len(grp) <= 15 and ex[2]["funnelFieldFilter"]["fieldName"] == "appVersion"
            data = {c: self.ccs[c] for c in grp if c in self.ccs} if v in vers else {}
        else:
            assert dim == "appVersion"
            if cls == STEPS["home"]:
                data = dict(vers)
            else:
                data = {v: (x[0], x[1], x[1] // (2 if cls == "LangScreen" else 3)) for v, x in vers.items()}
        names = [s["name"] for s in steps]              # (the alternating Home funnel: all users end on its first Home)
        val = lambda x, n: x[0] if n == "first_open" else x[1] if n == "splash" else x[2] if n in ("step", "home1") else 0
        rows = [(i, n, fc.RT, sum(val(x, n) for x in data.values())) for i, n in enumerate(names)]
        rows += [(i, n, k, val(x, n)) for k, x in data.items() for i, n in enumerate(names)]
        j = _table(rows, dim)
        kind = "cc" if dim == "countryId" else "home" if cls == STEPS["home"] else "step"
        smp = self.smp.get(kind) if isinstance(self.smp, dict) else (self.smp if dim == "appVersion" else None)
        if smp:
            j["funnelTable"]["metadata"] = {"samplingMetadatas": [{"samplesReadCount": str(int(smp * 100)),
                                                                   "samplingSpaceSize": "100"}]}
        return j


class FakeGa:
    """gf.App's surface for step_app: funnel(body), calls, tok, max_calls (Stop "calls" like the real one); stop_at = the
    call number that raises a quota Stop (the property's floor)."""

    def __init__(self, world=None, max_calls=1000, stop_at=None):
        self.w, self.max_calls, self.stop_at = world or World(), max_calls, stop_at
        self.calls, self.tok, self.bodies = 0, 0, []

    def funnel(self, body, **k):
        if self.calls >= self.max_calls:
            raise gf.Stop("calls")
        self.calls += 1
        if self.stop_at == self.calls:
            raise gf.Stop("quota_low")
        self.tok += self.w.step
        self.bodies.append(body)
        return self.w.answer(body)


def mkcc(first_back, last_back=0, sg=None, ccs=None, t=(300, 250, 120), **kw):
    ccs = ccs or {"AA": [150, 120, 60], "BB": [110, 90, 40], "CC": [20, 15, 8]}
    return {"v": 1, "days": {iso(n): dict({"t": list(t), "c": ccs, "sg": sg or fc.sig(STEPS), "fin": True}, **kw)
                             for n in range(last_back, first_back + 1)}}


def mkmain(first_back, **kw):
    return dict({"steps": STEPS, "days": {iso(n): {"first_open": 300} for n in range(0, first_back + 1)}}, **kw)


def prop(**kw):
    return dict({"quota": None, "stop": None}, **kw)


def run(world=None, store=None, cc=None, main=None, steps=STEPS, now=NOW, today=TODAY, pr=None, ga=None, tally=None,
        after=None):
    ga = ga or FakeGa(world)
    store = {"v": 1} if store is None else store
    res = gfv.step_app(ga, pr if pr is not None else prop(), store, steps, main if main is not None else mkmain(60),
                       cc if cc is not None else mkcc(10), today, now, "UTC", tally, after)
    return res, ga, store


def rec_of(vers, fin=True, sg=None, hv=gf.HOME_V, **kw):
    """A stored day (hv None: read on the old Home method, before HOME_V 2)."""
    r = dict({"h": {k: list(v) for k, v in vers.items()}, "st": {}, "c": {}, "big": [], "n": len(vers), "smp": None,
              "fin": fin, "sg": sg or fc.sig(STEPS), "kg": {}, "at": "2026-10-01T00:00:00Z"}, **kw)
    if hv:
        r["hv"] = hv
    return r


# ── the requests and the parse ─────────────────────────────────────────────────────────────────────────────────────
def test_bodies_breakdown_step_funnels_and_the_group_with_both_filters():
    d = TODAY - timedelta(days=3)
    b = gfv.version_body(STEPS, "home", d)
    assert b == gf.funnel_body("SplashScreen", "HomeScreen", d, d, "appVersion")
    assert b["funnelBreakdown"]["breakdownDimension"]["name"] == "appVersion" and b["funnelBreakdown"]["limit"] == "15"
    x = gfv.version_body(STEPS, "language", d)
    assert _cls(x["funnel"]["steps"][2]) == "LangScreen" and _cls(x["funnel"]["steps"][1]) == "SplashScreen"
    g = gfv.country_group_body(STEPS, d, ["BB", "AA"], "2.0")
    ex = g["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"]
    assert ex[0] == {"funnelEventFilter": {"eventName": "first_open"}}
    assert ex[1]["funnelFieldFilter"] == {"fieldName": "countryId", "inListFilter": {"values": ["AA", "BB"]}}
    assert ex[2] == {"funnelFieldFilter": {"fieldName": "appVersion",
                                           "stringFilter": {"matchType": "EXACT", "value": "2.0"}}}
    assert g["funnelBreakdown"]["breakdownDimension"]["name"] == "countryId"
    assert len(fc.group_body(PLAIN, d, ["AA"])["funnel"]["steps"][0]["filterExpression"][
        "andGroup"]["expressions"]) == 2                # the country fetch's own body is untouched


def test_parse_drops_the_total_row_counts_values_and_takes_the_sampling():
    w = World(smp=0.4)
    h, rt, smp = gfv.split(w.answer(gfv.version_body(STEPS, "home", TODAY)))
    assert fc.RT not in h and set(h) == set(VERS) and h["1.0"] == [100, 90, 50] and h["(not set)"] == [7, 6, 4]
    assert rt == [sum(v[i] for v in VERS.values()) for i in range(3)] and smp == 0.4
    assert gfv.split({"funnelTable": {"rows": []}}) == ({}, [0, 0, 0], None)


# ── one day ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_day_holds_versions_extra_steps_and_countries_of_the_main_versions_only():
    ga, d = FakeGa(World(ccs={"AA": CCS["AA"]}, smp=0.5)), TODAY - timedelta(days=5)
    rec = gfv.read_day(ga, prop(), STEPS, d, ["language", "intro"], ["AA", "BB"], TODAY, "now")
    assert rec["h"] == {k: list(v) for k, v in VERS.items()} and rec["n"] == 4        # "(not set)" is kept, RT is not
    assert rec["st"]["language"]["1.0"] == [90, 45] and rec["st"]["intro"]["2.0"] == [50, 16]
    assert set(rec["c"]) == {"1.0", "2.0"}                      # ≥ 5 % of the valid ones' first opens AND ≥ 20
    assert rec["c"]["1.0"] == {"AA": [30, 25, 12], "BB": [0, 0, 0]}   # a country GA4 left out counts 0
    assert rec["big"] == ["AA", "BB"] and rec["fin"] is True and rec["sg"] == fc.sig(STEPS) and rec["smp"] == 0.5
    assert rec["kg"] == {k: hashlib.sha1(STEPS[k].encode()).hexdigest()[:6] for k in ("language", "intro")}
    assert ga.calls == 1 + 2 + 2 * 1                           # Home, 2 extra steps, 2 main versions × 1 group
    seen = [b["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"][2]["funnelFieldFilter"][
        "stringFilter"]["value"] for b in ga.bodies if "andGroup" in b["funnel"]["steps"][0]["filterExpression"]]
    assert seen == ["1.0", "2.0"]
    assert gfv.read_day(FakeGa(), prop(), STEPS, TODAY - timedelta(days=1), [], [], TODAY, "now")["fin"] is False


def test_countries_go_in_groups_of_at_most_15_per_main_version():
    ga = FakeGa(World(ccs={"C%02d" % i: (3, 2, 1) for i in range(40)}))
    rec = gfv.read_day(ga, prop(), PLAIN, TODAY - timedelta(days=5), [], ["C%02d" % i for i in range(40)], TODAY, "now")
    assert ga.calls == 1 + 2 * 3 and len(rec["c"]["2.0"]) == 40
    groups = [b["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"][1]["funnelFieldFilter"][
        "inListFilter"]["values"] for b in ga.bodies[1:]]
    assert [len(g) for g in groups] == [15, 15, 10] * 2


def test_main_versions_and_big_countries_by_their_thresholds():
    h = {"1.0": [100, 0, 0], "2.0": [40, 0, 0], "3.0": [19, 0, 0], "4.0": [5, 0, 0], "(not set)": [900, 0, 0]}
    assert gfv.main_versions(h) == ["1.0", "2.0"]               # 3.0 has 19 (< 20); "(not set)" is no version name
    assert gfv.main_versions({"1.0": [1000, 0, 0], "1.1": [54, 0, 0], "1.2": [56, 0, 0]}) == ["1.0", "1.2"]   # 5 % of 1,100
    cc = mkcc(60)                                              # 28 days before D: AA mean 150, BB 110, CC 20
    assert gfv.big_countries(cc, TODAY - timedelta(days=3)) == ["AA", "BB"]
    assert gfv.big_countries(mkcc(60, ccs={"AA": [99, 0, 0]}), TODAY) == []                # mean 99 < 100
    assert gfv.big_countries(mkcc(60, ccs={"AA": [100, 0, 0]}), TODAY) == ["AA"]
    d = TODAY - timedelta(days=60 - 13)                        # 13 usable days before it: not enough
    assert gfv.big_countries(mkcc(60), d) == [] and gfv.big_countries(mkcc(60), d + timedelta(days=1)) == ["AA", "BB"]
    assert gfv.big_countries(None, TODAY) == [] and gfv.big_countries({}, TODAY) == []     # no cc store → no country call


def test_no_big_countries_means_no_country_call_and_no_country_store_reads_nothing():
    res, ga, store = run(cc=mkcc(10))                           # 10 days: fewer than 14 usable days before any day
    assert res == "fetched" and all("andGroup" not in b["funnel"]["steps"][0]["filterExpression"] for b in ga.bodies)
    assert all(r["c"] == {} and r["big"] == [] for r in store["days"].values())
    ga = FakeGa()
    assert gfv.step_app(ga, prop(), {"v": 1}, STEPS, mkmain(60), None, TODAY, NOW) == "fresh" and ga.calls == 0


# ── the days asked ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_from_is_the_newest_unbroken_run_with_the_current_screens_signature():
    sg, cc = fc.sig(STEPS), mkcc(40)
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=40)
    del cc["days"][iso(20)]                                    # a day the store has no record of breaks the run
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=19)
    cc = mkcc(40)
    cc["days"][iso(30)]["sg"] = "other"                        # other screens before that
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=29)
    cc["days"][iso(10)] = {"none": True, "at": "x"}            # nobody installed: neither breaks nor starts a run
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=29)
    cc["days"][iso(12)] = {"none": True, "why": "ga4", "n": 2, "fo": {}, "at": "x"}      # gone: breaks
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=11)
    assert gfv.run_from(mkcc(5, sg="other"), sg) is None and gfv.run_from(None, sg) is None and gfv.run_from({}, sg) is None
    only_none = {"days": {iso(1): {"none": True, "at": "x"}}}
    assert gfv.run_from(only_none, sg) is None


def test_step_counts_from_the_day_after_the_last_change_that_changed_it():
    old = dict(STEPS, language="OldLang")
    main = mkmain(40, steps_changed=[{"at": iso(30), "from": dict(STEPS, intro="OldIntro")}, {"at": iso(20), "from": old}])
    assert gfv.step_from(main, STEPS) == {"intro": TODAY - timedelta(days=29), "language": TODAY - timedelta(days=19)}
    assert gfv.step_from({"steps_changed": [{"at": iso(5), "from": STEPS}]}, STEPS) == {}     # a change that changed none
    assert gfv.step_from({}, STEPS) == {} and gfv.step_from(None, STEPS) == {}
    store = {"v": 1}
    for _ in range(30):
        if run(store=store, cc=mkcc(40), main=main)[0] == "fresh":
            break
    days = store["days"]
    assert set(days[iso(35)]["st"]) == set() and set(days[iso(25)]["st"]) == {"intro"}
    assert set(days[iso(15)]["st"]) == {"intro", "language"} and days[iso(10)]["kg"].keys() == {"intro", "language"}
    assert iso(41) not in days                                  # never before `from`


def test_due_order_at_risk_first_yesterday_after_four_hours_finals_short_then_the_rest():
    frm = TODAY - timedelta(days=70)
    s = {"days": {iso(52): rec_of(VERS), iso(8): rec_of(VERS, fin=False), iso(5): rec_of({"1.0": (50, 40, 20)}),
                  iso(60): {"none": True, "why": "ga4", "n": 1, "fin": True, "at": "2026-10-20T00:00:00Z"},
                  iso(61): {"none": True, "why": "ga4", "n": 2, "fin": True, "at": "2026-10-01T00:00:00Z"}}}
    d = gfv.due(s, frm, TODAY, NOW, zero={iso(30)}, ref={iso(5): 300})
    risk = [TODAY - timedelta(days=n) for n in range(70, 49, -1) if n not in (52, 61)]
    assert d[:len(risk)] == risk and d[0] == frm                # 60 (gone once, 6 h ago) is asked again, 61 (confirmed) never
    r = len(risk)
    assert d[r:r + 3] == [TODAY - timedelta(days=1), TODAY - timedelta(days=8), TODAY - timedelta(days=5)]
    rest = [TODAY - timedelta(days=n) for n in range(49, 1, -1) if n not in (8, 5, 30)]
    assert d[r + 3:] == rest and len(d) == len(set(d))
    assert TODAY not in d and dt(71) not in d and dt(30) not in d and dt(61) not in d
    early = datetime(2026, 10, 20, 3, 59, tzinfo=timezone.utc)       # property clock < end of yesterday + 4 h
    assert dt(1) not in gfv.due(s, frm, TODAY, early, zero={iso(30)}, ref={iso(5): 300})
    at4 = gfv.due(s, frm, TODAY, datetime(2026, 10, 20, 4, tzinfo=timezone.utc), (), {iso(5): 300})
    assert at4.index(dt(1)) == len(risk) - 1          # (4 h on: yesterday in; the gone day answered 4 h ago waits)
    s["days"][iso(1)] = rec_of(VERS, fin=False)                 # read once: not again before it is final
    assert dt(1) not in gfv.due(s, frm, TODAY, NOW, (), {})


def test_a_day_the_first_open_store_counts_zero_is_never_asked():
    main = mkmain(60)
    main["days"][iso(7)] = {"first_open": 0}
    store = {"v": 1}
    for _ in range(30):
        if run(store=store, cc=mkcc(10), main=main)[0] == "fresh":
            break
    assert iso(7) not in store["days"] and iso(6) in store["days"] and iso(8) in store["days"]


# ── whole days, the run's end ──────────────────────────────────────────────────────────────────────────────────────
def test_a_day_is_stored_only_whole_a_stop_in_the_middle_keeps_the_days_before_it():
    store, ga = {"v": 1}, FakeGa(stop_at=5)                      # 3 calls a day: day 1 whole, day 2 cut at its 2nd call
    with pytest.raises(gf.Stop):
        run(ga=ga, store=store, cc=mkcc(10))
    assert list(store["days"]) == [iso(1)]                      # yesterday first; the cut day left no trace


def test_the_call_cap_is_the_runs_end_not_a_failure():
    ga, store = FakeGa(max_calls=4), {"v": 1}
    res, ga, store = run(ga=ga, store=store, cc=mkcc(10))
    assert res == "fetched" and list(store["days"]) == [iso(1)] and ga.calls == 4        # the 2nd day was cut: nothing of it
    res, ga, store = run(ga=FakeGa(max_calls=0), cc=mkcc(10))
    assert res == "deferred" and store["days"] == {}


def test_the_token_budget_stops_a_run_after_five_days_and_the_next_run_goes_on():
    store = {"v": 1}
    res, ga, _ = run(World(step=140), store=store, cc=mkcc(60), pr=prop(tpc=140))
    assert res == "fetched" and ga.calls == 15 and ga.tok == 2100    # 3 calls × 140 = 420 a day: a 6th day would pass 2,100
    assert sorted(store["days"]) == [iso(60), iso(59), iso(58), iso(57), iso(56)]   # the oldest first (the days GA4 deletes next)
    res, ga, _ = run(World(step=140), store=store, cc=mkcc(60), pr=prop(tpc=140))
    assert sorted(store["days"]) == [iso(n) for n in range(60, 50, -1)]


def test_the_call_cap_of_20_holds_with_tiny_token_cost():
    res, ga, store = run(World(step=1), cc=mkcc(60))
    assert ga.calls == 18 and len(store["days"]) == 6 and ga.tok == 18     # a 7th day (3 calls) would make 21 > MAX_CALLS


def test_the_first_day_of_a_run_always_starts_and_a_day_too_big_for_a_fresh_run_has_no_countries(monkeypatch):
    tally = {}
    res, ga, store = run(World(step=421), cc=mkcc(40), pr=prop(tpc=421), tally=tally)
    r = store["days"][iso(1)]                                   # 5 calls × 421 > 2,100: no countries, c null, counted
    assert r["c"] is None and r["big"] == ["AA", "BB"] and ga.calls == 3 and len(store["days"]) == 1
    assert tally["no_c"] == 1
    assert (gfv.TOKENS_RUN, gfv.MAX_CALLS) == (2100, 20)
    # a day that fits a fresh run but not what is left: its Home call is made, then the day waits whole for the next run
    monkeypatch.setattr(gfv, "MAX_CALLS", 7)
    w = World(vers={"1.0": (100, 90, 50), "2.0": (60, 50, 30), "0.9": (30, 25, 15)}, step=1)
    store = {"v": 1, "days": {iso(n): rec_of(VERS) for n in range(3, 41)}}
    res, ga, store = run(w, store=store, steps=PLAIN, cc=mkcc(40), pr=prop(tpc=1))
    assert res == "fetched" and iso(1) in store["days"] and iso(2) not in store["days"] and ga.calls == 5
    assert len(store["days"][iso(1)]["c"]) == 3 and store["days"][iso(1)]["c"]["0.9"]["AA"] == [30, 25, 12]


def test_a_young_empty_answer_stores_a_back_off_stub_an_old_one_is_gone_after_two_answers():
    w = World(gone_before=TODAY + timedelta(days=1))           # GA4's funnel has nothing for any day
    res, ga, store = run(w, cc=mkcc(10))
    assert res == "fresh" and ga.calls == 10 and {r["why"] for r in store["days"].values()} == {"young"}   # no zeros
    old = TODAY - timedelta(days=60)
    r1 = gfv.read_day(FakeGa(w), prop(), PLAIN, old, [], [], TODAY, "t1")
    assert r1 == {"none": True, "why": "ga4", "n": 1, "fin": True, "at": "t1"}
    r2 = gfv.read_day(FakeGa(w), prop(), PLAIN, old, [], [], TODAY, "t2", r1)
    assert r2["n"] == gfv.GONE_CONFIRM == 2
    s = {"days": {old.isoformat(): dict(r2, at="2026-10-01T00:00:00Z")}}
    assert old not in gfv.due(s, old, TODAY, NOW)                 # confirmed: never again
    s["days"][old.isoformat()] = dict(r1, at="2026-10-01T00:00:00Z")
    assert gfv.due(s, old, TODAY, NOW)[0] == old                   # once more on a later run
    # a gone day that comes back is read whole
    assert gfv.read_day(FakeGa(), prop(), PLAIN, old, [], [], TODAY, "t3", r1)["h"]["1.0"] == [100, 90, 50]


def test_a_day_not_final_kept_final_under_a_shorter_lag_is_made_not_final_again():
    store, tally = {"days": {iso(1): rec_of(VERS, fin=True), iso(10): rec_of(VERS, fin=True)}}, {}
    run(store=store, cc=mkcc(10), tally=tally, world=World(), ga=FakeGa(max_calls=0))
    assert store["days"][iso(1)]["fin"] is False and store["days"][iso(10)]["fin"] is True and tally["unfin"] == 1


# ── the guards of the country store ────────────────────────────────────────────────────────────────────────────────
def test_the_final_read_that_collapsed_keeps_the_earlier_read_final_and_held():
    prev = rec_of({"1.0": (100, 90, 50)}, fin=False)
    w = World()
    w.by_day[TODAY - timedelta(days=5)] = {"1.0": (30, 25, 10)}   # 30 < 0.5 × 100
    store, tally = {"v": 1, "days": {iso(5): prev}}, {}
    run(w, store=store, cc=mkcc(10), tally=tally)
    assert store["days"][iso(5)] == dict(prev, fin=True, ho=1, rat=NOW_ISO) and tally["held"] == 1
    w.by_day[TODAY - timedelta(days=5)] = {"1.0": (90, 80, 45)}   # a whole final answer replaces the earlier read
    store, tally = {"v": 1, "days": {iso(5): prev}}, {}
    run(w, store=store, cc=mkcc(10), tally=tally)
    assert store["days"][iso(5)]["h"]["1.0"] == [90, 80, 45] and store["days"][iso(5)]["fin"] is True
    assert "held" not in tally
    w.empty.add(TODAY - timedelta(days=5))                        # an empty final answer is held too
    store, tally = {"v": 1, "days": {iso(5): prev}}, {}
    run(w, store=store, cc=mkcc(10), tally=tally)
    assert store["days"][iso(5)]["ho"] == 1 and store["days"][iso(5)]["h"] == prev["h"]
    assert gfv.collapsed(rec_of({"1.0": (49, 90, 50)}), prev) and not gfv.collapsed(rec_of({"1.0": (50, 90, 50)}), prev)
    other = rec_of({"1.0": (100, 1, 1)}, sg="x")
    assert not gfv.collapsed(other, prev)                         # the steps compare only under the same screens
    assert gfv.collapsed(rec_of({"1.0": (100, 1, 1)}), prev)


def test_a_short_final_day_is_read_again_with_a_doubling_wait_at_most_four_times_and_only_a_better_answer_replaces_it():
    short = rec_of({"1.0": (100, 90, 50)})                        # Σ 100 < 0.5 × the country store's 300
    ref = {iso(5): 300}
    assert gfv.is_short(short, 300) and not gfv.is_short(short, 199) and not gfv.is_short(short, 19)
    assert not gfv.is_short(dict(short, fin=False), 300) and gfv.is_short(dict(short, ho=1), None)
    w, store = World(), {"v": 1, "days": {iso(5): short}}
    w.by_day[TODAY - timedelta(days=5)] = {"1.0": (90, 80, 45)}   # worse than what is stored: nothing replaced
    tally = {}
    run(w, store=store, cc=mkcc(10), tally=tally)
    r = store["days"][iso(5)]
    assert r["h"] == short["h"] and r["rr"] == 1 and r["rat"] == NOW_ISO and tally["reread"] == 1
    later = NOW + timedelta(hours=11)                             # 12 h wait after the first finished try
    assert iso(5) not in [x.isoformat() for x in gfv.short_due(store, TODAY - timedelta(days=60), TODAY, later, ref)]
    assert TODAY - timedelta(days=5) in gfv.short_due(store, TODAY - timedelta(days=60), TODAY, NOW + timedelta(hours=13), ref)
    assert gfv.short_due(store, dt(4), TODAY, NOW + timedelta(hours=13), ref) == []          # never before `from`
    w.by_day[TODAY - timedelta(days=5)] = {"1.0": (280, 250, 120)}
    tally = {}
    run(w, store=store, cc=mkcc(10), tally=tally, now=NOW + timedelta(hours=13))
    r = store["days"][iso(5)]
    assert r["h"]["1.0"] == [280, 250, 120] and r["rr"] == 2 and tally["healed"] == 1
    store["days"][iso(5)] = dict(short, rr=gfv.RR_MAX, at="2026-10-01T00:00:00Z")
    assert gfv.short_due(store, TODAY - timedelta(days=60), TODAY, NOW, ref) == []          # RR_MAX tries: never again
    old = TODAY - timedelta(days=gfv.AT_RISK_DAYS)
    store["days"][old.isoformat()] = dict(short, at="2026-10-01T00:00:00Z")
    assert old not in gfv.short_due(store, TODAY - timedelta(days=60), TODAY, NOW, {old.isoformat(): 300})   # GA4 may delete it


def test_better_allows_ga4s_noise_but_not_a_fall_and_never_a_none():
    old = rec_of({"1.0": (1000, 900, 500)})
    assert gfv.better(rec_of({"1.0": (1100, 900, 500)}), old)
    assert not gfv.better(rec_of({"1.0": (1000, 900, 500)}), old)              # nothing bigger
    assert not gfv.better(rec_of({"1.0": (1200, 700, 500)}), old)              # a part fell by more than 2 %
    assert gfv.better(rec_of({"1.0": (1200, 890, 500)}), old)                  # … 1.1 % is noise
    assert not gfv.better(rec_of({"1.0": (1200, 850, 500)}), old)
    assert gfv.better(rec_of({"1.0": (1200, 850, 500)}, smp=0.5), old)         # sampled answers: 10 %
    assert not gfv.better({"none": True}, old) and not gfv.better(None, old)
    assert gfv.better(rec_of({"1.0": (1000, 900, 500)}), dict(old, ho=1))      # the final answer a held day waited for
    assert not gfv.better(rec_of({"1.0": (900, 800, 400)}), dict(old, ho=1))   # … unless it fell


# ── the property's quota, never raises, never prints ───────────────────────────────────────────────────────────────
def _api(world, quota=None, log=None):
    def call(method, url, token, body=None, params=None):
        if log is not None:
            log.append(url)
        j = world.answer(body)
        j["propertyQuota"] = quota or {"tokensPerDay": {"consumed": world.step, "remaining": 190000},
                                       "tokensPerHour": {"consumed": 100, "remaining": 39000},
                                       "tokensPerProjectPerHour": {"consumed": 100, "remaining": 13000}}
        return j
    return call


def test_the_quota_gate_defers_before_any_call_and_the_real_app_counts_tokens(monkeypatch):
    log = []
    monkeypatch.setattr(gfv.ga4, "_call", _api(World(step=7), log=log))
    monkeypatch.setattr(gfv.ga4, "_sleep", lambda s: None)
    low = {"tokensPerDay": {"consumed": 195000, "remaining": 5000}}
    pr = prop(quota=low)
    ga = gf.App("t", "p", "s", pr, max_calls=gfv.MAX_CALLS)
    with pytest.raises(gf.Stop):
        gfv.step_app(ga, pr, {"v": 1}, STEPS, mkmain(60), mkcc(10), TODAY, NOW)
    assert log == [] and ga.calls == 0
    pr = prop()
    ga = gf.App("t", "p", "s", pr, max_calls=gfv.MAX_CALLS)
    store = {"v": 1}
    assert gfv.step_app(ga, pr, store, STEPS, mkmain(60), mkcc(10), TODAY, NOW) == "fetched"
    assert ga.tok == 7 * ga.calls and pr["tpc"] == 7 and len(log) == ga.calls


def _data_dir(tmp_path, monkeypatch, world, cc=True, n_apps=1, quota=None, props=None, main_tz="UTC", tz_state=None):
    """A data dir with n_apps apps (on one property, or props[i]): First open store, country store, routes; the API faked."""
    apps, routes = [], {}
    for i in range(n_apps):
        aid, pkg = "ca-app-pub-0~%d" % i, "pkg.a%d" % i
        apps.append({"app_id": aid, "package": pkg})
        routes[pkg] = {"property_id": (props or ["P1"] * n_apps)[i], "stream_id": "S%d" % i, "owner": "o"}
        main = dict(mkmain(60), v=gf.STORE_V, app_id=aid, **({"time_zone": main_tz} if main_tz else {}))
        write_json_gz_stable(gf.store_path(str(tmp_path), aid), main)
        if cc:
            write_json_gz_stable(fc.store_path(str(tmp_path), aid), dict(mkcc(10, sg=fc.sig(STEPS, gf.after_of(main)),
                                                                              hv=gf.HOME_V), app_id=aid))
    monkeypatch.setattr(gfv.ga4, "_call", _api(world, quota))
    monkeypatch.setattr(gfv.ga4, "_sleep", lambda s: None)
    monkeypatch.setattr(gfv.ga4, "access_token", lambda *a: "tok")
    monkeypatch.setattr(gfv.ga4_probe, "owner_tokens", lambda env: ([("o", "rt")], None))
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": routes}, "tz": tz_state or {}})
    return apps


CFG = {"client_id": "c", "client_secret": "s", "refresh_tokens": "x"}


def test_refresh_all_writes_the_store_and_state_prints_nothing_and_the_line_is_counts_only(tmp_path, monkeypatch, capsys):
    apps = _data_dir(tmp_path, monkeypatch, World(step=3), n_apps=2)
    apps.append({"app_id": "x", "package": ""})                   # no package: not selected
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    c = out["counts"]
    assert out["apps"] == {a["app_id"]: "fetched" for a in apps[:2]} and "error" not in out
    assert (c["selected"], c["fetched"]) == (2, 2) and c["calls"] > 0 and c["tokens"] == 3 * c["calls"]
    s = gfv.load_store(gfv.store_path(str(tmp_path), apps[0]["app_id"]))
    assert s["v"] == 1 and s["app_id"] == apps[0]["app_id"] and s["property_id"] == "P1" and s["stream_id"] == "S0" and s["days"]
    assert c["days"] == sum(len((gfv.load_store(gfv.store_path(str(tmp_path), a["app_id"])) or {}).get("days") or {}) for a in apps[:2])
    st = json.load(open(os.path.join(str(tmp_path), gfv.DIR, "state.json")))["fetch"]
    assert set(st) == {a["app_id"] for a in apps[:2]} and all(v["last_ok"] == NOW_ISO and v["key"] and v["turn"] for v in st.values())
    line = gfv.log_line(out)
    assert re.fullmatch(r"ga4 first open by version: apps 2, fetched 2, fresh 0, no screens 0, failed 0, deferred 0, new days \d+, "
                        r"no countries 0, held 0, short read again 0, calls \d+, tokens \d+, home re-read 0, old method left 0", line), line
    assert "ca-app" not in line and "pkg." not in line and "error" not in line
    cap = capsys.readouterr()
    assert cap.out == "" and cap.err == ""
    assert gfv.log_line({"counts": {}, "error": "KeyError"}).endswith(", error KeyError") and gfv.log_line(None).startswith("ga4 first")


def test_refresh_all_quota_low_defers_the_apps_and_no_country_store_reads_nothing(tmp_path, monkeypatch):
    low = {"tokensPerDay": {"consumed": 195000, "remaining": 5000}}
    apps = _data_dir(tmp_path, monkeypatch, World(), n_apps=2, quota=low)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert sorted(out["apps"].values()) == ["deferred", "deferred"] and out["counts"]["deferred"] == 2
    assert out["counts"]["calls"] == 1                            # the first call went (no snapshot yet), the gate then stopped both
    tmp2 = tmp_path / "b"
    apps = _data_dir(tmp2, monkeypatch, World(), cc=False)
    out = gfv.refresh_all(CFG, str(tmp2), apps, now=NOW, workers=1)
    assert out["apps"] == {apps[0]["app_id"]: "fresh"} and out["counts"]["calls"] == 0     # no run to start from


def test_refresh_all_never_raises_and_a_failing_app_waits_its_retry_hours(tmp_path, monkeypatch, capsys):
    out = gfv.refresh_all(None, str(tmp_path), [{"app_id": "a", "package": "p"}], now=NOW)
    assert out["error"] == "AttributeError" and gfv.log_line(out).endswith(", error AttributeError")
    apps = _data_dir(tmp_path, monkeypatch, World())
    monkeypatch.setattr(gfv, "step_app", lambda *a, **k: 1 / 0)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["apps"] == {apps[0]["app_id"]: "failed"} and "error" not in out
    st = gfv.load_state(str(tmp_path))["fetch"][apps[0]["app_id"]]
    assert st["fail"] and st["last_try"] == NOW_ISO
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW + timedelta(hours=1), workers=1)
    assert out["apps"] == {apps[0]["app_id"]: "failed"}            # held back, not tried again within RETRY_HOURS
    cap = capsys.readouterr()
    assert cap.out == "" and cap.err == ""
    steps_missing = tmp_path / "c"
    apps = _data_dir(steps_missing, monkeypatch, World())
    write_json_gz_stable(gf.store_path(str(steps_missing), apps[0]["app_id"]), dict(mkmain(5), steps={}, v=gf.STORE_V))
    assert gfv.refresh_all(CFG, str(steps_missing), apps, now=NOW)["apps"] == {apps[0]["app_id"]: "no_steps"}


def test_the_property_that_waited_longest_goes_first(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(), n_apps=2)
    routes = {"pkg.a0": {"property_id": "P1", "stream_id": "S0", "owner": "o"},
              "pkg.a1": {"property_id": "P2", "stream_id": "S1", "owner": "o"}}
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": routes}, "tz": {}})
    order = []
    monkeypatch.setattr(gfv, "step_app", lambda ga, pr, store, steps, main, cc, today, now, tz="UTC", tally=None, after=None:
                        order.append(ga.property_id) or "fresh")
    os.makedirs(os.path.join(str(tmp_path), gfv.DIR))
    json.dump({"v": 1, "fetch": {apps[0]["app_id"]: {"turn": "2026-10-20T05:00:00Z"}, apps[1]["app_id"]: {}}},
              open(os.path.join(str(tmp_path), gfv.DIR, "state.json"), "w"))
    gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert order == ["P2", "P1"]


# ── the wiring ─────────────────────────────────────────────────────────────────────────────────────────────────────
LINE = "          GA4_FIRSTOPEN_VER:    ${{ vars.GA4_FIRSTOPEN_VER || 'true' }}\n"


def test_both_workflows_carry_the_same_switch_line_and_the_stage_is_named():
    for wf in ("refresh.yml", "partner.yml"):
        assert (ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8").count(LINE) == 1, wf
    i = sc.STAGES.index("ga4_firstopen_ver")
    assert sc.STAGES[i - 1] == "ga4_firstopen_cc" and sc.NAME_RE.match("ga4_firstopen_ver")


def test_the_switch_defaults_off_like_the_country_switch_and_true_means_on(monkeypatch):
    monkeypatch.delenv("GA4_FIRSTOPEN_VER", raising=False)
    assert settings()["ga4_firstopen_ver"] is False
    monkeypatch.setenv("GA4_FIRSTOPEN_VER", "true")
    assert settings()["ga4_firstopen_ver"] is True
    monkeypatch.setenv("GA4_FIRSTOPEN_VER", "false")
    assert settings()["ga4_firstopen_ver"] is False
    for off in ("0", "no", "off", ""):                                          # only "true" (any case) is on
        monkeypatch.setenv("GA4_FIRSTOPEN_VER", off)
        assert settings()["ga4_firstopen_ver"] is False, off
    monkeypatch.setenv("GA4_FIRSTOPEN_VER", "TRUE")
    assert settings()["ga4_firstopen_ver"] is True


def test_at_f7_a_day_is_final_at_7_days(final_days):
    m = final_days(7, gfv)
    assert m.FINAL_LAG == 7
    s = {"days": {iso(5): rec_of(VERS, fin=False), iso(7): rec_of(VERS, fin=False)}}
    d = m.due(s, dt(10), TODAY, NOW)
    assert d[:2] == [dt(1), dt(7)] and dt(5) not in d          # day 5 is not final yet at 7; day 7 is read for its final read
    assert m.read_day(FakeGa(), prop(), PLAIN, dt(6), [], [], TODAY, "n")["fin"] is False
    assert m.read_day(FakeGa(), prop(), PLAIN, dt(7), [], [], TODAY, "n")["fin"] is True


# ═════════════════════════════════════════════ gaps found by the mutation run and the review (fix B, 16 Dec) ════════════
def fs(skip=(), put=None):
    """A store of every day from iso(10) to yesterday, all read whole (final from FINAL_LAG on): nothing is due."""
    days = {iso(n): rec_of(VERS, fin=n >= gfv.FINAL_LAG) for n in range(1, 11) if n not in skip}
    days.update({iso(n): r for n, r in (put or {}).items()})
    return {"v": 1, "days": days}


def hrs(h):
    return (NOW - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")


def mkcc_old(from_back, extra=40, **kw):
    """A country store whose newest unbroken run (current screens) starts `from_back` days back, with `extra` older days under
    other screens: every day of the run has 28 usable days before it (the big countries)."""
    cc = mkcc(from_back + extra, **kw)
    for n in range(from_back + 1, from_back + extra + 1):
        cc["days"][iso(n)]["sg"] = "other"
    return cc


ONE = {"splash": "SplashScreen", "home": "HomeScreen", "language": "LangScreen"}      # same signature as STEPS


# ── a young empty day: back-off stub (review M1) ────────────────────────────────────────────────────────────────────
def test_a_young_empty_day_is_asked_once_not_again_at_5_h_again_after_6_h_and_a_newer_day_is_read_meanwhile():
    w, stub = World(empty={dt(5)}), {"none": True, "why": "young", "at": NOW_ISO}
    res, ga, store = run(w, store=fs(skip=(5,)), cc=mkcc(10))
    assert store["days"][iso(5)] == stub and ga.calls == 1 and res == "fresh"
    assert not gfv._funnel(stub) and gfv._parts(stub) == (0, 0, 0) and gfv._young(stub) and not gfv._young({"none": True})
    res, ga, store = run(w, store=store, cc=mkcc(10), now=NOW + timedelta(hours=5))
    assert ga.calls == 0 and store["days"][iso(5)] == stub                 # not again at 5 h
    res, ga, store = run(w, store=store, cc=mkcc(10), now=NOW + timedelta(hours=6))
    assert ga.calls == 1 and store["days"][iso(5)]["at"] == "2026-10-20T12:00:00Z"        # again after REFRESH_HOURS
    store = {"v": 1, "days": {iso(10): dict(stub, at=hrs(1))}}              # the oldest day waits; the next one is read now
    res, ga, store = run(store=store, cc=mkcc(10))
    assert store["days"][iso(10)]["at"] == hrs(1) and iso(9) in store["days"] and res == "fetched"


def test_the_stub_is_due_again_at_6_h_and_at_once_from_50_days_not_counted_as_data_or_a_new_day():
    s = {"days": {iso(10): {"none": True, "why": "young", "at": hrs(5.9)}, iso(20): {"none": True, "why": "young", "at": hrs(6)},
                  iso(49): {"none": True, "why": "young", "at": hrs(0.1)}, iso(50): {"none": True, "why": "young", "at": hrs(0.1)}}}
    d = gfv.due(s, dt(60), TODAY, NOW)
    assert dt(10) not in d and dt(20) in d and dt(49) not in d and dt(50) in d
    assert d.index(dt(50)) < d.index(dt(1)) and dt(20) in d[d.index(dt(1)):]    # at risk first; the rest after yesterday
    old = {"days": {iso(10): rec_of(VERS, fin=False)}}
    assert dt(10) in gfv.due(old, dt(60), TODAY, NOW)                       # a funnel day not final: asked
    assert dt(10) not in gfv.due({"days": {iso(10): {"none": True, "why": "young", "at": hrs(1)}}}, dt(60), TODAY, NOW)
    assert gfv._n_days(s) == 0 and gfv._n_days({"days": {iso(1): rec_of(VERS), iso(2): s["days"][iso(10)]}}) == 1


def test_the_empty_answer_at_49_days_is_a_stub_at_50_a_gone_day_and_a_stored_funnel_is_not_gone_at_once():
    w = World(gone_before=TODAY + timedelta(days=1))
    assert gfv.read_day(FakeGa(w), prop(), PLAIN, dt(49), [], [], TODAY, "t") == {"none": True, "why": "young", "at": "t"}
    assert gfv.read_day(FakeGa(w), prop(), PLAIN, dt(50), [], [], TODAY, "t") == {"none": True, "why": "ga4", "n": 1,
                                                                                  "fin": True, "at": "t"}
    stub = {"none": True, "why": "young", "at": "x"}                        # a stub is not an empty answer already given
    assert gfv.read_day(FakeGa(w), prop(), PLAIN, dt(60), [], [], TODAY, "t", stub)["n"] == 1
    assert gfv.read_day(FakeGa(w), prop(), PLAIN, dt(60), [], [], TODAY, "t", rec_of(VERS))["n"] == 1
    for v in ((0, 5, 0), (5, 0, 0), (0, 0, 3)):                             # an answer with any one part is not empty
        assert gfv.read_day(FakeGa(World(vers={"1.0": v})), prop(), PLAIN, dt(60), [], [], TODAY, "t")["h"] == {"1.0": list(v)}


# ── the token and call budget, to the edge ──────────────────────────────────────────────────────────────────────────
def test_the_meter_fresh_and_fits_edges_the_default_estimate_and_the_last_tokens_per_call():
    G = lambda calls=0, tok=0: type("G", (), {"calls": calls, "tok": tok})()
    M = lambda ga=None, **kw: gfv.Meter(ga or G(), prop(**kw))
    assert M().est() == gfv.TPC_DEFAULT == 50 and M(tpc=7).est() == 7
    assert M().fresh(20) and not M().fresh(21)                                # MAX_CALLS 20
    assert M(tpc=105).fresh(20) and not M(tpc=106).fresh(20)                 # TOKENS_RUN 2,100
    assert M(tpc=700).fresh(3) and not M(tpc=700).fresh(4)
    assert M(G(19)).fits(1) and not M(G(19)).fits(2) and M(G(0)).fits(20) and not M(G(0)).fits(21)
    assert M(G(0, 2050)).fits(1) and not M(G(0, 2051)).fits(1)              # 2,050 + the default 50 = 2,100
    assert M(G(0, 2100), tpc=1).fits(0) and not M(G(0, 2101), tpc=1).fits(0)
    ga, p = FakeGa(World(step=7)), prop()
    gfv.Meter(ga, p).call(gfv.version_body(PLAIN, "home", dt(3)))
    assert p["tpc"] == 7
    p = prop(tpc=140)
    gfv.Meter(FakeGa(World(step=0)), p).call(gfv.version_body(PLAIN, "home", dt(3)))
    assert p["tpc"] == 140                                                    # an answer without tokens keeps the last one


@pytest.mark.parametrize("n_cc,step,countries", [(285, 105, True), (285, 106, False), (286, 1, False), (285, 1, True)])
def test_a_day_of_exactly_20_calls_or_2100_tokens_is_fresh_one_more_has_no_countries(n_cc, step, countries):
    ccs = {"C%03d" % i: (3, 2, 1) for i in range(n_cc)}
    ga = FakeGa(World(vers={"1.0": (100, 90, 50)}, ccs=ccs, step=step))
    rec = gfv.read_day(ga, prop(), PLAIN, dt(5), [], sorted(ccs), TODAY, "n")
    assert (rec["c"] is not None) is countries and ga.calls == (1 + -(-n_cc // 15) if countries else 1)


def test_the_rest_of_the_run_decides_whether_a_second_days_countries_and_steps_fit():
    big, many = ["AA", "BB"], ["C%02d" % i for i in range(30)]
    spent = lambda tok, calls=0, w=None: _spent(w or World(step=100), tok, calls)
    two = lambda ga: gfv.read_day(ga, prop(), PLAIN, dt(5), [], big, TODAY, "n")          # 2 main versions × 1 group
    assert two(spent(1800))["c"]["1.0"]["AA"] == [30, 25, 12]   # 1,900 after Home + 2 × 100 = 2,100
    with pytest.raises(gf.Stop, match="tokens"):
        two(spent(1801))
    assert two(spent(0, 17))["c"]                                              # 18 calls + 2 = 20
    with pytest.raises(gf.Stop, match="tokens"):
        two(spent(0, 18))                                                     # the cap: the Home call itself fits, not the rest
    w30 = World(step=100, ccs={c: (3, 2, 1) for c in many})                   # 2 main versions × 2 groups = 4 country calls
    four = lambda ga: gfv.read_day(ga, prop(), PLAIN, dt(5), [], many, TODAY, "n")
    assert len(four(spent(1600, w=w30))["c"]["2.0"]) == 30
    with pytest.raises(gf.Stop, match="tokens"):
        four(spent(1601, w=w30))
    ks2 = lambda ga, first=False: gfv.read_day(ga, prop(), STEPS, dt(5), ["language", "intro"], [], TODAY, "n", first=first)
    assert ks2(spent(1800))["c"] == {}                                        # no countries: only the extra steps must fit
    with pytest.raises(gf.Stop, match="tokens"):
        ks2(spent(1801))
    assert ks2(spent(1801), first=True)["c"] == {}                            # the run's first day is never held back


def _spent(world, tok, calls):
    ga = FakeGa(world)
    ga.tok, ga.calls = tok, calls
    return ga


def test_step_app_edges_exactly_fitting_second_day_starts_one_token_or_call_more_does_not():
    cc = mkcc(40, ccs={"AA": [50, 0, 0]})                                       # no big country: a day is one call
    res, ga, store = run(World(step=700), cc=cc, steps=PLAIN, pr=prop(tpc=700))
    assert ga.calls == 3 and len(store["days"]) == 3                          # 2,100 tokens: the 3rd day fits exactly
    res, ga, store = run(World(step=701), cc=cc, steps=PLAIN, pr=prop(tpc=701))
    assert ga.calls == 2 and len(store["days"]) == 2
    res, ga, store = run(World(step=1), cc=cc, steps=PLAIN, pr=prop(tpc=1))
    assert ga.calls == 20 and len(store["days"]) == 20                        # the 20th call fits, the 21st does not


def test_a_second_days_country_calls_are_counted_before_the_day_starts_and_the_fallback_is_the_days_without_them():
    cc = mkcc_old(40)
    # 4 calls a day (Home, language, 2 main versions × 1 group) × 150 = 600: the 4th day would pass 2,100 at 1,800 + 600
    res, ga, store = run(World(step=150), cc=cc, steps=ONE, pr=prop(tpc=150))
    assert ga.calls == 12 and len(store["days"]) == 3 and res == "fetched"
    # too big for a fresh run (3 × 800 = 2,400): the days are read without countries, 1 call each, 2 of them fit
    tally = {}
    res, ga, store = run(World(step=800), cc=cc, steps=PLAIN, pr=prop(tpc=800), tally=tally)
    assert ga.calls == 2 and len(store["days"]) == 2 and tally["no_c"] == 2
    # … with a screen step the fallback is Home + the step (2 × 600 = 1,200), not Home alone: a 2nd day does not fit
    res, ga, store = run(World(step=600), cc=cc, steps=ONE, pr=prop(tpc=600))
    assert ga.calls == 2 and len(store["days"]) == 1


def test_the_first_day_of_a_run_is_stored_whole_however_dear_its_calls_turn_out_the_second_does_not_start():
    res, ga, store = run(World(step=990), cc=mkcc(10))                        # Home alone costs 990, the estimate was 50
    assert res == "fetched" and ga.calls == 3 and ga.tok == 2970 and len(store["days"]) == 1
    assert store["days"][iso(1)]["c"] == {} and set(store["days"][iso(1)]["st"]) == {"language", "intro"}
    res, ga, store = run(World(step=10), cc=mkcc(10), steps=PLAIN, pr=prop(tpc=2000))      # a wrong, huge estimate
    assert res == "fetched" and ga.calls >= 1 and store["days"]


# ── the run's end, short days, held days, counts ────────────────────────────────────────────────────────────────────
def test_a_short_day_cut_by_the_runs_end_stays_as_it_was_one_cut_by_a_quota_stop_keeps_its_try_time():
    short = rec_of({"1.0": (100, 90, 50)})
    store = fs(put={5: short})
    res, ga, store = run(ga=FakeGa(max_calls=0), store=store, cc=mkcc(10))
    assert res == "deferred" and store["days"][iso(5)] == short and "rat" not in store["days"][iso(5)]
    with pytest.raises(gf.Stop):
        run(ga=FakeGa(stop_at=1), store=store, cc=mkcc(10))
    assert store["days"][iso(5)] == dict(short, rat=NOW_ISO)


def test_a_run_whose_only_result_is_a_short_re_read_or_a_held_day_is_fetched():
    w = World()
    w.by_day[dt(5)] = {"1.0": (90, 80, 45)}                                    # not better than the short day
    res, ga, store = run(w, store=fs(put={5: rec_of({"1.0": (100, 90, 50)})}), cc=mkcc(10), steps=PLAIN)
    assert res == "fetched" and ga.calls == 1
    w.by_day[dt(5)] = {"1.0": (30, 25, 10)}
    res, ga, store = run(w, store=fs(put={5: rec_of({"1.0": (100, 90, 50)}, fin=False)}), cc=mkcc(10), steps=PLAIN)
    assert res == "fetched" and store["days"][iso(5)]["ho"] == 1 and ga.calls == 1


def test_a_final_day_is_never_asked_again_and_a_gone_day_is_not_turned_into_a_held_one():
    res, ga, store = run(World(), store=fs(), cc=mkcc(10))
    assert res == "fresh" and ga.calls == 0 and store == fs()
    w = World(gone_before=TODAY - timedelta(days=30))
    gone = {"none": True, "why": "ga4", "n": 1, "fin": True, "at": "2026-10-01T00:00:00Z"}
    tally = {}
    res, ga, store = run(w, store={"v": 1, "days": {iso(60): gone}}, cc=mkcc(60), ga=FakeGa(w, max_calls=3), tally=tally)
    assert store["days"][iso(60)] == {"none": True, "why": "ga4", "n": 2, "fin": True, "at": NOW_ISO}
    assert store["days"][iso(59)]["n"] == 1 and "no_c" not in [k for k, v in tally.items() if v]        # gone: not "no countries"


def test_a_collapsed_or_empty_final_read_is_held_at_exactly_final_lag_and_for_a_day_too_small_to_collapse():
    w = World()
    edge = gfv.FINAL_LAG
    w.by_day[dt(edge)] = {"1.0": (30, 25, 10)}
    store = {"v": 1, "days": {iso(edge): rec_of({"1.0": (100, 90, 50)}, fin=False)}}
    res, ga, store = run(w, store=store, cc=mkcc(10))
    assert store["days"][iso(edge)]["ho"] == 1 and store["days"][iso(edge)]["h"]["1.0"] == [100, 90, 50]
    w = World(empty={dt(55)})                                                  # old and empty: held, not gone; 10 users: no collapse
    store = {"v": 1, "days": {iso(n): rec_of(VERS) for n in range(50, 57)}}
    store["days"][iso(55)] = rec_of({"1.0": (10, 8, 5)}, fin=False)
    res, ga, store = run(w, store=store, cc=mkcc(56))
    assert store["days"][iso(55)]["ho"] == 1 and store["days"][iso(55)]["h"] == {"1.0": [10, 8, 5]}
    assert not gfv.collapsed(rec_of({"1.0": (0, 0, 0)}), rec_of({"1.0": (10, 8, 5)}))


def test_the_new_day_count_the_no_countries_count_and_the_unfinal_edges(final_days):
    tally = {}
    run(World(step=421), cc=mkcc(40), pr=prop(tpc=421), tally=tally)           # one day, too big: no countries
    assert tally == {"no_c": 1}
    m = final_days(7, gfv)                                                     # a lag with room for every state
    store = {"v": 1, "days": {iso(7): rec_of(VERS, fin=True), iso(6): rec_of(VERS, fin=True),
                              iso(5): rec_of(VERS, fin=True, ho=1), iso(4): rec_of(VERS, fin=False)}}
    tally = {}
    m.step_app(FakeGa(max_calls=0), prop(), store, STEPS, mkmain(60), mkcc(10), TODAY, NOW, "UTC", tally)
    d = store["days"]
    assert d[iso(7)]["fin"] is True and d[iso(6)]["fin"] is False and d[iso(5)]["fin"] is True and d[iso(4)] == rec_of(VERS, fin=False)
    assert tally["unfin"] == 1                                                 # a held day and a day at the edge stay final


def test_a_day_without_a_first_open_key_in_the_main_store_is_asked_and_a_zero_one_is_not():
    main = mkmain(60)
    main["days"][iso(8)], main["days"][iso(7)] = {}, {"first_open": 0}
    res, ga, store = run(main=main, cc=mkcc(10))
    assert iso(8) in store["days"] and iso(7) not in store["days"]


def test_the_step_answers_keep_not_set_and_the_sampling_is_the_lowest_of_every_call():
    rec = gfv.read_day(FakeGa(), prop(), STEPS, dt(5), ["language"], [], TODAY, "n")
    assert rec["st"]["language"]["(not set)"] == [6, 3]
    smp = lambda **kw: gfv.read_day(FakeGa(World(smp=kw)), prop(), STEPS, dt(5), ["language"], ["AA", "BB"], TODAY, "n")["smp"]
    assert smp(step=0.4, cc=0.2) == 0.2 and smp(home=0.3, cc=0.5) == 0.3 and smp(home=0.5, step=0.4) == 0.4 and smp() is None


def test_the_country_group_is_the_home_funnel_with_splash_first_and_main_versions_and_big_countries_to_their_edges():
    st = gfv.country_group_body(STEPS, dt(3), ["AA"], "1.0")["funnel"]["steps"]
    assert _cls(st[1]) == "SplashScreen" and _cls(st[2]) == "HomeScreen"
    h = lambda **kw: {k: [v, 0, 0] for k, v in kw.items()}
    assert gfv.main_versions({"1.0": [380, 0, 0], "2.0": [20, 0, 0]}) == ["1.0", "2.0"]    # exactly 20 and exactly 5 %
    assert gfv.main_versions({"1.0": [381, 0, 0], "2.0": [19, 0, 0]}) == ["1.0"]
    assert gfv.main_versions({"1.0": [1901, 0, 0], "1.1": [99, 0, 0]}) == ["1.0"]
    assert gfv.main_versions({"1.0": [1900, 0, 0], "1.1": [100, 0, 0]}) == ["1.0", "1.1"]
    assert gfv.main_versions({"1.0": [100, 0, 0], "0.9": [100, 0, 0], "1.1": [300, 0, 0]}) == ["1.1", "0.9", "1.0"]
    cc = lambda first, last: {"days": {iso(n): {"t": [1, 1, 1], "c": {"AA": [200, 0, 0]}} for n in range(first, last + 1)}}
    assert gfv.big_countries(cc(15, 28), TODAY) == ["AA"] and gfv.big_countries(cc(16, 29), TODAY) == []    # 28 days back
    good = cc(15, 27)["days"]                                                   # 13 good days + one that does not count
    for bad in ({"none": True, "t": [1, 1, 1], "c": {"AA": [200, 0, 0]}}, {"t": [0, 0, 0], "c": {"AA": [200, 0, 0]}}):
        assert gfv.big_countries({"days": dict(good, **{iso(28): bad})}, TODAY) == []
    big = {"days": {iso(n): {"t": [1], "c": {"AA": [150, 0, 0], "ZZ": [300, 0, 0]}} for n in range(1, 15)}}
    assert gfv.big_countries(big, TODAY) == ["ZZ", "AA"]                         # the biggest first, not by name


# ── from, steps, due, short days, the guards: pure functions ───────────────────────────────────────────────────────
def test_from_ignores_a_none_day_at_either_end_and_a_zero_day_neither_starts_nor_continues_the_run():
    sg = fc.sig(STEPS)
    cc = mkcc(40)
    cc["days"][iso(40)] = {"none": True, "at": "x"}                            # at the OLD end of the run
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=39)
    cc = mkcc(40)
    cc["days"][iso(30)]["t"] = [0, 0, 0]                                       # a zero day ends the walk back
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=29)
    cc = mkcc(40)
    cc["days"][iso(0)]["t"] = [0, 0, 0]
    del cc["days"][iso(1)]                                                     # a zero newest day cannot be the newest
    assert gfv.run_from(cc, sg) == TODAY - timedelta(days=40)


def test_a_step_counts_from_the_day_after_its_last_change_whatever_the_order_of_the_entries():
    cur = dict(STEPS, language="L1")
    ch = lambda n, lang: {"at": iso(n), "from": dict(STEPS, language=lang)}
    main = {"steps_changed": [ch(10, "L1"), ch(20, "L0"), ch(30, "L0"), {"from": {}}, {"at": iso(5)}, {"at": iso(6), "from": 1}]}
    assert gfv.step_from(main, cur) == {"language": TODAY - timedelta(days=19)}          # the middle one changed it; newest first given
    store = {"v": 1}
    for _ in range(30):
        if run(store=store, cc=mkcc(40), main=dict(mkmain(40), steps_changed=[ch(30, "L0")]))[0] == "fresh":
            break
    assert "language" not in store["days"][iso(30)]["st"] and "language" in store["days"][iso(29)]["st"]


def test_a_short_day_exactly_on_from_and_exactly_final_lag_old_is_read_again_two_short_days_oldest_first():
    ref = {iso(8): 300, iso(5): 300}
    two = {"days": {iso(8): rec_of({"1.0": (100, 90, 50)}), iso(5): rec_of({"1.0": (100, 90, 50)})}}
    assert gfv.short_due(two, dt(8), TODAY, NOW, ref) == [dt(8), dt(5)] and gfv.short_due(two, dt(7), TODAY, NOW, ref) == [dt(5)]
    ho = lambda n: {"days": {iso(n): rec_of({"1.0": (100, 90, 50)}, ho=1)}}                    # held: short with no reference
    assert gfv.short_due(ho(gfv.FINAL_LAG), dt(8), TODAY, NOW, {}) == [dt(gfv.FINAL_LAG)]
    assert gfv.short_due(ho(gfv.FINAL_LAG - 1), dt(8), TODAY, NOW, {}) == []
    old = {"days": {iso(49): rec_of({"1.0": (100, 90, 50)}), iso(50): rec_of({"1.0": (100, 90, 50)})}}
    assert gfv.short_due(old, dt(60), TODAY, NOW, {iso(49): 300, iso(50): 300}) == [dt(49)]


def test_short_re_reads_wait_rr_wait_from_the_last_try_four_tries_at_most():
    ref, base = {iso(5): 300}, rec_of({"1.0": (100, 90, 50)}, rr=1)               # rr 1: 12 h
    f = lambda **kw: gfv.short_due({"days": {iso(5): dict(base, **kw)}}, dt(60), TODAY, NOW, ref)
    assert f(rat=hrs(12), at=hrs(1)) == [dt(5)] and f(rat=hrs(11.9), at=hrs(99)) == []      # the try's time counts, not the read's
    assert f(at=hrs(12)) == [dt(5)] and f(at=hrs(11.9)) == []                                # no try yet: from the read
    assert f(rr=3, at=hrs(48)) == [dt(5)] and f(rr=3, at=hrs(47.9)) == []
    assert f(rr=gfv.RR_MAX, at=hrs(500)) == [] and gfv.RR_MAX == 4 and f(rr=gfv.RR_MAX - 1, at=hrs(500)) == [dt(5)]


def test_is_short_is_judged_from_20_first_opens_and_exactly_half_is_not_short():
    rec = lambda f: rec_of({"1.0": (f, f, f)})
    assert not gfv.is_short(rec(7), 19) and gfv.is_short(rec(7), 20) and gfv.is_short(rec(7), 21)
    assert not gfv.is_short(rec(20), 40) and gfv.is_short(rec(19), 40)
    assert not gfv.is_short(rec(1), None) and not gfv.is_short(rec(1), "300")
    assert not gfv.is_short({"none": True, "fin": True}, 300) and not gfv.is_short({"none": True, "fin": True, "ho": 1}, 300)
    cc = mkcc(10)
    cc["days"][iso(5)] = {"none": True, "why": "ga4", "t": [300, 250, 120], "at": "x"}      # a none day is no reference
    res, ga, store = run(store=fs(put={5: rec_of({"1.0": (100, 90, 50)})}), cc=cc)
    assert ga.calls == 0
    assert not gfv.collapsed(rec_of({"1.0": (9, 9, 9)}), rec(19)) and gfv.collapsed(rec_of({"1.0": (9, 9, 9)}), rec(20))
    assert not gfv.collapsed(rec_of({"1.0": (10, 10, 10)}), rec(20))


def test_better_the_noise_edges_the_one_user_floor_the_sampled_edges_and_the_most_a_day_ever_held():
    r = lambda p, **kw: rec_of({"1.0": p}, **kw)
    old = r((100, 100, 100))
    assert gfv.better(r((150, 98, 100)), old) and not gfv.better(r((150, 97, 100)), old)    # 2 % of 100
    o10 = r((10, 10, 10))
    assert gfv.better(r((20, 9, 10)), o10) and not gfv.better(r((20, 8, 10)), o10)           # never less than 1 user
    k = r((1000, 1000, 1000))
    assert gfv.better(r((1500, 980, 1000)), k) and not gfv.better(r((1500, 979, 1000)), k)
    for kw, o in (({"smp": 0.5}, k), ({}, r((1000, 1000, 1000), smp=0.5)), ({}, dict(k, pms=1))):
        assert gfv.better(r((1500, 900, 1000), **kw), o) and not gfv.better(r((1500, 899, 1000), **kw), o)
    held = r((1000, 900, 500), pm=[1200, 900, 500])                                           # once held 1,200 first opens
    assert gfv._floor(held) == [1200, 900, 500] and not gfv.better(r((1100, 950, 500)), held)
    assert gfv.better(r((1100, 950, 500)), r((1000, 900, 500)))                               # (without pm it would stand)
    assert gfv._floor(r((1000, 900, 500), pm=[1200, 800, 500])) == [1200, 900, 500]           # the most of each part
    assert gfv._floor(r((1000, 900, 500), pm=[1200, 800])) == [1000, 900, 500] and gfv._floor(r((1, 2, 3), pm="x")) == [1, 2, 3]
    assert gfv._floor(None) == [0, 0, 0]


def test_best_keeps_the_most_each_part_held_and_under_other_screens_only_the_first_opens():
    r = lambda p, **kw: rec_of({"1.0": p}, **kw)
    assert gfv._best(r((1200, 890, 500)), r((1000, 900, 500))) == [1200, 900, 500]
    assert gfv._best(r((1200, 900, 600)), r((1000, 900, 500))) is None                        # it holds it all itself
    assert gfv._best(r((900, 890, 500), sg="x"), r((1000, 900, 500))) == [1000, 890, 500]     # other screens: part 0 only
    assert gfv._best(r((900, 890, 500)), r((1000, 900, 500), pm=[1100, 900, 500])) == [1100, 900, 500]


def test_a_healed_short_day_keeps_the_most_it_held_and_marks_a_sampled_answer():
    short = rec_of({"1.0": (100, 90, 50)})
    w = World()
    w.by_day[dt(5)] = {"1.0": (280, 89, 120)}                                  # a part 1 under before, inside the noise
    res, ga, store = run(w, store=fs(put={5: short}), cc=mkcc(10, t=(1000, 900, 400)), steps=PLAIN)
    r = store["days"][iso(5)]
    assert r["h"]["1.0"] == [280, 89, 120] and r["pm"] == [280, 90, 120] and "pms" not in r and r["rr"] == 1
    w = World(smp=0.5)
    w.by_day[dt(5)] = {"1.0": (280, 89, 120)}
    res, ga, store = run(w, store=fs(put={5: short}), cc=mkcc(10, t=(1000, 900, 400)), steps=PLAIN)
    assert store["days"][iso(5)]["pms"] == 1 and store["days"][iso(5)]["smp"] == 0.5


def test_yesterday_is_due_when_the_properties_own_clock_is_4_h_past_midnight_not_utcs():
    s, frm = {"days": {}}, dt(3)
    ist = datetime(2026, 10, 19, 22, 30, tzinfo=timezone.utc)                  # 04:00 on the 20th at +05:30, 22:30 on the 19th UTC
    assert gfv.due(s, frm, TODAY, ist, tz="Asia/Kolkata")[0] == dt(1) and gfv.due(s, frm, TODAY, ist, tz="UTC")[0] == dt(3)
    la = datetime(2026, 10, 20, 9, tzinfo=timezone.utc)                        # 02:00 at −07:00, 09:00 UTC
    assert gfv.due(s, frm, TODAY, la, tz="America/Los_Angeles")[0] == dt(3) and gfv.due(s, frm, TODAY, la, tz="UTC")[0] == dt(1)
    assert gfv.due(s, frm, TODAY, datetime(2026, 10, 20, 4, tzinfo=timezone.utc), tz="UTC")[0] == dt(1)


def test_a_gone_day_is_asked_again_exactly_6_h_after_its_last_answer():
    gone = lambda h: {"days": {iso(60): {"none": True, "why": "ga4", "n": 1, "fin": True, "at": hrs(h)}}}
    assert dt(60) not in gfv.due(gone(5.9), dt(60), TODAY, NOW) and dt(60) in gfv.due(gone(6), dt(60), TODAY, NOW)
    assert dt(60) not in gfv.due({"days": {iso(60): dict(gone(99)["days"][iso(60)], n=2)}}, dt(60), TODAY, NOW)
    assert gfv.REFRESH_HOURS == 6.0 and gfv.FINAL_LAG == max(3, int(os.environ.get("GA4_FINAL_DAYS", "3")))


def test_the_final_lag_is_the_knob_with_a_floor_of_3(final_days):
    assert final_days(3, gfv).FINAL_LAG == 3 and final_days(14, gfv).FINAL_LAG == 14


# ── refresh_all: the plumbing around step_app ───────────────────────────────────────────────────────────────────────
def _state(tmp_path, fetch):
    os.makedirs(os.path.join(str(tmp_path), gfv.DIR), exist_ok=True)
    with open(os.path.join(str(tmp_path), gfv.DIR, "state.json"), "w") as f:
        json.dump({"v": 1, "fetch": fetch}, f)


def _stub(monkeypatch, fn):
    """step_app replaced: fn(ga, pr, store, steps, main, cc, today, now, tz) → its result."""
    monkeypatch.setattr(gfv, "step_app", lambda ga, pr, store, steps, main, cc, today, now, tz="UTC", tally=None, after=None:
                        fn(ga, pr, store, steps, main, cc, today, now, tz))


def test_apps_of_a_property_and_properties_go_by_who_waited_longest(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(), n_apps=4, props=["P1", "P1", "P2", "P2"])
    a = [x["app_id"] for x in apps]
    _state(tmp_path, {a[0]: {"turn": "2026-10-20T05:00:00Z"}, a[1]: {"turn": "2026-10-20T03:00:00Z"},
                      a[2]: {"turn": "2026-10-20T04:00:00Z"}, a[3]: {"turn": "2026-10-20T04:30:00Z"}})
    order = []
    _stub(monkeypatch, lambda ga, pr, store, steps, main, *r: order.append(main["app_id"]) or "fresh")
    gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert order == [a[1], a[0], a[2], a[3]]            # P1's oldest turn (03:00) < P2's (04:00); within P1 03:00 before 05:00
    st = gfv.load_state(str(tmp_path))["fetch"]
    assert all(st[x]["turn"] == NOW_ISO for x in a)      # everyone had a turn


def test_refresh_all_counts_the_clamped_homes_of_its_own_stage_and_names_them_in_the_line(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World())
    _stub(monkeypatch, lambda *a: gf.final_home({"home1": 5, "step1": 9}) or "fresh")
    gf._CLAMPS[0] = 5                                                    # (another stage's count is not this stage's)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["counts"]["clamped"] == 1 and gfv.log_line(out).endswith("old method left 0, clamped 1")
    assert "clamped" not in gfv.log_line({"counts": dict.fromkeys(gfv.COUNTS, 0)})


def test_a_failed_app_is_tried_again_after_exactly_three_hours_with_the_kind_cleared_by_a_good_run(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World())
    aid, calls, mode = apps[0]["app_id"], [], ["boom"]

    def step(ga, pr, store, steps, main, cc, today, now, tz, tally=None, after=None):
        calls.append(now)
        if mode[0] == "boom":
            raise RuntimeError("HTTP 403 secret detail")
        return mode[0]
    _stub(monkeypatch, step)
    go = lambda h: gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW + timedelta(hours=h), workers=1)
    assert go(0)["apps"] == {aid: "failed"}
    st = gfv.load_state(str(tmp_path))["fetch"][aid]
    assert st["fail"] == "auth" and st["last_try"] == NOW_ISO and "last_ok" not in st
    assert "403" not in json.dumps(gfv.load_state(str(tmp_path)))                       # the kind only, never the message
    mode[0] = "fetched"
    assert go(2.99)["apps"] == {aid: "failed"} and len(calls) == 1
    assert go(3)["apps"] == {aid: "fetched"} and len(calls) == 2
    st = gfv.load_state(str(tmp_path))["fetch"][aid]
    assert st["fail"] is None and st["last_ok"] == "2026-10-20T09:00:00Z"
    mode[0] = "fresh"
    assert go(3.02)["apps"] == {aid: "fresh"} and len(calls) == 3                       # no fail: never held back
    st = gfv.load_state(str(tmp_path))["fetch"][aid]
    assert st["last_ok"] == "2026-10-20T09:00:00Z" and st["last_try"] == "2026-10-20T09:01:12Z"      # last_ok: fetched only


def test_a_quota_stop_defers_the_rest_of_the_property_and_the_flag_goes_with_the_next_good_run(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(), n_apps=2)
    seen, mode = [], ["stop"]

    def step(ga, pr, store, steps, main, cc, today, now, tz, tally=None, after=None):
        seen.append(main["app_id"])
        if mode[0] == "stop":
            pr["stop"] = "quota_low"
            raise gf.Stop("quota_low")
        return "fresh"
    _stub(monkeypatch, step)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert seen == [apps[0]["app_id"]] and set(out["apps"].values()) == {"deferred"} and out["counts"]["deferred"] == 2
    st = gfv.load_state(str(tmp_path))["fetch"]
    assert all(st[a["app_id"]]["deferred"] is True for a in apps)
    mode[0] = "go"
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW + timedelta(hours=1), workers=1)
    assert set(out["apps"].values()) == {"fresh"} and not any("deferred" in v for v in gfv.load_state(str(tmp_path))["fetch"].values())


def test_the_clock_past_the_default_budget_of_120_s_defers_every_app_before_any_call(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(), n_apps=2)
    seen = []
    _stub(monkeypatch, lambda ga, pr, store, steps, main, *r: seen.append(1) or "fresh")

    def clock_at(x):
        ticks = []
        return lambda: ticks.append(1) or (0 if len(ticks) == 1 else x)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, clock=clock_at(120), workers=1)
    assert seen == [] and set(out["apps"].values()) == {"deferred"} and out["counts"]["calls"] == 0
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, clock=clock_at(119.9), workers=1)
    assert len(seen) == 2 and set(out["apps"].values()) == {"fresh"} and gfv.BUDGET_SEC == 120
    seen.clear()
    assert gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, clock=clock_at(10), budget=10, workers=1)["apps"] and seen == []


def test_no_token_for_the_owner_fails_with_auth_an_app_without_a_route_or_a_twin_is_not_run(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(), n_apps=1)
    apps += [{"app_id": "twin", "package": "pkg.a0", "same_as": "x"}, {"app_id": "norte", "package": "pkg.none"}]
    _stub(monkeypatch, lambda *a: pytest.fail("no token: no call"))
    monkeypatch.setattr(gfv.ga4_probe, "owner_tokens", lambda env: ([], None))
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["apps"] == {apps[0]["app_id"]: "failed"} and out["counts"]["selected"] == 2 and out["counts"]["failed"] == 1
    assert gfv.load_state(str(tmp_path))["fetch"][apps[0]["app_id"]]["fail"] == "auth"
    monkeypatch.setattr(gfv.ga4_probe, "owner_tokens", lambda env: ([("o", "rt")], None))
    monkeypatch.setattr(gfv.ga4, "access_token", lambda *a: 1 / 0)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW + timedelta(hours=4), workers=1)
    assert out["apps"] == {apps[0]["app_id"]: "failed"}
    main = gf.store_path(str(tmp_path), apps[0]["app_id"])
    write_json_gz_stable(main, dict(mkmain(5), steps={"splash": "SplashScreen"}, v=gf.STORE_V))        # no Home step either
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW + timedelta(hours=8), workers=1)
    assert out["apps"] == {apps[0]["app_id"]: "no_steps"} and out["counts"]["no_steps"] == 1


def test_the_day_is_the_properties_own_main_store_first_then_the_routes_then_utc(tmp_path, monkeypatch):
    now, seen = datetime(2026, 10, 19, 22, 30, tzinfo=timezone.utc), []
    _stub(monkeypatch, lambda ga, pr, store, steps, main, cc, today, n, tz: seen.append((today, tz)) or "fresh")
    for i, (main_tz, route_tz, want) in enumerate((("Asia/Kolkata", "America/Los_Angeles", (date(2026, 10, 20), "Asia/Kolkata")),
                                                   (None, "America/Los_Angeles", (date(2026, 10, 19), "America/Los_Angeles")),
                                                   (None, None, (date(2026, 10, 19), "UTC")))):
        d = tmp_path / str(i)
        apps = _data_dir(d, monkeypatch, World(), main_tz=main_tz, tz_state={"P1": route_tz} if route_tz else {})
        gfv.refresh_all(CFG, str(d), apps, now=now, workers=1)
        assert seen[-1] == want, i


def test_the_max_calls_the_clock_and_the_workers_reach_the_app_and_the_pool(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World())
    made, pools = [], []

    class Rec(gf.App):
        def __init__(self, *a, **k):
            made.append(k)
            super().__init__(*a, **k)

    class Pool(gfv.ThreadPoolExecutor):
        def __init__(self, max_workers=None, **k):
            pools.append(max_workers)
            super().__init__(max_workers=max_workers, **k)
    _stub(monkeypatch, lambda *a: "fresh")
    monkeypatch.setattr(gfv.gf, "App", Rec)
    monkeypatch.setattr(gfv, "ThreadPoolExecutor", Pool)
    monkeypatch.delenv("GA4_FIRSTOPEN_VER_WORKERS", raising=False)
    gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW)
    assert made[0]["max_calls"] == 20 and callable(made[0]["over"]) and pools == [10]
    for env, want in (("3", 3), ("x", 10), ("", 10), ("0", 1)):
        monkeypatch.setenv("GA4_FIRSTOPEN_VER_WORKERS", env)
        assert gfv._workers() == want
    monkeypatch.setenv("GA4_FIRSTOPEN_VER_WORKERS", "4")
    gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW)
    assert pools[-1] == 4


def test_the_store_is_written_when_a_call_was_made_or_a_day_was_made_not_final_and_not_otherwise(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(), cc=False)
    aid = apps[0]["app_id"]
    path = gfv.store_path(str(tmp_path), aid)
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["apps"] == {aid: "fresh"} and not os.path.exists(path)                   # no call, nothing changed
    write_json_gz_stable(fc.store_path(str(tmp_path), aid), dict(mkcc(10), app_id=aid))
    write_json_gz_stable(path, dict(fs(), app_id=aid, **{"days": {k: dict(v, fin=True) for k, v in fs()["days"].items()}}))
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["apps"] == {aid: "fresh"} and out["counts"]["calls"] == 0 and out["counts"]["days"] == 0
    s = gfv.load_store(path)
    assert s["days"][iso(1)]["fin"] is False and s["days"][iso(gfv.FINAL_LAG)]["fin"] is True      # written for that alone


def test_new_days_are_the_days_this_run_added_a_young_empty_answer_is_none_of_them(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World())
    aid = apps[0]["app_id"]
    days = {k: v for k, v in fs()["days"].items() if k != iso(1)}
    write_json_gz_stable(gfv.store_path(str(tmp_path), aid), {"v": 1, "days": days})
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["counts"]["days"] == 1 and len(gfv.load_store(gfv.store_path(str(tmp_path), aid))["days"]) == 10
    tmp2 = tmp_path / "e"
    apps = _data_dir(tmp2, monkeypatch, World(empty={dt(1)}))
    write_json_gz_stable(gfv.store_path(str(tmp2), aid), {"v": 1, "days": days})
    out = gfv.refresh_all(CFG, str(tmp2), apps, now=NOW, workers=1)
    assert out["counts"]["days"] == 0 and out["counts"]["calls"] == 1 and out["apps"] == {aid: "fresh"}
    assert gfv.load_store(gfv.store_path(str(tmp2), aid))["days"][iso(1)]["why"] == "young"


def test_the_stored_file_carries_its_identity_is_named_by_the_file_key_and_the_log_line_keeps_the_counts_in_order(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World())
    aid = apps[0]["app_id"]
    gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    path = os.path.join(str(tmp_path), "ga4_firstopen_ver", gu.file_key(aid) + ".json.gz")
    assert gfv.store_path(str(tmp_path), aid) == path and os.path.exists(path)
    s = gfv.load_store(path)
    assert s["package"] == "pkg.a0" and s["time_zone"] == "UTC" and s["v"] == gfv.STORE_V
    assert gfv.load_state(str(tmp_path))["fetch"][aid]["key"] == gu.file_key(aid)
    c = dict(selected=1, fetched=2, fresh=3, no_steps=4, failed=5, deferred=6, days=7, no_c=8, held=9, reread=10, calls=11, tokens=12, rehome=13, old=14)
    assert gfv.log_line({"counts": c}) == ("ga4 first open by version: apps 1, fetched 2, fresh 3, no screens 4, failed 5, deferred 6, "
                                          "new days 7, no countries 8, held 9, short read again 10, calls 11, tokens 12, home re-read 13, old method left 14")


def test_a_store_of_another_version_a_corrupt_state_and_an_unchanged_state_are_handled(tmp_path):
    d = str(tmp_path)
    p = gfv.store_path(d, "ca-app-pub-1~2")
    assert gfv.load_store(p) is None
    write_json_gz_stable(p, {"v": gfv.STORE_V + 1, "days": {}})
    assert gfv.load_store(p) is None
    write_json_gz_stable(p, {"v": gfv.STORE_V, "days": {}})
    assert gfv.load_store(p) == {"v": gfv.STORE_V, "days": {}}
    fresh = {"v": 1, "fetch": {}}
    assert gfv.load_state(d) == fresh
    sp = os.path.join(d, gfv.DIR, "state.json")
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    for bad in ("{not json", json.dumps({"fetch": []}), json.dumps([1])):
        with open(sp, "w") as f:
            f.write(bad)
        assert gfv.load_state(d) == fresh
    assert gfv.save_state(d, {"v": 1, "fetch": {"a": {}}}) is True and gfv.save_state(d, {"v": 1, "fetch": {"a": {}}}) is False
    assert gfv.load_state(d) == {"v": 1, "fetch": {"a": {}}} and gfv.save_state(d, fresh) is True


def test_the_counts_no_countries_held_and_short_read_again_reach_the_status(tmp_path, monkeypatch):
    apps = _data_dir(tmp_path, monkeypatch, World(step=421))
    aid = apps[0]["app_id"]
    write_json_gz_stable(fc.store_path(str(tmp_path), aid), dict(mkcc_old(40, sg=fc.sig(STEPS, gf.after_of(mkmain(0))), hv=gf.HOME_V), app_id=aid))
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    assert out["counts"]["no_c"] == 1 and out["counts"]["days"] == 1 and out["counts"]["held"] == out["counts"]["reread"] == 0
    tmp2, w = tmp_path / "b", World()
    w.by_day[dt(5)] = {"1.0": (30, 25, 10)}
    apps = _data_dir(tmp2, monkeypatch, w)
    write_json_gz_stable(gfv.store_path(str(tmp2), aid), fs(put={5: rec_of({"1.0": (100, 90, 50)}, fin=False),
                                                                8: rec_of({"1.0": (100, 90, 50)})}))
    out = gfv.refresh_all(CFG, str(tmp2), apps, now=NOW, workers=1)
    assert out["counts"]["held"] == 1 and out["counts"]["reread"] == 1 and out["counts"]["no_c"] == 0
    assert out["counts"]["days"] == 0 and out["apps"] == {aid: "fetched"}


# ── step B2: the last mutation gaps ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("age", [gfv.FINAL_LAG, 20])
def test_a_small_unfinal_day_GA4_now_answers_empty_stays_held_never_overwritten_by_a_young_stub(age):
    store = {"v": 1, "days": {iso(age): rec_of({"1.0": (10, 8, 5)}, fin=False)}}
    tally = {}
    run(World(empty={dt(age)}), store=store, cc=mkcc(age + 1), tally=tally)
    r = store["days"][iso(age)]
    assert r["ho"] == 1 and r["fin"] is True and r["h"] == {"1.0": [10, 8, 5]} and "none" not in r and tally["held"] == 1


def test_a_young_stub_is_never_better_than_a_held_day_even_one_of_1_user_per_part_and_the_short_reread_keeps_it():
    held = rec_of({"1.0": (1, 1, 1)}, ho=1)
    stub = {"none": True, "why": "young", "at": NOW_ISO}
    assert not gfv.better(stub, held) and not gfv.better({"none": True, "why": "ga4"}, held)
    store = {"v": 1, "days": {iso(5): held}}
    tally = {}
    run(World(empty={dt(5)}), store=store, cc=mkcc(10), tally=tally)
    r = store["days"][iso(5)]
    assert r["h"] == {"1.0": [1, 1, 1]} and r["rr"] == 1 and r["ho"] == 1 and "none" not in r and tally["reread"] == 1


def test_better_takes_an_answer_above_the_day_but_within_noise_of_the_most_it_ever_held():
    r = lambda p, **kw: rec_of({"1.0": p}, **kw)
    old = r((1000, 900, 500), pm=[1200, 900, 500])
    assert gfv.better(r((1190, 900, 500)), old) and not gfv.better(r((1170, 900, 500)), old)   # 2 % under the pm 1,200


def test_a_first_day_that_answers_empty_with_real_tokens_far_above_the_run_budget_leaves_the_second_day_deferred():
    empty = {dt(n) for n in range(1, 11)}
    res, ga, store = run(World(empty=empty, step=gfv.TOKENS_RUN * 2), cc=mkcc(10))
    assert res == "deferred" and ga.calls == 1 and len(store["days"]) == 1
    assert next(iter(store["days"].values()))["why"] == "young"


def test_split_keeps_a_version_that_has_only_splash_users():
    assert gfv.split(_table([(1, "splash", "9.9", 5)], "appVersion"))[0] == {"9.9": [0, 5, 0]}


# ══ the Home "past the steps" (17 Dec 2026): the alternating Home funnel, hv 2, the re-read of the days read before ═══
AFTER = ["LangScreen", "IntroScreen"]               # the app's step screens (gf.after_of)
SG_NEW = fc.sig(STEPS, AFTER)
ALT_NAMES = ["first_open", "splash", "home1", "step1", "home2", "step2", "home3", "step3", "home4"]


def _alt_dates(ga):
    """The days of the alternating Home calls (by version, no country filter) in call order."""
    return [b["dateRanges"][0]["startDate"] for b in ga.bodies if len(b["funnel"]["steps"]) == 9
            and b["funnelBreakdown"]["breakdownDimension"]["name"] == "appVersion"]


def old_days(*backs, **kw):
    return {n: rec_of(VERS, hv=None, **kw) for n in backs}


def test_the_home_funnel_alternates_with_step_screens_extra_steps_and_the_plain_app_stay_as_they_were():
    d = dt(3)
    plain = gf.funnel_body("SplashScreen", "HomeScreen", d, d, "appVersion")
    assert gfv.version_body(STEPS, "home", d) == plain == gfv.version_body(STEPS, "home", d, []) == gfv.version_body(STEPS, "home", d, None)
    b = gfv.version_body(STEPS, "home", d, AFTER)
    assert b == gf.funnel_body("SplashScreen", "HomeScreen", d, d, "appVersion", after=AFTER)
    assert [s["name"] for s in b["funnel"]["steps"]] == ALT_NAMES and b["funnelBreakdown"]["breakdownDimension"]["name"] == "appVersion"
    assert gfv.version_body(STEPS, "language", d, AFTER) == gfv.version_body(STEPS, "language", d)      # an extra step's funnel never does
    assert len(gfv.version_body(STEPS, "intro", d, AFTER)["funnel"]["steps"]) == 3
    g = gfv.country_group_body(STEPS, d, ["BB", "AA"], "2.0", AFTER)
    ex = g["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"]
    assert [s["name"] for s in g["funnel"]["steps"]] == ALT_NAMES and g["funnelBreakdown"]["breakdownDimension"]["name"] == "countryId"
    assert ex[1]["funnelFieldFilter"]["inListFilter"] == {"values": ["AA", "BB"]} and ex[2]["funnelFieldFilter"]["stringFilter"]["value"] == "2.0"
    ex.pop()                                                    # (minus the version filter: the country fetch's own body)
    assert g == fc.group_body(STEPS, d, ["BB", "AA"], AFTER)
    assert len(gfv.country_group_body(STEPS, d, ["AA"], "2.0")["funnel"]["steps"]) == 3
    assert gfv.country_group_body(STEPS, d, ["AA"], "2.0", []) == gfv.country_group_body(STEPS, d, ["AA"], "2.0")


def test_split_reads_both_shapes_the_alternating_one_gives_the_users_who_end_on_the_home_the_total_row_the_same_way():
    cols = {"1.0": [100, 90, 80, 30, 25, 5, 4, 0, 0], "2.0": [50, 40, 30, 0, 0, 0, 0, 0, 0]}
    cols[fc.RT] = [sum(c[i] for c in cols.values()) for i in range(9)]
    rows = [(i, n, k, c[i]) for k, c in cols.items() for i, n in enumerate(ALT_NAMES)]
    j = _table(rows, "appVersion")
    j["funnelTable"]["metadata"] = {"samplingMetadatas": [{"samplesReadCount": "1", "samplingSpaceSize": "4"}]}
    h, rt, smp = gfv.split(j)
    assert h == {"1.0": [100, 90, (80 - 30) + (25 - 5) + 4], "2.0": [50, 40, 30]} and smp == 0.25
    assert rt == [150, 130, 74 + 30]                                # (RT's own row, same formula)
    gf.clamps(reset=True)
    h, _, _ = gfv.split(_table([(0, "first_open", "x", 10), (1, "splash", "x", 9), (2, "home1", "x", 5), (3, "step1", "x", 8)],
                               "appVersion"))
    assert h == {"x": [10, 9, 0]} and gf.clamps(reset=True) == 1    # (kam data: never below 0, and counted)
    t3 = _table([(i, s, "1.0", v) for i, (s, v) in enumerate((("first_open", 10), ("splash", 9), ("step", 7)))], "appVersion")
    assert gfv.split(t3) == ({"1.0": [10, 9, 7]}, [0, 0, 0], None)


def test_a_day_read_with_step_screens_alternates_in_the_home_and_country_calls_not_in_the_step_calls_and_carries_hv_and_sg():
    ga, d = FakeGa(World()), dt(5)
    rec = gfv.read_day(ga, prop(), STEPS, d, ["language"], ["AA", "BB"], TODAY, "now", after=AFTER)
    assert rec["hv"] == gf.HOME_V == 2 and rec["sg"] == SG_NEW != fc.sig(STEPS)
    assert rec["h"] == {k: list(v) for k, v in VERS.items()} and set(rec["c"]) == {"1.0", "2.0"} and rec["c"]["1.0"]["AA"] == [30, 25, 12]
    n = [len(b["funnel"]["steps"]) for b in ga.bodies]
    assert n == [9, 3, 9, 9]                                    # Home (alternating), the language step, 2 main versions' groups
    rec = gfv.read_day(FakeGa(World()), prop(), PLAIN, d, [], [], TODAY, "now")
    assert rec["hv"] == 2 and rec["sg"] == fc.sig(PLAIN) == fc.sig(PLAIN, [])      # no step screens: the old signature


def test_reread_due_is_newest_first_final_in_the_run_with_fewer_than_rs_max_tries_and_refresh_hours_apart():
    L = gfv.FINAL_LAG
    days = {iso(n): rec_of(VERS, hv=None) for n in range(L - 1, L + 8)}
    days[iso(L + 1)] = rec_of(VERS)                                                 # on the new method
    days[iso(L + 2)] = rec_of(VERS, hv=None, rs=gfv.RS_MAX)                         # tried RS_MAX times
    days[iso(L + 3)] = rec_of(VERS, hv=None, rs=1, rsat=hrs(gfv.REFRESH_HOURS - 0.1))     # tried a little under 6 h ago
    days[iso(L + 4)] = rec_of(VERS, hv=None, rs=1, rsat=hrs(gfv.REFRESH_HOURS))           # exactly 6 h ago: due
    days[iso(L + 5)] = {"none": True, "why": "young", "at": NOW_ISO}
    days[iso(L + 6)] = {"none": True, "why": "ga4", "n": 2, "fin": True, "at": NOW_ISO}
    store, frm = {"v": 1, "days": days}, dt(L + 7)
    got = gfv.reread_due(store, STEPS, frm, TODAY, NOW, AFTER)
    assert got == [dt(L), dt(L + 4), dt(L + 7)] and got == sorted(got, reverse=True)       # (L − 1 is not final yet)
    assert gfv.reread_due(store, STEPS, dt(L + 4), TODAY, NOW, AFTER) == [dt(L), dt(L + 4)]        # nothing before the run's first day
    assert gfv.reread_due(store, STEPS, frm, TODAY, NOW, []) == gfv.reread_due(store, STEPS, frm, TODAY, NOW, None) == []
    assert gfv.old_left(store, AFTER) == 6 and gfv.old_left(store, []) == 0 and gfv.old_left(None, AFTER) == 0


def test_a_day_read_with_other_splash_or_home_classes_is_never_due_for_a_re_read():
    L = gfv.FINAL_LAG
    other = fc.sig({"splash": "SplashScreen", "home": "OldHomeScreen"})
    assert other != fc.sig(STEPS)
    days = {iso(L): rec_of(VERS, hv=None), iso(L + 1): rec_of(VERS, hv=None, sg=other)}
    assert gfv.reread_due({"v": 1, "days": days}, STEPS, dt(L + 1), TODAY, NOW, AFTER) == [dt(L)]


def test_the_old_days_are_read_again_after_every_normal_read_newest_first_and_replaced_by_the_new_method():
    L = gfv.FINAL_LAG
    store = fs(skip=(2,), put=old_days(L, L + 1, L + 2))
    tally = {}
    res, ga, store = run(World(), store=store, cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER, tally=tally)
    assert res == "fetched" and _alt_dates(ga) == [iso(2), iso(L), iso(L + 1), iso(L + 2)]    # the missing day first
    assert tally["rehome"] == 3 and gfv.old_left(store, AFTER) == 0
    for n in (L, L + 1, L + 2):
        r = store["days"][iso(n)]
        assert r["hv"] == 2 and r["sg"] == SG_NEW and "rs" not in r and "ho" not in r and r["at"] == NOW_ISO
    assert store["days"][iso(2)]["hv"] == 2 and store["days"][iso(2)]["sg"] == SG_NEW
    res, ga, store = run(World(), store=store, cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER)   # nothing left: nothing asked
    assert res == "fresh" and ga.calls == 0


def test_an_app_without_step_screens_is_never_read_again_for_the_missing_hv():
    res, ga, store = run(World(), store=fs(put=old_days(5, 6)), cc=mkcc(10), after=None)
    assert res == "fresh" and ga.calls == 0 and "hv" not in store["days"][iso(5)]
    res, ga, store = run(World(), store=fs(put=old_days(5, 6)), cc=mkcc(10), after=[])
    assert res == "fresh" and ga.calls == 0


def test_the_re_reads_stay_inside_the_runs_token_budget_and_call_cap(monkeypatch):
    L = gfv.FINAL_LAG
    put = old_days(L, L + 1, L + 2)
    res, ga, store = run(World(step=500), store=fs(put=put), cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER)   # 3 calls × 500 a day
    assert res == "fetched" and ga.tok == 1500 and gfv.old_left(store, AFTER) == 2          # a second day (3000) does not fit 2100
    assert "hv" in store["days"][iso(L)] and "hv" not in store["days"][iso(L + 1)]            # … the newest went first
    monkeypatch.setattr(gfv, "MAX_CALLS", 3)
    res, ga, store = run(World(), store=fs(put=put), cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER)
    assert ga.calls == 3 and gfv.old_left(store, AFTER) == 2


def test_the_re_reads_wait_while_an_hourly_quota_bucket_is_under_75_percent_normal_reads_go_on():
    L = gfv.FINAL_LAG
    low = {"tokensPerHour": {"consumed": 20000, "remaining": 20000}}           # 50 % left of 40,000
    ok = {"tokensPerHour": {"consumed": 8000, "remaining": 32000}}              # 80 %
    res, ga, store = run(World(), store=fs(skip=(2,), put=old_days(L)), cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER, pr=prop(quota=low))
    assert res == "fetched" and _alt_dates(ga) == [iso(2)] and gfv.old_left(store, AFTER) == 1
    low = {"tokensPerProjectPerHour": {"consumed": 4000, "remaining": 9000}}   # 69 % of 13,000
    res, ga, store = run(World(), store=fs(put=old_days(L)), cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER, pr=prop(quota=low))
    assert res == "fresh" and ga.calls == 0
    res, ga, store = run(World(), store=fs(put=old_days(L)), cc=mkcc(10, sg=SG_NEW, hv=2), after=AFTER, pr=prop(quota=ok))
    assert res == "fetched" and _alt_dates(ga) == [iso(L)]


def test_a_re_read_GA4_answers_empty_or_collapsed_or_shorter_than_the_old_one_keeps_the_old_day_with_its_try_never_held():
    L = gfv.FINAL_LAG
    cc = mkcc(10, sg=SG_NEW, hv=2)                                              # (the country store's first opens: 300 a day)
    for how in ("empty", "collapsed", "short"):
        w = World()
        old = rec_of({"1.0": (200, 150, 80)} if how == "short" else VERS, hv=None)
        if how == "empty":
            w.empty.add(dt(L))
        elif how == "collapsed":
            w.by_day[dt(L)] = {"1.0": (30, 25, 10)}                             # under half of the old day
        else:
            w.by_day[dt(L)] = {"1.0": (120, 100, 60)}                           # not collapsed (≥ 100), under half of 300, old was not
        tally = {}
        res, ga, store = run(w, store=fs(put={L: old}), cc=cc, after=AFTER, tally=tally)
        assert store["days"][iso(L)] == dict(old, rs=1, rsat=NOW_ISO), how
        assert tally["rehome"] == 1 and res == "fetched" and "ho" not in store["days"][iso(L)]
    old = rec_of({"1.0": (100, 90, 50)}, hv=None)                               # any other answer replaces it
    res, ga, store = run(World(), store=fs(put={L: old}), cc=cc, after=AFTER)
    assert store["days"][iso(L)]["hv"] == 2 and store["days"][iso(L)]["h"] == {k: list(v) for k, v in VERS.items()}


def test_a_kept_old_day_is_tried_rs_max_times_refresh_hours_apart_and_then_left_as_it_is():
    L, w = gfv.FINAL_LAG, World(empty={dt(gfv.FINAL_LAG)})
    cc, store = mkcc(10, sg=SG_NEW, hv=2), fs(put=old_days(L))
    seen = []
    for h in (0, gfv.REFRESH_HOURS - 0.5, gfv.REFRESH_HOURS, 2 * gfv.REFRESH_HOURS, 3 * gfv.REFRESH_HOURS):
        res, ga, store = run(w, store=store, cc=cc, after=AFTER, now=NOW + timedelta(hours=h))
        seen.append((ga.calls > 0, store["days"][iso(L)].get("rs")))
    assert seen == [(True, 1), (False, 1), (True, 2), (False, 2), (False, 2)]
    assert "hv" not in store["days"][iso(L)] and "ho" not in store["days"][iso(L)] and gfv.old_left(store, AFTER) == 1


def test_run_from_skips_a_country_day_kept_on_the_old_method_but_stops_at_one_still_to_be_read_again():
    S = "newsg"
    cc = mkcc(9, sg=S, hv=2)
    cc["days"].update({iso(n): dict(cc["days"][iso(0)], sg="old", hv=None, rs=gfv.RS_MAX) for n in (10, 11)})
    cc["days"].update({iso(n): dict(cc["days"][iso(0)]) for n in (12, 13)})
    assert not cc["days"][iso(10)]["hv"] and gfv.run_from(cc, S) == dt(13)           # kept old: like a "none" day
    cc["days"][iso(11)]["rs"] = gfv.RS_MAX - 1
    assert gfv.run_from(cc, S) == dt(9)                                              # one more try to come: the run stops there
    del cc["days"][iso(11)]["rs"]
    assert gfv.run_from(cc, S) == dt(9)
    cc["days"][iso(11)].update(rs=gfv.RS_MAX, hv=2)                                  # on the new method but under other screens
    assert gfv.run_from(cc, S) == dt(9)
    newest = {"days": {iso(0): dict(cc["days"][iso(9)], sg="old", hv=None, rs=gfv.RS_MAX)}}
    assert gfv.run_from(newest, S) is None                                           # (a kept-old day never starts the run)
    # a plain app (no step screens): nothing changes — the old signature and the old rule
    plain = mkcc(9, sg=fc.sig(PLAIN))
    assert gfv.run_from(plain, fc.sig(PLAIN, [])) == dt(9)


def test_step_app_follows_the_country_store_under_the_new_signature_old_country_days_make_the_run_wait():
    old_cc = mkcc(10)                                                               # every day on the old method (sg without after)
    res, ga, store = run(World(), store=fs(put=old_days(5)), cc=old_cc, after=AFTER)
    assert res == "fresh" and ga.calls == 0 and "hv" not in store["days"][iso(5)]


def test_refresh_all_reads_the_old_days_again_counts_them_and_counts_those_of_an_app_it_did_not_read(tmp_path, monkeypatch):
    L = gfv.FINAL_LAG
    apps = _data_dir(tmp_path, monkeypatch, World(step=3), n_apps=2)
    a0, a1 = [a["app_id"] for a in apps]
    for aid in (a0, a1):
        write_json_gz_stable(gfv.store_path(str(tmp_path), aid), dict(fs(put=old_days(L, L + 1, L + 2)), app_id=aid))
    gfv.save_state(str(tmp_path), {"v": 1, "fetch": {a1: {"fail": "auth", "last_try": NOW_ISO}}})     # a1 waits its retry
    out = gfv.refresh_all(CFG, str(tmp_path), apps, now=NOW, workers=1)
    c = out["counts"]
    assert out["apps"] == {a0: "fetched", a1: "failed"} and c["rehome"] == 3 and c["old"] == 3        # a1's 3 old days stay counted
    s = gfv.load_store(gfv.store_path(str(tmp_path), a0))
    assert all(s["days"][iso(n)]["hv"] == 2 and s["days"][iso(n)]["sg"] == SG_NEW for n in (L, L + 1, L + 2))
    assert gfv.log_line(out).endswith("home re-read 3, old method left 3")
