"""💱 One $ → ₹ rate per month (owner, 28 Nov 2026: the finance site's month-wise rate is the truth; Settings shows it, the
admin changes it, the whole dashboard uses it) — the page side. DATA.fx_month (the build's table, manual > finance > sheet >
auto) drives fxM(d) / kR(d) / kS(d); every existing formatter stays, the summing loops carry the factor:
  A · calendar amounts: revenue in ₹ at each day's month rate, spend ₹ = the bill, $ spend = the month-dated $ (backend),
      conversion value in $ at its month's rate;
  B · install-cohort amounts: revenue and spend of an install month at that month's rate (₹ ROAS = $ ROAS);
  C · comparisons: both sides at ONE rate (the newer side's month), the % stays USD's.
A build without the table: every number as before. Run for real by tests/fx_month_frontend.js on SYNTHETIC data (made-up
names, ids, money and rates — never a real one); every expected number below is worked out by hand."""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
TAG = re.compile(r"<[^>]*>")
RULE = "har mahine ka apna rate (finance)"


@pytest.fixture(scope="module")
def rep(tmp_path_factory):
    if NODE is None:
        pytest.skip("node is not installed")
    tmp = tmp_path_factory.mktemp("fx_month")
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        script = max(re.findall(r"<script>(.*?)</script>", f.read(), re.S), key=len)
    (tmp / "app.js").write_text(script, encoding="utf-8")
    subprocess.run([NODE, "--check", str(tmp / "app.js")], check=True, capture_output=True)
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "fx_month_frontend.js"), str(tmp / "app.js")],
                         check=True, capture_output=True, text=True, timeout=300,
                         env=dict(os.environ, LC_ALL="en_US.UTF-8"))
    r = json.loads(out.stdout)
    assert r["errors"] == []
    return r


def _kpis(h):
    return {l: TAG.sub("", v) for l, v in re.findall(r'<div class="card kpi"><div class="l">([^<]*)</div><div class="v[^"]*">(.*?)</div>', h)}


def _rows(h, tr=r'<tr class="clk"[^>]*>(.*?)</tr>'):
    return [[TAG.sub("", t).strip() for t in re.findall(r"<td[^>]*>(.*?)</td>", x, re.S)] for x in re.findall(tr, h, re.S)]


def test_the_helpers(rep):
    """fxM: the month's rate, else the nearest earlier month, before the table its first; a bad month key (2026-13) or a rate
    outside 50–200 (999) is skipped; no table → today's ₹90. kR = fxM ÷ today's rate in ₹ (1 in $); kS = today's ÷ fxM in $."""
    h = json.loads(rep["helpers"])
    assert h["on"] is True
    assert h["m"] == [60, 150, 70, 70, 150, 150, 60]      # 15 Jan · 2 Feb · 31 Dec · Oct (before) · Mar (bad Nov 999 / 2026-13 skipped) · May · "2026-01"
    assert h["kInr"] == pytest.approx([60 / 90, 150 / 90, 70 / 90]) and h["kSInr"] == 1
    assert h["usd"] == {"kR": 1, "kS": pytest.approx([1.5, 0.6]), "kNow": 1}       # $ view: 90 ÷ 60, 90 ÷ 150
    assert h["none"] == {"on": False, "m": 90, "kR": 1, "kS": 1}


def test_no_date_is_the_newest_month_and_kr_cancels_cfx(rep):
    """A "date" that is none ('' / null / unknown / not YYYY-MM-DD) → the newest month (Feb ₹150), not the oldest: kNow()
    without latest_complete / today_date is February's 150 ÷ 90. A build without usd_inr: cfx() falls back to ₹83 and kR
    divides by that same 83 — $12 on 10 Jan prints ₹720 (12 × 60), not ₹996 (12 × 83)."""
    h = json.loads(rep["helpers2"])
    assert h["m"] == [150, 150, 150, 150, 150]
    assert h["kNow"] == pytest.approx(150 / 90)
    assert h["no"] == {"cfx": 83, "kR": pytest.approx(60 / 83), "money": "₹720"}


