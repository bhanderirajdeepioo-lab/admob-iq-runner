"""🆕 First open tab — the page side. tests/firstopen_frontend.js runs the FO module of frontend/index.html for real (a node
vm, stub page helpers) on SYNTHETIC data made up there; checked here: the pointer check, the lazy file (a failed load +
Try again), All apps (status chips, Worse first, a column sort, the chip filter that never pulls the page up, hidden apps
left out, the App picker's names), one app (Today / Yesterday / 7 days / usual, the steps, every month, every day with
not-final days and GA4 sampling marked), the hub card from the pointer, and the wiring into the page (nav, hub tab and
card, show(), the Period picker hidden); BY COUNTRY: the Country control (All + top 6 + every country in a <select>), the
country file loaded once and only for the open app (a failed load = Try again in the country area only), the board
(sort, status filter, the GA4-unnamed row last), a pick (chip / board row / select) redrawing the view from the country's
rows with the page height and the board's scroll kept, the pick kept across apps (+ the "no such country" message), and the
All countries view = today's view + the two country blocks; a country file with a HOLE (the date range, one warning on
the board and in the country view, every day from the app's day 1 in Every day / Every month / the chart — not read yet,
gone from GA4's funnel with the report's first opens, no country named — each told apart); the Country control's one
height (one row, two on a phone; the top 6 in a sideways strip); hold() keeping the reader's place when the country file
arrives late (a layout model at 375 and 1280 px); the SAME Country control inside the Every month / Every day cards (one
shared pick, the card titles with the country + ✕, the loading / Try again states, nothing new without a country file, no
jump on an in-card pick on a layout model built from the page's own html). Skipped where node is not installed. No real
data."""
import json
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
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "firstopen_frontend.js"), PAGE],
                       check=True, capture_output=True, text=True, timeout=120)
    rep = json.loads(r.stdout)
    assert not rep["errors"], rep["errors"]
    return rep["out"]


def test_pointer_and_lazy_load(out):
    assert out["no_ptr"] and out["bad_file"] and out["ptr"]
    assert out["loads_before_open"] == 0                       # the hub card never loads the file
    assert out["fail_html"] and out["loads"] == 2              # a failed load shows Try again; the tap loads again
    assert out["no_ptr_note"]


def test_all_apps(out):
    assert out["all_chips"] == [["Worse", 1], ["Watch", 0], ["Better", 1], ["Normal", 1], ["Too early", 0], ["N/A", 0]]
    assert out["all_rows"] == ["Alpha Pick", "Beta Pick", "Gamma"] and not out["all_hidden"]   # Worse first; the picker's names
    assert out["all_icons"] == [["id-a", "Alpha Pick", "Alpha Pick"], ["id-b", "Beta Pick", "Beta Pick"], ["id-c", "Gamma", "Gamma"]]   # every name with its own logo
    assert out["all_smp"] and out["all_zero_pts"]
    assert out["sort_rows"] == ["Beta Pick", "Gamma", "Alpha Pick"]
    assert out["filt_rows"] == ["Alpha Pick"] and out["filt_minh"] == "900px"   # the page keeps its height (no jump)
    assert out["filt_empty"] and out["filt_off_rows"] == 3
    assert out["row_tap"] == ["Alpha Pick"]


def test_one_app(out):
    assert out["app_mini"]
    assert out["app_months"] == [["Sep 2026", 29, "3,480"], ["Aug 2026", 31, "3,720"]]   # every month, newest first
    assert out["app_days"] == 60                                                         # every day, nothing trimmed
    assert out["app_first_day_row"] and out["app_changed"] and out["app_smp_note"]
    assert not out["app_lang_col"] and out["alpha_lang_col"] and out["alpha_steps"]
    assert out["app_missing"]


def test_hub_card(out):
    assert out["card_alpha"] == {"st": "bigda", "line": "Splash → Home <b>50%</b> · usual 60% (−10 pts)"}
    assert out["card_gamma"]["line"].endswith("(0 pts)") and out["card_gamma"]["st"] == "normal"
    assert out["card_none"]["st"] == "lagu"


def test_wiring():
    p = _page()
    assert '<li id="nav-fo-li" hidden><button data-screen="firstopen">' in p
    assert "li.hidden=!FO.ptr()" in p and "root.append(renderFirstOpen())" in p
    assert "if(id==='firstopen') FO.show();" in p
    assert re.search(r"firstopen:\['First open','🆕','firstopen','firstopen'\]", p)
    assert re.search(r"const HUB_ALL=\[[^\]]*'firstopen'", p) and re.search(r"const HUB_APP=\[[^\]]*'firstopen'", p)
    assert "(t!=='firstopen'||fo)" in p and "(c[0]!=='firstopen'||fo)" in p
    assert "['firstopen','firstopen','First open','🆕','fo']" in p and "if(src==='fo')" in p
    assert 'body[data-screen="firstopen"] #rangectl' in p
    assert "firstopen:[\"First open\"," in p


# ── by country ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_country_control_and_lazy_file(out):
    c = out["cc"]
    assert c["loading_ctl"] and c["view_at_once"]                 # the rest of the app view at once, from the main file
    assert c["loads_main"] == 1 and c["loads_b"] == 1 and c["loads_other"] == 0   # only the open app's country file
    assert c["chips"] == [["", "true"], ["XA", "false"], ["XB", "false"], ["XC", "false"], ["XD", "false"], ["XE", "false"],
                          ["XF", "false"]]                         # All countries + the top 6, in the file's order
    assert c["chip_xa"]                                            # flag + code, the name on hover
    assert [v for v, _ in c["select"]] == ["", "XA", "XB", "XC", "XD", "XE", "XF", "XG", "XH", "XI"]   # EVERY country
    assert c["select"][1][1] == "[XA] Name XA · 500 / day" and c["select"][-1][1] == "[XI] Name XI · 0.4 / day"
    assert c["select_placeholder"]


