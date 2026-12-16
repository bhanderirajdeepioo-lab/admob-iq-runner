"""First open BY APP VERSION, step C (BUILD_SPEC §4.1 + §8; admob_iq.firstopen_check.vers / firstopen_build.attach_vers): the
main-day rule, pooling, the step / class rule, the country intersection + "Other countries", the release day, the order,
fin / smp, the screens-signature filter, the page's own Home (HOME_V 2), short days and stubs, the output check (DataWarning),
no store / partner build / team files, failure isolation, the log line and the size of the file. SYNTHETIC data only (this repo
is public)."""
import gzip
import json
import os
import random
from datetime import date, timedelta

from admob_iq import firstopen_build as fb
from admob_iq import firstopen_check as fck
from admob_iq.db import write_json_gz_stable
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc
from admob_iq.fetch import ga4_firstopen_ver as gfv
from admob_iq.fetch import ga4_uninstall as gu
from tests.test_firstopen_build import NOW, _dirs, _read, _store

TD = date(2026, 10, 13)                                                    # NOW's day (Asia/Kolkata)
STEPS = {"splash": "SplashActivity", "home": "MainActivity", "language": "LanguageActivity"}     # what _store(langs) writes
SG, KG = fc.sig(STEPS, True), gfv.kgroup(STEPS, "language")          # (an app with a step screen: the Home past it, HOME_V 2)
D0 = date(2026, 9, 20)


def d(i):
    return D0 + timedelta(days=i)


def vrec(day, h, c=None, big=("AA", "BB"), st=None, fin=None, sg=SG, smp=None, kg=KG, **more):
    """One version-store day: h {v: (F, S, H)}, c {v: {cc: (F, S, H)}} | None, st {v: (S, X)} for the language step | None."""
    rec = {"h": {v: list(x) for v, x in h.items()},
           "st": {"language": {v: list(x) for v, x in st.items()}} if st is not None else {},
           "c": None if c is None else {v: {k: list(x) for k, x in m.items()} for v, m in c.items()}, "big": list(big),
           "n": len(h), "smp": smp, "fin": (TD - day).days >= 7 if fin is None else fin, "sg": sg,
           "hv": gf.HOME_V, "kg": {"language": kg} if st is not None else {}, "at": (day + timedelta(days=1)).isoformat() + "T10:00:00Z"}
    rec.update(more)
    return rec


def vstore(days):
    return {"v": gfv.STORE_V, "days": {x.isoformat(): r for x, r in days.items()}}


