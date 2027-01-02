"""🔎 Check now — the rules (admob_iq/engine/check.py), on made-up numbers worked out by hand.

What must hold: a fall is dated to the day it began; a place that stopped earning is told apart from fewer users, from the
ads having stopped and from a place that only moved; a new country never looks like a fall in return days; one cause is one
line; one number alone is never on the line; ads money needs the same answer 4 weeks in a row, enough cost, ads that still
run, and never says stop where the organic users that go with the ads bring the cost back; a missing input is never OK."""
import math

import pytest

from admob_iq.engine import check as ck

END = ck.o("2026-06-30")


def ser(v, end=END):
    return ck.Ser(end - len(v) + 1, list(v))


# ── days and series ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_step_is_dated_to_the_day_it_began():
    assert ck.step([10.0] * 40 + [6.0] * 20) == (40, 10.0, 6.0)
    assert ck.step([10.0] * 60) is None and ck.step([5.0] * 30 + [9.0] * 30) is None


def test_an_alerts_day_and_levels_are_read_from_the_series_again():
    s = ser([100.0] * 80 + [60.0] * 20)
    assert ck.began(s, END - 12, END) == (END - 19, 100.0, 60.0)          # (the alert said 12 days ago, the fall is 20 old)
    assert ck.began(ser([None] * 60 + [100.0] * 40), END - 12, END) is None


def test_a_mean_needs_most_of_its_days():
    s = ser([10.0] * 5 + [None] * 5)
    assert s.mean(END - 9, END) is None and s.mean(END - 9, END - 5) == 10.0


@pytest.mark.parametrize("name,cat", [("Demo Calculator with Caller ID", "calculator"), ("Demo Caller ID", "phone"),
                                      ("Demo Gallery", "gallery"), ("Something Else", None), (None, None)])
def test_the_kind_of_app_is_its_first_such_word(name, cat):
    assert ck.cat_of(name) == cat


# ── what the other engines say ───────────────────────────────────────────────────────────────────────────────────────────
def alert(metric, since, b, a, closed=None):
    return {"metric": metric, "dir": "down", "family": "act_drift", "started": ck.iso(since), "before": b, "now": a,
            **({"closed": ck.iso(closed)} if closed else {})}


def test_one_finding_per_measure_and_a_closed_one_only_while_the_fall_is_there():
    low, back = ser([100.0] * 80 + [60.0] * 40), ser([100.0] * 60 + [60.0] * 30 + [99.0] * 30)
    x = {"open": [], "closed": [alert("ret_dau", END - 39, 100, 60, END - 5), alert("ret_dau", END - 60, 100, 70, END - 30)]}
    f = ck.act_found(x, {"old": low}, END)
    assert [(q["k"], q["since"], q["b"], q["a"]) for q in f] == [("old", END - 39, 100.0, 60.0)]
    assert ck.act_found(x, {"old": back}, END) == []
    assert ck.act_found({"open": [dict(alert("ret_dau", END - 39, 100, 60), dir="up")]}, {"old": low}, END) == []


def test_a_fall_of_ads_per_user_is_one_of_every_source():
    """That tab counts AdMob's own network (5 → 2.5 ads a user). Every source: 8 → 7.3 = no fall; 8 → 7 (not a half, still a real one) or
    4.8 = a fall, in those numbers, a closed alert too. Only ads and eCPM are asked so, and only where every source is known."""
    to, al = lambda v: ser([8.0] * 80 + [v] * 40), lambda m: {"open": [alert(m, END - 30, 5.0, 2.5)]}
    flat, fell = to(8.0), to(4.8)
    got = lambda x, **S: [(f["k"], f["b"], f["a"]) for f in ck.act_found(x, S, END)]
    assert got(al("ads"), adsu=flat, every=True) == got(al("ecpm"), ecpm=flat, every=True) == got(al("ads"), adsu=to(7.3), every=True) == []
    assert got(al("ads"), adsu=to(7.0), every=True) == [("adsu", 8.0, 7.0)] and got(al("ads"), adsu=fell, every=True) == [("adsu", 8.0, pytest.approx(4.8))]
    assert got({"closed": [alert("ads", END - 30, 5.0, 2.5, END - 3)]}, adsu=fell, every=True) == [("adsu", 8.0, pytest.approx(4.8))]
    assert got(al("ads"), adsu=flat, every=False) == got(al("ads"), adsu=flat) == [("adsu", 5.0, 2.5)]
    assert got(al("ret_dau"), old=flat, every=True) == [("old", 5.0, 2.5)]


def test_the_update_check_is_heard_only_while_it_is_new():
    u = lambda d, lv: {"label": "v2", "date": ck.iso(d), "level": lv, "head": {"row": "new_d1"}}
    assert [f["k"] for f in ck.impact_found([u(END - 10, "halt"), u(END - 10, "ok"), u(END - 200, "halt")], END)] == ["impact"]


# ── return days ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def country(rate, n, lo, hi):
    return {d: (rate(d) * n, n) for d in range(lo, hi + 1)}


def test_a_new_country_with_a_low_return_is_not_a_fall():
    j, e = 7, END - 7 - ck.FIN
    cc = {"US": country(lambda d: .20, 100, e - 111, e), "IN": country(lambda d: .05, 300, e - 111, e - 28)}
    cc["IN"].update(country(lambda d: .05, 3000, e - 27, e))               # (ads opened India wide 4 weeks ago)
    r = ck.returns(cc, j, END)
    raw = lambda a, z: sum(cc[c][d][0] for c in cc for d in range(a, z + 1)) / sum(cc[c][d][1] for c in cc for d in range(a, z + 1))
    assert raw(e - 27, e) < .7 * raw(e - 111, e - 28)                       # (the plain number fell a lot …)
    assert r["st"] == "ok" and abs(r["rel"]) < 1e-9                         # (… no country's own did)


def test_a_real_fall_is_found_with_the_day_users_came_back_less():
    j, e = 7, END - 7 - ck.FIN
    cc = {"US": country(lambda d: .20 if d < e - 27 else .12, 100, e - 111, e)}
    r = ck.returns(cc, j, END)
    assert r["st"] == "fell" and r["since"] == e - 27 + j and r["rel"] == pytest.approx(-.4)
    assert [f["k"] for f in ck.ret_found([r])] == ["ret7"]


def test_too_few_new_users_is_no_data():
    e = END - 7 - ck.FIN
    r = ck.returns({"US": country(lambda d: .2, 20, e - 111, e)}, 7, END)
    assert r["st"] == "nodata" and r["a"] is None


# ── ad places ────────────────────────────────────────────────────────────────────────────────────────────────────────────
N = 150


def place(usd, req=1000.0):
    r = list(req) if isinstance(req, list) else [req] * N
    return {"usd": list(usd), "req": r, "mat": [x * .9 for x in r], "imp": [x * .5 for x in r]}


