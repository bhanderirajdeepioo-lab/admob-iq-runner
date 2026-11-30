"""🔢 App version filter, part 1 + the shared dropdown/loader — 📡 Ad units · mediation (bquCard) with an app version picked:
ad units / networks / AdMob + Meta revenue from the "a" rows of that version; a unit All versions has but the version not is
listed last with "—". The dropdown itself (newest first, the Period's requests, coverage line), its states and the loader.
SYNTHETIC files only (tests/ver_support.py); every expected number is worked out by hand from its per-day tables:
  yesterday (7 Jan, both 1.9 and 2.0 are out) per day:  1.9  u1 AdMob $3 + Meta $1 (Meta bidding got requests) · u2 AdMob $3, only
  AdMob · u3 AdMob $0.50;   2.0  u1 AdMob $7 + Pangle $2 (Pangle got requests, Meta none) · u2 AdMob $1 + Meta (requests, $0) · no u3."""
import re

from tests.ver_support import APP, report, rows, text

OPT = re.compile(r'<option value="([^"]*)"[^>]*>([^<]*)</option>')


def opts(h):
    return OPT.findall(h)


def table(h):
    """the Ad units card's body rows (cells' text)"""
    h = h[h.index("bqu-h"):]
    return [r for r in rows(h[h.index("<table"):]) if r and r[0] != "Ad unit"]


def test_dropdown_lists_the_newest_version_first_with_the_periods_requests():
    r = report()["pick"]
    # whole Period 29 Dec … 7 Jan (covered 31 Dec … 7 Jan): 2.0 = 4 days × (2000 + 800), 1.9 = 8 × (1000 + 500 + 200), none = 10 — the index's
    # own (all-days) counts, 999999, never shown
    assert opts(r["all"]["html"]) == [("", "All versions"), ("v:2.0", "2.0 · 11.2k requests"), ("v:1.9", "1.9 · 13.6k requests"),
                                      ("v:", "Version not set · 10 requests")]
    # yesterday: only the versions with requests that day (the unnamed one is out on 31 Dec only)
    assert opts(r["yesterday"]["html"]) == [("", "All versions"), ("v:2.0", "2.0 · 2.8k requests"), ("v:1.9", "1.9 · 1.7k requests")]
    # last 7 days (1 … 7 Jan): 2.0 4 × 2800, 1.9 7 × 1700
    assert [t for _, t in opts(r["7d"]["html"])][1:] == ["2.0 · 11.2k requests", "1.9 · 11.9k requests"]
    # a picked version with nothing in the Period stays listed, marked
    assert opts(r["zero"])[-1] == ("v:", "Version not set · 0 in this period")
    assert '<option value="v:" selected>' in r["zero"]


def test_the_coverage_line_says_which_days_and_when_the_period_starts_before_them():
    r = report()["pick"]
    line = lambda h: re.search(r'<div class="verln">([^<]*)</div>', h).group(1)
    assert line(r["yesterday"]["html"]) == "App version data: 31 Dec 2025 – 7 Jan 2026"
    assert line(r["all"]["html"]) == "App version data: 31 Dec 2025 – 7 Jan 2026 · is period ke pehle ke din version data me nahi"


def test_the_dropdown_is_loading_failed_or_absent():
    r = report()["pick"]
    assert "disabled" in r["before"] and "Loading versions…" in r["before"] and "verln" not in r["before"]
    assert "disabled" in r["failed"] and "App version data load nahi hua" in r["failed"]
    assert r["failedAgain"] == 1                                   # a failure sticks for the build: no retry loop (one index request)
    assert r["plain"] == "" and r["off"] == ""                      # an app without version files / a build without DATA.ver
    assert r["gone"] == {"sel": None, "kept": None}                 # a pick the index no longer lists is dropped


def test_a_long_period_loads_no_months_until_a_version_is_picked():
    r = report()["pick"]
    assert len(r["long"]["urls"]) == 1                              # the index only
    assert [t for _, t in opts(r["long"]["html"])] == ["All versions", "2.0", "1.9", "Version not set"]   # overlapping the Period, no numbers
    assert len(r["longPicked"]["urls"]) == 3                        # a pick: the covered months
    assert "11.2k requests" in r["longPicked"]["html"]


def test_with_a_version_picked_the_card_is_that_versions():
    p = report()["p1"]
    assert table(p["all"]) == [["Banner Home banner", "✅ Pangle + Meta", "$10.00", "$1.00"],
                               ["Inter Exit interstitial", "✅ Meta", "$4.00", "$0.00"],
                               ["Rewarded rewarded", "⏳ Baaki", "$0.50", "—"]]
    assert table(p["v20"]) == [["Banner Home banner", "✅ Pangle", "$7.00", "—"],       # Meta won nothing in 2.0: "—", Pangle got the requests
                               ["Inter Exit interstitial", "✅ Meta", "$1.00", "$0.00"],
                               ["Rewarded rewarded", "—", "—", "—"]]                   # All versions has it, 2.0 not: last, "—"
    assert table(p["v19"]) == [["Banner Home banner", "✅ Meta", "$3.00", "$1.00"],
                               ["Inter Exit interstitial", "⏳ Baaki", "$3.00", "—"],
                               ["Rewarded rewarded", "⏳ Baaki", "$0.50", "—"]]
    assert "✅ Mediation ho gaya: <b>2</b> · ⏳ Baaki: <b>0</b> · Is version me nahi: <b>1</b></span>" in p["v20"]
    assert "App version 2.0" in p["v20"] and "App version 1.9" in p["v19"]
    assert "App version" not in re.search(r'class="bqu-h">(.*?)</div>', p["all"]).group(1)      # All versions: the title line names none


