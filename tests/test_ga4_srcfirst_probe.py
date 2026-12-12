from datetime import date, datetime, timedelta, timezone

from admob_iq.fetch import ga4_srcfirst_probe as p

NOW = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
U = {"key": "k1", "tz": "Etc/GMT", "history_start": "2026-10-20", "property_id": "1", "stream_id": "2", "owner": ""}


def test_months_cover_every_day_once():
    ds = [date(2026, 10, 20) + timedelta(days=i) for i in range(50)]
    assert p.months(ds) == [(date(2026, 10, 20), date(2026, 10, 31)), (date(2026, 11, 1), date(2026, 11, 30)),
                            (date(2026, 12, 1), date(2026, 12, 8))]


def test_one_read_a_month_and_a_failed_month_is_not_complete(monkeypatch):
    class App:
        def __init__(self, *a, **k):
            pass
    n, bad = [], []

    def read(ga, kind, fn, parse):
        n.append(1)
        if len(n) in bad:
            return {"ok": False, "err": {"http": 429}}, None
        return {"ok": True, "loss": False}, [{p.ss.CHN: "Direct", p.FIRST: "Cross-network", "totalRevenue": "1.234",
                                              "sessions": "5"}]
    monkeypatch.setattr(p.cp, "App", App)
    monkeypatch.setattr(p.cp, "_read", read)
    r = p.probe_app(None, U, "t", NOW, {})
    assert len(n) == 3 == len(r["m"]) and r["complete"] is True
    assert list(r["m"].values())[0]["rows_"] == [["Direct", "Cross-network", 1.23, 5]]
    n.clear(), bad.append(2)
    r = p.probe_app(None, U, "t", NOW, {})
    assert r["complete"] is False and list(r["m"].values())[1]["rows_"] == []
