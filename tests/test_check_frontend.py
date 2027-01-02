"""🔎 Check now — the page side (module CK in frontend/index.html): the button on an app's page, the apps' lines on top of
Review, the whole answer and the owner's answers to it.

What must hold: only the owner's own page has any of it (staff, a company, All companies, the developer copy: nothing drawn,
nothing asked); the line is the action only, the most money first; "no data" is said, never shown as OK; an answer shows at
once, goes to the server as it is, and comes back when the server refuses it; ₹ / $; nothing from the data runs as HTML.

tests/check_frontend.js runs the page's own script on the made-up files below."""
import html as H
import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
KEYS = [c * 12 for c in "abcdef"]
A, B, C, D, E, F = KEYS
NAMES = ["Demo Gallery", "Paying <b>Calc</b>", "New Alarm", "Quiet Notes", "Hidden App", "Losing Gallery"]
IDS = ["ca-app-pub-000000000000000%d~%d" % (i, 1000 + i) for i in range(6)]
EID = "e:place:2026-11-12"
CHECKS = "data update home ret old time new uninst adsu ecpm rev place net money cpi peer".split()


def checks(**kw):
    return [{"id": c, "st": kw.get(c, "ok"), **({"why": "noads"} if c == "cpi" and kw.get("noads") else {})} for c in CHECKS]


FIX = {"a": "fix", "id": EID, "since": "2026-11-12", "kind": "update", "rel": "3.2", "more": 1, "k": "place", "x": "after_call<i>", "b": 80.0, "n": 16.0, "note": "req"}
STOP = {"a": "stop", "cc": ["DE", "JP"], "s7": 700.0, "lost": 300.0}
HALF = {"a": "half", "cc": ["US", "CA", "FR", "BR", "MX", "ES", "NG", "IN", "+"], "but": ["GB", "IT", "AU", "KR"], "s7": 1200.0, "lost": 100.0}


def app(key, st, p, **kw):
    out = {"v": 1, "key": key, "till": {"adm": "2026-12-27", "act": "2026-12-26", "fin": "2026-12-20", "paid": "2026-12-27"}, "st": st, "p": p, "ev": [],
           "money": {"st": "ok", "rows": [], "r180": 1.02, "h": 180, "s7": 100.0}, "trial": None, "ret": [], "peer": {"cat": "gallery", "n": 0, "rows": []},
           "checks": checks(), "past": []}
    out.update(kw)
    return out


