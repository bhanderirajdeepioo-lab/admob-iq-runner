"""👥 D35 T1, the page (frontend/index.html): a hired person's page at /team/ and the owner's 👥 Team page. SYNTHETIC data only
(invented app names, fake 12-hex keys, *@example.com people).
  * the First open module in a node vm (tests/team_frontend.js): the owner's tab byte-identical to the page from before the team
    gate (C-T6); in team mode no rolling status (its chip, its filter row, the crumb chip, the per-country chips + Status column),
    Weekly check / Update check / Yesterday kept, every app of the file shown;
  * headless Chrome (tests/team_check.js): the page served at /team/ with made-up /api/team/me answers (5, 1 and 0 apps, 401, 403)
    and team First open files: only First open of the person's apps, their name and Logout; every request it makes stays under /team/
    and /api/team/; no iq-* store and no service worker left, the owner's saved view untouched (S3); 401 = "Sign in again" (C-T5);
  * the owner's root view at /#team (the engine's mock build) with a made-up /api/team/admin/*: the people list, the sync line, the
    access editor on the owner's own First open apps, every write's body after the D28 box, the server's refusal words, a name
    "<img …>" drawn as text, #team / the More tile, the tapped control kept in place, the design guard (C-U6) at 1280 and 375 px;
    a partner gets no Team page. Nothing leaves this Mac. Skipped where node / Chrome / git is missing."""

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
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from tests.test_accounts_ui import CHROME, IDS, REG, TYPES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "frontend", "index.html")
NODE = shutil.which("node")
KEYS = ["a1b2c3d4e5f6", "b2c3d4e5f6a1", "c3d4e5f6a1b2", "d4e5f6a1b2c3", "e5f6a1b2c3d4"]
NAMES = ["Alpha Notes", "Beta Lens", "Gamma Tiles", "Delta Clock", "Epsilon Maps"]
DISP = [n + " · Example Dev" for n in NAMES]
REFUSE = "ye app-feature pehle se Dev Two ke paas hai"
NO_NAME = "Naam likhein (60 akshar tak)"


def day(i):
    return (date(2026, 8, 1) + timedelta(days=i)).isoformat()


