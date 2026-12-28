"""📉 CPI vs eCPM — the page side (owner, 6 Nov 2026: "short and direct view … sirf one view me direct pata chal jana chaiye,
lekin details dekhna he to kuchh miss nahi hona chahiye"). tests/cpx_frontend.js runs the CPX module of frontend/index.html
for real (a node vm, stub page helpers) on the SYNTHETIC build output of tests/cpx_fixture.js (SPEC §3.3 shapes); checked
here: inert at load; the picker (Last 14 days first, every standard key and the month keys → its dates, N days ending at
the alarm's data day t; Custom swapped / clamped; the saved choice); the "now" sums in ₹ (as billed) and $ (each day's own
rate) against hand math, CPI judged in ₹; normal / status / since / money of SPEC §1.2 for the default view (the pointer,
no file) and other periods (cpi.json.gz); the list's order, the summary and the footer; the file states (⏳ Loading… /
⚠️ + Try again / a refused file); the details (verdict, money line, every tab); one app; keep() — no page jump — at 375 and
1280 px; the Chart tab's three charts moving together (one 14-day window on all three, matched by its end date); the
developer copy; a hostile app name escaped; cpx- classes only; and the wiring into the page (gated on DATA.cpi). The level agent's part (AGENT SPEC §7, tests T-P1 … T-P9): its answer in the row tag, the lines under the verdict,
the scoreboard, the level rows it marks, the Agent decisions list, the owner's buttons; nothing of it without its fields.
⚖️ Breakeven (owner, 14 Nov 2026; spec_be_tab §5 + the agreed additions, tests/cpx_fixture.js be()): the tab after Countries,
its own file fetched only when it opens, the 14 newest install days with every cell and every "—"'s why, a day opened (its
countries, "data kam" + the names on tap, the ROAS card with its values printed on the points), the period's days, one day at a
time, keep(), the missing / refused / hostile / developer cases, and the layout a 375 px phone needs.
⚖️ The users switch (owner, 16 Nov 2026: "google ads and organic dono ka alag alag dekh saku esa kar do"; spec B4, tests/cpx_fixture.js
paid()): an old file (no "src") byte for byte as before; Google Ads | Organic on top of a file with "src"; the Google Ads view =
today's tab + its one line (src "a": every user's, and why — the walk's state); Organic fetched the first time it opens, refused
unless whole, its day table (the answer first) and one day open at a time (the per-age table and the chart from one country set),
the build's null users, every note word for word, no page jump, the phone.
Skipped where node is not installed. No real data."""
import json
import os
import re
import shutil
import subprocess
from datetime import date, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
PAGE = os.path.join(ROOT, "frontend", "index.html")
A, B, C_, D, E_, H, Z = ("ca-app-pub-0000000000000000~2%d" % i for i in range(1, 8))
DAY0, T, TODAY = date(2025, 10, 1), date(2026, 3, 28), date(2026, 3, 30)


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def out():
    if NODE is None:
        pytest.skip("node is not installed")
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "cpx_frontend.js"), PAGE],
                       check=True, capture_output=True, text=True, timeout=120)
    rep = json.loads(r.stdout)
    assert not rep["errors"], rep["errors"]
    return rep["out"]


# ── the fixture's closed forms (hand math) ──
def fxd(d):                       # the day's own USD per ₹ (alternating; day0 = 0.0122)
    return 0.0122 if ((d - DAY0).days + 1) % 2 else 0.0118


def days(a, b):
    a, b = date.fromisoformat(a), date.fromisoformat(b)
    return [a + timedelta(k) for k in range((b - a).days + 1)]


def by(rows):
    return {r["id"]: r for r in rows}


def test_inert_at_load_and_the_pointer(out):
    assert out["inert"] == {"loads": 0, "html": ""}                               # no fetch, no DOM before the first paint
    assert out["no_ptr"]["ptr"] is None and out["no_ptr"]["n"] == 0 and out["no_ptr"]["card"] is None
    assert "data is build me nahi bana" in out["no_ptr"]["text"]
    assert out["bad_v"] is None and out["bad_apps"] is None
    assert out["bad_file"]["loads"] == [] and "Data load nahi hua" in out["bad_file"]["text"]   # a bad file name is never fetched


def test_picker_dates(out):
    r = out["rng"]
    assert out["cal"] == {"t": "2026-03-28", "td": "2026-03-30", "d0": "2025-10-01"}
    assert r["14"] == ["2026-03-15", "2026-03-28"] and r["7"] == ["2026-03-22", "2026-03-28"]   # N days end at t
    assert r["30"] == ["2026-02-27", "2026-03-28"] and r["60"] == ["2026-01-28", "2026-03-28"] and r["90"] == ["2025-12-29", "2026-03-28"]
    assert r["today"] == ["2026-03-30", "2026-03-30"] and r["yday"] == ["2026-03-29", "2026-03-29"]   # after t (not final)
    assert r["tm"] == ["2026-03-01", "2026-03-30"] and r["lm"] == ["2026-02-01", "2026-02-28"]
    assert r["mon:2026-02"] == ["2026-02-01", "2026-02-28"] and r["mon:2026-03"] == ["2026-03-01", "2026-03-30"]
    assert r["mon:2025-06"] == r["14"] and r["bogus"] == r["14"]                         # outside the data / unknown: the default
    assert r["all"] == ["2025-10-01", "2026-03-30"]
    assert r["year"] == ["2026-01-01", "2026-03-30"] and r["lastyear"] == ["2025-10-01", "2025-12-31"]      # from day0
    assert r["cus"] == ["2026-03-10", "2026-03-20"] and r["cus_clamp"] == ["2025-10-01", "2026-03-30"] and r["cus_empty"] == r["14"]


def test_a_year_before_the_first_day_keeps_its_own_dates(out):
    """A company whose data starts on 10 Feb 2026: Last year is 1 Jan – 31 Dec 2025 (never "10 Feb 2026 – 31 Dec 2025"), its
    spend "—", and the Countries / Campaigns tabs do not call a past year "not final"."""
    z = out["late"]
    assert z["r"] == [["2025-01-01", "2025-12-31"], ["2026-02-10", "2026-03-30"]]
    for k in ("cc", "cp"):
        assert "1 Jan – 31 Dec 2025" in z[k] and "spend —" in z[k] and "abhi final nahi" not in z[k]


def test_saved_period_per_viewer(out):
    s = out["restore"]
    assert s["k14"]["k"] == "14" and s["mon"]["k"] == "mon:2026-01"
    assert s["monOld"] is None and s["monNew"] is None and s["bad"] is None and s["junk"] is None and s["half"] is None
    assert s["cus"] == {"k": "cus", "f": "2025-10-01", "t": "2026-03-20"}              # swapped + clamped
    assert out["ls_throw"] == "14" and out["ls_read"] == "30"                           # a throwing localStorage is harmless


def test_now_sums_rupee_as_billed_and_dollar_dated(out):
    i, u = out["sums"]["INR"], out["sums"]["USD"]
    d14 = days("2026-03-15", "2026-03-28")
    # Alpha: ₹50,000 a day, 1,600 installs, eCPM $5, D0 value 30 % of spend
    assert i["a14"]["spi"] == pytest.approx(700000) and i["a14"]["sp"] == pytest.approx(700000)
    assert i["a14"]["n"] == pytest.approx(22400) and i["a14"]["cpi"] == pytest.approx(31.25) and i["a14"]["cpiV"] == pytest.approx(31.25)
    assert i["a14"]["ecpm"] == pytest.approx(5) and i["a14"]["roas"] == pytest.approx(0.30, abs=1e-6)
    usd = sum(50000 * fxd(d) for d in d14)
    assert u["a14"]["sp"] == pytest.approx(usd, abs=0.01) and u["a14"]["spi"] == pytest.approx(700000)   # ₹ stays as billed
    assert u["a14"]["cpiV"] == pytest.approx(usd / 22400, rel=1e-6) and u["a14"]["cpi"] == pytest.approx(31.25)   # judged in ₹
    assert u["a14"]["ecpm"] == i["a14"]["ecpm"] and u["a14"]["roas"] == i["a14"]["roas"]   # eCPM $ and D0 ROAS ₹÷₹ in both
    # Beta: CPI ₹20,000 ÷ 1,538.46 (2 dp) a day
    assert i["b14"]["cpi"] == pytest.approx(280000 / (14 * 1538.46), rel=1e-9)
    # Epsilon (7 days): spend only on 22–24 Mar; nothing on t−2..t
    d7 = days("2026-03-22", "2026-03-24")
    assert i["e7"]["spi"] == pytest.approx(18000) and i["e7"]["last3"] == 0
    assert u["e7"]["sp"] == pytest.approx(sum(6000 * fxd(d) for d in d7), abs=0.01)
    assert u["e7"]["k"] == pytest.approx(u["e7"]["sp"] / 18000)
    assert u["ay"]["sp"] == pytest.approx(50000 * fxd(date(2026, 3, 29)), abs=0.01)
    assert i["a14"] and out["sums"]["INR"]["memo"] and out["sums"]["USD"]["memo"]       # kept per (DATA, period, currency)


def test_default_view_comes_from_the_pointer(out):
    d = out["def"]
    assert d["loads"] == []                                                             # painted without any file
    rows = by(d["rows"])
    assert [rows[k]["st"] for k in (A, B, C_, Z, D, E_)] == ["alarm", "watch", "ok", "ok", "new", "paused"]
    assert H not in rows                                                                # hidden in Settings
    assert d["order"] == [A, B, C_, Z, D, E_]                                           # Alarm, Watch, OK, New, Paused (then money, spend)
    a = rows[A]
    assert a["since"] == "2026-03-10" and a["nrm"] == {"CPI": [20, 1], "ECPM": [6, 1], "ROAS_G": [0.4, 1], "GAP": [40, 0]}   # the frozen baselines (no GAP alarm: its healthy level)
    assert a["lost"]["inr"] == pytest.approx(175000) and a["lost"]["usd"] == pytest.approx(2100)      # the build's period number
    since = days("2026-03-10", "2026-03-28")                                            # since c: 19 days × (50,000 − 15,000 ÷ 0.4)
    assert a["lost"]["sinr"] == pytest.approx(19 * 12500) and a["lost"]["susd"] == pytest.approx(sum(12500 * fxd(x) for x in since), abs=0.01)
    assert a["lost"]["pre"] and a["lost"]["from"] == "2026-03-10"
    assert rows[B]["nrm"]["CPI"] == [10, 1] and rows[B]["nrm"]["ECPM"] == [3, 0] and rows[B]["lost"] is None
    assert rows[D]["nrm"] == {"CPI": None, "ECPM": None, "ROAS_G": None, "GAP": None}
    t = d["text"]
    assert "Data till 28 Mar 2026 (final) · Last check 30 Mar, 10:52 IST" in t
    assert "● 1 Alarm ● 1 Watch ● 2 OK · Money lost: ≈₹1.8 L" in t
    assert "Alpha App spend ₹7.0 L · since 10 Mar (19 din) ₹31.3 +56% vs ₹20.0 $5.00 −17% vs $6.00 30.0% −25% vs 40.0% 75.0 +88% vs 40.0 10 Mar 19 din se" in t
    assert "Alarm ≈₹1.8 L since 10 Mar: ≈₹2.4 L" in t
    assert "no normal yet" in t and "Not linked spend: ₹12.3k (3 store ids) — Marketing ROAS me" in t
    # the $ view: the same words, the numbers at each day's own rate; the % the same (CPI's $ normal at the period's rate)
    u = out["def_usd"]["text"]
    assert "Money lost: ≈$2,100" in u and "$0.38 +56% vs $0.24" in u and "since 10 Mar: ≈$2,853" in u


def test_not_linked_spend_follows_the_period_picked(out):
    """The pointer ships the unlinked spend per day (+ each store id's runs of days): the footer sums the picked period
    (₹ or $) and counts the store ids with spend inside it; the old one-total shape is shown as it is."""
    f = out["foot"]
    assert f["d14"] == "Not linked spend: ₹900 (2 store ids) —" and f["d7"] == "Not linked spend: ₹700 (2 store ids) —"
    assert f["cus"] == "Not linked spend: ₹500 (1 store id) —"                          # 20–24 Mar: the second store id starts on 25 Mar
    assert f["cus_late"] == "Not linked spend: ₹300 (2 store ids) —" and f["all"] == f["d14"]
    assert f["d7_usd"] == "Not linked spend: $7.00 (2 store ids) —"                       # the $ view: the dated $ series
    assert f["yday"] is None and f["before"] is None and f["junk"] is None                # nothing in the period / a bad shape: no line
    assert f["old_shape"] == "Not linked spend: ₹12.3k (3 store ids) —"


def test_other_periods_are_judged_by_the_page(out):
    w = out["p7_wait"]
    assert all(r["wait"] for r in w["rows"]) and "⏳ Loading…" in w["text"] and "● … Alarm" in w["text"]
    assert out["p7"]["loads"] == ["cpi.json.gz"]
    p7 = by(out["p7"]["rows"])
    assert p7[A]["st"] == "alarm" and p7[A]["since"] == "2026-03-10" and p7[A]["lost"]["inr"] == pytest.approx(7 * 12500)
    assert p7[A]["lost"]["usd"] == pytest.approx(sum(12500 * fxd(x) for x in days("2026-03-22", "2026-03-28")), abs=0.01)
    assert p7[E_]["st"] == "paused" and p7[D]["st"] == "new" and p7[C_]["st"] == "ok"
    # December: the old D0 ROAS alarm (closed 20 Dec) — Dec 1–15 at 33 % vs B 40 %, then normal again
    dec = by(out["pdec"])
    assert dec[A]["st"] == "fixed" and dec[A]["since"] == "2025-12-01" and not dec[A]["lost"]["pre"]   # closed inside the month
    assert dec[A]["nrm"]["ROAS_G"] == [0.4, 0]                                          # closed by the period's end: the healthy level
    assert dec[A]["lost"]["inr"] == pytest.approx(15 * (50000 - 50000 * 0.33 / 0.4))
    usd = by(out["pdec_usd"])[A]["lost"]["usd"]
    assert usd == pytest.approx(sum(8750 * fxd(x) for x in days("2025-12-01", "2025-12-15")), abs=0.01)
    assert D not in dec                                                                 # no spend in the period: no row
    feb = by(out["pfeb"])
    assert {k: v["st"] for k, v in feb.items()} == {A: "ok", B: "ok", C_: "ok", E_: "ok", Z: "ok"}
    assert feb[A]["nrm"] == {"CPI": [20, 0], "ECPM": [6, 0], "ROAS_G": [0.4, 0], "GAP": [40, 0]} and feb[A]["lost"] is None
    y = by(out["pyday"])[A]                                                             # Yesterday (after t): D0 not final
    assert y["st"] == "alarm" and y["lost"]["na"] and y["lost"]["sinr"] == pytest.approx(19 * 12500)
    assert by(out["p14_from_file"])[A] == by(out["def"]["rows"])[A]                     # the default view: the pointer, file or not


def test_normal_and_status_rules(out):
    n = out["normal"]
    assert n["open"] == {"v": 33, "b": 1, "c": "2026-02-20", "src": "B"}                # open at the period's end: its baseline
    assert n["settled"] == {"v": 99, "b": 1, "c": "2026-02-20", "src": "B"}             # D1: a settled one counts as open until its close
    assert n["closed"] == {"v": 20, "b": 0, "src": "H0", "on": None}                    # closed by then: H the day before
    assert n["later"] == {"v": 20, "b": 0, "src": "H0", "on": None}                     # opened after the period: not yet
    assert n["h"] == {"v": 6, "b": 0, "src": "H0", "on": None} and n["after_t"] == {"v": 6, "b": 0, "src": "H0", "on": None}   # after t: the last shipped day
    j = out["judge"]
    assert j["line"]["w"] is None and j["line"]["since"] is None and j["line"]["fam"] is None and j["line"]["e"] is None   # a LINE never sets the status
    # Alarm / Watch need an episode still OPEN at the period's end: the open D0 ROAS alarm, not the closed GAP one
    assert (j["two"]["w"], j["two"]["since"], j["two"]["fam"]) == (0, "2026-03-12", "ROAS_G")
    assert j["two"]["e"]["fam"] == "ROAS_G" and j["two"]["e"]["closed"] is None             # … and the episode itself
    # an ALERT that closed inside the period → Fixed (grade 2) with its own change start; a closed WATCH says nothing
    assert (j["fixed"]["w"], j["fixed"]["since"], j["fixed"]["fam"]) == (2, "2026-03-05", "GAP")
    assert j["late"]["w"] is None                                     # opened after the period's end: not known then


def test_d1_settled_is_open_until_its_close(out):
    d = out["d1"]
    assert d["open"] == {"v": 99, "b": 1, "c": "2026-02-20", "src": "B"}                # closes after the period's end: B on the whole period
    assert d["on_close"]["b"] == 0 and d["on_close"]["v"] == 20                        # closed by the period's end (on that day): skipped → H
    assert d["closed"]["b"] == 0 and d["closed"]["v"] == 20


def test_d2_money_only_from_the_d0_roas_episodes(out):
    d = out["d2"]
    assert d["gamma"]["st"] == "alarm" and d["gamma"]["lost"] is None                   # an AdMob install-day alarm: a status, no money
    assert d["beta_def"] is None                                                        # a pointer number of that line: not shown
    assert d["sum"].startswith("Money lost: ≈₹87.5k") and d["money_line"] == ""         # only Alpha's D0 ROAS days (7 × ₹12,500)
    assert "lossC0" not in _page()                                                      # the AdMob loss lives only in the Loss math tab
    lm = out["lm"]["def"]
    assert "AdMob D0 pe: loss = $6,590 − $1,779 ÷ 50.0% = ≈$3,031" in lm and "list / summary / sort me sirf Google D0 ka nuksaan" in lm
    h = out["hist"]
    assert "≈₹10.3 L" in h and "≈₹2.4 L" in h                                           # the D0 ROAS rows' money (the AdMob line shows "—")
    assert "Install-day ROAS D0 (AdMob) down Slow drift Open Line 11 Mar 2026 22 Mar 2026 — 50.0% −20% —" in h


def test_d3_normal_never_turns_every_app_new(out):
    d = out["d3"]
    st = d["all"]["st"]                                                                 # All time: H(a−1) does not exist → the first known H inside
    assert [st[k] for k in (A, B, C_, E_, Z, D)] == ["alarm", "watch", "ok", "ok", "ok", "new"]    # only the truly new app is New
    assert d["all"]["nrm"]["CPI"] == {"v": 20, "b": 0, "src": "Hin", "on": "2025-10-29"}
    assert d["all"]["a"]["ROAS_G"]["b"] == 1 and d["all"]["a"]["ROAS_G"]["src"] == "B"   # an episode open at the end: its baseline
    assert "normal = 29 Oct 2025 level" in d["all"]["cell"]                                  # the cell says which normal it is
    assert d["all"]["verdict"].startswith("Sab normal ke andar: CPI ₹20.0 → ₹20.0")
    e = d["early"]                                                                      # an early Custom (starts at day0)
    assert set(e["st"].values()) == {"ok"} and e["nrm"]["ROAS_G"]["src"] == "Hin" and "normal = 29 Oct 2025 level" in e["cell"]
    p = d["pre"]                                                                        # a period that ends before any healthy level exists
    assert set(p["st"].values()) == {"new"} and "no normal yet" in p["cell"]
    assert "history kam hai" not in p["verdict"] and p["verdict"].startswith("Normal nahi bana — period ke end tak")
    assert d["h"] == {"v": 5, "b": 0, "src": "Hin", "on": "2025-10-03"}                 # first known inside [a, b]
    assert d["h0"]["src"] == "H0" and d["h0"]["v"] == 6 and d["h_none"] is None and d["h_after"]["v"] == 7


def test_d4_d0_roas_now_counts_days_up_to_t(out):
    d = out["d4"]
    # This month (1 Mar … today): D0 ROAS on 1–28 Mar only: (9 × 40 % + 19 × 30 %) of ₹50,000 a day ÷ 28 days
    assert d["tm"]["roas"] == pytest.approx((9 * 0.4 + 19 * 0.3) / 28) and d["tm"]["till"] == "2026-03-28" and not d["tm"]["nf"]
    assert d["tm"]["sp1"] == pytest.approx(28 * 50000 * 0.012 * 1e6)                    # (the spend of those 28 days only)
    assert "33.2% −17% vs 40.0% till 28 Mar" in d["text_tm"]
    assert d["today"]["roas"] is None and d["today"]["nf"] and "— not final yet" in d["text_today"]
    assert d["d14"] == {"till": None, "nf": False} and not d["till_in_14"]              # a period ending at t: no note


def test_since_n_din_only_while_open_at_the_period_end(out):
    s = out["since"]
    c = s["closed"]                                                                     # December: the alarm closed on 20 Dec
    assert c["since"] == "2025-12-01" and not c["open"] and c["to"] == "2025-12-20" and not c["din"]
    assert "spend ₹15.5 L · 1 Dec – 20 Dec 2025" in c["text"] and "1 Dec – 20 Dec 2025 Fixed" in c["text"]   # (a past year keeps its year)
    assert c["verdict"].startswith("D0 ROAS 1 Dec – 20 Dec 2025 normal se neeche rahi (ab band). Is period me 36.6% (normal 40.0%)")
    o = s["open_at_b"]                                                                  # 1–10 Dec: still open on the last day → "N din se"
    assert o["open"] and "since 1 Dec 2025 (10 din)" in o["text"] and "1 Dec 2025 10 din se" in o["text"]
    assert o["verdict"].startswith("D0 ROAS 1 Dec 2025 se normal se neeche: 33.0% (normal 40.0%)")
    assert "20 Mar – closed" in s["def_closed"]["text"] and "din se" not in s["def_closed"]["text"].split("Alarm")[0]   # the pointer lists open ones only
    assert s["def_closed"]["n"] == 1 and out["sc"]                                      # (a closed alarm is not an open Alarm) · the pointer's lost.sc is the default "since c"


def test_nav_badge_and_alerts_note_count_open_alert_episodes(out):
    assert out["alarm0"] == 1                                                           # a closed alarm the window still touches: not counted
    a = out["alarm1"]
    assert a["n"] == 2 and "<b>2 alarm</b>" in a["note"] and "<b>1 alarm</b>" in a["note_beta"]   # an open ALERT episode on another app: counted


def test_loss_math_baseline_and_ratio_column(out):
    lm = out["lm"]
    assert "÷ 36.0% = ≈$0.00 (normal period se ek din pehle ka healthy level" in lm["feb"]            # no open C0 episode: H the day before
    assert "÷ 36.0% = ≈$1,573 (normal period ka pehla healthy level, 29 Oct 2025" in lm["early"]          # before H exists: the first known inside
    assert "÷ 50.0% = ≈$3,031 (normal alarm se pehle ka" in lm["def"]                                 # an episode open at the end: its baseline
    assert out["lm_head"]                                                                             # Ratio right after Month


def test_file_states(out):
    f = out["all_fail"]
    assert "⚠️ Data load nahi hua. Try again" in f["text"] and f["retry"] and "normal —" in f["text"]
    assert out["all_retry"] == {"loads": ["cpi.json.gz"], "wait": False}
    assert out["open1"]["wait"] and out["open1"]["loads"] == ["cpi_c0000000000a.json.gz"]
    assert "⚠️ Data load nahi hua. Try again" in out["app_fail"]["text"] and out["app_fail"]["retry"]
    assert out["app_retry"] == {"loads": ["cpi_c0000000000c.json.gz"], "ok": True}
    assert "⚠️ Data load nahi hua" in out["wrong_key"]                                   # a file of another key is refused
    assert out["bad_key"]["loads"] == [] and "detail file nahi bani" in out["bad_key"]["text"]