def test_overview_profit_loss_in_both_views(rep):
    """30 Jan – 2 Feb: $12 a day revenue, ₹900 a day spend. $: revenue $48, spend 2 × $15 + 2 × $6 = $42 (the month-dated $),
    P/L +$6 · ₹: revenue 2 × 12 × 60 + 2 × 12 × 150 = ₹5,040, spend 4 × ₹900 = ₹3,600 (the bill), P/L +₹1,440, ROAS 1.40×.
    Conversion value ₹270 a day ($3 at today's ₹90): $ = 2 × 270/60 + 2 × 270/150 = $12.60, ₹ = ₹1,080; its D0 ₹180 a day:
    $ = 2 × 3 + 2 × 1.2 = $8.40 → Old rev $48 − $8.40 = $39.60, ₹ = ₹720 → ₹4,320; D0 ROAS stays one rate: $8 ÷ $40 = 0.20×.
    Avg eCPM ₹: ₹5,040 ÷ 40,000 × 1,000 = ₹126.00."""
    u, i = _kpis(rep["ov"]["table|USD"]), _kpis(rep["ov"]["table|INR"])
    assert (u["Revenue"], u["Ad spend"], u["Profit / Loss"], u["New revenue"], u["Old revenue"]) == ("$48", "$42", "$6", "$13", "$40")
    assert (i["Revenue"], i["Ad spend"], i["Profit / Loss"], i["New revenue"], i["Old revenue"]) == ("₹5,040", "₹3,600", "₹1,440", "₹1,080", "₹4,320")
    ru, ri = _rows(rep["ov"]["table|USD"])[0], _rows(rep["ov"]["table|INR"])[0]
    assert ru[2:] == ["$421.14×", "$48", "$8.40.20×", "$13", "$40", "$6", "$1.20", "1", "70"]        # spend + ROAS, D0 ($8.4: cents below $10) + D0 ROAS …
    assert ri[2:] == ["₹3,6001.40×", "₹5,040", "₹7200.20×", "₹1,080", "₹4,320", "₹1,440", "₹126.00", "1", "70"]
    assert "<th>Spend</th>" in rep["ov"]["table|USD"] and 'class="dw2"' not in rep["ov"]["table|USD"]   # with Google Ads: the wide Date-wise table (sideways scroll)
    ku, ki = _kpis(rep["roas"]["table|USD"]), _kpis(rep["roas"]["table|INR"])
    assert ku == {"AdMob revenue": "$48", "Ad spend": "$42", "Blended ROAS": "1.14×", "Net profit": "+$6"}
    assert ki == {"AdMob revenue": "₹5,040", "Ad spend": "₹3,600", "Blended ROAS": "1.40×", "Net profit": "+₹1,440"}


def test_without_the_table_every_number_is_as_before(rep):
    """An older build (no fx_month, spend_fx "dated"): ₹ revenue at today's rate ($48 × 90 = ₹4,320), conversion value at one
    rate in $ ($12), the old words, the old chip, no Settings card."""
    i, u = _kpis(rep["ov"]["none|INR"]), _kpis(rep["ov"]["none|USD"])
    assert (i["Revenue"], i["Ad spend"], i["Profit / Loss"], i["Old revenue"]) == ("₹4,320", "₹3,600", "₹720", "₹3,600")
    assert (u["Revenue"], u["Ad spend"], u["New revenue"]) == ("$48", "$42", "$12")
    assert _kpis(rep["roas"]["none|INR"])["Blended ROAS"] == "1.20×"
    for v in ("USD", "INR"):
        assert RULE not in rep["ov"]["none|" + v] and "us din ke apne" in rep["ov"]["none|" + v]
    assert json.loads(rep["chip"]["none"]) == {"rate": "· $1 = ₹90.00",
        "title": "Is rate pe convert hua: 1 USD = ₹90.00 (live frankfurter.dev, har run update) — tap: USD ⇄ INR"}
    assert 'id="fxm-card"' not in rep["settings"]["old"]


