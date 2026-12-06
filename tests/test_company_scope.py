"""⚙️ Accounts & Apps by company (D20b · check C-U2) and the lock card of a company with no data (C-U3), in a real browser. The
engine's own mock build is served on 127.0.0.1 with made-up /api/* answers (partner-a = the root company, partner-b with its own
tree under /t/partner-b/, "nodata" whose tree has no files yet; *@example.test, pub-111… / 222… / 333…); headless Chrome opens
tests/company_scope_check.js, which loads the dashboard in a same-origin iframe per case and reports. Checked:
  C-U2  the owner on a company's page sees only that company's partner row (open), users, Connect and AdMob accounts: a byte search
        of the screen finds no name, host, email or pub id of any other company; "All companies" shows every company, "+ Add partner"
        and every user (D27: inside each of its companies' rows); "＋ Add user" sits in the open company's row only; saving a user of two
        companies keeps the other one;
        the Connect list is asked for the open company only;
  C-U3  a company with no data (a partner's own page while locked, the owner on /t/<id>/ before its first build) shows one lock card:
        the company's name, the run lines word for word as the server gave them, Connect (a partner admin: its own; the owner: that
        company's; a viewer: none), no old sidebar entry, no "Data load nahi ho paya"; it asks again each minute (the lines move) and
        the dashboard opens by itself once the data is in. Nothing leaves this Mac. Skipped where Chrome is missing."""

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

from tests.test_accounts_ui import CHROME, IDS, REG, TYPES, eff_off

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A, B, N = "partner-a", "partner-b", "nodata"
CO = {A: ("Partner A", "a.example.test", "pub-1111111111"), B: ("Partner B", "b.example.test", "pub-2222222222"),
      N: ("Partner N", "n.example.test", "pub-3333333333")}
USERS = [("viewer-a@example.test", "partner_viewer", [A]), ("viewer-b@example.test", "partner_viewer", [B]), ("viewer-n@example.test", "partner_viewer", [N]),
         ("both@example.test", "staff", [A, B]), ("lone@example.test", "staff", [])]
RUN1 = ["Abhi tak koi run nahi chala.", "Agla run: 12:00 IST (har ghante :30 IST pe)"]
RUN2 = ["Run chal raha hai — 11:40 IST se (3 min)", "Step 2/30: Reading AdMob", "Aakhri update 11:42 IST"]


def tenants(stage):
    out = []
    for tid, (name, host, pub) in CO.items():
        t = {"id": tid, "name": name, "host": host, "off": [], "eff_off": eff_off(set()), "accounts": [pub], "locked": False,
             "access": {"state": "ok", "at": "2026-12-04T09:00:00Z"}}
        if tid == N and stage < 3:
            t.update(locked=True, why="no_build", run={"lines": RUN1 if stage < 2 else RUN2})
        out.append(t)
    return out


def api(method, path, query, case, body, st):
    stage = st.get(case, 1)
    if case == "owner_nodata_fail" and path == "/api/admin/users":
        return 500, {"ok": False, "error": "boom"}
    if case == "owner_nodata_fail" and path == "/api/admin/tenants" and not st.get("tfail"):
        st["tfail"] = 1   # the first list fails once
        return 500, {"ok": False, "error": "boom"}
    owner = case.startswith("owner")
    view = {"sections": IDS, "sec": [s["id"] for s in REG["sections"] if s.get("keys")], "tabs_off": []}
    if method == "GET" and path == "/api/me":
        if owner:
            return 200, {"email": "owner@example.test", "role": "owner", "tenant": None, "ro": False, "admin": True, "admin_api": True, "locked": False,
                         "stores": True, **view, "bases": [{"id": "all", "name": "All companies", "base": "/t/all"},
                                                         {"id": A, "name": "Partner A", "base": ""}, {"id": B, "name": "Partner B", "base": "/t/" + B},
                                                         {"id": N, "name": "Partner N", "base": "/t/" + N}]}
        locked = "locked" in case and stage < 3
        role = "partner_viewer" if "viewer" in case else "partner_admin"
        me = {"email": "p@example.test", "role": role, "tenant": {"id": A, "name": "Partner A"}, "ro": True, "admin": False, "admin_api": False,
              "locked": locked, **view}
        if locked:
            me["run"] = {"lines": RUN1 if stage < 2 else RUN2}
        return 200, me
    if method == "GET" and path == "/api/config/status":
        return 200, {"server_save": True, "admin": owner}
    if path.startswith("/api/admin/") and not owner:
        return 403, {"ok": False, "error": "admin_only"}
    if method == "GET":
        if path == "/api/admin/tenants":
            return 200, {"tenants": tenants(stage), "sections": [{"id": s["id"], "label": s["label"], "needs": s["needs"]} for s in REG["sections"]]}
        if path == "/api/admin/users":
            return 200, {"users": [{"email": e, "role": r, "disabled": False, "tenants": ts} for e, r, ts in USERS]}
        if path == "/api/admin/seats":
            return 200, {"used": 3, "limit": 50, "warn": False}
        if path == "/api/connect/list":
            tid = (query.get("tenant") or [A])[0]
            return 200, {"ok": True, "tenant": tid, "accounts": [CO[tid][2]], "products": [{"id": k, "label": v["label"]} for k, v in REG["connect"].items()],
                         "connections": [], "match": {"apps": [], "hints": [], "partial": False}, "reasons": {}}
        return 404, {"ok": False, "error": "not_found"}
    if path == "/api/admin/users":
        return 200, {"ok": True, "user": {"email": body.get("email")}, "access": {"ok": [], "failed": [], "manual": False}}
    return 404, {"ok": False, "error": "not_found"}


