"""⚙️ Accounts & Apps, redesigned (D20 · check C-U1), in a real browser. The engine's own mock build (built here in a temp
folder, plus a made-up $ rate table and a longer app list) is served on 127.0.0.1 with made-up /api/* answers (Partner A /
Partner B, *@example.test, a made-up 16-digit account id); headless Chrome opens tests/accounts_ui_check.js, which loads the dashboard in a
same-origin iframe per case (the owner at 375 / 1000 / 1470 px, a partner admin at 375 / 1470, and a locked partner admin's
"Data not ready" page — its data refused — at 375 / 1470), taps through the screen and reports. Checked:
  * no browser-default control: every visible input / select / button / checkbox has the dashboard's dark style;
  * one row per partner, per user and per AdMob account; a partner's details (OTP line, sections, Connect) and an account's
    apps only after a tap on its row;
  * everything is still reachable and wired: section switch, Add partner, Edit / Save / Delete user, 🔄 OTP login, Connect,
    the seat line, account name + Save names, app tick + Save app selection, Select / Clear all, the $ rate Edit + Save, and
    Logout on a partner's address — each POST checked as the local server received it;
  * nothing scrolls sideways at 375 / 1000 / 1470 with every fold open;
  * a tapped section switch and a tapped app tick stay where they were (≤ 3 px) after the screen is drawn again;
  * the screen's name once (the top bar); on Alerts and Recommendations too (they drew it again under the bar);
  * (D23, check C-U6 — the design guard) Partner A's Connect list is as long as a real one (three logins in every state, long
    names and packages, a Match with hints); with EVERY fold open — the inner ones too (each login, its IDs, the Match: the D20
    check opened the rows only, so the raw "Kya mila" dump inside never met it) — and on every screen (each All-apps tab, each
    tab of one app, each left-nav page, each drill screen a tap opens (Date-wise, an ad unit's Report card, 📡 Bid requests,
    Countries) — with the button expanders tapped open too, and the panel the screen's first row opens: an app's drawer,
    Review's full card; 375 + 1470 px, owner + partner admin): no raw technical id (or a Google Ads customer id a login found)
    outside an id chip, no text dump, no app name without a logo in its own part of the screen, nothing — no element, no line of
    text — past the screen's edge or cut off by a box, no panel scrolling sideways. Each login is one row (its Gmail + a pill
    per product); its Kya mila is ONE line per app across AdMob / GA4 / Ads, each with its logo. The guard's rules are
    tests/design_guard.js; the owner's All companies page (/t/all/ joins each company's own files) runs them in
    tests/test_company_switch.py. The account id is a real-format one (the mock build's "pub-mock", swapped), so a raw account
    id anywhere fails the guard. The designer's layout rules are measured too: on a phone each row's name alone on its line; an
    IDs row's logo in its gutter, chips from the name's edge (one column on a wide screen); an id chip breaks only after its ':'
    '~' '/'; a $ rate month on one line. The guard's id rule is itself checked on a known case (an id a <wbr> splits, outside a
    chip). Not covered: a second app's tabs and other rows' panels (the same code), an accordion that keeps only its last
    expander open, a partner viewer's screen (the same rows without Connect), a raw ad unit id (the mock's unit ids are "ca~…",
    not real-format), and what the mock build has no data for (Audience, First open, Screens, CPI vs eCPM, Bid requests' table —
    no mediation_daily.json: its empty state only — and an app's drawer): before a push the same rule file runs on a copy of
    live data — _work/tools/d23_scan.
  * (D28, check C-U11) the in-page "Pakka?" box before each action that changes a company — Add partner, a user added, its role
    changed, taken off one company, deleted, a section switched, a Connect line disconnected (the owner; a partner's admin its own
    line): what it says, the design guard on it at 375 / 1000 / 1470, it fits the window and holds the focus, the page under it
    does not move; "Ruko" / Esc sends nothing (a switch goes back, the focus back on the tapped control), "Haan" sends it; the
    browser's own confirm() is never used; Connect, 🔄 OTP and the Save buttons go straight on (no box). Back from Google
    (?cn=ok&row=<id>): a new Gmail's line waits for its "Haan" — its box (the Gmail, the company, per AdMob account what Haan does
    and why not, GA4 / Ads found); ✕ → the line and its partner's row say it waits ("Pakka karein" on the line, the next-step pill,
    the run line); Haan → POST confirm, the line joins; Nahi (its partner's admin) → the line goes; the owner's waiting line on the
    partner's page has no Pakka karein / Disconnect; a line already confirmed: "Theek hai" only, nothing sent. Not covered: the
    redirect to the clicked partner's own page (no bases in this mock), the wheel / swipe hold under the box.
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
from datetime import date, datetime, timezone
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


# (D23) a real-format account id for the mock build's "pub-mock" (swapped in its files): the guard's id rule meets it
PUB_A, PUB_B = "pub-" + "3" * 16, "pub-" + "4" * 16


def swap_pub(site, pub):
    """The mock build's account id "pub-mock" → `pub` in every file of the built site (a .gz one unpacked first)."""
    n = 0
    for d, _, fs in os.walk(site):
        for fn in fs:
            p = os.path.join(d, fn)
            raw = open(p, "rb").read()
            gz = fn.endswith(".gz")
            body = gzip.decompress(raw) if gz else raw
            if b"pub-mock" in body:
                body = body.replace(b"pub-mock", pub.encode())
                open(p, "wb").write(gzip.compress(body) if gz else body)
                n += 1
    return n


TENANTS = [
    {"id": "partner-a", "name": "Partner A", "host": "a.example.test", "off": [], "eff_off": [], "accounts": [PUB_A],
     "locked": False, "access": {"state": "ok", "at": "2026-07-22T09:00:00Z"},
     # D26: an open partner whose last run failed (the Worker's lines: the stage it stopped at)
     "run": {"lines": ["Pichhla run poora nahi hua.", "Ruka: Final checks", "Agla run: 15:30 IST (har ghante :30 IST pe)",
                       "Aakhri update 15:16 IST"]}},
    {"id": "partner-b", "name": "Partner B", "host": "b.example.test", "off": ["roas"], "eff_off": eff_off({"roas"}), "accounts": [],
     "locked": True, "why": "other_accounts", "access": {"state": "none"}},
    # D26: an open partner whose runs are fine (Partner A's last one failed)
    {"id": "partner-c", "name": "Partner C", "host": "c.example.test", "off": [], "eff_off": [], "accounts": [PUB_B],
     "locked": False, "access": {"state": "ok", "at": "2026-07-22T09:00:00Z"}},
    # (D27, C-U6) a new partner before its first data, its row with the longest pills one carries: its OTP list not updated, its
    # user's login pending, not connected — and the Worker's own words for its run line and the OTP error (made-up names)
    {"id": "partner-d", "name": "Partner D", "host": "d.example.test", "off": [], "eff_off": [], "accounts": [], "locked": True, "why": "no_build",
     "run": {"k": "connect", "lines": ["AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega."]},
     "access": {"state": "error", "made": True, "why": "http_502",
                "msg": "Cloudflare Access me OTP login set/update nahi hua (http_502) — 🔄 dobara dabao"}},
]
# D23 (check C-U6): Partner A's Connect list as long as a real one — three Google logins in every state a row can be in, long
# names and packages, a Match with hints — so the design guard meets what a reader meets. Made-up values; ids built at run time.
def _pub16(d):
    return "pub-" + str(d) * 16


def _app16(d, n):
    return "ca-app-" + _pub16(d) + "~" + str(n) * 10