def test_install_months_at_their_own_rate(rep):
    """💰 Lifetime P/L by install month (rule B): Jan — spend ₹900 ($15), revenue so far $30 → ₹1,800 at ₹60; Feb — ₹900
    ($6), $12 → ₹1,800 at ₹150: each month 200% in ₹ AND in $. Today's one rate would have said 300% / 120% in ₹."""
    for v, rows in (("USD", [["Feb 2026 1d", "50", "$6.0", "$12", "+$6.0", "200%"], ["Jan 2026 1d", "100", "$15", "$30", "+$15", "200%"],
                             ["Total Jan 2026 se", "", "$21", "$42", "+$21", "200%"]]),
                    ("INR", [["Feb 2026 1d", "50", "₹900", "₹1,800", "+₹900", "200%"], ["Jan 2026 1d", "100", "₹900", "₹1,800", "+₹900", "200%"],
                             ["Total Jan 2026 se", "", "₹1,800", "₹3,600", "+₹1,800", "200%"]])):
        assert [r[:6] for r in _rows(rep["pl"]["table|" + v], r"<tr[^>]*>(.*?)</tr>")[1:]] == rows, v
    old = [r[5] for r in _rows(rep["pl"]["none|INR"], r"<tr[^>]*>(.*?)</tr>")[1:]]
    assert old == ["120%", "300%", "210%"]                                   # (as before: no table)


def test_an_apps_lifetime_totals_use_the_builds_rupees(rep):
    """All apps' ROI (G9): an app's lifetime totals [$30 revenue, $15 spend, ₹900 billed, ₹1,800 revenue at each day's
    month rate]: in ₹ the card prints ₹1,800 − ₹900 = +₹900 (the build's 4th element); without the table the $ at today's
    rate (30 × 90 − 900 = +₹1,800, as before); in $ $30 − $15 = +$15."""
    card = lambda h: TAG.sub("", re.search(r'🔥 Sabse bada loss.*?roi-hv">(.*?)</span><span class="roi-hs">', h, re.S).group(1))
    assert card(rep["pl"]["life|table|INR"]) == "+₹900" and card(rep["pl"]["life|none|INR"]) == "+₹1,800"
    assert card(rep["pl"]["life|table|USD"]) == card(rep["pl"]["life|none|USD"]) == "+$15"


def test_a_comparison_stays_usd(rep):
    """eCPM yesterday (2 Feb: $1.20) vs the last 7 days (27 Jan – 2 Feb: $74 ÷ 70,000 × 1,000 = $1.0571): +13.5% in $ and
    in ₹ — both sides at ONE rate, February's ₹150 (₹180.00 vs ₹158.57); per-day rates would have read +90.9%."""
    u, i = json.loads(rep["ec"]["USD"]), json.loads(rep["ec"]["INR"])
    assert u["pct"] == i["pct"] == pytest.approx(0.2 / 1.48)          # (1.20 − 74/70) ÷ 74/70
    assert u["y"] == pytest.approx(1.2) and u["w7"] == pytest.approx(74 / 70) and u["cfx"] == 1
    assert i["y"] * i["cfx"] == pytest.approx(180) and i["w7"] * i["cfx"] == pytest.approx(74 / 70 * 150)
    assert i["imp"] * i["cfx"] == pytest.approx(10000 * (1.2 - 74 / 70) / 1000 * 150)
    assert _kpis(i["kpis"])["Yesterday eCPM"] == "₹180.00" and _kpis(u["kpis"])["Yesterday eCPM"] == "$1.20"
    assert "(+13.5% vs 7-day avg ₹158.57)" in TAG.sub("", i["kpis"]) and "(+13.5% vs 7-day avg $1.06)" in TAG.sub("", u["kpis"])


def test_the_words(rep):
    """The rule in words, the SAME text in ₹ and in $ (the ₹ ⇄ $ toggle never moves what is under it): Overview's note,
    Marketing ROAS's head + 💱 line (₹3,600 billed ÷ $42 = ₹85.71 a dollar; this month's own rate, not today's), the
    account split's remark; the chip shows this month's rate and says the rule."""
    note = lambda h: TAG.sub("", re.search(r'<div class="ov-note[^"]*"[^>]*>(.*?)</div>', h, re.S).group(1))
    strip = lambda t: re.sub(r"\d+\.\d+×|[$₹][\d,.]+", "#", t)
    a, b = note(rep["ov"]["table|USD"]), note(rep["ov"]["table|INR"])
    assert RULE in a and strip(a) == strip(b) and "us din ke apne" not in a
    scd = lambda h: re.findall(r'<p class="scd[^"]*"[^>]*>.*?</p>', h, re.S)
    assert scd(rep["roas"]["table|USD"]) == scd(rep["roas"]["table|INR"])
    head, fx = scd(rep["roas"]["table|INR"])
    assert RULE in head and "ek mahine ka ROAS ₹ aur $ me same" in head
    assert "💱 Is period ke spend ka average rate <b>$1 = ₹85.71</b> · har mahine ka apna rate (finance) · Feb 2026 $1 = ₹150.00</p>" in fx
    assert "$ me aaj ke rate pe — campaign ka mahine-wise spend nahi (baaki sab har mahine ka apna rate, finance)" in rep["roas"]["table|INR"]
    c = json.loads(rep["chip"]["table"])
    assert c["rate"] == "· $1 = ₹150.00" and c["title"].startswith("Har mahine ka apna rate (finance): Feb 2026 me 1 USD = ₹150.00")