def serve(site, posts, gets):
    check_js = open(os.path.join(ROOT, "tests", "company_scope_check.js"), "rb").read()
    lock, st, loads = threading.Lock(), {}, {}
    case_of = lambda h: (re.search(r"(?:^|;\s*)cu2=([^;]*)", h.headers.get("Cookie") or "") or [None, ""])[1]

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
            case = case_of(self)
            if u.path == "/__count":
                return self.send(200, {"loads": loads.get(parse_qs(u.query)["case"][0], 0)})
            if u.path.endswith("/") or u.path.endswith("index.html"):
                loads[case] = loads.get(case, 0) + 1
            if case == "owner_unreadable" and u.path.endswith(("dashboard.json.gz", "dashboard.json")):
                return self.send(200, b"not json at all", "application/octet-stream")
            if u.path == "/__ctl":
                q = parse_qs(u.query)
                st[q["case"][0]] = int(q["stage"][0])
                return self.send(200, {"ok": True})
            if u.path.startswith("/api/"):
                body = {}
                if method == "POST":
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                    with lock:
                        posts.append({"case": case, "path": u.path, "body": body})
                elif u.path == "/api/connect/list":
                    with lock:
                        gets.append({"case": case, "query": u.query})
                return self.send(*api(method, u.path, parse_qs(u.query), case, body, st))
            if u.path == "/__cu2.html":
                return self.send(200, b'<!doctype html><meta charset="utf-8"><body><script src="/__cu2.js"></script>', TYPES[".html"])
            if u.path == "/__cu2.js":
                return self.send(200, check_js, TYPES[".js"])
            m = re.match(r"^/t/([a-z0-9-]+)(/.*)$", u.path)
            rel = (m.group(2) if m else u.path).lstrip("/") or "index.html"
            if m and m.group(1) == N and rel != "index.html" and st.get(case, 1) < 3:
                return self.send(404, b"not found", "text/plain")   # the company's tree has no files yet
            f = os.path.normpath(os.path.join(site, rel))
            if not f.startswith(site + os.sep) or not os.path.isfile(f):
                return self.send(404, b"not found", "text/plain")
            self.send(200, open(f, "rb").read(), TYPES.get(os.path.splitext(f)[1], "application/octet-stream"))

        def do_GET(self):
            self.route("GET")

        def do_HEAD(self):   # the owner's lock card asks whether the data file is there yet
            rel = re.sub(r"^/t/[a-z0-9-]+/", "", urlsplit(self.path).path)
            ok = case_of(self) == "owner_unreadable" or st.get(case_of(self), 1) >= 3 and os.path.isfile(os.path.join(site, rel))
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
    tmp = tmp_path_factory.mktemp("cu2")
    site = str(tmp / "site")
    build_static.build(out_dir=site, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    posts, gets = [], []
    srv = serve(site, posts, gets)
    prof = str(tmp / "chrome")
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                              "--window-size=1600,1000", "--virtual-time-budget=900000", "--dump-dom",
                              "http://127.0.0.1:%d/__cu2.html" % srv.server_port], capture_output=True, text=True, timeout=600)
    finally:
        srv.shutdown()
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'<pre id="cu2">(.*?)</pre>', out.stdout, re.S)
    assert m, "no report from the page: " + out.stderr[-1500:]
    rep = json.loads(html.unescape(m.group(1)))
    assert rep["errors"] == []
    for k, c in rep["cases"].items():
        assert c["errors"] == [] and c.get("pageErrors", []) == [], (k, c["errors"], c.get("pageErrors"))
    return rep["cases"], posts, gets


