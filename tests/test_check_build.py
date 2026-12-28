"""🔎 Check now — the build step (admob_iq/check_build.py): made-up apps through the whole step.

What must hold: every app with data gets its file and its one line; an app without GA4 says "no data", never OK; one app's
broken file costs that app only; nothing is left behind when the step is off, a partner's or failing; the owner's answers
take a line away and are judged; the public log line has counts only; nothing goes into the dashboard (a partner's page
would get it)."""
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq import build_static, check_build as cb, roi_build
from admob_iq.engine import check as ck
from admob_iq.fetch.ga4_uninstall import file_key

NOW = datetime(2026, 6, 30, 8, 0, tzinfo=timezone.utc)
TODAY = date(2026, 6, 30).toordinal()
ADM, FIN = TODAY - 1, TODAY - 9                                            # AdMob's last full day; GA4's last final day
ID = {n: "ca-app-pub-000000000000000%d~%d" % (i, 1000 + i) for i, n in enumerate(("Demo Gallery", "Other Gallery", "Quiet Notes"))}
KEY = {n: file_key(i) for n, i in ID.items()}
HAVE = dict.fromkeys(ck.CHECKS, True)
iso = ck.iso


def gz(folder, name, body):
    with gzip.open(os.path.join(folder, name), "wt", encoding="utf-8") as f:
        json.dump(body, f)


def active(falls):
    """An Active users file: 200 days, opens per returning user 3 → 2 and returning users 9,000 → 6,000 thirty days ago (falls)."""
    n = 200
    cut = n - 30 if falls else n
    a1 = [10000] * n
    d = {"start": iso(FIN - n + 1), "a1": a1, "new": [2000] * n, "ret": [9000] * cut + [6000] * (n - cut),
         "s": {"n": [3000] * n, "o": [0] * n, "r": [27000] * cut + [12000] * (n - cut)},
         "t": {"n": [10000] * n, "o": [0] * n, "r": [1080000] * cut + [720000] * (n - cut)},
         "u": {"n": [2000] * n, "o": [0] * n, "r": [9000] * cut + [6000] * (n - cut)},
         "rev": [100.0] * n, "imp": [50000] * n}
    al = [{"metric": "ret_dau", "family": "act_drift", "dir": "down", "started": iso(FIN - 20), "before": 9000, "now": 6000},
          {"metric": "sess", "family": "act_drift", "dir": "down", "started": iso(FIN - 20), "before": 3, "now": 2}] if falls else []
    return {"settled_till": iso(FIN), "data_till": iso(FIN + 6), "daily": d, "releases": [{"date": iso(FIN - 30), "version": "2.0"}],
            "changes": {"open": al, "closed": []}}


def roi(days=420, d7=.40, cost=100.0, organic=0.0, end=ADM):
    """An app's ROI file and pack: every day 1,000 new users (400 from ads); every user's money = the ads users' + organic."""
    rows = []
    for i in range(days):
        X = end - days + 1 + i
        v = lambda a, g: round(cost * d7 * g + organic * g, 4) if X + a <= FIN else None
        t = [None, None, None, v(7, 1), None, v(30, 1.1), v(60, 1.15), v(90, 1.2), v(180, 1.25), None]
        rows.append([iso(X), 1000, 400, cost, [1.0] * 8, 8, [1000] + [300] * 40, t])
    return rows


def world(tmp_path, fall=True, organic=0.0, d7=.40, apps=("Demo Gallery", "Other Gallery", "Quiet Notes")):
    """(dashboard, data folder, out folder); Quiet Notes has AdMob rows only."""
    out, data, pdir = (str(tmp_path / x) for x in ("site", "data", "paid"))
    for x in (out, data, pdir, str(tmp_path / "config")):
        os.makedirs(x, exist_ok=True)
    dash = {"latest_complete": iso(ADM), "apps_catalog": [{"app_id": ID[n], "app_name": n} for n in apps],
            "active": {"apps": []}, "roi": {"apps": {}}, "placements": []}
    roi_build.PAID, roi_build.PAID_DIR = {}, pdir
    for n in apps:
        dash["placements"].append({"app": n, "name": "home_native", "format": "native",
                                   "daily": [[iso(ADM - i), 90_000_000, 9000, 20000, 15000] for i in range(160)][::-1]})
        if n == "Quiet Notes":
            continue
        k = KEY[n]
        gz(out, "active_%s.json.gz" % k, active(fall and n == "Demo Gallery"))
        dash["active"]["apps"].append({"app_id": ID[n], "file": "active_%s.json.gz" % k})
        rows, pack = roi(organic=organic, d7=d7), "roi_%s_c00.json.gz" % k
        gz(out, "roi_%s.json.gz" % k, {"newest": iso(FIN + 6), "rows": rows, "cd": {"packs": [[pack, "x"]], "fthru": iso(FIN)}})
        gz(out, pack, {"c": {"US": rows, "--": rows}})
        dash["roi"]["apps"][ID[n]] = {"file": "roi_%s.json.gz" % k}
        mine, p = roi(d7=d7), "roi_%s_p00.json.gz" % k
        for r in mine:                                                     # (day 180 and the ages between, as the ROI step keeps them)
            r += [None] * 6
        gz(pdir, "roi_%s_p.json.gz" % k, {"rows": mine, "packs": [[p, "x"]], "fthru": iso(FIN), "thru": iso(ADM), "unk": []})
        gz(pdir, p, {"c": {"US": mine, "XX": [[iso(FIN - 40)]]}})            # (no country's name: never a line; a short row: a zero day)
        roi_build.PAID[k] = {"st": "ok", "file": "roi_%s_p.json.gz" % k}
    return dash, data, out


@pytest.fixture(autouse=True)
def _paid():
    was = roi_build.PAID, roi_build.PAID_DIR
    yield
    roi_build.PAID, roi_build.PAID_DIR = was


