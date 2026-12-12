"""🔀 Company picker without a reload (D22 · check C-U5), in a real browser. The engine's mock build is company A ("Partner A", /);
company B ("Partner B", /t/partner-b/) is the same build with other app names, app ids and account and every fractional value ×3,
so anything of A left on B's screen shows; All companies (/t/all/) joins the two. Made-up /api/* answers (*.example.test); headless
Chrome opens tests/company_switch_check.js, which loads the dashboard in a same-origin iframe per case, picks companies in the top
bar's picker the way a tap does and reports. Checked (C-U5):
  - one page load the whole time (the same document; the server sends the page once): A → B → All companies → B → A on different
    tabs and apps; while the new company loads, the top bar and the picker stay with one short "<company> ka data load ho raha
    hai…" line (no "Your dashboard is loading" page);
  - the same tab after each pick; an open app the new company does not have → that tab's All apps; the address names the company
    and the tab; Back / Forward walk the companies on their tabs, a refresh opens the same company and tab;
  - each company's screen after a pick is the one a fresh load of its address draws, and holds no app name of the company before
    it — also when that company's data arrives after the pick (it writes nothing);
  - All companies: an open app shows its company in the picker, the list shows "All companies"; "All companies" picked with an
    app open = All's list, in the same page.
And (D23, check C-U6) the design guard of tests/design_guard.js over All companies at 375 and 1470 px — each All-apps tab, one
app's tabs, each left-nav page (Alerts too), each drill screen a tap opens (Date-wise, an ad unit's Report card, 📡 Bid
requests, Countries), every fold open — with A's Connect logins from the Accounts test's long example data. The companies'
account ids are real-format ones (the mock build's "pub-mock" swapped), so a raw account id fails. All
draws no row here that opens a panel (the one-company test opens Review's full card; app drawers, and what the mock has no
data for, are checked on a copy of live data before a push: _work/tools/d23_scan).
Nothing leaves this Mac. Skipped where Chrome is missing."""

import gzip
import hashlib
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import threading
import time
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_accounts_ui import CHROME, CN_MATCH, CN_REASONS, IDS, PUB_A, PUB_B, REG, TYPES, USERS, cn_rows, eff_off, swap_pub

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A, B = "partner-a", "partner-b"
SWAP = [("Puzzle Blast", "Rocket Racer"), ("Photo Editor Pro", "Chess Master"), ("app~puzzle", "app~rocket"), ("app~photo", "app~chess"),
        (PUB_A, PUB_B)]   # company B: the mock build's names, ids and account swapped (and its fractional values ×3)
NAMES_A, NAMES_B = sorted(["Puzzle Blast", "Photo Editor Pro"]), sorted(["Rocket Racer", "Chess Master"])
BASES = [{"id": "all", "name": "All companies", "base": "/t/all"}, {"id": A, "name": "Partner A", "base": ""},
         {"id": B, "name": "Partner B", "base": "/t/" + B}]


def to_b(x):
    if isinstance(x, dict):
        return {to_b(k): to_b(v) for k, v in x.items()}
    if isinstance(x, list):
        return [to_b(v) for v in x]
    if isinstance(x, str):
        for a, b in SWAP:
            x = x.replace(a, b)
        return x
    if isinstance(x, float):
        return round(x * 3, 6)
    return x


def make_b(site_a, site_b):
    shutil.copytree(site_a, site_b)
    n = 0
    for d, _, fs in os.walk(site_b):
        for fn in fs:
            p = os.path.join(d, fn)
            if fn.endswith(".json.gz"):
                o = to_b(json.loads(gzip.decompress(open(p, "rb").read())))   # (read first: open(p, "w") empties the file)
                open(p, "wb").write(gzip.compress(json.dumps(o).encode()))
                n += 1
            elif fn.endswith(".json"):
                o = to_b(json.load(open(p, encoding="utf-8")))
                open(p, "w", encoding="utf-8").write(json.dumps(o))
                n += 1
    return n


