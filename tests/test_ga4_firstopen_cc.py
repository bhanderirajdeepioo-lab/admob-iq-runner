"""First open by country (fetch.ga4_firstopen_cc): every country read in groups of 15 by name (none cut), the day's total
apart, GA4's RESERVED_TOTAL dropped, the days asked in the right order. Synthetic data only (this repo is public)."""
from datetime import date, datetime, timedelta, timezone

from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc

STEPS = {"splash": "SplashScreen", "home": "HomeScreen"}
TODAY = date(2026, 10, 20)


def _table(rows, dim):
    return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": dim}],
                            "metricHeaders": [{"name": "activeUsers"}],
                            "rows": [{"dimensionValues": [{"value": s}, {"value": b}], "metricValues": [{"value": str(v)}]}
                                     for s, b, v in rows]}}


class FakeGa:
    """40 synthetic countries C00 … C39 (first_open, splash, home) + 7 users GA4 names no country for."""

    def __init__(self, data=None, unnamed=(7, 6, 5)):
        self.data = data or {"C%02d" % i: (100 - i, 90 - i, 50 - i) for i in range(40)}
        self.unnamed, self.bodies, self.reports, self.calls, self.tok = unnamed, [], [], 0, 0

    def report_all(self, body, event=None, **k):
        self.reports.append((body, event))
        a = date.fromisoformat(body["dateRanges"][0]["startDate"])
        b = date.fromisoformat(body["dateRanges"][0]["endDate"])
        rows, d = [], a
        while d <= b:
            rows += [{"date": d.strftime("%Y%m%d"), "countryId": c, "activeUsers": str(v[0])} for c, v in self.data.items()]
            rows.append({"date": d.strftime("%Y%m%d"), "countryId": "(not set)", "activeUsers": "7"})
            d += timedelta(days=1)
        return rows

    def funnel(self, body):
        self.calls += 1
        self.bodies.append(body)
        steps = ("1. first_open", "2. splash", "3. step")
        dim = body["funnelBreakdown"]["breakdownDimension"]["name"]
        if dim == "date":
            t = [sum(v[i] for v in self.data.values()) + self.unnamed[i] for i in range(3)]
            return _table([(s, "20261001", t[i]) for i, s in enumerate(steps)] + [(s, fc.RT, t[i]) for i, s in enumerate(steps)],
                          "date")
        f = body["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"][1]["funnelFieldFilter"]
        grp = f["inListFilter"]["values"]
        rows = [(s, fc.RT, sum(self.data[c][i] for c in grp)) for i, s in enumerate(steps)]
        for c in grp:
            rows += [(s, c, self.data[c][i]) for i, s in enumerate(steps) if self.data[c][i]]
        return _table(rows, dim)


def test_read_day_reads_every_country_by_name_in_groups_of_15():
    ga = FakeGa()
    cc = fc.countries(ga, TODAY - timedelta(days=5), TODAY - timedelta(days=5))
    day = (TODAY - timedelta(days=5)).isoformat()
    assert len(cc[day]) == 40 and "(not set)" not in cc[day]          # GA4's "(not set)" is never a group's value
    rec = fc.read_day(ga, STEPS, TODAY - timedelta(days=5), cc[day], TODAY, "now")
    assert ga.calls == 1 + 3                                           # the total, then 15 + 15 + 10
    assert len(rec["c"]) == 40 and rec["c"]["C39"] == [61, 51, 11] and fc.RT not in rec["c"]
    assert rec["t"] == [sum(100 - i for i in range(40)) + 7, sum(90 - i for i in range(40)) + 6,
                        sum(50 - i for i in range(40)) + 5]                # RT not added to the total
    assert rec["fin"] is True and rec["sg"] == fc.sig(STEPS)
    groups = [b["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"][1]["funnelFieldFilter"]
              ["inListFilter"]["values"] for b in ga.bodies[1:]]
    assert [len(g) for g in groups] == [15, 15, 10] and set().union(*groups) == set(cc[day])
    assert "C00" in groups[0] and "C39" in groups[2]                   # the biggest first
    # step 2 and 3 are the First open fetch's own, unfiltered
    st = ga.bodies[1]["funnel"]["steps"]
    assert st[1] == gf.funnel_body("SplashScreen", "HomeScreen", TODAY, TODAY)["funnel"]["steps"][1]


def test_a_country_nobody_of_reached_is_left_out_not_zeroed_in():
    data = {"AA": (5, 0, 0), "BB": (9, 9, 4)}
    ga = FakeGa(data=data, unnamed=(0, 0, 0))
    rec = fc.read_day(ga, STEPS, TODAY - timedelta(days=4), {"AA": 5, "BB": 9}, TODAY, "now")
    assert rec["c"] == {"AA": [5, 0, 0], "BB": [9, 9, 4]}