def read(out, name):
    return cb._read(out, name)


def go(w, now=NOW, **s):
    dash, data, out = w
    return cb.run(dash, data, out, s, now=now)


def say(w, *marks):
    """The owner's answers, as the Worker keeps them: (app, line, answer, day)."""
    p = os.path.join(os.path.dirname(w[1]), "config", cb.MARKS)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "marks": [{"app": KEY[a], "line": l, "ans": x, "at": iso(d) + "T10:00:00Z", "by": "x"} for a, l, x, d in marks]}, f)


def test_every_app_gets_its_answer_and_its_line(tmp_path):
    w = world(tmp_path)
    before = json.dumps(w[0], sort_keys=True)
    assert go(w) == ["/check_*"]
    assert json.dumps(w[0], sort_keys=True) == before                      # (nothing into the dashboard: a partner's page reads its copy)
    ix = read(w[2], cb.INDEX)
    assert set(ix["apps"]) == set(KEY.values()) and ix["at"] == "2026-06-30"
    a, b, c = (ix["apps"][KEY[n]] for n in ID)
    assert a["st"] == "fix" and [p["a"] for p in a["p"]] == ["fix", "stop"] and a["p"][0]["rel"] == "2.0"
    assert a["p"][1]["cc"] == ["US"] or a["p"][1]["cc"] is None
    assert b["st"] == "stop" and b["nb"] == 1
    f = read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])
    assert f["key"] == KEY["Demo Gallery"] and f["p"] == a["p"] and [x["id"] for x in f["checks"]] == list(ck.CHECKS)
    e, = [e for e in f["ev"] if e["st"] == "bad"]
    assert e["since"] == iso(FIN - 29) and {m["k"] for m in e["m"]} == {"old", "sess"} and e["same"][0]["x"] == "2.0"
    assert f["money"]["rows"][0]["r"] == pytest.approx(.5, rel=.02)
    assert f["peer"]["cat"] == "gallery" and f["peer"]["n"] == 1 and {r["m"] for r in f["peer"]["rows"]} >= {"d1", "d7", "d30"}


def test_an_app_without_ga4_says_no_data_never_ok(tmp_path):
    w = world(tmp_path)
    go(w)
    x = read(w[2], cb.INDEX)["apps"][KEY["Quiet Notes"]]
    st = {c["id"]: c["st"] for c in read(w[2], "check_%s.json.gz" % KEY["Quiet Notes"])["checks"]}
    assert x["p"] == [] and x["nd"] == sum(s == "nodata" for s in st.values()) >= 13
    assert all(st[k] == "nodata" for k in ("old", "ret", "time", "home", "uninst", "money", "place", "peer"))


def test_the_ads_line_goes_where_organic_users_pay_for_it(tmp_path):
    w = world(tmp_path, fall=False, organic=120.0)                         # (organic users bring 120 % of the cost by day 7)
    go(w)
    assert read(w[2], cb.INDEX)["apps"][KEY["Demo Gallery"]]["p"] == []
    f = read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])
    assert f["money"]["st"] == "ok" and f["money"]["r180"] == pytest.approx(.5, rel=.02) and f["money"]["o"] > 1
    assert {c["id"]: c["st"] for c in f["checks"]}["money"] == "ok"


def test_an_empty_company_writes_nothing(tmp_path):
    w = world(tmp_path, apps=())
    open(os.path.join(w[2], "check_%s.json.gz" % ("a" * 12)), "wb").close()        # (an app that left)
    assert go(w) == [] and not [f for f in os.listdir(w[2]) if f.startswith("check")]


def test_a_broken_file_costs_its_own_app_only(tmp_path, capsys):
    w = world(tmp_path)
    go(w)
    open(os.path.join(w[2], "active_%s.json.gz" % KEY["Other Gallery"]), "wb").write(b"broken")
    assert go(w) == ["/check_*"]
    assert set(read(w[2], cb.INDEX)["apps"]) == {KEY["Demo Gallery"], KEY["Quiet Notes"]}
    assert not os.path.exists(os.path.join(w[2], "check_%s.json.gz" % KEY["Other Gallery"]))
    err = capsys.readouterr().err
    assert "check apps skipped: BadGzipFile" in err and "Gallery" not in err and "ca-app" not in err


@pytest.mark.parametrize("s", [{"check_tab": False}, {"check_tab": True, "partner_build": True}])
def test_switched_off_or_a_partners_build_leaves_nothing(tmp_path, s):
    w = world(tmp_path)
    go(w)
    assert build_static._check_step(*w, s) == []
    assert not [f for f in os.listdir(w[2]) if f.startswith("check")]


def test_a_failure_is_said_and_never_leaves_last_builds_answers(tmp_path, capsys, monkeypatch):
    w = world(tmp_path)
    assert build_static._check_step(*w, {"check_tab": True}) == ["/check_*"]
    line = capsys.readouterr().err.strip()
    assert line.startswith("check: apps 3, ") and not any(n in line for n in ID) and "ca-app" not in line
    with open(os.path.join(os.path.dirname(w[1]), "config", cb.MARKS), "w") as f:
        f.write("[]")
    assert build_static._check_step(*w, {"check_tab": True}) == []
    assert "check skipped: ValueError" in capsys.readouterr().err and not [f for f in os.listdir(w[2]) if f.startswith("check")]


# ── the owner's answers ──────────────────────────────────────────────────────────────────────────────────────────────────
def problem(w, n="Demo Gallery"):
    return [e for e in read(w[2], "check_%s.json.gz" % KEY[n])["ev"] if e["m"][0]["k"] in ("old", "sess")][0]


