"""🆕 First open — the hourly fetch (admob_iq.fetch.ga4_firstopen), offline with a fake GA4 and made-up apps / screens /
numbers: the screens it picks, the strict funnels it asks (and only for the steps an app has), the one-time backfill (in
15-day chunks, resumed after a stop), the recent refresh every 6 hours, the store kept for good, and a counts-only line."""
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone

from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc

NOW = datetime(2026, 10, 13, 6, 0, tzinfo=timezone.utc)
TODAY = date(2026, 10, 13)


class FakeGA:
    """Answers discovery and every funnel: first_open 100, splash 90, step 60 (home_any 61) on each day asked."""

    def __init__(self, stop_after=None):
        self.calls, self.asked, self.stop_after, self.tok = 0, [], stop_after, 0

    def report_all(self, body, event=None, events=None, extra=None):
        self.calls += 1
        self.asked.append(("disc", body, event, extra))
        return [{"unifiedScreenClass": c, "activeUsers": n} for c, n in
                [("MainActivity", 80), ("SplashActivity", 100), ("LanguageActivity", 70), ("CallerCadHomeActivity", 99)]]

    def funnel(self, body):
        if self.stop_after is not None and self.calls >= self.stop_after:
            raise gf.Stop("calls")
        self.calls += 1
        self.asked.append(("funnel", body))
        a = date.fromisoformat(body["dateRanges"][0]["startDate"]); b = date.fromisoformat(body["dateRanges"][0]["endDate"])
        anyt = "withinDurationFromPriorStep" not in body["funnel"]["steps"][1]
        rows = []
        d = a
        while d <= b:
            k = d.strftime("%Y%m%d")
            for i, (n, v) in enumerate((("first_open", 100), ("splash", 90 if not anyt else 92), ("step", 60 if not anyt else 61))):
                rows.append({"dimensionValues": [{"value": "%d. %s" % (i + 1, n)}, {"value": k}], "metricValues": [{"value": str(v)}]})
            d += timedelta(days=1)
        return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": "date"}],
                                "metricHeaders": [{"name": "activeUsers"}], "rows": rows}}


def test_screens_backfill_and_recent_refresh():
    ga, store = FakeGA(), {"v": gf.STORE_V}
    hs = date(2026, 9, 1)
    assert gf.step_app(ga, store, TODAY, hs, NOW) == "fetched"
    assert store["steps"] == {"home": "MainActivity", "splash": "SplashActivity", "language": "LanguageActivity"}
    disc = [x for x in ga.asked if x[0] == "disc"][0]
    assert disc[2] == "screen_view" and disc[3][0]["filter"]["fieldName"] == "newVsReturning"     # first sessions
    days = store["days"]
    assert min(days) == "2026-09-01" and max(days) == "2026-10-13" and len(days) == 43                 # from the history start
    sg = fc.sig(store["steps"], ["LanguageActivity"])
    assert days["2026-10-01"] == {"first_open": 100, "splash": 90, "home": 60, "splash_any": 92, "home_any": 61, "language": 60,
                                  "h1": 60, "ha1": 61, "hv": gf.HOME_V, "sg": sg}          # the Home method on every record
    funnels = [x[1] for x in ga.asked if x[0] == "funnel"]
    assert [len(f["funnel"]["steps"]) for f in funnels[:3]] == [9, 9, 3]            # Home funnels alternate; Language: as before
    assert all(f["funnel"]["isOpenFunnel"] is False for f in funnels) and all(f["funnelBreakdown"]["limit"] == "15" for f in funnels)
    assert len(funnels) == 3 * 3                       # (backfill 2 chunks + recent 1) × (home, home_any, language)
    assert store["backfill"] == {"from": "2026-09-01", "next": "2026-09-29", "done": True}
    ga2 = FakeGA()
    assert gf.step_app(ga2, store, TODAY, hs, NOW + timedelta(hours=2)) == "fresh" and ga2.calls == 0   # nothing due
    assert gf.step_app(ga2, store, TODAY, hs, NOW + timedelta(hours=7)) == "fetched" and ga2.calls == 3   # recent again


