"""QA that the API/dataservice serves REAL engine-computed data (not constants)."""

from admob_iq.api import dataservice
from admob_iq.api.main import overview, alerts as alerts_ep, movers as movers_ep


def test_dashboard_is_engine_computed():
    d = dataservice.build_dashboard()
    # KPIs derived from data
    assert d["kpis"]["revenue"] > 0 and d["kpis"]["ecpm"] > 0
    # the declining banner really classifies as declining; the rising ones as strong
    verdicts = {p["name"]: p["verdict"] for p in d["placements"]}
    assert verdicts["Home_Feed_Banner"] == "declining"
    assert verdicts["LevelEnd_Interstitial"] == "strong"
    # a low-health placement scores low
    health = {p["name"]: p["health"] for p in d["placements"]}
    assert health["Bottom_Banner"] < 40 < health["LevelEnd_Interstitial"]


def test_alerts_have_drops_positives_and_country():
    d = dataservice.build_dashboard()
    a = d["alerts"]
    assert a["counts"]["critical"] >= 1 and a["counts"]["improving"] >= 1
    kinds = {x["kind"] for x in a["items"]}
    assert "zero" in kinds and "spike" in kinds and "improve" in kinds
    # zero-value alert is localized to a country
    zero = next(x for x in a["items"] if x["kind"] == "zero")
    assert "ID" in zero["country"]


def test_movers_deductions_mediation_reco():
    d = dataservice.build_dashboard()
    assert d["movers"]["increasing"] and d["movers"]["decreasing"]
    # worst decliner ranked first (most negative)
    assert d["movers"]["decreasing"][0]["name"] == "Bottom_Banner"
    # highest deduction ranked first and flagged IVT
    assert d["deductions"]["rows"][0]["flag"] == "ivt"
    assert d["mediation"]["summary"]["bidding_share"] > 0.5
    assert d["recommendations"]["total_uplift"] > 0


def test_api_endpoints_return_data():
    assert overview()["kpis"]["revenue"] > 0
    assert alerts_ep()["counts"]["critical"] >= 1
    assert len(movers_ep()["increasing"]) >= 1


def _net_row(day, unit, earn, app="Test App", app_id="app-1", acct="pub-x"):
    """Minimal network_daily row for build_from_db (one ad source, one country)."""
    req, matched, impr, clicks = 10000, 9000, 8000, 40
    return dict(report_date=day, account_id=acct, app_id=app_id, app_name=app,
                ad_unit_id=unit, unit_name=unit.split("/")[-1], ad_source="AdMob",
                source_name="AdMob Network", country="US", format="interstitial",
                platform="android", ad_requests=req, matched_requests=matched,
                impressions=impr, clicks=clicks, estimated_earnings_micros=int(earn * 1e6),
                impression_rpm_micros=0, observed_ecpm_micros=0,
                currency_code="USD", is_finalized=True)


def test_dormant_placement_does_not_alert():
    """A placement that stopped serving MONTHS ago must NOT raise a live 'revenue dropped,
    lost $X/day' alert — only recently-active placements can. An identically-shaped drop on a
    currently-active placement MUST still fire, proving the recency gate isn't over-suppressing."""
    from datetime import date, timedelta
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_from_db

    repo = InMemoryRepo()
    latest = date(2026, 7, 25)                      # portfolio's newest finished day
    active = "ca-app-pub-1/1111"                    # last data = latest  -> RECENT
    dormant = "ca-app-pub-1/2222"                   # last data = ~4 months earlier -> STALE
    for i in range(12):                             # same 12-day shape for both: flat then a crash
        earn = 100.0 if i < 11 else 18.0            # ~82% drop on the final day
        repo.upsert_network(_net_row(str(latest - timedelta(days=11 - i)), active, earn))
        old = date(2026, 3, 12) - timedelta(days=11 - i)
        repo.upsert_network(_net_row(str(old), dormant, earn))

    d = build_from_db(repo, today=date(2026, 7, 26))
    alert_ids = {a.get("id") for a in d["alerts"]["items"]}
    assert active in alert_ids, "recently-active placement's drop should still alert"
    assert dormant not in alert_ids, "dormant (months-stale) placement must not alert"


