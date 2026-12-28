"""🔔 the lines over the page in the top bar (D29 · check C-U14) and the HELSY Reports splash while the dashboard opens (D30 · check
C-U15), in a real browser. The engine's mock build is company A (/), a renamed copy company B (/t/partner-b/), All companies
(/t/all/) joins the two; made-up /api/* answers per case — the owner (seats line on), a partner's admin and viewer, a locked partner,
data that fails to load, data that comes 3.5 s late. Headless Chrome opens tests/bell_splash_check.js, which loads the dashboard in
a same-origin iframe per case and reports. Three runs: the virtual clock (the 🔔, a company switch), the real clock (every splash time
and place: on the virtual clock a later iframe's CSS clock stands still, and so does the clock of a download that is still open) and
reduced motion (--force-prefers-reduced-motion). Checked:
  C-U14 — no line over the page but the page's own state (SAMPLE DATA / nothing yet); every other line in the 🔔's panel, the same
  words (a red part not updating, the amber data check with its app button and "Dekh liya ✓", the seats line, All companies' lines);
  the 🔔 on the first line at the right at 375 / 1000 / 1470, nothing outside the window; the red count = the lines this device has
  not seen (a line = its company + its words without the numbers), 0 once opened, back for a new line, kept over a reload; the panel
  closes by a tap outside, Esc and the 🔔, the page never moves; an app button opens its day (the panel goes); "Dekh liya ✓" takes
  the line away into the Warning history; a refresh redraws the panel and the count; no line → no count + "No notifications"; the
  bottom / left 🔔 Alerts count as before; the design guard (tests/design_guard.js, C-U6) over the open panel and the top bar; a
  company switch (D22) keeps the 🔔's box (inert, no count) until the new company's screen, whose count is its own.
  C-U15 — the splash is the body's first node, up before any code (an iframe without scripts shows it, and its own CSS ends it by
  2 s); on every page (owner root / a company / All, partner admin / viewer, the lock page, a failed load) it goes once the first
  screen (or the lock / error note) is in: never before ~1 s, never after ~2 s; late data → the old loader after it; never on a
  company switch, nor on a reload in the same tab (8 Dec 2026, native feel: a fresh tab / a login only); then taps, scroll
  and focus reach the page; centred at 375 / 1000 / 1470, "HELSY Reports" in full; reduced motion:
  no animation.
Nothing leaves this Mac: Chrome resolves 127.0.0.1 only and runs on a throw-away profile. Skipped where Chrome is missing."""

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

from tests.test_accounts_ui import CHROME, IDS, PUB_A, REG, TYPES, swap_pub
from tests.test_company_switch import A, B, api as owner_api, make_b

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "frontend", "index.html")
PARTNER = ("admin", "viewer", "lock")


def me(case):
    view = {"sections": IDS, "sec": [s["id"] for s in REG["sections"] if s.get("keys")], "tabs_off": []}
    viewer, lock = case.startswith("viewer"), case.startswith("lock")
    return {"email": ("viewer" if viewer else "admin") + "@example.test", "role": "partner_viewer" if viewer else "partner_admin",
            "tenant": {"id": A, "name": "Partner A"}, "ro": True, "admin": False, "admin_api": False, "locked": lock, **view,
            **({"run": {"lines": ["Abhi tak koi run nahi chala.", "Agla run: 15:30 IST (har ghante :30 IST pe)"]}} if lock else {})}


def answer(case, method, path, query):
    if not case.startswith(PARTNER):
        return owner_api(method, path, query)
    if path == "/api/me":
        return 200, me(case)
    if path == "/api/config/status":
        return 200, {"server_save": True, "admin": False}
    if path.startswith("/api/admin/"):
        return 403, {"ok": False, "error": "admin_only"}
    return 404, {"ok": False, "error": "not_found"}