# ---------------------------------------------------------------- the First open module (node vm)
def _base_page():
    """The page from before the team gate: the branch's base on origin/main, else HEAD (while the change is not committed)."""
    refs = []
    try:
        refs.append(subprocess.run(["git", "merge-base", "HEAD", "origin/main"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    for ref in [r for r in refs if r] + ["HEAD"]:
        try:
            r = subprocess.run(["git", "show", ref + ":frontend/index.html"], cwd=ROOT, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and "const FO=(()=>{" in r.stdout and "const TV=typeof TEAM" not in r.stdout:
            return r.stdout
    pytest.skip("no page from before the team gate in git (T1 is in the base already)")


@pytest.fixture(scope="module")
def fo(tmp_path_factory):
    if NODE is None:
        pytest.skip("node is not installed")
    old = tmp_path_factory.mktemp("tmfo") / "old.html"
    try:
        old.write_text(_base_page(), encoding="utf-8")
        args = [str(old)]
    except pytest.skip.Exception:
        args = []
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "team_frontend.js"), PAGE] + args, capture_output=True, text=True, timeout=120)
    rep = json.loads(out.stdout)
    assert rep["errors"] == [], rep["errors"]
    return rep


@pytest.mark.check("C-T6")
def test_owner_first_open_tab_byte_identical(fo):
    if "owner_same" not in fo:
        pytest.skip("no page from before the team gate in git")
    assert fo["owner_diff"] == [] and fo["owner_same"] == fo["owner_views"] == ["all", "sort", "sort_app", "filt", "app", "cc", "gap", "app_a"]
    assert all(fo["owner_has"].values()), fo["owner_has"]   # (the scenario really drew every status part the team view drops)


def test_team_first_open_drops_the_rolling_status_only(fo):
    t = fo["team"]
    assert t["status_words"] == [] and t["title"] == "All apps · last 7 days"
    assert t["heads"] == ["app", "s2h", "s2h_any", "opened", "fo_day"] and t["board_heads"] == ["cc", "ins", "nop", "afo", "opf", "fo", "s2h", "opened", "share"]
    assert t["yesterday"] and t["weekly"] and t["update"]
    # every app of the person's file, the one hidden in this device's Settings too (vis() true); biggest first (no hidden status order)
    assert t["rows"] == ["Gamma Tiles · Example Dev", "Beta Lens · Example Dev", "Alpha Notes · Example Dev"]
    assert all("hub-st" not in c for c in t["crumbs"]) and t["crumbs"][0].startswith("|← All apps||History ")
    for tables in t["cells"]:   # each row of every table as wide as its head
        for head, *rows in tables:
            assert rows and all(n == head for n in rows), tables


# ---------------------------------------------------------------- the browser
def me(n):
    apps = [{"key": KEYS[i], "name": NAMES[i], "acct": "Example Dev", "feats": {"firstopen": "view"}} for i in range(n)]
    if n:
        apps[0]["icon"] = "https://img.example.com/alpha.png"
    if n == 5:
        apps[4]["nodata"] = True   # held, but no team file yet
    return {"email": "dev1@example.com", "name": "Dev One", "senior": False, "juniors": 0, "money": 0, "apps": apps,
            "fo": {"file": "firstopen.json.gz", "v": "0123456789ab"}, "built_at": "2026-10-01T04:00:00Z", "td": day(61), "tz": "Asia/Kolkata"}


CHK = {"td": day(61), "wk": day(52), "w": {"res": "gira", "np": 58.4, "wp": 51.9, "drop": 6.5, "mix": 5.3, "tr": 1.07, "ag": 0.6667, "nb": 6, "ud": 900,
       "se": 0.43, "n": 2, "st": None, "std": None, "cc": "XA", "ccd": 12.5},
       "upd": [{"v": "5.2.0", "d": day(55), "res": "rose", "b": 52, "a": 57.5, "dl": 5.5, "tr": 1.04, "ag": 1, "nb": 3, "fin": True}],
       "day": {"d": day(60), "res": "ok", "f": 1234, "mf": 1200, "rf": 1.03, "ri": 0.98, "src": "play", "nv": "5.2.0", "nd": day(59)}}


def fo_file(n):
    """/team/firstopen.json.gz as the Worker composes it: the person's apps that have a file (app_id = the key, no rolling status)."""
    apps, summary = [], []
    for i in range(min(n, 4)):
        a = {"key": KEYS[i], "app": DISP[i], "app_id": KEYS[i], "steps": {"splash": "S", "home": "H"}, "steps_changed": [], "first_day": day(0),
             "final_till": day(57), "td": day(61), "days": [[day(j), 120 + i, 100, 60, 101, 61, 50, None, None, None] for j in range(60)]}
        if i == 1:
            a["cc"] = {"file": "firstopen_cc_%s.json.gz" % KEYS[1], "v": "c1", "from": day(0), "last": day(59), "n": 2, "days": 60}
        apps.append(a)
        summary.append({"key": KEYS[i], "app": DISP[i], "s2h": 0.6, "s2h_any": 0.61, "opened": 0.83, "opened_usual": 0.83, "fo_day": 120 + 10 * i,
                        "fo_day_usual": 120, "steps": {}, "final_days": 58, "sample": None, "chk": CHK})
    return {"v": 1, "apps": apps, "summary": summary}


def cc_file():
    return {"v": 1, "key": KEYS[1], "app_id": KEYS[1], "final_till": day(57), "first_day": day(0), "last_day": day(59), "missing": 0,
            "days": [[day(j), 90, 80, 50, None, {"XA": [50, 45, 30], "XB": [30, 25, 15]}] for j in range(60)],
            "summary": [{"cc": cc, "status": st, "why": "", "s2h": 0.5, "usual": 0.6, "change": -0.1, "opened": 0.9, "opened_usual": 0.9, "fo_day": 50,
                         "fo_day_usual": 52, "final_days": 58, "sample": None, "share": 0.5} for cc, st in (("XA", "Worse"), ("XB", "Better"))]}


def people0(cat):
    """The owner's team at the start: keys of the mock build's two apps (sha1 of the app id, first 12 hex — the team files' key)."""
    k = [hashlib.sha1(a["app_id"].encode()).hexdigest()[:12] for a in cat]
    row = lambda i, mode: {"key": k[i], "feat": "firstopen", "mode": mode, "name": cat[i]["app_name"], "acct": "Example Dev", "icon": None, "set_at": "2026-12-15T10:00:00Z"}
    base = {"senior": None, "money": 0, "disabled": 0, "created_at": "2026-12-15T10:00:00Z", "created_by": "owner@example.test", "last_login": None, "access": [], "log": []}
    return k, {
        "dev1@example.com": {**base, "email": "dev1@example.com", "name": "Dev One", "last_login": "2026-12-16T05:30:00Z", "access": [row(0, "view")],
                             "log": [{"at": "2026-12-16T05:30:00Z", "actor": "dev1@example.com", "action": "team_login", "detail": "team"},
                                     {"at": "2026-12-15T10:01:00Z", "actor": "owner@example.test", "action": "team_access",
                                      "detail": json.dumps({"email": "dev1@example.com", "key": k[0], "feat": "firstopen", "mode": "view"})},
                                     {"at": "2026-12-15T10:00:00Z", "actor": "owner@example.test", "action": "team_add",
                                      "detail": json.dumps({"email": "dev1@example.com", "name": "Dev One", "senior": None, "money": 0})}]},
        "dev2@example.com": {**base, "email": "dev2@example.com", "name": "Dev Two", "senior": "dev1@example.com", "money": 1, "access": [row(1, "review")]},
        "xss@example.com": {**base, "email": "xss@example.com", "name": "<img src=x onerror=alert(1)>"},
        "gone@example.com": {**base, "email": "gone@example.com", "name": "Gone Person", "disabled": 1},
    }


def team_admin(method, name, body, st):
    P = st["people"]
    out = lambda: {"people": sorted(P.values(), key=lambda p: (p["disabled"], p["name"])), "sync": st["sync"],
                   "feats": [{"id": "firstopen", "label": "First open", "money": None}]}
    bad = lambda msg: (400, {"error": "bad_request", "msg": msg})
    if method == "GET" and name == "people":
        return 200, out()
    if method != "POST":
        return 405, {"error": "method_not_allowed"}
    if name == "sync":
        st["sync"] = {"state": "ok", "at": "2026-12-17T04:30:00Z"}
    elif name == "person":
        if not body.get("email") or not body.get("name"):
            return bad(NO_NAME)
        p = P.setdefault(body["email"], {"email": body["email"], "created_at": "2026-12-17T05:00:00Z", "created_by": "owner@example.test",
                                          "last_login": None, "access": [], "log": []})
        p.update(name=body["name"], senior=body.get("senior"), money=body.get("money"), disabled=0)
    elif name == "access":
        p = P[body["email"]]
        if body.get("mode") == "review" and any(q is not p and not q["disabled"] and any(a["key"] == body["key"] and a["mode"] == "review" for a in q["access"]) for q in P.values()):
            return bad(REFUSE)
        p["access"] = [a for a in p["access"] if not (a["key"] == body["key"] and a["feat"] == body["feat"])]
        if body.get("mode"):
            p["access"].append({"key": body["key"], "feat": body["feat"], "mode": body["mode"], "name": "App", "acct": None, "icon": None, "set_at": "2026-12-17T05:00:00Z"})
    elif name == "remove":
        P[body["email"]].update(disabled=1, access=[])
    else:
        return 404, {"error": "not_found"}
    return 200, {"ok": True, **out()}


def api(method, path, case, body, st):
    if path == "/api/team/me":
        if case == "team401":
            return 401, {"error": "unauthorized"}
        if case == "team403":
            return 403, {"error": "forbidden"}
        return 200, me({"team5": 5, "team1_375": 1, "team0": 0}.get(case, 0))
    owner = case.startswith("owner")
    if path.startswith("/api/team/admin/"):
        return team_admin(method, path.rsplit("/", 1)[1], body, st) if owner else (403, {"error": "forbidden"})
    view = {"sections": IDS, "sec": [s["id"] for s in REG["sections"] if s.get("keys")], "tabs_off": []}
    if method == "GET" and path == "/api/me":
        if owner:
            return 200, {"email": "owner@example.test", "role": "owner", "tenant": None, "ro": False, "admin": True, "admin_api": True, "locked": False, "stores": True, **view}
        return 200, {"email": "admin@example.com", "role": "partner_admin", "tenant": {"id": "partner-a", "name": "Partner A"}, "ro": True, "admin": False,
                     "admin_api": False, "locked": False, **view}
    if method == "GET" and path == "/api/config/status":
        return 200, {"server_save": True, "admin": owner}
    return 404, {"ok": False, "error": "not_found"}


def serve(site, posts, cat):
    check_js = open(os.path.join(ROOT, "tests", "team_check.js"), "rb").read()
    dg_js = open(os.path.join(ROOT, "tests", "design_guard.js"), "rb").read()
    lock, log, st = threading.Lock(), {}, {"owner": {}, "owner_375": {}}
    for s in st.values():
        s["keys"], s["people"] = people0(cat)
        s["sync"] = {"state": "error", "msg": "policy app ke saath nahi juda"}
    case_of = lambda h: (re.search(r"(?:^|;\s*)tm=([^;]*)", h.headers.get("Cookie") or "") or [None, ""])[1]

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
            u, case = urlsplit(self.path), case_of(self)
            if not u.path.startswith("/__"):
                with lock:
                    log.setdefault(case, []).append(u.path)
            if u.path == "/__wait":   # a real 100 ms (the checker's clock is virtual; a request in flight holds it)
                threading.Event().wait(0.1)
                return self.send(200, b"{}")
            if u.path == "/__log":
                return self.send(200, log.get(parse_qs(u.query)["case"][0], []))
            if u.path == "/__tm.html":
                return self.send(200, b'<!doctype html><meta charset="utf-8"><link rel="icon" href="data:,"><body>'
                                      b'<script src="/__dg.js"></script><script src="/__tm.js"></script>', TYPES[".html"])
            if u.path in ("/__tm.js", "/__dg.js", "/__sw.js"):
                return self.send(200, {"/__tm.js": check_js, "/__dg.js": dg_js, "/__sw.js": b"// a service worker an earlier visit left\n"}[u.path], TYPES[".js"])
            if u.path.startswith("/api/"):
                body = {}
                if method == "POST":
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                    with lock:
                        posts.append({"case": case, "path": u.path, "body": body})
                return self.send(*api(method, u.path, case, body, st.get(case, {})))
            if u.path in ("/team/", "/team/index.html", "/", "/index.html"):
                return self.send(200, open(PAGE, "rb").read(), TYPES[".html"])
            if u.path == "/team/firstopen.json.gz":
                return self.send(200, fo_file({"team5": 5, "team1_375": 1}.get(case, 0)))
            if u.path == "/team/firstopen_cc_%s.json.gz" % KEYS[1]:
                return self.send(200, cc_file())
            if u.path.startswith("/team/"):
                return self.send(404, b"not found", "text/plain")
            f = os.path.normpath(os.path.join(site, u.path.lstrip("/")))
            if not f.startswith(site + os.sep) or not os.path.isfile(f):
                return self.send(404, b"not found", "text/plain")
            self.send(200, open(f, "rb").read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

        def do_GET(self):
            self.route("GET")

        def do_POST(self):
            self.route("POST")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, st


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if CHROME is None:
        pytest.skip("Chrome is not installed")
    from admob_iq import build_static, dash_split
    tmp = tmp_path_factory.mktemp("tm1")
    site = str(tmp / "site")
    build_static.build(out_dir=site, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    p = os.path.join(site, "dashboard.json.gz")   # + the owner's First open pointer (its apps = the Team page's access editor)
    with gzip.open(p, "rt", encoding="utf-8") as f:
        d = json.load(f)
    cat = d["apps_catalog"][:2]
    d["firstopen"] = {"file": "firstopen.json.gz", "v": "t1", "apps": {a["app_name"]: {"status": "Normal", "s2h": 0.6, "usual": 0.6, "change": 0, "fo_day": 100,
                                                                                         "id": a["app_id"]} for a in cat}}
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(d, f)
    dash_split.write(site, build_static._shipgz)
    posts = []
    srv, st = serve(site, posts, cat)
    prof = str(tmp / "chrome")
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                              "--window-size=1600,1000", "--virtual-time-budget=900000", "--dump-dom",
                              "http://127.0.0.1:%d/__tm.html" % srv.server_port], capture_output=True, text=True, timeout=300)
    finally:
        srv.shutdown()
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'<pre id="tm">(.*?)</pre>', out.stdout, re.S)
    assert m, "no report from the page: " + out.stderr[-1500:]
    rep = json.loads(html.unescape(m.group(1)))
    assert rep["errors"] == []
    for k, c in rep["cases"].items():
        assert c["errors"] == [] and c.get("pageErrors", []) == [], (k, c["errors"], c.get("pageErrors"))
    return rep["cases"], posts, st["owner"]["keys"], cat


