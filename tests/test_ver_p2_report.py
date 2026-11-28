"""🔢 App version filter, part 2 — 💵 Revenue & Ad units (the App Report, openAppDetail) with an app version picked: the KPI
tiles and the 🎯 ad-units table are that version's ("b" rows of the days the version files cover); Health / Trend "—"; a unit
the version lacks is listed last with "—"; the daily graph, date-wise card and countries view stay All versions and say so.
SYNTHETIC files (tests/ver_support.py), expectations by hand from its per-day tables — version 2.0 is out 4 days (4 … 7 Jan):
per day u1 req 2000 · matched 1500 · impr 900 · clicks 18 · $9, u2 800 · 400 · 100 · 2 · $1; ×4 days →
  u1 8,000 · 6,000 · 3,600 · 72 · $36   u2 3,200 · 1,600 · 400 · 8 · $4   (u3: none in 2.0)   total 11,200 req · 4,000 impr · $40."""
import re

from tests.ver_support import report, rows, text


def units_table(h):
    h = h[h.index("🎯 Har"):]
    return [r for r in rows(h[h.index("<table"):]) if r and r[0] != "Health"]


def kpis(h):
    return dict(re.findall(r'<div class="l">([^<]*)</div><div class="v[^"]*">([^<]*)</div>', h))


def test_the_kpis_and_the_ad_units_table_are_the_versions():
    p = report()["p2"]
    assert kpis(p["v20"]) == {"Revenue": "$40", "Avg eCPM": "$10.00", "Impressions": "4.0k", "Requests": "11.2k", "Match rate": "68%"}   # 7,600 / 11,200
    assert units_table(p["v20"]) == [
        ["—", "Banner Home", "$36", "3.6k", "8.0k", "75%", "60%", "2.00%", "$10.00", "—", "BANNER"],
        ["—", "Inter Exit", "$4.00", "400", "3.2k", "50%", "25%", "2.00%", "$10.00", "—", "INTERSTITIAL"],
        ["—", "Rewarded", "—", "—", "—", "—", "—", "—", "—", "—", "REWARDED"]]          # All versions has it, 2.0 not: last, "—"
    assert "goPlacement('ca-app-pub-0000000000000001/2003')" in p["v20"]                    # a row still opens its Report Card
    # the version AdMob named none: one unit, one day (10 requests, 5 matched, 2 impressions, $0.02)
    assert kpis(p["vNone"]) == {"Revenue": "$0.02", "Avg eCPM": "$10.00", "Impressions": "2", "Requests": "10", "Match rate": "50%"}


def test_all_versions_keeps_its_kpis_spend_tile_and_health():
    p = report()["p2"]
    k = kpis(p["all"])
    assert "Ad spend" in k and k["Revenue"] == "$100"                                      # (the whole Period, the days before the version files too)
    assert "Ad spend" not in kpis(p["v20"])                                                # spend has no version: its tile is not shown
    assert units_table(p["all"])[0][0] == "80"                                              # Health score as before
    assert "all versions" not in p["all"].replace("All versions", "")                       # nothing says "· all versions" without a pick


def test_the_other_views_stay_all_versions_and_say_so():
    p = report()["p2"]
    assert "daily graph · all versions" in text(p["v20"])
    assert "is app ka · all versions" in text(p["v20"])
    assert "countries</b> · all versions" in p["countries"]
    assert "all versions" not in text(p["countriesAll"]).replace("All versions", "")


def test_the_versions_added_up_are_the_all_versions_numbers_on_the_covered_days():
    s = report()["p2"]["sum"]
    assert s["cov"][0] == "2025-12-31" and len(s["cov"]) == 8                              # 29 / 30 Dec: no version data, never counted
    assert s["vers"] == s["all"]                                                            # exact counts and earnings (micros), per ad unit
    assert s["all"]["ca-app-pub-0000000000000001/2001"] == [68_020_000, 6802, 16010, 12405, 136]   # (8 × 1.9 + 4 × 2.0 + "" ... by hand: earnings $68.02)


def test_inr_view_takes_each_days_month_rate():
    # 2.0 out 4 Jan … 7 Jan at ₹99: $10 a day × 4 × 99
    assert kpis(report()["p2"]["inr"])["Revenue"] == "₹3,960"


def test_a_pick_redraws_the_report_inside_a_same_view_rebuild():
    s = report()["p2"]["set"]
    assert s["keep"] and s["keep"][0] >= 1                                                  # SP.keep: the page stays where it is
    assert kpis(s["html"])["Requests"] == "13.6k"                                           # 1.9: 8 days × 1,700


def test_loading_and_no_version_data_leave_the_report_as_it_is():
    p = report()["p2"]
    assert "Loading versions…" in p["loading"] and kpis(p["loading"]) == kpis(p["all"])
    assert "ver-sel" not in p["off"] and "all versions" not in p["off"].replace("All versions", "")
    assert units_table(p["off"]) == units_table(p["all"])


def test_a_period_with_no_day_in_the_version_data_shows_one_line_never_zeros():
    p = report()["p2"]
    line = "Is period ke din app version data me nahi. App version data: 31 Dec 2025 – 7 Jan 2026"
    assert line in text(p["outside"])
    for h in (p["outside"], p["outsideC"]):
        top = text(h).split("daily graph")[0]                                                # (the graph below has its own axis numbers)
        assert "$" not in top and "Revenue" not in kpis(h) and "Impressions" not in kpis(h)
    assert "🎯 Har" not in p["outside"] and "<th>Ad unit</th>" not in p["outside"]          # the units table is the line too
    assert "daily graph · all versions" in text(p["outside"]) and "is app ka · all versions" in text(p["outside"])   # the rest stays, said so
    assert "countries</b> · all versions" in p["outsideC"] and "Is period ke din" not in p["outsideC"].split("countries</b>")[1]   # countries: as they are
