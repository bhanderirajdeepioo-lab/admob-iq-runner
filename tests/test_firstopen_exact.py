"""🆕 First open tab — EXACT COUNTS (admob_iq.firstopen_build; 17 Nov 2026), on made-up stores: a day the First open store
read SAMPLED takes first_open / splash / home from the country store's exact day (final, unsampled, not held, not short,
the same screens) and says so (x = 1) — the status then from exact numbers; since 14 Dec 2026 also from a country day GA4
read a larger share of (x = that share) and, for a day not final yet, from one read after the day; the summary's "sample"
from the days still sampled, "sample_other" for the steps that stay sampled; every other day as before (an unsampled day,
a country day not final / sampled more / held / gone / collapsed / with other screens / malformed); no or a broken country store: the rows as
before; the switch off: every row and the summary exactly as before; the log line; the settings and the workflow."""
import gzip
import importlib
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq import firstopen_build as fb
from admob_iq.db import write_json_gz_stable
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc
from admob_iq.fetch import ga4_uninstall as gu

NOW = datetime(2026, 10, 13, 6, 0, tzinfo=timezone.utc)
STEPS = {"splash": "SplashActivity", "home": "MainActivity", "language": "LanguageActivity"}
AID = "a~1"
SAMPLED = [(date(2026, 10, 1) + timedelta(days=i)).isoformat() for i in range(11)]     # Oct 1 … 11
EXACT = [1020, 1000, 600]                                       # the country store's day (exact)


_NEW = dict(hv=gf.HOME_V, sg=fc.sig(STEPS, gf.after_of({"steps": STEPS})))     # a record the new code read


def _main(data, sampled=SAMPLED, smp=0.2, steps=STEPS):
    """60 days to 13 Oct: Splash 1000, Home 600 (60 %) — but on the `sampled` days GA4's sampled estimate says Home 900."""
    d0, recs = date(2026, 10, 13) - timedelta(days=59), {}
    for i in range(60):
        d = (d0 + timedelta(days=i)).isoformat()
        s = d in sampled
        h = 900 if s else 600
        recs[d] = dict(first_open=1100 if s else 1020, splash=1000, home=h, splash_any=1000, home_any=h, language=500,
                       hv=gf.HOME_V, sg=fc.sig(steps, gf.after_of({"steps": steps})), **({"sample": smp} if s else {}))
    write_json_gz_stable(gf.store_path(data, AID), {"v": gf.STORE_V, "hv": gf.HOME_V, "app_id": AID, "package": "com.example.a",
                                                     "time_zone": "Asia/Kolkata", "steps": steps, "days": recs})


def _cc(data, days=SAMPLED, t=EXACT, age=3, odd=None, **kw):
    """The country store's records of `days`: unsampled, every user in a named country, read `age` days after the day
    (never after NOW: the newest final day read 2 days after, as a run of NOW reads it) — `kw` changes them; `odd`:
    {D: t} days of their own."""
    recs = {}
    for d in days:
        at = min(date.fromisoformat(d) + timedelta(days=age), NOW.date())
        tt = (odd or {}).get(d, t)
        r = {"c": {"XA": list(tt)} if isinstance(tt, list) else {}, "t": tt if not isinstance(tt, list) else list(tt),
             "smp": None, "fin": (at - date.fromisoformat(d)).days >= 3, "hv": gf.HOME_V,
             "sg": fc.sig(STEPS, gf.after_of({"steps": STEPS})),
             "at": at.isoformat() + "T00:05:00Z"}
        r.update(kw)
        recs[d] = r
    write_json_gz_stable(fc.store_path(data, AID), {"v": fc.STORE_V, "app_id": AID, "days": recs})


def _run(tmp_path, s=None, b=fb):
    data, out = str(tmp_path / "data"), str(tmp_path / "site")
    os.makedirs(out, exist_ok=True)
    assert b.run({}, data, out, {} if s is None else s, now=NOW) == ["/firstopen*"]
    with gzip.open(os.path.join(out, fb.FILE), "rt", encoding="utf-8") as f:
        body = json.load(f)
    rows = {r[0]: r for r in body["apps"][0]["days"]}
    return body["summary"][0], rows, b.pop_line()