def test_a_period_before_the_coverage_counts_only_the_covered_days():
    p = report()["p1"]
    # 29 Dec … 7 Jan, 2.0 is out 4 days: u1 AdMob 4 × $7, u2 4 × $1 (the two days before 31 Dec are never counted as zero or mixed in)
    assert table(p["beforeCov"])[:2] == [["Banner Home banner", "✅ Pangle", "$28.00", "—"], ["Inter Exit interstitial", "✅ Meta", "$4.00", "$0.00"]]
    assert "is period ke pehle ke din version data me nahi" in p["beforeCov"]


def test_inr_view_takes_each_days_month_rate():
    p = report()["p1"]
    # 1.9, 31 Dec at ₹97, 1 … 7 Jan at ₹99: u1 AdMob 3 × (97 + 7 × 99) = 2370, Meta 1 × 790; u3 0.5 × 790 = 395
    assert p["csym"] == "₹"
    assert table(p["inr19"]) == [["Banner Home banner", "✅ Meta", "₹2,370.00", "₹790.00"], ["Inter Exit interstitial", "⏳ Baaki", "₹2,370.00", "—"],
                                 ["Rewarded rewarded", "⏳ Baaki", "₹395.00", "—"]]


def test_the_developer_copy_shows_no_money():
    p = report()["p1"]
    assert table(p["dev"]) == [["Banner Home banner", "✅ Pangle"], ["Inter Exit interstitial", "✅ Meta"], ["Rewarded rewarded", "—"]]
    card = p["dev"][p["dev"].index("bqu-h"):]
    assert "$" not in card and "revenue" not in card.lower()


def test_states_leave_the_all_versions_card_and_no_version_data_changes_nothing():
    p = report()["p1"]
    assert table(p["loading"]) == table(p["all"]) and "Loading versions…" in p["loading"] and "App version 2.0" not in p["loading"]
    assert table(p["failed"]) == table(p["all"]) and "App version data load nahi hua" in p["failed"]
    assert table(p["dropped"]) == table(p["all"]) and "App version 7.7" not in p["dropped"]      # a version the index lacks: All versions
    assert "ver-sel" not in p["off"] and "App version" not in p["off"]                           # no DATA.ver: the card as it was
    assert table(p["off"]) == table(p["all"])
    assert "ver-sel" not in p["allApps"]                                                         # All apps: no dropdown
    assert [r[0] for r in table(p["noAllUnits"])] == ["Banner Home banner", "Inter Exit interstitial"]   # no All versions units file: no "—" rows


def test_a_pick_redraws_the_card_without_moving_the_page():
    s = report()["p1"]["set"]
    assert s["picked"] == "2.0" and s["keep"] and s["keep"][0] >= 1          # drawn inside a same-view rebuild (SP.keep): the page stays put
    assert "App version 2.0" in s["html"]
    assert report()["p1"]["reset"]["picked"] is None and "App version 2.0" not in report()["p1"]["reset"]["html"]   # "All versions" again


def test_loader_one_request_per_file_cached_per_build_late_answers_dropped():
    r = report()["loader"]
    assert len(r["inflight"]) == 1 and r["inflight"][0].startswith("ver_aaaaaaaaaaaa.json.gz?b=")       # two callers, one index request
    assert [u.split("?")[0] for u in r["landed"]["urls"]] == ["ver_aaaaaaaaaaaa.json.gz", "ver_aaaaaaaaaaaa_2025-12.json.gz", "ver_aaaaaaaaaaaa_2026-01.json.gz"]
    assert r["landed"]["cb"] == 1 and r["landed"]["st"] == "ok"                  # (two callers while loading: one call back, the latest)
    assert r["cached"] == {"urls": [], "cb": 1}                                 # the same build: nothing fetched, no call back (no repaint loop)
    assert r["race"] == {"cb": 10, "b": "B2", "st": "ok"}                       # the older build's answer, landing last, never calls back


def test_the_coverage_line_also_says_when_the_period_ends_after_the_version_data():
    h = report()["pick"]["after"]            # the index cut back to end on 2 Jan, the Period runs to 7 Jan
    line = re.search(r'<div class="verln">([^<]*)</div>', h).group(1)
    assert line == ("App version data: 31 Dec 2025 – 2 Jan 2026 · is period ke pehle ke din version data me nahi"
                    " · is period ke baad ke din version data me nahi")
    assert "baad ke din" not in report()["pick"]["yesterday"]["html"]      # a Period inside the data: no note