TEAM = ("team5", "team1_375", "team0", "team401", "team403")


def test_team_page_five_apps(run):
    c = run[0]["team5"]
    assert c["teammode"] and c["picker"] == ["All apps (5)"] + DISP and c["rows"] == [DISP[3], DISP[2], DISP[1], DISP[0]] and c["rowIcons"]
    assert c["parts"] == {"chips": False, "status": False, "usual": False, "weekly": True, "update": True, "yesterday": True}
    assert c["title"] == "First open" and c["brandVis"] == ["HELSY Reports"] and "HELSY" not in c["top"].replace("HELSY Reports", "")
    assert c["top"] == "👤 Dev One Logout" and c["logout"]
    assert c["nav"] == ["🆕 First open"] and c["ctl"] == ["apk"]   # no owner nav, no 🔔 / freshness / time zone / period
    # a row tap = that app; the crumb has no status chip, the country board no chips / Status column; Back = All apps
    assert c["app"] == DISP[1] and c["appView"] == {"crumb": "← All apps History 1 Aug 2026 se", "chip": False, "apk": DISP[1]}
    assert c["ccParts"] == {"board": True, "chips": False, "status": False}
    assert c["backApp"] == "" and c["backRows"] == 4
    assert [x.split(" · ")[0] for x in c["apkList"][1:]] == NAMES and c["picked"] == DISP[1]


