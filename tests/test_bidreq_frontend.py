"""📡 Meta revenue / AdMob revenue — two Overview tiles (All apps and each app, on the top bar's Period: Estimated earnings of
Meta bidding / of AdMob Network + its Waterfall line) and, behind a tap on either, the Ad units · mediation page:
  * All apps: one row per app with an AdMob or Meta row in the Period — App · AdMob revenue · Meta revenue · Mediation
    "N/M units" (of its ad units with a request in the Period, those where a network other than AdMob's own lines got one,
    from DATA.bqu_sum) — most AdMob revenue first, All apps last; a row opens its app;
  * an app: its row and its ad units card (bqu_<key>.json.gz): Ad unit · Mediation (✅ + the other networks / ⏳ Baaki) ·
    AdMob revenue · Meta revenue, most AdMob revenue first; a unit with no request in the Period is left out.
The developer copy (window.__DEV_VIEW__) shows no money: mediation only, its tiles read-only as they were.

The numbers are the mediation file the page already ships (mediation_daily.json, date × app × ad source → [revenue,
impressions, matched, requests]), the ad units file (unit × source × day → [requests, impressions, earnings]) and the
dashboard's bqu_sum. AdMob = "AdMob Network" + "AdMob Network Waterfall"; Meta = "Meta Audience Network (bidding)" only;
other sources (the Meta waterfall line, a third network) never count in either revenue; a Period with a day the mediation
file lacks shows "—", never a part-sum.

tests/bidreq_frontend.js runs the page's own script on the SYNTHETIC files below (made-up apps, units, source ids and
counts); every expected number here is worked out by hand from the per-day values, not through the code under test. The
ad units file is a synthetic file of its own (its unit sums are not the mediation file's app sums). Node runs with
LC_ALL=en_US.UTF-8: the page formats with toLocaleString(), which follows the machine's locale."""

import html as H
import json
import os
import re
import shutil
import subprocess
from datetime import date, timedelta

import pytest

from admob_iq.api.dataservice import mediation_units_summary

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
TAG = re.compile(r"<[^>]*>")

DAYS = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(10)]     # 1 … 10 Jan
TODAY = DAYS[-1]                                                                     # 10 Jan: the build's partial day
GAP = "2026-01-04"                                     # a day neither the page's dates nor the files have (a real file has one)
AXIS = [d for d in DAYS if d != GAP]
ADM, ADM_WF, META, META_WF, OTHER = "9001", "9002", "9003", "9004", "9005"
NAMES = {ADM: "AdMob Network", ADM_WF: "AdMob Network Waterfall", META: "Meta Audience Network (bidding)",
         META_WF: "Meta Audience Network", OTHER: "Pangle (bidding)"}
REV = {ADM: 20_000_000, ADM_WF: 5_000_000, META: 12_000_000, META_WF: 3_000_000, OTHER: 40_000_000}   # micros per app-day
APPS = ["Demo Gallery", "Puzzle Quest", "Alpha Tools", "Tiny Notes", "Echo Radio", "Quiet App"]   # Quiet App: no mediation rows


def _per_day(app, d):
    """{source: (matched, requests)} of one app on one day — the made-up values every expectation below is built from."""
    today = d == TODAY
    if app == "Demo Gallery":
        return {ADM: (40_000, 20_000 if today else 50_000), META: ((2_000, 16_000) if today else (8_000, 40_000)),
                ADM_WF: (5_000, 9_999), META_WF: (777, 7_777), OTHER: (100, 1_111)}       # META_WF / OTHER: never revenue
    if app in ("Puzzle Quest", "Alpha Tools"):                                          # the same numbers: a tie
        return {ADM: (2_000, 1_000 if today else 3_000)}
    if app == "Tiny Notes":
        out = {}
        if d >= "2026-01-06":
            out[ADM] = (2_000, 800 if today else 2_500)
        if d >= "2026-01-08":
            out[META] = (0, 200 if today else 500)                                     # bids, never a win
        return out
    if app == "Echo Radio" and d >= "2026-01-07":                                       # Meta bidding only, no AdMob Network
        return {META: (100, 400) if today else (300, 1_200)}
    return {}


