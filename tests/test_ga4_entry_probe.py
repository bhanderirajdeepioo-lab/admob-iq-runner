"""The one-off first-screen probe (ga4_entry_probe): every read kept per app, one refused read never stops the others,
a property that must stop ends the app's reads, and the public log line carries counts only."""
from datetime import datetime

from admob_iq.fetch import ga4_d1d7_probe as pr
from admob_iq.fetch import ga4_entry_probe as ep

UNIT = {"package": "p.one", "property_id": "1", "stream_id": "2", "app_ids": ["a"], "tz": "UTC"}
TABLE = {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": "unifiedScreenClass"}],
         "metricHeaders": [{"name": "activeUsers"}],
         "rows": [{"dimensionValues": [{"value": "1. first_screen"}, {"value": "BootScreenActivity"}],
                   "metricValues": [{"value": "90"}]}]}


class Fake:
    calls, stop_at, bodies = 0, None, []

    def __init__(self, *a):
        self.calls = 0

    def _post(self, method, body):
        Fake.calls += 1
        self.calls += 1
        Fake.bodies.append(body)
        if Fake.calls == Fake.stop_at:
            raise pr.Stop("quota_low")
        if "funnelNextAction" in body:
            raise RuntimeError("HTTP 400: INVALID_ARGUMENT: not supported")
        assert method == "runFunnelReport" and body["dateRanges"][0]["endDate"] == "2026-12-15"
        return {"funnelTable": TABLE}


def _run(monkeypatch, stop_at=None):
    monkeypatch.setattr(ep, "App", Fake)
    Fake.calls, Fake.stop_at, Fake.bodies = 0, stop_at, []
    return ep.probe_unit(pr.Run(), UNIT, "tok", pr.new_prop(), now=datetime(2026, 12, 15, 9))


def test_every_read_is_kept_and_a_refused_read_never_stops_the_rest(monkeypatch):
    r = _run(monkeypatch)
    assert r["complete"] and r["C2"]["err"] == {"http": 400, "status": "INVALID_ARGUMENT"} and "not supported" in r["C2"]["msg"]
    assert r["F"]["table"]["rows"][0] == [["1. first_screen", "BootScreenActivity"], ["90"]]
    new = lambda b: any(e.get("filter", {}).get("fieldName") == "newVsReturning"
                        for e in b["dimensionFilter"]["andGroup"]["expressions"])
    assert [new(b) for b in Fake.bodies[:3]] == [True, True, False]                    # F, F2 new users only; G all


def test_a_property_that_must_stop_ends_the_apps_reads(monkeypatch):
    r = _run(monkeypatch, stop_at=2)
    assert not r["complete"] and r["stopped"] == "quota_low" and "F" in r and "G" not in r


def test_the_public_line_is_counts_only():
    c = ep.counts({"p.one": {"complete": True, "C2": {"err": "x"}, "calls": 5}, "p.two": {"complete": False}})
    assert c == {"apps": 2, "complete": 1, "test_errors": 1, "calls": 5}