def test_country_board(out):
    c = out["cc"]
    assert c["board_rows"] == ["XA", "XB", "XC", "XD", "XE", "XF", "XG", "XH", "XI"] and c["board_unnamed_last"]
    assert c["board_chips"] == [["Worse", 1], ["Watch", 1], ["Better", 1], ["Normal", 1], ["Too early", 0], ["N/A", 5]]
    assert c["board_cells_xa"] and c["board_cells_xi"] and c["board_note"] and c["board_no_gap_note"]
    assert c["board_total_first"] and c["board_period"]
    assert c["sort_s2h"][:3] == ["XB", "XC", "XA"] and c["sort_unnamed_last"]
    assert c["filt_rows"] == ["XE", "XF", "XG", "XH", "XI"] and c["filt_no_unnamed"] and c["filt_minh"] == "900px"
    assert c["filt_empty"] and c["filt_off"] == 9


def test_all_countries_view_is_todays_plus_the_country_blocks(out):
    c = out["cc"]
    assert c["all_plus_four"] and c["nocc_plain"] and c["top_under_crumb"] and c["board_after_grid"]


def test_country_pick(out):
    c = out["cc"]
    assert c["pick_cc"] == "XB" and c["pick_loads"] == 1 and c["pick_minh"] == "900px"   # no reload, no jump
    assert c["pick_crumb"] and c["pick_chip_on"] and c["pick_mini"] and c["pick_no_late"] and c["pick_steps"]
    assert c["pick_note"] and c["pick_no_gap"]                    # the date range first – last; no hole, no warning
    assert c["g_note_inside"] == [8, 5, True, True]              # gone days only inside the range: "nothing older"
    assert c["cc_month_mark"] == [0, ["28"]]                     # a country month's Home over 28 of its 31 days says so
    assert c["note_cc"] == [True, True, True, True, True]         # the Home line's "—" sentence follows the picked country's rows
    assert c["pick_in_on"] and c["pick_titles"] and c["pick_day_cols"]   # the in-card controls follow
    # said ONCE on the whole country view: why Language / Permission / late open are missing (the Every day card; the Steps
    # card points there, the board's note leaves it out) and the country data's dates (the note under the Country control)
    assert c["pick_cols_once"] and c["pick_dates_once"]
    assert c["pick_home_line"]                                    # the Home line under the title: once, on a country view too
    assert c["pick_months"] == [["Sep 2026", "29", "8,700", "7,250", "5,800", "80%", "83%"],
                                ["Aug 2026", "31", "9,300", "7,750", "6,200", "80%", "83%"]]
    assert c["pick_month_smp"] and c["pick_days"] == 60 and c["pick_nf"] and c["pick_smp_day"] and c["pick_board_on"]
    assert c["row_cc"] == "XH" and c["row_scroll"] == 333 and c["row_minh"] == "900px" and c["row_select_on"]
    assert c["sel_cc"] == "XG" and c["sel_view"]


def test_country_kept_across_apps_and_failed_load(out):
    c = out["cc"]
    assert c["g_loading"] and c["g_loads"] == 1 and c["g_missing"] and c["g_picker"] == ["", "XA", "XB"]
    assert c["a_missing"] and c["back_b"]
    # a country picked, then an app whose country file fails: All countries at once (+ one line for the pick, the three
    # controls with Try again) — never the crumb and a control alone; Try again → that country's view
    assert c["w_loading"] and c["w_failed"] and c["w_retry_loading"] and c["w_view"]
    assert c["x_cc"] == "" and c["x_all"]
    assert c["f_retry_in_area"] and c["f_rest"] and c["f_loading"] and c["f_loads"] == 2 and c["f_ok"]
    assert c["f_range_fallback"] and c["strip"]


def test_country_file_with_a_hole(out):
    """The backfill can fall behind: the page says so (never a silent "last 7 days"), shows every day from the app's day 1
    (the All countries table's first day) in its place — a country row, a day GA4's funnel no longer has (one row each:
    the first opens GA4's report still gives, the funnel "—"), a day GA4 named no country, a run not read yet (one row) —
    and the chart, on the same calendar, breaks there with the reason on hover."""
    c = out["cc"]
    assert c["g_warn"] and c["g_why"] and c["g_view_warn"]
    # only the days not read yet are a run; the gone ones are rows of their own, in place, and the app's day 1 … 31 Jul
    # (gone) are the LAST rows of Every day
    assert c["g_gap_rows"] == ["↕ 15 din (26 Aug – 9 Sep): abhi padhe ja rahe hain (backfill chal raha hai)"]
    assert c["g_gap_between"] and c["g_tail_last"] and c["g_days"] == 40
    assert c["g_old"] == [["25 Aug", "First opens only", "25"], ["24 Aug", "First opens only", "24"],
                          ["23 Aug", "First opens only", "—"],      # an older record without the report's counts
                          ["22 Aug", "First opens only", "22"], ["21 Aug", "First opens only", "21"],
                          ["31 Jul", "First opens only", "0"],      # the report named other countries only that day
                          ["30 Jul", "First opens only", "12"], ["29 Jul", "First opens only", "11"]]
    assert c["g_old_note"] == 1 and c["g_view_note"]
    # Every month from the app's day 1: July (gone days only: the report's first opens, the funnel "—"); the partial months
    # sum their country rows only and say what the other days are
    assert c["g_months"] == [["Sep 2026", 20, "· 9d not read yet", "10,000", "8,000"],
                             ["Aug 2026", 20, "· 5d First opens only · 6d not read yet", "10,000", "8,000"],
                             ["Jul 2026", None, "· 3d First opens only", "23", "—"]]
    # the chart on the calendar from the app's day 1: 3 + 20 empty days; the reason on hover
    assert c["g_fill"] == [63, 23, "2026-07-29", None, "2026-08-21", None, "2026-09-10", 500] and c["g_fill_plain"] == 60
    assert c["g_tips"] == ["GA4 me ab nahi (event data hata diya) · first opens 11 (GA4 report)",
                           "GA4 me ab nahi (event data hata diya) · first opens 0 (GA4 report)",
                           "GA4 me ab nahi (event data hata diya)", "Abhi padha ja raha hai (backfill)",
                           "Is din ka country data nahi padha (gap)"]


