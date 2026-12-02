"""Ad-unit × country pull cut short (an account skipped, or one AdMob call failing inside a chunk): the run must not
overwrite what is stored with a part of it — the account's finished month stays as stored, its current-month daily
rows stay where the run has none — and the red banner gets one line. A run where every account finishes stores what
it always did. Synthetic AdMob (tests/test_ac_plan.py's World), offline."""

import copy
import json
from datetime import date, timedelta

import pytest

from admob_iq import health
from admob_iq.db import InMemoryRepo, daily_series, nest_daily, nest_monthly
from admob_iq.engine.rollup import RollupAccumulator, rollup_adunit_country
from admob_iq.fetch.admob_client import AdMobClient
from tests.test_ac_plan import FakeClient, World, _run

ACCTS = {"pub-b": (2, 5, 50), "pub-c": (1, 3, 50), "pub-d": (1, 1, 5)}


def _daily(acd, prefix):
    """{(unit, country, day): values} of the stored current-month daily file, for one account's units."""
    return {(u, c, r["report_date"]): tuple(sorted(r.items()))
            for u, by_c in acd["data"].items() if u.startswith(prefix) for c in by_c for r in daily_series(acd, u, c)}


def _month(acm, prefix, month):
    return {(u, c): by_m[month] for u, by_c in acm["data"].items() if u.startswith(prefix)
            for c, by_m in by_c.items() if month in by_m}


def _stale(repo, day):
    """A unit of pub-c that is stored but that AdMob no longer reports: a finished account's run drops it."""
    repo.acd["units"]["pub-c~app0/gone"] = ["pub-c~app0", "gone", "PUB-C~APP0", "USD"]
    repo.acd["data"]["pub-c~app0/gone"] = {"C00": [[repo.acd["dates"].index(day.isoformat()), 9, 9, 9, 0, 9]]}


def _orphan(repo, day):
    """A stored unit whose account nothing names (not in this run, not in the store's maps): kept while one is cut."""
    repo.acd["units"]["pub-z~app0/orph"] = ["pub-z~app0", "orph", "PUB-Z~APP0", "USD"]
    repo.acd["data"]["pub-z~app0/orph"] = {"C00": [[repo.acd["dates"].index(day.isoformat()), 7, 7, 7, 0, 7]]}


def _dups(acd, prefix):
    """(unit, country, day) entries the daily file holds more than once, for one account's units."""
    return sum(len(ds) - len(set(ds)) for u, by_c in acd["data"].items() if u.startswith(prefix)
               for ds in ([r["report_date"] for r in daily_series(acd, u, c)] for c in by_c))


def _skip(monkeypatch, acct):
    real = FakeClient.network_report

    def network(self, start, end, dim_filters=None):
        if self.account_id == acct:
            raise RuntimeError("synthetic 503")
        return real(self, start, end, dim_filters)
    monkeypatch.setattr(FakeClient, "network_report", network)
    return real


def _ac_lines(err):
    return [ln for ln in err.splitlines() if ln.startswith("admob unit country skipped: ")]


def test_admob_calls_retry():
    seen = []

    class Req:
        def __init__(self, out):
            self.out = out

        def execute(self, **kw):
            seen.append(kw)
            return self.out

    class Svc:
        def accounts(self):
            return self

        def get(self, **kw):
            return Req({"reportingTimeZone": "Asia/Kolkata"})

        def apps(self):
            return self

        def list(self, **kw):
            return Req({"apps": []})

        def networkReport(self):
            return self

        def generate(self, **kw):
            return Req([{"footer": {"matchingRowCount": 0}}])
    c = AdMobClient("pub-1111111111", "cid", "csec", "rtok")
    c._svc = Svc()
    c.account_meta()
    c.list_apps()
    assert c._run_report("networkReport", {}) == ([], 0)
    assert seen == [{"num_retries": 3}] * 3


@pytest.mark.parametrize("workers", ["1", "3"])
def test_a_skipped_account_keeps_its_stored_current_month_rows(workers, monkeypatch, capsys):
    today = date(2026, 10, 21)
    world = World(ACCTS)
    base = InMemoryRepo()
    _run(world, base, today - timedelta(days=1), monkeypatch)
    _stale(base, today - timedelta(days=1))
    _orphan(base, today - timedelta(days=1))
    stored = _daily(base.acd, "pub-b")
    _skip(monkeypatch, "pub-b")
    capsys.readouterr()
    _run(world, base, today, monkeypatch, AC_ACCOUNT_WORKERS=workers)
    assert stored and _daily(base.acd, "pub-b") == stored                 # pub-b: its stored rows, all of them
    assert today.isoformat() in base.acd["dates"] and _daily(base.acd, "pub-c")   # the others: this run's rows
    assert "pub-c~app0/gone" not in base.acd["data"]                     # a finished account: replaced as before
    assert list(_daily(base.acd, "pub-z")) == [("pub-z~app0/orph", "C00", "2026-10-20")]   # no account found: kept too
    err = capsys.readouterr().err
    assert _ac_lines(err) == ["admob unit country skipped: RuntimeError"]
    health.FAULTS.clear()
    for ln in err.splitlines():
        health.scan(ln)
    assert health.FAULTS.get("admob unit country") == "RuntimeError"
    health.FAULTS.clear()


