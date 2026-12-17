"""First open Home past the steps (HOME_V 2): the shared funnel body, final_home, home_rows, after_of / grow_after.
Synthetic data only (public repo)."""
import gzip
import json
from datetime import date, datetime, timedelta, timezone

from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_cc as fc

D = date(2026, 11, 3)


def _old_body(splash, cls, breakdown, any_time):
    sp = {"name": "splash", "filterExpression": gf._screen(splash)}
    if not any_time:
        sp["withinDurationFromPriorStep"] = gf.SPLASH_WITHIN
    return {"dateRanges": [{"startDate": "2026-11-03", "endDate": "2026-11-03"}],
            "funnel": {"isOpenFunnel": False, "steps": [
                {"name": "first_open", "filterExpression": {"funnelEventFilter": {"eventName": "first_open"}}}, sp,
                {"name": "step", "withinDurationFromPriorStep": gf.STEP_WITHIN, "filterExpression": gf._screen(cls)}]},
            "funnelBreakdown": {"breakdownDimension": {"name": breakdown}, "limit": str(gf.CHUNK)}}


def test_without_step_screens_the_body_is_the_old_three_step_one():
    for any_time in (False, True):
        for after in (None, [], ()):
            assert gf.funnel_body("S", "H", D, D, "countryId", any_time, after=after) == _old_body("S", "H", "countryId",
                                                                                                    any_time)


def test_with_step_screens_the_part_after_the_splash_alternates():
    b = gf.funnel_body("S", "H", D, D, "date", after=["L", "P"])
    st = b["funnel"]["steps"]
    assert [s["name"] for s in st] == ["first_open", "splash"] + list(gf.ALT)
    assert [s.get("withinDurationFromPriorStep") for s in st] == [None, "600s", "3600s", "300s", "3600s", "300s", "3600s",
                                                                  "300s", "3600s"]
    assert all(s["filterExpression"] == gf._screen("H") for s in st[2::2])
    assert all(s["filterExpression"] == {"orGroup": {"expressions": [gf._screen("L"), gf._screen("P")]}} for s in st[3::2])
    one = gf.funnel_body("S", "H", D, D, "date", any_time=True, after=["L"])["funnel"]["steps"]
    assert "withinDurationFromPriorStep" not in one[1] and one[3]["filterExpression"] == gf._screen("L")


def _counts(users):
    """{screen string after the Splash ('H' Home / 'x' a step): users} → the alternating funnel's counts, by GA4's rule
    (a user counts at a step when they reached it and all before, in order)."""
    n = {k: 0 for k in gf.ALT}
    for seq, c in users.items():
        want, k = "H", 0
        for ch in seq:
            if k < len(gf.ALT) and ch == want:
                n[gf.ALT[k]] += c
                k, want = k + 1, ("x" if want == "H" else "H")
    return n


def test_final_home_counts_the_users_who_end_on_the_home_past_the_steps():
    users = {"H": 30,           # no step at all (a re-install with the language kept): on the Home
             "xH": 20,          # steps first, then the Home
             "Hx": 9,           # the Home opens under the steps, the user quits on a step
             "HxH": 15,         # the Home under the steps, past them, back on the Home
             "HxHx": 3, "HxHxH": 4, "HxHxHx": 1, "HxHxHxH": 2,     # mid Homes between steps
             "HHxxH": 1, "x": 7, "": 5, "xHx": 2}                  # repeats, a step only, nothing, a step asked by the Home
    assert gf.final_home(_counts(users)) == sum(c for s, c in users.items() if s.endswith("H")) == 72


def test_final_home_stays_within_zero_and_the_first_home_and_counts_a_clamp():
    gf.clamps(reset=True)
    assert gf.final_home({"home1": 10, "step1": 14}) == 0
    assert gf.final_home({"home1": 10, "step1": 0, "home2": 9}) == 10
    assert gf.final_home({"home1": 10, "step1": 4, "home2": 3}) == 9
    assert gf.clamps(reset=True) == 2 and gf.clamps() == 0