def test_due_order_at_risk_days_then_recent_then_now_final_then_the_rest_oldest_first_from_the_apps_day_1():
    now = datetime(2026, 10, 20, 6, tzinfo=timezone.utc)
    s = {"days": {(TODAY - timedelta(days=4)).isoformat(): {"fin": False, "t": [1, 1, 1]},
                  (TODAY - timedelta(days=5)).isoformat(): {"fin": True, "t": [1, 1, 1]},
                  (TODAY - timedelta(days=6)).isoformat(): {"fin": True, "t": [0, 0, 0]},   # stored as zeros: asked again
                  (TODAY - timedelta(days=9)).isoformat(): {"none": True}}}
    first = TODAY - timedelta(days=80)                                 # the First open store's own day 1
    d = fc.due(s, TODAY, now, first)
    risk = [first + timedelta(days=i) for i in range(80 - fc.AT_RISK_DAYS + 1)]
    # the days GA4 may delete next come FIRST (oldest first), before the recent refresh
    assert d[:len(risk)] == risk and d[0] == first
    r = len(risk)
    assert d[r:r + 3] == [TODAY, TODAY - timedelta(days=1), TODAY - timedelta(days=2)]
    assert d[r + 3:r + 5] == [TODAY - timedelta(days=6), TODAY - timedelta(days=4)]   # not final when read / zeros
    assert d[r + 5] == TODAY - timedelta(days=fc.AT_RISK_DAYS - 1) and d[-1] == TODAY - timedelta(days=3)
    assert TODAY - timedelta(days=5) not in d and TODAY - timedelta(days=9) not in d and len(d) == len(set(d))
    # from the store's day 1 however far back it is (each day is asked once, then kept); no day 1: BACKFILL_DAYS back
    assert min(fc.due({}, TODAY, now, TODAY - timedelta(days=200))) == TODAY - timedelta(days=200)
    assert min(fc.due({}, TODAY, now)) == TODAY - timedelta(days=fc.BACKFILL_DAYS)
    s["recent_at"] = "2026-10-20T05:00:00Z"                            # refreshed an hour ago: not again
    assert TODAY not in fc.due(s, TODAY, now, first)


def test_a_gone_day_is_asked_once_more_on_a_later_run_then_never():
    now = datetime(2026, 10, 20, 6, tzinfo=timezone.utc)
    k = (TODAY - timedelta(days=70)).isoformat()
    s = {"recent_at": "2026-10-20T05:00:00Z",
         "days": {k: {"none": True, "why": "ga4", "n": 1, "fo": {"AA": 3}, "at": "2026-10-20T04:00:00Z"}}}
    first = TODAY - timedelta(days=70)
    assert TODAY - timedelta(days=70) not in fc.due(s, TODAY, now, first)           # answered 2 h ago: not yet
    s["days"][k]["at"] = "2026-10-19T20:00:00Z"
    assert fc.due(s, TODAY, now, first)[0] == TODAY - timedelta(days=70)           # a later run: once more
    s["days"][k]["n"] = fc.GONE_CONFIRM
    assert TODAY - timedelta(days=70) not in fc.due(s, TODAY, now, first)           # confirmed: never again
    s["days"][k] = {"none": True, "why": "ga4", "at": "2026-10-19T20:00:00Z"}      # an older record (no n): once more
    assert fc.due(s, TODAY, now, first)[0] == TODAY - timedelta(days=70)


def test_a_day_ga4s_funnel_no_longer_has_keeps_the_reports_first_opens_never_zeros():
    class Gone(FakeGa):
        def funnel(self, body):
            self.calls += 1
            return {"funnelTable": {"rows": []}}                    # GA4's event data for that day is gone
    ga = Gone()
    old = TODAY - timedelta(days=70)
    rec = fc.read_day(ga, STEPS, old, {"AA": 5, "BB": 2}, TODAY, "now")
    assert rec == {"none": True, "why": "ga4", "n": 1, "fo": {"AA": 5, "BB": 2}, "at": "now"} and ga.calls == 1
    rec2 = fc.read_day(ga, STEPS, old, {"AA": 5, "BB": 2}, TODAY, "later", rec)     # the second empty answer: final
    assert rec2["n"] == fc.GONE_CONFIRM and rec2["fo"] == {"AA": 5, "BB": 2} and ga.calls == 2
    # a day too young for GA4 to have deleted it: an empty answer is a lag / blip — nothing stored, asked again
    young = TODAY - timedelta(days=fc.AT_RISK_DAYS - 1)
    assert fc.read_day(ga, STEPS, young, {"AA": 5}, TODAY, "now") is None and ga.calls == 3
    store = {"days": {}}
    fc.step_app(type("G", (Gone,), {"report_all": lambda self, body, event=None, **k: [
        {"date": young.strftime("%Y%m%d"), "countryId": "AA", "activeUsers": "5"}]})(), store, STEPS, TODAY,
        datetime(2026, 10, 20, 6, tzinfo=timezone.utc), young)
    assert young.isoformat() not in store["days"]
    assert young in fc.due(store, TODAY, datetime(2026, 10, 20, 7, tzinfo=timezone.utc), young)
    # a "gone" an older run stored for so young a day (no n, no counts): dropped back to not read, asked again
    store = {"days": {young.isoformat(): {"none": True, "why": "ga4", "at": "2026-10-19T00:00:00Z"}}}
    fc.step_app(type("G", (Gone,), {"report_all": lambda self, body, event=None, **k: [
        {"date": young.strftime("%Y%m%d"), "countryId": "AA", "activeUsers": "5"}]})(), store, STEPS, TODAY,
        datetime(2026, 10, 20, 6, tzinfo=timezone.utc), young)
    assert young.isoformat() not in store["days"]


def test_a_gone_day_that_comes_back_is_read_whole():
    ga, old = FakeGa(), TODAY - timedelta(days=70)
    prev = {"none": True, "why": "ga4", "n": 1, "fo": {"C00": 100}, "at": "t"}
    rec = fc.read_day(ga, STEPS, old, {"C%02d" % i: 1 for i in range(40)}, TODAY, "now", prev)
    assert not rec.get("none") and len(rec["c"]) == 40 and rec["fin"] is True