def test_details_and_every_tab(out):
    assert out["verdict"] == "D0 ROAS 10 Mar se normal se neeche: 30.0% (normal 40.0%). CPI ₹20.0 → ₹31.3 , eCPM $6.00 → $5.00 ."
    assert out["money"] == ("💸 ≈₹2.4 L zyada kharch hua — 10 Mar se ab tak ₹9.5 L spend pe utni hi D0 value normal ROAS (40.0%) "
                            "pe sirf ₹7.1 L me milti.")
    tb = out["tabs"]
    assert not any(v["err"] for v in tb.values())
    assert tb["ch"]["svgs"] == 3 and out["chd"] == ["cpx-c1", "cpx-c2", "cpx-c3"]
    assert tb["ch"]["labels"] == ["₹20.0", "₹31.3", "normal ₹20.0", "$6.00", "$5.00", "normal $6.00", "40.0%", "30.0%", "normal 40.0%"]
    s = out["series"]                                                                   # 14-day sums: ₹ ÷ installs
    assert s[0] == ["2026-03-01", 20, 20] and s[-1] == ["2026-03-28", 31.25, 20]
    assert s[9][1] == pytest.approx(700000 / (13 * 2500 + 1600))                        # 10 Mar: one day at 1,600 installs
    su = out["series_usd"][-1]
    assert su[1] == pytest.approx(sum(50000 * fxd(x) for x in days("2026-03-15", "2026-03-28")) / 22400)
    assert su[2] == pytest.approx(20 * su[1] / 31.25)                                   # the $ normal at the window's rate
    dw = out["day"]
    assert [z[:2] for z in dw["first"]] == [["2026-03-30", True], ["2026-03-29", True], ["2026-03-28", False], ["2026-03-27", False]]
    assert dw["rows"] == [31, 61, 60]                                                   # 30 rows (+ head), Show 30 more
    assert [f["fam"] for f in dw["t"]["fams"]] == ["ROAS_G", "CPI", "ECPM"]             # the open families that day
    assert "Rest 5% ₹35.0k — — —" in tb["cc"]["text"] and "≈ app installs" not in tb["cc"]["text"]   # the Rest row: its spend and share only
    assert "⚠️ CPI up · since 12 Mar" in tb["cc"]["text"]
    assert "tROAS · target 55.0%" in tb["cp"]["text"] and "tCPA · target not known" in tb["cp"]["text"]
    assert "1 campaign ka is period me spend nahi" in tb["cp"]["text"]
    assert "Same country mix pe (normal span ke weights) price ka badlaav: −17%" in tb["ek"]["text"]
    assert "Sirf mix badalne se (purane eCPM pe): −4%" in tb["ek"]["text"] and "AdMob Network" in tb["ek"]["text"]
    # ⏳ the first session / returning days after the nvr file's final till (GA4_FINAL_DAYS 7: today − 7) are in the
    # sums, said not final (from the normal span's first day when it is not final either); none at the rollback / before
    nf = out["ek_nf"]
    assert nf["f7"] == ("⏳ First session / returning (GA4): 24 Mar – 28 Mar 2026 abhi final nahi — GA4 in dino me baad "
                        "me bhi jodta hai, ye numbers abhi badal sakte hain.")
    assert nf["early"].startswith("⏳ First session / returning (GA4): 24 Feb – 28 Mar 2026 abhi final nahi")
    assert nf["old"] == nf["none"] == "" and "⏳" not in tb["ek"]["text"]
    assert "= ₹7.0 L − ₹5.3 L = ≈₹1.8 L" in tb["lm"]["text"] and "= ₹9.5 L − ₹7.1 L = ≈₹2.4 L" in tb["lm"]["text"]
    assert "1.11×" in tb["lm"]["text"]                                                  # Google D0 ÷ AdMob D0 (fixture: 1 ÷ 0.9)
    h = tb["hi"]["text"]
    assert h.index("Install-day ROAS D0 (AdMob) down") < h.index("Closed · recovered")  # newest first
    assert "≈₹10.3 L" in h and "₹20.0 +56%" in h


def test_one_row_open_at_a_time_and_one_app(out):
    assert out["open2"] == {"open": B, "tab": "ch", "dets": 1} and out["close"] == {"open": None, "dets": 0}
    o = out["one"]
    assert o["rows"] == 1 and o["open"] == A and o["det"] and not o["name"] and not o["sum"] and o["after_tap"] == A
    assert "Is app ka is period me Google Ads spend nahi" in o["none"]


def test_keep_no_page_jump(out):
    for w in ("375", "1280"):
        k = out["keep"][w]
        assert k["dy"] == [-120] and k["open"] == C_ and k["held"] == "900px"          # the tapped row back in place, height held
        assert k["close"]["open"] is None
    assert out["keep"]["push_375"] == ["cpx-dd"] and out["keep"]["push_1280"] == []     # a phone's Back closes the details


def test_picker_controls(out):
    assert out["sel"] == "60" and out["sel_bad"] == "60"
    assert out["mon"] == ["mon:2026-02", ["2026-02-01", "2026-02-28"]]
    assert out["cus"] == ["cus", ["2026-02-28", "2026-03-02"]]
    assert out["mover"] == ["mon:2026-01", "mon:2026-02", "mon:2026-03"]
    assert out["roas_link"] == ["roas"]


def test_outside_the_screen(out):
    assert out["alarmN"] == 1 and out["alarmN_beta"] == 1                                # the nav badge: every visible app
    assert "📉 CPI vs eCPM: <b>1 alarm</b>" in out["note"] and "show('cpx')" in out["note"]
    assert out["note_beta"] == ""                                                       # the header's app has none
    c = out["card"]
    assert c["a"]["st"] == "bigda" and c["a"]["line"].startswith("<b>Alarm</b> since 10 Mar · CPI ₹31.3 (+56%)") and "≈₹1.8 L lost" in c["a"]["line"]
    assert c["b"]["st"] == "dhyan" and c["c"]["st"] == "normal" and c["d"]["st"] == "jaldi" and c["none"]["st"] == "lagu"


def test_developer_copy_shows_nothing(out):
    assert out["dev"] == {"ptr": None, "html": "", "n": 0, "note": "", "card": None}


def test_hostile_name_and_classes(out):
    assert not out["def"]["hostile_raw"] and out["def"]["hostile_esc"]
    for c in out["classes"]:
        assert c.startswith("cpx-") or c in ("card", "aicon", "mvm"), c                 # (aicon: the page's own icon helper · mvm: its month mover)
    assert len(out["ids"]) == len(set(out["ids"])) and all(i.startswith('id="cpx-') for i in out["ids"])
    assert out["bad_words"] == []


def test_wiring():
    p = _page()
    assert ('<li id="nav-cpx-li" hidden><button data-screen="cpx"><span class="i">📉</span> CPI vs eCPM '
            '<span class="badge" id="nav-cpx" hidden></span></button></li>') in p
    assert p.index('data-screen="roas"><span class="i">💰</span> Marketing ROAS') < p.index('id="nav-cpx-li"') < p.index('data-screen="value"><span class="i">💸</span>')
    assert "try{ root.append(renderCpx()); }catch(e){}" in p and "li.hidden=!CPX.ptr()" in p and "bd.hidden=!n" in p
    assert "if(id==='cpx') CPX.show(); else CPX.left();" in p
    assert 'cpx:["CPI vs eCPM",' in p
    assert re.search(r"cpx:\['CPI vs eCPM','📉','cpx','cpx'\]", p)
    assert re.search(r"const HUB_ALL=\[[^\]]*'roas','cpx'", p) and re.search(r"const HUB_APP=\[[^\]]*'roas','cpx'", p)
    assert "(t!=='cpx'||cx)" in p and "cx=!!CPX.ptr()" in p and "(c[0]!=='cpx'||cx)" in p
    assert "['cpx','cpx','CPI vs eCPM','📉','cpx']" in p and "['roas','roas','Marketing ROAS','💰','rv:ads']" in p   # the ROAS card untouched
    assert "if(src==='cpx'){ try{ return CPX.card(name)" in p
    assert 'body[data-screen="cpx"] #rangectl,body[data-screen="cpx"] #rangecustom,body[data-screen="cpx"] #rangemon{display:none!important}' in p
    assert 'body[data-screen="cpx"] #smp-pick{display:inline-flex}' in p
    alerts = p[p.index("function renderAlerts(){"):p.index("// ---------- DEDUCTIONS")]
    assert "try{ cpn=CPX.alertNote(); }catch(e){}" in alerts and "${ga4}${cpn}" in alerts
    # the module: no top-level DOM / storage work; its own cpx- classes only (never the global 'chip'); no class 'cpi-'
    m = p[p.index("const CPX=(()=>{"):p.index("function renderCpx(){")]
    assert 'class="chip' not in m and "'chip'" not in m and "cpx-tab" in m
    for c in re.findall(r'class="([^"$]+)"', m):
        for w in c.split():
            assert w.startswith("cpx-") or w in ("card", "ct", "note", "lnk"), w        # (the Alerts note uses the page's own)
    assert m.index("localStorage") > m.index("function perLoad")
    assert "window.__DEV_VIEW__" in m


def test_list_layout_fits_every_width():
    p = _page()
    m = p[p.index("/* ---- 📉 CPI vs eCPM (CPX)"):p.index("/* ---------- 👥 Audience")]
    # the screen is its own container: the list lays itself out by the room it has (the sidebar takes 220 px of a wide window)
    assert re.search(r'\.screen\[data-screen="cpx"\]\{[^}]*container:cpx/inline-size', m)
    base = m[m.index(".cpx-row{display:grid"):m.index("@container cpx")]
    assert 'grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"app loss" "m m"' in base   # the default = the 2-line card
    q = m[m.index("@container cpx (min-width:980px)"):m.index("@media (max-width:760px)")]
    tracks = re.search(r"grid-template-columns:([^;]+);grid-template-areas:none", q).group(1)
    assert "minmax(0,1.9fr) repeat(4,minmax(0,1fr))" in tracks                           # shrinkable tracks: nothing can push Money lost out
    assert not re.search(r"minmax\(\d+px", tracks)                                        # … no fixed minimum
    px = sum(int(x) for x in re.findall(r"(?<![\d.(,])(\d+)px", tracks))
    assert px + 8 * 10 + 28 + 100 + 5 * 95 <= 980                                       # fixed tracks + gaps + padding + 5 flexible columns ≥ 95 px fit 980 px
    assert "@container cpx (max-width:520px){.cpx-mrow{grid-template-columns:repeat(2,minmax(0,1fr))}}" in m   # a phone: the 4 numbers two by two
    assert ".cpx-nm{white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}" in q   # an app's name: two lines where the column is narrow
    assert 'class="cpx-nm" title="${E(r.name)}"' in p
    assert "@media (min-width:761px){.cpx-mob" not in m                                  # (the old viewport rule that cut the Money column)
    assert "grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))" in m     # the charts: 3 / 2 / 1 across by the room


def test_ads_to_pay_back_on_the_list_day_wise_and_countries(out):
    # Alpha, the default 14 days (15–28 Mar): ($ spend ÷ 22,400 installs) × (700,000 impressions ÷ $3,500) — one number in both views
    usd = sum(50000 * fxd(x) for x in days("2026-03-15", "2026-03-28"))
    g = out["gap"]
    assert g["in"] == pytest.approx(usd / 22400 * 200) and g["us"] == g["in"] and g["in"] == pytest.approx(75.0)
    # … and where the rates do not cancel (7 days, one day): ₹ and $ views the same number, each day's own rate
    s = out["sums"]
    y = date(2026, 3, 29)
    assert s["INR"]["ay"]["gap"] == s["USD"]["ay"]["gap"] == pytest.approx(50000 * fxd(y) / 1600 * 200)
    wk = sum(50000 * fxd(x) for x in days("2026-03-22", "2026-03-28"))
    assert s["INR"]["a7"]["gap"] == s["USD"]["a7"]["gap"] == pytest.approx(wk / (7 * 1600) * 200)
    assert g["now"]["v"] == g["in"] and g["now"]["n"] == 40 and g["now"]["d"] == pytest.approx(0.875)   # vs its healthy level
    assert out["def"]["gap_head"] and out["def"]["gap_tile"]                            # the wide list's column, the phone's tile
    assert "75.0 +88% vs 40.0" in out["def_usd"]["text"]
    # the alarm's own family: its number and normal lead the sentence
    assert g["verdict"].startswith("Ads to pay back an install 12 Mar se normal se upar: 75.0 (normal 40.0). CPI ")
    # Day-wise: per day ($ spend ÷ installs) × (impressions ÷ $ earnings), final or not
    t = out["day"]["t"]
    assert t["gap"] == pytest.approx(round(50000 * fxd(date(2026, 3, 28)), 2) / 1600 * (50000 / 250.0))
    assert out["gap"]["no_rev"] is None and out["gap"]["no_rev_title"]                   # a day with no AdMob earnings: "—" and why, never 0
    assert out["day"]["gap_nf"] == pytest.approx(50000 * fxd(TODAY) / 1600 * 200)       # (a not-final day too, each day's own rate)
    w = out["tabs"]["dw"]["text"]
    assert "CPI eCPM Ads to pay back Ads / user" in w and "Ads to pay back = 1 install ka kharch (CPI) wapas laane" in w
    # Countries: the column between eCPM and the alarms; a country's own GAP alarm is its normal (US: base 50), else the 28 days before
    c = out["tabs"]["cc"]["text"]
    assert "CPI eCPM Ads to pay back Alarm" in c and "vs 50.0" in c
    assert "⚠️ Ads to pay back an install up · since 12 Mar" in c
    r = out["gap_why"]                                                                  # a country's "—" names its own cause
    assert r == {"none": "AdMob data nahi", "apart": "installs aur AdMob ke din alag", "noinst": "installs nahi", "norev": "AdMob kamai nahi", "nosp": "spend nahi"}


def test_no_owner_data_in_the_fixture():
    with open(os.path.join(ROOT, "tests", "cpx_fixture.js"), encoding="utf-8") as f:
        src = f.read()
    ids = set(re.findall(r"ca-app-pub-\d{16}~\d+", src))
    assert ids and all(i.startswith("ca-app-pub-0000000000000000~") for i in ids)
    assert set(re.findall(r"com\.[a-z0-9_.]+", src)) <= {"com.synth."}


def test_chart_country_picker_drives_the_same_three_charts(out):
    c = out["cty"]
    # All countries first (default): the app's three charts exactly as before; the file's countries by the period's spend share
    assert c["all"]["opts"] == [["", True, "All countries"], ["IN", False, "[IN] Name IN · 60%"], ["US", False, "[US] Name US · 25%"],
                                ["BR", False, "[BR] Name BR · 10%"]]
    assert c["list"] == [["IN", 0.6], ["US", 0.25], ["BR", 0.1]] and c["ls_read"]
    assert c["all"]["titles"] == ["CPI ₹ (cost ÷ installs)", "eCPM $ (AdMob)", "D0 ROAS (Google D0 ÷ cost)"]
    assert c["all"]["labels"] == out["tabs"]["ch"]["labels"] and c["all"]["svgs"] == 3
    # a country: the SAME three charts (never a fourth) from its own lines, its own normal printed; remembered per app
    us = c["us"]
    assert us["svgs"] == 3 and us["titles"] == ["CPI ₹ (cost ÷ downloads)", "eCPM $ (AdMob country)", "D0 ROAS (AdMob-matched)"]
    assert us["labels"] == ["₹20.0", "₹31.3", "normal ₹20.0", "$9.60", "$8.00", "normal $9.60", "43.2%", "32.4%", "normal 43.2%"]
    assert [o[0] for o in us["opts"] if o[1]] == ["US"] and "Teeno chart sirf is country ke" in us["text"]
    assert json.loads(c["ls"]) == {A: "US"} and json.loads(c["ls2"]) == {}
    assert "AdMob-matched" in us["text"] and "sirf matured din" in us["text"] and "1 Nov 2025 se" in us["text"]
    # the 14-day sums = hand math on the country's own arrays (D0 ROAS: r0 ÷ $ cost; unknown r0 → no point, the normal kept)
    for x, v, n, h in c["us_roas"]:
        assert n == 0.432 and (v is None) == (h is None) and (v is None or v == pytest.approx(h, rel=1e-9))
    assert [r[1] for r in c["us_roas"]][-3:] == [None] * 3 and c["us_roas"][5][1] == pytest.approx(0.324)
    assert all(v == pytest.approx(h) and n == 20 for _, v, n, h in c["us_cpi"]) and c["us_cpi"][0][1] == pytest.approx(31.25)
    assert c["us_ecpm"][0][1] == pytest.approx(c["us_ecpm"][0][3]) and c["us_ecpm"][0][2] == 9.6
    (x, v, n, (hv, hn)), = c["us_cpi_usd"]                    # $ view: dated $ ÷ downloads; the ₹ normal × the window's own rate
    assert v == pytest.approx(hv) and n == pytest.approx(hn)
    # a country without its D0 in this build: two charts + a note (never a chart of zeros); its own LINE episode shaded
    assert c["br"]["svgs"] == 2 and "country-wise install-day revenue nahi" in c["br"]["text"] and c["br"]["shade"] == 1
    assert c["bad"] == "BR"                                   # a code the file does not have: refused
    assert c["back"]["titles"] == c["all"]["titles"] and c["back"]["labels"] == c["all"]["labels"]
    # read once per viewer; a code the file no longer has → All countries; a throwing storage never breaks the charts
    assert c["read"] == ["IN", ""]
    assert c["throw"]["titles"] == c["all"]["titles"] and not c["throw"]["err"] and c["throw"]["after"] == us["titles"]
    # no page jump: the picker goes back to its place; an app file with no country: no picker, the charts as before
    assert c["keep"] == {"dy": [52], "cty": "US"}
    assert c["none"]["opts"] == [] and c["none"]["titles"] == c["all"]["titles"]


def test_country_picker_wiring_literals():
    src = _page()
    a, b = src.index("const CPX=(()=>{"), src.index("function renderCpx(){")
    m = src[a:b]
    assert "CTY_LS='cpx_cty_v1'" in m and "data-cpx-cty" in m and "keep('[data-cpx-cty]'" in m
    assert m.count("try{ localStorage.setItem(CTY_LS") == 1 and "localStorage.getItem(CTY_LS)" in m
    assert ".cpx-ctyp{" in src and "class=\"chip" not in m


# ── 📈 the three charts move together (owner, 7 Nov 2026: "koi ak chart pe arrow kru to vo data baki ke dono chart me bhi same
# period ka data selct ho — tino chart sath me same time ka data dikhayega") ──
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _win(end):                     # the tooltip's window: the 14 days ending `end` (the year at its end; on both across a year)
    end = date.fromisoformat(end)
    lo, d = end - timedelta(13), (lambda x: "%d %s" % (x.day, MON[x.month - 1]))
    return "%s %d – %s %d" % (d(lo), lo.year, d(end), end.year) if lo.year != end.year else "%s – %s %d" % (d(lo), d(end), end.year)


def _day_at(frm, n, f):            # a chart's own day under the pointer at a fraction f of its width (viewBox 360, margins 10 / 12)
    i = max(0, min(n - 1, int((f * 360 - 10) / 338 * (n - 1) + 0.5)))
    return (date.fromisoformat(frm) + timedelta(i)).isoformat()


def test_charts_move_together_on_every_set_at_both_widths(out):
    s = out["sync"]
    for key, n in (("all", 3), ("us", 3), ("br", 2)):              # All countries · a country · a country without its D0 (2 + a note)
        for wt in ("d", "m"):                                      # 3 across (desktop) · one under the other (phone)
            moves = s[key + "_" + wt]
            assert len(moves) == 3 * n and s[key + "_" + wt + "_titles"] == n
            for mv in moves:                                       # over chart 1 / 2 / 3 at 25 / 60 / 95 % of its width
                day = _day_at(mv["from"], mv["N"], mv["f"])
                tips = mv["s"]
                assert mv["day"] == day and len(tips) == n
                assert all(t["on"] and t["rule"] == "visible" for t in tips), (key, wt, mv["k"], mv["f"])
                assert [t["win"] for t in tips] == [_win(day)] * n           # the SAME 14-day window on every chart of the set
                assert [t["text"] for t in tips] == mv["exp"]                # … each with its own numbers of that window
                assert len({t["x"] for t in tips}) == 1                      # (the same days: each rule at the same x)
                assert all(0 <= t["left"] <= t["w"] - 200 for t in tips)     # each tip inside its own chart
            assert all(not t["on"] and t["rule"] == "hidden" for t in s[key + "_" + wt + "_leave"])   # the pointer gone: none
    # the numbers printed on each tip; the country's D0 ROAS has no number on its last 3 days (not matured): "—" + its normal
    mid = next(m for m in s["all_d"] if m["k"] == 1 and m["f"] == 0.6)
    assert [t["text"].split("(14 din ka jod) ")[1] for t in mid["s"]] == ["₹20.0 · normal ₹20.0 (±0%)", "$6.00 · normal $6.00 (±0%)",
                                                                          "40.0% · normal 40.0% (±0%)"]
    for m in s["us_d"] + s["us_m"]:
        cpi, ecpm, roas = (t["text"].split("(14 din ka jod) ")[1] for t in m["s"])
        assert cpi.startswith("₹") and ecpm.startswith("$") and "—" not in cpi + ecpm
        assert (roas == "— · normal 43.2%") == (m["f"] == 0.95) and (m["f"] == 0.95 or roas[0].isdigit())
    assert all("—" not in t["text"] for m in s["all_d"] + s["all_m"] for t in m["s"])


def test_charts_move_together_on_a_phone_tap_and_leaving_hides_them(out):
    s = out["sync"]
    t = s["tap"]                                                   # the finger lifted, then the click: all three, one window
    assert [z["on"] for z in t["s"]] == [True] * 3 and len({z["win"] for z in t["s"]}) == 1 and t["s"][0]["win"]
    assert t["open"] == A and t["tab"] == "ch" and t["det"]          # (a tap on a chart never folds the details)
    for k in ("gap", "fn"):                                        # onto the gap of the set / the note under it: none
        assert all(not z["on"] and z["rule"] == "hidden" for z in s[k])


def test_charts_pointer_is_cheap(out):
    c = out["sync"]["cheap"]
    assert c["days"][0] == c["days"][1] == c["days"][2] != c["days"][3] == c["days"][4]
    assert c["same"] == "b" and c["other"] == "b"                  # inside one day (this chart or another of the set): no write
    # a new day: every chart's box read before the first write, every tip's width before the first move (one forced layout)
    for k in ("first", "next", "back"):
        assert re.fullmatch(r"b{4}w+o{3}w{3}", c[k]), (k, c[k])
    assert c["n1"] == [1, 1, 1] and c["n2"] == [2, 2, 2]            # each tip rebuilt once per new day …
    assert c["n3"] == [2, 2, 2] and c["on"] == [True] * 3           # … and not again for the same day after leaving