def _med():
    by_app = {}
    for app in APPS:
        srcs = {}
        for i, d in enumerate(AXIS):
            for k, (m, q) in _per_day(app, d).items():
                srcs.setdefault(k, []).append([i, REV[k], m // 2, m, q])
        if srcs:
            by_app[app] = srcs
    return {"dates": AXIS, "names": NAMES, "by_app": by_app, "currency": "USD"}


# 📡 Demo Gallery's ad units file (build_mediation_units' v 2 shape, the days of AXIS): per unit its name, format and per
# source (requests, impressions, USD earned) every day — or only on the day indexes given (0 = 1 Jan … 7 = 9 Jan, 8 = today)
SRC = {"ADM": "AdMob Network", "WF": "AdMob Network Waterfall", "META": "Meta Audience Network (bidding)",
       "MWF": "Meta Audience Network", "PNG": "Pangle (bidding)", "LIFT": "Liftoff Monetize (bidding)"}
UNITS = {
    "u01": ("Banner Home", "BANNER", {"ADM": (10_000, 5_000, 3), "WF": (3_000, 500, 1), "META": (9_900, 100, 2)}),
    "u02": ("Inter Exit", "INTERSTITIAL", {"ADM": (5_000, 2_000, 6), "META": (3_000, 900, 5), "PNG": (2_000, 0, 4)}),
    "u03": ("Rewarded", "REWARDED", {"ADM": (4_000, 3_000, 7)}),
    "u04": ("Native Small", "NATIVE", {"ADM": (100, 0, 0)}),                          # requests, never earned: $0
    "u05": ("Old Unit", "BANNER", {"ADM": (700, 600, 1, [0])}),                       # 1 Jan only
    "u06": ("Splash Open", "APP_OPEN", {"ADM": (2_000, 1_500, 2), "WF": (1_500, 900, 3)}),
    "u07": ("Inter Boost", "INTERSTITIAL", {"ADM": (5_000, 0, 1), "LIFT": (6_500, 3_000, 9), "PNG": (7_000, 100, 2)}),
    "u08": ("WF Only", "BANNER", {"WF": (1_900, 600, 2)}),                            # AdMob's waterfall line alone
    "u09": ("Meta WF Line", "BANNER", {"ADM": (1_000, 800, 1), "MWF": (800, 300, 3)}),   # Meta's waterfall line: not Meta revenue
    "u10": ("Pangle Only", "NATIVE", {"PNG": (500, 200, 2)}),                         # no AdMob row at all
    "u11": ("Late Earn", "BANNER", {"ADM": (0, 0, 1)}),                               # earnings, never a request: left out
    "u12": ("Meta Zero", "REWARDED", {"ADM": (2_000, 1_000, 2), "META": (1_000, 0, 0)}),   # Meta's row, $0
    "u13": ("New Unit", "BANNER", {"ADM": (3_000, 2_000, 4, [6, 7, 8]), "META": (2_000, 500, 1, [7])}),
    "u14": ("Meta Gone", "INTERSTITIAL", {"ADM": (3_000, 2_000, 3), "META": (1_500, 400, 2, [0, 1])}),
}


def _bqu(v=2):
    units = {}
    for u, (n, f, srcs) in UNITS.items():
        s = {}
        for k, x in srcs.items():
            req, imp, usd, days = (x + (range(len(AXIS)),))[:4]
            s[k] = [[i, req, imp, usd * 1_000_000][:3 if v == 1 else 4] for i in days]
        units[u] = {"n": n, "f": f, "s": s}
    return {"v": v, "dates": AXIS, "names": SRC, "units": units}


# DATA.bqu_sum by hand — Demo Gallery: what mediation_units_summary makes of the file above (checked below); 4 Jan (not a
# file day) splits an every-day run. The others: made-up units (Tiny Notes' t3: a run on 4 Jan only, a day no Period has;
# t4's runs end the day before Yesterday); Alpha Tools has none; Quiet App has no list row (no AdMob / Meta row)
EVERY = [["2026-01-01", "2026-01-03"], ["2026-01-05", "2026-01-10"]]
BQU_SUM = {
    "Demo Gallery": {"u01": {"a": EVERY, "m": EVERY}, "u02": {"a": EVERY, "m": EVERY}, "u03": {"a": EVERY},
                     "u04": {"a": EVERY}, "u05": {"a": [["2026-01-01", "2026-01-01"]]}, "u06": {"a": EVERY},
                     "u07": {"a": EVERY, "m": EVERY}, "u08": {"a": EVERY}, "u09": {"a": EVERY, "m": EVERY},
                     "u10": {"a": EVERY, "m": EVERY}, "u12": {"a": EVERY, "m": EVERY},
                     "u13": {"a": [["2026-01-08", "2026-01-10"]], "m": [["2026-01-09", "2026-01-09"]]},
                     "u14": {"a": EVERY, "m": [["2026-01-01", "2026-01-02"]]}},
    "Puzzle Quest": {"p1": {"a": [["2026-01-01", "2026-01-10"]]},
                     "p2": {"a": [["2026-01-01", "2026-01-03"]], "m": [["2026-01-02", "2026-01-02"]]}},
    "Tiny Notes": {"t1": {"a": [["2026-01-06", "2026-01-10"]], "m": [["2026-01-08", "2026-01-10"]]},
                   "t2": {"a": [["2026-01-01", "2026-01-02"], ["2026-01-09", "2026-01-09"]]},
                   "t3": {"a": [["2026-01-04", "2026-01-04"]], "m": [["2026-01-04", "2026-01-04"]]},
                   "t4": {"a": [["2026-01-01", "2026-01-08"]], "m": [["2026-01-01", "2026-01-08"]]}},
    "Echo Radio": {"e1": {"a": [["2026-01-07", "2026-01-10"]], "m": [["2026-01-07", "2026-01-10"]]}},
    "Quiet App": {"q1": {"a": [["2026-01-01", "2026-01-10"]], "m": [["2026-01-01", "2026-01-10"]]}},
}


def _dash(roas=None, summary=True):
    rows = [[d, 5_000_000, 2_000, 3_000, 2_500, 10] for d in AXIS]
    d = {"currency": "USD", "usd_inr": 90.0, "today_date": TODAY, "latest_complete": DAYS[-2],
         "generated_at": "2026-01-10T06:00:00Z", "apps_catalog": [], "app_icons": {}, "app_store_ids": {},
         "accounts": [], "known_accounts": ["pub-0000000000000001"],
         "apps": [{"name": n, "account": "pub-0000000000000001", "placements": 1, "revenue": 1.0, "avg_health": 70,
                   "platform": "Android", "ecpm": 1.0, "change_pct": 0, "at_risk": 0, "declining": 0,
                   "health_dist": [1, 0, 0]} for n in APPS],
         "alerts": {"counts": {"critical": 0, "warning": 0, "improving": 0}, "items": []},
         "movers": {"increasing": [], "decreasing": []}, "kpis": {"apps": len(APPS), "accounts": 1, "revenue": 0, "ecpm": 0},
         "placements": [{"id": "ca-app-pub-0000000000000001/%d" % (1000 + i), "name": "unit_%d" % i, "app": n, "daily": rows}
                        for i, n in enumerate(APPS)],
         "bqu": {"Demo Gallery": "bqu_x.json.gz"}}                  # only Demo Gallery has an ad units file
    if summary:
        d["bqu_sum"] = BQU_SUM
    if roas is not None:
        d["roas"] = roas
    return d


W7 = AXIS[1:8]                                         # the page's "Last 7 days": its last 7 complete dates (2, 3, 5 … 9 Jan)
WINDOWS = {"y": ["2026-01-09"], "today": [TODAY], "w7": W7, "all": AXIS[:8]}
# by hand. Per day: Demo 50,000 AdMob / 40,000 Meta / 8,000 won (today 20,000 / 16,000 / 2,000); Puzzle and Alpha 3,000
# AdMob (today 1,000); Tiny 2,500 AdMob from 6 Jan and 500 Meta from 8 Jan, never won (today 800 / 200); Echo 1,200 Meta /
# 300 won from 7 Jan, no AdMob (today 400 / 100). (bqWin's request sums: the Period guard's own numbers, no longer shown.)
EXP = {
    "y": {"Demo Gallery": [50_000, 40_000, 8_000], "Puzzle Quest": [3_000, 0, 0], "Alpha Tools": [3_000, 0, 0],
          "Tiny Notes": [2_500, 500, 0], "Echo Radio": [0, 1_200, 300]},
    "today": {"Demo Gallery": [20_000, 16_000, 2_000], "Puzzle Quest": [1_000, 0, 0], "Alpha Tools": [1_000, 0, 0],
              "Tiny Notes": [800, 200, 0], "Echo Radio": [0, 400, 100]},
    "w7": {"Demo Gallery": [350_000, 280_000, 56_000], "Puzzle Quest": [21_000, 0, 0], "Alpha Tools": [21_000, 0, 0],
           "Tiny Notes": [10_000, 1_000, 0], "Echo Radio": [0, 3_600, 900]},
    "all": {"Demo Gallery": [400_000, 320_000, 64_000], "Puzzle Quest": [24_000, 0, 0], "Alpha Tools": [24_000, 0, 0],
            "Tiny Notes": [10_000, 1_000, 0], "Echo Radio": [0, 3_600, 900]},
}
TOT = {"y": [58_500, 41_700, 8_300], "today": [22_800, 16_600, 2_100], "w7": [402_000, 284_600, 56_900],
       "all": [458_000, 324_600, 64_900]}
# bqNM's own windows: 3 … 5 Jan (4 Jan is not a date of it: t3 never counts), and a Period handed in out of order
NM_WINDOWS = {"y": ["2026-01-09"], "w7": W7, "all": AXIS[:8], "around_gap": ["2026-01-03", "2026-01-05"],
              "unsorted": ["2026-01-09", "2026-01-02", "2026-01-05"], "today": [TODAY]}


@pytest.fixture(scope="module")
def page_html():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def rep(tmp_path_factory, page_html):
    if NODE is None:
        pytest.skip("node is not installed")
    tmp = tmp_path_factory.mktemp("bidreq")
    fx = {"dash": _dash(), "dashAds": _dash({"configured": True, "by_app": {}, "unmatched_spend_usd": 0}),
          "dashOld": _dash(summary=False), "med": _med(), "windows": WINDOWS, "nmWindows": NM_WINDOWS,
          "gapIn": ["2026-01-03", GAP, "2026-01-05"], "other": OTHER,
          "apps": ["Demo Gallery", "Puzzle Quest", "Tiny Notes", "Echo Radio", "Quiet App"], "bqu": _bqu(), "bqu1": _bqu(1)}
    (tmp / "fx.json").write_text(json.dumps(fx))
    script = max(re.findall(r"<script>(.*?)</script>", page_html, re.S), key=len)
    (tmp / "app.js").write_text(script, encoding="utf-8")
    subprocess.run([NODE, "--check", str(tmp / "app.js")], check=True, capture_output=True)
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "bidreq_frontend.js"), str(tmp / "app.js"), str(tmp / "fx.json")],
                         check=True, capture_output=True, text=True, timeout=300,
                         env={**os.environ, "LC_ALL": "en_US.UTF-8"})   # toLocaleString() follows the locale (en_IN: 3,21,000)
    r = json.loads(out.stdout)
    assert r["errors"] == []
    return r["rep"]


def test_the_hand_written_summary_is_what_the_build_makes_of_the_ad_units_file():
    """The page's fixture and the build agree: mediation_units_summary on the ad units file above gives Demo Gallery's
    bqu_sum as written by hand (the Waterfall is AdMob's own, the Meta waterfall line another network, Late Earn — no
    request — left out, 4 Jan splits a run). v 1 files (no earnings) give the same."""
    assert mediation_units_summary({"Demo Gallery": _bqu()}) == {"Demo Gallery": BQU_SUM["Demo Gallery"]}
    assert mediation_units_summary({"Demo Gallery": _bqu(1)}) == {"Demo Gallery": BQU_SUM["Demo Gallery"]}


