"""📦 Update impact — the version table's "Ads per user" row (ver_ads): the RETURNING users' ad impressions — AdMob's
impressions of each side's versions × GA4's returning share of its ad_impression events (the store's vads,
fetch.ga4_uninstall) — ÷ returning users (vuse aR) on the same days, new version vs older ones, net of the usual
early-updater gap — only on days GA4's impressions of each side (new + returning) match
AdMob's impressions of the same versions (the private store fetch.admob_version writes, read by impressions_reader /
uninstall_build.ver_feed, blended onto the GA4 day). Every number is synthetic and worked out by hand from the made-up
values below (made-up apps, accounts, versions and dates)."""

import gzip
import json
import math
import os
from datetime import date, timedelta

import pytest

from admob_iq import uninstall_build as ub
from admob_iq.engine import impact as imp
from admob_iq.engine import uninstall as eng
from admob_iq.fetch import admob_version as av
from tests.test_impact_engine import _verdict, _versions_every
from tests.uninstall_synth import END, check_impact, make_impact_store, rollout

D0 = date(2026, 5, 4)
DAYS = [D0 + timedelta(days=i) for i in range(8)]
R = D0 - timedelta(days=1)
CHAIN = ["2.1", "2.2"]                       # 2.2: the hotfix GA4 lumps into "_rest" (under 1% of the day's users)
FULL = {"2.1": [50, 0, 0, 150, 0, 0], "_rest": [10, 0, 0, 90, 0, 0], "1.9": [100, 0, 0, 200, 0, 0],
        "3.0b": [0, 0, 0, 30, 0, 0], "_x": [5, 0, 0, 5, 0, 0]}
#        GA4 impressions [new users, returning]: new side 2.1 → 1,300 (900 returning); old side 2.2 + 1.9 + 1.8 → 1,490
VADS = {"2.1": [400, 900], "2.2": [20, 60], "1.9": [300, 1000], "1.8": [10, 100], "3.0b": [0, 90], "_x": [5, 5]}
ADS = {"2.1": 1300, "2.2": 80, "1.9": 1300, "1.8": 110, "": 999, "3.0b": 77}     # AdMob: the same per side
X = math.log((900 / 150) / (1160 / 290))     # returning: new 6.0 vs old 4.0 impressions per user (all users: 6.5 vs 3.7)


def feed(by_day, tz="UTC"):
    """{tz, month} as uninstall_build.ver_feed hands it: by_day = {ISO day: {version: impressions}} (its stored days)."""
    return {"tz": tz, "month": lambda m: {k: v for k, v in by_day.items() if k[:7] == m}}


def _cx(vuse, vads, by_day, tz_r="UTC", tz_g="UTC", mark=None):
    return {"vuse": vuse, "vads": vads, "vads_mark": mark or {}, "has_vads": True,
            "first5": {"1.9": R - timedelta(days=30), "3.0b": R + timedelta(days=2)},
            "vimp": imp._ver_fn(feed(by_day, tz_r), tz_g), "split": True, "vads_split": True}