def serve(site_a, site_b, done):
    check_js = open(os.path.join(ROOT, "tests", "bell_splash_check.js"), "rb").read()
    dg_js = open(os.path.join(ROOT, "tests", "design_guard.js"), "rb").read()
    case_of = lambda h: (re.search(r"(?:^|;\s*)bs=([^;]*)", h.headers.get("Cookie") or "") or [None, ""])[1]

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def route(self, method):
            u, case = urlsplit(self.path), case_of(self)
            if u.path == "/__bs.html":   # the real-clock run holds the outer page's load (an image) until the check is done
                hold = b'<img src="/__hold" alt="">' if parse_qs(u.query).get("m") == ["rt"] else b""
                return self.send(200, b'<!doctype html><meta charset="utf-8"><body>' + hold
                                 + b'<script src="/__dg.js"></script><script src="/__bs.js"></script>', TYPES[".html"])
            if u.path == "/__bs.js":
                return self.send(200, check_js, TYPES[".js"])
            if u.path == "/__dg.js":
                return self.send(200, dg_js, TYPES[".js"])
            if u.path == "/__hold":
                done.wait(590)   # (the run's own limit is 600 s: the page is never dumped before its report is in)
                return self.send(204, b"", "text/plain")
            if u.path == "/__done":
                done.set()
                return self.send(200, {"ok": True})
            if u.path.startswith("/api/"):
                if method == "POST":
                    self.rfile.read(int(self.headers.get("Content-Length") or 0))
                return self.send(*answer(case, method, u.path, parse_qs(u.query)))
            m = re.match(r"^/t/([a-z0-9-]+)(/.*)$", u.path)
            rel = (m.group(2) if m else u.path).lstrip("/") or "index.html"
            site = site_b if m and m.group(1) == B else site_a
            if case.startswith("fail") and rel.startswith("dashboard"):
                return self.send(500, b"server error", "text/plain")
            if case.startswith("lock") and rel.endswith((".json", ".json.gz")):
                return self.send(403, {"ok": False, "error": "locked"})   # a locked partner's data: refused (the Worker's gate)
            if case.startswith("rt_slow") and rel in ("dashboard.json.gz", "dashboard_new.json.gz"):
                time.sleep(3.5)                                          # late data: the splash must not wait for it
            f = os.path.normpath(os.path.join(site, rel))
            if not f.startswith(site + os.sep) or not os.path.isfile(f):
                return self.send(404, b"not found", "text/plain")
            self.send(200, open(f, "rb").read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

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
def sites(tmp_path_factory):
    if CHROME is None:
        pytest.skip("Chrome is not installed")
    from admob_iq import build_static
    tmp = tmp_path_factory.mktemp("bs")
    site_a, site_b = str(tmp / "site"), str(tmp / "site_b")
    build_static.build(out_dir=site_a, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    assert swap_pub(site_a, PUB_A) >= 2
    assert make_b(site_a, site_b) >= 2
    return tmp, site_a, site_b


def chrome(sites, mode, extra=("--force-prefers-no-reduced-motion",)):   # (a machine set to "Reduce motion" must not decide what is checked)
    tmp, site_a, site_b = sites
    done = threading.Event()
    srv = serve(site_a, site_b, done)
    prof = str(tmp / ("chrome_" + mode))
    clock = [] if mode == "rt" else ["--virtual-time-budget=900000"]
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                              "--window-size=1600,1000", *clock, *extra, "--dump-dom",
                              "http://127.0.0.1:%d/__bs.html?m=%s" % (srv.server_port, mode)], capture_output=True, text=True, timeout=600)
    finally:
        done.set()
        srv.shutdown()
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'<pre id="bs">(.*?)</pre>', out.stdout, re.S)
    assert m, "no report from the page: " + out.stderr[-1500:]
    rep = json.loads(html.unescape(m.group(1)))
    assert rep["errors"] == [], rep["errors"]
    for k, c in rep["cases"].items():
        assert c["errors"] == [] and c["pageErrors"] == [], (k, c["errors"], c["pageErrors"])
    return rep["cases"]


@pytest.fixture(scope="module")
def vt(sites):
    return chrome(sites, "vt")


@pytest.fixture(scope="module")
def rt(sites):
    return chrome(sites, "rt")


@pytest.fixture(scope="module")
def rm(sites):
    return chrome(sites, "rm", ["--force-prefers-reduced-motion"])


SHOWN = ("own_375", "own_1000", "own_1470", "ownb_375", "all_1470", "admin_375", "viewer_1470")   # a drawn dashboard, each a 🔔
RT_SHOWN = ("rt_own_375", "rt_fast_1000", "rt_own_1470", "rt_ownb_375", "rt_all_1470", "admin_rt_375", "viewer_rt_1470")   # the same, real clock
WIDE = ("wide_1004", "wide_1012", "wide_1020", "wide_1080")   # the top bar's controls on two or three lines
w = lambda s: re.sub(r"[\s—:]", "", s)   # a line's words: the 🔔 row drops only the " — " / ": " between its name and the rest
over = lambda a, b: a["l"] < b["r"] and b["l"] < a["r"] and a["t"] < b["b"] and b["t"] < a["b"]   # two boxes overlap


