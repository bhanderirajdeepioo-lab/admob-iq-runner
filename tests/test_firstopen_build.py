"""🆕 First open tab — the build step (admob_iq.firstopen_build), on made-up stores: every day of every store in one lazy
file (nothing trimmed), the status rule (last 7 final days vs the 28 before: Worse / Watch / Better / Normal, Too early,
N/A), the pointer the hub reads, one splat header rule, the switch, failure isolation and a counts-only line; BY COUNTRY
(synthetic country stores, 40 made-up countries): the lazy file's shape (every real day, every country), the app's own
status rule per country, the share, the GA4-unnamed users (measured, never clamped), the "cc" pointer only when the file
was written, stale files removed, and the app's own data byte for byte the same with a broken / too big / missing store;
the status window on the CALENDAR (the unbroken run of days ending at final till): a hole (the backfill reads oldest /
newest in turn), a lag (a fetch behind / switched off) or a "none" day inside the 35 days = Too early with the why, never a
window across a hole or weeks old; "last_day" / "missing" in the file, "last" in the pointer."""
import gzip
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

from admob_iq import firstopen_build as fb
from admob_iq.db import write_json_gz_stable
from admob_iq.fetch import ga4_firstopen as gf

NOW = datetime(2026, 10, 13, 6, 0, tzinfo=timezone.utc)


