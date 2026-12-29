"""⚖️ The first-session eCPM of Google Ads users by country (admob_iq.fetch.ga4_nvr_paid), offline against a synthetic
GA4 (tests/test_ga4_paid.Server: made-up rows of five first-user channels, two of them paid; no network): MOD is a
second instance of fetch.ga4_nvr reading the country read ("c") and the WHOLE app-level read ("a": no country) — two
calls a range: the window, then the history newest first —, every request held to Google Ads users (the paid in-list
last in its filter, after the ad_impression event filter; every request GA4 itself got, whichever client sent it), each
day's record {"c", "a"} with the paid users' revenue and impressions, an older store's days given "a" read alone (the
fill), the lone read again and the backfill merge working with both parts (whole > thresholded > sampled; a country
copy off its whole read gives way to one closer to it), its own store data/ga4_nvr_paid/ and a counts-only line
("ga4 nvr paid: apps …"); a property
under Screens' quota floors deferred; an app GA4 refuses run after run "stuck" on its third failed run; the base
ga4_nvr still makes its three reads, unfiltered, on the same GA4 (its own tests run unchanged). The build's wiring:
tests/test_uninstall_build.py. SYNTHETIC values only."""
import importlib
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_nvr as gv
from admob_iq.fetch import ga4_nvr_paid as gnp
from admob_iq.fetch import ga4_paid as gp
from admob_iq.fetch import ga4_uninstall as gu
from tests.test_ga4_paid import BETWEEN, SID, Server, held, recording, refuse, serve, unheld

NOW = datetime(2026, 11, 2, 6, 0, tzinfo=timezone.utc)
TODAY = date(2026, 11, 2)
HS = TODAY - timedelta(days=100)                    # the made-up apps' GA4 history start
NV = {"new": 2, "returning": 5, "(not set)": 1}     # weights (made up)
CC = {"XA": 3, "XB": 2, "(not set)": 1}
CH = {"Cross-network": 3, "Paid Search": 1, "Organic Search": 2, "Direct": 1, "Unassigned": 1}
UNITS = (("Banner", "unit_b"), ("Interstitial", "unit_i"))
REV = 100_000                                       # revenue micros a weight (made up: the paid "n" whole read ~$10 a
#                                                     day, over copy_gap's $1 floor)
APPS = [{"app_id": "x~1", "package": "com.example.alpha"}, {"app_id": "x~2", "package": "com.example.beta"},
        {"app_id": "x~3", "package": "com.example.none"}]
C_DIMS = ["date", "newVsReturning", "countryId"]


def _days(a, b):
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


def rows():
    """Activity day × newVsReturning × country × first-user channel × ad unit: an ad_impression row (revenue in micros,
    events) and a screen_view row (sessions, users)."""
    out = []
    for D in _days(HS, TODAY):
        for nv, wn in NV.items():
            for cc, wc in CC.items():
                for ch, wh in CH.items():
                    for fm, unit in UNITS:
                        base = {"date": D.strftime("%Y%m%d"), "newVsReturning": nv, "countryId": cc, "adFormat": fm,
                                "adUnitName": unit, "firstUserDefaultChannelGroup": ch, "platform": "Android",
                                "streamId": SID}
                        out.append(dict(base, eventName="ad_impression", totalAdRevenue=wn * wc * wh * REV,
                                        eventCount=wn * wc * wh))
                        out.append(dict(base, eventName="screen_view", sessions=wn * wh, activeUsers=wn))
    return out


def want_c(paid=True):
    """A day's "c" rows: [nvr, cc, revenue USD, ad_impression events] of Google Ads users (paid), else of everyone."""
    w = sum(v for c, v in CH.items() if c in gp.PAID or not paid) * len(UNITS)
    return sorted([{"new": "n", "returning": "r"}.get(nv, "x"), "--" if cc == "(not set)" else cc,
                   gv._r4(wn * wc * w * REV / 1e6), wn * wc * w] for nv, wn in NV.items() for cc, wc in CC.items())