def _card(h):
    m = re.search(r'<div class="card" id="fxm-card".*?</table></div><div class="muted".*?</div></div></div>', h, re.S)   # (D24: its own tab — the table, then its footnote)
    return m.group(0) if m else None


def test_settings_month_table(rep):
    """One row per month, newest first: Month · Rate (₹ per $, 2 dp) · source chip (this month also "provisional") · Edit for
    the admin only; a non-admin reads it; the developer copy (no money there) and a build without the table: no card."""
    want = [["Feb 2026", "₹150.00", "Finance provisional"], ["Jan 2026", "₹60.00", "Manual"], ["Dec 2025", "₹70.00", "Sheet"]]
    for st, edit in (("admin", True), ("none", True), ("team", False)):
        c = _card(rep["settings"][st])
        rows = _rows(c, r"<tr data-fxm[^>]*>(.*?)</tr>")
        assert [r[:3] for r in rows] == want, st
        assert c.count("data-fxm-ed=") == (3 if edit else 0) and ("admin-only" in c) == (not edit), st
    assert _card(rep["settings"]["dev"]) is None and "$ rate" not in rep["settings"]["dev"]   # (no card, so no $ rate tab either)


def test_settings_edit_is_in_the_row(rep):
    """Edit draws only the table's rows again: the month's row gets the number (its rate), Save / Cancel and — its manual
    rate exists — Reset to source; the other rows stay as they were; Cancel = the table as before."""
    e = json.loads(rep["settings"]["edit"])
    rows = re.findall(r"<tr data-fxm[^>]*>.*?</tr>", e["edit"], re.S)
    assert 'value="60.00"' in rows[1] and 'id="fxm-in"' in rows[1] and 'type="number"' in rows[1] and 'min="50" max="200"' in rows[1]
    assert [TAG.sub("", b) for b in re.findall(r"<button[^>]*>.*?</button>", rows[1])] == ["Save", "Cancel", "Reset to source"]
    assert "data-fxm-ed" not in rows[1] and 'data-fxm-ed="2026-02"' in rows[0] and 'data-fxm-ed="2025-12"' in rows[2]
    assert "fxm-in" not in e["back"] and e["back"].count("data-fxm-ed=") == 3


def test_settings_save_sends_one_change_and_keeps_it_on_the_page(rep):
    """Save = POST /api/config/save {file: fx_month, content: {v: 1, op: {m, rate}}} — ONE change (2 dp), never the file (the
    Worker applies it to the repo's file as it is then: a sheet or another save since this page's build stays). On success
    it is laid over the table at once (Jan → ₹61.26, Manual, "✅ Saved"; kR = 61.26 ÷ 90) and the dashboard draws again. A
    rate outside ₹50–200: nothing sent. Reset to source: rate null (the build's own rate until the next build, no Reset
    button). A refused save: nothing changes."""
    s = rep["save"]["set"]
    assert [c["url"] for c in s["calls"]] == ["/api/config/status", "/api/config/save"]
    assert s["calls"][1]["body"] == {"file": "fx_month", "content": {"v": 1, "op": {"m": "2026-01", "rate": 61.26}}}
    assert s["fx"]["r"]["2026-01"] == 61.26 and s["fx"]["src"]["2026-01"] == "manual" and s["fx"]["man"] == {"2026-01": 61.26}
    assert s["fx"]["k"] == pytest.approx(61.26 / 90) and s["rr"] == 1 and s["fx"]["ops"] == {"2026-01": 61.26}
    jan = TAG.sub("|", s["fx"]["rows"][1])
    assert "₹61.26" in jan and "Manual" in jan and "✅ Saved — agle refresh me sab jagah" in jan
    b = rep["save"]["bad"]
    assert b["calls"] == [] and b["rr"] == 0 and "₹50 se ₹200" in b["msg"] and b["fx"]["r"]["2026-01"] == 60 and b["fx"]["ops"] == {}
    r = rep["save"]["reset"]
    assert r["calls"][1]["body"]["content"] == {"v": 1, "op": {"m": "2026-01", "rate": None}}
    assert r["fx"]["man"] == {} and r["fx"]["ops"] == {"2026-01": None} and r["fx"]["r"]["2026-01"] == 60 and r["rr"] == 1
    assert "↩ Source ka rate agle refresh me" in r["fx"]["rows"][1]
    f = rep["save"]["fail"]
    assert f["calls"][1]["body"]["content"] == {"v": 1, "op": {"m": "2026-02", "rate": 140}}
    assert f["rr"] == 0 and f["fx"]["r"]["2026-02"] == 150 and f["fx"]["ops"] == {} and "Save nahi hua" in f["msg"]
    assert any("Sirf admin" in t for t in f["toasts"])