BODY = {
    A: app(A, "fix", [FIX, STOP, HALF], checks=checks(place="bad", update="bad", money="bad", old="watch", uninst="nodata"), ev=[
        {"since": "2026-11-12", "kind": "update", "rel": "3.2", "rd": "2026-11-12", "conf": True, "late": False, "lost": 40.0, "inc": [.01, .02], "id": EID, "ans": None, "hide": False,
         "st": "bad", "same": [{"k": "rel", "x": "3.2", "d": "2026-11-12"}, {"k": "ads", "b": 1000.0, "a": 4000.0, "d": None}, {"k": "acfg", "x": "after_call_x", "m": .3, "d": "2026-11-11"}, {"k": "acfg", "x": "app_open", "m": -.23, "d": "2026-11-11"}],
         "m": [{"k": "place", "x": "after_call<i>", "f": "native", "b": 80.0, "a": 16.0, "rel": -.8, "note": "req"}, {"k": "ret30", "b": .08, "a": .05, "rel": -.375},
               {"k": "impact", "x": "v3.2"}]},
        {"since": "2026-12-01", "kind": "unknown", "rel": None, "rd": None, "conf": False, "late": False, "lost": 0, "inc": None, "id": "e:uninst:2026-12-01", "ans": None, "hide": False,
         "st": "watch", "same": [], "m": [{"k": "uninst", "b": .2, "a": .25, "rel": .25, "u": "pct"}]},
        {"since": "2026-10-30", "kind": "own", "rel": None, "rd": None, "conf": True, "late": False, "lost": 0, "inc": None, "id": "e:old:2026-10-30", "ans": None, "hide": False,
         "st": "known", "same": [{"k": "ads", "b": 4000.0, "a": 900.0, "d": None}], "m": [{"k": "old", "b": 60000.0, "a": 40000.0, "rel": -.33}]}],
        money={"st": "mixed", "r180": .9, "o": .95, "h": 180, "s7": 2000.0, "rows": [{"a": "stop", "c": "DE", "r": .6, "h": 180, "s7": 400.0, "o": .65}, {"a": "stop", "c": "JP", "r": .7, "h": 180, "s7": 300.0, "o": .7},
                                                                          {"a": "half", "c": "US", "r": .8, "h": 180, "s7": 1000.0, "o": .9},
                                                                          {"a": "half", "c": "+", "r": .81, "h": 180, "s7": 200.0, "o": .89, "top": ["PL", "RO"], "n": 12}]},
        ret=[{"j": 1, "b": .3, "a": .303, "rel": .01, "n": 9000, "st": "ok", "since": None}, {"j": 30, "b": .08, "a": .05, "rel": -.375, "n": 9000, "st": "fell", "since": "2026-11-12"},
             {"j": 60, "b": .07, "a": .055, "rel": -.214, "n": 9000, "st": "ok", "since": None}, {"j": 7, "b": None, "a": None, "rel": None, "n": 0, "st": "nodata", "since": None}],
        peer={"cat": "gallery", "n": 1, "h": 30, "of": ["2026-10-25", "2026-11-21"], "rows": [{"m": "d30", "me": .05, "them": .07, "rel": -.286, "cov": .9, "n": 5000}], "cost": [
            {"id": IDS[4], "me": False, "n": 1000, "sp": 100.0, "r7": 90.0, "r30": 99.0, "cc": [["CA", 1.0]]}, {"id": "gone", "me": False, "n": 1000, "sp": 100.0, "r7": 80.0, "r30": 98.0, "cc": [["CA", 1.0]]},
            {"id": IDS[0], "me": True, "n": 2000, "sp": 240.0, "r7": 120.0, "r30": 180.0, "cc": [["IN", .452], ["US", .055]]}, {"id": IDS[5], "me": False, "n": 4000, "sp": 800.0, "r7": 320.0, "r30": 480.0, "cc": []}]},
        past=[{"id": "e:old:2026-08-01", "k": "old", "x": None, "since": "2026-08-01", "first": "2026-08-04", "last": "2026-09-01", "b": 100.0, "a": 60.0, "ans": None, "res": "right"}]),
    B: app(B, "raise", [{"a": "raise", "cc": ["IN"], "s7": 1000.0, "lost": None}], money={"st": "mixed", "r180": 1.8, "h": 180, "s7": 1500.0, "rows": [{"a": "raise", "c": "IN", "r": 1.6, "h": 90, "s7": 1000.0}]}),
    C: app(C, "trial", [{"a": "trial", "day": 20, "of": 45, "r7": .2}], money={"st": "trial", "rows": [], "r180": .3, "h": 0, "s7": 50.0},
           trial={"day": 20, "of": 45, "r7": .204, "r180": .3, "s0": 739958}),
    D: app(D, "ok", [], checks=checks(**{c: "nodata" for c in CHECKS[1:14]}), money={"st": "nodata", "rows": [], "r180": None, "h": None, "s7": None}),
    E: app(E, "fix", [FIX]),
    F: app(F, "stop", [{"a": "stop", "cc": None, "s7": 3000.0, "lost": 1500.0}], money={"st": "stop", "r180": .5, "o": .55, "h": 0, "s7": 3000.0, "rows": [{"a": "stop", "c": "*", "r": .5, "h": 0, "s7": 3000.0, "o": .55}]}),
}
SEEN = {"rd": None, "rel": None, "conf": False, "late": False, "lost": 0, "inc": None, "ans": None, "hide": False, "st": "watch", "same": []}
MON = {"st": "ok", "rows": [], "h": 180, "s7": 900.0}
CC = ["DE", "JP", "BR", "US", "FR", "ES", "IT", "SE"]
OPP = {"by": "ads", "r": 1.45, "h": 90, "n": 20, "hide": False, "cc": [{"c": c, "r": 1.5 + i / 10, "w": 400.0 - 50 * i} for i, c in enumerate(CC)]}
EXTRA = {
    "but": app(A, "stop", [{"a": "stop", "cc": ["DE", "+"], "but": ["IN"], "s7": 900.0, "lost": 1.0}], money=dict(MON, st="mixed", r180=.7, o=.75, rows=[
        {"a": "stop", "c": "DE", "r": .5, "h": 180, "s7": 400.0, "o": .55}, {"a": "stop", "c": "+", "r": .6, "h": 180, "s7": 500.0, "o": .65, "top": ["PL"], "n": 1}])),
    "cpi": app(A, "ok", [], ev=[dict(SEEN, since="2026-05-10", kind="gads", id="e:cpi:2026-05-10", m=[{"k": "cpi", "b": 9.0, "a": 27.0, "rel": 2.0}])]),
    "new": app(A, "ok", [], ev=[dict(SEEN, since="2026-11-19", kind="unknown", id="e:new:2026-11-19", m=[{"k": "new", "b": 900.0, "a": 500.0, "rel": -.444}])]),
    "day60": app(A, "ok", [], ret=[{"j": 60, "b": .07, "a": .055, "rel": -.214, "n": 9000, "st": "ok", "since": None}],
                 peer={"cat": "gallery", "n": 3, "rows": [{"m": "d1", "me": .301, "them": .3, "rel": .003, "cov": .9, "n": 5000}]}),
    "three": app(A, "ok", [], peer={"cat": "gallery", "n": 2, "h": 7, "of": ["2026-11-17", "2026-12-14"], "rows": [], "cost": [{"id": i, "me": i == IDS[0], "n": 1000, "sp": 100.0, "r7": r, "cc": []} for i, r in ((IDS[4], 90.0), (IDS[1], 60.0), (IDS[5], 50.0), (IDS[0], 8.2))]}),
    "alike": app(A, "ok", [], peer={"cat": "gallery", "n": 3, "k": 1, "h": 7, "of": ["2026-11-17", "2026-12-14"], "rows": [{"m": "d1", "me": .3, "them": .3, "rel": 0, "cov": .9, "n": 5000}],
                                     "cost": [{"id": i, "me": i == IDS[0], "n": 1000, "sp": 100.0, "r7": r, "cc": []} for i, r in ((IDS[1], 50.4), (IDS[5], 49.9), (IDS[0], 8.2))]}),
    "noown": app(A, "ok", [], peer={"cat": "gallery", "n": 1, "rows": [{"m": "d1", "me": .3, "them": .2, "rel": .5, "cov": .9, "n": 5000}], "cost": [{"id": IDS[5], "me": False, "n": 4000, "sp": 800.0, "r7": 320.0, "cc": []}]}),
    "nopeer": app(A, "ok", [], peer={"cat": "gallery", "n": 1, "rows": [{"m": "d1", "me": .3, "them": .3, "rel": 0, "cov": .9, "n": 5000}], "cost": [{"id": IDS[0], "me": True, "n": 4000, "sp": 800.0, "r7": 320.0, "cc": []}]}),
    "little": app(A, "ok", [], peer={"cat": "gallery", "n": 2, "rows": [], "cost": []}),
    "oneof": app(A, "ok", [], peer={"cat": "gallery", "n": 3, "rows": [], "cost": [{"id": i, "me": i == IDS[0], "n": 1000, "sp": 100.0, "r7": r, "cc": []} for i, r in ((IDS[1], 60.0), (IDS[0], 30.0))]}),
    "sources": app(A, "ok", [], ev=[dict(SEEN, since="2026-11-19", kind="unknown", id="e:adsu:2026-11-%d" % d, every=x, inc=[.01, .005], m=[{"k": "adsu", "b": 6900.0, "a": a, "rel": -.681}, {"k": "old", "b": 90.0, "a": 60.0, "rel": -.333}])
                                    for d, x, a in ((19, True, 2200.0), (20, False, 1100.0))]),
    "older": app(A, "ok", [], peer={"cat": "gallery", "n": 3, "rows": [{"m": "d7", "me": .1, "them": .1, "rel": 0, "cov": .9, "n": 5000}, {"m": "inc7", "me": .12, "them": .08, "rel": .5, "cov": .9, "n": 5000}]}),
    "sess": app(A, "fix", [dict(FIX, k="sess", x=None, b=2.5, n=2.0)]), "time": app(A, "fix", [dict(FIX, k="time", x=None, b=300.0, n=240.0)]),
    "drop": app(A, "fix", [dict(FIX, k="drop0", x="GA4", b=None, n=None, kind="unknown", rel=None)]),
    "adm": app(A, "fix", [dict(FIX, k="drop0", x="AdMob", b=None, n=None, kind="unknown", rel=None)],
               ev=[dict(SEEN, st="bad", since="2026-11-12", kind="unknown", id="e:drop0:2026-11-12", m=[{"k": "drop0", "x": "AdMob", "b": None, "a": None, "rel": None}])]),
    "newcc": app(A, "stop", [{"a": "stop", "cc": None, "but": [], "new": ["BR"], "s7": 300.0, "lost": 1.0}], money=dict(MON, st="stop", h=0, r180=.4, o=.45, new=["BR"], rows=[
        {"a": "stop", "c": "*", "r": .4, "h": 0, "s7": 300.0, "o": .45}])),
    "new4": app(A, "stop", [{"a": "stop", "cc": None, "but": [], "new": ["BR", "IN", "US", "MX"], "s7": 300.0, "lost": 1.0}]),
    "both": app(A, "stop", [{"a": "stop", "cc": ["DE", "+"], "but": ["IN"], "new": ["BR", "US", "MX"], "s7": 300.0, "lost": 1.0}]),
    "every": app(A, "stop", [{"a": "stop", "cc": ["DE", "+"], "but": [], "new": [], "s7": 300.0, "lost": 1.0}]),
    "cut": app(A, "wait", [], money=dict(MON, st="cut", r180=None)),
    "low": app(A, "ok", [], money=dict(MON, r180=.92, o=.97)), "org": app(A, "ok", [], money=dict(MON, r180=.92, o=1.2)),
    "more": app(A, "raise", [{"a": "raise", "cc": ["IN"], "s7": 900.0, "lost": None}, {"a": "start", "by": "ads", "cc": CC}],
                money=dict(MON, st="mixed", r180=2.1, rows=[{"a": "raise", "c": "IN", "r": 1.6, "h": 90, "s7": 900.0}], opp=OPP)),
    **{k: app(A, "raise", [{"a": "raise", "cc": ["IN"], "s7": 900.0, "lost": None}, {"a": "start", "by": "ads", "cc": CC}],
              money=dict(MON, r180=2.1, opp=OPP)) for k in ("held", "again")},
    "off": app(A, "start", [{"a": "start", "by": "ads", "cc": CC}], money=dict(MON, st="noads", r180=None, opp=OPP)),
    "done": app(A, "ok", [], money=dict(MON, r180=2.1, opp=dict(OPP, hide=True, n=2, cc=OPP["cc"][:2]))),
    "sick": app(A, "fix", [FIX], ev=[dict(SEEN, st="bad", since="2026-11-12", kind="unknown", id=EID, m=[{"k": "old", "b": 9.0, "a": 6.0, "rel": -.33}])], money=dict(MON, opp=OPP)),
    "kept": app(A, "fix", [FIX], ev=[]),
    "small": app(A, "start", [{"a": "start", "by": "free", "cc": ["IN", "BR"]}], money=dict(MON, st="noads", r180=None, opp={
        "by": "free", "m": .97, "q": 1.3, "u": 5400, "n": 2, "hide": False, "cc": [{"c": "IN", "m": 1.4, "q": 1.02, "u": 4000}, {"c": "BR", "m": .85, "q": 1.6, "u": 1400}]})),
    "no1": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "ads", "r": .7, "h": 180, "n": 0, "cc": [], "hide": False})),
    "no2": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "free", "m": .6, "q": 1.25, "u": 3000, "n": 0, "cc": [], "hide": False})),
    "no3": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp=None)),
    "no4": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "ads", "r": 1.4, "h": 90, "n": 0, "cc": [], "hide": False})),
    "no5": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "free", "m": .9, "q": 1.01, "u": 3000, "n": 0, "cc": [], "hide": False})),
    "no6": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "free", "m": .9, "q": .97, "u": 3000, "n": 0, "cc": [], "hide": False})),
    "no7": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "ads", "r": None, "h": None, "n": 0, "cc": [], "hide": False, "cut": False})),
    "no8": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "ads", "r": None, "h": None, "n": 0, "cc": [], "hide": False, "cut": True})),
    "no9": app(A, "ok", [], money=dict(MON, st="noads", r180=None, opp={"by": "ads", "r": 1.4, "h": 90, "n": 0, "cc": [], "hide": False, "cut": True})),
    "twice": app(A, "stop", [{"a": "stop", "cc": ["JP"], "s7": 90.0, "lost": 60.0, "but": ["US"], "new": []}], money=dict(MON, rows=[
        {"a": "stop", "c": "DE", "r": .4, "o": .5, "h": 180, "s7": 100.0, "hide": True}, {"a": "stop", "c": "JP", "r": .3, "o": .4, "h": 180, "s7": 90.0, "hide": False}])),
    "taken": app(A, "stop", [{"a": "stop", "cc": ["JP"], "s7": 90.0, "lost": 60.0, "but": ["US"], "new": []}], money=dict(MON, rows=[
        {"a": "stop", "c": "DE", "r": .4, "o": .5, "h": 180, "s7": 100.0, "hide": True}, {"a": "stop", "c": "JP", "r": .3, "o": .4, "h": 180, "s7": 90.0, "hide": False}])),
    "before": app(A, "ok", [], money=dict(MON, st="noads", r180=None)),
    "run": app(A, "ok", [], money=dict(MON, r180=1.1, o=1.3, opp={"by": "ads", "r": .9, "h": 180, "n": 0, "cc": [], "hide": False})),
    "fc": app(A, "ok", [], money=dict(MON, r180=.79, o=.85, h=0)), "fine": app(A, "ok", [], money=dict(MON, r180=1.1, o=1.3)),
}