def test_charts_match_by_date_never_by_index(out):
    g = out["sync"]["syn"]
    D = lambda k: (date(2026, 1, 5) + timedelta(k)).isoformat()
    assert g["N"] == [[D(0), 60], [D(20), 40], [D(0), 39], [D(0), 60]]   # s2 starts 20 days later; s3 ends 20 days earlier, no day 10
    tip = lambda nm: {z["id"]: z for z in g[nm]["s"]}
    t = tip("s1_5")                                                # s1 day 5: s3 its day 5; s2 (from day 20) nothing; the lone chart none
    assert t["cpx-s1"]["win"] == t["cpx-s3"]["win"] == _win(D(5)) and t["cpx-s3"]["text"] == g["s1_5"]["exp"][2]
    assert not t["cpx-s2"]["on"] and t["cpx-s2"]["rule"] == "hidden" and not t["cpx-o1"]["on"]
    t = tip("s1_10")                                               # s3 has no point on day 10: its rule between days 9 and 11 + "—"
    assert t["cpx-s3"]["on"] and t["cpx-s3"]["rule"] == "visible" and t["cpx-s3"]["x"] == 94.5
    assert t["cpx-s3"]["text"] == _win(D(10)) + " (14 din ka jod) —" and g["s1_10"]["exp"][2] is None
    t = tip("s1_25")                                               # s2 without a number in its first 14 days: "—" + its normal
    assert t["cpx-s2"]["text"] == _win(D(25)) + " (14 din ka jod) — · normal $4.00" and t["cpx-s3"]["win"] == _win(D(25))
    t = tip("s1_50")                                               # s3 ends on day 39: nothing there
    assert not t["cpx-s3"]["on"] and t["cpx-s3"]["rule"] == "hidden" and t["cpx-s2"]["win"] == _win(D(50))
    for nm, k in (("s2_0", 1), ("s3_last", 2)):                    # s2's 1st point = s1's 21st, s3's 20th; s3's last = s1's 40th, s2's 20th
        t, day = tip(nm), g[nm]["day"]
        assert day == (D(20) if k == 1 else D(39)) and all(t[i]["win"] == _win(day) for i in ("cpx-s1", "cpx-s2", "cpx-s3"))
        assert [t[i]["text"] for i in ("cpx-s1", "cpx-s2", "cpx-s3")] == g[nm]["exp"][:3]
    t = tip("lone_7")                                              # a chart outside a set: its own tooltip only, as before
    assert t["cpx-o1"]["on"] and t["cpx-o1"]["text"] == g["lone_tip"] and t["cpx-o1"]["x"] == round(10 + 338 * 7 / 59, 2)
    assert not any(t[i]["on"] for i in ("cpx-s1", "cpx-s2", "cpx-s3"))
    t = tip("s1_after_lone")                                       # … and hidden again when the pointer is on the set
    assert not t["cpx-o1"]["on"] and t["cpx-s1"]["on"] and t["cpx-s3"]["on"] and not t["cpx-s2"]["on"]


def test_charts_move_together_wiring_literals():
    m = _page()
    m = m[m.index("const CPX=(()=>{"):m.index("function renderCpx(){")]
    assert "set=svg&&svg.closest('.cpx-chs')" in m and "set.querySelectorAll('svg[data-cpx-ch]')" in m
    assert "P.findIndex(p=>p.x===day)" in m and "if(tip._d!==day)" in m        # by the window's end date · rebuilt on a new day only
    assert "s.addEventListener('pointermove',onMove); s.addEventListener('click',onMove);" in m
    assert "s.addEventListener('pointerleave',()=>onMove({target:null}));" in m
    assert ".cpx-tip{position:absolute;" in _page()                                # (a tip never moves the page)


# ── 🕘 History · Levels: the level history, the ✓ recompute, the owner's actions ──
def test_levels_history_read_only_with_the_page_recompute(out):
    lv = out["lv"]
    ro = lv["ro"]
    assert ro["q"] == "no" and not ro["buttons"]                                   # no API: the history, read-only
    assert "History read-only" in ro["text"] and "Level = in dino ka exact average" in ro["text"]
    assert ro["checks"] == 2 and ro["warn"] == 1 and ro["typed"] == 1              # ✓ ✓, the tampered one ⚠, the typed one
    assert ro["fams"] == ["CPI", "ECPM", "ROAS_G"] and ro["more"]                  # CPI · eCPM · D0 ROAS first; the rest under More
    for w in ("Alarm baseline", "Accepted after 56 days", "Auto · first level", "Set by owner", "In force", "Resting level",
              "Gone", "₹7.0 L ÷ 35,000 installs", "24 Feb – 9 Mar 2026 (14 din)", "Owner actions", "Not applied · UnknownLevel",
              "Alarms"):
        assert w in ro["text"], w
    assert ro["text"].index("Levels") < ro["text"].index("Alarms")                 # the Levels block on top
    assert not ro["hostile_raw"] and ro["hostile_esc"]                             # the owner's note escaped
    assert all(c.startswith("cpx-") or c in ("aicon", "mvm") for c in ro["classes"]), ro["classes"]
    assert lv["ro403"] == {"q": "ro", "text": True, "buttons": False}              # not an admin: read-only, says so


def test_levels_check_against_hand_math(out):
    lv = out["lv"]
    # the first level: 1–14 Nov, ₹50,000 a day ÷ 2,500 installs a day = ₹20 (₹ as billed); $: Σ ₹50,000 × the day's rate ÷ Σ installs
    usd = sum(round(50000 * fxd(d), 2) for d in days("2025-11-01", "2025-11-14")) / (14 * 2500)
    assert lv["v_inr"] == pytest.approx(20.0, rel=1e-12) and lv["v_usd"] == pytest.approx(usd, rel=1e-12)
    assert lv["chk"] == "ok" and lv["chk_e"] == "ok" and lv["v_ecpm"] == pytest.approx(6.0, rel=1e-9)
    assert lv["chk_tam"] == "bad" and lv["chk_typed"] == "typed"


def test_levels_owner_buttons_and_every_post_body(out):
    lv = out["lv"]
    adm = lv["adm"]
    assert adm["set"] and adm["accept"] and adm["prop"] and not adm["auto"]        # no pin in force: no "Back to auto"
    assert adm["fams"] == ["CPI", "ECPM", "ROAS_G"]                                # a family with only a proposal is listed
    assert adm["rollback"] == ["L-00000000a3", "L-00000000a4", "L-00000000a5"]     # every earlier level (not the ones in force)
    assert adm["reject"] == ["L-00000000a2"] and adm["undo"] == ["a-0000000000c1", "a-0000000000c2"]
    t, app = T.isoformat(), A
    bodies = [p["b"] for p in lv["posts"]]
    assert all(p["u"] == "/api/levels/act" for p in lv["posts"])
    assert bodies == [
        {"act": "rollback", "app": app, "fam": "CPI", "from": t, "level": "L-00000000a3"},
        {"act": "reject", "app": app, "fam": "CPI", "level": "L-00000000a2"},
        {"act": "auto", "app": app, "fam": "CPI", "from": t},
        {"act": "accept", "app": app, "fam": "ROAS_G", "from": t, "proposal": {"day": "2026-03-20", "days": ["2026-03-01", t]}},
        {"act": "undo", "ref": "a-0000000000c1"},
        {"act": "set", "app": app, "fam": "CPI", "from": t, "days": ["2026-03-10", t], "note": "naya normal <b>"},
        {"act": "set", "app": app, "fam": "CPI", "from": t, "value": 31.5},
        {"act": "set", "app": app, "fam": "ROAS_G", "from": t, "value": 0.35},        # typed 35 (%) → 0.35
    ]
    assert lv["short_days"] == 0                                                   # 4 days: Save does nothing (7–120)
    f = lv["form"]
    assert f["open"] and f["set"]["a"] == "2026-03-10" and f["set"]["b"] == t
    # the live preview: Σ ₹ cost ÷ Σ installs of 10–28 Mar (₹50,000 ÷ 1,600 a day) = ₹31.25, with the page's own ✓
    assert f["preview"].endswith("Level ₹31.3 = 10 Mar – 28 Mar 2026 (19 din) · ₹9.5 L ÷ 30,400 installs ✓")


def test_levels_pending_until_the_build_has_read_it_and_the_error_toast(out):
    lv = out["lv"]
    assert lv["toasts"].count("✅ Saved — agle update me lagega (1–1½ ghante)") == 8
    assert lv["pending"] == 8 and lv["pending_txt"] and lv["pending_after"] == 0
    assert lv["err_toast"] == ["⏳ Saving…", "❌ Save fail — Kisi aur ne abhi save kiya — dobara try karo (HTTP 409)"]


def test_levels_controls_keep_the_page_in_place(out):
    for w in ("375", "1280"):
        assert out["lv"]["keep"][w] == {"dy": [120], "f": "ECPM"}, w               # the tapped switch back where it was


def test_levels_on_the_chart_and_the_list(out):
    ch = out["lv"]["chart"]
    assert ch["marks"] == 4 and ch["hollow"] == 1                                  # 3 CPI level changes + 1 eCPM; the proposal hollow
    assert ch["labels"] == ["₹21.0 · accepted", "₹20.0 · first", "₹19.5 · set", "$6.00 · first", "new? 33.2%"]
    assert out["lv"]["tip"].endswith("Level: Alarm baseline · 13 Mar se · measured 24 Feb – 9 Mar")
    assert out["lv"]["tag"] == {"row": True, "det": True}                          # 🆕 on the row (pointer lp), the line in details
    c = out["lv"]["cty"]                                                           # a country picked: no app level on its charts
    assert c["svgs"] == 3 and c["marks"] == 0 and c["F"] is None and "Level:" not in (c["tip"] or "")
    assert c["back"] == 4                                                          # All countries: the app's markers again


# ── 🕘 Levels: review fixes (Save only for a level the build takes, one save at a time, the $ view, no history block) ──
def test_levels_save_only_for_a_level_the_build_takes(out):
    s = out["lvfix"]["save"]
    assert s["ok"]                                                                 # data for every day, worth more than 0: on
    assert s["nodata"] == {"disabled": True, "text": True}                         # days the file does not have: off, and says so
    assert s["zero"] == {"disabled": True, "text": True, "shown": False}           # a level worth 0: off, and no ✓ preview of it
    assert s["zero_posts"] == 0                                                    # … a stray tap sends nothing
    assert out["lvfix"]["from_clamp"] == ["2025-10-01", "2025-10-01", T.isoformat()]   # From never before the file's first day
    day = (T - timedelta(days=9)).isoformat()
    assert out["lvfix"]["from_default"] == [day, day, T.isoformat()]               # … the default From too (a young file)
    assert out["lvfix"]["from_default_old"] == (T - timedelta(days=27)).isoformat()   # an old file: the last 28 days, as before


def test_levels_one_save_at_a_time(out):
    d = out["lvfix"]["dbl"]
    assert d == {"posts": 1, "mid": [True, True], "busy": True, "after": [False, False], "idle": False}   # a double tap commits once
    lp = out["lvfix"]["lock_paint"]
    assert lp["n"] >= 5 and lp["off"] == 0 and lp["on"] == lp["n"]                 # a repaint during the flight keeps them disabled
    assert out["lvfix"]["save_dbl"] == 1                                           # the form's Save too


def test_levels_every_owner_button_is_disabled_while_a_save_is_in_flight():
    p = _page()
    m = p[p.index("const CPX=(()=>{"):p.index("function renderCpx(){")]
    tags = re.findall(r'<button type="button" class="cpx-lvb[^`]*?</button>', m)
    assert len(tags) == 8, len(tags)                                               # Save, Cancel, Accept, Use, Reject, Undo, Set, Auto
    assert all("lvDis()" in t or "LVBUSY" in t for t in tags), [t[:70] for t in tags if "lvDis()" not in t and "LVBUSY" not in t]
    assert "if(LVBUSY) return false; lvLock(true);" in m and "finally{ lvLock(false); }" in m


def test_levels_typed_cpi_in_the_dollar_view_goes_out_in_rupees(out):
    u, k = out["lvfix"]["usd"], out["lvfix"]["usd"]["k"]
    assert k == pytest.approx(0.0132)                                              # Σ$ ÷ Σ₹ of the 14 days ending the data day
    assert "Typed value · $ per install" in u["text"] and "(1 $ = ₹75.76, 15 Mar – 28 Mar 2026 ka rate)" in u["text"]
    assert "$ view: aapki $ value save par ₹ me badal di jaati hai" in u["text"] and not u["save_off"]
    assert u["body"] == [{"act": "set", "app": A, "fam": "CPI", "from": T.isoformat(), "value": pytest.approx(0.38 / k, abs=1e-6)}]
    assert u["body"][0]["value"] == pytest.approx(28.787879, abs=1e-6)             # not 0.38 as ₹, not the flat-rate 31.67
    n = out["lvfix"]["usd_norate"]                                                 # no spend in those days: no rate, no guess
    assert n["text"] and n["save_off"] and n["posts"] == 0 and n["toast"] == ["❌ $ se ₹ ka rate nahi mila — ₹ view me value daalo"]
    assert out["lvfix"]["usd_ecpm"] == {"unit": True, "note": False}               # eCPM is $ per 1000 in both views
    assert out["lvfix"]["inr"] == {"unit": True, "note": False, "save_off": False}   # the ₹ view: ₹ per install, as before


def test_levels_owner_actions_and_undo_stay_without_a_history_block(out):
    n = out["lvfix"]["nolv"]                                                       # the build shipped the actions but no history
    assert n["note"] and n["actions"] and n["undo"] == ["a-0000000000c1", "a-0000000000c2"] and n["switches"] == 0 and not n["set"]
    assert out["lvfix"]["nolv_ro"] == {"actions": True, "undo": 0}                 # a non-admin sees them, with no button
    p = out["lvfix"]["nolv_pending"]                                               # no actions either: the saved ones are pending
    assert p["pending"] == 1 and p["undo"] == ["a-0000000000d1"] and p["pend"] == 1
    assert p["undo_post"] == [{"act": "undo", "ref": "a-0000000000d1"}]


def test_dates_carry_their_year_when_not_in_the_reference_year(out):
    y = out["yr"]                                                                       # synthetic build: reference year 2026, history from 1 Oct 2025
    assert y["all"] == "1 Oct 2025 – 30 Mar 2026"                                       # All time crosses the year: both ends carry it
    assert y["cus"] == "20 Dec 2025 – 6 Jan 2026"                                       # a Custom range over New Year
    assert y["mon"] == "1 Dec – 31 Dec 2025"                                            # a past-year month: one year at the end
    assert y["one"] == "3 Feb 2026"                                                     # a single day: with its year (as before)
    assert y["d14"] == "15 Mar – 28 Mar 2026"                                           # the default stays as short as it was
    assert y["rg"] == ["1 Mar – 31 Mar 2025", "1 Mar – 10 Mar", "23 Dec 2025 – 5 Jan 2026",
                       "4 Mar", "4 Mar 2025", "1 Mar – 10 Mar 2026"]
    assert y["fd"] == ["4 Mar", "4 Mar 2025"]                                          # a past-year single date gets its year
    assert out["lv"]["ticks"][0].endswith("’25") and "Jan ’26" in out["lv"]["ticks"]    # chart month ticks: the first one and every January carry the year
    assert out["lv"]["ticks_cur"] == ["May", "Jun", "Jul", "Aug", "Sep"]                # a chart inside the reference year: no year on any tick
    at = out["lv"]["ticks_cur_at"]   # (D23 design guard) the tick on the right edge is drawn leftwards from its line: never past the chart
    assert at["w"] > 0 and [x["t"] for x in at["ticks"] if x["end"]] == ["Sep"] and all(x["x"] <= at["w"] for x in at["ticks"]), at
    assert all(x["x"] + 3 * 6.6 <= at["w"] for x in at["ticks"] if not x["end"]), at   # (each other tick fits on its right: ~6.6 a letter)
    assert out["lv"]["ticks_jan"] == ["Jan", "Feb", "Mar", "Apr"]                      # from 1 Jan of the reference year: January stays short


# ── 🤖 the level agent (AGENT SPEC §6.3–§6.6 ship fields → §7 page; synthetic `ag` / `agent` from cpx_fixture.agent()) ──
S1, S2, S3, P1, P2, W1, O1, H1, R1, C1 = ("D-00000000" + k for k in ("s1", "s2", "s3", "p1", "p2", "w1", "o1", "h1", "r1", "c1"))
ROWS_NEWEST_FIRST = [P1, W1, O1, S1, S2, P2, H1, R1, C1, S3]


def test_agent_without_its_fields_the_page_is_as_before(out):
    # every render of the plain fixture (list, all tabs, Levels read-only + admin): none of the agent's words, classes, controls
    assert out["noag"]["words"] == []
    assert not any(c.startswith("cpx-ag") for c in out["noag"]["classes"])
    o = out["ag"]["older"]                                   # an older build: the pointer's scoreboard only, no ag in any file
    assert o["tag"] == ["cpx-lvt", "🆕 New level ready"]     # the 🆕 tag stays
    assert o["lines"][1] == "🆕 D0 ROAS: new level ready 30.0% (12 hafte steady) · gap vs old level ≈₹1.2 L since 20 Mar — History → Levels"
    assert o["board"] and not o["list"] and o["accept"] == "✅ Accept" and not o["wrap"]
    assert o["reject"] == ["L-00000000o1"] and o["how"] == ["Accepted after 56 days old ₹18.0 · alarm 15 Nov 2025"]


def test_agent_row_tag_per_status(out):
    # T-P1: one text per status word (a blocked settle reads as a keep, an on-hold one as a wait); +N; unknown → none
    t = out["ag"]["tags"]
    assert (t["kept"], t["blocked"]) == ("🤖 Kept · S1", "🤖 Kept · S1")
    assert (t["waiting"], t["hold"]) == ("🤖 Waiting · S1 · next check 21 Mar", "🤖 Waiting · S1 · next check 21 Mar")
    assert t["trial"] == "🤖 Accept — trial · S1" and t["accepted"] == "🤖 Accepted 21 Mar"
    assert t["reverted"] == "↩ Reverted by agent 21 Mar" and t["overridden"] == "Overridden by you 21 Mar" and t["held"] == "Held by your action"
    assert t["passed"] == t["closed"] == t["bogus"] == t["constructor"] == ""
    assert t["more"] == "🤖 Kept · S1 (+2)" and t["more_txt"] == "🤖 Kept · S1" and t["no_day"] == "🤖 Waiting · S1"
    assert t["past"] == "🤖 Accepted 30 Dec 2025"             # the year rule: a date outside the reference year carries it
    assert t["none"] == ["", "", "", ""] and t["title"] == "Ads to pay back an install"
    # the list itself: the agent's answer in the 🆕 tag's place; an app without one keeps 🆕 (Gamma) or shows nothing (Epsilon)
    li = out["ag"]["list"]
    assert li["a"] == {"cls": "cpx-lvt cpx-agt", "text": "🤖 Accepted 21 Mar (+4)"}
    assert li["b"] == {"cls": "cpx-lvt cpx-agt", "text": "🤖 Accept — trial · CPI market move"}
    assert li["d"] == {"cls": "cpx-lvt cpx-agt", "text": "🤖 Waiting · still moving · next check 3 Apr (+1)"}
    assert li["c"] == {"cls": "cpx-lvt", "text": "🆕 New level ready"} and li["e"] is None


def test_agent_verdict_lines_in_the_details(out):
    # T-P2: one short line per standing decision (and an accept / override of the last 28 days): status, the row's short
    # cause, the next check only while the agent asks it again (the overridden and the held rows carry a stale one: not
    # shown); the full cause is in the details. A proposal with lp[i].ag → the agent's line (+ the money level's gap); a CPI
    # decision ends with its extra paid, "not a loss"; the reverted (25 Feb), the closed and the passed ones stay in History
    L = out["ag"]["lines"]
    assert L["a"][0].startswith("💸 ≈₹2.4 L zyada kharch hua")                       # the money line as before
    assert L["a"][1:] == [
        "🤖 D0 ROAS: Kept — spend ×2.6 (your lever). Next check: 3 Apr · gap vs old level ≈₹1.2 L since 20 Mar — History → Levels",
        "🤖 Install-day ROAS D7 (AdMob): Waiting — narrow: countries 61%. Next check: 3 Apr · gap vs old level ≈₹40.0k since 13 Mar — History → Levels",
        "🤖 Install-day ROAS D0 (AdMob): Overridden by you 25 Mar — campaign mix 62% — History → Levels",
        "🤖 CPI: Engine settle blocked — spend ×3.5 (your lever). Next check: 3 Apr · extra paid vs old level ≈₹90.0k since 24 Mar (not a loss) — History → Levels",
        "🤖 Ads to pay back an install: Engine settle on hold — app only. Next check: 3 Apr — History → Levels",
        "🤖 eCPM: Accepted 21 Mar — eCPM market move — History → Levels",
        "🤖 Spend: Held by your action — budget (your lever) — History → Levels"]
    assert out["ag"]["lines"]["cls"] == ["cpx-vm"] + ["cpx-vm cpx-agv"] * 7
    assert [x[0] for x in L["links"]] == [P1, W1, O1, S1, S2, P2, H1] and dict(L["links"])[S2] == "GAP"
    assert L["b"] == ["🤖 CPI: Accept — trial (not applied yet) — CPI market move. Next check: 3 Apr · extra paid vs old level ≈₹30.0k since 25 Mar (not a loss) — History → Levels"]
    # a proposal without the agent's answer keeps today's 🆕 line — a CPI one's gap says extra paid, not a loss (R-m2)
    assert L["c"] == ["🆕 CPI: new level ready ₹20.0 (120+ din se khula) · extra paid vs old level ≈₹60.0k since 24 Mar (not a loss) — History → Levels"]
    assert L["d"] == ["🤖 eCPM: Waiting — still moving. Next check: 3 Apr — History → Levels"]
    # the line's link: History · Levels with that decision open and its family's levels
    assert out["ag"]["link"] == {"tab": "hi", "agd": S2, "lvf": "GAP", "open": True}
    # opened before its file arrived: an empty slot, then the late file fills it (with the tab body), no full repaint
    assert out["ag"]["arrive"] == {"before": False, "lines": 7, "tb": True, "slot": True}


def test_agent_cpi_extra_paid_is_not_a_loss_and_the_money_is_unchanged(out):
    # T-P9 (R-m1): a CPI decision's extra paid shows on its own line only; the list's money = the D0 ROAS one, as without the agent
    m = out["ag"]["money"]
    assert m["ag"] == m["noag"] == "≈₹1.8 L"                                      # 14 × (₹50,000 − ₹15,000 ÷ 0.40)
    assert dict(m["rows"])[A] == pytest.approx(14 * 12500) and all(v is None for k, v in m["rows"] if k != A)
    assert m["card"]["line"].endswith("≈₹1.8 L lost") and m["det"] == "💸 ≈₹2.4 L zyada kharch hua"
    assert sum("not a loss" in x for x in out["ag"]["lines"]["a"]) == 1               # the blocked CPI settle's line only
    assert out["ag"]["usd"]["line"].endswith("extra paid vs old level ≈$1,080 since 24 Mar (not a loss) — History → Levels")