# ---------------------------------------------------------------- C-U14: the 🔔
@pytest.mark.check("C-U14")
def test_no_line_over_the_page_but_its_own_state(vt):
    for k in SHOWN:
        c = vt[k]
        assert all(x.startswith(("banner demo | 🧪 SAMPLE DATA", "banner empty | ⏳ Abhi koi data nahi aaya")) for x in c["page0"] + c["page1"]), (k, c["page0"], c["page1"])
    for k in ("own_375", "own_1000", "own_1470"):   # (the mock build is sample data: its line stays on the page; a real build has none)
        assert vt[k]["page0"] and vt[k]["page1"] == [], (k, vt[k]["page0"], vt[k]["page1"])


@pytest.mark.check("C-U14")
def test_every_line_is_in_the_bell_in_the_same_words(vt):
    for k in SHOWN:
        c = vt[k]
        for want, got in ((c["want0"], c["start"]), (c["want1"], c["lines"])):
            assert [w(x) for x in want] == [w(r["raw"]) for r in got["rows"]], (k, want, [r["raw"] for r in got["rows"]])
    c = vt["own_375"]
    rows = c["lines"]["rows"]
    assert [(r["cls"], r["ic"], r["t"]) for r in rows] == [("banner fault", "⚠️", "Build problem"), ("banner dcheck", "🔎", "Data check: Breakeven"),
                                                         ("banner dcheck", "⚠️", "Cloudflare login seats")], rows
    assert "roi (robot me error)" in rows[0]["raw"] and "Dekh liya ✓" in rows[1]["raw"] and "46 / 50" in rows[2]["raw"], rows
    assert vt["all_1470"]["start"]["rows"], "All companies: its lines in the 🔔"
    assert len(vt["ownb_375"]["start"]["rows"]) == 1 and "Cloudflare login seats" in vt["ownb_375"]["start"]["rows"][0]["raw"]
    c = vt["own_1000"]   # a section that failed to load: its line too, in the 🔔 and not on the page
    assert any(r["cls"] == "banner fault" and r["t"].startswith("Ye section load nahi ho paya") and "roi" in r["raw"] for r in c["lines"]["rows"]), c["lines"]["rows"]
    assert c["page1"] == [], c["page1"]


@pytest.mark.check("C-U14")
def test_the_bell_sits_on_the_first_line_at_the_right_nothing_outside(vt):
    for k in SHOWN:
        c = vt[k]
        for g in (c["geo1"], c["geoOpen"]):
            b, vw = g["bell"], g["vw"]
            assert c["start"]["shown"] and b["l"] >= 0 and b["t"] >= 0 and b["r"] <= vw, (k, g)
            if vw <= 1000:   # a phone / tablet: the first line, after the time + IST
                assert abs((b["t"] + b["b"]) / 2 - (g["h1"]["t"] + g["h1"]["b"]) / 2) <= 10 and b["l"] >= g["h1"]["r"], (k, "on the first line", g)
            else:            # a wider screen: the top bar's right end, above the tab row (its controls may take two lines there)
                assert b["t"] >= g["tb"]["t"] and (g["hub"] is None or b["b"] <= g["hub"]["t"]) and b["l"] >= g["h1"]["r"], (k, "top right", g)
            assert vw - b["r"] <= (16 if vw <= 760 else 30), (k, "at the right", g)
            if g["n"]:
                assert g["n"]["t"] >= 0 and g["n"]["r"] <= vw, (k, "the count is cut", g)
        p, g = c["geoOpen"]["pop"], c["geoOpen"]
        bot = g["bot"]["t"] if g["bot"] else g["vh"]
        assert p and p["l"] >= 0 and p["r"] <= g["vw"] and p["t"] >= g["bell"]["b"] and p["b"] <= bot, (k, g)
        if g["vw"] <= 760:
            assert p["l"] == 10 and p["r"] == g["vw"] - 10, (k, p)
    for k in SHOWN + WIDE:   # never over another part of the bar; above the tab row, never on its line (~1060–1100 px: it was, over the tabs)
        g = vt[k]["geo1"]
        b = g["bell"]
        assert vt[k]["start"]["shown"] and b["l"] >= 0 and b["r"] <= g["vw"] and vt[k]["geo1"]["vw"] - b["r"] <= 30, (k, g)
        assert [x["id"] for x in g["ctl"] if over(b, x)] == [], (k, "over another part of the bar", g)
        assert g["hub"] is None or b["b"] <= g["hub"]["t"], (k, "above the tab row", g)