def test_country_view_tail_from_the_apps_day_1(out):
    """Before the country store's first day: a mixed tail (not read / GA4 named no country / gone / not read) and a tail
    not read at all — each in date order, the oldest LAST, right before the table's end; July in Every month."""
    c = out["cc"]
    assert c["e_tail"] and c["e_note"] == 1 and c["e_tip_nobody"] == "GA4 ne is din koi country nahi batayi"
    assert c["e_months"][-1] == ["Jul 2026", None, "· 1d First opens only · 1d no country · 4d not read yet", "7", "—"]
    assert c["t_tail"] and c["t_no_old"]
    assert c["t_months"][-1] == ["Jul 2026", None, "· 2d not read yet", "—", "—"]


def test_late_country_file_keeps_the_readers_place(out):
    """hold() on a layout model (sticky top bar, block heights, scrollY) at 375 and 1280 px: the board's slot grows by the
    board while the owner reads — Every month just under the top bar (the old rule kept a strip of the chart and pushed the
    card down by the whole board) or mid-screen, Every day far below: none moves; at the top of the page nothing scrolls;
    the slot in the lower half: the chart stays and the board comes below it."""
    for w in ("375", "1280"):
        h = out["hold"][w]
        assert abs(h["month_under_bar"]) <= 1 and abs(h["month_mid"]) <= 1 and abs(h["day_far"]) <= 1, (w, h)
        assert h["top"]["y"] == 0 and h["top"]["mini"] == 0, (w, h)
        assert h["slot_low"]["y"] == 0 and h["slot_low"]["grid"] == 0, (w, h)


def test_country_wiring():
    p = _page()
    assert r"/^firstopen_cc_[0-9a-f]{12}\.json\.gz$/" in p      # the build's file name (key = sha1-12 of the app id)
    assert ".screen[data-screen=\"firstopen\"]{overflow-anchor:none}" in p
    # the Country control has ONE height in every state (loading, failed, loaded): 36px, 80px (two rows) on a phone
    assert ".fo-cc{display:flex;flex-wrap:nowrap;align-items:center;gap:8px;margin:0 0 12px;height:36px;min-width:0}" in p
    assert ".fo-cc{display:grid;grid-template-columns:auto auto minmax(0,1fr);grid-template-rows:36px 36px;height:80px}" in p
    assert ".fo-ccr{display:flex;flex:0 1 auto;gap:8px;min-width:0;height:36px;overflow-x:auto;" in p


# ── the Country control inside Every month / Every day (owner, 20 Oct: "isme hi country ka filter add karo jese ss2 me kiya
# he" — ss2 = the ROI install-day card: the picker in the card, the title " · 🇧🇷 Brazil" + "✕ All countries") ────────────
def test_in_card_controls_all_countries(out):
    """All countries: the same control right under each card's title (the titles as today, no ✕), the tables at once while
    the country file loads (the in-card controls show the same "loading" as the top one), filled in place when it comes;
    the view = today's + the three controls + the board — and NOTHING new for an app without a country file."""
    c = out["cc"]
    assert c["in_loading"] and c["loading_plus"]
    assert c["in_arrived"] and c["in_all"] and c["all_plus_four"]
    assert c["nocc_plain"]                                        # no country file: byte-identical to before (no control, no ✕)


def test_in_card_controls_one_state(out):
    """ONE picked country for the three controls: a chip in Every month, the select in Every day, the ✕ in a card — each
    redraws all three, the crumb and both card titles; the tap's own control is found (the chip / select inside it, or the ✕'s
    card), the crumb's ✕ and the board are not a control."""
    c = out["cc"]
    assert c["in_m_cc"] == "XC" and c["in_m_all3"]
    assert c["in_d_cc"] == "XI" and c["in_d_all3"]
    assert c["in_x_cc"] == "" and c["in_x_all"]
    assert c["from"] == ["fo-cc-d", "", "", ""]


def test_in_card_controls_failed_load(out):
    """A failed country file: "Try again" in each of the three controls (and nowhere else); the tap loads it once more, all
    three show loading, then the chips."""
    c = out["cc"]
    assert c["f_retry_in_area"] and c["f_rest"] and c["f_loading"] and c["f_loads"] == 2 and c["f_ok"]


def test_in_card_pick_keeps_the_control_in_place(out):
    """No page jump (a layout model built from the page's own html at 375 and 1280 px, the browser clamping the scroll the
    moment the new html is laid out): a pick in the Every day card's control (All → a country, a country → another, the
    select, the card's ✕) and in the Every month card's: the view above it is redrawn with other heights, the control's top
    moves ≤ 1 px; the top control too (the same code path; only the crumb is above it, which may or may not change height)."""
    for w in ("375", "1280"):
        p = out["pick"][w]
        for k in ("day_chip", "day_chip2", "day_sel", "day_x", "month_chip", "top_chip"):
            assert abs(p[k]["dy"]) <= 1 and p[k]["scrolled"] == p[k]["moved"], (w, k, p[k])
        assert p["day_cc"] == "XB" and p["sel_cc"] == "XH" and p["x_cc"] == "", (w, p)
        # the model is not flat: the redraw really moved the control (without the fix it would jump)
        assert all(abs(p[k]["moved"]) > 1 for k in ("day_chip", "day_chip2", "day_sel", "day_x", "month_chip")), (w, p)


