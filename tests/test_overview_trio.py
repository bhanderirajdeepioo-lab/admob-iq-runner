"""📊 Overview — the Users & revenue row (owner, 7 Dec 2026, on Firebase's Project Overview: "same tino chiz muje hamare
dashboard me chahiye with default 30 days and baki time picker pe jo set ho"), the Revenue & ad spend chart ("30 din ka
dikhna chahiye with today … default 30 days") and the Revenue by app table's eCPM (±%) ("compare with yesterday ki kitne
+ − hua"):
  * three cards — Daily active users (the window's LAST day vs the previous window's last day: his pick "DAU aakhri din ka
    (Firebase jaisa)"), Day 1 retention (Σ came back ÷ Σ new users over the window), Revenue (Σ AdMob earnings) — each the
    Period's days (a one-day Period: 30 days) ending on the metric's own last full day or the Period's end, whichever is
    earlier, vs the same number of days right before; a previous window with under 80% of its days says no %;
  * the 📅 Daily file on its way / failed / an app not in it; the developer copy without the Revenue card; ₹;
  * the chart: a one-day Period → the last 30 days up to today, today marked live; a longer Period → its days;
  * eCPM (±%): each app's eCPM vs the same number of days right before the Period.

tests/overview_trio_frontend.js runs the page's own script on the SYNTHETIC dashboard and 📅 Daily file below (made-up apps,
ids and counts); every expected number is worked out by hand from the per-day values, never through the code under test.
Node runs with LC_ALL=en_US.UTF-8 (toLocaleString follows the machine's locale)."""

import html as H
import json
import os
import re
import shutil
import subprocess
from datetime import date, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")

DAYS = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(69)]   # 1 Jan … 10 Mar
TODAY, LC, GA_TILL = DAYS[-1], DAYS[-2], DAYS[-3]                                  # 10 Mar (part-day) · 9 Mar · 8 Mar (GA4's last)
APPS = ["Demo Gallery", "Puzzle Quest", "Short App", "Quiet App", "New App"]
IDS = {n: "ca-app-pub-000000000000000%d~%d" % (i + 1, 1_000_000_001 + i) for i, n in enumerate(APPS)}


def _earn_impr(app, d):
    """(earnings micros, impressions) of an app's one ad unit on a day, or None (no row)."""
    if app == "Demo Gallery":            # $10 a day, $12 from 8 Feb; 4,000 impressions (3,000 on 9 Mar); today $5 / 1,000
        if d == TODAY:
            return 5_000_000, 1_000
        return (12_000_000 if d >= "2026-02-08" else 10_000_000), (3_000 if d == LC else 4_000)
    if app == "Puzzle Quest":            # $2 / 1,000 every day (today $1 / 500)
        return (1_000_000, 500) if d == TODAY else (2_000_000, 1_000)
    if app == "Short App":               # $1 / 500 from 20 Jan
        return (1_000_000, 500) if d >= "2026-01-20" else None
    if app == "Quiet App":               # $1 / 500 every day; not in the 📅 Daily file
        return 1_000_000, 500
    return (3_000_000, 1_000) if d >= LC else None        # New App: 9 Mar and today only


def _dash():
    pl = []
    for i, n in enumerate(APPS):
        rows = [[d, *ei, 5_000, 4_500, 10] for d in DAYS for ei in [_earn_impr(n, d)] if ei]
        pl.append({"id": "ca-app-pub-0000000000000001/%d" % (2000 + i), "name": "unit_%d" % i, "app": n, "daily": rows})
    return {"currency": "USD", "usd_inr": 90.0, "today_date": TODAY, "latest_complete": LC,
            "generated_at": "2026-03-10T06:00:00Z", "apps_catalog": [], "app_icons": {}, "app_store_ids": {},
            "accounts": [], "known_accounts": ["pub-0000000000000001"],
            "apps": [{"name": n, "account": "pub-0000000000000001", "placements": 1, "revenue": 1.0, "avg_health": 70,
                      "platform": "Android", "ecpm": 1.0, "change_pct": 0, "at_risk": 0, "declining": 0,
                      "health_dist": [1, 0, 0]} for n in APPS],
            "alerts": {"counts": {"critical": 0, "warning": 0, "improving": 0}, "items": []},
            "movers": {"increasing": [], "decreasing": []}, "kpis": {"apps": len(APPS), "accounts": 1, "revenue": 0, "ecpm": 0},
            "placements": pl,
            "active": {"apps": [{"app_id": IDS[n], "app": n, "key": "k%d" % i, "file": "active_k%d.json.gz" % i, "sig": "s",
                                 "status": "ok"} for i, n in enumerate(APPS[:4])],
                       "portfolio": {"file": "active_portfolio.json.gz", "sig": "p1"}}}