def others(me):
    """Every identifier of the companies other than `me` (name, host, pub id, their own users' emails)."""
    out = []
    for tid, (name, host, pub) in CO.items():
        if tid != me:
            out += [name, host, pub] + [e for e, _, ts in USERS if ts == [tid]]
    return out


def own(me):
    name, host, pub = CO[me]
    return [name, host, pub] + [e for e, _, ts in USERS if ts == [me]]


@pytest.mark.check("C-U2")
@pytest.mark.parametrize("case,me", [("owner_root", A), ("owner_partner_b", B)])
def test_a_company_page_shows_only_that_company(run, case, me):
    cases, _, _ = run
    c = cases[case]
    assert c["ready"]
    for s in others(me):   # a byte search of the whole screen (markup and text)
        assert s not in c["html"] and s not in c["text"], (case, s)
    for s in own(me):
        assert s in c["html"], (case, s)
    assert [p["text"].split(" ")[0:2] for p in c["partners"]] == [CO[me][0].split(" ")] and c["partners"][0]["open"] and c["partners"][0]["grid"], case
    assert not c["addPartner"], "no + Add partner on one company's page"
    assert sorted(u.split(" ")[0] for u in c["users"]) == sorted(e for e, _, ts in USERS if me in ts), c["users"]
    assert all(u.endswith(" @" + me) for u in c["users"]), c["users"]      # (D27) inside the company's own row
    assert c["connectTenants"] == [me], "only this company's Connect"
    assert c["cards"][0] == "🤝 Partners" and "👥 Users" not in c["cards"] and "🏢 AdMob accounts" in c["cards"], c["cards"]


@pytest.mark.check("C-U12")
@pytest.mark.parametrize("case", ["owner_root", "owner_partner_b", "owner_all"])
def test_the_owners_google_ads_card_is_the_same_in_every_company_view(run, case):
    """D26b: the owner's page has the 🔗 Owner Google Ads (MCC) card above the tab bar in every company view — the root company, a
    partner, All companies — never inside a company's row; one Connect, Google Ads only, on the root company (no tick to change)."""
    cases, _, _ = run
    assert cases[case]["ownCard"] == {"forms": [["hidden:p=ads", "hidden:tenant=" + A]], "title": "🔗 Owner Google Ads (MCC)",
                                      "above": True, "inRow": False, "wraps": 1}, cases[case]["ownCard"]
    # each company's own Connect as before, but the root company's has no Google Ads tick (its owner's Google Ads: the card)
    three = ["admob", "ga4", "ads"]
    want = {"owner_root": {A: ["admob", "ga4"]}, "owner_partner_b": {B: three}, "owner_all": {A: ["admob", "ga4"], B: three, N: three}}[case]
    assert cases[case]["ticks"] == want, cases[case]["ticks"]


@pytest.mark.check("C-U2")
def test_all_companies_lists_every_company_user_and_add_partner(run):
    cases, _, _ = run
    c = cases["owner_all"]
    assert c["ready"] and c["addPartner"]
    assert [p["text"].split(" ")[1] for p in c["partners"]] == ["A", "B", "N"], "one row each (details on a tap)"
    for s in [x for tid in CO for x in own(tid)] + ["both@example.test"]:
        assert s in c["html"], s
    # (D27) each user in the row of every company it has (both@ in A and B); a staff with no company (API only) in none
    assert sorted((u.split(" ")[0], u.split(" @")[1]) for u in c["users"]) == sorted((e, t) for e, _, ts in USERS for t in ts), c["users"]
    assert "lone@example.test" not in c["html"]
    assert sorted(c["connectTenants"]) == sorted(CO), "each company's Connect, as before"


@pytest.mark.check("C-U2")
def test_add_user_starts_on_the_open_company_and_a_save_keeps_the_others(run):
    cases, posts, gets = run
    for case, me in (("owner_root", A), ("owner_partner_b", B)):
        assert cases[case]["addUser"] == [me], case                         # (D27) inside the open company's row only
    assert cases["owner_all"]["addUser"] == list(CO)                        # every company's row its own
    assert cases["owner_root"]["editForm"] == "✏️ Edit user both@example.test ›", "the open company's form edits it ..."
    saved = [p["body"] for p in posts if p["case"] == "owner_root" and p["path"] == "/api/admin/users"]
    assert [(x["email"], sorted(x["tenants"])) for x in saved] == [("both@example.test", [A, B])] * 2 + [("both@example.test", [B])], saved
    # ... its save keeps the other; "+ Add user" with that email keeps it too; Delete removes only the open company (no delete call),
    # after the page's own "Pakka?" box (D28)
    assert cases["owner_root"]["delBox"] == ["Company se hatayein?", "both@example.test · " + CO[A][0]], cases["owner_root"]["delBox"]
    assert not [p for p in posts if p["case"] == "owner_root" and p["path"] == "/api/admin/users/delete"]
    for case, me in (("owner_root", A), ("owner_partner_b", B)):   # Connect is asked for the open company only (D26b: + the root
        # company's, for the owner's own Google Ads card — the same in every company view; none of its other lines drawn: C-U12)
        assert {re.sub(r"^tenant=", "", g["query"]) for g in gets if g["case"] == case} == {me, A}, case