def index():
    n = lambda k, s: sum(c["st"] == s for c in BODY[k]["checks"])
    usd = {A: 700.0, F: 1500.0, E: 9999.0}
    return {"v": 1, "at": "2026-12-28", "off": [], "score": {"problem": [0, 0, 0], "stop": [6, 6, 2], "half": [12, 13, 4], "raise": [3, 4, 1], "start": [5, 6, 1], "err": .12},
            "learn": {"stop": {"n": 20, "ch": -.5}, "raise": {"n": 40, "ch": .2}},
            "apps": {k: {"st": BODY[k]["st"], "p": BODY[k]["p"], "nb": n(k, "bad"), "nw": n(k, "watch"), "nd": n(k, "nodata"), "n": 16, "usd": usd.get(k, 0), "mon": BODY[k]["money"]["st"], "id": i}
                     for k, i in zip(KEYS, IDS)}}


@pytest.fixture(scope="module")
def src():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def rep(tmp_path_factory, src):
    if NODE is None:
        pytest.skip("node is not installed")
    tmp = tmp_path_factory.mktemp("check")
    dash = {"currency": "USD", "usd_inr": 90, "today_date": "2026-12-28", "apps": [], "apps_catalog": [
        {"app_id": i, "app_name": n, "account_id": "pub-1", "selected": n != "Hidden App"} for i, n in zip(IDS, NAMES)]}
    files = {"check_index.json.gz": index(), **{"check_%s.json.gz" % k: v for k, v in BODY.items()}}
    (tmp / "fx.json").write_text(json.dumps({"dash": dash, "files": files, "keys": KEYS, "marks": [], "eid": EID, "extra": EXTRA,
                                             "marked": {"done": [{"app": A, "line": "start:DE.TZ", "ans": "ours", "at": "2026-12-20T00:00:00Z"}],
                                                        **{k: [{"app": A, "line": x, "ans": "ours", "at": d + "T10:00:00Z"} for x in (
                                                            "raise:IN", "start:" + ".".join(CC))] for k, d in (("held", "2026-11-29"), ("again", "2026-11-28"))},
                                                        "twice": [{"app": A, "line": x, "ans": y, "at": d} for x, y, d in (
                                                            ("stop:DE.JP", "wrong", "2026-11-20"), ("stop:DE.FR", "wrong", "2026-12-10"), ("stop:DE", "ours", "2026-12-22"))],
                                                        "taken": [{"app": A, "line": "stop:DE.FR", "ans": "wrong", "at": "2026-11-20"}],
                                                        "kept": [{"app": A, "line": EID, "ans": "ours", "at": "2026-10-01T00:00:00Z"}]}}))
    (tmp / "app.js").write_text(max(re.findall(r"<script>(.*?)</script>", src, re.S), key=len), encoding="utf-8")
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "check_frontend.js"), str(tmp / "app.js"), str(tmp / "fx.json")],
                         check=True, capture_output=True, text=True, timeout=300, env={**os.environ, "LC_ALL": "en_US.UTF-8"})
    r = json.loads(out.stdout)
    assert r["errors"] == []
    return r["rep"]


