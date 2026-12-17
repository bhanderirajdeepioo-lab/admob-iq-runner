"""First open build, Home past the steps: tests added after a mutation run over the change (each pins a branch the other
suites left open — a flipped operator / dropped guard there survived). Synthetic data only (public repo)."""
import gzip
import json
import os
from datetime import date, timedelta

import pytest

from admob_iq import firstopen_build as fb
from admob_iq.db import write_json_gz_stable
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc
from tests.test_firstopen_exact import AID, STEPS, _cc, _main, _run

STEPS_0 = {"splash": "SplashActivity", "home": "MainActivity"}
LAST = date(2026, 10, 11)


@pytest.fixture
def data(tmp_path):
    d = str(tmp_path / "data")
    os.makedirs(os.path.join(d, gf.DIR))
    os.makedirs(os.path.join(d, fc.DIR))
    return d


def _store_edit(data, fn):
    st = gf.load_store(gf.store_path(data, AID))
    fn(st)
    write_json_gz_stable(gf.store_path(data, AID), st)


# ── _hv / _homes ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_only_a_record_of_the_current_method_version_has_a_home():
    assert fb._hv({"hv": gf.HOME_V}) and not fb._hv({"hv": gf.HOME_V - 1}) and not fb._hv({}) and not fb._hv(None)


def test_homes_in_each_mode_and_whether_the_day_is_nulled():
    rec = {"home": 5, "home_any": 6, "h1": 3, "ha1": 4, "hv": gf.HOME_V}
    assert fb._homes(rec, [], False) == (5, 6, False) and fb._homes(rec, [], True) == (5, 6, False)   # no step: as stored
    assert fb._homes(rec, ["X"], True) == (3, 4, False)                                  # OLD mode: the first-Home counts
    assert fb._homes({"home": 5, "home_any": 6}, ["X"], True) == (5, 6, False)           # (a record with none: as stored)
    assert fb._homes(rec, ["X"], False) == (5, 6, False)                                 # NEW mode: the new method's own
    assert fb._homes({"home": 5, "home_any": 6, "h1": 3}, ["X"], False) == (None, None, True)   # any other: none


# ── the day rows ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_an_app_without_a_step_keeps_a_missing_home_as_0_and_a_missing_home_any_as_none(tmp_path, data):
    _main(data, steps=STEPS_0)
    _store_edit(data, lambda st: (st["days"]["2026-09-01"].pop("home_any"), st["days"]["2026-09-02"].pop("home")))
    x, rows, line = _run(tmp_path, {"firstopen_exact": False})
    assert rows["2026-09-01"][3] == 600 and rows["2026-09-01"][5] is None            # (no Home any: a gap, never a 0)
    assert rows["2026-09-02"][3] == 0 and rows["2026-09-02"][5] == 600               # (no Home: the old 0)


def test_an_old_method_day_the_country_store_swaps_keeps_its_splash_any_and_has_no_home_any(tmp_path, data):
    _main(data)
    _store_edit(data, lambda st: st["days"]["2026-10-04"].pop("hv"))
    _cc(data)
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-04"][1:4] == [1020, 1000, 600] and rows["2026-10-04"][4] == 1000 and rows["2026-10-04"][5] is None


# ── exact counts: which main record's Home judges the country day ───────────────────────────────────────────────────
def test_a_record_with_no_method_marker_of_its_own_takes_no_country_day_that_has_none_either(tmp_path, data):
    _main(data)
    _store_edit(data, lambda st: st["days"]["2026-10-05"].pop("sg"))
    _cc(data, days=["2026-10-05"], sg=None)
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 0 and rows["2026-10-05"][1:4] == [1100, 1000, 900]


def test_the_collapse_judge_uses_the_home_the_page_shows_in_new_mode(tmp_path, data):
    """Home 900 of 1000 (the page's), home_any 100, first Home 100: a country Home of 300 is a collapse against 90 %,
    not against the 10 % of the other two."""
    _main(data)
    _store_edit(data, lambda st: st["days"]["2026-10-05"].update(home_any=100, h1=100))
    _cc(data, days=["2026-10-05"], t=[1020, 1000, 300])
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 0


def test_the_collapse_judge_uses_the_first_home_in_old_mode(tmp_path, data):
    """While the store re-reads, the page shows the first Home (200 of 1000): a country Home of 300 is no collapse."""
    _main(data)
    _store_edit(data, lambda st: (st["days"]["2026-10-05"].update(h1=200), st.update(rehome={"next": "2026-10-12"})))
    _cc(data, days=["2026-10-05"], t=[1020, 1000, 300], sg=fc.sig(STEPS))
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 1 and rows["2026-10-05"][1:4] == [1020, 1000, 300]


# ── summarize ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _row(day, fo=1100, sp=1000, home=800, spa=900, ha=700):
    return [day.isoformat(), fo, sp, home, spa, ha, None, None, None, None]


def _days(n):
    return [LAST - timedelta(days=n - 1 - i) for i in range(n)]


def test_35_final_days_with_a_home_are_enough_and_34_are_too_early():
    ok = fb.summarize("A", "a", [_row(d) for d in _days(35)], LAST.isoformat())
    assert ok["status"] == "Normal" and ok["final_days"] == 35
    short = fb.summarize("A", "a", [_row(d) for d in _days(34)], LAST.isoformat())
    assert short["status"] == "Too early" and short["final_days"] == 34