@pytest.mark.check("C-U14")
def test_the_count_is_what_this_device_has_not_seen(vt):
    c = vt["own_375"]
    assert c["start"]["n"] == "1" and c["lines"]["n"] == "3" and c["lines"]["label"] == "Notifications, 3 new", (c["start"], c["lines"])
    o = c["opened"]
    assert o["open"] and o["n"] == "" and o["hd"] == "3 new" and o["exp"] == "true" and o["on"] and o["label"] == "Notifications", o
    assert c["refreshOpen"]["n"] == "" and c["closedEsc"]["n"] == "" and c["refreshSeen"]["n"] == "", "seen stays seen"
    assert c["digits"]["n"] == "" and c["keySame"] is True, "a changed number is not a new line"
    assert c["newLine"]["n"] == "1" and c["reopen"]["n"] == "" and c["reopen"]["hd"] == "1 new", (c["newLine"], c["reopen"])
    assert c["reload"]["n"] == "" and c["reload"]["shown"], "kept on this device over a reload"
    # a line is its words, the numbers left out (plan C-U14): nothing else in its key
    assert c["store"] and all(not re.search(r"\d", k) for k in c["store"]) and any(k.startswith("⚠️ Cloudflare login seats") for k in c["store"]), c["store"]
    s2 = c["store2"]   # seen lines no longer shown: dropped 30 days after they were last there; a line still shown: today
    assert "gone line 31" not in s2 and s2.get("gone line 29") == c["ago29"], s2
    assert all(v == c["today"] for k, v in s2.items() if not k.startswith("gone line")), (c["today"], s2)
    s = vt["switch_1300"]   # the same words under company B: the line already seen on A (B's seats line)
    assert s["a"]["bell"]["n"] == "" and s["b"]["bell"]["n"] == "" and any("Cloudflare login seats" in r["raw"] for r in s["b"]["bell"]["rows"]), (s["a"]["bell"], s["b"]["bell"])


@pytest.mark.check("C-U14")
def test_the_panel_closes_by_a_tap_outside_esc_and_the_bell_and_the_page_stays(vt):
    c = vt["own_375"]
    for k in ("closedEsc", "closedOut", "closedBell"):
        assert not c[k]["open"] and not c[k]["scrim"] and c[k]["exp"] == "false" and not c[k]["on"], (k, c[k])
    assert c["y0"] > 0 and c["y0"] == c["geoOpen"]["y"] == c["yEsc"] == c["yOut"] == c["yBell"], (c["y0"], c["geoOpen"]["y"], c["yEsc"], c["yOut"], c["yBell"])
    assert c["focusPanel"] and c["focusBell"], "the focus goes into the panel and back to the 🔔 on Esc"
    for k in SHOWN:
        assert vt[k]["y0"] == vt[k]["geoOpen"]["y"] == vt[k]["yEsc"] and not vt[k]["closedEsc"]["open"], (k, vt[k]["y0"], vt[k]["yEsc"])


@pytest.mark.check("C-U14")
def test_data_check_app_and_dekh_liya_as_before(vt):
    c = vt["own_375"]
    assert c["goBtn"] and c["dcgo"] == ["app~x", "2026-07-20"] and not c["closedGo"]["open"], (c["dcgo"], c["closedGo"])
    s = c["seen"]
    assert s["after"]["open"] and len(s["after"]["rows"]) == s["before"] - 1 and not any("dcheck" in r["cls"] and "Data check" in r["t"] for r in s["after"]["rows"]), s
    assert s["stored"] and all(s["stored"]), "the check is in the Warning history as seen"


@pytest.mark.check("C-U14")
def test_a_refresh_redraws_the_panel_and_the_count(vt):
    c = vt["own_375"]
    assert len(c["refreshOpen"]["rows"]) == 3 and c["refreshOpen"]["open"], c["refreshOpen"]
    assert len(c["newLine"]["rows"]) == 3 and "gads spend" in c["newLine"]["rows"][0]["raw"], c["newLine"]["rows"]