def _fake_api(n_cc, gone_before=None, empty_days=()):
    """ga4._call for the real gf.App: runReport = n_cc synthetic countries on every day asked (paged as GA4 pages);
    runFunnelReport = a whole funnel for every value asked, empty for a day before `gone_before` or in `empty_days`."""
    ccs = ["Q%03d" % i for i in range(n_cc)]
    seen = []

    def call(method, url, token, body=None, params=None):
        a = date.fromisoformat(body["dateRanges"][0]["startDate"])
        if url.endswith(":runReport"):
            b = date.fromisoformat(body["dateRanges"][0]["endDate"])
            rows, d = [], a
            while d <= b:
                rows += [{"dimensionValues": [{"value": d.strftime("%Y%m%d")}, {"value": c}],
                          "metricValues": [{"value": "4"}]} for c in ccs]
                d += timedelta(days=1)
            off, lim = int(body.get("offset") or 0), int(body.get("limit") or 10000)
            return {"dimensionHeaders": [{"name": "date"}, {"name": "countryId"}],
                    "metricHeaders": [{"name": "activeUsers"}], "rows": rows[off:off + lim], "rowCount": len(rows)}
        seen.append(a)
        if (gone_before and a < gone_before) or a in empty_days:
            return {"funnelTable": {"rows": []}}
        dim = body["funnelBreakdown"]["breakdownDimension"]["name"]
        vals = (["20261001"] if dim == "date" else
                body["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"][1]["funnelFieldFilter"]
                ["inListFilter"]["values"])
        rows = [{"dimensionValues": [{"value": s}, {"value": v}], "metricValues": [{"value": str(4 - i)}]}
                for v in vals for i, s in enumerate(("1. first_open", "2. splash", "3. step"))]
        return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": dim}],
                                "metricHeaders": [{"name": "activeUsers"}], "rows": rows}}
    return call, seen


def test_a_big_app_backfills_from_its_day_1_under_the_real_call_cap(monkeypatch):
    """The real gf.App with this module's cap and ~150 countries a day (11 calls a day): every run reads the oldest days
    GA4 may delete next, then today … 2 days back once; no day is ever cut by the cap; the store reaches day 1."""
    call, seen = _fake_api(150)
    monkeypatch.setattr(fc.ga4, "_call", call)
    monkeypatch.setattr(fc.ga4, "_sleep", lambda s: None)
    today, first = date(2026, 10, 21), date(2026, 7, 19)
    store, olds, runs = {"v": fc.STORE_V}, [], 0
    for h in range(20):
        now = datetime(2026, 10, 21, 2 + h, tzinfo=timezone.utc)
        ga = gf.App("t", "p", "s", {"quota": None, "stop": None}, max_calls=fc.MAX_CALLS)
        try:
            res = fc.step_app(ga, store, STEPS, today, now, first)
        except gf.Stop as e:
            res = str(e)
        assert ga.calls <= fc.MAX_CALLS
        days = store.get("days") or {}
        assert all(len(v["c"]) == 150 for v in days.values())
        assert (ga.calls - (ga.last_pages or 0)) % fc.calls_for(range(150)) == 0   # no day begun and cut: no call wasted
        olds.append(min(days))
        runs += 1
        if res == "fresh":
            break
    assert olds[0] == first.isoformat()                                 # the first run starts at day 1
    days = store["days"]
    assert sorted(days) == [(first + timedelta(days=i)).isoformat() for i in range((today - first).days + 1)]
    assert store["recent_at"] and runs < 15
    # the old cap (gf.MAX_CALLS) could never have read a day here, after the recent ones and the report pages
    assert fc.MAX_CALLS > gf.MAX_CALLS and 2 + 3 * fc.calls_for(range(150)) > gf.MAX_CALLS


def test_recent_days_are_read_once_per_refresh_even_when_the_backfill_stops(monkeypatch):
    call, seen = _fake_api(150)
    monkeypatch.setattr(fc.ga4, "_call", call)
    monkeypatch.setattr(fc.ga4, "_sleep", lambda s: None)
    today, first = date(2026, 10, 21), date(2026, 9, 2)                 # nothing at risk yet: the recent days first
    store = {"v": fc.STORE_V}
    for h in range(2):
        ga = gf.App("t", "p", "s", {"quota": None, "stop": None}, max_calls=fc.MAX_CALLS)
        try:
            fc.step_app(ga, store, STEPS, today, datetime(2026, 10, 21, 2 + h, tzinfo=timezone.utc), first)
        except gf.Stop:
            pass
        if h == 0:
            assert store["recent_at"] == "2026-10-21T02:00:00Z"          # set although the run stopped later
    assert seen.count(today) == fc.calls_for(range(150))                # today read in run 1 only, not again an hour on


def test_a_young_empty_day_and_a_gone_old_day_under_the_real_app(monkeypatch):
    """GA4's funnel empty before day 60 back (deleted) and for one day 20 back (a blip): the old ones are kept as gone
    with the report's first opens, the young one stays unstored (asked again), nothing is zeros."""
    today = date(2026, 10, 21)
    blip = today - timedelta(days=20)
    call, seen = _fake_api(20, gone_before=today - timedelta(days=60), empty_days=(blip,))
    monkeypatch.setattr(fc.ga4, "_call", call)
    monkeypatch.setattr(fc.ga4, "_sleep", lambda s: None)
    first, store = today - timedelta(days=70), {"v": fc.STORE_V}
    ga = gf.App("t", "p", "s", {"quota": None, "stop": None}, max_calls=fc.MAX_CALLS)
    try:
        fc.step_app(ga, store, STEPS, today, datetime(2026, 10, 21, 6, tzinfo=timezone.utc), first)
    except gf.Stop:
        pass
    days = store["days"]
    gone = sorted(k for k, v in days.items() if fc.is_gone(v))
    assert gone == [(first + timedelta(days=i)).isoformat() for i in range(10)]
    assert all(days[k]["fo"] == {"Q%03d" % i: 4 for i in range(20)} and days[k]["n"] == 1 for k in gone)
    assert blip.isoformat() not in days and not any(v.get("t") == [0, 0, 0] for v in days.values())