# ── the Period guard ───────────────────────────────────────────────────────────────────────────
def test_the_period_sums_count_only_admob_network_and_meta_bidding(rep):
    for k, exp in EXP.items():
        got = rep["win"][k]
        assert got["ok"] is True, k
        assert got["apps"] == exp, k                       # waterfall lines, a third network, an app without rows: never in it
        assert got["t"] == TOT[k], k


def test_states_never_show_a_part_sum(rep):
    s = rep["states"]
    assert s["notYet"] == {"ok": False, "why": "load"} and s["loading"] == {"ok": False, "why": "load"}
    assert s["failed"] == {"ok": False, "why": "err"}
    assert s["empty"] == {"ok": False, "why": "none"} and s["noWin"] == {"ok": False, "why": "none"}
    assert s["before"] == {"ok": False, "why": "none"}     # a Period starting before the file: "—", not the part inside it
    assert s["after"] == {"ok": False, "why": "none"}
    assert s["gapIn"] == {"ok": False, "why": "none"}      # a Period day inside the file's range that it lacks: the same
    assert s["afterStale"] == {"ok": False, "why": "load"}         # the file of an older build: the new one is on its way
    assert s["afterStaleFailed"] == {"ok": False, "why": "err"}
    assert s["staleCovered"] == {"ok": True, "apps": EXP["y"], "t": TOT["y"]}   # an older file with every day: its numbers
    # …but never its last day (that build's partial day) as a whole one: on its way, or "couldn't load"
    assert s["staleLastDay"] == {"ok": False, "why": "load"} and s["staleLastDayFailed"] == {"ok": False, "why": "err"}
    assert s["staleWeek"] == {"ok": True, "apps": EXP["w7"], "t": TOT["w7"]}
    assert s["noSource"] == {"ok": False, "why": "src"}
    assert s["noMeta"] == {"ok": True, "apps": {"Demo Gallery": [50_000, 0, 0], "Puzzle Quest": [3_000, 0, 0],
                                                "Alpha Tools": [3_000, 0, 0], "Tiny Notes": [2_500, 0, 0]},
                           "t": [58_500, 0, 0]}            # no Meta source at all: AdMob still counts, Echo has nothing left
    assert s["namesCase"] == {"ok": True, "apps": EXP["y"], "t": TOT["y"]}      # AdMob's names, any case / spacing


def test_the_cache_never_answers_for_another_file_or_period(rep):
    c = rep["cache"]
    assert c["first"] == TOT["y"] and c["again"] == TOT["y"]
    assert c["other"] == [58_500, 40_000, 8_000]           # 6 Jan: no Tiny / Echo Meta yet
    assert c["newFile"] == [117_000, 83_400, 16_600]       # a new file (requests and wins doubled), the same Period


# ── the tiles ──────────────────────────────────────────────────────────────────────────────────
KEYS = "if(event.key==='Enter'||event.key===' '){event.preventDefault();bqOpen()}"


def _tile(h):
    m = re.match(r'<div class="card kpi mk-kpi( mk-tap)?" data-mk="(meta|admob)" title="([^"]*)"'
                 r'(?: role="button" tabindex="0" onclick="bqOpen\(\)" onkeydown="([^"]*)"><span class="mk-hint" aria-hidden="true">(<span class="mk-hw">[^<]*</span>→)</span>|>)'
                 r'<div class="l">([^<]*)</div><div class="v[^"]*">([^<]*)</div><div class="d muted">([^<]*)</div></div>$', h, re.S)
    assert m, h
    tap, kind, title, keys, hint, label, v, d = m.groups()
    assert bool(tap) == (hint is not None) and keys in (None, KEYS)
    hint = TAG.sub("", hint) if hint is not None else None      # "Apps →" (the word hides on a phone: .mk-hw)
    return {"kind": kind, "title": H.unescape(title), "hint": hint, "label": label, "v": v, "d": d}


# by hand, USD per app-day: AdMob (ADM 20 + ADM_WF 5) Demo 25, Puzzle 20, Alpha 20, Tiny 20 (from 6 Jan); Meta (META 12 only)
# Demo 12, Tiny 12 (from 8 Jan), Echo 12 (from 7 Jan). META_WF (3) and OTHER (40) never count.
REVT = {"y": (85, 36), "today": (85, 36), "w7": (535, 144), "all": (600, 156)}
TIP_MIDDLE = " ki Estimated earnings — AdMob report ka “Estimated earnings” column, upar wale Period me. Revenue tile me ye shamil hai (Revenue = saare networks)."
TIP = {"meta": "Meta Audience Network (bidding)" + TIP_MIDDLE, "admob": "AdMob Network + AdMob Network Waterfall" + TIP_MIDDLE}


def test_all_apps_tiles_by_period_open_the_app_list(rep):
    for r, w in (("today", "today"), ("yesterday", "y"), ("7d", "w7"), ("all", "all")):
        x = rep["tiles"]["all|" + r]
        assert x["win"] == WINDOWS[w], r
        meta, adm = (_tile(h) for h in x["t"])
        assert meta["label"] == "Meta revenue" and adm["label"] == "AdMob revenue"
        assert meta["v"] == "$%d" % REVT[w][1] and adm["v"] == "$%d" % REVT[w][0], r
        assert meta["d"] == "Meta (bidding) · " + x["label"] and adm["d"] == "AdMob + Waterfall · " + x["label"], r
        assert meta["title"] == TIP["meta"] + " Tap = har app ka.\n$%d.00" % REVT[w][1], r
        assert adm["title"] == TIP["admob"] + " Tap = har app ka.\n$%d.00" % REVT[w][0], r
        assert meta["hint"] == adm["hint"] == "Apps →", r
    assert rep["tiles"]["all|7d"]["label"].endswith("7d")


def test_an_apps_tiles_are_its_own_numbers_and_open_its_ad_units_only_with_their_file(rep):
    want = {"Demo Gallery": ("$84", "$175"), "Puzzle Quest": ("—", "$140"), "Tiny Notes": ("$24", "$80"),
            "Echo Radio": ("$36", "—"), "Quiet App": ("—", "—")}
    for app, (mv, av) in want.items():
        x = rep["tiles"]["app|" + app]
        meta, adm = (_tile(h) for h in x["t"])
        assert (meta["v"], adm["v"]) == (mv, av), app
        assert meta["d"] == ("Meta (bidding)" if mv != "—" else "no Meta") + " · " + x["label"], app
        assert adm["d"] == ("AdMob + Waterfall" if av != "—" else "no AdMob") + " · " + x["label"], app
        tap = app == "Demo Gallery"                            # the only app with an ad units file (DATA.bqu)
        for t in (meta, adm):
            assert t["hint"] == ("Units →" if tap else None), app
            assert (" Tap = is app ke ad units." in t["title"]) is tap and "Tap = har app ka" not in t["title"], app
        for h in x["t"]:
            assert ("onclick" in h) is tap and "<button" not in h
        assert "\n$" not in (meta["title"] if mv == "—" else "") + (adm["title"] if av == "—" else "")   # no amount without rows
    assert _tile(rep["tiles"]["app|Demo Gallery"]["t"][0])["title"] == TIP["meta"] + " Tap = is app ke ad units.\n$84.00"


def test_the_developer_copys_tiles_stay_read_only(rep):
    """As they were before this page came back: the same tile, no button (All apps, and an app with its ad units file)."""
    for a, usd in (("", {"meta": 144, "admob": 535}), ("Demo Gallery", {"meta": 84, "admob": 175})):
        for h in rep["tiles"]["dev|" + a]["t"]:
            t = _tile(h)
            assert t["v"] == "$%d" % usd[t["kind"]] and t["title"] == TIP[t["kind"]] + "\n$%d.00" % usd[t["kind"]], a
            assert t["hint"] is None and "onclick" not in h and "mk-tap" not in h and 'role="button"' not in h, a


def test_a_tile_opens_the_page_from_the_keyboard_too(rep):
    assert rep["keys"] == {"open": 2, "prevented": 2}              # Enter and Space open it (no page scroll); others don't