def test_team_page_phone_one_app(run):
    c = run[0]["team1_375"]
    assert c["picker"] == ["All apps (1)", DISP[0]] and c["rows"] == [DISP[0]]
    assert c["nav"] == ["🆕 First open"] and c["brandVis"] == ["HELSY Reports"] and c["top"] == "HELSY Reports 👤 Dev One Logout"
    assert c["width"]["sw"] <= c["width"]["cw"]


def test_team_page_no_apps(run):
    c = run[0]["team0"]
    assert c["note"] == "Aapko abhi koi app nahi di gayi — admin se baat karein." and c["top"] == "👤 Dev One Logout" and c["logout"]


@pytest.mark.check("C-T5")
def test_team_page_sign_in_again(run):
    c = run[0]["team401"]
    assert c["note"] == "Sign-in khatam ho gaya hai. Sign in again" and 'class="in-again"' in c["noteHtml"]


def test_team_page_forbidden_email(run):
    c = run[0]["team403"]
    assert c["note"] == "Is email ko access nahi hai. Dusre email se login karein" and 'href="/cdn-cgi/access/logout"' in c["noteHtml"]


@pytest.mark.parametrize("case", TEAM)
def test_team_page_asks_only_team_addresses(run, case):
    c = run[0][case]
    assert c["reqs"] and all(p.startswith(("/team/", "/api/team/")) for p in c["reqs"]), c["reqs"]
    assert c["reqs"].count("/api/team/me") == 1 and "/api/me" not in c["reqs"]
    here = [u for u in c["res"] if u.startswith("http://127.0.0.1")]
    assert all(urlsplit(u).path.startswith(("/team/", "/api/team/")) for u in here), here