def test_the_property_that_waited_longest_goes_first(tmp_path, monkeypatch):
    """Two properties: the one whose apps never had a turn is read first, the other one next run."""
    import json, os
    from admob_iq.fetch import ga4_uninstall as gu
    order = []
    caps = []
    monkeypatch.setattr(fc, "step_app", lambda ga, store, steps, today, now, first=None, **k:
                        order.append(ga.property_id) or "fresh")
    monkeypatch.setattr(gf, "App", lambda tok, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS: caps.append(max_calls) or
                        type("A", (), {"calls": 0, "tok": 0, "property_id": pid})())
    monkeypatch.setattr(fc.ga4, "access_token", lambda *a: "tok")
    monkeypatch.setattr(fc.ga4_probe, "owner_tokens", lambda env: ([("o", "rt")], None))
    apps, routes = [], {}
    for n, pid in (("a", "P1"), ("b", "P2")):
        aid = "ca-app-pub-0~%s" % n
        apps.append({"app_id": aid, "package": "pkg." + n})
        routes["pkg." + n] = {"property_id": pid, "stream_id": "s" + n, "owner": "o"}
        main = {"v": gf.STORE_V, "app_id": aid, "steps": STEPS, "time_zone": "UTC", "days": {"2026-08-01": {"first_open": 1}}}
        from admob_iq.db import write_json_gz_stable
        write_json_gz_stable(gf.store_path(str(tmp_path), aid), main)
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": routes}, "tz": {}})
    st = {"v": 1, "fetch": {"ca-app-pub-0~a": {"turn": "2026-10-20T05:00:00Z"}, "ca-app-pub-0~b": {}}}
    os.makedirs(os.path.join(str(tmp_path), fc.DIR))
    with open(os.path.join(str(tmp_path), fc.DIR, "state.json"), "w") as f:
        json.dump(st, f)
    out = fc.refresh_all({"client_id": "c", "client_secret": "s", "refresh_tokens": "x"}, str(tmp_path), apps,
                         now=datetime(2026, 10, 20, 6, tzinfo=timezone.utc), workers=1)
    assert order == ["P2", "P1"], out
    assert caps == [fc.MAX_CALLS, fc.MAX_CALLS]                       # this module's cap, not the First open fetch's
    turns = json.load(open(os.path.join(str(tmp_path), fc.DIR, "state.json")))["fetch"]
    assert turns["ca-app-pub-0~a"]["turn"] == turns["ca-app-pub-0~b"]["turn"] == "2026-10-20T06:00:00Z"


def test_step_app_marks_days_ga4_has_nothing_for_and_keeps_recent_open():
    class Empty(FakeGa):
        def report_all(self, body, event=None, **k):
            return []
    ga, store = Empty(), {}
    now = datetime(2026, 10, 20, 6, tzinfo=timezone.utc)
    assert fc.step_app(ga, store, STEPS, TODAY, now) == "fetched"
    days = store["days"]
    assert days[(TODAY - timedelta(days=3)).isoformat()] == {"none": True, "at": "2026-10-20T06:00:00Z"}
    assert TODAY.isoformat() not in days and ga.calls == 0               # a recent day is asked again next time
    assert store["recent_at"] == "2026-10-20T06:00:00Z"


def test_budget_default_is_this_modules(monkeypatch):
    """settings() without GA4_FIRSTOPEN_CC_BUDGET_SEC (the workflow passes it empty) leaves the budget to BUDGET_SEC
    (the caller's `or`); set, it wins."""
    from admob_iq.config import settings
    monkeypatch.setenv("GA4_FIRSTOPEN_CC_BUDGET_SEC", "")
    assert (settings().get("ga4_firstopen_cc_budget_sec") or fc.BUDGET_SEC) == fc.BUDGET_SEC
    monkeypatch.setenv("GA4_FIRSTOPEN_CC_BUDGET_SEC", "90")
    assert (settings().get("ga4_firstopen_cc_budget_sec") or fc.BUDGET_SEC) == 90


def test_log_line_is_counts_only():
    line = fc.log_line({"counts": dict.fromkeys(fc.COUNTS, 2)})
    assert line.startswith("ga4 first open by country: apps 2") and line.count("2") == len(fc.COUNTS)


# ── Home past the steps (HOME_V 2): the alternating funnel, the method marker, the re-reads ──────────────────────────
import hashlib

import pytest

AFTER = ["LangScreen", "PermScreen"]
# one country's counts: first_open, splash, home1, step1, home2, step2, home3, step3, home4 — its Home (users who end
# on the Home) = (home1 − step1) + (home2 − step2) + (home3 − step3) + home4
ALT_DATA = {"C00": (100, 90, 85, 10, 6, 2, 1, 0, 0), "C01": (50, 45, 40, 0, 0, 0, 0, 0, 0)}
ALT_HOME = {"C00": 80, "C01": 40}