def test_agent_decisions_list_one_line_per_decision_newest_first(out):
    # T-P3: under the Levels table, one line per decision — date · Family · status word · short — newest first, full history
    h = out["ag"]["hist"]
    assert h["ids"] == ROWS_NEWEST_FIRST and out["ag"]["shuffled"] == ROWS_NEWEST_FIRST   # the page orders them itself
    assert h["lines"] == ["27 Mar · D0 ROAS · Kept · spend ×2.6 (your lever)",
                          "26 Mar · Install-day ROAS D7 (AdMob) · Waiting · narrow: countries 61%",
                          "25 Mar · Install-day ROAS D0 (AdMob) · Overridden · campaign mix 62%",
                          "24 Mar · CPI · Blocked · spend ×3.5 (your lever)",
                          "23 Mar · Ads to pay back an install · On hold · app only",
                          "21 Mar · eCPM · Accepted · eCPM market move",
                          "6 Mar · Spend · Held · budget (your lever)",
                          "25 Feb · eCPM · Reverted · eCPM market move",
                          "21 Feb · Install-day ROAS D1 (AdMob) · Closed · spend ×0.6 (your lever)",
                          "10 Jan · CPI · Passed · CPI market move"]
    assert out["ag"]["hist_b"] == ["27 Mar · CPI · Accept — trial · CPI market move"]
    words = {ln.split(" · ")[2] for ln in h["lines"] + out["ag"]["hist_b"]}
    assert words == {"Accepted", "Passed", "Kept", "Blocked", "Waiting", "On hold", "Accept — trial", "Reverted", "Overridden", "Held", "Closed"}
    a, lv, m, d = h["order"]                                                         # scoreboard → Levels → its table → Agent decisions
    assert 0 <= a < lv < m < d and h["hinglish"] == 1 and h["closed"] and h["expanded"] == 0
    e = out["ag"]["early"]                                                           # also in the two early-return paths
    assert e["d"] == {"note": True, "board": True, "list": ["27 Mar · eCPM · Waiting · still moving"]}
    assert e["z"] == {"note": True, "board": True, "list": 1}


def test_agent_decision_details_on_tap(out):
    d = out["ag"]["det"]
    s1 = d[S1]                                                                       # the blocked CPI settle
    assert s1[0] == "CPI · the engine's own new level (56 days steady) · change since 10 Mar · asked 1× (24 Mar)"
    assert s1[1] == "Cause: seen with spend ×3.5 since the old level (your lever)" and s1[2] == "Next check: 3 Apr"
    assert s1[3] == "Asks | 24 Mar · 1× Keep · spend ×3.5 (your lever)"
    assert s1[4] == ("Numbers: Old → new ₹20.0 → ₹31.3 (+56%) · 4.5 bands · spend ×3.5 · last 14 d vs 14 before +1% · steady ±3% · "
                     "other apps 3, median +2% · spend in new / gone campaigns 12%")
    assert s1[5:] == ["Verdict: Pending",
                      "Extra paid vs old level ≈₹90.0k since 24 Mar — extra paid, not a loss (the D0 ROAS alarm carries the money)"]
    p1 = d[P1]                                                                       # the first ask's numbers when they differ (k0)
    assert p1[3] == "Asks | 27 Mar · 1× Keep · spend ×2.6 (your lever) | 20 Mar · 1× Wait · not steady"
    assert p1[4].endswith("cost part 140%, value part −40% of the move")
    assert p1[5] == "First ask (20 Mar): Old → new 40.0% → 31.0% (−23%) · 2.9 bands · spend ×1.9 · last 14 d vs 14 before −6% · steady ±13%"
    assert not any(x.startswith("First ask") for x in d[S1] + d[W1])               # k0 = k: no second line
    assert d[W1][4].endswith("persistence: the change started less than 84 days ago")
    p2 = d[P2]                                                                       # an applied accept: the days, the checks, the close
    assert "Applied 21 Mar · new level = 10 Mar – 21 Mar" in p2
    assert "Checks after 21 Mar (old $6.00, new $5.00): 28 d — · 56 d — · 84 d —" in p2 and p2[-1] == "Closed 21 Mar · new level accepted by agent"
    r1 = d[R1]                                                                       # reverted by the safety net (r3): wrong
    assert "Checks after 20 Feb (old $6.00, new $5.20): 28 d $5.90 · 56 d — · 84 d —" in r1 and "Verdict: Wrong" in r1
    assert ("↩ Reverted by agent 25 Feb — the alarm, kept open without this level, closed as recovered "
            "(old $6.00, last 28 days $5.90)") in r1                                 # the revert's numbers in the view's unit
    c1 = d[C1]                                                                       # the build's two verdicts differ: both shown
    assert "Verdict: Pending · alarm check: Came back" in c1
    assert c1[-1] == "Closed 28 Feb · recovered"                                     # the alarm's own close day, not the build's (27 Mar)
    assert "Overridden by you 25 Mar, 15:00 IST · Accept new level — your action wins over the agent (Undo brings its decision back)" in d[O1]
    assert "Held: your own action holds Spend — the agent does not decide it (🔄 Back to auto gives it back)" in d[H1]
    assert out["ag"]["held_reject"] == "your own action holds Spend — the agent does not decide it (↩ Undo of your reject gives it back)"
    assert d[H1][3] == "Numbers: Old → new $600/day → $330/day (−45%) · 5.0 bands"             # (no next check: one line less)
    assert d[S2][4] == "Numbers: Old → new 4.20 → 5.50 (+31%) · 3.0 bands · ads per user −2% · CPI part 15%, eCPM part 85% of the move"
    assert d[S3][-1] == "Closed 10 Jan · new level accepted"                         # its settle day (the first build saw it 20 Jan)
    assert d[O1][-1] == "Closed 25 Mar · level set by owner"                         # an older build's end (no day): its t
    # a next check only on a question the agent asks again: closed / overridden / held / passed / accepted / reverted carry
    # none, even with a stale next in the file
    assert sorted(k for k, v in d.items() if any(z.startswith("Next check") for z in v)) == sorted([P1, W1, S1, S2])
    assert "Accept — trial: recorded, not applied yet — your ✅ Accept still works" in out["ag"]["det_b"]
    # the $ view: a CPI level at the 14 days' rate ending the ask day (Σ$ ÷ Σ₹ = 0.012 here), the % move as judged in ₹
    u = out["ag"]["usd"]
    assert u["s1"].startswith("Numbers: Old → new $0.24 → $0.38 (+56%)") and u["p2"].startswith("Numbers: Old → new $6.00 → $5.00 (−17%)")


def test_agent_decision_tap_opens_closes_and_keeps_the_page_in_place(out):
    t = out["ag"]["tap"]
    assert t[0] == {"agd": S1, "open": True, "exp": True} and t[1] == {"agd": None, "open": False} and t[2] == {"agd": None}
    assert out["ag"]["reopen"] is None                                               # another app's details: nothing open
    for w in ("375", "1280"):                                                        # keep(): the tapped line back where it was
        assert out["ag"]["keep"][w] == {"dy": [120], "agd": S1, "held": "900px"}, w
    # the anchor is the tapped control itself: the agent line's link / the tab button (links above the tabs point to the same tab)
    assert out["ag"]["keep_sel"] == ['[data-cpx-ago="%s"]' % S1, '.cpx-tab[data-cpx-tab="ch"]', '[data-cpx-tab="dw"]']


def test_agent_scoreboard_trial_live_again_and_the_backtest(out):
    # T-P4: the counts, the accepts' trial (live / trial / trial again), the backtest line only with every number, one Hinglish line
    b = out["ag"]["board"]
    head = ("🤖 Agent since 20 Jan: 2 accepted (0 right, 1 wrong, 1 pending) · 2 kept · 2 waiting · 1 reverted · 1 accept — trial · "
            "1 overridden by you · 1 held by you · Engine settles: 3 checked · 1 passed · 1 blocked · 1 on hold")
    hi = ("Agent khud decide karta hai: kaaran market ka ho aur number steady ho tabhi naya level; kaaran aapka apna lever ho "
          "(spend, campaigns, budget, ads per user) to alarm khula rehta hai — engine ka CPI / GAP accept, aur jis alarm ka agent "
          "jawab de chuka ho uska bhi, isi se check hota hai.")
    chk = " · 40 decisions re-checked (0 differ) · 6 re-asks on later data (0 accept flips)"
    assert b["live"] == head + " Accepts: live since 17 Feb " + hi
    assert b["trial"] == head + " Accepts: trial, day 18 of 28 (not applied yet)" + chk + " " + hi
    assert b["again"] == head + " Accepts: trial again since 14 Mar (an accept changed on later data), day 14 of 28 (not applied yet)" + chk + " " + hi
    assert "Accepts: trial again since 20 Mar (a past decision did not repeat), day 8 of 28" in b["parity"]
    assert "Accepts: trial again since 20 Dec 2025 (the rule changed), day 3 of 28" in b["rule"]
    assert b["bt"] == head + (" Accepts: live since 17 Feb Backtest on your history (1.8 y): 12 proposals → 2 accept (1 right, 0 wrong); "
                              "with the engine's steadiness test 0 · CPI / GAP settles 5 → 1 passed, 3 blocked, 1 on hold "
                              "(2 of them held the new level). Synthetic backtest note. ") + hi
    # v 2: its settles are every engine settle the agent asks (CPI / GAP, and the settle of an alarm it answered)
    assert b["bt_v2"] == b["bt"].replace("CPI / GAP settles 5 →", "Engine settles 5 checked →") != b["bt"]
    assert "1 on hold. Synthetic backtest note." in b["bt_nolh"]
    assert b["bt_bad"] == [False] * 7                                       # years 0 / v 3 / v "2" / a number missing / 80 y / −1 / junk
    assert b["off"] == b["v2"] == b["none"] == ""                                     # mode off · another version · no block
    assert b["junk"].startswith("🤖 Agent since —: 0 accepted (0 right, 0 wrong, 0 pending)") and "Accepts: trial (not applied yet)" in b["junk"]
    assert b["html"].startswith('<div class="cpx-agb" id="cpx-agb"><p class="cpx-agb1">🤖 Agent since')
    assert "3 accepts, 3 right" not in json.dumps(out["ag"], ensure_ascii=False)      # (D-f: numbers only from the private file)


def test_agent_level_rows_blocked_on_hold_reverted_and_passed(out):
    # T-P5: the How texts and status words; the never-applied rows stay off the chart; a reverted row is grey
    lv = out["ag"]["lv"]
    cpi = {r["id"]: r for r in lv["CPI"]}
    b1 = cpi["L-00000000b1"]["cells"]
    assert b1[4] == "Engine settle blocked by agent: seen with spend ×3.5 since the old level (your lever) old ₹20.0 · alarm 13 Mar"
    assert b1[5] == "Blocked" and b1[6] == "✓" and cpi["L-00000000b1"]["wrap"]        # its own 14 data days add up (✓); the How wraps
    assert cpi["L-00000000b2"]["cells"][4] == "Accepted after 56 days · 🤖 passed old ₹20.0 · alarm 15 Nov 2025"
    assert cpi["L-00000000b0"]["cells"][4:6] == ["Alarm baseline Sudden step · open", "In force"] and not cpi["L-00000000b0"]["wrap"]
    ec = {r["id"]: r for r in lv["ECPM"]}
    assert ec["L-00000000e2"]["cells"][4:7] == ["Accepted by agent · eCPM market move old $6.00 · alarm 12 Nov 2025", "In force", "✓"]
    assert ec["L-00000000e1"]["cells"][4:6] == ["Reverted by agent 25 Feb old $6.00 · alarm 15 Oct 2025", "Reverted"] and ec["L-00000000e1"]["rest"]
    g1 = lv["GAP"][0]["cells"]
    assert g1[4] == ("Engine settle on hold (agent): eCPM part 85% of the move: eCPM moved on this app only — the cause is not in the data "
                     "(ad sources / mediation / units) · next check 3 Apr old 4.20 · alarm 28 Dec 2025") and g1[5] == "On hold"
    ch = out["ag"]["chart"]
    assert ch["labels"] == ["₹21.0 · accepted", "₹20.0 · first", "$5.00 · agent", "$6.00 · first", "new? 30.0%"]   # no blocked ₹31.3 / reverted $5.20
    assert ch["tip1"].endswith("Level: Alarm baseline · 13 Mar se · measured 24 Feb – 9 Mar")   # not the blocked settle
    assert ch["tip2"].endswith("Level: Accepted by agent · 21 Mar se · measured 10 Mar – 21 Mar")
    p = out["ag"]["props"]                                                           # the proposal line carries the agent's answer
    assert p["g"] == ["🆕 New level ready: 30.0% (12 hafte steady) · 10 Mar – 28 Mar 2026 (19 din) · ₹2.9 L D0 value ÷ ₹9.5 L cost · old 40.0% · "
                      "gap vs old level ≈₹1.2 L since 20 Mar · 🤖 Kept · spend ×2.6 (your lever) ✅ Accept anyway"]
    assert p["c7"][0].endswith("· 🤖 Waiting · narrow: countries 61% · next check 3 Apr ✅ Accept anyway")
    assert p["b"] == ["🆕 New level ready: ₹13.0 (120+ din se khula) · 15 Mar – 27 Mar 2026 · old ₹10.0 · extra paid vs old level ≈₹30.0k since 25 Mar "
                      "(not a loss) · 🤖 Accept — trial · CPI market move (not applied yet) ✅ Accept"]
    assert p["c"] == ["🆕 New level ready: ₹20.0 (120+ din se khula) · 25 Feb – 24 Mar 2026 · old ₹16.0 · extra paid vs old level ≈₹60.0k since 24 Mar (not a loss) ✅ Accept"]
    # a decision the agent no longer asks shows no next check: an overridden proposal names its override's IST day (not the
    # stale next, 27 Mar); the on-hold GAP settle row of a family the owner now holds drops its "next check"
    assert p["o1"] == ["🆕 New level ready: 40.0% (12 hafte steady) · 21 Feb – 20 Mar 2026 · old 50.0% · Overridden by you 25 Mar ✅ Accept anyway"]
    assert out["ag"]["lv_held"] == ("Engine settle on hold (agent): eCPM part 85% of the move: eCPM moved on this app only — the cause is not "
                                    "in the data (ad sources / mediation / units) old 4.20 · alarm 28 Dec 2025")


def test_agent_owner_buttons_reject_on_an_agent_accept_and_use_this_level_on_a_blocked_row(out):
    # T-P6: ✖ Reject on an accepted_agent level (the same POST as today), never on a blocked / on-hold / reverted row;
    # ↩ Use this level on every row not in force (blocked / on hold / reverted included); read-only: no button at all
    btn = {f: {r["id"]: r["btn"] for r in out["ag"]["lv"][f]} for f in ("CPI", "ECPM", "GAP")}
    assert btn["CPI"] == {"L-00000000b1": ["rollback"], "L-00000000b0": [], "L-00000000b2": ["reject"], "L-00000000b3": ["rollback"]}
    assert btn["ECPM"] == {"L-00000000e2": ["reject"], "L-00000000e1": ["rollback"], "L-00000000e0": ["rollback"]}
    assert btn["GAP"] == {"L-00000000g1": ["rollback"], "L-00000000g0": []}
    assert out["ag"]["lv_ro"] == {"CPI": [0, 0, 0, 0], "ECPM": [0, 0, 0], "GAP": [0, 0]}
    t = T.isoformat()
    assert out["ag"]["posts"] == [                                                   # the stray rejects (reverted / blocked) sent nothing
        {"act": "reject", "app": A, "fam": "ECPM", "level": "L-00000000e2"},
        {"act": "rollback", "app": A, "fam": "CPI", "from": t, "level": "L-00000000b1"},
        {"act": "rollback", "app": A, "fam": "GAP", "from": t, "level": "L-00000000g1"},
        {"act": "accept", "app": A, "fam": "ROAS_G", "from": t, "proposal": {"day": "2026-03-20", "days": ["2026-03-10", t]}}]
    c = out["ag"]["conf"]
    assert c[0] == "eCPM: 21 Mar ka agent wala accept reject karein? Alarm apne shuru se khula rahega."
    assert c[-1] == "Agent: Kept · spend ×2.6 (your lever). D0 ROAS: naya level 30.0% 28 Mar 2026 se accept karein?"


def test_agent_hostile_text_is_escaped(out):
    # T-P7: cause / short / ask-run short / id / backtest note: never raw HTML, always the escaped text
    h = out["ag"]["hostile"]
    assert h["raw"] == [] and h["esc"] == [True] * 5 and h["open"]
    assert h["tap"] == 'D-"><img src=x onerror=alert(6)>'                             # the tap still finds its row
    assert not out["ag"]["list_raw"]


def test_agent_dev_view_renders_nothing_and_classes_are_cpx_ag(out):
    # T-P8: the developer copy: no screen, no scoreboard / tag / rows / lines; new classes are cpx-ag* only
    assert out["ag"]["dev"] == {"html": "", "board": "", "tag": "", "rows": 0, "list": "", "lines": "", "ptr": None}
    cls = set(out["ag"]["classes"])
    assert all(c.startswith("cpx-") or c in ("aicon", "mvm") for c in cls), cls
    css = _page()[_page().index("<style>"):_page().index("</style>")]
    for c in cls - set(out["noag"]["classes"]):                                      # new to the agent renders: cpx-ag*, or an existing CPX class
        assert c.startswith("cpx-ag") or ("." + c) in css, c
    assert {"cpx-agt", "cpx-agb", "cpx-agl", "cpx-agr", "cpx-agx", "cpx-agw", "cpx-agv"} <= cls
    assert all(("." + c) in css for c in cls if c.startswith("cpx-ag"))
    assert out["ag"]["bad_words"] == [] and out["ag"]["causal"] == []               # no undefined / NaN; no causal claim (D-e)


def test_agent_wiring_literals():
    src = _page()
    m = src[src.index("const CPX=(()=>{"):src.index("function renderCpx(){")]
    a = m[m.index("// ---- 🤖 the level agent"):m.index("function levelsHtml(")]
    assert "keep(`[data-cpx-agd=\"${sq(id)}\"]`" in m                                # the new control keeps the page in place
    assert m.count("Agent khud decide karta hai") == 1                               # one Hinglish line
    assert "Agla check" not in m and "Next check:" in a                              # English labels (the one Hinglish line aside)
    assert not re.search(r"\b(follows|because|caused|due to|driven)\b", a, re.I)     # D-e: the page's own words claim no cause
    assert "LVNOREJ.has(x.st)" in m and "x.src==='accepted_agent'" in m             # Reject on an agent accept, never on a blocked one
    assert "AGD=null;" in m and "'AGD' in o" in m


# ── ⚖️ Breakeven (owner, 14 Nov 2026): per app × country breakeven for every install day of the screen's period — the build's file
# (spec_be_tab §5 + the agreed additions) printed as it is; tests/cpx_fixture.js be() has the closed forms used here ──
BE_A = "be_c0000000000a.json.gz"
BE_DAYS = [d.isoformat() for d in days("2026-03-15", "2026-03-29") if d != date(2026, 3, 20)][::-1]   # newest first, 20 Mar not judged
BE_AGE = {d: (date(2026, 3, 29) - date.fromisoformat(d)).days for d in BE_DAYS}                   # days to the ROI file's newest day


def _pct(v):                      # the page's fR: one decimal
    return "%.1f%%" % (v * 100)


def test_breakeven_tab_is_after_countries_and_loads_lazily(out):
    b = out["be"]
    # an older build (no DATA.be): the tab is there, says so, fetches nothing
    assert [t[0] for t in b["old"]["tabs"]] == ["ch", "dw", "cc", "be", "cp", "ek", "lm", "hi"]
    assert ["be", True, "⚖️ Breakeven"] in b["old"]["tabs"]
    assert b["old"]["text"] == "🔌 Is build me Breakeven data nahi bana — agle robot run me aayega." and b["old"]["loads"] == []
    z = b["lazy"]
    assert z["ch"] == []                                                                # the Chart tab never fetches it
    assert z["tab"] == "be" and z["wait"] == "⏳ Loading…" and z["on_tap"] == [BE_A]     # the tab's own ⏳ while it loads
    assert z["urls"] == [BE_A + "?v=b00000a"]                                           # + the pointer's version
    assert z["loaded"] == [BE_A] and z["table"] and z["again"] == 1                     # back to the tab: no second fetch
    assert b["arrive"] == {"wait": "⏳ Loading…", "slot": True}                         # a late file fills the tab's slot


def test_breakeven_table_rows_cells_and_every_dash_says_why(out):
    t = out["be"]["table"]
    # the answer first (Breakeven, Ab tak: in view on a phone beside the sticky date), then the curve, then the inputs
    assert [h[0] for h in t["head"]] == ["Date", "Breakeven", "So far", "ROAS 30 days", "ROAS 90 days", "ROAS 180 days", "Spend", "Installs"]   # no "Covered": read as "spend recovered" (owner)
    assert t["head"][3][1] == "30 din tak kamai ÷ spend (100% = breakeven) — din guzar chuke to asli, warna andaza"
    rows = {r["d"]: r for r in t["rows"]}
    assert [r["d"] for r in t["rows"]] == BE_DAYS and t["open"] == 0 and not t["ch"]
    for d, r in rows.items():
        c = r["cells"]
        assert c[6] == "₹50.0k" and c[7] == "1,600" and len(c) == 8 and r["exp"] == "false"           # ₹ as billed: the day's $ × its own ₹/$ = ₹50,000
        assert ("⏳" in c[0]) == (BE_AGE[d] < 4)                                       # provisional: under 4 days old (26–29 Mar)
        assert c[0].startswith("%d Mar" % int(d[8:]))
        if d not in ("2026-03-15", "2026-03-24"):
            assert c[2] == "Not yet · ROAS %s by day %d" % (_pct(0.10 + 0.02 * BE_AGE[d]), BE_AGE[d])
        if d not in ("2026-03-15", "2026-03-16", "2026-03-17", "2026-03-26", "2026-03-27", "2026-03-28"):
            assert c[1] == "day 95 80%: day 50–170" and c[3:6] == ["40.0%", "96.0%", "✓ 180.0%"]   # ROAS off the curve: ✓ at 100 %+
            assert r["badges"] == ["cpx-good"]                                          # (under 100 %: plain, never red)
            assert "andaze se 30 din tak ROAS 40.0% — 100% se kam: abhi breakeven nahi" in r["titles"]
            assert "andaze se 180 din tak ROAS 180.0% — 100% ya zyada: breakeven" in r["titles"]
    assert "abhi final nahi — 4 din se kam purana (GA4 country / first-session data aur Google Ads installs abhi badal sakte hain)" in rows["2026-03-29"]["titles"]
    assert rows["2026-03-25"]["wat"] == 0 and "⏳" not in rows["2026-03-25"]["cells"][0]  # 4 days old: final
    assert rows["2026-03-16"]["cells"][1] == "day 95"                                  # no band: the day alone, never a made-up range
    r = rows["2026-03-17"]                                                              # at its floor: "≥" what it has made already
    assert r["cells"][3:6] == ["≥ 34.0%", "96.0%", "✓ 180.0%"]
    assert "ab tak (abhi final nahi): 30 din tak ROAS kam se kam 34.0% — 100% se kam: abhi breakeven nahi (itna to ho chuka hai — model isse kam keh raha tha)" in r["titles"]
    # 15 Mar broke even on day 12 (its curve past 100 % at all three)
    r = rows["2026-03-15"]
    assert r["cells"][1:6] == ["day 12 real", "✅ Broke even: day 12", "✓ 235.0%", "✓ 260.0%", "✓ 280.0%"] and r["badges"] == ["cpx-good"] * 3   # its real day
    # 24 Mar: no ROAS so far — "—" and why
    r = rows["2026-03-24"]
    assert r["cells"][2] == "Not yet · ROAS — by day 5" and "abhi tak ka ROAS nahi aaya" in r["titles"]
    # 26 Mar: only IN covered (60 %: half or more, not amber), its range open to the curve's end
    r = rows["2026-03-26"]
    assert r["cells"][1] == "day 160 80%: day 90–180+" and r["cells"][3:6] == ["25.0%", "60.0%", "✓ 110.0%"] and r["wat"] == 1   # (the ⏳ only)
    assert "10 me se 8 baar breakeven is range me (180+ = 180 din ke andaze ke aage)" in r["titles"]   # its band's reach, not the curve's 270
    # 27 Mar: a curve to 60 days — ROAS 90 / 180 beyond it, no median crossing
    r = rows["2026-03-27"]
    assert r["cells"][1] == "beyond data (> 60 days)" and r["cells"][3:6] == ["45.0%", "—", "—"] and r["badges"] == []
    assert r["titles"].count("data itne din aage nahi dekha — ROAS ka andaza sirf 60 din tak bana") == 2
    assert "ROAS ka andaza 60 din tak hi bana (purane din utne hi) — usme 100% tak nahi pahuncha" in r["titles"]
    # 28 Mar: nothing covered ("app" absent) — every answer "—" with its why, never a throw
    r = rows["2026-03-28"]
    assert r["cells"][1] == "—" and r["cells"][3:6] == ["—", "—", "—"] and r["badges"] == [] and r["wat"] == 1   # (the ⏳ only)
    # the $ view: the file's own $ at each day's rate
    assert out["be"]["table_usd"] == [[d, "$%d" % round(50000 * fxd(date.fromisoformat(d)))] for d in BE_DAYS]
    # how sure + the note under the table
    assert t["sure"] == "Is app ka andaza kitna pakka: 30 din 58% · 90 din 66% · 180 din 71% sahi · kaun din pehle BE karega: 64% sahi"
    assert t["fn"][0] == "Purane 120 install din pe parkha (back-test): BE wale aur na-BE wale din me se sahi din kitni baar pehchana · 50% = tukka, 100% = hamesha sahi · andaza 30 Mar ke data se, calibration 28 Mar."
    n = t["fn"][-1]
    for w in ("ROAS 30 / 90 / 180 din = utne din tak kamai ÷ spend — jo din guzar chuke (final) unka asli, aage ka andaza (✓ = 100% ya zyada = breakeven; ≥ = itna to ho chuka) · Breakeven: real = BE ho chuka (final), not final = BE ho gaya par number badal sakta hai, not by day N = utne din tak wapas nahi aaya, warna isi curve se", "benchmark wali countries ke ROAS curves unke spend share se jod ke",
              "countries ke BE din ka average nahi", "saare Google Ads spend wale install din, naya upar (30-30 karke; bina spend wale din yahan nahi)", "spend $5 se kam / 30 se kam naye users wale din: sirf asli numbers, andaza nahi", "⏳ = abhi final nahi (4 din se kam purana)"):
        assert w in n, w


