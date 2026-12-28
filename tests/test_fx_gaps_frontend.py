"""💱 The month-rate gaps on the page (owner, 28 Nov 2026: "poora dashboard wahi use kare" — every ₹ at its month's rate):
the places that still took today's rate. Run for real by tests/fx_gaps_frontend.js on SYNTHETIC data (made-up names, ids,
money and rates — never a real one). Table: Jan 2026 ₹60, Feb 2026 ₹150 per $; today's rate ₹90 (what the old code used).
Every expected number is worked out by hand in the comment beside it; the $ view must stay exactly as shipped."""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
TAG = re.compile(r"<[^>]*>")


@pytest.fixture(scope="module")
def rep(tmp_path_factory):
    if NODE is None:
        pytest.skip("node is not installed")
    tmp = tmp_path_factory.mktemp("fx_gaps")
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        script = max(re.findall(r"<script>(.*?)</script>", f.read(), re.S), key=len)
    (tmp / "app.js").write_text(script, encoding="utf-8")
    subprocess.run([NODE, "--check", str(tmp / "app.js")], check=True, capture_output=True)
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "fx_gaps_frontend.js"), str(tmp / "app.js")],
                         check=True, capture_output=True, text=True, timeout=300,
                         env=dict(os.environ, LC_ALL="en_US.UTF-8"))
    r = json.loads(out.stdout)
    assert r["errors"] == []
    return r


def txt(h):
    return re.sub(r"\s+", " ", TAG.sub(" ", h))


def test_g1_unmatched_spend_total(rep):
    # $ view: the dated total ($15 on 31 Jan at ₹60 … the build's sum: $21), never the one-rate $20; ₹: the bill $20 × 90
    assert "⚠️ $21 spend abhi kisi app se match nahi" in txt(rep["g1"]["USD"])
    assert "⚠️ ₹1,800 spend abhi kisi app se match nahi" in txt(rep["g1"]["INR"])


def test_g3_mediation_lifetime_rows(rep):
    # $36 = Jan $20 + Feb $16 → ₹ 20×60 + 16×150 = ₹3,600 (today's rate: ₹3,240); eCPM $9 × 3,600/36 = ₹900.00
    u, i, n = txt(rep["g3"]["USD"]), txt(rep["g3"]["INR"]), txt(rep["g3"]["nofx"])
    assert "$36" in u and "$9.00" in u and "₹" not in u
    assert "₹3,600" in i and "₹900.00" in i and "₹3,240" not in i
    assert "₹3,240" in n and "₹810.00" in n                    # no table: as before


def test_g4_placements_app_card(rep):
    # the top bar's Period (here All time, 30 Jan – 2 Feb), as the page behind the card: splash_open 4 × $12 + old_banner
    # 2 × $6 = $60 → ₹ 36 × 60 + 24 × 150 = ₹5,760 (one rate: ₹5,400); ÷ 60,000 impressions: eCPM $1.00, ₹96.00
    u, i = txt(rep["g4"]["USD"]), txt(rep["g4"]["INR"])
    assert "$60 Revenue" in u and "$1.00 eCPM" in u and "Revenue aur eCPM: 30 Jan–2 Feb" in u
    assert "₹5,760 Revenue" in i and "₹96.00 eCPM" in i and "₹5,400" not in i
    assert "$12 Revenue $1.20 eCPM" in txt(rep["g4"]["day"])            # one day, 2 Feb: old_banner had stopped


def test_g6_country_fallback_and_placement_geo(rep):
    u, i = json.loads(rep["g6"]["USD"]), json.loads(rep["g6"]["INR"])
    # the country window's rows (Jan $20 + Feb $16): ₹3,600, eCPM ₹900.00
    assert "$36" in txt(u["cty"]) and "$9.00" in txt(u["cty"])
    assert "₹3,600" in txt(i["cty"]) and "₹900.00" in txt(i["cty"]) and "₹3,240" not in txt(i["cty"])
    # a placement's report window (no days): AA with its month split Jan $8 + Feb $4 → ₹ 8 × 60 + 4 × 150 = ₹1,080 (one
    # rate ₹150: ₹1,800), eCPM $1.20 × 1,080 / 12 = ₹108; BB without a split: ONE rate, the newest complete day's month
    # (Feb ₹150): $6 → ₹900, $0.60 → ₹90, and the card says so (kc)
    assert u["geo"] == {"rows": [["AA", 12, 1.2], ["BB", 6, 0.6]], "kc": False}
    assert i["geo"]["kc"] is True
    assert [[c, round(r, 6), round(e, 6)] for c, r, e in i["geo"]["rows"]] == [["AA", 1080, 108], ["BB", 900, 90]]


def test_g7_baseline_totals(rep):
    u, i, n = (json.loads(rep["g7"][k]) for k in ("USD", "INR", "nofx"))
    assert u == {"all": 36, "feb": 16, "win": 36, "geo": 36, "am": 36, "cur": 5}
    # all time = the build's ₹3,600; Feb alone 16 × 150; a 2-month window 20×60 + 16×150; the MTD $5 × 150 (Feb)
    assert {k: round(v, 6) for k, v in i.items()} == {"all": 3600, "feb": 2400, "win": 3600, "geo": 3600, "am": 3600, "cur": 750}
    assert n == {"all": 3240}                                   # no table: today's rate


def test_g10_roi_cut_save(rep):
    # (₹4,500 billed − ₹3,420 earned at the install weeks' rates) ÷ 2 weeks = ₹540 (old: (4,500 − 30 × 90) ÷ 2 = ₹900)
    assert "~$10/hafta" in txt(rep["g10"]["USD"])
    assert "~₹540/hafta" in txt(rep["g10"]["INR"]) and "~₹900/hafta" not in txt(rep["g10"]["INR"])


def test_g11_source_days_periods_and_phones(rep):
    g = rep["g11"]
    # Custom: 30–31 Jan $10 a day, 1–2 Feb $8 a day → ₹1,200 + ₹2,400 = ₹3,600; sessions stay 20
    assert json.loads(g["days|USD"]) == [36, 0, 0, 0, 20]
    assert [round(x, 6) for x in json.loads(g["days|INR"])] == [3600, 0, 0, 0, 20]
    # a period's row: the build's ₹ (₹3,600), not $36 × 90
    assert "$36" in txt(g["cty|USD"]) and "₹3,600" in txt(g["cty|INR"]) and "₹3,240" not in txt(g["cty|INR"])
    # a phone window 1 Jan – 2 Feb (no days): its last day's month, Feb ₹150 → ₹5,400, said on the card; $: no word
    assert "₹5,400" in txt(g["dev|INR"]) and "₹ Feb 2026 ke rate pe" in txt(g["dev|INR"])
    assert "$36" in txt(g["dev|USD"]) and "ke rate pe" not in txt(g["dev|USD"])
    # a window read by month: the build's ₹ per row — paid Jan $10 + Feb $10 = ₹600 + ₹1,500 = ₹2,100, push Jan $4 = ₹240,
    # the row ₹2,340 (one rate ₹150: ₹3,000 / ₹600 / ₹3,600); no one-rate word; $ as shipped
    i90, u90 = txt(g["dv90|INR"]), txt(g["dv90|USD"])
    assert "XP-3 ₹2,340 ₹2,100" in i90 and "₹240" in i90 and "ke rate pe" not in i90
    assert not any(x in i90 for x in ("₹3,000", "₹3,600", "₹600 "))
    assert "$20" in u90 and "$4" in u90