def ccstore(days, tz="Asia/Kolkata", fall=1000, start=D0):
    """The country store: every day start … TD − 1; F = Σ versions' first opens where the version store has a data day."""
    out = {}
    for i in range((TD - start).days):
        x = start + timedelta(days=i)
        f = sum(v[0] for v in days[x]["h"].values()) if x in days and days[x].get("h") else fall
        out[x.isoformat()] = {"t": [f, f, f // 2], "c": {"AA": [f, f, f // 2]}, "fin": (TD - x).days >= 7, "sg": SG, "hv": gf.HOME_V, "smp": None,
                              "at": (x + timedelta(days=1)).isoformat() + "T10:00:00Z"}
    return {"v": fc.STORE_V, "time_zone": tz, "days": out}


def run(days, steps=STEPS, rels=(), cc=None, after=True, first=None):
    return fck.vers(vstore(days), cc or ccstore(days), steps, rels, "Asia/Kolkata", after=after, first=first)


def row(out, v):
    return next(r for r in out["rows"] if r["v"] == v)


# ── the main-day rule + pooling ──────────────────────────────────────────────────────────────────────────────────────
def test_a_version_counts_only_on_its_main_days_and_is_pooled_over_them():
    days = {}
    for i in range(6):
        h = {"1.0": (1000, 900, 450), "2.0": (200, 180, 100)}
        if i == 3:
            h["2.0"] = (40, 30, 10)                                   # 40 of 1,040 = 3.8 % (< 5 %): not a main day
        if i == 4:
            h["2.0"] = (19, 18, 9)                                    # 19 (< 20): not a main day
        if i == 5:
            h["(not set)"] = (500, 400, 100)                          # no version name: never a version, not in the share
        days[d(i)] = vrec(d(i), h)
    out, checked, bad = run(days)
    v2 = row(out, "2.0")
    assert (v2["days"], v2["f"], v2["s"], v2["h"]) == (4, 800, 720, 400)
    assert (v2["on"], v2["last"]) == (d(0).isoformat(), d(5).isoformat())
    assert sorted(r["v"] for r in out["rows"]) == ["1.0", "2.0"]
    assert (row(out, "1.0")["days"], row(out, "1.0")["f"]) == (6, 6000)
    assert (out["from"], out["to"]) == (d(0).isoformat(), d(5).isoformat()) and bad == 0


def test_no_store_days_no_main_day_no_vers():
    assert fck.vers({}, ccstore({}), STEPS)[0] is None
    assert fck.vers({"days": {}}, ccstore({}), STEPS)[0] is None
    assert run({d(0): vrec(d(0), {"1.0": (19, 10, 5)})})[0] is None             # under 20 first opens: no main day
    assert run({d(0): vrec(d(0), {"(not set)": (500, 400, 100)})})[0] is None


def test_stubs_short_and_other_screens_days_are_not_usable():
    good = {"1.0": (1000, 900, 450)}
    days = {d(0): vrec(d(0), good), d(1): {"none": True, "why": "young", "at": "x"},
            d(2): {"none": True, "why": "ga4", "n": 2, "fin": True, "at": "x"},
            d(3): vrec(d(3), good, sg="other"), d(4): vrec(d(4), good, ho=1),              # held
            d(5): vrec(d(5), {"1.0": (400, 300, 100)}), d(6): vrec(d(6), good)}              # d(5): Σ 400 < 0.5 × the country store's 1,000
    cc = ccstore(days)
    cc["days"][d(5).isoformat()]["t"] = [1000, 900, 450]
    out, _, _ = run(days, cc=cc)
    assert (row(out, "1.0")["days"], row(out, "1.0")["f"]) == (2, 2000)
    assert (out["from"], out["to"]) == (d(0).isoformat(), d(6).isoformat())
    # a short day that is not final yet is judged by nobody: it counts (GA4 still adds to it)
    days2 = {d(8): vrec(d(8), {"1.0": (400, 300, 100)}, fin=False)}
    cc2 = ccstore(days2)
    cc2["days"][d(8).isoformat()]["t"] = [1000, 900, 450]
    assert run(days2, cc=cc2)[0]["rows"][0]["f"] == 400


def test_screens_signature_filter_uses_the_apps_current_screens():
    other = {"splash": "Old", "home": "MainActivity"}
    days = {d(0): vrec(d(0), {"1.0": (1000, 900, 450)}, sg=fc.sig(other, True)), d(1): vrec(d(1), {"1.0": (1000, 900, 450)})}
    out, _, _ = run(days)
    assert row(out, "1.0")["days"] == 1 and out["from"] == d(1).isoformat()
    assert run(days, steps=other)[0]["rows"][0]["days"] == 1 and run(days, steps=other)[0]["from"] == d(0).isoformat()


# ── steps, countries, Other countries ────────────────────────────────────────────────────────────────────────────────
def test_a_step_is_summed_only_when_every_main_day_holds_it_under_the_current_class():
    h = {"1.0": (1000, 900, 450)}
    days = {d(i): vrec(d(i), h, st={"1.0": (900, 300)}) for i in range(3)}
    assert row(run(days)[0], "1.0")["st"] == {"language": [2700, 900]}
    days[d(1)] = vrec(d(1), h, st={"1.0": (900, 300)}, kg="000000")                 # a day read under another class
    assert row(run(days)[0], "1.0")["st"] == {}
    days[d(1)] = vrec(d(1), h)                                                       # a day with no step read
    assert row(run(days)[0], "1.0")["st"] == {}
    days[d(1)] = vrec(d(1), h, st={})                                                # step read, the version absent: zeros
    assert row(run(days)[0], "1.0")["st"] == {"language": [1800, 600]}
    two = {"splash": STEPS["splash"], "home": STEPS["home"]}                         # an app without the step has none
    days = {d(i): vrec(d(i), h, st={"1.0": (900, 300)}, sg=fc.sig(two)) for i in range(2)}
    assert row(run(days, steps=two, after=False)[0], "1.0")["st"] == {}


def test_countries_are_the_ones_big_on_every_day_with_a_country_read_and_other_is_the_rest():
    h = {"1.0": (1000, 900, 450)}
    cc = lambda a, b, x=None: {"1.0": dict({"AA": a, "BB": b}, **({"CC": x} if x else {}))}
    days = {d(0): vrec(d(0), h, c=cc((500, 450, 250), (300, 270, 130)), big=("AA", "BB")),
            d(1): vrec(d(1), h, c=cc((400, 360, 200), (200, 180, 90), (100, 90, 40)), big=("AA", "BB", "CC")),
            d(2): vrec(d(2), h, c=None),                                             # too big for a fresh run: no country read
            d(3): vrec(d(3), {"1.0": (1000, 900, 450), "2.0": (200, 180, 90)}, c={"2.0": {"AA": [200, 180, 90]}}, big=("AA",))}   # 1.0 missing in c
    r = row(run(days)[0], "1.0")
    assert (r["days"], r["cdays"]) == (4, 2)
    assert r["cc"] == {"AA": [900, 810, 450], "BB": [500, 450, 220]}                  # CC was big on one day only
    assert r["rest"] == [2000 - 1400, 1800 - 1260, 900 - 670]                           # Σ over the two days of h[V] − shown
    assert (r["f"], r["s"], r["h"]) == (4000, 3600, 1800)
    assert row(run(days)[0], "2.0")["cdays"] == 1


def test_no_country_day_means_no_country_table_and_other_needs_home_within_splash():
    h = {"1.0": (1000, 900, 450)}
    r = row(run({d(0): vrec(d(0), h, c=None), d(1): vrec(d(1), h, c=None)})[0], "1.0")
    assert (r["cdays"], r["cc"], r["rest"]) == (0, {}, None)
    ok = {"1.0": {"AA": (400, 100, 150), "BB": (300, 100, 120)}}                      # Home 450 − 270 = 180 within Splash 900 − 200 = 700
    assert row(run({d(0): vrec(d(0), h, c=ok)})[0], "1.0")["rest"] == [300, 700, 180]
    bad = {"1.0": {"AA": (400, 600, 100), "BB": (300, 280, 120)}}                    # Splash 900 − 880 = 20 < Home 450 − 220 = 230
    r = row(run({d(0): vrec(d(0), h, c=bad)})[0], "1.0")
    assert r["rest"] is None and set(r["cc"]) == {"AA", "BB"}


# ── on, order, fin, smp ──────────────────────────────────────────────────────────────────────────────────────────────
def test_on_is_the_release_day_else_the_first_main_day_and_the_order_is_newest_first():
    days = {}
    for i in range(8):
        h = {"1.0": (1000, 900, 450)}
        if i >= 2:
            h["1.1"] = (300, 270, 150)
        if i >= 5:
            h["1.9"] = (300, 270, 150)
            h["1.10"] = (300, 270, 150)                                               # two versions the same first day
        days[d(i)] = vrec(d(i), h)
    out, _, _ = run(days, rels=[(d(1), "1.1.0"), (d(5), "1.9.0")])                   # "1.1.0" = "1.1" as numbers
    assert {r["v"]: r["on"] for r in out["rows"]} == {"1.0": d(0).isoformat(), "1.1": d(1).isoformat(),
                                                      "1.9": d(5).isoformat(), "1.10": d(5).isoformat()}
    assert [r["v"] for r in out["rows"]] == ["1.10", "1.9", "1.1", "1.0"]              # an equal day → the higher version (1.10 > 1.9) first
    assert {r["v"]: r["on"] for r in run(days)[0]["rows"]}["1.1"] == d(2).isoformat()   # no release data: the first main day


def test_a_version_already_there_on_the_first_day_came_on_or_before_it():
    h = {"2.0": (1000, 900, 450)}
    days = {d(i): vrec(d(i), h if i != 4 else dict(h, **{"1.5": (300, 270, 150), "1.4": (300, 270, 150)})) for i in range(6)}
    on = lambda **k: {r["v"]: (r["on"], r["pre"]) for r in run(days, **k)[0]["rows"]}
    assert on() == {"2.0": (d(0).isoformat(), True), "1.5": (d(4).isoformat(), False), "1.4": (d(4).isoformat(), False)}   # main from the first day on = "or before"
    # 1.5 was on the screens' first day already (small, then 5 % again on day 4): not new on day 4, and below 2.0 in the list
    seen = run(days, first=(d(0), {"2.0": 900, "1.5.0": 1}))[0]["rows"]
    assert [(r["v"], r["on"], r["pre"]) for r in seen] == [("1.4", d(4).isoformat(), False), ("2.0", d(0).isoformat(), True), ("1.5", d(0).isoformat(), True)]
    assert on(first=(d(0), {"1.5": 1}), rels=[(d(3), "1.5")])["1.5"] == (d(3).isoformat(), False)      # its own release day wins
    assert on(first=(d(-3), {"1.5": 1}))["1.5"] == (d(-3).isoformat(), True)                          # the screens are older than the version data
    assert on(first=(d(5), {"1.5": 1}))["1.5"] == (d(4).isoformat(), False)                           # … or younger: the first main day stays


def test_fin_needs_every_main_day_final_and_smp_is_the_lowest_share():
    h = {"1.0": (1000, 900, 450)}
    days = {d(0): vrec(d(0), h), d(1): vrec(d(1), h, smp=0.6), d(2): vrec(d(2), h, smp=0.25)}
    r = row(run(days)[0], "1.0")
    assert (r["fin"], r["smp"]) == (True, 0.25)
    days[d(2)] = vrec(d(2), h, fin=False)
    r = row(run(days)[0], "1.0")
    assert (r["fin"], r["smp"]) == (False, 0.6)
    assert row(run({d(0): vrec(d(0), h)})[0], "1.0")["smp"] is None


# ── the output check ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_output_check_leaves_out_a_day_whose_versions_do_not_add_up_to_the_country_store():
    h = {"1.0": (1000, 900, 450)}
    days = {d(i): vrec(d(i), h) for i in range(6)}
    cc = ccstore(days)
    cc["days"][d(1).isoformat()]["t"] = [1100, 1000, 500]                           # 100 off: > max(20, 22): out
    cc["days"][d(2).isoformat()]["t"] = [1020, 1000, 500]                           # 20 off: within
    cc["days"][d(3).isoformat()]["t"] = [1500, 1400, 700]                           # off, but GA4 sampled the country read
    cc["days"][d(3).isoformat()]["smp"] = 0.5
    days[d(4)] = vrec(d(4), h, fin=False)                                           # not settled (read 1 day after it): not judged
    cc["days"][d(4).isoformat()].update(t=[1500, 1400, 700], fin=False)
    out, checked, bad = run(days, cc=cc)
    assert bad == 1 and row(out, "1.0")["days"] == 5 and checked == 4                 # days 0, 1, 2, 5 judged (3 sampled, 4 not settled)
    small = {d(0): vrec(d(0), {"1.0": (500, 450, 200)})}
    cc = ccstore(small)
    cc["days"][d(0).isoformat()]["t"] = [520, 450, 200]                              # 20 off on 500 (4 %): the floor of 20 users keeps it
    assert run(small, cc=cc)[2] == 0
    cc["days"][d(0).isoformat()]["t"] = [521, 450, 200]
    assert run(small, cc=cc)[2] == 1
    big = {d(0): vrec(d(0), {"1.0": (100000, 90000, 45000)})}
    cc = ccstore(big)
    cc["days"][d(0).isoformat()]["t"] = [101999, 90000, 45000]                       # 1.999 % off: within 2 %
    assert run(big, cc=cc)[2] == 0
    cc["days"][d(0).isoformat()]["t"] = [102100, 90000, 45000]
    assert run(big, cc=cc)[2] == 1


# ── the build ────────────────────────────────────────────────────────────────────────────────────────────────────────
def world(tmp_path, days, aid="a~1", rels=None, cc=None, vs=True):
    data, out = _dirs(tmp_path)
    _store(data, aid, 60, 0.6, 0.6)
    write_json_gz_stable(fc.store_path(data, aid), dict(cc or ccstore(days), app_id=aid))
    if vs:
        write_json_gz_stable(gfv.store_path(data, aid), dict(vstore(days), app_id=aid))
    if rels:
        p = os.path.join(data, "ga4_screens", gu.file_key(aid), "recent.json.gz")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump({"days": {k.isoformat(): {"rV": {"r": [[v, "Home", n] for v, n in x.items()]}} for k, x in rels.items()}}, f)
    return data, out


def three_days():
    return {d(i): vrec(d(i), {"1.0": (1000, 900, 450), "1.1": (300, 270, 150)},
                       c={"1.0": {"AA": (600, 540, 270)}, "1.1": {"AA": (200, 180, 100)}}, big=("AA",),
                       st={"1.0": (900, 300), "1.1": (270, 100)}) for i in range(3)}


def test_the_build_puts_vers_on_the_apps_entry_with_the_release_day_and_counts_it(tmp_path, capsys):
    days = three_days()
    rels = {d(i): ({"1.0": 1000} if i < 2 else {"1.0": 500, "1.1": 500}) for i in range(6)}
    data, out = world(tmp_path, days, rels=rels)
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    body = _read(os.path.join(out, fb.FILE))
    v = body["apps"][0]["vers"]
    assert set(v) == {"from", "to", "rows"} and [r["v"] for r in v["rows"]] == ["1.1", "1.0"]
    r = v["rows"][0]
    assert (r["on"], r["days"], r["f"], r["s"], r["h"], r["st"], r["cc"], r["cdays"], r["rest"]) == (
        d(2).isoformat(), 3, 900, 810, 450, {"language": [810, 300]}, {"AA": [600, 540, 300]}, 3, [300, 270, 150])
    assert "vers" not in body["summary"][0] and set(body["apps"][0]) >= {"key", "days", "vers"}
    assert ", versions: apps 1, rows 2, failed 0" in fb.pop_line() and "skipped" not in capsys.readouterr().err
    json.dumps(body, allow_nan=False)


def test_the_dropdown_numbers_are_an_independent_recompute_from_the_store(tmp_path):
    rng = random.Random(3)
    days = {}
    for i in range(12):
        f0, f1 = rng.randint(800, 1200), rng.randint(200, 400) if i >= 4 else 0
        h = {"1.0": (f0, int(f0 * .9), int(f0 * .9 * rng.uniform(.4, .6)))}
        if f1:
            h["1.1"] = (f1, int(f1 * .9), int(f1 * .9 * rng.uniform(.4, .6)))
        days[d(i)] = vrec(d(i), h)
    data, out = world(tmp_path, days)
    fb.run({}, data, out, {}, now=NOW)
    rows = {r["v"]: r for r in _read(os.path.join(out, fb.FILE))["apps"][0]["vers"]["rows"]}
    for v in ("1.0", "1.1"):
        mine = [x["h"][v] for x in days.values() if v in x["h"]]
        assert (rows[v]["f"], rows[v]["s"], rows[v]["h"], rows[v]["days"]) == (
            sum(m[0] for m in mine), sum(m[1] for m in mine), sum(m[2] for m in mine), len(mine))
    fb.pop_line()


def test_no_version_store_no_country_store_and_a_partner_build_have_no_vers(tmp_path):
    days = three_days()
    data, out = world(tmp_path / "a", days, vs=False)                             # no version store
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    assert "vers" not in _read(os.path.join(out, fb.FILE))["apps"][0]
    assert ", versions: apps 0, rows 0, failed 0" in fb.pop_line()
    data, out = world(tmp_path / "b", days)
    os.remove(fc.store_path(data, "a~1"))                                         # no country store (and so no chk either)
    fb.run({}, data, out, {}, now=NOW)
    assert "vers" not in _read(os.path.join(out, fb.FILE))["apps"][0]
    fb.pop_line()
    data, out = world(tmp_path / "c", days)
    fb.run({}, data, out, {"partner_build": True}, now=NOW)                       # the owner's build only
    assert not any("vers" in a for a in _read(os.path.join(out, fb.FILE))["apps"]) and ", versions:" not in fb.pop_line()
    for s in (None, {}):                                                          # s None / empty = the owner's build
        fb.run({}, data, out, s, now=NOW)
        assert "vers" in _read(os.path.join(out, fb.FILE))["apps"][0]
        fb.pop_line()


def test_a_failing_app_costs_only_its_vers_and_prints_one_type_only_line(tmp_path, monkeypatch, capsys):
    data, out = world(tmp_path, three_days())

    def boom(*a, **k):
        raise KeyError("secret 1.0 name")
    monkeypatch.setattr(fck, "vers", boom)
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]                  # the file is still written, whole
    assert "vers" not in _read(os.path.join(out, fb.FILE))["apps"][0]
    assert capsys.readouterr().err.strip().splitlines() == ["first open version skipped: KeyError"]
    assert ", versions: apps 0, rows 0, failed 1" in fb.pop_line()


