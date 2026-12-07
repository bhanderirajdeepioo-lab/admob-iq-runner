"""Touch scrub on every chart (SCRUB · owner, 8 Dec 2026: "Hold and Swipe touch pe number dikhe date pe … Every chart esa hi krna
he"). On a phone a finger held still on a chart, or moved sideways on it, scrubs: the page is held still and the chart's own
hover follows the finger, so the day under it shows its numbers; up / down still scrolls the page; the day stays after the lift
until a touch starts outside the chart.

Run for real in headless Chrome (390 x 844, touch events on, the real clock: the page's load waits for the report) on the engine's
mock build: tests/touch_scrub_check.js drives made-up touches on its real charts. Checked: a sideways swipe (nothing under 8 px, then held + the day under the finger, following it, kept
after the lift, gone on a touch outside), up / down first (never held, nothing shown), a hold (the day at 250 ms, then up / down held
too), a quick tap (no scrub), an icon (never a chart), a chart in a box that scrolls sideways (a sideways swipe scrolls the box, a
hold scrubs), a tooltip a tap pinned (lets go and follows). Structural: every chart module with a tap-pinned tooltip lets go on
'iqscrub'; a held finger never selects chart text. Nothing leaves this Mac: Chrome resolves 127.0.0.1 only, throw-away profile."""

import html
import http.server
import json
import os
import re
import shutil
import subprocess
import threading
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_accounts_ui import CHROME, TYPES
from tests.test_company_switch import api as owner_api

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "frontend", "index.html")


def page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


def serve(site, done):
    check = open(os.path.join(ROOT, "tests", "touch_scrub_check.js"), "rb").read()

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

        def do_GET(self):
            u = urlsplit(self.path)
            if u.path.startswith("/api/"):
                return self.send(*owner_api("GET", u.path, parse_qs(u.query)))
            if u.path == "/__ts.js":
                return self.send(200, check, TYPES[".js"])
            if u.path == "/__hold":   # the page's load (and with it Chrome's dump) waits for the check's report
                done.wait(300)
                return self.send(204, b"", "text/plain")
            if u.path == "/__done":
                done.set()
                return self.send(200, {"ok": True})
            rel = u.path.lstrip("/") or "index.html"
            f = os.path.normpath(os.path.join(site, rel))
            if not f.startswith(site + os.sep) or not os.path.isfile(f):
                return self.send(404, b"not found", "text/plain")
            body = open(f, "rb").read()
            if rel == "index.html":   # the check runs inside the page, after the shell; the page's load waits for it
                body = body.replace(b"</body>", b'<img src="/__hold" alt="" hidden><script src="/__ts.js"></script></body>')
            self.send(200, body, TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if CHROME is None:
        pytest.skip("Chrome is not installed")
    from admob_iq import build_static
    tmp = tmp_path_factory.mktemp("ts")
    site = str(tmp / "site")
    build_static.build(out_dir=site, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    done = threading.Event()
    srv, prof = serve(site, done), str(tmp / "chrome")
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", "--touch-events=enabled",
                              "--window-size=390,844", "--dump-dom",
                              "http://127.0.0.1:%d/index.html" % srv.server_port], capture_output=True, text=True, timeout=600)
    finally:
        done.set()
        srv.shutdown()
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'<pre id="ts">(.*?)</pre>', out.stdout, re.S)
    assert m, "no report from the page: " + out.stderr[-1500:]
    rep = json.loads(html.unescape(m.group(1)))
    assert rep["errors"] == [] and rep["pageErrors"] == [], (rep["errors"], rep["pageErrors"])
    return rep["c"]


def test_a_sideways_swipe_holds_the_page_and_shows_the_day_under_the_finger(run):
    a = run["side"]
    assert a["vw"] <= 760 and a["w"] < a["vw"]                               # the phone layout (Chrome's smallest window: ~500 px)
    assert a["start"] is False and a["slop"] is False and a["slopTip"] == ""   # under 8 px: nothing yet (a tap or a scroll may follow)
    assert a["go"] is True and a["mid"] is True and a["far"] is True           # past it, sideways: every move held (the page stays)
    assert a["n1"] == 1                                                        # one 'iqscrub' (pinned tooltips let go)
    assert a["d1"] and a["d2"] and a["d1"] != a["d2"]                          # the day under the finger, following it
    assert a["d3"] and a["d3"] != a["d2"]                                      # the lift lands on the last point
    assert a["hov"] == "bChartHover(event,this)" and a["state"] is None        # fed to the chart's own hover layer; done on the lift