@pytest.mark.parametrize("case", TEAM)
def test_team_page_keeps_nothing_on_the_device(run, case):
    c = run[0][case]
    assert c["before"]["caches"] == ["iq-dash", "iq-files", "iq-page", "other-store"] and c["before"]["sw"] == 1
    assert c["after"]["caches"] == ["other-store"] and c["after"]["sw"] == 0   # every iq-* store and the service worker gone, nothing new
    assert c["after"]["ls"] == c["before"]["ls"]                            # the owner's saved view untouched, nothing written


def test_owner_team_page_people(run):
    c = run[0]["owner"]
    assert c["landed"] == "team" and c["hash"] == "#team" and c["navTeam"] and c["title"] == "Team"
    rows, one = c["rows"], next(r for r in c["rows"] if r.startswith("Dev One"))
    assert "dev1@example.com · 1 app · First open · 💰 no · no senior · login 16 Dec, 11:00 IST" in one and one.endswith("✏️ Edit Remove")
    assert any("dev2@example.com · 1 app · First open · 💰 yes · senior Dev One · login abhi nahi" in r for r in rows)
    assert rows[-1].startswith("Gone Person") and "Removed" in rows[-1] and "Remove " not in rows[-1] + " "
    assert c["xssText"] and c["imgs"] == 0 and not c["alerted"]   # a name is text, never markup (M1)


