"""The First open Home-order probe: funnel bodies, home-event pick, per-app run, public line. Synthetic data only (public repo)."""
from datetime import date

from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_home_order_probe as hp

STEPS = {"splash": "SplashScreen", "home": "HomeScreen", "language": "LangScreen", "permission": "PermScreen"}


def _names(b):
    return [s["name"] for s in b["funnel"]["steps"]]


def test_bodies_ask_each_order_once_and_keep_the_page_funnel_windows(monkeypatch):
    monkeypatch.setattr(hp, "ROUND", 1)
    got = dict(hp.bodies(STEPS, ["x_home_made", "home_shown"], date(2026, 11, 1), date(2026, 11, 14)))
    assert list(got) == ["base", "H>language", "language>H", "H>permission", "permission>H", "onb", "onb>H", "chain", "ev>H"]
    assert got["base"]["funnelNextAction"] == {"nextActionDimension": {"name": "unifiedScreenClass"}, "limit": "5"}
    assert all("funnelNextAction" not in b for k, b in got.items() if k != "base")
    assert _names(got["H>language"]) == ["first_open", "splash", "home", "language"]
    assert _names(got["language>H"]) == ["first_open", "splash", "language", "home"]
    assert _names(got["chain"]) == ["first_open", "splash", "language", "permission", "home"]
    for b in got.values():
        st = b["funnel"]["steps"]
        assert b["funnel"]["isOpenFunnel"] is False and "withinDurationFromPriorStep" not in st[0]
        assert st[1]["withinDurationFromPriorStep"] == gf.SPLASH_WITHIN
        assert all(s["withinDurationFromPriorStep"] == gf.STEP_WITHIN for s in st[2:])
        assert b["dateRanges"] == [{"startDate": "2026-11-01", "endDate": "2026-11-14"}]
    onb = got["onb"]["funnel"]["steps"][2]["filterExpression"]["orGroup"]["expressions"]
    assert [e["funnelEventFilter"]["funnelParameterFilterExpression"]["funnelParameterFilter"]["stringFilter"]["value"]
            for e in onb] == ["LangScreen", "PermScreen"]
    ev = got["ev>H"]["funnel"]["steps"][2]["filterExpression"]["orGroup"]["expressions"]
    assert [e["funnelEventFilter"]["eventName"] for e in ev] == ["x_home_made", "home_shown"]


def test_bodies_without_extra_steps_or_events_ask_the_base_only(monkeypatch):
    monkeypatch.setattr(hp, "ROUND", 1)
    got = hp.bodies({"splash": "S", "home": "H"}, [], date(2026, 11, 1), date(2026, 11, 14))
    assert [k for k, _ in got] == ["base"]
    one = dict(hp.bodies({"splash": "S", "home": "H", "intro": "I"}, ["h1"], date(2026, 11, 1), date(2026, 11, 14)))
    assert list(one) == ["base", "H>intro", "intro>H", "onb", "onb>H", "ev>H"]      # one extra step: no chain
    assert "orGroup" not in one["onb"]["funnel"]["steps"][2]["filterExpression"]
    assert one["ev>H"]["funnel"]["steps"][2]["filterExpression"] == {"funnelEventFilter": {"eventName": "h1"}}


def test_home_events_keep_the_apps_own_home_events_and_drop_ads_and_caller_id():
    rows = [{"eventName": n, "activeUsers": str(u)} for n, u in (
        ("x_home_made", 500), ("x_home_made_2", 90), ("NATIVE_X_HOME_req", 400), ("CallerCadHomeShown", 300),
        ("home_inter_show", 200), ("session_start", 999), ("y_home2_made", 120), ("home_zero", 0))]
    assert hp.home_events(rows) == [["x_home_made", 500], ["y_home2_made", 120], ["x_home_made_2", 90]]
    many = [{"eventName": "home_%02d" % i, "activeUsers": "5"} for i in range(15)]
    assert len(hp.home_events(many)) == hp.EV_TOP


class FakeApp:
    """Answers every funnel with step i = 100 - 10 i users; the events report with two home events."""

    def __init__(self, token, prop_id, stream_id, prop, over=None, max_calls=0):
        self.calls, self.tok, self.bodies, self.max_calls, self.stop_at = 0, 0, [], max_calls, FakeApp.stop_at

    def report(self, body, extra=None):
        assert extra == gf.NEW_USERS
        self.calls += 1
        return [{"eventName": "x_home_made", "activeUsers": "80"}, {"eventName": "lang_done", "activeUsers": "70"}]

    def funnel(self, body):
        if self.stop_at is not None and self.calls >= self.stop_at:
            raise gf.Stop("quota")
        self.calls += 1
        self.tok += 3
        self.bodies.append(body)
        names = _names(body)
        rows = [{"dimensionValues": [{"value": "%d. %s" % (i + 1, s)}], "metricValues": [{"value": str(100 - 10 * i)}]}
                for i, s in enumerate(names)]
        return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}], "metricHeaders": [{"name": "activeUsers"}],
                                "rows": rows},
                "funnelVisualization": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": "funnelStepNextAction"}],
                                        "rows": []}}