def test_the_chart_tells_the_phone_up_and_down_only(run):
    # iPhone Safari stops a page scroll only on a touch's first move (a hold's jitter): the chart's own pan-y makes a sideways
    # swipe never start the page's scroll there; a chart in a box that slides sideways, or an svg in a button, keeps its own
    assert run["side"]["ta"] == "pan-y"
    assert run["box"]["ta"] == "auto" and run["icon"]["btnTa"] == "auto"
    assert run["box"]["heal"] == "auto"                                          # its box began to slide later: the first touch frees it


def test_the_day_stays_after_the_lift_until_a_touch_outside_the_chart(run):
    a = run["side"]
    assert a["stays"] == a["d3"]
    assert a["elsewhere"] == "" and a["hovAfter"] is None


def test_up_or_down_first_is_the_pages_own_scroll(run):
    c = run["vert"]
    assert c["start"] is False and c["down"] is False and c["turn"] is False and c["end"] is False
    assert c["tip"] == "" and c["n"] == 0


def test_a_hold_shows_the_day_then_up_and_down_is_held_too(run):
    h = run["hold"]
    assert h["early"] == "" and h["t120"] == "" and h["t320"]                 # at 250 ms, without a move
    assert h["down"] is True and h["after"] == h["t320"]                       # up / down after a hold: held, the same day


def test_a_quick_tap_is_not_a_scrub(run):
    e = run["tap"]
    assert e["start"] is False and e["end"] is False and e["n"] == 0


def test_an_icon_is_never_a_chart(run):
    f = run["icon"]
    assert f["start"] is False and f["move"] is False and f["n"] == 0


def test_in_a_box_that_scrolls_sideways_a_swipe_scrolls_and_a_hold_scrubs(run):
    g = run["box"]
    assert g["start"] is False and g["side"] is False and g["more"] is False and g["swipeN"] == 0
    assert g["holdTip"] and g["holdMove"] is True and g["n"] == 1


def test_a_pinned_tooltip_lets_go_and_follows_the_finger(run):
    p = run["pin"]
    assert p["has"], "the mock build's eCPM tab draws its chart"
    assert p["pin0"] is True and p["pinShown"] and p["pin1"] is False
    assert p["through"], "a pinned eCPM tooltip over the chart lets a finger on it reach the chart (nothing to tap in it)"
    assert p["tip1"] and p["tip2"] and p["tip1"] != p["tip2"] and "Bahar tap karo" not in p["tip1"]
    assert p["pin2"] is True and p["otherPin"] is False and p["otherTip"] is False   # a scrub on another chart: the pin goes, no stale box


def test_a_finger_on_the_date_labels_still_reads_the_day(run):
    k = run["label"]
    assert k["gap"] >= 6 and k["tip"], k                 # under the hover layer (the dates): the column's hover layer answers


def test_every_tap_pinned_chart_tooltip_lets_go_on_a_scrub():
    """A module whose chart tooltip a tap pins (let tipPinned …) must let go when a scrub starts, or the finger moves under a
    frozen number: each such module listens for 'iqscrub' and hides its pinned tip (the eCPM chart: EC.pin)."""
    h = page()
    mods = [m.start() for m in re.finditer(r"\blet tipPinned=false", h)]
    hooks = [m.start() for m in re.finditer(r"addEventListener\('iqscrub',\(\)=>\{ if\(tipPinned\) hideTip\(\); \}\)", h)]
    assert len(mods) == len(hooks) >= 5
    ends = mods[1:] + [len(h)]
    assert all(sum(a <= k < b for k in hooks) == 1 for a, b in zip(mods, ends)), "one hook inside each module"
    assert h.count("addEventListener('iqscrub',()=>{ if(EC.pin) ecTipOff(); })") == 1


def test_a_held_finger_never_selects_chart_text():
    assert "svg{-webkit-touch-callout:none;-webkit-user-select:none;user-select:none}" in page()


def test_between_two_bars_the_last_one_stays(run):
    """Sliding over bars with gaps between them (each bar its own hover target): in a gap next to the bar the finger just left
    that bar keeps the events (its numbers stay up, no blink); in an empty part far from it nothing; and a new touch never
    starts on a bar an earlier scrub left (no other day's numbers under the finger)."""
    assert run["gap"]["seq"] == ["0", "0", "1", "1", "2", None], run["gap"]
    assert run["gap"]["next"] == [None, None], run["gap"]


def test_a_charts_own_drawing_keeps_the_finger_off_other_rows(run):
    """A chart whose drawing answers a mouse itself (a band, a line, an svg-level hover) keeps the finger: a marker lower in the
    same column only answers when the finger is on its row."""
    assert run["rows"]["band"] == ["band", "band", "band"], run["rows"]
    assert run["rows"]["row"] == ["m", None], run["rows"]