@pytest.fixture
def data(tmp_path):
    d = str(tmp_path / "data")
    os.makedirs(os.path.join(d, gf.DIR))
    os.makedirs(os.path.join(d, fc.DIR))
    return d


def test_a_sampled_day_takes_the_country_stores_exact_three(tmp_path, data):
    _main(data)
    _cc(data)
    x, rows, line = _run(tmp_path)
    for d in SAMPLED:
        assert rows[d][1:4] == EXACT and rows[d][fb.XI] == 1 and rows[d][fb.SX] == 0.2   # exact, said so
        assert rows[d][5] == 900 and rows[d][6] == 500                  # the other steps: GA4's (sampled) as they were
    assert rows["2026-09-30"][1:4] == [1020, 1000, 600] and rows["2026-09-30"][fb.XI] == 0
    assert abs(x["s2h"] - 0.6) < 1e-9 and abs(x["usual"] - 0.6) < 1e-9     # the status from exact numbers (sampled:
    assert x["status"] == "Normal"                                  # 0.9 — "Better" by 30 points that never were)
    assert x["sample"] is None and x["sample_other"] == 0.2         # the three exact all week; the rest still sampled
    assert line.endswith(", exact days 11")


def test_without_the_swap_the_sampled_estimate_would_rule_the_status(tmp_path, data):
    _main(data)
    _cc(data)
    x, rows, line = _run(tmp_path, {"firstopen_exact": False})
    assert abs(x["s2h"] - 0.9) < 1e-9 and x["status"] == "Better" and x["sample"] == 0.2


@pytest.mark.parametrize("kw", [{"age": 1}, {"smp": 0.2}, {"smp": 0.1}, {"ho": 1}, {"sg": "other"}, {"none": True},
                                {"t": [1020, 1000]}, {"t": "x"}, {"t": [40, 30, 20], "c": {"XA": [40, 30, 20]}},
                                {"c": {"XA": [500, 500, 300]}}])
def test_only_a_final_unsampled_whole_country_day_with_the_same_screens(tmp_path, data, kw):
    """Read before the day was final here / sampled as much or more / held (an earlier read kept) / other screens / gone / malformed /
    collapsed (far under the First open store's count) / half the first opens in no named country: the row as GA4's
    sampled read had it."""
    _main(data)
    _cc(data, **kw)
    x, rows, line = _run(tmp_path)
    for d in SAMPLED:
        assert rows[d][1:4] == [1100, 1000, 900] and rows[d][fb.XI] == 0
    assert x["sample"] == 0.2 and line.endswith(", exact days 0")


def test_a_country_day_read_with_a_larger_share_is_used_and_says_its_share(tmp_path, data):
    _main(data)
    _cc(data, smp=0.5)
    x, rows, line = _run(tmp_path)
    assert all(rows[d][1:4] == EXACT and rows[d][fb.XI] == 0.5 and rows[d][fb.SX] == 0.2 for d in SAMPLED)
    assert x["status"] == "Normal" and abs(x["s2h"] - 0.6) < 1e-9        # (from the 0.2 read: 0.9, "Better")
    assert x["sample"] == 0.5 and x["sample_other"] == 0.2 and line.endswith(", exact days 11")


def test_a_day_not_final_yet_takes_the_country_read_made_after_it(tmp_path, data, final_days):
    """13 Oct = today, final till 6 Oct. Yesterday's country read: made today, after the day was over: used. Read while
    the day still ran (yesterday's read of yesterday, today's of today), or at the rollback (as before the knob: the day
    would drop back once it turns final): the row as GA4's sampled read had it."""
    b, pin = final_days(7, gf, fc, fb)[2], final_days.pin(gf, fc, fb)[2]
    days = ["2026-10-12", "2026-10-13"]
    _main(data, sampled=days)
    _cc(data, days=days, age=1)                                     # (never after NOW: 13 Oct was read on 13 Oct)
    x, rows, line = _run(tmp_path, b=b)
    assert rows[days[0]][1:4] == EXACT and [rows[d][fb.XI] for d in days] == [1, 0] and rows[days[1]][3] == 900
    x, rows, line = _run(tmp_path, b=pin)
    assert [rows[d][fb.XI] for d in days] == [0, 0]
    _cc(data, days=days, age=0)
    x, rows, line = _run(tmp_path, b=b)
    assert [rows[d][fb.XI] for d in days] == [0, 0] and rows[days[0]][1:4] == [1100, 1000, 900]


