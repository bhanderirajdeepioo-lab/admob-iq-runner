"""First open Home past the steps: tests added after a mutation run over the change (each pins a branch the other
suites left open — a flipped operator / dropped guard there survived). Synthetic data only (public repo)."""
import gzip
import json
import os
from datetime import date, timedelta

import pytest  # noqa: F401

import tests.test_ga4_firstopen_cc as T
import tests.test_ga4_firstopen_ver as V
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc
from admob_iq.fetch import ga4_firstopen_ver as gfv
from tests.test_ga4_firstopen_home import ALT_N, NOW, STEPS, TODAY, AltGA, old_store

AFTER = ["LanguageActivity", "PermissionActivity"]


# ── home_rows ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_home_rows_with_only_the_first_home_row_is_still_the_alternating_shape():
    """GA4 leaves out a step's row when nobody reached it: a day with no step opened has first_open / splash / home1
    only — its Home is home1, not 0 (the 3-step reading)."""
    t = {"first_open": {"X": 10}, "splash": {"X": 9}, "home1": {"X": 8}}
    assert gf.home_rows(t) == {"X": [10, 9, 8, 8]}


def test_home_rows_names_a_value_whatever_row_it_is_in():
    gf.clamps(reset=True)
    alt = gf.home_rows({"first_open": {"A": 5}, "splash": {"A": 4}, "home1": {"A": 3}, "home4": {"B": 2}})
    assert set(alt) == {"A", "B"} and alt["A"] == [5, 4, 3, 3] and alt["B"][:2] == [0, 0]
    assert gf.home_rows({"first_open": {"A": 5}, "step": {"B": 2}}) == {"A": [5, 0, 0, 0], "B": [0, 0, 2, 2]}
    gf.clamps(reset=True)


# ── read_chunk ──────────────────────────────────────────────────────────────────────────────────────────────────────
class NoAnyGA(AltGA):
    """AltGA whose any-time Home funnel (home_any) answers nothing."""

    def funnel(self, body):
        j = super().funnel(body)
        if "withinDurationFromPriorStep" not in body["funnel"]["steps"][1]:
            return {"funnelTable": {"rows": []}}
        return j


def test_an_empty_home_any_answer_does_not_stop_the_step_funnels():
    """Only an empty HOME funnel means "no day at all": the later funnels (language, …) are then not asked. An empty
    home_any answer is just that funnel's own."""
    ga = NoAnyGA()
    days = gf.read_chunk(ga, STEPS, date(2026, 11, 10), date(2026, 11, 11), after=AFTER)
    rec = days["2026-11-10"]
    assert rec["home"] == 73 and rec["language"] == 61 and rec["permission"] == 61 and "home_any" not in rec


class JunkDateGA(AltGA):
    """Answers a Home funnel whose date breakdown also names an 8-character value that is not a date."""

    def funnel(self, body):
        j = super().funnel(body)
        rows = j["funnelTable"]["rows"]
        for r in list(rows):
            rows.append({"dimensionValues": [r["dimensionValues"][0], {"value": "abcdefgh"}], "metricValues": r["metricValues"]})
        return j


def test_a_breakdown_value_that_is_not_a_date_is_never_a_day():
    days = gf.read_chunk(JunkDateGA(), {"splash": "SplashActivity", "home": "MainActivity"}, date(2026, 11, 10),
                         date(2026, 11, 10), funnels=("home",))
    assert list(days) == ["2026-11-10"]


class SampledGA(AltGA):
    """AltGA that says every funnel answer was read with a share of the events."""

    def __init__(self, share, **k):
        super().__init__(**k)
        self.share = share

    def funnel(self, body):
        j = super().funnel(body)
        j["funnelTable"]["metadata"] = {"samplingMetadatas": [{"samplesReadCount": str(int(self.share * 100)),
                                                               "samplingSpaceSize": "100"}]}
        return j


# ── _migrate ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_store_with_step_screens_but_no_day_yet_starts_no_rehome():
    store = {"v": gf.STORE_V, "steps": dict(STEPS)}                     # picked its steps, read no day
    gf._migrate(store, TODAY)
    assert store["hv"] == gf.HOME_V and "rehome" not in store and "after" not in store