def test_in_card_control_css():
    """The in-card control IS a .fo-cc (one height; on a phone the same two rows: label · All · select, then the top 6 in a
    strip that scrolls sideways; min-width 0 — no page-level sideways scroll): no rule of its own changes that. The card
    title's ✕ is sized as the ROI card's; no new colours."""
    p = _page()
    css = re.sub(r"/\*.*?\*/", "", p[p.index("<style>"):p.index("</style>")], flags=re.S)
    assert not re.search(r"\.fo-cci\b", css)
    assert ".fo-card .ct .fo-ccx{min-height:30px;padding:2px 10px;font-size:12px}" in css
    assert ".fo-cc .fo-ccw{grid-column:2/-1;grid-row:1}.fo-cc .fo-ccr{grid-column:1/-1;grid-row:2}.fo-cc .fo-ccs{grid-column:3;grid-row:1;width:100%;min-width:0;max-width:none}" in css
    assert "class=\"fo-cc fo-cci\" id=\"fo-cc-${k}\"" in p


def test_installs_never_opened_and_the_period(out):
    """Owner, 2 Nov 2026: "google ads ka install bhi dikhao taki pata chale kitna open hi nahi kar raha he user", "country
    wise user bhi aye google ads se aaya hua aur firebase me dikh rahaa dono", "jo time period select kru uska data aaye",
    "period picker up to all time and custom". One app with a country file and an ads file (Google Ads from 20 days before
    the funnel, GA4 from the funnel's day 1): while the ads file loads only its three columns wait (⏳); the board over the
    default 7 days up to yesterday — the All countries row first, every country's Ads installs · Opened (Firebase) · Not
    opened (count + % of installs; 10 %+ red; Google Ads' own first-open count in the tooltip) beside its funnel and its
    7-day status, the users nobody named a country for last; Every month / Every day carry the three columns, back to Google
    Ads' first day (those rows: "funnel se pehle"); All time from that day with Not opened only over the days both sources
    have and one line naming each part's first day; Today / Last month / This month; Custom from / to (reversed → swapped,
    bounded by All time); a period redraws the board's slot only; a picked country's tables carry its own columns; a failed
    ads file = one Try again line, Try again loads it."""
    a = out["ads"]
    for k in ("wait_board", "wait_tables", "b7_title", "b7_total", "b7_xa", "b7_xb", "b7_unnamed", "b7_no_retry", "m_jul",
              "m_aug", "d_old", "d_order", "all_title", "all_total", "all_lim", "today", "lm", "tm", "custom", "slot_only", "p60", "p90", "year",
              "cc_day", "cc_old", "cc_month_cols", "fail_line", "retry_ok"):
        assert a[k] is True, k
    assert a["loads_ads"] == 1 and a["b7_order"] == ["XA", "XB"]


def test_dates_carry_their_year_when_not_in_the_reference_year(out):
    assert out["yr_changed"]                                                            # "screens badle 20 Jun 2025, 31 Aug": an earlier year keeps its year
    assert out["yr_gap"] == ["7 Dec 2025 – 10 Jan 2026", "22 Feb – 28 Mar"]            # the 35-day status window over New Year: both years; inside the year: short