@pytest.mark.parametrize("ans,res", [("wrong", "wrong"), ("ours", "right"), ("right", "right")])
def test_an_answer_to_a_problem(tmp_path, ans, res):
    w = world(tmp_path)
    go(w)
    i = problem(w)["id"]
    say(w, ("Demo Gallery", i, ans, TODAY))
    go(w, NOW + timedelta(days=1))
    e, x = problem(w), read(w[2], cb.INDEX)
    assert e["id"] == i and e["ans"] == ans and e["hide"] == (ans != "right")
    assert (x["apps"][KEY["Demo Gallery"]]["p"][0]["a"] == "fix") == (ans == "right")
    assert x["score"]["problem"] == [int(res == "right"), 1, 1]


def test_we_did_this_on_an_ads_line_holds_for_a_month(tmp_path):
    w = world(tmp_path, fall=False)
    go(w)
    p = read(w[2], cb.INDEX)["apps"][KEY["Demo Gallery"]]["p"][0]
    line = "stop:" + (".".join(p["cc"]) if p["cc"] else "*")
    for days, left in ((3, 0), (cb.MARK_DAYS + 1, 1)):
        say(w, ("Demo Gallery", line, "ours", TODAY - days))
        go(w)
        assert len(read(w[2], cb.INDEX)["apps"][KEY["Demo Gallery"]]["p"]) == left


def test_a_problem_is_judged_once_it_is_two_weeks_old_or_gone():
    ev = lambda d: {"id": "e:old:%s" % iso(TODAY - 5), "st": "bad", "ans": None, "since": TODAY - 5, "m": [{"k": "old", "b": 9, "a": 6, "rel": -.33}]}
    res = lambda book: [x["res"] for x in book.values()]
    book = {}
    cb.keep_book(book, [ev(0)], {}, "k", [], TODAY, HAVE)
    assert res(book) == [None]
    cb.keep_book(book, [ev(0)], {}, "k", [], TODAY + cb.JUDGE, HAVE)
    assert res(book) == ["right"]                                          # (still there two weeks later)
    for rels, want in (([], "wrong"), ([(TODAY + 2, "2.1")], "right")):    # (gone within days: a false alarm, or an update fixed it)
        book = {}
        cb.keep_book(book, [ev(0)], {}, "k", [], TODAY, HAVE)
        cb.keep_book(book, [], {}, "k", rels, TODAY + 4, dict(HAVE, old=False))
        assert res(book) == [None]                                         # (its data is missing: not gone, only not seen)
        cb.keep_book(book, [], {}, "k", rels, TODAY + 4, HAVE)
        assert res(book) == [want]


def test_a_problem_that_became_small_is_not_proved():
    e = {"id": "e:old:x", "st": "bad", "ans": None, "since": TODAY - 5, "m": [{"k": "old", "b": 9, "a": 6, "rel": -.33}]}
    book = {}
    cb.keep_book(book, [e], {}, "k", [], TODAY, HAVE)
    cb.keep_book(book, [dict(e, st="watch")], {}, "k", [], TODAY + cb.JUDGE, HAVE)
    assert [x["res"] for x in book.values()] == [None]


def test_old_admob_data_is_no_data(tmp_path):
    w = world(tmp_path, fall=False)
    med = {"dates": [iso(ADM - 159 + i) for i in range(160)], "names": {"1": "Demo Net"}, "by_app": {"Demo Gallery": {"1": [[i, 90_000_000] for i in range(160)]}}}
    st = lambda: {c["id"]: c["st"] for c in read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])["checks"]}
    dash, data, out = w
    cb.run(dash, data, out, {}, now=NOW, med=med)
    assert st()["net"] == st()["place"] == "ok"
    cb.run(dash, data, out, {}, now=NOW + timedelta(days=10), med=med)
    assert st()["net"] == st()["place"] == "nodata"


def test_an_ad_place_that_came_back_did_stop():
    """The owner's team turns an ad on again without an update: the line that said "stopped" was right."""
    book, e = {}, {"id": "e:place:x", "st": "bad", "since": TODAY - 9, "ans": None, "m": [{"k": "place", "x": "home_ad", "b": 90, "a": 2, "rel": -.98}]}
    cb.keep_book(book, [e], {}, "k", [], TODAY, HAVE)
    cb.keep_book(book, [], {}, "k", [], TODAY + 5, HAVE)
    assert [x["res"] for x in book.values()] == ["right"]


def test_an_answer_taken_back_no_longer_counts():
    e = {"id": "e:old:2026-06-25", "st": "bad", "since": TODAY - 5, "ans": "wrong", "m": [{"k": "old", "b": 9, "a": 6, "rel": -.33}]}
    book = {}
    cb.keep_book(book, [e], {("k", e["id"]): {"ans": "wrong", "at": iso(TODAY)}}, "k", [], TODAY, HAVE)
    assert book[e["id"]]["res"] == "wrong"
    cb.keep_book(book, [dict(e, ans=None)], {}, "k", [], TODAY + 1, HAVE)
    assert book[e["id"]]["res"] is None and cb.score({"apps": {"k": book}}, [])["problem"] == [0, 0, 0]


def test_the_same_problem_keeps_its_name_when_its_day_moves():
    book, ev = {}, lambda d: {"st": "bad", "since": d, "m": [{"k": "old", "b": 9, "a": 6, "rel": -.33}]}
    e = ev(TODAY - 20)
    cb.answer([e], book, {}, "k")
    cb.keep_book(book, [e], {}, "k", [], TODAY, HAVE)
    for d in (TODAY - 13, TODAY - 6, TODAY):                               # (a little every week: still the same one)
        later = ev(d)
        cb.answer([later], book, {}, "k")
        cb.keep_book(book, [later], {}, "k", [], d + 20, HAVE)
        assert later["id"] == e["id"]
    other = ev(TODAY + 30)
    cb.answer([other], book, {}, "k")
    assert other["id"] != e["id"]