def test_migrating_an_app_without_step_screens_adds_nothing_to_its_store_and_skips_days_that_are_not_records():
    store = old_store(steps={"splash": "SplashActivity", "home": "MainActivity"})
    store["days"]["2026-10-01"] = None
    gf._migrate(store, TODAY)
    assert "after" not in store and "rehome" not in store and store["days"]["2026-10-01"] is None
    assert all(r["hv"] == gf.HOME_V for k, r in store["days"].items() if r is not None)


# ── _rehome ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_rehome_of_an_app_without_step_screens_or_days_ends_at_once_without_a_call():
    for after, days in (([], {"2026-10-01": {"first_open": 1, "splash": 1, "home": 1}}), (AFTER, {})):
        store = {"v": 1, "steps": dict(STEPS), "days": days, "rehome": {"next": "2026-10-01"}}
        ga = AltGA()
        assert gf._rehome(ga, store, store["steps"], after, TODAY) is False
        assert "rehome" not in store and not ga.calls


def test_the_rehome_reads_the_stores_first_day_itself():
    d0 = "2026-10-01"
    store = old_store(first=d0, last=d0)
    store["rehome"] = {"next": d0}
    ga = AltGA()
    assert gf._rehome(ga, store, store["steps"], AFTER, TODAY) is True
    assert store["days"][d0]["hv"] == gf.HOME_V and store["days"][d0]["home"] == 73 and "rehome" not in store


def test_the_rehome_keeps_the_lowest_sampling_of_the_two_reads():
    d0 = "2026-10-01"
    for old, new, want in ((0.5, 0.9, 0.5), (0.9, 0.5, 0.5)):
        store = old_store(first=d0, last=d0)
        store["days"][d0]["sample"] = old
        store["rehome"] = {"next": d0}
        gf._rehome(SampledGA(new), store, store["steps"], AFTER, TODAY)
        assert store["days"][d0]["sample"] == want and store["days"][d0]["hv"] == gf.HOME_V


# ── _day_screens ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_day_screens_follow_the_last_read_of_the_day_to_the_day():
    d = date(2026, 10, 1)
    last = (d + timedelta(days=gf.RECENT_DAYS - 1)).isoformat()         # the last day the day is read again
    frm = {"splash": "OldSplash", "home": "OldHome"}
    cur = (STEPS["splash"], STEPS["home"])
    on = {"steps": dict(STEPS), "steps_changed": [{"at": last, "from": frm}]}
    after = {"steps": dict(STEPS), "steps_changed": [{"at": (d + timedelta(days=gf.RECENT_DAYS)).isoformat(), "from": frm}]}
    assert gf._day_screens(on, d.isoformat()) == cur                    # changed on its last read day: read with the new ones
    assert gf._day_screens(after, d.isoformat()) == ("OldSplash", "OldHome")      # changed after its last read: the old ones
    assert gf._day_screens({"steps": dict(STEPS)}, d.isoformat()) == cur


# ── refresh_all ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_refresh_all_counts_only_the_clamps_of_its_own_run(monkeypatch, tmp_path):
    data = str(tmp_path)
    aid = "ca-app-pub-0000000000000001~1"
    route = {"property_id": "111", "stream_id": "222", "owner": "o"}
    monkeypatch.setattr(gf.gu, "load_state", lambda d: {"routes": {"by_package": {"com.example.alpha": route}}, "tz": {"111": "UTC"}, "fetch": {}})
    monkeypatch.setattr(gf.gaud, "_uni_meta", lambda ust, d, a, r: {"history_start": "2026-09-20"})
    monkeypatch.setattr(gf.ga4, "access_token", lambda c, s, r: "tok")
    path = gf.store_path(data, aid)
    os.makedirs(os.path.dirname(path))
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(old_store(first="2026-11-10"), f)
    monkeypatch.setattr(gf, "App", lambda token, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS: AltGA(prop=prop))
    assert ALT_N["step1"] < ALT_N["home1"]                              # (this run clamps nothing)
    gf.final_home({"home1": 1, "step1": 9})                             # a clamp made before the run, by anything else
    cfg = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}
    out = gf.refresh_all(cfg, data, [{"app_id": aid, "package": "com.example.alpha"}], NOW)
    assert out["counts"]["clamped"] == 0 and "clamped" not in gf.log_line(out)
    assert gf.clamps() == 0


