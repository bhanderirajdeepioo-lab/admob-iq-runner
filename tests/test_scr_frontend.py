"""🖼️ Screens tab — the page side (owner, 4 Nov 2026: "per app, per Activity: visits, the ad impressions against them, the
ratio — a NEW tab"). tests/scr_frontend.js runs the SCR module of frontend/index.html for real (a node vm, stub page
helpers) on SYNTHETIC files in the shape of admob_iq/screens_build.py's; checked here: the picker (every standard key incl.
the month keys and Custom → its GA4 dates; N days end at the last final day; Today / Yesterday not final), the period's
normal (the max(28, length) final days before it), the score muted under 7 final days and "—" for All time, the sums that
skip a day whose grain lacks the row's quantity, the coverage strip (N / M apps whole per piece from the day-state
strings, the apps not whole with why), the status words → chips and the Worse-first order, All apps and the app page
(+ every drill-down section and fold) for a normal app, an app whose ads by screen are sampled, an app with screen-only
days, an app with no AdMob placements and an app with no days yet, a hostile class name escaped, the 90 % split + Show
more, the Copy report helper's paths, the period saved per viewer (bad keys ignored, a throwing localStorage harmless),
the chart's model and its printed labels, keep() (no page jump: the height held through the repaint itself), the
drill-down tied to its app, "Details ▸" going to the drill-down, late files redrawing only their own slots with the scroll
boxes kept, whole months from the build's month sums (ver_m / cc_m), labels in simple English (hints stay Hinglish), the
status sort's direction, the report's Copy control holding its place while its files load (Try again on a failed load),
All apps' period sums / coverage strip kept per (build, period) with no date string per day, a day whose store file
could not be read ("x": store file unreadable), a day that is not whole never read as "GA4 sampled" (one GA4 was never
asked about, one not read yet), the build's why shown whole and escaped, all formats because GA4 gave no screen ×
format split (allf 2: its note with the measured full-screen share), a row under 1 % of the app's ads of its kind
showing no score (and a "Too few ads" row never in Needs attention), Ads / user per user per day from file 2 (⏳ until
it is here — the app page asks for it at once — its failed load "—" + Try again, its late arrival redrawing the tiles and
the table; the Screens column: Σ ads ÷ Σ the screen's daily users on the final days with users, never the mean of the
daily ratios; "—" + why for an aggregate row, Today / Yesterday and no whole users day; the tooltips, the sort; the app
tile: inline + full-screen ÷ the app's daily users, "Format not recorded" left out, its parts adding up; Users who saw
ads in the drill-down: Σ ÷ Σ, ⏳ while scr_l loads, why when none), the tiles' 1180 px rule, and the wiring into the page
(gated on DATA.scr); the time columns after Ads / user (Time / view, Time / user / day, Ads / min: Σ ÷ Σ on their own days,
a day with views but no engagement left out, an aggregate row's "—" for users, ⏳ / "—" while file 2 loads, the format, the
details tiles). Status v2 (owner, 6–7 Nov 2026): Imp / user / day — the Screens table's 10 columns on one day set (the
chain Views / user / day × Time / view × Ads / min ÷ 60 holds exactly), the aggregates pinned with their share of the
screen ads, Today / Yesterday "—" + the ads so far ⏳, the Full-screen table per app user (5 columns), the App total block
from scr_all alone (its parts adding up, copy days left out), All apps from scr_all's "au" (a data N/A's score muted, "Worse
(AdMob)"), Needs attention one line per cause with ≈ Σ impact, the details (Ads / 100, reach, the parts, the chart per
user), v 3 files only (an older file refused visibly). The column order (owner: users, then screen views, then the ads): every
table's headers on every period and file state, each cell read by the header it sits under (bound to the row's own number
for that key), every sort header sorting its own column, the App total's rows, the users tile first in the details.
v 4 (owner, 8 Nov 2026: "Naya logic banao"): the one table of Firebase's numbers (Users of the period, Views, Time / user,
Ads, Revenue, its share) with the AdMob full-screen rows and the total, the signals card and cells, a Custom range and a
sampled month saying why, the sort, the period's report (English, no money), All apps (Users, Views, Ads, Revenue,
signals), the old status words gone from the page; the review's cases (a stopped and a retired full-screen trigger, an
app without AdMob full-screen rows, a failed v 4 build, another currency, GA4's grouped row, no ads-by-screen day, GA4's
net negative, the counts not judged, no final day, the unit mix's days, the developer's copy: every "—" with its why);
the second review's (a final month with no ads-by-screen day naming what WAS judged, 🔻's "—" by its days with users,
the Ads "—"'s cause from the period's own days, All apps before an app's first day, the keep rule's pending days and its
28-day edge, a failed v 4 on Custom, two ad screens as rows); the third review's (a null 💡 = no screen judged, whatever the
days' ads by screen, a full-screen 🔻 listed beside them, the card's tag, a full-screen row with no AdMob day, the store's
unreadable days, the partial Ads note, All apps' Users "—" and a Custom range before an app's first day, the report's
kinds). Skipped where node is not installed. No real data."""
import html
import json
import math
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
PAGE = os.path.join(ROOT, "frontend", "index.html")


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def out():
    if NODE is None:
        pytest.skip("node is not installed")
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "scr_frontend.js"), PAGE],
                       check=True, capture_output=True, text=True, timeout=120)
    rep = json.loads(r.stdout)
    assert not rep["errors"], rep["errors"]
    return rep["out"]


def test_pointer_and_lazy_load(out):
    assert out["no_ptr"] and out["bad_file"] and out["no_apps"] and out["no_ptr_note"]
    assert out["v1_all"]                                                             # a v 1 file (ads / 100): refused, Try again
    assert out["loading"] and out["fail_html"] and out["loads_all"] == 2          # a failed load shows Try again; the tap loads again
    assert out["reload_no_loading"] and out["reload_quiet"] == 4                   # a new build: the older data stays on screen
    assert out["ready"]


def test_picker_dates(out):
    r = out["rng"]
    assert r["today"] == ["2026-03-30", "2026-03-30"] and r["yday"] == ["2026-03-29", "2026-03-29"]
    assert r["7"] == ["2026-03-22", "2026-03-28"] and r["30"] == ["2026-02-27", "2026-03-28"]          # N days end at ft
    assert r["60"] == ["2026-01-28", "2026-03-28"] and r["90"] == ["2025-12-29", "2026-03-28"]
    assert r["tm"] == ["2026-03-01", "2026-03-30"] and r["lm"] == ["2026-02-01", "2026-02-28"]
    assert r["mon_feb"] == ["2026-02-01", "2026-02-28"] and r["mon_mar"] == ["2026-03-01", "2026-03-30"]
    assert r["all"] == ["2026-01-01", "2026-03-30"]
    assert r["year"] == ["2026-01-01", "2026-03-30"] and r["lastyear"] == ["2025-01-01", "2025-12-31"]
    assert r["cus"] == ["2026-03-10", "2026-03-20"]                                 # swapped when reversed
    assert r["cus_clamp"] == ["2026-01-01", "2026-03-30"] and r["cus_empty"] == ["2026-01-01", "2026-03-30"]   # inside [d0, td]
    assert r["bogus"] == r["30"]
    assert out["notfinal"] == {"today": True, "yday": True, "tm": True, "7": False, "30": False}


def test_period_normal_and_muted_score(out):
    n = out["norm"]
    assert n["d7"] == ["2026-02-22", "2026-03-21"]                                   # 28 final days before 7 days
    assert n["d30"] == ["2026-01-28", "2026-02-26"]                                  # max(28, 30) = 30
    assert n["d60"] == ["2025-11-29", "2026-01-27"]
    assert n["today"] == ["2026-03-01", "2026-03-28"]                                # a not-final period: ending ft
    m = out["muted"]
    assert m["today"]["muted"] and m["today"]["fin"] == 0
    assert not m["d7"]["muted"] and m["d7"]["fin"] == 7 and m["d7"]["score"] == 100
    assert m["short"]["muted"] and m["short"]["fin"] == 4
    assert m["all"]["score"] is None                                                 # All time: no normal


def test_sums_skip_days_without_the_quantity(out):
    # Gamma: every 3rd day GA4 gave the screen without the format → no inline ads that day; visits still counted beside
    assert out["sum_c"] == [10000, 1000, 20, 30, 30, 15000, 10]
    assert out["sum_sampled"] == [None, None, 0, None, 32145]                        # sampled every day: unknown, never 0
    assert out["sum_fs"][2] == 30 and out["sum_fs"][1] == 1200                       # triggers (from the unit read) whole


def test_coverage_strip(out):
    want = [["v", 5, 6], ["a", 4, 6], ["m", 5, 6], ["w", 5, 6], ["r", 3, 6], ["c", 3, 6], ["n", 4, 6], ["k", 5, 6],
            ["e", 4, 6], ["u", 4, 6], ["s", 5, 6], ["x", 5, 6]]                     # (u: Alpha's users who saw ads sampled 26 Mar)
    assert out["cov"] == want and out["cov_fn"] == want                              # the hidden app is not counted
    ids = [x[0] for x in out["cov_list"]]
    assert ids == ["ca-app-pub-0000000000000000~22", "ca-app-pub-0000000000000000~23", "ca-app-pub-0000000000000000~25"]
    assert out["cov_list"][0][1] == "GA4 sampled 30 din"
    assert out["cov_list"][1][1] == "history 2 Mar 2026 se (bhar rahi hai) · 3 din abhi padhe nahi"
    assert out["cov_list"][2][1] == "abhi koi din nahi padha"


def test_app_pages_render_for_every_kind_of_app(out):
    p = out["pages"]
    keys = {"a": "a00000000001", "b": "a00000000002", "c": "a00000000003", "d": "a00000000004", "h": "a00000000006"}
    for k, key in keys.items():
        assert not p[k]["errors"] and p[k]["n_sections"] == 40 and not p[k]["empty"], k
        assert p[k]["loaded"][:2] == ["scr_%s.json.gz" % key, "scr_l_%s.json.gz" % key]      # file 2, then its layers
    assert p["e"]["empty"] and out["empty_msg"] == "28 Mar 2026 tak"                 # no days yet: says so
    assert p["a"]["rows"] == [0, 1, 6, 7, 3, 5]          # v 4: by revenue — screens and full-screen rows, a row's details
    assert p["b"]["ok_all"] and not p["a"]["ok_all"]     # no signal in the period: "✅ Is period me koi signal nahi"
    assert not p["d"]["ok_all"]                          # (Delta: ⚠️ / 🔻 not judged — never that ✅)
    assert out["hidden_page"]


