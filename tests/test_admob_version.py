"""🔢 AdMob by app version (fetch.admob_version: the fetch and its private store; version_build: the page files and
dashboard["ver"]). Synthetic accounts, apps, ad units and versions only; a fake AdMob client, no network."""

import gzip
import json
import os
import re
import socket
from datetime import date, timedelta

import pytest

from admob_iq import build_static, deploy_guard, health
from admob_iq import version_build as vb
from admob_iq.db import InMemoryRepo
from admob_iq.fetch import admob_version as av
from admob_iq.fetch.admob_client import AdMobClient
from admob_iq.fetch.ga4_uninstall import file_key

PUB1, PUB2 = "pub-0000000000000001", "pub-0000000000000002"
APP1, APP2 = "ca-app-pub-0000000000000001~0000000001", "ca-app-pub-0000000000000002~0000000002"
TODAY = date(2026, 3, 10)
WORLD = {PUB1: {APP1: ("Synth One", ["u1", "u2"], [("1.0", date(2026, 1, 1)), ("1.1", date(2026, 2, 15))])},
         PUB2: {APP2: ("Synth Two", ["u3"], [("2.0", date(2026, 3, 1))])}}
STARTS = {PUB1: date(2026, 1, 1), PUB2: date(2026, 3, 1)}


class Fake:
    """The two version reports of a synthetic world ({account: {app: (name, units, [(version, first day)])}}): every
    request logged as (account, report, first, last); a request touching a `fail` day raises."""

    def __init__(self, acct, world, log, fail=(), scale=1):
        self.account_id, self.world, self.log, self.fail, self.scale = acct, world, log, set(fail), scale
        self.calls, self.truncations = 0, []

    def _rows(self, k, start, end):
        self.calls += 1
        self.log.append((self.account_id, k, start, end))
        if any(start <= d <= end for d in self.fail):
            raise RuntimeError("synthetic failure for %s" % self.account_id)
        for i in range((end - start).days + 1):
            d = start + timedelta(days=i)
            for app, (name, units, vers) in sorted(self.world.get(self.account_id, {}).items()):
                for v, since in vers:
                    for u in (units if d >= since else ()):
                        base = dict(report_date=d, app_id=app, app_name=name, ad_unit_id=u, unit_name="Unit " + u,
                                    format="BANNER", platform="ANDROID", app_version=v)
                        for src in (("s1", "s2") if k == "a" else (None,)):
                            for rep in range(self.scale):
                                yield dict(base, ad_source=src, source_name=src and "Source " + src,
                                           ad_requests=100 + rep, matched_requests=90, impressions=80, clicks=2,
                                           estimated_earnings_micros=5000 + d.day)

    def mediation_version_report(self, start, end):
        return self._rows("a", start, end)

    def mediation_version_unit_report(self, start, end):
        return self._rows("b", start, end)


def _fetch(data, log, fail=(), today=TODAY, fill=0, world=WORLD, starts=STARTS, scale=1):
    repo = InMemoryRepo()
    repo.mediation = [{"account_id": a, "report_date": d.isoformat()} for a, d in starts.items()]
    accts = [{"account_id": a, "refresh_token": "rt-secret-%d" % i} for i, a in enumerate(sorted(starts))]
    return av.fetch(accts, repo, today, {"version_fill_days": fill}, data,
                    lambda a: Fake(a["account_id"], world, log, fail, scale))


def _state(data):
    return av.load_state(data)


def _reqs(log, acct, k):
    return [(s, e) for a, kk, s, e in log if a == acct and kk == k]


def _d(n):
    return TODAY - timedelta(days=n)


# ── the AdMob requests ──────────────────────────────────────────────────────────────────────────────────────────────
ROW = {"dimensionValues": {"DATE": {"value": "20260301"}, "APP": {"value": APP1, "displayLabel": "Synth One"},
                           "AD_UNIT": {"value": "u1", "displayLabel": "Unit u1"}, "AD_SOURCE": {"value": "s1"},
                           "FORMAT": {"value": "BANNER"}, "PLATFORM": {"value": "ANDROID"},
                           "APP_VERSION_NAME": {"value": "1.2.3"}},
       "metricValues": {"AD_REQUESTS": {"integerValue": "10"}, "MATCHED_REQUESTS": {"integerValue": "9"},
                        "IMPRESSIONS": {"integerValue": "8"}, "CLICKS": {"integerValue": "1"},
                        "ESTIMATED_EARNINGS": {"microsValue": "1234"}}}