def _store():
    return {"steps": STEPS, "property_id": "1", "stream_id": "2", "time_zone": "UTC", "app_id": "x"}


def test_probe_app_reads_each_test_and_keeps_the_counts(monkeypatch):
    monkeypatch.setattr(hp, "ROUND", 1)
    monkeypatch.setattr(gf, "App", FakeApp)
    FakeApp.stop_at = None
    r = hp.probe_app(_store(), "tok", {}, None, today_of=lambda tz: date(2026, 12, 17))
    assert r["complete"] and (r["start"], r["end"]) == ("2026-12-01", "2026-12-14")
    assert r["events"] == [["x_home_made", 80]]
    assert r["tests"]["H>language"]["n"] == {"first_open": 100, "splash": 90, "home": 80, "language": 70}
    assert r["tests"]["chain"]["n"]["home"] == 60 and "next" in r["tests"]["base"]
    assert r["calls"] == 10 and r["tokens"] == 27                  # 1 events report + 9 funnels


def test_a_stop_keeps_what_was_read_and_no_token_reads_nothing(monkeypatch):
    monkeypatch.setattr(hp, "ROUND", 1)
    monkeypatch.setattr(gf, "App", FakeApp)
    FakeApp.stop_at = 3
    r = hp.probe_app(_store(), "tok", {}, None, today_of=lambda tz: date(2026, 12, 17))
    assert r["stopped"] == "quota" and not r.get("complete") and list(r["tests"]) == ["base", "H>language"]
    assert hp.probe_app(_store(), None, {}, None)["err"] == {"type": "NoToken"}
    assert hp.probe_app(dict(_store(), steps={"home": "H"}), "tok", {}, None)["err"] == {"type": "NoSteps"}


def test_the_public_line_is_counts_only():
    apps = {"ca-app-pub-1~2": {"package": "com.example.secret", "complete": True, "calls": 9, "tokens": 30,
                               "tests": {"base": {"n": {"home": 123456}}, "x": {"err": {"type": "HTTPError"}}}}}
    line = hp.public_line(hp.counts(apps))
    assert line == ("home order probe: apps 1, complete 1, stopped 0, errors 0, test errors 1, calls 9, tokens 30")
    assert "secret" not in line and "123456" not in line and "ca-app-pub" not in line


# ── round 2: the alternating funnel ─────────────────────────────────────────────────────────────────────────────────
def test_round_2_asks_the_base_and_one_alternating_funnel_per_window():
    got = dict(hp.bodies(STEPS, ["x_home_made"], date(2026, 11, 1), date(2026, 11, 14)))
    assert list(got) == ["base", "alt300", "alt3600"]
    for w, name in (("300s", "alt300"), ("3600s", "alt3600")):
        st = got[name]["funnel"]["steps"]
        assert [s["name"] for s in st] == ["first_open", "splash", "home1", "step1", "home2", "step2", "home3", "step3",
                                           "home4"]
        assert [s.get("withinDurationFromPriorStep") for s in st] == [None, gf.SPLASH_WITHIN] + [gf.STEP_WITHIN, w] * 3 + [
            gf.STEP_WITHIN]
        anyx = st[3]["filterExpression"]["orGroup"]["expressions"]
        assert [e["funnelEventFilter"]["funnelParameterFilterExpression"]["funnelParameterFilter"]["stringFilter"]["value"]
                for e in anyx] == ["LangScreen", "PermScreen"]
        assert st[3]["filterExpression"] == st[5]["filterExpression"] == st[7]["filterExpression"]
        assert all(s["filterExpression"] == gf._screen("HomeScreen") for s in st[2::2])
    assert [k for k, _ in hp.bodies({"splash": "S", "home": "H"}, [], date(2026, 11, 1), date(2026, 11, 14))] == ["base"]


def _deepest(seq):
    """A user's screens after the Splash ('H' / 'x') → how far the alternating funnel H, x, H, x, H, x, H gets them."""
    want, k = "H", 0
    for c in seq:
        if k < 7 and c == want:
            k, want = k + 1, ("x" if want == "H" else "H")
    return k


def test_the_probe_uses_the_shared_final_home_which_counts_the_users_whose_last_screen_is_the_home():
    assert not hasattr(hp, "final_home")                     # (no copy of its own: ga4_firstopen.final_home)
    users = {"H": 30, "xH": 20, "Hx": 9, "HxH": 15, "HxHxH": 4, "HxHx": 3, "x": 7, "": 5, "xHx": 2, "HHxxH": 1,
             "HxHxHxH": 2, "HxHxHx": 1}
    n = {"home1": 0, "step1": 0, "home2": 0, "step2": 0, "home3": 0, "step3": 0, "home4": 0}
    names = list(n)
    for seq, c in users.items():
        for i in range(_deepest(seq)):
            n[names[i]] += c
    want = sum(c for seq, c in users.items() if seq.endswith("H"))
    assert gf.final_home(n) == want == 30 + 20 + 15 + 4 + 1 + 2
    assert gf.final_home({"home1": 10, "step1": 14}) == 0                          # (kam data) never below 0
    assert gf.final_home({"home1": 10, "step1": 0, "home2": 9, "step2": 0}) == 10   # never above the first Home