def test_home_rows_reads_both_shapes_per_value_and_the_total_row():
    alt = {"first_open": {"US": 100, "RESERVED_TOTAL": 150}, "splash": {"US": 90, "RESERVED_TOTAL": 130},
           "home1": {"US": 88, "RESERVED_TOTAL": 120}, "step1": {"US": 80, "RESERVED_TOTAL": 100},
           "home2": {"US": 70, "RESERVED_TOTAL": 85}, "step2": {"US": 5}, "home3": {"US": 4}}
    assert gf.home_rows(alt) == {"US": [100, 90, 88 - 80 + 70 - 5 + 4, 88], "RESERVED_TOTAL": [150, 130, 105, 120]}
    three = {"first_open": {"20261103": 10, "20261104": 4}, "splash": {"20261103": 9}, "step": {"20261103": 7}}
    assert gf.home_rows(three) == {"20261103": [10, 9, 7, 7], "20261104": [4, 0, 0, 0]}
    assert gf.home_rows({}) == {}


def test_after_of_takes_the_union_else_the_picked_steps():
    assert gf.after_of({"after": ["P2", "L"], "steps": {"language": "L"}}) == ["P2", "L"]
    assert gf.after_of({"steps": {"splash": "S", "home": "H", "permission": "P", "language": "L"}}) == ["L", "P"]
    assert gf.after_of({"steps": {"splash": "S", "home": "H"}}) == [] and gf.after_of(None) == []


def test_grow_after_adds_every_step_like_screen_and_never_shrinks():
    store = {"after": ["OldIntro"], "steps_changed": [{"at": "2026-11-01", "from": {"splash": "S", "home": "H",
                                                                                    "permission": "PermA"}}]}
    disc = [["SplashScreen", 90], ["MainScreen", 80], ["PermB", 30], ["LangPick", 20], ["AdActivity", 50],
            ["CallerCadPermissionScreen", 5], ["(not set)", 3], ["DetailScreen", 9]]
    got = gf.grow_after(store, disc, {"splash": "SplashScreen", "home": "MainScreen", "permission": "PermB"})
    assert got == store["after"] == ["LangPick", "OldIntro", "PermA", "PermB"]
    assert gf.grow_after(store, [], {"splash": "S", "home": "H"}) == ["LangPick", "OldIntro", "PermA", "PermB"]


# ── the main store: new fields, the re-read of old days ("rehome"), the union, the log line ─────────────────────────
NOW = datetime(2026, 11, 20, 6, 0, tzinfo=timezone.utc)
TODAY = date(2026, 11, 20)
STEPS = {"splash": "SplashActivity", "home": "MainActivity", "language": "LanguageActivity", "permission": "PermissionActivity"}
# alternating counts of one day: Home = 88 − 60 + 50 − 10 + 5 = 73, the first Home 88 (home_any: 90 / 74)
ALT_N = {"first_open": 100, "splash": 92, "home1": 88, "step1": 60, "home2": 50, "step2": 10, "home3": 5, "step3": 0, "home4": 0}
ALT_ANY = dict(ALT_N, splash=95, home1=90, step1=62, home2=51)


class AltGA:
    """Fake GA4: discovery names the screens; a funnel is answered per day by its step names (alternating or 3-step).
    stop_after: the call count after which funnels raise Stop; gone: days GA4 does not answer."""

    def __init__(self, stop_after=None, gone=(), prop=None, disc=None):
        self.calls, self.asked, self.stop_after, self.tok, self.gone = 0, [], stop_after, 0, {g.replace("-", "") for g in gone}
        self.prop = prop if prop is not None else {"quota": None, "stop": None}
        self.disc = disc or [("SplashActivity", 100), ("MainActivity", 90), ("LanguageActivity", 70), ("PermissionActivity", 50)]

    def report_all(self, body, event=None, events=None, extra=None):
        self.calls += 1
        self.asked.append(("disc",))
        return [{"unifiedScreenClass": c, "activeUsers": n} for c, n in self.disc]

    def funnel(self, body):
        if self.stop_after is not None and self.calls >= self.stop_after:
            raise gf.Stop("calls")
        self.calls += 1
        steps = body["funnel"]["steps"]
        a, b = (date.fromisoformat(body["dateRanges"][0][k]) for k in ("startDate", "endDate"))
        self.asked.append(("funnel", a, b, steps))
        anyt = "withinDurationFromPriorStep" not in steps[1]
        rows, d = [], a
        while d <= b:
            k = d.strftime("%Y%m%d")
            if k not in self.gone:
                n = ALT_ANY if anyt else ALT_N
                for i, st in enumerate(steps):
                    v = n.get(st["name"], 61 if st["name"] == "step" else 0)
                    rows.append({"dimensionValues": [{"value": "%d. %s" % (i + 1, st["name"])}, {"value": k}],
                                 "metricValues": [{"value": str(v)}]})
            d += timedelta(days=1)
        return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": "date"}],
                                "metricHeaders": [{"name": "activeUsers"}], "rows": rows}}

    def home_calls(self):
        return [x for x in self.asked if x[0] == "funnel"]