FLAT = [10000.0] * N


def test_a_place_that_stopped_is_found_with_its_day_and_what_stopped():
    P = {("home_native", "native"): place([200.0] * N),
         ("aftercall_box", "native"): place([80.0] * 110 + [4.0] * 40, [1000.0] * 110 + [30.0] * 40)}
    f, = ck.place_found(P, FLAT, FLAT, END)
    assert (f["x"], f["since"], f["b"], f["a"], f["note"]) == ("aftercall_box", END - 39, 80.0, 4.0, "req")
    assert f["lost"] == pytest.approx(76.0)


@pytest.mark.parametrize("why,P,users,new", [
    ("the app lost those users", {("a_native", "native"): place([80.0] * 110 + [8.0] * 40), ("b_x", "banner"): place([200.0] * N)},
     [10000.0] * 110 + [1000.0] * 40, FLAT),
    ("its ads stopped: new users see it", {("lang_native", "native"): place([80.0] * 110 + [8.0] * 40), ("b_x", "banner"): place([200.0] * N)},
     FLAT, [5000.0] * 110 + [500.0] * 40),
    ("it only moved to a like place", {("aftercall_box", "native"): place([80.0] * 110 + [2.0] * 40), ("b_x", "banner"): place([200.0] * N),
                                       ("aftercallnew_banner", "banner"): place([0.0] * 110 + [70.0] * 40)}, FLAT, FLAT),
    ("it never made much", {("tiny", "native"): place([5.0] * 110 + [0.0] * 40), ("b_x", "banner"): place([200.0] * N)}, FLAT, FLAT)])
def test_a_place_did_not_stop_when(why, P, users, new):
    assert ck.place_found(P, users, new, END) == [], why


def test_a_network_that_lost_its_share_is_found():
    f, = ck.net_found({"Big": [100.0] * N, "Other": [40.0] * 100 + [2.0] * 50}, END)
    assert (f["x"], f["since"]) == ("Other", END - 49) and f["a"] < .03


# ── events ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
def world(**kw):
    n = 150
    S = {"new": [5000.0] * n, "ads": [1000.0] * n, "a1": [20000.0] * n, "rev": [.01] * n, "old": [15000.0] * n, "sess": [3.0] * n}
    S.update(kw)
    return {k: ser(v) for k, v in S.items()}


def found(k, since, b, a, **kw):
    return dict({"k": k, "since": since, "b": b, "a": a, "rel": a / b - 1}, **kw)


def test_two_kinds_of_source_are_one_problem_with_the_update_as_its_cause():
    d = END - 30
    e, = ck.events([found("old", d, 100, 60), found("ret7", d + 4, .2, .12, j=7)], world(), [(d - 90, "1.0"), (d - 2, "1.1")], end=END)
    assert (e["kind"], e["rel"], e["rd"], ck.ev_state(e)) == ("update", "1.1", ck.iso(d - 2), "watch")    # (one source: users)
    e, = ck.events([found("old", d, 100, 60), found("sess", d + 4, 3, 2)], world(), [(d - 2, "1.1")], end=END)
    assert ck.ev_state(e) == "bad" and [m["k"] for m in e["m"]] == ["old", "sess"]


def test_a_named_update_is_told_before_one_without_a_name():
    d = END - 30
    e, = ck.events([found("old", d, 100, 60)], world(), [(d - 3, "1.5"), (d - 3, "1.6"), (d + 1, "")], end=END)
    assert (e["rel"], e["rd"]) == ("1.6", ck.iso(d - 3))


def test_the_owners_own_ads_explain_a_fall():
    d = END - 30
    S = world(ads=[4000.0] * 119 + [200.0] * 31, new=[8000.0] * 119 + [4200.0] * 31)
    e, = ck.events([found("old", d, 100, 60), found("sess", d, 3, 2)], S, [(d, "1.1")], end=END)
    assert e["kind"] == "own" and ck.ev_state(e) == "known" and e["same"][1]["k"] == "ads"
    S = world(ads=[200.0] * 119 + [4000.0] * 31, new=[4200.0] * 119 + [8000.0] * 31)       # (more new users never make fewer old ones)
    e, = ck.events([found("old", d, 100, 60)], S, [], end=END)
    assert e["kind"] == "unknown"


def test_a_fall_every_app_had_is_the_markets():
    d = END - 30
    low = {"ecpm": ser([5.0] * 119 + [3.0] * 31)}
    e, = ck.events([found("ecpm", d, 5, 3)], world(), [], others=[low] * 4, end=END)
    assert e["kind"] == "market" and ck.ev_state(e) == "known"
    e, = ck.events([found("ecpm", d, 5, 3)], world(), [], others=[low] * 3, end=END)
    assert e["kind"] == "unknown"                                          # (under 4 apps say nothing)


def test_fewer_ads_count_only_when_a_user_earns_less_and_the_loss_is_counted():
    d = END - 29
    ads = [found("adsu", d, 9, 4), found("impact", d, 1, 1)]
    e, = ck.events(ads, world(), [], end=END)
    assert ck.ev_state(e) == "watch" and e["lost"] == 0
    e, = ck.events(ads, world(rev=[.01] * 120 + [.005] * 30), [], end=END)
    assert ck.ev_state(e) == "bad" and e["lost"] == pytest.approx(.005 * 20000)


def test_an_old_problem_is_only_watched():
    d = END - ck.KEEP - 5
    e, = ck.events([found("old", d, 100, 60), found("sess", d, 3, 2)], world(), [], end=END)
    assert e["late"] and ck.ev_state(e) == "watch"


# ── ads money ────────────────────────────────────────────────────────────────────────────────────────────────────────────
T = END - 1


def paid(cost, d7, g=1.25, days=500, stop=None, start=0):
    """Ads of `cost` US$ a day whose users bring d7 of it by day 7 and g × that by day 180 (on a log curve in between)."""
    p = ck.Paid(T - days, days + 1)
    for i in range(start, days + 1):
        if stop is not None and i >= days - stop:
            continue
        x, c, q = T - days + i, cost if not callable(cost) else cost(i), d7 if not callable(d7) else d7(i)
        p.add(x, "sp", c)
        for a in (7, 14, 21, 30, 60, 90, 180):
            if x + a + ck.FIN <= T:                                       # (only what is known on day T)
                p.add(x, a, c * q * (1 + (g - 1) * math.log(a / 7) / math.log(180 / 7)))
    return p.sums()


@pytest.mark.parametrize("d7,g,told", [(.40, 1.25, "stop"), (.64, 1.25, "half"), (.75, 1.25, "ok"), (1.2, 1.5, "raise")])
def test_one_countrys_answer(d7, g, told):
    p = paid(100.0, d7, g)
    a, r, h = ck.verdict(p, p, T)
    assert a == told and h == (90 if told == "raise" else 180)
    if told != "raise":
        assert r == pytest.approx(d7 * g, rel=.02)