# ── the country store ───────────────────────────────────────────────────────────────────────────────────────────────
def test_three_is_zero_for_a_country_the_answer_does_not_name():
    assert fc._three({"first_open": {"A": 5}, "splash": {"A": 4}, "step": {"A": 3}}, "ZZ") == [0, 0, 0]
    alt = {"first_open": {"A": 5}, "splash": {"A": 4}, "home1": {"A": 3}}
    assert fc._three(alt, "ZZ") == [0, 0, 0] and fc._three(alt, "A") == [5, 4, 3]


def test_an_old_method_record_with_no_first_opens_is_no_funnel_to_read_again():
    k = (T.TODAY - timedelta(days=4)).isoformat()
    zero = dict(T._old_rec(), t=[0, 0, 0], c={})
    assert fc.reread_due({"days": {k: zero}}, T.STEPS, T.TODAY, T.NOW, T.AFTER) == []
    assert fc.old_left({"days": {k: zero}}, T.AFTER) == 0


def test_a_re_read_that_cannot_be_answered_keeps_the_stored_day_exactly_with_its_own_final_flag():
    d = T.TODAY - timedelta(days=5)
    rec, _, _ = T._redo(T.AltGa(empty=[d]), T._old_rec(fin=False), d)
    assert rec == dict(T._old_rec(fin=False), rs=1, rsat="2026-10-20T06:00:00Z") and rec["fin"] is False


def test_the_re_read_cap_counts_tokens_spent_by_the_re_reads_only_and_stops_at_the_cap_itself(monkeypatch):
    monkeypatch.setattr(fc, "RE_TOKENS", 354)                           # 3 days of 2 calls × 59
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": T._old_days()}
    ga, tally = T.AltGa(), {}
    fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, T.TODAY - timedelta(days=12), tally=tally, after=T.AFTER)
    assert tally["rehome"] == 3                                         # 354 ≥ 354: stop (not one day more)
    monkeypatch.setattr(fc, "RE_TOKENS", 300)
    store = {"days": T._old_days()}                                     # the normal reads (354 tokens) come first
    ga, tally = T.AltGa(), {}
    fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, T.TODAY - timedelta(days=12), tally=tally, after=T.AFTER)
    assert tally["rehome"] == 3 and ga.tok == 354 + 6 * 59              # the cap is the re-reads' own, not the whole run's


def _ten_old_days_but(*holes):
    k = lambda i: (T.TODAY - timedelta(days=i)).isoformat()
    return {k(i): T._old_rec() for i in range(3, 13) if i not in holes}


def test_the_re_reads_ask_the_countries_once_for_the_days_not_asked_yet():
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": _ten_old_days_but()}
    ga = T.AltGa()
    fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, T.TODAY - timedelta(days=12), tally={}, after=T.AFTER)
    span = lambda b: (b[0]["dateRanges"][0]["startDate"], b[0]["dateRanges"][0]["endDate"])
    assert [span(r) for r in ga.reports] == [((T.TODAY - timedelta(days=12)).isoformat(), (T.TODAY - timedelta(days=3)).isoformat())]
    # two days the normal read takes (a hole each end): the re-read days between them are already known; only the newer is asked
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": _ten_old_days_but(4, 12)}
    ga = T.AltGa()
    fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, T.TODAY - timedelta(days=12), tally={}, after=T.AFTER)
    day = lambda i: (T.TODAY - timedelta(days=i)).isoformat()
    assert [span(r) for r in ga.reports] == [(day(12), day(4)), (day(3), day(3))]


def test_a_day_the_normal_read_takes_is_not_read_again_as_an_old_method_day():
    k = (T.TODAY - timedelta(days=3)).isoformat()
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": {k: T._old_rec(fin=False)}}      # due "again" AND on the old method
    ga, tally = T.AltGa(), {}
    fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, T.TODAY - timedelta(days=3), tally=tally, after=T.AFTER)
    assert ga.calls == 2 and "rehome" not in tally and store["days"][k]["hv"] == gf.HOME_V


