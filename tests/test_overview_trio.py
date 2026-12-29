"""📊 Overview — the Users & revenue row (owner, 7 Dec 2026, on Firebase's Project Overview: "same tino chiz muje hamare
dashboard me chahiye with default 30 days and baki time picker pe jo set ho"), the Revenue & ad spend chart ("30 din ka
dikhna chahiye with today … default 30 days") and the Revenue by app table's eCPM (±%) ("compare with yesterday ki kitne
+ − hua"):
  * the cards — Daily active users (the window's LAST day vs the previous window's last day: his pick "DAU aakhri din ka
    (Firebase jaisa)"), Day 1 retention (Σ came back ÷ Σ new users over the window), Revenue (Σ AdMob earnings) — each the
    Period's days (a one-day Period: 30 days) ending on the metric's own last full day or the Period's end, whichever is
    earlier, vs the same number of days right before; a previous window with under 80% of its days says no %;
  * Day N (owner, 28 Dec 2026: "day 1 to rahega hi, baki ke day 7 aur sab bhi add hoga"): the same card for Day 7 / 14 / 30 /
    45 / 60, picked in its title; one country for the whole row, GA4 from its own lazy file, revenue from AdMob's rows;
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
            # AdMob by country (each app's top 50): Demo from 1 Feb — XA $3 a day (no row on 20 Feb); the others all along, XB
            "countries_daily": {"Demo Gallery": {"XA": [[d, 3_000_000, 900, 1, 1, 1] for d in DAYS[31:] if d != "2026-02-20"],
                                                 "XB": [[d, 7_000_000, 900, 1, 1, 1] for d in DAYS[31:]]},
                                **{n: {"XB": [[r[0], r[1], r[2], 1, 1, 1] for r in p["daily"]]} for n, p in zip(APPS[1:], pl[1:])}},
            "active": {"apps": [{"app_id": IDS[n], "app": n, "key": "k%d" % i, "file": "active_k%d.json.gz" % i, "sig": "s",
                                 "status": "ok"} for i, n in enumerate(APPS[:4])],
                       "portfolio": {"file": "active_portfolio.json.gz", "sig": "p1"}}}


def _pf():
    """The 📅 Daily file: per app from its start — a1 (DAU), new (GA4 new users), d1 (came back on day 1; unknown on the
    last day, whose next day has not happened). Demo: DAU 1,000 + 10 a day (1 Jan = 1,000 … 8 Mar = 1,660), 200 new a
    day, 40 back (20%) to 5 Feb, 50 (25%) from 6 Feb, settled to 5 Mar. Puzzle: 500 · 100 · 30. Short (from 1 Feb):
    300 · 50 · 5."""
    def app(n, start, length, a1, new, d1, settled, d7):
        return {"app_id": IDS[n], "app": n, "start": start, "a1": a1, "new": [new] * length,
                "d1": d1 + [None], "d7": d7 + [None] * 7, "data_till": GA_TILL, "settled_till": settled}
    return {"apps": [
        app("Demo Gallery", DAYS[0], 67, [1_000 + 10 * k for k in range(67)], 200, [40 if k <= 35 else 50 for k in range(66)],
            "2026-03-05", [16 if k <= 29 else 20 for k in range(60)]),
        app("Puzzle Quest", DAYS[0], 67, [500] * 67, 100, [30] * 66, GA_TILL, [10] * 60),
        app("Short App", "2026-02-01", 36, [300] * 36, 50, [5] * 35, GA_TILL, [2] * 29)]}


def _pf_cc():
    """… with Day 14 … 60 and each app's users a day by country (Short App: none from XA; XA outside Puzzle's AdMob top 50):
    back on day 30 / 60 — Demo 10 / 6 of 200, Puzzle 4 / 2 of 100, Short 1 / – of 50."""
    f = _pf()
    for a, d30, d60 in zip(f["apps"], (10, 4, 1), (6, 2, 0)):
        n = len(a["a1"])
        a.update(d14=[d30] * (n - 14), d30=[d30] * (n - 30), d45=[d60] * max(0, n - 45), d60=[d60] * max(0, n - 60))
    for a, cc in zip(f["apps"], ({"XA": 100, "XB": 1000.4, "XC": 0.2}, {"XA": 5, "XB": 400}, {"XB": 300})):
        a["cc"] = cc
    f["cc_sig"] = "c1"
    return f


def _cc_xa():
    """Country XA's file: Demo 100 users a day (0 on 5 Mar), 50 new, 10 back on day 1, 5 on day 7 (5 Feb's GA4 named only
    partly: 5.5); Puzzle from 4 Jan: 5 users, 2 new, 1 back on day 1, nobody on day 7."""
    return {"v": 1, "cc": "XA", "apps": [
        {"app_id": IDS["Demo Gallery"], "start": DAYS[0], "data_till": GA_TILL, "a1": [100] * 63 + [0] + [100] * 3, "new": [50] * 67,
         "d1": [10] * 66, "d7": [5] * 35 + [5.5] + [5] * 24, "d14": [4] * 53, "d30": [2] * 37, "d45": [1] * 22, "d60": [1] * 7},
        {"app_id": IDS["Puzzle Quest"], "start": DAYS[3], "data_till": GA_TILL, "a1": [5] * 64, "new": [2] * 64, "d1": [1] * 63,
         "d7": [0] * 57, "d14": [0] * 50, "d30": [0] * 34, "d45": [0] * 19, "d60": [0] * 4}]}


def _dash_dn():
    """… with the ROI section's money by days since install (roi_dn.json.gz)."""
    return dict(_dash(), roi={"file": "roi.json.gz", "v": 1, "apps": {}, "dn": {"v": "r1", "n": [0, 1, 7, 14, 30]}})


def _roi_dn():
    """The money each install day's users brought on day N, read through 8 Mar (AdMob: 9 Mar). Demo: day 7 $0.20 for the installs
    to 30 Jan, $0.30 after; Puzzle $0.10; Short App (GA4 from 1 Feb) $0.05. Quiet and New App: no GA4. The countries: read
    through 7 Mar, Short App's not at all."""
    def app(n, at, cty, **r):
        w = {k: [v(DAYS[at + i]) if callable(v) else v for i in range(67 - at - int(k[1:]))] for k, v in r.items()}
        return dict({"app_id": IDS[n], "app": n, "start": DAYS[at], **w}, **({"cty": cty} if cty else {}))
    return {"v": 1, "apps": [app("Demo Gallery", 0, "2026-03-07", r0=1, r1=.5, r7=lambda d: .2 if d <= "2026-01-30" else .3, r14=.1, r30=.05),
                             app("Puzzle Quest", 0, "2026-03-07", r0=.4, r1=.2, r7=.1, r14=.1, r30=0),
                             app("Short App", 31, None, r0=.1, r1=.1, r7=.05, r14=0, r30=0)]}


def _roi_dn_xa(puzzle=None):
    """… from country XA: Demo's first money there on the installs of 5 Jan ($0.02 on day 7); nothing from Puzzle's, or `puzzle` $ a day."""
    return {"v": 1, "apps": [{"app_id": IDS[n], "app": n, "start": DAYS[4], **{"r%d" % k: [x] * (62 - k) for k in (0, 1, 7, 14, 30)}}
                             for n, x in (("Demo Gallery", .02), ("Puzzle Quest", puzzle)) if x]}