class _Svc:
    """googleapiclient's accounts().mediationReport().generate(...).execute() for the real client's _run_report."""

    def __init__(self, seen):
        self.seen = seen

    def accounts(self):
        return self

    def mediationReport(self):
        return self

    def generate(self, parent, body):
        self.seen.append(body["reportSpec"])
        return self

    def execute(self):
        return [{"header": {}}, {"row": ROW}, {"footer": {"matchingRowCount": "1"}}]


def test_the_two_reports_ask_exactly_these_dimensions_and_metrics():
    c = AdMobClient(PUB1, "cid", "csec", "rtok")
    seen = []
    c._svc = _Svc(seen)
    a = list(c.mediation_version_report(date(2026, 3, 1), date(2026, 3, 4)))
    b = list(c.mediation_version_unit_report(date(2026, 3, 1), date(2026, 3, 4)))
    assert seen[0]["dimensions"] == ["DATE", "APP", "AD_UNIT", "AD_SOURCE", "FORMAT", "PLATFORM", "APP_VERSION_NAME"]
    assert seen[1]["dimensions"] == ["DATE", "APP", "AD_UNIT", "FORMAT", "PLATFORM", "APP_VERSION_NAME"]
    for spec in seen:
        assert spec["metrics"] == ["AD_REQUESTS", "MATCHED_REQUESTS", "IMPRESSIONS", "CLICKS", "ESTIMATED_EARNINGS"]
        assert spec["dateRange"] == {"startDate": {"year": 2026, "month": 3, "day": 1},
                                     "endDate": {"year": 2026, "month": 3, "day": 4}}
        assert "timeZone" not in spec and spec["maxReportRows"] == 100_000     # the account's own zone, the cap
    assert c.calls == 2
    assert a[0]["app_version"] == "1.2.3" and a[0]["ad_source"] == "s1" and a[0]["estimated_earnings_micros"] == 1234
    assert b[0]["app_version"] == "1.2.3"
    plain = dict(ROW, dimensionValues={k: v for k, v in ROW["dimensionValues"].items() if k != "APP_VERSION_NAME"})
    assert "app_version" not in AdMobClient._parse(plain)           # every other report's rows exactly as before


# ── refresh + fill + bookkeeping ────────────────────────────────────────────────────────────────────────────────────
def test_every_run_refreshes_4_days_and_fills_the_history_newest_first_never_twice(tmp_path):
    data, log = str(tmp_path), []
    c = _fetch(data, log, fill=30)
    assert _reqs(log, PUB1, "a") == _reqs(log, PUB1, "b") == [(_d(3), TODAY), (_d(33), _d(4))]
    assert _reqs(log, PUB2, "a") == [(date(2026, 3, 7), TODAY), (date(2026, 3, 1), date(2026, 3, 6))]
    st = _state(data)["accounts"]
    assert st[PUB1] == {"start": "2026-01-01", "a": [[_d(33).isoformat(), "2026-03-10"]],
                        "b": [[_d(33).isoformat(), "2026-03-10"]]}
    assert c["fill"] == 30 + 6 and c["left"] == 35 and c["refresh"] == 8
    log.clear()
    c = _fetch(data, log, fill=30)                        # the next run: the refresh again, then the next 30 older days
    assert _reqs(log, PUB1, "a") == [(_d(3), TODAY), (_d(63), _d(34))]
    assert _reqs(log, PUB2, "a") == [(date(2026, 3, 7), TODAY)]               # its history is complete: never again
    log.clear()
    c = _fetch(data, log, fill=30)
    assert _reqs(log, PUB1, "b") == [(_d(3), TODAY), (date(2026, 1, 1), _d(64))] and c["left"] == 0
    log.clear()
    _fetch(data, log, fill=30)
    assert _reqs(log, PUB1, "a") == [(_d(3), TODAY)]                         # filled: only the refresh
    assert _state(data)["accounts"][PUB1]["a"] == [["2026-01-01", "2026-03-10"]]