def test_backfill_goes_back_at_most_120_days_and_resumes_after_a_stop():
    ga, store = FakeGA(stop_after=1 + 3 * 2), {"v": gf.STORE_V}       # discovery + 2 chunks, then the call cap
    try:
        gf.step_app(ga, store, TODAY, date(2023, 1, 1), NOW)
        raise AssertionError("no stop")
    except gf.Stop:
        pass
    assert store["backfill"]["from"] == (TODAY - timedelta(days=120)).isoformat() and not store["backfill"].get("done")
    nxt = store["backfill"]["next"]
    assert nxt == (TODAY - timedelta(days=120) + timedelta(days=30)).isoformat()
    ga2 = FakeGA()
    assert gf.step_app(ga2, store, TODAY, date(2023, 1, 1), NOW) == "fetched" and store["backfill"]["done"]
    first = [x[1] for x in ga2.asked if x[0] == "funnel"][0]
    assert first["dateRanges"][0]["startDate"] == nxt                  # went on where it stopped


def test_a_step_nobody_reached_is_zero_not_missing():
    class NoIntro(FakeGA):
        def funnel(self, body):
            j = super().funnel(body)
            j["funnelTable"]["rows"] = [r for r in j["funnelTable"]["rows"] if not r["dimensionValues"][0]["value"].startswith("3.")]
            return j
    days = gf.read_chunk(NoIntro(), {"splash": "S", "home": "H", "intro": "I"}, date(2026, 10, 1), date(2026, 10, 2))
    assert days["2026-10-01"] == {"first_open": 100, "splash": 90, "home": 0, "splash_any": 92, "home_any": 0, "intro": 0,
                                  "h1": 0, "ha1": 0, "hv": gf.HOME_V, "sg": fc.sig({"splash": "S", "home": "H"}, None)}


def test_an_empty_chunk_costs_one_call():
    class Empty(FakeGA):
        def funnel(self, body):
            j = super().funnel(body)
            j["funnelTable"]["rows"] = []
            return j
    ga = Empty()
    assert gf.read_chunk(ga, {"splash": "S", "home": "H", "language": "L", "intro": "I"}, date(2026, 6, 1), date(2026, 6, 15)) == {}
    assert ga.calls == 1


def test_sampling_is_kept_per_day():
    class Sampled(FakeGA):
        def funnel(self, body):
            j = super().funnel(body)
            if "withinDurationFromPriorStep" not in body["funnel"]["steps"][1]:      # only the "any time" funnel
                j["funnelTable"]["metadata"] = {"samplingMetadatas": [{"samplesReadCount": "25", "samplingSpaceSize": "100"}]}
            return j
    days = gf.read_chunk(Sampled(), {"splash": "S", "home": "H"}, date(2026, 10, 1), date(2026, 10, 1))
    assert days["2026-10-01"]["sample"] == 0.25 and days["2026-10-01"]["home"] == 60
    assert gf.sampling({"funnelTable": {"metadata": {"samplingMetadatas": [{"samplesReadCount": "5", "samplingSpaceSize": "5"}]}}}) is None
    assert gf.sampling({}) is None


def test_no_splash_or_home_reads_no_funnel():
    class NoSteps(FakeGA):
        def report_all(self, body, event=None, events=None, extra=None):
            self.calls += 1
            return [{"unifiedScreenClass": "AdActivity", "activeUsers": 5}]
    ga, store = NoSteps(), {"v": gf.STORE_V}
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW) == "no_steps" and ga.calls == 1 and "days" not in store


def test_refresh_all_keeps_the_store_and_logs_counts_only(monkeypatch, tmp_path):
    data = str(tmp_path)
    route = {"property_id": "111", "stream_id": "222", "owner": "o"}
    monkeypatch.setattr(gf.gu, "load_state", lambda d: {"routes": {"by_package": {"com.example.alpha": route}}, "tz": {"111": "Asia/Kolkata"}, "fetch": {}})
    monkeypatch.setattr(gf.gaud, "_uni_meta", lambda ust, d, aid, r: {"history_start": "2026-09-20"})
    monkeypatch.setattr(gf.ga4, "access_token", lambda c, s, r: "tok")

    class A(FakeGA):
        def __init__(self, token, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS):
            super().__init__()
    monkeypatch.setattr(gf, "App", A)
    cfg = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}
    out = gf.refresh_all(cfg, data, [{"app_id": "ca-app-pub-0000000000000001~1", "package": "com.example.alpha"},
                                     {"app_id": "x~2", "package": "com.example.none"}], NOW)
    assert out["apps"] == {"ca-app-pub-0000000000000001~1": "fetched"} and out["counts"]["with_ga4"] == 1
    p = gf.store_path(data, "ca-app-pub-0000000000000001~1")
    with gzip.open(p, "rt", encoding="utf-8") as f:
        st = json.load(f)
    assert st["v"] == gf.STORE_V and st["package"] == "com.example.alpha" and min(st["days"]) == "2026-09-20"
    line = gf.log_line(out)
    assert line.startswith("ga4 first open: apps 2, with GA4 1, fetched 1") and "example" not in line and "Activity" not in line


