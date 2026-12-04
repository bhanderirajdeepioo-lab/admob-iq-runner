"""⚙️ Accounts & Apps, redesigned (D20 · check C-U1), in a real browser. The engine's own mock build (built here in a temp
folder, plus a made-up $ rate table and a longer app list) is served on 127.0.0.1 with made-up /api/* answers (Partner A /
Partner B, *@example.test, pub-mock); headless Chrome opens tests/accounts_ui_check.js, which loads the dashboard in a
same-origin iframe per case (the owner at 375 / 1000 / 1470 px, a partner admin at 375 / 1470), taps through the screen and
reports. Checked:
  * no browser-default control: every visible input / select / button / checkbox has the dashboard's dark style;
  * one row per partner, per user and per AdMob account; a partner's details (OTP line, sections, Connect) and an account's
    apps only after a tap on its row;
  * everything is still reachable and wired: section switch, Add partner, Edit / Save / Delete user, 🔄 OTP login, Connect,
    the seat line, account name + Save names, app tick + Save app selection, Select / Clear all, the $ rate Edit + Save, and
    Logout on a partner's address — each POST checked as the local server received it;
  * nothing scrolls sideways at 375 / 1000 / 1470 with every fold open;
  * a tapped section switch and a tapped app tick stay where they were (≤ 3 px) after the screen is drawn again;
  * the screen's name once (the top bar); on Alerts and Recommendations too (they drew it again under the bar).
Nothing leaves this Mac: Chrome resolves 127.0.0.1 only and runs on a throw-away profile. Skipped where Chrome is missing."""