def test_an_answer_stays_when_another_number_leads_or_it_was_only_watched():
    m = [{"k": "old", "b": 9, "a": 6, "rel": -.33}, {"k": "sess", "b": 3, "a": 2, "rel": -.32}]
    marks, book = {}, {}
    one = lambda st, mm, d: {"st": st, "since": d, "m": mm}
    e = one("watch", m, TODAY - 20)
    cb.answer([e], book, marks, "k")
    cb.keep_book(book, [e], marks, "k", [], TODAY, HAVE)
    x, = book.values()
    assert x["w"] and x["res"] is None and cb.score({"apps": {"k": book}}, [])["problem"] == [0, 0, 0]
    marks[("k", e["id"])] = {"ans": "ours", "at": iso(TODAY)}              # (he answers it on the page; on the next build its day moved)
    later = one("bad", m[::-1], TODAY - 18)                                # (and the other number leads)
    cb.answer([later], book, marks, "k")
    cb.keep_book(book, [later], marks, "k", [], TODAY + 2, HAVE)
    assert later["id"] == e["id"] and later["hide"] and book[e["id"]]["a"] == 6 and book[e["id"]]["res"] == "right"
    last = one("bad", m[1:], TODAY - 12)                                   # (the number it was named after is gone, its day moved again)
    cb.answer([last], book, marks, "k")
    assert last["id"] == e["id"] and last["hide"]


def test_two_findings_of_one_kind_get_two_names():
    ev = lambda d: {"st": "watch", "since": d, "m": [{"k": "uninst", "b": .3, "a": .4, "rel": .3}]}
    book, marks = {}, {}
    a, b = ev(TODAY - 20), ev(TODAY - 11)
    cb.answer([b], book, marks, "k")
    cb.keep_book(book, [b], marks, "k", [], TODAY, HAVE)
    cb.answer([a, b2 := ev(TODAY - 11)], book, marks, "k")
    assert b2["id"] == b["id"] != a["id"]                                  # (the closest day keeps the name)
    moved = ev(TODAY - 20), ev(TODAY - 20 + 9)
    cb.answer(list(moved), book, {("k", a["id"]): {"ans": "wrong", "at": iso(TODAY)}}, "k")
    assert moved[0]["id"] != moved[1]["id"]


def test_a_wrong_on_one_ad_place_hides_no_other():
    place = lambda d, *xs: {"st": "bad", "since": d, "m": [{"k": "place", "x": x, "b": 90, "a": 5, "rel": r} for x, r in xs] + [{"k": "adsu", "b": 9, "a": 8, "rel": -.1}]}
    book, marks = {}, {}
    e = place(TODAY - 30, ("splash_ad", -.72))
    cb.answer([e], book, marks, "k")
    cb.keep_book(book, [e], marks, "k", [], TODAY, HAVE)
    marks[("k", e["id"])] = {"ans": "wrong", "at": iso(TODAY)}
    same, other = place(TODAY - 29, ("splash_ad", -.72)), place(TODAY - 24, ("home_ad", -.6))
    cb.answer([same, other], book, marks, "k")
    assert same["hide"] and not other["hide"] and other["id"] != same["id"]
    both = place(TODAY - 29, ("splash_ad", -.72), ("home_ad", -.95))       # (a second ad that stops joins the first one's event: new)
    cb.answer([both], book, marks, "k")
    assert not both["hide"] and both["id"] != e["id"]
    again = place(TODAY + 40, ("splash_ad", -.7))                          # (it came back and stopped again: a new fact)
    cb.answer([again], book, marks, "k")
    assert not again["hide"]


def test_after_a_wrong_the_same_number_must_fall_much_more():
    book = {"e:old:2026-06-01": {"k": "old", "x": None, "m": [["old", None]], "w": False, "since": "2026-06-01", "first": "2026-06-02",
                                 "last": "2026-06-20", "rel": -.2, "res": "wrong"}}
    marks = {("k", "e:old:2026-06-01"): {"ans": "wrong", "at": "2026-06-20"}}
    ev = lambda rel: {"st": "bad", "since": TODAY + 20, "m": [{"k": "old", "b": 9, "a": 6, "rel": rel}]}
    a, b = ev(-.25), ev(-.35)
    cb.answer([a, b], book, marks, "k")
    assert a["hide"] and not b["hide"]


def test_a_kind_that_is_often_wrong_leaves_the_line(tmp_path):
    w = world(tmp_path)
    led = {"v": 1, "apps": {KEY["Other Gallery"]: {"e:old:2026-01-%02d" % (i + 1): dict(
        k="old", x=None, m=[["old", None]], w=False, since="2026-01-%02d" % (i + 1), first="2026-01-20", last="2026-02-01", b=9, a=6, rel=-.3, res="wrong") for i in range(12)}}}
    cb.save_ledger(w[1], led)
    go(w)
    x = read(w[2], cb.INDEX)
    assert x["off"] == ["problem"] and [p["a"] for p in x["apps"][KEY["Demo Gallery"]]["p"]] == ["stop"]
    assert [e["st"] for e in read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])["ev"]][0] == "bad"        # (still in the panel)


def test_a_trial_longer_by_the_owners_answer(tmp_path):
    w = world(tmp_path, fall=False)
    k = KEY["Demo Gallery"]
    p = "roi_%s_p00.json.gz" % k
    new = roi(days=40)                                                      # (ads began 40 days before the newest day)
    for r in new:
        r += [None] * 6
    gz(roi_build.PAID_DIR, p, {"c": {"US": new}})
    gz(roi_build.PAID_DIR, "roi_%s_p.json.gz" % k, {"rows": new, "packs": [[p, "x"]], "fthru": iso(FIN), "thru": iso(ADM), "unk": []})
    go(w)
    t = read(w[2], "check_%s.json.gz" % k)["trial"]
    assert t["of"] == 45 and read(w[2], cb.INDEX)["apps"][k]["p"][0]["a"] == "trial"
    say(w, ("Demo Gallery", "trial:45", "t30", TODAY))
    go(w)
    assert read(w[2], "check_%s.json.gz" % k)["trial"]["of"] == 75
    say(w, ("Demo Gallery", "trial:45", "tend", TODAY))
    go(w)
    assert read(w[2], "check_%s.json.gz" % k)["trial"] is None