def test_a_missing_release_stash_fails_that_app_loudly_and_only_that_app(tmp_path, monkeypatch, capsys):
    days = three_days()
    data, out = world(tmp_path, days)
    _store(data, "a~2", 60, 0.6, 0.6)                                             # app 2: both stores, but attach_checks stashes nothing
    write_json_gz_stable(fc.store_path(data, "a~2"), dict(ccstore(days), app_id="a~2"))
    write_json_gz_stable(gfv.store_path(data, "a~2"), dict(vstore(days), app_id="a~2"))
    real = fck.read_versions

    def read(scr, first):
        if os.path.basename(scr) == gu.file_key("a~2"):
            raise OSError("no versions")
        return real(scr, first)
    monkeypatch.setattr(fck, "read_versions", read)
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    apps = {a["app_id"]: a for a in _read(os.path.join(out, fb.FILE))["apps"]}
    assert "vers" in apps["a~1"] and "vers" not in apps["a~2"]
    assert capsys.readouterr().err.count("first open version skipped: KeyError\n") == 1
    assert ", versions: apps 1, rows 2, failed 1" in fb.pop_line()


def test_a_damaged_version_file_is_a_failure_never_a_silent_missing_row(tmp_path, capsys):
    data, out = world(tmp_path, three_days())
    with open(gfv.store_path(data, "a~1"), "wb") as f:
        f.write(b"\x1f\x8b broken")
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    assert "vers" not in _read(os.path.join(out, fb.FILE))["apps"][0]
    assert capsys.readouterr().err.count("first open version skipped: ValueError\n") == 1
    assert ", versions: apps 0, rows 0, failed 1" in fb.pop_line()