def test_a_run_whose_only_work_was_the_normal_reads_is_fetched_even_when_the_re_reads_stop():
    store = {"days": T._old_days()}
    ga = T.AltGa()
    ga.prop = {"quota": {"tokensPerHour": {"consumed": 30000, "remaining": 10000}}}      # the re-read floor: none read
    tally = {}
    assert fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, T.TODAY - timedelta(days=12), tally=tally, after=T.AFTER) == "fetched"
    assert "rehome" not in tally


def test_a_short_day_read_again_keeps_the_alternating_funnel_of_an_app_with_step_screens():
    d = T.TODAY - timedelta(days=5)
    short = {"c": {"C00": [40, 36, 32]}, "t": [40, 36, 32], "fin": True, "hv": gf.HOME_V, "sg": fc.sig(T.STEPS, T.AFTER),
             "at": "2026-10-10T00:01:00Z"}
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": {d.isoformat(): short}}
    ga, tally = T.AltGa(), {}
    fc.step_app(ga, store, T.STEPS, T.TODAY, T.NOW, d, ref={d.isoformat(): 300}, tally=tally, after=T.AFTER)
    rec = store["days"][d.isoformat()]
    assert tally["reread"] == 1 and rec["t"] == [150, 135, sum(T.ALT_HOME.values())] and rec["sg"] == fc.sig(T.STEPS, T.AFTER)


def _cap_case(cap, days_ccs, tolerate=None):
    """step_reread over days (newest first) whose countries are given, with the run's call cap: → (store, tally)."""
    data = {"C%02d" % i: (100, 90, 85, 10, 6, 2, 1, 0, 0) for i in range(16)}
    ga = T.AltGa(data=data)
    ga.max_calls = cap
    days = [T.TODAY - timedelta(days=3 + i) for i in range(len(days_ccs))]
    store = {"days": {d.isoformat(): T._old_rec() for d in days}}
    cc = {d.isoformat(): ccs for d, ccs in zip(days, days_ccs)}
    tally = {}
    fc.step_reread(ga, store, T.STEPS, days, cc, set(days), T.TODAY, "2026-10-20T06:00:00Z", T.AFTER, None, tally)
    return store, tally, days


def test_the_re_reads_stop_at_the_run_call_cap_and_never_skip_to_a_cheaper_day():
    big = {"C%02d" % i: 10 for i in range(16)}                          # 16 countries: 2 groups, 3 calls
    small = {"C00": 10}                                                 # 2 calls
    store, tally, days = _cap_case(2, [big, small])
    assert "rehome" not in tally and not any(v.get("hv") for v in store["days"].values())     # no room for the first: stop
    store, tally, days = _cap_case(3, [big, small])
    assert tally["rehome"] == 1 and store["days"][days[0].isoformat()]["hv"] == gf.HOME_V     # exactly fits
    assert "hv" not in store["days"][days[1].isoformat()]               # (the second would be 3 + 2 > 3)


def test_a_stop_in_a_re_read_ends_the_re_reads_of_the_run():
    class OnceStop(T.AltGa):
        def funnel(self, body):
            if not getattr(self, "done", False):
                self.done = True
                raise gf.Stop("calls")
            return super().funnel(body)
    days = [T.TODAY - timedelta(days=3 + i) for i in range(3)]
    store = {"days": {d.isoformat(): T._old_rec() for d in days}}
    tally = {}
    did = fc.step_reread(OnceStop(), store, T.STEPS, days, {d.isoformat(): {"C00": 100} for d in days}, set(days), T.TODAY,
                         "2026-10-20T06:00:00Z", T.AFTER, None, tally)
    assert did is False and tally == {} and not any(v.get("hv") or v.get("rs") for v in store["days"].values())