def two_countries(w, n, us, free, d7=.4):
    """Demo Gallery with ads in US only (its users bring d7 of the cost + us organic a day) and a country without ads whose
    users bring `free` a day."""
    k = KEY[n]
    a, b = roi(d7=d7, organic=us), [r[:2] + [0, 0.0] + r[4:] for r in roi(d7=0.0, organic=free)]
    rows = [x[:3] + x[3:7] + [[None if u is None else u + v for u, v in zip(x[7], y[7])]] for x, y in zip(a, b)]
    body = read(w[2], "roi_%s.json.gz" % k)
    gz(w[2], "roi_%s_c00.json.gz" % k, {"c": {"US": a, "BR": b, "--": a}})
    gz(w[2], "roi_%s.json.gz" % k, dict(body, rows=rows))


def test_organic_users_of_a_country_without_ads_pay_for_no_ads(tmp_path):
    w = world(tmp_path, fall=False)
    two_countries(w, "Demo Gallery", 0.0, 300.0)                           # (BR: three times the ads' cost a day, no ads there)
    go(w)
    f = read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])
    assert f["st"] == "stop" and f["money"]["o"] == pytest.approx(.5, rel=.02) == f["money"]["rows"][0]["o"]
    k, us = KEY["Demo Gallery"], roi(d7=.4)
    br = [r[:3] + [50.0 if i < 300 else 0.0] + r[4:] for i, r in enumerate(roi(d7=.4))]
    for r in us + br:
        r += [None] * 6
    gz(roi_build.PAID_DIR, "roi_%s_p00.json.gz" % k, {"c": {"US": us, "BR": br}})       # (BR had ads, until four months ago)
    go(w)
    f = read(w[2], "check_%s.json.gz" % k)
    assert f["money"]["o"] == pytest.approx(.5, rel=.02) == f["money"]["rows"][0]["o"]
    two_countries(w, "Demo Gallery", 120.0, 0.0)                           # (the same money in the country the ads run in does)
    go(w)
    f = read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])
    assert f["st"] == "ok" and f["money"]["o"] > 1


def test_a_group_of_countries_brings_what_its_countries_bring(tmp_path):
    t, name = FIN + ck.FIN, "roi_%s_c00.json.gz" % KEY["Demo Gallery"]
    gz(str(tmp_path), name, {"c": {"IN": roi(organic=50.0), "PE": roi(organic=10.0), "RO": roi(organic=20.0), "BR": roi(organic=900.0)}})
    body = {"cd": {"packs": [[name, "x"]]}}
    *_, m = cb.visits(str(tmp_path), body, FIN, t, {"IN": {"IN"}, "+": {"PE", "RO"}, "*": {"IN", "PE", "RO"}})
    assert set(m) == {"*", "IN", "+"} and all(x > 0 for x in m["IN"])
    assert m["*"] == pytest.approx([x + y for x, y in zip(m["IN"], m["+"])]) and m["+"][0] == pytest.approx(28 * (2 * 40 + 30))
    assert cb.visits(str(tmp_path), body, FIN)[3] == {}                    # (no ads rows: nothing asked)


def test_a_day_ga4_did_not_give_is_no_day_without_return(tmp_path):
    name = "roi_%s_c00.json.gz" % KEY["Demo Gallery"]
    rows = roi()
    e = FIN - 7 - ck.FIN
    for r in rows:
        if e - 4 <= ck.o(r[0]) <= e:
            r[6] = r[6][:7] + [None] + r[6][8:]
    gz(str(tmp_path), name, {"c": {"US": rows}})
    ages = cb.visits(str(tmp_path), {"cd": {"packs": [[name, "x"]]}}, FIN)[0]
    assert e not in ages[7]["US"] and e - 5 in ages[7]["US"] and ck.returns(ages[7], 7, FIN)["rel"] == pytest.approx(0)


@pytest.mark.parametrize("days", [40, 200])
def test_old_data_is_no_data_and_a_line_of_its_own(tmp_path, days):
    """GA4 stopped `days` ago: what it alone says is not known now, and that it stopped is said."""
    w = world(tmp_path, fall=False)
    k = KEY["Demo Gallery"]
    a = active(False)
    gz(w[2], "active_%s.json.gz" % k, dict(a, data_till=iso(ADM - days), settled_till=iso(ADM - days - 6), daily=dict(a["daily"], start=iso(ADM - days - 205))))
    go(w)
    f = read(w[2], "check_%s.json.gz" % k)
    st = {c["id"]: c["st"] for c in f["checks"]}
    assert "ok" not in st.values() and st["data"] == ("bad" if days == 40 else "watch")
    assert [(p["a"], p.get("k"), p.get("x")) for p in f["p"]] == ([("fix", "drop0", "GA4")] if days == 40 else [])
    assert f["ret"] == [] and f["peer"]["rows"] == []                      # (and no old number is shown as "now")
    assert "why" not in f["checks"][-1] and f["checks"][-1]["id"] == "peer"