def test_app_page_parts(out):
    a = out["a_page"]
    # v 4: the crumb, the period, the signals card, the table — no App total block, no Screens / Full-screen switch
    assert a["crumb"] and a["period"] and a["cus_row"] and a["how"] and not a["total"] and not a["mini"] and not a["seg"]
    assert a["editor"] and a["title"] and a["unjudged"] == 0                         # "Activity" dropped, the full class on hover
    assert a["folds"] == ["src", "cov", "rep", "how"]
    assert a["cov_fold"] and a["rep_fold"] and a["src_fold"] and a["notes"]
    assert a["chips"] == ["today", "yday", "7", "tm", "lm", "30", "60", "90", "year", "lastyear", "all", "cus", "mon:2026-01", "mon:2026-02", "mon:2026-03"]
    assert a["mover"] == [["mon:2026-01", "false", False, "‹"], ["mon:2026-02", "false", False, "Feb 2026"], ["mon:2026-03", "false", False, "›"]]



def test_drill_down_sections(out):
    x = out["alpha"]
    assert not x["ov_terms"] and x["ov_months"] == [["Mar 2026", 30], ["Feb 2026", 28], ["Jan 2026", 31]]   # (no old cause)
    assert x["ov_days"] == 89 and x["ov_first_day"] == "30 Mar 2026"               # full history, newest first
    assert x["un"] == ["unit_a"] and x["un_fs"] == ["unit_b"] and x["un_cz"] is None   # the period's units (v 4: no old cause)
    assert "<td>3,000</td><td>62.5%</td><td>2,000 <small>pehle 2,000</small></td><td>90.0% <small>90.0%</small></td>" in x["un_row"]
    assert x["ver"] and x["ver_same"] == ["11.0", "12.0", "−8%"]
    assert x["cc"] == [["[XA] Name XA", "16,800", "1,960", "11.7"], ["[XB] Name XB", "8,400", "560", "6.7"]]   # the edge month's shard
    assert x["cc_notes"] == [True, True]                                             # a too-big / failed month says so
    assert x["nvr"][:2] == [["Returning", "23,145", "2,400"], ["New", "9,000", "900"]]
    # Users who saw ads = Σ the screen's users who saw ads ÷ Σ its users, over the days both users reads are whole (the
    # sampled 26 Mar left out) — never the mean of the daily ratios (both vary by day); an aggregate row: "—" and why
    ek = [k for k in K30 if k != 84]
    sa, sv = sum(600 - 40 * (k % 3) for k in ek), sum(800 + 50 * (k % 5) for k in ek)
    pct = lambda v: "%.1f%%" % (_jr(v * 1000) / 10.0)
    assert pct(sa / float(sv)) != pct(sum((600 - 40 * (k % 3)) / float(800 + 50 * (k % 5)) for k in ek) / len(ek))
    assert x["eng"] == [["Time / view", "28s"], ["Time / user / day", "38s"], ["Ads / min", "0.23"], ["Clicks", "90"], ["Exposure per view", "0.04 s"],
                        ["Users who saw ads", pct(sa / float(sv))], ["Sessions", "27,000"]]
    tt = ("us screen ke ad dekhne wale users ka har din ka jod ÷ us screen ke users ka har din ka jod (GA4 me user sirf ek "
          "din aur ek screen ke andar unique) · sirf wo din jin me dono users reads whole aaye")
    assert x["eng_users"] == [[tt, pct(sa / float(sv)), "Σ ÷ Σ (har din ke users ka jod) · 29/30 days"], [None, "—", AGGW]]
    assert x["x"] and x["rep"] and x["rep_none"]
    assert "scr_c_a00000000001_202603.json.gz" in out["shard_loads"]               # only the partial edge month
    assert out["delta"] == {"un_noplace": True, "eng_noclick": True, "dq": True, "cov_exposure": True}
    assert out["gamma"]["un_split"] and out["gamma"]["ov_why"] and out["beta"]["tbl_null"]
    assert out["phone_push"] == ["scr-dd"] and out["open_after"] == 1 and out["closed"] is None


def test_labels_are_simple_english():
    # owner rule: table headers, headings, chips and buttons in simple English; the faint hints / why lines stay Hinglish
    p = _page()
    m = p[p.index("const SCR=(()=>{"):p.index("function renderScreens(){")]
    for old in ("Badlav ka hissa", "Pehla kharab din", "Status window ke units", "Is period me · version-wise",
                "Har version · poori life", "Same din", "(yahan)", "Unit ke ads me hissa", "28 din pehle",
                "AdMob me nahi mila", "} se ${h.done", "fdy(x.d0)} se", "+' se'", "'abhi nahi'", "din</small>", "din)</small>",
                "${p.nv} din", "/${p.nd} din"):
        assert old not in m, old
    # short cell / count labels in English too ("N days", "from <date>"); faint hints and why-lines stay Hinglish
    for sm in re.findall(r"<small(?![^>]*sc-faint)[^>]*>([^<]*)</small>", m):
        assert not re.search(r"(?:\}|\d)\s*din\b|\}\s*se\b|nahi mila", sm), sm
    labels = re.findall(r"<th[^>]*>(.*?)</th>|<h[34][^>]*>(.*?)</h[34]>|<button[^>]*>([^<]*)</button>", m)
    assert len(labels) > 60
    for lab in ("".join(x) for x in labels):
        assert not re.search(r"\b(?:ka|ke|ki|me|din|pehle|hissa|yahan|nahi|har|poori|wala|wale)\b",
                             re.sub(r"<small[^>]*>.*?</small>|\$\{[^}]*\}", "", lab)), lab


def test_rendered_labels(out):
    assert out["labels"] == {"terms": False, "un": True, "cz": False, "ver": True}   # (the old cause tables: gone)
    # the short cell labels: the History column, the crumb, the days a number stands on, a unit AdMob does not have
    assert sorted(out["all_hist"]) == sorted(["from 1 Jan 2026 ✓"] * 5 + ["from 20 Mar 2026 ⏳"])   # (v 4: by revenue)
    assert out["a_page"]["crumb"]                                                    # "history from 1 Jan 2026"
    assert out["gamma"]["month_days"] == []                                          # no users: no per-user month numbers
    assert out["not_in_admob"] == "<small>Not in AdMob</small>"


def test_phone_tiles_wrap_into_two_columns():
    # ≤ 480 px: the KPI tiles in a 2-column grid (all in view, no sideways scroll; the app's five: Status across both
    # columns); wider phones / desktop unchanged (the app's own row: five columns)
    p = _page()
    css = p[p.index("/* ---------- 🖼️ Screens"):p.index("/* ---------- 👥 Audience")]
    assert ".sc-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:0 0 14px}" in css
    assert ".sc-tiles.sc-five{grid-template-columns:repeat(5,minmax(0,1fr))}" in css
    i760, i480 = css.index("@media (max-width:760px){"), css.index("@media (max-width:480px){")
    assert i480 > i760                                                               # after the 760 px rules: it wins
    rule = css[i480:css.index("}}", i480) + 2]
    assert ".sc-tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;overflow-x:visible}" in rule
    assert ".sc-tiles.sc-five{grid-template-columns:repeat(2,minmax(0,1fr))}.sc-five .sc-kst{grid-column:1/-1}" in rule
    assert ".sc-k{min-width:0;max-width:none}" in rule
    # 761–1180 px (five tiles under ~175 px wrap their labels / the Status value): the app's five tiles in three columns,
    # Status across the last two — a rule BEFORE the 760 / 480 px ones with the same selectors (same specificity), so
    # those still win at their widths (375 / 480 / 1280 px unchanged)
    i1180 = css.index("@media (max-width:1180px){")
    assert i1180 < i760 < i480 and css.count("@media (max-width:1180px){") == 1
    assert css[i1180:css.index("}}", i1180) + 2] == ("@media (max-width:1180px){\n  .sc-tiles.sc-five{grid-template-columns:"
                                                     "repeat(3,minmax(0,1fr))}.sc-five .sc-kst{grid-column:span 2}}")


def _jr(v):
    """JS Math.round."""
    return math.floor(v + 0.5)


def _p2(v):
    """The page's PU under 10: two places (JS Math.round)."""
    return "%.2f" % (_jr(v * 100) / 100.0)


def _p3(v):
    """The page's PQ under 1 (an Imp / user / day number, as the build's _q): three places (JS Math.round)."""
    return "%.3f" % (_jr(v * 1000) / 1000.0)


def _p1(v):
    """The page's P1: a share as "12.3%" (JS Math.round)."""
    return "%.1f%%" % (_jr(v * 1000) / 10.0)


def _pct(v):
    """The page's PCT: a percent (already × 100) — one place under 10, else whole ("8.0%", "11%")."""
    return "%.1f%%" % (_jr(v * 10) / 10.0) if abs(v) < 10 else "{:,}%".format(_jr(v))


def _pi(v):
    """The page's PI: a rate (a fraction) as a whole percent ("90%")."""
    return "%d%%" % _jr(v * 100)


# the harness's made-up Alpha (tests/scr_frontend.js): day k from 1 Jan 2026, ft = day 86 (28 Mar), its 30 days = 57 … 86;
# file 2's users vary by day (none every 10th day, none after ft) — so Σ ÷ Σ and the mean of the daily ratios differ
K30 = range(57, 87)
U_DAYS = [k for k in K30 if k % 10 != 5]
A_MAIN = lambda k: _jr((1000 + k) * (0.08 if k >= 79 else 0.12))                   # Main's inline ads a day
U_MAIN, U_EDIT, AU = (lambda k: 500 + 100 * (k % 7)), (lambda k: 200 + 30 * (k % 4)), (lambda k: 400 + 60 * (k % 6))
KN30 = range(27, 57)                                                                # the 30 days' normal (the 30 final days before)


def _app_u(ks):
    """Alpha's App total by hand over days ks: GA4's inline (Main + 88 more a day) + full-screen (65) + not recorded (120
    every 4th day, left out on its copy day 60) ÷ the app's daily users → (imp / user, inline, full, not recorded)."""
    il, fl = sum(A_MAIN(k) + 88 for k in ks), 65 * len(ks)
    ns, u = sum(120 for k in ks if k % 4 == 0 and k != 60), float(sum(AU(k) for k in ks))
    return (il + fl + ns) / u, il / u, fl / u, ns / u
AGGW = "screens ke users jode nahi ja sakte (GA4 user sirf ek screen aur ek din ke andar unique)"
NFW = "Today / Yesterday: daily users ~2 din baad aate hain — imp / user nahi; ads ⏳ abhi badhenge"


def test_users_who_saw_ads_waits_for_its_file_and_says_why(out):
    # scr_l on its way: ⏳ "aa raha hai…" (never a reason); an aggregate row: "—" and why at once; a day whose users who
    # saw ads GA4 sampled; a day GA4 gave them for the app only (not per screen)
    assert out["eng_wait"] == [["⏳", "aa raha hai…"], ["—", AGGW]]
    assert out["eng_none"] == [["—", "GA4 sampled 1 din"], ["—", "GA4 ne ad dekhne wale users screen-wise nahi diye"]]


