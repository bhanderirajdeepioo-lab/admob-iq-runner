"""💱 The month-rate gaps — the build side (owner, 28 Nov 2026: every ₹ at its month's rate): the totals the page gets
without their days now come with what it needs — a dated $ total (G1), a month split (G3 mediation, G6 country window), a ₹
companion at the install weeks' rates (G10 cut box). SYNTHETIC data only (made-up names, ids, money, rates); every
expected number worked out by hand beside it. The page side: tests/test_fx_gaps_frontend.py."""

from datetime import date

from admob_iq import roi_build as rb
from admob_iq.api.dataservice import build_from_db
from admob_iq.db import InMemoryRepo
from admob_iq.engine.roas import build_roas
from admob_iq.value_build import fx_month_rate


def test_fx_month_rate_is_the_pages_fxM():
    r = fx_month_rate({"r": {"2026-01": 60, "2026-03": 150, "2026-13": 80, "2026-02": 999}})   # two bad entries skipped
    assert [r(d) for d in ("2026-01-31", "2026-02-15", "2026-03", "2026-07-01", "2025-11-30")] == [60, 60, 150, 150, 60]
    assert fx_month_rate(None) is None and fx_month_rate({"r": {}}) is None


def test_g1_unmatched_spend_dated_total():
    # an unmatched store: ₹900 billed on 31 Jan and on 1 Feb → one rate (₹90) $10 + $10 = $20; at the month rates
    # (Jan ₹60, Feb ₹150) $15 + $6 = $21 — the $ view's total
    spend = {"daily": {"com.example.none": {"2026-01-31": 10e6, "2026-02-01": 10e6}}, "campaigns": {}}
    dated = {"com.example.none": {"2026-01-31": 15e6, "2026-02-01": 6e6}}
    out = build_roas(spend, {}, [], daily_dated=dated, spend_fx="month")
    assert out["unmatched_spend_usd"] == 20e6 and out["unmatched_spend_dated"] == 21e6
    assert "unmatched_spend_dated" not in build_roas(spend, {}, [])              # no dated spend: the payload as before


def _med(day, earn):
    return dict(report_date=day, account_id="pub-x", app_id="app-a", app_name="App A", ad_unit_id="app-a/u1",
                unit_name="u1", ad_source="SRC1", source_name="Demo Network", country="AA", format="interstitial",
                platform="android", ad_requests=1000, matched_requests=900, impressions=1000, clicks=5,
                estimated_earnings_micros=int(earn * 1e6), currency_code="USD")


def test_g3_g6_lifetime_rows_carry_their_month_split():
    # 30–31 Jan $10 a day, 1–2 Feb $8 a day → $36 = Jan $20 + Feb $16, on the mediation rows (all apps and per app) and
    # on the country window's rows (the page takes each month at its rate: ₹ 20 × 60 + 16 × 150 = ₹3,600)
    repo = InMemoryRepo()
    for d, e in (("2026-01-30", 10), ("2026-01-31", 10), ("2026-02-01", 8), ("2026-02-02", 8)):
        repo.upsert_mediation(_med(d, e))
        repo.upsert_country(dict(report_date=d, account_id="pub-x", app_id="app-a", app_name="App A", country="AA",
                                 ad_requests=1000, matched_requests=900, impressions=1000, clicks=5,
                                 estimated_earnings_micros=int(e * 1e6), currency_code="USD"))
    d = build_from_db(repo, today=date(2026, 2, 3))
    want = {"2026-01": 20.0, "2026-02": 16.0}
    assert d["mediation"]["rows"][0]["revenue"] == 36 and d["mediation"]["rows"][0]["rm"] == want
    assert d["mediation"]["by_app"]["App A"]["rows"][0]["rm"] == want
    assert d["countries"][0]["revenue"] == 36 and d["countries"][0]["rm"] == want
    assert d["countries_by_app"]["App A"][0]["rm"] == want


