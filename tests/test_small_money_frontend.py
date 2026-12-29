"""Small money keeps its cents (owner, 4 Dec 2026: a new partner's day under $1 read "REVENUE $0", and every tick of the
Overview revenue chart read "$0"). The page's money() runs in node with $ and no conversion; no real data."""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _page():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        return f.read()


def test_money_keeps_cents_below_ten_dollars_and_the_trend_axis_uses_it():
    page = _page()
    m = re.search(r"const MNF=[^\n]*\nconst money=\(n\)=>\{.*?\};", page, re.S)          # (with its number formatters)
    assert m, "money() not found"
    js = "const csym=()=>'$', cfx=()=>1;\n" + m.group(0) + \
         "\nconsole.log(JSON.stringify([0.42, 0.004, 5.43, 9.96, 12.7, 123.4].map(money)));"
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["$0.42", "$0", "$5.4", "$10", "$13", "$123"]
    assert "{fmt:v=>Math.abs(v*cfx())<10?money(v):csym()+fmtN(v*cfx())," in page     # the axis: $0.1 / $0.2, not "$0"