def test_a_section_needing_both_files_shows_a_failed_file_2(out):
    g = out["gate"]
    for s in ("ver", "nvr", "x"):                                                    # file 2 failed, scr_l here
        assert g[s] == ["scr_a00000000001.json.gz", False, False], s                 # Try again, never "Loading" for good
    assert g["cc"] == [None, False, True]                                            # scr_l only: drawn
    assert g["ver_loading"] == [None, True, False]                                   # file 2 still on its way
    assert g["nvr_l_err"] == ["scr_l_a00000000001.json.gz", False, False]


def test_report_copy_control_keeps_its_place_while_loading(out):
    # v 4: the report is the picked period's signals from file 2 alone (the row's own in its details, the app's in the
    # fold): before file 2 the same disabled Copy button + reserved line; its failed load: the error + Try again
    r = out["rep"]
    head = ('<div class="sc-copy"><button type="button" class="sc-back" data-sc-copy="row"%s>%s</button>'
            '<span class="sc-cpl" id="sc-cpl-row" aria-live="polite">%s</span></div>')
    assert r["ready_head"] == head % ("", "📋 Copy report", "5 lines")
    assert r["l_loading"].startswith(r["ready_head"]) and r["l_err"].startswith(r["ready_head"])   # scr_l is not needed
    assert r["f2_loading"] == head % (" disabled", "Loading data…", "")
    assert 'data-sc-retry="scr_a00000000001.json.gz">Try again</button>' in r["f2_err"] and "data-sc-copy" not in r["f2_err"]
    for k in ("fold_loading", "fold_err"):
        assert 'data-sc-copy="app">📋 Copy report</button>' in r[k] and "Screens report — Alpha App" in r[k], k
    assert "Is app ki detail file is build me nahi bani." in r["nofile"] and r["after"]


def test_all_apps_sums_are_kept_per_build_and_period(out):
    m = out["memo"]
    assert m["same_build"]                       # a sort tap, a coverage-chip tap and a refresh on the same build: no recount
    assert m["new_period"] and m["new_data"]     # another period / a new build's data: counted again, the same numbers
    assert m["sum_same"] and m["sum_period"] and m["sum_data"]
    assert m["iso"] == [0, 0, 30]                # coverage + period sums build no date string per day (sumItem reads them)


def test_unreadable_store_days_say_so(out):
    x = out["xstate"]
    assert x["c"] == [5, 2, 23, 30, False] and x["day"] == ["x", "?", "w"]
    assert x["why"] == ("store file unreadable 5 din (build store ki month file padh nahi saka — ye din gine nahi) · "
                        "2 din aur wajah se not whole")
    assert x["vrow"] == "<td>23</td><td>0</td><td>7</td><td>0</td><td>—</td><td class=\"sc-why\">%s</td>" % x["why"]


def test_a_day_not_whole_is_never_called_ga4_sampled(out):
    # a day the fetch never asked GA4 about ships "-" (not read yet): no line puts every day that is not whole on GA4 —
    # the N/A line names each part, a layer note counts the days not read beside the ones GA4 gave
    assert out["a_page"]["how_na"] == [None]                                         # (v 4: the old N/A words gone)
    assert out["nvr_note"] == "2/30 din ye layer whole nahi aayi ya abhi padhi nahi (us din ka hissa nahi gina)."
    p = _page()
    m = p[p.index("const SCR=(()=>{"):p.index("function renderScreens(){")]
    for old in ("GA4 sampled / logging badli", "GA4 se whole nahi", "Jis din GA4 ne koi hissa whole nahi diya"):
        assert old not in m, old


def test_hostile_names_are_escaped(out):
    h = out["hostile"]
    assert not h["raw"] and h["esc"] and out["v4"]["hostile"]                      # the v 4 table escapes it too
    assert h["disp"] == "&lt;img src=x onerror=alert(1)&gt;"
    assert h["item"] == "&lt;x&gt;&quot;y&#39;"


def test_copy_report(out):
    assert out["copy_noapi"] == ["fallback", "✅ Copied (3 lines)", ["copy"], [0, 5], {"preventScroll": True}]
    assert out["copy_reject"] == ["async", "✅ Copied (3 lines)", ["copy"]]          # rejected → the selected textarea
    assert out["copy_ok"] == ["async", "✅ Copied (2 lines)", 0]
    assert out["copy_manual"] == ["manual", "Select karke copy karein"]
    assert out["copy_throw"][0] == "fallback"


def test_period_memory(out):
    p = out["per"]
    for k in ("bogus", "notjson", "old_mon", "future_mon", "half", "bad_date", "nul", "arr"):
        assert p[k] is None, k
    assert p["mon"] == {"k": "mon:2026-02", "f": "", "t": ""} and p["ok90"]["k"] == "90" and p["num"]["k"] == "7"
    assert p["cus"] == {"k": "cus", "f": "2026-01-01", "t": "2026-03-20"}           # swapped, clamped to d0
    assert p["cus_hi"] == {"k": "cus", "f": "2026-03-01", "t": "2026-03-30"}        # clamped to td
    assert out["per_throw"] == ["30", True] and out["per_badkey"] == "30" and out["per_good"] == "60"
    assert json.loads(out["per_saved"]) == {"k": "7", "f": "", "t": ""}


def test_chart(out):
    c = out["chart"]
    assert c["d"][:2] == ["d", 30] and c["d"][2] is None and c["d"][3] is None     # < 100 views / not whole: no point
    assert c["d"][4] == "GA4 sampled" and c["d"][5] is True and c["d"][6] is False
    assert c["d"][7] == {"last": "10.0", "avg": "Avg 10.0", "norm": "Normal 12.3"}
    assert c["w"][:2] == ["w", 29] and c["w"][4] == 10                              # > 120 days: weekly, Σ ads ÷ Σ views
    assert c["m"][:2] == ["m", 20] and c["m"][2] is None                            # > 540 days: monthly
    s = out["chart_svg"]
    assert not s["normal"] and s["last"] and s["avg"] and s["bars"] == 27            # per user: a bar on each users day (v 4: no
    #                                                                                  "normal" line in the details)


def test_keep_holds_the_tapped_control(out):
    assert out["keep"] == {"dy": [60], "row": 140, "minh": "900px"}
    # the real taps call paint() inside keep(): the page's height stays held through that repaint (else a shorter page
    # lets the browser clamp the scroll before the control is put back) and unholdLater lets it go afterwards
    k = out["keep_paint"]
    assert k["held_in"] == "900px" and k["held_after"] == "900px" and k["dy"] == [-20]
    assert k["plain_paint"] == ""                                                   # a paint outside keep() drops a stale hold


def test_drill_down_belongs_to_its_app(out):
    s = out["switch"]
    assert s["same"] == [3, "cc", True, True, "ca-app-pub-0000000000000000~21"] and s["pushed"] == ["scr-dd"]   # same app: kept
    assert s["other"] == [None, False, False, False, ["scr-dd"]]                    # another app: closed, no row lit, Back step gone
    assert s["back"] == [None, False] and s["from_all"] is None


def test_attention_details_goes_to_the_drill_down(out):
    a = out["attn"]
    assert a["open"] == [2, [1432]]                                                 # 1500 − (0 top bar + 60 strip + 8)
    assert a["close"] == [None, []] and a["row"] == [2, []]                         # closing / a table row: no move


def test_late_file_redraws_only_its_slots_and_keeps_scroll(out):
    r = out["arrive"]
    # file 2 brings the screens' users, revenue and signals: the table, the signals card, the drill-down and the report
    assert r["f2"] == {"sc-ddb": 1, "sc-f-src": 0, "sc-f-ver": 0, "sc-f-cov": 1, "sc-f-rep": 1, "sc-total": 0, "sc-tb": 1} and r["dd"]
    assert r["kept"] == [300, 50, 25]                                               # the day box's place, sideways tables
    assert r["tb"] == [True, False, "3,000"]                                        # the v 4 table: its users, no ⏳ left
    assert r["c_on_ver"] == r["f2"]                                                 # a country shard while on Versions: nothing
    assert r["r_on_ver"]["sc-ddb"] == 2 and r["r_on_ver"]["sc-f-src"] == 0 and r["r_on_ver"]["sc-tb"] == 1
    assert r["l_on_ver"] == {"sc-ddb": 3, "sc-f-src": 1, "sc-f-ver": 1, "sc-f-cov": 1, "sc-f-rep": 1, "sc-total": 0, "sc-tb": 1}


def test_whole_months_come_from_the_month_sums(out):
    m = out["month"]
    assert m["cc"] == [["[XA] Name XA", "20,000", "2,400", "12.0"], ["[XB] Name XB", "8,000", "800", "10.0"],
                       ["Other (GA4 grouped)", "500", "40", "8.0"]] and not m["cc_miss"]
    assert m["ver"] == [["1.0", "10,000", "1,200", "12.0"]] and not m["ver_miss"]
    assert m["lp_r"] == {"it": {"1.0": [10000, 1200, 0]}, "app": {"1.0": [40000, 4200, 1200]}, "miss": []}   # −1 rows: app level
    assert m["lp_c_mixed"] == {"XA": [36800, 4360, 0], "miss": [], "wait": []}      # Feb whole (cc_m) + Mar edge (shard)


def test_wiring():
    p = _page()
    assert '<li id="nav-scr-li" hidden><button data-screen="scr"><span class="i">🖼️</span> Screens</button></li>' in p
    assert "li.hidden=!SCR.ptr()" in p and "root.append(renderScreens())" in p
    assert "if(id==='scr') SCR.show(); else SCR.left();" in p
    assert re.search(r"scr:\['Screens','🖼️','scr','scr'\]", p)
    assert re.search(r"const HUB_ALL=\[[^\]]*'firstopen','scr'", p) and re.search(r"const HUB_APP=\[[^\]]*'firstopen','scr'", p)
    assert "(t!=='scr'||sc)" in p and "sc=!!SCR.ptr()" in p
    assert "(t!=='firstopen'||fo)" in p                                              # the pinned literals stay
    assert 'body[data-screen="scr"] #rangectl,body[data-screen="scr"] #rangecustom,body[data-screen="scr"] #rangemon{display:none!important}' in p
    assert 'body[data-screen="firstopen"] #rangectl,body[data-screen="firstopen"] #rangecustom{display:none!important}' in p
    assert 'scr:["Screens",' in p
    assert "['scr','scr'," not in p                                                  # no hub card
    # the module: no top-level DOM / storage work; its own sc- classes only (never the global 'chip')
    m = p[p.index("const SCR=(()=>{"):p.index("function renderScreens(){")]
    assert 'class="chip' not in m and "'chip'" not in m
    for c in re.findall(r'class="([^"$]+)"', m):
        for w in c.split():
            assert w.startswith("sc-") or w in ("card", "ct"), w                     # (the page's own card base)
    assert m.index("localStorage") > m.index("function perLoad")