def old_store(first="2026-09-03", last="2026-11-20", skip=(), **kw):
    """A store written before HOME_V 2: every day read by the old method (no hv), its backfill done, its window fresh."""
    days, d = {}, date.fromisoformat(first)
    while d <= date.fromisoformat(last):
        if d.isoformat() not in skip:
            days[d.isoformat()] = {"first_open": 100, "splash": 92, "home": 88, "splash_any": 95, "home_any": 90, "language": 60}
        d += timedelta(days=1)
    s = {"v": gf.STORE_V, "steps": dict(STEPS), "steps_at": gf.gu._now_iso(NOW - timedelta(days=1)), "days": days,
         "recent_at": gf.gu._now_iso(NOW - timedelta(hours=1)), "backfill": {"from": first, "next": "2026-11-06", "done": True}}
    s.update(kw)
    return s


def test_a_normal_read_writes_hv_h1_ha1_and_sg_and_the_final_home():
    store = {"v": gf.STORE_V}
    ga = AltGA()
    assert gf.step_app(ga, store, TODAY, date(2026, 11, 10), NOW) == "fetched"
    assert store["hv"] == gf.HOME_V and "rehome" not in store                        # a new store: no re-read
    assert store["after"] == ["LanguageActivity", "PermissionActivity"]
    rec = store["days"]["2026-11-15"]
    assert rec["home"] == 73 and rec["h1"] == 88 and rec["home_any"] == 74 and rec["ha1"] == 90 and rec["hv"] == gf.HOME_V
    assert rec["sg"] == fc.sig(store["steps"], store["after"]) != fc.sig(store["steps"], None)
    assert rec["language"] == 61 and "step1" not in rec                                 # the steps funnels: as before
    homes = [c for c in ga.home_calls() if len(c[3]) == 9]
    assert homes and all(c[3][3]["filterExpression"] == gf._screens(store["after"]) for c in homes)
    assert gf.zero_day(store["steps"])["hv"] == gf.HOME_V


def test_a_store_of_an_app_without_step_screens_takes_the_new_method_at_once_and_reads_nothing_again():
    store = old_store(steps={"splash": "SplashActivity", "home": "MainActivity"})
    ga = AltGA(disc=[("SplashActivity", 100), ("MainActivity", 90)])
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW) == "fresh"
    assert store["hv"] == gf.HOME_V and "rehome" not in store and not ga.home_calls()
    assert all(r["hv"] == gf.HOME_V and r["home"] == 88 for r in store["days"].values())   # its old days ARE the new Home
    # an update adds step screens later: the weekly look grows the union, yet no old day turns "old method" (nor a re-read)
    store["steps_at"] = gf.gu._now_iso(NOW - timedelta(days=8))
    ga2 = AltGA()
    gf.step_app(ga2, store, TODAY, date(2026, 9, 1), NOW + timedelta(days=1))
    assert store["after"] == ["LanguageActivity", "PermissionActivity"] and "rehome" not in store
    assert all(r["hv"] == gf.HOME_V for r in store["days"].values()) and gf.after_of(store)