def _store(data, aid, days, home7, home28, splash=1000, langs=True):
    """`days` days to 13 Oct; Home = home7 × Splash on the last 7 final days (≤ 11 Oct), home28 before."""
    d0 = date(2026, 10, 13) - timedelta(days=days - 1)
    recs = {}
    for i in range(days):
        d = d0 + timedelta(days=i)
        last7 = date(2026, 10, 5) <= d <= date(2026, 10, 11)
        h = round(splash * (home7 if last7 or d > date(2026, 10, 11) else home28))
        recs[d.isoformat()] = dict(first_open=splash + 20, splash=splash, home=h, splash_any=splash, home_any=h,
                                   **({"language": splash // 2} if langs else {}))
    s = {"v": gf.STORE_V, "app_id": aid, "package": "com.example." + aid[-1], "time_zone": "Asia/Kolkata",
         "steps": {"splash": "SplashActivity", "home": "MainActivity", **({"language": "LanguageActivity"} if langs else {})},
         "days": recs}
    write_json_gz_stable(gf.store_path(data, aid), s)


def test_file_status_pointer_and_header(tmp_path):
    data, out = str(tmp_path / "data"), str(tmp_path / "site")
    os.makedirs(os.path.join(data, gf.DIR)); os.makedirs(out)
    _store(data, "a~1", 60, 0.50, 0.60)          # −10 pts → Worse
    _store(data, "a~2", 60, 0.57, 0.60)          # −3 → Watch
    _store(data, "a~3", 60, 0.70, 0.60)          # +10 → Better
    _store(data, "a~4", 60, 0.61, 0.60)          # +1 → Normal
    _store(data, "a~5", 20, 0.61, 0.60)          # 20 days → Too early
    _store(data, "a~6", 60, 0.61, 0.60, splash=10)   # 70 Splash in 7 days → N/A
    dash = {"uninstall": {"apps": [{"app_id": "a~1", "app": "Alpha App"}]}}
    paths = fb.run(dash, data, out, {}, now=NOW)
    assert paths == ["/firstopen*"]
    with gzip.open(os.path.join(out, fb.FILE), "rt", encoding="utf-8") as f:
        body = json.load(f)
    st = {x["key"]: x["status"] for x in body["summary"]}
    from admob_iq.fetch import ga4_uninstall as gu
    assert [st[gu.file_key("a~%d" % i)] for i in range(1, 7)] == ["Worse", "Watch", "Better", "Normal", "Too early", "N/A"]
    a1 = next(x for x in body["summary"] if x["app"] == "Alpha App")
    assert abs(a1["s2h"] - 0.5) < 1e-6 and abs(a1["usual"] - 0.6) < 1e-6 and abs(a1["change"] + 0.1) < 1e-6
    assert a1["steps"]["language"] == [0.5, 0.5] and a1["final_days"] == 58 and abs(a1["fo_day"] - 1020) < 1e-6
    app1 = next(x for x in body["apps"] if x["app"] == "Alpha App")
    assert len(app1["days"]) == 60 and app1["days"][0][0] == "2026-08-15" and app1["final_till"] == "2026-10-11"   # nothing trimmed
    assert app1["days"][0][1:4] == [1020, 1000, 600] and app1["days"][0][fb.SX] is None and a1["sample"] is None
    assert app1["days"][0][fb.XI] == 0 and len(app1["days"][0]) == fb.XI + 1      # EXACT COUNTS on: x (no country)
    assert dash["firstopen"]["file"] == fb.FILE and dash["firstopen"]["apps"]["Alpha App"]["status"] == "Worse"
    assert dash["firstopen"]["apps"]["Alpha App"]["id"] == "a~1"
    line = fb.pop_line()
    assert line.startswith("first open: apps 6, days ") and "worse 1, watch 1, better 1, normal 1, too early 1, n/a 1" in line
    assert "Alpha" not in line and "example" not in line


def test_no_store_and_switch_off_leave_no_file(tmp_path):
    data, out = str(tmp_path / "data"), str(tmp_path / "site")
    os.makedirs(out)
    open(os.path.join(out, fb.FILE), "w").close()
    dash = {"firstopen": {"file": "old"}}
    assert fb.run(dash, data, out, {}, now=NOW) == [] and "firstopen" not in dash and not os.path.exists(os.path.join(out, fb.FILE))
    open(os.path.join(out, fb.FILE), "w").close()
    fb.off(out)
    assert not os.path.exists(os.path.join(out, fb.FILE)) and fb.enabled({}) and not fb.enabled({"firstopen_tab": False})


# ── by country (firstopen_cc_<key>.json.gz) ──────────────────────────────────────────────────────────────────────────
from admob_iq.fetch import ga4_firstopen_cc as fc   # noqa: E402
from admob_iq.fetch import ga4_uninstall as gu      # noqa: E402

UNNAMED = (7, 6, 5)
NEG_DAY = "2026-08-20"                               # GA4 named a little more than its own total (sampling): kept as is


def _cc_rows(i, d):
    """Synthetic country C<i> on day d → [first_open, splash, home] (C00 … C03 big enough to judge, the rest N/A)."""
    last7 = date(2026, 10, 5) <= d
    if i < 4:
        fo, sp = (1100, 900, 700, 500)[i], (1000, 800, 600, 400)[i]
        return [fo, sp, round(sp * ((0.50, 0.57, 0.70, 0.61)[i] if last7 else 0.60))]
    if i in (37, 38):
        return [0, 0, 0] if (i == 38 and d < date(2026, 9, 1)) else [20, 10, 5]
    if i == 39:
        return [20, 10, 5] if last7 else [30, 20, 10]
    fo = 40 - i // 2
    return [fo, fo - 12, (fo - 12) // 2]


def _cc_store(data, aid, days=60, n=40, smp_day=None, broken=False):
    d0 = date(2026, 10, 13) - timedelta(days=days - 1)
    recs = {(d0 - timedelta(days=1)).isoformat(): {"none": True, "at": "x"}}
    for k in range(days):
        d = d0 + timedelta(days=k)
        c = {"C%02d" % i: _cc_rows(i, d) for i in range(n)}
        c = {cc: v for cc, v in c.items() if any(v)}   # the fetch leaves out a country nobody of reached
        t = [sum(v[j] for v in c.values()) + UNNAMED[j] for j in range(3)]
        if d.isoformat() == NEG_DAY:
            t[0] = sum(v[0] for v in c.values()) - 3
        recs[d.isoformat()] = {"c": c, "t": t, "smp": 0.5 if d.isoformat() == smp_day else None, "fin": True,
                               "sg": "s", "at": "x"}
    if broken:
        recs[(d0 + timedelta(days=3)).isoformat()]["c"]["C00"] = "x"
    s = {"v": fc.STORE_V, "app_id": aid, "package": "com.example.x", "time_zone": "Asia/Kolkata", "days": recs}
    write_json_gz_stable(fc.store_path(data, aid), s)
    return recs


def _read(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _bare(path):
    """The file's body without the checks (they read the country store: this test is about the app's own data)."""
    body = _read(path)
    for x in body["summary"]:
        x.pop("chk", None)
    return body


def _dirs(tmp_path):
    data, out = str(tmp_path / "data"), str(tmp_path / "site")
    os.makedirs(os.path.join(data, gf.DIR)); os.makedirs(out)
    return data, out


def test_country_file_every_country_status_share_unnamed_and_pointer(tmp_path):
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.50, 0.60)
    _store(data, "a~2", 60, 0.57, 0.60)
    _store(data, "a~3", 60, 0.61, 0.60)
    recs = _cc_store(data, "a~1", smp_day="2026-10-06")
    _cc_store(data, "a~2", days=20)                   # 20 days → every country Too early
    dash = {}
    assert fb.run(dash, data, out, {}, now=NOW) == ["/firstopen*"]   # no new header rule
    k1, k2, k3 = (gu.file_key("a~%d" % i) for i in (1, 2, 3))
    assert sorted(f for f in os.listdir(out) if f.startswith("firstopen")) == sorted(
        [fb.FILE, "firstopen_cc_%s.json.gz" % k1, "firstopen_cc_%s.json.gz" % k2])
    body = _read(os.path.join(out, "firstopen_cc_%s.json.gz" % k1))
    assert body["v"] == 1 and body["key"] == k1 and body["app_id"] == "a~1"
    assert body["final_till"] == "2026-10-11" and body["first_day"] == "2026-08-15"
    days = body["days"]
    assert len(days) == 60 and [d[0] for d in days] == sorted(d[0] for d in days)     # every real day, the none day out
    assert all(len(d) == 6 for d in days) and len(days[-1][5]) == 40 and "C38" not in days[0][5]   # as stored
    neg = next(d for d in days if d[0] == NEG_DAY)
    assert neg[1] == sum(v[0] for v in neg[5].values()) - 3                           # measured, never clamped
    assert next(d for d in days if d[0] == "2026-10-06")[4] == 0.5
    S = body["summary"]
    assert len(S) == 40 and {x["cc"] for x in S} == {"C%02d" % i for i in range(40)}   # every country kept
    assert [x["cc"] for x in S[:4]] == ["C00", "C01", "C02", "C03"]
    assert [x["cc"] for x in S[-4:]] == ["C36", "C39", "C37", "C38"]   # 7-day first opens, then all-time, then the code
    st = {x["cc"]: x["status"] for x in S}
    assert [st["C%02d" % i] for i in range(4)] == ["Worse", "Watch", "Better", "Normal"]
    assert {st["C%02d" % i] for i in range(4, 40)} == {"N/A"}
    c0 = S[0]
    assert set(c0) == {"cc", "status", "why", "s2h", "usual", "change", "opened", "opened_usual", "fo_day", "fo_day_usual",
                       "final_days", "sample", "share"}
    assert abs(c0["s2h"] - 0.5) < 1e-6 and abs(c0["usual"] - 0.6) < 1e-6 and abs(c0["fo_day"] - 1100) < 1e-6
    assert c0["final_days"] == 58 and c0["sample"] == 0.5 and abs(c0["opened"] - 1000 / 1100) < 1e-6
    w7 = [d for d in days if "2026-10-05" <= d[0] <= "2026-10-11"]
    t7 = sum(d[1] for d in w7)
    assert abs(c0["share"] - 7 * 1100 / t7) < 1e-6
    assert abs(sum(x["share"] for x in S) + body["unnamed"]["summary"]["share"] - 1) < 1e-5   # the board adds up
    u = body["unnamed"]["summary"]
    assert u == {"fo_day": 7.0, "opened": round(6 / 7, 6), "s2h": round(5 / 6, 6), "share": round(49 / t7, 6)}
    b2 = _read(os.path.join(out, "firstopen_cc_%s.json.gz" % k2))
    assert {x["status"] for x in b2["summary"]} == {"Too early"} and len(b2["days"]) == 20
    assert {x["why"] for x in b2["summary"]} == {"history 18 final days"} and b2["missing"] == 0   # young, not a hole
    # the pointer on the app's entry (only where the file was written)
    main = _read(os.path.join(out, fb.FILE))
    apps = {a["key"]: a for a in main["apps"]}
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    import hashlib
    assert apps[k1]["cc"] == {"file": "firstopen_cc_%s.json.gz" % k1, "v": hashlib.sha1(raw).hexdigest()[:12],
                              "from": "2026-08-15", "last": "2026-10-13", "n": 40, "days": 60}
    assert body["last_day"] == "2026-10-13" and body["missing"] == 0                  # the status window is whole
    assert apps[k2]["cc"]["n"] == 40 and apps[k2]["cc"]["days"] == 20 and "cc" not in apps[k3]
    assert set(dash["firstopen"]) == {"file", "v", "apps"}                         # the dashboard pointer as before
    line = fb.pop_line()
    assert ", by country: apps 2, countries 40, kb " in line and "failed" not in line.split(", checks:")[0]
    assert "C00" not in line and "example" not in line


def test_country_part_never_changes_the_app_data(tmp_path, monkeypatch):
    """A broken country store, a store with no real day, a file over the guard: the app's own First open data and file are
    byte for byte what they are with no country store at all."""
    base, out0 = _dirs(tmp_path / "base")
    for i in (1, 2, 3):
        _store(base, "a~%d" % i, 60, 0.50 + i / 100, 0.60)
    fb.run({}, base, out0, {}, now=NOW)
    refm = _read(os.path.join(out0, fb.FILE))
    assert "firstopen_cc_" not in json.dumps(refm) and not any(f.startswith("firstopen_cc_") for f in os.listdir(out0))
    line0 = fb.pop_line()
    assert re.sub(r", team: apps \d+, kb \d+, no account name \d+, leak \d+, failed \d+", "", line0).endswith(", by country: apps 0, countries 0, kb 0, installs: apps 0, kb 0, checks: apps 0, worse 0, update worse 0, "
                            "update better 0, failed 0, exact days 0")
    # an empty country folder and a store with only "none" days change nothing
    os.makedirs(os.path.join(base, fc.DIR))
    write_json_gz_stable(fc.store_path(base, "a~3"), {"v": fc.STORE_V, "app_id": "a~3", "days": {"2026-10-01": {"none": True}}})
    fb.run({}, base, out0, {}, now=NOW)
    assert _bare(os.path.join(out0, fb.FILE)) == refm
    # a.1 good, a.2 broken (+ its old file in the site), a stale file of an app gone
    k1, k2 = gu.file_key("a~1"), gu.file_key("a~2")
    _cc_store(base, "a~1")
    _cc_store(base, "a~2", broken=True)
    for k in (k2, "0123456789ab"):
        open(os.path.join(out0, "firstopen_cc_%s.json.gz" % k), "w").close()
    dash = {}
    assert fb.run(dash, base, out0, {}, now=NOW) == ["/firstopen*"]
    got = _read(os.path.join(out0, fb.FILE))
    assert sorted(f for f in os.listdir(out0) if f.startswith("firstopen_cc_")) == ["firstopen_cc_%s.json.gz" % k1]
    a1 = next(a for a in got["apps"] if a["key"] == k1)
    assert a1.pop("cc")["file"] == "firstopen_cc_%s.json.gz" % k1
    for x in got["summary"]:
        x.pop("chk", None)                                               # (the checks come from the country store too)
    assert got == refm                                                   # everything else exactly as without it
    assert "failed 1, too big 0" in fb.pop_line()
    # a country file over its guard: not written, no pointer, the app file as without it
    monkeypatch.setattr(fb, "CC_MAX_GZ", 10)
    fb.run({}, base, out0, {}, now=NOW)
    monkeypatch.undo()
    assert _bare(os.path.join(out0, fb.FILE)) == refm
    assert not any(f.startswith("firstopen_cc_") for f in os.listdir(out0))
    assert "failed 1, too big 1" in fb.pop_line()
    # the country module itself failing costs only the country files
    monkeypatch.setattr(fb, "build_cc", lambda *a, **k: 1 / 0)
    fb.run({}, base, out0, {}, now=NOW)
    monkeypatch.undo()
    assert _bare(os.path.join(out0, fb.FILE)) == refm
    # switched off / no store: every country file goes with the main file
    fb.run({}, base, out0, {}, now=NOW)
    assert any(f.startswith("firstopen_cc_") for f in os.listdir(out0))
    fb.off(out0)
    assert not [f for f in os.listdir(out0) if f.startswith("firstopen")]
    open(os.path.join(out0, "firstopen_cc_%s.json.gz" % k1), "w").close()
    assert fb.run({}, str(tmp_path / "nothing"), out0, {}, now=NOW) == []
    assert not [f for f in os.listdir(out0) if f.startswith("firstopen")]


def test_country_rows_feed_the_app_rule_unchanged():
    """summarize() is the one rule: a country's entry is what summarize() says on its rows in the app's layout."""
    recs = {}
    for k in range(40):
        d = (date(2026, 9, 1) + timedelta(days=k)).isoformat()
        recs[d] = {"c": {"AA": [50, 40, 20 if k < 33 else 10], "BB": [5, 4, 2]}, "t": [60, 48, 24], "smp": None}
    body = fb.build_cc({"days": recs}, "k", "a", "2026-10-08")
    rows = [[d, 50, 40, 20 if i < 33 else 10] + [None] * 5 + [None] for i, d in enumerate(sorted(recs))]
    want = fb.summarize("AA", "AA", rows, "2026-10-08")
    got = body["summary"][0]
    assert got["cc"] == "AA" and all(got[k] == want[k] for k in fb.CC_KEEP)
    assert body["summary"][1]["cc"] == "BB"
    assert fb.build_cc({"days": {"2026-09-01": {"none": True}}}, "k", "a", "2026-10-08") is None


def _gap_store(skip, k_none=()):
    """AA (judged) and BB (small): S2H 50 % the last 24 days, 60 % before; 63 days back from final till 18 Oct 2026, the
    days `skip(k)` (k days before final till) not read, the days in k_none read as {"none": true}; 2 not-final days."""
    ft, recs = date(2026, 10, 18), {}
    for k in range(-2, 63):
        d = (ft - timedelta(days=k)).isoformat()
        if skip(k):
            continue
        if k in k_none:
            recs[d] = {"none": True}
            continue
        s2h = 0.5 if k < 24 else 0.6
        c = {"AA": [1200, 1000, round(1000 * s2h)], "BB": [12, 10, 5]}
        recs[d] = {"c": c, "t": [1212 + 8, 1010 + 6, c["AA"][2] + 5 + 4], "smp": None}
    return {"days": recs}


def test_country_status_window_is_the_calendar_run_ending_at_final_till():
    """The country store has holes (its backfill reads oldest / newest in turn) or lags (a deferred / switched-off fetch):
    the status, the 7-day values, the share and the unnamed users come only from the unbroken calendar run that ends at
    final till — a hole or a lag inside the 35 days = Too early (why says which), never a window across a hole or weeks
    old; every real day stays in "days"."""
    ft = "2026-10-18"
    whole = fb.build_cc(_gap_store(lambda k: False), "k", "a", ft)
    aa = whole["summary"][0]
    assert aa["cc"] == "AA" and aa["status"] == "Watch" and abs(aa["change"] - (0.5 - (17 * 0.5 + 11 * 0.6) / 28)) < 1e-6
    assert whole["missing"] == 0 and whole["last_day"] == "2026-10-20" and len(whole["days"]) == 65
    # backfill half done: days 23 … 42 before final till not read yet → Too early, no Worse from a window across the hole
    half = fb.build_cc(_gap_store(lambda k: 23 <= k <= 42), "k", "a", ft)
    assert {x["status"] for x in half["summary"]} == {"Too early"}
    assert {x["why"] for x in half["summary"]} == {"country data incomplete: 12 din missing"} and half["missing"] == 12
    assert len(half["days"]) == 45 and half["first_day"] == "2026-08-17"                # every real day kept
    a2 = half["summary"][0]
    assert a2["final_days"] == 23 and abs(a2["s2h"] - 0.5) < 1e-6 and abs(a2["fo_day"] - 1200) < 1e-6
    assert abs(a2["usual"] - 0.5) < 1e-6 and a2["change"] == 0                         # only days of the unbroken run
    assert abs(a2["share"] - 1200 / 1220) < 1e-6 and half["unnamed"]["summary"]["fo_day"] == 8.0
    # the fetch stopped: the newest day 12 days before final till → Too early "country data <day> tak", nothing judged,
    # no 7-day value from old days (not "0 / day")
    old = fb.build_cc(_gap_store(lambda k: k < 12), "k", "a", ft)
    assert {x["status"] for x in old["summary"]} == {"Too early"}
    assert {x["why"] for x in old["summary"]} == {"country data 2026-10-06 tak"} and old["missing"] == 12
    assert old["last_day"] == "2026-10-06" and len(old["days"]) == 51
    for x in old["summary"]:
        assert x["s2h"] is None and x["usual"] is None and x["change"] is None and x["fo_day"] is None
        assert x["share"] is None and x["final_days"] == 0
    assert [x["cc"] for x in old["summary"]] == ["AA", "BB"]                            # all-time first opens order
    assert old["unnamed"]["summary"] == {"fo_day": None, "opened": None, "s2h": None, "share": None}
    # final till itself not read (a later not-final day is): a lag too
    lag = fb.build_cc(_gap_store(lambda k: k == 0), "k", "a", ft)
    assert {x["why"] for x in lag["summary"]} == {"country data 2026-10-17 tak"} and lag["missing"] == 1
    # a {"none": true} day inside the window is a hole; one older than the 35 days changes nothing
    nn = fb.build_cc(_gap_store(lambda k: False, k_none=(3,)), "k", "a", ft)
    assert {x["status"] for x in nn["summary"]} == {"Too early"} and nn["missing"] == 1
    assert nn["summary"][0]["why"] == "country data incomplete: 1 din missing"
    far = fb.build_cc(_gap_store(lambda k: 40 <= k <= 45), "k", "a", ft)
    assert far["missing"] == 0 and far["summary"][0]["status"] == "Watch" and far["summary"][0]["final_days"] == 40
    assert far["summary"][0] == dict(aa, final_days=40)
    # the rule is still summarize(): the run's rows give exactly its answer
    rows = [[d[0], *d[5]["AA"], None, None, None, None, None, None] for d in half["days"] if "2026-09-26" <= d[0] <= ft]
    want = fb.summarize("AA", "AA", rows, ft)
    assert all(a2[k] == want[k] for k in fb.CC_KEEP if k != "why") and want["why"] == "history 23 final days"


def test_country_file_lists_the_days_ga4_no_longer_has():
    """A day the country fetch found gone from GA4's funnel ({"none": true, "why": "ga4"}) is listed in "gone" with the
    first opens GA4's report still gave per country ("gone_fo"; an older record without them: listed, no counts); a
    plain none day (GA4 named no country) in "nobody" — the page tells both from a day not read yet."""
    rec = {"c": {"AA": [5, 4, 2]}, "t": [6, 5, 2], "smp": None, "fin": True, "sg": "x", "at": "t"}
    store = {"days": {"2026-08-10": dict(rec),
                      "2026-08-01": {"none": True, "why": "ga4", "n": 2, "fo": {"AA": 7, "BB": 1}, "at": "t"},
                      "2026-08-02": {"none": True, "why": "ga4", "at": "t"}, "2026-08-05": {"none": True, "at": "t"}}}
    body = fb.build_cc(store, "k", "a~1", "2026-08-10")
    assert body["gone"] == ["2026-08-01", "2026-08-02"] and body["first_day"] == "2026-08-10"
    assert body["gone_fo"] == {"2026-08-01": {"AA": 7, "BB": 1}} and body["nobody"] == ["2026-08-05"]
    assert [d[0] for d in body["days"]] == ["2026-08-10"]               # never a row of zeros for them



def test_a_day_nobody_opened_the_app_is_a_country_day_of_zeros():
    """GA4 names no country on a day nobody opened the app ({"none": true}): when the app's own funnel has 0 first opens
    that day, the country file counts it as a real day of zeros — no hole, not in "nobody", "missing" 0, the status and
    the 7-day values over 7 calendar days — never "abhi nahi padhe". A none day the app's funnel has users for stays a
    hole, and a day GA4 no longer has ("why": "ga4") is never made zero."""
    ft = "2026-10-18"
    z = fb.build_cc(_gap_store(lambda k: False, k_none=(3,)), "k", "a", ft, zero={"2026-10-15"})
    assert z["missing"] == 0 and z["nobody"] == [] and len(z["days"]) == 65
    assert [d for d in z["days"] if d[0] == "2026-10-15"] == [["2026-10-15", 0, 0, 0, None, {}]]
    aa = z["summary"][0]
    assert aa["cc"] == "AA" and aa["status"] == "Watch" and abs(aa["fo_day"] - 6 * 1200 / 7) < 1e-5
    nn = fb.build_cc(_gap_store(lambda k: False, k_none=(3,)), "k", "a", ft)
    assert nn["missing"] == 1 and nn["nobody"] == ["2026-10-15"]
    s = _gap_store(lambda k: False, k_none=(3,))
    s["days"]["2026-10-15"]["why"] = "ga4"
    g = fb.build_cc(s, "k", "a", ft, zero={"2026-10-15"})
    assert g["missing"] == 1 and g["gone"] == ["2026-10-15"] and g["nobody"] == []


def test_the_country_file_takes_the_zero_days_from_the_app_s_own_funnel(tmp_path):
    """A day the app's funnel left out that GA4's own daily report read as nobody is a row of zeros in the page file — the
    7-day values over 7 calendar days — and the country file's day of zeros, not "nobody" (the build step:
    fill_zero_days, then attach_cc); a left-out day that report has users on stays out."""
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.50, 0.60)
    from admob_iq.fetch import ga4_newusers as gn
    s = gf.load_store(gf.store_path(data, "a~1"))
    del s["days"]["2026-10-08"]                       # GA4's funnel left the day out: nobody opened the app
    del s["days"]["2026-10-02"]                       # left out too, but GA4's daily report has users: never a 0
    write_json_gz_stable(gf.store_path(data, "a~1"), s)
    write_json_gz_stable(gn.store_path(data, "a~1"), {"v": gn.STORE_V, "app_id": "a~1", "days": {
        "2026-10-08": {"a": {}, "p": {}}, "2026-10-02": {"a": {"US": 40}, "p": {}}}})
    recs = _cc_store(data, "a~1")
    recs["2026-10-08"] = {"none": True, "at": "x"}
    c = fc.load_store(fc.store_path(data, "a~1"))
    c["days"] = recs
    write_json_gz_stable(fc.store_path(data, "a~1"), c)
    fb.run({}, data, out, {}, now=NOW)
    body = _read(os.path.join(out, fb.cc_file(gu.file_key("a~1"))))
    assert ["2026-10-08", 0, 0, 0, None, {}] in body["days"]
    assert body["nobody"] == sorted(k for k, v in recs.items() if v.get("none") and k != "2026-10-08")    # (the older one)
    page = _read(os.path.join(out, fb.FILE))
    app = page["apps"][0]
    assert [r[:4] for r in app["days"] if r[0] == "2026-10-08"] == [["2026-10-08", 0, 0, 0]] and len(app["days"]) == 59
    assert "2026-10-02" not in {r[0] for r in app["days"]}
    assert page["summary"][0]["fo_day"] == round(6 * 1020 / 7, 6)      # 5 … 11 Oct, the 0 day one of them (not 4 Oct)


def test_installs_file_joins_google_ads_and_ga4_by_package(tmp_path):
    """INSTALLED BUT NEVER OPENED (owner, 2 Nov 2026): the app's Google Ads store-days (by its Play package) and its GA4
    first opens by country in one lazy file — every day either source has, a source not read for a day = null (never 0),
    Google Ads' unmapped "XX" and GA4's "(not set)" as one "--"; the "ads" pointer only when written; a stale file removed;
    an app with neither source gets no file; the app's own data unchanged."""
    from admob_iq.fetch import gads_inst_day as gi
    from admob_iq.fetch import ga4_newusers as gn
    from admob_iq.fetch import ga4_uninstall as gu
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.5, 0.6)
    _store(data, "a~2", 60, 0.5, 0.6)
    fb.run({}, data, out, {}, now=NOW)
    ref = _read(os.path.join(out, fb.FILE))
    fb.pop_line()
    os.makedirs(os.path.join(data, gi.DIR))
    write_json_gz_stable(os.path.join(data, gi.DIR, "2026-10.json.gz"), {"v": 1, "month": "2026-10", "days": {
        "com.example.1": {"2026-10-01": {"XA": [10, 9], "XX": [1, 0.5]}, "2026-10-02": {}},
        "com.example.9": {"2026-10-01": {"XA": [5, 5]}}}})
    write_json_gz_stable(gn.store_path(data, "a~1"), {"v": gn.STORE_V, "app_id": "a~1", "days": {
        "2026-10-02": {"a": {"XA": 12, "--": 2}, "p": {"XA": 8}}, "2026-10-03": {"a": {}, "p": {}}}})
    k1, k2 = gu.file_key("a~1"), gu.file_key("a~2")
    open(os.path.join(out, "firstopen_ads_0123456789ab.json.gz"), "w").close()
    dash = {}
    fb.run(dash, data, out, {}, now=NOW)
    assert sorted(f for f in os.listdir(out) if f.startswith("firstopen_ads_")) == ["firstopen_ads_%s.json.gz" % k1]
    body = _read(os.path.join(out, "firstopen_ads_%s.json.gz" % k1))
    assert body["days"] == [["2026-10-01", [11, 9.5, None, None], {"--": [1, 0.5, None, None], "XA": [10, 9, None, None]}],
                            ["2026-10-02", [0, 0, 8, 14], {"--": [0, 0, 0, 2], "XA": [0, 0, 8, 12]}],
                            ["2026-10-03", [None, None, 0, 0], {}]]
    assert (body["first_day"], body["last_day"], body["ads_from"], body["ga4_from"]) == \
        ("2026-10-01", "2026-10-03", "2026-10-01", "2026-10-02")
    got = _read(os.path.join(out, fb.FILE))
    a1 = next(a for a in got["apps"] if a["key"] == k1)
    p = a1.pop("ads")
    assert p["file"] == "firstopen_ads_%s.json.gz" % k1 and (p["from"], p["last"]) == ("2026-10-01", "2026-10-03")
    assert "ads" not in next(a for a in got["apps"] if a["key"] == k2)
    assert got == ref                                                    # everything else exactly as without it
    assert ", installs: apps 1, kb " in fb.pop_line()


# ── the checks (summary[i]["chk"]: admob_iq.firstopen_check) ─────────────────────────────────────────────────────────
from admob_iq import firstopen_check as fck     # noqa: E402

WORSE_WEEK = (date(2026, 9, 28), date(2026, 10, 4))      # the week the check of 13 Oct is about (Tue: the week before last)


def _chk_cc(data, aid, week_h=600, days=60, f_y=1000, tz="Asia/Kolkata", steps=((date(2026, 1, 1), 600),)):
    """A country store of `days` days to 13 Oct: 1000 first opens, 1000 Splash and 600 Home a day in one big country, the
    checked week at week_h; every record read 10 h after its day, final from 7 days old."""
    recs = {}
    for k in range(days):
        d = date(2026, 10, 13) - timedelta(days=days - 1 - k)
        h = week_h if WORSE_WEEK[0] <= d <= WORSE_WEEK[1] else 600
        for first, hh in steps:                        # Home from a day on (a numbering reset, a bad update …)
            h = hh if d >= first and not WORSE_WEEK[0] <= d <= WORSE_WEEK[1] else h
        end = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1, hours=10)
        recs[d.isoformat()] = {"t": [f_y if d == date(2026, 10, 12) else 1000, 1000, h], "c": {"AA": [1000, 1000, h]},
                               "fin": (date(2026, 10, 13) - d).days >= 7, "sg": "s", "smp": None,
                               "at": end.strftime("%Y-%m-%dT%H:%M:%SZ")}
    write_json_gz_stable(fc.store_path(data, aid), {"v": fc.STORE_V, "app_id": aid, "package": "com.example.x",
                                                    "time_zone": tz, "days": recs})


_SAME = object()


def _chk_run(tmp_path, s=_SAME, now=NOW, build=fb, stores=(("a~1", 550), ("a~2", 600))):
    data, out = _dirs(tmp_path)
    for i, (aid, h) in enumerate(stores):
        _store(data, aid, 60, 0.6, 0.6)
        _chk_cc(data, aid, h)
    dash = {}
    assert build.run(dash, data, out, {} if s is _SAME else s, now=now) == ["/firstopen*"]
    return data, out, dash, _read(os.path.join(out, fb.FILE))


def test_every_app_with_a_country_store_gets_its_chk_and_the_pointer_stays(tmp_path):
    data, out = _dirs(tmp_path)
    for aid, h in (("a~1", 550), ("a~2", 600)):
        _store(data, aid, 60, 0.6, 0.6)
        _chk_cc(data, aid, h)
    _store(data, "a~3", 60, 0.6, 0.6)                                  # no country store: no chk
    dash = {"uninstall": {"apps": [{"app_id": "a~1", "app": "Alpha App"}]}}
    assert fb.run(dash, data, out, {}, now=NOW) == ["/firstopen*"]
    body = _read(os.path.join(out, fb.FILE))
    by = {x["key"]: x for x in body["summary"]}
    k1, k2, k3 = (gu.file_key("a~%d" % i) for i in (1, 2, 3))
    assert "chk" not in by[k3] and set(by[k1]["chk"]) == {"td", "wk", "w", "upd", "day"}
    c1, c2 = by[k1]["chk"], by[k2]["chk"]
    assert (c1["td"], c1["wk"]) == ("2026-10-13", "2026-09-28") and c1["upd"] is None
    assert c1["w"]["res"] == "gira" and c1["w"]["drop"] == 5.0 and c1["w"]["n"] == 1 and c1["w"]["cc"] == "AA"
    assert c2["w"]["res"] == "theek" and c2["w"]["drop"] == 0.0
    assert c1["day"] == {"d": "2026-10-12", "res": "ok", "f": 1000, "mf": 1000.0, "rf": 1.0, "ri": None, "src": None,
                         "nv": None, "nd": None}
    assert set(dash["firstopen"]) == {"file", "v", "apps"}                # the pointer exactly as before
    line = fb.pop_line()
    assert ", checks: apps 2, worse 1, update worse 0, update better 0, failed 0" in line and "Alpha" not in line
    assert line.endswith(", exact days 0") and "first open check skipped" not in line
    json.dumps(body, allow_nan=False)


def test_s_none_and_s_empty_both_check_and_partner_build_does_not(tmp_path):
    for s in (None, {}):
        _, _, dash, body = _chk_run(tmp_path / ("s%s" % (s is None)), s=s)
        assert all("chk" in x for x in body["summary"]) and ", checks: apps 2" in fb.pop_line()
    _, out, dash, body = _chk_run(tmp_path / "p", s={"partner_build": True})
    assert not any("chk" in x for x in body["summary"]) and ", checks:" not in fb.pop_line()
    assert set(dash["firstopen"]) == {"file", "v", "apps"}
    assert _read(os.path.join(out, fb.FILE)) == body


def test_now_is_injectable_and_the_default_is_the_real_clock(tmp_path):
    fri = datetime(2026, 10, 16, 6, 0, tzinfo=timezone.utc)                   # Friday in Kolkata: the next week
    _, _, _, body = _chk_run(tmp_path / "a", now=fri)
    chk = body["summary"][0]["chk"]
    assert (chk["td"], chk["wk"]) == ("2026-10-16", "2026-10-05")
    data, out = _dirs(tmp_path / "b")
    _store(data, "a~1", 60, 0.6, 0.6)
    _chk_cc(data, "a~1")
    assert fb.run({}, data, out, {}) == ["/firstopen*"]                       # now=None: the real UTC clock
    assert _read(os.path.join(out, fb.FILE))["summary"][0]["chk"]["wk"] <= fck.check_week(datetime.now(timezone.utc).date()).isoformat()


def test_a_failing_app_costs_only_its_chk_and_prints_one_line(tmp_path, monkeypatch, capsys):
    real, bad = fck.compose, gu.file_key("a~2")

    def boom(A, now):
        if A["raw_f"].get(date(2026, 10, 13)) == 1001:                    # (marks a~2 below)
            raise ZeroDivisionError("a private message that must never be logged")
        return real(A, now)
    monkeypatch.setattr(fck, "compose", boom)
    data, out = _dirs(tmp_path)
    for aid in ("a~1", "a~2", "a~3"):
        _store(data, aid, 60, 0.6, 0.6)
        _chk_cc(data, aid)
    cc = fc.load_store(fc.store_path(data, "a~2"))
    cc["days"]["2026-10-13"]["t"][0] = 1001
    write_json_gz_stable(fc.store_path(data, "a~2"), cc)
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]            # the file is still written
    body = _read(os.path.join(out, fb.FILE))
    assert [("chk" in x) for x in sorted(body["summary"], key=lambda x: x["app"])].count(True) == 2
    assert "chk" not in next(x for x in body["summary"] if x["key"] == bad)
    err = capsys.readouterr().err
    assert err.count("first open check skipped") == 1 and "first open check skipped: ZeroDivisionError\n" in err
    assert "private message" not in err
    assert ", checks: apps 2, worse 0, update worse 0, update better 0, failed 1" in fb.pop_line()