def test_in_inr_the_tiles_convert_at_the_dashboards_rate(rep):
    meta, adm = (_tile(h) for h in rep["inr"]["t"])
    assert rep["inr"]["sym"] == "₹"
    assert adm["v"] == "₹48,150" and meta["v"] == "₹12,960"          # 535 × 90 and 144 × 90
    assert "\n$535.00" in adm["title"] and "\n$144.00" in meta["title"]   # the title keeps the exact USD


def test_tiles_while_loading_failed_or_empty(rep):
    for k, v, why in (("loading", "…", None), ("failed", "—", "couldn't load"), ("empty", "—", "no mediation data")):
        x = rep["tiles"][k]
        meta, adm = (_tile(h) for h in x["t"])
        assert meta["v"] == v and adm["v"] == v, k
        if why is None:      # loading: the same caption as with the numbers — the tile never changes size when they land
            assert meta["d"] == "Meta (bidding) · " + x["label"] and adm["d"] == "AdMob + Waterfall · " + x["label"]
        else:
            assert meta["d"] == why + " · " + x["label"] and adm["d"] == why + " · " + x["label"], k
        assert "\n$" not in meta["title"] + adm["title"]
        assert meta["hint"] == adm["hint"] == "Apps →", k        # still a way into the page (it says the same there)
    x = rep["tiles"]["noSource"]                                    # a file with no "AdMob Network" source
    assert [_tile(h)["v"] for h in x["t"]] == ["—", "—"] and _tile(x["t"][0])["d"] == "no AdMob Network source · " + x["label"]


def test_the_tiles_on_the_page_take_their_numbers_in_place(rep):
    p = rep["repaint"]
    assert p["meta"] == p["want"][0] and p["admob"] == p["want"][1]
    assert _tile(p["meta"])["v"] == "$36" and _tile(p["admob"])["v"] == "$85"


def test_overview_row_keeps_the_two_revenue_tiles_in_their_place(rep):
    o = rep["overview"]
    assert o["dash"] == {"cls": "c6", "labels": ["Revenue", "Avg eCPM", "Match rate", "Meta revenue", "AdMob revenue",
                                                 "Apps · Accounts"], "mk": 2}
    assert o["dashAds"] == {"cls": "c11", "labels": ["Revenue", "Ad spend", "Profit / Loss", "Google Ads installs",
                                                     "New revenue", "Old revenue", "Avg eCPM", "Match rate", "Meta revenue",
                                                     "AdMob revenue", "Apps · Accounts"], "mk": 2}


# ── the page: the app list ─────────────────────────────────────────────────────────────────────
def _list(h):
    """The app list's rows → [name, cell texts …] (the name: an app's, or "All apps")."""
    body = re.search(r'<div class="card pad0 bq-full"><table>.*?<tbody>(.*?)</tbody>', h, re.S).group(1)
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        nm = re.search(r"<span>([^<]*)</span></span>$", tds[0])
        out.append([nm.group(1) if nm else TAG.sub("", tds[0]).strip()] + [TAG.sub("", t).strip() for t in tds[1:]])
    return out


def _heads(h, card=False):
    part = h.split('class="bqu-h"')[1] if card else h.split('class="bqu-h"')[0]
    return [TAG.sub("", x).strip() for x in re.findall(r"<th[^>]*>(.*?)</th>", part, re.S)]


# by hand (USD per app-day above; N/M: BQU_SUM's units whose runs meet the Period's dates — Demo Gallery's 7/12 Yesterday
# are its card's ✅ 7 · ⏳ 5): AdMob revenue first, a tie by Meta revenue (Tiny Notes before Alpha / Puzzle Yesterday), then
# by name (Alpha before Puzzle); Echo Radio has Meta only; Alpha Tools has no ad units summary
LIST = {
    "yesterday": [["Demo Gallery", "$25", "$12", "7/12 units"], ["Tiny Notes", "$20", "$12", "1/2 units"],
                  ["Alpha Tools", "$20", "—", "—"], ["Puzzle Quest", "$20", "—", "0/1 units"],
                  ["Echo Radio", "—", "$12", "1/1 units"], ["All apps", "$85", "$36", "9/16 units"]],
    "7d": [["Demo Gallery", "$175", "$84", "8/12 units"], ["Alpha Tools", "$140", "—", "—"],
           ["Puzzle Quest", "$140", "—", "1/2 units"], ["Tiny Notes", "$80", "$24", "2/3 units"],
           ["Echo Radio", "—", "$36", "1/1 units"], ["All apps", "$535", "$144", "12/18 units"]],
    "all": [["Demo Gallery", "$200", "$96", "8/13 units"], ["Alpha Tools", "$160", "—", "—"],
            ["Puzzle Quest", "$160", "—", "1/2 units"], ["Tiny Notes", "$80", "$24", "2/3 units"],
            ["Echo Radio", "—", "$36", "1/1 units"], ["All apps", "$600", "$156", "12/19 units"]],
}


def test_the_app_list_by_period_most_admob_revenue_first_all_apps_last(rep):
    for r, exp in LIST.items():
        h = rep["list"][r]
        assert _list(h) == exp, r
        assert _heads(h) == ["App", "AdMob revenue", "Meta revenue", "Mediation"], r
        assert '<tr class="dw-tot"><td class="nm">All apps</td>' in h
    h = rep["list"]["7d"]
    assert '<div class="big">Ad units · mediation</div>' in h and 'onclick="bqClose()">← Overview</span>' in h
    assert ("Har app aur ad unit ki AdMob aur Meta kamai, aur kis ad unit me mediation ho gaya — <b>%s</b>. Period upar se badlo."
            % rep["tiles"]["all|7d"]["label"]) in h
    for a in ("Demo Gallery", "Alpha Tools", "Puzzle Quest", "Tiny Notes", "Echo Radio"):     # a row opens its app
        assert 'class="clk" title="Tap = is app ke ad units" onclick="setApp(%s)"' % H.escape(json.dumps(a)) in h
    assert "Quiet App" not in TAG.sub("", h)                        # no AdMob / Meta row: no list row (its units: not counted)


def test_the_list_in_inr_and_without_the_summary(rep):
    assert _list(rep["list"]["inr"]) == [["Demo Gallery", "₹15,750", "₹7,560", "8/12 units"], ["Alpha Tools", "₹12,600", "—", "—"],
                                         ["Puzzle Quest", "₹12,600", "—", "1/2 units"], ["Tiny Notes", "₹7,200", "₹2,160", "2/3 units"],
                                         ["Echo Radio", "—", "₹3,240", "1/1 units"], ["All apps", "₹48,150", "₹12,960", "12/18 units"]]
    assert _list(rep["list"]["old"]) == [r[:3] + ["—"] for r in LIST["7d"]]     # a build before DATA.bqu_sum: N/M "—"


def test_n_of_m_counts_the_units_whose_days_meet_the_periods_dates(rep):
    n = rep["nm"]
    assert n["y"] == [[7, 12], [0, 1], [0, 0], [1, 2], [1, 1]]
    assert n["w7"] == [[8, 12], [1, 2], [0, 0], [2, 3], [1, 1]]     # Tiny's t3 (4 Jan only) never: not a date of the Period
    assert n["all"] == [[8, 13], [1, 2], [0, 0], [2, 3], [1, 1]]    # Demo's Old Unit (1 Jan) only here
    assert n["around_gap"] == [[6, 11], [0, 2], [0, 0], [1, 1], [0, 0]]   # 3 and 5 Jan: t3's 4 Jan lies between, never in
    assert n["unsorted"] == [[8, 12], [1, 2], [0, 0], [2, 3], [1, 1]]     # the Period's order does not matter
    assert n["today"] == [[6, 12], [0, 1], [0, 0], [1, 1], [1, 1]]  # today: New Unit's Meta (9 Jan) and Meta Gone's are over
    assert n["old"] is None