def test_an_old_store_starts_the_rehome_and_reads_its_days_newest_first_merged_into_the_records():
    store = old_store(skip=("2026-10-05",))
    keep = dict(store["days"]["2026-09-03"], language=60)
    ga = AltGA(gone=("2026-09-20",))
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW) == "fetched"
    assert store["rehome"] == {"next": "2026-09-21"} and "recent_at" in store            # 3 chunks a run (REHOME_CHUNKS)
    c = [x for x in ga.home_calls() if len(x[3]) == 9]
    assert [(x[1], x[2]) for x in c[0::2]] == [(date(2026, 11, 6), date(2026, 11, 20)),   # the window: the normal read, new
                                                (date(2026, 10, 22), date(2026, 11, 5)), (date(2026, 10, 7), date(2026, 10, 21)),
                                                (date(2026, 9, 22), date(2026, 10, 6))]     # then 3 chunks, newest first
    ga = AltGA(gone=("2026-09-20",))
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=5)) == "fetched"
    c = ga.home_calls()
    assert [(x[1], x[2]) for x in c[0::2]] == [(date(2026, 9, 7), date(2026, 9, 21)), (date(2026, 9, 3), date(2026, 9, 6))]
    assert "rehome" not in store and store["hv"] == gf.HOME_V                            # done in the second run
    assert [len(x[3]) for x in c] == [9] * len(c) == [9] * 4
    assert ["withinDurationFromPriorStep" in x[3][1] for x in c[:4]] == [True, False, True, False]    # home, home_any, …
    new = store["days"]["2026-10-20"]
    assert new == {"first_open": 100, "splash": 92, "home": 73, "h1": 88, "splash_any": 95, "home_any": 74, "ha1": 90,
                   "language": 60, "hv": gf.HOME_V, "sg": fc.sig(STEPS, store["after"])}       # merged: language stays
    assert store["days"]["2026-09-20"]["home"] == 88 and "hv" not in store["days"]["2026-09-20"]   # GA4 gave nothing: kept
    assert "2026-10-05" not in store["days"]                                              # a day the store lacks: not added
    assert store["days"]["2026-09-03"]["hv"] == gf.HOME_V and keep["home"] == 88
    assert store["backfill"] == {"from": "2026-09-03", "next": "2026-11-06", "done": True}


def test_the_rehome_does_at_most_rehome_chunks_a_run_and_starts_under_the_recent_window_which_the_normal_read_takes():
    assert gf.REHOME_CHUNKS == 3
    store = old_store(first="2026-06-01")                               # (about 6 chunks of old days)
    ga = AltGA()
    gf.step_app(ga, store, TODAY, date(2026, 6, 1), NOW)
    assert len([x for x in ga.home_calls() if len(x[3]) == 9]) == 2 + 3 * 2          # the window (2 calls) + 3 chunks (6)
    assert store["rehome"] == {"next": "2026-09-21"}
    assert all(store["days"][d]["hv"] == gf.HOME_V for d in ("2026-11-06", "2026-11-20", "2026-10-22", "2026-09-22"))
    assert "hv" not in store["days"]["2026-09-21"]
    ga = AltGA()
    gf.step_app(ga, store, TODAY, date(2026, 6, 1), NOW + timedelta(minutes=5))
    assert ga.home_calls()[0][1:3] == (date(2026, 9, 7), date(2026, 9, 21))             # on where it was: no window re-read
    assert len(ga.home_calls()) == 6 and store["rehome"] == {"next": "2026-08-07"}


def test_the_rehome_only_goes_while_the_stage_clock_leaves_room_and_the_normal_reads_always_do():
    store = old_store(first="2026-10-01")
    ga = AltGA()
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW, lambda: False) == "fetched"
    home9 = [x for x in ga.home_calls() if len(x[3]) == 9]
    assert store["rehome"] == {"next": "2026-11-05"} and [x[1:3] for x in home9[::2]] == [(date(2026, 11, 6), date(2026, 11, 20))]
    assert gf.step_app(AltGA(), store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=5)) == "fetched"
    assert "rehome" not in store


def test_the_rehome_starts_under_the_window_looks_at_the_screens_and_a_stop_keeps_the_progress():
    store = old_store(first="2026-10-01")
    ga = AltGA(stop_after=1 + 4 + 2 + 1)                                # discovery, the window (4), one whole chunk, half a chunk
    try:
        gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW)
        raise AssertionError("no stop")
    except gf.Stop:
        pass
    assert ga.asked[0] == ("disc",) and store["steps_at"] == gf.gu._now_iso(NOW)             # looked at the screens now
    assert store["rehome"] == {"next": "2026-10-21"}                                    # moved after the whole chunk only
    assert store["days"]["2026-11-10"]["hv"] == gf.HOME_V and store["days"]["2026-11-04"]["hv"] == gf.HOME_V
    assert "hv" not in store["days"]["2026-10-10"]
    ga2 = AltGA()
    assert gf.step_app(ga2, store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=5)) == "fetched"
    assert ga2.asked[0][0] == "funnel" and ga2.asked[0][1:3] == (date(2026, 10, 7), date(2026, 10, 21))   # on where it was
    assert "rehome" not in store and all(r["hv"] == gf.HOME_V for r in store["days"].values())
    ga3 = AltGA()
    assert gf.step_app(ga3, store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=10)) == "fresh" and not ga3.calls