@pytest.mark.check("C-U3")
@pytest.mark.parametrize("case", ["owner_nodata", "owner_nodata_375", "partner_admin_locked", "partner_admin_locked_375", "partner_viewer_locked"])
def test_the_lock_card_is_new_and_has_no_old_view(run, case):
    cases, _, _ = run
    c = cases[case]
    owner = case.startswith("owner")
    assert c["oldNav"] == [], (case, c["oldNav"])           # no sidebar entry, no tab bar, no menu button
    assert c["oldNote"] is False and "Data load nahi ho paya" not in c["bodyText"] and "dashboard.json" not in c["bodyText"]
    assert c["heading"] == "🔒 " + (CO[N][0] if owner else CO[A][0]), "the company's name"
    assert c["title"] == "Data"
    assert c["lines"] == RUN1, "the run lines word for word as the server gave them"
    assert "Ye page har 1 minute me khud dobara dekhta hai; data aate hi dashboard khul jayega." in c["bodyText"]
    for s in (others(N) if owner else others(A) + [CO[N][0]]):
        assert s not in c["html"], (case, s)
    assert c["width"]["sw"] <= c["width"]["cw"] and c["sticksOut"] == [], (case, c["width"], c["sticksOut"])
    def light(x):   # a browser-default box: a checkbox the browser draws, or a light background
        m = re.match(r"rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)", x)
        return x != "none" if not m else min(map(int, m.groups()[:3])) >= 200 and float(m.group(4) or 1) >= 0.5
    assert (c["controls"] or case == "partner_viewer_locked") and not [x for x in c["controls"] if light(x)], c["controls"]
    assert c["sub"] == "", "no 'Not ready yet' under the title: the card says it"
    assert c["logout"] is (not owner), "a partner host's lock page keeps Logout (C-U1); the owner's does not need it"
    if case == "partner_admin_locked" or case == "partner_admin_locked_375":
        assert c["note"] == "Neeche 🔗 Connect se apna Google account jodo.", "no Connect line yet: said once the list is in"
    if case == "partner_viewer_locked":
        assert c["connectForms"] == [] and "Owner se baat karo" in c["bodyText"]
    elif owner:
        assert c["connectForms"] == [N] and c["picker"], "that company's Connect, and the company picker to move on"
    else:
        assert c["connectForms"] == ["(own)"] and not c["picker"]


@pytest.mark.check("C-U3")
@pytest.mark.parametrize("case", ["owner_nodata", "partner_admin_locked"])
def test_the_lock_card_asks_again_each_minute_and_opens_by_itself(run, case):
    cases, _, _ = run
    c = cases[case]
    assert c["moved"] is True and c["lines2"] == RUN2, "the next minute's lines are drawn"
    assert c["opened"] is True, "data in → the dashboard (no lock card)"


@pytest.mark.check("C-U3")
def test_a_partner_with_data_gets_its_dashboard_not_the_card(run):
    cases, _, _ = run
    c = cases["partner_admin_data"]
    assert c["ready"] and not c["lockCard"] and not c["lockmode"]


@pytest.mark.check("C-U2")
def test_connect_returns_to_the_company_whose_connect_was_clicked(run):
    cases, _, _ = run
    c = cases["owner_connect_return"]
    assert (c["path"], c["search"]) == ("/t/partner-b/", ""), c   # (cnBoot drops the query once it has used it)
    assert "Fail ❌ (gmail)" in c["flash"], "the flash is shown in that company's Connect block"
    assert len(c["rows"]) == 1 and "Partner B" in c["rows"][0] and "Partner A" not in c["rows"][0]


@pytest.mark.check("C-U3")
def test_an_unreadable_data_file_is_a_load_error_not_a_lock_card_and_never_reloads(run):
    cases, _, _ = run
    c = cases["owner_unreadable"]
    assert c["note"] and not c["lockCard"] and not c["lockmode"], c
    assert c["loads"] == 1, "no reload loop"


@pytest.mark.check("C-U3")
def test_the_owner_lock_card_is_never_stuck_on_loading(run):
    cases, _, _ = run
    c = cases["owner_nodata_fail"]
    assert c["first"] == "" and not c["loading"] and c["heading"] == "🔒 Partner N", c
    assert c["later"] is True