class AltGa(FakeGa):
    """FakeGa that answers the alternating funnel too (a 3-step body gets the first three counts); tok counts 59 a call.
    empty: days its funnel answers nothing for; nocc: days its report names no country for; shrink: day → a factor."""

    def __init__(self, data=None, empty=(), nocc=(), shrink=None, **k):
        super().__init__(data=data or ALT_DATA, **k)
        self.empty, self.nocc, self.shrink, self.prop, self.max_calls = set(empty), set(nocc), shrink or {}, {}, None

    def report_all(self, body, event=None, **k):
        return [r for r in super().report_all(body, event) if r["date"] not in {d.strftime("%Y%m%d") for d in self.nocc}]

    def funnel(self, body):
        self.calls += 1
        self.tok += 59
        self.bodies.append(body)
        day = date.fromisoformat(body["dateRanges"][0]["startDate"])
        n = len(body["funnel"]["steps"])
        if day in self.empty:
            return {"funnelTable": {"rows": []}}
        f = self.shrink.get(day, 1)
        names = ["first_open", "splash"] + [s["name"] for s in body["funnel"]["steps"][2:]]
        steps = ["%d. %s" % (i + 1, s) for i, s in enumerate(names)]
        dim = body["funnelBreakdown"]["breakdownDimension"]["name"]
        if dim == "date":
            vals = {"20261001": [sum(v[i] for v in self.data.values()) for i in range(n)]}
        else:
            grp = body["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"][1]["funnelFieldFilter"][
                "inListFilter"]["values"]
            vals = {c: list(self.data[c][:n]) for c in grp}
        rows = [(s, b, int(v[i] * f)) for b, v in vals.items() for i, s in enumerate(steps)]
        rows += [(s, fc.RT, sum(int(v[i] * f) for v in vals.values())) for i, s in enumerate(steps)]
        return _table(rows, dim)


def _old_rec(fo=100, **k):
    """A day read on the old Home method: a funnel record with no "hv", final, whole."""
    r = {"c": {"C00": [fo, fo - 10, fo - 20]}, "t": [fo, fo - 10, fo - 20], "smp": None, "fin": True,
         "sg": fc.sig(STEPS), "at": "2026-10-10T00:01:00Z"}
    r.update(k)
    return r


def test_sig_is_the_old_string_without_step_screens_and_a_method_marker_with_them():
    old = hashlib.sha1(b"SplashScreen|HomeScreen").hexdigest()[:8]
    assert fc.sig(STEPS) == fc.sig(STEPS, None) == fc.sig(STEPS, []) == old
    new = hashlib.sha1(b"SplashScreen|HomeScreen|h2").hexdigest()[:8]
    assert fc.sig(STEPS, ["L"]) == new != old
    assert fc.sig(STEPS, ["L"]) == fc.sig(STEPS, ["P", "L", "I"])               # no class list: a weekly pick changes nothing
    assert fc.sig({"splash": "S2", "home": "HomeScreen"}, ["L"]) != new         # a Splash / Home class change still does


def test_group_body_alternates_with_step_screens_and_is_the_old_body_without():
    d = TODAY - timedelta(days=2)
    want = gf.funnel_body("SplashScreen", "HomeScreen", d, d, "countryId")
    want["funnel"]["steps"][0]["filterExpression"] = {"andGroup": {"expressions": [
        {"funnelEventFilter": {"eventName": "first_open"}},
        {"funnelFieldFilter": {"fieldName": "countryId", "inListFilter": {"values": ["AA", "BB"]}}}]}}
    assert fc.group_body(STEPS, d, ["BB", "AA"]) == fc.group_body(STEPS, d, ["AA", "BB"], []) == want
    assert [s["name"] for s in want["funnel"]["steps"]] == ["first_open", "splash", "step"]
    alt = fc.group_body(STEPS, d, ["BB", "AA"], AFTER)
    st = alt["funnel"]["steps"]
    assert [s["name"] for s in st] == ["first_open", "splash"] + list(gf.ALT)
    assert st[0] == want["funnel"]["steps"][0] and alt["funnelBreakdown"] == want["funnelBreakdown"]
    assert st[3]["filterExpression"] == gf.funnel_body("S", "H", d, d, after=AFTER)["funnel"]["steps"][3]["filterExpression"]


def test_read_day_with_step_screens_reads_the_homes_that_end_on_the_home():
    ga = AltGa()
    d = TODAY - timedelta(days=5)
    ccs = fc.countries(ga, d, d)[d.isoformat()]
    rec = fc.read_day(ga, STEPS, d, ccs, TODAY, "now", None, AFTER)
    assert [len(b["funnel"]["steps"]) for b in ga.bodies] == [9, 9]            # the day's total + its one group
    assert rec["c"] == {"C00": [100, 90, ALT_HOME["C00"]], "C01": [50, 45, ALT_HOME["C01"]]}
    assert rec["t"] == [150, 135, sum(ALT_HOME.values())]                        # the Homes of the values added up
    assert rec["hv"] == gf.HOME_V and rec["sg"] == fc.sig(STEPS, AFTER) and rec["fin"] is True


def test_read_day_without_step_screens_is_the_old_read_with_the_new_marker():
    ga = AltGa()
    d = TODAY - timedelta(days=5)
    rec = fc.read_day(ga, STEPS, d, fc.countries(ga, d, d)[d.isoformat()], TODAY, "now")
    assert [len(b["funnel"]["steps"]) for b in ga.bodies] == [3, 3]
    assert rec["t"] == [150, 135, 125] and rec["c"]["C00"] == [100, 90, 85]     # the first Home, as before
    assert rec["sg"] == fc.sig(STEPS) and rec["hv"] == gf.HOME_V


# ── the re-reads ────────────────────────────────────────────────────────────────────────────────────────────────────
NOW = datetime(2026, 10, 20, 6, tzinfo=timezone.utc)