def test_one_bad_week_is_no_line_and_little_cost_neither():
    p = ck.Paid(T - 500, 501)
    for i in range(501):
        x = T - 500 + i
        p.add(x, "sp", 100.0)
        r = .40 if x > T - 24 else .90                                    # (10 finished days of it)
        for a in ck.STEPS:
            p.add(x, a, 100.0 * r) if x + a + ck.FIN <= T else None
    p.sums()
    assert ck.verdict(p, p, T)[0] == "ok"
    q = paid(10.0, .40)
    assert ck.verdict(q, q, T)[0] == "ok"                                  # (US$ 280 in 28 days: under the floor)


def whole(ccs):
    """The app's sums of its countries' (all made by paid(): the same days)."""
    p = ck.Paid(T - 500, 501)
    p.s = {c: [sum(x) for x in zip(*(q.s[c] for q in ccs.values()))] for c in p.COLS}
    return p


def test_a_country_whose_ads_were_cut_already_gets_no_line():
    ccs = {"US": paid(100.0, .4), "FR": paid(100.0, .4, stop=3)}
    m = ck.money(ccs, whole(ccs), T, T)
    assert [r["c"] for r in m["rows"]] == ["US"] and m["st"] == "mixed"


def test_an_odd_old_month_does_not_set_todays_answer():
    """Installs of the months the 180-day step is read from hardly came back; the newer ones do, as day 30 → 90 shows."""
    p = ck.Paid(T - 500, 501)
    for i in range(501):
        x = T - 500 + i
        g = {7: 1, 14: 1.05, 30: 1.1, 60: 1.15, 90: 1.2, 180: 1.3} if T - x > 240 else {7: 1, 14: 1.2, 30: 1.5, 60: 1.9, 90: 2.2, 180: 2.4}
        p.add(x, "sp", 100.0)
        for a, v in g.items():
            if x + a + ck.FIN <= T:
                p.add(x, a, 40.0 * v)
    p.sums()
    assert ck.back(p, p, T, 180)[0] == pytest.approx(.4 * 2.2 * 2.4 / 2.2, rel=.03)
    only = ck.Paid(T - 500, 501)                                           # (every day-90 and day-180 number is an old install's)
    for i in range(501):
        x = T - 500 + i
        if T - x > 187 + 60:
            continue
        only.add(x, "sp", 100.0)
        for a, v in {7: 1, 14: 1.2, 30: 1.5, 60: 1.9, 90: 2.2, 180: 2.4}.items():
            if x + a + ck.FIN <= T:
                only.add(x, a, 40.0 * v)
    assert ck.growth(only.sums(), T, 180) == pytest.approx(2.4)


def test_ads_that_paused_are_read_from_the_installs_before_the_pause():
    p = paid(lambda i: 0.0 if 320 <= i < 430 else 100.0, .40)              # (no ads 180 … 70 days ago: no day-90 step of its own there)
    assert ck.growth(p, T, 180) == pytest.approx(1.25, rel=.01)


def test_small_countries_are_judged_together():
    ccs = dict({c: paid(12.0, .45) for c in ("PE", "PL", "RO", "CZ")}, IN=paid(100.0, .9))
    m = ck.money(ccs, whole(ccs), T, T)
    r, = m["rows"]
    assert (r["a"], r["c"], r["n"], sorted(r["top"])) == ("stop", "+", 4, ["CZ", "PE", "PL", "RO"]) and m["own"] == ["IN"]
    assert r["r"] == pytest.approx(.45 * 1.25, rel=.02) and r["s7"] == pytest.approx(7 * 48)
    known = lambda q: ck.worth(dict(q, f=0.0, rows=[dict(x, f=0.0) for x in q["rows"]]), .6)
    st, line, _ = ck.parts([], known(m))
    assert st == "stop" and line[0]["cc"] == ["+"] and (line[0]["but"], line[0]["new"]) == (["IN"], [])
    dark = ck.worth(m, .6)                                                 # (what the organic users bring is not known: no advice to cut)
    assert dark["rows"] == [] and dark["st"] == "nodata" and ck.parts([], dark)[:2] == ("ok", [])
    ccs = {c: paid(12.0, .45) for c in ("PE", "PL", "RO", "CZ")}           # (no country with an answer of its own: every ad)
    m = ck.money(ccs, whole(ccs), T, T)
    p = ck.parts([], known(m))[1][0]
    assert [x["c"] for x in m["rows"]] == ["*"] and p["cc"] is None and p["but"] == p["new"] == []


def test_a_young_apps_stop_is_told_from_its_own_growth_only_when_very_low():
    for d7, st in ((.40, "stop"), (.55, "ok")):
        p = paid(100.0, d7, start=500 - 100)                               # (ads began 101 days ago)
        m = ck.money({"US": p}, p, T, T)
        assert m["h"] == 0 and m["st"] == st, d7
        assert [r["c"] for r in m["rows"]] == (["*"] if st == "stop" else [])


def test_a_new_app_is_a_trial_its_owner_can_extend_or_end():
    p = paid(100.0, .4, days=500, start=500 - 49)                          # (ads began 50 days ago)
    m = ck.money({"US": p}, p, T, T)
    assert m["st"] == "stop" or m["st"] == "wait"                          # (45 days are over)
    m = ck.money({"US": p}, p, T, T, ext=15)
    assert (m["st"], m["trial"]["day"], m["trial"]["of"]) == ("trial", 50, 60) and m["rows"] == []
    assert ck.money({"US": p}, p, T, T, ext=15, ended=True)["trial"] is None


def test_an_old_app_that_starts_ads_again_is_no_trial_and_is_read_from_its_new_ads():
    p = paid(lambda i: 100.0 if i < 200 or i >= 430 else 0.0, .4)
    assert ck.first_ads(p, T) == T - 500 and ck.ads_run(p, T) == T - 70
    m = ck.money({"US": p}, p, T, T)
    assert m["trial"] is None and m["h"] == 0 and m["st"] == "stop"


def test_no_ads_is_no_answer():
    p = paid(100.0, .4, stop=20)
    assert ck.money({"US": p}, p, T, T)["st"] == "noads"