def api(method, path, query=None):
    view = {"sections": IDS, "sec": [s["id"] for s in REG["sections"] if s.get("keys")], "tabs_off": []}
    if method == "GET" and path == "/api/me":
        return 200, {"email": "owner@example.test", "role": "owner", "tenant": None, "ro": False, "admin": True, "admin_api": True,
                     "locked": False, "stores": True, **view, "bases": BASES}
    if method == "GET" and path == "/api/config/status":
        return 200, {"server_save": True, "admin": True}
    if method == "GET" and path == "/api/admin/users":   # (Accounts & Apps draws its partners and Connect once these two come)
        return 200, {"users": USERS}
    if method == "GET" and path == "/api/admin/seats":
        return 200, {"used": 46, "limit": 50, "warn": True}
    if method == "GET" and path == "/api/connect/list":   # D23 (C-U6): A's logins = the Accounts test's long example data, B none
        tid = ((query or {}).get("tenant") or [A])[0]
        a = tid == A
        return 200, {"ok": True, "tenant": tid, "accounts": [PUB_A if a else PUB_B],
                     "products": [{"id": k, "label": v["label"]} for k, v in REG["connect"].items()], "connections": cn_rows(A, "owner") if a else [],
                     "match": CN_MATCH if a else {"apps": [], "hints": [], "partial": False}, "reasons": CN_REASONS}
    if method == "GET" and path == "/api/admin/tenants":
        return 200, {"tenants": [{"id": t, "name": n, "host": h, "off": [], "eff_off": eff_off(set()), "accounts": [pub], "locked": False,
                                  "access": {"state": "ok", "at": "2026-12-04T09:00:00Z"}}
                                 for t, n, h, pub in ((A, "Partner A", "a.example.test", PUB_A), (B, "Partner B", "b.example.test", PUB_B))],
                     "sections": [{"id": s["id"], "label": s["label"], "needs": s["needs"]} for s in REG["sections"]],
                     "zone": "example.test"}   # (D25: the owner host's domain — the Add partner box shows it and adds it)
    return 404, {"ok": False, "error": "not_found"}