def test_the_status_waits_for_a_busy_enough_usual_period_too():
    rows = [_row(d, sp=100 if i >= 28 else 10, home=80 if i >= 28 else 8) for i, d in enumerate(_days(35))]
    x = fb.summarize("A", "a", rows, LAST.isoformat())
    assert x["status"] == "N/A" and x["why"] == "low data"


def test_a_day_with_no_home_is_left_out_of_the_home_shares_only():
    """Last 3 days of the week and 8 of the 28 before have no Home: the Home shares count the days with one; "opened"
    (Splash ÷ first opens) is every day's, as before."""
    rows = []
    for i, d in enumerate(_days(35)):
        none = 32 <= i or 4 <= i < 12
        rows.append(_row(d, home=None if none else 800, ha=None if none else 700))
    x = fb.summarize("A", "a", rows, LAST.isoformat())
    assert x["s2h"] == 0.8 and x["usual"] == 0.8
    assert x["s2h_any"] == round(700 / 900, 6)                       # Home any ÷ Splash any of the days with a Home any
    assert x["opened"] == round(1000 / 1100, 6) and x["opened_usual"] == round(1000 / 1100, 6)
    assert x["final_days"] == 24


# ── the country file ────────────────────────────────────────────────────────────────────────────────────────────────
def _cc_rec(c, t, hv=True, smp=None):
    return dict({"c": c, "t": t, "smp": smp, "fin": True, "sg": "s", "at": "x"}, **({"hv": gf.HOME_V} if hv else {}))


def _cc_store(days):
    return {"days": {d: r for d, r in days.items()}}


def _stretch(n, rec_of):
    return {(LAST - timedelta(days=n - 1 - i)).isoformat(): rec_of(i) for i in range(n)}


def test_cc_days_old_method_day_has_a_null_home_but_keeps_its_sample_share():
    st = _cc_store({"2026-10-01": _cc_rec({"XA": [9, 7, 5]}, [10, 8, 6], hv=False, smp=0.5)})
    assert fb.cc_days(st, after=True) == [["2026-10-01", 10, 8, None, 0.5, {"XA": [9, 7, None]}]]
    assert fb.cc_days(st) == [["2026-10-01", 10, 8, 6, 0.5, {"XA": [9, 7, 5]}]]          # no step screen: as stored
    new = _cc_store({"2026-10-01": _cc_rec({"XA": [9, 7, 5]}, [10, 8, 6], hv=True, smp=0.5)})
    assert fb.cc_days(new, after=True) == [["2026-10-01", 10, 8, 6, 0.5, {"XA": [9, 7, 5]}]]  # read the new way: its Home
    assert fb.cc_days(new, after=True, old=True) == [["2026-10-01", 10, 8, None, 0.5, {"XA": [9, 7, None]}]]   # page OLD
    assert fb.cc_days(new, old=True) == [["2026-10-01", 10, 8, 6, 0.5, {"XA": [9, 7, 5]}]]    # (no step screen: never)


def test_unnamed_users_home_share_counts_only_the_days_that_have_a_home():
    """Week: 3 old-method days (no Home) and 4 days of 45 Home of 80 Splash, 40 of 70 named: unnamed = 5 of 10 a day."""
    st = _cc_store(_stretch(14, lambda i: _cc_rec({"XA": [90, 70, 0]}, [200, 150, 0], hv=False) if 7 <= i < 10
                            else _cc_rec({"XA": [90, 70, 40]}, [100, 80, 45])))
    x = fb.build_cc(st, "k", AID, LAST.isoformat(), after=True)["unnamed"]["summary"]
    assert x["s2h"] == 0.5


def test_unnamed_home_share_is_none_when_the_named_countries_hold_more_than_the_total():
    st = _cc_store(_stretch(14, lambda i: _cc_rec({"XA": [90, 70, 40]}, [100, 80, 35])))
    assert fb.build_cc(st, "k", AID, LAST.isoformat())["unnamed"]["summary"]["s2h"] is None


def test_a_country_absent_on_a_day_has_a_home_of_0_only_on_a_day_that_has_a_home():
    def rec(i):
        c = {"XA": [90, 70, 40]}
        if i >= 20 and i != 30:
            c["XB"] = [9, 7, 4]
        return _cc_rec(c, [100, 80, 45], hv=i >= 10)
    body = fb.build_cc(_cc_store(_stretch(40, rec)), "k", AID, LAST.isoformat(), after=True)
    s = {x["cc"]: x for x in body["summary"]}
    assert s["XA"]["final_days"] == 30 and s["XB"]["final_days"] == 30                 # the 30 days with a Home, XB's 0 on one


def test_the_country_file_of_an_app_the_build_did_not_list_has_the_old_days_without_a_home(tmp_path, data):
    """attach_cc with no word on the app's step screens: as an app with none (nothing nulled)."""
    st = {"v": fc.STORE_V, "app_id": AID, "days": _stretch(14, lambda i: _cc_rec({"XA": [9, 7, 5]}, [10, 8, 6], hv=False))}
    write_json_gz_stable(fc.store_path(data, AID), st)
    app = {"key": "k1", "app_id": AID, "final_till": LAST.isoformat(), "days": [[d, 10] for d in st["days"]]}
    out = str(tmp_path / "out")
    os.makedirs(out)
    fb.attach_cc([app], data, out, {})
    with gzip.open(os.path.join(out, fb.cc_file("k1")), "rt", encoding="utf-8") as f:
        body = json.load(f)
    assert all(d[3] == 6 for d in body["days"])