def _cty_xa(to="2026-03-09"):
    """XA's own money file: Puzzle Quest $1 a day there, a country past its top 50, up to the day `to` — and Demo's older numbers of it, which
    the page has itself."""
    return {"v": 1, "to": to, "apps": [{"app": a, "rows": [[d, m] for d in DAYS if d <= to]} for a, m in (("Demo Gallery", 9_000_000), ("Puzzle Quest", 1_000_000))]}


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
    (tmp / "fx.json").write_text(json.dumps({"dash": _dash(), "dash_gap": _dash_gap(), "pf": _pf(), "pf_lag": _pf_lag(), "pf_bad": _pf_bad(), "pf_gap": _pf_gap(),
                                             "pf_cc": _pf_cc(), "cc_xa": _cc_xa(), "dash_dn": _dash_dn(), "roi_dn": _roi_dn(), "roi_dn_xa": _roi_dn_xa(),
                                             "roi_dn_xa_half": _roi_dn_xa(.02), "roi_dn_xa_few": _roi_dn_xa(.0002),
                                             "cty_xa": _cty_xa(), "cty_xa_old": _cty_xa("2026-03-06")}))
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
    assert c["_row"] == "trio-r trio-4" and list(c) == ["dau", "d1", "dn", "rev", "_row"]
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
    # (data from 1 Jan: 31 of 37 days ≥ 80%): the same 31 days, 1 × $10 + 30 × $12 = $370 vs 31 × $10 = $310 → +19.4%
    c = cards(rep["html"]["cus_today"])
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["sub"]) == ("$430", "+19.4%", "37-day total · AdMob")
    assert c["rev"]["title"] == "Pichhle 31 din (26 Dec 2025–31 Jan 2026): $310 · ab ke wahi 31 din: $370"
    assert c["rev"]["foot"].split(" | ")[0] == "1 Feb–9 Mar"


def test_rupees_and_the_developer_copy(rep):
    c = cards(rep["html"]["app_inr"])
    assert (c["rev"]["n"], c["rev"]["ch"], c["rev"]["title"]) == ("₹32,400", "+20.0%", "Pichhle 30 din (9 Jan–7 Feb): ₹27,000")
    assert c["dau"]["n"] == "1,660" and c["d1"]["n"] == "25.0%"
    d = cards(rep["html"]["app_dev"])
    assert "rev" not in d and d["_row"] == "trio-r trio-3" and d["dau"]["n"] == "1,660"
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
    c = cards(rep["html"]["quiet"])         # an app not in the file: every GA4 card says so, revenue stays
    assert {c[k]["none"] for k in ("dau", "d1", "dn")} == {"GA4 data nahi"} and (c["dau"]["n"], c["rev"]["n"]) == (None, "$30")
    for k in ("err", "all_err"):            # the file failed: said so, with a Try again that fetches it again
        h = rep["html"][k]
        assert h.count('<div class="trio-none">⚠️ GA4 data load nahi hua. <button type="button" class="lnk" '
                       'onclick="ACTPFERR=false;loadACTPf(trioPaint);trioPaint()">Try again</button></div>') == 3
        assert cards(h)["rev"]["n"] in ("$360", "$483")
    L = rep["loading"]
    assert L["off"] == []                    # another screen on show: no fetch
    assert L["ACTPFL"] is True and L["calls"] == ["active_portfolio.json.gz?v=p1 only-if-cached", "active_portfolio.json.gz?v=p1"]   # its content's fingerprint: the shell keeps it on the device
    assert L["med"] == ["mediation_daily.json?b=2026-03-10T06%3A00%3A00Z"]    # kept for this build only
    assert L["all"] == ["active_portfolio.json.gz", "mediation_daily.json"]
    for h in (L["h"], L["h2"]):
        c = cards(h)
        assert {c[k]["none"] for k in ("dau", "d1", "dn")} == {"⏳ GA4 data load ho raha hai…"} and c["rev"]["n"] == "$360"


@pytest.mark.parametrize("key, more", [("newer", 7), ("newer_all", None)])      # an app · All apps
def test_new_data_never_takes_the_ga4_numbers_away(rep, key, more):
    R = rep[key]
    first, new, failed, again, landed = R["seen"]
    n0 = int(cards(first["h"])["dau"]["n"].replace(",", ""))
    html = [re.sub(r"(btc|gBT)\d+", r"\1", x["h"]) for x in R["seen"]]   # (a chart's ids count up with every drawing)
    sign = re.compile(r" · ⚠️ Naya data load nahi hua\. <button type=\"button\" class=\"lnk\" onclick=\"[^\"]*\">Try again</button>")
    assert [len(sign.findall(x)) for x in html] == [0, 0, 3, 0, 0]               # (a failed one: every GA4 card says so, until it is asked again)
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
    f, sign = K["fails"]["b"], ' · ⚠️ Naya data load nahi hua. <button type="button" class="lnk" onclick="ACTPFERR=false;loadACTPf(trioPaint);trioPaint()">Try again</button></span></div>'
    assert n(f) == n(K["fails"]["a"]) and f["has"] == [False, True, False, True]      # the new one does not come: the last numbers stay, and every GA4 card says so
    same = lambda h: re.sub(r"(btc|gBT)\d+", r"\1", h)           # (a chart's ids count up with every drawing)
    assert f["h"].count(sign) == 3 and same(f["h"].replace(sign, "</span></div>")) == same(K["fails"]["a"]["h"])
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


def test_a_period_without_a_day_of_data_shows_no_other_days(rep):
    """Last year of a company that began this year: the four cards and the chart say so, as the tiles above them do (never
    the newest 30 days under "Last year"). A company with GA4 only has no AdMob day in any Period: its newest days stay."""
    for k in ("nd", "nd_app"):
        c = cards(rep["html"][k])
        assert {x: c[x]["none"] for x in ("dau", "d1", "dn", "rev")} == dict.fromkeys(("dau", "d1", "dn", "rev"), "Is period me data nahi")
        assert "<svg" not in rep["html"][k] and "trio-wt" not in rep["html"][k]
    chart = rep["ov"]["nd"].split('<div class="ov-chart card">')[1].split('<div class="lgd">')[0]
    assert _tag(rep["ov"]["nd"]) == "is range me data nahi" and "No trend data" in chart and "<svg" not in chart
    assert "⏳" not in rep["half"]["nd"] and rep["half"]["nd"].count("Is period me data nahi") == 4      # (an app's older days still on their way: not said here)
    g = cards(rep["ga4only"])
    assert g["dau"]["n"] and g["d1"]["n"] and g["dau"]["none"] is None


def test_ga4_cards_only_with_the_file_and_the_tab(rep):
    for k in ("off", "noptr"):               # a partner's 👥 tab off / no 📅 Daily file: Revenue alone, full width
        c = cards(rep["html"][k])
        assert sorted(x for x in c if x != "_row") == ["rev"] and c["_row"] == "trio-r trio-1"
    assert rep["html"]["dev_off"] == ""      # the developer copy without GA4: no row
    assert cards(rep["html"]["app_y"])["_row"] == "trio-r trio-4"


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


