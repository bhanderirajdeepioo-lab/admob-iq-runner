"""🔢 App version filter — the shared fixture + node runner of tests/test_ver_p1_bqu.py, test_ver_p2_report.py and
test_ver_p3_mediation.py. SYNTHETIC only: a made-up app, three ad units, three ad sources, three versions, made-up counts.
tests/ver_frontend.js runs the page's own script on it; the tests assert hand-worked numbers (their constants are written
out by hand from the per-day tables below, never read back from the code under test).

The made-up world (page dates 29 Dec … 7 Jan, today = 8 Jan; the version files cover 31 Dec … 7 Jan: "complete_from"):
  every PER-DAY row below repeats on each day the version is out —
    version 1.9  (all 8 covered days)     unit u1 Banner Home · u2 Inter Exit · u3 Rewarded
    version 2.0  (4 days, 4 … 7 Jan)      u1 · u2 (no u3: that ad unit is gone in 2.0)
    version ""   (31 Dec only)            u1 (AdMob named no version)
  29 / 30 Dec: only the All-versions files have them (a Period day the version files do not cover)."""
import functools
import json
import os
import re
import shutil
import subprocess
from datetime import date, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
APP = "Demo Gallery"
PUB = "ca-app-pub-0000000000000001"
U1, U2, U3 = PUB + "/2001", PUB + "/2002", PUB + "/2003"
UNITS = {U1: ("Banner Home", "BANNER"), U2: ("Inter Exit", "INTERSTITIAL"), U3: ("Rewarded", "REWARDED")}
S1, S2, S3 = "7001", "7002", "7003"
SRC = {S1: "AdMob Network", S2: "Meta Audience Network (bidding)", S3: "Pangle (bidding)"}
DAYS = [(date(2025, 12, 29) + timedelta(days=i)).isoformat() for i in range(10)]     # 29 Dec … 7 Jan
TODAY, LATEST = "2026-01-08", "2026-01-07"
COV = DAYS[2:]                                                                       # 31 Dec … 7 Jan
KEY = "aaaaaaaaaaaa"
IDX = "ver_%s.json.gz" % KEY
# per version: its days; B per unit = (requests, matched, impressions, clicks, earnings micros); A per unit = {source: the same}
VERS = {
    "1.9": (COV, {U1: (1000, 800, 400, 8, 4_000_000), U2: (500, 300, 150, 3, 3_000_000), U3: (200, 100, 50, 1, 500_000)},
            {U1: {S1: (1000, 800, 300, 6, 3_000_000), S2: (900, 300, 100, 2, 1_000_000)},
             U2: {S1: (500, 300, 150, 3, 3_000_000)}, U3: {S1: (200, 100, 50, 1, 500_000)}}),
    "2.0": (COV[4:], {U1: (2000, 1500, 900, 18, 9_000_000), U2: (800, 400, 100, 2, 1_000_000)},
            {U1: {S1: (2000, 1500, 700, 14, 7_000_000), S3: (1500, 600, 200, 4, 2_000_000)},
             U2: {S1: (800, 400, 100, 2, 1_000_000), S2: (700, 200, 0, 0, 0)}}),
    "": (COV[:1], {U1: (10, 5, 2, 0, 20_000)}, {U1: {S1: (10, 5, 2, 0, 20_000)}}),
}
OLD = (100, 50, 20, 0, 100_000)                      # u1 / AdMob Network on 29 and 30 Dec: in the All-versions files only


def _month(m, versions, units, sources):
    ix = lambda L, x: L.index(x)
    f = {"v": 1, "app": PUB, "month": m, "units": [[u, UNITS[u][0], UNITS[u][1], "ANDROID"] for u in units],
         "sources": [[s, SRC[s]] for s in sources], "versions": versions, "a": [], "b": []}
    for v, (days, b, a) in VERS.items():
        if v not in versions:
            continue
        for d in days:
            if d[:7] != m:
                continue
            for u, x in b.items():
                f["b"].append([int(d[8:]), ix(units, u), ix(versions, v), *x])
            for u, ss in a.items():
                for s, x in ss.items():
                    f["a"].append([int(d[8:]), ix(units, u), ix(sources, s), ix(versions, v), *x])
    return f


def _all_rows():
    """per day: unit → B sums; (unit, source) → A sums (the All-versions files' rows)."""
    b, a = {d: {} for d in DAYS}, {d: {} for d in DAYS}
    for v, (days, bb, aa) in VERS.items():
        for d in days:
            for u, x in bb.items():
                b[d][u] = [p + q for p, q in zip(b[d].get(u, [0] * 5), x)]
            for u, ss in aa.items():
                for s, x in ss.items():
                    a[d][(u, s)] = [p + q for p, q in zip(a[d].get((u, s), [0] * 5), x)]
    for d in DAYS[:2]:
        b[d][U1] = list(OLD)
        a[d][(U1, S1)] = list(OLD)
    return b, a