def test_stop_only_where_the_organic_users_that_go_do_not_pay_for_the_ads():
    p = paid(100.0, .40)                                                   # (US$ 2,800 in 28 days, 40 % back by day 7, 50 % by 180)
    r = ck.verdict(p, p, T)[1]
    old = (90 * 100 * .40 + 900.0, 90 * 100 * .50 + 1800.0)                # (organic users of the older days: 900 → 1,800, × 2)
    f = ck.free(p, r, T, 2800 * .40 + 700.0, *old)
    assert f == pytest.approx(700 * 2 / 2800, rel=.01)
    row = {"a": "stop", "c": "US", "r": r, "h": 180, "s7": 700.0, "f": f}
    mon = {"st": "mixed", "rows": [row], "r180": r, "f": f}
    w = ck.worth(mon, .6)
    assert w["rows"][0]["o"] == w["o"] == pytest.approx(.8, rel=.02)       # (50 % + .6 × 50 %)
    x = ck.worth(dict(mon, rows=[dict(row, f=.9)]), .6)                    # (50 % + .6 × 90 %: the ads pay for themselves)
    assert x["rows"] == [] and x["st"] == "ok"
    up = {"st": "mixed", "rows": [{"a": "raise", "c": "US", "r": 1.5, "h": 90, "s7": 1}], "r180": None}
    assert len(ck.worth(up, .6)["rows"]) == 1 and ck.worth(up, .6)["o"] is None


def test_the_rule_is_scored_on_the_apps_own_past():
    low, high = paid(100.0, .40, days=900), paid(100.0, 1.2, 1.5, days=900)
    x = ck.replay({"US": low}, low, T)
    assert x["stop"][0] == x["stop"][1] > 0 and max(x["err"]) < .02        # (its 180-day share against the real one)
    x = ck.replay({"US": high}, high, T)
    assert x["raise"][0] == x["raise"][1] > 0 and x["stop"] == [0, 0]


# ── where more ads should pay ────────────────────────────────────────────────────────────────────────────────────────────
def few(cost, d7=1.2, g=1.5, **k):
    """A country whose ads ran at `cost` a day and at US$ 1 a day in the last 100 days."""
    return paid(lambda i: cost if i < 400 else 1.0, d7, g, **k)


def test_more_ads_where_the_app_and_the_country_paid_back_but_few_run_now():
    ccs = {"IN": paid(100.0, 1.2, 1.5), "KE": few(10.0), "MA": few(20.0), "ZM": few(10.0, .9, 1.3), "LK": few(.4),
           "BR": paid(lambda i: 10.0 if i < 400 else 1.0 if i < 494 else 60.0, 1.2, 1.5), "US": paid(lambda i: 90.0 if i < 40 else 0.0, 1.2, 1.5)}
    w = ck.chance(ccs, whole(ccs), T, T)
    # IN has its own answer, ZM's ads brought 111 %, LK had under US$ 200, BR has just grown, US ran over a year ago; the
    # most money brought first
    assert [x["c"] for x in w["cc"]] == ["MA", "KE"] and w["by"] == "ads" and w["h"] == 90
    assert w["cc"][1]["w"] == pytest.approx(28) and w["cc"][1]["r"] == pytest.approx(1.2 * (1 + .5 * math.log(90 / 7) / math.log(180 / 7)), rel=.001)
    many = {"IN": ccs["IN"], **{"A" + c: few(10.0) for c in "ABCDEFGHIJKLMNO"}}
    w = ck.left(ck.chance(many, whole(many), T, T), {"AA"})
    assert len(w["cc"]) == ck.PLACES < w["n"] == 14 and "AA" not in [x["c"] for x in w["cc"]]


def test_one_country_gets_one_answer_in_the_past_too():
    ccs = {"IN": paid(100.0, 1.2, 1.5), "KE": few(10.0), "MA": few(20.0)}
    w = ck.chance(ccs, whole(ccs), T, T)
    assert [x["c"] for x in ck.left(w, {"MA", "PE"})["cc"]] == ["KE"] and ck.left(w, {"MA"})["n"] == 1 and ck.left(w, ())["n"] == 2
    long = lambda usd, d7=1.2, g=1.5, **k: paid(usd, d7, g, days=900, **k)
    poor = {c: long(13.0, .3, 1.2) for c in ("AA", "BB", "CC", "DD")}
    for small, kind, start in (({"KE": long(9.0), **poor}, "stop", 0),     # KE does well among the poor ones: told to stop with them all year
                               ({"KE": long(17.0), "MA": long(17.0)}, "raise", 0),
                               ({"KE": long(9.0)}, "ok", 1)):              # alone, too small for a line: offered, and it paid back
        ccs = {"IN": long(400.0), **small}
        app = ck.Group(T - 900, 901).of(ccs, set(ccs))
        a, rest, v = ck.split(ccs, app, T, T)[-1]
        assert a == "+" and v[0] == kind and rest.who == set(small) and "KE" in [x["c"] for x in ck.chance(ccs, app, T, T)["cc"]]
        assert ck.replay(ccs, app, T)["start"] == [start, start], small.keys()
    # small ones that together bring back 96 %: KE among them is not offered (they may be told to stop soon); 119 %: it is
    for d7, n in ((.68, 0), (.9, 1)):
        ccs = {"IN": long(400.0), "KE": long(9.0), **{c: long(13.0, d7, 1.2) for c in poor}}
        app = ck.Group(T - 900, 901).of(ccs, set(ccs))
        m = ck.money(ccs, app, T, T)
        assert ck.replay(ccs, app, T)["start"] == [n, n] and m["weak"] == ([] if n else m["rest"]) and "KE" in m["rest"] and len(m["rows"]) == 1
    # KE was told to stop with the others, then to raise on its own: the 13 weeks count from the stop all the same
    ccs = {"IN": long(400.0), "KE": long(lambda i: 9.0 if i < 600 else 40.0 if i < 640 else 5.0 if i < 680 else 0.0),
           **{c: long(13.0, .3, 1.2, stop=300) for c in poor}}
    assert ck.replay(ccs, ck.Group(T - 900, 901).of(ccs, set(ccs)), T)["start"] == [0, 0]
    # BR's own Raise line ends when its ads are cut to a few: it is offered from then on, till they are many again
    ccs = {"IN": long(400.0), "BR": long(lambda i: 10.0 if 650 <= i < 700 else 40.0)}
    app = ck.Group(T - 900, 901).of(ccs, set(ccs))
    assert ck.replay(ccs, app, T)["start"] == [1, 1]
    # once the poor ones are stopped KE waits 13 weeks: the ones after that are too new to be judged, or it paid back
    for stop, n in ((210, 0), (300, 1)):
        ccs = {"IN": long(400.0), "KE": long(9.0), **{c: long(13.0, .3, 1.2, stop=stop) for c in poor}}
        app = ck.Group(T - 900, 901).of(ccs, set(ccs))
        assert ck.replay(ccs, app, T)["start"] == [n, n], stop