def test_one_pick_while_files_load_is_one_rebuild_and_a_period_change_still_repaints():
    r = report()["loader"]
    assert r["pickBefore"] >= 1                          # the pick's own redraw (All versions, files still loading) …
    assert r["pickAfter"] == r["pickBefore"] + 1 and r["pickSt"] == "ok"      # … and exactly one rebuild when the files are in
    assert r["period"] == {"c": [0, 1], "st": "ok"}      # a later call for the new months: its call back runs (once), the first one's is superseded


def test_only_the_current_apps_files_are_held_and_verEach_reads_only_the_periods_months():
    r = report()["loader"]
    assert r["heldBefore"] == ["Demo Gallery"] and r["heldAfter"] == ["Plain App"] and r["kept"] == "2.0"
    # 5 Jan alone: 1.9 (3 units) + 2.0 (2 units) = 5 rows; the December file is never opened. With 31 Dec too: +3 (1.9) +1 (unnamed) rows, December read once
    assert r["each"] == {"rows": 5, "read": {"2026-01": 1}, "rows2": 9, "read2": {"2025-12": 1, "2026-01": 1}}


# ── 📈 the card's graph with a version picked (Yesterday = 7 Jan: its 28 days are the page's 29 Dec … 7 Jan; the version files
# cover 31 Dec … 7 Jan; the Period's view loaded January only). By hand: 2.0 (4 … 7 Jan) AdMob u1 $7 + u2 $1 = $8 a day, Meta
# u2's row at $0 (Pangle never counts); 1.9 (31 Dec … 7 Jan) AdMob u1 $3 + u2 $3 + u3 $0.50 = $6.50, Meta u1 $1.
MON = ["ver_aaaaaaaaaaaa.json.gz", "ver_aaaaaaaaaaaa_2026-01.json.gz"]


def _ro(h):
    return text(re.search(r'<div class="bqc-ro" id="bqc-ro">(.*?)</div>', h, re.S).group(1))


def test_a_picked_versions_graph_fetches_the_month_its_days_reach_and_the_table_never_waits():
    c = report()["chart"]["v20"]
    assert c["urls0"] == MON                                          # the Period's view: the index and January
    assert "App version 2.0" in c["first"] and table(c["first"])     # the table at once …
    assert c["first"].count("⏳ Graph ke din load ho rahe hain…") == 2   # … the graph's two boxes, the graph's size
    assert c["urls1"] == MON + ["ver_aaaaaaaaaaaa_2025-12.json.gz"]   # December fetched once, for the graph
    assert c["ser"] == [["2026-01-04", "2026-01-05", "2026-01-06", "2026-01-07"], [8, 8, 8, 8], [0, 0, 0, 0]]   # from its first row
    assert _ro(c["after"]) == "Yesterday · 7 Jan AdMob $8.00 Meta $0.00" and "4 Jan – 7 Jan · 4d" in c["after"]
    v = report()["chart"]["v19"]
    assert v["ser"] == [["2025-12-31"] + ["2026-01-0%d" % d for d in range(1, 8)], [6.5] * 8, [1] * 8]   # December's day too
    assert _ro(v["after"]) == "Yesterday · 7 Jan AdMob $6.50 Meta $1.00" and "31 Dec 2025 – 7 Jan 2026 · 8d" in v["after"]


def test_a_month_the_graph_could_not_load_says_so_and_the_table_stays():
    f = report()["chart"]["failed"]["after"]
    assert f.count("Graph ke din load nahi hue — page refresh karo.") == 2 and "<svg" not in f.split('id="bqc"')[1].split("<table")[0]
    assert "App version 2.0" in f and table(f)



def test_a_hidden_card_fetches_no_month_and_the_shown_one_does():
    h = report()["chart"]["hidden"]
    assert h["urls"] == [] and h["shown"] == ["ver_aaaaaaaaaaaa_2025-12.json.gz"]



def test_the_card_has_one_filter_bar_the_version_then_the_ad_unit_with_the_version_days_under_it():
    # owner, 30 Nov 2026: "design thik kro"
    h = report()["chart"]["v20"]["after"].split('class="bqu-h"')[1]   # the card (the app's own row and table are above it)
    bar = re.search(r'<div class="bqu-bar">(.*?)</div>', h, re.S).group(1)
    assert bar.index('id="ver-sel"') < bar.index('aria-label="Ad unit"')            # both filters, one row, version first
    assert '<div class="verln bqu-cov">App version data: ' in h and h.index('class="bqu-bar"') < h.index('bqu-cov') < h.index('id="bqc"')
    assert 'class="verbox"' not in h                                   # (the other views keep the dropdown's own box)
    assert h.index('id="bqc"') < h.index('class="bqu-sum"') < h.index("<table")      # the graph, then the counts with their table