def _pf():
    """The 📅 Daily file: per app from its start — a1 (DAU), new (GA4 new users), d1 (came back on day 1; unknown on the
    last day, whose next day has not happened). Demo: DAU 1,000 + 10 a day (1 Jan = 1,000 … 8 Mar = 1,660), 200 new a
    day, 40 back (20%) to 5 Feb, 50 (25%) from 6 Feb, settled to 5 Mar. Puzzle: 500 · 100 · 30. Short (from 1 Feb):
    300 · 50 · 5."""
    def app(n, start, length, a1, new, d1, settled):
        return {"app_id": IDS[n], "app": n, "start": start, "a1": a1, "new": [new] * length,
                "d1": d1 + [None], "data_till": GA_TILL, "settled_till": settled}
    return {"apps": [
        app("Demo Gallery", DAYS[0], 67, [1_000 + 10 * k for k in range(67)], 200, [40 if k <= 35 else 50 for k in range(66)],
            "2026-03-05"),
        app("Puzzle Quest", DAYS[0], 67, [500] * 67, 100, [30] * 66, GA_TILL),
        app("Short App", "2026-02-01", 36, [300] * 36, 50, [5] * 35, GA_TILL)]}


def _dash_gap():
    """No app has an AdMob row on 14 Feb (the date axis skips that day)."""
    d = _dash()
    for p in d["placements"]:
        p["daily"] = [r for r in p["daily"] if r[0] != "2026-02-14"]
    return d


def _pf_lag():
    """The big app (Demo Gallery) one day behind: its GA4 ends 7 Mar (Day 1 known to 6 Mar); the others to 8 Mar."""
    f = _pf()
    a = f["apps"][0]
    a.update(a1=a["a1"][:-1], new=a["new"][:-1], d1=a["d1"][:-2] + [None], data_till="2026-03-07")
    return f


def _pf_gap():
    """The big app with no data on 1 Mar (a GA4 gap): that day's Day 1 would be the small apps' alone."""
    f = _pf()
    f["apps"][0]["a1"][59] = None
    return f


def _pf_bad():
    """Dates the page cannot read (a time on them): never a throw — the arrays' own length, nothing "not final"."""
    f = _pf()
    f["apps"][0].update(data_till="2026-03-08T00:00", settled_till="2026-03-05T00:00")
    return f


@pytest.fixture(scope="module")
def page_html():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def rep(tmp_path_factory, page_html):
    if NODE is None:
        pytest.skip("node is not installed")
    tmp = tmp_path_factory.mktemp("trio")
    (tmp / "fx.json").write_text(json.dumps({"dash": _dash(), "dash_gap": _dash_gap(), "pf": _pf(), "pf_lag": _pf_lag(), "pf_bad": _pf_bad(), "pf_gap": _pf_gap()}))
    (tmp / "app.js").write_text(max(re.findall(r"<script>(.*?)</script>", page_html, re.S), key=len), encoding="utf-8")
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "overview_trio_frontend.js"), str(tmp / "app.js"), str(tmp / "fx.json")],
                         check=True, capture_output=True, text=True, timeout=300, env={**os.environ, "LC_ALL": "en_US.UTF-8"})
    r = json.loads(out.stdout)
    assert r["errors"] == []
    return r["rep"]


def _one(rx, s):
    m = re.search(rx, s, re.S)
    return H.unescape(m.group(1)) if m else None


def cards(h):
    """trioHtml() → {id: {sub, n (headline), ch, cls, title, none, foot ("this | before" ranges), svg}} + the row's class."""
    out = {}
    for c in h.split('<div class="card trio-c" ')[1:]:
        m = re.search(r'<span class="trio-ch (\w*)" title="([^"]*)">([^<]*)</span>', c)
        out[_one(r'data-trio="(\w+)"', c)] = {
            "sub": _one(r'<span class="faint">([^<]*)</span></div>', c), "n": _one(r'<span class="trio-n">([^<]*)</span>', c),
            "ch": m and m.group(3), "cls": m and m.group(1), "title": m and H.unescape(m.group(2)),
            "none": _one(r'<div class="trio-none">([^<]*)</div>', c),
            "foot": " | ".join(re.findall(r'</i>([^<]*)</span>', c.split('<div class="trio-f faint">')[1])) if "trio-f" in c else None,
            "svg": c.split("<svg")[1].split("</svg>")[0] if "<svg" in c else ""}
    out["_row"] = _one(r'<div class="(trio-r[^"]*)">', h)
    return out


def test_n_is_the_periods_days_and_30_for_a_one_day_period(rep):
    assert rep["n"] == {"today": 30, "yesterday": 30, "7d": 7, "30d": 30, "lastmonth": 28, "all": 68}   # All time: 1 Jan … 9 Mar
    assert rep["k"] == ["1.44M", "2.5M", "456.6k", "16k", "950"]      # the axis' short form: 3 digits past a million


def test_windows_end_on_the_metrics_last_day_or_the_periods_end(rep):
    y = rep["wins"]["y"]                                  # Yesterday (9 Mar) is after GA4's 8 Mar: the window ends 8 Mar
    assert (y["cur"][0], y["cur"][-1], len(y["cur"])) == ("2026-02-07", "2026-03-08", 30)
    assert (y["prev"][0], y["prev"][-1], len(y["prev"])) == ("2026-01-08", "2026-02-06", 30)
    lm = rep["wins"]["lm"]                                # Last month (Feb) ends before 8 Mar: the window is February
    assert (lm["cur"][0], lm["cur"][-1], lm["prev"][0], lm["prev"][-1]) == ("2026-02-01", "2026-02-28", "2026-01-04", "2026-01-31")