DISC = [["(not set)", 70], ["AdActivity", 70], ["WarmupActivity", 72], ["HubHomeActivity", 71],
        ["FilesAskActivity", 68], ["SettingsHomeActivity", 22], ["LocalePickActivity", 13]]


def test_a_splash_with_its_own_name_is_the_screen_new_users_see_first():
    """Owner 15 Dec 2026: an app's first screen called e.g. "Warmup…" left its First open tab empty (no splash-like name):
    GA4's own order of first screens names it; ads, caller-ID screens and "(not set)" before it are skipped."""
    assert gf.pick_steps(DISC) == {"home": "HubHomeActivity"}                                  # names alone: none
    entry = [["(not set)", 400], ["AdActivity", 300], ["CallerCadActivity", 200], ["WarmupActivity", 150],
             ["HubHomeActivity", 9]]
    assert gf.pick_steps(DISC, entry) == {"home": "HubHomeActivity", "splash": "WarmupActivity"}


def test_no_splash_is_made_up_when_the_first_screen_is_a_step_or_the_home_is_unknown():
    assert gf.pick_steps(DISC, [["HubHomeActivity", 90], ["WarmupActivity", 5]]) == {"home": "HubHomeActivity"}
    assert "splash" not in gf.pick_steps(DISC, [["LanguagePickActivity", 90]])                  # a step's screen
    assert "splash" not in gf.pick_steps(DISC, [["(not set)", 90], ["AdActivity", 9]])           # nothing named
    odd = [["WarmupActivity", 72], ["HubBoardActivity", 71]]                              # no Home by name
    assert gf.pick_steps(odd, [["WarmupActivity", 99]]) == {"home": "WarmupActivity"}   # as before: no Splash


def test_a_splash_found_by_its_name_never_asks_the_order():
    disc = [["SplashActivity", 100], ["MainActivity", 90]]
    assert gf.pick_steps(disc, [["OtherActivity", 999]]) == gf.pick_steps(disc) == \
        {"splash": "SplashActivity", "home": "MainActivity"}


class EntryGA(FakeGA):
    """An app whose first screen has no splash-like name: discovery finds only its Home by name; the first-screen read
    (one any-screen step, first sessions only, by screen class) names "WarmupActivity"."""

    def report_all(self, body, event=None, events=None, extra=None):
        self.calls += 1
        self.asked.append(("disc", body, event, extra))
        return [{"unifiedScreenClass": c, "activeUsers": n} for c, n in DISC]

    def funnel(self, body, extra=None):
        steps = body["funnel"]["steps"]
        if len(steps) > 1:
            return super().funnel(body)
        self.calls += 1
        self.asked.append(("entry", body, extra))
        rows = [{"dimensionValues": [{"value": "1. screen"}, {"value": c}], "metricValues": [{"value": str(n)}]}
                for c, n in (("RESERVED_TOTAL", 1000), ("(not set)", 600), ("AdActivity", 500), ("WarmupActivity", 380),
                             ("HubHomeActivity", 9))]
        return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": "unifiedScreenClass"}],
                                "metricHeaders": [{"name": "activeUsers"}], "rows": rows}}


def test_the_fetch_asks_the_first_screens_only_when_no_screen_has_a_splash_like_name():
    ga, store = EntryGA(), {"v": gf.STORE_V}
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW) == "fetched"
    assert store["steps"] == {"home": "HubHomeActivity", "splash": "WarmupActivity"}
    (_, body, extra), = [x for x in ga.asked if x[0] == "entry"]
    assert extra == gf.NEW_USERS and body["funnelBreakdown"]["breakdownDimension"]["name"] == "unifiedScreenClass"
    assert body["dateRanges"] == [{"startDate": "2026-09-15", "endDate": "2026-10-13"}]          # discovery's 28 days
    assert store["days"]["2026-10-01"]["home"] == 60                                             # the funnel was read
    ga2 = FakeGA()
    gf.step_app(ga2, {"v": gf.STORE_V}, TODAY, date(2026, 9, 1), NOW)
    assert not [x for x in ga2.asked if x[0] == "entry"]                                          # a named Splash: never