@pytest.mark.parametrize("gone,st", [("active", "nodata"), ("roi", "nodata"), ("cd", "nodata"), ("late", "nodata"), (7, "ok"), (8, "nodata")])
def test_without_the_organic_part_there_is_no_advice_to_cut(tmp_path, gone, st):
    """50 % back from the ads, paid for by the organic users: their numbers missing (a step failed), or weeks behind the ads'
    ones, must never read "stop ads". Their country rows a few days behind: last week's answer stays till they are there."""
    w = world(tmp_path, fall=False, organic=120.0)
    k = KEY["Demo Gallery"]
    f = "roi_%s.json.gz" % k
    line = lambda: (read(w[2], cb.INDEX)["apps"][k]["p"], {c["id"]: c["st"] for c in read(w[2], "check_%s.json.gz" % k)["checks"]}["money"])
    go(w)
    assert line() == ([], "ok")
    if gone == "active":
        w[0]["active"] = None
    elif gone == "roi":
        w[0]["roi"]["apps"] = {}
    else:
        b = read(w[2], f)
        gz(w[2], f, dict(b, **({"cd": {}} if gone == "cd" else {"newest": iso(FIN - 14)} if gone == "late" else {"cd": dict(b["cd"], fthru=iso(FIN - gone))})))
    go(w)
    assert line() == ([], st)


def spend(w, name, **by):
    """The app's ads rows again, with this cost a day in each country: a function of the days before AdMob's last one."""
    k, d = KEY[name], roi_build.PAID_DIR
    f, p = "roi_%s_p.json.gz" % k, "roi_%s_p00.json.gz" % k
    pack = {c: [r[:3] + [cost(ADM - ck.o(r[0]))] + r[4:7] + [[None if v is None else v * cost(ADM - ck.o(r[0])) / 100 for v in r[7]]] + r[8:]
                for r in read(d, f)["rows"]] for c, cost in by.items()}
    add = lambda x: None if None in x else sum(x)
    rows = [r[0][:3] + [sum(x[3] for x in r)] + r[0][4:7] + [[add(v) for v in zip(*(x[7] for x in r))]] + r[0][8:] for r in zip(*pack.values())]
    gz(d, f, dict(read(d, f), rows=rows))
    gz(d, p, {"c": pack})


def test_a_country_just_begun_reaches_the_page(tmp_path):
    w = world(tmp_path, fall=False)
    for days in (3, 10, 20):                                               # (also when it began after this week's Monday)
        spend(w, "Demo Gallery", US=lambda i: 100.0, BR=lambda i: 300.0 if i < days else 0.0)
        go(w)
        f = read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])
        assert f["money"]["new"] == ["BR"] and [(p["a"], p["cc"], p["but"], p["new"]) for p in f["p"]] == [("stop", None, [], ["BR"])], days
        assert [(r["c"], r["s7"]) for r in f["money"]["rows"]] == [("*", 700.0)]


def test_ads_just_cut_are_not_ok_and_not_new(tmp_path):
    w = world(tmp_path, fall=False)
    spend(w, "Demo Gallery", US=lambda i: 8.0 if i < 20 else 100.0)
    go(w)
    f = read(w[2], "check_%s.json.gz" % KEY["Demo Gallery"])
    c, = [c for c in f["checks"] if c["id"] == "money"]
    assert f["p"] == [] and f["st"] == "wait" and f["money"]["st"] == "cut" and (c["st"], c["why"]) == ("nodata", "cut")


def networks(apps, days=160):
    """The page's mediation file: two networks, half of the income each, `days` days."""
    return {"dates": [iso(ADM - 159 + i) for i in range(160)], "names": {"1": "Demo Net", "2": "Other Net"},
            "by_app": {a: {k: [[i, 45_000_000] for i in range(n)] for k in "12"} for a, n in apps.items()}}


@pytest.mark.parametrize("days", [3, 12])
def test_one_admob_account_that_stops_is_said_and_is_no_stopped_ad(tmp_path, days):
    dash, data, out = w = world(tmp_path, fall=False)
    for p in dash["placements"]:
        mine = p["app"] == "Demo Gallery"
        p.update(account="A" if mine else "B", daily=p["daily"][:-days] if mine else p["daily"])
    cb.run(dash, data, out, {}, now=NOW, med=networks({"Demo Gallery": 160 - days, "Other Gallery": 160}))
    f, g = (read(out, "check_%s.json.gz" % KEY[n]) for n in ("Demo Gallery", "Other Gallery"))
    st = {c["id"]: c["st"] for c in f["checks"]}
    fix = [(p["k"], p["x"], p["since"]) for p in f["p"] if p["a"] == "fix"]
    assert {m["k"] for e in f["ev"] for m in e["m"]} <= {"drop0"} and f["till"]["adm"] == iso(ADM - days)
    if days == 3:                                                          # (a little late is nothing)
        assert fix == [] and st["data"] == st["place"] == st["net"] == "ok"
    else:
        assert fix == [("drop0", "AdMob", iso(ADM - 11))] and st["data"] == "bad" and st["place"] == st["net"] == "nodata"
    assert not g["ev"] and {c["id"]: c["st"] for c in g["checks"]}["data"] == "ok"


def test_an_app_whose_ads_ended_is_no_stopped_account(tmp_path):
    """Its account still answers for the others, or it earned under US$ 1 a day: AdMob data did not stop."""
    dash, data, out = w = world(tmp_path, fall=False)
    ps = {p["app"]: p for p in dash["placements"]}
    a, b, c = (ps[n] for n in ID)
    a.update(account="A", daily=a["daily"][:-20])
    b.update(account="A")
    c.update(account="C", daily=[[d, 500_000, q, m, i] for d, _, q, m, i in c["daily"][:-20]])
    cb.run(dash, data, out, {}, now=NOW)
    for n in ("Demo Gallery", "Quiet Notes"):
        assert "drop0" not in {m["k"] for e in read(out, "check_%s.json.gz" % KEY[n])["ev"] for m in e["m"]}, n