AT = "2026-07-22T09:00:00.000Z"
LONG = [("Example Zorblax Notes & Sketchbook Organizer — Long Name", "com.example.zorblax.notes.sketchbook.organizer.longname"),
        ("Example Quindle Glimmer Board & Tally Hub", "com.example.quindle.glimmer.tallyhub"),
        ("Example Vorpal Brindle Tracker & Ledger Book", "com.example.vorpal.brindle.trackerledger.book"),
        ("Example Snerkle Sum Box — Quix & Tally", "com.example.snerkle.sumbox.quix.tally"),
        ("Example Flumox Ringer & Nudge Pad", "com.example.flumox.ringer.nudgepad")]


def _it(product, state, text, found=None, error=None):
    it = {"product": product, "state": state, "error": error, "text": text, "due": False}
    if found is not None:
        it["found"] = dict({"at": AT, "error": None, "truncated": False}, **found)
    return it


def _prop(n, name, pkg, fb=True, fa=True, err=None):
    p = {"id": "properties/%d" % (4000000 + n), "name": name, "firebase_project": "projects/%d" % (9000000 + n) if fb else None,
         "streams": [{"id": "properties/%d/dataStreams/%d" % (4000000 + n, 7000000 + n), "platform": "ANDROID", "package": pkg,
                      # as long as a real one (a 12-digit project number): at 375 px it needs a second line
                      "firebase_app": "1:%d:android:%s" % (900000000000 + n, "0123456789abcdef"[n % 16] * 22) if fa else None}]}
    if err:
        p = {"id": p["id"], "name": name, "err": err}
    return p


CN_ROWS = [
    {"id": "cn_rowa0123456789ab", "owner_made": False, "disconnected": False, "needs_update": [], "gmail": "partner.admin.with.a.long.address@example.test",
     "items": [
         _it("admob", "ok", "Jud gaya ✅", {"accounts": [
             {"id": _pub16(1), "apps_total": 4, "ad_units_total": 11, "apps": [
                 {"id": _app16(1, 1), "platform": "ANDROID", "store_id": LONG[0][1], "name": LONG[0][0]},
                 {"id": _app16(1, 2), "platform": "ANDROID", "store_id": LONG[1][1], "name": LONG[1][0]},
                 {"id": _app16(1, 3), "platform": "IOS", "store_id": "1234567890", "name": "Example iOS Twin"},
                 {"id": _app16(1, 4), "platform": "ANDROID", "store_id": None, "name": "Example App Without A Store Link"}]},
             {"id": PUB_A, "apps_total": 0, "ad_units_total": 0, "apps": []}]}),
         _it("ga4", "ok", "Jud gaya ✅", {"accounts": [
             {"id": "accounts/31000001", "name": "Default Account for Firebase", "properties": [
                 _prop(1, "example-zorblax---studio-with-a-long-name", LONG[0][1]), _prop(2, "example-quindle---studio", LONG[1][1], fa=False),
                 _prop(3, "example-vorpal---studio", LONG[2][1], fb=False, fa=False), _prop(4, "example-snerkle---studio", LONG[3][1])]},
             {"id": "accounts/31000002", "name": "Second Example GA Account", "properties": [_prop(5, "example-flumox---studio", LONG[4][1], err="google")]}]}),
         _it("ads", "ok", "Jud gaya ✅", {"customers": [
             {"id": "5550000001", "name": "Example Ads Manager Account With A Long Name", "manager": True, "children_total": 2, "children": [
                 {"id": "5550000002", "name": "Example Ads Child One", "manager": False, "apps": [{"store_id": LONG[0][1], "store": "GOOGLE_APP_STORE"}]},
                 {"id": "5550000003", "name": "Example Ads Child Two", "manager": False, "apps": [{"store_id": "1234567890", "store": "APPLE_APP_STORE"}]}]},
             {"id": "5550000004", "name": "Example Ads Direct Account", "manager": False, "apps": [{"store_id": LONG[2][1], "store": "GOOGLE_APP_STORE"},
                                                                                                    {"store_id": LONG[4][1], "store": "GOOGLE_APP_STORE"}]}]})]},
    {"id": "cn_rowb0123456789ab", "owner_made": False, "disconnected": False, "needs_update": ["ads"], "gmail": "second.login.with.a.long.address@example.test",
     "items": [_it("admob", "error", "Fail ❌ (is Google account ko access nahi mila)", error="no_access"),
               _it("ga4", "skipped", "Nahi juda (Google pe Allow nahi hua)"), _it("ads", "pending", "Jod raha hai…")]},
    {"id": "cn_rowc0123456789ab", "owner_made": False, "disconnected": True, "needs_update": [], "gmail": None,
     "items": [_it("admob", "ok", "Jud gaya ✅")]}]
CN_MATCH = {"apps": [{"package": LONG[0][1], "admob": [_app16(1, 1)], "ga4": ["properties/4000001"], "firebase": ["x"], "ads": ["5550000002"]},
                     {"package": LONG[1][1], "admob": [_app16(1, 2)], "ga4": ["properties/4000002"], "firebase": [], "ads": []},
                     {"package": LONG[2][1], "admob": [], "ga4": ["properties/4000003"], "firebase": [], "ads": ["5550000004"]},
                     {"package": LONG[3][1], "admob": [], "ga4": ["properties/4000004"], "firebase": ["x"], "ads": []},
                     {"package": LONG[4][1], "admob": [], "ga4": [], "firebase": [], "ads": ["5550000004"]}],
            "hints": [{"code": "admob_no_firebase", "text": "AdMob↔Firebase link baaki ho sakta hai", "package": LONG[1][1]},
                      {"code": "ga4_no_firebase", "text": "GA4 property ka Firebase link baaki", "property": "properties/4000003"},
                      {"code": "admob_no_firebase", "text": "AdMob↔Firebase link baaki ho sakta hai", "package": "com.example.not.in.the.match.list"}],
            "partial": False}
CN_REASONS = {"no_access": "is Google account ko access nahi mila", "google": "Google se jawab nahi mila — thodi der baad dobara try karo"}


PEND = "cn_rowp0123456789ab"
PEND_GMAIL = "new.login.connected.by.mistake@example.test"
# (D28, C-U11) GATE.confirm in tenant.js: a company's run line while its Gmail waits for its "Haan"
CONFIRM_LINE = "AdMob Connect pakka karna baaki — \"Pakka karein\" ke baad agle run (har ghante :30 IST pe) me pehla data banega."


def cn_pend(owner_made, marks):
    """(D28) A new Gmail's Connect line back from Google, waiting for its "Haan": per AdMob account the Worker's mark (what Haan does)."""
    return {"id": PEND, "owner_made": owner_made, "disconnected": False, "needs_update": [], "pending": True,
            "gmail": PEND_GMAIL, "marks": marks,
            "items": [_it("admob", "ok", "Jud gaya ✅", {"accounts": [{"id": a, "apps_total": 0, "ad_units_total": 0, "apps": []} for a in marks]}),
                      _it("ga4", "ok", "Jud gaya ✅", {"accounts": [{"id": "accounts/31000009", "name": "Example GA Account", "properties": [
                          _prop(6, "example-pending---studio", "com.example.pending.app")]}]}),
                      _it("ads", "skipped", "Nahi juda (Google pe Allow nahi hua)")]}


# owner_ret: the owner's own Connect for Partner D (a new partner); partner_ret: Partner A's admin's, and the owner's line for
# Partner A waiting too (a partner host gets an owner-made line as status only: no Gmail, no found, no marks)
PEND_D = cn_pend(True, {_pub16(5): "join", _pub16(6): "other", _pub16(7): "root", _pub16(8): "away"})
PEND_A = cn_pend(False, {PUB_A: "this", _pub16(6): "other", _pub16(7): "root", _pub16(9): "hold"})
PEND_A_OWNER = {"id": "cn_rowq0123456789ab", "owner_made": True, "disconnected": False, "needs_update": [], "pending": True,
                "items": [{"product": "admob", "state": "ok", "error": None, "text": "Jud gaya ✅"}]}