def serve(site_a, site_b, log, dash):
    check_js = open(os.path.join(ROOT, "tests", "company_switch_check.js"), "rb").read()
    dg_js = open(os.path.join(ROOT, "tests", "design_guard.js"), "rb").read()   # the shared design guard (C-U6)
    loads, got, release = {}, threading.Event(), threading.Event()
    case_of = lambda h: (re.search(r"(?:^|;\s*)cu5=([^;]*)", h.headers.get("Cookie") or "") or [None, ""])[1]

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"   # as the live site (HTTP/2): Chrome revalidates an HTTP/1.0 answer never, so a 304 could not show

        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json; charset=utf-8", hdr=None):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (hdr or {"Cache-Control": "no-store"}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def route(self, method):
            u = urlsplit(self.path)
            case = case_of(self)
            if u.path == "/__count":
                return self.send(200, {"loads": loads.get(parse_qs(u.query)["case"][0], 0)})
            if u.path == "/__wait":   # the in-flight case: A's data request is in the server's hand
                return self.send(200, {"got": got.wait(20)})
            if u.path == "/__release":
                log.append("release")
                release.set()
                return self.send(200, {"ok": True})
            if u.path == "/__cu5.html":
                return self.send(200, b'<!doctype html><meta charset="utf-8"><body><script src="/__dg.js"></script><script src="/__cu5.js"></script>', TYPES[".html"])
            if u.path == "/__nap":
                time.sleep(0.2)
                return self.send(200, b"", "text/plain")
            if u.path == "/__cu5.js":
                return self.send(200, check_js, TYPES[".js"])
            if u.path == "/__dg.js":
                return self.send(200, dg_js, TYPES[".js"])
            if u.path.startswith("/api/"):
                if method == "POST":
                    self.rfile.read(int(self.headers.get("Content-Length") or 0))
                return self.send(*api(method, u.path, parse_qs(u.query)))
            if u.path.endswith("/") or u.path.endswith("index.html"):
                loads[case] = loads.get(case, 0) + 1
            m = re.match(r"^/t/([a-z0-9-]+)(/.*)$", u.path)
            rel = (m.group(2) if m else u.path).lstrip("/") or "index.html"
            site = site_b if m and m.group(1) == B else site_a
            if case == "inflight" and rel == ("dashboard_new.json.gz" if site is site_a else "dashboard.json.gz"):   # (the root company comes in two parts)
                if site is site_a and not got.is_set():   # A's data: held until B's screen is drawn (or 20 s, so a stuck page still ends)
                    log.append("a_req")
                    got.set()
                    log.append("a_sent" if release.wait(20) else "a_sent_timeout")
                elif site is site_b:
                    log.append("b_req")
            f = os.path.normpath(os.path.join(site, rel))
            if not f.startswith(site + os.sep) or not os.path.isfile(f):
                return self.send(404, b"not found", "text/plain")
            data = open(f, "rb").read()
            if rel in ("dashboard.json.gz", "dashboard_new.json.gz"):   # as the Worker serves it (ASSETS + tenant.js assetHeaders): private, no-cache + ETag, 304 when unchanged
                tag = '"%s"' % hashlib.md5(data).hexdigest()
                hdr = {"ETag": tag, "Cache-Control": "private, no-cache"}
                hit = self.headers.get("If-None-Match") == tag
                dash.append((case, "b" if site is site_b else "a", 304 if hit else 200, u.query))
                if hit:
                    self.send_response(304)
                    for k, v in hdr.items():
                        self.send_header(k, v)
                    self.end_headers()
                    return
                return self.send(200, data, TYPES[".gz"], hdr)
            self.send(200, data, TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

        def do_GET(self):
            self.route("GET")

        def do_HEAD(self):
            m = re.match(r"^/t/([a-z0-9-]+)(/.*)$", urlsplit(self.path).path)
            rel = (m.group(2) if m else urlsplit(self.path).path).lstrip("/") or "index.html"
            ok = os.path.isfile(os.path.join(site_b if m and m.group(1) == B else site_a, rel))
            self.send_response(200 if ok else 404)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            self.route("POST")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if CHROME is None:
        pytest.skip("Chrome is not installed")
    from admob_iq import build_static
    tmp = tmp_path_factory.mktemp("cu5")
    site_a, site_b = str(tmp / "site"), str(tmp / "site_b")
    build_static.build(out_dir=site_a, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    assert swap_pub(site_a, PUB_A) >= 2   # (D23) a real-format account id: a raw one on any screen fails the guard
    assert make_b(site_a, site_b) >= 2
    log, dash = [], []
    srv = serve(site_a, site_b, log, dash)
    prof = str(tmp / "chrome")
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                              "--window-size=1600,1000", "--virtual-time-budget=900000", "--js-flags=--expose-gc", "--dump-dom",
                              "http://127.0.0.1:%d/__cu5.html" % srv.server_port], capture_output=True, text=True, timeout=600)
    finally:
        srv.shutdown()
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'<pre id="cu5">(.*?)</pre>', out.stdout, re.S)
    assert m, "no report from the page: " + out.stderr[-1500:]
    rep = json.loads(html.unescape(m.group(1)))
    assert rep["errors"] == []
    for k, c in rep["cases"].items():
        assert c["errors"] == [] and c["pageErrors"] == [], (k, c["errors"], c["pageErrors"])
    return rep["cases"], log, dash


def same_page(ref, *states):
    return all(s["t0"] == ref["t0"] and s["doc"] == ref["doc"] for s in states)


def at(s, path, app, tab, pick):
    assert (s["path"], s["app"], s["pick"]) == (path, app, pick), s
    assert s["inHub"] and s["hashTab"] == s["tab"] and (s["hashKey"] == "all") == (not app), s   # the address: this view
    if tab:
        assert s["tab"] == tab, s


@pytest.mark.check("C-U5")
def test_a_to_b_to_all_and_back_is_one_page_load(run):
    c = run[0]["chain"]
    assert c["loads0"] == c["loads1"] == c["loads2"] == 1, "the page itself is fetched once until the refresh"
    assert same_page(c["a1"], c["h1"], c["b1"], c["b2"], c["h2"], c["all1"], c["allB"], c["allList"], c["allA"], c["allPickAll"], c["h4"],
                     c["b3"], c["h5"], c["a2"], c["back1"], c["back2"], c["fwd"]), "the same document after every pick, Back and Forward"
    assert len({s["gen"] for s in (c["a1"], c["b1"], c["all1"], c["b3"], c["a2"])}) == 5, "each pick runs the page's code afresh"
    assert c["refresh"]["t0"] != c["a1"]["t0"] and c["loads3"] == 2, "a refresh is a real load"