def _cc_refresh_env(monkeypatch, tmp_path, step):
    """refresh_all of the country store over one app with a First open store (steps: language), its step_app = `step`."""
    from admob_iq.db import write_json_gz_stable
    from admob_iq.fetch import ga4_uninstall as gu
    monkeypatch.setattr(fc, "step_app", step)
    monkeypatch.setattr(gf, "App", lambda tok, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS:
                        type("A", (), {"calls": 0, "tok": 0, "property_id": pid})())
    monkeypatch.setattr(fc.ga4, "access_token", lambda *a: "tok")
    monkeypatch.setattr(fc.ga4_probe, "owner_tokens", lambda env: ([("o", "rt")], None))
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": {"pkg.a": {
        "property_id": "P1", "stream_id": "s", "owner": "o"}}}, "tz": {}})
    data, aid = str(tmp_path), "ca-app-pub-0~a"
    os.makedirs(os.path.join(data, fc.DIR))
    main = {"v": gf.STORE_V, "app_id": aid, "steps": dict(T.STEPS, language="LangScreen"), "time_zone": "UTC",
            "days": {"2026-10-01": {"first_open": 9}}}
    write_json_gz_stable(gf.store_path(data, aid), main)
    return {"client_id": "c", "client_secret": "s", "refresh_tokens": "x"}, [{"app_id": aid, "package": "pkg.a"}], data, aid


def test_refresh_all_counts_and_saves_a_run_whose_only_work_was_a_re_read_without_a_call(tmp_path, monkeypatch):
    def step(ga, store, steps, today, now, first=None, tally=None, **k):
        tally["rehome"] = 2                                              # (GA4 named no country: nothing asked, the try is kept)
        store["days"] = {"2026-10-01": T._old_rec(rs=1)}
        return "fetched"
    cfg, apps, data, aid = _cc_refresh_env(monkeypatch, tmp_path, step)
    out = fc.refresh_all(cfg, data, apps, now=T.NOW, workers=1)
    assert out["counts"]["rehome"] == 2 and out["counts"]["old"] == 1       # the day is still on the old method
    assert fc.load_store(fc.store_path(data, aid))["days"]["2026-10-01"]["rs"] == 1    # saved, though no call was made


def test_refresh_all_counts_the_old_method_days_of_an_app_it_did_not_read_this_run(tmp_path, monkeypatch):
    from admob_iq.db import write_json_gz_stable
    cfg, apps, data, aid = _cc_refresh_env(monkeypatch, tmp_path, lambda *a, **k: "fresh")
    write_json_gz_stable(fc.store_path(data, aid), {"v": 1, "days": {"2026-10-01": T._old_rec(), "2026-10-02": T._old_rec(),
                                                                      "2026-10-03": dict(T._old_rec(), hv=gf.HOME_V)}})
    out = fc.refresh_all(cfg, data, apps, now=T.NOW, workers=1, budget=0)     # no time: the app is deferred, not read
    assert out["apps"][aid] == "deferred" and out["counts"]["old"] == 2


# ── the version store ───────────────────────────────────────────────────────────────────────────────────────────────
def test_ver_an_old_method_record_with_no_first_opens_is_no_funnel_to_read_again():
    L = gfv.FINAL_LAG
    store = {"v": 1, "days": {V.iso(L): V.rec_of({}, hv=None)}}
    assert gfv.reread_due(store, V.STEPS, V.dt(L), V.TODAY, V.NOW, V.AFTER) == [] and gfv.old_left(store, V.AFTER) == 0


def test_ver_a_day_the_normal_read_takes_is_not_read_again_as_an_old_method_day():
    L = gfv.FINAL_LAG
    tally = {}
    res, ga, store = V.run(V.World(), store=V.fs(put={L: V.rec_of(V.VERS, fin=False, hv=None)}), cc=V.mkcc(10, sg=V.SG_NEW, hv=2),
                           after=V.AFTER, tally=tally)
    assert V._alt_dates(ga) == [V.iso(L)] and "rehome" not in tally and store["days"][V.iso(L)]["hv"] == 2