STATE = {}   # (D28) per case: the lines confirmed / deleted in this run

# (D26b, C-U12) owner_mcc*: Partner A is the root company (its base "/"); the owner's own Google Ads (MCC) lines on it, marked
# owner_ads as the Worker marks them — one joined (a manager account, two children, long names), one disconnected; owner_mccret: a
# new one back from Google, waiting for its Haan
OA_ON, OA_OFF, OA_NEW = "cn_rowm0123456789ab", "cn_rown0123456789ab", "cn_rowo0123456789ab"
OA_GMAIL, OA_OLD_GMAIL, OA_NEW_GMAIL = "owner.mcc.login.with.a.long.address@example.test", "owner.old.mcc.login@example.test", "owner.second.mcc.login@example.test"
OA_FOUND = {"customers": [{"id": "5550000011", "name": "Example Owner Manager Account With A Long Name", "manager": True, "children_total": 2, "children": [
    {"id": "5550000012", "name": "Example Owner Child One", "manager": False, "apps": [{"store_id": LONG[0][1], "store": "GOOGLE_APP_STORE"}]},
    {"id": "5550000013", "name": "Example Owner Child Two", "manager": False, "apps": [{"store_id": LONG[3][1], "store": "GOOGLE_APP_STORE"}]}]}]}


def oa_line(id, gmail, **kw):
    return dict({"id": id, "owner_made": True, "owner_ads": True, "disconnected": False, "needs_update": [], "gmail": gmail,
                 "items": [_it("ads", "ok", "Jud gaya ✅", OA_FOUND)]}, **kw)


OA_LINES = [oa_line(OA_ON, OA_GMAIL), oa_line(OA_OFF, OA_OLD_GMAIL, disconnected=True, items=[_it("ads", "ok", "Jud gaya ✅")])]
OA_BASES = [{"id": "partner-a", "name": "Partner A", "base": ""}, {"id": "partner-c", "name": "Partner C", "base": "/t/partner-c"}]


def cn_rows(tid, case):
    """A company's Connect lines as the Worker sends them: the owner's host adds who tapped Connect and when; (D28) a line
    confirmed in this run is used (no pending, no marks), a deleted one is gone."""
    owner = case.startswith("owner")
    rows = list(CN_ROWS) if tid == "partner-a" else []
    if case.startswith("owner_ret") and tid == "partner-d":
        rows.append(PEND_D)
    if case.startswith("partner_ret") and tid == "partner-a":
        rows += [PEND_A, PEND_A_OWNER]
    if case.startswith("owner_mcc") and tid == "partner-a":
        rows += OA_LINES + ([oa_line(OA_NEW, OA_NEW_GMAIL, pending=True)] if case.startswith("owner_mccret") else [])
    st = STATE.get(case, {})
    rows = [{k: v for k, v in r.items() if k not in ("pending", "marks")} if r["id"] in st.get("confirm", ()) else r
            for r in rows if r["id"] not in st.get("delete", ())]
    return [dict(r, consent_by="admin@example.test", consent_at=AT) if owner and "gmail" in r else r for r in rows]


def tenants(case):
    """(D28) owner_ret: Partner D's run line waits for the Haan; once it is given the account it marked "join" is Partner D's."""
    if not case.startswith("owner_ret"):
        return TENANTS
    done = PEND in STATE.get(case, {}).get("confirm", ())
    run = {"k": "wait", "lines": ["Agla run: 19:30 IST (har ghante :30 IST pe)"]} if done else {"k": "confirm", "lines": [CONFIRM_LINE]}
    return [dict(t, run=run, accounts=[_pub16(5)] if done else []) if t["id"] == "partner-d" else t for t in TENANTS]


def cn_list(tid, case):
    a = tid == "partner-a"
    return {"ok": True, "tenant": tid, "accounts": next((t["accounts"] for t in tenants(case) if t["id"] == tid), []),
            "products": [{"id": k, "label": v["label"]} for k, v in REG["connect"].items()], "connections": cn_rows(tid, case),
            "match": CN_MATCH if a else {"apps": [], "hints": [], "partial": False}, "reasons": CN_REASONS}


def cn_answer(case, body, what):
    """(D28) POST /api/connect/confirm | delete {id}: kept for the rest of the run; the answer is the line's company list."""
    owner = case.startswith("owner")
    tid = next((t["id"] for t in TENANTS if (owner or t["id"] == "partner-a") and any(r["id"] == body.get("id") for r in cn_rows(t["id"], case))), None)
    if tid is None:
        return 404, {"ok": False, "error": "not_found"}
    STATE.setdefault(case, {}).setdefault(what, set()).add(body["id"])
    return 200, {"ok": True, ("confirmed" if what == "confirm" else "deleted"): 1, **cn_list(tid, case)}


# (D27) each user's last OTP login per company (GET users "logins"); the staff of both partners is drawn in both rows
USERS = [{"email": "viewer@example.test", "role": "partner_viewer", "disabled": False, "tenants": ["partner-a"], "logins": {"partner-a": "2026-07-22T09:00:00.000Z"}},
         {"email": "staff@example.test", "role": "staff", "disabled": False, "tenants": ["partner-a", "partner-b"], "logins": {}},
         {"email": "pending.admin@example.test", "role": "partner_admin", "disabled": False, "tenants": ["partner-d"], "logins": {}}]