def test_breakeven_day_opened_countries_data_kam_and_the_card(out):
    b = out["be"]
    d = b["d25"]                                                                        # $ view, 25 Mar (age 4)
    assert d["row"]["on"] and d["row"]["exp"] == "true" and d["n"] == 1 and not d["pv"]
    assert d["cty_h4"] == "Countries with a benchmark (2)"
    assert d["cty"]["head"] == ["Country", "Spend share", "CPI", "eCPM", "ROAS so far", "Breakeven"]   # (eCPM back, with its benchmark: 15 Nov "haan dono karo"; ROAS so far: 20 Nov)
    assert d["cty"]["rows"] == [["[IN] Name IN", "60%", "$0.31 · B $0.28 +11%", "$4.00 · B $3.50 +14%", "—", "day 75 · B day 60 +25% 80%: day 40–160"],
                                ["[US] Name US", "25%", "$0.62 · B $0.50 +24%", "$9.60 · B $8.04 +19%", "—", "day 140 · B > 210 days 80%: day 70–210+"]]   # (16 Nov "tino me % add kar do": the day ÷ B − 1; no % against "B > L days")   # (the owner's mock: "₹120 · B ₹100" on one line)
    assert "10 me se 8 baar breakeven is range me (210+ = country ke dekhe hue 210 din ke aage)" in d["cty"]["titles"]   # beyond its watched limit
    k = 50000 / (50000 * fxd(date(2026, 3, 25)))                                        # the ₹ view: CPI $ × that day's ₹/$
    assert [r[2] for r in b["d25i"]["cty"]["rows"]] == ["₹%.1f · B ₹%.1f +11%%" % (0.31 * k, 0.28 * k), "₹%.1f · B ₹%.1f +24%%" % (0.62 * k, 0.5 * k)] == ["₹26.3 · B ₹23.7 +11%", "₹52.5 · B ₹42.4 +24%"]
    assert [r[3] for r in b["d25i"]["cty"]["rows"]] == ["₹%.1f · B ₹%.1f +14%%" % (4.0 * k, 3.5 * k), "₹%.1f · B ₹%.1f +19%%" % (9.6 * k, 8.04 * k)]   # eCPM in the view's currency, like CPI (the owner's mock: "₹70 · B ₹50")
    assert d["kam"] == "15% spend: data kam (3 countries + baaki chhote) — Show names" and d["names"] == ""
    assert d["kam_t"].startswith("data kam = us country ke 20 se kam asli-BE wale purane din, ya is din ka CPI / eCPM aaya hi nahi")
    u = b["d25u"]                                                                       # the names on tap: top few + the folded rest
    assert u["kam"].endswith("— Hide names") and u["names"] == "[BR] Name BR 6% · [SA] Name SA 3% · [AE] Name AE 2% · baaki chhote countries 4%"
    # the ROAS card: ROAS so far at days 1 2 3 4 (day 7 / 14 not reached at age 4) vs the benchmark at all six, printed on the points
    c = d["card"]
    s = c["svg"]
    assert s["view"] == "0 0 320 168" and not s["ch"] and s["title"] == ["ROAS so far"]
    assert s["ax"] == ["1 day", "2 days", "3 days", "4 days", "7 days", "14 days"] and s["be1"] and s["be1t"] == ["100% = BE"]
    assert [p["v"] for p in s["pt"]] == [_pct(0.10 + 0.02 * a) for a in (0, 1, 2, 3)]
    assert [p["v"] for p in s["nt"]] == [_pct(0.09 + 0.02 * a) for a in (0, 1, 2, 3, 6, 13)]
    assert s["paths"] == [["cpx-nl", 6], ["cpx-ln cpx-l2", 4]] and len(s["dr"]) == 4 and len(s["db"]) == 6
    for p, q in zip(s["pt"], s["dr"]):                                                  # on its point: the day's value (the higher) above
        assert p["x"] == q["x"] and p["y"] < q["y"]
    for i, (p, q) in enumerate(zip(s["nt"], s["db"])):                                  # the benchmark: below its point where the day's sits above it, else above
        assert p["x"] == q["x"] and ((p["y"] > q["y"]) if i < 4 else (p["y"] < q["y"]))
    assert c["vs"] == "4 days: ROAS 16.0% vs benchmark 15.0% → +7%"                     # the last day both have
    assert c["idx"] is None                                                            # no revenue index (owner: his index is an eCPM one)
    assert any("1 day = sirf install ka din" in x for x in c["fn"])
    # 15 Mar: broke even by day 14 — its card above the 100 % line, the index of its own curve
    f = b["d15"]["card"]
    assert [p["v"] for p in f["svg"]["pt"]] == ["35.0%", "52.0%", "63.0%", "72.0%", "90.0%", "108.0%"]
    assert f["vs"] == "14 days: ROAS 108.0% vs benchmark 35.0% → +209%"
    assert b["d21"]["card"]["none"] and b["d21"]["card"]["svg"] is None                  # no card: said, nothing drawn
    # 23 Mar: a country with unknown eCPM / chances / days — each "—" with its own why; US's median past its watched 210 days
    r = b["d23"]["cty"]
    assert r["rows"][0] == ["[IN] Name IN", "60%", "₹26.3", "—", "—", "—"]              # (no "bm" on this day: no B lines — an old file)
    k23 = 50000 / (50000 * fxd(date(2026, 3, 23)))
    assert r["rows"][1][5] == "beyond data (> 210 days)" and r["rows"][1][2:4] == ["₹52.5", "₹%.1f" % (9.6 * k23)] and "country ka purana data sirf 210 din tak dekha — median breakeven usse aage" in r["titles"]
    for w in ("is country ka breakeven andaza nahi bana",):
        assert w in r["titles"], w
    # 26 Mar (provisional): one country covered, 40 % of the spend "data kam"
    g = b["d26"]
    assert g["pv"] and g["cty_h4"] == "Countries with a benchmark (1)" and g["cty"]["rows"][0][2] == "₹%.1f · B ₹%.1f +11%%" % (0.31 * 50000 / (50000 * fxd(date(2026, 3, 26))), 0.28 * 50000 / (50000 * fxd(date(2026, 3, 26))))
    assert g["kam"] == "40% spend: data kam (2 countries + baaki chhote) — Show names"
    # 28 Mar: nothing covered — said, all of its spend "data kam", its card still there (provisional)
    h = b["d28"]
    assert h["pv"] and h["cty"] is None and h["note"].startswith("Is din kisi country ka benchmark nahi")
    assert h["kam"] == "100% spend: data kam (3 countries + baaki chhote) — Show names"
    assert h["card"]["none"] and h["card"]["svg"] is None and h["card"]["vs"] == ""         # no covered country: no card, and why
    assert h["card"]["note"].startswith("Kisi country ka benchmark nahi (ya $5 / 30 naye users se chhoti country ka CPI / eCPM uski purani range ke bahar) — ROAS card unhi countries se banta hai")
    assert any(x.startswith("⏳ Abhi final nahi") for x in h["card"]["fn"])              # the provisional note in the details
    q = b["d29"]["card"]["svg"]                                                         # age 0: one point; the benchmark's own labels above its points
    assert [p["v"] for p in q["pt"]] == ["10.0%"] and all(p["y"] < d0["y"] for p, d0 in zip(q["nt"][1:], q["db"][1:]))


def test_breakeven_one_day_open_at_a_time_and_keep(out):
    t = out["be"]["taps"]
    assert t[0] == {"open": "2026-03-25", "unc": False, "n": 1, "exp": ["2026-03-25"]}
    assert t[1]["unc"] and t[1]["names"] and t[1]["open"] == "2026-03-25"               # the names on tap
    assert t[2] == {"open": "2026-03-15", "unc": False, "n": 1, "exp": ["2026-03-15"]}   # another day: the first closes (and its names)
    assert t[3] == {"open": None, "unc": False, "n": 0, "exp": []}                       # the same day again: closed
    assert t[4] == t[3]                                                                 # not a date: nothing
    assert t[5]["app"] == B and t[5]["tab"] == "ch" and t[5]["open"] is None and not t[5]["unc"]   # another app: nothing open
    for w in ("375", "1280"):
        k = out["be"]["keep"][w]
        assert k["dy"] == [120] and k["open"] == "2026-03-25" and k["held"] == "900px"   # the tapped day back where it was, height held
        assert k["sel"] == ['[data-cpx-bed="2026-03-25"]']
        assert k["beu"] == {"dy": [120], "unc": True, "sel": ["[data-cpx-beu]"]}


def test_breakeven_link_from_the_amber_data_check_line(out):
    """🔎 (owner, 27 Nov 2026: "yellow line pr click kre to jisme affected ho vaha le jaye"): CPX.beOpen opens the app's
    Breakeven with the day open (whatever was open before; the users switch stays the viewer's — never reset), finds the
    drawn day, scrolls it to the middle and flashes it; an app the list does not have or a non-date changes nothing."""
    k = out["be"]["link"]
    assert k["name"] == "Alpha App" and k["st"] == [True, "be", "2026-03-25", False, "o", 60]   # 60 rows: its day in them
    assert k["calls"] == ["scroll:center", "+cpx-flash", "-cpx-flash"] and k["sel"] == ['tr[data-cpx-bed="2026-03-25"]']
    assert k["bad"] == [None, None] and k["kept"] and k["name2"] == "Beta App"
    assert k["hidden"] == [None, None]                               # an app hidden in Settings: no button, no link
    assert k["race"] == ['tr[data-cpx-bed="2026-03-25"] scroll', 'tr[data-cpx-bed="2026-03-25"] +cpx-flash']   # the newest only


def test_breakeven_missing_failed_and_refused_files(out):
    b = out["be"]
    g = b["gamma"]                                                                      # the file is not there: ⚠️ + Try again, then it loads
    assert g["text"] == "⚠️ Data load nahi hua. Try again" and g["retry"] == "be_c0000000000c.json.gz" and g["loads"] == ["be_c0000000000c.json.gz"]
    assert g["after"] == ["be_c0000000000c.json.gz"]
    assert g["text2"].startswith("Is app ka andaza kitna pakka: abhi kehne ke liye din kam (sirf 3 din parkhe).")
    sp = 120 * 10000 / (10000 * fxd(date(2026, 3, 25)))
    assert g["rows"][0]["cells"] == ["25 Mar", "day 30 80%: day 20–60", "Not yet · ROAS 25.0% by day 4", "✓ 100.0%", "✓ 140.0%", "✓ 170.0%", "₹%.1fk" % (sp / 1e3), "300"]
    assert not g["kam"]                                                                 # nothing uncovered: no "data kam" line
    assert [p["v"] for p in g["card"]["svg"]["pt"]] == ["20.0%"] and g["card"]["svg"]["nt"] == [] and g["card"]["vs"] == ""
    assert g["card"]["idx"] is None and not any("purane din kam." in x for x in g["card"]["fn"])
    assert b["delta"] == {"text": "Is build me is app ki Breakeven file nahi bani.", "loads": []}   # no entry
    assert b["eps"] == {"text": "Is build me is app ki Breakeven file nahi bani.", "loads": [], "a": None}   # a bad key / file name: never fetched
    assert b["beta"] == ("Is app ka andaza kitna pakka: abhi kehne ke liye din kam. andaza 30 Mar ke data se, calibration 28 Mar. "
                         "Is app ka koi judge layak install din nahi (spend $5+ aur 30+ naye users) — Breakeven ka andaza nahi.")
    for k in ("wrong_key", "wrong_v", "wrong_days"):                                    # another key / version / shape: refused
        assert b[k] == "⚠️ Data load nahi hua. Try again", k
    assert b["bad_ptr"] == {"text": "🔌 Is build me Breakeven data nahi bana — agle robot run me aayega.", "loads": []}
    assert b["bad_apps"] == b["bad_ptr"]["text"]


def test_breakeven_hostile_text_is_escaped_and_junk_is_a_dash(out):
    h = out["be"]["hostile"]
    assert h["raw"] == [] and h["esc"] == [True, True]
    assert [r["d"] for r in h["rows"]] == ["2026-03-26", "2026-03-25"]                  # a day with a bad date is dropped
    j = h["rows"][0]                                                                    # every value junk: "—" + why, never NaN / a raw string
    assert j["cells"] == ["26 Mar", "—", "Not yet · ROAS —", "—", "—", "—", "—", "—"]
    assert j["titles"] == ["breakeven ka andaza nahi aaya", "abhi tak ka ROAS nahi aaya"] + ["is din ka andaza nahi aaya"] * 3 + [
        "spend nahi aaya", "Google Ads installs nahi aaye"]
    assert h["rows"][1]["cells"][2] == "—" and "is din ka abhi tak ka data nahi aaya" in h["rows"][1]["titles"]   # an unknown "now" word
    assert h["sure"] == "Is app ka andaza kitna pakka: 30 din 55% · 90 din — · 180 din — sahi · kaun din pehle BE karega: 60% sahi"   # points scale too
    assert h["d25"]["names"].count("Name") == 2 and "Is din kisi country ka benchmark nahi" in h["d26"] and "Is din ka ROAS card nahi bana." in h["d26"]
    assert "data kam" not in h["d26"]


def test_breakeven_developer_copy_shows_nothing(out):
    assert out["be"]["dev"] == {"p": None, "a": None, "html": "", "loads": []}


def test_breakeven_fits_a_phone(out):
    """375 px: the 14 days' table scrolls inside its own box (.cpx-x), the open day's details are a box of that box as wide as
    its visible part (sticky at its left edge: CSS container units), the card an SVG that scales, nothing with a fixed width.
    (Measured in headless Chrome on a synthetic page during the build: the table 830 px in a 329 px box, the open day 329 px
    wide at the box's left before and after a 220 px sideways scroll, the page itself 375 px — no sideways scroll.)"""
    y = out["be"]["layout"]
    assert y["same"]                                                                    # the layout is the CSS's: one render for every width
    assert y["tables"] == ["cpx-x cpx-bex", "cpx-x"]                                    # every table in a scroll box (days, countries)
    assert y["bed"] == {"td": "TD", "cls": "cpx-bedc", "span": "8", "box": True}         # the details: one cell across the 8 columns
    assert y["head"] == 8 and set(y["cells"]) == {8}
    assert y["svgs"] == [["cpx-svg cpx-bes", "0 0 320 168", None, None, None]]          # a viewBox, no fixed size / style
    assert not y["style"] and y["widths"] == 0
    p = _page()
    css = p[p.index("/* ---- 📉 CPI vs eCPM (CPX)"):p.index("/* ---------- 👥 Audience")]
    assert ".cpx-x{overflow-x:auto;max-width:100%" in css and ".cpx-svg{display:block;width:100%;height:auto" in css
    assert ".cpx-bex{container-type:inline-size}" in css
    assert ".cpx-bed{position:sticky;left:0;box-sizing:border-box;width:100%;width:100cqi;" in css
    assert ".cpx-bet tr>:first-child{position:sticky;left:0;z-index:1;" in css           # the date stays in view while the row scrolls
    assert ".cpx-becd{display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))" in css
    assert ".cpx-svg.cpx-bes{max-width:400px}" in css


def test_breakeven_classes_ids_and_words(out):
    b = out["be"]
    p = _page()
    css = p[p.index("<style>"):p.index("</style>")]
    assert all(c.startswith("cpx-") for c in b["classes"]), b["classes"]
    for c in b["classes"]:
        if c.startswith("cpx-be"):
            assert "." + c in css, c                                                    # every new class has its rule
    assert b["dup_ids"] == [] and set(b["ids"]) <= {"cpx-bex", "cpx-bed"}
    assert b["bad_words"] == []


def test_breakeven_wiring_literals():
    src = _page()
    m = src[src.index("const CPX=(()=>{"):src.index("function renderCpx(){")]
    assert "['cc','🌍 Countries'],['be','⚖️ Breakeven'],['cp','🎯 Campaigns']" in m      # after Countries
    assert "if(OPEN!=null&&TAB==='be') ensureBe(OPEN);" in m                             # fetched only once its tab is open
    assert "a.file==='be_'+a.key+'.json.gz'" in m and "loadF(a.file,a.v," in m          # the pointer's own file + version
    assert "function beP(){ if(dev()) return null;" in m                                 # the developer copy: nothing
    assert "if(TAB==='be'){ try{ return beHtml(r); }" in m                               # never waits on the detail file, never throws
    assert "keep(`[data-cpx-bed=\"${sq(d)}\"]`" in m and "keep('[data-cpx-beu]'" in m    # no page jump on a tap
    assert "BOPEN=null; BUNC=false;" in m and "'BOPEN' in o" in m
    be = m[m.index("// ---- ⚖️ Breakeven"):m.index("// ---- 🎯 Campaigns")]
    assert "localStorage" not in be and "fetch(" not in be                              # (its file only through the module's loader)


def test_breakeven_rupee_rate_and_the_fold_marker(out):
    k = out["be"]["k"]
    assert k["day"] == pytest.approx(50000 / (50000 * fxd(date(2026, 3, 25))))           # the day's ₹ as billed ÷ its $ at its own rate
    assert k["none"] == pytest.approx(1 / 0.012)                                        # DATA has no spend that day: the one rate
    assert k["base"] == 80 and k["base_none"] is None                                   # a ₹ base: the page's usd_inr; none: no rate
    assert k["row"] == "$%d" % round(50000 * fxd(date(2026, 3, 25))) and k["cpi"] == ["$0.31 · B $0.28 +11%", "$0.62 · B $0.50 +24%"]   # no rate: the file's $, never a wrong ₹
    f = out["be"]["fold"]                                                               # "..." folds like "…"
    assert f == {"kam": "15% spend: data kam (1 country + baaki chhote) — Hide names", "names": "[BR] Name BR 10% · baaki chhote countries 5%"}


def test_breakeven_shows_every_install_day_30_at_a_time(out):
    """Every install day, not the newest 14 (owner: "31 Oct tak hi kyu? baki ke din?"): newest first whatever the screen's
    picker, 30 at a time with "Show 30 more" as Day-wise."""
    p = out["be"]["per"]
    assert p["7/30"] == p["all/30"] == {"d": BE_DAYS, "more": False}                  # the picker does not cut them
    assert p["14/5"] == {"d": BE_DAYS[:5], "more": True}                                # 5 shown of 14: "Show 30 more"


def test_breakeven_lived_ages_are_real_not_the_model(out):
    """An old install day: the ROAS of the ages it has lived with final cells (the build's "real") is its REAL one — "asli",
    never "≥" — and only an age at / past its so-far age, at its ROAS so far, is the floor ("≥")."""
    a, b = out["be"]["lived"]
    assert a["cells"][3:6] == ["38.0%", "≥ 60.0%", "90.0%"]
    assert "asli: 30 din tak ROAS 38.0% — 100% se kam: breakeven nahi hua" in a["titles"]
    assert "ab tak (abhi final nahi): 90 din tak ROAS kam se kam 60.0% — 100% se kam: abhi breakeven nahi (itna to ho chuka hai — model isse kam keh raha tha)" in a["titles"]   # (a floor is never "andaze se")
    assert b["cells"][3:6] == ["—", "≥ 60.0%", "90.0%"] and not any(x.startswith("asli:") for x in b["titles"])   # no cell at 30: never the model's number


def test_breakeven_real_days_by_their_kind_and_never_100_percent_under_100(out):
    """The ROI row's own breakeven, by kind: exact ("day N asli"), a daily cell not final ("day N final nahi", never "asli"),
    ≤ a 30-day column ("≤ day N asli"), ≤ its so-far read ("≤ day N asli"); an older file's false = "≤". A model value of
    99.97 % prints 99.9 %, never "100.0%" beside "100% se kam"."""
    k = out["be"]["kinds"]
    assert k["x"]["cells"][1:3] == ["day 40 real", "✅ Broke even: day 40"]
    assert k["nf"]["cells"][1:3] == ["day 40 not final", "✅ Broke even: day 40 not final"]
    assert "is din ka number abhi final nahi — badal sakta hai" in k["nf"]["titles"]
    assert k["b"]["cells"][1:3] == ["≤ day 60 real", "✅ Broke even: ≤ day 60"] and "asli: is din ya usse pehle hua — exact din ka number nahi" in k["b"]["titles"]
    assert k["s"]["cells"][1:3] == ["≤ day 45 real", "✅ Broke even: ≤ day 45"]
    assert k["old"]["cells"][1:3] == k["b"]["cells"][1:3]
    # a broken-even day: its so-far read (day 45, 130 %) floors the ages past it — "≥" on the ✓ too
    assert k["x"]["cells"][3:6] == ["—", "✓ ≥ 130.0%", "✓ 150.0%"]   # 30 ≤ day 45 with no cell: never the model's number as "ab tak"
    assert '30 din ka data GA4 se poora nahi aaya — yahan asli number nahi (ab tak ka ROAS "So far" me)' in k["x"]["titles"]   # (50 days old: not a lag)
    assert "ab tak (abhi final nahi): 90 din tak ROAS kam se kam 130.0% — 100% ya zyada: breakeven (itna to ho chuka hai — model isse kam keh raha tha)" in k["x"]["titles"]
    # a day with no benchmark: an age it has lived (90 ≤ 95) not final yet says so, never "kisi country ka benchmark nahi"
    nf = k["nofit"]
    assert nf["cells"][3:6] == ["—", "—", "—"]
    assert nf["titles"].count('30 din ka data GA4 se poora nahi aaya — yahan asli number nahi (ab tak ka ROAS "So far" me)') == 1   # (long past: not a lag)
    assert nf["titles"].count('90 din ka data abhi final nahi (2–3 din me asli) — ab tak ka ROAS "So far" me') == 1         # (within the lag)
    assert "kisi country ka benchmark nahi (ya chhoti country ka CPI / eCPM purani range ke bahar) — data kam, andaza nahi" in nf["titles"]                 # (180 > 95: not lived)
    near = k["near"]
    assert near["cells"][3] == "99.9%" and "andaze se 30 din tak ROAS 99.9% — 100% se kam: abhi breakeven nahi" in near["titles"]
    c = out["be"]["ctyk"]
    assert "day 30 real" in c[0] and "≤ day 30 real" in c[1] and "day 30 not final" in c[2] and "day 30 80%: day 20–60" in c[3]