def _old_days(n=10, **k):
    """n final days on the old method, TODAY − 3 (the newest final day) back."""
    return {(TODAY - timedelta(days=3 + i)).isoformat(): _old_rec(**k) for i in range(n)}


def _total_days(ga):
    return [date.fromisoformat(b["dateRanges"][0]["startDate"]) for b in ga.bodies
            if b["funnelBreakdown"]["breakdownDimension"]["name"] == "date"]


def test_old_method_days_are_read_again_after_every_normal_read_newest_first():
    store = {"days": _old_days()}                                       # no recent_at: today … 2 days back are due
    ga, tally = AltGa(), {}
    first = TODAY - timedelta(days=12)
    assert fc.step_app(ga, store, STEPS, TODAY, NOW, first, tally=tally, after=AFTER) == "fetched"
    assert _total_days(ga) == [TODAY - timedelta(days=i) for i in range(13)]  # the 3 normal reads, then T−3 … T−12
    assert tally["rehome"] == 10
    for k, v in store["days"].items():
        assert v["hv"] == gf.HOME_V and v["sg"] == fc.sig(STEPS, AFTER) and "rs" not in v and "ho" not in v
        assert v["t"][2] == sum(ALT_HOME.values())
    assert fc.reread_due(store, STEPS, TODAY, NOW, AFTER) == [] and fc.old_left(store, AFTER) == 0


def test_the_re_reads_are_per_day_two_tries_refresh_hours_apart_and_newest_first():
    assert (fc.RS_MAX, fc.RE_TOKENS, fc.HOUR_KEEP) == (2, 3500, 0.75)
    k = lambda i: (TODAY - timedelta(days=i)).isoformat()
    store = {"days": {k(3): _old_rec(), k(4): _old_rec(rs=1, rsat="2026-10-20T03:00:00Z"),       # 3 h ago: not yet
                      k(5): _old_rec(rs=1, rsat="2026-10-20T00:00:00Z"),                       # 6 h ago: second try
                      k(6): _old_rec(rs=fc.RS_MAX, rsat="2026-10-01T00:00:00Z"),               # both tries used: never
                      k(7): dict(_old_rec(), hv=2), k(8): {"none": True, "at": "t"},           # new method / no funnel
                      TODAY.isoformat(): _old_rec(fin=False)}}                                 # not final: a normal read's
    assert fc.reread_due(store, STEPS, TODAY, NOW, AFTER) == [TODAY - timedelta(days=3), TODAY - timedelta(days=5)]
    assert fc.old_left(store, AFTER) == 5
    assert fc.reread_due(store, STEPS, TODAY, NOW, []) == fc.reread_due(store, STEPS, TODAY, NOW, None) == []     # nothing to re-read
    assert fc.old_left(store, []) == 0                                                              # (no step screens)


def test_a_day_read_with_other_splash_or_home_classes_is_re_read_with_those_classes_and_an_unknown_one_stays():
    """A class change: the day is read again with the classes it was read with (the main store's steps_changed names them;
    today's would answer ≈ 0 for an app version that never logged them); a day whose classes nobody names stays."""
    k = lambda i: (TODAY - timedelta(days=i)).isoformat()
    past = [{"at": "2026-10-10", "from": {"splash": "SplashScreen", "home": "OldHomeScreen", "language": "L"}}]
    other, unknown = fc.sig({"splash": "SplashScreen", "home": "OldHomeScreen"}), fc.sig({"splash": "X", "home": "Y"})
    store = {"days": {k(3): _old_rec(), k(4): _old_rec(sg=other), k(5): _old_rec(sg=fc.sig(STEPS, AFTER)),
                      k(6): _old_rec(sg=unknown)}}
    assert other != fc.sig(STEPS)
    assert fc.old_screens(STEPS, past) == {fc.sig(STEPS): {"splash": STEPS["splash"], "home": STEPS["home"]},
                                           other: {"splash": "SplashScreen", "home": "OldHomeScreen"}}
    assert fc.reread_due(store, STEPS, TODAY, NOW, AFTER) == [TODAY - timedelta(days=3)]              # (no past given)
    assert fc.reread_due(store, STEPS, TODAY, NOW, AFTER, past) == [TODAY - timedelta(days=3), TODAY - timedelta(days=4)]
    ga, tally = AltGa(), {}
    old6 = dict(store["days"][k(6)])
    fc.step_app(ga, store, STEPS, TODAY, NOW, TODAY - timedelta(days=6), tally=tally, after=AFTER, past=past)
    rec = store["days"][k(4)]
    assert rec["hv"] == 2 and rec["sg"] == fc.sig({"splash": "SplashScreen", "home": "OldHomeScreen"}, AFTER)
    used = {b["dateRanges"][0]["startDate"]: b["funnel"]["steps"][1]["filterExpression"] for b in ga.bodies}
    assert used[k(4)] == gf._screen("SplashScreen") and used[k(3)] == gf._screen(STEPS["splash"])
    assert store["days"][k(6)] == old6 and k(6) not in used


def test_the_re_reads_stop_at_the_token_cap_of_the_run(monkeypatch):
    monkeypatch.setattr(fc, "RE_TOKENS", 300)
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": _old_days()}
    ga, tally = AltGa(), {}
    fc.step_app(ga, store, STEPS, TODAY, NOW, TODAY - timedelta(days=12), tally=tally, after=AFTER)
    assert ga.tok == 6 * 59 and tally["rehome"] == 3                    # 2 calls a day: 118, 236, 354 ≥ 300 → stop
    assert [k for k, v in store["days"].items() if v.get("hv")] == [(TODAY - timedelta(days=3 + i)).isoformat()
                                                                     for i in range(3)]       # the newest three