def test_an_unsampled_day_is_never_swapped(tmp_path, data):
    _main(data, sampled=[])
    _cc(data, t=[1, 1, 1], c={"XA": [1, 1, 1]})                    # (even a country day far off: never used)
    x, rows, line = _run(tmp_path)
    assert all(r[1:4] == [1020, 1000, 600] and r[fb.XI] == 0 for r in rows.values()) and x["sample"] is None
    assert x["sample_other"] is None


def test_some_days_swapped_the_summary_marks_the_rest(tmp_path, data):
    _main(data)
    _cc(data, days=SAMPLED[:8])                                     # Oct 1 … 8 exact; 9 … 11 still sampled
    x, rows, line = _run(tmp_path)
    assert [rows[d][fb.XI] for d in SAMPLED] == [1] * 8 + [0] * 3 and x["sample"] == 0.2 and x["sample_other"] == 0.2
    assert abs(x["s2h"] - (4 * 600 + 3 * 900) / 7000) < 1e-6        # the week: 4 exact days + 3 sampled (Oct 5 … 11)


def test_no_or_a_broken_country_store_leaves_the_rows_as_they_are(tmp_path, data):
    _main(data)
    x, rows, line = _run(tmp_path)
    assert all(r[fb.XI] == 0 for r in rows.values()) and rows[SAMPLED[0]][1:4] == [1100, 1000, 900]
    with open(fc.store_path(data, AID), "wb") as f:
        f.write(b"not a gzip")
    x, rows, line = _run(tmp_path)
    assert all(r[fb.XI] == 0 for r in rows.values()) and line.endswith(", exact days 0")
    assert fb.exact_days(data, {"app_id": AID, "days": {SAMPLED[0]: {"sample": 0.2}}}) == {}


def test_the_switch_off_gives_every_row_and_the_summary_as_before(tmp_path, data):
    _main(data)
    _cc(data)
    x, rows, line = _run(tmp_path, {"firstopen_exact": False})
    assert all(len(r) == fb.SX + 1 for r in rows.values()) and rows[SAMPLED[0]][1:4] == [1100, 1000, 900]
    assert "sample_other" not in x and "exact days" not in line
    assert fb.exact_on({}) and fb.exact_on({"firstopen_exact": True}) and not fb.exact_on({"firstopen_exact": False})


def test_the_country_file_is_never_touched_by_it(tmp_path, data):
    _main(data)
    _cc(data)
    out = str(tmp_path / "site")
    _run(tmp_path)
    with gzip.open(os.path.join(out, fb.cc_file(gu.file_key(AID))), "rb") as f:
        on = f.read()
    _run(tmp_path, {"firstopen_exact": False})
    with gzip.open(os.path.join(out, fb.cc_file(gu.file_key(AID))), "rb") as f:
        assert f.read() == on


def test_the_newest_final_day_counts_once_read_two_days_after_it(tmp_path, data):
    """Oct 11 (final here on Oct 13) read by the country store on Oct 13: used — the 7 days all exact, no "≈"."""
    _main(data)
    _cc(data)
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-11"][fb.XI] == 1 and x["sample"] is None


def test_a_step_collapsed_against_the_days_around_it_nothing_or_no_splash_is_refused(tmp_path, data):
    _main(data)
    _cc(data, odd={"2026-10-04": [1020, 1000, 30], "2026-10-05": [1020, 300, 200], "2026-10-06": [0, 0, 0],
                   "2026-10-07": [1020, 0, 0], "2026-10-08": [150, 140, 90]})
    x, rows, line = _run(tmp_path)
    assert [rows[d][fb.XI] for d in SAMPLED] == [1, 1, 1, 0, 0, 0, 0, 0, 1, 1, 1]
    assert rows["2026-10-04"][1:4] == [1100, 1000, 900]           # as GA4's sampled read had it