def test_checks_all_apps_cards_and_yesterday_column(out):
    """Step A (BUILD_SPEC §2.2 + §8), SYNTHETIC chk data: the Weekly check card (one line per fallen app, sorted by drop x
    users, the count line with the not-checked reasons, an older week / no chk counted, hidden apps left out), the Update
    check card (14 days, newest first, every state), the Yesterday column right after App, the widened row tap, no
    per-app file load, the empty row spanning the new column."""
    c = out["chk"]
    assert c["all_order"] and c["hidden_out"]                                           # the cards sit above the chips; a hidden app is in none of them
    assert c["wk_title"] == "Weekly check · 9 – 15 Mar"
    assert c["wk_hint"] == ("har Friday, pichhle Mon–Sun ka · Worse tab: 2+ pts gira (country mix hata ke bhi), traffic 0.5–2×, badi countries ka "
                            "60%+ bhi gira, data poora, roz 100+ naye user · line pe tap = app · agla check Fri 27 Mar")
    assert c["wk_lines"] == [
        "Beta Usual 70.0% → this week 67.0% (−3.1 pts) for 1 week · Most in: Other countries ›",                                   # 3.05 x 5000 beats 6.5 x 900
        "Alpha Usual 58.4% → this week 51.9% (−6.5 pts) for 2 weeks · Biggest drop: Permission · Most in: [XA] Name XA ›"]
    assert c["wk_nodet"]                                                                                                        # 2 lines: no "Show more"
    assert c["wk_tap"] == ["Beta", "Alpha"] and c["wk_icons"] == ["id-kb:Beta", "id-ka:Alpha"]                                       # a logo on every line
    assert c["wk_count"] == ("3 apps checked · 2 worse · not checked: small app 1 · new app 1 · data missing 2 · users fell 1 · "
                             "screens changed 1 · traffic changed 1 · no check data 1")
    assert c["up_title"] == "Update check · last 14 days"
    assert c["up_hint"].endswith("badi countries ka 60%+ usi taraf · 1 app: version data nahi")
    # D3 + D4: Worse, Better, Too early, Normal, N/A (newest first inside each); the first 5 as lines, the rest after "Show 3 more"
    assert c["up_lines"] == [
        "Beta 3.0.0 · 12 Mar 7 days before 70.0% → first 3 days 62.2% (−7.8 pts) [Worse] ›",
        "Iota 7.1 · 16 Mar 7 days before 50.0% → first 3 days 57.0% (+7.0 pts) [Better] ›",
        "Gamma 1.5 · 18 Mar [Too early] check on 21 Mar ›",
        "Gamma 1.4 · 10 Mar ≈ 7 days before 41.3% → first 3 days 41.9% (+0.6 pts) [Normal] ›",                                  # ≈ = fin false
        "Zeta 4.0 · 14 Mar [N/A] a day after has no data ›",
        "Zeta 3.9 · 13 Mar [N/A] screens changed ›",
        "Epsilon 1.0.1 · 8 Mar [N/A] not enough days before ›",
        "Epsilon 1.1 · 7 Mar [N/A] traffic changed (3.4×) ›"]                                                                    # a 3 Mar release is older than 14 days: not listed
    m = c["up_more"]
    assert m["n"] == 1 and m["summary"] == "Show 3 more" and m["before"] == 5 and m["sum_first"]                                # one <details>, its summary above the hidden lines
    assert m["inside"] == ["Zeta 3.9 · 13 Mar [N/A] screens changed ›", "Epsilon 1.0.1 · 8 Mar [N/A] not enough days before ›",
                           "Epsilon 1.1 · 7 Mar [N/A] traffic changed (3.4×) ›"]
    w = c["wk_more"]                                                                                                            # 7 fallen apps: 5 lines + "Show 2 more" + the 2 smallest
    assert w["n"] == 1 and w["summary"] == "Show 2 more" and w["sum_first"]
    assert w["before"] == ["Wk7", "Wk6", "Wk5", "Wk4", "Wk3"] and w["inside"] == ["Wk2", "Wk1"] and w["count"] == "7 apps checked · 7 worse"
    assert c["up_unsure"]
    assert c["th"] == ["App", "Status", "Yesterday"] and c["th_title"] and c["cols"] == 10                                       # D1: Status stays 2nd (visible at 375), Yesterday 3rd
    assert c["stat_cells"] == {"Alpha": "[Normal]", "Beta": "[Normal]"}                                                          # the Status cell is the 2nd one
    assert c["cells"] == {
        "Alpha": ["✅ · 📦 5.2.0", "kal 1,234 naye user, aam 1,200 · installs 0.98×"],
        "Beta": ["Users fell", "kal 412 naye user, aam 1,050 · installs 0.42× · installs bhi gire: kal sach me kam users aaye"],
        "Gamma": ["No data · 📦 1.5", "GA4 se kal ka data abhi tak nahi aaya"],
        "Delta": ["—", "kal 15 naye user, aam 18 · chhota app: roz 20 se kam naye user"],
        "Epsilon": ["New app", "naya app: 14 din ka data chahiye"],
        "Zeta": ["No data", "kal 40 naye user, aam 1,000 · installs 1.00× · GA4 ke saare events kam, AdMob theek: GA4 ka data nahi aaya"],
        "Eta": ["Traffic 2.3×", "kal 2,300 naye user, aam 1,000 · installs 1.90× · aam din se 2× se zyada users"],
        "Theta": ["No data", "kal 30 naye user, aam 900 · installs theek (0.98×), par GA4 me kal ke naye user bahut kam: data poora nahi aaya"],
        "Iota": ["⏳", "kal ka data GA4 se aa raha hai (aam taur pe 09:30–11:30 IST)"],
        "Kappa": ["No data", "pichhle 28 din me GA4 ka data kam din aaya: aam din pata nahi"], "Lambda": ["—", ""]}            # why base: the 28-day note; an app without chk: "—"
    assert c["tap"] == "Alpha"                                                                                                    # the row handler is [data-fo-app] now
    assert c["loads_all"] == [1, 0]                                                                                               # the main file once; Alpha has a country file but All apps never loads it
    assert c["empty_colspan"] and c["sort_keeps_col"] and c["empty9"]                                                             # colspan 10 with the column, 9 without


def test_checks_one_app_card(out):
    """One app: the Checks card (Yesterday / Weekly check / Update check) between the crumb and the Country control, the
    SAME card in a picked country's view, every state's exact line."""
    c = out["chk"]
    assert c["one_alpha"] == [
        ["Yesterday · 19 Mar", "✅ 1,234 new users (usual 1,200) · 📦 5.2.0 (18 Mar)"],
        ["Weekly check · 9 – 15 Mar", "[Worse] Usual 58.4% → this week 51.9% (−6.5 pts) · for 2 weeks · Biggest drop: Permission · Most in: [XA] Name XA"
                                      " | Traffic 1.07× · without country mix −5.3 pts · 4 of 6 big countries down · noise ±0.4 pts"],
        ["Update check · 5.2.0 (3 Mar)", "[Better] 7 days before 52.0% → first 3 days 57.5% (+5.5 pts) | Traffic 1.04× · 3 of 3 big countries also rose"]]
    assert c["one_hint"] == "kal ka haal · agla weekly check Fri 27 Mar · naye version ka check"                                 # D6: the next Friday after the Friday build date
    o = c["one"]
    assert o["Beta"][0] == ["Yesterday · 19 Mar", "Users fell | kal 412 naye user, aam 1,050 · installs 0.42× · installs bhi gire: kal sach me kam users aaye"]
    assert o["Beta"][2] == ["Update check · 3.0.0 (12 Mar)", "[Worse] 7 days before 70.0% → first 3 days 62.2% (−7.8 pts) | Traffic 1.08× · 8 of 9 big countries also fell"]
    assert o["Gamma"] == [
        ["Yesterday · 19 Mar", "No data · 📦 1.5 (18 Mar) | GA4 se kal ka data abhi tak nahi aaya"],
        ["Weekly check · 9 – 15 Mar", "[Normal] −0.4 pts | Traffic 1.02× · without country mix −0.1 pts · 2 of 4 big countries down · noise ±0.0 pts"],
        ["Update check · 1.5 (18 Mar)", "[Too early] check on 21 Mar"]]
    assert o["Delta"] == [
        ["Yesterday · 19 Mar", "— Small app | kal 15 naye user, aam 18 · chhota app: roz 20 se kam naye user"],
        ["Weekly check · 9 – 15 Mar", "[N/A] Small app (73/day, needs 100+) | Traffic 1.00× · noise ±1.2 pts"],
        ["Update check", "No version data"]]
    assert o["Epsilon"] == [
        ["Yesterday · 19 Mar", "New app | naya app: 14 din ka data chahiye"],
        ["Weekly check · 9 – 15 Mar", "[Too early] New app (needs 2 weeks)"],
        ["Update check · 1.0.1 (8 Mar)", "[N/A] not enough days before"]]
    assert o["Zeta"][1:] == [["Weekly check · 9 – 15 Mar", "[N/A] Data missing"], ["Update check · 4.0 (14 Mar)", "[N/A] a day after has no data"]]
    assert o["Eta"] == [
        ["Yesterday · 19 Mar", "Traffic 2.3× | kal 2,300 naye user, aam 1,000 · installs 1.90× · aam din se 2× se zyada users"],
        ["Weekly check · 9 – 15 Mar", "[N/A] Users fell (installs too)"],
        ["Update check", "No new version since 5 Jan"]]                                                                            # upd [] = the app's history start
    assert o["Theta"][1] == ["Weekly check · 9 – 15 Mar", "[N/A] Screens changed"]
    assert o["Iota"][0] == ["Yesterday · 19 Mar", "⏳ Too early | kal ka data GA4 se aa raha hai (aam taur pe 09:30–11:30 IST)"]
    assert o["Iota"][1] == ["Weekly check · 9 – 15 Mar", "[N/A] Traffic changed (2.3×) | Traffic 2.30× · noise ±1.0 pts"]
    assert c["small_nou"][1] == ["Weekly check · 9 – 15 Mar", "[N/A] Small app (needs 100+)"] and c["small_nou_all"] and c["name_title"]   # a small week without ud: no "/day" part, clean
    assert c["one_nochk"] is None                                                                                                 # an app without chk: no card
    pos = c["one_alpha_pos"]
    assert pos[0] < pos[1] < pos[2]                                                                                               # crumb, Checks, then the rest
    v = c["cc_view"]
    assert v["picked"] and v["same"] and v["order_all"] and v["order_cc"] and v["once"]                                           # the Country control never moves: same card, same place