@pytest.mark.check("C-U14")
def test_no_lines_no_count_and_no_notifications(vt, rt):
    for k in ("admin_375", "viewer_1470"):
        c = vt[k]
        assert c["start"]["shown"] and c["start"]["n"] == "" and c["start"]["label"] == "Notifications" and c["start"]["rows"] == [], (k, c["start"])
        assert c["opened"]["open"] and c["opened"]["none"] and c["opened"]["hd"] == "", (k, c["opened"])
    for k in ("lock_375", "fail_1470"):
        assert not rt[k]["bell"]["shown"], (k, "no 🔔 without a dashboard")


@pytest.mark.check("C-U14")
def test_the_alerts_button_and_its_count_as_before(vt):
    for k in SHOWN:
        for a in [vt[k]["alerts0"]] + ([vt[k]["alerts1"]] if "alerts1" in vt[k] else []):
            assert a["tab"] == a["n"] and a["side"] == a["n"], (k, a)


@pytest.mark.check("C-U14", "C-U6")
def test_the_design_guard_with_the_panel_open(vt):
    for k in SHOWN:
        for g in ("guardPop", "guardBar"):
            r = vt[k][g]
            assert r["ids"] == [] and r["dump"] == [] and r["noIcon"] == [] and r["wide"] == [], (k, g, r)


@pytest.mark.check("C-U14")
def test_a_company_switch_holds_the_bell(vt):
    s = vt["switch_1300"]
    h = s["held"]
    assert h["bell"] == s["a"]["geo"]["bell"] and h["inert"] and h["pe"] == "none" and h["n"] == "", h
    assert s["b"]["path"] == "/t/partner-b/" and s["b"]["bell"]["shown"] and not s["b"]["inert"] and s["b"]["pe"] == "auto", s["b"]


# ---------------------------------------------------------------- C-U15: the splash
@pytest.mark.check("C-U15")
def test_the_splash_is_in_the_page_before_any_code():
    s = open(PAGE, encoding="utf-8").read()
    m = re.search(r'<body>\n<div id="splash" aria-hidden="true">(.*?)</div>\n<div class="app">', s, re.S)
    assert m and "<script" not in m.group(1) and "<svg" in m.group(1) and 'HELSY <span>Reports</span>' in m.group(1), "the body's first node"
    assert "animation:spOut .4s ease 1.6s forwards" in s and "@keyframes spOut{to{opacity:0;visibility:hidden}}" in s, "its own end at 2 s"
    assert "['iqapp','iqshell','splash'].forEach" in s, "not in B0: a company switch never shows it"


@pytest.mark.check("C-U15")
def test_without_any_code_the_splash_shows_and_ends_itself_by_2_s(rt):
    for k in ("nojs_375", "nojs_1470"):
        c, S = rt[k], rt[k]["splash"]
        assert c["code"] == "undefined", "no code ran"
        assert S["first"] == 0 and S["clock"] == "anim" and S["geo"]["first"] and S["geo"]["top"], (k, S)
        assert 1550 <= S["fade"] <= 1800 and 1950 <= S["gone"] <= 2250 and S["out"] is None and not S["back"], (k, S)
        assert c["boot"], "the loader under it"


@pytest.mark.check("C-U15")
def test_the_splash_goes_once_the_first_screen_is_in_never_before_1_s_never_after_2_s(vt, rt):
    for k in RT_SHOWN + ("lock_375", "fail_1470"):   # the real clock: the screen / lock card / error note when it comes
        S = rt[k]["splash"]
        assert S["first"] == 0 and S["clock"] == "anim" and S["ready"] is not None, (k, S)
        assert 950 <= S["fade"] <= max(min(S["ready"], 1600), 1000) + 250, (k, "fades once the screen is in, not before ~1 s", S)
        assert S["gone"] <= 2250 and S["out"] is not None and S["out"] <= 2300 and not S["back"], (k, S)
    for k in SHOWN + ("switch_1300",):   # the virtual clock: up at the first sight, then out of the page for good
        S = vt[k]["splash"]
        assert S["first"] == 0 and S["out"] is not None and not S["back"], (k, S)
    # a reload in the same tab (8 Dec 2026, owner's native-feel plan: "no splash on a return" — the phone dropped the tab, a pull to
    # refresh): never drawn, out of the page on its usual time; a new tab / a login (a fresh session) has it as above
    S = rt["rt_own_375"]["splash2"]
    assert S["shown"] is False and S["out"] is not None and S["out"] <= 2300 and not S["back"], ("no splash on a reload in the same tab", S)
    assert all(rt[k]["splash"]["shown"] for k in RT_SHOWN), "the first open in a tab: drawn"
    # "while loading" itself: a first screen in well before the CSS's own 1.6 s, and the fade at once (not the CSS's own)
    early = {k: (rt[k]["splash"]["ready"], rt[k]["splash"]["fade"]) for k in RT_SHOWN}
    assert any(r <= 1150 and f <= 1250 for r, f in early.values()), ("no first screen before ~1.15 s: the early fade was not seen", early)