def test_owner_team_page_sync_line(run):
    c = run[0]["owner"]
    assert c["syncLine"] == "❌ Team login ki list update nahi hui: policy app ke saath nahi juda 🔄 Update login list" and not c["pill0"]
    assert c["pill"] == "🔐 OTP on" and c["syncGone"]
    assert "🔐 Team login band hai (Cloudflare policy nahi juda)" in c["offLine"] and "data-tm-sync" not in c["offLine"]


def test_owner_team_page_access_editor(run):
    c, keys, cat = run[0]["owner"], run[2], run[3]
    assert [a["n"] for a in c["apps"]] == sorted(x["app_name"] for x in cat) and all(a["icon"] for a in c["apps"])
    by = {a["keys"][0]: a for a in c["apps"]}
    assert sorted(by) == sorted(keys) and by[keys[0]]["on"] == ["view"] and by[keys[1]]["on"] == [""]
    assert by[keys[1]]["hint"] == "First open · Review: Dev Two" and by[keys[0]]["hint"] == ""


def test_owner_team_page_writes(run):
    c, posts, keys = run[0]["owner"], run[1], run[2]
    mine = [(p["path"].rsplit("/", 1)[1], p["body"]) for p in posts if p["case"] == "owner"]
    assert mine == [("sync", {}),
                    ("access", {"email": "dev1@example.com", "key": keys[1], "feat": "firstopen", "mode": "view"}),
                    ("access", {"email": "dev1@example.com", "key": keys[1], "feat": "firstopen", "mode": "review"}),
                    ("person", {"email": "dev1@example.com", "name": "Dev Uno", "senior": None, "money": 0}),
                    ("remove", {"email": "dev2@example.com"}),
                    ("person", {"email": "new@example.com", "name": "New Person", "senior": None, "money": 1}),
                    ("person", {"email": "", "name": "", "senior": None, "money": 0})]
    assert c["accBox"].startswith("Access badlein?") and "Dev One" in c["accBox"] and "First open: — → View" in c["accBox"] and c["accOn"] == "true"
    assert c["toast"] == REFUSE and c["revOn"] == "false"                 # the server's own words; nothing changed here
    assert "name: Dev Uno" in c["saveBox"] and "Dev Uno" in c["rowsSaved"]
    assert c["rmBox"].startswith("Team se hatayein?") and "dev2@example.com" in c["rmBox"] and "Removed" in c["removed"]
    assert "new@example.com" in c["addBox"] and "New Person" in c["rowsAdded"] and not c["addOpen"] and c["addEmail"] == ""
    assert c["emptyToast"] == NO_NAME


def test_owner_team_page_log_in_words(run):
    c, cat = run[0]["owner"], run[3]
    assert [re.sub(r"^.*? · ", "", x, count=1) for x in c["log"][:3]] == ["Login", "Access · %s · First open: View" % cat[0]["app_name"], "Added · Dev One · 💰 no · no senior"]


def test_owner_team_page_hash_and_more_tile(run):
    c = run[0]["owner"]
    assert c["awayHash"] != "#team" and c["away"] == "overview"
    assert c["moreTile"] == "👥 Team" and c["back"] == ["team", "#team"] and c["backStep"] == ["more", ""]


def test_owner_team_page_tapped_control_stays_put(run):
    for k in ("owner", "owner_375"):
        c = run[0][k]
        assert abs(c["editStays"][0] - c["editStays"][1]) <= 1, (k, c["editStays"])
    assert abs(run[0]["owner"]["accStays"][0] - run[0]["owner"]["accStays"][1]) <= 1
    assert abs(run[0]["owner_375"]["segStays"][0] - run[0]["owner_375"]["segStays"][1]) <= 1 and run[0]["owner_375"]["moreTile"]


@pytest.mark.parametrize("case,keys", [("owner", ("dg",)), ("owner_375", ("dg",)), ("team5", ("dgAll", "dgApp")), ("team1_375", ("dgAll", "dgApp"))])
def test_design_guard_team_pages(run, case, keys):
    c = run[0][case]
    for k in keys:
        assert c[k] == {"ids": [], "dump": [], "noIcon": [], "wide": []}, (case, k, c[k])
    w = c.get("width2") or c["width"]
    assert w["sw"] <= w["cw"], (case, w)


def test_partner_has_no_team_page(run):
    c = run[0]["partner"]
    assert not c["navTeam"] and c["landed"] != "team" and c["hash"] != "#team" and not c["teamScreen"] and not c["tmRoot"]
    assert not c["moreTile"] and c["forced"] != "team" and not any(p.startswith("/api/team/") for p in c["reqs"])