def test_an_app_one_day_period_30_days(rep):
    c = cards(rep["html"]["app_y"])
    assert c["_row"] == "trio-r trio-3"
    # DAU: 8 Mar 1,660 vs 6 Feb 1,360 → +22.1%; 8 Mar is after the file's settled day (5 Mar) → "not final"
    assert c["dau"]["n"] == "1,660" and (c["dau"]["ch"], c["dau"]["cls"]) == ("+22.1%", "up")
    assert c["dau"]["sub"] == "8 Mar · GA4 · not final" and c["dau"]["title"] == "Pichhle 30 din (8 Jan–6 Feb): 1,360"
    assert c["dau"]["foot"] == "7 Feb–8 Mar | 8 Jan–6 Feb"
    # Day 1: 8 Mar has no day-1 number yet → its window ends 7 Mar: 50/200 every day vs 40/200 → 25.0% vs 20.0%
    assert (c["d1"]["n"], c["d1"]["ch"], c["d1"]["foot"]) == ("25.0%", "+25.0%", "6 Feb–7 Mar | 7 Jan–5 Feb")
    assert c["d1"]["title"] == "Pichhle 30 din (7 Jan–5 Feb): 20.0%" and c["d1"]["sub"] == "30-day avg · new users back next day"
    # Revenue: 8 Feb … 9 Mar = 30 × $12 = $360 vs 9 Jan … 7 Feb = 30 × $10 = $300 → +20.0%; today's $5 never counts
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["foot"]) == ("$360", "+20.0%", "8 Feb–9 Mar | 9 Jan–7 Feb")
    assert c["rev"]["title"] == "Pichhle 30 din (9 Jan–7 Feb): $300" and c["rev"]["sub"] == "30-day total · AdMob"


def test_today_is_the_same_30_days_as_yesterday(rep):
    ids = lambda h: re.sub(r"(btc|gBT)\d+", r"\1", h)               # each drawing's own id number aside
    assert ids(rep["html"]["app_today"]) == ids(rep["html"]["app_y"])


def test_seven_days_follow_the_period(rep):
    c = cards(rep["html"]["app_7d"])
    assert (c["d1"]["sub"], c["rev"]["sub"]) == ("7-day avg · new users back next day", "7-day total · AdMob")
    assert (c["dau"]["n"], c["dau"]["ch"], c["dau"]["foot"]) == ("1,660", "+4.4%", "2 Mar–8 Mar | 23 Feb–1 Mar")  # 1,660 vs 1,590
    assert (c["d1"]["n"], c["d1"]["ch"], c["d1"]["cls"], c["d1"]["foot"]) == ("25.0%", "0.0%", "", "1 Mar–7 Mar | 22 Feb–28 Feb")
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["foot"]) == ("$84", "0.0%", "3 Mar–9 Mar | 24 Feb–2 Mar")     # 7 × $12 each


def test_last_month_ends_on_its_last_day(rep):
    c = cards(rep["html"]["app_lm"])
    assert c["rev"]["sub"] == "28-day total · AdMob"
    # DAU 28 Feb 1,580 vs 31 Jan 1,300 → +21.5%; 28 Feb is settled → no "not final"
    assert (c["dau"]["n"], c["dau"]["ch"], c["dau"]["sub"]) == ("1,580", "+21.5%", "28 Feb · GA4")
    # Day 1: Feb = 5 days × 40 + 23 × 50 = 1,350 of 28 × 200 = 5,600 → 24.1% vs 20.0% → +20.5%
    assert (c["d1"]["n"], c["d1"]["ch"], c["d1"]["foot"]) == ("24.1%", "+20.5%", "1 Feb–28 Feb | 4 Jan–31 Jan")
    # Revenue: 7 × $10 + 21 × $12 = $322 vs 28 × $10 = $280 → +15.0%
    assert (c["rev"]["n"], c["rev"]["ch"]) == ("$322", "+15.0%")


def test_a_day_with_no_admob_rows_still_counts_in_the_period(rep):
    # Last month = 1 … 28 Feb (28 calendar days) though the date axis skips 14 Feb: Revenue 7 × $10 + 20 × $12 = $310 vs
    # 4 … 31 Jan 28 × $10 = $280 → +10.7% (never 2 … 28 Feb); DAU 28 Feb 1,580 vs 31 Jan 1,300 → +21.5%
    c = cards(rep["html"]["gap_lm"])
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["sub"], c["rev"]["foot"]) == ("$310", "+10.7%", "28-day total · AdMob",
                                                                                 "1 Feb–28 Feb | 4 Jan–31 Jan")
    assert (c["dau"]["n"], c["dau"]["ch"]) == ("1,580", "+21.5%")


def test_a_custom_range_up_to_today_starts_on_its_first_day(rep):
    # Custom 1 Feb … 10 Mar (today, a part-day): 37 days, 1 Feb … 9 Mar = 7 × $10 + 30 × $12 = $430 vs the 37 days before
    # (data from 1 Jan: 31 of 37 days ≥ 80%) 31 × $10 = $310 → +38.7%
    c = cards(rep["html"]["cus_today"])
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["sub"]) == ("$430", "+38.7%", "37-day total · AdMob")
    assert c["rev"]["foot"].split(" | ")[0] == "1 Feb–9 Mar"