def test_a_day_read_with_another_splash_or_home_is_read_again_with_those_screens():
    store = old_store(first="2026-09-03", steps_changed=[{"at": "2026-10-01", "from": {"splash": "OldSplash", "home": "MainActivity",
                                                                                      "language": "OldLang"}}])
    ga, ga2 = AltGA(), AltGA()
    gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW)
    gf.step_app(ga2, store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=5))          # (3 chunks a run)
    old, cur = store["days"]["2026-09-10"], store["days"]["2026-09-30"]                    # last read: OldSplash / today's
    assert old["hv"] == cur["hv"] == gf.HOME_V and old["home"] == 73 and old["h1"] == 88 and old["language"] == 60
    assert old["sg"] == fc.sig({"splash": "OldSplash", "home": "MainActivity"}, store["after"]) != cur["sg"]
    asked = [(x[1], x[2], x[3][1]["filterExpression"]) for x in ga.asked + ga2.asked if x[0] == "funnel"]
    olds = [(a, b) for a, b, f in asked if f == gf._screen("OldSplash")]
    assert olds and all(b <= date(2026, 9, 16) for _, b in olds) and any(a <= date(2026, 9, 10) <= b for a, b in olds)
    assert all(a >= date(2026, 9, 17) for a, b, f in asked if f == gf._screen("SplashActivity") and b < date(2026, 10, 1))
    assert "OldLang" in store["after"] and "rehome" not in store                          # the old screen is in the union


def test_a_day_whose_screens_are_unknown_stays_as_it_was():
    store = old_store(first="2026-09-03", steps_changed=[{"at": "2026-10-01", "from": {"home": "MainActivity"}}])
    for i in range(2):
        gf.step_app(AltGA(), store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=5 * i))
    assert "hv" not in store["days"]["2026-09-10"] and store["days"]["2026-09-10"]["home"] == 88
    assert store["days"]["2026-09-30"]["hv"] == gf.HOME_V and "rehome" not in store


def test_the_migration_run_never_walks_a_stale_backfill_pointer():
    store = old_store(first="2026-09-03")
    store["backfill"]["next"] = "2026-09-25"                # months old: "recent_at" kept it lifted
    ga = AltGA()
    gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW)
    whole = [(x[1], x[2]) for x in ga.asked if x[0] == "funnel" and x[3][-1]["name"] != "home4" and x[3][2]["name"] == "step"
             and x[3][2]["filterExpression"] == gf._screen("LanguageActivity")]
    recent = TODAY - timedelta(days=gf.RECENT_DAYS - 1)
    assert whole and all(a >= recent for a, _ in whole)    # whole-record reads: the recent window only, read this run
    assert all(r.get("hv") == gf.HOME_V for k, r in store["days"].items() if k >= recent.isoformat())
    assert store["days"]["2026-10-01"]["language"] == 60    # an old day keeps its other fields (the rehome merges)


def test_after_a_break_the_migration_still_reads_the_days_the_last_refresh_left_not_final():
    store = old_store(first="2026-09-03", recent_at=gf.gu._now_iso(NOW - timedelta(days=20)))
    store["backfill"]["next"] = "2026-09-25"
    ga = AltGA()
    gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW)
    whole = [(x[1], x[2]) for x in ga.asked if x[0] == "funnel" and x[3][2]["name"] == "step"
             and x[3][2]["filterExpression"] == gf._screen("LanguageActivity")]
    lift = gf.gu.refresh_from({"recent_at": gf.gu._now_iso(NOW - timedelta(days=20))},
                              TODAY - timedelta(days=gf.RECENT_DAYS - 1), gf.FINAL_LAG + 1)
    assert lift < TODAY - timedelta(days=gf.RECENT_DAYS - 1)            # (the break reaches under the window)
    assert min(a for a, _ in whole) == lift > date(2026, 9, 25)