def _days(h):
    """the Day N picker: (its days, the picked one)"""
    o = re.findall(r'<option value="(\d+)"( selected)?>', h.split('id="trio-dn"')[1].split("</select>")[0])
    return [int(x) for x, _ in o], [int(x) for x, on in o if on]


def test_day_n_is_picked_in_the_cards_title_and_ends_on_its_own_last_install_day(rep):
    R = rep["dayn"]
    c = cards(R["d7"])
    # Day 7 needs 7 more days: GA4's last 8 Mar → install days 31 Jan … 1 Mar at 20 / 200 = 10.0% vs 1 … 30 Jan 16 / 200 = 8.0%
    assert (c["dn"]["n"], c["dn"]["ch"], c["dn"]["foot"]) == ("10.0%", "+25.0%", "31 Jan–1 Mar | 1 Jan–30 Jan")
    assert c["dn"]["sub"] == "30-day avg · back on day 7" and "not final</text>" in c["dn"]["svg"]   # 1 Mar + 7 is after 5 Mar
    assert c["d1"]["n"] == "25.0%" and _days(R["d7"]) == ([7, 14, 30, 45, 60], [7])      # Day 1 keeps its own card
    # Day 30 (install days to 6 Feb): 10 / 200; the 30 days before have 7 in the data: no %. The pick is kept on this device
    d = cards(R["d30"])["dn"]
    assert (d["n"], d["ch"], d["foot"], R["kept"], _days(R["d30"])[1]) == ("5.0%", None, "8 Jan–6 Feb | 9 Dec 2025–7 Jan 2026", "30", [30])
    assert "not final</text>" in d["svg"]
    # All apps, 8 Jan … 6 Feb: (30 × 10 + 30 × 4 + 6 × 1) / (6,000 + 3,000 + 300) = 426 / 9,300
    assert cards(R["d30_all"])["dn"]["n"] == "4.6%"


def test_an_app_too_young_for_day_n_shows_its_own_days_or_says_so(rep):
    R = rep["dayn"]
    s = cards(R["d30_short"])["dn"]          # from 1 Feb: 6 install days with a Day 30, 6 users back in all
    assert (s["n"], s["sub"], s["foot"], s["ch"]) == ("2.0%", "6-day avg · back on day 30 · kam data", "1 Feb–6 Feb", None)
    d = cards(R["d60"])["dn"]                # 1 … 7 Jan: 6 / 200
    assert (d["n"], d["sub"], d["foot"]) == ("3.0%", "7-day avg · back on day 60", "1 Jan–7 Jan")
    assert cards(R["d60_all_time"])["dn"]["foot"] == "1 Jan–7 Jan"
    assert cards(R["d60_short"])["dn"]["none"] == "Day 60 ka data nahi: 60 din purani install abhi nahi"
    assert _days(R["d60_old"]) == ([7], [7]) and cards(R["d60_old"])["dn"]["n"] == "10.0%"     # an older file: the days it has


def _ccs(h):
    """the Country control: (the buttons' codes, the pressed one, the select's options, the picked one)"""
    b = re.findall(r'id="trio-cc-(\w*)" aria-pressed="(\w+)"', h)
    o = re.findall(r'<option value="(\w*)"([^>]*)>([^<]*)</option>', h.split('id="trio-ccs"')[1].split("</select>")[0])
    return [c for c, _ in b], [c for c, on in b if on == "true"], [H.unescape(t) for _, _, t in o[1:]], [c for c, a, _ in o if "selected" in a]


def test_the_country_control_lists_the_apps_countries_by_users(rep):
    one_, all_ = _ccs(rep["dayn"]["d7"]), _ccs(rep["dayn"]["d30_all"])
    assert one_[0] == ["", "XB", "XA", "XC"] and one_[1] == [""] and one_[3] == [""]
    assert [x.split(" · ")[1] for x in one_[2]] == ["1,000 users / day", "100 users / day", "<1 users / day"]
    assert [x.split(" · ")[1] for x in all_[2]] == ["1,700 users / day", "105 users / day", "<1 users / day"]   # Σ the visible apps
    assert 'id="trio-ccs"' not in rep["html"]["app_y"]           # no app has its countries yet: no control


def test_one_country_for_the_whole_row(rep):
    R, flag = rep["cc"], "\U0001F1FD\U0001F1E6 XA · "
    w = cards(R["loading"])                  # the file on its way: GA4 cards wait, revenue is on the page already
    assert {w[k]["none"] for k in ("dau", "d1", "dn")} == {"⏳ GA4 data load ho raha hai…"} and w["rev"]["n"] == "$87"
    assert R["asked"] == ["active_cc_XA.json.gz?v=p1"] and R["painted"] == 2     # asked once; the pick and the file: the row drawn
    a = cards(R["app"])
    assert _ccs(R["app"])[1] == ["XA"] and all(a[k]["sub"].startswith(flag) for k in ("dau", "d1", "dn", "rev"))
    # Demo from XA: 100 users on 8 Mar; Day 1 10 / 50; Day 7 5 / 50, one day 5.5 (GA4 named only a part): 150.5 / 1,500, marked
    assert (a["dau"]["n"], a["d1"]["n"], a["dn"]["n"], a["dn"]["ch"]) == ("100", "20.0%", "10.0%", "+0.3%")
    assert "≈ Jin users ki country GA4 ne nahi batayi, unhe sab countries me baanta hai" in R["app"].split('data-trio="dn"')[1].split('data-trio="rev"')[0]
    assert R["app"].count("≈ Jin") == 1
    # Revenue: $3 a day, 29 of 8 Feb … 9 Mar (no row on 20 Feb = 0); the rows by country start on 1 Feb: no % on 7 days of 30
    assert (a["rev"]["n"], a["rev"]["ch"], a["rev"]["foot"]) == ("$87", None, "8 Feb–9 Mar | 9 Jan–7 Feb")
    # a day with nobody from there is 0, never a missing day: 5 Mar on the DAU line
    on = lambda h, d: next(p["v"] for p in json.loads(H.unescape(re.search(r"data-pts='([^']*)'", h.split('data-trio="dau"')[1]).group(1))) if p["l"].startswith(d))
    assert on(R["app"], "5 Mar") == "0" and on(R["all"], "5 Mar") == "5"                 # (all apps: Puzzle's five)
    assert all("not final</text>" in a[k]["svg"] for k in ("dau", "d1", "dn"))