def test_the_list_follows_an_app_picked_in_the_header(rep):
    h = rep["list"]["app|Tiny Notes"]
    assert _list(h) == [["Tiny Notes", "$80", "$24", "2/3 units"]] and "dw-tot" not in h   # its row only, no All apps row
    assert 'class="clk"' not in h and "bqu-h" not in h                # no row button; no ad units file: no card
    assert re.search(r"</b> · <[^>]*>.*Tiny Notes\. Period upar se badlo\.", h)   # the header names the app
    q = rep["list"]["app|Quiet App"]
    assert "Is period me is app ka koi AdMob / Meta data nahi." in q and "dw-tot" not in q
    d = rep["list"]["app|Demo Gallery"]
    assert _list(d) == [["Demo Gallery", "$175", "$84", "8/12 units"]] and "bqu-h" in d       # its row, then its card
    assert "⏳ Ad unit data load ho raha hai…" in d                   # (its file not in yet)


def test_the_developer_copys_list_shows_no_money(rep):
    h = rep["list"]["dev"]
    assert _list(h) == [["Alpha Tools", "—"], ["Demo Gallery", "8/12 units"], ["Echo Radio", "1/1 units"],
                        ["Puzzle Quest", "1/2 units"], ["Tiny Notes", "2/3 units"], ["All apps", "12/18 units"]]   # by name
    assert _heads(h) == ["App", "Mediation"]
    assert "$" not in h and "₹" not in h and "revenue" not in h.lower() and "kamai" not in h
    assert "Har app ke kis ad unit me mediation ho gaya — <b>" in h


def test_list_states(rep):
    L = rep["list"]
    assert "⏳ Mediation data load ho raha hai…" in L["loading"] and "<table" not in L["loading"]
    assert "Mediation data load nahi hua — page refresh karo." in L["failed"]
    assert "Is period ka mediation data nahi — Period badal ke dekho." in L["empty"]
    assert "Mediation data me “AdMob Network” source nahi mila." in L["noSource"]
    assert "Is period me koi AdMob / Meta data nahi." in L["noRows"] and "dw-tot" not in L["noRows"]   # data, but none of theirs
    for k in ("loading", "failed", "empty", "noSource", "noRows"):
        assert 'onclick="bqClose()">← Overview</span>' in L[k], k


# ── the page: an app's ad units card ───────────────────────────────────────────────────────────
def _card(h):
    """The ad units card → {rows: [[unit, format, mediation, cells …]], sum, note} (the app's own row is above it)."""
    c = h.split('class="bqu-h"')[1]
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", c.split("<tbody>")[1], re.S):
        nm = re.match(r'<td class="nm">([^<]*) <small>([^<]*)</small></td>', tr)
        rows.append([H.unescape(nm.group(1)), nm.group(2)] + [TAG.sub("", t).strip() for t in re.findall(r"<td>(.*?)</td>", tr, re.S)])
    return {"rows": rows, "sum": TAG.sub("", re.search(r'<div class="bqu-sum">(.*?)</div>', c, re.S).group(1)),
            "note": TAG.sub("", re.search(r'<div class="bqu-note">(.*?)</div>', c, re.S).group(1))}


# by hand from UNITS (USD a day × the Period's days): AdMob = ADM + WF, Meta = META only; None = no row of it on the unit.
# Yesterday = 9 Jan; 7d = 2, 3, 5 … 9 Jan (7 days); all = 1, 2, 3, 5 … 9 Jan (8 days). Most AdMob revenue first, a tie by name.
CARD = {
    "yesterday": [("Rewarded", "rewarded", "⏳ Baaki", 7, None), ("Inter Exit", "interstitial", "✅ Meta + Pangle", 6, 5),
                  ("Splash Open", "app open", "⏳ Baaki", 5, None), ("Banner Home", "banner", "✅ Meta", 4, 2),
                  ("New Unit", "banner", "✅ Meta", 4, 1), ("Meta Gone", "interstitial", "⏳ Baaki", 3, None),
                  ("Meta Zero", "rewarded", "✅ Meta", 2, 0), ("WF Only", "banner", "⏳ Baaki", 2, None),
                  ("Inter Boost", "interstitial", "✅ Pangle + Liftoff Monetize", 1, None),
                  ("Meta WF Line", "banner", "✅ Meta (waterfall)", 1, None), ("Native Small", "native", "⏳ Baaki", 0, None),
                  ("Pangle Only", "native", "✅ Pangle", None, None)],
    "7d": [("Rewarded", "rewarded", "⏳ Baaki", 49, None), ("Inter Exit", "interstitial", "✅ Meta + Pangle", 42, 35),
           ("Splash Open", "app open", "⏳ Baaki", 35, None), ("Banner Home", "banner", "✅ Meta", 28, 14),
           ("Meta Gone", "interstitial", "✅ Meta", 21, 2), ("Meta Zero", "rewarded", "✅ Meta", 14, 0),
           ("WF Only", "banner", "⏳ Baaki", 14, None), ("New Unit", "banner", "✅ Meta", 8, 1),
           ("Inter Boost", "interstitial", "✅ Pangle + Liftoff Monetize", 7, None),
           ("Meta WF Line", "banner", "✅ Meta (waterfall)", 7, None), ("Native Small", "native", "⏳ Baaki", 0, None),
           ("Pangle Only", "native", "✅ Pangle", None, None)],
    "all": [("Rewarded", "rewarded", "⏳ Baaki", 56, None), ("Inter Exit", "interstitial", "✅ Meta + Pangle", 48, 40),
            ("Splash Open", "app open", "⏳ Baaki", 40, None), ("Banner Home", "banner", "✅ Meta", 32, 16),
            ("Meta Gone", "interstitial", "✅ Meta", 24, 4), ("Meta Zero", "rewarded", "✅ Meta", 16, 0),
            ("WF Only", "banner", "⏳ Baaki", 16, None), ("Inter Boost", "interstitial", "✅ Pangle + Liftoff Monetize", 8, None),
            ("Meta WF Line", "banner", "✅ Meta (waterfall)", 8, None), ("New Unit", "banner", "✅ Meta", 8, 1),
            ("Old Unit", "banner", "⏳ Baaki", 1, None), ("Native Small", "native", "⏳ Baaki", 0, None),
            ("Pangle Only", "native", "✅ Pangle", None, None)],
}
COUNTS = {"yesterday": (7, 5), "7d": (8, 4), "all": (8, 5)}
NOTE = "✅ = is ad unit pe AdMob ke alawa koi network chala · ⏳ Baaki = sirf AdMob"
NOTE_REV = NOTE + " · AdMob revenue = AdMob Network + Waterfall · Meta revenue = Meta (bidding)"


def _cur(v, sym="$", fx=1):
    return "—" if v is None else sym + format(v * fx, ",.2f")      # the card prints cents (bqM2)


def test_an_apps_ad_units_mediation_and_revenue_by_period(rep):
    for r, exp in CARD.items():
        c = _card(rep["units"][r])
        assert c["rows"] == [[n, f, m, _cur(a), _cur(me)] for n, f, m, a, me in exp], r
        assert c["sum"] == "✅ Mediation ho gaya: %d · ⏳ Baaki: %d" % COUNTS[r], r
        assert c["note"] == NOTE_REV, r
        assert _heads(rep["units"][r], card=True) == ["Ad unit", "Mediation", "AdMob revenue", "Meta revenue"], r
    for u in ("Late Earn", "Old Unit"):                              # no request in the Period: left out (Old Unit: all only)
        assert u not in rep["units"]["7d"]
    assert "Late Earn" not in rep["units"]["all"]
    # the list's N/M of the app is its card's counts (the same Period): 8/12 = ✅ 8 · ⏳ 4
    assert _list(rep["units"]["7d"]) == [["Demo Gallery", "$175", "$84", "8/12 units"]]


def test_the_ad_units_card_in_inr_from_a_v1_file_and_in_the_developer_copy(rep):
    c = _card(rep["units"]["inr"])
    assert c["rows"] == [[n, f, m, _cur(a, "₹", 90), _cur(me, "₹", 90)] for n, f, m, a, me in CARD["7d"]]
    by_name = sorted(CARD["yesterday"], key=lambda x: x[0])
    v1 = _card(rep["units"]["v1"])                                   # no earnings in it: revenue "—", the order by name
    assert v1["rows"] == [[n, f, m, "—", "—"] for n, f, m, _a, _me in by_name] and v1["sum"] == "✅ Mediation ho gaya: 7 · ⏳ Baaki: 5"
    d = rep["units"]["dev"]
    dc = _card(d)                                                    # no money: mediation only, by name
    assert dc["rows"] == [[n, f, m] for n, f, m, _a, _me in by_name] and dc["sum"] == "✅ Mediation ho gaya: 7 · ⏳ Baaki: 5"
    assert dc["note"] == NOTE and _heads(d, card=True) == ["Ad unit", "Mediation"]
    assert "$" not in d and "₹" not in d and "revenue" not in d.lower() and "kamai" not in d