@pytest.mark.parametrize("cut", [0, 2, 9, 16, 30, 60, 85, 200])
def test_what_does_badly_now_is_not_offered_for_its_old_record(cut):
    # its users are worth less since 110 days: past() cannot see it yet, its own newest answer (US$ 500) or its newest US$ 100 can
    for usd in (40.0, 15.0, 3.0):
        for now, told in ((.3, []), (.6, []), (.8, ["BR"] if usd < 40 else []), (1.2, ["BR"])):
            ccs = {"IN": paid(400.0, 1.2, 1.5), "BR": paid(usd, lambda i: 1.2 if i < 390 else now, 1.5, stop=cut)}
            told = ["BR"] if cut == 200 or cut == 85 and usd == 3 else [] if cut < 2 and usd == 40 else told     # (nothing newer; US$ 33 say nothing; many run)
            assert [x["c"] for x in ck.chance(ccs, whole(ccs), T, T)["cc"]] == told, (usd, now)


def test_which_numbers_of_a_country_count():
    for name, us, told in (
            ("its newest US$ 100, not all since past()", paid(15.0, lambda i: 1.2 if i < 455 else .3, 1.5), False),
            ("an own answer over 13 weeks old is in past() by now", paid(40.0, lambda i: 1.2 if i < 330 else .3, 1.5, stop=150), True),
            ("a first dollar or two after a gap are few", paid(lambda i: 10.0 if i < 450 else 2.0 if i > 493 else 0.0, 1.2, 1.5), True),
            ("400 a day", paid(400.0, 1.2, 1.5), False),
            ("400 a day cut to 70 ten days ago", paid(lambda i: 400.0 if i <= 490 else 70.0, 1.2, 1.5), False),
            ("400 a day cut to 10", paid(lambda i: 400.0 if i <= 490 else 10.0, 1.2, 1.5), True),
            ("400 a day, stopped", paid(400.0, 1.2, 1.5, stop=10), True),
            ("25 a day, two slow days", paid(lambda i: 25.0 if i < 499 else 15.0, 1.2, 1.5), False)):
        ccs = {"IN": paid(400.0, 1.2, 1.5), "US": us}
        assert ([x["c"] for x in ck.chance(ccs, whole(ccs), T, T)["cc"]] == ["US"]) is told, name


def test_few_ads_means_under_500_in_the_last_four_weeks():
    for usd, told in ((15.0, ["KE"]), (80.0, [])):                         # (grown two weeks ago: too little to be new, too much to be few)
        ccs = {"IN": paid(100.0, 1.2, 1.5), "KE": paid(lambda i: usd if i > 486 else 17.0, 1.2, 1.5)}
        assert "KE" not in ck.running(ccs, T, T)[1] and [x["c"] for x in ck.chance(ccs, whole(ccs), T, T)["cc"]] == told


def test_a_good_country_of_an_app_that_only_gets_its_cost_back_is_no_opportunity():
    ccs = {"IN": paid(300.0, .8, 1.25), "KE": few(10.0)}
    w = ck.chance(ccs, whole(ccs), T, T)
    assert w["cc"] == [] and w["r"] == pytest.approx(1.0, abs=.05)     # (why not: its own answer)


def test_ads_that_stopped_are_an_opportunity_for_three_months():
    for days, told in ((40, True), (100, True), (150, False)):
        ccs = {"IN": paid(100.0, 1.2, 1.5, stop=days)}
        w = ck.chance(ccs, whole(ccs), T, T)
        assert (bool(w) and [x["c"] for x in w["cc"]] == ["IN"]) is told, days


def test_an_app_without_ads_is_read_by_its_free_users():
    them = [{"IN": [10000, 1000.0, 1000, 10000], "BR": [1000, 500.0, 100, 1000], "US": [100, 900.0, 90, 100],
             "CA": [9000, 900.0, 900, 9000]}]
    me = {"IN": [2000, 180.0, 240, 2000], "BR": [1000, 450.0, 110, 1000], "US": [5000, 1.0, 1, 5000], "PE": [9000, 9.0, 9, 9000],
          "CA": [150, 90.0, 90, 150]}
    w = ck.as_good(me, them)                                               # (US: too few of theirs, PE: none, CA: too few of mine; the rest at my own weights)
    assert (w["m"], w["q"], w["u"]) == (pytest.approx(630 / 700), pytest.approx(350 / 300), 3000)
    assert w["by"] == "free" and [(x["c"], x["u"]) for x in w["cc"]] == [("IN", 2000), ("BR", 1000)] and w["n"] == 2
    assert w["cc"][0]["m"] == pytest.approx(.9) and w["cc"][0]["q"] == pytest.approx(1.2)
    assert ck.as_good(dict(me, BR=[1000, 200.0, 110, 1000]), them)["cc"] == []         # (60 % of their money in all)
    assert [x["c"] for x in ck.as_good(dict(me, BR=[1000, 450.0, 90, 1000]), them)["cc"]] == ["IN"]    # (BR comes back less)
    assert ck.as_good({"IN": [900, 90.0, 90, 900]}, them) is None          # (under 1,000 of them)


def test_the_opportunity_is_scored_on_the_apps_own_past_too():
    ccs = {"IN": paid(100.0, 1.2, 1.5, days=900), "KE": paid(lambda i: 10.0, 1.2, 1.5, days=900)}
    app = ck.Group(T - 900, 901).of(ccs, {"IN", "KE"})
    assert ck.replay(ccs, app, T)["start"] == [1, 1]
    bad = {"IN": ccs["IN"], "KE": paid(lambda i: 10.0, lambda i: 1.2 if i < 520 else .3, 1.5, days=900)}     # (its newer users do not pay)
    assert ck.replay(bad, ck.Group(T - 900, 901).of(bad, {"IN", "KE"}), T)["start"] == [0, 1]


def test_what_stopping_and_raising_did_to_organic_users():
    rows = [(d, 100.0, 50) for d in range(END - 199, END - 99)] + [(d, 0.0, 20) for d in range(END - 99, END + 1)]
    assert ck.acts(rows, END) == [("stop", pytest.approx(-.6))]
    rows = [(d, 100.0, 50) for d in range(END - 199, END - 99)] + [(d, 200.0, 65) for d in range(END - 99, END + 1)]
    assert ck.acts(rows, END) == [("raise", pytest.approx(.3, abs=.03))]
    assert ck.acts([], END) == []


# ── the same kind of app ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_other_apps_are_read_in_this_apps_countries():
    me = {"d1": {"US": (300, 1000), "IN": (900, 9000)}}
    other = {"d1": {"US": (400, 1000), "IN": (45000, 450000)}}             # (30 % vs 40 % in US, 10 % vs 10 % in IN)
    r, = ck.peers(me, [other])
    assert r["me"] == pytest.approx(.12) and r["them"] == pytest.approx(.13) and r["cov"] == 1
    assert ck.peers(me, [{"d1": {"FR": (1, 5000)}}]) == []