def test_ver_a_re_read_answered_empty_keeps_a_day_too_small_to_collapse():
    L = gfv.FINAL_LAG
    small = V.rec_of({"1.0": (5, 4, 3)}, hv=None)
    tally = {}
    w = V.World()
    w.empty.add(V.dt(L))
    res, ga, store = V.run(w, store=V.fs(put={L: small}), cc=V.mkcc(10, sg=V.SG_NEW, hv=2, t=(10, 8, 5)), after=V.AFTER, tally=tally)
    assert store["days"][V.iso(L)] == dict(small, rs=1, rsat=V.NOW_ISO) and tally["rehome"] == 1


def test_ver_a_collapsed_re_read_is_kept_even_when_it_is_not_short_against_the_country_store():
    L = gfv.FINAL_LAG
    old = V.rec_of(V.VERS, hv=None)                                     # 172 first opens
    w = V.World()
    w.by_day[V.dt(L)] = {"1.0": (30, 25, 10)}                           # under half of the old day, yet 30 of the 40 counted
    res, ga, store = V.run(w, store=V.fs(put={L: old}), cc=V.mkcc(10, sg=V.SG_NEW, hv=2, t=(40, 30, 15)), after=V.AFTER)
    assert store["days"][V.iso(L)] == dict(old, rs=1, rsat=V.NOW_ISO)


def test_ver_a_short_re_read_replaces_an_old_day_that_was_short_already():
    L = gfv.FINAL_LAG
    old = V.rec_of({"1.0": (30, 25, 10)}, hv=None, rr=gfv.RR_MAX)      # short against the 300 first opens a day, its short tries used up
    w = V.World()
    w.by_day[V.dt(L)] = {"1.0": (60, 50, 20)}                           # still short, but no fall from the old one
    res, ga, store = V.run(w, store=V.fs(put={L: old}), cc=V.mkcc(10, sg=V.SG_NEW, hv=2), after=V.AFTER)
    assert store["days"][V.iso(L)]["hv"] == 2 and store["days"][V.iso(L)]["h"] == {"1.0": [60, 50, 20]}


def test_ver_a_re_read_whose_countries_do_not_fit_is_counted_as_a_day_without_them():
    L = gfv.FINAL_LAG
    tally = {}
    put = {**V.old_days(L), 1: V.rec_of(V.VERS, fin=False, at=V.hrs(1))}      # (yesterday was read an hour ago: nothing normal is due)
    put.update({n: V.rec_of(V.VERS) for n in range(11, 41)})                  # (the days the country store knows: no backfill)
    res, ga, store = V.run(V.World(step=421), store=V.fs(put=put), cc=V.mkcc(40, sg=V.SG_NEW, hv=2), pr=V.prop(tpc=421),
                           after=V.AFTER, tally=tally)
    assert store["days"][V.iso(L)]["c"] is None and tally["no_c"] == 1 and tally["rehome"] == 1


def test_ver_refresh_all_counts_the_old_days_of_an_app_it_read_but_could_not_re_read(tmp_path, monkeypatch):
    L = gfv.FINAL_LAG
    apps = V._data_dir(tmp_path, monkeypatch, V.World(step=3, empty={V.dt(L)}))
    aid = apps[0]["app_id"]
    gfv.write_json_gz_stable(gfv.store_path(str(tmp_path), aid), dict(V.fs(put=V.old_days(L)), app_id=aid))
    out = gfv.refresh_all(V.CFG, str(tmp_path), apps, now=V.NOW, workers=1)
    assert out["counts"]["rehome"] == 1 and out["counts"]["old"] == 1


def test_a_re_read_that_is_gone_keeps_a_day_too_small_to_collapse():
    d = T.TODAY - timedelta(days=fc.AT_RISK_DAYS + 10)
    small = dict(T._old_rec(), t=[15, 12, 8], c={"C00": [15, 12, 8]})                  # under REF_MIN first opens: no collapse to see
    store, tally = {"days": {d.isoformat(): dict(small)}}, {}
    fc.step_reread(T.AltGa(empty=[d]), store, T.STEPS, [d], {d.isoformat(): {"C00": 15}}, {d}, T.TODAY, "2026-10-20T06:00:00Z",
                   T.AFTER, None, tally)
    assert store["days"][d.isoformat()] == dict(small, rs=1, rsat="2026-10-20T06:00:00Z") and tally == {"rehome": 1}