def test_checks_missing_chk_changes_nothing(out):
    """M4: a file with no chk anywhere (a partner build / an old file) draws no card, no Yesterday column (9 heads, colspan
    9), no error; one app has no Checks card."""
    n = out["chk"]["nochk"]
    assert n == {"cards": False, "col": False, "yt": False, "ths": 9, "colspan_no": True, "first": True}
    assert out["chk"]["nochk_one"]


def test_checks_code_rules():
    p = _page()
    a, b = p.index("const FO=(()=>{"), p.index("function renderFirstOpen(){")
    fo = p[a:b]
    assert "const row=t.closest('[data-fo-app]'); if(row){" in fo and "tr[data-fo-app]" not in fo       # the widened tap handler
    assert "chkOn()" in fo and "const CK=chkOn()" in fo                                                  # M4: the column / cards only when a chk exists
    assert "fetchGzJson" not in fo[fo.index("function chkRows"):fo.index("// ---- all apps ----")]       # the checks read only the main file
    css = re.sub(r"/\*.*?\*/", "", p[p.index("<style>"):p.index("</style>")], flags=re.S)
    assert ".fo-t.fo-chk{width:100%}.fo-t td.fo-ck{white-space:normal;text-align:left;line-height:1.45}" in css
    # D5: the check lines' name column holds ~40 characters on a wide screen; D3: the "Show N more" summary is a tap target >= 40 px
    assert "@media (min-width:700px){.fo-card .uni-upd .ap{flex:0 0 340px;max-width:340px}}" in css and ".fo-more>summary{" in css and "min-height:40px" in css
    # U2: the Yesterday column is a fixed 96 px (88 on a phone); from 1100 px tighter number columns + wrapping headers/Steps; on a phone App 120 + Status <= 92 so Yesterday shows whole
    assert ".fo-t.fo-yt th.fo-yd,.fo-t.fo-yt td.fo-yd{width:96px;min-width:96px;white-space:nowrap;padding-left:8px;padding-right:8px}" in css
    assert "@media (min-width:1100px){.fo-t.fo-yt td,.fo-t.fo-yt th:not(:has(button)){padding-left:6px;padding-right:6px}.fo-t.fo-yt th button{padding-left:6px;padding-right:6px;white-space:normal;line-height:1.2}" in css
    assert ".fo-t.fo-yt td:last-child{white-space:normal;min-width:120px}}" in css
    assert ".fo-t.fo-yt th:first-child,.fo-t.fo-yt td:first-child{min-width:120px;max-width:120px}.fo-t.fo-yt td.fo-stc:not(.fo-yd){white-space:normal;min-width:80px;max-width:100px}" in css
    assert ".fo-t.fo-yt th.fo-yd,.fo-t.fo-yt td.fo-yd{width:88px;min-width:88px;max-width:88px}.fo-t.fo-yt td.fo-yd{white-space:normal}}" in css
    # U1: names 340 px from 700, 400 px from 1300; nowrap + ellipsis (the title = the full name); U4: the chevron top right at <= 480; U5: fixed 260 px label column
    assert ".fo-card .uni-upd .ap .fo-an>span:last-child{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" in css
    assert "@media (min-width:1300px){.fo-card .uni-upd .ap{flex:0 0 400px;max-width:400px}}" in css
    assert "@media (max-width:480px){.fo-card .uni-upd{position:relative;padding-right:22px}.fo-card .uni-upd .go{position:absolute;right:0;top:12px;margin:0}}" in css
    assert "@media (min-width:700px){#fo-chk .fo-t.fo-chk{table-layout:fixed}#fo-chk .fo-t.fo-chk td:first-child{width:260px;min-width:260px;max-width:260px}}" in css
    # D7: at <= 480 px the Checks card puts each row's label above its value (rows, cells and the table are blocks)
    i = css.index("@media (max-width:480px){.fo-t.fo-chk")
    assert ".fo-t.fo-chk,.fo-chk tbody,.fo-chk tr,.fo-t.fo-chk td{display:block;width:100%}" in css[i:i + 200]