def test_no_first_screen_read_when_the_home_has_no_home_like_name_either():
    class OddGA(EntryGA):
        def report_all(self, body, event=None, events=None, extra=None):
            self.calls += 1
            self.asked.append(("disc", body, event, extra))
            return [{"unifiedScreenClass": c, "activeUsers": n} for c, n in (("WarmupActivity", 72), ("HubBoardActivity", 71))]
    ga, store = OddGA(), {"v": gf.STORE_V}
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW) == "no_steps"
    assert ga.calls == 1 and "steps" not in store                                                # discovery only


def test_the_first_screen_read_keeps_the_stream_filter_and_adds_first_sessions_only():
    app = gf.App("tok", "1", "2", {})
    ex = app._funnel_body({"funnel": {}}, gf.NEW_USERS)["dimensionFilter"]["andGroup"]["expressions"]
    names = [e["filter"]["fieldName"] for e in ex]
    assert names == ["platform", "streamId", "newVsReturning"]
    assert [e["filter"]["fieldName"] for e in app._funnel_body({})["dimensionFilter"]["andGroup"]["expressions"]] == \
        ["platform", "streamId"]                                                          # every other funnel: unchanged


def test_a_launcher_called_welcome_is_the_splash_not_a_few_users_opening_a_file():
    disc = [["WelcomeActivity", 95], ["HubHomeActivity", 90], ["FileOpenRedirectActivity", 4]]
    entry = [["WelcomeActivity", 95], ["FileOpenRedirectActivity", 4], ["HubHomeActivity", 1]]
    assert gf.pick_steps(disc, entry) == {"home": "HubHomeActivity", "splash": "WelcomeActivity"}


class GapGA(FakeGA):
    """FakeGA whose funnels leave out the `gone` days — GA4 drops a day nobody opened the app."""

    def __init__(self, gone, **kw):
        super().__init__(**kw)
        self.gone = {d.replace("-", "") for d in gone}

    def funnel(self, body):
        j = super().funnel(body)
        j["funnelTable"]["rows"] = [r for r in j["funnelTable"]["rows"] if r["dimensionValues"][1]["value"] not in self.gone]
        return j


ZERO = {"first_open": 0, "splash": 0, "home": 0, "splash_any": 0, "home_any": 0, "language": 0, "hv": gf.HOME_V}


def test_a_day_nobody_opened_the_app_is_filled_with_zeros_never_made_up():
    """GA4's funnel leaves out a day nobody opened the app; the store keeps GA4's answers as they are. fill_zero_days
    (the build step's) makes such a day zeros — every field of the app's funnels — only when GA4's own daily report read
    it as nobody (zero): "last 7 days" is 7 calendar days and the page never says "funnel abhi nahi". A left-out day
    that report has users on (the funnel's days lost after a long fetch break) and days before the first or after the
    newest answered day (today: not in GA4 yet) are never made up."""
    hs = date(2026, 9, 1)
    gone = ["2026-09-01", "2026-09-10", "2026-09-20", "2026-10-05", "2026-10-12", "2026-10-13"]
    ga, store = GapGA(gone), {"v": gf.STORE_V}
    assert gf.step_app(ga, store, TODAY, hs, NOW) == "fetched"
    days = store["days"]
    assert not set(gone) & set(days) and len(days) == 37                                      # the fetch: GA4's answers
    zero = {"2026-09-01", "2026-09-10", "2026-09-15", "2026-10-05", "2026-10-12", "2026-10-13"}     # no 09-20: users
    seen = dict(days["2026-09-15"])
    assert gf.fill_zero_days(days, store["steps"], zero) == 2 and gf.fill_zero_days(days, store["steps"], zero) == 0
    assert days["2026-09-10"] == ZERO and days["2026-10-05"] == ZERO          # one in the backfill, one in the recent read
    assert "2026-09-20" not in days and days["2026-09-15"] == seen != ZERO     # never a made-up 0, a read day untouched
    assert min(days) == "2026-09-02" and max(days) == "2026-10-11" and len(days) == 39
    assert gf.zero_day({"splash": "S", "home": "H", "permission": "P"}) == {
        "first_open": 0, "splash": 0, "splash_any": 0, "home": 0, "home_any": 0, "permission": 0, "hv": gf.HOME_V}
    assert gf.fill_zero_days({}, {"splash": "S", "home": "H"}, zero) == 0
    assert gf.fill_zero_days(dict(days), store["steps"], set()) == 0                # no GA4 daily report: nothing filled