def want_a(paid=True):
    """A day's "a" rows: [nvr, revenue USD, ad_impression events] of Google Ads users, no country (the whole read)."""
    w = sum(v for c, v in CH.items() if c in gp.PAID or not paid) * len(UNITS)
    t = sum(CC.values())
    return sorted([{"new": "n", "returning": "r"}.get(nv, "x"), gv._r4(wn * t * w * REV / 1e6), wn * t * w]
                  for nv, wn in NV.items())


def _client(monkeypatch, base, sent, max_calls=99):
    """A recording client of class `base` on a new synthetic GA4 → (client, the Server: what GA4 itself got)."""
    srv = Server(rows())
    serve(monkeypatch, srv)
    return recording(base, sent)("tok", "111", SID, {"quota": None, "stop": None}, max_calls=max_calls), srv


CFG = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}


def _routes(monkeypatch):
    """Two made-up properties (one app each; com.example.none has no GA4), their history from HS."""
    route = {"property_id": "111", "stream_id": SID, "owner": "o"}
    monkeypatch.setattr(gv.gu, "load_state", lambda d: {"routes": {"by_package": {
        "com.example.alpha": route, "com.example.beta": dict(route, property_id="112")}},
        "tz": {"111": "Asia/Kolkata", "112": "UTC"}, "fetch": {}})
    monkeypatch.setattr(gv.gaud, "_uni_meta", lambda ust, d, aid, r: {"history_start": HS.isoformat()})


def _ranges(sent):
    return [(b["dateRanges"][0]["startDate"], b["dateRanges"][0]["endDate"]) for b in sent]


# ── the instance ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_instance_its_knob_and_the_base_untouched(monkeypatch):
    monkeypatch.delenv("GA4_NVRP_MAX_CALLS", raising=False)
    m = importlib.reload(gnp).MOD
    assert m is not gv and m.__name__ == "admob_iq.fetch._ga4_nvr_paid_impl" and m.step_app is not gv.step_app
    assert (m.DIR, m.NAME, m.APP, m.PARTS, m.MAX_CALLS) == ("ga4_nvr_paid", "ga4 nvr paid", gp.App, ("c", "a"),
                                                            gv.MAX_CALLS)
    assert gnp.BUDGET_SEC == 120 and m.READS == gv.READS and m.STORE_V == gv.STORE_V
    assert (gv.DIR, gv.NAME, gv.APP, gv.PARTS) == ("ga4_nvr", "ga4 nvr", None, ("u", "c", "s"))   # the base: its own
    try:
        monkeypatch.setenv("GA4_NVRP_MAX_CALLS", "4")
        assert importlib.reload(gnp).MOD.MAX_CALLS == 4 and gv.MAX_CALLS != 4
        monkeypatch.setenv("GA4_NVRP_MAX_CALLS", "")                    # empty: the default
        assert importlib.reload(gnp).MOD.MAX_CALLS == gv.MAX_CALLS
    finally:
        monkeypatch.delenv("GA4_NVRP_MAX_CALLS", raising=False)
        importlib.reload(gnp)
    assert gnp.log_line({"counts": {"selected": 3, "with_ga4": 2, "fetched": 1, "calls": 4}}) == (
        "ga4 nvr paid: apps 3, with GA4 2, fetched 1, fresh 0, failed 0, deferred 0, waiting 0, calls 4, tokens 0")
    assert gnp.log_line({"counts": {}, "error": "KeyError"}).endswith(", tokens 0, error KeyError")