@pytest.mark.parametrize("H", (7, 30))
def test_the_cost_and_the_income_of_the_same_four_weeks(H):
    """Installs, cost and income, by day 7 and by day 30: all of the same 28 install days, no day more or less."""
    e, p, rows = T - ck.FIN - H, ck.Paid(T - 100, 101), []
    for x in range(T - 100, T + 1):
        inside = e - 27 <= x <= e
        for col, v in (("sp", 10.0), (7, 4.0), (30, 6.0)):
            p.add(x, col, v if inside else 1000.0)
        rows.append([ck.iso(x), 900, 50 if inside else 7000, 10.0])
    p.sums()
    assert ck.cost_back(p, rows, e, H) == {"n": 1400, "sp": pytest.approx(280), "r7": pytest.approx(112), **({"r30": pytest.approx(168)} if H == 30 else {})}
    assert ck.cost_back(p, [r[:3] + [None] if r[0] == ck.iso(e) else r for r in rows], e, H)["n"] == 1350     # (a day of unknown cost)
    some = lambda k: [[r[0], 900, k if r[0] == ck.iso(e) else 36, 10.0] for r in rows]       # 27 × 36 and k on the last day
    assert ck.cost_back(p, some(27), e, H) is None and ck.cost_back(p, some(28), e, H)["n"] == 1000           # 999 installs: too few
    assert ck.cost_back(ck.Paid(T - 100, 101).sums(), rows, e, H) is None                    # no cost known


# ── the line and the checks ──────────────────────────────────────────────────────────────────────────────────────────────
def ev(st="bad", hide=False, lost=10.0, kind="update"):
    return {"st": st, "hide": hide, "id": "e:old:x", "since": END, "kind": kind, "rel": "1.1", "lost": lost,
            "m": [{"k": "old", "b": 100, "a": 60}, {"k": "ret7", "b": .2, "a": .1}]}


MON = {"st": "mixed", "trial": None, "own": ["DE", "IN"], "rows": [{"a": "stop", "c": "DE", "r": .5, "h": 180, "s7": 100.0},
                                              {"a": "raise", "c": "IN", "r": 1.5, "h": 90, "s7": 50.0}]}


def test_the_line_is_problems_first_then_money():
    st, out, usd = ck.parts([ev()], MON)
    assert st == "fix" and [p["a"] for p in out] == ["fix", "stop", "raise"] and usd == pytest.approx(7 * 10 + 50)
    assert out[0]["k"] == "old" and out[0]["more"] == 1 and out[1]["cc"] == ["DE"]
    assert ck.parts([ev(st="watch"), ev(hide=True)], MON)[0] == "stop"
    assert ck.parts([ev()], MON, off=("problem", "stop"))[0] == "raise"    # (a kind that was wrong too often)
    assert ck.parts([], {"st": "wait", "trial": None, "rows": []})[0] == "wait"


def test_stop_all_countries_except_names_those_where_more_ads_are_told():
    opp = {"by": "ads", "r": 1.6, "h": 90, "n": 2, "cc": [{"c": "KE", "r": 1.9, "w": 20.0}, {"c": "IN", "r": 1.4, "w": 9.0}]}
    m = lambda a, c: dict(MON, opp=opp, new=[], rows=[{"a": a, "c": c, "r": .5, "h": 180, "s7": 100.0}])
    for a, c, but in (("stop", "+", ["DE", "IN", "KE"]), ("half", "+", ["DE", "IN", "KE"]), ("raise", "+", ["DE", "IN"]), ("raise", "*", ["DE", "IN"])):
        assert ck.parts([], m(a, c))[1][0]["but"] == but, (a, c)
    assert "but" not in ck.parts([], m("stop", "DE"))[1][0]
    assert ck.parts([], m("stop", "+"), ("start",))[1][0]["but"] == ["DE", "IN"]


def test_an_opportunity_comes_after_raise_and_never_beside_a_problem():
    opp = {"by": "ads", "r": 1.6, "h": 90, "n": 1, "cc": [{"c": "KE", "r": 1.9, "w": 20.0}]}
    m = dict(MON, opp=opp)
    st, out, _ = ck.parts([], m)
    assert [p["a"] for p in out] == ["stop", "raise", "start"] and out[-1] == {"a": "start", "by": "ads", "cc": ["KE"]}
    assert ck.parts([], dict(m, rows=[]))[0] == "start" and ck.ORDER.index("raise") + 1 == ck.ORDER.index("start")
    for evs, w, off in (([ev()], opp, ()), ([], dict(opp, hide=True), ()), ([], opp, ("start",)), ([], dict(opp, cc=[]), ()), ([], None, ())):
        assert "start" not in [p["a"] for p in ck.parts(evs, dict(MON, opp=w), off)[1]]
    assert "start" in [p["a"] for p in ck.parts([ev(hide=True)], m)[1]]    # (an answered problem is none)
    assert "start" not in [p["a"] for p in ck.parts([ev()], m, ("problem",))[1]]       # (open, though its kind is off the line)


def test_a_dearer_install_stands_on_its_own_and_names_no_update():
    """What an install costs is about the ads: no update is its cause, and it makes no other finding surer."""
    day = T - 40
    f = [dict(k="cpi", since=day, b=5.3, a=16.4, rel=2.1), dict(k="new", since=day + 1, b=900.0, a=500.0, rel=-.44)]
    evs = ck.events(f, {}, [(day, "2.0")], end=T)
    assert [(e["kind"], e["rel"], [m["k"] for m in e["m"]], ck.ev_state(e)) for e in evs] == [
        ("update", "2.0", ["new"], "watch"), ("gads", None, ["cpi"], "watch")]


def test_an_ad_setting_is_named_only_when_it_is_not_the_stopped_place_itself():
    day = T - 20
    f = [dict(k="place", since=day, x="cad", b=80.0, a=9.0, rel=-.9, lost=70.0, exact=True)]
    e, = ck.events(f, {}, [], acfg=[(day, "cad", -.9), (day + 1, "app_open", -.23), (day + 9, "native", .4)], end=T)
    assert [(s["x"], s["m"]) for s in e["same"]] == [("app_open", -.23)]


def test_ads_that_lose_money_without_a_line_are_watched_not_ok():
    m = lambda o: {"st": "ok", "trial": None, "rows": [], "o": o}
    money = lambda o: {x["id"]: x["st"] for x in ck.checks({"money": True}, [], m(o), [])}["money"]
    assert [money(o) for o in (.79, 1.2, None)] == ["watch", "ok", "ok"]


def test_what_has_no_data_is_never_ok():
    c = {x["id"]: x["st"] for x in ck.checks({"old": True, "ret": True}, [ev()], MON, [{"rel": -.3}])}
    assert tuple(c) == ck.CHECKS and c["old"] == c["ret"] == c["update"] == c["money"] == "bad" and c["peer"] == "watch"
    assert {k for k, v in c.items() if v == "nodata"} == set(ck.CHECKS) - {"old", "ret", "update", "money", "peer"}