def test_one_country_over_all_apps_and_the_developer_copy(rep):
    c = cards(rep["cc"]["all"])
    # 100 + 5; Day 1 (6 Feb … 7 Mar): (300 + 30) / (1,500 + 60); Day 7 (31 Jan … 1 Mar): 150.5 / 1,560; revenue: Demo's alone
    assert (c["dau"]["n"], c["d1"]["n"], c["dn"]["n"], c["rev"]["n"]) == ("105", "21.2%", "9.6%", "$87")
    note = "Puzzle Quest ke bina: ye country unke AdMob top 50 me nahi"                  # 5 of 105 users: over 2%
    assert note in rep["cc"]["all"] and note not in rep["cc"]["app"]
    assert "⏳ Country ka data abhi aa raha hai" not in rep["cc"]["all"]
    # before 1 Feb the big app has no rows by country: no number that day; from then on the whole of it
    assert rep["cc"]["revGap"] == [None, 3, 11]
    d = cards(rep["cc"]["dev"])
    assert "rev" not in d and d["_row"] == "trio-r trio-3" and d["dau"]["n"] == "105" and "$" not in rep["cc"]["dev"]


def test_a_countrys_money_past_the_top_50_comes_from_its_own_file(rep):
    R, rev = rep["cty"], lambda k: cards(rep["cty"][k])["rev"]
    # asked with the last full build's time; until it is here no half number (Demo alone needs none: XA is in its top 50)
    late, gone, none = "⚠️ Naya data load nahi hua.", "Puzzle Quest ke bina: ye country unke AdMob top 50 me nahi", "⏳ Data load ho raha hai…"
    assert R["asked"] == ["active_cc_XA.json.gz?v=p1", "cty_XA.json.gz?v=2026-03-10T08%3A00%3A00%2B00%3A00"]
    assert (rev("wait")["none"], rev("wait")["n"], cards(R["wait"])["dau"]["n"], rev("demo")["n"]) == (none, None, "105", "$87")
    # a failure: what is known without it, whose money is missing, asked again
    assert rev("fail")["n"] == "$87" and late in R["fail"] and "trioCcAgain()" in R["fail"] and gone in R["fail"]
    assert "⚠️ Data load nahi hua." in R["fail_puzzle"] and rev("fail_puzzle")["n"] is None and (R["bad"], R["again"], R["drawn"]) == (True, 3, 1)
    # Demo's 29 × $3 on the page + Puzzle's 30 × $1 from the file: no app is missing any more
    assert (rev("all")["n"], rev("all")["foot"]) == ("$117", "8 Feb–9 Mar | 9 Jan–7 Feb") and "top 50" not in R["all"] and rev("puzzle")["n"] == "$30"
    # Day 7: $0.04 a day of the two, now with a whole for both ($1.2 of $117)
    assert (rev("d7")["n"], share(R["d7"], "rev")) == ("$1.2", "1.0% of revenue")
    # an older file, up to 6 Mar: All ends there; Day 7 has 7 Mar, whose whole is not known then: no share on that day
    assert (rev("old")["n"], rev("old")["foot"]) == ("$117", "5 Feb–6 Mar | 6 Jan–4 Feb")
    last = [json.loads(H.unescape(re.search(r"data-pts='([^']*)'", R[k].split('data-trio="rev"')[1]).group(1)))[-1]["v"] for k in ("d7", "d7_old")]
    assert last == ["$0.04 · 1.0%", "$0.04"]
    assert rev("late")["n"] == "$117" and late in R["late"] and late not in R["old"] + R["all"]           # the newer one failed: said
    # asked again after a failure: the numbers stay meanwhile
    assert rev("retry")["n"] == "$87" and rev("d7_retry")["n"] == "$1.2" and late not in R["retry"] + R["d7_retry"]
    # Day 7 needs it for its share only
    assert rev("d7_wait")["none"] == none and rev("d7_fail")["n"] == "$1.2" and share(R["d7_fail"], "rev") is None and late in R["d7_fail"]
    # a file without Puzzle: its users there bring nothing, it is not "missing"
    assert rev("free")["n"] == "$87" and "top 50" not in R["free"]
    assert rev("none")["none"] == "Is country se AdMob revenue nahi" and R["dev"] == ["active_cc_XA.json.gz?v=p1"]     # · the developer copy never asks
    # no file on the server (404), or none yet in the company of an app: the page's own rows, and it says whose are missing
    assert rev("lost")["n"] == rev("other")["n"] == "$87" and gone in R["lost"] and gone in R["other"] and share(R["other7"], "rev") is None
    assert R["moved"] == R["asked"][1:]                                    # (All companies: asked again when their joint day moves)
    assert rev("no_file")["none"] == "Ye country AdMob ke top 50 me nahi"


def test_a_country_without_users_or_with_few_says_so(rep):
    R = rep["cc"]
    few, no = cards(R["few"]), cards(R["nobody"])                # Puzzle: nobody back on day 7 · Short: nobody from XA at all
    assert (few["dau"]["n"], few["dn"]["n"], few["rev"]["none"]) == ("5", "0.0%", "Ye country AdMob ke top 50 me nahi")
    assert few["dn"]["sub"].endswith("back on day 7 · kam data") and "kam data" not in few["d1"]["sub"]     # 30 back on day 1
    assert {no[k]["none"] for k in ("dau", "d1", "dn")} == {"Is country se users nahi"} and _ccs(R["nobody"])[3] == ["XA"]


def test_a_countrys_new_file_never_takes_its_numbers_away_and_a_failed_one_says_so(rep):
    R, ids = rep["cc"], lambda h: re.sub(r"(btc|gBT)\d+", r"\1", h)
    assert R["asked2"] == ["active_cc_XA.json.gz?v=p1", "active_cc_XA.json.gz?v=p2"] and ids(R["newer"]) == ids(R["all"])
    sign = ' · ⚠️ Naya data load nahi hua. <button type="button" class="lnk" onclick="trioCcAgain()">Try again</button>'
    assert R["failed"].count(sign) == 3 and ids(R["failed"].replace(sign, "")) == ids(R["all"])
    assert (R["asked3"], R["asked4"]) == (2, 3) and ids(R["again"]) == ids(R["all"])      # never asked again by itself; Try again asks, the older numbers stay
    assert R["none"].count('<div class="trio-none">⚠️ GA4 data load nahi hua. <button type="button" class="lnk" onclick="trioCcAgain()">') == 3
    assert cards(R["back"])["dau"]["n"] == "2,460" and _ccs(R["back"])[1] == [""]     # ✕: every country again


def test_an_app_whose_older_days_are_still_being_read_is_missing_there_not_smaller(rep):
    R, note = rep["half"], "⏳ Country ka data abhi aa raha hai: Demo Gallery (10 Feb se hai)"
    a = cards(R["all"])
    pts = json.loads(H.unescape(re.search(r"data-pts='([^']*)'", R["all"].split('data-trio="dau"')[1]).group(1)))
    assert [p["v"] for p in pts][:2] == ["105", "105"] and pts[0]["l"].startswith("10 Feb")         # never Puzzle's 5 alone
    assert (a["dau"]["n"], a["dau"]["ch"], a["d1"]["n"], a["rev"]["n"]) == ("105", None, "21.2%", "$87")      # 286 / 1,352
    assert note in R["all"] and "⏳" not in R["d7"]                  # a week and the one before it: all of it is here
    assert cards(R["app_all_time"])["dau"]["foot"] == "10 Feb–8 Mar" and note in R["app_all_time"]
    assert cards(R["d30"])["dn"]["none"] == "⏳ Ye data abhi aa raha hai"      # 10 Feb + 30 days is after 8 Mar: not "no data"
    assert "⏳" not in R["d60"]                                      # every country's Day 60: known from the app's first day