# ── the reads ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_country_and_whole_reads_two_calls_a_range_every_read_held_to_google_ads_users(monkeypatch):
    sent = []
    (ga, srv), store = _client(monkeypatch, gp.App, sent), {"v": gnp.MOD.STORE_V}
    assert gnp.MOD.step_app(ga, store, TODAY, HS, NOW) == "fetched"
    recent = TODAY - timedelta(days=gv.RECENT_DAYS - 1)
    edge = recent - timedelta(days=1)
    rng = [(recent.isoformat(), TODAY.isoformat()),                                     # the window, then the
           ((edge - timedelta(days=gv.CHUNK_DAYS - 1)).isoformat(), edge.isoformat()),  # history newest first
           (HS.isoformat(), (edge - timedelta(days=gv.CHUNK_DAYS)).isoformat())]
    assert _ranges(sent) == [x for r in rng for x in (r, r)]            # each range: "c", then "a"
    assert ga.calls == len(sent) == 6 and all(held(b) for b in sent)
    assert srv.bodies == sent                                           # every request GA4 itself got
    for i, b in enumerate(sent):
        assert [d["name"] for d in b["dimensions"]] == (C_DIMS if i % 2 == 0 else C_DIMS[:2])
        assert [m["name"] for m in b["metrics"]] == list(gv.EV)
        ex = b["dimensionFilter"]["andGroup"]["expressions"]
        assert ex[2] == ga4._exact("eventName", "ad_impression") and len(ex) == 4     # the event filter, then paid
    days = store["days"]
    assert sorted(days) == [D.isoformat() for D in _days(HS, TODAY)] and all(set(v) == {"c", "a"} for v in days.values())
    assert all(v["c"] == want_c() and v["a"] == want_a() for v in days.values())   # the paid users' revenue and events
    assert want_c() != want_c(paid=False) and want_a() != want_a(paid=False)
    assert all(gv.copy_gap(v) < 1e-9 for v in days.values())           # (the country copy sums to the whole read)
    assert store["mark"] == {} and all(store["mp"][d] == {} for d in days) and store["rr"] == {}
    assert "rt" not in store                                            # (no ad-unit read here: no tie to check)
    assert store["backfill"] == {"oldest": HS.isoformat(), "done": True}
    ga2, srv = _client(monkeypatch, gp.App, sent)
    n = len(sent)
    assert gnp.MOD.step_app(ga2, store, TODAY, HS, NOW + timedelta(minutes=30)) == "fresh" and ga2.calls == 0
    assert gnp.MOD.step_app(ga2, store, TODAY, HS, NOW + timedelta(hours=1)) == "fetched" and ga2.calls == 2
    assert len(sent) == n + 2 and held(sent[-1])                        # the window again: two reads, where ga4_nvr
    assert srv.bodies == sent[n:]                                       # makes three


def test_the_base_still_makes_its_three_reads_unfiltered_on_the_same_ga4(monkeypatch):
    sent = []
    (ga, srv), store = _client(monkeypatch, gf.App, sent), {"v": gv.STORE_V}
    assert gv.step_app(ga, store, TODAY, HS, NOW) == "fetched"
    assert ga.calls == len(sent) == 3 * 3 and all(unheld(b) for b in sent) and srv.bodies == sent
    assert [[d["name"] for d in b["dimensions"]] for b in sent[:3]] == [
        ["date", "newVsReturning", "adFormat", "adUnitName"], C_DIMS, ["date", "newVsReturning"]]
    assert all(set(v) == {"u", "c", "s"} and v["c"] == want_c(paid=False) for v in store["days"].values())