def test_a_chk_that_is_not_plain_json_is_a_failure_not_a_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fck, "compose", lambda A, now: {"x": float("nan")})
    _, _, dash, body = _chk_run(tmp_path)
    assert not any("chk" in x for x in body["summary"]) and "first open check skipped: ValueError" in capsys.readouterr().err
    assert ", checks: apps 0, worse 0, update worse 0, update better 0, failed 2" in fb.pop_line()
    json.dumps(body, allow_nan=False)


def test_the_whole_step_failing_never_raises_and_leaves_no_chk(capsys):
    counts = {}
    data = {"summary": [None], "apps": []}
    fb.attach_checks(data, "/nowhere", counts, NOW)
    assert counts["chk_failed"] == 1 and counts["chk_apps"] == 0
    assert capsys.readouterr().err == "first open check skipped: TypeError\n"
    fb.attach_checks(None, "/nowhere", {}, NOW)                           # (even no data at all)
    assert capsys.readouterr().err == "first open check skipped: TypeError\n"


def test_the_checks_do_not_change_with_ga4_final_days(tmp_path, final_days):
    """The check does not wait for `fin`: 3 (the pin) and 7 days give the same chk (the page rows differ, they are not
    this)."""
    b7 = final_days(7, gf, fc, fb)[2]
    _, _, _, a = _chk_run(tmp_path / "a")
    _, _, _, b = _chk_run(tmp_path / "b", build=b7)
    assert [x["chk"] for x in a["summary"]] == [x["chk"] for x in b["summary"]] \
        and {x["chk"]["w"]["res"] for x in a["summary"]} == {"gira", "theek"}