def test_saves_survive_the_data_reload_and_never_take_the_browser_token_path(rep):
    """Two saves in a row, the 5-minute DATA reload (the build's copy, without either) after each: both stay — the rates
    (Jan ₹61.50, Feb ₹140), the table's rows and Reset to source; each save sent only its own change. Saved then reset
    (the build's copy has no manual rate there): the build's own rate again. The Worker not reachable, a browser GitHub
    token in the page: the change is never written to GitHub as if it were the file — a toast says why."""
    t = rep["save"]["two"]
    assert [c["body"]["content"]["op"] for c in t["calls"][1:]] == [{"m": "2026-01", "rate": 61.5}, {"m": "2026-02", "rate": 140}]
    assert t["each"]["0"]["r"]["2026-01"] == 61.5 and t["fx"]["ops"] == {"2026-01": 61.5, "2026-02": 140}
    a = json.loads(t["after"])
    assert a["m"] == [61.5, 140, 70]                                            # fxM after the second reload
    rows = _rows(_card(a["card"]), r"<tr data-fxm[^>]*>(.*?)</tr>")
    assert [r[:2] for r in rows] == [["Feb 2026", "₹140.00"], ["Jan 2026", "₹61.50"], ["Dec 2025", "₹70.00"]]
    assert rows[0][2].startswith("Manual provisional") and rows[1][2].startswith("Manual")
    assert [TAG.sub("", b) for b in re.findall(r"<button[^>]*>.*?</button>", a["edit"])][:3] == ["Save", "Cancel", "Reset to source"]
    sr = rep["save"]["setReset"]
    assert sr["fx"]["r"]["2026-02"] == 150 and sr["fx"]["src"]["2026-02"] == "finance" and "2026-02" not in sr["fx"]["man"]
    n = rep["save"]["noApi"]
    assert [c["url"] for c in n["calls"]] == ["/api/config/status"] and n["rr"] == 0 and n["fx"]["ops"] == {}
    assert any("sirf dashboard ke server se" in x for x in n["toasts"])


def test_the_report_card_sums_the_dated_days_at_their_month_rate(rep):
    """The placement report card (G5): Last 30 days / 60d · 90d / Lifetime / best from the dated complete days, each at its
    month's rate — the same as "Revenue" above them: ₹ 2 × 12 × 60 + 2 × 12 × 150 = ₹5,040, best 12 × 150 = ₹1,800 (its
    undated hist at today's ₹90 would say ₹4,320 / ₹1,080); in $ $48, best $12."""
    k = lambda h: {l: (TAG.sub("", v), TAG.sub("", d)) for l, v, d in re.findall(
        r'<div class="card kpi"><div class="l">([^<]*)</div><div class="v[^"]*">(.*?)</div><div class="d [^"]*">(.*?)</div>', h)}
    i, u = k(rep["rc"]["INR"]), k(rep["rc"]["USD"])
    assert i["Revenue"][0] == i["Last 30 days"][0] == i["Lifetime (tracked)"][0] == "₹5,040"
    assert i["60d / 90d"][0] == "₹5,040 / ₹5,040" and i["Trend (vs last wk)"][1] == "best ₹1,800"
    assert u["Revenue"][0] == u["Last 30 days"][0] == u["Lifetime (tracked)"][0] == "$48" and u["Trend (vs last wk)"][1] == "best $12"


