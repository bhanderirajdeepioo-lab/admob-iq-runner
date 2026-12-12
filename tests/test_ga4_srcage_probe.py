"""The revenue by source × age probe: ages, the odd buckets, the day totals, the plan, nothing private in the log."""
from datetime import date, datetime, timezone

from admob_iq.fetch import ga4_srcage_probe as p

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
U = {"key": "k1", "tz": "Etc/GMT", "history_start": "2026-11-01", "property_id": "1", "stream_id": "2", "owner": ""}


def row(ch, fsd, rev, ses):
    return {p.CHN: ch, p.FSD: fsd, "totalRevenue": rev, "sessions": ses}


def test_ages_and_odd_buckets():
    d = date(2026, 12, 1)
    assert [p.age_of(d, x) for x in ("20261201", "20261130", "20251201")] == [0, 1, 365]
    assert [p.age_of(d, x) for x in ("20261202", "19780101", "(other)", "(not set)", None, "20261399")] == [
        "after", "old", "other", "unset", "unset", "unset"]


def test_a_day_adds_up_by_age_and_by_channel():
    out = {}
    t = p.add(out, date(2026, 12, 1), [row("Direct", "20261130", 1.5, 2), row("Direct", "(other)", 2, 1),
                                       row("Cross-network", "20261201", 4, 3)])
    p.add(out, date(2026, 12, 2), [row("Direct", "20261201", 0.5, 1)])
    assert t == {"Direct": [3.5, 3.0], "Cross-network": [4.0, 3.0]}
    assert out == {"2026-12": {"Direct": {1: [2.0, 3.0], "other": [2.0, 1.0]}, "Cross-network": {0: [4.0, 3.0]}}}
    assert p.pack(out["2026-12"]["Direct"]) == {"1": [2.0, 3], "other": [2.0, 1]}


def test_days_start_at_from_or_the_history_and_end_settled():
    ds = p.day_list(U, NOW)
    assert ds[0] == date(2026, 11, 1) and ds[-1] < date(2026, 12, 12) and len(ds) == (ds[-1] - ds[0]).days + 1
    assert p.day_list(U, NOW, "2026-11-20")[0] == date(2026, 11, 20)
    assert p.day_list(dict(U, history_start=None), NOW)[0] == p.day_list(U, NOW)[-1].fromordinal(
        ds[-1].toordinal() - p.DAYS + 1)


def test_one_app_reads_every_day_and_a_failed_day_is_not_complete(monkeypatch):
    class App:
        def __init__(self, *a, **k):
            self.by_kind, self.tok, self.sec = {}, 0, 0.0
    bad, seen = {"2026-12-03"}, []

    def read(ga, kind, fn, parse):
        day = date(2026, 12, 1 + len(seen))
        seen.append(day)
        if day.isoformat() in bad:
            return {"ok": False, "err": {"http": 429}}, None
        return {"ok": True, "loss": False, "rows": 1}, [row("Direct", "20261130", 1, 1)]
    monkeypatch.setattr(p.cp, "App", App)
    monkeypatch.setattr(p.cp, "_read", read)
    r = p.probe_app(None, U, "tok", NOW, {"from": "2026-12-01"})
    n = len(p.day_list(U, NOW, "2026-12-01"))
    assert len(seen) == n == len(r["day"]) and r["complete"] is False and r["day"]["2026-12-03"]["err"] == {"http": 429}
    assert sum(v[0] for v in r["m"]["2026-12"]["Direct"].values()) == n - 1
    bad.clear(), seen.clear()
    assert p.probe_app(None, U, "tok", NOW, {"from": "2026-12-01"})["complete"] is True
    assert p.probe_app(None, U, None, NOW, {})["complete"] is False


def test_the_public_line_has_counts_only():
    class R:
        calls = 3

        def elapsed(self):
            return 5
    line = p.public_lines({"secretkey": {"complete": True, "day": {"2026-12-01": {
        "ok": True, "loss": True, "smp": False, "t": {"Direct": [987654.0, 1]}}}}}, R())
    assert line == ["srcage probe: apps 1, complete 1, days 1, ok 1, loss 1, sampled 0, calls 3, 5s"]