def test_a_break_with_a_renamed_splash_keeps_the_days_the_migration_run_read_whole():
    """Last refreshed 20 days ago, the Splash renamed meanwhile: the migration run reads the break's days whole with the
    NEW Splash (the look records the change today); the re-read never reads them again with the old one (it would only
    guess their screens), while the older days are re-read with the old Splash."""
    store = old_store(first="2026-09-03", recent_at=gf.gu._now_iso(NOW - timedelta(days=20)))
    store["backfill"]["next"] = "2026-09-25"                # (a real break: the pointer sits where the last walk left it)
    ga = AltGA(disc=[("SplashNewScreen", 100), ("MainActivity", 90), ("LanguageActivity", 70), ("PermissionActivity", 50)])
    gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW)
    assert store["steps"]["splash"] == "SplashNewScreen" and store["steps_changed"][-1]["at"] == TODAY.isoformat()
    lift = gf.gu.refresh_from({"recent_at": gf.gu._now_iso(NOW - timedelta(days=20))},
                              TODAY - timedelta(days=gf.RECENT_DAYS - 1), gf.FINAL_LAG + 1)
    old = [(x[1], x[2]) for x in ga.asked if x[0] == "funnel" and x[3][1]["filterExpression"] == gf._screen("SplashActivity")]
    brk, older = lift + timedelta(days=2), lift - timedelta(days=3)
    assert store["days"][brk.isoformat()]["sg"] == fc.sig(store["steps"], store["after"])
    assert not any(a <= brk <= b for a, b in old)
    assert store["days"][older.isoformat()]["sg"] == fc.sig({"splash": "SplashActivity", "home": "MainActivity"}, store["after"])


def test_a_collapsed_re_read_answer_never_replaces_a_stored_day(monkeypatch):
    assert gf._fell({"first_open": 40, "splash": 39}, {"first_open": 100, "splash": 92})          # first opens under half
    assert gf._fell({"first_open": 100, "splash": 30}, {"first_open": 100, "splash": 92})         # the Splash under half
    assert not gf._fell({"first_open": 60, "splash": 50}, {"first_open": 100, "splash": 92})
    assert not gf._fell({"first_open": 1, "splash": 1}, {"first_open": 10, "splash": 9})          # under REF_MIN: not judged
    assert gf._fell({"first_open": 100, "splash": 92, "splash_any": 9}, {"first_open": 100, "splash": 92, "splash_any": 95})
    store, k = old_store(first="2026-11-01"), "2026-11-02"
    real = gf.read_chunk

    def chunk(ga, steps, a, b, after=None, funnels=gf.FUNNELS):
        out = real(ga, steps, a, b, after=after, funnels=funnels)
        if k in out and tuple(funnels) == ("home", "home_any"):
            out[k].update(first_open=10, splash=9)
        return out
    monkeypatch.setattr(gf, "read_chunk", chunk)
    gf.step_app(AltGA(), store, TODAY, date(2026, 9, 1), NOW)
    assert "hv" not in store["days"][k] and store["days"][k]["first_open"] == 100 and store["days"][k]["home"] == 88
    assert store["days"]["2026-11-03"]["hv"] == gf.HOME_V and "rehome" not in store


def test_the_rehome_waits_while_an_hourly_bucket_is_under_75_percent():
    full = {"tokensPerProjectPerHour": {"consumed": 1000, "remaining": 13000}}
    low = {"tokensPerProjectPerHour": {"consumed": 5000, "remaining": 9000}}
    store = old_store(first="2026-10-01")
    ga = AltGA(prop={"quota": low, "stop": None})
    assert gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW) == "fetched"            # (it looked at the screens)
    assert store["rehome"] == {"next": "2026-11-05"} and all(x[1:3] == (date(2026, 11, 6), date(2026, 11, 20)) for x in ga.home_calls())
    ga = AltGA(prop={"quota": full, "stop": None})
    gf.step_app(ga, store, TODAY, date(2026, 9, 1), NOW + timedelta(minutes=5))
    assert "rehome" not in store and ga.home_calls()