def test_returning_impressions_per_returning_user_on_the_days_ga4_matches_admob_side_by_side():
    iso = [d.isoformat() for d in DAYS]
    vuse = {k: FULL for k in iso}
    vuse[iso[3]] = dict(FULL, **{"1.9": [0] * 6, "_rest": [9, 0, 0, 90, 0, 0]})   # old users 90: not a day at all
    vads = {k: VADS for k in iso}
    by = {k: ADS for k in iso if k != iso[4]}                            # day 5: AdMob not stored → "miss"
    by[iso[5]] = dict(ADS, **{"1.9": 1700})                              # day 6: old side GA4 1,490 vs AdMob 1,890 → "off"
    by[iso[7]] = dict(ADS, **{"2.1": 900})                               # day 8: AdMob new side under 1,000 → "few"
    mark = {iso[6]: "s", iso[0]: "t"}                                    # day 7: a GA4 sample → "smp"; "t" still used
    vd = imp.ver_data(_cx(vuse, vads, by, mark=mark), {"versions": CHAIN, "R": R, "win": {"settled": DAYS}})
    a = vd["rows"]["ads"]
    # 2.1 (vuse-named, chain) → new; 2.2 (chain, but in vuse's "_rest") → old; 1.8 (not in vuse) → old; 1.9 (old set) →
    # old; 3.0b (vuse-named, first ≥5% after the release) → out; "" / "_x" → out
    assert a["r"] == pytest.approx([X] * 3) and a["new"] == pytest.approx(6.0) and a["old"] == pytest.approx(4.0)
    assert (a["miss"], a["off"], a["few"], a["smp"]) == (1, 1, 1, 1)
    assert len(vd["days"]) == 7 and vd["rows"]["sessions"]["r"] == []    # (the siblings' own days: returning users)
    assert imp.ver_data(dict(_cx(vuse, vads, by), has_vads=False),       # vads not whole yet (impact_v 1): none
                        {"versions": CHAIN, "R": R, "win": {"settled": DAYS}})["rows"]["ads"]["r"] == []


def test_ga4_logging_one_version_high_and_another_low_inside_the_guard_never_fakes_an_effect():
    # real: 4.0 ads per returning user on both sides; the new version's new installs 10.0 (first-session ads).
    # GA4 logs 2.1 +14%, 1.9 −10% (both inside ±15%): GA4's own returning ratio would read (684/150)/(720/200) = +26.7%,
    # AdMob ÷ all users (1,100/200)/(1,200/300) = +37.5% — AdMob's level × GA4's returning share: 600/150 vs 800/200
    vuse = {k: {"2.1": [50, 0, 0, 150, 0, 0], "1.9": [100, 0, 0, 200, 0, 0]} for k in (d.isoformat() for d in DAYS)}
    vads = {k: {"2.1": [570, 684], "1.9": [360, 720]} for k in vuse}          # (real 2.1 [500, 600], 1.9 [400, 800])
    by = {k: {"2.1": 1100, "1.9": 1200} for k in vuse}
    a = imp.ver_data(_cx(vuse, vads, by), {"versions": CHAIN, "R": R, "win": {"settled": DAYS}})["rows"]["ads"]
    assert a["r"] == pytest.approx([0.0] * 8, abs=1e-9) and a["new"] == pytest.approx(4.0) and a["old"] == pytest.approx(4.0)
    assert (a["miss"], a["off"], a["few"], a["smp"], a["none"]) == (0, 0, 0, 0, 0)


def test_a_day_ga4_has_no_ad_impressions_for_is_counted_and_says_so():
    st, rv, rels, by = _store(0.85)
    s0 = dict(st, vads={k: ({} if k >= rels[-1][0].isoformat() else v) for k, v in st["vads"].items()
                        if k < rels[-1][0].isoformat() or k[-1] in "02468"})   # after it: {} or no day at all
    r = _last(s0, rv, feed(by, st["time_zone"]), rels)["versions_cmp"]["rows"]["ver_ads"]
    assert r["status"] == "low" and r["reason"] == "GA4 me is app ke ad impressions nahi aate (AdMob–Firebase link?)"
    vd = imp.ver_data(dict(_cx({}, {}, {}), vuse={k: FULL for k in (d.isoformat() for d in DAYS)}),
                      {"versions": CHAIN, "R": R, "win": {"settled": DAYS}})
    assert vd["rows"]["ads"]["none"] == 8 and vd["rows"]["ads"]["miss"] == 0     # (every day: no AdMob asked)