def test_the_ad_units_card_states_and_the_tap_into_an_app(rep):
    u = rep["units"]
    assert "⏳ Ad unit data load ho raha hai…" in u["loading"] and "Ad unit data load nahi hua — page refresh karo." in u["failed"]
    assert "bqu-h" not in u["noPointer"] and "bqu-h" not in u["gapPeriod"]   # no file named / a Period the list can't answer
    assert "Is period me kisi ad unit ki request nahi." in u["nothing"]
    assert '<b>Ad units · mediation</b><span class="muted">' in u["yesterday"]
    assert "bqu-h" not in u["allApps"] and 'class="clk" title="Tap = is app ke ad units" onclick="setApp(&quot;Demo Gallery&quot;)"' in u["allApps"]
    assert 'class="clk' not in u["yesterday"].split('class="bqu-h"')[0]   # an app's own row is no button (its units' rows are: 📈)
    for k in ("yesterday", "7d", "all", "inr", "v1", "dev"):         # the old bid request marks are gone
        assert not re.search(r"bqu-(gap|dead|chip)|0 impr|% of AdMob|Mediation nahi|Request farak", u[k]), k


# ── the loader and the screen ──────────────────────────────────────────────────────────────────
def test_one_fetch_for_every_caller_and_a_new_build_fetches_again(rep):
    o = rep["loader"]
    assert o["inFlight"] == {"calls": 1, "waiting": 2, "loading": True}
    assert o["landed"] == {"calls": 1, "n": {"a": 1, "b": 1}, "medb": "2026-01-10T06:00:00Z", "build": "2026-01-10T06:00:00Z",
                           "err": False, "waiting": 0}
    assert o["cached"] == {"calls": 1, "n": {"a": 2, "b": 1}}
    assert o["newBuildCalls"] == 2 and o["newBuild"] == {"calls": 2, "n": {"a": 2, "b": 2}, "medb": "2026-01-10T07:00:00Z"}
    # a failure: the caller still hears back (a tile never stays on "…"), the last good file stays, the next ask tries again
    assert o["failed"] == {"calls": 3, "n": {"a": 3, "b": 2}, "err": True, "kept": len(AXIS), "medb": "2026-01-10T07:00:00Z",
                           "loading": False}
    assert o["retry"] == {"calls": 4, "n": {"a": 3, "b": 3}, "err": False, "medb": "2026-01-10T08:00:00Z"}
    # a newer build while the file was on its way: fetched once more, the caller answered once, with the newer build's
    assert o["race"] == {"fetches": 2, "n": {"a": 4, "b": 3}, "medb": "2026-01-10T10:00:00Z", "loading": False, "waiting": 0}
    assert o["missing"] == {"calls": 7, "dates": 0, "err": False}      # no file: an empty one, as the Mediation tab had it


def test_the_overview_fetches_the_file_only_when_it_is_on_screen(rep):
    f = rep["ovFetch"]
    assert f["onOverview"] == {"calls": 1, "med": True}
    assert f["passThrough"] == {"calls": 0, "med": False}  # render() passes through show('overview') before the real screen
    assert f["showList"] == {"rows": 5, "total": True, "calls": 0}      # show('bidreq'): the list, from the file in hand


def test_the_screen_is_wired_like_the_other_drill_pages(rep):
    assert rep["wiring"] == {"title": ["Ad units", "AdMob · Meta revenue · mediation"], "drill": "overview", "render": True}
    s = rep["screen"]
    assert s["open"] == {"shown": "bidreq", "steps": "bidreq"}         # a tile's tap: the page, and phone Back's step
    assert s["undo"] == "overview"
    assert s["close"] == {"shown": "overview", "steps": ""}            # "← Overview": the step goes with it
    assert s["left"] == ""                                              # left by the menu: the step goes too
    assert s["hubSteps"] == "bidreq"  # ✨ hub too (the hub rewrites the URL of the step Back lands on)
    assert s["paintFirst"] is True and s["paintAfter"] is True          # "load ho raha hai", then the rows once the file is in


# ── the layout ─────────────────────────────────────────────────────────────────────────────────
def test_eleven_tiles_wrap_into_balanced_rows(page_html):
    css = page_html[page_html.index("<style>"):page_html.index("</style>")]
    base = ".c11{grid-template-columns:repeat(6,minmax(0,1fr))}"
    mid = "@media(max-width:1387px){.c11{grid-template-columns:repeat(4,minmax(0,1fr))}}"
    low = "@media(max-width:1000px){.c11{grid-template-columns:repeat(3,minmax(0,1fr))}}"
    assert css.index(base) < css.index(mid) < css.index(low)            # 6+5 → 4+4+3 → 3+3+3+2
    phone = css[css.index("@media(max-width:760px){"):]
    assert ".ov-kpi.row.c11{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}" in phone
    assert ".ov-kpi.row.c11>.kpi:nth-child(11){grid-column:1/-1}" in phone   # 2-up, the 11th on its own row
    assert ".mk-kpi .v{min-height:calc(var(--vmax,24px)*1.5)}" in css       # "…" → the number: the same height
    assert ".mk-kpi.mk-tap{position:relative;cursor:pointer" in css and ".ov-kpi .mk-kpi .mk-hint{top:15px;right:13px}" in phone and ".ov-kpi .mk-kpi .mk-hw{display:none}" in phone
    assert ".card.pad0.bq-full table{min-width:0}" in phone                  # the list fits a phone
    assert "bqu-gap" not in css and "bqu-dead" not in css and "bqu-chip" not in css   # the old marks' styles went with them


def test_the_ad_units_file_a_newer_build_wins_and_a_failure_says_so(rep):
    """Two builds' requests in flight: the older one's answer lands last and is dropped (the newer one's stays); a failed
    fetch is "err" (the card says it could not load). Each request asks for its own build (?b=)."""
    b = rep["bquLoad"]
    assert b["urls"] == ["bqu_x.json.gz?b=B1", "bqu_x.json.gz?b=B2"]
    assert b["kept"] == {"b": "B2", "st": "ok", "tag": "new"} and b["cb"] == 2
    assert b["failed"] == {"b": "B3", "st": "err"}


def test_the_hub_keeps_the_ad_units_screen_when_the_app_changes(rep):
    """A row tap / the header's pick on the list keeps the page (the app's ad units). A hub step that set its own tab
    (another tab, the ← out to All apps' Overview, Back / Forward) lands on that tab's page, not on the list."""
    h = rep["hubApp"]
    assert h["onBid"] == ["bidreq"] and h["elsewhere"] and h["elsewhere"] != ["bidreq"]
    assert h["goRev"]["want"] and h["goRev"]["shown"] == [h["goRev"]["want"]] and h["goRev"]["tab"] == "revenue"
    assert h["goOv"]["want"] and h["goOv"]["shown"] == [h["goOv"]["want"]] and h["goOv"]["want"] != "bidreq"


def test_a_networks_bidding_and_waterfall_lines_never_share_a_name(rep):
    assert rep["bquNames"] == ["Meta", "Meta (waterfall)", "AdMob Waterfall", "AdMob Network", "AppLovin", "AppLovin (waterfall)"]