def test_a_raise_too_needs_the_same_answer_four_weeks_in_a_row():
    p = paid(lambda i: 100.0, 1.2, 1.5)
    q = ck.Paid(T - 500, 501)                                             # (only the newest 10 finished days pay: one good week)
    for i in range(501):
        x = T - 500 + i
        q.add(x, "sp", 100.0)
        for a in ck.STEPS:
            q.add(x, a, 100.0 * (4.0 if x > T - 24 else .9)) if x + a + ck.FIN <= T else None
    q.sums()
    assert ck.verdict(p, p, T)[0] == "raise" and ck.back(q, q, T, 90)[0] > ck.UP and ck.verdict(q, q, T)[0] == "ok"


def test_a_forecast_stops_every_ad_only_after_sixty_days_of_ads():
    for days, st in ((58, "wait"), (66, "wait"), (67, "stop")):            # (and a second week of it)
        p = paid(100.0, .30, start=500 - days)                            # (the trial was ended by the owner)
        m = ck.money({"US": p}, p, T, T, ended=True)
        assert (m["st"], m["h"]) == (st, 0) and m["r180"] < ck.SURE, days


@pytest.mark.parametrize("start,turn,then,st", [
    (425, 470, (.52, .35), "wait"),                                        # (low this week only: one week alone jumps)
    (425, 463, (.52, .35), "stop"),
    (380, 440, (.40, .56), "stop"),                                        # (it was low for weeks; now 60-75 %: the line stays)
    (380, 440, (.40, .64), "ok"),                                          # (now over 75 %: it goes)
])
def test_the_forecast_line_is_steady(start, turn, then, st):
    p = paid(100.0, lambda i: then[i >= turn], start=start)
    m = ck.money({"US": p}, p, T, T, ended=True)
    assert (m["st"], m["h"]) == (st, 0) and (m["r180"] < ck.SURE) == (start == 425), m["r180"]


def test_the_forecast_line_holds_until_the_real_number_is_four_weeks_old():
    """Ads that always bring half: "stop" from the forecast on, also in the weeks when the first 180-day number is there."""
    for days in range(182, 238, 4):
        p = paid(100.0, .40, start=500 - days)
        r, = ck.money({"US": p}, p, T, T)["rows"]
        assert (r["a"], r["c"], r["h"]) in (("stop", "*", 0), ("stop", "US", 180)) and r["r"] == pytest.approx(.5, abs=.03), days
    assert (r["c"], r["h"]) == ("US", 180)
    q = ck.Paid(T - 200, 201)                                              # (users who pay late: the first real number is good, it wins)
    for x in range(T - 200, T + 1):
        q.add(x, "sp", 100.0)
        for a, v in {7: .40, 14: .41, 21: .42, 30: .42, 60: .44, 90: .5, 180: .85}.items():
            q.add(x, a, 100.0 * v) if x + a + ck.FIN <= T else None
    q.sums()
    assert ck.low({"US": q}, q, T, T) and ck.back(q, q, T, 180)[0] > ck.STOP and ck.money({"US": q}, q, T, T)["rows"] == []


def test_a_forecast_never_stops_a_country_that_pays():
    ccs = {"US": paid(60.0, 1.2, start=400), "IN": paid(120.0, .2, start=400), "BR": paid(120.0, .2, start=400)}
    m = ck.money(ccs, whole(ccs), T, T)
    assert m["rows"] == [] and m["h"] == 0 and m["r180"] < ck.SURE and m["st"] == "ok"
    ccs["US"] = paid(10.0, 1.2, start=400)                                 # (US$ 280 in its 28 days: too little to say so)
    assert [x["c"] for x in ck.money(ccs, whole(ccs), T, T)["rows"]] == ["*"]
    ccs["US"] = paid(22.0, 1.2, start=459)                                 # (US$ 616 in them, begun 41 days ago: it may speak early)
    assert ck.money(ccs, whole(ccs), T, T)["rows"] == []


def test_a_small_first_test_does_not_speak_for_ads_that_cost_far_more_now():
    old, new = paid(17.0, .4, 3.0, start=400, stop=90), paid(100.0, .4, 1.1, start=462)      # (US$ 170, a pause, then the real ads)
    p = whole({"old": old, "new": new})
    assert .4 * 1.1 < ck.ahead(p, T - 100, T) < .6 and ck.ahead(p, T - 100, T, least=100) > .8
    few = paid(24.0, .4, start=460)                                        # (US$ 504 so far, 336 of it old enough for day 14)
    assert few.win("sp", T - 40, T - 14) > ck.MIN28 and ck.ahead(few, T - 40, T) is None
    p = whole({"old": paid(17.0, .5, 1.0, start=400, stop=90), "new": paid(100.0, .5, 2.0, start=462)})
    m = ck.money({"US": p}, p, T, T)                                       # (the test's users never paid again: alone it says 50 %, stop)
    assert m["rows"] == [] and m["h"] == 0 and m["r180"] > 1


def test_a_trial_runs_its_last_day_too():
    st = lambda n: ck.money({"US": paid(100.0, .4, start=501 - n)}, paid(100.0, .4, start=501 - n), T, T)["trial"]
    assert st(ck.TRIAL)["day"] == ck.TRIAL and st(ck.TRIAL + 1) is None


def test_a_line_that_proved_wrong_is_counted_wrong():
    """A year ago the money came back badly and the line said stop; the installs right after it paid their cost."""
    p = ck.Paid(T - 900, 901)
    for i in range(901):
        x = T - 900 + i
        d7 = 1.1 if T - 366 < x < T - 330 else .40
        p.add(x, "sp", 100.0)
        for a in ck.STEPS:
            p.add(x, a, 100.0 * d7 * (1 + .25 * math.log(a / 7) / math.log(180 / 7))) if x + a + ck.FIN <= T else None
    x = ck.replay({"US": p.sums()}, p, T)
    assert 0 < x["stop"][0] < x["stop"][1]