def test_the_fill_chunk_is_the_module_constant_unless_overridden(tmp_path):
    log = []
    _fetch(str(tmp_path / "a"), log)                     # VERSION_FILL_DAYS unset → FILL_DAYS
    assert _reqs(log, PUB1, "a")[1] == (_d(3 + av.FILL_DAYS), _d(4))
    log.clear()
    _fetch(str(tmp_path / "b"), log, fill=5)
    assert _reqs(log, PUB1, "a")[1] == (_d(8), _d(4))
    log.clear()
    _fetch(str(tmp_path / "c"), log, fill=-5)            # a bad value: the module's chunk, never "all but 5"
    assert _reqs(log, PUB1, "a")[1] == (_d(3 + av.FILL_DAYS), _d(4))


def test_a_failed_request_keeps_its_days_unstored_and_they_are_asked_first_next_run(tmp_path, capsys, monkeypatch):
    data, log = str(tmp_path), []
    monkeypatch.setattr(av, "PIECE_ROWS", 1)                       # one day a request: a failure costs only its day
    _fetch(data, log, fill=10, fail=[_d(6)])
    st = _state(data)["accounts"][PUB1]
    assert st["a"] == [[_d(13).isoformat(), _d(7).isoformat()], [_d(5).isoformat(), "2026-03-10"]]
    err = capsys.readouterr().err
    assert "version fetch skipped: RuntimeError" in err.splitlines()
    log.clear()
    _fetch(data, log, fill=1)
    assert _reqs(log, PUB1, "a") == [(_d(3), TODAY), (_d(6), _d(6))]          # the hole first (newest missing)
    st = _state(data)["accounts"][PUB1]
    assert st["a"] == st["b"] == [[_d(13).isoformat(), "2026-03-10"]]


def test_requests_are_sized_from_the_refresh_busiest_day(tmp_path, monkeypatch):
    data, log = str(tmp_path), []
    world = {PUB1: WORLD[PUB1]}
    per_day_a = 2 * 2 * 2                                          # 2 units × 2 versions × 2 sources (since Feb 15)
    monkeypatch.setattr(av, "PIECE_ROWS", 3 * per_day_a)
    _fetch(data, log, fill=10, world=world, starts={PUB1: STARTS[PUB1]})
    assert _reqs(log, PUB1, "a") == [(_d(3), TODAY), (_d(6), _d(4)), (_d(9), _d(7)), (_d(12), _d(10)),
                                     (_d(13), _d(13))]                       # 3 days a request, newest first
    assert _reqs(log, PUB1, "b")[1] == (_d(9), _d(4))                        # B has half the rows: 6 days a request


def test_a_row_of_a_day_not_asked_for_is_left_out(tmp_path):
    data, log = str(tmp_path), []

    class Stray(Fake):
        def _rows(self, k, start, end):
            yield from super()._rows(k, start, end)
            yield from super()._rows(k, start - timedelta(days=40), start - timedelta(days=40))
    repo = InMemoryRepo()
    repo.mediation = [{"account_id": PUB1, "report_date": "2026-03-01"}]
    av.fetch([{"account_id": PUB1}], repo, TODAY, {}, data, lambda a: Stray(PUB1, WORLD, log))
    assert sorted(_state(data)["apps"][APP1]["m"]) == ["2026-03"]


def test_a_truncation_record_means_not_stored(tmp_path, capsys):
    data, log = str(tmp_path), []

    class Cut(Fake):
        def _rows(self, k, start, end):
            self.truncations.append({"rows": 1})                # what the splitter records on an over-cap app-day
            return super()._rows(k, start, end)
    repo = InMemoryRepo()
    repo.mediation = [{"account_id": PUB1, "report_date": "2026-03-01"}]
    av.fetch([{"account_id": PUB1}], repo, TODAY, {}, data, lambda a: Cut(PUB1, WORLD, log))
    assert _state(data)["accounts"][PUB1]["a"] == [] and not os.path.exists(av.month_path(data, APP1, "2026-03"))
    assert "version fetch skipped: CapError" in capsys.readouterr().err


# ── the store ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _files(d):
    out = {}
    for base, _dirs, names in os.walk(d):
        for n in names:
            p = os.path.join(base, n)
            out[os.path.relpath(p, d)] = (open(p, "rb").read(), os.stat(p).st_mtime_ns)
    return out