def fixture(roas=True):
    b, a = _all_rows()
    unit_name = lambda u: UNITS[u][0]
    pl = [{"id": u, "name": unit_name(u), "app": APP, "format": UNITS[u][1], "health": 80, "band": "good", "change_pct": 0.05, "trend": [1, 2, 3],
           "daily": [[d, b[d][u][4], b[d][u][2], b[d][u][0], b[d][u][1], b[d][u][3]] for d in DAYS if u in b[d]]} for u in UNITS]
    pl.append({"id": PUB + "/9001", "name": "Plain Unit", "app": "Plain App", "format": "BANNER", "health": 70, "band": "good", "change_pct": 0,
               "trend": [1], "daily": [[d, 1_000_000, 10, 20, 15, 1] for d in DAYS]})
    med = {"dates": DAYS, "names": SRC, "by_app": {APP: {}}, "currency": "USD"}
    for s in SRC:
        rows = []
        for i, d in enumerate(DAYS):
            x = [sum(c[k] for (u, ss), c in a[d].items() if ss == s) for k in range(5)]     # (req, matched, impr, clicks, earn)
            if any(x):
                rows.append([i, x[4], x[2], x[1], x[0]])
        if rows:
            med["by_app"][APP][s] = rows
    bqu = {"v": 2, "dates": DAYS, "names": SRC, "units": {}}
    for u in UNITS:
        sdict = {}
        for i, d in enumerate(DAYS):
            for (uu, s), x in a[d].items():
                if uu == u and (x[0] or x[2] or x[4]):
                    sdict.setdefault(s, []).append([i, x[0], x[2], x[4]])
        bqu["units"][u] = {"n": unit_name(u), "f": UNITS[u][1], "s": sdict}
    dash = {"currency": "USD", "usd_inr": 90.0, "today_date": TODAY, "latest_complete": LATEST, "generated_at": "2026-01-08T06:00:00Z",
            "apps_catalog": [], "app_icons": {}, "app_store_ids": {}, "accounts": [], "known_accounts": [PUB],
            "apps": [{"name": n, "account": PUB, "placements": 1, "revenue": 1.0, "avg_health": 70, "platform": "Android", "ecpm": 1.0,
                      "change_pct": 0, "at_risk": 0, "declining": 0, "health_dist": [1, 0, 0]} for n in (APP, "Plain App")],
            "alerts": {"counts": {"critical": 0, "warning": 0, "improving": 0}, "items": []},
            "movers": {"increasing": [], "decreasing": []}, "kpis": {"apps": 2, "accounts": 1, "revenue": 0, "ecpm": 0},
            "placements": pl, "bqu": {APP: "bqu_x.json.gz"},
            "countries_daily": {APP: {"US": [[d, 1_000_000, 100, 200, 150, 2] for d in DAYS]}},
            "mediation": {"rows": [], "summary": {"networks": 0, "blended_fill": 0, "best_ecpm": None}, "suggestions": [],
                          "by_app": {APP: {"suggestions": [{"action": "Add Pangle", "reason": "demo"}]}}},
            "ver": {"v": 2, "from": COV[0], "to": COV[-1], "complete_from": COV[0],
                    "apps": {APP: {"idx": IDX, "months": ["2025-12", "2026-01"]}}}}
    if roas:
        dash["roas"] = {"configured": True, "by_app": {}, "unmatched_spend_usd": 0}
    off = json.loads(json.dumps(dash)); del off["ver"]
    dec = _month("2025-12", ["", "1.9"], [U3, U1, U2], [S2, S1])            # another order of units / sources / versions than January's:
    jan = _month("2026-01", ["1.9", "2.0"], [U1, U2, U3], [S1, S2, S3])      # the page maps by name, never by position
    # the index's own request counts are over ALL stored days: made huge so a dropdown that used them would show
    index = {"v": 1, "from": COV[0], "to": COV[-1], "complete_from": COV[0], "months": ["2025-12", "2026-01"], "h": {},
             "versions": [["2.0", "2026-01-04", "2026-01-07", 999_999], ["1.9", "2025-12-31", "2026-01-07", 999_999], ["", "2025-12-31", "2025-12-31", 999_999]]}
    return {"dash": dash, "dashOff": off, "med": med, "bqu": bqu, "app": APP, "days": DAYS, "idx": IDX,
            "files": {IDX: index, "ver_%s_2025-12.json.gz" % KEY: dec, "ver_%s_2026-01.json.gz" % KEY: jan}}


@functools.lru_cache(maxsize=1)
def report():
    if NODE is None:
        pytest.skip("node is not installed")
    import tempfile
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        page = f.read()
    tmp = tempfile.mkdtemp(prefix="verfe")
    try:
        with open(os.path.join(tmp, "fx.json"), "w") as f:
            json.dump(fixture(), f)
        script = max(re.findall(r"<script>(.*?)</script>", page, re.S), key=len)
        with open(os.path.join(tmp, "app.js"), "w", encoding="utf-8") as f:
            f.write(script)
        subprocess.run([NODE, "--check", os.path.join(tmp, "app.js")], check=True, capture_output=True)
        out = subprocess.run([NODE, os.path.join(ROOT, "tests", "ver_frontend.js"), os.path.join(tmp, "app.js"), os.path.join(tmp, "fx.json")],
                             check=True, capture_output=True, text=True, timeout=300, env={**os.environ, "LC_ALL": "en_US.UTF-8"})
        r = json.loads(out.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert r["errors"] == []
    return r["rep"]


TAG = re.compile(r"<[^>]*>")


def text(h):
    return re.sub(r"\s+", " ", TAG.sub(" ", h)).strip()


def rows(h):
    """every <tr> of a table → its cells' text"""
    return [[text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S)]
