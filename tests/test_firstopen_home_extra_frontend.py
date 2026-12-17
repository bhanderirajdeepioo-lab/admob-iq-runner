"""First open Home past the steps — the page-side branches the main frontend suite left open (found by a mutation run):
the country view's Today / Yesterday and month cells with days that have no Home, the period board of a country with no
Home day, a day with a Home but no Splash. tests/firstopen_home_extra.js runs the FO module of frontend/index.html in a
node vm on synthetic data. Skipped where node is not installed. No real data."""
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
    r = subprocess.run([NODE, os.path.join(ROOT, "tests", "firstopen_home_extra.js"), PAGE],
                       check=True, capture_output=True, text=True, timeout=120)
    rep = json.loads(r.stdout)
    assert not rep["errors"], rep["errors"]
    return rep["out"]


def test_the_country_views_cells_skip_the_days_with_no_home(out):
    assert out["is_cc_view"]
    assert out["mini"] == ["Splash → Home", "—", "25%", "50%", "50%"]          # today has no Home: "—"; yesterday 2 of 8
    assert out["month"][-3:] == ["12 · 3d", "50%", "80%"]                            # Σ Home 12 ÷ Σ Splash of the 3 days with a Home (24), not ÷ 48


def test_a_country_with_no_home_day_has_no_home_share_and_a_day_with_no_splash_none_either(out):
    assert out["board_nohome"][-4:] == ["20", "—", "80%", "100%"]                # a Splash but no Home day: "—" (not NaN / 0 %)
    assert out["day_zero"][-2] == "—"                                           # 0 Home of 0 Splash: "—" (not NaN)
    assert out["chart"]                                                         # … and no point in the chart's Home line (no NaN)