def test_refresh_all_its_own_store_and_a_counts_only_line(monkeypatch, tmp_path):
    data = str(tmp_path)
    _routes(monkeypatch)
    srv = Server(rows())
    serve(monkeypatch, srv)
    sent = []
    monkeypatch.setattr(gnp.MOD, "APP", recording(gp.App, sent))
    out = gnp.refresh_all(CFG, data, APPS, NOW)                         # (no clock given: the monotonic one)
    assert out["apps"] == {"x~1": "fetched", "x~2": "fetched"} and "error" not in out
    assert out["counts"]["calls"] == len(sent) == 2 * 3 * 2 and all(held(b) for b in sent)
    assert srv.bodies == sent and out["counts"]["stuck"] == 0          # every request GA4 itself got
    assert sorted(os.listdir(data)) == ["ga4_nvr_paid"]                 # its own store only (never ga4_nvr's)
    root = os.path.join(data, "ga4_nvr_paid")
    assert sorted(os.listdir(root)) == sorted([gu.file_key("x~1") + ".json.gz", gu.file_key("x~2") + ".json.gz",
                                               "state.json"])
    st = gnp.MOD.load_store(gnp.MOD.store_path(data, "x~1"))           # (ga4_nvr's own readers, on the paid store)
    assert st["v"] == gv.STORE_V and st["time_zone"] == "Asia/Kolkata" and st["stream_id"] == SID
    assert all(set(v) == {"c", "a"} for v in st["days"].values()) and st["backfill"]["done"]
    assert json.load(open(os.path.join(root, "state.json"), encoding="utf-8"))["fetch"]["x~1"]["last_ok"]
    line = gnp.log_line(out)
    assert line == ("ga4 nvr paid: apps 3, with GA4 2, fetched 2, fresh 0, failed 0, deferred 0, waiting 0, calls 12, "
                    "tokens 0")


# ── the quota: Screens' floors; a stuck app ────────────────────────────────────────────────────────────────────────
def test_a_property_under_screens_floors_is_deferred_after_its_first_call(monkeypatch, tmp_path):
    """Every answer's snapshot under Screens' floor of the day but above every live step's: each property's first call
    (no snapshot yet), then its app deferred — never a read past Screens' floors."""
    _routes(monkeypatch)
    srv = Server(rows(), quota=BETWEEN[1])
    serve(monkeypatch, srv)
    out = gnp.refresh_all(CFG, str(tmp_path), APPS, NOW)
    assert out["apps"] == {"x~1": "deferred", "x~2": "deferred"} and out["counts"]["calls"] == len(srv.bodies) == 2
    assert all(held(b) for b in srv.bodies) and out["counts"]["stuck"] == 0


def test_an_app_ga4_refuses_run_after_run_is_stuck_on_its_third_failed_run(monkeypatch, tmp_path):
    """ga4_nvr retries a failed app every RETRY_HOURS and never counts it; the paid wrapper keeps ga4_cecpm's streak
    ("fails" in the paid state): runs 1 and 2 fail (stuck 0), run 3 → both apps stuck; a run inside RETRY_HOURS holds
    them back (failed, not tried: still stuck); GA4 answering again → fetched, the streak over."""
    data = str(tmp_path)
    _routes(monkeypatch)
    serve(monkeypatch, Server(rows()))
    monkeypatch.setattr(ga4, "_call", refuse)
    path = os.path.join(data, "ga4_nvr_paid", "state.json")
    for h, stuck, fails in ((0, 0, 1), (4, 0, 2), (8, 2, 3), (9, 2, 3)):
        out = gnp.refresh_all(CFG, data, APPS, NOW + timedelta(hours=h))
        assert out["apps"] == {"x~1": "failed", "x~2": "failed"} and "error" not in out, h
        assert out["counts"]["stuck"] == stuck and out["counts"]["calls"] == (0 if h == 9 else 2), h
        st = json.load(open(path, encoding="utf-8"))["fetch"]
        assert [st[a]["fails"] for a in ("x~1", "x~2")] == [fails] * 2, h
    assert gnp.log_line(out) == ("ga4 nvr paid: apps 3, with GA4 2, fetched 0, fresh 0, failed 2, deferred 0, "
                                 "waiting 0, calls 0, tokens 0")         # (counts only: the build prints the banner)
    serve(monkeypatch, Server(rows()))
    out = gnp.refresh_all(CFG, data, APPS, NOW + timedelta(hours=12))
    assert out["apps"] == {"x~1": "fetched", "x~2": "fetched"} and out["counts"]["stuck"] == 0
    st = json.load(open(path, encoding="utf-8"))["fetch"]
    assert not any("fails" in st[a] or st[a].get("fail") for a in ("x~1", "x~2"))