def test_the_build_knows_the_versions_of_the_screens_first_day(tmp_path):
    days = {d(i): vrec(d(i), {"1.0": (1000, 900, 450), "1.1": (300, 270, 150)} if i > 2 else {"1.0": (1000, 900, 450)}) for i in range(5)}
    data, out = world(tmp_path, days, rels={d(i): {"1.0": 1000, "1.1": 10, "1.2": 1} for i in range(5)})      # 1.1: 1 % of the views all the time, no release
    fb.run({}, data, out, {}, now=NOW)
    rows = _read(os.path.join(out, fb.FILE))["apps"][0]["vers"]["rows"]
    assert [(r["v"], r["on"], r["pre"]) for r in rows] == [("1.1", d(0).isoformat(), True), ("1.0", d(0).isoformat(), True)]
    fb.pop_line()


def test_a_vers_that_is_not_plain_json_is_a_failure_not_a_file(tmp_path, monkeypatch, capsys):
    data, out = world(tmp_path, three_days())
    monkeypatch.setattr(fck, "vers", lambda *a, **k: ({"from": float("nan"), "to": "x", "rows": [{"v": "1.0"}]}, 0, 0))
    fb.run({}, data, out, {}, now=NOW)
    assert "vers" not in _read(os.path.join(out, fb.FILE))["apps"][0]
    assert capsys.readouterr().err.strip() == "first open version skipped: ValueError"
    fb.pop_line()