def test_screen_views_wording(out):
    """'Visits' is 'Screen views' on the whole Screens tab (the data and sort keys keep their names)."""
    p = _page()
    for w in ("'Per 100 app views':'Ads / 100 views'", "<th>Screen views</th>", "tile('Time / view'",
              "tile('Exposure per view'", "Ads / 100 views", "Screen views (bars)", "['v','Screen views',['v']]",
              "th('views','Views','screen views (GA4)')"):
        assert w in p, w
    a, b = p.index("const SCR=(()=>{"), p.index("function renderScreens(){")
    scr = p[a:b]
    assert not re.search(r"Visits|visits|visit\b", "\n".join(l for l in scr.split("\n") if not l.lstrip().startswith("//"))), "a 'visit' word is left"


def test_banner_refresh_line(out):
    """More than 1 ad per screen view (Ads / 100 above 100) and a known time per view: a line in the row details' Ads / 100
    tile (the main row is per user now)."""
    b = out["bn"]
    assert b["hot"] == ["150", "screen khuli rahe to banner har ~30–90 sec me dobara load hota hai: har refresh ek naya impression",
                        "1 view me 1 se zyada ad — banner refresh · avg 45 sec"]       # 44,600 s ÷ 1,000 views, rounded
    assert b["notime"] == ["150"] and b["calm"] == ["90.0"] and b["agg"] == ["150"]   # no engagement / 0.9 per view / aggregate
    assert b["fn"] == [45, None, None, None]                                           # exactly 100 is not above 1 · aggregate · no file 2
    assert b["table"] is False and b["full"] is False and out["bn_alpha"] is False      # never in the tables; Alpha is ~10 / 100


def test_dates_carry_their_year_when_not_in_the_reference_year(out):
    y = out["years"]                                                                     # reference year = the last final day's year (2026 here)
    assert y["all"] == "All time (GA4 · 20 Jun 2024 – 30 Mar 2026) · not final"          # All time crosses years: both ends carry it
    assert y["jan"] == "All time (GA4 · 9 Dec 2025 – 7 Jan 2026)"                        # a 30-day window over New Year
    assert y["old"] == "All time (GA4 · 1 Mar – 31 Mar 2025)"                            # a whole past-year range: the year at the end
    assert y["cur"] == "All time (GA4 · 27 Feb – 28 Mar)"                                # the reference year stays short
    assert y["one_old"] == "All time (GA4 · 4 Mar 2025)" and y["one_cur"] == "All time (GA4 · 4 Mar)"
    assert y["tip_week"].startswith("<b>28 Dec 2025 – 3 Jan 2026</b>") and y["tip_one"].startswith("<b>28 Dec 2025</b>")   # the New Year week: both years
    assert y["ticks_all"] == ["20 Jun 2024", "1 Apr 2025", "1 Mar"]                      # the axis ticks of a multi-year chart (monthly buckets)
    assert y["ticks_jan"] == ["9 Dec 2025", "23 Dec 2025", "7 Jan"]                      # over New Year: the December ticks carry 2025