def test_admob_days_in_another_timezone_are_blended_onto_the_ga4_day_for_the_guard():
    # IST 10 Sep = 12.5 h of PDT 9 Sep + 11.5 h of PDT 10 Sep (imp.revenue_share — the ARPDAU row's weights)
    by = {"2026-09-09": {"2.1": 2400, "1.9": 4800}, "2026-09-10": {"2.1": 4800, "1.9": 9600}}
    f = imp._ver_fn(feed(by, "America/Los_Angeles"), "Asia/Kolkata")
    parts = f(date(2026, 9, 10))
    assert sorted(w for w, _ in parts) == pytest.approx([11.5 / 24, 12.5 / 24])
    assert sum(w * v["2.1"] for w, v in parts) == pytest.approx(2400 * 12.5 / 24 + 4800 * 11.5 / 24)    # 3,550
    assert f(date(2026, 9, 11)) is None and f(date(2026, 9, 9)) is None    # an overlapped AdMob day not stored
    day = date(2026, 9, 10)
    k, va = day.isoformat(), {"2.1": [550, 3000], "1.9": [1100, 6000]}     # GA4: 3,550 / 7,100 — the blended AdMob
    blk = {"versions": CHAIN, "R": R, "win": {"settled": [day]}}
    vd = imp.ver_data(_cx({k: FULL}, {k: va}, by, "America/Los_Angeles", "Asia/Kolkata"), blk)
    assert vd["rows"]["ads"]["new"] == pytest.approx(3000 / 150) and vd["rows"]["ads"]["old"] == pytest.approx(6000 / 290)
    vd = imp.ver_data(_cx({k: FULL}, {k: va}, {k: by[k]}, "Asia/Kolkata", "Asia/Kolkata"), blk)   # unblended: 4,800 ≠
    assert vd["rows"]["ads"]["r"] == [] and vd["rows"]["ads"]["off"] == 1                         # 3,550 → off
    assert imp._ver_fn(feed(by, "Asia/Kolkata"), "Asia/Kolkata")(day) == [(1.0, by["2026-09-10"])]   # one zone: its day


# ── through the engine (evaluate_app) on synthetic GA4 stores ──────────────────────────────────────────────────

def run(st, rv, ver):
    s = dict(st, window_end=END.isoformat())
    d, _ = eng.evaluate_app(s, "a", "App", {}, "2026-09-21T01:00:00Z", revenue=rv, ver=ver)
    check_impact(d["impact"], d)
    return d


def _store(last_ratio, new_x=1.0):
    """5 updates; GA4 impressions per user 4.0 on older versions, the newest one's users 10% more (the usual
    early-updater gap) — the LAST update's users `last_ratio` × instead, and its new users `new_x` × that (first-session
    ads). AdMob's impressions by version = GA4's (new + returning): the guard passes."""
    rels = _versions_every(5)

    def ipu(d, v):
        cur = [r[1] for r in rels if r[0] <= d]
        if cur and v == cur[-1]:
            return 4.0 * (last_ratio if v == rels[-1][1] else 1.10)
        return 4.0
    st, rv = make_impact_store(120, versions=rollout("1.0", rels))       # (its AdMob revenue: 4 a user everywhere —
    for k, va in st["vads"].items():                                     # only GA4's version split moves)
        d = date.fromisoformat(k)
        for v, x in st["vuse"][k].items():
            va[v] = [int(round(x[0] * ipu(d, v) * (new_x if v == rels[-1][1] else 1))), int(round(x[3] * ipu(d, v)))]
    by = {k: {v: x[0] + x[1] for v, x in va.items() if v not in ("_x", "_rest")} for k, va in st["vads"].items()}
    return st, rv, rels, by


def _last(st, rv, ver, rels):
    return next(x for x in run(st, rv, ver)["impact"]["updates"] if x["date"] == rels[-1][0].isoformat())