def test_the_whole_step_failing_never_raises_and_leaves_no_vers(capsys):
    counts = {}
    fb.attach_vers({"apps": [{"key": "k", "app_id": "a"}], "summary": []}, "/nonexistent", counts)   # no stores: nothing, no line
    assert counts["vers_apps"] == 0 and capsys.readouterr().err == ""
    fb.attach_vers({"apps": 5}, "/nonexistent", counts)                           # not iterable: the whole step fails
    assert counts["vers_failed"] == 1 and capsys.readouterr().err == "first open version skipped: TypeError\n"


def test_a_day_that_does_not_add_up_prints_one_data_warning_line_and_is_left_out(tmp_path, capsys):
    days = three_days()
    cc = ccstore(days)
    cc["days"][d(0).isoformat()]["t"] = [1500, 1400, 700]
    data, out = world(tmp_path, days, cc=cc)
    fb.run({}, data, out, {}, now=NOW)
    rows = _read(os.path.join(out, fb.FILE))["apps"][0]["vers"]["rows"]
    assert {x["v"]: x["days"] for x in rows} == {"1.0": 2, "1.1": 2}
    assert capsys.readouterr().err == "first open version skipped: DataWarning\n"
    assert ", versions: apps 1, rows 2, failed 0" in fb.pop_line()


def test_the_vers_do_not_change_the_rest_of_the_file(tmp_path):
    data, out = world(tmp_path, three_days())
    fb.run({}, data, out, {}, now=NOW)
    a = _read(os.path.join(out, fb.FILE))
    os.remove(gfv.store_path(data, "a~1"))
    fb.run({}, data, out, {}, now=NOW)
    b = _read(os.path.join(out, fb.FILE))
    del a["apps"][0]["vers"]
    assert a == b
    fb.pop_line()