def test_breakeven_bn_kind_not_final_column_and_unjudged_days_and_country_lived_past(out):
    """A breakeven on a 30-day column not final yet: "≤ day N final nahi", never "asli"; a country that lived past its
    benchmark's limit without breaking even: "day N tak nahi" (asli / final nahi); a day under $5 / 30 new users: its
    real numbers only, every "—" saying so; a card value of 99.97 % prints 99.9 %."""
    k = out["be"]["kinds2"]
    assert k["bn"]["cells"][1:3] == ["≤ day 60 not final", "✅ Broke even: ≤ day 60 not final"]
    assert not any(x.startswith("asli") for x in k["bn"]["titles"][:2])
    u = k["unjudged"]
    assert u["cells"][1] == "—" and "is din spend $5 se kam ya 30 se kam naye users — andaza nahi" in u["titles"]
    assert k["unjudged_det"].startswith("Is din spend $5 se kam ya 30 se kam naye users — countries ka andaza nahi")
    c = out["be"]["ctyk2"]
    assert "not by day 400 real" in c[0] and "not by day 400 not final" in c[1] and "≤ day 60 not final" in c[2]
    assert out["be"]["card999"] == ["99.9%"]


def test_breakeven_a_small_country_row_says_data_kam(out):
    """⚖️ A country row under $5 / 30 new users that day (the build's rk 7; owner, 21 Nov 2026: "haan, chhoti rows me data
    kam likh do"): Breakeven says "data kam" with its why on tap — no day, no 80 % range, no % against B — its B line and
    every other cell (spend share, CPI, eCPM, ROAS so far) as on any row; the table's head as before (a file without
    such a row renders byte for byte as before: test_breakeven_old_file_is_todays_tab_byte_for_byte)."""
    s = out["be"]["ctyk3"]
    cells, titles = s["cells"], s["titles"]
    assert cells[5] == "data kam · B day 120"              # (no day, no 80 %, no % against B's day 120; the B line stays)
    assert "is din is country me spend $5 se kam ya 30 se kam naye users — itne kam users se breakeven ka andaza nahi banta" in titles
    assert cells[1:5] == ["2%", "₹0.50 · B ₹0.60 −17%", "₹40.0 · B ₹45.0 −11%", "12.0% · B 40.0% −70% day 8 (not final)"]
    assert s["head"] == ["Country", "Spend share", "CPI", "eCPM", "ROAS so far", "Breakeven"]


def test_breakeven_lower_bounds_say_whether_they_are_final_and_lived_cells_show_their_own_number(out):
    """A "≥" floor rests on the so-far read: "asli" only when that read is final (now[3] / now[5] = 1), else "ab tak (abhi
    final nahi)", never "andaze se"; a lived, not-final age shows the day's own cell (x.prov), never the model's number;
    a broken-even day (final kind) with no model at an age past its day is "✓ ≥ 100.0%" asli; a not-final kind never "asli";
    an old day with no curve that never paid back by day 360+ says "day N tak nahi" in Breakeven."""
    f = out["be"]["fin"]
    assert "asli: 90 din tak ROAS kam se kam 60.0% — 100% se kam: abhi breakeven nahi (itna to ho chuka hai — model isse kam keh raha tha)" in f["floor_final"]["titles"]
    assert f["prov"]["cells"][3] == "41.0%" and any(x.startswith("ab tak (abhi final nahi): 30 din tak ROAS 41.0%") for x in f["prov"]["titles"])
    assert f["least_x"]["cells"][4:6] == ["✓ ≥ 130.0%", "✓ ≥ 130.0%"] and "asli: 90 din tak ROAS kam se kam 130.0% — 100% ya zyada: breakeven (itna to ho chuka hai — yahan andaza nahi)" in f["least_x"]["titles"]   # (≥ its final so far 130 %)
    assert not any(x.startswith("asli") for x in f["least_nf"]["titles"])
    assert f["old_nocurve"]["cells"][1] == "not by day 400 real"


def test_breakeven_a_zero_width_range_is_not_printed(out):
    z = out["be"]["zw"]
    assert z["app"] == "day 61" and z["cty"] == "day 61"                                   # (lo = hi = the day: no "80%: day 61–61")


def test_breakeven_card_marks_points_not_final_and_so_far_reads_not_final(out):
    """The card: a point not final yet is drawn hollow and never makes the verdict (the last final point does); a "≤ day N"
    resting on a so-far read not final yet says "not final", never "real"."""
    c = out["be"]["cardfin"]
    assert c["hollow"] == 2 and c["vs"].startswith("4 days: ROAS 50.0% vs benchmark 40.0%")
    s = out["be"]["sn"]
    assert s["cells"][1:3] == ["≤ day 45 not final", "✅ Broke even: ≤ day 45 not final"]
    assert not any(x.startswith("asli") for x in s["titles"][:2])



def test_breakeven_kitna_pakka_on_day_1_7_14_and_the_data_check_mark(out):
    """The "ROAS ab tak" shift (owner, 15 Nov 2026, "haan live karo"): "kitna pakka" is the shift's own back-test — the
    breakeven ranking with 1 / 7 / 14 days of data (each pair cut at the shorter curve; "N days" as the card: 1 day = the
    install day only), the 30 / 90 / 180-day AUC on 7 days only where scorable — and a day with a GA4 hole in its first
    week says "data check" (amber; why on hover and in the opened day: a phone shows no hover); an older file's single number
    still reads with its own old words."""
    s = out["be"]["sure2"]
    assert s["all"].startswith("Is app ka andaza kitna pakka: kaun din pehle BE karega (1 / 7 / 14 days ke data pe): "
                               "90% / 91% / 92% sahi · BE 30 / 90 / 180 din tak (7 days ke data pe): 96% / — / — sahi "
                               "Purane 300 install din pe parkha (back-test): har din ko sirf utne din ka data dekar "
                               "(1 / 7 / 14 days; 1 day = sirf install ka din), phir asli nateeje se milaya")
    assert s["all"].endswith("50% = tukka, 100% = hamesha sahi · andaza 30 Mar ke data se, calibration 28 Mar.")
    assert s["noauc"].startswith("Is app ka andaza kitna pakka: kaun din pehle BE karega (1 / 7 / 14 days ke data pe): "
                                 "90% / — / 92% sahi Purane")                    # (no AUC at all: no AUC part)
    assert s["none"] == "Is app ka andaza kitna pakka: abhi kehne ke liye din kam (sirf 5 din parkhe)."
    assert s["old"].startswith("Is app ka andaza kitna pakka: 30 din 80% · 90 din 60% · 180 din 45% sahi · kaun din "
                               "pehle BE karega: 55% sahi")                       # (a calibration kept from before)
    assert any("10 se kam BE wale din" in t for t in s["dash"])                  # every "—" says why
    c = out["be"]["chk"]
    assert c["cell"] == "day 61 data check" and c["plain"] == "day 61" and c["cls"] == "cpx-chk"
    assert c["titles"][0] == ("GA4 ne is install din ke pehle hafte ki ek tareekh ki kamai kho di (AdMob me normal thi) aur "
                              "use bhara nahi ja saka — is din ke number asal se kam dikh sakte hain")  # (never an outage)
    assert c["det"] == "data check — " + c["titles"][0] + "." and not c["det_plain"]
    k = out["be"]["ckw"]                                                         # the build's "ckw": why, in the SAME mark
    assert all(k[w]["cell"] == "day 61 data check" for w in k)
    assert k["f"]["title"] == "Google Ads users ka pehle session ka data GA4 ne adhoora diya — isliye sab users ka eCPM liya"
    assert k["f"]["det"] == "data check — " + k["f"]["title"] + "."
    assert k["c"]["title"] == ("Google Ads users ke pehle din ki kamai GA4 ki dono reports me adhoori hai — is din ke number "
                               "asal se kam dikh sakte hain")
    assert k["s"]["title"].startswith("breakeven ka andaza bahut jaldi ka hai jabki ab tak ka asli ROAS benchmark jaisa")
    assert k["hf"]["title"] == c["titles"][0] + " · " + k["f"]["title"]          # (a hole and the guard: both, in order)
    assert k["junk"]["title"] == k["num"]["title"] == c["titles"][0]             # (an unknown / junk "ckw": the hole's text)
    q = out["be"]["ckc"]                                                          # "ckc": the countries named, each row tagged
    F, S = k["f"]["title"], k["s"]["title"]
    aa, bb = q["tags"][0][0], q["tags"][1][0]                                    # (the page's own country names)
    assert q["title"] == aa + ", " + bb + ": " + F + " · " + bb + ": " + S
    assert q["tags"] == [[aa, F], [bb, F + " · " + S]]                            # (CC: no tag; a junk entry: nothing)
    assert q["whole_tags"] == 0                                                  # (the whole day's "f": no country tag)
    g = out["be"]["ckgu"]                                                         # round 5: "g" and "u" ("cku": numbers)
    G = ("GA4 ki desh-wali report me ek tareekh ki kamai adhoori hai aur doosri report se bhi nahi bhari ja saki — is "
         "country ka ROAS asal se kam, breakeven late dikh sakta hai")
    UB = ("is din har install par 1.64 Google Ads users gine gaye, aam taur par 1.12 — isliye ROAS asal se zyada, "
          "breakeven jaldi dikh sakta hai")
    UC = ("is din har install par 0.70 Google Ads users gine gaye, aam taur par 1.05 — isliye ROAS asal se kam, "
          "breakeven late dikh sakta hai")
    na, nb, nc = (t[0] for t in g["tags"])
    assert g["title"] == na + ", " + nb + ": " + G + " · " + nb + ": " + UB + " · " + nc + ": " + UC
    assert g["tags"] == [[na, G], [nb, G + " · " + UB], [nc, UC]]                # (each country its own numbers)
    assert g["junk"] == ("data check — " + na + ": is din har install par Google Ads users aam din se bahut alag gine gaye "
                         "— ROAS aur breakeven asal se alag dikh sakte hain.")   # (a malformed "cku": no number)
    assert g["every"] == ("data check — " + na + ": is din har install par 1.40 GA4 new users gine gaye, aam taur par 1.00 "
                          "— isliye ROAS asal se zyada, breakeven jaldi dikh sakta hai.")        # (no 1: every new user)
    w = out["be"]["whole"]                                                        # ⚖️ 11 Dec 2026: the whole read
    P = ("Google Ads users ka poora (app) eCPM sab users ke eCPM se +23% alag hai — desh ke liye sab users ka eCPM liya, "
         "isliye desh ke eCPM aur breakeven asal se thode alag ho sakte hain")
    T, AG = "ℹ️ Theek kar diya — ", ", roz dobara padh rahe hain"
    TT = lambda *w: "ℹ️ Theek kar diya | • " + " | • ".join(w)                    # noqa: E731  (more than one: a line each)
    INFO = T + "pehle session ka desh-wise GA4 data adhoora tha → sab users ka eCPM liya"
    assert w["p1"]["cells"][1] == "day 61 data check" and w["p1"]["titles"][0] == P      # band out: "data check" "p"
    assert w["p1d"] == ["data check — " + P + "."] and w["p2d"] == ["data check — " + P + AG + "."]    # (said once: by the mark)
    assert w["p0"]["titles"][0] == ("is din sab users ka first-session data nahi mila, isliye Google Ads users ka poora "
                                    "(app) eCPM unse milaya nahi ja saka — desh ke eCPM aur breakeven asal se alag ho "
                                    "sakte hain")                               # (no ratio: never a made-up number)
    assert w["r1"]["cells"][1] == "day 61" and w["r1"]["wat"] == 0               # being read again: put right, so no mark, no ⏳
    assert w["r1d"] == [INFO + " (farak −3%)" + AG]
    assert w["n1"]["cells"][1] == "day 61" and w["n1"]["wat"] == 0               # in the band: a quiet note only
    assert w["n1d"] == [INFO + " (farak +4%)"]
    F = k["f"]["title"]
    assert w["r2"]["cells"][1] == "day 61 data check" and w["r2"]["wat"] == 0     # (an older file's mark)
    assert w["r2d"] == ["data check — " + F + ".", T + "pehle session ka GA4 data adhoora tha → sab users ka eCPM liya" + AG]
    assert w["l1"] == "sab desh (10): " + F and w["l2"] == "9 desh: " + F       # a long list: its count
    assert w["l8"].endswith(": " + F) and len(w["l8"][:-len(": " + F)].split(", ")) == 8   # (8 or fewer: each named)
    assert w["u1"] == ("sab desh (10): Google Ads users har install par aam din se bahut alag gine gaye — har desh ke "
                       "number uski row pe")
    x = out["be"]["fix"]                                                          # ⚖️ 12 Dec 2026: what was put right
    N, F2 = "GA4 aur Google Ads me users ki ginti alag thi → Google Ads ki ginti li", "pehle session ka GA4 data adhoora tha → sab users ka eCPM liya"
    S2 = "breakeven ka andaza bahut jaldi ka aa raha tha → model aur benchmark ke beech ka din liya (purane dino par yahi sabse sahi nikla)"
    L, D = "GA4 ne ek tareekh ki kamai kho di thi → AdMob ki asli kamai se bhari", "GA4 ki ek report me kuch din adhoore the → uski doosri, poori report se bhare"
    assert all(x[k]["cell"] == "day 61" for k in x if k not in ("pv", "junk"))    # never a "data check"
    assert x["n"]["fns"] == [T + na + ", " + nb + ": " + N] and x["na"]["fns"] == [T + "poori app: " + N]
    assert x["f"]["fns"] == [T + na + ": " + F2] and x["fa"]["fns"] == [T + "poori app: " + F2]
    assert x["s"]["fns"] == [T + nc + ": " + S2] and x["l"]["fns"] == [T + L] and x["d"]["fns"] == [T + D]
    assert x["fr"]["fns"] == [TT("poori app: " + F2 + AG, L)]
    assert out["be"]["legend"] == [False, True]                                  # the mark's words only with one in the list
    assert x["all"]["fns"] == [TT(na + ": " + N, "poori app, " + nb + ": " + F2, na + ": " + S2, L, D)]
    assert x["many"]["fns"] == [T + "sab desh (10): " + F2] and x["pv"] == 1
    assert x["junk"] == [0] * 7                                                  # nothing to say: no line
    p = _page()
    css = p[p.index("<style>"):p.index("</style>")]
    assert ".cpx-fn b.cpx-chk,.cpx-t td small.cpx-chk{color:var(--watch)" in css   # (amber in the row and the opened day:
    # .cpx-t td small is muted, .cpx-fn b is ink)


def test_breakeven_card_ecpm_index_day_1_is_the_first_session(out):
    """The card's eCPM panel (be_ecpm): the verdict on the newest FINAL card day with both (+ the spend it does not
    cover: "x % spend: data kam"), the index chart with every value printed (hollow where not final), the $ table —
    This day and Benchmark over the same countries and weights, "not final" / "≈" marks, every "—" saying why — and a
    card without (or with a malformed) "ec" exactly as before (SYNTHETIC numbers)."""
    ec = out["be"]["ec"]
    assert ec["vms"][0].startswith("14 days: ROAS")
    assert ec["vms"][1] == "4 days: eCPM index 30 vs benchmark 38 → −21% (20% spend: data kam)"   # day 7: not final
    assert ec["vcls"] == "cpx-bad"
    assert ec["svgs"] == 2 and ec["title"] == "eCPM index (1 day = 100)" and ec["hollow"] == 1
    assert ec["labels"][:2] == ["100", "35"] and "44" in ec["labels"] and "30" in ec["labels"]
    assert ec["cells"][1] == ["This day", "$5.00", "$1.75", "≈ $1.60", "$1.50", "$1.35 not final", "—"]   # ([0]: header)
    assert ec["cells"][2] == ["Benchmark", "$5.50", "$2.40", "$2.20", "$2.10", "$1.90", "—"]
    assert ec["titles"] == ["install ko abhi itne din nahi hue"] * 2 and ec["nf"] == "is din ka number abhi final nahi — badal sakta hai"
    assert ec["none"]["vms"] == 0 and ec["none"]["miss"] == "jin countries ka index bana unka benchmark nahi bana."
    assert ec["none"]["titles"] == []      # no index on any day: the why only — no empty chart, no table of "—" (16 Nov)
    assert ec["fn"] and ec["same"]
    for w in ("har din wahi countries jo us din tak gini gayi (jis din kisi country ke users ke 100 se kam ads ya us din ka benchmark nahi, us din se aage wo nahi gini)",
              "table ka eCPM $ aur benchmark $ us din ki gini countries ke",
              "benchmark = har country ke apne purane install din ka median eCPM (30 din se purane), uski line bhi isi tarah judti hai"):
        assert w in ec["fn"], w                                            # 16 Nov: a country counts until the day its data drops
    assert "poore card me countries ka ek hi set" not in ec["fn"]           # (the one-set rule the owner turned down)
    assert "Ginti se bahar" not in ec["fn"]                                # (no drop on this card: no line to point at)
    # the chained index (16 Nov): a country leaving never moves the verdict's index — "x % spend: data kam" is this day's only
    assert ec["unc_t"] == "is din sirf un countries ka eCPM jo 4 days tak gini gayi (har din data aur benchmark) — baaki spend ka eCPM data kam"
    assert out["be"]["ecOpen"] == {"panel": True, "table": True}           # (the open day passes its "ec" to the card)
    pl = ec["pooled"]                                                      # every country together: said, no "data kam"
    assert pl["note"].startswith("— is app ka country-wise eCPM GA4 sirf sample karke deta hai") and not pl["plain"]
    assert pl["vm"] == "4 days: eCPM index 30 vs benchmark 38 → −21%"


def test_breakeven_ecpm_reason_words_cover_every_letter_and_the_impressions_floor():
    """Every reason letter be_ecpm writes has its words on the page, and "n" names be_ecpm's own floor."""
    import re as _re
    from admob_iq import be_ecpm as bec
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    m = _re.search(r"const BEW=\{(.*?)\};", html)
    keys = set(_re.findall(r"(?:^|,)([a-z]):'", m.group(1)))
    assert set(bec.WHY) <= keys
    assert "%s se kam" % format(bec.MIN_IMP, ",") in m.group(1)


def test_breakeven_countries_table_benchmark_lines(out):
    """15 Nov "haan dono karo" (16 Nov "muje ye chaiye": his mock "₹120 · B ₹100"): every country row carries its benchmark (B)
    beside CPI, eCPM (first session, the view's currency like CPI) and Breakeven ("B day N", or "B > L days" when the median
    lies past the watched days), on the value's own line; no "bm" (or a malformed one): no B."""
    import re
    d = out["be"]["d25"]
    assert any(t.startswith("benchmark CPI") for t in d["cty"]["titles"]) and any(t.startswith("benchmark eCPM (pehle session ka)") for t in d["cty"]["titles"])
    assert any(t.startswith("benchmark ka median breakeven 210 din ke data ke aage hai") for t in d["cty"]["titles"])
    assert any("pehle session ka eCPM (upar chuni currency me)" in t for t in d["cty"]["titles"])   # the new column explains itself
    h = out["be"]["d26h"]
    assert re.search(r"<h4 class=\"cpx-h4\">Countries with a benchmark \(1\)</h4><div", h)
    assert "B = benchmark: us country ke purane install dino ka median (beech wala number)" in h and "eCPM = pehle session ka" in h
    for bad in out["be"]["bm_bad"]:                                                     # null / short / junk "bm": the day's own value only
        assert bad == ["[IN] Name IN", "100%", "₹0.40", "₹3.00", "—", "day 30"], bad
    assert out["be"]["bm_part"] == ["[IN] Name IN", "100%", "₹0.40 · B ₹0.35 +14%", "₹3.00", "—", "day 30 · B > 99 days"]   # per cell: what is a number is shown


def test_breakeven_roas_card_same_countries_marks_and_filled_benchmark_dots(out):
    """The ROAS card (new rule): the verdict skips a data-check point and says "(x% spend: data kam)"; a data-check point
    (a known-low number: GA4 answered a date of its window nearly empty by country) is NOT drawn — a note names its days
    and why (owner, 16 Nov 2026: "ye kya he?" on a line near 0 %); a dot with less than 99.5 % of the spend carries its
    "data kam" <title>; the benchmark dots are filled; the footnote has the new rule; an old card (no cv / chk) as before."""
    import re
    d = out["be"]["d26"]["card"]
    assert d["vs"] == "3 days: ROAS 14.0% vs benchmark 13.0% → +8% (15% spend: data kam)"      # 4 days is a data check: skipped
    h = out["be"]["d26h"]
    s = re.search(r"<svg class=\"cpx-svg cpx-bes\".*?</svg>", h, re.S).group(0)
    assert "16.0%" not in s and "≈ " not in s                                          # the data-check point: not drawn
    NOTE = ": GA4 ka country data beech ke kisi din adhoora aaya (data check) — countries se jodi kamai abhi galat hoti, isliye ye point nahi dikhaye; GA4 ke dobara padhne ke baad aayenge."
    assert '<p class="cpx-note">4 days' + NOTE + "</p>" in h                           # only the point it hides (7 / 14 days: data checks too — the build's chk is cumulative — but no point yet)
    k = out["be"]["cardchk"]                                                            # every lived point a data check: no ROAS chart, only the note naming all six
    for c in (k["none"], k["ec"]):
        assert 'aria-label="ROAS so far vs benchmark"' not in c
        assert re.findall(r'<p class="cpx-note">([^<]*)</p>', c) == ["1 day / 2 days / 3 days / 4 days / 7 days / 14 days" + NOTE]
    assert "<svg" not in k["none"] and "cpx-becd" not in k["none"]                     # (no empty box either)
    assert k["ec"].count("<svg") == 1 and re.search(r'<div class="cpx-becd"><div class="cpx-chw"><svg class="cpx-svg cpx-bes" [^>]*aria-label="eCPM index vs benchmark">', k["ec"])   # the eCPM chart stays
    assert "<title>15% spend: data kam</title>" in s
    assert len(re.findall(r'<circle [^>]*class="cpx-bep" data-f="1"/>', s)) == 6        # the benchmark: filled, all six
    assert ".cpx-svg circle.cpx-bep[data-f]{fill:var(--ink2)}" in _page()
    fn = " ".join(d["fn"])
    for w in ("benchmark = har country ka apna median ROAS (uske purane install din, usi din tak; bot ajeeb din hata deta hai), is din ke spend share se joda",
              "dono line ek hi countries se (poore card me ek set; kisi country ka cell abhi nahi aaya to us din ka point nahi), baaki spend \"data kam\"", "khokhla = abhi final nahi", "verdict sirf final, saaf point pe",
              "1 day = sirf install ka din"):
        assert w in fn, w
    o = out["be"]["cardnew"]
    assert o["all_chk"] == 0 and o["old"] == o["old_plain"]                              # every point data-check: no verdict; no cv / chk = the old card
    assert o["skip_nf"].startswith("2 days: ROAS 30.0%") and "spend: data kam" not in o["skip_nf"]   # a not-final point is skipped too; cv 1 = no "data kam"
    assert out["be"]["bm_rk"] == ["day 33 · B day 60 −45% real", "day 33 · B day 60 −45% not final", "not by day 120 · B > 120 days real",
                                  "beyond data (> 90 days) · B day 60", "beyond data (> 360 days) · B day 60"]   # the B line follows the main value in every shape
    assert out["be"]["ec_hollow"] == {"roas_filled": 6, "ec_plain": 6, "ec_data_f": 6}   # (the ROAS benchmark dots filled; the eCPM chart's stay hollow)
    n = out["be"]["cardnone"]                                                            # a card with nothing to draw says why (never empty axes)
    assert n[0].endswith("Is din spend $5 se kam ya 30 se kam naye users — ROAS card nahi (sirf asli numbers).")
    assert n[1].endswith("Is din ka country-wise spend nahi aaya — card countries se banta hai, isliye nahi.")
    assert n[2].endswith("Kisi country ka benchmark nahi (ya $5 / 30 naye users se chhoti country ka CPI / eCPM uski purani range ke bahar) — ROAS card unhi countries se banta hai jinka benchmark hai, isliye nahi.")
    assert n[3].endswith("Benchmark wali countries ka ROAS abhi GA4 se nahi aaya — aane par card banega.")
    assert n[4].endswith("Is din ka ROAS card nahi bana.") and out["be"]["cardnone_null"].endswith(n[0][-60:])
    assert out["be"]["cardnone_svg"] == [False, False]
    e = out["be"]["cardends"]                                                            # data-check end points: not drawn at all (no "≈" label to cut off)
    assert len(e["first"]["anchors"]) == len(e["plain"]["anchors"]) - 2 and all(a == "middle" for _, a in e["first"]["anchors"])
    assert all(a == "middle" for _, a in e["plain"]["anchors"])
    assert e["first"]["filled"] == 6 and len(e["first"]["db"]) == 6                    # the benchmark dots: filled