def test_a_country_with_few_installs_and_many_visitors_never_shows_over_100_percent(rep):
    c, why = cards(rep["over"]["h"]), "Yahan install kam hain: doosri country se aaye users bhi gine jaate hain, % zyada aa sakta hai"
    pts = json.loads(H.unescape(re.search(r"data-pts='([^']*)'", rep["over"]["h"].split('data-trio="d1"')[1]).group(1)))
    # Day 1: 2 of 4 a day, 6 of 4 on 2 Mar: (29 × 2 + 6) / 120 in the headline, no point on that day
    assert c["d1"]["n"] == "53.3%" and why in rep["over"]["h"] and len(pts) == 29 and not [p for p in pts if p["l"].startswith("2 Mar")]
    assert c["dn"]["none"] == "% nahi banta: yahan install se zyada users doosri country se aate hain"      # 5 of 4 every day
    assert cards(rep["over"]["all"])["dn"]["n"] == "100.0%" and why not in rep["cc"]["app"]       # all of them back: a number
    six, seven = cards(rep["over"]["six"])["d1"], cards(rep["over"]["seven"])["d1"]
    assert six["n"] == "70.0%" and seven["none"] == c["dn"]["none"]       # over 100% on 6 days of 30: (24 × 2 + 6 × 6) / 120 · on 7: too many for a number
    assert cards(rep["over"]["one"])["d1"]["none"] == c["dn"]["none"]     # one day of 100 takes the 30 days past 100%: (29 × 2 + 100) / 120
    one_ = cards(rep["over"]["none1"])["d1"]
    assert (one_["n"], one_["sub"]) == ("0.0%", "30-day avg · new users back next day")     # every country's Day 1: as it always was, no "kam data"


def test_days_without_installs_never_hide_the_others(rep):
    R = rep["edges"]
    c = cards(R["first"])["dn"]              # nobody on 31 Jan, the window's first day: 29 days at 10.0%, still against the 30 before
    assert (c["n"], c["ch"], c["sub"], c["foot"]) == ("10.0%", "+25.0%", "30-day avg · back on day 7", "31 Jan–1 Mar | 1 Jan–30 Jan")
    c = cards(R["quiet"])                    # nobody since 18 Feb, the 10 newest install days empty: the window's other 18 / 11 days
    assert (c["dn"]["n"], c["dn"]["foot"].split(" | ")[0], c["d1"]["n"]) == ("10.0%", "31 Jan–1 Mar", "25.0%")
    c = cards(R["quiet7"])                   # … and none at all in a week: no false "no install is 7 days old yet"
    assert (c["d1"]["none"], c["dn"]["none"]) == ("Day 1 data nahi", "Day 7 data nahi")


def test_an_older_period_before_the_countrys_history_says_why(rep):
    c, h = cards(rep["edges"]["older"]), rep["edges"]["older"]
    assert {c[k]["none"] for k in ("dau", "d1", "dn")} == {"⏳ Ye data abhi aa raha hai"} and c["rev"]["none"] == "Is period me AdMob ka country data nahi"
    assert "⏳ Country ka data abhi aa raha hai: Demo Gallery (10 Feb se hai)" in h
    assert cards(rep["edges"]["older_all"])["rev"]["none"] == "Is period me Demo Gallery ka AdMob country data nahi"      # the other apps have it
    w = rep["edges"]["wait"]                 # an app not read by country yet: Day 45 is on its way, never "no install that old"
    assert cards(w)["dn"]["none"] == "⏳ Ye data abhi aa raha hai" and "⏳ Day 45 ka data abhi aa raha hai: Demo Gallery<" in w
    assert "⏳" not in rep["edges"]["ended"]                         # an app that ended long before these days never holds the line
    assert cards(rep["edges"]["none45"])["dn"]["none"] == "⏳ GA4 data load ho raha hai…"      # Day 45 picked, no file yet


def test_a_hole_in_the_country_report_and_a_previous_window_over_100_give_no_number(rep):
    R = rep["edges"]
    assert R["hole"] == [0, None]            # 20 Feb: rows of other countries only = $0 · no row of any country = not known
    c = cards(R["prev"])["d1"]               # the 30 days before: 425 back of 255 installs
    assert (c["n"], c["ch"]) == ("20.0%", None)


def test_the_axis_of_tiny_numbers_never_repeats_a_label(rep):
    ticks = lambda e, k, u: re.findall(r'text-anchor="end" font-size="11" fill="#8496b5">([\d.]+)%s</text>' % u, cards(rep["edges"][e])[k]["svg"])
    assert ticks("tiny", "dau", "") == ["0", "1", "2", "3"] and ticks("tiny", "d1", "%") == ["0", "0.1", "0.2", "0.3"]
    assert ticks("tiny8", "dau", "") == ["0", "2", "4", "6", "8", "10"]


def test_the_scale_uses_the_height_and_the_end_value_covers_no_line(rep):
    e = rep["ends"]                         # 400 made-up charts, half of them with another line
    assert (e["own"], e["dash"], e["text"], e["steps"]) == (0, 0, 0, [3, 4, 5, 6]) and e["fill"] > 0.55 and e["far"] < 50
    w = e["where"]                          # [where, how far from its dot, on a line or a text]
    assert {k: v[0] for k, v in w.items()} == {"up": "over", "down": "beside", "floor": "over", "dashed": "under", "drop": "beside", "steep": "beside"}
    assert all(v[1] <= 24 and not v[2] for v in w.values()), w
    assert not e["first"] and e["full"]["dash"] and not e["full"]["own"] and e["full"]["far"] < 50      # the axis · lines everywhere
    assert all(len(set(x)) == len(x) >= 4 for x in e["same"]), e["same"]    # 2,050 and 2,100 both read "2.1k": a bigger step


def test_the_axis_steps_read_as_they_are_drawn_and_users_are_whole(rep):
    a = rep["axis"]                         # 300 made-up pairs of values a card, in the card's own formats
    assert {k: a[k][:2] for k in ("dau", "d1", "rev")} == {k: [0, []] for k in ("dau", "d1", "rev")} and a["dau"][2] == 0
    assert [t for t, _ in a["see"][:4]] == [["1k", "1.2k", "1.4k", "1.6k", "1.8k", "2k"], ["2.05k", "2.1k", "2.15k", "2.2k", "2.25k", "2.3k"],
                                            ["$12k", "$12.25k", "$12.5k", "$12.75k", "$13k"], ["17%", "17.5%", "18%", "18.5%", "19%"]] and a["see"][4][1] == "80"


def share(h, w):
    """what a card says after its change: its share of the whole, or None"""
    return _one(r'<span class="trio-sh">([^<]*)</span>', h.split('data-trio="%s"' % w)[1].split('data-trio="')[0])


def _pick(h, w):
    """a card's days-since-install picker: (its options, the picked one)"""
    o = re.findall(r'<option value="\d*"( selected)?>([^<]*)</option>', h.split('id="trio-k%s"' % w)[1].split("</select>")[0])
    return [t for _, t in o], [t for on, t in o if on]