def test_one_file_per_app_month_no_roll_off_and_untouched_months_never_read_or_rewritten(tmp_path, monkeypatch):
    data, log = str(tmp_path), []
    for _ in range(3):
        _fetch(data, log, fill=30)
    key1 = file_key(APP1)
    assert sorted(os.listdir(os.path.join(data, "version", key1))) == ["2026-01.json.gz", "2026-02.json.gz",
                                                                      "2026-03.json.gz"]
    jan = av.read_gz(av.month_path(data, APP1, "2026-01"))
    assert jan["month"] == "2026-01" and jan["app"] == APP1 and jan["versions"] == ["1.0"]
    assert jan["units"] == [["u1", "Unit u1", "BANNER", "ANDROID"], ["u2", "Unit u2", "BANNER", "ANDROID"]]
    assert jan["sources"] == [["s1", "Source s1"], ["s2", "Source s2"]]
    assert len(jan["a"]) == 31 * 2 * 2 and len(jan["b"]) == 31 * 2
    assert jan["a"][0] == [1, 0, 0, 0, 100, 90, 80, 2, 5001] and jan["b"][0] == [1, 0, 0, 100, 90, 80, 2, 5001]
    before = _files(data)
    read = []
    real = av.read_gz
    monkeypatch.setattr(av, "read_gz", lambda p: read.append(os.path.relpath(p, data)) or real(p))
    later = TODAY + timedelta(days=30)                    # a month on: April's refresh + the days since (March)
    _fetch(data, log, fill=30, today=later)
    after = _files(data)
    for name in ("2026-01.json.gz", "2026-02.json.gz"):
        p = os.path.join("version", key1, name)
        assert after[p] == before[p], p                     # byte for byte, not even rewritten (mtime)
    assert after[os.path.join("version", key1, "2026-03.json.gz")] != before[os.path.join("version", key1,
                                                                                       "2026-03.json.gz")]
    months = sorted(os.path.basename(p) for p in read if not p.endswith("state.json.gz"))
    assert months == ["2026-03.json.gz", "2026-03.json.gz"]          # only the month the new days fall in (2 apps)
    assert os.path.exists(av.month_path(data, APP1, "2026-04"))
    assert len(av.read_gz(av.month_path(data, APP1, "2026-01"))["b"]) == 31 * 2     # no roll-off


def test_a_refreshed_day_replaces_its_rows_and_an_emptied_month_goes(tmp_path):
    data, log = str(tmp_path), []
    starts = {PUB1: STARTS[PUB1], PUB2: date(2026, 3, 7)}           # PUB2's whole history inside the refresh
    _fetch(data, log, starts=starts)
    world = {PUB1: {APP1: ("Synth One", ["u1"], [("1.1", date(2026, 2, 15))])}, PUB2: {}}   # u2 and 1.0 gone
    _fetch(data, log, world=world, starts=starts)
    mar = av.read_gz(av.month_path(data, APP1, "2026-03"))
    fresh = {r[0] for r in mar["b"] if mar["units"][r[1]][0] == "u2"}
    assert fresh and not fresh & {7, 8, 9, 10}                # the refreshed days hold only what AdMob gave now
    assert av.read_gz(av.month_path(data, APP1, "2026-03"))["versions"] == ["1.0", "1.1"]   # older days kept
    assert not os.path.exists(av.month_path(data, APP2, "2026-03"))       # every one of its days came back empty
    assert APP2 not in _state(data)["apps"]


def test_a_failed_run_keeps_the_last_good_store_and_says_so(tmp_path, capsys, monkeypatch):
    data, log = str(tmp_path), []
    _fetch(data, log, fill=30)
    before = _files(data)
    capsys.readouterr()
    monkeypatch.setattr(health, "FAULTS", {})
    c = _fetch(data, log, fill=30, fail=[TODAY - timedelta(days=i) for i in range(80)])
    assert {k: v[0] for k, v in _files(data).items()} == {k: v[0] for k, v in before.items()}
    assert c["errors"] == 6 and c["refresh"] == c["fill"] == 0     # PUB1: refresh + fill × 2 reports; PUB2: refresh
    for line in capsys.readouterr().err.splitlines():
        health.scan(line)
    assert health.FAULTS == {"version fetch": "RuntimeError"}