# ── the file's size: 28 apps with a realistic version store ─────────────────────────────────────────────────────────
def test_the_versions_of_28_apps_add_less_than_40_kb_gz_to_the_page_file(tmp_path):
    """28 apps, 140 days of version data (GA4 keeps about that), a release every 16 days with 3 live at a time, 10 big countries,
    random three-digit numbers (the worst case for gzip: nothing repeats)."""
    rng, ccs, start = random.Random(11), ["C%02d" % i for i in range(10)], TD - timedelta(days=140)
    data, out = _dirs(tmp_path)
    for n in range(28):
        aid = "a~%d" % n
        _store(data, aid, 140, 0.6, 0.6)
        days = {}
        for i in range(140):
            h, c = {}, {}
            for v in range(max(0, i // 16 - 2), i // 16 + 1):
                f = rng.randint(30, 3000)
                h["%d.%d" % (1 + v // 3, v % 3)] = (f, int(f * .9), int(f * .9 * rng.uniform(.3, .7)))
            for ver in h:
                c[ver] = {k: (rng.randint(5, 400), rng.randint(5, 360), rng.randint(2, 200)) for k in ccs}
            x = start + timedelta(days=i)
            days[x] = vrec(x, h, c=c, big=ccs, st={ver: (y[1], int(y[1] * rng.uniform(.3, .9))) for ver, y in h.items()})
        write_json_gz_stable(fc.store_path(data, aid), dict(ccstore(days, fall=500, start=start), app_id=aid))
        write_json_gz_stable(gfv.store_path(data, aid), dict(vstore(days), app_id=aid))
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    body = _read(os.path.join(out, fb.FILE))
    with_v = [a for a in body["apps"] if "vers" in a]
    assert len(with_v) == 28 and all(len(a["vers"]["rows"]) == 9 for a in with_v)
    raw = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    size = len(gzip.compress(raw(body), 9, mtime=0))
    for a in with_v:
        del a["vers"]
    rest = len(gzip.compress(raw(body), 9, mtime=0))
    assert 0 < size - rest < 40 * 1024, (size, rest)
    fb.pop_line()


def test_the_health_banner_reads_both_lines_the_data_warning_as_a_data_check():
    from admob_iq import health
    health.FAULTS.clear()
    health.scan("first open version skipped: DataWarning")
    health.scan("first open version skipped: KeyError")
    assert health.FAULTS == {"first open version": "KeyError"}                       # (one step name: the failure wins over the warning)
    health.FAULTS.clear()
    health.scan("first open version skipped: DataWarning")
    assert health.FAULTS == {"first open version": "DataWarning"}                     # amber: health.CHECK
    health.FAULTS.clear()


# ── step C2: the survivors of the mutation check (MUTATION_C.md), one test per group ─────────────────────────────────
H1 = {"1.0": (1000, 900, 450)}


def test_a_day_with_no_funnel_a_bad_h_or_a_bad_key_is_not_usable_and_does_not_fail_the_app():
    days = {d(i): vrec(d(i), H1) for i in range(1, 4)}
    days[d(0)] = vrec(d(0), {"1.0": (0, 0, 0)})                                      # a funnel of zeros: nobody came
    days[d(5)] = vrec(d(5), {"1.0": (0, 0, 0)})
    vs = vstore(days)
    vs["days"][d(6).isoformat()] = dict(vrec(d(6), H1), h=[["1.0", 5]])               # h not a dict
    vs["days"][d(7).isoformat()] = "junk"                                             # a day that is not a record
    vs["days"][d(8).isoformat()] = None
    vs["days"]["not-a-date"] = vrec(d(1), H1)                                         # a bogus key is not "day 1"
    vs["days"][None] = vrec(d(1), H1)
    out, checked, bad = fck.vers(vs, ccstore(days), STEPS, (), "Asia/Kolkata", after=True)
    assert (out["from"], out["to"]) == (d(1).isoformat(), d(3).isoformat())
    assert (row(out, "1.0")["days"], row(out, "1.0")["f"], bad) == (3, 3000, 0)


def test_a_short_day_is_judged_against_the_country_stores_first_opens_not_its_splash():
    days = {d(0): vrec(d(0), H1), d(1): vrec(d(1), {"1.0": (400, 300, 100)}), d(2): vrec(d(2), H1)}
    cc = ccstore(days)
    cc["days"][d(1).isoformat()]["t"] = [1000, 600, 300]                              # 400 < half of 1,000 first opens; not of 600
    out, _, _ = run(days, cc=cc)
    assert (row(out, "1.0")["days"], row(out, "1.0")["f"]) == (2, 2000)


def test_a_sampled_version_day_or_an_unsettled_country_day_is_not_judged():
    days = {d(0): vrec(d(0), H1, smp=0.5), d(1): vrec(d(1), H1), d(2): vrec(d(2), H1)}
    cc = ccstore(days)
    for i in (0, 1):
        cc["days"][d(i).isoformat()]["t"] = [1500, 1400, 700]                         # 500 off
    cc["days"][d(1).isoformat()].update(fin=False, at=d(2).isoformat() + "T10:00:00Z")   # d(0): the VERSION read is sampled; d(1): the country day is unsettled
    out, checked, bad = run(days, cc=cc)
    assert (checked, bad) == (1, 0) and row(out, "1.0")["days"] == 3                  # only d(2) judged, and it adds up


def test_a_country_row_that_is_not_three_ints_is_not_judged_and_never_crashes():
    days = {d(i): vrec(d(i), H1) for i in range(5)}
    cc = ccstore(days)
    for i, t in enumerate(([1500], [1500, 1400], [1500, None, 700], [1500.0, 1400, 700])):
        cc["days"][d(i).isoformat()]["t"] = t
    out, checked, bad = run(days, cc=cc)
    assert (checked, bad, row(out, "1.0")["days"]) == (1, 0, 5)


def test_a_non_utc_store_time_zone_decides_which_days_are_settled(tmp_path, capsys):
    at = (d(0) + timedelta(days=3)).isoformat() + "T20:00:00Z"                        # 4 days later in Kolkata (01:30), 3 in UTC
    days = {d(0): vrec(d(0), H1, fin=False, at=at), d(1): vrec(d(1), H1), d(2): vrec(d(2), H1)}
    cc = ccstore(days)
    cc["days"][d(0).isoformat()].update(t=[1500, 1400, 700], fin=False, at=at)
    data, out = world(tmp_path, days, cc=cc)
    fb.run({}, data, out, {}, now=NOW)
    assert capsys.readouterr().err == "first open version skipped: DataWarning\n"     # settled in the store's zone: judged, off, left out
    assert {x["v"]: x["days"] for x in _read(os.path.join(out, fb.FILE))["apps"][0]["vers"]["rows"]} == {"1.0": 2}
    fb.pop_line()


def test_the_other_countries_rule_is_zero_to_splash_with_both_ends_allowed():
    def rest(a):
        return row(run({d(0): vrec(d(0), H1, c={"1.0": {"AA": a}}, big=("AA",))})[0], "1.0")["rest"]
    assert rest((400, 100, 500)) is None                                              # Home 450 − 500 < 0
    assert rest((400, 500, 50)) == [600, 400, 400]                                    # Home == Splash: allowed
    assert rest((400, 100, 450)) == [600, 800, 0]                                     # Home == 0: allowed
    assert rest((400, 100, 449)) == [600, 800, 1]


def test_other_countries_is_none_when_no_country_was_big_on_every_day():
    c = {"1.0": {"AA": (600, 540, 270), "BB": (300, 270, 130)}}
    days = {d(0): vrec(d(0), H1, c=c, big=("AA",)), d(1): vrec(d(1), H1, c=c, big=("BB",))}
    r = row(run(days)[0], "1.0")
    assert (r["cc"], r["rest"], r["cdays"]) == ({}, None, 2)                          # not the whole version as "Other"


def test_a_country_big_on_the_first_day_only_is_not_shown():
    c = {"1.0": {"AA": (600, 540, 270), "BB": (300, 270, 130)}}
    days = {d(0): vrec(d(0), H1, c=c, big=("AA", "BB")), d(1): vrec(d(1), H1, c=c, big=("AA",)),
            d(2): vrec(d(2), H1, c=c, big=("AA", "BB"))}
    r = row(run(days)[0], "1.0")
    assert list(r["cc"]) == ["AA"] and r["cc"]["AA"] == [1800, 1620, 810]


def test_a_country_or_step_row_with_too_few_numbers_counts_as_zero():
    c = lambda a: {"1.0": {"AA": a}}
    days = {d(0): vrec(d(0), H1, c=c((600, 540, 270)), big=("AA",), st={"1.0": (900, 300)}),
            d(1): vrec(d(1), H1, c=c((600, 540)), big=("AA",), st={"1.0": (900,)}),            # 2- and 1-item rows
            d(2): vrec(d(2), H1, c=c((600, 540, 270)), big=("AA",), st={"1.0": (900, 300)})}
    r = row(run(days)[0], "1.0")
    assert r["cc"] == {"AA": [1200, 1080, 540]} and r["st"] == {"language": [1800, 600]}


def test_a_main_day_without_st_or_without_that_step_leaves_the_step_absent():
    days = {d(i): vrec(d(i), H1, st={"1.0": (900, 300)}) for i in range(3)}
    del days[d(1)]["st"]                                                              # no st at all
    assert row(run(days)[0], "1.0")["st"] == {}
    days[d(1)] = dict(vrec(d(1), H1, st={"1.0": (900, 300)}), st={})                    # st without the language step, kg says it was read
    assert row(run(days)[0], "1.0")["st"] == {}
    days[d(1)] = dict(vrec(d(1), H1, st={"1.0": (900, 300)}), st={"language": [1]})   # the step is not a dict
    assert row(run(days)[0], "1.0")["st"] == {}


def test_last_from_to_and_on_follow_the_days_not_the_store_order():
    h2 = {"1.0": (1000, 900, 450), "2.0": (200, 180, 90)}
    days = {d(5): vrec(d(5), {"1.0": (19, 10, 5)}),                                    # usable, no main version
            d(4): vrec(d(4), H1), d(3): vrec(d(3), H1), d(2): vrec(d(2), h2), d(1): vrec(d(1), h2),
            d(0): vrec(d(0), {"1.0": (19, 10, 5)})}                                    # (newest first in the store)
    out, _, _ = run(days)
    assert (out["from"], out["to"]) == (d(0).isoformat(), d(5).isoformat())           # every usable day, main version or not
    r = row(out, "2.0")
    assert (r["on"], r["last"], r["days"]) == (d(1).isoformat(), d(2).isoformat(), 2)  # its own last main day, not the store's newest
    assert (row(out, "1.0")["on"], row(out, "1.0")["last"]) == (d(1).isoformat(), d(4).isoformat())


def test_fin_is_false_when_the_first_main_day_is_not_final():
    days = {d(0): vrec(d(0), H1, fin=False), d(1): vrec(d(1), H1), d(2): vrec(d(2), H1)}
    assert row(run(days)[0], "1.0")["fin"] is False


def test_the_order_is_release_day_first_then_version_then_name():
    h = lambda *vs: {v: (1000 if v == "1.0" else 300, 270, 150) for v in vs}
    days = {d(i): vrec(d(i), h(*(["1.0"] + (["2.0"] if i >= 2 else []) + (["1.5"] if i >= 4 else [])))) for i in range(6)}
    out, _, _ = run(days, rels=[(d(2), "2.0"), (d(4), "1.5")])
    assert [r["v"] for r in out["rows"]] == ["1.5", "2.0", "1.0"]                       # an older number released later is on top
    same = {d(0): vrec(d(0), {"1.0": (1000, 900, 450), "1.0.0": (400, 360, 180)})}
    assert [r["v"] for r in run(same)[0]["rows"]] == ["1.0.0", "1.0"]                  # the same number, the same day: fixed order


def test_the_first_error_type_is_the_one_printed(tmp_path, monkeypatch, capsys):
    data, out = world(tmp_path, three_days())
    days = three_days()
    _store(data, "a~2", 60, 0.6, 0.6)
    write_json_gz_stable(fc.store_path(data, "a~2"), dict(ccstore(days), app_id="a~2"))
    write_json_gz_stable(gfv.store_path(data, "a~2"), dict(vstore(days), app_id="a~2"))
    errs = iter([KeyError("x"), ValueError("y")])

    def boom(*a, **k):
        raise next(errs)
    monkeypatch.setattr(fck, "vers", boom)
    fb.run({}, data, out, {}, now=NOW)
    assert capsys.readouterr().err.strip().splitlines() == ["first open version skipped: KeyError"]
    assert ", versions: apps 0, rows 0, failed 2" in fb.pop_line()


def test_both_stores_but_no_usable_row_leaves_no_vers_key_and_no_country_store_no_line(tmp_path, capsys):
    days = {d(i): vrec(d(i), {"1.0": (19, 10, 5)}) for i in range(3)}                  # nobody reaches 20 first opens
    data, out = world(tmp_path / "a", days)
    fb.run({}, data, out, {}, now=NOW)
    assert "vers" not in _read(os.path.join(out, fb.FILE))["apps"][0]
    assert ", versions: apps 0, rows 0, failed 0" in fb.pop_line() and capsys.readouterr().err == ""
    data, out = world(tmp_path / "b", three_days())
    os.remove(fc.store_path(data, "a~1"))                                              # a version store, no country store
    fb.run({}, data, out, {}, now=NOW)
    assert ", versions: apps 0, rows 0, failed 0" in fb.pop_line() and capsys.readouterr().err == ""


def test_the_releases_attach_checks_read_are_reused_and_the_result_is_the_same(tmp_path, monkeypatch):
    rels = {d(i): ({"1.0": 1000} if i < 2 else {"1.0": 500, "1.1": 500}) for i in range(6)}
    data, out = world(tmp_path, three_days(), rels=rels)
    calls = []
    real = fck.read_versions
    monkeypatch.setattr(fck, "read_versions", lambda *a: calls.append(a) or real(*a))
    fb.run({}, data, out, {}, now=NOW)
    got = _read(os.path.join(out, fb.FILE))["apps"][0]["vers"]
    assert len(calls) == 1                                                             # once per app, not again for the versions
    store, vs = fc.load_store(fc.store_path(data, "a~1")), gfv.load_store(gfv.store_path(data, "a~1"))
    vv = fck._iso_keys(real(os.path.join(data, "ga4_screens", gu.file_key("a~1")), min(store["days"])))
    want = fck.vers(vs, store, STEPS, fck.releases(vv), store["time_zone"], after=True)[0]
    assert got == json.loads(json.dumps(want)) and got["rows"][0]["on"] == d(2).isoformat()
    fb.pop_line()
    monkeypatch.setattr(fck, "compose", lambda *a: 1 / 0)                              # the checks fail after the read: vers keeps its releases
    fb.run({}, data, out, {}, now=NOW)
    assert _read(os.path.join(out, fb.FILE))["apps"][0]["vers"] == got
    assert ", failed 1" in fb.pop_line()


def test_a_partner_build_does_not_run_the_versions_step_at_all(tmp_path, capsys):
    data, out = world(tmp_path, three_days())
    fb.run({}, data, out, {"partner_build": True}, now=NOW)
    assert not any("vers" in a for a in _read(os.path.join(out, fb.FILE))["apps"]) and capsys.readouterr().err == ""
    fb.pop_line()


def test_a_release_with_a_name_that_is_not_a_number_is_skipped_not_a_failure():
    days = {d(i): vrec(d(i), H1) for i in range(3)}
    out, _, _ = run(days, rels=[(d(1), "beta"), (d(2), "1.0.0")])
    assert row(out, "1.0")["on"] == d(2).isoformat()                                   # the readable release still counts


# ── the page's own Home (HOME_V 2: past Language / Permission) and where the versions may go ────────────────────────
def test_a_day_read_with_the_old_home_is_never_mixed_in():
    old = vrec(d(0), {"1.0": (1000, 900, 880)}, sg=fc.sig(STEPS))                       # the old count: the Home under the Language screen
    del old["hv"]
    days = {d(0): old, d(1): vrec(d(1), H1), d(2): vrec(d(2), H1)}
    out = run(days)[0]
    assert (out["from"], row(out, "1.0")["days"], row(out, "1.0")["s"], row(out, "1.0")["h"]) == (d(1).isoformat(), 2, 1800, 900)
    two = {k: STEPS[k] for k in ("splash", "home")}                                    # no step screen: the old count IS the new one
    days = {d(i): vrec(d(i), H1, sg=fc.sig(two)) for i in range(3)}
    del days[d(0)]["hv"]
    assert row(run(days, steps=two, after=False)[0], "1.0")["days"] == 3


def test_an_app_whose_page_still_shows_the_old_home_has_no_vers(tmp_path):
    data, out = world(tmp_path, three_days())
    p = gf.store_path(data, "a~1")
    write_json_gz_stable(p, dict(gf.load_store(p), rehome={"next": "2026-10-01"}))     # its old days are being read again
    fb.run({}, data, out, {}, now=NOW)
    a = _read(os.path.join(out, fb.FILE))["apps"][0]
    assert a["old"] is True and "vers" not in a and ", versions: apps 0, rows 0, failed 0" in fb.pop_line()


def test_an_app_with_no_step_screen_gets_its_vers_too(tmp_path):
    two = {k: STEPS[k] for k in ("splash", "home")}
    days = {d(i): vrec(d(i), H1, sg=fc.sig(two)) for i in range(3)}
    data, out = world(tmp_path, days)
    _store(data, "a~1", 60, 0.6, 0.6, langs=False)
    fb.run({}, data, out, {}, now=NOW)
    assert [(r["v"], r["days"], r["h"]) for r in _read(os.path.join(out, fb.FILE))["apps"][0]["vers"]["rows"]] == [("1.0", 3, 1350)]
    fb.pop_line()


def test_the_versions_stay_out_of_the_team_files(tmp_path):
    data, out = world(tmp_path, three_days())
    fb.run({}, data, out, {"partner_build": False}, now=NOW, names={})
    mine = _read(os.path.join(out, fb.FILE))["apps"][0]
    team = _read(os.path.join(out, fb.TEAM_DIR, "fo_%s.json.gz" % mine["key"]))["app"]
    assert "vers" in mine and set(team) == set(mine) - {"vers"}
    fb.pop_line()
