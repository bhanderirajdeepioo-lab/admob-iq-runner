"""🔢 App version filter, part 3 — 🔗 Mediation tab with an app picked: KPI row, "Network performance", "Revenue by ad source" and
the app's row in "App-wise" are the version's (the "a" rows summed over the ad units per source, through the page's own
medWindow / _medRowsFrom / _medSummary); Suggestions stay All versions and say so. SYNTHETIC files (tests/ver_support.py);
version 2.0 (4 days, per day over its units): AdMob Network req 2800 · matched 1900 · impr 800 · $8; Pangle (bidding) req 1500 ·
matched 600 · impr 200 · $2; Meta (bidding) req 700 · matched 200 · impr 0 · $0 → ×4 days: AdMob 11,200 / 7,600 → fill 68%, $32,
eCPM $10.00; Pangle 6,000 / 2,400 → 40%, $8; Meta 2,800 / 800 → 29%, $0; total $40 (80% / 20% / 0%); blended fill
(0.68 × 32 + 0.4 × 8) / 40 = 62%."""
import re

from tests.ver_support import report, rows, text


def net_rows(h):
    h = h[h.index("Network performance"):]
    return [r for r in rows(h[:h.index("App-wise")]) if len(r) == 6 and r[0] != "Ad source"]


def kpi(h, label):
    return re.search(r'<div class="l">%s</div><div class="v[^"]*">([^<]*)</div>' % label, h).group(1)


def test_the_network_table_and_kpis_are_the_versions():
    p = report()["p3"]
    assert net_rows(p["v20"]) == [["AdMob Network", "68%", "$10.00", "$32", "80%", "OK"],
                                  ["Pangle (bidding)", "40%", "$10.00", "$8", "20%", "Low fill"],
                                  ["Meta Audience Network (bidding)", "29%", "$0.00", "$0", "0%", "Low fill"]]
    assert (kpi(p["v20"], "Ad sources"), kpi(p["v20"], "Blended fill"), kpi(p["v20"], "Best eCPM"), kpi(p["v20"], "Other mediation")) == ("3", "62%", "AdMob Network", "$8")
    t = text(p["v20"])
    assert "Demo Gallery $40 $32 $8 20.0% Pangle (bidding) · $8" in t                       # the app's row of App-wise
    assert "AdMob Network 80% Pangle (bidding) 20% Meta Audience Network (bidding) 0%" in t   # Revenue by ad source
    assert "💡 Suggestions · all versions 💡 Add Pangle" in t                                  # suggestions: All versions, said so
    assert net_rows(p["v20y"])[0] == ["AdMob Network", "68%", "$10.00", "$8", "80%", "OK"]   # one day (7 Jan): ×1


def test_all_versions_is_unchanged_with_the_dropdown_above_it():
    p = report()["p3"]
    assert net_rows(p["all"]) == [["AdMob Network", "69%", "$11.63", "$84", "84%", "OK"],
                                  ["Meta Audience Network (bidding)", "32%", "$10.00", "$8", "8%", "Low fill"],
                                  ["Pangle (bidding)", "40%", "$10.00", "$8", "8%", "Low fill"]]
    assert "ver-sel" in p["all"] and "all versions" not in p["all"].replace("All versions", "")
    assert "ver-sel" not in p["allApps"]                                                    # All apps: no dropdown
    assert net_rows(p["allApps"]) == net_rows(p["all"])


def test_the_versions_added_up_are_the_all_versions_rows_on_the_covered_days():
    s = report()["p3"]["sum"]
    assert len(s["cov"]) == 8
    assert s["tot"] == s["all"] == {"AdMob Network": 84_020_000, "Meta Audience Network (bidding)": 8_000_000, "Pangle (bidding)": 8_000_000}   # micros


def test_a_version_with_a_single_network_and_the_inr_month_rate():
    p = report()["p3"]
    assert net_rows(p["vNone"]) == [["AdMob Network", "50%", "$10.00", "$0.02", "100%", "OK"]]    # 5 matched / 10 requests: $0.02 keeps its cents (money() below $1)
    assert net_rows(p["inr"])[0][3] == "₹3,168" and net_rows(p["inr"])[1][3] == "₹792"          # 4 days at ₹99: $32 / $8


def test_states_and_no_version_data():
    p = report()["p3"]
    assert "Loading versions…" in p["loading"] and net_rows(p["loading"]) == net_rows(p["all"])
    assert "ver-sel" not in p["off"] and net_rows(p["off"]) == net_rows(p["all"])


def test_a_pick_redraws_the_tab_inside_a_same_view_rebuild():
    s = report()["p3"]["set"]
    assert s["keep"] and s["keep"][0] >= 1 and s["html"] and "Suggestions · all versions" in text(s["html"])


def test_a_period_with_no_day_in_the_version_data_shows_one_line_never_zeros():
    h = report()["p3"]["outside"]
    t = text(h)
    assert "Is period ke din app version data me nahi. App version data: 31 Dec 2025 – 7 Jan 2026" in t
    assert "Ad sources" not in t and "Blended fill" not in t and "Network performance" not in t and "App-wise" not in t and "Revenue by ad source" not in t
    assert "ver-sel" in h and "💡 Suggestions · all versions 💡 Add Pangle" in t            # the dropdown and the suggestions stay
