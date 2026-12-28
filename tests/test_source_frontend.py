"""💰 Revenue by source — the page side. tests/source_frontend.js runs the SRC module of frontend/index.html for real (a node
vm, stub page helpers) on SYNTHETIC data made up there; checked here: no pointer = nothing, the lazy file, All apps (30 days
to yesterday, sorted by total, the All apps row and the %), a period tap (no jump), All time, a tap on an app row, one app
(tiles, a day not read yet, months newest first, Today / Yesterday rows, GA4 sampled ≈), the GA4 channels card from the
app's own file (loaded once), and the ₹ view. Skipped where node is not installed. No real data."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
PAGE = os.path.join(ROOT, "frontend", "index.html")


@pytest.fixture(scope="module")
def out():
    if NODE is None:
        pytest.skip("node is not installed")
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "source_frontend.js"), PAGE], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_no_errors(out):
    assert out["errors"] == []


def test_no_pointer_no_block_and_lazy_load(out):
    assert out["no_pointer"] == ""
    assert "load ho raha hai" in out["loading"]
    assert out["loads1"] == ["source.json.gz?v=abc"]


def test_all_apps_30_days(out):
    s = out["all"]
    # 30 days to yesterday: Alpha 29 read days (one not read) × 20 = $580; Beta 30 × 2 = $60; All apps $640
    assert "All apps $640 $320 50% $145 23% $146 23% $29 4.5%" in s, s
    assert s.index("Alpha App") < s.index("Beta App")
    assert "Alpha App · 1 din baaki ≈ $580 $290 50% $145 25% $116 20% $29 5.0%" in s
    assert "1 app ki purani history abhi aa rahi hai" in s
    assert "Paid = Cross-network" in s and "Notification = Mobile Push Notifications" in s


def test_period_tap_and_all_time(out):
    assert "All apps $22 $11 50% $5.0 23% $5.0 23% $1.0 4.5%" in out["yday"]
    assert out["scroll_after_tap"] == 0
    assert "poori history" in out["all_time"] and "All apps $860 $430" in out["all_time"]
    assert out["appset"] == ["Alpha App"]


def test_one_app(out):
    s = out["app"]
    assert "Total $580 5,800 sessions" in s and "Notification $145 25%" in s
    assert "Is period ke 1 din ka data abhi aa raha hai" in s
    assert s.index("Oct 2026 so far") < s.index("Sep 2026", s.index("Month by month"))
    assert "Today so far $20 $10" in s and "Yesterday ≈ $20 $10" in s
    assert "≈" in out["app_html"]
    assert "Channels load ho rahe hain" in out["app_loading_channels"]
    assert out["loads2"].count("source_000000000001.json.gz?v=a1") == 1
    g = s[s.index("GA4 channels"):s.index("Month by month")]
    assert "Total 5,800 $580" in g
    assert g.index("Cross-network Paid") < g.index("Mobile Push Notifications Notification") < g.index("Direct Organic")


def test_direct_by_the_users_first_channel(out):
    """Under Direct: the users Google Ads first brought and the rest (the file's "dg"); they add up to the Direct row —
    with the days GA4 has not told yet on a line of their own, the share then being that of the other days —, their % are
    of the whole table as every row's; no "dg" in the file: no lines, no note."""
    assert out["dg_none"] is False and out["dg_rows"] == 2
    note = "Google Ads users = jinhe sabse pehle Google Ads laya tha."
    s = out["dg"]                                          # 29 read days: Direct 1,160 sessions, $116
    assert "Direct Organic 1,160 20% $116 20% ↳ Google Ads users 75% of Direct 870 15% $87 15% " \
           "↳ Other users 25% of Direct 290 5.0% $29 5.0% (other) Other" in s and note in s
    w = out["dg_wait"]                                     # two of them not told yet: 80 sessions, $8
    assert "Direct Organic 1,160 20% $116 20% ↳ Google Ads users 75% of Direct (27 din) 810 14% $81 14% " \
           "↳ Other users 25% of Direct (27 din) 270 4.7% $27 4.7% ↳ ⏳ 2 din baaki 1–2 din me aayega 80 1.4% $8.0 1.4% (other)" in w
    u = out["dg_unread"]
    assert "$116 20% ↳ ⏳ 29 din baaki 1–2 din me aayega 1,160 20% $116 20% (other)" in u and "Google Ads users 7" not in u
    assert "↳ Google Ads users 100% of Direct 1,160 20% $116 20% ↳ Other users 0% of Direct 0 0% $0 0%" in out["dg_all_ads"]
    assert "Direct Organic 0 0% $4.0 0.9% ↳ Google Ads users 75% of Direct 0 0% $3.0 0.6% ↳ Other users 25% of Direct " \
           "0 0% $1.0 0.2%" in out["dg_no_session"]
    assert "↳ Google Ads users 75% of Direct 870 15% ₹7,656 15% ↳ Other users 25% of Direct 290 5.0% ₹2,552 5.0%" in out["dg_inr"]
    assert "Direct Organic 40 20% $4.0 20% ↳ Google Ads users 75% of Direct 30 15% $3.0 15%" in out["dg_yday"]
    assert "Direct Organic 1,560 20% $192 20% ↳ Google Ads users 75% of Direct 1,170 15% $144 15% " \
           "↳ Other users 25% of Direct 390 5.0% $48 5.0%" in out["dg_rate"]      # 9 days × 2 + 30 × 1, as the Direct row


def test_rupee_view(out):
    assert "Total ₹51,040" in out["app_inr"]


def test_custom_dates(out):
    # the period buttons end with This year · Last year · All time + Custom; Custom shows from / to bounded by the first
    # day … today. This year (28 Dec 2026) = every day here (the data starts 22 Sep 2026): All time's rows; Last year ended
    # before it: no amount at all — where the data starts, never "$0"
    rows = lambda s: s[s.index("›") + 1:]
    assert rows(out["per_year"]) == rows(out["per_all"]) and "22 Sep 26 – 31 Oct 26" in out["per_year"]
    assert out["per_on"] and rows(out["per_lastyear"]).strip() == "Is period me data nahi — 22 Sep 26 se hai."
    assert "Is period me data nahi — 22 Sep 26 se hai." in out["app_lastyear"] and "GA4 channels" not in out["app_lastyear"]
    assert "Month by month" in out["app_lastyear"]
    for k in ("per_today", "app_today"):                      # today's row is not here yet: no "… se hai"
        assert "Is period me data nahi." in out[k] and "se hai." not in out[k].split("Is period me data nahi")[1][:20]
    assert "This year ke liye har din ka data load ho raha hai…" in out["x_year_loading"]
    assert rows(out["x_year"]) == rows(out["x_cus_wide"]).replace(" From To", "", 1)
    assert rows(out["x_lastyear"]).strip() == "Is period me data nahi — 22 Sep 26 se hai."
    h = out["cus_html"]
    assert 'data-src-per="all"' in h and 'data-src-per="cus" aria-pressed="true"' in h
    assert 'data-src-pf="1" value="2026-09-22" min="2026-09-22" max="2026-10-31"' in h
    # 10 Oct → 1 Oct (reversed: swapped) = 1–10 Oct: Alpha 10 × $20, Beta 10 × $2; the input stays in place
    assert "1 Oct 26 – 10 Oct 26" in out["cus"] and "All apps $220 $110 50%" in out["cus"]
    assert out["cus_scroll"] == 0


def test_ga4_vs_admob_and_the_first_zero_months(out):
    # Gamma: Jul–Sep (the last 3 complete months; Oct is the current one, Jun is older) GA4 $368 vs AdMob $184
    assert out["adm"]["n"] == 3 and out["adm"]["from"] == "2026-07" and out["adm"]["to"] == "2026-09"
    assert abs(out["adm"]["r"] - 2.0) < 1e-9 and out["adm_a"] is None        # Alpha: no AdMob months → no check
    assert out["adm_old"] is None              # the last 3 months hold $60 of AdMob: an older big month is never used
    s = out["all_adm"]
    assert "Gamma App ⚠️ GA4 2.0× AdMob" in s and "Alpha App ⚠️" not in s
    assert "GA4 n× AdMob = us app ki GA4 kamai" in s
    c = out["app_c"]
    assert "AdMob se milaan: Jul 2026 – Sep 2026: GA4 $368 · AdMob $184 — is app ki GA4 kamai AdMob ki 2.00× hai" in c
    # Mar–May 2026 earned $0 in GA4: one line under the months, not three rows
    assert "Mar 2026 – May 2026 · 3 mahine GA4 me kamai $0 (kamai Jun 2026 se shuru)" in c
    assert "Apr 2026 $0" not in c and "Jun 2026 $120" in c


def test_countries_source_view(out):
    """🌍 💰 Source (owner, 3 Nov 2026): the period's GA4 revenue per country by group, All countries first, the named
    countries biggest first, GA4's "(other)" and unknown rows last with the "(other)" share said; Custom summed from the
    days file (loaded only then), reversed dates swapped, days not read counted, the inputs kept in place."""
    assert "load ho raha hai" in out["x_loading"]
    s = out["x_cty"]
    assert "Revenue by source · countries 1 Oct 26 – 30 Oct 26" in s
    assert "🌍 All countries $69 $36 52% $15 22% $7.8 11%" in s
    assert s.index("[XA] Name-XA $53") < s.index("[XB] Name-XB $7.5") < s.index("GA4 ne country nahi batayi $9.0") \
        < s.index("Country pata nahi $0.30")
    assert "13% kamai GA4 ne \"(other)\" / bina country ke di" in s and "Purani history abhi aa rahi hai" in s
    assert "🌍 All countries $70 $40 57%" in out["x_all"] and "Is period ke 2 din ka data abhi aa raha hai" in out["x_all"]
    assert "Custom ke liye har din ka data load ho raha hai" in out["x_cus_loading"]
    c = out["x_cus"]
    assert "30 Sep 26 – 10 Oct 26" in c and "🌍 All countries $22 $13 60%" in c         # 30 Sep … 10 Oct: XA + XB, 11 days
    assert "Is period ke" not in c                                                          # every day of it read
    assert out["x_scroll"] == 0
    w = out["x_cus_wide"]                                  # 1 Jan … 31 Dec picked: the app's own 22 Sep … 31 Oct
    assert "22 Sep 26 – 31 Oct 26" in w and "Is period ke 2 din ka data abhi aa raha hai" in w     # 28, 29 Oct not read
    assert "Source data abhi nahi bana" in out["x_off"] and "load ho raha hai" not in out["x_off"]
    assert out["loads_x"][:2] == ["source_cc_000000000001.json.gz?v=c1", "source_ccd_000000000001.json.gz?v=d1"]


def test_devices_source_view(out):
    """📱 💰 Source: whole windows only (the file's own: 30 days, All time here), the phone's brand + marketing name with
    its model code, GA4's "(other)" row last with its share."""
    s = out["x_dev"]
    assert "Revenue by source · phones 1 Oct 26 – 30 Oct 26" in s
    assert 'data-srcx-win="30"' in out["x_dev_html"] and 'data-srcx-win="all"' in out["x_dev_html"]
    assert 'data-srcx-win="lm"' not in out["x_dev_html"]
    assert "📱 All phones $7.5" in s
    assert s.index("XBrand Phone One XP-1 $5.0") < s.index("XP-2 $2.0") < s.index("GA4 ne phone nahi bataya $0.50")
    assert "6.7% kamai GA4 ne \"(other)\" / bina phone ke di" in s
    a = out["x_dev_all"]
    assert "1 Jan 26 – 30 Oct 26" in a and a.index("XP-2 $20") < a.index("XBrand Phone One XP-1 $12")