@pytest.mark.check("C-U5")
def test_the_top_bar_stays_while_the_new_company_loads(run):
    cases = run[0]
    for case, key, name in (("chain", "h1", "Partner B"), ("chain", "h2", "All companies"), ("chain", "h4", "Partner B"),
                            ("chain", "h5", "Partner A"), ("phone", "h", "Partner B"), ("ectitle", "h", "Partner B")):
        h = cases[case][key]
        assert h["boot"] == "⏳ " + name + " ka data load ho raha hai…", (case, key, h)
        assert h["pageLoader"] == [], "no 'Your dashboard is loading' page"
        assert h["pick"] == name and h["pickVis"] and h["hubOn"] and h["bar"] and h["barInert"], (case, key, h)
    c = cases["chain"]
    assert c["h1"]["names"]["A"] == [] and c["h4"]["names"]["A"] == [] and c["h5"]["names"]["B"] == [], "no app of the old company"
    e = cases["ectitle"]   # (review, 5 Dec: eCPM's one-app view on the list titles the page "eCPM · <app>" — outside an app view)
    assert e["a"]["title"].startswith("eCPM · ") and "Puzzle Blast" in e["a"]["title"], e["a"]["title"]
    assert e["h"]["names"]["A"] == [] and e["b"]["names"]["A"] == [] and "Puzzle Blast" not in e["b"]["title"], (e["h"]["names"], e["b"]["title"])
    assert e["loads"] == 1
    # the tab row, the picker and the bar's height do not move while the data is on its way (owner: "upar ki bar aur dropdown wahin
    # rahen"); the old company's own parts — the "x min ago" chip, an open app's name — are empty boxes, the app's name a loading line
    for case, key, before, in_app in (("chain", "h1", "a1", True), ("chain", "h2", "b2", True), ("chain", "h4", "allC", True),
                                      ("chain", "h5", "b3", False), ("phone", "h", "a", True), ("ectitle", "h", "a", False)):
        h, b = cases[case][key], cases[case][before]
        assert h["geo"] == b["geo"], (case, key, b["geo"], h["geo"])
        assert b["shown"]["fresh"] and not h["shown"]["fresh"] and h["shown"]["holdCss"], (case, key, h["shown"])
        # the title is a loading line in every view (it can name the old company's app outside an app view too), the $1 = ₹ rate is hidden
        assert b["shown"]["title"] and not h["shown"]["title"] and h["shown"]["skeleton"] and not h["shown"]["fxRate"], (case, key, h["shown"])
        assert h["shown"]["appName"] == (not in_app), (case, key, h["shown"])   # an open app's name: an empty box; the list's picker stays
    for case, key in (("chain", "b1"), ("chain", "all1"), ("chain", "b3"), ("chain", "a2"), ("phone", "b"), ("ectitle", "b")):
        assert not cases[case][key]["shown"]["holdCss"] and cases[case][key]["shown"]["fresh"], (case, key, "the new company's own bar, held parts let go")


@pytest.mark.check("C-U5")
def test_the_same_tab_and_the_app_only_where_the_company_has_it(run):
    cases = run[0]
    c = cases["chain"]
    at(c["a1"], "/", "Puzzle Blast", "revenue", "Partner A")
    at(c["b1"], "/t/partner-b/", "", "revenue", "Partner B")        # B has no Puzzle Blast: B's All apps, the same tab
    at(c["b2"], "/t/partner-b/", "Rocket Racer", "overview", "Partner B")
    at(c["all1"], "/t/all/", "", "overview", "All companies")      # an app open + All companies picked: All's list
    at(c["b3"], "/t/partner-b/", "", "revenue", "Partner B")
    at(c["a2"], "/", "", "revenue", "Partner A")                   # B's All apps on Revenue → A's All apps on Revenue
    p = cases["phone"]
    at(p["a"], "/", "Puzzle Blast", "overview", "Partner A")
    at(p["b"], "/t/partner-b/", "", "overview", "Partner B")
    assert same_page(p["a"], p["h"], p["b"]) and p["loads"] == 1, "the phone too: no reload"