def test_days_since_install_are_all_until_one_is_picked(rep):
    R, ids = rep["days"], lambda h: re.sub(r"(btc|gBT)\d+", r"\1", h)
    assert _pick(R["first"], "dau") == (["All", "Day 0", "Day 1", "Day 7", "Day 14", "Day 30", "Day 45", "Day 60"], ["All"])
    assert _pick(R["first"], "rev") == (["All", "Day 0", "Day 1", "Day 7", "Day 14", "Day 30"], ["All"]) and R["none"] == []
    a, b = cards(R["first"]), cards(rep["dayn"]["d7"])
    assert all({k: v for k, v in a[c].items() if k != "svg"} == {k: v for k, v in b[c].items() if k != "svg"} for c in ("dau", "d1", "dn", "rev"))
    assert ids(R["back"]) == ids(R["first"])                                        # All again: the row as it was
    assert 'id="trio-krev"' not in rep["dayn"]["d7"] and 'id="trio-kdau"' in rep["dayn"]["d7"]        # no such money from the build: no picker


def test_users_of_a_day_by_days_since_install(rep):
    c = cards(rep["days"]["d7"])["dau"]
    # 8 Mar: the 200 of 1 Mar, 20 of them back; 6 Feb: those of 30 Jan, 16
    assert (c["n"], c["ch"], c["sub"]) == ("20", "+25.0%", "8 Mar · GA4 · not final") and "not final</text>" in c["svg"]
    assert "7 Feb–8 Mar" in c["foot"] and "Day 7 = 7 din pehle install karne wale users" in rep["days"]["d7"].split('data-trio="d1"')[0]
    d = cards(rep["days"]["d0_60"])["dau"]              # Day 60: from 2 Mar (the installs of 1 Jan) on
    assert (d["n"], d["ch"]) == ("6", None) and "2 Mar–8 Mar" in d["foot"]
    a = cards(rep["days"]["all"])["dau"]                # 20 + 10 + 2 vs 16 + 10 (Short App: nobody that old yet)
    assert (a["n"], a["ch"]) == ("32", "+23.1%")
    assert cards(rep["days"]["short30"])["dau"]["none"] == "Day 60 ka data nahi: 60 din purani install abhi nahi"
    x = cards(rep["days"]["cc"])                        # a country: Demo's 5, Puzzle's nobody; one day GA4 named only partly
    assert x["dau"]["n"] == "5" and "≈ Jin users" in rep["days"]["cc"].split('data-trio="d1"')[0]
    assert cards(rep["days"]["dev"])["dau"]["n"] == "20" and "$" not in rep["days"]["dev"]


def test_new_users_are_day_0_of_the_users(rep):
    a, b, x = cards(rep["days"]["new0"])["dau"], cards(rep["days"]["new0_all"])["dau"], rep["days"]["new0"]
    assert (a["n"], a["ch"], share(x, "dau")) == ("200", "0.0%", "12.0% of DAU") and _pick(x, "dau")[1] == ["Day 0"]      # of 1,660
    assert "Day 0 = usi din install karne wale users" in x and a["foot"] == "7 Feb–8 Mar | 8 Jan–6 Feb"
    assert (b["n"], share(rep["days"]["new0_all"], "dau")) == ("350", "14.2% of DAU")                                      # 200 + 100 + 50 of 2,460
    assert rep["gap_dau"]["new"] == [None, 350]             # the big app has no 1 Mar


def test_a_day_since_install_says_its_share_of_the_whole(rep):
    R, tip = rep["days"], lambda h, w: [(p["v"], p["s"]) for p in json.loads(H.unescape(re.search(r"data-pts='([^']*)'", h.split('data-trio="%s"' % w)[1]).group(1)))]
    assert [share(R["first"], w) for w in ("dau", "d1", "dn", "rev")] == [None] * 4         # All is the whole
    # Demo: 20 of 1,660 on 8 Mar (16 of 1,360 on 6 Feb); $9 of $10 + 29 × $12, day by day $0.30 of $12 ($0.20 of $10 on 6 Feb)
    assert (share(R["d7"], "dau"), share(R["d7"], "rev")) == ("1.2% of DAU", "2.5% of revenue")
    assert tip(R["d7"], "dau")[-1] == ("20 · 1.2%", "16 · 1.2%") and tip(R["d7"], "rev")[-1] == ("$0.3 · 2.5%", "$0.2 · 2.0%")
    assert share(R["d0_60"], "rev") == "8.4% of revenue" and share(R["inr"], "rev") == share(R["inr_m"], "rev") == "2.5% of revenue"
    # all apps: 32 of 2,460 · $13.45 of $448, the revenue of the three apps it is from ($478 with Quiet's, which has no GA4)
    assert (share(R["all"], "dau"), share(R["all"], "rev")) == ("1.3% of DAU", "3.0% of revenue")
    # a country, of its own users and money: 5 of 105 · $0.60 of 29 × $3. AdMob has no row of it for Puzzle (outside its top 50): with half of
    # the money from there no share, with 1% of it the share of the rest
    assert (share(R["cc"], "dau"), share(R["cc"], "rev")) == ("4.8% of DAU", "0.7% of revenue") and share(R["cc_puzzle"], "rev") is None
    assert (cards(R["cc_half"])["rev"]["n"], share(R["cc_half"], "rev"), tip(R["cc_half"], "rev")[-1][0]) == ("$1.2", None, "$0.04")
    assert " · Share nahi: total revenue poora pata nahi<" in R["cc_half"] and "Share nahi" not in R["all"] + R["cc"] + R["first"]
    assert (cards(R["cc_few"])["rev"]["n"], share(R["cc_few"], "rev"), tip(R["cc_few"], "rev")[-1][0]) == ("$0.61", "0.7% of revenue", "$0.02 · 0.7%")
    assert rep["share"] == {"half": ["25.0% of it", ["1 · 25.0%"] * 2], "hole": ["25.0% of it", ["1 · 25.0%"]], "part": ["25.0% of it", ["50 · 25.0%"] * 2],
                            "less": ["Share nahi: total it poora pata nahi", ["50 · 25.0%", "50"]], "tiny": ["&lt;0.1% of it", ["1 · <0.1%"] * 2],
                            "zero": ["0.0% of it", ["0 · 0.0%"] * 2], "past": [None, ["3", "3"]], "none": ["Share nahi: total it poora pata nahi", ["1", "1"]]}


def test_users_of_day_7_never_without_a_big_app(rep):
    g = rep["gap_dau"]                                  # the big app has no 1 Mar: no 1 Mar, and no 8 Mar (its Day 7 = those of 1 Mar)
    assert g["all"] == [None, 32, None]                 # 7 Mar: 20 + 10 + 2
    assert g["late"] == [None, None]                    # its Day 7 of 28 Feb not read yet: no 7 Mar, for the app either
    assert g["none"] == [12, 0]                         # nobody installed it on 28 Feb: the others' 10 + 2, its own 0


