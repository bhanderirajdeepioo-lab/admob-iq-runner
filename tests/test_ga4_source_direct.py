"""💰 Revenue by source — whose money sits in the Direct row (admob_iq.fetch.ga4_source_direct, source_build.direct_split),
offline: a second instance of fetch.ga4_source on the synthetic GA4 (tests/test_ga4_paid.Server) whose every read is
held to the Direct sessions and split by the users' FIRST channel; the build's "dg" (a day's share of the Direct row, the
Display channel counted as Google Ads, a day not read yet null); and the repair of a day GA4 added to after its last read:
found by the build, read again by BOTH stores on the next run, whole in the build after it — the health line only when it
stays off. Made-up apps, channels and amounts."""
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone

from admob_iq import source_build as sb
from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_source as gs
from admob_iq.fetch import ga4_source_direct as gsx
from admob_iq.fetch import ga4_uninstall as gu
from tests.test_ga4_paid import SID, Server, refuse, serve

NOW = datetime(2026, 11, 2, 6, 0, tzinfo=timezone.utc)
TODAY = date(2026, 11, 2)
HS = TODAY - timedelta(days=40)
OLD = (TODAY - timedelta(days=20)).isoformat()          # a final day: neither store refreshes it any more
AID = "x~1"
APPS = [{"app_id": AID, "package": "com.example.alpha"}]
CFG = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}
# session channel → {first channel: sessions} (revenue = $0.10 a session)
ROWS = {"Cross-network": {"Cross-network": 900}, "Organic Search": {"Organic Search": 50, "Cross-network": 10},
        "Direct": {"Cross-network": 600, "Paid Search": 80, "Display": 20, "Direct": 250, "Organic Search": 50}}