@pytest.mark.check("C-U5")
def test_all_companies_picker_follows_the_open_app(run):
    c = run[0]["chain"]
    at(c["allB"], "/t/all/", "Rocket Racer", "overview", "Partner B")
    at(c["allList"], "/t/all/", "", None, "All companies")
    at(c["allA"], "/t/all/", "Puzzle Blast", "revenue", "Partner A")
    at(c["allPickAll"], "/t/all/", "", None, "All companies")
    assert c["allPickAll"]["sameInstance"], "All companies picked inside All: its list, no switch"
    assert c["all1"]["apps"] == sorted(NAMES_A + NAMES_B)


@pytest.mark.check("C-U5")
def test_back_forward_and_refresh_open_the_right_company_and_tab(run):
    c = run[0]["chain"]
    at(c["back1"], "/t/partner-b/", "", "revenue", "Partner B")
    at(c["back2"], "/t/all/", "Photo Editor Pro", "revenue", "Partner A")
    at(c["fwd"], "/t/partner-b/", "", "revenue", "Partner B")
    at(c["refresh"], "/t/partner-b/", "", "revenue", "Partner B")
    assert c["refresh"]["snap"] == c["b3"]["snap"], "the refreshed screen is the one the pick drew"


@pytest.mark.check("C-U5")
@pytest.mark.parametrize("k", ["b1", "all1", "b3", "a2"])
def test_a_picked_company_looks_like_a_fresh_load_and_holds_nothing_of_the_last(run, k):
    c = run[0]["chain"]
    s, f = c[k], c["fresh"][k]
    assert f is not None, "the fresh load of " + s["url"] + " never got ready"
    assert (f["path"], f["app"], f["tab"], f["pick"]) == (s["path"], s["app"], s["tab"], s["pick"])
    a, b = s["snap"], f["snap"]
    if a != b:
        i = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
        pytest.fail("after the pick vs a fresh load of %s, first difference at %d:\n  pick:  %s\n  fresh: %s" % (s["url"], i, a[max(0, i - 200):i + 200], b[max(0, i - 200):i + 200]))
    own, other = {"b1": (NAMES_B, "A"), "b3": (NAMES_B, "A"), "a2": (NAMES_A, "B"), "all1": (NAMES_A + NAMES_B, None)}[k]
    assert s["apps"] == sorted(own)
    if other:
        assert s["names"][other] == [], s["names"]


@pytest.mark.check("C-U5")
def test_the_old_company_load_still_on_its_way_writes_nothing(run):
    cases, log, _ = run
    c = cases["inflight"]
    assert c["waited"] == {"got": True} and c["drawn"] is True and c["release"] == {"ok": True}
    assert log == ["a_req", "b_req", "release", "a_sent"], "A's data came after B's screen was drawn"
    s = c["after"]
    assert (s["path"], s["app"], s["tab"], s["pick"]) == ("/t/partner-b/", "", "overview", "Partner B")
    assert s["apps"] == NAMES_B and s["names"]["A"] == [] and s["names"]["B"], s["names"]
    assert s["t0"] == c["t0"] and c["loads"] == 1


@pytest.mark.check("C-U5")
def test_a_company_picked_again_does_not_download_its_data_again(run):
    """(5 Dec 2026: a company switch was slow) Every pick downloaded the company's whole dashboard.json.gz again (a ?t=
    cache-buster + no-store; a big company's file took seconds a switch). The file is now asked
    for without a buster and revalidated: the server here answers like the Worker (private, no-cache + ETag, 304 while
    unchanged), so each company's file comes once and every later pick of it (that company again, All, Back, a refresh) is a
    304 with nothing downloaded."""
    d = run[2]
    assert all(q == "" for _, _, _, q in d), d   # no cache-buster: one address per file, so the browser keeps it
    for site in ("a", "b"):
        codes = [code for _, s, code, _ in d if s == site]
        assert len(codes) >= 3 and codes[0] == 200 and set(codes[1:]) == {304}, (site, d)


@pytest.mark.check("C-U5")
def test_no_inline_handler_reaches_a_window_name_the_app_redefines(run):
    c = run[0]["chain"]
    assert c["handlerNames"] > 100 and c["clash"] == [], c["clash"]


