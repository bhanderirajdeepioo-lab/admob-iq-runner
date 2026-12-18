"""First open — the app's own events on the page (owner, 18 Dec 2026: "app ka event vala bhi chahiye"; first-time users
only): tests/firstopen_events_frontend.js runs the FO module of frontend/index.html in a node vm on synthetic data — the
small table's event rows over the screens' own windows, the note, a country's rows, the By country board's event columns
over This month, and nothing of it for an app with no events. Skipped where node is not installed. No real data."""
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
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "firstopen_events_frontend.js"), PAGE],
                       check=True, capture_output=True, text=True, timeout=120)
    rep = json.loads(r.stdout)
    assert not rep["errors"], rep["errors"]
    return rep["out"]


def test_the_small_table_has_the_event_rows_over_the_screens_windows(out):
    assert out["head"] == [["📲 App events · sirf pehli baar aaye users"]]          # one cell across the table
    assert out["ev_rows"] == [["Opened app", "50%", "90%", "80%", "70%"],          # Today · Yesterday · last 7 final days · the 28 before
                              ["Splash → Language", "40%", "33%", "50%", "50%"],   # usual: only the days Language was read (not 35 ÷ 70 × 21/28)
                              ["Splash → Home", "80%", "50%", "75%", "50%"]]
    assert out["screens_same"] == [["Splash → Home", "89%", "89%", "89%", "89%"]]  # the screens' rows as they were


def test_the_note_names_the_events_and_says_why_they_differ(out):
    n = out["note"]
    assert "Splash = app_splash_created · Language = lang_open · Home = app_home_created · events badle 1 Sep" in n
    assert "jo users us din pehli baar aaye (install ka din)" in n and "kisi bhi session me, har user ek baar" in n
    assert "Screen GA4 khud ginta hai, event app bhejta hai" in n and "pehle session" not in n
    assert "Firebase ka Events report period se pehle aaye purane users ko bhi ginta hai" in n


def test_the_board_has_the_two_event_columns_users_and_share_this_month(out):
    h = out["board_head"]
    assert h[h.index("Opened app") + 1:h.index("Opened app") + 3] == ["Splash · app event", "Home · app event"]
    b = out["board"]
    assert b["all"][-3:-1] == ["1,005 75%", "735 73%"]           # Σ of the day totals (GA4's "(not set)" in), 1 – 14 Sep
    assert b["XA"][-3:-1] == ["650 83%", "520 80%"]              # a day XA had nobody: no row, nothing added
    assert b["XB"][-3:-1] == ["280 67%", "140 50%"]
    assert b["XC"][-3:-1] == ["5 100%", "5 100%"] and b["XC"][6] == "—"   # a country only the events named: its own row
    assert b["un"][-3:-1] == ["70 50%", "70 100%"]               # Not named = the totals − every named country
    assert out["board_note"] and out["board_lim"]


def test_a_country_view_has_its_event_rows_and_an_app_without_events_none(out):
    assert out["cc_rows"] == [["Opened app", "83%", "—", "83%", "83%"], ["Splash → Home", "80%", "—", "80%", "80%"]]
    assert out["cc_note"]                                         # the note, with the country file's events only
    assert out["bare"] is False
