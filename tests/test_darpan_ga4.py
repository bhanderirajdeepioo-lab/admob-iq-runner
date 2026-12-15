"""Darpan GA4 day totals (admob_iq.fetch.darpan_ga4) — offline with fakes (SYNTHETIC ids, packages and money): the plain
day total per stream in USD, the whole property per stream with its flags, a failing read kept as its error while the
rest go on, a property GA4 refuses (rate or server error) read no more, the time budget, the range input, and a public
log of stage words only."""
import json

import pytest

from admob_iq import ga4_probe
from admob_iq.fetch import darpan_ga4 as dg
from admob_iq.fetch import ga4

ENV = {"GA4_CLIENT_ID": "cid", "GA4_CLIENT_SECRET": "sec",
       "GA4_REFRESH_TOKENS": json.dumps({"owner@example.com": "rt-1"})}
STREAMS = [{"property_id": "1001", "stream_id": "501", "package": "com.example.one", "owner": "owner@example.com"},
           {"property_id": "1001", "stream_id": "502", "package": "com.example.two", "owner": "owner@example.com"},
           {"property_id": "1002", "stream_id": "601", "package": "com.example.three", "owner": "owner@example.com"}]


def _table(dims, rows, meta=None):
    return {"dimensionHeaders": [{"name": d} for d in dims], "metricHeaders": [{"name": "totalAdRevenue"}],
            "rows": [{"dimensionValues": [{"value": v} for v in r[:-1]], "metricValues": [{"value": r[-1]}]}
                     for r in rows], "rowCount": len(rows), "metadata": meta or {}}


def stub(monkeypatch, fail_stream=None, fail_prop=None, stream_err="HTTP 500: INTERNAL",
         prop_err="HTTP 403: PERMISSION_DENIED"):
    monkeypatch.setattr(ga4, "_sleep", lambda s: None)
    monkeypatch.setattr(ga4_probe, "discover_owners", lambda cid, sec, tokens, paging: (
        [{"owner": "owner@example.com", "ok": True, "properties": 2}],
        [{"property_id": "1001", "display_name": "Prop one"}, {"property_id": "1002", "display_name": "Prop two"}],
        {"1001": [("owner@example.com", "tok")], "1002": [("owner@example.com", "tok")]}))
    monkeypatch.setattr(ga4_probe, "list_streams", lambda props, readers, paging: (
        [dict(s) for s in STREAMS], {"1001": "tok", "1002": "tok"}, {}, {}))
    monkeypatch.setattr(ga4, "property_meta", lambda tok, pid: {"time_zone": "Etc/GMT", "currency": "USD"})
    calls = []

    def call(method, url, token, body=None, params=None):
        calls.append(body)
        if url.split("/properties/")[1].split(":")[0] == fail_prop:
            raise RuntimeError(prop_err)
        if [d["name"] for d in body["dimensions"]] == ["date", "streamId"]:
            return _table(["date", "streamId"], [("20261201", "501", "1.5"), ("20261201", "502", "0.25"),
                                                 ("20261202", "501", "2")],
                          {"dataLossFromOtherRow": "/properties/1002:" in url})
        sid = body["dimensionFilter"]["andGroup"]["expressions"][1]["filter"]["stringFilter"]["value"]
        if sid == fail_stream:
            raise RuntimeError(stream_err)
        return _table(["date"], [("20261201", "1.5"), ("20261202", "2")], {"subjectToThresholding": sid == "601"})

    monkeypatch.setattr(ga4, "_call", call)
    return calls


def test_plain_day_totals_per_stream_and_per_property(monkeypatch):
    calls = stub(monkeypatch)
    rep, why = dg.run(dict(ENV, DARPAN_DAYS="30"))
    assert why is None and (rep["start"], rep["end"]) == ("29daysAgo", "today")
    a = {s["stream_id"]: s for s in rep["streams"]}
    assert a["501"]["days"] == {"2026-12-01": 1.5, "2026-12-02": 2} and a["501"]["package"] == "com.example.one"
    assert a["601"]["thresholded"] and "thresholded" not in a["501"]
    p = rep["props"]["1001"]
    assert p["by_stream"] == {"501": {"2026-12-01": 1.5, "2026-12-02": 2}, "502": {"2026-12-01": 0.25}}
    assert (p["name"], p["time_zone"], p["currency"]) == ("Prop one", "Etc/GMT", "USD")
    assert rep["props"]["1002"]["other_loss"] and "other_loss" not in p
    plain = [c for c in calls if [d["name"] for d in c["dimensions"]] == ["date"]]
    assert len(plain) == 3 and all(c["metrics"] == [{"name": "totalAdRevenue"}] for c in plain)
    assert len([c for c in calls if "dimensionFilter" not in c]) == 2       # one unfiltered read per property
    assert all(c["currencyCode"] == "USD" for c in calls)                   # money in USD whatever the property's
    assert dg.status(rep) == "ok"