def test_breakeven_ecpm_card_names_the_countries_that_stopped_counting_and_the_cells_show_the_benchmark_percent(out):
    """16 Nov 2026: "sab din rakho · bs ak info add kar do jab se giravat ati he to konsi country count nahi hua vo bata do
    vo day" — one line under the eCPM card: from which day which country stopped counting (its share; why on hover; the six
    biggest a day by name, the rest summed; a day not final yet says so); and "cpi ecpm and brekeven tino me % add kar do":
    the day ÷ its benchmark − 1, coloured like the screen's moves (CPI / BE up = bad, eCPM down = bad; small = flat)."""
    d = out["be"]["ecdr"]
    assert d["lines"] == ["Ginti se bahar (us din se aage):",                                     # one line a day (the "·" is each name's reason)
                          "3 days se: [US] Name US 14% · ads kam, [JP] Name JP 12% · (other) me",
                          "7 days se: " + ", ".join("[A%d] Name A%d 1%% · ads kam" % (i, i) for i in range(1, 7)) + " +2 aur (5%) (abhi final nahi)"]   # (8 countries: 6 named + the rest; day 7 not final)
    assert d["spans"][:2] == [["[US] Name US 14% · ads kam", "impressions kam (100 se kam) — itne kam pe eCPM bharosemand nahi"],
                              ["[JP] Name JP 12% · (other) me", 'GA4 ne us din kuch rows "(other)" me jod di — is country ka hissa nahi mila']]
    assert d["titles"][0] == ("jis din kisi country ke users ka data kam aaya (100 se kam ads, ya GA4 ne nahi diya) ya us din ka benchmark nahi bana, "
                              "us din se aage line sirf baaki countries ko ginti hai — har din ka badlav unhi countries pe naapa jaata hai jo dono din "
                              "gini gayi, isliye kisi country ke hatne se line nahi uchhalti")   # (the chained index: a country leaving never makes it jump)
    assert d["none"] == [""] * 7                                       # none / empty / day 9 / a day with no country / no good country / junk / day 2.5: nothing
    assert out["be"]["vsb"] == [["+46%", "cpx-bad"], ["−28%", "cpx-bad"], ["+34%", "cpx-bad"], ["−5%", "cpx-flat"], ["", ""], ["", ""]]


def test_breakeven_drop_line_says_why_beside_every_name_and_reads_only_whole_days(out):
    """The drop line (16 Nov review): a SHORT reason beside each name — a phone shows no hover ("US 14% · ads kam") — for every
    letter be_ecpm writes, "data nahi" for any other; the long words on hover, "c" in a country's own words (BEW's "c" is
    the app line's); a day must be a whole 1–5, a day left with no well-formed country is dropped, a missing share is "—"
    with its why (the rest's sum too: never a partial sum)."""
    a = out["be"]["ecdr"]["all"]
    assert [s[0].split(" · ")[1] for s in a] == ["ads kam", "(other) me", "chhupi rows", "benchmark nahi", "ads nahi", "sampled",
                                                 "adhoora", "abhi aa raha", "data nahi", "data nahi", "data nahi", "data nahi"]   # n o t c x s l w · y "" "nn" null
    assert a[0][0] == "[L1] Name L1 10% · ads kam"
    assert a[3][1] == "is country ka is din ka benchmark nahi bana — purane din kam"
    assert "jin countries ka index bana" not in json.dumps([s[1] for s in a], ensure_ascii=False)      # (never the app line's "c")
    assert a[2][1].startswith("GA4 ne us din kam users wali rows chhupa di") and a[4][1] == "us din in users se koi ad impression nahi"
    assert [s[1] for s in a[9:]] == ["is din is country ka data nahi aaya"] * 3                      # (no letter / not one letter: generic, never "undefined")
    j = out["be"]["ecdr"]["junk"]
    assert j["lines"] == ["Ginti se bahar (us din se aage):",                                     # 1.5 / "3" / 0 / 6 / true: no day; day 2: no good country — dropped; by day
                          "4 days se: [JP] Name JP — · ads kam, [KR] Name KR — · ads nahi, [TW] Name TW — · (other) me",
                          "14 days se: " + ", ".join("[B%d] Name B%d 1%% · ads kam" % (i, i) for i in range(1, 7)) + " +2 aur (—)"]
    assert j["dash"] == ["spend share nahi aaya"] * 4                                             # null / −1 / "x" shares + the rest with a null: "—" + why


def test_breakeven_ecpm_table_marks_every_column_from_a_drop_day(out):
    """The eCPM $ table (16 Nov review): from a drop day on, "↓" after the column's day, its title naming who left by then
    ("3 days se nahi gine: US, JP — is column ke $ baaki countries ke"); the footnote says why its $ can step while the index
    does not; no drop: no "↓", no sentence; a pooled card (every country together) drops nobody."""
    e = out["be"]["ecd"]
    L = " — is column ke $ baaki countries ke"
    t3 = "3 days se nahi gine: [US] Name US, [JP] Name JP"
    assert e["th"] == [["eCPM $", ""], ["1 day", ""], ["2 days", ""], ["3 days ↓", t3 + L], ["4 days ↓", t3 + L],
                       ["7 days ↓", t3 + " · 7 days se nahi gine: [KR] Name KR" + L], ["14 days ↓", t3 + " · 7 days se nahi gine: [KR] Name KR" + L]]
    assert all(lab and "↓" not in lab and not t for lab, t in e["th0"])                            # no drop: no mark
    S = ('↓ = us column se kuch countries nahi gini: "1 day" column me saari gini countries hain, ↓ wala column kam countries ka '
         "hai — isliye uska $ achanak badal sakta hai jabki index nahi badalta")
    assert S in e["fn"] and "↓" not in e["fn0"]
    assert e["line"] and not e["line0"]                                                            # the drop line under the table, one line a day
    assert '"Ginti se bahar" me likha hai' in e["fn"]
    p = e["pooled"]
    assert not p["line"] and p["arrows"] == 0 and all("↓" not in lab for lab, _ in p["th"])


def test_breakeven_ecpm_footnote_is_the_chain_rule(out):
    """The eCPM footnote (16 Nov review): the CHAINED index in Hinglish — 1 day = 100, each next day = the previous day's index ×
    the move on the countries counted both days, so a country leaving never makes the line jump; never again "the table's $
    divide out to the index" (the $ rows are each day's own countries); the "≈" legend only where a ≈ is printed; the pooled
    card keeps its own footnote (its index IS its $ ÷ day 1's) with the "≈" legend under the same rule."""
    e = out["be"]["ecd"]
    for w in ("index: 1 day = 100, har agla din = pichhle din ka index × un countries ke eCPM ka badlav jo dono din gini gayi "
              "(is din ÷ pichhla din, spend share se; beech me point nahi to uske pehle wala din) — isliye kisi country ke hatne se line nahi uchhalti",
              "benchmark = har country ke apne purane install din ka median eCPM (30 din se purane), uski line bhi isi tarah judti hai",
              "table ka eCPM $ aur benchmark $ us din ki gini countries ke"):
        assert w in e["fn"] and w in e["fn0"], w
    for f in (e["fn"], e["fn0"], e["q0"], e["qn"]):
        assert "unhi countries ka 1 day eCPM" not in f and "table se seedha" not in f and "(= 100)" not in f   # (no ratio-of-the-$ claim)
    Q = " · ≈ = GA4 ne us din kuch rows jod di / chhupa di."
    assert e["fn0"].endswith(Q)                                                                    # a ≈ printed (3 days) → its legend
    assert not e["q0"].endswith(Q) and "≈" not in e["q0"]                                          # no q flag: no legend
    assert "≈" not in e["qn"] and not e["qn_mark"]                                                 # a q flag on a day with no $: no ≈, no legend
    p = e["pooled"]
    P0 = ("eCPM = kamai ÷ ad impressions × 1000 (GA4, isi install din ke saare users ki, saari countries mila ke) · 1 day = pehla session (= 100) "
          "· 2 / 3 / 4 / 7 / 14 days = wahi users us din (returning sessions) · index = us din ka eCPM $ ÷ 1 day ka eCPM $ × 100 (table se seedha milta hai) "
          "· benchmark = isi app ke purane install dino ka median eCPM (saari countries mila ke, 30 din se purane), isi tarah · khokhla point / not final = GA4 abhi bhar raha hai")
    assert p["fn0"] == P0 + "." and p["fn"] == P0 + Q                                              # the pooled card's own words, + "≈" where one is printed


def test_breakeven_percent_vs_b_colour_provisional_be_kinds_and_phone(out):
    """The % against B (16 Nov review): coloured by the % it PRINTS (fP's rounding: "+25%" on CPI is coloured though the raw
    move is +24.96 %), always plain on a provisional day (and says why); the BE % only on an exact or a model day (rk 1 / 3 / 0),
    never a "≤ day N" bound (2 / 4), "not by day N" (5 / 6) or "beyond data"; the % INSIDE its B span (one span) — and on a
    phone (the screen's own @container 520 px step, as its other phone rule) that span drops to its own line."""
    assert out["be"]["vsb2"] == [["+25%", "cpx-bad", "is din ka benchmark (B) se farak"], ["−15%", "cpx-bad", "is din ka benchmark (B) se farak"],
                                 ["+24%", "cpx-flat", "is din ka benchmark (B) se farak"], ["−25%", "cpx-good", "is din ka benchmark (B) se farak"]] + [
        [v, "cpx-flat", "is din ka benchmark (B) se farak — din abhi final nahi, isliye rang nahi"] for v in ("+46%", "−28%", "+34%")]
    p = out["be"]["pvdet"]
    assert p["row"] == p["row_np"] == ["[IN] Name IN", "100%", "₹0.40 · B ₹0.20 +100%", "₹3.00 · B ₹4.00 −25%", "—", "day 30 · B day 20 +50%"]
    assert [x[:2] for x in p["np"]] == [["cpx-bad", True]] * 3                                      # final: coloured, each inside its B span
    assert [x[:2] for x in p["pv"]] == [["cpx-flat", True]] * 3 and all(x[2].endswith("— din abhi final nahi, isliye rang nahi") for x in p["pv"])
    assert p["one"] == 3                                                                            # one span: " · B ₹0.20 +100%"
    dl = out["be"]["dl"]                                                                            # the real renders: 25 Mar (final) / 26 Mar (provisional)
    assert [x[0] for x in dl["d25"]] == ["cpx-flat", "cpx-flat", "cpx-bad", "cpx-flat", "cpx-good"] and all(x[1] for x in dl["d25"])
    assert [x[0] for x in dl["d26"]] == ["cpx-flat"] * 3 and all(x[1] for x in dl["d26"])           # (its BE +25% would be red: plain)
    assert out["be"]["bm_rk2"] == ["≤ day 33 · B day 60 real", "≤ day 33 · B day 60 not final", "not by day 120 · B day 60 real",
                                   "not by day 120 · B day 60 not final", "not by day 120 · B > 120 days not final",
                                   "day 33 · B day 60 −45% 80%: day 20–50"]                          # a bound / not by: no %; a model day: its %
    page = _page()
    css = page[page.index("/* ---- 📉 CPI vs eCPM (CPX)"):page.index("/* ---------- 👥 Audience")]
    assert "@container cpx (max-width:520px){.cpx-mrow{" in css                                     # the screen's phone step is a container query
    assert "@container cpx (max-width:520px){.cpx-bed .cpx-t td .cpx-bi{display:block}}" not in css   # (20 Nov: the step moved up —
    # B under its value below the screen width where every one-line countries table fits, a phone too; a narrow laptop window
    # also wraps the countries table's heads, names and breakeven words; wider screens keep the one-line look)
    assert "@container cpx (max-width:1191px){.cpx-bed .cpx-t td .cpx-bi{display:block}}" in css   # (~5 % spare: review)
    assert ("@container cpx (min-width:521px) and (max-width:923px){.cpx-bed .cpx-btc th,.cpx-bed .cpx-btc td:first-child,"
            ".cpx-bed .cpx-btc td:last-child{white-space:normal}.cpx-bed .cpx-btc td:first-child small,"
            ".cpx-bed .cpx-btc td:last-child small{white-space:nowrap}.cpx-bed .cpx-btc th,.cpx-bed .cpx-btc td{"
            "padding-left:5px;padding-right:5px}}") in css
    assert css.count("cpx-btc") == 7 and '<table class="cpx-t cpx-btc"><thead><tr><th>Country</th>' in page   # (the countries table only)
    assert "@media (max-width:520px)" not in css


# ── ⚖️ Breakeven · the users switch (owner, 16 Nov 2026: "haan sirf google ads wale users se karo · google ads and organic dono ka
# alag alag dekh saku esa kar do"; spec B4): Google Ads | Organic on top of the tab when the file has "src" (the build's be_paid
# on); tests/cpx_fixture.js paid() has the closed forms used here ──
BE_O = "be_c0000000000a_o.json.gz"
SW_P = ('<div class="cpx-besw" role="group" aria-label="Users"><button type="button" class="cpx-besb" data-cpx-besrc="p" aria-pressed="true">'
        'Google Ads</button><button type="button" class="cpx-besb" data-cpx-besrc="o" aria-pressed="false">Organic</button></div>')
SW_ON_P, SW_ON_O = [["p", True, "Google Ads"], ["o", False, "Organic"]], [["p", False, "Google Ads"], ["o", True, "Organic"]]
NOTE_P = "Sirf Google Ads se aaye users ki kamai ÷ Google Ads spend (GA4: first user channel Cross-network + Paid Search)"
NOTE_A = "Google Ads users ka data GA4 se abhi aa raha hai — tab tak ye saare users ka hai"
NOTE_O = ("Organic = jo users Google Ads se nahi aaye (Play search, direct, baaki) — inka koi spend nahi, isliye ROAS / breakeven nahi; "
          "sirf ginti aur kamai, unke apne purane dino ke median se")
NOTE_NO = "Organic data abhi nahi bana — Google Ads users ka data aane ke baad banega"   # (only while the Google Ads view says "abhi aa raha hai")
NOTE_NB = "Organic data is build me nahi bana"                                  # (every other case without an Organic file)
NOTE_A_ST = {"none": "Is app ke Google Ads users GA4 me nahi mile — ye saare users ka hai",             # src "a" by the build's pw.st:
             "fail": "Google Ads users ka data is build me nahi ban paya — ye saare users ka hai",     # nothing on its way → its own
             "off": "Google Ads users ka data is build me nahi bana — ye saare users ka hai",          # reason, never "abhi aa raha hai"
             "cal": "Google Ads users ka model abhi ban raha hai (purane din kam) — tab tak ye saare users ka hai"}
DAYS_FN = ("Day 1, 2, 3, 4, 7, 14 = install ke din se utne din (Day 1 = sirf install ka din) · Day 30, 60, 90 … = install ke 30, 60, 90 "
           "din baad tak")
ORG_FN = "Upar ka date picker is tab pe lagu nahi — yahan saare organic install din, naya upar (30-30 karke). Din pe tap = har card din ki kamai vs benchmark."
OPEN_FN = ('Per user, % aur chart sirf benchmark wali countries ke users se, baaki users "data kam" (poore din ka per user upar row me) · benchmark '
           'per user = har country ka apna median (uske purane install din, usi din tak), is din ke organic users ke share se joda · khokhla = abhi final nahi.')
NOT_FINAL = "abhi final nahi — GA4 ka data 2–3 din me final hota hai"
NO_BENCH = "benchmark nahi bana — inki countries ke purane din kam (30+ organic users wale 20 se kam din)"
ORG_AG = [0, 1, 2, 3, 6, 13, 30, 60]                                                  # the file's card ages (the GRID's, as lived)
ORG_DAYS = [d.isoformat() for d in days("2026-02-23", "2026-03-29")][::-1] + ["2026-01-10"]   # newest on top
# the page before the switch (16 Nov 2026): tests/cpx_frontend.js's 96 old-file renders hashed — taken by running this harness on that
# page (its _.set ignores BSRC); recompute only for a change the Google Ads view is meant to get
OLD_BE_SHA = "5d107bfff4f0ab20a441a5f7a54aabb348e1a7cbef237c398e9c2f4f67a4e65c"
# … and with the countries table's "ROAS so far" (20 Nov 2026: "haan ROAS ab tak dikhao"): the same renders, that column added
# ("—" in every row of an old file) and the table's class for its width steps — its strip back to OLD_BE_SHA is checked in the test
# (12 Dec 2026: "data check" explained only where a day carries it — put back for the strip too)
RSF_BE_SHA = "8d9cab14f864b9c757fd22cf926151aac3040854a5ead02c207b93102fe685d6"


def _opu(a):                       # the fixture's per user at card age a ($)
    return round(0.02 + 0.004 * a, 4)


def _olab(a):                      # a card age → its day (day k = age k − 1; the 30-day columns by their age)
    return a + 1 if a < 30 else a


def _usd(v):                       # the page's fU (under $10k)
    return "$%.2f" % v if abs(v) < 100 else "$" + format(round(v), ",")


def _pu(v):                        # the page's per-unit $ (beCpi without a rate)
    return "$%.3f" % v if v < 0.1 else "$%.2f" % v


def test_breakeven_countries_table_roas_so_far(out):
    """⚖️ 20 Nov 2026 (owner: "haan ROAS ab tak dikhao"): the opened day's countries table gets "ROAS so far" between eCPM and
    Breakeven — the row's real ROAS at its latest lived age (c[13], the build's) against B's median ROAS at that same age, as the
    CPI / eCPM cells ("73.6% · B 51.2% +44%"), "day N" under it and "(not final)" while that age is within the lag of the day's;
    the % coloured up = good (the D0 ROAS family's 10 % step), plain on a day not final yet; no B there: "B —" with why; an old
    row (no c[13]) or junk: "—" with why, nothing raw (all SYNTHETIC)."""
    r = out["be"]["rsf"]
    assert r["head"] == ["Country", "Spend share", "CPI", "eCPM", "ROAS so far", "Breakeven"]
    assert r["th"] == "ab tak ki asli kamai ÷ spend; B = benchmark usi din par"
    W, B9, D = "is din ka benchmark (B) se farak", "benchmark ROAS: is country ke purane install dino ka median, usi din (day 9) par", "day 30"
    assert r["fmt"]["text"] == "73.6% · B 51.2% +44% day 9 (not final)" and r["fmt"]["next"] == D and r["fmt"]["n"] == 6
    assert r["fmt"]["titles"] == ["ab tak (abhi final nahi): day 9 tak kamai ÷ spend", B9, W] and r["fmt"]["dl"] == [["cpx-good", True, W]]
    assert r["fin"]["text"] == r["edge"]["text"] == "73.6% · B 51.2% +44% day 9"            # (age 20 / 12: day 9 ≤ age − 3 — final)
    assert r["fin"]["titles"][0] == "asli: day 9 tak kamai ÷ spend" and r["noage"]["text"].endswith("(not final)")
    assert r["low"]["text"] == "33.0% · B 51.2% −36% day 9" and r["low"]["dl"] == [["cpx-bad", True, W]]    # lower than B: red
    assert r["flat"]["text"] == "54.0% · B 51.2% +5% day 9" and r["flat"]["dl"] == [["cpx-flat", True, W]]   # (under 10 %: plain)
    assert r["over"]["text"] == "156.0% · B 120.0% +30% day 45" and r["over"]["dl"][0][0] == "cpx-good"
    assert r["under"]["text"] == "99.9% · B 50.0% +100% day 6"                             # (never "100.0%" under 100 %)
    assert r["pv"]["dl"] == [["cpx-flat", True, W + " — din abhi final nahi, isliye rang nahi"]]
    assert r["nob"]["text"] == "73.6% · B — day 9" and r["nob"]["titles"][1] == "is country ka benchmark ROAS nahi aaya" and r["nob"]["dl"] == []
    assert r["past"]["text"] == "90.0% · B — day 400 (not final)" and r["past"]["dl"] == []
    assert r["past"]["titles"][1] == "benchmark ka ROAS day 400 tak nahi bana — is country ke purane install din sirf 360 din tak dekhe"
    assert r["zero"]["text"] == "30.0% · B 0.0% day 6" and r["zero"]["dl"] == []            # (a B of 0: no %)
    assert r["hostile_b"]["text"] == "50.0% · B — day 9" and "<script" not in r["hostile_b"]["html"]
    for j in [r["old"], r["nul"]] + r["junk"]:                                              # an old row / junk: "—" + why
        assert j["text"] == "—" and j["titles"] == ["is country ka ab tak ka ROAS nahi aaya"] and j["next"] == D, j
        assert "<img" not in j["html"] and "onerror" not in j["html"] and "<b>" not in j["html"]


def test_breakeven_old_file_is_todays_tab_byte_for_byte(out):
    """be_paid off = no "src" in the file: the tab renders exactly as on the 16 Nov 2026 page — 96 renders (₹ and $, every day
    opened, the names shown, 5 a page, every other app's state, the hostile file) hashed with the users switch left on Organic
    and an "org" pointer present: no switch, no note, the Organic file never fetched."""
    g = out["be"]["guard"]
    assert {k: g[k] for k in ("sha", "n", "org", "sw")} == {"sha": RSF_BE_SHA, "n": 96, "org": [], "sw": 0}
    assert g["strip"] == OLD_BE_SHA and g["rsf"] > 0 and g["rsfh"] > 0      # ⚖️ 20 Nov: only the "ROAS so far" column ("—" on an old file)