def test_one_account_at_a_time_and_its_months_written_before_the_next_asks(tmp_path, monkeypatch):
    data, log, ev = str(tmp_path), [], []
    real = av._write
    monkeypatch.setattr(av, "_write", lambda p, o: ev.append(("write", os.path.basename(os.path.dirname(p)))) or
                        real(p, o))

    class Spy(Fake):
        def _rows(self, k, start, end):
            ev.append(("ask", self.account_id))
            return super()._rows(k, start, end)
    repo = InMemoryRepo()
    repo.mediation = [{"account_id": a, "report_date": d.isoformat()} for a, d in STARTS.items()]
    av.fetch([{"account_id": PUB1}, {"account_id": PUB2}], repo, TODAY, {}, data, lambda a: Spy(a["account_id"], WORLD, log))
    k1, k2 = file_key(APP1), file_key(APP2)
    assert ev.index(("write", k1)) < ev.index(("ask", PUB2))               # PUB1's months on disk before PUB2 asks
    assert max(i for i, e in enumerate(ev) if e == ("write", k1)) < ev.index(("ask", PUB2))
    assert ev.index(("write", k2)) > max(i for i, e in enumerate(ev) if e == ("ask", PUB2))
    merged = []
    real_merge = av.merge_month
    monkeypatch.setattr(av, "merge_month", lambda old, app, m, *a: merged.append((app, m)) or real_merge(old, app, m, *a))
    _fetch(data, [], fill=0)                              # PUB1: March's refresh + January / February's fill
    assert merged == [(APP1, "2026-01"), (APP1, "2026-02"), (APP1, "2026-03"), (APP2, "2026-03")]   # each once


# ── the page files ──────────────────────────────────────────────────────────────────────────────────────────────────
CAT = [{"app_id": APP1, "app_name": "Synth One (mine)"}, {"app_id": APP2, "app_name": "Synth Two"}]


def _site(tmp_path, runs=1, fill=30):
    data, out = str(tmp_path / "data"), str(tmp_path / "site")
    os.makedirs(out, exist_ok=True)
    for _ in range(runs):
        _fetch(data, [], fill=fill)
    return data, out


def test_the_page_files_and_the_pointer(tmp_path, monkeypatch):
    data, out = _site(tmp_path)
    dash = {"apps_catalog": CAT}
    read, real = [], av.read_gz
    monkeypatch.setattr(av, "read_gz", lambda p: read.append(os.path.basename(p)) or real(p))
    vb.run(dash, data, out, TODAY, [{"account_id": PUB1}, {"account_id": PUB2}])
    monkeypatch.setattr(av, "read_gz", real)
    k1, k2 = file_key(APP1), file_key(APP2)
    assert set(read) <= {"state.json.gz", "ver_%s.json.gz" % k1, "ver_%s.json.gz" % k2}   # no month decoded
    assert sorted(os.listdir(out)) == sorted(["ver_%s.json.gz" % k1, "ver_%s_2026-02.json.gz" % k1,
                                              "ver_%s_2026-03.json.gz" % k1, "ver_%s.json.gz" % k2,
                                              "ver_%s_2026-03.json.gz" % k2])
    for app, key, m in ((APP1, k1, "2026-02"), (APP1, k1, "2026-03"), (APP2, k2, "2026-03")):
        with open(os.path.join(out, "ver_%s_%s.json.gz" % (key, m)), "rb") as f, \
                open(av.month_path(data, app, m), "rb") as g:
            assert f.read() == g.read()                                     # the store's month, byte for byte
    idx = av.read_gz(os.path.join(out, "ver_%s.json.gz" % k1))
    st = _state(data)["apps"][APP1]
    assert idx == {"v": 1, "from": _d(33).isoformat(), "to": "2026-03-10", "complete_from": _d(33).isoformat(),
                   "months": ["2026-02", "2026-03"], "h": {m: e["h"] for m, e in st["m"].items()},
                   "versions": [["1.1", "2026-02-15", "2026-03-10", 2 * 24 * 100],
                                ["1.0", _d(33).isoformat(), "2026-03-10", 2 * 34 * 100]]}
    assert dash["ver"] == {"v": 2, "from": _d(33).isoformat(), "to": "2026-03-10",
                           "complete_from": _d(33).isoformat(),
                           "apps": {"Synth One (mine)": {"idx": "ver_%s.json.gz" % k1, "months": ["2026-02", "2026-03"]},
                                    "Synth Two": {"idx": "ver_%s.json.gz" % k2, "months": ["2026-03"]}}}
    text = build_static.headers_text([], dash, extra=vb.paths(out))
    for n in os.listdir(out):
        assert deploy_guard.headers_cover(text, n), n                       # no-store, one splat rule for them all
    assert deploy_guard.headers_rule_count(text) == deploy_guard.headers_rule_count(
        build_static.headers_text([], dash)) + 1