def _main_days(data, recs_over, sampled=SAMPLED):
    """_main, then some days of the First open store changed: {D: {field: value}}."""
    _main(data, sampled=sampled)
    st = gf.load_store(gf.store_path(data, AID))
    for d, kv in recs_over.items():
        st["days"][d].update(kv)
    write_json_gz_stable(gf.store_path(data, AID), st)


def test_a_partial_collapse_under_half_of_every_reference_is_refused(tmp_path, data):
    """Oct 5: 400 first opens — under half the First open store's count (1100) AND the days around (1020): refused;
    Oct 6: 600 against a sampled 1300 (0.46) but 0.59 of the days around — one reference may be off: used."""
    _main_days(data, {"2026-10-06": {"first_open": 1300}})
    _cc(data, odd={"2026-10-05": [400, 390, 240], "2026-10-06": [600, 590, 350]})
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 0 and rows["2026-10-06"][fb.XI] == 1


def test_a_real_steep_drop_both_reads_saw_is_used_and_one_only_the_country_read_saw_is_refused(tmp_path, data):
    """Oct 5: the spend was cut — 150 first opens in the First open read, 100 in the country read, the days around 1020:
    the day itself, used (measured: a sampled read of such a day said 25 % where it was 43 %). Oct 6: the First open read
    too small to judge (10): the days around judge alone, refused."""
    _main_days(data, {"2026-10-05": {"first_open": 150, "splash": 140, "home": 20},
                      "2026-10-06": {"first_open": 10, "splash": 9, "home": 5}})
    _cc(data, odd={"2026-10-05": [100, 95, 60], "2026-10-06": [100, 95, 60]})
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][1:4] == [100, 95, 60] and [rows["2026-10-0%d" % i][fb.XI] for i in (4, 5, 6, 7)] == [1, 1, 0, 1]


def test_with_no_days_around_a_home_collapse_is_judged_by_the_reads_own_rate(tmp_path, data):
    """One country day only (no days around): Home 30 of Splash 1000 against the First open read's own 90 %: refused;
    a Home of 700 (70 %, within the sampled read's error): used."""
    _main(data)
    _cc(data, days=["2026-10-05"], t=[1020, 1000, 30])
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 0
    _cc(data, days=["2026-10-05"], t=[1020, 1000, 700])
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 1 and rows["2026-10-05"][1:4] == [1020, 1000, 700]


def test_a_small_apps_rates_are_never_judged_on_a_handful_of_users(tmp_path, data):
    """Splash 40 / Home 10 a day (under REF_MIN at Home): a day's Home of 2 is not a collapse to judge — used."""
    d0, recs = date(2026, 10, 13) - timedelta(days=59), {}
    for i in range(60):
        d = (d0 + timedelta(days=i)).isoformat()
        recs[d] = dict(first_open=45, splash=40, home=12, sample=0.3, **_NEW) if d in SAMPLED else dict(
            first_open=45, splash=40, home=10, **_NEW)
    write_json_gz_stable(gf.store_path(data, AID), {"v": gf.STORE_V, "hv": gf.HOME_V, "app_id": AID, "package": "com.example.a",
                                                     "time_zone": "Asia/Kolkata", "steps": STEPS, "days": recs})
    _cc(data, t=[44, 40, 10], odd={"2026-10-05": [44, 40, 2]})
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][fb.XI] == 1 and rows["2026-10-05"][1:4] == [44, 40, 2]