def test_the_union_of_step_screens_grows_at_a_look_and_the_funnel_waits_on_all_of_them():
    store = {"v": gf.STORE_V, "hv": gf.HOME_V, "after": ["IntroActivity"], "steps": dict(STEPS),
             "steps_at": gf.gu._now_iso(NOW - timedelta(days=8))}
    ga = AltGA()
    gf.step_app(ga, store, TODAY, date(2026, 11, 15), NOW)
    assert store["after"] == ["IntroActivity", "LanguageActivity", "PermissionActivity"]
    first = ga.home_calls()[0][3]
    assert first[3]["filterExpression"] == gf._screens(["IntroActivity", "LanguageActivity", "PermissionActivity"])
    ga = AltGA(disc=[("SplashActivity", 100), ("MainActivity", 90)])                      # a later pick finds fewer: never shrinks
    store["steps_at"] = gf.gu._now_iso(NOW - timedelta(days=8))
    gf.step_app(ga, store, TODAY, date(2026, 11, 15), NOW + timedelta(hours=7))
    assert store["after"] == ["IntroActivity", "LanguageActivity", "PermissionActivity"]


def test_refresh_all_counts_the_stores_still_re_reading_and_the_clamped_answers(monkeypatch, tmp_path):
    data = str(tmp_path)
    aid = "ca-app-pub-0000000000000001~1"
    route = {"property_id": "111", "stream_id": "222", "owner": "o"}
    monkeypatch.setattr(gf.gu, "load_state", lambda d: {"routes": {"by_package": {"com.example.alpha": route}}, "tz": {"111": "UTC"}, "fetch": {}})
    monkeypatch.setattr(gf.gaud, "_uni_meta", lambda ust, d, a, r: {"history_start": "2026-09-20"})
    monkeypatch.setattr(gf.ga4, "access_token", lambda c, s, r: "tok")
    path = gf.store_path(data, aid)
    import os
    os.makedirs(os.path.dirname(path))
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(old_store(first="2026-10-01"), f)
    made = []

    class A(AltGA):
        def __init__(self, token, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS):
            super().__init__(stop_after=1 + 2, prop=prop)                    # one chunk a run
            made.append(self)
    monkeypatch.setattr(gf, "App", A)
    monkeypatch.setitem(ALT_N, "step1", 95)                                 # a clamped answer: Home under 0
    monkeypatch.setitem(ALT_N, "home2", 0)
    cfg = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}
    out = gf.refresh_all(cfg, data, [{"app_id": aid, "package": "com.example.alpha"}], NOW)
    assert out["apps"] == {aid: "deferred"} and out["counts"]["rehome"] == 1 and out["counts"]["clamped"] >= 1
    line = gf.log_line(out)
    assert ", re-reading 1, clamped " in line and "Activity" not in line and "example" not in line
    plain = gf.log_line({"counts": {"selected": 1}})
    assert "re-reading" not in plain and "clamped" not in plain and plain.endswith("tokens 0")
    out["error"] = "KeyError"
    assert gf.log_line(out).endswith(", error KeyError")


def test_refresh_all_leaves_the_second_half_of_the_clock_to_the_normal_reads(monkeypatch, tmp_path):
    data = str(tmp_path)
    aid = "ca-app-pub-0000000000000001~1"
    route = {"property_id": "111", "stream_id": "222", "owner": "o"}
    monkeypatch.setattr(gf.gu, "load_state", lambda d: {"routes": {"by_package": {"com.example.alpha": route}}, "tz": {"111": "UTC"}, "fetch": {}})
    monkeypatch.setattr(gf.gaud, "_uni_meta", lambda ust, d, a, r: {"history_start": "2026-09-20"})
    monkeypatch.setattr(gf.ga4, "access_token", lambda c, s, r: "tok")
    path = gf.store_path(data, aid)
    import os
    os.makedirs(os.path.dirname(path))
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(old_store(first="2026-10-01"), f)
    made = []

    class A(AltGA):
        def __init__(self, token, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS):
            super().__init__(prop=prop)
            made.append(self)
    monkeypatch.setattr(gf, "App", A)
    cfg = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}
    ticks = iter([0, 100, 100, 100, 100])                   # the stage began 100 s ago of 150: past REHOME_SHARE, not over
    out = gf.refresh_all(cfg, data, [{"app_id": aid, "package": "com.example.alpha"}], NOW, clock=lambda: next(ticks, 100))
    assert out["apps"] == {aid: "fetched"} and out["counts"]["rehome"] == 1
    assert all(x[1:3] == (date(2026, 11, 6), date(2026, 11, 20)) for x in made[0].home_calls())     # the window, no old chunk