def test_rupees_and_the_developer_copy(rep):
    c = cards(rep["html"]["app_inr"])
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["title"]) == ("₹32,400", "+20.0%", "Pichhle 30 din (9 Jan–7 Feb): ₹27,000")
    assert c["dau"]["n"] == "1,660" and c["d1"]["n"] == "25.0%"
    d = cards(rep["html"]["app_dev"])
    assert "rev" not in d and d["_row"] == "trio-r trio-2" and d["dau"]["n"] == "1,660"
    assert "$" not in rep["html"]["app_dev"] and "₹" not in rep["html"]["app_dev"]


def test_flat_app_and_a_short_history_gets_no_percent(rep):
    p = cards(rep["html"]["puzzle"])
    assert (p["dau"]["n"], p["dau"]["ch"], p["dau"]["sub"], p["d1"]["n"], p["rev"]["n"], p["rev"]["ch"]) == (
        "500", "0.0%", "8 Mar · GA4", "30.0%", "$60", "0.0%")
    s = cards(rep["html"]["short"])         # GA4 from 1 Feb: 6 (DAU) / 5 (Day 1) of the 30 days before; revenue 19 of 30 (< 80%)
    assert (s["dau"]["n"], s["dau"]["ch"], s["d1"]["n"], s["d1"]["ch"], s["rev"]["n"], s["rev"]["ch"]) == (
        "300", None, "10.0%", None, "$30", None)


def test_all_apps_add_up_the_visible_apps(rep):
    c = cards(rep["html"]["all_y"])
    # DAU 8 Mar: 1,660 + 500 + 300 = 2,460 vs 6 Feb: 1,360 + 500 + 300 = 2,160 → +13.9%
    assert (c["dau"]["n"], c["dau"]["ch"], c["dau"]["sub"]) == ("2,460", "+13.9%", "8 Mar · GA4 · not final")
    # Day 1 (6 Feb … 7 Mar): (1,500 + 900 + 150) / (6,000 + 3,000 + 1,500) = 24.3% vs (1,200 + 900 + 25) / (6,000 + 3,000 + 250)
    # = 23.0% → +5.7% (Short App's 5 days in the window before count with their own new users)
    assert (c["d1"]["n"], c["d1"]["ch"]) == ("24.3%", "+5.7%")
    # Revenue 8 Feb … 9 Mar: 360 + 60 + 30 + 30 + 3 = $483 vs 300 + 60 + 19 + 30 = $409 → +18.1%
    assert (c["rev"]["n"], c["rev"]["ch"]) == ("$483", "+18.1%")
    w = cards(rep["html"]["all_7d"])
    assert (w["dau"]["n"], w["dau"]["ch"], w["d1"]["ch"], w["rev"]["n"], w["rev"]["ch"]) == ("2,460", "+2.9%", "0.0%", "$115", "+2.7%")


def test_no_ga4_data_says_so_and_loading_fetches_once(rep):
    c = cards(rep["html"]["quiet"])         # an app not in the file: both GA4 cards say so, revenue stays
    assert (c["dau"]["none"], c["d1"]["none"], c["dau"]["n"], c["rev"]["n"]) == ("GA4 data nahi", "GA4 data nahi", None, "$30")
    for k in ("err", "all_err"):            # the file failed: said so, with a Try again that fetches it again
        h = rep["html"][k]
        assert h.count('<div class="trio-none">⚠️ GA4 data load nahi hua. <span class="lnk" '
                       'onclick="ACTPFERR=false;loadACTPf(trioPaint);trioPaint()">Try again</span></div>') == 2
        assert cards(h)["rev"]["n"] in ("$360", "$483")
    L = rep["loading"]
    assert L["off"] == []                    # another screen on show: no fetch
    assert L["ACTPFL"] is True and L["calls"] == ["active_portfolio.json.gz?v=p1 only-if-cached", "active_portfolio.json.gz?v=p1"]   # its content's fingerprint: the shell keeps it on the device
    assert L["med"] == ["mediation_daily.json?b=2026-03-10T06%3A00%3A00Z"]    # kept for this build only
    assert L["all"] == ["active_portfolio.json.gz", "mediation_daily.json"]
    for h in (L["h"], L["h2"]):
        c = cards(h)
        assert c["dau"]["none"] == c["d1"]["none"] == "⏳ GA4 data load ho raha hai…" and c["rev"]["n"] == "$360"