def test_complete_from_moves_back_as_the_fill_goes(tmp_path):
    data, out = _site(tmp_path, runs=1, fill=10)
    dash = {"apps_catalog": CAT}
    vb.run(dash, data, out, TODAY)
    assert (dash["ver"]["from"], dash["ver"]["complete_from"], dash["ver"]["to"]) == (
        _d(13).isoformat(), _d(13).isoformat(), "2026-03-10")              # PUB2 (from 1 Mar) is never asked earlier
    for _ in range(6):
        _fetch(data, [], fill=10)
    vb.run(dash, data, out, TODAY)
    assert dash["ver"]["complete_from"] == "2026-01-01" == dash["ver"]["from"]
    assert sorted(dash["ver"]["apps"]["Synth One (mine)"]["months"]) == ["2026-01", "2026-02", "2026-03"]


def test_a_hole_keeps_complete_from_above_it(tmp_path, monkeypatch):
    data, out = str(tmp_path / "data"), str(tmp_path / "site")
    monkeypatch.setattr(av, "PIECE_ROWS", 1)
    _fetch(data, [], fill=10, fail=[_d(8)])
    dash = {"apps_catalog": CAT}
    vb.run(dash, data, out, TODAY)
    assert (dash["ver"]["from"], dash["ver"]["complete_from"]) == (_d(13).isoformat(), _d(7).isoformat())


def test_versions_newest_first_by_first_day_then_natural_order():
    e = {"m": {"2026-02": {"ver": {"1.9": ["2026-02-03", "2026-02-28", 5], "1.10": ["2026-02-03", "2026-02-20", 7],
                                   "": ["2026-02-01", "2026-02-28", 1]}},
               "2026-03": {"ver": {"2.0": ["2026-03-02", "2026-03-04", 9], "1.9": ["2026-03-01", "2026-03-04", 2]}}}}
    assert vb.versions(e) == [["2.0", "2026-03-02", "2026-03-04", 9], ["1.10", "2026-02-03", "2026-02-20", 7],
                              ["1.9", "2026-02-03", "2026-03-04", 7], ["", "2026-02-01", "2026-02-28", 1]]
    assert sorted(["1.10", "1.9", "1.01", "1.1", "10", "2"], key=av.natural) == ["1.01", "1.1", "1.9", "1.10", "2",
                                                                                 "10"]
    assert sorted(["1.2²", "1.2", "", "beta"], key=av.natural) == ["", "1.2", "1.2²", "beta"]   # any text sorts


def test_hidden_apps_get_no_file_and_lose_the_ones_they_had(tmp_path):
    data, out = _site(tmp_path)
    dash = {"apps_catalog": CAT}
    vb.run(dash, data, out, TODAY)
    k2 = file_key(APP2)
    assert any(n.startswith("ver_" + k2) for n in os.listdir(out))
    vb.run(dash, data, out, TODAY, hidden={APP2})
    assert not any(k2 in n for n in os.listdir(out)) and list(dash["ver"]["apps"]) == ["Synth One (mine)"]
    vb.run(dash, data, out, TODAY, hidden={APP1, APP2})
    assert os.listdir(out) == [] and "ver" not in dash
    vb.run({"apps_catalog": CAT[:1]}, data, out, TODAY)                    # an app the dashboard does not list: none
    assert not any(k2 in n for n in os.listdir(out))