def test_with_a_month_table_the_list_and_the_card_take_each_days_month_rate(rep):
    """💱 One $→₹ rate per month: the fixture's days are all January; with January at ₹99 (the dashboard's today rate is
    90) every ₹ amount on this page is the USD × 99 — the list (revWin's per-day sums) and the units card (its per-day
    earnings) alike."""
    assert _list(rep["list"]["inrFx"]) == [["Demo Gallery", "₹17,325", "₹8,316", "8/12 units"], ["Alpha Tools", "₹13,860", "—", "—"],
                                           ["Puzzle Quest", "₹13,860", "—", "1/2 units"], ["Tiny Notes", "₹7,920", "₹2,376", "2/3 units"],
                                           ["Echo Radio", "—", "₹3,564", "1/1 units"], ["All apps", "₹52,965", "₹14,256", "12/18 units"]]
    c = _card(rep["units"]["inrFx"])
    assert c["rows"] == [[n, f, m, _cur(a, "₹", 99), _cur(me, "₹", 99)] for n, f, m, a, me in CARD["7d"]]


# ── 📈 the ad units card's daily graph (owner, 30 Nov 2026: AdMob and Meta revenue, All ad units or the unit picked) ──
# by hand from UNITS (USD a day): every day AdMob 32 (u01 4 · u02 6 · u03 7 · u04 0 · u06 5 · u07 1 · u08 2 · u09 1 · u11 1 ·
# u12 2 · u14 3), +1 on 1 Jan (u05), +4 on 8 and 9 Jan (u13); Meta 7 (u01 2 · u02 5 · u12 0), +2 on 1 and 2 Jan (u14), +1 on
# 9 Jan (u13). Yesterday (9 Jan) is one day: the graph takes the page's days up to it, at least 28 — the fixture has 8.
D8 = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
SER = {
    "all": (D8, [33, 32, 32, 32, 32, 32, 36, 36], [9, 9, 7, 7, 7, 7, 7, 8], True),
    "u02": (D8, [6] * 8, [5] * 8, True),
    "u03": (D8, [7] * 8, [0] * 8, False),                             # AdMob only
    "u05": (D8, [1, 0, 0, 0, 0, 0, 0, 0], [0] * 8, False),            # 1 Jan only: 0 after (its rows stopped), never a gap
    "u09": (D8, [1] * 8, [0] * 8, False),                             # Meta's waterfall line is not Meta revenue
    "u10": ([], [], [], False),                                       # no AdMob / Meta row at all
    "u12": (D8, [2] * 8, [0] * 8, True),                              # a Meta row at $0: Meta ran
    "u13": (D8[-2:], [4, 4], [0, 1], True),                           # from its first row (8 Jan)
    "u14": (D8, [3] * 8, [2, 2, 0, 0, 0, 0, 0, 0], True),
}


def _ser(s):
    return (s["days"], s["a"], s["m"], s["meta"])


def _svg(h, cls):
    """one graph of the card → {ticks, labels (the printed values), x labels}"""
    g = re.search(r'<svg class="%s"[^>]*>(.*?)</svg>' % cls, h, re.S).group(1)
    return {"ticks": re.findall(r'<text x="48" y="[\d.]+" text-anchor="end">([^<]*)</text>', g),   # at the left edge (54 − 6)
            "labels": re.findall(r'<text class="lv"[^>]*>([^<]*)</text>', g)}


def _ro(h):
    return re.sub(r"\s+", " ", TAG.sub(" ", re.search(r'<div class="bqc-ro" id="bqc-ro">(.*?)</div>', h, re.S).group(1))).strip()


def test_the_graphs_days_are_the_period_or_at_least_28_ending_on_its_last_day(rep):
    c = rep["chart"]
    assert c["days"] == D8 and c["days7"] == D8                      # 1 / 7 days → the page's days up to the last (8 here)
    assert c["days30"] == ["d%d" % i for i in range(30)]               # 28 or more: the Period itself


def test_axis_ticks_keep_a_half_way_value(rep):
    assert rep["chart"]["ticks"] == ["$0", "$0.25", "$12.5", "$125", "$1.25K", "$12.5K", "$2.5M", "$25M"]


def test_the_graphs_series_by_unit_are_admob_and_meta_bidding_a_day(rep):
    s = rep["chart"]["ser"]
    for k, exp in SER.items():
        assert _ser(s[k]) == exp, k
    g = rep["chart"]["gap"]                                            # a day the file lacks: a gap, never 0
    assert _ser(g) == (["2026-01-03", "2026-01-04", "2026-01-05"], [32, None, 32], [7, None, 7], True)
    inr = rep["chart"]["inr"]["ser"]                                   # 💱 at the month's rate (₹99 a $, the dashboard's 90)
    assert inr["days"] == ["2026-01-09"] and inr["a"][0] == pytest.approx(7 * 99 / 90) and inr["m"] == [0]


def test_the_card_draws_all_ad_units_with_values_printed(rep):
    h = rep["chart"]["html"]
    card = h.split('class="bqu-h"')[1]
    assert card.index('class="bqu-bar"') < card.index('id="bqc"') < card.index('class="bqu-sum"') < card.index("<table")   # filters · graph · counts + table
    assert "<b>Daily revenue</b><span class=\"muted\">1 Jan – 9 Jan · 8d</span>" in h
    order = ["u03", "u02", "u06", "u01", "u13", "u14", "u12", "u08", "u07", "u09", "u04", "u10"]   # the table's order
    names = {u: (n, f.replace("_", " ").lower()) for u, (n, f, _s) in UNITS.items()}
    assert re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)</option>', h.split('aria-label="Ad unit"')[1].split("</select>")[0]) == \
        [("", "All ad units")] + [(u, "%s · %s" % names[u]) for u in order]
    assert '<option value="" selected>All ad units</option>' in h
    assert _ro(h) == "Yesterday · 9 Jan AdMob $36.00 Meta $8.00"                # the last day, by default
    assert _svg(h, "a") == {"ticks": ["$0", "$20", "$40"], "labels": ["$36.00"]}    # 36 is also the top: printed once
    assert _svg(h, "m") == {"ticks": ["$0", "$5", "$10"], "labels": ["$8.00", "$9.00"]}   # the last day, then the biggest
    rows = re.findall(r'<tr class="clk( on)?" data-u="([^"]*)" title="Tap = is ad unit ka graph" onclick="bqcPick\(this.dataset.u\)">',
                      card.split("<tbody>")[1])
    assert [u for _, u in rows] == order and not any(on for on, _ in rows)
    k = '<span class="bqc-k">%s <b>%s</b></span>'
    assert rep["chart"]["read"] == ["<b>1 Jan</b>" + k % ("AdMob", "$33.00") + k % ("Meta", "$9.00"),
                                    "<b>Yesterday · 9 Jan</b>" + k % ("AdMob", "$36.00") + k % ("Meta", "$8.00")]


def test_a_picked_unit_gets_its_own_graph_its_row_marked(rep):
    c = rep["chart"]
    h = c["u02"]
    assert '<option value="u02" selected>' in h and '<tr class="clk on" data-u="u02"' in h and h.count("clk on") == 1
    assert _ro(h) == "Yesterday · 9 Jan AdMob $6.00 Meta $5.00"
    assert _svg(h, "a")["labels"] == ["$6.00"] and _svg(h, "m")["labels"] == ["$5.00"]
    n = c["noMeta"]                                                    # no Meta row: a box the graph's size says so
    assert '<svg class="a"' in n and '<svg class="m"' not in n and "In dino is ad unit pe Meta nahi chala" in n
    assert _ro(n) == "Yesterday · 9 Jan AdMob $7.00 Meta —"
    z = c["nothing"]                                                   # no AdMob / Meta row at all: two boxes, no readout
    assert "<svg" not in z.split('id="bqc"')[1].split("</table>")[0] and z.count("In dino is ad unit ka AdMob / Meta data nahi") == 2
    assert _ro(z) == "" and 'aspect-ratio:720/150' in z
    g = c["gone"]                                                      # a unit with no request in the Period: All ad units …
    assert '<option value="" selected>All ad units</option>' in g["html"] and "clk on" not in g["html"]
    assert g["sel"] == "u05"                                           # … its pick kept (a render of the hidden screen never wipes it)
    assert '<option value="u05" selected>' in c["back"] and '<tr class="clk on" data-u="u05"' in c["back"]   # all: Old Unit again