def text(h):
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def rows(h):
    """review() → {app key: the text of its row}, in the order on the page."""
    return {m.group(1): text(m.group(2)) for m in re.finditer(r'<button type="button" class="ck-row" data-ckopen="r:(\w+)".*?>(.*?)</button>', h, re.S)}


def test_only_the_owners_own_page_has_it(rep):
    w = rep["who"]
    assert w["owner"]["on"] and w["owner"]["btn"] and w["owner"]["rv"]
    for k in ("staff", "company", "all", "dev", "nobody"):
        assert w[k] == {"on": False, "btn": False, "rv": False, "net": 0}, k


def test_the_lines_the_most_money_first_the_action_only(rep):
    r = rows(rep["list"]["h"])
    assert "Checking every app" in rep["wait"]
    assert list(r) == [F, A, B, C, D]                                       # (the app hidden in Settings is not told)
    assert r[F].endswith("⏸ Stop ads All countries")
    assert "🔧 Fix After-call ad stopped since 12 Nov (update 3.2)" in r[A]
    assert re.search(r"⏸ Stop ads \S+ DE \S+ JP ⬇ Halve ads \S+ US .* ES \+2 and small countries$", r[A])
    assert re.search(r"⬆ Raise ads \S+ IN$", r[B]) and r[C].endswith("🧪 Trial Day 20 of 45")
    assert r[D].endswith("⏳ Wait Too little data to judge")                 # (13 of 16 without data: never "Nothing to do")
    t = text(rep["list"]["h"])
    assert "4 of 5 apps · checked 28 Dec Losing" in t and "Nothing to do now: 1 apps" in t
    assert "stop ads 6 of 6 (2 apps only), halve ads 12 of 13, raise ads 3 of 4 (1 app only), opportunity 5 of 6 (1 app only)" in t
    assert not re.search(r"\$|%", " ".join(r.values()))                     # (numbers are inside, on a tap)