def test_build_from_db_uses_real_fetched_rows():
    """Prove the production path: fetcher -> repo (DB) -> build_from_db -> dashboard."""
    from datetime import date
    from admob_iq.fetch import fetcher
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_from_db, build_dashboard
    repo = InMemoryRepo()
    fetcher.run_once([{"account_id": "pub-mock"}], repo, today=date(2026, 7, 23),
                     mode="mock", rolling_days=10)
    d = build_from_db(repo, today=date(2026, 7, 23))
    assert d["kpis"]["revenue"] > 0                       # computed from fetched rows
    assert d["placements"] and all("verdict" in p for p in d["placements"])
    assert d["apps"] and d["mediation"]["rows"]
    assert set(d.keys()) == set(build_dashboard().keys())  # same frontend contract
    # empty DB gracefully falls back to demo
    assert build_from_db(InMemoryRepo())["kpis"]["revenue"] > 0


def _med_row(day, app, app_id, src, src_name, earn, impr=1000, matched=900, req=1000):
    """One stored mediation row (as upsert_mediation keeps it): daily-by-ad-source."""
    return dict(report_date=day, account_id="pub-x", app_id=app_id, app_name=app,
                ad_unit_id=app_id + "/u1", unit_name="u1", ad_source=src,
                source_name=src_name, country="US", format="interstitial",
                platform="android", ad_requests=req, matched_requests=matched,
                impressions=impr, clicks=5,
                estimated_earnings_micros=int(earn * 1e6), currency_code="USD")


def test_build_mediation_daily_is_compact_and_windowable():
    """Daily-by-source mediation ships date × app × source with [dayidx,rev_micros,impr,matched,req]
    — enough to re-aggregate any period client-side, with NO new AdMob fetch."""
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_mediation_daily
    repo = InMemoryRepo()
    # App A: AdMob + Meta on two days; App B: AdMob only on day 2
    repo.upsert_mediation(_med_row("2026-07-20", "App A", "app-a", "ADMOB", "AdMob Network", 10))
    repo.upsert_mediation(_med_row("2026-07-20", "App A", "app-a", "META", "Meta Audience", 4))
    repo.upsert_mediation(_med_row("2026-07-21", "App A", "app-a", "ADMOB", "AdMob Network", 12))
    repo.upsert_mediation(_med_row("2026-07-21", "App B", "app-b", "ADMOB", "AdMob Network", 7))

    md = build_mediation_daily(repo)
    assert md["dates"] == ["2026-07-20", "2026-07-21"]
    assert md["names"]["META"] == "Meta Audience"
    # App A, Meta: one row on day 0 (2026-07-20), rev 4_000_000 micros
    a_meta = md["by_app"]["App A"]["META"]
    assert a_meta == [[0, 4_000_000, 1000, 900, 1000]]
    # App A, AdMob: day 0 = $10, day 1 = $12
    a_admob = {r[0]: r[1] for r in md["by_app"]["App A"]["ADMOB"]}
    assert a_admob == {0: 10_000_000, 1: 12_000_000}
    # App B only appears on day 1
    assert md["by_app"]["App B"]["ADMOB"] == [[1, 7_000_000, 1000, 900, 1000]]
    # Windowing day 1 only (index 1): portfolio AdMob = 12 + 7 = 19, Meta = 0
    day1 = 1
    admob_d1 = sum(r[1] for app in md["by_app"].values()
                   for r in app.get("ADMOB", []) if r[0] == day1)
    assert admob_d1 == 19_000_000