def _parts():
    s = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    return s, re.search(r'<template id="iqapp"><script>([\s\S]*?)</script></template>\n<script id="iqshell">([\s\S]*?)</script>\n</body>', s)


@pytest.mark.check("C-U5")
def test_the_page_runs_as_one_app_instance_started_by_the_shell():
    s, m = _parts()
    assert m and s.count("<script") == 3, "the app inside <template id=iqapp>, the shell right after it, last in <body>"
    head = s[:s.index("</head>")]   # + one line in <head> (8 Dec 2026): a reload in the same tab skips the splash, nothing else
    assert head.count("<script") == 1 and "<script>try{if(sessionStorage.getItem('iq-sp'))document.documentElement.classList.add('nosp');else sessionStorage.setItem('iq-sp','1')}catch(e){}</script>" in head
    for k in ("W.setTimeout=", "W.setInterval=", "W.requestAnimationFrame=", "W.fetch=", "['json','text','arrayBuffer','blob','formData']",
              "FontFaceSet", "Clipboard", "['MutationObserver','ResizeObserver','IntersectionObserver','PerformanceObserver']", "W.__iqGo=", "'popstate'"):
        assert k in m.group(2), k


@pytest.mark.check("C-U5")
def test_the_old_instance_leaves_nothing_on_the_window_or_the_prototypes(run):
    c = run[0]["chain"]
    # A's scroll layer had wrapped window.scrollTo and HTMLElement.prototype.focus: after the switch they are the browser's own again,
    # wrapped by B's layer (a wrapper left behind kept A's whole page alive — its data too — and made B's layer undo B's own scrolls)
    assert c["own"] == {"aScroll": False, "aFocus": False, "bScroll": True, "bFocus": True, "counted": True}, c["own"]
    for k in ("a1", "b1", "b2", "all1", "b3", "a2", "back1", "back2", "fwd", "refresh"):
        assert c[k]["fx"], (k, "the ₹ month-rate helpers (kR, fxM …) and show on the window are the open company's")


@pytest.mark.check("C-U5")
def test_a_back_onto_another_company_saves_the_view_under_its_own_company(run):
    c = run[0]["backsave"]
    assert c["a"]["range"] != "7d" and c["b"]["range"] == "7d", (c["a"]["range"], c["b"]["range"])
    # Back from B to A: A opens as A was left; B's "7 days" is B's own (on a Back the address changes before the leaving view is saved)
    assert c["back"]["path"] == "/" and c["back"]["range"] == c["a"]["range"], c["back"]
    assert c["saved"]["a"]["range"] == c["a"]["range"] and c["saved"]["b"]["range"] == "7d", c["saved"]
    assert c["loads"] == 1 and c["errors"] == [] and c["pageErrors"] == [], c


@pytest.mark.check("C-U5")
def test_a_page_name_read_through_the_window_is_put_there_by_the_page():
    # the page's code runs inside one function: `globalThis.kR` / `window.show` reach a page name only when the page puts it on the
    # window (a module that keeps its own local kR / show reads the page's this way; D22 lost five modules' ₹ month rates until it did)
    app = _parts()[1].group(1)
    names = {m.group(1) or m.group(2) for m in re.finditer(r"^(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)|^(?:const|let|var|class)\s+([A-Za-z_$][\w$]*)", app, re.M)}
    put = {m.group(1) for m in re.finditer(r"\b(?:window|globalThis|self)\.([A-Za-z_$][\w$]*)\s*=(?!=)", app)}
    for m in re.finditer(r"Object\.assign\(\s*(?:window|globalThis)\s*,\s*\{([^}]*)\}\s*\)", app):
        put |= {x.split(":")[0].strip() for x in m.group(1).split(",") if x.strip()}
    read = {m.group(1) or m.group(3) for m in re.finditer(r"\b(?:window|globalThis|self)\.([A-Za-z_$][\w$]*)|\b(?:window|globalThis|self)\[\s*(['\"])([A-Za-z_$][\w$]*)\2\s*\]", app)}
    assert len(names) > 1000 and {"kR", "fxM", "show"} <= read & put
    assert sorted((read & names) - put) == []


