"""🆕 First open tab — EXACT COUNTS on the page. tests/firstopen_exact_frontend.js runs the FO module of
frontend/index.html for real (a node vm, the stubs of tests/firstopen_frontend.js) on SYNTHETIC data made up there; checked
here: a row whose First opens / Splash / Home came from the country store's exact read (x = 1) has no "≈" on its day,
only on the steps that stay sampled (Language, Incl. late open); a sampled row keeps its day "≈" (and no other); an
unsampled row none; All apps: Splash → Home with no "≈" when the week's three are exact, Incl. late open and the steps
with "≈" from "sample_other"; the app's note says which numbers are exact. Skipped where node is not installed. No real
data."""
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
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "firstopen_exact_frontend.js"), PAGE],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert o["errors"] == []
    return o


def test_an_exact_row_marks_only_the_steps_that_stay_sampled(out):
    assert out["x_day_plain"] and out["x_smp_cells"] == 2 and out["x_lang_smp"]


def test_a_sampled_row_keeps_its_day_mark_and_an_unsampled_row_has_none(out):
    assert out["s_day_smp"] and out["u_none"]


def test_all_apps_marks_from_sample_and_sample_other(out):
    assert out["all_s2h_plain"] and out["all_any_smp"] and out["all_steps_smp"]


def test_the_apps_note_says_which_numbers_are_exact(out):
    assert out["note_pct"] and out["note_exact"]


def test_a_day_read_with_a_larger_share_says_that_share(out):
    assert out["b_marks"] == "sirf ~50% data,sirf ~20% data,sirf ~20% data" and out["note_share"]


def test_the_small_tables_columns_are_marked_like_the_day_rows(out):
    """≈ on a column: its First opens / Splash / Home were read with that share of the events; on Incl. late open: that
    number alone comes from the weaker read (it may be the lower one of the two)."""
    assert (out["mini_head"], out["mini_late"]) == (",,", "≈,≈,≈,")
    assert (out["mini_head2"], out["mini_late2"]) == ("~20%,~50%,~50%", ",≈,≈,")


def test_today_and_yesterday_are_the_propertys_own_days(out):
    """Also in the morning, before the new day's first read: Today "—", Yesterday the last day read (not the one before)."""
    assert (out["mini_read"], out["mini_morning"], out["mini_old_file"]) == ("59%,58%", "—,59%", "59%,58%")


def test_the_charts_tip_never_calls_an_exact_day_sampled():
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    assert "const SHR=r=>r[IX.x]||r[IX.sample];" in page and "${(SHR(d)??1)<1?`<br>≈ GA4 sampling:" in page