def test_the_stuck_rule_leaves_a_run_that_ended_in_an_error_and_never_raises(monkeypatch, tmp_path):
    """streak(): a run whose own status holds an "error" is left as it is (its line is the banner); a state it cannot
    read or write → "error" (never raised)."""
    out = {"counts": {}, "apps": {"x~1": "failed"}, "error": "KeyError"}
    assert gp.streak(gnp.MOD, str(tmp_path), out, NOW) is out and out["counts"] == {} and not os.listdir(tmp_path)
    monkeypatch.setattr(gnp.MOD, "save_state", lambda d, s: 1 / 0)
    out = gp.streak(gnp.MOD, str(tmp_path), {"counts": {}, "apps": {}}, NOW)
    assert out == {"counts": {}, "apps": {}, "error": "ZeroDivisionError"}


# ── the merge, with one part ────────────────────────────────────────────────────────────────────────────────────────
def test_a_day_read_alone_keeps_its_country_read_unless_the_chunks_is_better(monkeypatch):
    """ga4_nvr's rule with the parts "c" and "a": a final day read alone ("rr") keeps each read unless the first
    backfill chunk's is better (whole > thresholded > sampled) — and nothing but "c" and "a" is ever asked or kept."""
    from tests import test_ga4_nvr as tn
    m = gnp.MOD
    hs, lone = TODAY - timedelta(days=20), (TODAY - timedelta(days=6)).isoformat()
    monkeypatch.setattr(m, "_mark", lambda ga: getattr(ga, "flag", None))

    def case(own, chunk):
        store = {"v": m.STORE_V}
        with pytest.raises(gf.Stop):
            m.step_app(tn.FakeGA(stop_after=2), store, TODAY, hs, NOW)      # the window (two reads), then a stop
        store["days"][lone] = {"c": [["n", "XA", 9.0, 50]], "a": [["n", 9.0, 50]]}
        store["mp"][lone] = own
        m._remark(store["mark"], lone, own)
        store["rr"] = {lone: 1}

        class G(tn.FakeGA):
            def report_all(self, body, **kw):
                got = super().report_all(body, **kw)
                a, b = (date.fromisoformat(body["dateRanges"][0][k]) for k in ("startDate", "endDate"))
                self.flag = chunk if (b - a).days > gv.RECENT_DAYS else None
                return got
        ga = G()
        m.step_app(ga, store, TODAY + timedelta(days=1), hs, NOW + timedelta(days=1))
        assert ga.calls == 4 and [[x["name"] for x in q["dimensions"]] for q in ga.asked] == [C_DIMS, C_DIMS[:2]] * 2
        assert all(set(v) == {"c", "a"} for v in store["days"].values()) and store["rr"] == {lone: 1}
        assert store["days"][lone]["a"] == [["n", 9.0, 50]]             # (its whole read stays: never worse than a chunk's)
        return store
    st = case({"c": "s"}, "s")                                         # sampled vs sampled: the lone read stays
    assert st["days"][lone]["c"] == [["n", "XA", 9.0, 50]] and st["mp"][lone] == {"c": "s"} and st["mark"][lone] == "s"
    st = case({"c": "s"}, "t")                                         # thresholded beats sampled
    assert st["days"][lone]["c"][0] == ["n", "--", 0.8, 40] and st["mp"][lone] == {"c": "t"} and st["mark"][lone] == "t"
    st = case({"c": "t"}, None)                                        # whole beats thresholded
    assert st["days"][lone]["c"][0] == ["n", "--", 0.8, 40] and st["mp"][lone] == {} and lone not in st["mark"]
    assert gv._mark is not m._mark                                      # (the base's own, untouched)


