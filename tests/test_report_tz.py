"""The build's report time zone ("today" and every day boundary). refresh.yml passes REPORT_TIMEZONE from a repo
variable so a set zone needs no live AdMob read; unset or "" keeps the account read; a failed read falls back to
Pacific AND says so in the house form, so the red banner shows it (audit 30 Nov 2026: tz-fallback-pacific / F4).
Offline: the AdMob client is a fake; synthetic ids only."""
import os
from datetime import datetime

import pytest
import yaml

from admob_iq import build_static as bs, health
from admob_iq.fetch import admob_client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Stop(BaseException):
    """Ends build() right after the time zone is chosen (BaseException: no `except Exception` swallows it)."""


@pytest.fixture
def run(monkeypatch, tmp_path):
    health.FAULTS.clear()
    calls, seen, meta = [], {}, {}

    class FakeClient:
        def __init__(self, *a, **k):
            calls.append(a)

        def account_meta(self):
            if isinstance(meta["v"], Exception):
                raise meta["v"]
            return meta["v"]

    class DT(datetime):
        @classmethod
        def now(cls, tz=None):
            seen["tz"] = str(tz)
            return datetime.now(tz)

    def stop(*a, **k):
        raise _Stop

    monkeypatch.setattr(admob_client, "AdMobClient", FakeClient)
    monkeypatch.setattr(bs, "datetime", DT)
    monkeypatch.setattr(bs, "FileRepo", stop)
    monkeypatch.setattr(bs, "resolve_accounts", lambda: [{"account_id": "pub-1111111111", "refresh_token": "t"}])
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id.example.test")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s")
    monkeypatch.delenv("REPORT_TIMEZONE", raising=False)

    def go(answer=None):
        meta["v"] = answer if answer is not None else {"reporting_tz": "Asia/Kolkata"}
        with pytest.raises(_Stop):
            bs.build(out_dir=str(tmp_path / "site"), data_dir=str(tmp_path / "data"), mode="live")
        return seen.get("tz"), len(calls)

    yield go
    health.FAULTS.clear()


def test_refresh_passes_report_timezone_from_a_repo_variable():
    with open(os.path.join(ROOT, ".github", "workflows", "refresh.yml"), encoding="utf-8") as f:
        wf = yaml.safe_load(f)
    env = [st for st in wf["jobs"]["refresh"]["steps"] if st.get("name") == "Build dashboard + send alerts"][0]["env"]
    assert env["REPORT_TIMEZONE"] == "${{ vars.REPORT_TIMEZONE }}"


def test_a_set_zone_is_used_with_no_admob_read(run, monkeypatch):
    monkeypatch.setenv("REPORT_TIMEZONE", "Asia/Tokyo")
    assert run() == ("Asia/Tokyo", 0)


@pytest.mark.parametrize("unset", [True, False])
def test_unset_or_empty_variable_reads_the_account_zone(run, monkeypatch, unset):
    if not unset:
        monkeypatch.setenv("REPORT_TIMEZONE", "")                       # an unset repo variable arrives as ""
    assert run() == ("Asia/Kolkata", 1)


def test_a_failed_read_falls_back_to_pacific_and_reaches_the_banner(run, capsys):
    assert run(ConnectionError("pub-1111111111 refused")) == ("America/Los_Angeles", 1)
    err = capsys.readouterr().err
    for line in err.splitlines():
        health.scan(line)
    assert health.FAULTS == {"account timezone": "ConnectionError"}
    line = [x for x in err.splitlines() if x.startswith("account timezone skipped")]
    assert line == ["account timezone skipped: ConnectionError"]    # the type only: never the message (ids)


@pytest.mark.parametrize("val", [None, ""])
def test_the_api_build_reads_pacific_when_the_variable_is_unset_or_empty(monkeypatch, val):
    """build_from_db(repo) with no `today` (api/main.py): an unset variable arrives as "" from refresh.yml; that must
    read Pacific too, not ZoneInfo("") → the UTC date."""
    import zoneinfo
    from admob_iq.api.dataservice import build_from_db
    from admob_iq.db import InMemoryRepo
    seen, real = [], zoneinfo.ZoneInfo
    monkeypatch.setattr(zoneinfo, "ZoneInfo", lambda key: seen.append(key) or real(key))
    if val is None:
        monkeypatch.delenv("REPORT_TIMEZONE", raising=False)
    else:
        monkeypatch.setenv("REPORT_TIMEZONE", val)
    from tests.test_api_data import _net_row
    repo = InMemoryRepo()
    repo.upsert_network(_net_row("2026-07-25", "ca-app-pub-1111111111/3333333333", 10.0))
    build_from_db(repo)
    assert seen[:1] == ["America/Los_Angeles"]