def test_a_pick_redraws_the_screen_in_place_and_all_ad_units_comes_back(rep):
    p = rep["chart"]["pick"]
    assert p["sel"] == "u01" and p["keep"] and p["keep"][0] >= 1      # drawn inside a same-view rebuild (SP.keep)
    assert '<option value="u01" selected>' in p["html"] and '<tr class="clk on" data-u="u01"' in p["html"]
    u = rep["chart"]["unpick"]
    assert u["sel"] == "" and '<option value="" selected>All ad units</option>' in u["html"] and "clk on" not in u["html"]


def test_the_graph_in_inr_takes_each_days_month_rate(rep):
    h = rep["chart"]["inr"]["html"]                                    # 9 Jan: AdMob 36 × 99 = ₹3,564 · Meta 8 × 99 = ₹792
    assert _ro(h) == "Yesterday · 9 Jan AdMob ₹3,564 Meta ₹792"
    assert _svg(h, "a") == {"ticks": ["₹0", "₹2K", "₹4K"], "labels": ["₹3,564"]}


def test_no_graph_without_earnings_or_in_the_developer_copy(rep):
    for k in ("dev", "v1"):
        h = rep["chart"][k]
        assert 'id="bqc"' not in h and "data-u=" not in h and "bqcPick" not in h, k



def test_a_day_the_app_earned_nothing_is_zero_never_a_gap(rep):
    c = rep["chart"]
    # 8 and 9 Jan are not in the units file (no row of the app), but in the mediation file of the same build: $0
    assert c["more"]["ser"] == [D8, [33, 32, 32, 32, 32, 32, 0, 0], [9, 9, 7, 7, 7, 7, 0, 0]]
    assert _ro(c["more"]["html"]) == "Yesterday · 9 Jan AdMob $0.00 Meta $0.00"
    assert c["moreStale"] == [D8, [33, 32, 32, 32, 32, 32, None, None], [9, 9, 7, 7, 7, 7, None, None]]   # another build's: unknown


def test_on_a_longer_axis_the_graph_takes_its_last_28_days_up_to_the_period(rep):
    ax, last, mid, four = rep["chart"]["days40"]
    assert last == ax[12:] and mid == ax[:21] and four == ax[:9]


def _xl(svg):
    return re.findall(r'<text x="[\d.]+" y="134" text-anchor="(?:start|middle|end)">([^<]*)</text>', svg)


def test_labels_never_overlap_on_a_phone(rep):
    c = rep["chart"]
    # 8 days of a past year: every 2nd day from the last would put "6 Jan 2025" into "8 Jan 2025" (62 units wide, 46 apart)
    assert _xl(c["xPhone"]) == ["8 Jan 2025", "4 Jan 2025", "2 Jan 2025"]
    lv = lambda h: re.findall(r'<text class="lv"[^>]*>([^<]*)</text>', h)
    assert lv(c["vNear"]) == ["$98.50"]                  # the biggest day 2 days before the last: its label would cover it
    assert lv(c["vNearFall"]) == ["$98.50", "$100"]      # … unless the last one went under its dot (the line falls into it)
    assert lv(c["vFar"]) == ["$98.50", "$100"]           # far apart: both



def test_the_pointers_day_shows_its_value_next_to_its_dot(rep):
    # owner, 30 Nov 2026: "arrow ghume to sath me number bhi ho". Desktop drawing 720 × 150, plot 54 … 710 × 20 … 128;
    # by hand: 1 Jan $33 → y = 20 + 108 × (1 − 33/40) = 38.9; 9 Jan $36 → 30.8; Meta 9 Jan $8 of 10 → 41.6
    h = rep["chart"]["hv"]
    r = lambda p: {k: round(v, 1) if isinstance(v, float) else v for k, v in p.items()}
    assert r(h["a0"]) == {"x": 54, "y": 38.9, "t": "1 Jan · $33.00", "an": "start", "ty": 27.9}    # at the left edge: from it
    assert r(h["a7"]) == {"x": 710, "y": 30.8, "t": "9 Jan · $36.00", "an": "end", "ty": 19.8}     # at the right edge: up to it
    assert r(h["m7"]) == {"x": 710, "y": 41.6, "t": "9 Jan · $8.00", "an": "end", "ty": 30.6}
    assert r(h["atTop"]) == {"x": 335.1, "y": 20, "t": "5 Jan · $40.00", "an": "middle", "ty": 41}   # at the top: below the dot
    assert h["gap"] is None and h["days"] == ["Today", "9 Jan"]                                    # a day with no value: nothing
    g = rep["chart"]["html"]                                                                       # each graph carries its scale
    assert '<svg class="a" data-lo="0" data-top="40" ' in g and '<svg class="m" data-lo="0" data-top="10" ' in g
    assert g.count('<g class="hv" visibility="hidden"><circle class="hp" r="4.4"/><text class="hl"></text></g>') == 2



def _line_pts(h, cls):
    d = re.search(r'<svg class="%s"[^>]*>.*?<path class="ln" d="([^"]*)"' % cls, h, re.S).group(1)
    return [tuple(float(v) for v in p.split()) for p in re.findall(r"[ML]([\d.]+ [\d.]+)", d)]


def test_the_pointer_wiring_puts_the_dot_on_the_line_and_marks_a_day_without_data(rep):
    w, h = rep["chart"]["wire"], rep["chart"]["html"]
    pa, pm = _line_pts(h, "a"), _line_pts(h, "m")
    last = w["last"]                                                   # the last day: dot = the line's last point, both graphs
    assert (float(last["a"]["c"]["cx"]), float(last["a"]["c"]["cy"])) == pa[7] and (float(last["m"]["c"]["cx"]), float(last["m"]["c"]["cy"])) == pm[7]
    assert last["a"]["t"] == "9 Jan · $36.00" and last["m"]["t"] == "9 Jan · $8.00" and last["a"]["g"] == last["m"]["g"] == "visible"
    assert last["a"]["line"] == {"x1": "710.0", "x2": "710.0", "visibility": "visible"} and last["box"] == ["hov"]
    assert re.sub(r"\s+", " ", TAG.sub(" ", last["ro"])).strip() == "Yesterday · 9 Jan AdMob $36.00 Meta $8.00"   # the readout says the same
    y = w["yaxis"]                                                     # the pointer over the y axis: the first day
    assert (float(y["a"]["c"]["cx"]), float(y["a"]["c"]["cy"])) == pa[0] and y["a"]["t"] == "1 Jan · $33.00"
    g = w["gap"]                                                       # a day without data: the cross line marks it, no dot, nothing dimmed
    assert g["a"]["line"]["x1"] == "335.1" and g["a"]["line"]["visibility"] == g["m"]["line"]["visibility"] == "visible"
    assert g["a"]["g"] == g["m"]["g"] == "hidden" and g["box"] == [] and "data nahi" in g["ro"]
    l = w["leave"]                                                     # the pointer gone: all hidden, the last day in the readout
    assert l["a"]["line"]["visibility"] == l["m"]["line"]["visibility"] == "hidden" and l["a"]["g"] == "hidden" and l["box"] == []
    assert "9 Jan" in l["ro"]



def test_a_label_the_line_falls_into_goes_under_its_dot(rep):
    # Today (a partial day) nearly always drops: its label under the dot, clear of the falling line. By hand (desktop
    # 720 × 150, top $120): the last day $40 → y = 20 + 108 × (1 − 40/120) = 92, its label at 92 + 17 = 109; the biggest
    # day $100 the day before → y 38, its label at 30 (above), the two boxes clear of each other
    lv = re.findall(r'<text class="lv" x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)">([^<]*)</text>', rep["chart"]["fall"])
    assert lv == [("710.0", "109.0", "end", "$40.00"), ("685.7", "30.0", "middle", "$100")]
    h = rep["chart"]["hv"]["fall"]                                     # the pointer on 2 Jan ($32 after $33): under the dot
    assert {k: round(v, 1) if isinstance(v, float) else v for k, v in h.items()} == {"x": 147.7, "y": 41.6, "t": "2 Jan · $32.00", "an": "middle", "ty": 62.6}


def test_unit_names_break_at_their_underscores(rep):
    assert '<td class="nm">inter_<wbr>exit_<wbr>2 <small>interstitial</small></td>' in rep["chart"]["wbr"]