def test_nothing_from_the_data_runs_as_html(rep):
    h = rep["list"]["h"] + rep["open"][A] + rep["open"][B]
    assert "<b>Calc</b>" not in h and "after_call<i>" not in h and "after_call&lt;i&gt;" in h


def test_a_problem_in_full(rep):
    t = text(rep["open"][A])
    assert t.startswith("Checked 16 things: 3 bad , 1 to watch, 1 with no data · GA4 till 26 Dec · AdMob till 27 Dec")
    assert "After-call ad stopped since 12 Nov" in t and "After-call ad after_call<i> $80 a day $16 a day −80%" in t
    assert "Day 30 return 8.0% 5.0% −38%" in t and "Income per 1,000 users $10 $20 +100%" in t
    assert "Likely cause: update 3.2 (12 Nov). The update check in Uninstall says stop too. The app does not ask for this ad any more." in t
    assert "On the same days your ad installs went 1,000 → 4,000 a day." in t and "On the same days an ad setting seems to have changed: after_call_x up, App-open ads down." in t
    assert "Next step: Dev se poochho: ye ad kyun band hua?" in t
    assert "To watch: 1" in t and "Uninstalls 20% 25% +25%" in t and "Cause not known: no update near that day." in t
    assert "Known reasons: 1" in t and "Cause: your ad installs went 4,000 → 900 a day on the same days." in t
    assert "Earlier lines: 1" in t and "Returning users down 40%, 1 Aug: was right" in t


def test_the_ads_money_in_full(rep):
    t = text(rep["open"][A])
    assert re.search(r"⏸ Stop ads in Google Ads Country Cost back in 180 days With Organic Ads, last 7 days \S+ Germany 60% 65% \$400 \S+ Japan 70% 70% \$300", t)
    assert re.search(r"⬇ Halve the budget in Google Ads .* United States 80% 90% \$1,000", t)
    assert re.search(r"Small countries \(12\) \S+ PL \S+ RO … 81% 89% \$200", t) and 'data-ckans="%s|half:US.+|ours"' % A in rep["open"][A]
    assert "Small countries: each under $500 in 4 weeks, judged together. Told only after 4 weeks in a row under 85%; stop = under 75% now. On older installs this number was usually within 12% of the real one." in t
    assert "All ads running now: 90% of the cost comes back in 180 days, 95% with Organic." in t and "about 50% of them, in 20 earlier cases" in t
    t = text(rep["open"][B])
    assert re.search(r"Raise the budget a little, about 20% in Google Ads Country Cost back in 90 days Ads, last 7 days \S+ India 160% \$1,000", t)
    assert "Organic new users there rose about 20% (40 times)" in t and "With Organic" not in t
    assert "Raise is told only after 4 weeks in a row over 130% in 90 days." in t and "under 85%" not in t
    t = text(rep["open"][F])
    assert "All countries 50% forecast 55% $3,000" in t and "50% of the cost comes back in 180 days, 55% with Organic (forecast)." in t
    assert "Forecast: not enough 180-day data yet, so it is told only after 2 weeks in a row under 60%." in t and "4 weeks in a row" not in t and "of the real one" not in t


def test_every_other_country_is_said_by_the_few_that_stay(rep):
    w = rep["words"]["but"]
    assert re.fullmatch(r"⏸ Stop ads All countries except \S+ IN", text(w["line"]))
    assert re.search(r"\S+ Germany 50% 55% \$400 Small countries \(1\) \S+ PL 60% 65% \$500", text(w["panel"])) and "stop:DE.+|" in w["panel"]


def test_ads_money_without_a_line_says_why(rep):
    t = {k: text(rep["words"][k]["panel"]) for k in ("low", "org", "fc", "fine")}
    assert "Ads money: below 100%, but no country is low enough to cut. All ads running now: 92% of the cost comes back in 180 days, 97% with Organic." in t["low"]
    assert "Ads money: OK with the Organic users the ads bring. All ads running now: 92% of the cost comes back in 180 days, 120% with Organic." in t["org"]
    assert "Ads money: low, but only a forecast yet. All ads running now: 79% of the cost comes back in 180 days, 85% with Organic (forecast)." in t["fc"]
    assert "Ads money: OK. All ads running now: 110% of the cost comes back in 180 days." in t["fine"]