@pytest.mark.parametrize("key, more", [("newer", 7), ("newer_all", None)])      # an app · All apps
def test_new_data_never_takes_the_ga4_numbers_away(rep, key, more):
    R = rep[key]
    first, new, failed, again, landed = R["seen"]
    n0 = int(cards(first["h"])["dau"]["n"].replace(",", ""))
    html = [re.sub(r"(btc|gBT)\d+", r"\1", x["h"]) for x in R["seen"]]   # (a chart's ids count up with every drawing)
    sign = re.compile(r" · ⚠️ Naya data load nahi hua\. <span class=\"lnk\" onclick=\"[^\"]*\">Try again</span>")
    assert [len(sign.findall(x)) for x in html] == [0, 0, 2, 0, 0]               # (a failed one: both cards say so, until it is asked again)
    html[2] = sign.sub("", html[2])
    assert html[0] == html[1] == html[2] == html[3] != html[4]   # on its way · failed · asked again: the numbers (and their day) stay
    assert (new["asked"], failed["err"]) == (["active_portfolio.json.gz?v=p2"], True)
    assert (again["asked"], again["err"]) == (["active_portfolio.json.gz?v=p2"] * 2, False)   # the same build's next look asks again
    assert (int(cards(landed["h"])["dau"]["n"].replace(",", "")) == n0 + more if more else n0 > 0) and R["old"] == [None, 0]   # (and this device is not asked for an older copy: numbers are there)
    assert [x["tab"] for x in R["seen"]] == [True, False, False, False, True]   # the 👥 tab: only with the file of its own rows
    assert R["gone"] == [None, None]


def test_an_older_file_that_lands_after_the_new_data_is_not_the_new_one(rep):
    a, b = rep["late"]
    v = ["active_portfolio.json.gz?v=p1", "active_portfolio.json.gz?v=p2"]
    assert (a["asked"], a["calls"], a["has"], a["old"], a["L"]) == (v, ["trio"], False, True, True)   # the 👥 tab is not called yet
    assert (b["asked"], b["calls"], b["has"], b["old"], b["L"], b["sig"]) == (v, ["trio", "act", "trio"], True, False, False, "p2")
    n = [int(cards(x["h"])["dau"]["n"].replace(",", "")) for x in (a, b)]
    assert n[1] == n[0] + 7


def test_the_devices_older_file_fills_the_cards_until_the_new_one_is_here(rep):
    K, wait = rep["kept"], "⏳ GA4 data load ho raha hai…"
    n = lambda x: int(cards(x["h"])["dau"]["n"].replace(",", ""))
    for k in ("app", "all", "fails", "none", "newapp"):         # the new one is asked once, as ever; the 👥 tab waits for it
        assert K[k]["a"]["asked"] == K[k]["b"]["asked"] == ["active_portfolio.json.gz?v=p1"] and K[k]["a"]["tab"] is False
    assert n(K["app"]["b"]) == n(K["app"]["a"]) + 7 and n(K["all"]["b"]) > n(K["all"]["a"])
    for k in ("app", "all"):
        assert K[k]["a"]["has"] == [False, True, True, False] and K[k]["b"]["has"] == [True, False, False, False] and K[k]["drawn"] == ["trio"]
        assert wait not in K[k]["a"]["h"] and cards(K[k]["a"]["h"])["d1"]["n"]
    f, sign = K["fails"]["b"], ' · ⚠️ Naya data load nahi hua. <span class="lnk" onclick="ACTPFERR=false;loadACTPf(trioPaint);trioPaint()">Try again</span></span></div>'
    assert n(f) == n(K["fails"]["a"]) and f["has"] == [False, True, False, True]      # the new one does not come: the last numbers stay, and both cards say so
    same = lambda h: re.sub(r"(btc|gBT)\d+", r"\1", h)           # (a chart's ids count up with every drawing)
    assert f["h"].count(sign) == 2 and same(f["h"].replace(sign, "</span></div>")) == same(K["fails"]["a"]["h"])
    none, new = K["none"], K["newapp"]                           # no copy here, or one without this app: on its way, then its numbers
    for x in (none, new):
        assert cards(x["a"]["h"])["dau"]["none"] == cards(x["a"]["h"])["d1"]["none"] == wait and n(x["b"]) > 0
    assert none["drawn"] == []
    for k, has in (("late", [True, False, False, False]), ("late_moved", [False, True, True, False])):      # this device's copy read later than the line answered: never over a newer one
        assert K[k]["has"] == has and n(K[k]) == n(K["app"]["b"])


def test_the_totals_never_start_an_app_short_while_the_list_of_apps_is_on_its_way(rep):
    L, html = rep["list"], lambda k: re.sub(r"(btc|gBT)\d+", r"\1", rep["list"][k]["h"])
    a = L["names"]
    assert L["wait"]["ids"] == L["here"]["ids"] == [a[0]] + a[2:] and html("wait") == html("here")
    assert L["old_build"]["ids"] == a[1:] and html("old_build") != html("here")
    assert L["nothing_picked"]["ids"] == a[1:]                   # the list is here, no account in it: the known accounts' apps, as ever


def test_the_loader_calls_back_every_waiting_view_once(rep):
    q = rep["queue"]
    for mode in ("ok", "err"):               # the row started it, then the 👥 tab opened (twice) and a view that throws
        assert q[mode]["before"] == {"n": 1, "L": True, "q": 3}
        a = q[mode]["after"]
        assert (a["calls"], a["L"], a["q"]) == (["trio", "boom", "act"], False, 0)
        assert (a["err"], a["has"]) == ((False, True) if mode == "ok" else (True, False))
    for mode in ("tab_ok", "tab_err"):       # the 👥 tab started it, the Overview off screen: the row repainted too
        assert q[mode]["before"] == {"n": 1, "L": True, "q": 1}
        a = q[mode]["after"]
        assert (a["calls"], a["q"], a["err"]) == (["act", "trio"], 0, mode == "tab_err")
    assert q["boomLogged"] == 2