def test_a_period_before_the_first_day_of_data_says_dash_never_0(rep):
    """Last year of a company that began this year (the picker's "Last year", owner, 28 Dec 2026): no day of the Period in
    the data → every tile and row says "—" with "is range me data nahi", never "$0"; its ad unit "came later", one that
    ended is told it stopped. A Period with days of the company, none of the unit: the unit's $0.00, as before ("—" when
    the unit's first day comes after it)."""
    n, no = rep["nd"], "is range me data nahi"
    k = _kpis(n["ov"])
    assert k.pop("Apps · Accounts") == "1 · 1" and set(k.values()) == {"—"} and {"Revenue", "Ad spend", "Profit / Loss",
                                                                               "New revenue", "Old revenue", "Match rate"} <= set(k)
    assert re.search(r'>Avg eCPM<(?:(?!<div class="v).)*<div class="v[^"]*">(.*?)</div>', n["ov"], re.S)[1] == "—"      # (its label holds a link)
    assert 'class="spark' not in n["ov"] and 'class="spark' in n["day"]         # no bars of other days under a "—"; one day: the days before it
    assert f"profit · {no}" not in n["ov"] and f"No spend this period · {no}" not in n["ov"] + n["app"]
    assert _rows(n["ov"]) == [["Demo Gallery↗🅐 Demo Ads"] + ["—"] * 8 + ["1", "70"]]
    assert set(_kpis(n["roas"]).values()) == {"—"} and "$0" not in n["roas"]
    assert set(_kpis(n["app"]).values()) == {"—"} and f"<b style=\"color:var(--ink2)\">—</b> <span class=\"faint\">({no})</span>" in n["app"]
    row = ["70", "splash_open"] + ["—"] * 7 + ["+10%"]
    assert _rows(n["app"]) == [row + ["Banner"]] and _rows(n["units"]) == [row + ["stable"]] and "$0" not in n["units"]
    assert f"— Revenue · {no} — eCPM" in " ".join(TAG.sub(" ", n["cards"]).split()) and "$" not in n["cards"]     # Revenue & Ad units: the app cards
    rev = {x: _kpis(n[x])["Revenue"] for x in ("unit", "ended", "before", "after", "gap")}
    assert rev == {"unit": "—", "ended": "—", "before": "$0.00", "after": "—", "gap": "$0.00"}   # (after: the unit began later)
    note = {x: TAG.sub("", re.search(r"koi data nahi diya — (.*?)\. Neeche", n[x])[1]) for x in rev}
    assert note == {"unit": "iska data is period ke baad, 30 Jan se hai", "ended": "ye 31 Jan tak active tha, uske baad band ho gaya",
                    "before": "ye 31 Jan tak active tha, uske baad band ho gaya", "after": "iska data is period ke baad, 1 Feb se hai", "gap": "iska data is period ke baad, 2 Feb se hai"}


def test_an_app_that_began_after_the_period_says_dash_and_its_first_day(rep):
    """An older app gives the company days in Last year; Demo Gallery's data starts on 30 Jan 2026: "—" and "data 30 Jan se
    hai" on its Overview, app page, ad unit list and Marketing ROAS, and "—" in its row of the app list — never "$0". Google Ads money spent on it in that year is shown, as a loss."""
    n, frm = rep["nd"], "data 30 Jan se hai"
    for k in ("late_ov", "late_app", "late_roas"):
        v = _kpis(n[k]); v.pop("Placements", None)
        assert set(v.values()) == {"—"} and frm in n[k] and f"No spend this period · {frm}" not in n[k], k
    assert 'class="spark' not in n["late_ov"] and "$0" not in n["late_units"] + n["late_roas"] and frm in n["late_units"]
    cards = " ".join(TAG.sub(" ", n["late_cards"]).split())
    assert f"— Revenue · {frm} — eCPM" in cards and "$11 Revenue $5.50 eCPM" in cards
    rows = {r[0].split("↗")[0]: r[1:] for r in _rows(n["late_all"])}
    assert rows["Demo Gallery"][:8] == ["—"] * 8 and "$11" in rows["Old App"] and _kpis(n["late_all"])["Revenue"] == "$11"
    v = {k: _kpis(n[k + "_sp"]) for k in ("late_ov", "late_app", "late_roas")}
    assert v["late_ov"]["Ad spend"] == v["late_app"]["Ad spend"] == v["late_roas"]["Ad spend"] == "$2"
    assert v["late_ov"]["Profit / Loss"] == "-$2" and v["late_ov"]["Revenue"] == "$0" and v["late_roas"]["Net profit"] == "−$2"
    assert {r[0].split("↗")[0]: r[1:] for r in _rows(n["late_all_sp"])}["Demo Gallery"][:8] != ["—"] * 8