def test_where_more_ads_should_pay(rep):
    w = lambda k: (text(rep["words"][k]["line"]), text(rep["words"][k]["panel"]), rep["words"][k]["panel"])
    l, t, h = w("more")
    assert re.fullmatch(r"⬆ Raise ads \S+ IN 💡 Opportunity More ads in \S+ DE \S+ JP \S+ BR \S+ US \S+ FR \S+ ES \+2", l)
    assert re.search(r"💡 More ads here in Google Ads Country Cost back in 90 days Ads, last 4 weeks \S+ Germany 150% \$400 \S+ Japan 160% \$350", t)
    assert "This app gets back 145% of its ad cost in 90 days, and its earlier ads here did well too, but few or none run now. Best 8 of 20 such countries." in t
    assert "Earlier, 5 of 6 such countries paid back, all in 1 app. In desho ka budget thoda badhao, 4 hafte baad phir Check now dabao." in t
    assert 'data-ckans="%s|start:DE.JP.BR.US.FR.ES.IT.SE|ours" aria-pressed="false"' % A in h
    l, t, h = w("done")                                                    # (answered before this build: off the line, under its own answer)
    assert "Opportunity" not in l and 'data-ckans="%s|start:DE.TZ|ours" aria-pressed="true"' % A in h and "Best " not in t
    assert w("held")[0] == "✓ OK Nothing to do"                            # (29 days old: still answered, for the same countries)
    assert w("again")[0].startswith("⬆ Raise ads") and "💡 Opportunity" in w("again")[0] and 'aria-pressed="true"' not in w("again")[2]     # (30 days: over)
    assert w("kept")[0] == "✓ OK Nothing to do"                            # (an answered problem stays answered)
    assert "When its ads last ran, this app got back 145% of its ad cost in 90 days" in w("off")[1]
    l, t, h = w("sick")
    assert "Opportunity" not in l and "💡 More ads may pay in this app, but fix the problem first." in t and "start:" not in h


def test_an_old_answer_does_not_hide_a_new_one(rep):
    h = rep["words"]["twice"]["panel"]                                     # (one over since 30 days, two that still hold: the newest says it)
    assert 'data-ckans="%s|stop:DE|ours" aria-pressed="true"' % A in h and "stop:DE.JP" not in h and "stop:DE.FR" not in h
    assert 'data-ckans="%s|stop:JP|ours" aria-pressed="false"' % A in h
    h = rep["words"]["taken"]["panel"]                                     # (the newer answer just taken back: the old one is over all the same)
    assert "stop:DE.FR" not in h and 'data-ckans="%s|stop:DE.JP|ours" aria-pressed="false"' % A in h


def test_an_app_without_ads_says_if_ads_could_pay(rep):
    w = lambda k: (text(rep["words"][k]["line"]), text(rep["words"][k]["panel"]))
    l, t = w("small")
    assert re.fullmatch(r"💡 Opportunity Start small ads in \S+ IN \S+ BR", l)
    assert re.search(r"💡 Start small ads here in Google Ads Country Income per user Day 7 return Users without ads \S+ India \+40% same 4,000 \S+ Brazil −15% \+60% 1,400", t)
    assert "Its users without ads earn the same and come back 30% more, against your other apps in the same countries. Only a hint: on your own past 4 of 5 such apps paid back, and 4 of the 15 others" in t
    why = {k: w(k)[1] for k in ("no1", "no2", "no3", "no4", "no5", "no6", "no7", "no8", "no9", "run", "fine")}
    assert "💡 No opportunity now. When its ads last ran, 70% of the cost came back in 180 days. It needs 130% in 90 days, 4 weeks in a row, and a country with that record too." in why["no1"]
    assert "💡 No opportunity now. Its users without ads earn 40% less and come back 25% more, against your other apps in the same countries. It needs at least 80% of their income and at least the same return." in why["no2"]
    assert "💡 No opportunity now. Too few users without ads, here or in your other apps in the same countries, to judge." in why["no3"]
    assert "140% of the cost came back in 90 days. It needs 130% in 90 days, 4 weeks in a row, and a country with that record too." in why["no4"]
    assert "earn 10% less and come back the same, against your other apps in the same countries. But no country alone is as good in both." in why["no5"]
    assert "earn 10% less and come back a little less, against your other apps in the same countries. It needs at least 80%" in why["no6"]
    assert "💡 No opportunity now. Its last ads ran too short or too small to judge." in why["no7"]
    assert "💡 No opportunity now. Its ads were told to stop or halve less than 13 weeks ago." in why["no8"] and "too short" not in why["no8"]
    assert "and a country with that record too, not told to stop or halve in the last 13 weeks." in why["no9"]
    assert "But no country" not in why["no2"] and "It needs" not in why["no5"]
    assert "💡" not in w("before")[1]                                       # (a file from before this question: nothing is claimed)
    assert "💡" not in why["run"] + why["fine"]                            # (its ads run: their own lines say it)


def test_when_it_was_checked(rep):
    assert "4 of 5 apps · checked 28 Dec, 10:12 IST" in text(rep["when"]["list"])
    assert text(rep["when"]["app"]).startswith("Checked 16 things on 28 Dec, 10:12 IST: 0 bad")


def test_a_dearer_install_is_about_the_ads_never_an_update(rep):
    t = text(rep["words"]["cpi"]["panel"])
    assert "Install cost went up since 10 May Before Now Change Install cost $0.10 $0.30 +200% This is about your Google Ads, not the app." in t
    assert "Next step: Google Ads me dekho: kis campaign ya country me install mehnga hua?" in t and "Likely cause" not in t
    assert "Next step: Play Console me dekho: un dino store listing ya ranking badli thi?" in text(rep["words"]["new"]["panel"])


def test_day_60_alone_judges_nothing_and_no_difference_is_the_same(rep):
    t = text(rep["words"]["day60"]["panel"])
    assert "Return days: not enough data to judge." in t and "Day 1 return 30% 30% same" in t and "+0%" not in t


def test_return_days_and_the_same_kind_of_apps(rep):
    t = text(rep["open"][A])
    assert "🔴 Day 30 return 8.0% → 5.0% Day Before Now Change Day 1 30% 30% same Day 30 8.0% 5.0% −38% since 12 Nov Day 60 7.0% 5.5% −21%" in t
    assert "Of 100 new users who came 25 Oct to 21 Nov, how many opened the app again: This app Others Difference Day 30 return 5.0% 7.0% −29% Return: the same countries on both sides. Only 1 other app, so take it as a hint." in t
    assert "No other app of this kind to compare with." in text(rep["open"][C])