def test_the_paid_store_re_reads_the_days_the_breakeven_guard_names():
    """be_build's input guard writes data/be_tab/fsq_p.json; the paid instance (only it) reads that list (REREAD)."""
    from admob_iq import be_build as be
    assert gnp.MOD.REREAD == os.path.join(be.DIR, be.FSQ_FILE).replace(os.sep, "/") and gv.REREAD is None
    assert not hasattr(gnp.MOD, "RQ_MAX") and gnp.MOD.RQ_GAP_H == 24.0   # (no try cap: a day a day apart while named)


def test_be_fsq_off_stops_the_re_reads_whatever_list_is_on_disk(tmp_path, monkeypatch):
    """A stale list on disk + BE_FSQ off: the paid store reads nothing again and its store is left as it was."""
    from datetime import date as _date
    p = tmp_path / "be_tab" / "fsq_p.json"
    p.parent.mkdir()
    p.write_text(json.dumps({"v": 1, "days": {"k1": ["2026-10-20"]}}))
    monkeypatch.delenv("BE_FSQ", raising=False)
    assert gnp.MOD._asks(str(tmp_path)) == {"k1": ["2026-10-20"]}
    for off in ("false", "0", "off", "no"):
        monkeypatch.setenv("BE_FSQ", off)
        assert gnp.MOD._asks(str(tmp_path)) == {}, off
    hs = _date(2026, 10, 20)
    store = {"v": gv.STORE_V, "days": {d.isoformat(): {"c": [], "a": []} for d in _days(hs, TODAY)}, "mark": {}, "mp": {},
             "rr": {}, "recent_at": gu._now_iso(NOW), "backfill": {"done": True}}
    before = json.dumps(store, sort_keys=True)

    class NoCall:
        calls, tok, last_metas = 0, 0, []

        def report_all(self, *a, **k):
            raise AssertionError("a GA4 call")
    gnp.MOD.step_app(NoCall(), store, TODAY, hs, NOW, gnp.MOD._asks(str(tmp_path)).get("k1") or ())
    assert json.dumps(store, sort_keys=True) == before


# ── the whole read: an older store's fill, the copy judged by it ────────────────────────────────────────────────────
SMP = {"samplingMetadatas": [{"samplesReadCount": "1", "samplingSpaceSize": "2"}]}     # (GA4's own flag, made up)


def _old(monkeypatch, sent):
    """A settled paid store as it was before the whole read: every day "c" only (its flags kept), nothing due at NOW."""
    (ga, srv), store = _client(monkeypatch, gp.App, sent), {"v": gnp.MOD.STORE_V}
    gnp.MOD.step_app(ga, store, TODAY, HS, NOW)
    for v in store["days"].values():
        v.pop("a")
    sent.clear()
    return store


def test_an_older_store_gets_its_whole_read_alone_newest_first_a_chunk_a_call_and_resumes(monkeypatch):
    sent = []
    store = _old(monkeypatch, sent)
    store["mp"][TODAY.isoformat()] = {"c": "s"}                         # (a day's own "c" flag stays as it is)
    ga, _ = _client(monkeypatch, gp.App, sent, max_calls=1)
    with pytest.raises(gf.Stop):                                        # its call cap: one chunk, then a stop …
        gnp.MOD.step_app(ga, store, TODAY, HS, NOW + timedelta(minutes=30))
    top = TODAY - timedelta(days=gv.CHUNK_DAYS - 1)
    assert _ranges(sent) == [(top.isoformat(), TODAY.isoformat())]
    assert [[d["name"] for d in b["dimensions"]] for b in sent] == [C_DIMS[:2]] and all(held(b) for b in sent)
    have = {d for d, v in store["days"].items() if "a" in v}
    assert have == {D.isoformat() for D in _days(top, TODAY)}          # … the newest CHUNK_DAYS days have it
    ga, _ = _client(monkeypatch, gp.App, sent)                          # … the next run reads the rest
    assert gnp.MOD.step_app(ga, store, TODAY, HS, NOW + timedelta(minutes=40)) == "fetched"
    assert _ranges(sent)[1:] == [(HS.isoformat(), (top - timedelta(days=1)).isoformat())]
    assert all(v["a"] == want_a() for v in store["days"].values())
    assert store["mp"][TODAY.isoformat()] == {"c": "s"} and store["mark"][TODAY.isoformat()] == "s"
    ga, _ = _client(monkeypatch, gp.App, sent)                          # nothing left to fill: no call
    assert gnp.MOD.step_app(ga, store, TODAY, HS, NOW + timedelta(minutes=50)) == "fresh" and ga.calls == 0