def test_a_month_is_copied_only_when_it_changed_or_is_missing(tmp_path, monkeypatch):
    data, out = _site(tmp_path)
    vb.run({"apps_catalog": CAT}, data, out, TODAY)
    copied = []
    real = vb.shutil.copyfile
    monkeypatch.setattr(vb.shutil, "copyfile", lambda s, d: copied.append(os.path.basename(d)) or real(s, d))
    vb.run({"apps_catalog": CAT}, data, out, TODAY)
    assert copied == []
    k1 = file_key(APP1)
    os.remove(os.path.join(out, "ver_%s_2026-02.json.gz" % k1))
    _fetch(data, [], fill=0, world={PUB1: {APP1: ("Synth One", ["u1"], [("1.2", date(2026, 3, 8))])}, PUB2: {}})
    vb.run({"apps_catalog": CAT}, data, out, TODAY)
    k2 = file_key(APP2)                                   # February: missing; the two Marches: their refreshed days moved
    assert sorted(copied) == sorted(["ver_%s_2026-02.json.gz.tmp" % k1, "ver_%s_2026-03.json.gz.tmp" % k1,
                                     "ver_%s_2026-03.json.gz.tmp" % k2])


# ── the build's steps: switch, failure, health ──────────────────────────────────────────────────────────────────────
def test_the_switch(tmp_path, monkeypatch):
    data, out = _site(tmp_path)
    dash = {"apps_catalog": CAT}
    asked = []
    monkeypatch.setattr("admob_iq.fetch.fetcher.make_client", lambda *a, **k: asked.append(a) or Fake(PUB1, WORLD, []))
    s = {"version_fetch": False, "google_client_id": "cid", "google_client_secret": "cs", "report_currency": "USD"}
    build_static._version_fetch_step([{"account_id": PUB1}], InMemoryRepo(), TODAY, s, data, "live")
    assert asked == []
    assert build_static._version_files_step(dash, data, out, dict(s, version_fetch=True), [], set(), TODAY) == ["/ver_*"]
    assert "ver" in dash
    assert build_static._version_files_step(dash, data, out, s, [], set(), TODAY) == []
    assert os.listdir(out) == [] and "ver" not in dash and os.listdir(os.path.join(data, "version"))   # store kept
    for v, want in (("", True), ("false", False), ("off", False), ("true", True)):
        monkeypatch.setenv("VERSION_FETCH", v)
        assert build_static.settings()["version_fetch"] is want
    for v, want in (("", 0), ("7", 7), ("x", 0)):
        monkeypatch.setenv("VERSION_FILL_DAYS", v)
        assert build_static.settings()["version_fill_days"] == want
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, ".github", "workflows", "refresh.yml"), encoding="utf-8") as f:
        wf = f.read()
    assert "VERSION_FETCH:        ${{ vars.VERSION_FETCH }}" in wf
    assert "VERSION_FILL_DAYS:    ${{ vars.VERSION_FILL_DAYS }}" in wf


def test_a_page_files_failure_drops_the_pointer_and_says_so(tmp_path, monkeypatch, capsys):
    data, out = _site(tmp_path)
    dash = {"apps_catalog": CAT, "ver": {"stale": True}}
    monkeypatch.setattr(vb.av, "load_state", lambda d: (_ for _ in ()).throw(ValueError("x")))
    assert build_static._version_files_step(dash, data, out, {"version_fetch": True}, [], set(), TODAY) == []
    assert "ver" not in dash and "version files skipped: ValueError" in capsys.readouterr().err


def test_the_log_says_counts_only(tmp_path, capsys):
    data, log = str(tmp_path), []
    _fetch(data, log, fill=30, fail=[_d(20)])
    err = capsys.readouterr().err
    assert not re.search(r"pub-|ca-app|Synth|Unit|Source|secret|rt-|s1|u1|\d{4}-\d\d", err), err
    lines = err.splitlines()
    assert re.fullmatch(r"version fetch: \d+ account\(s\), \d+\+\d+ day\(s\) fetched \(refresh\+fill\), rows A \d+ / "
                        r"B \d+, \d+ app\(s\), \d+ version\(s\), \d+ call\(s\), \d+ error\(s\), \d+ day\(s\) of "
                        r"history left", lines[0]), lines[0]
    assert lines[1:] == ["version fetch skipped: RuntimeError"]