def _rows(extra=None):
    """One app's days HS … TODAY; extra: {day: more sessions of Direct × Cross-network} (GA4 added to the day)."""
    out, d = [], HS
    while d <= TODAY:
        for ses, firsts in ROWS.items():
            for first, n in firsts.items():
                if ses == "Direct" and first == "Cross-network":
                    n += (extra or {}).get(d.isoformat(), 0)
                out.append({"date": d.strftime("%Y%m%d"), "sessionDefaultChannelGroup": ses,
                            "firstUserDefaultChannelGroup": first, "platform": "Android", "streamId": SID, "sessions": n,
                            "activeUsers": n // 2, "totalAdRevenue": n * 100_000, "totalRevenue": n / 10})
        d += timedelta(days=1)
    return out


def _ga4(monkeypatch, extra=None):
    srv = Server(_rows(extra))
    serve(monkeypatch, srv)
    monkeypatch.setattr(gu, "load_state", lambda d: {"routes": {"by_package": {
        "com.example.alpha": {"property_id": "111", "stream_id": SID, "owner": "o"}}}, "tz": {"111": "UTC"}, "fetch": {}})
    monkeypatch.setattr(gs.gaud, "_uni_meta", lambda ust, d, aid, r: {"history_start": HS.isoformat()})
    return srv


def _fetch(data, now):
    return (gs.refresh_all(CFG, str(data), APPS, now)["counts"], gsx.refresh_all(CFG, str(data), APPS, now)["counts"])


def _build(data, out, now):
    dash = {}
    assert sb.run(dash, str(data), str(out), {}, now) == ["/source*"]
    with gzip.open(os.path.join(str(out), dash["source"]["apps"][AID]["file"]), "rt", encoding="utf-8") as f:
        return json.load(f), sb.pop_line()


def test_the_same_code_on_its_own_store_held_to_direct_sessions(tmp_path, monkeypatch):
    m = gsx.MOD
    assert m is not gs and (m.DIR, m.DIM, m.NAME) == ("ga4_source_direct", "firstUserDefaultChannelGroup", "ga4 source direct")
    assert (gs.DIR, gs.DIM, gs.NAME, gs.APP) == ("ga4_source", "sessionDefaultChannelGroup", "ga4 source", None)
    srv = _ga4(monkeypatch)
    a, b = _fetch(tmp_path, NOW)
    assert (a["fetched"], b["fetched"], a["calls"], b["calls"], b["stuck"]) == (1, 1, 2, 2, 0)
    only = ga4._in_list("sessionDefaultChannelGroup", ("Direct",))
    for body in srv.bodies[:2]:
        assert only not in body["dimensionFilter"]["andGroup"]["expressions"]           # the table's own read: as it was
    for body in srv.bodies[2:]:
        assert body["dimensionFilter"]["andGroup"]["expressions"][-1] == only
        assert [x["name"] for x in body["dimensions"]] == ["date", "firstUserDefaultChannelGroup"]
        assert [x["name"] for x in body["metrics"]] == list(gs.METS) and body["currencyCode"] == "USD"
    base, split = (x.load_store(x.store_path(str(tmp_path), AID)) for x in (gs, m))
    assert base["days"][OLD]["Direct"] == [1000, 500, 100.0, 100.0]
    assert split["days"][OLD] == {c: [n, n // 2, n / 10, n / 10] for c, n in ROWS["Direct"].items()}
    assert len(split["days"]) == len(base["days"]) == 41 and split["backfill"]["done"]
    assert gsx.log_line({"counts": b}).startswith("ga4 source direct: apps 1, with GA4 1, fetched 1, ")


def test_a_day_ga4_added_to_is_read_again_by_both_stores_and_whole_in_the_next_build(tmp_path, monkeypatch, capsys):
    data, out = tmp_path / "data", tmp_path / "site"
    data.mkdir()
    _ga4(monkeypatch)
    gs.refresh_all(CFG, str(data), APPS, NOW)                       # the table's last read of the day …
    _ga4(monkeypatch, {OLD: 50})                                    # … GA4 adds 50 sessions / $5 to it …
    gsx.refresh_all(CFG, str(data), APPS, NOW)                      # … and the split reads it after that
    f, line = _build(data, out, NOW)
    i = (date.fromisoformat(OLD) - date.fromisoformat(f["d0"])).days
    di = f["ch"].index("Direct")
    assert f["days"][i][di][3] == 100 and f["dg"][i] == [714, 71.43]        # 750 of the split's 1,050, on the row's $100
    assert f["dg"][i + 1] == [700, 70]                              # Cross-network 600 + Paid Search 80 + Display 20
    assert ", direct split 1, days off 1, kb " in line and gs.load_again(str(data)) == {AID: {OLD: "2026-11-02"}}
    srv = _ga4(monkeypatch, {OLD: 50})
    a, b = _fetch(data, NOW + timedelta(minutes=30))                # not due (an hour): only that day, by both
    assert (a["calls"], b["calls"]) == (1, 1)
    assert [x["dateRanges"] for x in srv.bodies] == [[{"startDate": OLD, "endDate": OLD}]] * 2
    f, line = _build(data, out, NOW + timedelta(minutes=30))
    assert f["days"][i][di] == [1050, 525, 105, 105] and f["dg"][i] == [750, 75]
    assert ", days off 0, kb " in line and gs.load_again(str(data)) == {}
    a, b = _fetch(data, NOW + timedelta(minutes=45))
    assert (a["fresh"], b["fresh"], a["calls"], b["calls"]) == (1, 1, 0, 0)
    assert "skipped" not in capsys.readouterr().err


def test_a_day_still_off_after_two_days_of_reading_it_again_is_said(tmp_path, monkeypatch, capsys):
    data, out = tmp_path / "data", tmp_path / "site"
    data.mkdir()

    def run(now):                                                   # GA4 itself: the two reads never agree on OLD
        _ga4(monkeypatch)
        gs.refresh_all(CFG, str(data), APPS, now)
        _ga4(monkeypatch, {OLD: 200})
        gsx.refresh_all(CFG, str(data), APPS, now)
        f, line = _build(data, out, now)
        assert ", days off 1, kb " in line
        return capsys.readouterr().err
    assert "skipped" not in run(NOW) and "skipped" not in run(NOW + timedelta(days=1))
    assert "source direct split skipped: StuckDayError" in run(NOW + timedelta(days=2))
    assert gs.load_again(str(data)) == {AID: {OLD: "2026-11-02"}}   # (its first date kept)
    _build(data, out, NOW + timedelta(days=9))                      # an app nobody reads any more: nothing to say
    (data / gs.DIR / "again.json").write_text(json.dumps({AID: {OLD: "2026-11-04"}}))
    capsys.readouterr()
    _build(data, out, NOW + timedelta(days=9))
    assert "skipped" not in capsys.readouterr().err


def test_a_short_or_sampled_answer_never_replaces_a_final_day(tmp_path, monkeypatch, capsys):
    """GA4 answers the re-read with 40 % of the day, then sampled: both stores keep what they hold and the day stays
    listed; whole again: taken."""
    data, out = tmp_path / "data", tmp_path / "site"
    data.mkdir()
    _ga4(monkeypatch)
    gs.refresh_all(CFG, str(data), APPS, NOW)
    _ga4(monkeypatch, {OLD: 50})
    gsx.refresh_all(CFG, str(data), APPS, NOW)
    _build(data, out, NOW)
    held = [gs.load_store(m.store_path(str(data), AID))["days"][OLD] for m in (gs, gsx.MOD)]

    def again(minutes, rows, flag=None):
        _ga4(monkeypatch)
        serve(monkeypatch, Server(rows, flag=flag))
        a, b = _fetch(data, NOW + timedelta(minutes=minutes))
        assert (a["calls"], b["calls"]) == (1, 1)
        _, line = _build(data, out, NOW + timedelta(minutes=minutes))
        return [gs.load_store(m.store_path(str(data), AID)) for m in (gs, gsx.MOD)], line
    short = [dict(r, **{k: r[k] * 0.4 for k in ("sessions", "activeUsers", "totalAdRevenue", "totalRevenue")})
             for r in _rows({OLD: 50})]
    for rows, flag in ((short, None), (_rows({OLD: 50}), lambda b: {"samplingMetadatas": [{"samplesReadCount": "1"}]})):
        stores, line = again(20, rows, flag)
        assert [s["days"][OLD] for s in stores] == held and ", days off 1, kb " in line
        assert not any(OLD in (s.get("mark") or {}) for s in stores)
    stores, line = again(30, _rows({OLD: 50}))
    assert stores[0]["days"][OLD]["Direct"][3] == 105 and ", days off 0, kb " in line


def test_again_three_days_a_run_never_one_the_window_refreshes():
    class Days:
        def __init__(self):
            self.calls, self.asked, self.last_metas = 0, [], [{}]

        def report_all(self, body, event=None, events=None, extra=None, page_rows=None):
            self.calls += 1
            self.asked.append(tuple(body["dateRanges"][0].values()))
            return []
    back = lambda n: (TODAY - timedelta(days=n)).isoformat()
    store = {"v": gs.STORE_V, "days": {back(n): {} for n in range(60)}, "recent_at": gu._now_iso(NOW),
             "backfill": {"oldest": back(59), "done": True}}
    ga = Days()
    again = {back(n): "2026-11-01" for n in (2, gs.RECENT_DAYS - 1, gs.RECENT_DAYS, 20, 30, 40)}
    again["2020-01-01"] = "2026-11-01"                              # (a day the store does not have)
    final = {(back(n), back(n)) for n in (gs.RECENT_DAYS, 20, 30, 40)}
    assert gs.step_app(ga, store, TODAY, TODAY - timedelta(days=59), NOW, again) == "fetched"
    assert len(ga.asked) == len(set(ga.asked)) == gs.AGAIN_DAYS == 3 and set(ga.asked) < final
    for _ in range(60):                                             # drawn by lot: none keeps another waiting
        gs.step_app(ga, store, TODAY, TODAY - timedelta(days=59), NOW, again)
    assert set(ga.asked) == final
    # GA4 answers such a day with nothing: what the store holds stays (its mark too)
    store["days"][back(20)], store["mark"] = {"Direct": [9, 9, 9.0, 9.0]}, {back(20): "s"}
    ga.last_metas = [{"samplingMetadatas": [{"samplesReadCount": "1", "samplingSpaceSize": "2"}]}]
    gs.step_app(ga, store, TODAY, TODAY - timedelta(days=59), NOW, {back(20): "2026-11-01"})
    assert store["days"][back(20)] == {"Direct": [9, 9, 9.0, 9.0]} and store["mark"] == {back(20): "s"}


def test_the_list_of_days_survives_a_broken_file(tmp_path):
    (tmp_path / gs.DIR).mkdir()
    p = tmp_path / gs.AGAIN
    gs.save_again(str(tmp_path), {})
    assert not p.exists() and gs.load_again(str(tmp_path)) == {}
    gs.save_again(str(tmp_path), {AID: {OLD: "2026-11-02"}})
    assert gs.load_again(str(tmp_path)) == {AID: {OLD: "2026-11-02"}} == gsx.MOD.load_again(str(tmp_path))
    gs.save_again(str(tmp_path), {})
    assert p.exists() and gs.load_again(str(tmp_path)) == {}
    for bad in ("{", "[]", '{"x~1": 3}', '{"x~1": {"soon": "2026-11-02"}}'):
        p.write_text(bad)
        assert gs.load_again(str(tmp_path)) == {}


def test_the_split_of_a_day():
    """The part is the split's share of the row; what is not read is null; only a final day's split can be "off"."""
    D = [date(2026, 10, d).isoformat() for d in range(1, 10)]
    r = lambda ses, rev: [ses, 0, 0, rev]
    store = {"days": {D[0]: {"Direct": r(100, 50.0)}, D[1]: {"Direct": r(100, 50.0)}, D[2]: {"Cross-network": r(9, 9.0)},
                      D[3]: {"Direct": r(100, 50.0)}, D[4]: {"Direct": r(4, 0.4)}, D[5]: {"Direct": r(100, 500.0)},
                      D[6]: {"Direct": r(100, 500.0)}, D[8]: {"Direct": r(100, 50.0)}}}
    split = {"days": {D[0]: {"Cross-network": r(80, 45.0), "Direct": r(20, 5.0)},
                      D[1]: {"Paid Social": r(50, 25.0), "Organic Search": r(50, 25.0)},     # never Google Ads
                      D[2]: {}, D[3]: {}, D[4]: {},
                      D[5]: {"Display": r(50, 250.0), "Direct": r(50, 255.0)},              # $5 of $500: within 1 %
                      D[6]: {"Cross-network": r(60, 253.0), "Direct": r(60, 253.0)},        # $6: off
                      D[7]: {}, D[8]: {"Cross-network": r(10, 9.0)}}}
    dg, off = sb.direct_split(store, split, date(2026, 10, 1), 9, D[7])
    assert dg == [[80, 45], [0, 0], [0, 0],             # … a read day without a Direct row: nothing in it
                  None,                                 # $50 in the row and no split of it: not read (and off)
                  [0, 0],                               # under $1: nothing worth a wait
                  [50, 247.52], [50, 250],              # the row's own $500, by the split's share
                  None,                                 # the table has not read the day
                  None]                                 # a split hours behind ($9 of $50): not stretched over the row
    assert off == [D[3], D[6]]                          # D[8] is after `till`: both stores still refresh it
    near = {"days": {D[0]: {"Cross-network": r(80, 27.5), "Direct": r(20, 27.5)}}}                # $55 of $50: 10 %
    assert sb.direct_split(store, near, date(2026, 10, 1), 1, D[7]) == ([[80, 25]], [D[0]])
    near["days"][D[0]]["Direct"][3] = 27.6
    assert sb.direct_split(store, near, date(2026, 10, 1), 1, D[7]) == ([None], [D[0]])


def test_without_a_split_store_the_file_is_as_it_was(tmp_path, monkeypatch):
    data, out = tmp_path / "data", tmp_path / "site"
    data.mkdir()
    _ga4(monkeypatch)
    gs.refresh_all(CFG, str(data), APPS, NOW)
    f, line = _build(data, out, NOW)
    assert "dg" not in f and ", direct split 0, days off 0, kb " in line and not (data / gs.AGAIN).exists()


def test_an_app_ga4_refuses_run_after_run_is_stuck(tmp_path, monkeypatch):
    _ga4(monkeypatch)
    monkeypatch.setattr(ga4, "_call", refuse)
    stuck = [gsx.refresh_all(CFG, str(tmp_path), APPS, NOW + timedelta(hours=4 * i))["counts"] for i in range(3)]
    assert [(c["failed"], c["stuck"]) for c in stuck] == [(1, 0), (1, 0), (1, 1)]


def test_the_client_keeps_the_callers_filters():
    sent = []

    class Rec(gsx.App):
        def _post(self, method, body, measure=False):
            sent.append(body)
            return {"rows": []}
    mine = [ga4._exact("countryId", "XA")]
    Rec("tok", "111", SID, {"quota": None, "stop": None}).report({"dimensions": [], "metrics": []}, extra=mine)
    assert sent[0]["dimensionFilter"]["andGroup"]["expressions"][2:] == mine + [
        ga4._in_list("sessionDefaultChannelGroup", ("Direct",))] and len(mine) == 1
    assert issubclass(gsx.App, gf.App)