@pytest.mark.parametrize("workers", ["1", "3"])
def test_a_failed_chunk_leaves_the_stored_finished_month(workers, monkeypatch, capsys):
    """10 Nov: the window (from 26 Sep) covers October, so the run re-sums it. One failed call in pub-b's October
    chunk must not put pub-b's part of October over its stored whole October; pub-c's October is re-summed."""
    today = date(2026, 11, 10)
    world = World(ACCTS)
    base = InMemoryRepo()
    _run(world, base, today - timedelta(days=1), monkeypatch)
    stored_b, stored_c = _month(base.acm, "pub-b", "2026-10"), _month(base.acm, "pub-c", "2026-10")
    assert stored_b and stored_c
    ref = copy.deepcopy(base)
    _t, calls = _run(world, ref, today, monkeypatch, AC_ACCOUNT_WORKERS=workers)
    fail = next(c[:3] for c in calls if c[0] == "pub-b" and c[3] != ("APP",)
                and date(2026, 10, 5) <= c[1] and c[2] <= date(2026, 10, 25))
    world.fail = {fail}
    capsys.readouterr()
    _run(world, base, today, monkeypatch, AC_ACCOUNT_WORKERS=workers)
    assert not world.fail                                                 # the error happened
    assert _month(base.acm, "pub-b", "2026-10") == stored_b
    assert _month(base.acm, "pub-c", "2026-10") != stored_c               # (values depend on the range asked)
    assert _daily(base.acd, "pub-b") == _daily(ref.acd, "pub-b")          # its November chunk came in whole …
    assert _dups(base.acd, "pub-b") == 0                                  # … and the stored rows did not stay beside it
    assert _ac_lines(capsys.readouterr().err) == ["admob unit country skipped: RuntimeError"]


def test_a_run_where_every_account_finishes_stores_what_it_always_did(monkeypatch, capsys):
    """No cut: the monthly merge gets every rollup and the daily file is replaced by exactly this run's rows."""
    today = date(2026, 11, 10)
    world = World(ACCTS)
    base = InMemoryRepo()
    _run(world, base, today - timedelta(days=1), monkeypatch)
    _stale(base, today - timedelta(days=1))
    before = copy.deepcopy(base.acm)
    got = []
    real = RollupAccumulator.finish

    def finish(self, window_start=None):
        out = real(self, window_start)
        got.append(copy.deepcopy(out))
        return out
    monkeypatch.setattr(RollupAccumulator, "finish", finish)
    capsys.readouterr()
    _run(world, base, today, monkeypatch)
    rollups, daily = got[0]
    assert rollups and daily
    assert json.dumps(base.acm) == json.dumps(nest_monthly(before, rollups))
    assert json.dumps(base.acd, default=str) == json.dumps(nest_daily(daily), default=str)
    assert "pub-c~app0/gone" not in base.acd["data"]
    assert _ac_lines(capsys.readouterr().err) == []


@pytest.mark.parametrize("workers", ["1", "3"])
def test_first_run_of_a_month_keeps_the_month_that_just_ended(workers, monkeypatch, capsys):
    """1 Dec, pub-b skipped: the stored daily file still holds November. pub-b's November cells are summed from those
    stored rows (not lost, not partial from AdMob), the daily file becomes December only, and the next good run sums
    November again from AdMob, the same as if nothing had been cut."""
    world = World(ACCTS)
    base = InMemoryRepo()
    _run(world, base, date(2026, 11, 30), monkeypatch)
    ctrl = copy.deepcopy(base)
    acd = base.acd
    rows = [dict(r, ad_unit_id=u, country=c, app_id=acd["units"][u][0], unit_name=acd["units"][u][1],
                 app_name=acd["units"][u][2], currency_code=acd["units"][u][3])
            for u, by_c in acd["data"].items() if u.startswith("pub-b") for c in by_c for r in daily_series(acd, u, c)]
    want = _month(nest_monthly(None, rollup_adunit_country(rows, date(2026, 12, 1))[0]), "pub-b", "2026-11")
    assert want
    real = _skip(monkeypatch, "pub-b")
    capsys.readouterr()
    _run(world, base, date(2026, 12, 1), monkeypatch, AC_ACCOUNT_WORKERS=workers)
    assert _month(base.acm, "pub-b", "2026-11") == want
    assert _month(base.acm, "pub-c", "2026-11")                           # the others: summed from AdMob as always
    assert base.acd["month"] == "2026-12" and min(base.acd["dates"]) >= "2026-12-01"
    assert _ac_lines(capsys.readouterr().err) == ["admob unit country skipped: RuntimeError"]
    monkeypatch.setattr(FakeClient, "network_report", real)
    for repo in (base, ctrl):
        _run(world, repo, date(2026, 12, 2), monkeypatch, AC_ACCOUNT_WORKERS=workers)
    assert _month(base.acm, "pub-b", "2026-11") == _month(ctrl.acm, "pub-b", "2026-11") != want


def test_a_side_by_side_pull_that_stops_outside_a_chunk_keeps_the_stored_rows(monkeypatch, capsys):
    """AC_ACCOUNT_WORKERS=3: pub-b's own thread cannot even make its client. Its stored current-month rows stay and
    the red banner gets its one line (without the mark the feed only logs 'stopped early' and the rows go)."""
    today = date(2026, 10, 21)
    world = World(ACCTS)
    base = InMemoryRepo()
    _run(world, base, today - timedelta(days=1), monkeypatch)
    stored = _daily(base.acd, "pub-b")
    made = []
    real = FakeClient.__init__

    def init(self, w, acct):
        made.append(acct)
        if acct == "pub-b" and made.count("pub-b") == 2:                  # the second one: made on pub-b's thread
            raise RuntimeError("synthetic")
        real(self, w, acct)
    monkeypatch.setattr(FakeClient, "__init__", init)
    capsys.readouterr()
    _run(world, base, today, monkeypatch, AC_ACCOUNT_WORKERS="3")
    assert made.count("pub-b") == 2
    assert stored and _daily(base.acd, "pub-b") == stored
    assert _ac_lines(capsys.readouterr().err) == ["admob unit country skipped: RuntimeError"]