def test_the_screens_of_each_days_last_read(tmp_path, data):
    """NEW mode (the records carry their own "sg"): the First open store's days up to Sep 23 were last read with the OLD
    screens, later ones with the current screens — a country day counts only with its record's own."""
    old = {"splash": "OldSplash", "home": "OldHome"}
    aft = gf.after_of({"steps": STEPS})
    d0, recs = date(2026, 10, 13) - timedelta(days=59), {}
    for i in range(60):
        d = (d0 + timedelta(days=i)).isoformat()
        recs[d] = dict(first_open=1100, splash=1000, home=900, sample=0.2, hv=gf.HOME_V,
                       sg=fc.sig(old if d <= "2026-09-23" else STEPS, aft))
    write_json_gz_stable(gf.store_path(data, AID), {"v": gf.STORE_V, "hv": gf.HOME_V, "app_id": AID, "package": "com.example.a",
                                                     "time_zone": "Asia/Kolkata", "steps": STEPS, "days": recs,
                                                     "steps_changed": [{"at": "2026-10-08", "from": old}]})
    days = ["2026-09-20", "2026-09-21", "2026-09-22", "2026-09-23", "2026-09-24", "2026-09-25", "2026-09-26"]
    _cc(data, days=days, sg=fc.sig(old, aft))
    x, rows, line = _run(tmp_path)
    assert [rows[d][fb.XI] for d in days] == [1, 1, 1, 1, 0, 0, 0]
    _cc(data, days=days)                                            # read with the current screens
    x, rows, line = _run(tmp_path)
    assert [rows[d][fb.XI] for d in days] == [0, 0, 0, 0, 1, 1, 1]


def test_the_screens_of_each_days_last_read_in_old_mode_and_without_steps(tmp_path, data):
    """OLD mode (the store is re-reading: "rehome") and an app with no step screen: a record has no "sg" of its own —
    the screens of the day's last read come from "steps_changed", as before."""
    old = {"splash": "OldSplash", "home": "OldHome"}
    days = ["2026-09-20", "2026-09-21", "2026-09-22", "2026-09-23", "2026-09-24", "2026-09-25", "2026-09-26"]
    for steps, extra in ((STEPS, {"rehome": {"next": "2026-10-12"}}), ({"splash": "SplashActivity", "home": "MainActivity"}, {})):
        d0, recs = date(2026, 10, 13) - timedelta(days=59), {}
        for i in range(60):
            d = (d0 + timedelta(days=i)).isoformat()
            recs[d] = dict(first_open=1100, splash=1000, home=900, sample=0.2)
        write_json_gz_stable(gf.store_path(data, AID), {"v": gf.STORE_V, "hv": gf.HOME_V, "app_id": AID, "package": "com.example.a",
                                                         "time_zone": "Asia/Kolkata", "steps": steps, "days": recs,
                                                         "steps_changed": [{"at": "2026-10-08", "from": old}], **extra})
        _cc(data, days=days, sg=fc.sig(old))
        x, rows, line = _run(tmp_path)
        assert [rows[d][fb.XI] for d in days] == [1, 1, 1, 1, 0, 0, 0]
        _cc(data, days=days, sg=fc.sig(steps))                      # read with the current screens (the old-style sg)
        x, rows, line = _run(tmp_path)
        assert [rows[d][fb.XI] for d in days] == [0, 0, 0, 0, 1, 1, 1]


def test_new_mode_swaps_a_country_day_only_of_the_records_own_method(tmp_path, data):
    """R7: an app with a step screen (NEW mode) takes the country counts only when the country record's "sg" is the main
    record's own: a country day read the old way (the screens' names only, no method marker) is no match."""
    _main(data)
    _cc(data, sg=fc.sig(STEPS))
    x, rows, line = _run(tmp_path)
    assert all(rows[d][1:4] == [1100, 1000, 900] and rows[d][fb.XI] == 0 for d in SAMPLED) and line.endswith(", exact days 0")
    _cc(data)
    assert _run(tmp_path)[2].endswith(", exact days 11")


def test_new_mode_while_older_days_are_re_read_never_swaps_in_an_old_country_day(tmp_path, data):
    """S5: the re-read has passed the status days (NEW mode) and goes on below them ("rehome" still there). The build hands
    exact_days the app's mode, so a country day still read the old way (its first-Home count, 99 %) never replaces the new
    Home; exact_days' own default (any "rehome" = OLD) would match it by the old-style sig and show 99 % as the new Home."""
    _main(data)
    st = gf.load_store(gf.store_path(data, AID))
    st["rehome"] = {"next": "2026-09-01"}                   # older than the status's first day: NEW mode
    write_json_gz_stable(gf.store_path(data, AID), st)
    _cc(data, t=[1020, 1000, 990], hv=None, sg=fc.sig(STEPS))
    x, rows, line = _run(tmp_path)
    assert all(rows[d][1:4] == [1100, 1000, 900] and rows[d][fb.XI] == 0 for d in SAMPLED) and line.endswith(", exact days 0")
    assert x["s2h"] == 0.9