def test_a_null_home_is_a_dash_a_gap_and_never_a_zero(out):
    """HOME PAST THE STEPS (17 Dec 2026): a day with no Home of the new method (home / home_any null). A Home share = Σ Home ÷
    Σ Splash over the days whose Home is not null; null = "—" in every table, a gap in the chart, never 0; the country
    rows and the period board follow; and ONE explanation line under the title (said once, after the lead)."""
    n = out["nullhome"]
    assert n["sum"] == [180, 600, None, None, 0]                  # the Home count skips a null day; none at all = null
    assert n["note"]                                              # the line, once, between the lead and the page
    assert n["note_rehome"] == [True, True]                       # … + "older days fill in" only while the app re-reads them
    assert n["note_nodash"] == [True, True, True]                  # the "—" sentence only with a day that has a Splash and no Home
    assert n["note_old"] == [True, True, True, True, True]       # an app not moved yet: "still the old count"; the all-apps count
    assert n["mini"] == ["Splash → Home", "—", "40%", "60%", "60%"] and n["mini_late"][1:3] == ["—", "41%"]   # today null = "—"
    assert n["month_aug"][-3:] == ["180 · 3d", "60%", "83%"]           # Σ 180 ÷ Σ 300 over the 3 days with a Home (not ÷ 600 = 30 %)
    assert n["month_sep"][-3:] == ["—", "—", "83%"]               # no day with a Home: nothing, not 0 / 0 %
    assert n["month_mark"] == ["130", "60", "60 · 1d", "—"]      # the Home days only when fewer than the Splash days
    assert n["day_null"][-3:] == ["—", "—", "—"] and n["day_ok"][-3:] == ["80", "80%", "80%"]
    assert n["no_zero_pct"] and n["card"] == "Splash → Home — · usual —"      # the hub card of an app with no Home yet
    assert n["chart"] == {"pieces": 3, "joined": False, "last": True}      # a gap at each null day; the last value = the last Home day
    assert n["tip_null"].startswith("2 Aug 2026 Splash → Home — (Home not counted this day)") and "0%" not in n["tip_null"].split("Opened")[0]
    assert n["tip_ok"].startswith("3 Aug 2026 Splash → Home 80% (80 of 100)")
    assert n["ccrows"] == [[10, 8, 4], [10, 8, None], [0, 0, None]]       # a country's rows keep a null Home …
    assert n["ccrows_absent"] == [[0, 0, 0], [0, 0, None], [0, 0, None]]  # … also where the country is absent
    assert n["perfunnel"] == [[30, 24, 4, 8], [20, 16, 4, 8]]            # [first opens, Splash, Home, Splash of the days with a Home]
    # the period board: a country's Splash → Home = Σ Home ÷ Σ Splash of the days IT has a Home (4 ÷ 8, never 4 ÷ 16); users no
    # country is named for on days that have no Home: "—"
    assert n["board"]["all"][7] == "50%" and n["board"]["xa"][7] == "50%" and n["board"]["un"][7] == "—"


# ── BY APP VERSION (step C, BUILD_SPEC §4.2): the App version row + the Version card (SYNTHETIC data, see firstopen_frontend.js) ──
def test_version_row_options_note_and_order(out):
    v = out["ver"]
    assert v["order_all"] and v["label"] == "App version" and v["aria"] and v["once"] == 1
    assert v["opts"] == [["", True, "All versions"],
                         ["2.1.0", False, "2.1.0 · 9 Mar · 12,345 users · Home 63.6%"],
                         ["2.0.0", False, "2.0.0 · 20 Feb · 20,000 users · Home 60.0%"],
                         ["1.9", False, "1.9 · 1 Feb · 5,000 users · Home 50.0%"]]       # newest first; Home % = Home ÷ Splash
    assert v["note"] == "Version data: 5 Jan – 18 Mar (GA4 se, roz save hota hai)"
    assert v["card_none"]                                                                  # no card before a pick


def test_version_pick_draws_the_card_in_its_own_slot_only(out):
    v = out["ver"]
    assert v["pick_slot_only"]                                                             # the screen is not drawn again, the select stays
    assert v["card1_title"] == "Version 2.1.0"
    assert v["card1_came"] == "Came on 9 Mar · 7 days · 12,345 new users" and v["card1_sure"]
    mini, big = v["card1_tables"]
    assert mini == [["", "2.1.0", "2.0.0 (previous)", "Change"], ["Splash → Home", "63.6%", "60.0%", "+3.6 pts"],
                    ["Language", "50.0%", "60.0%", "−10.0 pts"], ["Intro", "—", "50.0%", "—"]]   # an app step only when one side has it; Permission: the app has none
    assert big == [["Country", "Home % · users", "2.0.0 (previous)", "Change"], ["[XA] Name XA", "66.7% 5,000", "66.7% 8,000", "0.0 pts"],
                   ["[XB] Name XB", "55.6% 3,000", "—", "—"], ["Other countries", "65.8% 4,345", "—", "—"]]   # 2.0.0 has no XB of its own: its rest is another group
    assert v["card1_big"] == "Big countries · countries from 5 of 7 days (2.1.0)"          # N of M only when N < M
    assert v["card1_note"] == "sirf un dino ke naye user jab is version pe 5%+ naye user the · countries: jahan app ke roz 100+ naye user the · compare sirf 200+ Splash users pe, warna data kam · neeche ke cards sab versions ke hain"
    assert v["card2_big"] == "Big countries · countries from 0 of 10 days (1.9)"             # its own 14 of 14: no word; 1.9 has no country data: why its column is empty
    assert v["card2_came"] == "Came on 20 Feb · 14 days · 20,000 new users"                # 14 of 14: no "countries from" part
    assert [r[0] for r in v["card2_tables"][1]] == ["Country", "[XA] Name XA", "[XC] Name XC", "Other countries"]
    assert v["card2_tables"][0][1] == ["Splash → Home", "60.0%", "50.0%", "+10.0 pts"]