def test_ga4_cards_only_with_the_file_and_the_tab(rep):
    for k in ("off", "noptr"):               # a partner's 👥 tab off / no 📅 Daily file: Revenue alone, full width
        c = cards(rep["html"][k])
        assert sorted(x for x in c if x != "_row") == ["rev"] and c["_row"] == "trio-r trio-1"
    assert rep["html"]["dev_off"] == ""      # the developer copy without GA4: no row
    assert cards(rep["html"]["app_y"])["_row"] == "trio-r trio-3"


def test_all_apps_day_1_waits_for_a_big_app_a_day_behind(rep):
    c = cards(rep["html"]["lag"])
    # DAU: 8 Mar misses the big app (≈67% of the usual DAU) → 7 Mar: 1,650 + 500 + 300 = 2,450 vs 5 Feb 2,150 → +14.0%
    assert (c["dau"]["n"], c["dau"]["ch"], c["dau"]["sub"]) == ("2,450", "+14.0%", "7 Mar · GA4 · not final")
    # Day 1: 7 Mar has the small apps' alone (the big app's needs 8 Mar) → its last day is 6 Mar: 5 Feb … 6 Mar =
    # (40 + 29×50 + 900 + 150) ÷ (6,000 + 3,000 + 1,500) = 24.2% vs 6 Jan … 4 Feb (1,200 + 900 + 20) ÷ 9,200 = 23.0% → +5.0%
    assert (c["d1"]["n"], c["d1"]["ch"], c["d1"]["foot"]) == ("24.2%", "+5.0%", "5 Feb–6 Mar | 6 Jan–4 Feb")


def test_all_apps_day_1_skips_a_day_a_big_app_is_missing(rep):
    # 1 Mar: the big app has no data → no Day 1 that day (never the small apps' 35 of 150 alone); 2 Mar: 50 + 30 + 5 of 350
    assert rep["gap"] == [None, [85, 350]]


def test_a_throw_leaves_a_note_never_a_blank_overview(rep):
    t = rep["throw"]
    assert t["logged"] == 1 and t["h"] == ('<div class="ov-trio" id="ov-trio"><div class="card faint" style="font-size:12.5px">'
                                           '⚠️ Users &amp; revenue cards abhi dikh nahi paye.</div></div>')


def test_a_date_with_a_time_on_it_never_throws(rep):
    c = cards(rep["html"]["bad_till"])
    assert (c["dau"]["n"], c["dau"]["sub"], c["d1"]["n"]) == ("1,660", "8 Mar · GA4", "25.0%")


def _shade_w(ov):
    """the Revenue & ad spend chart's hatched (live) part's width"""
    svg = ov.split('class="ov-chart card"')[1].split("</svg>")[0]
    return float(re.search(r'width="([\d.]+)" height="[\d.]+" fill="url\(#[^)]*h\)"', svg).group(1))


def test_all_companies_revenue_ends_on_the_earliest_companys_last_full_day(rep):
    a = rep["allco"]
    assert (a["norm"]["rev"], a["lag"]["rev"], a["lag"]["app"]) == (LC, "2026-03-08", LC)
    # 7 Feb … 8 Mar: Demo 10 + 29×12 = 358, Puzzle 60, Short 30, Quiet 30 = $478 vs 8 Jan … 6 Feb: 300 + 60 + 18 + 30 = $408
    c = cards(a["lag"]["html"])
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["foot"]) == ("$478", "+17.2%", "7 Feb–8 Mar | 8 Jan–6 Feb")
    # the chart: live from the company a day behind's today (9 Mar) — one day more than today alone
    assert _tag(a["lag"]["ov"]) == "30 days · today live"
    assert _shade_w(a["lag"]["ov"]) > _shade_w(a["norm"]["ov"]) > 0


def test_the_rows_container_rules_close_on_their_own_line(page_html):
    # tests read the page's CSS an @container block at a time, up to a line "}": a one-line block made that read run on
    # over ~540 lines of other rules (the Review map's among them)
    blocks = [m.group(0) for m in re.finditer(r"@container[^{]*\{[\s\S]*?\n\}", page_html) if ".trio-r" in m.group(0)]
    assert len(blocks) == 2 and all(b.count("\n") <= 3 and "@container" not in b[1:] for b in blocks)


def test_grid_rows_never_share_a_cell(page_html):
    # ≤1000px: Needs attention under Top movers (row 7 → 8 with the new rows); the hub's app view closes up its moved rows
    assert ".ov-movers{grid-column:1;grid-row:7}" in page_html and ".ov-attn{grid-column:1/-1;grid-row:8}" in page_html
    assert ".ov.ov-nk>.ov-apps{grid-row:3}.ov.ov-nk>.ov-datewise{grid-row:4}.ov.ov-nk>.ov-movers,.ov.ov-nk>.ov-attn{grid-row:5}" in page_html
    assert "@media(min-width:761px) and (max-width:1000px){.ov.ov-nk>.ov-attn{grid-row:6}}" in page_html


def _tag(h):
    return _one(r'<div class="ov-chart card"><div class="ct"><h3>.*?</h3><span class="tag">([^<]*)</span>', h)