import gzip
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = next((p for p in [os.environ.get("CHROME_BIN"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
               + [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")]
               if p and os.path.exists(p)), None)
REG = json.load(open(os.path.join(ROOT, "review_worker", "src", "sections.json"), encoding="utf-8"))
IDS = [s["id"] for s in REG["sections"]]
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json",
         ".gz": "application/gzip", ".png": "image/png", ".webmanifest": "application/manifest+json"}


def eff_off(off):
    """A section is off when it is switched off or one it needs is off (as the Worker works it out)."""
    out, ch = set(off), True
    while ch:
        ch = False
        for s in REG["sections"]:
            if s["id"] not in out and any(n in out for n in s["needs"]):
                out.add(s["id"])
                ch = True
    return [i for i in IDS if i in out]


TENANTS = [
    {"id": "partner-a", "name": "Partner A", "host": "a.example.test", "off": [], "eff_off": [], "accounts": ["pub-mock"],
     "locked": False, "access": {"state": "ok", "at": "2026-07-22T09:00:00Z"}},
    {"id": "partner-b", "name": "Partner B", "host": "b.example.test", "off": ["roas"], "eff_off": eff_off({"roas"}), "accounts": [],
     "locked": True, "access": {"state": "none"}},
]
USERS = [{"email": "viewer@example.test", "role": "partner_viewer", "disabled": False, "tenants": ["partner-a"]},
         {"email": "staff@example.test", "role": "staff", "disabled": False, "tenants": []}]


def me(case):
    view = {"sections": IDS, "sec": [s["id"] for s in REG["sections"] if s.get("keys")], "tabs_off": []}
    if case.startswith("owner"):
        return {"email": "owner@example.test", "role": "owner", "tenant": None, "ro": False, "admin": True, "admin_api": True,
                "locked": False, "stores": True, **view}
    return {"email": "admin@example.test", "role": "partner_admin", "tenant": {"id": "partner-a", "name": "Partner A"}, "ro": True,
            "admin": False, "admin_api": False, "locked": False, **view}


def api(method, path, query, case, body):
    owner = case.startswith("owner")
    if method == "GET" and path == "/api/me":
        return 200, me(case)
    if method == "GET" and path == "/api/config/status":
        return 200, {"server_save": True, "admin": owner}
    if path.startswith("/api/admin/") and not owner:
        return 403, {"ok": False, "error": "admin_only"}
    if method == "GET":
        if path == "/api/admin/tenants":
            return 200, {"tenants": TENANTS, "sections": [{"id": s["id"], "label": s["label"], "needs": s["needs"]} for s in REG["sections"]]}
        if path == "/api/admin/users":
            return 200, {"users": USERS}
        if path == "/api/admin/seats":
            return 200, {"used": 46, "limit": 50, "warn": True}
        if path == "/api/connect/list":
            tid = (query.get("tenant") or ["partner-a"])[0]
            return 200, {"ok": True, "tenant": tid, "accounts": next((t["accounts"] for t in TENANTS if t["id"] == tid), []),
                         "products": [{"id": k, "label": v["label"]} for k, v in REG["connect"].items()], "connections": [],
                         "match": {"apps": [], "hints": [], "partial": False}, "reasons": {}}
        return 404, {"ok": False, "error": "not_found"}
    answers = {
        "/api/admin/sections": lambda: {"ok": True, "tenant": {"id": body.get("tenant"), "off": [], "eff_off": []}},
        "/api/admin/tenants": lambda: {"ok": True, "tenant": {"id": body.get("id")}, "domain": "attached", "access": "ok"},
        "/api/admin/users": lambda: {"ok": True, "user": {"email": body.get("email")}, "access": {"ok": body.get("tenants") or [], "failed": [], "manual": False}},
        "/api/admin/users/delete": lambda: {"ok": True, "deleted": 1, "access": {"ok": [], "failed": [], "manual": False}},
        "/api/admin/access": lambda: {"ok": True, "access": {"app": "kept", "policy": "updated"}},
        "/api/config/save": lambda: {"ok": True},
    }
    return (200, answers[path]()) if path in answers else (404, {"ok": False, "error": "not_found"})


def serve(site, posts):
    check_js = open(os.path.join(ROOT, "tests", "accounts_ui_check.js"), "rb").read()
    lock = threading.Lock()

    class H(http.server.BaseHTTPRequestHandler):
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
            u = urlsplit(self.path)
            case = (re.search(r"(?:^|;\s*)cu1=([^;]*)", self.headers.get("Cookie") or "") or [None, ""])[1]
            if u.path.startswith("/api/"):
                body = {}
                if method == "POST":
                    raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    body = json.loads(raw or b"{}")
                    with lock:
                        posts.append({"case": case, "path": u.path, "query": u.query, "body": body})
                return self.send(*api(method, u.path, parse_qs(u.query), case, body))
            if u.path == "/__cu1.html":
                return self.send(200, b'<!doctype html><meta charset="utf-8"><body><script src="/__cu1.js"></script>', TYPES[".html"])
            if u.path == "/__cu1.js":
                return self.send(200, check_js, TYPES[".js"])
            f = os.path.normpath(os.path.join(site, u.path.lstrip("/") or "index.html"))
            if not f.startswith(site + os.sep) or not os.path.isfile(f):
                return self.send(404, b"not found", "text/plain")
            self.send(200, open(f, "rb").read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

        def do_GET(self):
            self.route("GET")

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
    tmp = tmp_path_factory.mktemp("cu1")
    site = str(tmp / "site")
    build_static.build(out_dir=site, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    p = os.path.join(site, "dashboard.json.gz")   # + a $ rate table and 24 more apps (a long picker: a tick mid-page)
    with gzip.open(p, "rt", encoding="utf-8") as f:
        d = json.load(f)
    d["fx_month"] = {"r": {"2026-05": 84.1, "2026-06": 85.2, "2026-07": 85.9}, "src": {"2026-05": "finance", "2026-06": "sheet", "2026-07": "auto"},
                     "prov": "2026-07", "fin_at": "2026-07-22T10:00:00Z", "cfg": {"manual": {}}}
    d["apps_catalog"] += [{"account_id": "pub-mock", "app_id": "app~e%02d" % i, "app_name": "Example App %02d" % i, "rev": 100 - i,
                           "selected": True, "account_decided": False} for i in range(1, 25)]
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(d, f)
    posts = []
    srv = serve(site, posts)
    prof = str(tmp / "chrome")
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                              "--window-size=1600,1000", "--virtual-time-budget=300000", "--dump-dom",
                              "http://127.0.0.1:%d/__cu1.html" % srv.server_port], capture_output=True, text=True, timeout=300)
    finally:
        srv.shutdown()
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'<pre id="cu1">(.*?)</pre>', out.stdout, re.S)
    assert m, "no report from the page: " + out.stderr[-1500:]
    rep = json.loads(html.unescape(m.group(1)))
    assert rep["errors"] == []
    for k, c in rep["cases"].items():
        assert c["errors"] == [] and c["ready"], (k, c["errors"])
    return rep["cases"], posts


OWNER = ("owner_375", "owner_1000", "owner_1470")
PARTNER = ("partner_admin_375", "partner_admin_1470")


@pytest.mark.check("C-U1")
def test_no_browser_default_control_on_the_screen(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        c = cases[k]
        assert c["bad"] == [], k
    o = cases["owner_1470"]
    assert o["controls"] >= 60, "the check went over the whole open screen"
    assert {"button", "input:checkbox", "input:text", "input:email", "input:number", "select"} <= set(o["kinds"]), o["kinds"]


@pytest.mark.check("C-U1")
def test_one_row_per_partner_user_and_account_details_on_a_tap(run):
    cases, _ = run
    for k in OWNER:
        c = cases[k]
        assert [r["text"].split(" ")[0:2] for r in c["partners"]] == [["Partner", "A"], ["Partner", "B"]], k
        a, b = (r["text"] for r in c["partners"])
        for want in ("a.example.test", "🔐 OTP on", "✅ Open", "🔗 Not connected", "1 account ·", "16/16 sections on"):
            assert want in a, (k, want, a)
        for want in ("b.example.test", "🔐 OTP off", "🔒 Locked", "🔗 Not connected", "0 accounts ·"):
            assert want in b, (k, want, b)
        assert [(u["text"].split(" ")[0], u["edit"], u["del"]) for u in c["users"]] == [
            ("viewer@example.test", True, True), ("staff@example.test", True, True)], k
        assert "Partner viewer · Partner A" in c["users"][0]["text"] and "Staff" in c["users"][1]["text"]
        assert len(c["accounts"]) == 1 and "pub-mock" in c["accounts"][0]["text"] and "26/26 visible" in c["accounts"][0]["text"], k
        assert c["closed"] == {"partner": True, "account": True}, k        # nothing of a row's details before its tap ...
        assert c["opened"] == {"partner": True, "account": True}, k        # ... all of it after
    for k in ("owner_1000", "owner_1470"):                                 # a wide screen: each row one line (a 2nd line ≥ 70 px)
        assert all(r["h"] <= 56 for r in cases[k]["partners"] + cases[k]["accounts"] + cases[k]["users"]), cases[k]


@pytest.mark.check("C-U1")
def test_every_action_still_there_and_wired(run):
    cases, posts = run
    for k in OWNER:
        h = cases[k]["hooks"]
        assert "46 / 50" in h["seatLine"], k
        assert h["addPartner"] and h["addUser"] and h["edit"] and h["del"] and h["accName"] and h["selectAll"], k
        assert h["otp"] == 2 and h["sections"] == 2 * len(IDS) and h["appTicks"] == 26, k
        assert h["connect"] == ["/api/connect/start|get|partner-a", "/api/connect/start|get|partner-b"], k
        assert h["saveNames"] and h["saveApps"] and h["fxSave"], k
        assert cases[k]["fxEdit"] and cases[k]["fxInput"], k
        assert cases[k]["editForm"] == {"email": "viewer@example.test", "role": "partner_viewer", "ticked": ["partner-a"], "open": True,
                                        "sum": "✏️ Edit user viewer@example.test ›"}, k
        got = [(p["path"], p["body"]) for p in posts if p["case"] == k]
        sec = [b for p, b in got if p == "/api/admin/sections"]
        assert len(sec) == 1 and set(sec[0]) == {"tenant", "section", "on"} and sec[0]["on"] is False, (k, sec)
        rest = [(p, b) for p, b in got if p != "/api/admin/sections"]
        assert [p for p, _ in rest] == ["/api/admin/tenants", "/api/admin/users", "/api/admin/users/delete", "/api/admin/access",
                                        "/api/config/save", "/api/config/save", "/api/config/save"], (k, rest)
        assert rest[0][1] == {"id": "partner-c", "name": "Partner C", "host": "c.example.test"}
        assert rest[1][1] == {"email": "viewer@example.test", "role": "partner_viewer", "tenants": ["partner-a"]}
        assert rest[2][1] == {"email": "staff@example.test"} and rest[3][1] == {"tenant": "partner-b"}
        assert [b["file"] for _, b in rest[4:]] == ["account_names", "selected_apps", "fx_month"], k
        assert rest[4][1]["content"]["ops"] == [{"path": ["pub-mock"], "value": "Main Demo"}]
        assert rest[6][1]["content"]["op"] == {"m": "2026-07", "rate": 86.4}
    for k in PARTNER:                                                       # a partner's address: Logout + its Connect card, read-only apps
        c = cases[k]
        assert c["logout"] and c["connect"] and not c["puRoot"] and c["saveVisible"] == [], k
        assert c["opened"]["account"] and c["closed"]["account"], k
    assert not [p for p in posts if not p["case"].startswith("owner")], "a partner page posts nothing here"


@pytest.mark.check("C-U1")
def test_nothing_sticks_out_sideways(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        c = cases[k]
        assert c["width"]["sw"] <= c["width"]["cw"] and c["sticksOut"] == [], (k, c["width"], c["sticksOut"])
        assert c["width"]["inner"] == int(k.rsplit("_", 1)[1]), "the case ran at its own width"


@pytest.mark.check("C-U1")
def test_a_tapped_switch_or_tick_stays_put(run):
    cases, _ = run
    for k in OWNER:
        for what in ("section", "app"):
            s = cases[k]["stay"][what]
            assert isinstance(s, dict) and s["rebuilt"] and abs(s["dy"]) <= 3, (k, what, s)
    assert cases["owner_375"]["stay"]["section"]["scrolled"] and cases["owner_375"]["stay"]["app"]["scrolled"], "measured mid-page"


@pytest.mark.check("C-U1")
def test_the_screen_name_shows_once(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        c = cases[k]
        assert c["title"] == "Accounts & Apps" and c["titleOnScreen"] == 0 and c["headings"] == [], (k, c["headings"])
    hub = cases["owner_1470"]["hub"]
    assert hub == {"alerts": {"screen": "alerts", "ownName": ""}, "reco": {"screen": "reco", "ownName": ""}}, hub   # drawn, not shown


@pytest.mark.check("C-U1")
def test_owner_only_wording_stays_off_a_partner_hosts_account_rows(run):
    cases, _ = run
    for k in OWNER:
        assert "all for now (undecided)" in cases[k]["accounts"][0]["text"], k
    for k in PARTNER:
        assert " visible" in cases[k]["accounts"][0]["text"] and "undecided" not in cases[k]["accounts"][0]["text"], k


@pytest.mark.check("C-U1")
def test_the_control_strip_has_no_app_period_or_month_here_and_the_company_picker_fits(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        st = cases[k]["strip"]
        assert st["screen"] == "settings" and st["shown"] == [], (k, st)       # App / Period / custom / month / "Dates" are hidden
        tp = st["tpick"]
        assert tp["shown"] and 0 <= tp["left"] and tp["right"] <= tp["cw"] and st["tpick"]["barSW"] <= tp["barCW"], (k, tp)   # the picker is on screen, the strip does not scroll sideways