def _wz(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(body, f)


def test_release_and_third_check_read_the_screens_and_admob_stores(tmp_path):
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.6, 0.6)
    _chk_cc(data, "a~1", 600)
    key = gu.file_key("a~1")
    # GA4 views by version: 1.1 reaches half on 10 Oct, only the newest days in recent.json.gz (the month file the rest)
    month = {"days": {"2026-10-%02d" % d: {"rV": {"r": [["1.0", "Home", 1000]]}} for d in range(5, 10)}}
    recent = {"days": {"2026-10-%02d" % d: {"rV": {"r": [["1.0", "Home", 500], ["1.1", "Home", 500]]}} for d in range(10, 14)}}
    _wz(os.path.join(data, "ga4_screens", key, "ver_2026-10.json.gz"), month)
    _wz(os.path.join(data, "ga4_screens", key, "recent.json.gz"), recent)
    # GA4 all events and AdMob requests: 12 Oct (yesterday) has the events down, the requests not
    ev = {"days": {"2026-09-%02d" % d: {"t": {"ev": 1000}} for d in range(15, 31)}}
    ev["days"].update({"2026-10-%02d" % d: {"t": {"ev": 1000}} for d in range(1, 14)})
    ev["days"]["2026-10-12"] = {"t": {"ev": 100}}
    _wz(os.path.join(data, "ga4_screens", key, "core_2026-09.json.gz"), {"days": {k: v for k, v in ev["days"].items() if k < "2026-10"}})
    _wz(os.path.join(data, "ga4_screens", key, "core_2026-10.json.gz"), {"days": {k: v for k, v in ev["days"].items() if k >= "2026-10"}})
    _wz(os.path.join(data, "version", key, "2026-09.json.gz"), {"b": [[d, 0, 0, 700, 0] for d in range(15, 31)]})
    _wz(os.path.join(data, "version", key, "2026-10.json.gz"), {"b": [[d, 0, 0, 700, 0] for d in range(1, 14)]})
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    chk = _read(os.path.join(out, fb.FILE))["summary"][0]["chk"]
    assert [(u["v"], u["d"], u["res"]) for u in chk["upd"]] == [("1.1", "2026-10-10", "normal")]
    assert chk["upd"][0]["fin"] is False                                    # 11 and 12 Oct are not final yet
    assert (chk["day"]["res"], chk["day"]["why"], chk["day"]["nv"], chk["day"]["nd"]) == ("nodata", "ga4", "1.1", "2026-10-10")
    assert fb.pop_line().count("checks: apps 1") == 1