def test_the_country_file_changes_method_with_the_apps_page(tmp_path, data):
    """S3 for the country table too: while the app's page is OLD (the re-read has not passed the status days; its line
    says the Home is still the old count) a country day read the new way shows no Home; once the page is NEW, it does."""
    _main(data)
    _cc(data)                                               # every country day read the new way (hv 2)
    for nxt, home in (("2026-10-10", None), ("2026-09-01", EXACT[2])):
        st = gf.load_store(gf.store_path(data, AID))
        st["rehome"] = {"next": nxt}
        write_json_gz_stable(gf.store_path(data, AID), st)
        _run(tmp_path)
        out = str(tmp_path / "site")
        with gzip.open(os.path.join(out, fb.FILE), "rt", encoding="utf-8") as f:
            app = json.load(f)["apps"][0]
        with gzip.open(os.path.join(out, app["cc"]["file"]), "rt", encoding="utf-8") as f:
            days = json.load(f)["days"]
        assert app.get("old") is (True if home is None else None) and len(days) == len(SAMPLED)
        assert all(d[3] == home and d[5]["XA"][2] == home for d in days)


def test_an_old_method_day_never_swaps_without_its_sg_and_home_any_stays_null(tmp_path, data):
    """A main record with no hv: no Home (null) and no home_any; with no sg of its own it takes no country counts; one that
    still has an sg (a swap): the country's Home, home_any null all the same."""
    _main(data)
    st = gf.load_store(gf.store_path(data, AID))
    st["days"]["2026-10-03"].pop("hv"), st["days"]["2026-10-03"].pop("sg")
    st["days"]["2026-10-04"].pop("hv")
    write_json_gz_stable(gf.store_path(data, AID), st)
    _cc(data)
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-03"][1:6] == [1100, 1000, None, 1000, None] and rows["2026-10-03"][fb.XI] == 0
    assert rows["2026-10-04"][1:4] == EXACT and rows["2026-10-04"][5] is None and rows["2026-10-04"][fb.XI] == 1
    assert rows["2026-10-05"][1:6] == EXACT + [1000, 900]            # a new-method day: all as before
    assert line.endswith(", exact days 10")


def test_a_steps_share_of_splash_stays_its_own_reads(tmp_path, data):
    """Language (sampled, 500) ÷ the Splash of the SAME read (1000), never ÷ the exact Splash (800)."""
    _main(data)
    _cc(data, t=[1020, 800, 480])
    x, rows, line = _run(tmp_path)
    assert rows["2026-10-05"][1:4] == [1020, 800, 480] and x["steps"]["language"][0] == 0.5
    assert abs(x["s2h"] - 0.6) < 1e-6 and abs(x["opened"] - 800 / 1020) < 1e-6


def test_a_failure_says_so(tmp_path, data, monkeypatch, capsys):
    _main(data)
    _cc(data)
    monkeypatch.setattr(fc, "load_store", lambda p: 1 / 0)
    x, rows, line = _run(tmp_path)
    assert all(r[fb.XI] == 0 for r in rows.values()) and line.endswith(", exact days 0")
    assert "first open exact skipped: ZeroDivisionError" in capsys.readouterr().err


def test_settings_and_the_workflow(monkeypatch):
    from admob_iq import config
    src = open(config.__file__, encoding="utf-8").read()
    assert '"firstopen_exact": _env("FIRSTOPEN_EXACT", "true").lower() == "true"' in src
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, ".github", "workflows", "refresh.yml"), encoding="utf-8") as f:
        y = f.read()
    assert "FIRSTOPEN_EXACT:      ${{ vars.FIRSTOPEN_EXACT || 'true' }}" in y