# a callback of these would still run after a company switch (the shell holds timers, frames, fetch and its bodies, observers,
# fonts.ready, the clipboard and listeners on the window / document): the old company's work could land under the new one
ASYNC_NOT_HELD = ["XMLHttpRequest", "WebSocket", "EventSource", "requestIdleCallback", "MessageChannel", "postMessage", "Worker(",
                  "createImageBitmap", "indexedDB", "scheduler.", "BroadcastChannel", "setImmediate", "getReader(", "FileReader"]


@pytest.mark.check("C-U5")
def test_the_app_uses_no_async_api_the_shell_does_not_hold():
    app = _parts()[1].group(1)
    assert [k for k in ASYNC_NOT_HELD if k in app] == []
    assert app.count(".decode(") == app.count("new TextDecoder().decode(")   # (no img.decode(): TextDecoder only)


def test_the_old_company_is_gone_from_memory_after_a_switch(run):
    """D22: once the new company is on screen nothing keeps the old one's data or code alive. 4 Dec: the shell's snapshot of the
    window, taken as the new company started, still held the old company's window.__iqEval, so its whole data stayed in memory
    until the next switch."""
    c = run[0]["gc"]
    assert c["aFreed"] == [True, True], c      # A's data and code, with B on screen
    assert c["bFreed"] == [True, True], c      # B's, with All companies on screen
    assert c["loads"] == 1, c                  # one page load the whole time


@pytest.mark.check("C-U6")
def test_design_guard_on_all_companies(run):
    """D23: the design guard (tests/design_guard.js) over All companies — A and B joined in the page — at 375 and 1470 px: each
    All-apps tab, one app's tabs, each left-nav page (Alerts too), each drill screen a tap opens, every fold open (no row here
    opens a panel)"""
    cases, _, _ = run
    for k in ("guard_all", "guard_all_w"):
        c = cases[k]
        assert c["allN"] == 2 and c["apps"] == sorted(NAMES_A + NAMES_B), (k, c["allN"], c["apps"])
        assert c["kyaMila"] >= 7, (k, c["kyaMila"])   # A's logins' "Kya mila" lines, on All's Accounts & Apps
        S = c["screens"]
        assert len(S) >= 20 and {"page/alerts", "drill/datewise", "drill/datewise-app", "drill/reportcard", "drill/bidreq", "drill/countries"} <= set(S), (k, sorted(S))
        assert [p for p in S if p.endswith(" · panel")] == [], (k, sorted(S))   # (as the docstring says: no row here opens a panel)
        bad = {p: {r: v for r, v in x.items() if v} for p, x in S.items() if any(x.values())}
        assert bad == {}, (k, bad)
        # (D24, C-U7) Accounts & Apps tab by tab (this mock has no $ rate table: Partners · AdMob accounts — D27: no 👥 Users tab, a
        # partner's users are inside its row): the tab it opened on is "page/settings", the other one its own entry
        walked = [p.split(" · ", 1)[1] for p in S if p.startswith("page/settings · ")]
        assert len(walked) == 1 and set(walked) < {"partners", "accounts"}, (k, walked)


@pytest.mark.check("C-U7")
def test_the_open_accounts_tab_stays_across_a_switch_all_companies_and_a_refresh(run):
    """(D24) Accounts & Apps in tabs: the tab the owner opened (AdMob accounts) stays when another company is picked, on All
    companies, back on the first company and after a refresh — the page script starts again each time, so this browser remembers it."""
    c = run[0]["aatab"]
    assert c["start"]["on"] == "partners" and (c["tapped"]["on"], c["tapped"]["sel"], c["tapped"]["parts"]) == ("accounts", ["accounts"], ["accounts"]), c
    for k, path in (("b", "/t/partner-b/"), ("all", "/t/all/"), ("a", "/"), ("reload", "/")):
        assert (c[k]["path"], c[k]["on"], c[k]["sel"], c[k]["parts"]) == (path, "accounts", ["accounts"], ["accounts"]), (k, c[k])
    for k in ("start", "tapped", "b", "all", "a", "reload"):   # each tab's count = its part's, on screen (All companies: its own)
        assert all(a == n and v == bool(n) for a, n, v in c[k]["counts"].values()), (k, c[k]["counts"])
    assert any(n for _, n, _ in c["all"]["counts"].values()), c["all"]["counts"]