def test_update_counts_in_the_line_are_the_releases_of_the_last_14_days(tmp_path):
    """An old release that rose is not counted, the recent one that fell is: worse 1, better 0."""
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.6, 0.6)
    _chk_cc(data, "a~1", 600, steps=((date(2026, 9, 1), 500), (date(2026, 9, 20), 600), (date(2026, 10, 10), 500)))
    key = gu.file_key("a~1")
    vers = {}
    for k in range(40):                                                   # 3 Sep … 12 Oct: 1.1 at 20 Sep, 1.2 at 10 Oct
        d = date(2026, 9, 3) + timedelta(days=k)
        vers[d.isoformat()] = {"1.0": 1000} if d < date(2026, 9, 20) else {"1.0": 500, "1.1": 500} if d < date(2026, 10, 10) \
            else {"1.1": 500, "1.2": 500}
    _wz(os.path.join(data, "ga4_screens", key, "recent.json.gz"),
        {"days": {k: {"rV": {"r": [[v, "Home", n] for v, n in x.items()]}} for k, x in vers.items()}})
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    chk = _read(os.path.join(out, fb.FILE))["summary"][0]["chk"]
    assert [(u["v"], u["d"], u["res"]) for u in chk["upd"]] == [("1.2", "2026-10-10", "fell"), ("1.1", "2026-09-20", "rose")]
    assert chk["day"]["nv"] == "1.2" and ", checks: apps 1, worse 0, update worse 1, update better 0, failed 0" in fb.pop_line()