def me(case):
    view = {"sections": IDS, "sec": [s["id"] for s in REG["sections"] if s.get("keys")], "tabs_off": []}
    if case.startswith("owner"):
        return {"email": "owner@example.test", "role": "owner", "tenant": None, "ro": False, "admin": True, "admin_api": True,
                "locked": False, "stores": True, **view, **({"bases": OA_BASES} if case.startswith("owner_mcc") else {})}
    lock = case.startswith("partner_lock")      # a partner whose first build has not run: the lock card, Connect below it
    return {"email": "admin@example.test", "role": "partner_admin", "tenant": {"id": "partner-a", "name": "Partner A"}, "ro": True,
            "admin": False, "admin_api": False, "locked": lock, **view,
            **({"run": {"lines": ["Abhi tak koi run nahi chala.", "Agla run: 15:30 IST (har ghante :30 IST pe)"]}} if lock else {})}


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
            return 200, {"tenants": tenants(case), "sections": [{"id": s["id"], "label": s["label"], "needs": s["needs"]} for s in REG["sections"]],
                         "zone": "example.test"}   # (D25: the owner host's domain — the Add partner box shows it and adds it)
        if path == "/api/admin/users":
            return 200, {"users": USERS}
        if path == "/api/admin/seats":
            return 200, {"used": 46, "limit": 50, "warn": True}
        if path == "/api/connect/list":
            return 200, cn_list((query.get("tenant") or ["partner-a"])[0], case)
        return 404, {"ok": False, "error": "not_found"}
    if path in ("/api/connect/confirm", "/api/connect/delete"):
        return cn_answer(case, body, path.rsplit("/", 1)[1])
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
    dg_js = open(os.path.join(ROOT, "tests", "design_guard.js"), "rb").read()   # the shared design guard (C-U6)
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
                return self.send(200, b'<!doctype html><meta charset="utf-8"><body><script src="/__dg.js"></script><script src="/__cu1.js"></script>', TYPES[".html"])
            if u.path == "/__cu1.js":
                return self.send(200, check_js, TYPES[".js"])
            if u.path == "/__dg.js":
                return self.send(200, dg_js, TYPES[".js"])
            if case.startswith("partner_lock") and u.path.endswith((".json", ".json.gz")):
                return self.send(403, {"ok": False, "error": "locked"})   # a locked partner's data: refused (the Worker's gate)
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
    from admob_iq import build_static, dash_split
    tmp = tmp_path_factory.mktemp("cu1")
    site = str(tmp / "site")
    build_static.build(out_dir=site, data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    assert swap_pub(site, PUB_A) >= 2
    p = os.path.join(site, "dashboard.json.gz")   # + a $ rate table and 24 more apps (a long picker: a tick mid-page)
    with gzip.open(p, "rt", encoding="utf-8") as f:
        d = json.load(f)
    d["fx_month"] = {"r": {"2026-05": 84.1, "2026-06": 85.2, "2026-07": 85.9}, "src": {"2026-05": "finance", "2026-06": "sheet", "2026-07": "auto"},
                     "prov": "2026-07", "fin_at": "2026-07-22T10:00:00Z", "cfg": {"manual": {}}}
    d["apps_catalog"] += [{"account_id": PUB_A, "app_id": "app~e%02d" % i, "app_name": "Example App %02d" % i, "rev": 100 - i,
                           "selected": True, "account_decided": False} for i in range(1, 25)]
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(d, f)
    dash_split.write(site, build_static._shipgz)   # (the parts the page reads, of this file)
    # D23 (C-U6): the Review screens with their cards — the engine's own review step on this build (the small-app line moved
    # under its 2 apps, so they get cards), so the guard meets the Review cards and the full card a row opens
    from admob_iq.review import apps as rv_apps
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("REVIEW_ENABLED", "true")
        mp.setenv("REVIEW_READY_IST", "00:00")
        mp.delenv("REVIEW_REBUILD_DAY", raising=False)
        mp.setattr(rv_apps, "CHHOTI", 0.01)
        now = datetime(2026, 7, 23, 5, 0, tzinfo=timezone.utc)
        assert build_static._review_step(d, str(tmp / "data"), site, now=now) == ["/review/*"]
        assert build_static._review_studio_step(d, str(tmp / "data"), site, build_static.settings(), ran=True, now=now) == ["/review/*"]
    posts = []
    STATE.clear()
    srv = serve(site, posts)
    prof = str(tmp / "chrome")
    try:
        out = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
                              "--disable-extensions", "--disable-background-networking", "--disable-component-update", "--disable-sync",
                              "--user-data-dir=" + prof, "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
                              "--window-size=1600,1000", "--virtual-time-budget=900000", "--dump-dom",   # (D23: + 29 screens × 4 cases)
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
        assert [r["text"].split(" ")[0:2] for r in c["partners"]] == [["Partner", "A"], ["Partner", "B"], ["Partner", "C"], ["Partner", "D"]], k
        a, b, cc, d = (r["text"] for r in c["partners"])
        for want in ("a.example.test", "🔐 OTP on", "⚠️ Update failed", "🔗 2 connected", "1 account ·", "16/16 sections on"):   # (D23: 3 logins, 1 disconnected; D26: its last run failed)
            assert want in a, (k, want, a)
        for want in ("c.example.test", "🔐 OTP on", "✅ Open", "🔗 Not connected", "1 account ·", "16/16 sections on"):
            assert want in cc, (k, want, cc)
        for want in ("b.example.test", "🔐 OTP off", "🔒 Locked", "🔗 Not connected", "0 accounts ·"):
            assert want in b, (k, want, b)
        for want in ("d.example.test", "🔐 OTP not updated", "⏳ User ka login baaki", "🔗 Not connected", "0 accounts · 16/16 sections on"):   # (D27)
            assert want in d, (k, want, d)
        # D26: an open partner's failed run — its row's one status pill says so (not ✅ Open), its details say open + the
        # run's lines (the stage it stopped at); an open partner whose runs are fine, a locked one and a new one: none of it
        la, lb, lc, ld = (r["line"] for r in c["partners"])
        assert "✅ Open" not in a and "Update failed" not in b + cc + d, (k, a, b, cc, d)
        for want in ("✅ Open", "Pichhla run poora nahi hua.", "Ruka: Final checks", "Aakhri update 15:16 IST",
                     "Website pe pichhla sahi data dikh raha hai"):
            assert want in la, (k, want, la)
        assert "✅ Open" in lc and not any(x in lb + lc + ld for x in ("Ruka", "Pichhla run", "pichhla sahi data")), (k, lb, lc, ld)
        # (D27) each partner's users inside its row: email · role · its last login on that partner (IST); a staff of both in both
        assert [(u["text"].split(" ")[0], u["edit"], u["del"], u["t"]) for u in c["users"]] == [
            ("viewer@example.test", True, True, "partner-a"), ("staff@example.test", True, True, "partner-a"), ("staff@example.test", True, True, "partner-b"),
            ("pending.admin@example.test", True, True, "partner-d")], k
        assert re.search(r"Partner viewer · login .*14:30 IST", c["users"][0]["text"]), c["users"]
        assert "Staff · login abhi nahi" in c["users"][1]["text"] and "Staff · login abhi nahi" in c["users"][2]["text"], c["users"]
        assert "Partner admin · login abhi nahi" in c["users"][3]["text"], c["users"]
        assert len(c["accounts"]) == 1 and PUB_A in c["accounts"][0]["text"] and "26/26 visible" in c["accounts"][0]["text"], k
        assert c["closed"] == {"partner": True, "account": True}, k        # nothing of a row's details before its tap ...
        assert c["opened"] == {"partner": True, "account": True}, k        # ... all of it after
    for k in ("owner_1000", "owner_1470"):                                 # a wide screen: each row one line (a 2nd line ≥ 61 px) ...
        rows = cases[k]["partners"] + cases[k]["accounts"] + cases[k]["users"]
        # ... but at 1000 px the row with the most pills (D: OTP not updated + login baaki + Not connected): its count line goes under
        two = [r for r in rows if k == "owner_1000" and r["text"].startswith("Partner D ")]
        assert len(two) == (k == "owner_1000") and all(r["h"] <= 70 for r in two), (k, [(r["text"][:40], r["h"]) for r in two])   # two lines at most
        assert all(r["h"] <= 56 for r in rows if r not in two), (k, [(r["text"][:40], r["h"]) for r in rows])


@pytest.mark.check("C-U1")
def test_every_action_still_there_and_wired(run):
    cases, posts = run
    for k in OWNER:
        h = cases[k]["hooks"]
        assert "46 / 50" in h["seatLine"], k
        assert h["addPartner"] and h["addUser"] and h["edit"] and h["del"] and h["accName"] and h["selectAll"], k
        assert h["userForms"] == ["uf:" + t["id"] + "|" + t["id"] for t in TENANTS], k     # (D27) each partner its own "＋ Add user"
        assert h["otp"] == 2 and h["sections"] == len(TENANTS) * len(IDS) and h["appTicks"] == 26, k   # (D27) 🔄 OTP only on trouble: off (B), list not updated (D)
        assert h["connect"] == ["/api/connect/start|get|" + t["id"] for t in TENANTS], k
        assert h["saveNames"] and h["saveApps"] and h["fxSave"], k
        assert cases[k]["fxEdit"] and cases[k]["fxInput"], k
        assert cases[k]["editForm"] == {"email": False, "role": "partner_viewer", "open": True, "sum": "✏️ Edit user viewer@example.test ›"}, k
        got = [(p["path"], p["body"]) for p in posts if p["case"] == k]
        sec = [b for p, b in got if p == "/api/admin/sections"]
        assert len(sec) == 1 and set(sec[0]) == {"tenant", "section", "on"} and sec[0]["on"] is False, (k, sec)
        rest = [(p, b) for p, b in got if p != "/api/admin/sections"]
        assert [p for p, _ in rest] == ["/api/admin/tenants", "/api/admin/users", "/api/admin/users", "/api/admin/users", "/api/admin/users/delete",
                                        "/api/admin/access", "/api/config/save", "/api/config/save", "/api/config/save", "/api/connect/delete"], (k, rest)
        assert rest[0][1] == {"id": "partner-c", "name": "Partner C", "host": "c.example.test"}
        assert rest[1][1] == {"email": "viewer@example.test", "role": "partner_admin", "tenants": ["partner-a"]}       # (D28) its role changed
        assert rest[2][1] == {"email": "new.user@example.test", "role": "partner_viewer", "tenants": ["partner-b"]}    # (D28) a new user of B
        assert rest[3][1] == {"email": "staff@example.test", "role": "staff", "tenants": ["partner-a"]}   # (D27) Delete in B: off B, A kept
        assert rest[4][1] == {"email": "viewer@example.test"} and rest[5][1] == {"tenant": "partner-b"}    # its only company: deleted
        assert [b["file"] for _, b in rest[6:9]] == ["account_names", "selected_apps", "fx_month"], k
        assert rest[6][1]["content"]["ops"] == [{"path": [PUB_A], "value": "Main Demo"}]
        assert rest[8][1]["content"]["op"] == {"m": "2026-07", "rate": 86.4}
        assert rest[9][1] == {"id": "cn_rowb0123456789ab"}                                                  # (D28) a line disconnected
    for k in PARTNER:                                                       # a partner's address: Logout + its Connect card, read-only apps
        c = cases[k]
        assert c["logout"] and c["connect"] and not c["puRoot"] and c["saveVisible"] == [], k
        assert c["opened"]["account"] and c["closed"]["account"], k
    assert not [p for p in posts if p["case"] in PARTNER], "a partner page posts nothing here (its Disconnect: Esc)"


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


# ── D23 (check C-U6): the design guard — Accounts & Apps with every fold open (the inner ones too), and every screen ─────────
@pytest.mark.check("C-U6")
def test_design_guard_accounts_and_apps_with_every_fold_open(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        c = cases[k]
        assert c["folds"]["open"] == c["folds"]["all"] and c["folds"]["all"] >= (10 if k in OWNER else 6), (k, c["folds"])   # every fold, the inner ones too (D24: $ rate is a tab, no fold)
        assert c["design"] == {"ids": [], "dump": [], "noIcon": [], "wide": []}, (k, c["design"])
        assert c["selfId"] == 1, (k, c["selfId"])   # the guard itself: an id split by a <wbr> outside a chip is caught, in a chip not


@pytest.mark.check("C-U6")
def test_connect_each_login_one_row_each_app_one_line_with_its_logo(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        cn = cases[k]["cn"]
        assert [x["name"] for x in cn["logins"]] == ["partner.admin.with.a.long.address@example.test",
                                                    "second.login.with.a.long.address@example.test", "AdMob"], k    # no Gmail: its products
        assert [x["pills"] for x in cn["logins"]] == [["AdMob ✓", "Firebase + GA4 ✓", "Google Ads ✓"],
                                                     ["AdMob ✗", "Firebase + GA4 —", "Google Ads …", "Update"],
                                                     ["Disconnected", "🔄 Gmail jodo"]], k
        assert cn["appsNoLogo"] == [] and cn["chips"] >= 20, (k, cn)
        # each login's Kya mila: ONE line per app across AdMob / GA4 / Ads (plan D23) — no app twice, every line its logo; a grey
        # ✗ only on an Android line with its package where the product read all it found (GA4 here did not: one property failed
        # — so no GA4 ✗ and no Firebase ✗; AdMob neither: an app with no store link may be any package); Firebase ✓ only from the
        # stream's own Firebase app (a linked property whose stream names none: no pill)
        assert cn["lines"] == [[
            LONG[0][0] + " | " + LONG[0][1] + " | AdMob ✓ Firebase ✓ GA4 ✓ Google Ads ✓",
            LONG[1][0] + " | " + LONG[1][1] + " | AdMob ✓ GA4 ✓ Google Ads ✗",
            "Example iOS Twin | 1234567890 | iOS AdMob ✓ Google Ads ✓",
            "Example App Without A Store Link |  | AdMob ✓ Store link nahi",
            "example-vorpal---studio | " + LONG[2][1] + " | GA4 ✓ Google Ads ✓",
            "example-snerkle---studio | " + LONG[3][1] + " | Firebase ✓ GA4 ✓ Google Ads ✗",
            LONG[4][1] + " |  | Google Ads ✓"], [], []], (k, cn["lines"])
        assert len(cn["match"]) == 5 and cn["match"][0].endswith("| AdMob ✓ Firebase + GA4 ✓ Google Ads ✓"), (k, cn["match"])
    for k in ("owner_1470", "partner_admin_1470"):                                                       # a wide screen: a login is one line
        assert all(x["h"] <= 56 for x in cases[k]["cn"]["logins"]), (k, cases[k]["cn"]["logins"])


@pytest.mark.check("C-U6")
def test_design_guard_on_a_locked_partners_data_not_ready_page(run):
    cases, _ = run
    for k in ("partner_lock_375", "partner_lock_1470"):    # what a new partner meets first: the lock card, Connect below it
        c, L = cases[k], cases[k]["lock"]
        assert c["folds"]["open"] == c["folds"]["all"] >= 4, (k, c["folds"])
        assert c["design"] == {"ids": [], "dump": [], "noIcon": [], "wide": []}, (k, c["design"])
        assert L["card"] == "Abhi tak koi run nahi chala. Agla run: 15:30 IST (har ghante :30 IST pe)" and L["pill"] == "Data not ready", (k, L)
        assert L["connect"] and L["logout"] and L["logins"] >= 3 and L["sw"] <= L["cw"], (k, L)


@pytest.mark.check("C-U6")
def test_the_designers_layout_rules_hold_on_the_real_layout(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        L = cases[k]["lay"]
        assert len(L["idr"]) >= 10 and all(a and b and d and e for a, b, _, d, e in L["idr"]), (k, L["idr"])   # the logo in the gutter, chips from the name's edge, in their box, the name on the 1st chip's line
        assert L["chipSplit"] == [] and L["gh"] == ["500"], (k, L["chipSplit"], L["gh"])     # an id breaks only at a <wbr>; a quiet account line
        assert not any(L["fxMonth"]), (k, L["fxMonth"])                                      # a $ rate month on one line
        if k.endswith("_375"):        # a phone: each row's name (its "by" / count line too) alone on its line
            assert {sel: bad for sel, (n, bad) in L["alone"].items() if bad} == {}, (k, L["alone"])
            assert L["alone"][".cn-row>summary .ac-nm"][0] >= 3 and L["alone"][".cn-idn"][0] >= 10, (k, L["alone"])
        else:                         # a wide screen: every row's chips in one column (a chip that wraps too)
            assert len({x for _, _, x, _, _ in L["idr"]}) == 1, (k, L["idr"])
    assert all(cases[k]["lay"]["fxMonth"] for k in OWNER), [cases[k]["lay"]["fxMonth"] for k in OWNER]
    assert cases["owner_375"]["lay"]["alone"][".ac-urow>.ac-nm"][0] >= 2, cases["owner_375"]["lay"]["alone"]
    assert cases["owner_375"]["named"] == [1, []], cases["owner_375"]["named"]     # a named account: its name alone, its id chip after it


@pytest.mark.check("C-U6")
def test_design_guard_every_screen(run):
    cases, _ = run
    for k in ("owner_375", "owner_1470", "partner_admin_375", "partner_admin_1470"):
        S = cases[k]["screens"]
        assert len(S) >= 20 and {"page/alerts", "drill/datewise", "drill/datewise-app", "drill/reportcard", "drill/bidreq", "drill/countries"} <= set(S), (k, sorted(S))
        # the panel a row opens, as a reader sees it (here Review's full card: the mock has no rows for the app drawers)
        assert sorted(p for p in S if p.endswith(" · panel")) == ["page/review · panel"], (k, sorted(S))
        bad = {p: {r: v for r, v in x.items() if v} for p, x in S.items() if any(x.values())}
        assert bad == {}, (k, bad)
        # (D24, C-U7) Accounts & Apps tab by tab: "page/settings" is the tab it opened on, every other tab its own entry
        ids, walked = cases[k]["tabs"]["ids"], [p.split(" · ", 1)[1] for p in S if p.startswith("page/settings · ")]
        assert len(walked) == len(ids) - 1 and set(walked) < set(ids), (k, walked)


# ── D24 (check C-U7): ⚙️ Accounts & Apps in tabs — one part at a time ─────────────────────────────────────────────────────────
TABS = {"owner": ["partners", "accounts", "fx"], "partner_admin": ["connect", "accounts"]}   # (the partner's mock has no $ rate table; D27: no 👥 Users)
NAMES = {True: {"connect": "🔗 Connect", "partners": "🤝 Partners", "accounts": "🏢 AdMob accounts", "fx": "$ rate"},
         False: {"connect": "Connect", "partners": "Partners", "accounts": "Accounts", "fx": "$ rate"}}   # wide · a phone


@pytest.mark.check("C-U7")
def test_tabs_one_part_at_a_time_each_with_its_count(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        t, wide = cases[k]["tabs"], not k.endswith("_375")
        assert t["ids"] == TABS[k.rsplit("_", 1)[0]], (k, t["ids"])                  # only the parts this page has, in this order
        assert t["parts"] == {x: [x] for x in t["ids"]}, (k, t["parts"])           # a tab shows its own part, every other one hidden
        assert t["sel"] == {x: [x] for x in t["ids"]}, (k, t["sel"])               # the tapped tab alone is selected
        assert all(h == [] for h in t["heads"].values()), (k, t["heads"])         # a part's own title row: hidden (the tab names it)
        assert t["controls"] == t["ids"] and all(r == "tabpanel" and l == "aa-t-" + p for p, r, l in t["panels"]), (k, t["controls"], t["panels"])
        assert t["bar"]["sw"] <= t["bar"]["cw"] and min(t["bar"]["btnH"]) >= 32, (k, t["bar"])   # the row fits (no sideways scroll), each tab a real button
        assert t["bar"]["logout"] == (k in PARTNER), (k, t["bar"])                # a partner's Logout ends the tab row
        assert {x: (l["wide"], l["name"]) for x, l in t["labels"].items()} == {x: (wide, NAMES[wide][x]) for x in t["ids"]}, (k, t["labels"])
        # each tab carries its part's count (the count its title row had); a part without one (Connect, $ rate): none
        assert all(l["n"] == l["part"] for l in t["labels"].values()), (k, t["labels"])
        assert all(l["nv"] == bool(l["part"]) for l in t["labels"].values()), (k, t["labels"])   # ...on screen, a phone's short name too
    for k in OWNER:
        L = cases[k]["tabs"]["labels"]
        assert (L["partners"]["n"], L["accounts"]["n"]) == (str(len(cases[k]["partners"])), str(len(cases[k]["accounts"]))), (k, L)
        assert L["fx"]["n"] == "", (k, L)


@pytest.mark.check("C-U7")
def test_every_action_of_the_screen_is_in_one_of_its_tabs(run):
    cases, _ = run
    want = {"addPartner": "partners", "otp": "partners", "sections": "partners", "connect": "partners", "addUser": "partners", "edit": "partners",
            "del": "partners", "appTicks": "accounts", "selectAll": "accounts", "saveNames": "accounts", "saveApps": "accounts", "accName": "accounts",
            "fxSave": "fx"}
    for k in OWNER:
        assert cases[k]["reach"] == {h: [t] for h, t in want.items()}, (k, cases[k]["reach"])
    for k in PARTNER:                                                       # its Connect card in its own tab, the accounts (read-only) in theirs
        assert cases[k]["connect"] and cases[k]["opened"]["account"], k


@pytest.mark.check("C-U7")
def test_the_open_tab_is_remembered_and_one_this_page_lacks_falls_back_to_the_first(run):
    cases, _ = run
    assert cases["owner_1470"]["tabs"]["start"] == "fx", "this browser picked $ rate last: the page (a reload) opens there"
    assert cases["owner_375"]["tabs"]["start"] == "partners"              # nothing remembered: the first tab
    assert cases["owner_1000"]["tabs"]["start"] == "partners"             # (D27) it remembered 👥 Users, which is gone: the first tab
    for k in PARTNER:
        assert cases[k]["tabs"]["start"] == "connect", k                  # it remembered Users, which a partner's page has not: its first tab
    for k in OWNER + PARTNER:
        last = cases[k]["tabs"]["ids"][-1]
        # built again (rerenderSettings, then rerender — new screen elements): the same tab; remembered
        assert cases[k]["tabs"]["redraw"] == [last, last, last, last, True], (k, cases[k]["tabs"]["redraw"])


@pytest.mark.check("C-U7")
def test_the_locked_partners_page_has_no_tab_row(run):
    cases, _ = run
    for k in ("partner_lock_375", "partner_lock_1470"):                     # the lock card with Connect under it: nothing behind a tab
        L = cases[k]["lock"]
        assert not L["tabs"] and not L["aa"] and L["connect"], (k, L)


@pytest.mark.check("C-U7")
def test_a_tapped_tab_stays_put_and_the_blank_held_for_it_goes(run):
    cases, _ = run
    for k in OWNER + PARTNER:
        j = cases[k]["jump"]
        assert len(j["taps"]) == len(cases[k]["tabs"]["ids"]) and all(sy > 0 for _, _, sy in j["taps"]), (k, j)   # measured scrolled down
        assert all(abs(dy) <= 1 for _, dy, _ in j["taps"]), (k, j["taps"])         # the tab row never moves under the finger
        rb = j["rebuild"]                                                         # the screen built again while held: nothing moves
        assert abs(rb[0]) <= 1 and abs(rb[1]) <= 1 and rb[2], (k, rb)
        r = j["release"]                                                          # a shorter tab: held, then given back on the way up
        assert r["held"] and r["y"] == 0 and r["bottom"] <= max(r["vh"], r["end"]) + 1, (k, r)



# ── D28 (check C-U11): the in-page "Pakka?" box; a new Gmail's Connect line waits for its "Haan" ───────────────────────────────
CLEAN = {"ids": [], "dump": [], "noIcon": [], "wide": []}
BOX = {   # the owner's actions that change a company: the box's title, who / what, buttons; what "Haan" sends
    "tadd": ("Naya partner jodein?", "Partner C · c.example.test", ["Ruko", "✅ Haan, jodo"], "/api/admin/tenants"),
    "role": ("Role badlein?", "viewer@example.test · Partner A · Partner viewer → Partner admin", ["Ruko", "Haan, badlo"], "/api/admin/users"),
    "uadd": ("User jodein?", "new.user@example.test · Partner B · Partner viewer", ["Ruko", "✅ Haan, jodo"], "/api/admin/users"),
    "remove": ("Company se hatayein?", "staff@example.test · Partner B", ["Ruko", "Haan, hatao"], "/api/admin/users"),
    "delete": ("User delete karein?", "viewer@example.test · Partner A", ["Ruko", "Haan, delete karo"], "/api/admin/users/delete"),
    "disc": ("Disconnect karein?", "second.login.with.a.long.address@example.test · Partner A", ["Ruko", "Haan, Disconnect"], "/api/connect/delete"),
}


def _still(m):   # the page under the box: the tapped control's place on screen and the scroll, unmoved
    return abs(m[0]) <= 1 and m[1] == 0


@pytest.mark.check("C-U11")
def test_pakka_box_before_each_action_that_changes_a_company(run):
    cases, _ = run
    for k in OWNER:
        P = cases[k]["pk"]
        assert set(P) == set(BOX) | {"section"}, (k, P)
        sec = P["section"]
        assert sec["title"] == "Section band karein?" and re.fullmatch(r".+ · Partner [A-D]", sec["who"]) and sec["btns"] == ["Ruko", "Haan, band karo"], (k, sec)
        assert sec["notes"] == [sec["who"].rsplit(" · ", 1)[1] + " ke page pe turant band ho jayega."], (k, sec["notes"])
        assert sec["ruko"]["back"] is True, (k, sec["ruko"])                                     # "Ruko": the switch goes back on
        for a, b in P.items():
            assert isinstance(b, dict), (k, a, b)
            if a in BOX:
                assert (b["title"], b["who"], b["btns"]) == BOX[a][:3], (k, a, b)
            assert b["focus"] and b["fits"] and b["design"] == CLEAN and _keys_held(b), (k, a, b)   # the box holds the focus and the keys, fits, the guard on it
            assert _still(b["moved"]) and _still(b["ruko"]["moved"]), (k, a, b["moved"], b["ruko"]["moved"])   # the page never moves
            assert b["ruko"]["gone"] and b["ruko"]["sent"] == [] and b["ruko"]["focus"], (k, a, b["ruko"])   # Ruko: nothing sent, focus back
            assert b["haan"] == [BOX[a][3] if a in BOX else "/api/admin/sections"], (k, a, b["haan"])   # Haan: sent
        assert cases[k]["browserConfirm"] == 0, k                                                # never the browser's own confirm()
    for k in PARTNER:                                                    # its own Gmail's line: the same box (no company name: its own page)
        b = cases[k]["pk"]["disc"]
        assert (b["title"], b["who"], b["btns"]) == ("Disconnect karein?", "second.login.with.a.long.address@example.test", ["Ruko", "Haan, Disconnect"]), (k, b)
        assert b["focus"] and b["fits"] and b["design"] == CLEAN and _keys_held(b) and _still(b["moved"]), (k, b)
        assert b["ruko"]["gone"] and b["ruko"]["sent"] == [] and b["ruko"]["focus"] and _still(b["ruko"]["moved"]), (k, b["ruko"])   # Esc: nothing sent
        assert cases[k]["browserConfirm"] == 0, k


@pytest.mark.check("C-U11")
def test_no_box_on_connect_otp_and_the_save_buttons(run):
    cases, _ = run
    for k in OWNER:
        assert cases[k]["nobox"] == {"otp": {"box": False, "sent": ["/api/admin/access"]}, "connect": {"box": False, "went": True},
                                     "names": {"box": False, "sent": ["/api/config/save"]}, "apps": {"box": False, "sent": ["/api/config/save"]},
                                     "fx": {"box": False, "sent": ["/api/config/save"]}}, (k, cases[k]["nobox"])


def _keys_held(b):
    """No key scrolls the page under a box: pressed as it opens (at its top), only a box with more to show lets the "down" keys
    through (they scroll the box); every other key is held; Space on a button presses it."""
    k = b["keys"]
    return k["free"] == (["ArrowDown", "PageDown", "End", "Space", "btn:Space"] if k["scroll"] else ["btn:Space"])


# a box with more to show, pressed at its top and at its end: only the keys that scroll it that way go through
TALL = {"top": {"scroll": True, "free": ["ArrowDown", "PageDown", "End", "Space", "btn:Space"]},
        "end": {"scroll": True, "free": ["ArrowUp", "PageUp", "Home", "shift+Space", "btn:Space"]}}


def _box_says(b, who, accts):
    """The Connect box of a line waiting for its Haan: the Gmail (+ its company on the owner's page), each AdMob account with what
    Haan does (and why not), GA4 / Ads as found, the note that nothing is used before Haan, Nahi / Haan."""
    assert b["title"] == "🔗 Connect ka nateeja" and b["who"] == who, b
    assert b["btns"] == ["✋ Nahi, galti se hua — hatao", "✅ Haan, jodo"], b["btns"]
    assert len(b["accts"]) == len(accts) and all(a.startswith("🏢 ") and a.endswith(m) for a, m in zip(b["accts"], accts)), b["accts"]
    assert b["secs"] == ["AdMob | Kya mila: 4 accounts · 0 apps · 0 ad units",
                         "Firebase + GA4 | Kya mila: 1 GA4 property · 1 app stream · 1 Firebase project",
                         "Google Ads: Nahi juda (Google pe Allow nahi hua)"], b["secs"]
    assert b["notes"] == ['Jab tak "Haan" nahi dabate, is Gmail se kuchh use nahi hoga — koi account nahi judega, iska data nahi banega.'], b["notes"]
    assert b["focus"] and b["fits"] and b["design"] == CLEAN and _keys_held(b), b


OTHER, NO = "nahi judega kisi aur company ka account", "nahi judega "


@pytest.mark.check("C-U11")
def test_back_from_google_the_owners_new_line_waits_then_haan(run):
    cases, posts = run
    r = cases["owner_ret_1470"]["ret"]
    assert r["tall"] == TALL, r["tall"]
    # per account: join · another company's · the owner's own build (this page has no name for it: "another company") · taken away before
    _box_says(r["first"], "new.login.connected.by.mistake@example.test · Partner D",
              ["✅ is company me judega", OTHER, OTHER, NO + "owner ne is company se hataya tha"])
    assert r["closed"] == {"gone": True, "sent": []}, r["closed"]                                  # ✕: nothing sent ...
    w = r["wait"]                                                                                # ... the line waits, and says so
    assert w["pills"][0] == "⏳ Pakka karna baaki" and "AdMob ✓" in w["pills"], w["pills"]
    assert "AdMob: ⏳ Connect pakka karna baaki" in w["tips"] and not any("Jud gaya" in t for t in w["tips"]), w["tips"]   # its tooltips too
    assert w["ok"] and w["note"].startswith("⏳ Pakka karna baaki — tab tak is Gmail se kuchh use nahi hota") and w["note"].endswith("Pakka karein"), w
    # its partner's row: the next step and the run line say it (never "Not connected", the line's own pill not twice)
    assert "⏳ Connect pakka karna baaki" in w["row"] and "Not connected" not in w["row"] and "⏳ Pakka karna baaki" not in w["row"], w["row"]
    assert w["data"] == "⏳ Pehla data abhi nahi bana " + CONFIRM_LINE and w["design"] == CLEAN, w
    assert r["again"] == {"title": "🔗 Connect ka nateeja", "btns": ["✋ Nahi, galti se hua — hatao", "✅ Haan, jodo"]}, r["again"]   # "Pakka karein": the box again
    a = r["after"]                                                                               # Haan: sent; the line joins, the row moves on
    assert a["gone"] and a["sent"] == ["/api/connect/confirm"] and a["toast"] == "✅ Pakka ho gaya", a
    assert "⏳ Pakka karna baaki" not in a["pills"] and "AdMob ✓" in a["pills"] and "AdMob: Jud gaya ✅" in a["tips"], (a["pills"], a["tips"])
    assert "🔗 1 connected" in a["row"] and "pakka karna baaki" not in a["row"].lower(), a["row"]
    assert [(p["path"], p["body"]) for p in posts if p["case"] == "owner_ret_1470"] == [("/api/connect/confirm", {"id": PEND, "gmail": PEND_GMAIL})]


@pytest.mark.check("C-U11")
def test_back_from_google_the_partners_new_line_nahi_removes_it(run):
    cases, posts = run
    r = cases["partner_ret_375"]["ret"]
    assert r["tall"] == TALL, r["tall"]
    # a partner's page never names the owner's own build: an account of it is "another company's"
    _box_says(r["first"], "new.login.connected.by.mistake@example.test",
              ["✅ is company me juda", OTHER, OTHER, NO + "is company ka ek account doosri build me bhi hai"])
    assert r["after"] == {"gone": True, "sent": ["/api/connect/delete"], "toast": "✋ Hata diya — is Gmail se kuchh nahi juda", "line": False}, r["after"]
    assert [(p["path"], p["body"]) for p in posts if p["case"] == "partner_ret_375"] == [("/api/connect/delete", {"id": PEND, "gmail": PEND_GMAIL, "pending": True})]
    o = r["ownerLine"]                                   # the owner's line for this company, waiting: said, but only the owner answers it
    assert o["pills"][0] == "⏳ Pakka karna baaki" and o["note"] == "⏳ Pakka karna baaki — tab tak is Gmail se kuchh use nahi hota", o
    assert not o["ok"] and not o["del"], o


@pytest.mark.check("C-U11")
def test_back_from_a_reconnect_of_a_confirmed_line_only_theek_hai(run):
    cases, posts = run
    r = cases["owner_ok_1000"]["ret"]
    assert r["tall"] == TALL, r["tall"]
    b = r["first"]
    assert b["title"] == "🔗 Connect ka nateeja" and b["who"] == "partner.admin.with.a.long.address@example.test · Partner A", b
    assert b["btns"] == ["✅ Theek hai"] and b["notes"] == [] and b["focus"] and b["fits"] and b["design"] == CLEAN and _keys_held(b), b
    assert b["secs"][0].startswith("AdMob: Jud gaya ✅ | Kya mila: 2 accounts"), b["secs"]
    assert r["after"] == {"gone": True, "sent": []}, r["after"]
    assert cases["owner_ok_1000"]["nobox"] == {"same": {"box": False, "sent": ["/api/admin/users"]}}   # a user's Save that changes nothing: no box
    assert [(p["path"], p["body"]) for p in posts if p["case"] == "owner_ok_1000"] == [
        ("/api/admin/users", {"email": "viewer@example.test", "role": "partner_viewer", "tenants": ["partner-a"]})]


MCC = ("owner_mcc_375", "owner_mcc_1000", "owner_mcc_1470")


@pytest.mark.check("C-U12")
def test_the_owners_google_ads_card_above_the_tabs_in_no_companys_row(run):
    """D26b: the owner page with its root company (Partner A here) has the 🔗 Owner Google Ads (MCC) card above the tab bar, on screen
    in every tab, in no company's row; its closed line names it with a pill per state; a tap opens it where it is; every fold in it
    open: the design guard, nothing sideways (375 / 1000 / 1470); its one Connect is Google Ads only on the root company; its lines are
    the owner's own Google Ads lines only (no Match); the root company's own Connect has no Google Ads tick and none of them; a card
    line's Disconnect asks in the page's box with "Owner · sab partners" (Ruko: nothing sent). No card on a partner's host, nor on an
    owner page with no root company (fails safe, as the Worker marks no line then)."""
    cases, posts = run
    for k in MCC:
        M = cases[k]["mcc"]
        assert (M["title"], M["inScreen"], M["inRow"], M["above"]) == ("🔗 Owner Google Ads (MCC)", True, False, True), (k, M)
        assert len(M["tabs"]) >= 2 and all(M["tabs"].values()), (k, M["tabs"])                 # the same in every tab
        assert M["closed"] == {"open": False, "pills": ["✓ 1 connected", "Disconnected"]}, (k, M["closed"])
        t = M["tapped"]
        assert t["open"] and abs(t["dy"]) <= 3 and t["ds"] == 0, (k, t)                         # the page never jumps
        assert M["design"] == CLEAN and M["wide"]["sw"] <= M["wide"]["cw"] and M["wide"]["sticks"] == 0, (k, M["design"], M["wide"])
        assert M["form"] == [["/api/connect/start", "get", ["hidden:p=ads", "hidden:tenant=partner-a"], "Connect"]], (k, M["form"])
        assert M["hint"] == "", (k, M["hint"])                                                  # the plan's elements only: no hint line
        assert M["line"].startswith("Ek baar jodein — har partner ko sirf uski apni apps ka Google Ads data apne aap milega"), (k, M["line"])
        assert M["lines"] == [OA_ON, OA_OFF] and not M["match"], (k, M["lines"], M["match"])
        assert M["logins"] == [{"name": OA_GMAIL, "pills": ["Google Ads ✓"]}, {"name": OA_OLD_GMAIL, "pills": ["Disconnected", "Google Ads"]}], (k, M["logins"])
        assert M["root"] == {"ticks": ["admob", "ga4"], "lines": [r["id"] for r in CN_ROWS], "match": True}, (k, M["root"])
        b = cases[k]["pk"]["oaDisc"]
        assert isinstance(b, dict), (k, b)
        assert (b["title"], b["who"], b["btns"]) == ("Disconnect karein?", OA_GMAIL + " · Owner · sab partners", ["Ruko", "Haan, Disconnect"]), (k, b)
        assert b["notes"] == [], (k, b["notes"])                                                # D28: the Gmail's name only, no note
        assert b["focus"] and b["fits"] and b["design"] == CLEAN and _keys_held(b) and _still(b["moved"]), (k, b)
        assert b["ruko"]["gone"] and b["ruko"]["sent"] == [] and b["ruko"]["focus"] and _still(b["ruko"]["moved"]), (k, b["ruko"])
        assert cases[k]["browserConfirm"] == 0 and cases[k]["ownCard"], k
        assert not [p for p in posts if p["case"] == k], k                                       # nothing sent
    for k in OWNER + PARTNER:
        assert cases[k]["ownCard"] is False, k


@pytest.mark.check("C-U12")
def test_back_from_the_cards_connect_its_box_says_owner_then_haan(run):
    """D26b: back from Google after the card's Connect: the card open, the new line's D28 box — its Gmail with "Owner · sab partners" (no
    company), what Google Ads found, the note that nothing is used before Haan and that after it each partner gets only its own apps'
    Google Ads data (from the partner job's next run); while it waits the card's line says so; Haan → POST confirm, the card counts it."""
    cases, posts = run
    r = cases["owner_mccret_1000"]["mcc"]["ret"]
    b = r["first"]
    assert (b["title"], b["who"], b["btns"]) == ("🔗 Connect ka nateeja", OA_NEW_GMAIL + " · Owner · sab partners",
                                               ["✋ Nahi, galti se hua — hatao", "✅ Haan, jodo"]), b
    assert b["notes"] == ['Jab tak "Haan" nahi dabate, is Gmail se kuchh use nahi hoga. Haan ke baad har partner ko sirf uski apni apps ka '
                          'Google Ads data milega (partner job ke agle run se).'], b["notes"]
    assert len(b["secs"]) == 1 and b["secs"][0].startswith("Google Ads | Kya mila:"), b["secs"]
    assert b["focus"] and b["fits"] and b["design"] == CLEAN and _keys_held(b), b
    assert r["open"] is True and r["wait"] == ["✓ 1 connected", "⏳ Pakka karna baaki", "Disconnected"], r
    a = r["after"]
    assert (a["gone"], a["sent"], a["toast"], a["pills"]) == (True, ["/api/connect/confirm"], "✅ Pakka ho gaya", ["✓ 2 connected", "Disconnected"]), a
    assert a["lines"] == [OA_ON, OA_OFF, OA_NEW], a["lines"]
    assert [(p["path"], p["body"]) for p in posts if p["case"] == "owner_mccret_1000"] == [("/api/connect/confirm", {"id": OA_NEW, "gmail": OA_NEW_GMAIL})]


@pytest.mark.check("C-U12")
def test_a_refused_card_connect_flashes_in_the_card_only(run):
    cases, _ = run
    e = cases["owner_mccerr_1470"]["mcc"]["err"]
    assert e["open"] is True and "Fail ❌ (denied)" in e["card"], e
    assert e["root"] is not None and "Fail ❌" not in e["root"], e