def test_a_failing_read_is_kept_and_the_rest_go_on(monkeypatch):
    stub(monkeypatch, fail_stream="502", fail_prop="1002")
    rep, _ = dg.run(ENV)
    a = {s["stream_id"]: s for s in rep["streams"]}
    assert "INTERNAL" in a["502"]["error"] and a["501"]["days"]
    assert "PERMISSION_DENIED" in rep["props"]["1002"]["error"] and "PERMISSION_DENIED" in a["601"]["error"]
    assert dg.status(rep) == "partial"


def test_a_property_ga4_refuses_is_read_no_more(monkeypatch):
    calls = stub(monkeypatch, fail_stream="501", stream_err="HTTP 429: RESOURCE_EXHAUSTED")
    rep, _ = dg.run(ENV)
    a = {s["stream_id"]: s for s in rep["streams"]}
    assert "RESOURCE_EXHAUSTED" in a["501"]["error"] and a["502"]["error"] == dg.HELD
    assert a["601"]["days"]                                                 # another property goes on
    assert not any("dimensionFilter" in c and "502" in json.dumps(c["dimensionFilter"]) for c in calls)


def test_a_server_error_on_the_property_read_holds_its_streams(monkeypatch):
    calls = stub(monkeypatch, fail_prop="1001", prop_err="HTTP 503: UNAVAILABLE")
    rep, _ = dg.run(ENV)
    a = {s["stream_id"]: s for s in rep["streams"]}
    assert "UNAVAILABLE" in rep["props"]["1001"]["error"] and a["501"]["error"] == a["502"]["error"] == dg.HELD
    sids = [c["dimensionFilter"]["andGroup"]["expressions"][1]["filter"]["stringFilter"]["value"]
            for c in calls if "dimensionFilter" in c]
    assert sids == ["601"] and a["601"]["days"]                            # only the other property is read


def test_the_time_budget_skips_and_says_so(monkeypatch):
    stub(monkeypatch)
    ticks = iter(range(0, 10000, 100))
    rep, _ = dg.run(ENV, clock=lambda: next(ticks), budget=250)
    assert all(s["error"] == "skipped: time budget" for s in rep["streams"])
    assert all("by_stream" in p for p in rep["props"].values()) and dg.status(rep) == "partial"


def test_the_range_input():
    assert dg.days_back({}) == dg.DAYS and dg.days_back({"DARPAN_DAYS": "x"}) == dg.DAYS
    assert dg.days_back({"DARPAN_DAYS": "0"}) == 1 and dg.days_back({"DARPAN_DAYS": "999999"}) == dg.MAX_DAYS
    assert dg._iso("20261201") == "2026-12-01" and dg._iso("(other)") == "(other)"


def test_no_secrets_no_run():
    assert dg.run({}) == (None, "GA4 client or refresh tokens missing")


def test_public_log_is_stage_words_only(monkeypatch, capsys):
    stub(monkeypatch)
    put = {}
    monkeypatch.setattr(dg, "write_private", lambda path, text, msg: bool(put.update({path: text})) or True)
    dg.main(ENV)
    out = capsys.readouterr().out
    assert out.splitlines() == ["darpan ga4: sign-in ok", "darpan ga4: read ok", "darpan ga4: written"]
    for private in ("1001", "501", "com.example", "owner@example.com", "1.5", "Prop one"):
        assert private not in out
    assert json.loads(put[dg.OUT_PATH])["streams"][0]["days"]


def test_a_failed_write_exits(monkeypatch):
    stub(monkeypatch)
    monkeypatch.setattr(dg, "write_private", lambda path, text, msg: False)
    with pytest.raises(SystemExit):
        dg.main(ENV)