def test_breakeven_switch_google_ads_view_is_todays_tab_plus_its_line(out):
    """src "p": the switch on top (Google Ads pressed: the default), its one line, then today's tab exactly — the same file without
    "src" rendered (the table, a day open, the names shown, 5 a page); the eCPM card says "(saare users)" (be_ecpm's read is every
    user's: not split), a day without one has no such title, a file without "ecs" none."""
    for g in out["paid"]["ga"]:
        assert g["pre"] == SW_P + '<p class="cpx-fn">' + NOTE_P + "</p>" and g["tail"] and g["sw"] == SW_ON_P
    e = out["paid"]["ecs"]
    assert e["d25"] == ["ROAS so far", "eCPM index (1 day = 100) (saare users)"] and e["d24"] == ["ROAS so far"]
    assert out["be"]["ec"]["title"] == "eCPM index (1 day = 100)"


def test_breakeven_switch_src_a_says_every_users_data_and_the_walks_progress(out):
    """src "a" (this app's Google Ads users not in from GA4 yet, the walk busy): the switch, the line under it with the paid walk's
    progress when "pw" has a real one ("next" past "from"), then today's tab (every user's); its Organic view says no file yet and
    fetches none."""
    a = out["paid"]["a"]
    assert a["sw"] == SW_ON_P and a["lines"][0] == ["vm", NOTE_A + " (14 Feb se pehle ke din padh liye)"]
    assert a["lines"][-1][1].startswith("Is app ka koi judge layak install din nahi")
    assert a["swo"] == SW_ON_O and a["org"] == [["fn", NOTE_O], ["note", NOTE_NO]] and not any(f.endswith("_o.json.gz") for f in a["loads"])


def test_breakeven_src_a_line_and_organic_note_follow_the_walks_state(out):
    """The build's "pw".st decides both views' words (review finding: "abhi aa raha hai" was said for every state, also where
    nothing is coming): busy — or no "pw" / no state the page knows — "abhi aa raha hai" (+ its progress date) and the Organic
    view's "abhi nahi bana … aane ke baad banega"; none / fail / off / cal: each its own reason, no date, and Organic "is build me
    nahi bana"; a src "p" file without an Organic file: "is build me nahi bana" (its Google Ads users' data is there)."""
    pw, pwo = out["paid"]["pw"], out["paid"]["pwo"]
    S, DEC, MAR = NOTE_A_ST, " (31 Dec 2025 se pehle ke din padh liye)", " (1 Mar se pehle ke din padh liye)"   # (another year: its year)
    #        none  busy, not past its start  none (junk next)  no st  not a dict  a list  busy  fail
    assert pw == [NOTE_A, NOTE_A, S["none"], NOTE_A, NOTE_A, NOTE_A, NOTE_A + DEC, S["fail"],
                  S["off"], S["cal"], S["none"], S["fail"], S["off"],          # (a date beside a state with nothing coming: not said)
                  NOTE_A + MAR, NOTE_A, NOTE_A, NOTE_A, NOTE_A, NOTE_A]           # unknown / hostile / inherited / a list / busy / case
    coming = [True, True, False, True, True, True, True, False, False, False, False, False, False, True, True, True, True, True, True]
    assert pwo == [[["fn", NOTE_O], ["note", NOTE_NO if c else NOTE_NB]] for c in coming]
    assert out["paid"]["pwp"] == [["fn", NOTE_O], ["note", NOTE_NB]]
    a = out["paid"]["ast"]                                                     # the tab's own render, Beta's file in each state
    assert a["busy"] == {"ga": ["vm", NOTE_A + " (14 Feb se pehle ke din padh liye)"], "org": [["fn", NOTE_O], ["note", NOTE_NO]], "loads": []}
    for st in ("none", "fail", "off", "cal"):
        assert a[st] == {"ga": ["vm", S[st]], "org": [["fn", NOTE_O], ["note", NOTE_NB]], "loads": []}, st


def test_breakeven_organic_loads_lazily_once_and_fills_its_slot(out):
    z = out["paid"]["lazy"]
    assert z["ga"] == [BE_A] and z["sw"] == SW_ON_P                                 # the Google Ads view: its own file only
    t = z["tap"]
    assert t["src"] == "o" and t["sw"] == SW_ON_O and t["wait"] == [["fn", NOTE_O], ["note", "⏳ Loading…"]]
    assert t["loads"] == [BE_A, BE_O] and t["urls"] == [BE_O + "?v=b00000a"]          # (the app file's version)
    assert z["loaded"] == {"table": True, "loads": [BE_A, BE_O]}
    assert z["back"] == {"src": "p", "table": True, "org": False} and z["again"] == 1   # back and forth: never fetched again
    r = out["paid"]["arrive"]                                                        # the app file, then its Organic file: the slot filled
    assert r == {"wait": [["note", "⏳ Loading…"]], "slot": True, "loads": [BE_A, BE_O]}


def test_breakeven_organic_failed_refused_and_missing_files(out):
    p = out["paid"]
    f = p["fail"]
    assert f["lines"] == [["fn", NOTE_O], ["note", "⚠️ Organic data load nahi hua. Try again"]] and f["retry"] == BE_O
    assert f["after"] == {"loads": [BE_O], "table": True}                             # Try again: its file again, then the table
    for k in ("key", "v", "days", "ages1", "agesd", "agesf", "ages0", "noages"):       # another key / v / no days / card ages not 0, 1 … up
        assert p["refused"][k] == "⚠️ Organic data load nahi hua. Try again", k
    for k in ("other", "path", "app", "none"):                                         # anything but its own name (or none): said, never fetched
        assert p["ptr"][k] == {"lines": [["fn", NOTE_O], ["note", NOTE_NB]], "loads": [], "o": None}, k   # (src "p": not "aane ke baad")


def test_breakeven_organic_day_table(out):
    """Every Organic install day, newest on top, 30 at a time, the answer first (owner's at-a-glance rule, as the Google Ads table:
    in view on a phone): Date | vs benchmark (the newest FINAL card day with a benchmark: the benchmark countries' per user ÷ their
    benchmark − 1, coloured by the % printed; "x% users: data kam" for the users outside them; no mark of two reads apart) |
    Revenue so far (total · the whole day's per user: the newest card day with a number, "day N tak", "not final" when it is not) |
    Organic users (null while not final: "—"); every "—" says why; under the table the card days defined (one footnote)."""
    t = out["paid"]["table"]
    assert [h[0] for h in t["head"]] == ["Date", "vs benchmark", "Revenue so far", "Organic users"] and all(h[1] for h in t["head"][1:])
    assert [r["d"] for r in t["rows"]] == ORG_DAYS[:30] and t["more"] and t["open"] == 0 and t["box"] == "cpx-x cpx-bex"
    assert t["more60"] == ORG_DAYS and t["dn"] == 60                                  # "Show 30 more": the rest (10 Jan last)
    assert t["sw"] == SW_ON_O and t["lines"] == [["fn", NOTE_O], ["fn", DAYS_FN], ["fn", ORG_FN]]
    rows, dl = {r["d"]: r for r in t["rows"]}, {d: (c, ti) for d, c, ti in t["dl"]}
    special = {"2026-03-28", "2026-03-27", "2026-03-25", "2026-03-15", "2026-03-10", "2026-03-26"}
    for d, r in rows.items():
        assert r["exp"] == "false" and len(r["cells"]) == 4 and r["cells"][0].startswith(str(int(d[8:])))
        if d in special:
            continue
        age = (date(2026, 3, 29) - date.fromisoformat(d)).days
        fin = [a for a in ORG_AG if a + 3 <= age]
        if not fin:                                                                    # nothing final yet: "—" + why, twice
            assert r["cells"][1:] == ["—", "—", "500"] and r["titles"] == [NOT_FINAL, NOT_FINAL] and dl[d] == (None, None)
            continue
        a = max(fin)
        assert r["cells"][1:] == ["+25%% vs B on day %d" % _olab(a), "%s · %s/user day %d tak" % (_usd(500 * _opu(a)), _pu(_opu(a)), _olab(a)), "500"], d
        assert dl[d][0] == "cpx-good"
    assert rows["2026-03-26"]["cells"][1:] == ["+25% vs B on day 1", "$24.68 · $0.020/user day 1 tak", "1,234"]
    assert rows["2026-03-28"]["cells"][1:] == ["—", "$9.00 · $0.018/user day 1 tak (not final)", "500"] and rows["2026-03-28"]["titles"] == [NOT_FINAL]
    r = rows["2026-03-27"]                                                              # its users not final yet (n null): "—" + why, never 0
    assert r["cells"][1:] == ["—", "—", "—"] and r["titles"] == [NOT_FINAL] * 3 and dl["2026-03-27"] == (None, None)
    r = rows["2026-03-25"]                                                              # 80 % of its users in the benchmark's countries, −25 %
    assert r["cells"][1:] == ["−25% vs B on day 2 20% users: data kam", "$12.00 · $0.024/user day 2 tak", "500"] and dl["2026-03-25"][0] == "cpx-bad"
    assert "benchmark aur % sirf un countries ke users se jinka is din tak benchmark bana — baaki users ka data kam" in r["titles"]
    assert dl["2026-03-25"][1] == "benchmark wali countries ke users ka per user $0.014 vs benchmark $0.019"
    r = rows["2026-03-15"]                                                              # an older file's "dr": no mark, its day as any other
    assert r["cells"][1:] == ["+25% vs B on day 7", "$22.00 · $0.044/user day 7 tak", "500"] and not any("farak" in t for t in r["titles"])
    assert rows["2026-03-10"]["cells"][1] == "—" and rows["2026-03-10"]["titles"] == [NO_BENCH]   # no benchmark at any day
    assert out["paid"]["long"] == ["26 Mar", "+25% vs B on day 1", "—", "1,234"]      # an array longer than the card ages: unknown (24 Mar's
    #                                                                                   trimmed ones read as the others: the loop above)
    k25, k26 = 1 / fxd(date(2026, 3, 25)), 1 / fxd(date(2026, 3, 26))                # the ₹ view: the day's own rate (beK)
    assert out["paid"]["k"]["d25"] == pytest.approx(k25) and out["paid"]["k"]["d26"] == pytest.approx(k26)
    assert out["paid"]["table_inr"] == [["2026-03-26", "₹%.1fk · ₹%.2f/user day 1 tak" % (24.68 * k26 / 1e3, 0.02 * k26)],
                                        ["2026-03-25", "₹%.1fk · ₹%.2f/user day 2 tak" % (12 * k25 / 1e3, 0.024 * k25)]] == [
        ["2026-03-26", "₹2.0k · ₹1.64/user day 1 tak"], ["2026-03-25", "₹1.0k · ₹2.03/user day 2 tak"]]


def test_breakeven_organic_words_its_own(out):
    """The Organic view's words (review findings): no mark of two reads apart (owner, 12 Dec 2026: "thik se proper permantant fix
    kro": the build takes a country's difference as it is), a row's day "day N tak" (never "by day N": the Google Ads table's
    words for another count), the card days defined once under the table (no "Day N =" in an open day: Day 30+ broke it)."""
    w = out["paid"]["owords"]
    assert w["n"] > 20 and w["bad"] == [] and w["tak"] > 0 and w["foot"] == 0


def test_breakeven_organic_day_opened_its_table_and_chart(out):
    """A tap opens the day under its row (its own cell across the 4 columns): one row per card day it has lived (Day 1, 2, 3, 4, 7,
    14, 30, 60 …), the answer first: % (the benchmark countries' per user ÷ their benchmark − 1, plain while not final) · Per user
    (THAT per user — the same country set as the % and the chart, "x% users: data kam" beside it; the whole day's is the row's) ·
    Benchmark per user · Revenue (total) — and days 1 … 14 drawn as the ROAS card: the benchmark countries' per user vs their
    benchmark (dashed, filled dots, ahead of a young day too), every value printed, hollow = not final; no 100 % line."""
    p = out["paid"]
    d = p["d25"]
    assert d["n"] == 1 and d["span"] == "4" and d["row"]["exp"] == "true" and d["h4"] == ["Revenue by day"]
    assert d["tbl"]["head"] == ["Day", "%", "Per user", "Benchmark per user", "Revenue (total)"]
    assert d["tbl"]["rows"] == [["Day 1", "−25%", "$0.012 20% users: data kam", "$0.016", "$10.00"], ["Day 2", "−25%", "$0.014 20% users: data kam", "$0.019", "$12.00"],
                                ["Day 3", "—", "—", "$0.022", "—"], ["Day 4", "—", "—", "$0.026", "—"]]       # (lived, not final: "—" + why)
    assert d["tbl"]["titles"].count(NOT_FINAL) == 6 and [x[1] for x in d["dl"]] == ["cpx-bad", "cpx-bad"]
    assert "benchmark wali countries ke users ka per user (poore din ka per user upar row me)" in d["tbl"]["titles"]   # (its header)
    s = d["svg"]
    assert s["view"] == "0 0 320 168" and s["title"] == ["Revenue per user"] and s["ax"] == ["1 day", "2 days", "3 days", "4 days", "7 days", "14 days"]
    assert [q["v"] for q in s["pt"]] == ["$0.012", "$0.014"] and [q["v"] for q in s["nt"]] == ["$0.016", "$0.019", "$0.022", "$0.026", "$0.035", "$0.058"]
    # one country set (review finding: the table printed the whole day's $0.020 / $0.024 while the % and the chart used $0.012 /
    # $0.014 — Day 2 above its benchmark, yet −25 %): the table's Per user IS the chart's line, below its benchmark as the % says
    assert [r[2].split()[0] for r in d["tbl"]["rows"][:2]] == [q["v"] for q in s["pt"]]
    for r in d["tbl"]["rows"][:2]:
        assert r[1].startswith("−") and float(r[2].split()[0][1:]) < float(r[3][1:])
    assert d["row"]["cells"][2] == "$12.00 · $0.024/user day 2 tak"                   # (the whole day's per user: the row's)
    assert s["paths"] == [["cpx-nl", 6], ["cpx-ln cpx-l2", 2]] and s["filled"] == 6 and not s["be1"] and not s["ch"]
    for q, b in zip(s["pt"], s["nt"]):                                                 # the lower one below its point, the higher above
        assert q["y"] > b["y"]
    assert d["dots"] == [[False, "20% users: data kam"]] * 2
    assert d["lines"] == [["fn", OPEN_FN]]                                             # (the days' own definition: under the table, once)
    i = p["d25i"]                                                                      # the ₹ view: every number at the day's own rate
    k = 1 / fxd(date(2026, 3, 25))
    assert i["tbl"]["rows"][0] == ["Day 1", "−25%", "₹%.2f 20%% users: data kam" % (0.012 * k), "₹%.2f" % (0.016 * k), "₹%d" % round(10 * k)]
    assert [q["v"] for q in i["svg"]["pt"]] == ["₹%.2f" % (0.012 * k), "₹%.2f" % (0.0144 * k)]
    assert [r[2].split()[0] for r in i["tbl"]["rows"][:2]] == [q["v"] for q in i["svg"]["pt"]]
    f = p["d15"]                                                                       # an older file's "dr": no mark
    assert f["lines"] == [["fn", OPEN_FN]] and f["row"]["cells"][1] == "+25% vs B on day 7"
    assert [r[0] for r in f["tbl"]["rows"]] == ["Day 1", "Day 2", "Day 3", "Day 4", "Day 7", "Day 14"] and f["tbl"]["rows"][5] == ["Day 14", "—", "—", "$0.058", "—"]
    assert [x[0] for x in f["dl"]] == ["+25%"] * 5 and {x[1] for x in f["dl"]} == {"cpx-good"}
    n = p["d28"]                                                                       # a number not final yet: said, plain %, hollow point
    assert n["tbl"]["rows"] == [["Day 1", "+20%", "$0.018 not final", "$0.015", "$9.00 not final"], ["Day 2", "—", "—", "$0.019", "—"]]
    assert n["dl"] == [["+20%", "cpx-flat", "benchmark wali countries ke users ka per user $0.018 vs benchmark $0.015 — abhi final nahi, isliye rang nahi"]]
    assert n["dots"] == [[True, None]]
    b = p["d10"]                                                                       # no benchmark (no set): "—" + why, its revenue; no chart
    assert [r[1:4] for r in b["tbl"]["rows"]] == [["—", "—", "—"]] * 6 and b["tbl"]["titles"].count(NO_BENCH) == 18 and b["svg"] is None
    assert [r[4] for r in b["tbl"]["rows"]] == [_usd(500 * _opu(a)) for a in (0, 1, 2, 3, 6, 13)]
    u = p["d27"]                                                                       # its users not final yet (n null): no weights — "abhi
    assert u["tbl"]["rows"] == [["Day %d" % (a + 1), "—", "—", "—", "—"] for a in (0, 1, 2)]   # final nahi", never "benchmark nahi bana"
    assert u["tbl"]["titles"].count(NOT_FINAL) == 12 and NO_BENCH not in u["tbl"]["titles"] and u["svg"] is None
    z = p["d29"]                                                                       # nothing yet: its benchmark ahead, no line of its own
    assert z["tbl"]["rows"] == [["Day 1", "—", "—", "$0.016", "—"]] and z["svg"]["pt"] == [] and z["dots"] == []
    j = p["j10"]                                                                       # an old day: the 30-day columns by their age
    assert [r[0] for r in j["tbl"]["rows"]] == ["Day 1", "Day 2", "Day 3", "Day 4", "Day 7", "Day 14", "Day 30", "Day 60"]
    assert j["tbl"]["rows"][6:] == [["Day 30", "+25%", "$0.14", "$0.11", "$70.00"], ["Day 60", "+25%", "$0.26", "$0.21", "$130"]]
    assert j["row"]["cells"][1:3] == ["+25% vs B on day 60", "$130 · $0.26/user day 60 tak"]


def test_breakeven_switch_taps_one_day_open_and_the_view_kept(out):
    """Taps through the screen's handler: one day open at a time (the same day again closes it; a non-date does nothing); the open day
    is the tab's — switching the view keeps it open where the other view has that day; a switch shows 30 again; the switch is the
    viewer's for the page's life (another app opens on its Chart tab; back on Breakeven: still Organic)."""
    t = out["paid"]["taps"]
    assert t[0] == {"open": "2026-03-25", "n": 1, "exp": ["2026-03-25"], "org": True}
    assert t[1] == {"open": "2026-03-15", "n": 1, "exp": ["2026-03-15"], "org": True}
    assert t[2] == {"open": None, "n": 0, "exp": [], "org": True} and t[3] == t[2]
    assert t[4] == {"open": "2026-03-25", "n": 1, "exp": ["2026-03-25"], "org": False, "src": "p", "ga": True}
    assert t[5] == {"open": "2026-03-25", "n": 1, "exp": ["2026-03-25"], "org": True, "src": "o"}
    assert t[6] == {"dn": 30, "src": "p"}
    k = out["paid"]["kept"]
    assert k["tab"] == "ch" and k["src"] == "o" and k["sw"] == SW_ON_O and k["lines"] == [["fn", NOTE_O], ["note", NOTE_NO]]


def test_breakeven_switch_never_moves_the_page(out):
    """Owner's rule (no page jump on taps): the tapped segment back where it was (keep(), 1280 and 375 px), the page's height held
    through the repaint; a tap on the segment already on (or a junk value) does nothing at all."""
    for w in ("375", "1280"):
        k = out["paid"]["keep"][w]
        assert k["dy"] == [120] and k["src"] == "o" and k["held"] == "900px" and k["sel"] == ['[data-cpx-besrc="o"]']
        assert k["same"] == {"dy": [], "sel": [], "html": True, "src": "o"}


def test_breakeven_switch_hostile_dev_phone_classes(out):
    p = out["paid"]
    h = p["hostile"]                                                                    # junk: "—" + why, a bad date dropped, nothing raw
    assert h["raw"] == [] and not h["esc"]                                              # (nothing of the file's text is ever printed)
    assert [r["d"] for r in h["rows"]] == ["2026-03-26", "2026-03-25"]
    assert h["rows"][0]["cells"] == ["26 Mar", "—", "—", "—"] and h["rows"][0]["titles"] == [NOT_FINAL, NOT_FINAL, "organic users ki ginti nahi aayi"]
    assert h["rows"][1]["cells"] == ["25 Mar", "+25% vs B on day 1", "$3.00 · — day 4 tak (not final)", "—"]   # (a value past its age 4: never read)
    assert h["d25"]["tbl"]["rows"] == [["Day 1", "+25%", "$0.10", "$0.080", "—"], ["Day 2", "—", "—", "$0.10", "$1.00"], ["Day 3", "—", "—", "—", "$2.00 not final"],
                                       ["Day 4", "—", "—", "$0.12", "$3.00 not final"]]
    assert [q["v"] for q in h["d25"]["svg"]["pt"]] == ["$0.10"]
    assert h["d26"][0] == ["note", "Is din ka koi number nahi aaya."]
    assert p["dev"] == {"html": "", "loads": [], "o": None, "of": None}                 # the developer copy: no Breakeven at all
    y = p["layout"]                                                                     # 375 px: as the Google Ads view (test_breakeven_fits_a_phone)
    assert y["same"] and y["sw"] and y["tables"] == ["cpx-x cpx-bex", "cpx-x"]
    assert y["bed"] == {"td": "TD", "cls": "cpx-bedc", "span": "4", "box": True} and y["head"] == 4 and set(y["cells"]) == {4}
    assert y["svgs"] == [["cpx-svg cpx-bes", "0 0 320 168", None, None, None]] and not y["style"] and y["widths"] == 0
    page = _page()
    css = page[page.index("/* ---- 📉 CPI vs eCPM (CPX)"):page.index("/* ---------- 👥 Audience")]
    assert ".cpx-besw{display:inline-flex;max-width:100%;" in css and "min-height:34px" in css   # the switch: never wider than the screen, a tap target
    assert '.cpx-besb[aria-pressed="true"]{background:linear-gradient(90deg,var(--blue2),var(--cyan2));color:#fff}' in css
    assert ".seg button.on{background:linear-gradient(90deg,var(--blue2),var(--cyan2));color:#fff}" in page   # (the page's own segment look)
    assert all(c.startswith("cpx-") for c in p["classes"]), p["classes"]
    for c in p["classes"]:
        if c.startswith("cpx-be"):
            assert "." + c in css, c
    assert p["dup_ids"] == [] and set(p["ids"]) <= {"cpx-bex", "cpx-bed", "cpx-beox"} and p["bad_words"] == []


def test_breakeven_switch_wiring_literals():
    src = _page()
    m = src[src.index("const CPX=(()=>{"):src.index("function renderCpx(){")]
    assert "let BOPEN=null, BUNC=false, BSRC='p';" in m and "'BSRC' in o" in m
    assert len(re.findall(r"BSRC=(?!=)", m)) == 3                                       # declared, the switch's tap, the test hook — never reset
    assert "const S=beSrc(F); if(!S) return beAds(r,F,P);" in m                         # no "src": today's tab, nothing else
    assert m.index("if((b=t.closest('[data-cpx-besrc]')))") < m.index("if(t.closest('.cpx-det')) return;")
    assert "keep(`[data-cpx-besrc=\"${k}\"]`" in m                                      # no page jump
    assert "a.org==='be_'+a.key+'_o.json.gz'" in m and "loadF(n,a.v," in m              # its own name, through the module's loader
    assert "o.push(beCard(x.card,x.ec,x.cw,x.ecs==='a'));" in m
    assert "BSRC==='o'?beOrg(r,F,S):beSrcN(F,S)+beAds(r,F,P)" in m                     # the Organic view knows the file's source + state