def test_version_oldest_has_no_previous_column_and_unsure_is_marked(out):
    v = out["ver"]
    assert v["card3_came"] == "Came on 1 Feb · 10 days · 5,000 new users · ≈ lagbhag · abhi pakka nahi"     # read in part + not final
    assert v["card3_tables"] == [[["", "1.9"], ["Splash → Home", "50.0%"]]] and not v["card3_big"]   # no previous, no step, no country table


def test_version_few_users_are_not_compared_and_the_first_day_is_on_or_before(out):
    v = out["ver"]["small"]
    assert v["opts"] == ["4.0 · 9 Mar · 12,345 users · Home 63.6%", "3.9 · 8 Mar · 30 users · Home 50.0%",
                         "3.8 · by 5 Jan · 20,000 users · Home 60.0%"]                       # there on the data's first day: "by"
    mini, big = v["4.0"]["t"]
    assert mini == [["", "4.0", "≈ 3.8 (previous)", "Change"], ["Splash → Home", "63.6%", "60.0%", "+3.6 pts"],       # ≈: 3.8 is not final
                    ["Language", "50.0%", "45.0%", "+5.0 pts"]]                                 # 3.9 (26 Splash users) is stepped over; 200 is enough
    assert big[2] == ["[XB] Name XB", "50.3% 230", "40.0% 300", "data kam"]                 # a country with 199 Splash users
    assert big[1] == ["[XA] Name XA", "66.7% 5,000", "66.0% 12,000", "+0.7 pts"]            # Change = the two shown numbers (66.67 − 66.04 would say +0.6)
    assert big[3:] == [["Other countries", "65.8% 4,345", "50.0% 3,000", "+15.8 pts"]]        # 3.8's rest + its XC, which this card does not name: the same group
    assert v["4.0"]["big"] == "Big countries · countries from 5 of 7 days (4.0), 5 of 7 days (3.8)"
    assert v["4.0"]["tall"] == 1                                                              # a long country list scrolls inside the card
    assert v["3.9"]["t"][0][1:] == [["Splash → Home", "50.0%", "60.0%", "data kam"], ["Language", "50.0%", "45.0%", "data kam"]]
    assert v["3.8"]["t"][0][0] == ["", "3.8"] and v["3.8"]["came"] == "Came on or before 5 Jan · 7 days · 20,000 new users · ≈ abhi pakka nahi"
    assert v["3.9"]["came"] == "Came on 8 Mar · 7 days · 30 new users · ≈ lagbhag"         # final but read in part: about, never "not sure yet"
    assert v["4.0"]["came"] == "Came on 9 Mar · 7 days · 12,345 new users"
    assert v["phone"] == "4.0 · 9 Mar · 12,345 · Home 63.6%" and v["wide"] == v["opts"][0]    # a phone's closed select has no room for "users"


def test_version_all_versions_removes_the_card_and_the_pick_is_kept_per_app(out):
    v = out["ver"]
    assert v["back_none"]
    assert v["kept"] == ["2.1.0"] and v["kept_card"]                                       # after a full redraw
    assert v["other_app"] == [""] and v["alpha_after"] == ["2.1.0"]                        # per app key
    assert v["gone"] == {"selected": [""], "n_opts": 3, "card": ""}                        # a version gone after a refresh → All versions
    assert v["back"] == [""] and v["esc"]                                                  # and it does not come back by itself; names are escaped


def test_version_row_in_both_views_and_not_without_vers(out):
    v = out["ver"]
    assert v["cc_view"] == {"picked": True, "same": True, "selected": ["2.1.0"], "order": True, "card": True, "once": 1}   # the same row + card with a country picked
    assert v["none_Gamma"] and v["none_Delta"] and v["all_apps_none"]                       # no vers / no rows / All apps: no row, no error
    assert v["loads"] == ["firstopen_cc_0123456789ab.json.gz"]                              # versions ride in the main file: no extra load


def test_version_select_moves_at_most_1px_on_a_pick(out):
    L = out["ver"]["layout"]
    for w in ("375", "1280"):
        for place, r in L[w].items():
            assert all(abs(x["row"]) <= 1 for x in r["rows"]), (w, place, r)              # the select's top, every pick
            assert any(x["h"] > 0 for x in r["rows"]) and r["rows"][-1]["h"] == 0           # the card really grew / shrank in the model


def test_version_code_rules():
    p = _page()
    a, b = p.index("const FO=(()=>{"), p.index("function renderFirstOpen(){")
    fo = p[a:b]
    assert "data-fo-ver" in fo and "fvSet(fv.value)" in fo and "id=\"fo-ver-row\"" in fo and "id=\"fo-ver-card\"" in fo
    fv = fo[fo.index("let FV={};"):fo.index("// ---- one app ----")]
    assert "fetchGzJson" not in fv and "ver-sel" not in fv and "verSet" not in fv and "DATA.ver" not in fv   # own code, nothing of the AdMob version filter
    assert "hold(()=>{ slot.innerHTML=fvCard(a); },slot,row)" in fv                         # only the card's slot, the select kept
    assert fo.count("fvRow(a)") == 3                                                         # defined once, drawn in both views
    css = re.sub(r"/\*.*?\*/", "", p[p.index("<style>"):p.index("</style>")], flags=re.S)
    assert '.screen[data-screen="firstopen"] #fo-ver-card:empty{display:none}' in css