def test_g10_cut_box_rupees_at_install_week_rates():
    # one cut country: 100 installs over the window, 90-day earning $0.30 each → $30; its installs by week: 40 in the week
    # of 26 Jan (₹60), 60 in the week of 2 Feb (₹150) → $30 × (40 × 60 + 60 × 150) ÷ 100 = ₹3,420 (one rate ₹90: ₹2,700).
    # A week outside the window (19 Jan) and another country do not count.
    cty = {"win": {"from": "2026-01-26", "to": "2026-02-08"},
           "rows": [{"cc": "AA", "dec": "Cut", "spend": 50, "n": 100, "rpi": {"90": 0.3}},
                    {"cc": "BB", "dec": "Keep", "spend": 70, "n": 10, "rpi": {"90": 9}}],
           "cut": {"n": 1, "spend": 50, "rev90": 30}}
    ida = {"cset": ["AA", "BB"], "c": {"2026-01-19": {"0": {"n": 999}}, "2026-01-26": {"0": {"n": 40}, "1": {"n": 5}},
                                        "2026-02-02": {"0": {"n": 60}, "1": {"n": 5}, "gap": 1}}}
    month = {"2026-01": 1 / 60, "2026-02": 1 / 150}
    rb._cut_inr(cty, ida, month)
    assert cty["cut"]["rev90_inr"] == 3420
    for m in (None, {"2026-01": 1 / 60}):                    # no table / a week of a month it has not: no companion
        c2 = {**cty, "cut": {"n": 1, "spend": 50, "rev90": 30}}
        rb._cut_inr(c2, ida, m)
        assert "rev90_inr" not in c2["cut"]


def test_g6_placement_country_window_split_by_month():
    # the placement × country report by MONTH: unit u1 in AA — Jan $20 + Feb $16 (two rows, one a month) + BB Feb $4;
    # stored as ONE row a pair (the key has no month) with its month split; the Report Card row then carries rm (the page:
    # ₹ 20 × 60 + 16 × 150 = ₹3,600, one rate ₹150 would say ₹5,400). A row stored before (no split): no rm.
    from admob_iq.fetch.admob_client import AdMobClient
    from admob_iq.fetch.fetcher import pc_rows
    raw = {"dimensionValues": {"APP": {"value": "app-a"}, "AD_UNIT": {"value": "app-a/u1"}, "COUNTRY": {"value": "AA"},
                               "MONTH": {"value": "202601"}},
           "metricValues": {"ESTIMATED_EARNINGS": {"microsValue": "20000000"}, "IMPRESSIONS": {"integerValue": "1000"}}}
    assert AdMobClient._parse(raw)["month"] == "2026-01"
    assert "month" not in AdMobClient._parse({"dimensionValues": {"DATE": {"value": "20260105"}}})

    def r(c, mo, earn, impr):
        return dict(account_id="pub-x", app_id="app-a", app_name="App A", ad_unit_id="app-a/u1", unit_name="u1",
                    country=c, month=mo, ad_requests=impr, matched_requests=impr, impressions=impr, clicks=1,
                    estimated_earnings_micros=int(earn * 1e6), currency_code="USD")
    got = pc_rows([r("AA", "2026-01", 20, 1000), r("AA", "2026-02", 16, 1000), r("BB", "2026-02", 4, 500)])
    aa = next(x for x in got if x["country"] == "AA")
    assert len(got) == 2 and aa["estimated_earnings_micros"] == 36e6 and aa["impressions"] == 2000
    assert aa["rm"] == {"2026-01": 20e6, "2026-02": 16e6}
    assert "rm" not in pc_rows([dict(r("AA", None, 5, 10), month=None)])[0]       # a revenue row with no month: no split
    repo = InMemoryRepo()
    for d in ("2026-01-30", "2026-02-02"):
        repo.upsert_mediation(_med(d, 10))
    repo.placement_country = got + [dict(r("CC", None, 2, 100), ad_unit_id="app-a/u1")]
    bc = {c["country"]: c for c in next(p for p in build_from_db(repo, today=date(2026, 2, 3))["placements"]
                                        if p["id"] == "app-a/u1")["by_country"]}
    assert bc["AA"]["revenue"] == 36 and bc["AA"]["rm"] == {"2026-01": 20.0, "2026-02": 16.0}
    assert bc["BB"]["rm"] == {"2026-02": 4.0} and "rm" not in bc["CC"]