def test_installs_and_page_rows_reach_the_checks(tmp_path):
    from admob_iq.fetch import ga4_newusers as gn
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.6, 0.6)
    st = gf.load_store(gf.store_path(data, "a~1"))
    for d in st["days"]:                                                  # the checked week: language share 50 % → 30 %
        if "2026-09-28" <= d <= "2026-10-04":
            st["days"][d]["language"] = 300
    write_json_gz_stable(gf.store_path(data, "a~1"), st)
    _chk_cc(data, "a~1", 550)
    write_json_gz_stable(gn.store_path(data, "a~1"), {"v": gn.STORE_V, "app_id": "a~1", "days": {
        (date(2026, 9, 15) + timedelta(days=k)).isoformat(): {"a": {"AA": 100}, "p": {}} for k in range(29)}})
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    chk = _read(os.path.join(out, fb.FILE))["summary"][0]["chk"]
    assert (chk["w"]["res"], chk["w"]["st"], chk["w"]["std"]) == ("gira", "language", 20.0)
    assert (chk["day"]["src"], chk["day"]["ri"]) == ("ga4", 1.0)
    fb.pop_line()


def test_the_exact_rows_splash_reaches_the_checks(tmp_path):
    from tests import test_firstopen_exact as ex
    data = str(tmp_path / "data")
    os.makedirs(os.path.join(data, gf.DIR)); os.makedirs(os.path.join(data, fc.DIR))
    ex._main(data)
    ex._cc(data)
    counts = {}
    assert fb.build_data({}, data, ex.NOW, counts, exact=True) is not None
    assert counts["_sp"] == {gu.file_key(ex.AID): {d: 1000 for d in ex.SAMPLED}}