def test_mediation_and_deductions_of_a_period_without_data(rep):
    """Mediation: no day of the Period in the data → "Is period me data nahi.", never the all-time table under "Last year"
    (a Period with days and no day-wise file: the all-time table, marked so). Deductions: a Period that ended before the
    first recorded day → the record's start, never "$0" or "live" (Today: as before)."""
    n = {k: TAG.sub(" ", rep["nd"][k]) for k in ("med", "med_all", "ded", "ded_today", "ded_old")}
    assert "Is period me data nahi." in n["med"] and "Last year" in n["med"] and "$" not in n["med"] and "all-time" not in n["med"]
    assert "$5,000" in n["med_all"] and "all-time" in n["med_all"] and "Is period me data nahi." not in n["med_all"]
    for k in ("ded", "ded_old"):
        assert "deduction ka record nahi" in n[k] and re.search(r"Hamara record\s+31 Jan\s+se hai", n[k]) and "$0" not in n[k] and "live" not in n[k]
    assert "abhi koi deduction nahi" in n["ded_today"] and "$0" in n["ded_today"] and "Hamara record" not in n["ded_today"]


def test_the_ad_unit_graph_loads_the_older_days_a_year_reaches(rep):
    """30 days · This year · Last year · All time: the older file is asked for when the period starts before the days
    already loaded (from 30 Jan: both years and All time; from 1 Jan: Last year and All time)."""
    assert json.loads(rep["nd"]["old"]) == {"2026-01-30": [0, 1, 1, 1], "2026-01-01": [0, 0, 1, 1]}


def test_the_budget_planner_uses_the_forecasts_rate(rep):
    """🔮 The forecast's budget planner (fcPlan) prints revenue at the forecast card's own rate (fcOut: its first day's
    month, Feb ₹150): today's plan = the forecast, $306 → ₹45,900 in both, profit ₹45,900 − 30 × ₹300 billed = +₹36,900,
    ROI (paid) $6 ÷ $60 = 10% in ₹ and $. Without the table both at today's ₹90 (₹27,540), as before."""
    t = lambda h: {TAG.sub("", a): TAG.sub("", b) for a, b in re.findall(r'<div class="roi-kl">(.*?)</div><div class="roi-kv">(.*?)</div>', h)}
    for k, rev, pr, roi in (("table|INR", "₹45,900", "+₹36,900", "10%"), ("table|USD", "$306", "+$246", "10%"),
                            ("none|INR", "₹27,540", "+₹18,540", "6%")):
        f = json.loads(rep["fc"][k])
        o, p = t(f["out"]), t(f["plan"])
        assert o["Revenue · agle 30 din"] == p["Revenue · 30 days"] == rev, k
        assert o["Profit / loss · 30 din"] == p["Profit · 30 days"] == pr and p["ROI (paid) · 30 days"] == roi, k


def test_the_ad_units_list_is_sorted_by_the_amount_it_prints(rep):
    """The Ad units · mediation list orders the apps by the revenue it prints: $10 on 31 Jan (₹600 at Jan's ₹60) and $8 on
    1 Feb (₹1,200 at Feb's ₹150) — App A first in $, App B first in ₹."""
    order = lambda h: [r[0] for r in _rows(h, r"<tr[^>]*>(.*?)</tr>") if r]
    assert order(rep["bq"]["USD"]) == ["App A", "App B", "All apps"]
    assert order(rep["bq"]["INR"]) == ["App B", "App A", "All apps"]
    assert _rows(rep["bq"]["INR"], r"<tr[^>]*>(.*?)</tr>")[1][1] == "₹1,200"