def test_fewer_ads_per_user_on_the_new_version_net_of_the_usual_gap_is_worse_and_joins_the_version_group():
    st, rv, rels, by = _store(0.85)
    b = _last(st, rv, feed(by, st["time_zone"]), rels)
    vc, r = b["versions_cmp"], b["versions_cmp"]["rows"]["ver_ads"]
    assert vc["bias"]["ads_releases"] == 4 and vc["bias"]["ads"] == pytest.approx(0.10, abs=1e-3)
    assert r["old"] == pytest.approx(4.0, abs=1e-3) and r["new"] == pytest.approx(3.4, abs=1e-3)
    assert r["diff"] == pytest.approx(-0.15, abs=1e-3)
    assert r["adj"] == pytest.approx(0.85 / 1.10 - 1, abs=1e-3) and r["n_days"] == 7 and r["status"] == "worse"
    v = b["verdict"]
    assert "ver_ads" in v["worse"] and v["level"] == "continue"           # one group (version) alone: no HOLD
    assert v["why"].startswith("New version ads per user 23% kam — sirf ek taraf"), v["why"]
    same = _last(st, rv, None, rels)
    assert same["versions_cmp"]["rows"]["ver_sessions"] == vc["rows"]["ver_sessions"]     # the siblings untouched
    assert imp.head_phrase("ver_ads", dict(r), {}) == "naye version pe ads per user purane se 23% kam (aam farak hata ke)"
    # the version group: ver_ads + a usage row = 2 groups → HOLD; ver_ads + ver_time = the same group → continue
    assert _verdict({"sessions": "worse", "ver_ads": "worse"})["level"] == "hold"
    assert _verdict({"ver_time": "worse", "ver_ads": "worse"})["level"] == "continue"
    assert _verdict({"ver_ads": "worse", "new_d7": "worse"})["level"] == "hold"


def test_new_installs_first_session_ads_on_the_new_version_never_move_the_row():
    # the measured trap of all users: the new version's new installs see 5× the ads in their first session —
    # returning users only see none of it (the usual gap only: Normal)
    st, rv, rels, by = _store(1.10, new_x=5.0)
    r = _last(st, rv, feed(by, st["time_zone"]), rels)["versions_cmp"]["rows"]["ver_ads"]
    assert r["status"] == "same" and abs(r["adj"]) < 0.01 and r["n_days"] == 7


def test_a_version_ga4_logs_twice_fails_the_guard_and_is_never_read_as_more_ads():
    st, rv, rels, by = _store(1.10)
    for k, va in st["vads"].items():                                      # the newest release logs every ad twice
        if k >= rels[-1][0].isoformat() and rels[-1][1] in va:
            va[rels[-1][1]] = [2 * x for x in va[rels[-1][1]]]
    r = _last(st, rv, feed(by, st["time_zone"]), rels)["versions_cmp"]["rows"]["ver_ads"]
    assert r["status"] == "low" and r["reason"] == "In dino GA4 aur AdMob ke ad impressions mel nahi khate"
    assert r["new"] is None and r["n_days"] == 0


def test_sampled_days_are_skipped_and_no_vads_yet_or_no_split_say_so():
    st, rv, rels, by = _store(0.85)
    ver = feed(by, st["time_zone"])
    s2 = dict(st, vads_mark={k: "s" for k in st["vads"] if k >= rels[-1][0].isoformat()})
    r = _last(s2, rv, ver, rels)["versions_cmp"]["rows"]["ver_ads"]
    assert r["status"] == "low" and r["reason"].startswith("In dino GA4 ne version-wise ad impressions sample se")
    s1 = dict(st, impact_v=1)                                             # vads still coming in (the migration)
    r = _last(s1, rv, ver, rels)["versions_cmp"]["rows"]["ver_ads"]
    assert r["status"] == "low" and r["reason"] == "GA4 ad impressions (version-wise) abhi aa rahe hain"
    assert _last(s1, rv, ver, rels)["versions_cmp"]["rows"]["ver_time"]["status"] != "low"   # the card stays
    s3 = dict(st, flags=dict(st["flags"], impact=dict(st["flags"]["impact"], vads_split=False)))
    r = _last(s3, rv, ver, rels)["versions_cmp"]["rows"]["ver_ads"]
    assert r["status"] == "unsure" and r["reason"].startswith("GA4 is property me naye aur old users alag nahi deta")