def test_a_flagged_whole_read_keeps_its_own_flag_and_the_days_mark(monkeypatch):
    sent = []
    store = _old(monkeypatch, sent)
    srv = Server(rows(), flag=lambda b: SMP)
    serve(monkeypatch, srv)
    ga = recording(gp.App, sent)("tok", "111", SID, {"quota": None, "stop": None}, max_calls=99)
    gnp.MOD.step_app(ga, store, TODAY, HS, NOW + timedelta(minutes=30))
    d = HS.isoformat()
    assert store["mp"][d] == {"a": "s"} and store["mark"][d] == "s"    # (its "c" whole, its whole read GA4-sampled)


def test_copy_gap_measures_the_country_copy_against_the_whole_read():
    rec = {"c": [["n", "XA", 6.0, 60], ["n", "XB", 3.0, 40], ["r", "XA", 50.0, 900]], "a": [["n", 10.0, 100],
                                                                                          ["r", 60.0, 999]]}
    assert gv.copy_gap(rec) == pytest.approx(0.1)                       # revenue 9 / 10, impressions 100 / 100
    assert gv.copy_gap(dict(rec, c=[])) == 1.0                          # nothing in the copy: all of it off
    assert gv.copy_gap({"c": rec["c"]}) is None                         # no whole read: nothing to judge by
    assert gv.copy_gap(dict(rec, a=[["n", 0.9, 100]])) is None          # under $1: a few cents say nothing
    assert gv.copy_gap(dict(rec, a=[["n", 10.0, 0]])) is None and gv.copy_gap(None) is None


def test_merge_a_copy_off_its_whole_read_gives_way_to_a_closer_one_whatever_the_flags():
    m = gnp.MOD
    W = [["n", 10.0, 100]]
    off, near, nearer = [["n", "XA", 3.0, 40]], [["n", "XA", 9.8, 99]], [["n", "XA", 10.0, 100]]

    def merge(cur_c, own, new_c, nfl, cur_a=W, new_a=W):
        cur, own = {"c": cur_c, "a": cur_a}, dict(own)
        m._merge(cur, own, {"c": new_c, "a": new_a}, dict(nfl))
        return cur["c"], own
    assert merge(off, {}, near, {"c": "s"}) == (near, {"c": "s"})      # whole but off (0.7) → a sampled copy at 0.02
    assert merge(off, {}, off + [["n", "XB", 19.0, 180]], {}) == (off, {})  # the new one further off (1.2): kept
    assert merge(near, {}, nearer, {"c": "s"}) == (near, {})           # a copy that agrees: whole beats sampled
    assert merge(off, {}, off, {"c": "s"}) == (off, {})                # a tie: the better flag (the stored whole one)
    W8, lo, hi = [["n", 8.0, 64]], [["n", "XA", 4.0, 32]], [["n", "XA", 12.0, 96]]       # both exactly 50 % off
    assert merge(lo, {"c": "s"}, hi, {}, W8, W8) == (hi, {})              # a tie, the new one whole: the new one
    assert merge(lo, {"c": "s"}, hi, {"c": "s"}, W8, W8) == (hi, {"c": "s"})   # a tie, flags as good: the new one
    assert merge(lo, {}, hi, {"c": "s"}, W8, W8) == (lo, {})              # a tie, the new one flagged: the stored
    c12, c08 = [["n", "XA", 8.8, 100]], [["n", "XA", 9.2, 100]]
    assert merge(c12, {}, near, {"c": "s"}) == (near, {"c": "s"})      # 12 % off (over CPY_TOL): the closer one …
    assert merge(c08, {}, near, {"c": "s"}) == (c08, {})               # … 8 % off agrees: whole beats sampled
    assert merge(off, {}, near, {"c": "s"}, new_a=W, cur_a=[]) == (near, {"c": "s"})   # (the new whole read judges)
    assert merge(off, {"a": "s"}, near, {"c": "s", "a": "s"}) == (off, {"a": "s"})   # no whole read unflagged: RANK
    cur, own = {"c": off}, {}
    m._merge(cur, own, {"c": near, "a": W}, {"c": "s"})                # (a day without "a" yet: the new one judges,
    assert cur == {"c": near, "a": W} and own == {"c": "s"}            # and its "a" is taken)