def test_build_mediation_units_is_per_app_unit_source_day():
    """📡 Ad units × source × day per app ([dayidx, requests, impressions, earnings micros], v 2), the app's own dates; a
    row with no requests, impressions or earnings is left out (earnings alone keep it); a unit's name / format from its
    rows."""
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_mediation_units
    repo = InMemoryRepo()
    repo.upsert_mediation(_med_row("2026-07-20", "App A", "app-a", "ADMOB", "AdMob Network", 10))
    repo.upsert_mediation(_med_row("2026-07-20", "App A", "app-a", "META", "Meta Audience", 4))
    repo.upsert_mediation(_med_row("2026-07-22", "App A", "app-a", "ADMOB", "AdMob Network", 12))
    repo.upsert_mediation(_med_row("2026-07-21", "App B", "app-b", "ADMOB", "AdMob Network", 7))
    zero = _med_row("2026-07-21", "App A", "app-a", "WF", "AdMob Network Waterfall", 0)
    zero.update(ad_requests=0, impressions=0)
    repo.upsert_mediation(zero)
    late = _med_row("2026-07-23", "App B", "app-b", "WF", "AdMob Network Waterfall", 0.5)   # earnings, no request / impr
    late.update(ad_requests=0, impressions=0)
    repo.upsert_mediation(late)
    mu = build_mediation_units(repo)
    assert sorted(mu) == ["App A", "App B"]
    a = mu["App A"]
    assert a["v"] == 2 and a["dates"] == ["2026-07-20", "2026-07-22"]
    assert a["names"] == {"ADMOB": "AdMob Network", "META": "Meta Audience"}
    assert a["units"] == {"app-a/u1": {"n": "u1", "f": "interstitial",
                                       "s": {"ADMOB": [[0, 1000, 1000, 10_000_000], [1, 1000, 1000, 12_000_000]],
                                             "META": [[0, 1000, 1000, 4_000_000]]}}}
    b = mu["App B"]
    assert b["dates"] == ["2026-07-21", "2026-07-23"]
    assert b["units"]["app-b/u1"]["s"] == {"ADMOB": [[0, 1000, 1000, 7_000_000]], "WF": [[1, 0, 0, 500_000]]}
    assert build_mediation_units(InMemoryRepo()) == {}
    # a source / unit renamed in AdMob since: its newest name (the bidding mark on the page reads it)
    for first_old in (True, False):                     # whichever row comes first from the store
        r2, old = InMemoryRepo(), _med_row("2026-07-19", "App A", "app-a", "META", "Meta Audience", 4)
        old.update(source_name="Meta", unit_name="u1 old")
        rows = [old, _med_row("2026-07-20", "App A", "app-a", "META", "Meta Audience", 4)]
        for r in (rows if first_old else rows[::-1]):
            r2.upsert_mediation(r)
        mu = build_mediation_units(r2)
        assert mu["App A"]["names"]["META"] == "Meta Audience" and mu["App A"]["units"]["app-a/u1"]["n"] == "u1"


def test_mediation_units_summary_runs_of_days_with_requests():
    """📡 The list's N/M input: per app → ad unit → "a" (runs of consecutive calendar days with a request from any
    source) and "m" (from a source other than AdMob's own lines: "AdMob Network" / "AdMob Network Waterfall", any case /
    spacing). A day with earnings but no request is no day of either; a unit (an app) without a request day is left out;
    a missing calendar day splits a run even when it is the file's next day."""
    from admob_iq.api.dataservice import mediation_units_summary
    ds = ["2026-07-01", "2026-07-02", "2026-07-03", "2026-07-05", "2026-07-06", "2026-07-31", "2026-08-01"]
    body = {"v": 2, "dates": ds,
            "names": {"A": "AdMob Network", "W": " ADMOB NETWORK WATERFALL ", "M": "Meta Audience Network (bidding)",
                      "P": "Pangle (bidding)"},
            "units": {"u1": {"n": "one", "f": "BANNER", "s": {"A": [[i, 10, 5, 1] for i in range(7)],
                                                              "M": [[1, 3, 0, 0], [2, 4, 1, 2], [5, 1, 0, 0], [6, 1, 0, 0]]}},
                      "u2": {"n": "two", "f": "NATIVE", "s": {"W": [[0, 2, 1, 1], [3, 2, 1, 1]], "A": [[4, 1, 0, 0]]}},
                      "u3": {"n": "three", "f": "BANNER", "s": {"A": [[0, 0, 0, 9]], "P": [[1, 0, 3, 9]]}},   # no request
                      "u4": {"n": "four", "f": "BANNER", "s": {"P": [[3, 5, 0, 0]], "A": [[2, 0, 0, 4]]}}}}
    other = {"v": 2, "dates": ["2026-07-01"], "names": {"A": "AdMob Network"},
             "units": {"x": {"n": "x", "f": "BANNER", "s": {"A": [[0, 0, 0, 5]]}}}}   # earnings only: the app goes
    assert mediation_units_summary({"App A": body, "App B": other}) == {"App A": {
        "u1": {"a": [["2026-07-01", "2026-07-03"], ["2026-07-05", "2026-07-06"], ["2026-07-31", "2026-08-01"]],
               "m": [["2026-07-02", "2026-07-03"], ["2026-07-31", "2026-08-01"]]},     # the month turn: one run
        "u2": {"a": [["2026-07-01", "2026-07-01"], ["2026-07-05", "2026-07-06"]]},     # AdMob's own lines only: no "m"
        "u4": {"a": [["2026-07-05", "2026-07-05"]], "m": [["2026-07-05", "2026-07-05"]]}}}
    assert mediation_units_summary({}) == {}