def test_the_usual_gap_is_the_ads_rows_own_and_needs_three_earlier_updates_with_ads_days():
    st, rv, rels, by = _store(0.85)
    keep = {k: v for k, v in by.items() if k >= (rels[2][0] - timedelta(days=1)).isoformat()}   # AdMob from update 3 on
    b = _last(st, rv, feed(keep, st["time_zone"]), rels)
    r = b["versions_cmp"]["rows"]["ver_ads"]
    assert b["versions_cmp"]["bias"]["ads_releases"] == 2 and b["versions_cmp"]["bias"]["releases"] == 4
    assert r["status"] == "unsure" and r["adj"] == pytest.approx(0.85 / 1.10 - 1, abs=1e-3)
    assert r["reason"].startswith("Pehle ke kam se kam 3 update ke version-wise ad impressions chahiye")


def test_without_the_version_store_or_its_days_the_row_is_low_data_and_says_why(capsys):
    st, rv, rels, by = _store(0.85)
    for ver in (None, feed({}, st["time_zone"])):                        # no store / the store without these days
        b = _last(st, rv, ver, rels)
        r = b["versions_cmp"]["rows"]["ver_ads"]
        assert r["status"] == "low" and r["reason"] == "App version ka AdMob data in dino ka nahi" and r["new"] is None
        assert "ver_ads" not in b["verdict"]["worse"]
    assert "skipped" not in capsys.readouterr().err                      # missing = feature off / not filled yet: no banner

    def broken(m):
        raise OSError("synthetic unreadable month")
    b = _last(st, rv, {"tz": st["time_zone"], "month": broken}, rels)
    assert b["versions_cmp"]["rows"]["ver_ads"]["reason"] == "App version ka AdMob data in dino ka nahi"
    assert "version ads per user skipped: OSError" in capsys.readouterr().err   # unreadable: the page's red banner


# ── the store side: fetch.admob_version.impressions_reader + uninstall_build.ver_feed ───────────────────────────