# ── the ads that run now ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("left", [0.0, .2])
def test_a_country_whose_ads_stopped_says_nothing_about_the_ones_that_run(left):
    """ZA (25 % back) stopped 30 days ago, or left a trickle: its old cost made "small countries" look bad."""
    ccs = {"US": paid(100.0, 1.0), "PE": paid(12.0, .95), "PL": paid(12.0, .95), "ZA": paid(lambda i: 40.0 if i <= 470 else left, .2)}
    m = ck.money(ccs, whole(ccs), T, T)
    assert m["rows"] == [] and (m["on"], m["own"], m["rest"]) == (["PE", "PL", "US"], ["US"], ["PE", "PL"])
    assert m["r180"] == pytest.approx((100 * 1.25 + 24 * .95 * 1.25) / 124, rel=.01)        # (all ads: the same, only what runs)
    ccs["PE"] = ccs["PL"] = paid(12.0, .45)                                # (the small ones that run are bad: told)
    assert [(r["a"], r["c"]) for r in ck.money(ccs, whole(ccs), T, T)["rows"]] == [("stop", "+")]


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("before", [0.0, 6.0])
def test_a_country_just_begun_or_grown_is_not_judged_with_the_small_ones(own, before):
    """Five small ones at 50 % say nothing about BR: 10 days old, or 20 × bigger than on the days that are judged."""
    ccs = dict({c: paid(8.0, .4) for c in ("PE", "PL", "RO", "CZ", "HU")}, BR=paid(lambda i: 200.0 if i > 490 else before, 1.2),
               **({"US": paid(100.0, 1.0)} if own else {}))
    m = ck.money(ccs, whole(ccs), T, T)
    r, = m["rows"]
    assert (r["a"], r["c"], m["new"]) == ("stop", "+" if own else "*", ["BR"]) and r["s7"] == pytest.approx(7 * 40)
    assert "BR" not in m["on"] + m["rest"] and m["r180"] < (1.1 if own else .55)
    line = ck.parts([], ck.worth(dict(m, rows=[dict(r, f=0.0)]), .6))[1][0]
    assert (line["but"], line["new"]) == (["US"] if own else [], ["BR"])
    ccs["BR"] = paid(200.0, 1.2)                                           # (old enough: judged by itself, and good)
    assert ck.money(ccs, whole(ccs), T, T)["new"] == []


def test_the_forecast_for_every_ad_leaves_a_new_country_out():
    ccs = {"IN": paid(100.0, .2, start=500 - 110), "BR": paid(200.0, 1.2, start=490)}
    m = ck.money(ccs, whole(ccs), T, T, ended=True)
    r, = m["rows"]
    assert (r["a"], r["c"], r["h"], m["new"]) == ("stop", "*", 0, ["BR"]) and r["s7"] == pytest.approx(700)


def test_a_country_judged_by_itself_is_never_too_new():
    """US$ 600 in its 28 judged days and seven times that a day now: its own answer holds, it is not named twice."""
    p = paid(lambda i: 150.0 if i > 490 else 21.5, .4)
    m = ck.money({"BR": p}, p, T, T)
    assert [x["c"] for x in m["rows"]] == ["BR"] and m["new"] == [] and m["own"] == ["BR"]


def test_a_growing_trial_still_shows_its_money():
    p = paid(lambda i: 10.0 if i < 490 else 200.0, .4, start=470)
    m = ck.money({"BR": p}, p, T, T)
    assert m["trial"]["r7"] == pytest.approx(.4) and m["on"] == ["BR"] and m["new"] == []
    assert .4 < m["trial"]["r180"] < .6 and ck.ahead(p, T - 30, T) is None  # (shown from US$ 100 on; a stop needs more behind it)


def test_ads_cut_to_a_trickle_are_not_too_new():
    ccs = {c: paid(lambda i: 100.0 if i < 490 else 12.0, .5) for c in ("US", "IN")}
    m = ck.money(ccs, whole(ccs), T, T)
    assert m["st"] == "cut" and m["rows"] == [] and ck.parts([], ck.worth(m, .6))[0] == "wait"


def test_cost_without_a_country_is_no_small_country():
    ccs = {"US": paid(100.0, 1.0), "PE": paid(12.0, .75)}                  # (PE: 94 %)
    app = whole(dict(ccs, XX=paid(4.0, 0.0)))
    assert ck.money(ccs, app, T, T)["rows"] == []


def test_a_young_apps_forecast_is_about_the_ads_that_run():
    ccs = {"US": paid(100.0, .3, start=500 - 100, stop=30), "IN": paid(100.0, .6, start=500 - 100)}
    m = ck.money(ccs, whole(ccs), T, T)
    assert m["h"] == 0 and m["rows"] == [] and m["r180"] == pytest.approx(.6 * 1.25, rel=.05)


def test_a_young_app_whose_newer_users_are_better_is_not_stopped_for_its_first_months():
    """Day-7 money: 20 % of the cost for two months, 60 % for the last six weeks. The average of all says stop."""
    at = 500 - 110
    ccs = {"IN": paid(100.0, lambda i: .2 if i < 500 - 60 else .6, start=at)}
    m = ck.money(ccs, whole(ccs), T, T, ended=True)
    assert m["h"] == 0 and m["rows"] == [] and m["r180"] > .7
    ccs = {"IN": paid(100.0, lambda i: .6 if i < 500 - 35 else .2, start=at)}      # (worse for some weeks only: not told yet)
    assert ck.money(ccs, whole(ccs), T, T, ended=True)["rows"] == []
    ccs = {"IN": paid(100.0, .2, start=at)}
    assert [(r["a"], r["c"]) for r in ck.money(ccs, whole(ccs), T, T, ended=True)["rows"]] == [("stop", "*")]


def test_only_a_new_country_running_is_too_new_whatever_the_stopped_one_said():
    ccs = {"US": paid(100.0, 1.0, stop=20), "PE": paid(30.0, 1.0, start=490)}
    m = ck.money(ccs, whole(ccs), T, T)
    assert m["st"] == "wait" and m["rows"] == [] and m["r180"] is None


def test_a_group_is_the_sum_of_its_countries_whoever_joined_and_left():
    ccs = {c: paid(10.0 * (i + 1), .3 + .1 * i, days=200) for i, c in enumerate("ABCDE")}
    g = ck.Group(ccs["A"].a, ccs["A"].n)
    for who in ("ABC", "BCD", "", "ABCDE", "E", "E", "AD"):
        g.of(ccs, set(who))
        for col in ("sp", 7, 30):
            assert g.win(col, T - 90, T - 40) == pytest.approx(sum(ccs[c].win(col, T - 90, T - 40) for c in who), abs=1e-6)


@pytest.mark.parametrize("b,a,k", [(300.0, 240.0, "time"), (3.0, 2.4, "sess")])
def test_the_joint_alert_is_read_as_the_number_it_carries(b, a, k):
    """"Opens and time fell" is one alert there with one of the two numbers: seconds must never be read as opens."""
    S = {"sess": ser([3.0] * 100 + [2.4] * 50), "time": ser([300.0] * 100 + [240.0] * 50)}
    x = {"metric": "usage", "family": "act_drift", "dir": "down", "started": ck.iso(END - 49), "before": b, "now": a}
    f, = ck.act_found({"open": [x], "closed": []}, S, END)
    assert (f["k"], round(f["b"], 1), round(f["a"], 1)) == (k, b, a)