# ── the whole build (live, offline) ─────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def live(monkeypatch):
    """build(mode="live") offline: fake creds, the mock AdMob pull for the history, the fake version reports, the GA4
    tabs off, Google Ads / icons stubbed, sockets refused; one app renamed, one hidden (tests/test_build_static_memory)."""
    from admob_iq.fetch import fetcher
    from admob_iq.fetch.admob_client import MockAdMobClient
    import admob_iq.fetch.app_icons as icons
    real, orig_run, orig_make = build_static.settings(), fetcher.run_once, fetcher.make_client
    pub = "pub-0000000000000000"
    world = {pub: {a: (n, [u for u, _f in MockAdMobClient.UNITS[a]], [("3.1", date(2026, 1, 1))])
                   for a, n, _p in MockAdMobClient.APPS}}

    def fake_settings():
        s = dict(real, google_client_id="cid-test", google_client_secret="cs-test", report_tz="America/Los_Angeles",
                 notify_dry_run=True, telegram_token="", telegram_chat="", google_ads_dev_token=None,
                 google_ads_refresh_token=None, google_ads_login_customer_id=None, version_fetch=True)
        s["smtp"] = dict(real["smtp"], host="")
        return s
    monkeypatch.setattr(build_static, "settings", fake_settings)
    monkeypatch.setattr(build_static, "resolve_accounts", lambda: [
        {"account_id": pub, "refresh_token": "rt-test", "reporting_tz": "America/Los_Angeles"}])
    monkeypatch.setattr(fetcher, "run_once", lambda accounts, repo, **kw: orig_run(
        accounts, repo, **dict(kw, mode="mock", full_history=False, ac_full_history=False)))
    monkeypatch.setattr(fetcher, "make_client", lambda a, mode="mock", *x, **k: Fake(a["account_id"], world, [])
                        if mode == "live" else orig_make(a, mode, *x, **k))
    monkeypatch.setattr(build_static, "_backfill_missing_accounts_ac", lambda *a, **k: None)
    monkeypatch.setattr(build_static, "_backfill_network_selected_apps", lambda *a, **k: None)
    monkeypatch.setattr(build_static, "_uninstall_step", lambda *a, **k: [])
    monkeypatch.setattr(icons, "resolve_app_icons", lambda *a, **k: {})

    def no_net(*a, **k):
        raise OSError("network blocked in test")
    monkeypatch.setattr(socket.socket, "connect", no_net)
    monkeypatch.setattr(socket, "getaddrinfo", no_net)
    monkeypatch.setenv("REVIEW_ENABLED", "false")

    def build(root):
        data, cfg, out = os.path.join(root, "data"), os.path.join(root, "config"), os.path.join(root, "site")
        os.makedirs(data, exist_ok=True)
        os.makedirs(cfg, exist_ok=True)
        for m in (".backfilled", ".country_backfilled", ".ac_backfilled", build_static.MU_MARKER):
            with open(os.path.join(data, m), "w") as f:
                f.write("x\n")
        with open(os.path.join(cfg, "app_names.json"), "w") as f:
            json.dump({"app~puzzle": "Synth Renamed"}, f)
        with open(os.path.join(cfg, "selected_apps.json"), "w") as f:
            json.dump({"accounts": {pub: {"decided": True, "selected": ["app~puzzle"]}}}, f)
        build_static.build(out_dir=out, data_dir=data, today=TODAY, mode="live")
        with gzip.open(os.path.join(out, "dashboard.json.gz"), "rt", encoding="utf-8") as f:
            return json.load(f), out, data
    return build


def test_a_live_build_fetches_ships_the_visible_apps_and_points_at_them(tmp_path, live, capsys):
    dash, out, data = live(str(tmp_path))
    err = capsys.readouterr().err
    assert "version fetch skipped" not in err and "version files skipped" not in err
    assert re.search(r"^version fetch: 1 account\(s\), 4\+30 day\(s\) fetched", err, re.M)
    kp, kh = file_key("app~puzzle"), file_key("app~photo")
    ver = dash["ver"]
    assert list(ver["apps"]) == ["Synth Renamed"] and ver["apps"]["Synth Renamed"]["idx"] == "ver_%s.json.gz" % kp
    assert ver["to"] == TODAY.isoformat() and ver["complete_from"] == _d(33).isoformat()   # 4 + 30 days, newest first
    names = os.listdir(out)
    assert "ver_%s_2026-03.json.gz" % kp in names and not any(kh in n for n in names)      # the hidden app: no file
    assert os.path.exists(av.month_path(data, "app~photo", "2026-03"))                    # (its data is stored)
    with open(os.path.join(out, "_headers"), encoding="utf-8") as f:
        assert deploy_guard.headers_cover(f.read(), "ver_%s_2026-03.json.gz" % kp)