def _ft(v):
    """The page's fmtT: "38s", "9m 21s", "1h 05m"."""
    t = _jr(v)
    if t < 60:
        return "%ds" % t
    if t < 3600:
        return "%dm %02ds" % (t // 60, t % 60)
    m = _jr(t / 60.0)
    return "%dh %02dm" % (m // 60, m % 60)


def test_time_format(out):
    # seconds as "38s", "9m 21s", "1h 05m" (minutes padded after an hour, seconds after a minute); under a second "<1s"
    assert out["fmt"] == ["0s", "<1s", "1s", "1s", "38s", "38s", "59s", "1m 00s", "1m 00s", "1m 20s", "9m 21s", "59m 59s",
                          "1h 00m", "1h 00m", "1h 05m", "1h 59m", "2h 00m", "24h 00m", "—", "—", "—", "—"]
    assert [_ft(v) for v in (38, 561, 3900, 79.5)] == ["38s", "9m 21s", "1h 05m", "1m 20s"]


def test_endsnap_class_toggle(out):
    e = out["es"]          # [class on, scrollLeft after]
    assert e["fits1136"] == [False, 0] and e["fitsWasOn"] == [False, 0]     # a table that fits is never stretched (1440 px laptops)
    assert e["over1000"][0] is True and e["over1240"][0] is True and e["edge1250"] == [False, 0]  # overflow decides, not a width
    assert e["hidden"][0] is False                                          # a box not shown (width 0) has it off
    assert e["keepScroll"] == [True, 180] and e["argScroll"] == [True, 120]  # the sideways scroll is put back
    assert e["none"] == "ok"                                                # no box: nothing happens


# ── v 2: Imp / user / day (owner, 6–7 Nov 2026: "total user ke samne kitna impression mila vo imp hota he") ─────────


def test_v2_drill_down_parts_reach_and_chart(out):
    d = out["v2"]["dd"]
    # (the users tile first, then the views and ads one — the owner's order, as the table; a trigger the same, an aggregate
    # row only Ads / 100)
    assert d["tiles"][0][:2] == ["Screen users / day", "793"] and d["tiles"][0][2].startswith("Reach ")
    assert d["tiles"][1][:2] == ["Ads / 100 views", "10.9"] and "32,145 views · 3,511 ads" in d["tiles"][1][2]
    assert out["alpha"]["ov_tiles"] == [["Screen users / day", "Ads / 100 views"], ["Ads / 100 views"],
                                        ["App daily users", "Per 100 app views"]]
    assert d["parts"] == [] and not d["why"] and not d["adlogic"]                   # v 4: no old cause in the details
    assert " · reach <b>" in d["head"]
    assert d["months"] == [["Month", ["Screen users / day", "Ads", "Imp / user", "Reach"]], ["Day", ["Screen users / day", "Ads", "Imp / user", "Reach"]]]
    assert d["svg"] == {"aria": True, "normal": False, "last": True, "avg": True, "bars": 27} and d["ch"]["pu"]
    assert out["v2"]["days"]["last2"] == [[None, True, "users abhi nahi (~2 din baad)"]] * 2   # Today / Yesterday: no users
    c = out["v2"]["chart"]
    assert c[0] == [None, 0.8, None] and c[1] == {"last": "0.80", "avg": "Avg 0.80", "norm": "Normal 0.90"} and c[2]
    assert "users abhi nahi" in c[3] and "100 se kam user-days: point nahi" in c[4]


def test_v2_waits_for_file_2_and_refuses_v1(out):
    w = out["v4wait"]
    assert w["wait"] and w["err"] and w["v3"]           # ⏳ till file 2 is here; a failed load / a v 3 file: Try again, said so


def test_v2_page_contract():
    p = _page()
    m = p[p.index("const SCR=(()=>{"):p.index("function renderScreens(){")]
    assert "j.v!==4||!j.apps" in m and "j=>!!j&&j.v===4&&j.key===a.key&&Array.isArray(j.days)" in m and "j=>!!j&&j.v===4&&(j.key==null" in m
    assert "j=>!!j&&j.v===1&&j.key===a.key&&String(j.m)" in m                       # shards stay v 1
    for gone in ("puTile", "function tilesIn", "function miniHtml", "function perUser", "function appUser", "'Inline ads / 100'"):
        assert gone not in m, gone
    # v 4: the app page draws the signals card and the one table, never the old App total / Needs attention / switch
    ah = m[m.index("function appHtml(id){"):m.index("// ---- the chart:")]
    assert "sigCard(x,id,lo,hi)+v4Table(x,id,lo,hi)+ddHtml(x,id,lo,hi)" in ah
    for gone in ("totalHtml(", "attnHtml(", "segHtml("):
        assert gone not in ah, gone


def test_v2_per_user_numbers_print_as_the_build_does(out):
    # under 1: three places, the build's _q ("0.412 → 0.457" in its why), from 1 up as before; the App total's hover
    # parts add up to its printed total on the same places
    from admob_iq import screens_build as sb
    vals = [0, 0.0004, 0.0451, 0.412, 0.4126, 0.9996, 1, 4.517, 12.34, 123.4, 1234.6, None]
    assert out["pq"] == [sb._q(v) for v in vals] == ["0.000", "0.000", "0.045", "0.412", "0.413", "1.000", "1.00", "4.52",
                                                     "12.3", "123", "1,235", "—"]
    assert out["addup"] == [{"t": "0.500", "p": ["0.375", "0.125"]}, {"t": "1.00", "p": ["0.34", "0.33", "0.33"]},
                            {"t": "123", "p": ["100", "23"]}, {"t": "12.3", "p": ["6.1", "6.2"]}]


def test_v2_details_show_the_rows_share_of_the_apps_screen_views(out):
    # the Ads / 100 tile: "x% of the app's screen views" (the row's views ÷ the app's, the period) for a screen and an
    # aggregate row — never a trigger (its views are the app's own)
    assert out["alpha"]["ov_share"] == [_p1(sum(1000 + k for k in K30) / float(sum(1870 + k for k in K30))),
                                        _p1(300 * 30 / float(sum(1870 + k for k in K30))), None]


# ── the column order (owner: "pehle user hota he fir screen view hota he fir ads impression hota he") ─────────────────────

SCREENS = [["Screen", "st"], ["Users / day", "ud"], ["Views / user / day", "vu"], ["Time / view", "tv"], ["Time / user / day", "tu"],
           ["Ads / min", "am"], ["Imp / user / day", "r"], ["Ads / view", "av"], ["Fill", "fl"], ["Show rate", "sr"], ["Cause", None]]
FULL = [["Trigger", "st"], ["Imp / app user / day", "r"], ["Fill", "fl"], ["Show rate", "sr"], ["Cause", None]]
ALLAPPS = [["App · status", "rank"], ["Daily users", "dau"], ["Imp / user / day", "r"], ["Low", "lo"], ["Worse", "wn"], ["Watch", "an"],
           ["History", None]]


def _num(cell):
    """A printed cell as its number: "1,000", "0.412", "1.35", "28s", "2m 00s", "1h 05m", "score 95" ("—", ⏳: None)."""
    t = re.sub(r"<[^>]+>", "", re.sub(r"<small[^>]*>.*?</small>", "", cell or ""))
    t = t.replace("score", "").replace(",", "").replace("%", "").split(" · ")[0].strip()
    if not t or t[0] in "—⏳":
        return None
    if t == "<1s":
        return 0.0
    m = re.fullmatch(r"(\d+)h (\d+)m", t)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60
    m = re.fullmatch(r"(?:(\d+)m )?(\d+)s", t)
    if m:
        return int(m.group(1) or 0) * 60 + int(m.group(2))
    return float(t)


def _same(cell, v):
    """The printed cell is the row's own number v, to the places it is printed at."""
    p = _num(cell)
    if p is None or v is None:
        return p is None and v is None
    t = re.sub(r"<[^>]+>", "", re.sub(r"<small[^>]*>.*?</small>", "", cell)).split(" · ")[0]
    d = re.search(r"\.(\d+)", t)
    return abs(p - v) <= (30 if "h " in t else 0.5 if t.endswith("s") else 0.5 * 10 ** -len(d.group(1) if d else "")) + 1e-9


def test_v3_benchmark_failed_and_a_status_without_the_abs_fields(out):
    a = out["abs"]
    assert a["failed"] == ('<span class="sc-n">Home</span><span class="sc-stl"><span title="benchmark nahi bana" class="hub-st st-lagu">—</span>'
                           '</span><small>benchmark nahi bana</small>')                  # abs word "": "—", never a word
    o = a["older"]                                                                   # its own word, why and cause, as before
    assert o["Screen"] == ('<span class="sc-n">List</span><span class="sc-stl"><span class="hub-st st-bigda">bigda</span></span>'
                           '<small>imp/user 0.30 → 0.20 (−33%)</small>')
    assert o["Cause"] == "Lower show rate" and o["Fill"].startswith("<b>")
    # N/A / Too early keep their why under the chip (the build ships them an empty abs cause); OK has none
    assert a["naWhy"] == ["Too few ads — 0.4% of the app's inline ads", "21 ads expected (needs 30)", ""]
    # the details' status line of an N/A screen: its word and why once, never twice
    assert a["ddNa"].count("Too few ads — 0.4% of the app&#39;s inline ads") == 1 and a["ddNa"].count("hub-st") == 1


def test_v3_word_on_w_vs_the_periods_own_marks(out):
    # 30 days: the abs word (judged on W) against the period's own marks — OK with marked cells, Low with no Fill / Show mark:
    # "(last 10 days)" on the chip (its number under it unlabelled); Low with its marks: the plain chip, W after the number
    home, lst, rare = out["abs"]["dis"]
    assert home == '<span class="sc-n">Home</span><span class="sc-stl"><span class="hub-st st-behtar">🟢 OK (last 10 days)</span></span>'
    assert lst.endswith('<span class="hub-st st-bigda">🔴 Low</span></span><small>Show rate 15% (native median 70%) · last 10 days</small>')
    assert rare.endswith('<span class="hub-st st-bigda">🔴 Low (last 10 days)</span></span><small>Fill 50% (banner median 90%)</small>')


def test_v3_check_texts_are_the_builds():
    # the page's developer checks = the build's CHECK texts word for word ("visit" in the tab's word: screen view)
    from admob_iq.screens_build import CHECK
    p = _page()
    for k, lab in (("show", "Lower show rate"), ("fill", "Lower fill"), ("av", "Fewer ad requests")):
        assert "%s:'%s'" % (k, CHECK[lab].replace("per visit", "per screen view").replace("'", "\\'")) in p, k


def test_v3_a_screen_without_ads_in_the_period_has_no_fill_or_show(out):
    # Rare shows no ads from 22 Mar (its views go on) and the period has no unit-split day: σ would come from the split days
    # up to 21 Mar, when it still had ban_b's ads — the page never lends it its unit's rates ("—" + the why, as the build)
    n = out["abs"]["noads"]
    assert n["ctl"]["fill"] is not None and n["ctl"]["sig"][0] == "new"           # with its ads: rated from those days
    assert (n["z"]["fill"], n["z"]["show"], n["z"]["p"], n["z"]["sig"]) == (None, None, {}, None)
    assert n["z"]["why"] == "is period me is screen pe koi ad nahi"
    assert n["cells"]["Fill"] == n["cells"]["Show rate"] == "<b>—</b><small>is period me is screen pe koi ad nahi</small>"
    assert n["cells"]["Ads / view"] == "<b>0.0%</b>" and n["home"]["fill"] is not None   # a screen with its ads: as before


def test_v3_the_reader_stays_put_at_the_page_end_and_when_file_2_comes_late(out):
    # "Show N more screens" at the page's end with a held height bigger than the content: the held height grows by what the
    # page below the window lacks — the button moves 0 px; the reader's scroll lets the blank go (none left)
    k = out["abs"]["keepEnd"]
    assert k["moved"] == 0 and k["held"] == "3300px" and k["wait"] and k["after"] == "" and k["blank"] == 0
    assert k["margin"] == 0                     # a raise that gives the page a few px less than it says: measured again
    assert k["small"] == ["1000px", "1000px", "1070px"]                  # roomBelow: only a scroll down past the page's end
    # file 2 grows the ⏳ cells of the rows above the reading line: the row being read moves 0 px (and, with every row above
    # the line, what follows the table; a stuck period bar never anchors, the reading line goes below it)
    assert out["abs"]["lateRow"] == {"row": 0, "below": 0, "sticky": 0}


def test_v3_close_on_a_phone_stays_put_when_its_back_step_lands(out):
    # ✕ Close on a phone takes the details' Back step off (history.go(-1)); as that step back lands the browser puts back the
    # scroll it saved when the details opened (scrollRestoration 'auto'): a frame later the row goes back where keep() left it
    c = out["abs"]["closeBack"]
    assert c["wait"] == [1, 1500, 0]                       # one listener for OUR step back, 1.5 s at most; keep() itself: 0 px
    assert c["landed"] == 0 and c["moved"] == 0            # landed: the listener goes, the row moves 0 px (room made below)
    assert c["blank"] == 0 and c["scrollLeft"] == 0        # the reader's scroll lets the blank go (none left)
    assert c["again"] == [1, 0] and c["againMoved"] == 0   # another step back still on its way: it waits for that one
    assert c["left"] == 1300                               # the tab left before the frame: nothing scrolls
    assert c["timeout"] == [1500, 0]                       # no landing: the timer takes the listener off
    assert c["none"] == [0, 0, 0]                          # a tap that keeps the step, no step (wide), no step back started


# ── v 4 (owner, 8 Nov 2026, Firebase's own export beside the tab: "Naya logic banao") ──────────────────────────────────
def test_v4_the_table_is_firebases_numbers(out):
    v = out["v4"]
    assert v["heads"] == ["Screen / Ad", "Users", "Views", "Time / user", "Ads", "Revenue", "%", "Signal"]
    r = v["rows"]
    assert list(r) == ["Main", "Editor", "Back press", "App resume", "Other1", "(not set)", "Other (GA4 grouped)",
                       "Total (app)"]                                               # by revenue, the total last
    m = r["Main"]
    assert (m["Users"], m["Views"], m["Time / user"], m["Ads"], m["Revenue"], m["%"]) == \
        ("3,000", "32,145", "5m 00s", "3,000", "$60.00", "71.4%")
    # Users = the period's unique users (file 2's "pu"), never a sum of days; Time / user = Σ engagement ÷ them
    s = v["sums"]
    assert s["tot"]["users"] == 4000 and s["tot"]["tu"] == s["tot"]["eng"] / 4000 and s["n"] == [30, 30, 30, 30]
    # the full-screen rows: AdMob on its own days; no users, views or time of their own
    b = r["Back press"]
    assert b["Users"] == b["Views"] == b["Time / user"] == "—" and (b["Ads"], b["Revenue"], b["%"]) == ("1,230", "$6.00", "6.5%")
    #                                                                   (a full-screen row's %: of AdMob's own total, $93)
    assert s["fs"] == [["Back press", 1230, 6000000, 30, 30], ["App resume", 750, 3000000, 30, 30]]
    # a screen GA4 gave no users row: "—", never 0
    assert r["Other1"]["Users"] == "—" and r["Other1"]["Time / user"] == "—" and r["Other1"]["Views"] == "9,000"
    # the total: the app's own users, GA4's revenue (= Firebase's total) = 100 %
    t = r["Total (app)"]
    assert (t["Users"], t["Revenue"], t["%"]) == ("4,000", "$84.00", "100%")
    # the ad screen's GA4 revenue only in the note: its full-screen ads are the AdMob rows
    assert "AdActivity" in v["note"] and "$9.00" in v["note"] and "Ad screens" not in r and "AdActivity" not in r
    assert v["old"] == []                                                           # none of the old words on the page


def test_v4_signals_in_the_cells_the_card_and_the_details(out):
    v = out["v4"]
    assert v["rows"]["Main"]["Signal"] == "⚠️ unit_a: sirf 25% dikhe"
    assert v["rows"]["Editor"]["Signal"] == "💡 40.0% time, 1.0% ads"
    assert v["rows"]["Back press"]["Signal"] == "🔻 Imp / user −25%"
    a = v["attn"]
    assert "Signals · 30 days" in a and "💡 1 · ⚠️ 1 · 🔻 1" in a
    assert a.index("Main") < a.index("Back press") < a.index("Editor")              # ⚠️, then 🔻, then 💡
    assert all('data-sc-open="%d"' % i in a for i in (0, 6, 1))                    # each line: Details ▸ of its row
    assert "unit_a — 40,000 ads fill hue, 10,000 dikhe (25%)" in a and "vs 28 Jan – 26 Feb 2026" in a
    assert v["dds"].startswith('<span title="Ads waste: unit_a')                     # the details' header: its own signal


def test_v4_custom_and_a_sampled_period(out):
    v = out["v4"]
    c = v["cus"]["rows"]["Main"]
    assert c["Users"] == "—" and c["Signal"] == "—" and c["Views"] != "—" and c["Revenue"] == "$38.00"   # any period's sums
    assert "Custom period: unique users aur signals sirf dashboard ke periods pe" in v["cus"]["attn"]
    assert v["cus30"]["Main"]["Users"] == "3,000" and v["cus30"]["Main"]["Signal"].startswith("⚠️")   # = a build period
    assert v["feb"]["rows"]["Main"]["Users"] == "—" and "GA4 ne is period ke users sampled diye" in v["feb"]["note"]


def test_v4_sorting_and_the_report(out):
    v = out["v4"]
    assert v["order_rev"][:4] == ["Main", "Editor", "Back press", "App resume"] and v["order_rev"][-1] == "Total (app)"
    assert v["order_views"][:3] == ["Main", "Editor", "Other1"] and v["order_views"][-3:] == ["Back press", "App resume",
                                                                                              "Total (app)"]
    assert v["order_views_up"][:2] == ["Other (GA4 grouped)", "(not set)"]           # (GA4's own label, as Firebase)
    r = v["rep"]
    assert r.startswith("Screens report — Alpha App — 27 Feb – 28 Mar 2026")
    assert "1. Screen: x.y.MainActivity — Ads wasted" in r and "2. Screen: x.y.EditorActivity — Room for ads" in r
    assert "3. Full-screen: Back press — Dropped" in r and r.count("Check: ") == 3
    assert "$" not in r and "₹" not in r                                            # for the developer: no money


def test_v4_all_apps(out):
    a = out["v4"]["all"]
    assert a["hd"] == ["App", "Users", "Views", "Ads", "Revenue", "Signals"]
    al = a["rows"]["Alpha App"]
    assert (al["Users"], al["Revenue"], al["Signals"]) == ("9,000", "$95.14", "💡 1 · ⚠️ 1 · 🔻 1")   # Revenue = AdMob's
    assert a["rows"]["Delta App"]["Signals"] == "💡 0 · ⚠️ — · 🔻 —" and "Hidden App" not in a["rows"]   # (no fill, no users)
    assert out["v4"]["hostile"]



def test_v4_today_a_month_before_the_app_and_their_reasons(out):
    v = out["v4"]
    t = v["today"]
    assert "Is period me abhi koi final din nahi" in t["attn"] and "koi signal nahi" not in t["attn"]   # never "✅ none"
    assert t["rows"]["Back press"]["Ads"] == "—" and t["rows"]["Back press"]["Revenue"] == "—" and t["fsWhy"]
    assert "is period me is app ka data nahi (history" in v["before"] and "Custom period" not in v["before"]


# ── v 4, the review's cases (8 Nov 2026): every "—" says why, the counts agree everywhere ─────────────────────────────────
V4OFF = ('is build me Users / Signals / full-screen (AdMob) rows nahi bane — robot error, health me "scr v4"; agle build me '
         'aayenge')
NEGW = "GA4 ne yahan net negative diya (GA4 ka apna number; wajah GA4 nahi batata)"   # (GA4 gives no cause: none claimed)
SGW = ("— = is period me judge nahi hua (💡: screen-wise ads ka koi final usable din nahi · ⚠️: AdMob fill / row nahi · 🔻: "
       "All time pe nahi, ya dono taraf 7+ din users wale nahi)")


def _c(row):
    """A row's cells as {header: (text, title)}, the title unescaped."""
    return {h: (c[0], html.unescape(c[1])) for h, c in row.items()}


def test_v4_a_full_screen_trigger_whose_ads_stopped_keeps_its_drop(out):
    # App resume served nothing from 27 Feb (AdMob zeros on complete days) and the build flags its 🔻: the row stays (Ads
    # 0), and the card, the cell, the details and the report agree with scr_all's counts (All apps)
    r = out["v4"]["review"]
    a = _c(r["q30"]["App resume"])
    assert (a["Ads"][0], a["Revenue"][0], a["%"][0], a["Signal"][0]) == ("0", "$0.00", "0.0%", "🔻 Imp / user −100%")
    assert "💡 0 · ⚠️ 1 · 🔻 1" in r["q30card"] and r["all30"]["v4q"]["Signals"][0] == "💡 0 · ⚠️ 1 · 🔻 1"
    assert 'data-sc-open="7">Details ▸' in r["q30card"] and r["q30open"]
    assert r["q30dds"].startswith('<span title="Gira: Imp / user / day 0.20 → 0.00 (−100%) vs 28 Jan – 26 Feb 2026">')
    assert "2. Full-screen: App resume — Dropped" in r["q30rep"] and "1. Full-screen: App resume — Dropped" in r["q30rep7"]
    # a trigger retired long ago (served 1–20 Jan): no "not complete yet" row on Today / This month, none on 30 days; there
    # on All time and on the month it served (the stopped one: where it served, or where its 🔻 is)
    t = r["trig"]
    assert t["today"] == t["tm"] == t["7"] == ["Back press"] and t["30"] == ["Back press", "App resume"]
    assert t["all"] == t["mon:2026-01"] == ["Back press", "App resume", "Old splash"]
    assert t["mon:2026-02"] == ["Back press", "App resume"]


def test_v4_an_app_without_admob_full_screen_rows_keeps_its_ad_screens(out):
    # Delta has no AdMob placements (as the build ships it: no full-screen rows): its ad screen is a row of GA4's numbers,
    # tagged, opening the Ad screens item; the rows add up to the total; the note never says "yahan AdMob ke units se"
    d = out["v4"]["review"]["d"]
    r = {k: _c(v) for k, v in d["rows"].items()}
    ad = r["Ad"]
    assert (ad["Users"][0], ad["Views"][0], ad["Time / user"][0], ad["Ads"][0], ad["Revenue"][0], ad["%"][0]) == \
        ("200", "12,000", "5m 00s", "900", "$9.00", "10.7%")
    assert ad["Signal"] == ("—", "signals sirf app ki apni screens pe judge hote hain") and d["open"] == "4"
    assert "Back press" not in r and "App resume" not in r and not d["more"]
    rows = [v for k, v in r.items() if k != "Total (app)"]
    assert sum(int(v["Ads"][0].replace(",", "")) for v in rows) == int(r["Total (app)"]["Ads"][0].replace(",", "")) == 5400
    assert sum(float(v["Revenue"][0].lstrip("$")) for v in rows) == float(r["Total (app)"]["Revenue"][0].lstrip("$")) == 84.0
    assert "AdActivity" not in d["note"] and "Is app ka AdMob data (placements) nahi — ad screens GA4 ke numbers se." in d["note"]
    assert d["byViews"] == ["Main", "Editor", "Ad", "Other1", "(not set)", "Other (GA4 grouped)", "Total (app)"]
    assert d["dds"] == '<small class="sc-faint">signals sirf app ki apni screens pe judge hote hain</small>'
    assert out["v4"]["review"]["all30"]["Delta App"]["Revenue"] == ["—", "is app ka AdMob data nahi"]


def test_v4_a_failed_v4_build_says_so(out):
    # the build's v 4 failed for the app (no periods / users / signals / AdMob rows): a period inside its history says so
    # — never "is period me is app ka data nahi" beside its own Views / Ads / Revenue; one before its first day still does
    o = out["v4"]["review"]["off"]
    m = _c(o["rows"]["Main"])
    assert m["Users"] == m["Time / user"] == m["Signal"] == ("—", V4OFF)
    assert (m["Views"][0], m["Ads"][0], m["Revenue"][0]) == ("32,145", "3,000", "$60.00")
    assert _c(o["rows"]["Total (app)"])["Users"] == ("—", V4OFF) and "Ad" in o["rows"]          # (its ad screen: GA4's)
    assert html.unescape(o["card"]).count(V4OFF) == 1 and "is period me is app ka data nahi" not in o["card"]
    assert html.unescape(o["note"]).startswith("Users: " + V4OFF + ".") and "AdActivity" not in o["note"]
    assert html.unescape(o["note"]).count("nahi bane") == 1 and "full-screen unit nahi" not in o["note"]   # (once, true)
    assert html.unescape(o["dds"]) == '<small class="sc-faint">%s</small>' % V4OFF
    assert "This build could not make the users and signals of this app" in o["rep"]
    assert "is period me is app ka data nahi (history 1 Jan 2026 se)" in o["before"] and V4OFF not in html.unescape(o["before"])
    a = _c(out["v4"]["review"]["all30"]["v4off"])
    assert a["Users"] == a["Signals"] == ("—", V4OFF) and a["Views"][0] == "70,245"
    assert a["Revenue"] == ("—", 'is build me AdMob revenue nahi bana — robot error, health me "scr v4"; agle build me aayega')


def test_v4_a_property_in_another_currency_says_why(out):
    # GA4's revenue in the property's own currency is never shown as $: the screens' Revenue / % and the total "—" with
    # why, one sentence in the note; the AdMob rows as before; the developer's copy says nothing of money; escaped once
    e = out["v4"]["review"]["eur"]
    w = "GA4 property ki currency EUR hai (USD nahi) — screens ka GA4 revenue yahan nahi dikhaya"
    for n in ("Main", "Editor", "Other1", "Total (app)"):
        c = _c(e["rows"][n])
        assert c["Revenue"] == c["%"] == ("—", w), n
    b = _c(e["rows"]["Back press"])
    assert b["Revenue"] == ("$6.00", "") and b["%"] == ("6.5%", "AdMob total ka hissa")
    assert ('Revenue: GA4 property ki currency EUR hai (USD nahi) — screens ka revenue "—", full-screen rows AdMob (USD) '
            'se.') in e["note"] and "AdActivity" not in e["note"]
    dv = out["v4"]["review"]["eurDev"]
    assert "currency" not in dv["note"] and not dv["money"] and "Revenue" not in dv["heads"]
    assert out["v4"]["review"]["devMoney"] == [False, False, False]              # (USD, no AdMob, All apps: no $ either)
    c = out["v4"]["review"]["curEsc"]
    assert "&lt;b&gt;X&lt;/b&gt;" in c["title"] and "&amp;" not in c["title"]
    assert "currency &lt;b&gt;X&lt;/b&gt; hai" in c["note"] and "<b>X</b>" not in c["note"] and "&amp;" not in c["note"]


def test_v4_ga4s_grouped_row_has_no_users(out):
    # GA4 makes "(other)" per read: the period read's "(other)" users (its fold) are not the views reads' "(other)" — the
    # grouped row's Users and Time / user stay "—" and say so (never the fold beside another read's views)
    g = _c(out["v4"]["review"]["grouped"])
    w = 'GA4 ka "(other)" har read me alag banta hai — users wala aur views / time wala "(other)" match nahi karte'
    assert g["Users"] == g["Time / user"] == ("—", w) and g["Views"][0] == "600"


def test_v4_no_ads_by_screen_day_and_a_negative_net(out):
    r = out["v4"]["review"]
    # Today: views and revenue but no ads by screen yet — the screens' Ads and the total "—" with why (its day not in
    # yet), never 0 (the AdMob row as before)
    w = "1/1 din abhi GA4 se nahi aaye"
    for n in ("Main", "Editor", "Other1", "(not set)", "Other (GA4 grouped)", "Total (app)"):
        assert _c(r["qToday"][n])["Ads"] == ("—", w), n
    assert (_c(r["qToday"]["Main"])["Views"][0], _c(r["qToday"]["Main"])["Revenue"][0]) == ("1,088", "$2.00")
    assert _c(r["qToday"]["Back press"])["Ads"] == ("—", "AdMob ka din abhi poora nahi (~1–2 din baad)")
    # GA4's net negative stays as GA4 gives it (real numbers only), with why: a row, the total, All apps
    assert _c(r["qYday"]["Main"])["Ads"] == _c(r["qYday"]["Total (app)"])["Ads"] == ("-2", NEGW)
    assert _c(r["q30"]["Other1"])["Ads"] == ("-1", NEGW) and _c(r["q30"]["Total (app)"])["Ads"] == ("5,399", "")
    assert r["allYday"]["v4q"]["Ads"] == ["-2", NEGW] and _c(r["qYday"]["Editor"])["Ads"] == ("0", "")


def test_v4_signals_not_judged_no_final_day_and_the_unit_mix(out):
    r = out["v4"]["review"]
    c = r["card"]
    # ✅ only when no count of the period is null; a null 💡: no screen judged, the period's own cause (below); another null:
    # the judged ones named
    assert "💡 0 · ⚠️ — · 🔻 0" in c["7"] and "✅ Judge hue signals (💡 🔻) me koi nahi · ⚠️ —: AdMob fill nahi" in c["7"]
    assert "✅" not in c["60"] and ("Is period me final dino me screen-wise ads ka koi poora din nahi — signals judge nahi ho "
                                    "sake.") in c["60"]
    assert "✅ Is period me koi signal nahi" in c["mon:2026-02"]
    assert "✅ Judge hue signals (💡 ⚠️) me koi nahi · 🔻 —: isse pehle ke din nahi" in c["all"]
    # All apps: a "—" in the counts says why (the card head's title)
    assert r["all7"]["v4q"]["Signals"] == ["💡 0 · ⚠️ — · 🔻 0", SGW] and r["all30"]["v4q"]["Signals"][1] == ""
    # no final day (Yesterday): its ⚠️ is never shown, never sorts or pins a row; the row's report says why
    assert r["qYdaySig"] == [None] * len(r["qYdaySig"]) and _c(r["qYday"]["Other1"])["Signal"] == ("—", "abhi koi final din nahi")
    assert r["qYdaySort"] == ["Main", "Editor", "Back press", "Other1", "(not set)", "Other (GA4 grouped)", "Total (app)"]
    assert "Is period me abhi koi final din nahi — signals nahi, report nahi." in r["qYdayRep"]
    assert "Is row pe is period me koi signal nahi" not in r["qYdayRep"]
    # ⚠️'s unit mix from split days that end inside the period: said truthfully, and in the developer's report
    assert _c(r["q30"]["Main"])["Signal"][1].endswith(" · screen pe units ka hissa 20 Feb – 1 Mar 2026 ke split dino se (is "
                                                      "period ke apne split din kam the)")
    assert "is period me GA4 ne screen × unit split nahi diya" not in r["q30card"]
    assert ("unit_a: 40,000 filled, 10,000 shown (25%); not shown = 30.0% of all the app's fills; the units' share on the "
            "screen from the split days 20 Feb – 1 Mar 2026 (the period had under 3 of its own)") in r["q30rep"]


def test_v4_developer_copy_columns_and_how(out):
    # an empty table spans the columns shown (owner 8, developer 6; All apps 7 / 6); How this works without Revenue / % in
    # the developer's copy
    e = out["v4"]["review"]["empty"]
    assert (e["owner"], e["dev"], e["devHeads"], e["all"], e["devAll"]) == ("8", "6", 6, "7", "6")
    assert e["how"] and not e["devHow"]


# ── v 4, the second review's cases (8 Nov 2026): what WAS judged, the days with users, each "—"'s own cause ─────────────
NAW = "is period me screen-wise ads ka koi whole din nahi — judge nahi hua"
COPYW = "din GA4 ne ads do baar bheje (copy) — format ke bina screen ki copy alag nahi hoti, isliye screens ke Ads nahi gine"
NOTIN = "AdMob ka din abhi poora nahi (~1–2 din baad)"


def test_v4_no_ads_by_screen_day_names_what_was_judged(out):
    # January: GA4's ads by screen came as copies every day (no ads-by-screen day), the full-screen rows judged on AdMob's
    # own days (sg [null, 0, 0]): the card names those — never ✅, never a bare "not judged" under counts that say judged
    r = out["v4"]["review"]
    j = r["jan"]
    assert "💡 — · ⚠️ 0 · 🔻 0" in j["card"] and "✅" not in j["card"]
    assert ("Is period me screen-wise ads ka koi whole din nahi — screens ke signals judge nahi ho sake · full-screen "
            "(AdMob) rows pe ⚠️ 🔻 judge hue: koi signal nahi.") in j["card"]
    assert "— signals judge nahi ho sake." not in j["card"]
    # a screen's Signal, its details' header and its row report: not judged (never "no signal"); the aggregates and the
    # full-screen rows as before
    rows = {k: _c(v) for k, v in j["rows"].items()}
    for n in ("Main", "Editor", "Other1"):
        assert rows[n]["Signal"] == ("—", NAW), n
    assert rows["(not set)"]["Signal"] == ("—", "signals sirf app ki apni screens pe judge hote hain")
    assert rows["Back press"]["Signal"] == ("—", "is period me koi signal nahi")
    assert j["dds"] == '<small class="sc-faint">%s</small>' % NAW
    assert "Is period me screen-wise ads ka koi whole din nahi — is screen ke signals judge nahi hue, report nahi." in j["rowRep"]
    assert "Is row pe is period me koi signal nahi" not in j["rowRep"]
    # the app's report: the same, in English
    assert j["rep"].endswith("No whole day of ads by screen in this period — the screens' signals could not be judged · "
                             "the full-screen (AdMob) rows were judged on Ads wasted, Dropped: no signal.")
    assert "No signal in this period." not in j["rep"]
    # every count null, or none shipped for the month: the plain "not judged" (the report too); an app without AdMob
    # full-screen rows (Delta: its ⚠️ 0 from the fill alone): no full-screen rows named either
    for c in (r["janNull"]["card"], r["janNone"], r["d3"]):
        assert "Is period me screen-wise ads ka koi whole din nahi — signals judge nahi ho sake." in c and "✅" not in c
        assert "full-screen (AdMob) rows pe" not in c
    assert r["janNull"]["rep"].endswith("No whole day of ads by screen in this period — the signals could not be judged.")
    assert "💡 — · ⚠️ 0 · 🔻 —" in r["d3"]


def test_v4_a_drop_not_judged_names_the_days_with_users(out):
    # 🔻 is judged on days WITH USERS on both sides (screens: the screen's users · full-screen: AdMob's days + the app's
    # users): its "—" says that — never "final din" (both sides can have 7+ final days without users)
    r = out["v4"]["review"]
    assert SGW.endswith("· 🔻: All time pe nahi, ya dono taraf 7+ din users wale nahi)")
    assert r["all7"]["v4q"]["Signals"] == ["💡 0 · ⚠️ — · 🔻 0", SGW]
    assert ("aur dono taraf 7+ din jin par users the (screens: us screen ke users · full-screen: AdMob ke din + app ke "
            "users); All time pe nahi.") in r["how"] and "7+ final din" not in r["how"]
    # Delta (no AdMob placements, no users): its counts as the build ships them — 💡 judged, ⚠️ / 🔻 not, each with why
    d = r["d"]["card"]
    assert "💡 0 · ⚠️ — · 🔻 —" in d
    assert "✅ Judge hue signals (💡) me koi nahi · ⚠️ —: AdMob fill nahi · 🔻 —: dono taraf 7+ din users wale nahi" in d
    assert "final din nahi)" not in d and r["all30"]["Delta App"]["Signals"] == ["💡 0 · ⚠️ — · 🔻 —", SGW]


def test_v4_the_screens_ads_dash_names_its_cause(out):
    # no ads-by-screen day in the period: the screens' Ads and the total "—" name the cause from the period's own days —
    # GA4's copies are dropped for good (never "not in yet")
    r = out["v4"]["review"]
    jan = {k: _c(v) for k, v in r["jan"]["rows"].items()}
    for n in ("Main", "Editor", "Other1", "(not set)", "Other (GA4 grouped)", "Total (app)"):
        assert jan[n]["Ads"] == ("—", "31/31 " + COPYW), n
    assert jan["Back press"]["Ads"] == ("1,271", "")                              # (the AdMob rows as before)
    # 30 Jan – 3 Feb: 2 copy days, 1 sampled + 1 cut, 1 not read yet — each part with its days
    w = "2/5 " + COPYW + " · 2/5 din GA4 ne screen-wise rows kaat di / sample ki · 1/5 din abhi GA4 se nahi aaye"
    for n in ("Main", "Editor", "Total (app)"):
        assert _c(r["mix"][n])["Ads"] == ("—", w), n


def test_v4_all_apps_before_an_apps_first_day(out):
    # a month before the app's first day: Users, Views, Ads, Revenue and Signals name its history (as the app page) —
    # "abhi GA4 se nahi aaye" only inside it
    pre = out["v4"]["review"]["allPre"]
    w = "is period me is app ka data nahi (history 1 Jan 2026 se)"
    for app in ("Alpha App", "Delta App", "v4off"):
        a = _c(pre[app])
        for h in ("Users", "Views", "Ads", "Revenue", "Signals"):
            assert a[h] == ("—", w), (app, h)


def test_v4_a_trigger_with_nothing_stays_only_while_its_days_can_come(out):
    r = out["v4"]["review"]
    # Today (its AdMob day not complete): kept if it served in the last 28 complete AdMob days — 27 days before the last
    # one: kept, 28: retired
    e = r["edge"]
    assert "Stop 27" in e and "Stop 28" not in e and _c(e["Stop 27"])["Ads"] == ("—", NOTIN)
    # AdMob from 10 Feb, both triggers from 1 Mar: February's days before AdMob's first never come — the triggers are
    # left out (never "0 · $0.00 · 0.0%"), and with no AdMob row in the month, no AdActivity sentence (its revenue is in)
    f = r["f"]
    feb = f["mon:2026-02"]
    assert "Back press" not in feb["rows"] and "App resume" not in feb["rows"] and "AdActivity" not in feb["note"]
    assert feb["rows"]["Main"]["Revenue"][0] == "$56.00"
    # a month wholly before AdMob: kept, "—" and why; Today: kept (not complete yet); This month: their own days
    for n in ("Back press", "App resume"):
        assert _c(f["mon:2026-01"]["rows"][n])["Ads"] == ("—", "is period me AdMob ka data nahi"), n
        assert _c(f["today"]["rows"][n])["Ads"] == ("—", NOTIN), n
    assert _c(f["tm"]["rows"]["Back press"])["Ads"] == ("1,189", "") and "AdActivity" in f["tm"]["note"]


def test_v4_a_failed_v4_on_a_custom_range_says_so_once(out):
    # a failed v 4 on a Custom range (its Users line is Custom's own): the note names the failure, once, beside GA4's ad
    # rows — never "no full-screen unit", never the AdActivity sentence
    o = out["v4"]["review"]["off"]["cus"]
    n = html.unescape(o["note"])
    assert ('Full-screen (AdMob) rows is build me nahi bane — robot error, health me "scr v4"; agle build me aayenge — ad '
            'screens GA4 ke numbers se.') in n and n.count("nahi bane") == 1
    assert n.startswith("Users: Custom period: ") and "full-screen unit nahi" not in n and "AdActivity" not in n
    assert "Ad" in o["rows"] and "Back press" not in o["rows"]


def test_v4_two_ad_screens_open_no_details(out):
    # no AdMob full-screen rows and two ad screens as rows: the one "Ad screens" item (all of them) is neither row's details
    r = out["v4"]["review"]
    assert r["d2"]["open"] == [["Ad", None], ["NetAd", None]] and r["d2"]["tr"] == ["", ""]
    assert r["d"]["open"] == "4"                                                  # (one ad screen: its item, as before)


# ── v 4, the third review's cases (8 Nov 2026): a null 💡 = no screen judged, whatever the days; each "—" its real cause ──
GRAINW = "GA4 ne screen-wise ads format ke bina diye (inline ads alag nahi hote)"
FINALW = "final dino me screen-wise ads ka koi poora din nahi"
STOREW = "din build store ki month file padh nahi saka"
FSJUDGED = "screens ke signals judge nahi ho sake · full-screen (AdMob) rows pe ⚠️ 🔻 judge hue: koi signal nahi."
FSJUDGED_EN = ("the screens' signals could not be judged · the full-screen (AdMob) rows were judged on Ads wasted, Dropped: no "
               "signal.")


def test_v4_whole_grain_c_days_never_read_no_signal_on_the_screens(out):
    # a month whole at grain c (GA4 gave the ads by screen without the format), the app judged on inline ads: the build's
    # 💡 null, ⚠️ 🔻 0. Its ads by screen count in Ads, but no screen could be judged: no ✅, never "koi signal nahi" on a
    # screen, and the cause is GA4's grain, never "no whole day"
    t = out["v4"]["third"]
    j = t["jan"]
    assert "💡 — · ⚠️ 0 · 🔻 0" in j["card"] and "✅" not in j["card"]
    assert "Is period me %s — %s" % (GRAINW, FSJUDGED) in j["card"] and "koi final whole din nahi" not in j["card"]
    rows = {k: _c(v) for k, v in j["rows"].items()}
    for n in ("Main", "Editor", "Other1"):
        assert rows[n]["Signal"] == ("—", "is period me %s — judge nahi hua" % GRAINW), n
    assert rows["Main"]["Ads"] == ("3,720", "") and rows["Total (app)"]["Ads"] == ("5,270", "")
    assert rows["(not set)"]["Signal"] == ("—", "signals sirf app ki apni screens pe judge hote hain")
    assert rows["Back press"]["Signal"] == ("—", "is period me koi signal nahi")            # (judged, on AdMob's own days)
    assert j["dds"] == '<small class="sc-faint">is period me %s — judge nahi hua</small>' % GRAINW
    assert "Is period me %s — is screen ke signals judge nahi hue, report nahi." % GRAINW in j["rowRep"]
    assert "Is row pe is period me koi signal nahi" not in j["rowRep"]
    assert j["rep"].endswith("GA4 gave the ads by screen without the format in this period — " + FSJUDGED_EN)
    # the same month on an app judged on all formats: GA4's grain is not the cause
    assert "Is period me %s — %s" % (FINALW, FSJUDGED) in t["allf"] and GRAINW not in t["allf"] and "✅" not in t["allf"]


def test_v4_only_not_final_days_with_ads_by_screen_judge_no_screen(out):
    # This month: every final day a GA4 copy, only Yesterday / Today with ads by screen (Ads 2/30): the card, a screen's
    # Signal and the report say no final day had them; the note names the days left out for good
    m = out["v4"]["third"]["tm"]
    assert "Is period me %s — %s" % (FINALW, FSJUDGED) in m["card"] and "✅" not in m["card"]
    assert _c(m["rows"]["Main"])["Signal"] == ("—", "is period me %s — judge nahi hua" % FINALW)
    assert m["rep"].endswith("No final day with whole ads by screen in this period — " + FSJUDGED_EN)
    assert "Is period me: Ads 2/30 din (28 din GA4 copy — screen-wise nahi gine) · " in m["note"]
    assert out["v4"]["review"]["kinds"]["d60"].endswith("No final day with whole ads by screen in this period — the signals "
                                                        "could not be judged.")          # (every count null: nothing named)


def test_v4_a_full_screen_drop_beside_screens_never_judged(out):
    # a listed full-screen 🔻 in such a month: the list stays, its line tagged as the table, the screens beside it not
    # judged; the report lists it (no "not judged" line in its place)
    f = out["v4"]["third"]["feb"]
    assert "💡 — · ⚠️ 0 · 🔻 1" in f["card"] and "judge nahi ho sake" not in f["card"] and "✅" not in f["card"]
    assert '<span class="sc-atn">App resume <small class="sc-faint">App open · full-screen</small></span>' in f["card"]
    rows = {k: _c(v) for k, v in f["rows"].items()}
    assert rows["App resume"]["Signal"][0] == "🔻 Imp / user −50%"
    assert rows["Main"]["Signal"] == ("—", "is period me %s — judge nahi hua" % GRAINW)
    assert "1. Full-screen: App resume — Dropped" in f["rep"]
    assert "No signal" not in f["rep"] and "could not be judged" not in f["rep"]
    # (a screen's line carries no tag: of Alpha's three, only the full-screen trigger's)
    assert out["v4"]["attn"].count('· full-screen</small>') == 1 and "Interstitial · full-screen" in out["v4"]["attn"]


def test_v4_a_full_screen_row_with_no_admob_day(out):
    # no AdMob day in the period: its Signal and the details' header "not judged", its why (never "no signal"); the name's
    # title holds no zero sums; no AdActivity sentence on such rows alone
    r = out["v4"]["review"]
    jan = r["f"]["mon:2026-01"]
    w = "is period me AdMob ka data nahi"
    for n in ("Back press", "App resume"):
        assert _c(jan["rows"][n])["Signal"] == ("—", w + " — judge nahi hua"), n
    assert _c(jan["rows"]["Back press"])["Screen / Ad"] == ("Back press", "AdMob units: unit_b · " + w)
    assert r["f"]["janDds"] == '<small class="sc-faint">%s — judge nahi hua</small>' % w
    assert "AdActivity" not in jan["note"] and "Back press" in jan["rows"]
    # a row with AdMob days: its sums, as before
    assert _c(r["jan"]["rows"]["Back press"])["Screen / Ad"][1] == ("AdMob units: unit_b · 3,100 requests · 2,480 fill · 1,271 "
                                                                    "dikhe · AdMob ke 31/31 din")


def test_v4_the_ads_dash_and_the_note_name_the_days_own_causes(out):
    t = out["v4"]["third"]
    # the store's month file unreadable: its own cause, never "not in yet"
    for n in ("Main", "Total (app)"):
        assert _c(t["x5"]["rows"][n])["Ads"] == ("—", "5/5 " + STOREW), n
    # each cause with its days (and the note just counts them: the cells say why)
    w = "1/5 %s · 1/5 din GA4 ne screen-wise rows kaat di / sample ki · 2/5 %s · 1/5 din abhi GA4 se nahi aaye" % (COPYW, STOREW)
    assert _c(t["mix5"]["rows"]["Main"])["Ads"] == ("—", w) and "Ads 0/5 din." in t["mix5"]["note"]
    # some days with ads by screen: the numbers are those days', the days left out for good named in the note
    assert _c(t["part"]["rows"]["Main"])["Ads"] == ("360", "")
    assert "Is period me: Ads 3/5 din (1 din GA4 copy — screen-wise nahi gine) (1 din GA4 ne kaat / sample kiye). " in t["part"]["note"]


def test_v4_a_year_the_data_does_not_have_yet_says_so(out):
    """The page can go live before the first build that makes the years' windows: "This year" then says the next build brings
    it, never "is app ka data nahi" (the app has data in it)."""
    a = _c(out["v4"]["third"]["allYr"]["v4g"])
    assert a["Users"] == a["Signals"] == ("—", "ye period agle build me aayega")
    gone, note, page = out["v4"]["yr"]
    assert gone == -1 and "Users: ye period agle build me aayega. " in note and "app ka data nahi" not in page


def test_v4_all_apps_users_why_is_never_the_signals(out):
    # Yesterday is a dashboard period with no final day: "no final day" is the Signals cell's why alone (users need none)
    a = _c(out["v4"]["third"]["allY"]["v4g"])
    assert a["Users"] == ("—", "is period ke users abhi GA4 se padhe nahi (agle run me)")
    assert a["Signals"] == ("—", "abhi koi final din nahi")


def test_v4_all_apps_a_custom_range_before_an_apps_first_day(out):
    # All apps' Custom range wholly before a young app's first day (picked reversed too): the row names its history, never
    # the first day's numbers; the older app beside it keeps its numbers
    t = out["v4"]["third"]
    w = "is period me is app ka data nahi (history 1 Feb 2026 se)"
    cw = "Custom period: users aur signals sirf dashboard ke periods pe"
    for p in ("cusPre", "cusRev"):
        a = _c(t[p]["v4y"])
        for h in ("Users", "Views", "Ads", "Revenue", "Signals"):
            assert a[h] == ("—", w), (p, h)
        o = _c(t[p]["Alpha App"])
        assert o["Views"] == ("36,504", "") and o["Users"] == o["Signals"] == ("—", cw), p
    # the range's later end inside its history (reversed, or overlapping): the numbers of the days it has, Custom's own why
    for p in ("cusEnd", "cusOver"):
        a = _c(t[p]["v4y"])
        assert a["Views"] == ("11,515", "") and a["Users"] == a["Signals"] == ("—", cw), p
    assert t["devMoney"] == [False, False, False]                                  # (the developer's copy: no money on any)


def test_v4_the_report_names_the_kinds_judged(out):
    k = out["v4"]["review"]["kinds"]
    assert k["d7"].endswith("No signal among the kinds judged (Room for ads, Dropped); not judged: Ads wasted (no AdMob fill "
                            "or no row with fill).")
    assert k["all"].endswith("No signal among the kinds judged (Room for ads, Ads wasted); not judged: Dropped (no days "
                             "before this period).")
    assert k["delta"].endswith("No signal among the kinds judged (Room for ads); not judged: Ads wasted (no AdMob fill or no row "
                               "with fill), Dropped (under 7 days with users on both sides).")
    assert k["feb"].endswith("\n\nNo signal in this period.")                        # (every kind judged: as before)


def test_ga4_withholding_the_users_by_screen_is_a_note_on_the_tab(out):
    # scr_all "ug" (GA4 folded a share of the users by screen into "(other)"): one line on All apps (the apps on hover)
    # and under the app page's crumb — the read runs, so never the red "robot" banner; nothing without it
    g = out["v4"]["ga4"]
    assert g["none"] is False and g["gone"] is True
    assert g["all"].startswith("⚠️ GA4 ne 20 Mar se 1 app ka screen-wise data adhoora diya (users ka 14% \"(other)\" me)")
    assert "Robot theek chal raha hai" in g["all"] and "Alpha App" in g["allTitle"]
    assert g["app"].startswith("⚠️ GA4 ne 20 Mar se is app ka screen-wise data adhoora diya (users ka 14% \"(other)\" me)")
    assert g["order"]                                                   # under the crumb, above the period bar