def test_day_45_of_the_users_waits_for_its_history(rep):
    w = rep["days_wait"]
    assert "⏳ Day 45 ka data abhi aa raha hai: Demo Gallery (8 Mar se hai)" not in w["d7"] and "⏳" not in w["d7"]
    assert "⏳ Day 45 ka data abhi aa raha hai: " in w["d45"]


def test_revenue_of_the_users_of_one_day_since_install(rep):
    R = rep["days"]
    w = cards(R["loading"])["rev"]
    assert (w["none"], w["sub"]) == ("⏳ Data load ho raha hai…", "AdMob-matched") and _pick(R["loading"], "rev")[1] == ["Day 7"]
    assert R["asked"] == ["roi_dn.json.gz?v=r1"] and R["drawn"] == 3               # asked once; the two picks and the file: the row drawn
    c = cards(R["d7"])["rev"]
    # GA4's money ends on 8 Mar: 7 Feb … 8 Mar = the installs of 31 Jan … 1 Mar × $0.30; before: 1 … 30 Jan × $0.20
    assert (c["n"], c["ch"], c["sub"]) == ("$9", "+50.0%", "30-day total · AdMob-matched") and "not final</text>" in c["svg"]
    assert "7 Feb–8 Mar" in c["foot"] and "Day 7 = 7 din pehle install karne wale users" in R["d7"].split('data-trio="rev"')[1]
    z = cards(R["d0_60"])["rev"]
    assert (z["n"], z["ch"]) == ("$30", "0.0%") and "Day 0 = usi din install karne wale users" in R["d0_60"]
    assert cards(R["inr"])["rev"]["n"] == "₹810" and cards(R["inr_m"])["rev"]["n"] == "₹768"     # 22 × .3 × 80 + 8 × .3 × 100
    # all apps: 9 + 3 + 29 × 0.05; no %: before 1 Feb GA4 lacks Short App (7% of the money from 20 Jan on), 12 of those 30 days are not
    # known. The app GA4 has no revenue of is named (6% of the money), New App (none of it) is not
    a = cards(R["all"])["rev"]
    assert (a["n"], a["ch"]) == ("$13", None) and " · Quiet App ke bina: unka GA4 revenue nahi</span>" in R["all"]
    assert "ke bina" not in R["tiny"]                                                # … nor an app with 1% of it
    o = cards(R["off"])["rev"]                          # a login without 💸 Install value: its files are not theirs — no picker, all the revenue
    assert 'id="trio-krev"' not in R["off"] and (o["n"], o["sub"]) == (cards(R["first"])["rev"]["n"], "30-day total · AdMob")
    assert cards(R["alone"])["rev"]["n"] == "$9" and cards(R["alone"])["_row"] == "trio-r trio-1"      # without the 👥 tab too


def test_an_app_too_young_for_the_day_shows_its_own_days(rep):
    s = cards(rep["days"]["short"])["rev"]              # from 1 Feb: Day 7 from 8 Feb on, never zeros before it
    assert (s["n"], s["ch"], s["sub"]) == ("$1.5", None, "29-day total · AdMob-matched") and "8 Feb–8 Mar" in s["foot"]
    assert cards(rep["days"]["short30"])["rev"]["sub"] == "6-day total · AdMob-matched"
    assert "8 Jan–8 Mar" in cards(rep["days"]["life"])["rev"]["foot"]                   # All time: from its first Day 7
    assert cards(rep["days"]["quiet"])["rev"]["none"] == "GA4 revenue data nahi"
    assert cards(rep["days"]["nd"])["rev"]["none"] == "Is period me data nahi"
    y, z = (cards(rep["days"][k]) for k in ("young", "young2"))                         # all apps, before any is 30 days old:
    assert y["dau"]["none"] == y["rev"]["none"] == "Day 30 data nahi"                   # no number, never $0 …
    assert (z["dau"]["foot"][:12], z["rev"]["foot"], z["rev"]["n"]) == ("31 Jan–2 Feb", "1 Feb–2 Feb", "$0.1")      # … and none of those
    #                                                                 days in a longer one (31 Jan: Short App's money, GA4 a day later)


def test_a_day_without_a_big_apps_money_is_no_point_never_a_drop(rep):
    pts = lambda h, c="rev": [p["l"][:6] for p in json.loads(H.unescape(re.search(r"data-pts='([^']*)'", h.split('data-trio="%s"' % c)[1]).group(1)))]
    for k, n in (("hole", "$8.7"), ("hole_all", "$13")):          # 29 × 0.3 · … + 29 × 0.1 + 28 × 0.05 = 13.0
        assert cards(rep["days"][k])["rev"]["n"] == n and len(pts(rep["days"][k])) == 29 and "22 Feb" not in pts(rep["days"][k])
        assert "<span>1 din ka data nahi (total me bhi nahi) · Day 7 = " in rep["days"][k]      # the total says it is without it …
    c = cards(rep["days"]["hole"])["rev"]                          # … and is compared with the same 29 days: 0.3 vs 0.2 a day
    assert (c["ch"], c["title"]) == ("+50.0%", "Pichhle 29 din (8 Jan–6 Feb): $5.8 · ab ke wahi 29 din: $8.7") and "din ka data nahi" not in rep["days"]["alone"]
    # only a total: the users' cards have no number of the big app's 1 Mar either, and theirs is no smaller for it
    assert len(pts(rep["gap_row"], "dau")) == 29 and "total me bhi nahi" not in rep["gap_row"]


def test_a_day_admob_paid_nothing_is_0_never_a_missing_day(rep):
    """AdMob has no row for a day without traffic: an app that stops is a fall, and nothing is missing from its total."""
    R = {k: cards(h)["rev"] for k, h in rep["days"]["stop"].items()}
    #  stopped on 28 Feb: 20 × $12 vs 30 × $10 · rows on 3 days · on 6 Mar, 7 days: 3 × $12 vs 7 × $12 · in one country 3 × $3 vs 7 × $3
    assert {k: (R[k]["n"], R[k]["ch"]) for k in ("all", "few", "week", "cc_week")} == {
        "all": ("$240", "−20.0%"), "few": ("$36", "−88.0%"), "week": ("$36", "−57.1%"), "cc_week": ("$9", "−57.1%")}
    assert (R["cc"]["n"], R["d7"]["n"], R["d7"]["ch"]) == ("$57", "$6", "−1.6%")             # 19 × $3 · Day 7: 20 × 0.3 vs 29 × 0.2 + 0.3
    # Day 7 the same: its days end on AdMob's last one (3 … 9 Mar, 3 × 0.3 vs 7 × 0.3), and only the apps it is made of say what $0 is
    assert (R["d7_week"]["n"], R["d7_week"]["ch"], R["d7_week"]["foot"]) == ("$0.9", "−57.1%", "3 Mar–9 Mar | 24 Feb–2 Mar")
    assert (R["d7_two"]["n"], R["d7_two"]["ch"]) == ("$3.6", "−41.0%")                         # (Quiet App, not in it, has rows every day)
    # Short App earned from 20 Jan, GA4 there from 1 Feb: its Day 1 is not known on 30 and 31 Jan, $0 on 1 Feb → 17 × $0.1 vs 16 × $0.1
    assert (R["d1_late"]["n"], R["d1_late"]["ch"], R["d1_late"]["title"][:15]) == ("$1.9", "+6.3%", "Pichhle 17 din ")
    assert (R["before"]["n"], R["before"]["ch"]) == ("$360", None)                             # 3 days with money before: no change on that
    assert [k for k, h in rep["days"]["stop"].items() if "din ka data nahi" in h] == ["cc_hole", "week7"]
    assert (R["cc_hole"]["n"], R["cc_hole"]["ch"], R["cc_hole"]["title"][:14]) == ("$18", "0.0%", "Pichhle 6 din ")     # money on 5 Mar, its countries not known: 6 of 7 days
    assert (R["week7"]["n"], R["week7"]["ch"]) == ("$1.2", None)                               # Day 7 on 4 of 7 days (under 80 %): no change either


