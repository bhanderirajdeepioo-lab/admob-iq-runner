"""The one-off first-screen probe (ga4_entry_probe): every read kept per app, one failing read never stops the others,
a property that must stop ends the app's reads, and the public log line carries counts only."""
from datetime import datetime

from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_entry_probe as ep

UNIT = {"package": "p.one", "property_id": "1", "stream_id": "2", "app_ids": ["a"], "tz": "UTC"}
TABLE = {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": "unifiedScreenClass"}],
         "metricHeaders": [{"name": "activeUsers"}],
         "rows": [{"dimensionValues": [{"value": "2. screen"}, {"value": "BootScreenActivity"}],
                   "metricValues": [{"value": "90"}]}]}


class Fake:
    calls, stop_at, fail = 0, None, ()

    def __init__(self, *a):
        self.bodies = []

    def report(self, body, event=None, extra=None):
        Fake.calls += 1
        if Fake.calls == Fake.stop_at:
            raise pr.Stop("quota_low")
        if event in Fake.fail:
            raise RuntimeError("HTTP 400 bad")
        return [{"unifiedScreenClass": "BootScreenActivity", "x": event, "new": bool(extra)}]

    def funnel(self, body):
        Fake.calls += 1
        assert body["dateRanges"][0]["endDate"] == "2026-12-15"
        return {"funnelTable": TABLE, "funnelVisualization": TABLE}


def _run(monkeypatch, **kw):
    monkeypatch.setattr(ep, "App", Fake)
    Fake.calls, Fake.stop_at, Fake.fail = 0, kw.get("stop_at"), kw.get("fail", ())
    return ep.probe_unit(pr.Run(), UNIT, "tok", pr.new_prop(), now=datetime(2026, 12, 15, 9))


def test_every_read_is_kept_and_one_failing_read_never_stops_the_rest(monkeypatch):
    r = _run(monkeypatch, fail=("first_open",))
    assert r["complete"] and r["A"]["err"]
    assert r["B"][0]["new"] and r["E"][0]["x"] == "screen_view"
    assert r["C"]["viz"]["rows"][0] == [["2. screen", "BootScreenActivity"], ["90"]]
    assert r["D"]["table"]["dims"] == ["funnelStepName", "unifiedScreenClass"]


def test_a_property_that_must_stop_ends_the_apps_reads(monkeypatch):
    r = _run(monkeypatch, stop_at=2)
    assert not r["complete"] and r["stopped"] == "quota_low" and "A" in r and "C" not in r


def test_the_public_line_is_counts_only():
    c = ep.counts({"p.one": {"complete": True, "A": {"err": "x"}, "calls": 5}, "p.two": {"complete": False}})
    assert c == {"apps": 2, "complete": 1, "test_errors": 1, "calls": 5}