def test_apps_of_a_kind_by_the_share_of_the_ad_cost_that_came_back(rep):
    """Owner, 1 Jan 2027: for 1,000 users the income, the cost and how much of it came back, app by app, with the countries the app is
    mostly in. An app hidden in Settings, or not on the dashboard, is not there."""
    t, w = text(rep["open"][A]), {k: text(rep["words"][k]["panel"]) for k in ("three", "noown", "nopeer", "little", "oneof", "older", "alike")}
    assert "Against your other gallery app: 75% of the ad cost back in 30 days, the other 60%; lower Day 30 return −29% For 1,000 users from Google Ads who came 25 Oct to 21 Nov:" in t
    assert t.index("Cost back in 30 days Demo Gallery") < t.index("Of 100 new users who came 25 Oct to 21 Nov, how") and "opened the app again" not in w["three"]   # (money, then people)
    assert "App Income in 7 days Ad cost Cost back in 7 days Cost back in 30 days Demo Gallery (this app) $60 $120 50% 75% Mostly in: 🇮🇳 India 45% 🇺🇸 United States 6% Losing Gallery $80 $200 40% 60% All numbers are of the same users: the newest 4 weeks with 30 finished days. Not listed: apps with under 1,000 of them, or whose cost or income is not known yet." in t
    assert "Ad cost Cost back in 7 days" in w["three"] and "Cost back in 30 days" not in w["three"]                                     # (a new app: one group of users all the same)
    assert "Canada" not in t and "Hidden App" not in t[t.index("App Income"):]
    assert "Against your other gallery apps: 8.2% of the ad cost back in 7 days, others 50% to 60% For 1,000 users from Google Ads who came 17 Nov to 14 Dec:" in w["three"] and "No 30 days yet: they need 1,000 users from Google Ads in the same 4 weeks, with 30 finished days and a known cost, in this app and in one more of this kind. Not listed" in w["three"] and "Mostly in" not in w["three"] and "Return:" not in w["three"]
    why = "Ad cost is not compared. It needs 1,000 installs from Google Ads with known cost and income in the same 4 weeks, in this app and in one more of this kind."
    assert "Against your other gallery app: higher Day 1 return +50% " + why in w["noown"] and "Losing Gallery" not in w["noown"]      # (true for few installs, for
    assert "Against your other gallery app: about the same " + why in w["nopeer"]                                                     # no income yet, for no other app)
    assert "Against your other gallery apps: 30% of the ad cost back in 7 days, one of them 60% For 1,000 users from Google Ads who came in the last 4 finished weeks: App" in w["oneof"] and "Not listed" in w["oneof"] and "30 days" not in w["oneof"]      # (a file from before)
    assert "8.2% of the ad cost back in 7 days, others 50% For" in w["alike"] and "Only 1 other app, so take it as a hint." in w["alike"]       # (three other apps, one of them in the return days)
    assert 'ck-cmp ck-c4"' in rep["open"][A] and "ck-c4" not in rep["words"]["three"]["panel"]
    assert ".ck-c4 tr{grid-template-columns:repeat(4," in open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()                                       # (a phone: the four numbers in one line)
    assert "Not enough data to compare with your other gallery apps." in w["little"]
    assert "Against your other gallery apps: about the same Of 100 new users who came in the last 4 finished weeks, how many opened the app again: This app Others Difference Day 7 return 10% 10% same" in w["older"]      # (a file from before)
    assert "Ad cost" not in w["older"] and "Income in 7 days" not in w["older"]


def test_a_number_of_every_ad_source_says_so(rep):
    """The Active users tab shows AdMob's own network under the same names."""
    t = text(rep["words"]["sources"]["panel"])
    assert "Ads per user, all ad networks 6.9 2.2 −68% Returning users a day 90 60 −33% Income per 1,000 users, all ad networks $10 $5 −50%" in t
    assert "Ads per user 6.9 1.1 −68% Returning users a day 90 60 −33% Income per 1,000 users $10 $5 −50%" in t                     # (only AdMob's own is known)


def test_no_data_is_said_and_never_ok(rep):
    t = text(rep["open"][D])
    assert "0 bad , 0 to watch, 13 with no data" in t and "Ads money: data is not ready." in t
    assert t.count(": No data") == 13 and t.count(": OK") == 3


def test_a_trial_and_its_buttons(rep):
    t = text(rep["open"][C])
    assert "🧪 Trial day 20 of 45 ads began 8 Dec Ad cost back in 7 days: 20% Forecast for 180 days: 30% +15 days +30 days End trial" in t
    assert "All ads running now" not in t                                     # (its forecast is said once)
    m, e = rep["trial"]["more"], rep["trial"]["end"]
    assert "Trial day 20 of 75" in text(m["panel"]) and rows(m["line"])[C].endswith("Day 20 of 75")
    assert "Trial ended Undo" in text(e["panel"]) and rows(e["line"])[C].endswith("✓ OK Nothing to do")
    main = lambda h: list(rows(h.split("<details", 1)[0]))
    assert C in main(e["line"].replace(re.search(r'<div id="ck-r-%s">.*?(?=<div class="ck-i">|</div></div><details class="fo-more ck-f" data-ckf="rv:rest")' % C, e["line"], re.S).group(0), ""))
    assert C not in main(rep["trial"]["shut"]) and C in rows(rep["trial"]["shut"])      # (an open row never moves away under the reader: only once closed)


def test_the_button_on_an_apps_page(rep):
    h = rep["hub"]
    assert 'aria-expanded="false"' in h["shut"] and text(h["shut"]) == "🔎 Check now" and 'id="ck-h-%s"' % A in h["shut"]
    t = text(h["open"])
    assert t.startswith("🔧 Fix After-call ad stopped since 12 Nov (update 3.2) ⏸ Stop ads")          # (the line itself, then the answer)
    assert 'aria-expanded="true"' in h["again"] and text(h["open"]) in text(h["again"])                  # (a redraw keeps it open)
    assert h["other"] == ""
    assert not text(rep["open"][A]).startswith("🔧")                                                    # (in Review its line is right above)