def test_a_newer_apps_total_is_of_its_own_days(rep):
    c = cards(rep["html"]["young"])["rev"]                         # AdMob from 20 Jan, $1 a day: 21 of the Period's 30 days
    assert (c["n"], c["ch"], c["sub"], c["foot"]) == ("$21", None, "21-day total · AdMob", "20 Jan–9 Feb") and "din ka data nahi" not in rep["html"]["young"]
    # launched inside the window before: $0 there until then, so 26 × $1 vs 23 × $1 — never 23 days vs the same 23
    assert (lambda c: (c["n"], c["ch"], c["foot"]))(cards(rep["html"]["launch"])["rev"]) == ("$26", "+13.0%", "12 Feb–9 Mar | 17 Jan–11 Feb")
    assert (lambda c: (c["n"], c["ch"], c["foot"]))(cards(rep["days"]["stop"]["d7_launch"])["rev"]) == ("$0.8", "+23.1%", "21 Feb–8 Mar | 5 Feb–20 Feb")     # its Day 7: 16 vs 13 days
    assert cards(rep["html"]["early"])["rev"]["n"] == "—" and "din ka data nahi" not in rep["html"]["early"]       # no number: nothing to be without


def test_one_countrys_money_by_days_since_install(rep):
    R, flag = rep["days"], "\U0001F1FD\U0001F1E6 XA · "
    assert sorted(R["cc_asked"]) == ["active_cc_XA.json.gz?v=p1", "roi_dn_XA.json.gz?v=r1"]
    assert cards(R["cc_loading"])["rev"]["none"] == "⏳ Data load ho raha hai…"
    c = cards(R["cc"])["rev"]          # countries read through 7 Mar: 6 Feb … 7 Mar 30 × 0.02; before: 25 days (the first installs there: 5 Jan)
    assert (c["n"], c["ch"], c["sub"]) == ("$0.6", "+20.0%", flag + "30-day total · AdMob-matched")
    assert "6 Feb–7 Mar" in c["foot"] and " · Short App, Quiet App ke bina: unka country data nahi</span>" in R["cc"]
    assert cards(R["cc_app"])["rev"]["n"] == "$0.6" and cards(R["cc_short"])["rev"]["none"] == "Is country ka data nahi"
    z = cards(R["cc_puzzle"])["rev"]   # an app nobody from there used: 0 a day, to the last day its countries are read
    assert z["n"] == "$0" and "6 Feb–7 Mar" in z["foot"]
    assert cards(R["cc_nobody"])["rev"]["n"] == "$0"            # no file: nobody from there brought money, not an error


def test_new_money_never_takes_the_older_away_and_a_failed_file_says_so(rep):
    R, ids = rep["days"], lambda h: re.sub(r"(btc|gBT)\d+", r"\1", h)
    sign = ' · ⚠️ Naya data load nahi hua. <button type="button" class="lnk" onclick="trioCcAgain()">Try again</button>'
    assert ids(R["newer"]) == ids(R["all"]) and ids(R["failed"].replace(sign, "")) == ids(R["all"]) and R["failed"].count(sign) == 1
    assert R["asked2"] == ["roi_dn.json.gz?v=r2"] and R["asked3"] == 2 and (R["bad"], R["bad_all"]) == (True, False)
    assert R["never"].count('<div class="trio-none">⚠️ Data load nahi hua. <button type="button" class="lnk" onclick="trioCcAgain()">') == 1


def test_a_failed_country_file_is_asked_again_only_while_a_country_is_picked(rep):
    assert rep["same"] == [1, 0]              # XA picked · All countries: the row is left alone


def test_the_row_is_drawn_again_in_place(rep):
    # gone: Try again is gone once pressed → the row's first control. The row grew 120px: a reader in it stays (the browser
    # may not hold what is below it meanwhile), one below it is scrolled along
    assert rep["paint"] == {"f": [True, ["trio-dn", {"preventScroll": True}]], "left": 40, "gone": ["trio-cc-"],
                            "inside": [], "below": [120], "held": ["none"] * 3 + [""]}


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
    assert len(blocks) == 3 and all(b.count("\n") <= 3 and "@container" not in b[1:] for b in blocks)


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
    # the row is a full-width card's inner width (btcGuessW) + 2·17 padding: 1280px → 976 + 34 = 1010: 2 a row,
    # (1010 − 14) / 2 − 34 = 464 (never the 976 of a full-width card); the developer copy's 3 cards (≥ 900): 3 a row,
    # (1010 − 2·14) / 3 − 34 = 293; 1000px → 696 + 34 = 730: 2 a row, (730 − 14) / 2 − 34 = 324; 430px → 374 + 34 = 408: one a
    # row at 374; 1600px → 1296 + 34 = 1330 ≥ 1240: 4 a row, (1330 − 3·14) / 4 − 34 = 288
    assert (f["dw"], f["dev"], f["w1000"], f["w430"], f["w1600"]) == ([464] * 4, [293] * 3, [324] * 4, [374] * 4, [288] * 4)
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
    # a dot a day while days sit 6+ units apart: at 464px even the account's 68 days do (6.0)
    dots = {k: {i: x["svg"].count("</circle>") for i, x in cards(rep["html"][k]).items() if i != "_row"} for k in ("app_all", "short_all", "all_all")}
    full = {"dau": 67, "d1": 66, "dn": 60, "rev": 68}
    assert dots == {"app_all": full, "short_all": {"dau": 36, "d1": 35, "dn": 29, "rev": 49}, "all_all": full}
    y = cards(rep["html"]["app_y"])["dau"]       # a 30-day Period keeps its dashed "before" line and a dot a day
    assert 'stroke-dasharray="5 4"' in y["svg"] and y["svg"].count("</circle>") == 30


def test_dense_charts_draw_no_per_day_dots(rep):
    # a 390px chart: [the line's day dots, its end dot, the ad spend's day dots, faded day dots] — 30 days keep a dot a day,
    # 60 days sit under 6 units apart: the end dot and the 3 faded days alone (a faded dot is the 👥 tab's only mark of a
    # test install before launch)
    assert rep["dots"] == {"1": [1, 1, 1, 1], "30": [30, 1, 30, 3], "60": [3, 1, 0, 3]}