@pytest.mark.parametrize("quota,reads", [
    ({"tokensPerHour": {"consumed": 11000, "remaining": 29000}}, 0),            # 72.5 % of 40,000 left: under 75 %
    ({"tokensPerHour": {"consumed": 9000, "remaining": 31000}}, 10),            # 77.5 %
    ({"tokensPerProjectPerHour": {"consumed": 4000, "remaining": 10000}}, 0),   # 71 % of 14,000
    ({"tokensPerProjectPerHour": {"consumed": 3000, "remaining": 11000}}, 10),  # 78.6 %
    (None, 10)])
def test_the_re_reads_stop_under_75_percent_of_an_hourly_bucket(quota, reads):
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": _old_days()}
    ga, tally = AltGa(), {}
    ga.prop = {"quota": quota}
    fc.step_app(ga, store, STEPS, TODAY, NOW, TODAY - timedelta(days=12), tally=tally, after=AFTER)
    assert tally.get("rehome", 0) == reads


def test_a_normal_read_is_never_held_back_by_the_re_read_floor():
    store = {"days": _old_days()}                                       # the recent days are due as well
    ga = AltGa()
    ga.prop = {"quota": {"tokensPerHour": {"consumed": 30000, "remaining": 10000}}}
    fc.step_app(ga, store, STEPS, TODAY, NOW, TODAY - timedelta(days=12), tally={}, after=AFTER)
    assert _total_days(ga) == [TODAY - timedelta(days=i) for i in range(3)]       # today … 2 days back: read; no re-read


def _redo(ga, rec, day, ref=None, after=AFTER, store=None):
    """One re-read of `day` (stored as `rec`) through step_reread."""
    store, tally = store or {"days": {day.isoformat(): rec}}, {}
    did = fc.step_reread(ga, store, STEPS, [day], {}, set(), TODAY, "2026-10-20T06:00:00Z", after, ref, tally)
    return store["days"][day.isoformat()], did, tally


def test_a_re_read_GA4_cannot_answer_keeps_the_stored_day_and_never_holds_it():
    d = TODAY - timedelta(days=5)
    old = _old_rec()
    for ga in (AltGa(empty=[d]),                                         # its funnel empty (a young day: not stored)
               AltGa(nocc=[d]),                                          # its report names no country
               AltGa(shrink={d: 0.1}),                                   # first opens collapsed to a tenth
               AltGa(data={"C00": (100, 90, 85, 10, 6, 2, 1, 0, 0)}, shrink={d: 0.3})):
        rec, did, tally = _redo(ga, dict(old), d)
        assert did and tally == {"rehome": 1}
        assert rec == dict(old, rs=1, rsat="2026-10-20T06:00:00Z") and "ho" not in rec and "hv" not in rec
    gone = TODAY - timedelta(days=fc.AT_RISK_DAYS + 5)                    # old enough for the "gone" record: not stored either
    rec, did, tally = _redo(AltGa(empty=[gone]), _old_rec(rs=1), gone)
    assert rec == dict(_old_rec(), rs=2, rsat="2026-10-20T06:00:00Z") and not fc.is_gone(rec)


def test_a_re_read_that_would_be_short_where_the_stored_day_was_not_keeps_it():
    d = TODAY - timedelta(days=5)
    ref = {d.isoformat(): 320}                                           # the main store counted 320: 150 first opens < half
    rec, _, _ = _redo(AltGa(), _old_rec(170), d, ref)                    # (170 stored: whole, and 150 is no collapse of it)
    assert fc.is_short(rec, 320) is False and rec["rs"] == 1 and "hv" not in rec
    rec, _, _ = _redo(AltGa(), _old_rec(fo=120, ho=1), d, ref)           # a day that was short already may be replaced
    assert rec["hv"] == gf.HOME_V and "ho" not in rec and "rs" not in rec


def test_any_other_re_read_answer_replaces_the_day():
    d = TODAY - timedelta(days=5)
    rec, did, tally = _redo(AltGa(), _old_rec(rs=1, rsat="2026-10-19T00:00:00Z"), d)
    assert did and tally == {"rehome": 1} and "rs" not in rec and "rsat" not in rec
    assert rec["hv"] == gf.HOME_V and rec["sg"] == fc.sig(STEPS, AFTER) and rec["t"] == [150, 135, 120]
    # (a day GA4 holds fewer first opens for, within noise of half: not collapsed)
    rec, _, _ = _redo(AltGa(shrink={d: 0.6}), _old_rec(), d)
    assert rec["hv"] == gf.HOME_V


def test_is_short_on_a_home_v2_record_looks_at_first_opens_and_splash_only():
    base = {"c": {"C00": [100, 100, 10]}, "t": [100, 100, 60], "fin": True, "at": "t"}
    assert fc.is_short(base, None)                                       # the old method: Home 50 of 60 in no named country
    assert not fc.is_short(dict(base, hv=gf.HOME_V), None)               # HOME_V 2: a country's Home is clamped by itself
    assert fc.is_short({"c": {"C00": [100, 50, 10]}, "t": [100, 100, 60], "fin": True, "hv": gf.HOME_V}, None)   # splash
    assert fc.is_short({"c": {"C00": [50, 50, 10]}, "t": [100, 100, 60], "fin": True, "hv": gf.HOME_V}, None)    # first opens
    assert fc.is_short(dict(base, hv=gf.HOME_V, ho=1), None)             # held: short whatever its numbers