def _recent_versions(data, aid, days):
    """data/ga4_screens/<key>/recent.json.gz with {day: {version: views}}."""
    _wz(os.path.join(data, "ga4_screens", gu.file_key(aid), "recent.json.gz"),
        {"days": {k: {"rV": {"r": [[v, "Home", n] for v, n in x.items()]}} for k, x in days.items()}})


def test_a_release_exactly_14_days_old_is_counted_and_a_15_day_old_one_is_not(tmp_path):
    for rel, worse in ((date(2026, 9, 29), 1), (date(2026, 9, 28), 0)):          # NOW is 13 Oct: 14 and 15 days
        data, out = _dirs(tmp_path / rel.isoformat())
        _store(data, "a~1", 60, 0.6, 0.6)
        _chk_cc(data, "a~1", 500, steps=((rel, 500),))                             # Home 60 → 50 % from the release on
        _recent_versions(data, "a~1", {(date(2026, 9, 3) + timedelta(days=k)).isoformat():
                                       ({"1.0": 1000} if date(2026, 9, 3) + timedelta(days=k) < rel else {"1.0": 500, "1.1": 500})
                                       for k in range(40)})
        assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
        chk = _read(os.path.join(out, fb.FILE))["summary"][0]["chk"]
        assert [(u["v"], u["d"], u["res"]) for u in chk["upd"]] == [("1.1", rel.isoformat(), "fell")]
        assert ", update worse %d," % worse in fb.pop_line()