def test_chart_30_days_with_today_live_on_a_one_day_period(rep):
    ov = rep["ov"]
    for k in ("all_y", "all_today", "app_y"):
        assert _tag(ov[k]) == "30 days · today live"
        assert ov[k].index('id="ov-trio"') < ov[k].index('class="ov-chart card"')
    assert _tag(ov["all_7d"]) == "7 days"


def _ecpm(h, app):
    row = re.search(r"openAppDetail\('%s'\)\">(.*?)</tr>" % re.escape(app), h, re.S).group(1)
    m = re.search(r'<td title="([^"]*)">([^<]*)<div class="(\w*)"[^>]*>\(([^)]*)\)</div></td>', row)
    return (H.unescape(m.group(1)), m.group(2), m.group(3), m.group(4)) if m else None


def test_ecpm_cell_compares_with_the_days_right_before(rep):
    ov = rep["ov"]
    # Yesterday 9 Mar: $12 / 3,000 = $4.00 vs 8 Mar $12 / 4,000 = $3.00 → +33.3%
    assert _ecpm(ov["all_y"], "Demo Gallery") == ("Pichhle din (8 Mar) ka eCPM $3.00 — usse +33.3%", "$4.00", "up", "+33.3%")
    assert _ecpm(ov["all_y"], "Puzzle Quest")[1:] == ("$2.00", "", "0.0%")
    assert _ecpm(ov["all_y"], "New App") is None and "$3.00" in re.search(r"openAppDetail\('New App'\)\">(.*?)</tr>", ov["all_y"], re.S).group(1)
    # 7 days (3 … 9 Mar): $84 / 27,000 = $3.11 vs 24 Feb … 2 Mar $84 / 28,000 = $3.00 → +3.7%
    assert _ecpm(ov["all_7d"], "Demo Gallery") == ("Pichhle 7 din (24 Feb–2 Mar) ka eCPM $3.00 — usse +3.7%", "$3.11", "up", "+3.7%")
    # Today (part-day) $5 / 1,000 = $5.00 vs yesterday $4.00 → +25.0%
    assert _ecpm(ov["all_today"], "Demo Gallery") == ("Pichhle din (9 Mar) ka eCPM $4.00 — usse +25.0%", "$5.00", "up", "+25.0%")


def test_the_hub_puts_the_row_and_the_chart_under_the_period_tiles(page_html):
    assert "['.ov>.ov-trio','.ov>.ov-chart'].forEach(q=>{ const e=s.querySelector(q); if(e) p.appendChild(e); });" in page_html
    assert ".ov-trio{grid-column:1/-1;grid-row:3;min-width:0}" in page_html and ".ov-chart{grid-column:1/-1;grid-row:4}" in page_html
    assert "📊 More · revenue table, date-wise</span>" in page_html


def test_a_card_chart_is_drawn_once_at_its_width(rep):
    f = rep["fit"]
    # the row is a full-width card's inner width (btcGuessW) + 2·17 padding: 1280px → 976 + 34 = 1010 ≥ 900: 3 a row,
    # (1010 − 2·14) / 3 − 34 = 293 (never the 976 of a full-width card); the developer copy's 2 cards: (1010 − 14) / 2 − 34 = 464;
    # 1000px → 696 + 34 = 730: Users + Day 1 a row, (730 − 14) / 2 − 34 = 324, Revenue under them at 696; 430px → 374 + 34 = 408:
    # one a row at 374
    assert (f["dw"], f["dev"], f["w1000"], f["w430"]) == ([293, 293, 293], [464, 464], [324, 324, 696], [374, 374, 374])
    assert (f["at293"], f["at199"], f["at150"]) == (0, 0, 0)     # at its width / under 240 (drawn at 240): no redraw
    assert (f["at300"], f["at330"]) == (1, 1)                    # a real change of width still redraws


def test_the_hover_names_both_days_and_shows_both_values(rep):
    c = rep["html"]["app_y"].split('data-trio="dau"')[1]
    pts = json.loads(H.unescape(re.search(r"data-pts='([^']*)'", c).group(1)))
    # 7 Feb (DAU 1,370) vs 8 Jan (1,070); 8 Mar (1,660) vs 6 Feb (1,360) — exact, where the axis says 1.4k
    assert {k: pts[0][k] for k in "lvs"} == {"l": "7 Feb vs 8 Jan", "v": "1,370", "s": "1,070"}
    assert {k: pts[-1][k] for k in "lvs"} == {"l": "8 Mar vs 6 Feb", "v": "1,660", "s": "1,360"}
    r = rep["html"]["app_inr"].split('data-trio="rev"')[1]          # ₹: 9 Mar $12 × 90 = ₹1,080 vs 7 Feb $10 × 90 = ₹900
    last = json.loads(H.unescape(re.search(r"data-pts='([^']*)'", r).group(1)))[-1]
    assert {k: last[k] for k in "lvs"} == {"l": "9 Mar vs 7 Feb", "v": "₹1,080", "s": "₹900"}