def test_when_everything_stopped_nothing_is_ok(tmp_path):
    w = world(tmp_path, fall=False)
    go(w, now=NOW + timedelta(days=40))
    for n, want in (("Demo Gallery", {"GA4", "AdMob"}), ("Quiet Notes", {"AdMob"})):
        f = read(w[2], "check_%s.json.gz" % KEY[n])
        assert "ok" not in {c["st"] for c in f["checks"]} and {m["x"] for e in f["ev"] for m in e["m"]} == want and f["st"] == "fix"


def test_a_line_whose_fall_goes_on_in_another_event_was_right():
    """An ad place stops days after "returning users fell" was told, and leads the event from then on: a new name, the same fall."""
    old = [{"k": "old", "b": 9, "a": 6, "rel": -.33}, {"k": "sess", "b": 3, "a": 2, "rel": -.32}]
    book, marks = {}, {}

    def day(d, m):
        e = {"st": "bad", "since": TODAY - 6, "m": m}
        cb.answer([e], book, marks, "k")
        cb.keep_book(book, [e] if m else [], marks, "k", [], TODAY + d, HAVE)
        return e["id"]
    a = day(0, old)
    names = {day(d, [{"k": "place", "x": "home_ad", "b": 90, "a": 5, "rel": -.9}] + old) for d in range(4, cb.JUDGE)}
    assert a not in names and book[a]["res"] is None                       # (still down: not a false alarm)
    day(cb.JUDGE, [{"k": "place", "x": "home_ad", "b": 90, "a": 5, "rel": -.9}] + old)
    assert book[a]["res"] == "right" and book[a]["last"] == iso(TODAY + cb.JUDGE)


def test_a_new_fall_months_later_proves_no_old_line():
    ev = lambda i, d: {"id": i, "st": "bad", "ans": None, "since": d, "m": [{"k": "old", "b": 9, "a": 6, "rel": -.33}]}
    book = {}
    cb.keep_book(book, [ev("a", TODAY - 5)], {}, "k", [], TODAY, HAVE)
    cb.keep_book(book, [], {}, "k", [], TODAY + 9, dict(HAVE, old=False))  # (its data was missing for a while)
    cb.keep_book(book, [ev("b", TODAY + 60)], {}, "k", [], TODAY + 66, HAVE)
    assert book["a"]["last"] == iso(TODAY) and book["a"]["res"] == "wrong" and book["b"]["res"] is None


def test_an_answer_hides_no_fall_it_was_not_given_on():
    """"We did this" on fewer ads per user: returning users that fall in the same week are a new line."""
    m = {"k": "adsu", "b": 3, "a": 2, "rel": -.33}
    book, marks = {}, {}
    e = {"st": "bad", "since": TODAY - 20, "m": [m]}
    cb.answer([e], book, marks, "k")
    cb.keep_book(book, [e], marks, "k", [], TODAY, HAVE)
    marks[("k", e["id"])] = {"ans": "ours", "at": iso(TODAY)}
    more = {"st": "bad", "since": TODAY - 19, "m": [{"k": "old", "b": 9, "a": 6, "rel": -.35}, m]}
    cb.answer([more], book, marks, "k")
    assert more["id"] != e["id"] and not more["hide"]
    same = {"st": "bad", "since": TODAY - 19, "m": [m, {"k": "old", "b": 9, "a": 8, "rel": -.1}]}
    cb.answer([same], book, marks, "k")
    assert same["id"] == e["id"] and same["hide"]                          # (the answered number still leads)


def test_ads_money_that_stopped_coming_gives_no_line(tmp_path):
    w = world(tmp_path, fall=False)
    k = KEY["Demo Gallery"]
    body = cb._read(roi_build.PAID_DIR, "roi_%s_p.json.gz" % k)
    gz(roi_build.PAID_DIR, "roi_%s_p.json.gz" % k, dict(body, unk=[[iso(ADM - 30), iso(ADM)]]))      # (the cost of the last month is not known)
    go(w)
    f = read(w[2], "check_%s.json.gz" % k)
    assert f["p"] == [] and {c["id"]: c["st"] for c in f["checks"]}["money"] == "nodata"


def test_days_whose_cost_by_country_is_missing_change_nothing(tmp_path):
    """The cost by country is read later than the app's own: its age and its growth come from the app's own rows, its share
    from the days that are there, for the ads users and for everyone."""
    w, k = world(tmp_path, fall=False, organic=20.0), KEY["Demo Gallery"]
    d, p, f = roi_build.PAID_DIR, "roi_%s_p.json.gz" % k, "check_%s.json.gz" % k
    day14 = lambda rows: [r[:7] + [r[7][:4] + [r[7][3] and r[7][3] * 1.03 if ck.o(r[0]) + 14 <= FIN else None] + r[7][5:]] + r[8:] if len(r) > 7 else r
                          for r in rows]                                   # (with it the real 180-day number is there, no forecast)
    gz(d, p, dict(read(d, p), rows=day14(read(d, p)["rows"])))
    gz(d, "roi_%s_p00.json.gz" % k, {"c": {c: day14(v) for c, v in read(d, "roi_%s_p00.json.gz" % k)["c"].items()}})
    go(w)
    was = read(w[2], f)["money"]
    assert [(r["a"], r["c"], r["h"]) for r in was["rows"]] == [("stop", "US", 180)] and was["o"] > was["r180"] + .1
    unk = [[ADM - 419, ADM - 75], [ADM - 30, ADM - 28]]                    # (all but the last 11 weeks, and 3 days of the 28 judged)
    for folder, name in ((d, "roi_%s_p00.json.gz" % k), (w[2], "roi_%s_c00.json.gz" % k)):
        gz(folder, name, {"c": {c: [r[:3] + [None] + r[4:] if len(r) > 3 and any(x <= ck.o(r[0]) <= y for x, y in unk) else r for r in rows]
                                for c, rows in read(folder, name)["c"].items()}})
    gz(d, p, dict(read(d, p), unk=[[iso(x), iso(y)] for x, y in unk]))
    go(w)
    now = read(w[2], f)["money"]
    assert [(r["a"], r["c"], r["h"]) for r in now["rows"]] == [("stop", "US", 180)]
    assert now["r180"] == pytest.approx(was["r180"], rel=.01) and now["o"] == pytest.approx(was["o"], rel=.01)
    gz(d, p, dict(read(d, p), unk=[[iso(ADM - 419), iso(ADM)]]))           # (no day of it is there: nothing can be said)
    go(w)
    got = read(w[2], f)
    assert got["p"] == [] and {c["id"]: c["st"] for c in got["checks"]}["money"] == "nodata"