def _gz(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(obj, f)


def _month(app, rows):
    return {"v": 1, "app": app, "month": "2026-05", "units": [["u1", "Unit 1", "BANNER", "ANDROID"],
            ["u2", "Unit 2", "INTERSTITIAL", "ANDROID"]], "sources": [], "versions": ["", "2.1", "2.2"], "a": [], "b": rows}


@pytest.fixture
def store(tmp_path):
    d = str(tmp_path)
    st = {"v": 1, "accounts": {
        "acct-1": {"start": "2026-04-01", "a": [["2026-05-01", "2026-05-06"]], "b": [["2026-05-01", "2026-05-06"]],
                   "p": {"a": [], "b": [["2026-05-06", "2026-05-06"]]}},
        "acct-2": {"start": "2026-04-01", "a": [], "b": [["2026-05-02", "2026-05-07"]]},
        "acct-3": {"start": "2026-04-01", "a": [], "b": [["2026-05-01", "2026-05-31"]]}},
        "apps": {a: {"acct": "acct-%s" % a[-1], "m": {"2026-05": {"h": "0", "ver": {}}}}     # (as the store lists them)
                 for a in ("app-1", "app-2", "app-3")}}
    _gz(av.state_path(d), st)
    #       [day, unit, version, requests, matched, impressions, clicks, earnings micros]
    _gz(av.month_path(d, "app-1", "2026-05"), _month("app-1", [
        [1, 0, 1, 9, 9, 500, 0, 0],                 # day 1: acct-2 has no B for it → not a day
        [2, 0, 1, 9, 9, 100, 0, 0], [2, 1, 1, 9, 9, 50, 0, 0], [2, 0, 0, 9, 9, 7, 0, 0],
        [3, 0, 2, 9, 9, 9, 0, 0],
        [6, 0, 1, 9, 9, 1000, 0, 0]]))              # day 6: possibly partial ("p") → not a day
    _gz(av.month_path(d, "app-2", "2026-05"), _month("app-2", [[2, 0, 1, 9, 9, 30, 0, 0]]))
    _gz(av.month_path(d, "app-3", "2026-05"), _month("app-3", [[2, 0, 1, 9, 9, 4000, 0, 0]]))
    return d, av.load_state(d)


def test_the_reader_sums_b_impressions_over_units_and_apps_on_days_every_account_stored_whole(store):
    d, st = store
    got = av.impressions_reader(d, st, ["app-1", "app-2", "app-9"])("2026-05")      # app-9: unknown → adds nothing
    assert got == {"2026-05-02": {"2.1": 180, "": 7}, "2026-05-03": {"2.2": 9}, "2026-05-04": {}, "2026-05-05": {}}
    assert av.impressions_reader(d, st, ["app-1"])("2026-06") == {}
    assert av.impressions_reader(d, st, ["app-9", "app-1"]) is None                  # the app itself unknown
    os.remove(av.month_path(d, "app-2", "2026-05"))                                  # listed by the state, lost on disk:
    with pytest.raises(FileNotFoundError):                                           # never read as 0 impressions
        av.impressions_reader(d, st, ["app-1", "app-2"])("2026-05")


def test_ver_feed_takes_the_same_package_apps_in_the_apps_timezone_and_none_without_a_store(store):
    d, st = store
    a = {"app_id": "app-1", "package": "com.demo.x"}
    apps = [a, {"app_id": "app-2", "same_pkg": "com.demo.x"}, {"app_id": "app-3", "same_pkg": "com.demo.x"}]
    rev = {"tz": "Asia/Kolkata", "tz_by_app": {"app-3": "America/New_York"}}
    f = ub.ver_feed(st, d, rev, a, apps)
    assert f["tz"] == "Asia/Kolkata" and f["month"]("2026-05")["2026-05-02"] == {"2.1": 180, "": 7}   # no app-3
    assert ub.ver_feed(None, d, rev, a, apps) is None and ub.ver_feed(st, d, None, a, apps) is None


def test_an_update_already_final_moved_by_the_ads_row_is_shown_never_sent_as_news(monkeypatch):
    """The AdMob version history fills newest first: an update whose window closed before its ads days arrived can
    turn HOLD / WIN on a later run only because of this row — that is shown, never pushed as news about an old update.
    The same move by any other row is sent exactly as before."""
    st, rv, rels, by = _store(0.85)
    real, force = imp.verdict, {}

    def verdict(blk, rows, vrows, cx):                # the final blocks' level forced to HOLD by the given rows
        out = real(blk, rows, vrows, cx)
        if force.get("worse") and out["final"]:
            out.update(level="hold", worse=list(force["worse"]))
        return out
    monkeypatch.setattr(imp, "verdict", verdict)

    def second_run(worse):
        state, s, v = {}, dict(st, window_end=END.isoformat()), feed(by, st["time_zone"])
        force.clear()
        eng.evaluate_app(s, "a", "App", state, "2026-09-21T01:00:00Z", revenue=rv, ver=v)   # the first: seeds all
        force["worse"] = worse
        eng.evaluate_app(s, "a", "App", state, "2026-09-21T02:00:00Z", revenue=rv, ver=v)
        return [e for e in (state.get("episodes") or {}).values() if e.get("family") == "impact"]
    eps = second_run(["ver_ads", "sessions"])
    assert eps and all(e["notified_at"] and e["seeded"] for e in eps)
    eps = second_run(["sessions", "new_d7"])
    assert eps and all(e["notified_at"] is None and not e["seeded"] for e in eps)