def test_build_mediation_daily_empty_is_safe():
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_mediation_daily
    md = build_mediation_daily(InMemoryRepo())
    assert md == {"dates": [], "names": {}, "by_app": {}, "currency": "USD"}


def _snap(rd, sd, unit, earn, app="App A", app_id="app-a"):
    return dict(report_date=rd, snapshot_date=sd, account_id="pub-x", app_id=app_id,
                ad_unit_id=unit, country="All", format="interstitial",
                estimated_earnings_micros=int(earn * 1e6), impressions=1000, clicks=5)


def test_build_deductions_daily_captures_real_decay_only():
    """first-vs-latest POST-CLOSE snapshot = the deduction; stable & pre-close cells are excluded."""
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_deductions_daily
    repo = InMemoryRepo()
    repo.upsert_network(_net_row("2026-07-20", "app-a/u1", 100, app="App A", app_id="app-a"))
    # unit u1, report_date 2026-07-20: post-close estimate decays 100 -> 92 -> 88 (a real deduction)
    repo.append_snapshot(_snap("2026-07-20", "2026-07-21", "app-a/u1", 100))
    repo.append_snapshot(_snap("2026-07-20", "2026-07-22", "app-a/u1", 92))
    repo.append_snapshot(_snap("2026-07-20", "2026-07-23", "app-a/u1", 88))
    # unit u2: STABLE post-close (no decay) -> must be excluded
    repo.upsert_network(_net_row("2026-07-20", "app-a/u2", 50, app="App A", app_id="app-a"))
    repo.append_snapshot(_snap("2026-07-20", "2026-07-21", "app-a/u2", 50))
    repo.append_snapshot(_snap("2026-07-20", "2026-07-22", "app-a/u2", 50))
    # unit u1, an INTRADAY-only snapshot (sd == rd) -> not post-close, excluded on its own
    repo.append_snapshot(_snap("2026-07-25", "2026-07-25", "app-a/u1", 30))

    dd = build_deductions_daily(repo)
    assert dd["dates"] == ["2026-07-20"]                      # only the day with a real drop
    assert set(dd["data"].keys()) == {"app-a/u1"}            # stable u2 excluded, intraday-only day excluded
    assert dd["data"]["app-a/u1"] == [[0, 100_000_000, 88_000_000]]   # first=100, latest=88
    assert dd["units"]["app-a/u1"]["app_name"] == "App A"    # name joined from the network report


def test_build_deductions_daily_empty_is_safe():
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_deductions_daily
    dd = build_deductions_daily(InMemoryRepo())
    assert dd == {"dates": [], "units": {}, "data": {}}


def test_revenue_is_admobs_latest_number_never_netted_again():
    """Every run re-pulls the recent days, so the stored row is AdMob's latest (already revised) number: the Overview
    and the Mediation tab show it as is (= the live AdMob); the Deductions data still shows the revision itself."""
    from datetime import date
    from admob_iq.db import InMemoryRepo
    from admob_iq.api.dataservice import build_from_db, build_deductions_daily, build_mediation_daily
    repo = InMemoryRepo()
    repo.upsert_mediation(_med_row("2026-07-20", "App A", "app-a", "ADMOB", "AdMob Network", 88))   # the latest pull
    # post-close snapshots for that unit-day: $100 -> $88 (AdMob revised it by $12; the row above already has it)
    repo.append_snapshot(_snap("2026-07-20", "2026-07-21", "app-a/u1", 100))
    repo.append_snapshot(_snap("2026-07-20", "2026-07-23", "app-a/u1", 88))
    d = build_from_db(repo, today=date(2026, 7, 22))
    pl = [p for p in d["placements"] if p["id"] == "app-a/u1"]
    assert pl, "placement present"
    day = [r for r in pl[0]["daily"] if r[0] == "2026-07-20"][0]
    assert day[1] == 88_000_000, f"the stored (latest) revenue as is, got {day[1]/1e6}"
    med = build_mediation_daily(repo)
    assert sum(c[1] for cells in med["by_app"]["App A"].values() for c in cells) == 88_000_000
    dd = build_deductions_daily(repo)
    assert dd["data"]["app-a/u1"] == [[0, 100_000_000, 88_000_000]]     # the revision itself, unchanged