def test_an_answer_shows_at_once_and_is_sent_as_it_is(rep):
    s = rep["save"]
    assert s["ours"]["post"] == ['POST /api/checks/mark ' + json.dumps({"app": A, "line": EID, "ans": "ours"}, separators=(",", ":"))]
    assert "After-call" not in rows(s["ours"]["line"])[A] and "Stop ads" in rows(s["ours"]["line"])[A]
    assert re.search(r'data-ckans="%s\|%s\|ours" aria-pressed="true"' % (A, EID), s["ours"]["panel"]) and "Saved: iska result system naapega" in s["ours"]["panel"]
    assert '"ans":"none"' in s["undo"]["post"][1] and "After-call" in rows(s["undo"]["line"])[A]         # (the same answer again takes it back)
    assert "Stop ads" in rows(s["fail"]["line"])[A] and 'aria-pressed="true"' not in s["fail"]["panel"] and len(s["fail"]["toast"]) == 1
    assert "Stop ads" not in rows(s["wrong"]["line"])[A] and "Halve ads" in rows(s["wrong"]["line"])[A]


def test_two_quick_answers_are_both_saved(rep):
    s = rep["two"]
    row = lambda k: rows(s[k]["line"])[A]
    assert s["sent"]["post"] == 1 and "After-call" not in row("sent") and "Stop ads" not in row("sent")      # (both show at once …)
    assert s["next"]["post"] == 2 and "Stop ads" not in row("next")                                          # (… the second waits for the first)
    assert [m["line"] for m in s["both"]["srv"]] == [EID, "stop:DE.JP"] and row("both") == row("sent") and s["both"]["toast"] == 0
    assert [m["line"] for m in s["refused"]["srv"]] == [EID] and s["refused"]["toast"] == 1                  # (taking the first back was refused, the second was not)
    assert "After-call" not in row("refused") and "Stop ads" in row("refused")
    assert (s["sent"]["saving"], s["sent"]["saved"]) == (2, 0) and (s["both"]["saving"], s["both"]["saved"]) == (0, 2)      # (never "Saved" before it is)
    x = rep["limit"]                                                       # (no answer in 20 s: given up, and cancelled)
    assert x["ms"] == 20000 and x["with"] and x["cancelled"] and x["r"] == {"status": 0, "data": None} and not x["without"]


def test_an_answer_for_every_country_holds_for_each(rep):
    h = rep["allof"]
    assert h.count('data-ckans="%s|stop:*|ours" aria-pressed="true"' % A) == 1 and "stop:DE" not in h and "Small countries (12)" in h


def test_what_fell_in_plain_words(rep):
    line = lambda k: text(rep["words"][k]["line"])
    assert line("sess").startswith("🔧 Fix Returning users open the app 20% less since") and line("time").startswith("🔧 Fix Returning users spend 20% less time since")
    assert line("drop") == "🔧 Fix GA4 data stopped since 12 Nov" and line("adm") == "🔧 Fix AdMob data stopped since 12 Nov"
    t = text(rep["words"]["adm"]["panel"])
    assert "AdMob data — — " in t and "Next step: Is website ka AdMob connection dekho: is account ka data aana band hai." in t and "GA4 kholo" not in t


def test_a_new_country_is_named_and_a_cut_is_no_new_ad(rep):
    w = lambda k: (text(rep["words"][k]["line"]), text(rep["words"][k]["panel"]))
    l, t = w("newcc")
    assert re.fullmatch(r"⏸ Stop ads All countries except \S+ BR", l)
    assert "All countries except the new ones 40% forecast 45% $300" in t and re.search(r"All ads running now, without the new ones: 40% .* 45% with Organic \(forecast\)\. Just begun or just grown, too early to judge: \S+ BR \.", t)
    assert w("new4")[0] == "⏸ Stop ads All countries except 4 new ones" and w("every")[0] == "⏸ Stop ads All countries"
    assert re.fullmatch(r"⏸ Stop ads All countries except \S+ IN and 3 new ones", w("both")[0])
    l, t = w("cut")
    assert l == "⏳ Wait Ads were just cut, too early to judge" and "Ads money: ads were just cut, too early to judge." in t


def test_a_country_answered_before_stands_under_its_own_answer(rep):
    h = rep["mixed"]
    assert 'data-ckans="%s|stop:DE|ours" aria-pressed="false"' % A in h and 'data-ckans="%s|stop:JP|wrong" aria-pressed="true"' % A in h
    assert "stop:DE.JP" not in h


def test_a_file_that_is_not_there_is_said(rep):
    assert "Is app ka check abhi nahi mila." in rep["missing"]["a"] and "Try again" in rep["missing"]["a"]
    assert "with no data" in rep["missing"]["b"]
    assert rep["noindex"] == ""                                            # (Review without the lines, nothing broken)


def test_new_data_reads_the_lines_and_an_open_answer_again_once(rep):
    assert rep["fresh"]["same"] == []
    assert sorted(rep["fresh"]["net"]) == ["GET /api/checks", "check_%s.json.gz" % B, "check_index.json.gz"]


def test_rupees(rep):
    t = text(rep["inr"])
    assert "₹7,200 a day ₹1,440 a day" in t and "$" not in t


def test_the_module_is_wired_into_both_pages(src):
    assert src.count("${CK.hub(name)}") == 1 and src.count('<div id="ck-rv"></div>') == 1 and src.count("CK.review();") == 2
    assert "n!==bans&&n!==lines&&n!==toast" in src                        # (Review Studio keeps the lines above its own cards)