def test_not_final_days_are_hatched_and_no_area_under_a_hugging_scale(rep):
    y = cards(rep["html"]["app_y"])
    # settled to 5 Mar: DAU 6 … 8 Mar not final; Day 1 of 5 … 7 Mar waits for 6 … 8 Mar
    assert "not final</text>" in y["dau"]["svg"] and "not final</text>" in y["d1"]["svg"] and "not final</text>" not in y["rev"]["svg"]
    for k in ("app_lm", "puzzle"):                 # February / an app settled to its last day: nothing hatched
        c = cards(rep["html"][k])
        assert "not final</text>" not in c["dau"]["svg"] + c["d1"]["svg"], k
    for c in (y["dau"], y["d1"], y["rev"]):        # the scale hugs the data: a line, no area (an area must start at 0)
        assert c["svg"] and not re.search(r'<path d="[^"]*" fill="url\(#[^)"]*gBT\d+\)"', c["svg"])
    assert 'paint-order="stroke"' in y["dau"]["svg"]   # the end value keeps a halo where a line runs under it


def test_the_chart_title_has_no_trailing_portfolio(rep):
    assert _one(r'<div class="ov-chart card"><div class="ct"><h3>(.*?)</h3>', rep["ov"]["all_y"]) == "Revenue trend"


def test_all_time_starts_on_each_metrics_first_day_and_compares_with_nothing(rep):
    # the account's All time is 1 Jan … 9 Mar (68 days); each card from its own first day, no "before" window, no %
    c = cards(rep["html"]["app_all"])            # Demo: GA4 1 Jan … 8 Mar, Day 1 to 7 Mar, AdMob 1 Jan … 9 Mar
    assert (c["dau"]["n"], c["dau"]["ch"], c["dau"]["foot"]) == ("1,660", None, "1 Jan–8 Mar")
    # Day 1: 36 days at 40/200 (1 Jan … 5 Feb) + 30 at 50/200 (6 Feb … 7 Mar) = 2,940 / 13,200 = 22.3%
    assert (c["d1"]["n"], c["d1"]["sub"], c["d1"]["foot"]) == ("22.3%", "66-day avg · new users back next day", "1 Jan–7 Mar")
    # Revenue: 38 × $10 (1 Jan … 7 Feb) + 30 × $12 (8 Feb … 9 Mar) = $740
    assert (c["rev"]["n"], c["rev"]["sub"], c["rev"]["foot"]) == ("$740", "68-day total · AdMob", "1 Jan–9 Mar")
    s = cards(rep["html"]["short_all"])          # a newer app: its own days, never the account's 68
    assert (s["dau"]["n"], s["dau"]["foot"]) == ("300", "1 Feb–8 Mar")
    assert (s["d1"]["n"], s["d1"]["sub"], s["d1"]["foot"]) == ("10.0%", "35-day avg · new users back next day", "1 Feb–7 Mar")   # 5 / 50
    assert (s["rev"]["n"], s["rev"]["sub"], s["rev"]["foot"]) == ("$49", "49-day total · AdMob", "20 Jan–9 Mar")   # 49 × $1
    a = cards(rep["html"]["all_all"])            # All apps: from the first day any app has
    assert (a["dau"]["n"], a["dau"]["foot"]) == ("2,460", "1 Jan–8 Mar")                                   # 1,660 + 500 + 300
    assert (a["rev"]["n"], a["rev"]["sub"], a["rev"]["foot"]) == ("$996", "68-day total · AdMob", "1 Jan–9 Mar")   # 740+136+68+49+3
    for k in ("app_all", "short_all", "all_all"):
        for i, x in cards(rep["html"][k]).items():
            if i == "_row":
                continue
            pts = json.loads(H.unescape(re.search(r"data-pts='([^']*)'", x["svg"]).group(1)))
            assert x["ch"] is None and 'stroke-dasharray="5 4"' not in x["svg"] and " | " not in x["foot"], (k, i)
            assert not any(" vs " in p["l"] or p.get("s") for p in pts), (k, i)            # the hover: its own day alone
    # a dot a day only while days sit 6+ units apart: at 293px Short App's 36 days of DAU are 7.1 apart, its 49 of revenue 5.2
    dots = {k: {i: x["svg"].count("</circle>") for i, x in cards(rep["html"][k]).items() if i != "_row"} for k in ("app_all", "short_all", "all_all")}
    assert dots == {"app_all": {"dau": 0, "d1": 0, "rev": 0}, "short_all": {"dau": 36, "d1": 35, "rev": 0}, "all_all": {"dau": 0, "d1": 0, "rev": 0}}
    y = cards(rep["html"]["app_y"])["dau"]       # a 30-day Period keeps its dashed "before" line and a dot a day
    assert 'stroke-dasharray="5 4"' in y["svg"] and y["svg"].count("</circle>") == 30


def test_dense_charts_draw_no_per_day_dots(rep):
    # a 390px chart: [the line's day dots, its end dot, the ad spend's day dots, faded day dots] — 30 days keep a dot a day,
    # 60 days sit under 6 units apart: the end dot and the 3 faded days alone (a faded dot is the 👥 tab's only mark of a
    # test install before launch)
    assert rep["dots"] == {"1": [1, 1, 1, 1], "30": [30, 1, 30, 3], "60": [3, 1, 0, 3]}