@pytest.mark.check("C-U15")
def test_lock_page_and_failed_load_end_the_splash_too(rt):
    assert rt["lock_375"]["lockCard"] and "Data not ready" in rt["lock_375"]["note"], rt["lock_375"]["note"]
    assert "load nahi ho paya" in rt["fail_1470"]["note"], rt["fail_1470"]["note"]
    for k in ("lock_375", "fail_1470"):
        assert rt[k]["splash"]["gone"] <= 2250, (k, rt[k]["splash"])


@pytest.mark.check("C-U15")
def test_on_the_real_clock_late_data_never_holds_the_splash(rt):
    s = rt["rt_slow_375"]["splash"]
    assert s["clock"] == "anim" and 1550 <= s["fade"] <= 1800 and s["gone"] <= 2250, ("late data: the splash ends on its own clock", s)
    assert s["boot"] and (s["ready"] is None or s["ready"] > s["gone"] + 800), ("late data: the old loader after the splash", s)
    assert rt["rt_slow_375"]["late"], "the data still came"


@pytest.mark.check("C-U15")
def test_no_splash_on_a_company_switch(vt, rt):
    s = vt["switch_1300"]
    assert not s["held"]["splash"] and not s["sawSplash"] and not s["b"]["splash"], s
    s = rt["switchsp_1300"]   # a switch while it is still up: it goes at once, out of the old body too
    assert s["spBefore"] and s["spAfter"] == {"parent": True, "inPage": False} and not s["spB"] and s["path"] == "/t/partner-b/", s


@pytest.mark.check("C-U15")
def test_after_the_splash_taps_scroll_and_focus_reach_the_page(vt, rt):
    for c in [vt[k] for k in SHOWN] + [rt[k] for k in RT_SHOWN]:
        a = c["after"]
        assert a["gone"] and a["tap"] and a["y"] > 0 and a["foc"], a
    for k in ("nojs_375", "nojs_1470"):   # no code at all: its CSS end alone lets a tap through
        assert rt[k]["through"], (k, "a tap still lands on the splash")


@pytest.mark.check("C-U15")
def test_the_splash_is_centred_and_says_helsy_reports_in_full(vt, rt):
    for k, c in [(k, rt[k]) for k in RT_SHOWN + ("rt_slow_375", "lock_375", "fail_1470", "nojs_375", "nojs_1470")]:
        g = c["splash"]["geo"]
        assert g["txt"] == "HELSY Reports" and g["z"] > 1000 and g["first"] and g["top"], (k, g)
        assert g["sp"] == {"l": 0, "t": 0, "r": g["vw"], "b": g["vh"]}, (k, "the whole window", g["sp"])
        for p in ("inn", "mk", "nm", "bar"):
            x = g[p]
            assert x["l"] >= 0 and x["r"] <= g["vw"] and x["t"] >= 0 and x["b"] <= g["vh"], (k, p, x)
            assert abs((x["l"] + x["r"]) / 2 - g["vw"] / 2) <= 1.5, (k, p, "centred", x)
        assert 0.3 <= (g["inn"]["t"] + g["inn"]["b"]) / 2 / g["vh"] <= 0.55, (k, g["inn"])


@pytest.mark.check("C-U15")
def test_reduced_motion_has_no_animation(rm):
    S = rm["rm_375"]["splash"]
    g = S["geo"]
    assert g["rm"], "--force-prefers-reduced-motion took"
    assert g["anim"]["inn"] == "none" and g["anim"]["bar"] == "none" and g["anim"]["outDur"] == "0.001s", g["anim"]
    assert S["gone"] - S["fade"] <= 30 and 950 <= S["fade"] and S["gone"] <= 2100, ("no fade: it goes at once", S)