def test_a_named_day_whose_copy_is_off_takes_a_closer_re_read_even_one_ga4_flagged(monkeypatch):
    sent = []
    (ga, srv), store = _client(monkeypatch, gp.App, sent), {"v": gnp.MOD.STORE_V}
    gnp.MOD.step_app(ga, store, TODAY, HS, NOW)
    d = (TODAY - timedelta(days=20)).isoformat()
    store["days"][d]["c"] = [r[:2] + [round(r[2] * 0.3, 4), int(r[3] * 0.4)] for r in store["days"][d]["c"]]
    assert gv.copy_gap(store["days"][d]) > gv.CPY_TOL and store["mp"][d] == {}   # whole-flagged but wrong
    serve(monkeypatch, Server(rows(), flag=lambda b: SMP if "countryId" in repr(b["dimensions"]) else {}))
    ga = recording(gp.App, sent)("tok", "111", SID, {"quota": None, "stop": None}, max_calls=99)
    t = NOW + timedelta(minutes=30)
    gnp.MOD.step_app(ga, store, TODAY, HS, t, [d])
    assert store["days"][d]["c"] == want_c() and store["mp"][d] == {"c": "s"}    # the flagged copy that agrees
    assert store["rq"][d] == [1, gu._now_iso(t)] and store["mark"][d] == "s"
    for k in (1, 2, 3, 4):                                              # named on: read again a day apart, no cap
        ga = recording(gp.App, sent)("tok", "111", SID, {"quota": None, "stop": None}, max_calls=99)
        gnp.MOD.step_app(ga, store, TODAY, HS, t + timedelta(days=k, minutes=1), [d])
        assert store["rq"][d][0] == k + 1


def test_a_lone_read_for_a_sampled_whole_read_never_replaces_a_whole_country_copy(monkeypatch):
    sent = []
    (ga, srv), store = _client(monkeypatch, gp.App, sent), {"v": gnp.MOD.STORE_V}
    gnp.MOD.step_app(ga, store, TODAY, HS, NOW)
    d = (TODAY - timedelta(days=20)).isoformat()
    store["mp"][d], store["mark"][d] = {"a": "s"}, "s"                  # (its whole read was GA4-sampled)
    store["rr"].pop(d, None)
    keep = store["days"][d]["c"] = [r[:2] + [round(r[2] * 1.05, 4), r[3]] for r in want_c()]   # (5 % off: agrees)
    serve(monkeypatch, Server(rows(), flag=lambda b: SMP if "countryId" in repr(b["dimensions"]) else {}))
    ga = recording(gp.App, sent)("tok", "111", SID, {"quota": None, "stop": None}, max_calls=99)
    gnp.MOD.step_app(ga, store, TODAY, HS, NOW + timedelta(minutes=30))
    assert store["days"][d]["c"] == keep and store["days"][d]["a"] == want_a()   # a whole "a" now; "c" kept …
    assert store["mp"][d] == {} and d not in store["mark"] and store["rr"][d] == 1    # (… its sampled re-read lost)