def test_an_app_without_step_screens_is_read_and_stored_as_before():
    store = {"recent_at": "2026-10-20T05:00:00Z", "days": _old_days()}
    before = {k: dict(v) for k, v in store["days"].items()}
    ga = AltGa()
    assert fc.step_app(ga, store, STEPS, TODAY, NOW, TODAY - timedelta(days=12), tally={}, after=[]) == "fresh"
    assert ga.calls == 0 and store["days"] == before                     # nothing to re-read, nothing touched
    store.pop("recent_at")
    fc.step_app(ga, store, STEPS, TODAY, NOW, TODAY - timedelta(days=12), tally={})
    assert all(len(b["funnel"]["steps"]) == 3 for b in ga.bodies) and ga.calls == 3 * 2   # today … 2 days back, 3-step funnels
    assert {k: v for k, v in store["days"].items() if k not in {(TODAY - timedelta(days=i)).isoformat() for i in range(3)}} == before
    assert store["days"][TODAY.isoformat()]["sg"] == fc.sig(STEPS)


def test_refresh_all_hands_the_main_stores_step_screens_down(tmp_path, monkeypatch):
    import os
    from admob_iq.db import write_json_gz_stable
    from admob_iq.fetch import ga4_uninstall as gu
    seen = {}
    monkeypatch.setattr(fc, "step_app", lambda ga, store, steps, today, now, first=None, **k:
                        seen.update(k) or "fresh")
    monkeypatch.setattr(gf, "App", lambda tok, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS:
                        type("A", (), {"calls": 0, "tok": 0, "property_id": pid})())
    monkeypatch.setattr(fc.ga4, "access_token", lambda *a: "tok")
    monkeypatch.setattr(fc.ga4_probe, "owner_tokens", lambda env: ([("o", "rt")], None))
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": {"pkg.a": {
        "property_id": "P1", "stream_id": "s", "owner": "o"}}}, "tz": {}})
    cfg, apps = {"client_id": "c", "client_secret": "s", "refresh_tokens": "x"}, [{"app_id": "ca-app-pub-0~a", "package": "pkg.a"}]
    os.makedirs(os.path.join(str(tmp_path), fc.DIR))
    for steps, after in ((dict(STEPS, language="LangScreen"), ["LangScreen"]), (STEPS, [])):
        main = {"v": gf.STORE_V, "app_id": "ca-app-pub-0~a", "steps": steps, "time_zone": "UTC", "days": {"2026-10-01": {"first_open": 9}}}
        write_json_gz_stable(gf.store_path(str(tmp_path), "ca-app-pub-0~a"), main)
        fc.refresh_all(cfg, str(tmp_path), apps, now=NOW, workers=1)
        assert seen["after"] == after and seen["past"] is None
    main["steps_changed"] = [{"at": "2026-10-10", "from": {"splash": "S0", "home": "H0"}}]     # the screens of earlier picks
    write_json_gz_stable(gf.store_path(str(tmp_path), "ca-app-pub-0~a"), main)
    fc.refresh_all(cfg, str(tmp_path), apps, now=NOW, workers=1)
    assert seen["past"] == main["steps_changed"]
    main["after"] = ["A", "B"]                                           # the union the main store grew wins
    write_json_gz_stable(gf.store_path(str(tmp_path), "ca-app-pub-0~a"), main)
    fc.refresh_all(cfg, str(tmp_path), apps, now=NOW, workers=1)
    assert seen["after"] == ["A", "B"]


def test_refresh_all_counts_the_clamped_homes_of_its_own_stage_and_names_them_in_the_line(tmp_path, monkeypatch):
    import os
    from admob_iq.db import write_json_gz_stable
    from admob_iq.fetch import ga4_uninstall as gu
    clamp = {"home1": 5, "step1": 9}                                     # a country row GA4 left a step out of: Home < 0

    def step(ga, store, steps, today, now, first=None, **k):
        gf.final_home(clamp)
        return "fresh"
    monkeypatch.setattr(fc, "step_app", step)
    monkeypatch.setattr(gf, "App", lambda tok, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS:
                        type("A", (), {"calls": 0, "tok": 0, "property_id": pid})())
    monkeypatch.setattr(fc.ga4, "access_token", lambda *a: "tok")
    monkeypatch.setattr(fc.ga4_probe, "owner_tokens", lambda env: ([("o", "rt")], None))
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": {"pkg.a": {
        "property_id": "P1", "stream_id": "s", "owner": "o"}}}, "tz": {}})
    cfg, apps = {"client_id": "c", "client_secret": "s", "refresh_tokens": "x"}, [{"app_id": "ca-app-pub-0~a", "package": "pkg.a"}]
    os.makedirs(os.path.join(str(tmp_path), fc.DIR))
    main = {"v": gf.STORE_V, "app_id": "ca-app-pub-0~a", "steps": STEPS, "time_zone": "UTC", "days": {"2026-10-01": {"first_open": 9}}}
    write_json_gz_stable(gf.store_path(str(tmp_path), "ca-app-pub-0~a"), main)
    gf._CLAMPS[0] = 5                                                    # (another stage's count is not this stage's)
    out = fc.refresh_all(cfg, str(tmp_path), apps, now=NOW, workers=1)
    assert out["counts"]["clamped"] == 1 and fc.log_line(out).endswith("old method left 0, clamped 1")
    assert "clamped" not in fc.log_line({"counts": dict.fromkeys(fc.COUNTS, 0)})


def test_log_line_names_the_home_re_read_counts_only():
    line = fc.log_line({"counts": dict(dict.fromkeys(fc.COUNTS, 0), rehome=7, old=9)})
    assert line.endswith("tokens 0, home re-read 7, old method left 9")