def test_the_release_baseline_is_read_from_the_apps_first_day_not_the_35_day_window(tmp_path):
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.6, 0.6)
    _chk_cc(data, "a~1", 600)
    old = {(date(2026, 8, 20) + timedelta(days=k)).isoformat(): ({"1.0": 1000} if k < 12 else {"1.0": 500, "1.1": 500})
           for k in range(54)}                                                       # 1.1 reaches half on 1 Sep, before 8 Sep
    _recent_versions(data, "a~1", old)
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    chk = _read(os.path.join(out, fb.FILE))["summary"][0]["chk"]
    assert [(u["v"], u["d"]) for u in chk["upd"]] == [("1.1", "2026-09-01")]       # a baseline from 8 Sep would hold 1.1 already
    fb.pop_line()


def test_the_events_and_requests_are_read_from_46_days_back_the_versions_from_the_first_day(tmp_path, monkeypatch):
    seen = {}
    for name in ("read_versions", "read_events", "read_requests"):
        real = getattr(fck, name)
        monkeypatch.setattr(fck, name, lambda f, since, _n=name, _r=real: (seen.setdefault(_n, since), _r(f, since))[1])
    data, out = _dirs(tmp_path)
    _store(data, "a~1", 60, 0.6, 0.6)
    _chk_cc(data, "a~1", 600)
    assert fb.run({}, data, out, {}, now=NOW) == ["/firstopen*"]
    assert seen == {"read_versions": "2026-08-15", "read_events": "2026-08-28", "read_requests": "2026-08-28"}     # 13 Oct − 46
    fb.pop_line()


def test_the_main_read_splash_changes_the_worst_step_in_the_checks(tmp_path):
    data = str(tmp_path / "data")
    os.makedirs(os.path.join(data, gf.DIR)); os.makedirs(os.path.join(data, fc.DIR))
    _store(data, "a~1", 60, 0.6, 0.6)                                                 # language 500 of 1000 Splash a day
    _chk_cc(data, "a~1", 550)
    key = gu.file_key("a~1")
    worst = {}
    for name, sp in (("rows", None), ("exact", {(date(2026, 9, 28) + timedelta(days=k)).isoformat(): 2000 for k in range(7)})):
        counts = {}
        dd = fb.build_data({}, data, NOW, counts)
        assert dd is not None
        if sp:
            counts["_sp"] = {key: sp}                                                 # the week's Splash 2× → language 50 → 25 %
        fb.attach_checks(dd, data, counts, NOW)
        w = next(x for x in dd["summary"] if x["key"] == key)["chk"]["w"]
        worst[name] = (w["res"], w["st"], w["std"])
    assert worst == {"rows": ("gira", "home", 5.0), "exact": ("gira", "language", 25.0)}