def test_the_apps_own_rows_can_end_days_before_its_countries(tmp_path):
    """They are two reads: the last week is then the last one both have, and over a week behind nothing is said."""
    w, k = world(tmp_path, fall=False), KEY["Demo Gallery"]
    p = "roi_%s_p.json.gz" % k
    body = read(roi_build.PAID_DIR, p)
    for late, st, rows in ((0, "bad", [("stop", 700.0)]), (4, "bad", [("stop", 700.0)]), (9, "nodata", [])):
        gz(roi_build.PAID_DIR, p, dict(body, newest=iso(ADM - late), rows=[r for r in body["rows"] if ck.o(r[0]) <= ADM - late]))
        go(w)
        f = read(w[2], "check_%s.json.gz" % k)
        assert {c["id"]: c["st"] for c in f["checks"]}["money"] == st and [(r["a"], r["s7"]) for r in f["money"]["rows"]] == rows, late


def test_a_cost_that_is_not_known_is_no_stop_of_the_ads(tmp_path):
    """What the organic users did when ads stopped is learnt from the past: only from days whose cost is there."""
    w, k = world(tmp_path, fall=False), KEY["Demo Gallery"]
    pack = "roi_%s_c00.json.gz" % k
    rows = read(w[2], pack)["c"]["US"]
    for cost, found in ((0.0, ["stop"]), (None, [])):
        gz(w[2], pack, {"c": {"US": [r[:3] + [cost if ADM - 150 < ck.o(r[0]) <= ADM - 110 else r[3]] + r[4:] for r in rows]}})
        assert [x[0] for x in cb.visits(w[2], read(w[2], "roi_%s.json.gz" % k), FIN + 6)[2]] == found, cost


def test_time_per_user_is_the_returning_users_and_a_fall_that_came_back_is_gone(tmp_path):
    """The Active users alert is about returning users; the new ones stay far shorter, and there are more of them now."""
    n = 200
    a = active(False)
    a["daily"].update(new=[2000] * 150 + [8000] * 50, a1=[11000] * 150 + [17000] * 50,
                      t={"n": [60000] * 150 + [240000] * 50, "o": [0] * n, "r": [9000 * 300] * 140 + [9000 * 255] * 30 + [9000 * 300] * 30},
                      u={"n": [2000] * 150 + [8000] * 50, "o": [0] * n, "r": [9000] * n})
    al = {"metric": "time", "family": "act_drift", "dir": "down", "started": iso(FIN - 58), "closed": iso(FIN - 20), "before": 300, "now": 255}
    a["changes"] = {"open": [], "closed": [al]}
    S = cb.series(a, None)
    assert S["time"].mean(FIN - 13, FIN) == 300 and ck.act_found(a["changes"], S, FIN) == []
    a["daily"]["t"]["r"] = [9000 * 300] * 140 + [9000 * 255] * 60          # (it never came back)
    f, = ck.act_found(a["changes"], cb.series(a, None), FIN)
    assert (f["k"], round(f["b"]), round(f["a"])) == ("time", 300, 255)


def test_an_error_at_the_end_costs_its_own_app_only(tmp_path, capsys, monkeypatch):
    w, was = world(tmp_path), cb.finish
    monkeypatch.setattr(cb, "finish", lambda A, *a: 1 / 0 if A["name"] == "Other Gallery" else was(A, *a))
    assert go(w) == ["/check_*"]
    assert set(read(w[2], cb.INDEX)["apps"]) == {KEY["Demo Gallery"], KEY["Quiet Notes"]}
    assert "check apps skipped: ZeroDivisionError" in capsys.readouterr().err and KEY["Other Gallery"] not in cb.load_ledger(w[1])["apps"]


@pytest.mark.parametrize("told,c,holds", [("*", "US", True), ("*", "+", True), ("US.+", "US", True), ("US.+", "*", True), ("US.DE", "FR", False),
                                          ("US", "+", False), ("US", "*", False)])
def test_which_countries_an_answer_holds_for(told, c, holds):
    assert cb.covers(told.split("."), c) is holds


def test_day_60_alone_is_no_data_for_the_return_days(tmp_path):
    w = world(tmp_path, fall=False, apps=("Demo Gallery",))
    k = KEY["Demo Gallery"]
    body = read(w[2], "roi_%s.json.gz" % k)
    for r in body["rows"]:                                                 # (the app's own day-60 rate, and hardly any new user by country)
        r += [None] * 8 + [[60]]
    gz(w[2], "roi_%s.json.gz" % k, body)
    gz(w[2], "roi_%s_c00.json.gz" % k, {"c": {"US": [r[:1] + [5, 0] + r[3:6] + [[5] + [1] * 40] + r[7:] for r in body["rows"]]}})
    go(w)
    f = read(w[2], "check_%s.json.gz" % k)
    assert [r["st"] for r in f["ret"]] == ["nodata"] * 5 + ["ok"]
    assert {c["id"]: c["st"] for c in f["checks"]}["ret"] == "nodata"