class _RevisingClient:
    """An AdMob account with one unit on one closed day whose earnings AdMob revises from run to run (synthetic)."""
    DAY = __import__("datetime").date(2026, 1, 10)

    def __init__(self, earn, fail_mediation=False):
        self.earn, self.fail_mediation, self.truncations = earn, fail_mediation, []

    def _row(self, src=None):
        r = {"report_date": self.DAY, "account_id": "pub-x", "app_id": "app~a", "app_name": "App A",
             "ad_unit_id": "app~a/u1", "unit_name": "u1", "country": "All", "format": "BANNER", "platform": "ANDROID",
             "ad_requests": 1000, "matched_requests": 900, "impressions": 800, "clicks": 8,
             "estimated_earnings_micros": self.earn, "currency_code": "USD"}
        if src:
            r.update(ad_source=src, source_name=src, mediation_group="")
        return r

    def network_report(self, s, e, dim_filters=None):
        yield self._row()

    def mediation_report(self, s, e, dim_filters=None):
        if self.fail_mediation:
            raise RuntimeError("synthetic report error")
        yield self._row("AdMob Network")

    def country_report(self, s, e):
        return iter(())

    def placement_country_report(self, s, e):
        return iter(())


def test_a_day_admob_revises_shows_admobs_latest_number_after_every_run(tmp_path, monkeypatch):
    """End to end: AdMob lowers one closed day on each run ($100 → $92 → $88) and every run re-pulls it. After every
    run the stored row, the Overview and the Mediation tab show AdMob's own number for that day — never the revision
    taken a second time (the old code showed $100 → $84 → $76)."""
    from datetime import date
    from admob_iq.db import FileRepo
    from admob_iq.fetch import fetcher
    from admob_iq.api.dataservice import build_from_db, build_mediation_daily
    day = _RevisingClient.DAY
    earn = {date(2026, 1, 11): 100_000_000, date(2026, 1, 12): 92_000_000, date(2026, 1, 13): 88_000_000}
    for t in sorted(earn):
        repo = FileRepo(str(tmp_path))
        monkeypatch.setattr(fetcher, "make_client", lambda acct, *a, _e=earn[t], **k: _RevisingClient(_e))
        fetcher.run_once([{"account_id": "pub-x"}], repo, today=t, mode="mock", rolling_days=7)
        repo.flush()
        repo = FileRepo(str(tmp_path))
        assert [r["estimated_earnings_micros"] for r in repo.fetch_mediation()] == [earn[t]]
        d = build_from_db(repo, today=t)
        pl = [p for p in d["placements"] if p["id"] == "app~a/u1"][0]
        assert [r[1] for r in pl["daily"] if r[0] == str(day)] == [earn[t]], t
        med = build_mediation_daily(repo)
        assert [c[1] for cells in med["by_app"]["App A"].values() for c in cells] == [earn[t]], t
    assert sorted(s["estimated_earnings_micros"] for s in repo.fetch_snapshots()) == sorted(earn.values())
    assert d["kpis_by_range"]["7d"]["revenue"] == 88.0


def test_an_account_whose_report_pull_fails_tells_the_health_banner(tmp_path, monkeypatch, capsys):
    """An account's pull that fails after its network report was stored keeps its last mediation rows (the Overview's
    revenue) — say so on the page: one "admob account skipped: <ErrorType>" line, no account id (labels go public)."""
    from datetime import date
    from admob_iq import health
    from admob_iq.db import FileRepo
    from admob_iq.fetch import fetcher
    repo = FileRepo(str(tmp_path))
    monkeypatch.setattr(fetcher, "make_client", lambda acct, *a, **k: _RevisingClient(92_000_000, fail_mediation=True))
    capsys.readouterr()
    fetcher.run_once([{"account_id": "pub-x"}], repo, today=date(2026, 1, 12), mode="mock", rolling_days=7)
    err = capsys.readouterr().err
    lines = [ln for ln in err.splitlines() if ln.startswith("admob account skipped")]
    assert lines == ["admob account skipped: RuntimeError"] and "pub-x" not in lines[0]
    assert health.SKIP.findall(lines[0]) == [("admob account", "RuntimeError")]


