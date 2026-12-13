"""Section-split dashboard + partner view, frontend side (frontend/index.html), run for real by tests/sections_frontend.js
in a node vm on a synthetic dashboard (one marker value per registry key; the partner files are split by admob_iq.sections.split
plus the AM3 strip of the deduction fields):

  * the owner / legacy page loads the one full dashboard.json.gz exactly as before: no sec file, even when /api/me is unusable;
  * a partner's page merges sec/_core.json.gz + its sec/<id>.json.gz (and the stripped fields) back into exactly the full dashboard,
    retries each section once, leaves a section that still fails out with a banner, and never asks for /dashboard or dashboard.json*;
  * a locked partner gets the small "Data abhi ready nahi" page; staff on a partner host see every tab, read-only;
  * a partner whose section list lacks `value` gets no value/roi/source keys, never asks for sec/value, and the Value tab
    is hidden (nav item, Home tab list) and unreachable (show('value') lands on the Overview);
  * a read-only viewer (<html class="ro">) cannot save settings, post review actions, send level or mark changes, and every
    write control in the page's templates carries data-rw;
  * the owner's Partners & Users panel exists for admin_api only; it lists each partner's accounts and lock status;
  * Connect (D9-D12): the owner gets a picker per partner inside that panel, a partner_admin one card that stays under
    read-only; the page draws the server's status texts, Kya mila, the Update / Reconnect lines and the Match, looks at each
    due item once per page load, and partner_viewer / staff get no Connect markup and send no /api/connect/ request.
  * Phase 3 (owner host): the partner dropdown lists /api/me's bases (no "All", no total) and moves staff of partners only
    to their first /t/<id>/; a /t/<id>/ page never falls back to the owner's /dashboard, saves with ?t=<id> and never through the
    browser's GitHub token, sends ?t=<id> to its partner's own Review / marks / levels store (read-only for partner users and on a
    Worker without `stores`), and keeps its own app_sel / navstate localStorage keys.
Skipped where node is not installed."""

import base64
import copy
import gzip
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
from html import unescape

import pytest

from admob_iq import sections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")
PAGE = os.path.join(ROOT, "frontend", "index.html")


def _ist_next(t):
    """The partner job's next run after epoch second t: the next :30 IST (:00 UTC), as "HH:MM IST"."""
    return time.strftime("%H:%M", time.gmtime((int(t // 3600) + 1) * 3600 + 19800)) + " IST"


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


def _gz(obj):
    return base64.b64encode(gzip.compress(json.dumps(obj).encode(), mtime=0)).decode()


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _me(reg, off, **kw):
    eff = sections.effective_off(off, reg)
    secs = [s for s in reg["sections"] if s["id"] not in eff]
    tabs_off = [t for s in reg["sections"] if s["id"] in eff for t in s["tabs"]]
    base = {"email": "p@example.test", "role": "partner_viewer", "tenant": {"id": "alpha", "name": "Alpha Demo"}, "ro": True,
            "admin": False, "admin_api": False, "sections": [s["id"] for s in secs],
            "sec": [s["id"] for s in secs if s["keys"]], "tabs_off": tabs_off}
    base.update(kw)
    return base


STRIP_FIELDS = ["deduction_pct", "cause", "cause_text"]


def _partner_files(full):
    """The core + parts a partner host serves (AM3): the deduction fields leave the shared placements and ride in the
    deductions part as __strip__[key][row id]."""
    core, parts = sections.split(full)
    core, parts = copy.deepcopy(core), copy.deepcopy(parts)
    core.pop("placement_deduction", None)
    for p in parts.values():
        p.pop("placement_deduction", None)
    for r in core["placements"]:
        for f in STRIP_FIELDS:
            r.pop(f, None)
    parts["deductions"]["__strip__"] = {"placements": {r["id"]: {f: r[f] for f in STRIP_FIELDS} for r in full["placements"]}}
    return core, parts


# ── Connect (D9-D12): the list payloads the Worker sends (phase2_spec §8), synthetic ids only ───────────────────────────
def _pub(d):
    return "pub-" + str(d) * 10          # built at run time: no account-id literal in the public repo


AT = "2026-11-29T00:00:00.000Z"
PRODUCTS = [{"id": "admob", "label": "AdMob"}, {"id": "ga4", "label": "Firebase + GA4"}, {"id": "ads", "label": "Google Ads"}]
REASONS = {"denied": "aapne Allow nahi kiya", "state": "link purana ho gaya — dobara Connect dabao",
           "google": "Google se jawab nahi mila — thodi der baad dobara try karo",
           "project": "Google project me setup baaki — owner se baat karo", "no_access": "is Google account ko access nahi mila",
           "none_found": "is Google account pe koi account nahi mila",
           "stopped": "jaanch poori nahi hui — 24 ghante baad apne aap dobara hogi",
           "ads_2sv": "Google Ads ke liye passkey / 2-step login chahiye (naya passkey 7 din tak le sakta hai)"}
TXT = {"pending": "Jod raha hai…", "ok": "Jud gaya ✅", "skipped": "Nahi juda (Google pe Allow nahi hua)",
       "disconnected": "Disconnected → Reconnect", "update": "Naye feature ke liye permission chahiye → Update"}
LABEL = {p["id"]: p["label"] for p in PRODUCTS}


def _fail(code):
    return "Fail ❌ (" + REASONS[code] + ")"


def _app(n):
    return "ca-app-" + _pub(1) + "~" + str(n) * 10


ADMOB_FOUND = {"at": AT, "error": None, "truncated": False, "accounts": [{"id": _pub(1), "apps_total": 4, "ad_units_total": 5, "apps": [
    {"id": _app(1), "platform": "ANDROID", "store_id": "com.example.alpha", "name": "Alpha Studio"},
    {"id": _app(2), "platform": "ANDROID", "store_id": "com.example.beta", "name": "Beta Run"},
    {"id": _app(3), "platform": "IOS", "store_id": "123456", "name": "Alpha iOS"},
    {"id": _app(4), "platform": "ANDROID", "store_id": None, "name": "Unlinked One"}]}]}
GA4_FOUND = {"at": AT, "error": None, "truncated": False, "accounts": [{"id": "accounts/1", "name": "Alpha GA", "properties": [
    {"id": "properties/1", "name": "Alpha prop", "firebase_project": "projects/111", "streams": [
        {"id": "properties/1/dataStreams/3", "platform": "ANDROID", "package": "com.example.alpha", "firebase_app": "1:111:android:aa"}]},
    {"id": "properties/2", "name": "Gamma prop", "firebase_project": None, "streams": [
        {"id": "properties/2/dataStreams/4", "platform": "ANDROID", "package": "com.example.gamma", "firebase_app": "1:222:android:bb"}]}]}]}
ADMOB_WHOLE = dict(ADMOB_FOUND, accounts=[dict(ADMOB_FOUND["accounts"][0], apps=[x for x in ADMOB_FOUND["accounts"][0]["apps"] if x["store_id"]])])
CUT_FOUND = {"at": AT, "error": None, "truncated": True, "accounts": [{"id": _pub(2), "apps_total": 7, "ad_units_total": 9, "apps": []}]}
XSS = "<img src=x onerror=alert(1)>"          # an Ads name is the account owner's text: drawn escaped (SEC-ADS-03)
ADS_FOUND = {"at": AT, "error": None, "truncated": False, "customers": [
    {"id": "1234500001", "name": XSS, "manager": False, "apps": [{"store_id": "com.example.alpha", "store": "GOOGLE_APP_STORE"}]},
    {"id": "1234500002", "name": "Alpha MCC", "manager": True, "children_total": 1, "children": [
        {"id": "1234500003", "name": XSS, "manager": False, "apps": [{"store_id": "com.example.epsilon", "store": "GOOGLE_APP_STORE"}]}]}]}
MATCH = {"apps": [{"package": "com.example.alpha", "admob": [_app(1)], "ga4": ["properties/1"], "firebase": ["1:111:android:aa"], "ads": ["1234500001"]},
                  {"package": "com.example.beta", "admob": [_app(2)], "ga4": [], "firebase": [], "ads": []},
                  {"package": "com.example.gamma", "admob": [], "ga4": ["properties/2"], "firebase": ["1:222:android:bb"], "ads": []}],
         "hints": [{"code": "admob_no_firebase", "text": "AdMob↔Firebase link baaki ho sakta hai", "package": "com.example.beta"},
                   {"code": "ga4_no_firebase", "text": "GA4 property ka Firebase link baaki", "property": "properties/2"}],
         "partial": False}
MATCH_NO_ADS = dict(MATCH, apps=[{k: v for k, v in a.items() if k != "ads"} for a in MATCH["apps"]])   # the roas-OFF shape


def cid(tag):
    return ("cn_" + tag + "x" * 16)[:19]          # ^cn_[A-Za-z0-9_-]{16}$


def _item(product, state, error=None, found=None, due=False, **kw):
    it = {"product": product, "state": state, "error": error, "text": _fail(error) if state == "error" else TXT[state], "due": due}
    if found is not None:
        it["found"] = found
    it.update(kw)
    return it


def _row(tag, items, owner_made=False, disconnected=False, needs_update=(), owner=False, partner_view_of_owner_row=False):
    if partner_view_of_owner_row:          # an owner-made row on a partner host: status only (LD7)
        return {"id": cid(tag), "owner_made": True, "disconnected": disconnected, "needs_update": list(needs_update),
                "items": [{k: it[k] for k in ("product", "state", "error", "text")} for it in items]}
    r = {"id": cid(tag), "owner_made": owner_made, "disconnected": disconnected, "needs_update": list(needs_update), "items": items}
    if owner:
        r.update(consent_by="a@example.test", consent_at=AT)
    return r


def _found(**kw):
    return dict({"at": AT, "error": None, "truncated": False}, **kw)


def _list(tenant, rows, match=None):
    return {"ok": True, "tenant": tenant, "products": PRODUCTS, "connections": rows,
            "match": match or {"apps": [], "hints": [], "partial": False}, "reasons": REASONS}


def _cn_world():
    ro_rows = [_row("ro1", [_item("admob", "pending", due=True)]), _row("ro2", [_item("admob", "ok", found=ADMOB_FOUND)])]
    pr = [_row("pa", [_item("admob", "ok", found=ADMOB_FOUND), _item("ga4", "error", "project", found={"at": AT, "error": "project"}),
                      _item("ads", "skipped")]),
          _row("pb", [_item("admob", "pending")]),
          _row("pc", [_item("admob", "ok", found=ADMOB_FOUND)], disconnected=True),
          _row("pd", [_item("admob", "ok")], needs_update=["admob"], partner_view_of_owner_row=True),
          _row("pe", [_item("ga4", "ok")], disconnected=True, partner_view_of_owner_row=True),
          _row("pf", [_item("ga4", "ok", found=GA4_FOUND), _item("ads", "ok")], needs_update=["ga4"]),
          _row("pg", [_item("admob", "ok", truncated=True)]),
          _row("ph", [_item("ads", "ok", found=ADS_FOUND)])]
    cut = dict(pr[6], items=[_item("admob", "ok", found=CUT_FOUND)])
    ow = [_row("op1", [_item("admob", "ok", found=ADMOB_FOUND)], needs_update=["admob"], owner=True),
          _row("op2", [_item("admob", "ok")], disconnected=True, owner=True),
          _row("oo1", [_item("ga4", "ok", found=GA4_FOUND)], owner_made=True, needs_update=["ga4"], owner=True)]
    due = [_row("d1", [_item("admob", "pending", due=True)]), _row("d2", [_item("admob", "ok", found=ADMOB_FOUND)]),
           _row("d3", [_item("admob", "pending")], partner_view_of_owner_row=True),
           _row("d4", [_item("admob", "ok")], disconnected=True)]
    boot = [_row("b1", [_item("admob", "pending", due=True)])]
    own_due = _row("od1", [_item("admob", "ok", due=True)], owner_made=True, owner=True)   # ok, due again: only the busy paint reads "Jod raha hai…"
    own_done = dict(own_due, items=[_item("admob", "ok", found=ADMOB_FOUND)])
    two_due = _row("od2", [_item("admob", "pending", due=True), _item("ga4", "pending", due=True)], owner_made=True, owner=True)
    two_done = dict(two_due, items=[_item("admob", "ok", found=ADMOB_FOUND), _item("ga4", "ok")])
    # D26b (C-U12): alpha = the root company (BASES): the owner's own Google Ads lines the Worker marks owner_ads (joined, waiting for
    # its Haan, disconnected) beside the root's own AdMob line; beta: a partner with its own line
    oa = lambda tag, gm, **kw: dict(_row(tag, [_item("ads", "ok", found=ADS_FOUND)], owner_made=True, owner=True), owner_ads=True, gmail=gm, **kw)
    oa_on, oa_wait = oa("oa1", "mcc.one@example.test"), oa("oa2", "mcc.two@example.test", pending=True)
    oa_off = dict(oa("oa3", "mcc.three@example.test"), disconnected=True)
    root_own = dict(_row("ra1", [_item("admob", "ok", found=ADMOB_FOUND)], owner=True), gmail="root.admin@example.test")
    beta_own = dict(_row("pb1", [_item("admob", "ok")], owner=True), gmail="beta.admin@example.test")
    return {
        "products": PRODUCTS, "reasons": REASONS,
        "oc": {"lists": {"alpha": _list("alpha", [oa_on, oa_wait, oa_off, root_own], MATCH), "beta": _list("beta", [beta_own])}},
        "oc_none": {"lists": {"alpha": _list("alpha", [root_own], MATCH), "beta": _list("beta", [beta_own])}},
        "oc_wait": {"lists": {"alpha": _list("alpha", [oa_wait, root_own], MATCH), "beta": _list("beta", [beta_own])}},
        "ro": {"lists": {"alpha": _list("alpha", ro_rows)}, "scan": _list("alpha", [_row("ro1", [_item("admob", "ok", found=ADMOB_FOUND)]), ro_rows[1]]),
               "del": dict(_list("alpha", ro_rows[:1]), deleted=1)},
        "ro_del": cid("ro2"),
        "btn": {"lists": {"alpha": _list("alpha", []), "beta": _list("beta", [])}, "scan": _list("alpha", [])},
        "pr": {"lists": {"alpha": _list("alpha", pr, MATCH)}, "rows": {cid("pg"): {"ok": True, "tenant": "alpha", "connections": [cut]}}},
        "ow": {"lists": {"alpha": _list("alpha", ow, MATCH_NO_ADS), "beta": _list("beta", [])},
               "del": dict(_list("alpha", ow[:2], MATCH_NO_ADS), deleted=1)},
        "ow_del": cid("oo1"),
        "partial": {"lists": {"alpha": _list("alpha", [pr[0]], dict(MATCH, partial=True))}},
        "unnamed": {"lists": {"alpha": _list("alpha", [pr[0]], dict(MATCH, hints=[{"code": "ga4_no_firebase", "text": "GA4 property ka Firebase link baaki",
                                                                                   "property": "properties/9"}]))}},
        "boot": {"lists": {"alpha": _list("alpha", boot)}, "scan": _list("alpha", [_row("b1", [_item("admob", "ok", found=ADMOB_FOUND)])])},
        "due": {"lists": {"alpha": _list("alpha", due)}, "scan": _list("alpha", [_row("d1", [_item("admob", "ok")], disconnected=True)] + due[1:])},
        "own_due": {"lists": {"alpha": _list("alpha", [own_due]), "beta": _list("beta", [])},
                    "scan": _list("alpha", [own_done]), "after": {"alpha": _list("alpha", [own_done])}},
        "own_two_due": {"lists": {"alpha": _list("alpha", [two_due]), "beta": _list("beta", [])}, "scan": _list("alpha", [two_done]),
                        "scanBy": {"admob": _list("alpha", [dict(two_due, items=[two_done["items"][0], two_due["items"][1]])])},
                        "after": {"alpha": _list("alpha", [two_done])}},
        "plural": [_item("admob", "ok", found=_found(accounts=[{"id": _pub(3), "apps_total": 1, "ad_units_total": 1, "apps": []}])),
                   _item("admob", "ok", found=_found(accounts=[{"id": _pub(3), "apps_total": 0, "ad_units_total": 1, "apps": []},
                                                               {"id": _pub(4), "apps_total": 0, "ad_units_total": 1, "apps": []}])),
                   _item("ga4", "ok", found=_found(accounts=[{"id": "accounts/3", "properties": [
                       {"id": "properties/3", "firebase_project": "projects/333", "streams": [{"platform": "ANDROID", "package": "com.example.one"}]}]}])),
                   _item("ga4", "ok", found=_found(accounts=[{"id": "accounts/3", "properties": [
                       {"id": "properties/3", "firebase_project": "projects/333", "streams": []},
                       {"id": "properties/4", "firebase_project": "projects/444", "streams": []}]}])),
                   # past the scan budget (no streams), a failed read, and a cut summaries list: read 1 of 3+
                   _item("ga4", "ok", found=_found(truncated=True, accounts=[{"id": "accounts/3", "properties": [
                       {"id": "properties/5", "firebase_project": "projects/555", "streams": []},
                       {"id": "properties/6", "err": "google"}, {"id": "properties/7"}]}])),
                   _item("ads", "ok", found=_found(customers=[{"id": "1234500009", "apps": [{"store_id": "com.example.one", "store": "GOOGLE_APP_STORE"}]}]))],
        # D23: one login's products → its apps, one line each (C-U6); GA4 properties: read + linked, read + not linked, web only
        # (streams: []), past the scan budget (no streams), failed — a Firebase pill only for a read app stream
        "apps": [[_item("admob", "ok", found=_found(accounts=[{"id": _pub(3), "apps_total": 1, "ad_units_total": 2, "apps": [
                      {"id": "ca-app-" + _pub(3) + "~1111111111", "platform": "ANDROID", "store_id": "com.example.one", "name": "One"}]}])),
                  _item("ga4", "ok", found=_found(accounts=[{"id": "accounts/3", "name": "GA", "properties": [
                      {"id": "properties/31", "name": "one-prop", "firebase_project": "projects/31", "streams": [{"platform": "ANDROID", "package": "com.example.one", "firebase_app": "1:31:android:aa"}]},
                      {"id": "properties/32", "name": "two-prop", "firebase_project": None, "streams": [{"platform": "ANDROID", "package": "com.example.two"}]},
                      {"id": "properties/33", "name": "web-prop", "firebase_project": None, "streams": []},
                      {"id": "properties/34", "name": "unread-prop"}, {"id": "properties/35", "name": "failed-prop", "err": "google"}]}])),
                  _item("ads", "ok", found=_found(customers=[{"id": "1234500009", "name": "Ads", "apps": [{"store_id": "com.example.two", "store": "GOOGLE_APP_STORE"},
                                                                                                    {"store_id": "com.example.three", "store": "GOOGLE_APP_STORE"}]}]))],
                 [_item("ga4", "ok", found=_found(accounts=[{"id": "accounts/3", "name": "GA", "properties": [
                      {"id": "properties/41", "name": "four-prop", "firebase_project": None, "streams": [{"platform": "ANDROID", "package": "com.example.four"}]},
                      {"id": "properties/42", "name": "five-prop", "firebase_project": "projects/42", "streams": [{"platform": "ANDROID", "package": "com.example.five"}]},
                      {"id": "properties/43", "name": "seven-prop", "firebase_project": "projects/43", "streams": [
                          {"platform": "ANDROID", "package": "com.example.seven", "firebase_app": "1:43:android:aa"}]},
                      {"id": "properties/44", "name": "seven-old", "firebase_project": None, "streams": [{"platform": "ANDROID", "package": "com.example.seven"}]},
                      {"id": "properties/45", "name": "six-prop", "firebase_project": None, "streams": [{"platform": "ANDROID", "package": "com.example.six"}]},
                      {"id": "properties/46", "name": "six-link", "firebase_project": "projects/46", "streams": [{"platform": "ANDROID", "package": "com.example.six"}]}]}]))],
                 # an Android AdMob app with no store link (it may be any package), and a property whose streams were read but its
                 # Firebase link read failed (connect.js scanGa4 keeps the streams and sets err)
                 [_item("admob", "ok", found=_found(accounts=[{"id": _pub(3), "apps_total": 1, "ad_units_total": 1, "apps": [
                      {"id": "ca-app-" + _pub(3) + "~2222222222", "platform": "ANDROID", "store_id": None, "name": "No Store"}]}])),
                  _item("ga4", "ok", found=_found(accounts=[{"id": "accounts/3", "name": "GA", "properties": [
                      {"id": "properties/51", "name": "nolink-prop", "firebase_project": "projects/51", "streams": [{"platform": "ANDROID", "package": "com.example.nolink", "firebase_app": "1:51:android:aa"}]},
                      {"id": "properties/52", "name": "linkfail-prop", "err": "google", "firebase_project": None, "streams": [{"platform": "ANDROID", "package": "com.example.lf"}]}]}])),
                  _item("ads", "ok", found=_found(customers=[{"id": "1234500009", "name": "Ads", "apps": [{"store_id": "com.example.nolink", "store": "GOOGLE_APP_STORE"}]}]))],
                 # iOS: AdMob / Ads know the app by its App Store id, GA4 by its bundle id — never joined, so never a ✗
                 [_item("admob", "ok", found=_found(accounts=[{"id": _pub(3), "apps_total": 2, "ad_units_total": 1, "apps": [
                      {"id": "ca-app-" + _pub(3) + "~3333333333", "platform": "IOS", "store_id": "1234567890", "name": "Eye"},
                      {"id": "ca-app-" + _pub(3) + "~5555555555", "platform": "ANDROID", "store_id": "com.example.twin", "name": "Twin"}]}])),
                  _item("ga4", "ok", found=_found(accounts=[{"id": "accounts/3", "name": "GA", "properties": [
                      {"id": "properties/61", "name": "eye-prop", "firebase_project": "projects/61", "streams": [
                          {"platform": "IOS", "package": "com.example.eye.ios", "firebase_app": "1:61:ios:aa"},
                          {"platform": "IOS", "package": "com.example.twin", "firebase_app": "1:61:ios:bb"}]}]}])),
                  _item("ads", "ok", found=_found(customers=[{"id": "1234500009", "name": "Ads", "apps": [{"store_id": "1234567890", "store": "APPLE_APP_STORE"}]}]))],
                 # a manager whose child is a manager too (a sub-MCC: the scan reads one level down, its apps unread) — no Ads ✗
                 [_item("admob", "ok", found=_found(accounts=[{"id": _pub(3), "apps_total": 1, "ad_units_total": 1, "apps": [
                      {"id": "ca-app-" + _pub(3) + "~4444444444", "platform": "ANDROID", "store_id": "com.example.b", "name": "Bee"}]}])),
                  _item("ads", "ok", found=_found(customers=[{"id": "1234500010", "name": "Top MCC", "manager": True, "children": [
                      {"id": "1234500011", "name": "Sub MCC", "manager": True},
                      {"id": "1234500012", "name": "Leaf", "manager": False, "apps": [{"store_id": "com.example.leaf", "store": "GOOGLE_APP_STORE"}]}]}]))]],
        # D23: the Match's grey ✗ only for a product every login read whole (none_found = read whole; skipped: nothing of it to
        # read; a disconnected login counts as it was read — the Worker's Match keeps its data); a failed read, a pending one, a
        # property past the scan budget, a sub-MCC, an Android AdMob app with no store link or an owner's status-only row on this
        # host: no ✗ — nor any ✗ when the list was cut for size (the Worker's Match left the cut lines out)
        "mw": {k: _list("alpha", [_row("w1", [_item("admob", "ok", found=ADMOB_WHOLE), _item("ga4", "ok", found=GA4_FOUND),
                                              _item("ads", "ok", found=ADS_FOUND)])] + more, m) for k, more, m in (
            ("whole", [], MATCH),
            ("ga4_failed", [_row("w2", [_item("ga4", "error", "google", found={"at": AT, "error": "google"})])], MATCH),
            ("ga4_none", [_row("w2", [_item("ga4", "error", "none_found", found={"at": AT, "error": "none_found"})])], MATCH),
            ("ga4_budget", [_row("w2", [_item("ga4", "ok", found=_found(accounts=[{"id": "accounts/9", "name": "GA", "properties": [
                {"id": "properties/91", "name": "unread-prop", "firebase_project": None}]}]))])], MATCH),
            ("ads_skipped", [_row("w2", [_item("admob", "ok", found=ADMOB_WHOLE), _item("ads", "skipped")])], MATCH),
            ("ads_submcc", [_row("w2", [_item("ads", "ok", found=_found(customers=[{"id": "1234500020", "name": "Top MCC", "manager": True,
                "children": [{"id": "1234500021", "name": "Sub MCC", "manager": True}]}]))])], MATCH),
            ("admob_nostore", [_row("w2", [_item("admob", "ok", found=ADMOB_FOUND)])], MATCH),
            ("owner_row", [_row("w2", [_item("ga4", "ok")], partner_view_of_owner_row=True)], MATCH),
            ("admob_pending", [_row("w2", [_item("admob", "pending")])], MATCH),
            ("gone", [_row("w2", [_item("ga4", "error", "google", found={"at": AT, "error": "google"})], disconnected=True)], MATCH),
            ("gone_whole", [_row("w2", [_item("ga4", "ok", found=GA4_FOUND)], disconnected=True)], MATCH),
            ("gone_unread", [_row("w2", [_item("admob", "pending")], disconnected=True)], MATCH),
            ("cut", [_row("w2", [_item("admob", "ok", found=ADMOB_WHOLE)])], dict(MATCH, hints=[], partial=True)))},
        "due409": {"lists": {"alpha": _list("alpha", due[:1])}, "scanStatus": 409,
                   "scan": {"error": "not_due", "msg": "Server me dikkat — thodi der baad try karo"},
                   "after": {"alpha": _list("alpha", [_row("d1", [_item("admob", "ok", found=ADMOB_FOUND)])])}},
    }


BASES = [{"id": "alpha", "name": "Alpha Demo", "base": ""}, {"id": "beta", "name": "Beta Demo", "base": "/t/beta"}]
LOCK_RUN = {"lines": ["Abhi tak koi run nahi chala.", "Agla run: 15:30 IST (har ghante :30 IST pe)"]}   # a locked partner's /api/me (D17 C-P8)


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    if NODE is None:
        pytest.skip("node is not installed")
    reg = sections.load()
    keys = list(reg["shared"]["keys"]) + [k for s in reg["sections"] for k in s["keys"] if k != "placement_deduction"]   # a split-only key
    full = {k: {"marker": k} for k in keys}
    full["placements"] = [{"id": "p1", "marker": "placements", "deduction_pct": 0.2468, "cause": "MK_cause_ivt", "cause_text": "MK_cause_text"}]
    core, parts = _partner_files(full)
    own = sections.key_owner(reg)
    world = {
        "reg": {"sections": [{"id": s["id"], "label": s["label"], "needs": s["needs"]} for s in reg["sections"]]},
        "full_gz": _gz(full), "core_gz": _gz(core), "sec_gz": {i: _gz(p) for i, p in parts.items()},
        "full_canon": _canon(full), "strip_markers": ["0.2468", "MK_cause_ivt", "MK_cause_text"],
        "me": {"owner": _me(reg, [], role="owner", tenant=None, ro=False, admin=True, admin_api=True),
               "partner_no_value": _me(reg, ["value"]), "partner_all": _me(reg, []),
               "staff_partner_host": _me(reg, [], role="staff"),
               "partner_locked": _me(reg, [], locked=True, sections=[], sec=[], run=LOCK_RUN),
               "partner_no_deductions": _me(reg, ["deductions"]),
               "partner_admin": _me(reg, [], role="partner_admin"),
               "owner_staff": _me(reg, [], role="staff", tenant=None, ro=False, admin=False, admin_api=False),
               # Phase 3: the owner host's /api/me bases (admins: every tenant; staff: their own), tenant id order; stores: the Worker reads ?t= on the store APIs
               "owner_bases": _me(reg, [], role="owner", tenant=None, ro=False, admin=True, admin_api=True, bases=BASES, stores=True),
               "owner_one_base": _me(reg, [], role="owner", tenant=None, ro=False, admin=True, admin_api=True, bases=BASES[:1], stores=True),
               # (D26b) two companies at "/": no one root company — the owner card fails safe (none), as the Worker marks no line then
               "owner_two_roots": _me(reg, [], role="owner", tenant=None, ro=False, admin=True, admin_api=True, bases=[BASES[0], dict(BASES[1], base="")], stores=True),
               "admin_beta_only": _me(reg, [], role="owner", tenant=None, ro=False, admin=True, admin_api=True, bases=BASES[1:], stores=True),
               "staff_beta": _me(reg, [], role="staff", tenant=None, ro=False, admin=False, admin_api=False, bases=BASES[1:], stores=True),
               "staff_root": _me(reg, [], role="staff", tenant=None, ro=False, admin=False, admin_api=False, bases=BASES[:1]),
               "partner_bases": _me(reg, [], bases=BASES)},
        "appsel": {"alpha_acc": _pub(1), "beta_acc": _pub(3),
                   "catalog": [{"account_id": _pub(1), "app_id": "a1"}, {"account_id": _pub(1), "app_id": "a2"},
                               {"account_id": _pub(3), "app_id": "b1"}, {"account_id": _pub(3), "app_id": "b2"}],
                   "alpha": {"accounts": {_pub(1): {"decided": True, "selected": ["a1", "a2"]}}},
                   "beta": {"accounts": {_pub(3): {"decided": True, "selected": ["b1"]}}}},
        "cn": _cn_world(),
        "value_keys": [k for k, o in own.items() if o == "value"],
    }
    d = tmp_path_factory.mktemp("sections_js")
    js, wp = str(d / "app.js"), str(d / "world.json")
    html = _page()
    with open(js, "w", encoding="utf-8") as f:
        f.write(max(re.findall(r"<script>(.*?)</script>", html, re.S), key=len))
    with open(wp, "w", encoding="utf-8") as f:
        json.dump(world, f)
    subprocess.run([NODE, "--check", js], check=True, capture_output=True)
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "sections_frontend.js"), js, wp],
                         check=True, capture_output=True, text=True, timeout=90)
    rep = json.loads(out.stdout)
    assert rep["errors"] == [], rep["errors"]
    rep["world"] = world
    return rep


def O(report, k):
    assert k in report["out"], (k, report["errors"])
    return report["out"][k]


@needs_node
@pytest.mark.check("C-G1")
def test_owner_and_legacy_load_the_one_full_file_with_no_sec_file(report):
    for k in ("owner_full", "legacy_full"):
        r = O(report, k)
        assert r["same"] is True
        assert [u.split("?")[0] for u in r["fetched"] if u != "GET /api/me"] == ["GET /dashboard_new.json.gz", "GET dashboard.json.gz"]   # (no parts here)
    # the owner's page never depends on the Worker's health: no answer, 404, 5xx, a login-less 401 -> the full file, no sec
    assert all(v is True for v in O(report, "me_other_failures").values()), O(report, "me_other_failures")
    # D19: only the partner login's own 401 {login} reloads the page (Cloudflare Access asks for a new OTP); no /auth/login
    r = O(report, "me_401_goes_to_login")
    assert (r["href"], r["reloads"], r["got"], r["after_plain_401"]) == ("", 1, None, 1)
    # 12 Dec: the app's page came from the phone and the sign-in is over → the server's address (its sign-in), no data asked; data on
    # screen stays; a page of the server's own as ever
    assert O(report, "phone_page_signed_out") == {"start": ["moved", ["/?in"], 0], "shown": ["moved", []], "company": [True, []], "server": []}
    # (13 Dec 2026) an open page whose sign-in ended kept asking and showed old numbers without a word ("update kyu nahi hua")
    r = O(report, "open_page_signed_out")
    assert r["open"][:2] == [False, False] and r["open"][2]
    assert r["over"] == [True, True, r["open"][2], ["GET /api/me"], True]      # the button beside the same age, the numbers stay
    assert r["line_down"] == r["server_error"] == [True, True] and r["back"] == [False, False]      # only a clear answer ends it
    assert r["no_data"] == [True, True, True, ""] and r["no_line"] == [False, False, True, ""]       # nothing on screen: never a green "Live"
    html = _page()
    assert re.search(r'<span class="live" id="freshness"[^>]*>.{0,120}<button type="button" class="in-again" id="fresh-in" hidden onclick="location\.reload\(\)">Sign in again</button></span>', html)
    small = html[html.index("@media(max-width:1000px){\n    .topbar{"):]      # a phone / tablet: the app's name beside it keeps its room
    assert ".topbar #freshness.out #fresh-txt{display:none}" in small[:small.index("\n  }")]
    # … and an /api/me that stands still on a bad line is asked again, three times at most
    # (12 Dec) the phone's own copy first: "⟳" on the chip until the new data came, or its line failed; partners never ask for a root part
    assert O(report, "phone_copy") == {"then": [True, False, True], "fails": [True, False, True], "partner": [], "company": []}
    assert O(report, "me_stands_still") == {"twice": [[12000, 24000, 48000], True], "safari": [[12000, 24000], True],
                                            "never": [[12000, 24000, 48000], False], "down": [[12000], False]}


@needs_node
@pytest.mark.check("C-G1")
def test_a_partner_host_with_a_failing_api_me_never_asks_for_an_owner_file(report):
    r = O(report, "partner_host_me_fails")
    for k in ("net", "s503", "s500", "s404", "html200"):
        assert r[k]["rejected"] is True and r[k]["owner_files"] == [], (k, r[k])
    assert "Data abhi load nahi ho paya" in r["note"] and "dashboard.json" not in r["note"]
    assert r["lookalike_is_owner"] is True          # only the exact pm=1 cookie marks a partner host


def test_partner_core_plus_sections_loads_back_to_the_full_dashboard(report):
    r = O(report, "partner_all")
    assert r["same"] is True and r["failed"] == 0 and r["owner_files"] == []
    me = report["world"]["me"]["partner_all"]
    assert sorted(u.split("?")[0] for u in r["fetched"] if "sec/" in u) == sorted(["GET sec/_core.json.gz"] + ["GET sec/%s.json.gz" % i for i in me["sec"]])


@needs_node
@pytest.mark.check("C-D2a")
def test_a_failing_refresh_of_api_me_keeps_the_partners_section_list(report):
    r = O(report, "me_blip_keeps_what_was_known")
    own = report["world"]["value_keys"]
    assert r["ro"] is True and not set(own) & set(r["keys"]) and r["owner_files"] == []


def test_strip_at_in_the_page_covers_the_registry():
    body = re.search(r"const STRIP_AT=\[(.*?)\];", _page()).group(1)
    have = set(re.findall(r"\{key:'([^']*)',list:'([^']*)',id:'([^']*)'\}", body))
    want = {(e["key"], e["list"], e["id"]) for s in sections.load()["sections"] for e in s.get("strip", [])}
    assert want <= have


@needs_node
@pytest.mark.check("C-D2a")
def test_stripped_fields_come_back_only_with_the_deductions_section(report):
    r = O(report, "strip")
    assert r["core_has"] is False and r["off_has"] is False       # no planted value in the core or in the page without the section
    assert r["off_rows"] == 1 and r["off_row_keys"] == ["id", "marker"]
    assert r["on_row"] == {"id": "p1", "marker": "placements", "deduction_pct": 0.2468, "cause": "MK_cause_ivt", "cause_text": "MK_cause_text"}
    assert r["on_strip_key_left"] is False
    assert r["odd_ok"] is True and r["generic"] is True           # absent rows / fields / lists never throw; any key, list path and id


@needs_node
@pytest.mark.check("C-G1")
def test_each_section_is_tried_twice_and_a_failed_one_is_left_out_with_a_banner(report):
    ok = O(report, "retry_once")
    assert ok["has_value"] is True and ok["tries"] == 2 and ok["failed"] == 0
    r = O(report, "section_fails_twice")
    for n in ("s500", "net", "bad_gzip"):
        assert r[n]["has_value"] is False and r[n]["has_other"] is True and r[n]["tries"] == 2, (n, r[n])
        assert r[n]["failed"] == ["value"] and r[n]["owner_files"] == []
    assert "value" in r["banner"] and "load nahi ho paya" in r["banner"]
    assert "load nahi ho paya" not in r["clean_banner"]
    k = O(report, "refresh_keeps_last_good")
    assert k["kept"] is True and k["owner_files"] == []


@needs_node
@pytest.mark.check("C-G1")
def test_a_failing_core_on_a_partner_host_never_falls_back_to_the_owner_files(report):
    r = O(report, "core_fails")
    assert r["owner_files"] == [] and r["core_tries"] == 2
    assert "Data abhi load nahi ho paya" in r["note"] and "dashboard.json" not in r["note"]


@needs_node
@pytest.mark.check("C-D2a")
def test_a_locked_partner_gets_the_small_page_and_no_data_request(report):
    r = O(report, "locked")
    assert r["rejected"] is True and r["fetched"] == [] and r["owner_files"] == []
    assert "Owner se baat karo" in r["note"] and "Data not ready" in r["note"]   # D20b: the lock card, not the old note


@needs_node
@pytest.mark.check("C-P8")
def test_a_locked_page_checks_every_minute_shows_the_runs_real_status_and_opens_once_the_data_is_in(report):
    r = O(report, "lock_poll")
    for n in ("admin", "viewer"):
        o = r[n]
        assert o["polls"] == 1, n
        assert (o["locked"], o["net"], o["busy"], o["open"]) == (0, 0, 0, 1), n   # reloads so far, after each 1-minute check
        assert o["out"] == [0, 1], n                    # the sign-in is over: reloaded (the server asks for it), never while a scan runs
        assert "har 1 minute me khud dobara dekhta hai" in o["note"], n
        assert '<div class="ac-line" id="lock-run">Abhi tak koi run nahi chala.<br>Agla run: 15:30 IST (har ghante :30 IST pe)</div>' in o["note"], n
        # each check redraws the Worker's lines (escaped), nothing of its own
        assert o["run"] == "Run chal raha hai — 15:01 IST se (16 min)<br>Step 15/30: Reading GA4<br>&lt;b&gt;x", n
        for w in ("lagbhag", "kuchh ghante", "%", "bacha"):                  # no estimate (D17 d)
            assert w not in o["note"], (n, w)
    assert "🔗 Connect" in r["admin"]["note"]
    assert "Owner se baat karo" in r["viewer"]["note"]
    assert r["owner"] == [1, 0, 1]                      # the owner waiting for a company's first build: the same


OWNER_WORDING = ("wahi <b>tick</b> karo", "GitHub ka robot", "tick karke wapas laao", "Naya AdMob account add karna hai", "Robot agle run me apply karega")


@needs_node
@pytest.mark.check("C-P6")
def test_a_partner_hosts_accounts_page_has_none_of_the_owners_wording(report):
    r = O(report, "settings_texts")
    for t in OWNER_WORDING:
        assert t in r["owner"], t                                       # the owner host: as before
    for p in ("partner_admin", "partner_all", "staff_partner_host"):    # partner_all: a viewer, and the owner signed in there (D13)
        for t in OWNER_WORDING:
            assert t not in r[p], (p, t)
        assert "Demo One" in r[p] and "Demo Two" in r[p] and "🚫 Hidden — 1" in r[p], p   # the apps and what is hidden still show


@needs_node
@pytest.mark.check("C-P7")
def test_a_new_app_is_listed_unticked_and_only_its_admins_can_tick_it(report):
    r = O(report, "new_apps")
    box = 'appNewTick(event,'
    for p, can in (("owner", True), ("owner_all", False), ("owner_root", False), ("partner_admin", True), ("partner_all", False),
                   ("staff_partner_host", False)):
        h = r[p]
        assert "🆕 Nayi — 1" in h and "Demo Three" in h and "1/2 visible" in h, p
        assert "✓ Visible — 1" in h and "🚫 Hidden" not in h, p          # its own group: neither visible nor hidden
        assert (box in h) is can and ("tick karo" in h) is can, p
        assert 'data-rw' not in h[h.index("🆕 Nayi"):h.index("✓ Visible")], p   # a partner's read-only page still shows the box
    for k, sent in (("tick_partner", ["POST /api/connect/tick"]), ("tick_owner", ["POST /api/connect/tick?tenant=alpha"])):
        t = r[k]
        assert t["sent"] == sent and t["body"] == {"app": "a3"}, k
        assert json.loads(t["box"]) == {"checked": True, "disabled": True} and json.loads(t["selected"]) == ["a1"], k   # the Worker adds it, not the page
        assert t["toast"] == "✅ Tick ho gaya — agle run se dashboard pe dikhegi", k
        assert "✅ agle run se dashboard pe" in t["html"] and "checked disabled" in t["html"], k
    t = r["tick_refused"]
    assert json.loads(t["box"]) == {"checked": False, "disabled": False} and json.loads(t["selected"]) == ["a1"]
    assert t["toast"] == "MK_REFUSED" and "✅ agle run" not in t["html"]
    sv, acc = r["save_off"], report["world"]["appsel"]["alpha_acc"]
    assert sv["fetched"] == ["POST /api/config/save?t=alpha"]
    assert [b["content"]["ops"] for b in sv["bodies"]] == [[{"path": ["accounts", acc], "value": {"decided": True, "selected": []}, "off": ["a1"]}]]


@needs_node
@pytest.mark.check("C-P7")
def test_a_saved_selection_copy_gives_way_to_the_served_file_with_its_save_and_a_tick(report):
    r, A = O(report, "sel_merge"), _pub(1)
    assert r["sent"] == [[{"path": ["accounts", A], "value": {"decided": True, "selected": ["a1"]}, "off": ["a2"]}]]
    assert r["stored"]["accounts"] == {A: {"decided": True, "selected": ["a1"]}} and r["stored"]["off"] == {A: ["a2"]}
    assert r["before_build"] == ["a1"]                                    # served is older than the save: this device's copy
    assert r["after_build"] == ["aN", "a1"] and r["after_store"] is None  # served = the save + aN (ticked elsewhere): copy gone
    assert r["dirty"] == ["aN", "aM"] and r["dirty_keys"] == [A]          # an unsaved edit stays on top, with the new tick
    assert r["all_off"] == {A: ["a1", "a2", "aN", "aM"]}                  # "none": every row unticked


@needs_node
@pytest.mark.check("C-P9")
def test_each_connect_line_names_its_gmail(report):
    r = O(report, "cn_gmail")
    nm = lambda h: re.findall(r'<span class="ac-nm">([^<]*)</span>', h)    # (D23) each login row's name: its Gmail, else its products
    assert nm(r["partner"]) == ["gmail.1@example.test", "AdMob"]         # the owner's line on a partner host: no Gmail (the Worker sends none)
    assert nm(r["none"]) == ["AdMob"] and "🔄 Gmail jodo</span>" in r["none"]   # no Gmail: its products + the "Gmail jodo" pill on the row
    # (e2) a line from before D17: "Gmail pata nahi → 🔄 Gmail jodo" (the row's own consent link), a working line too
    jodo = 'Gmail pata nahi → <a href="/api/connect/start?row=cn_p2">🔄 Gmail jodo</a>'
    assert jodo in r["none"]
    assert "row=cn_p4\">🔄 Gmail jodo</a>" in r["none_off"] and "Disconnected → <a" in r["none_off"]
    assert "Gmail pata nahi" not in r["partner"]                         # a known Gmail, and the owner's line (no gmail key)
    # the owner host: a link on its own line, text only on the partner's (the owner's Gmail never goes into a partner line)
    assert '<a href="/api/connect/start?row=cn_o2">🔄 Gmail jodo</a>' in r["owner_none"]
    assert "Gmail pata nahi → 🔄 Gmail jodo</div>" in r["owner_none"] and "row=cn_p2" not in r["owner_none"]
    assert "Gmail pata nahi" not in r["owner"]
    assert "&lt;i&gt;x@example.test" in r["escaped"] and "<i>x@" not in r["escaped"]
    assert nm(r["owner"]) == ["gmail.1@example.test", "gmail.2@example.test"]   # the owner host: every line


@needs_node
@pytest.mark.check("C-D2b")
def test_staff_on_a_partner_host_sees_every_tab_read_only(report):
    r = O(report, "staff_on_partner_host")
    assert r["same"] is True and r["hidden"] == 0 and r["tabsOff"] == 0
    assert r["ro"] is True and r["cfg"] is False


@needs_node
@pytest.mark.check("C-D2a")
def test_partner_without_value_gets_no_value_data_and_no_value_tab(report):
    r = O(report, "partner_no_value")
    vk = set(report["world"]["value_keys"])
    assert vk and vk == {"value", "roi", "source"}
    assert not vk & set(r["keys"])
    assert not [u for u in r["fetched"] if "sec/value" in u]
    assert "value" in r["hidden"] and "review" in r["hidden"]       # review needs value: off with it
    assert r["hnavHidden"] is True                                  # the hub's own button for review
    assert "overview" not in r["hidden"]
    assert "value" not in r["tabs"]["all"] and "value" not in r["tabs"]["app"]
    assert r["on"] == ["overview"]                                  # show('value') → the Overview
    assert r["ro"] is True


@needs_node
@pytest.mark.check("C-D2b")
def test_partner_with_all_sections_has_every_tab_and_the_value_data(report):
    r = O(report, "partner_all_sections")
    assert r["hidden"] == 0
    assert {"value", "roi", "source"} <= set(r["keys"])
    assert "value" in r["allTabs"] and "value" in r["tabs"]
    assert set(r["allTabs"]) - set(r["tabs"]) <= {"audience", "firstopen", "scr", "cpx"}   # only the tabs a build must point to


@needs_node
@pytest.mark.check("C-D8")
def test_read_only_viewer_cannot_save_or_post(report):
    r = O(report, "read_only")
    assert r["ro"] is True
    assert r["cfg"] is False and r["gh"] == "undefined" and r["rv"] is None
    assert r["anyStatus"] == 403 and r["anyGet"] != 403
    assert r["posts"] == []
    assert O(report, "owner_not_read_only")["ro"] is False


WRITE_FNS = ["accNameSave", "accNameSet", "appPickToggle", "appPickAll", "appPickSave", r"appNameEdit\(true\)", "bApprAll",
             "bApprMetricSave", "bSaveCountryMetric", "bSaveCountryBtn", "fcSaveStart", "lvAct", "doOk", "doKal", "panelAct", "cardAct",
             "featAct", "snzAct", "bulkAct", "hRowAct", "hBulk", "decAct", "fxmSave", r"fxmEdit(?=\('\$)"]


@pytest.mark.check("C-D8")
def test_every_write_control_in_the_templates_carries_data_rw():
    page = _page()
    call = re.compile(r"\b(?:%s)\s*\(" % "|".join(WRITE_FNS))
    handler = re.compile(r"""\son(?:click|change|input)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
    seen = 0
    for m in handler.finditer(page):
        if not call.search(m.group(1) or m.group(2)):
            continue
        seen += 1
        tag = page[page.rfind("<", 0, m.start()):page.find(">", m.end())]
        assert "data-rw" in tag, page[m.start() - 60:m.end()]
    assert seen >= 8
    # the delegated controls (data attributes, no inline handler): the review's action buttons, the CPI levels, the forecast start
    for attr in ("data-rvact", "data-rsact", "data-rsff", "data-rssnz", "data-rsbulk", "data-rsdec", "data-rshact", "data-rshbulk",
                 "data-cpx-lvact", "data-cpx-lvset", "data-roi-fcsave", "data-roi-fcauto"):
        for m in re.finditer(r"\s%s=" % attr, page):
            tag = page[page.rfind("<", 0, m.start()):m.start()]
            if re.search(r'data-(rvact="tog"|rsact="open")', page[m.start():m.start() + 24]):
                continue                                              # the open / expand buttons only read
            assert "data-rw" in tag, tag[:160]
    assert "html.ro [data-rw]{display:none!important}" in page


@needs_node
def test_partners_and_users_panel_is_owner_only_lists_accounts_and_lock_and_has_no_disabled_control(report):
    r = O(report, "pu_panel")
    assert r["owner"] is True and r["partner"] is False
    assert r["partnerLogout"] is True and r["ownerLogout"] is False
    assert r["partnerFetched"] == []
    assert sorted(r["ownerFetched"]) == ["GET /api/admin/tenants", "GET /api/admin/users",       # + Connect: one list per partner
                                         "GET /api/connect/list?tenant=alpha", "GET /api/connect/list?tenant=beta"]
    assert "a@example.test" in r["painted"] and "Alpha Demo" in r["painted"] and "data-pu-edit" in r["painted"]
    assert "pub-1111111111" in r["painted"] and "Locked" in r["painted"] and "Open" in r["painted"]   # alpha open with its account, beta locked
    assert "pu-dis" not in r["painted"] and "Disabled" not in r["painted"]                                  # AM6
    assert r["saveBody"] == {"email": "n@example.test", "role": "partner_viewer", "tenants": ["alpha"]}


def test_deploy_guard_needles_stay_in_the_page():
    page = _page()
    assert 'fetchGzJson("dashboard.json.gz"' in page and 'fetchGzJson("dashboard.json"' in page
    assert "fetch('selected_apps.json')" in page and "async function load(){" in page


def test_the_owner_path_has_no_merge_and_the_page_has_no_owner_fallback_for_partners():
    page = _page()
    assert "mergeSections" not in page and "SEC_ALL" not in page and "placement_deduction" not in page
    # load() and refreshData(): no /dashboard fallback on a partner host, on a /t/<id>/ page, or while the page is moving
    assert page.count("if(onPartner()||tBase()||e.message==='moved') throw e;") == 2
    assert "p.deduction_pct==null?''" in page and "p.cause_text===undefined?''" in page    # a stripped placement shows no Deduction tile / Root cause line


# ── Connect (D9-D12) ─────────────────────────────────────────────────────────────────────────────────────────────────
def _text(h):
    return _sp(unescape(re.sub(r"<[^>]+>", "", h)))


def _sp(h):
    """(D23) A Kya mila count is one unit on screen ("5\\xa0Firebase\\xa0projects"): read here with plain spaces."""
    return h.replace("\xa0", " ")


def _forms(h):
    return re.findall(r'<form method="get" action="/api/connect/start"[^>]*>(.*?)</form>', h, re.S)


def _checked(form):
    return re.findall(r'<input type="checkbox" name="p" value="([^"]+)" checked>', form)


def _get_url(form):
    """The URL a browser builds when this GET form is sent: the ticked boxes and the hidden inputs, in order."""
    q = [(n, unescape(v)) for t, n, v, c in re.findall(r'<input type="(checkbox|hidden)" name="([^"]+)" value="([^"]*)"( checked)?>', form)
         if t == "hidden" or c]
    return "/api/connect/start?" + urllib.parse.urlencode(q)


def _line(h, word, row):
    """The Disconnected / Update line of a row: (its textContent, whether the word is a link to start?row=<row>)."""
    m = re.search(r'<div class="cn-do">((?:Disconnected|Naye feature ke liye permission chahiye) → (?:<a [^>]*>)?%s(?:</a>)?)</div>' % word, h)
    return (_text(m.group(1)), '<a href="/api/connect/start?row=%s">%s</a>' % (row, word) in m.group(1)) if m else (None, False)


def _match(h):
    """(D23) The Match row of a Connect block: its <details> (no fold inside it)."""
    return h.split('data-cn-k="alpha|m"', 1)[1].split("</details>", 1)[0]


def _mrow(m, pkg):
    """(D23) One app line of the Match: (its name, its pills [(class, text)], its hint lines)."""
    m = m.replace("<wbr>", "")
    row = next(x for x in m.split('<div class="cn-app">')[1:] if ">%s<" % pkg in x or '"cn-pk">%s<' % pkg in x)
    row = row.split('<div class="cn-app">')[0]
    return (unescape(re.search(r'<span class="cn-nm">([^<]*)</span>', row).group(1)),
            re.findall(r'<span class="pill ([^"]+)">([^<]*)</span>', row), re.findall(r'<span class="cn-warn">([^<]*)</span>', row))


ALLOWED_CN_HANDLERS = {("onclick", "cnClick(event)"), ("onchange", "cnTick(event,&quot;alpha&quot;)"),
                       ("onsubmit", "return !!this.querySelector('input[name=p]:checked')"),
                       ("ontoggle", "this.isConnected&amp;&amp;cnOpen(this)")}   # a login / IDs / Match <details>: its open state, kept in the page only (not for a replaced copy)


@needs_node
@pytest.mark.check("C-D8@2")
def test_partner_admin_connect_survives_read_only(report):
    r = O(report, "cn_read_only")
    assert r["ro"] is True                                                  # <html class="ro">
    card = r["card"]
    assert 'id="cn-root"' in card and card in r["settings"] and "data-rw" not in card
    assert set(re.findall(r'\s(on[a-z]+)="([^"]*)"', card)) == ALLOWED_CN_HANDLERS
    assert "Connect</button>" in card
    # Settings open: the list, then the one due item looked at without a click (the read-only page still POSTs it)
    assert r["fetched"] == ["GET /api/connect/list", "POST /api/connect/scan"]
    assert r["bodies"] == [{"id": cid("ro1"), "product": "admob"}]
    # Disconnect (confirm yes) → POST delete {id}; the reply is drawn
    assert r["del"]["fetched"] == ["POST /api/connect/delete"] and r["del"]["bodies"] == [{"id": cid("ro2")}]
    assert cid("ro2") not in r["del"]["painted"] and cid("ro1") in r["del"]["painted"]
    # partner_viewer: nothing under /api/connect/ fetched or rendered
    v = r["viewer"]
    assert v["fetched"] == [] and v["card"] == "" and "/api/connect/" not in v["settings"] and "cn-root" not in v["settings"]


@needs_node
@pytest.mark.check("C-D9")
def test_connect_button_on_owner_and_partner_admin_dashboards(report):
    r = O(report, "cn_button")
    # owner: inside #pu-root, one picker per partner, all three ticked, the partner's id, the owner line
    forms = _forms(r["owner"])
    assert len(forms) == 2
    alpha = [f for f in forms if '<input type="hidden" name="tenant" value="alpha">' in f]
    assert len(alpha) == 1 and _checked(alpha[0]) == ["admob", "ga4", "ads"]
    assert ">Connect</button>" in alpha[0] and "Partner ka apna Gmail use karein" in r["owner"]
    # partner_admin: the same form, no tenant input, no owner line
    pf = _forms(r["partner"])
    assert len(pf) == 1 and _checked(pf[0]) == ["admob", "ga4", "ads"] and 'name="tenant"' not in pf[0]
    assert "Partner ka apna Gmail use karein" not in r["partner"]
    assert _get_url(pf[0]) == "/api/connect/start?p=admob&p=ga4&p=ads"
    # an untick survives a repaint (a scan reply): owner (alpha only) and partner_admin
    oa = [f for f in _forms(r["ownerAfter"]) if 'name="tenant" value="alpha"' in f][0]
    ob = [f for f in _forms(r["ownerAfter"]) if 'name="tenant" value="beta"' in f][0]
    assert _checked(oa) == ["admob", "ga4"] and _get_url(oa) == "/api/connect/start?p=admob&p=ga4&tenant=alpha"
    assert _checked(ob) == ["admob", "ga4", "ads"]
    pa = _forms(r["partnerAfter"])[0]
    assert _checked(pa) == ["admob", "ga4"] and _get_url(pa) == "/api/connect/start?p=admob&p=ga4" and "p=ads" not in _get_url(pa)
    # partner_viewer, staff on a partner host, staff on the owner host: no Connect markup, no request
    for p in ("partner_all", "staff_partner_host", "owner_staff"):
        n = r["none"][p]
        assert "/api/connect/" not in n["settings"] and "cn-root" not in n["settings"] and n["fetched"] == [], p


@needs_node
@pytest.mark.check("C-P16")
def test_the_owner_connects_a_companys_google_ads_on_its_own_line_on_the_owner_host_only(report):
    """D26: the owner joins the MCC on the root company's line (every company line on the owner host carries its own
    Connect with Google Ads, posting that company's id — no new button); a partner host shows its own Connect only, never
    another company's line (the root's included)."""
    r = O(report, "cn_button")
    forms = _forms(r["owner"])
    for tid in ("alpha", "beta"):
        f = [x for x in forms if '<input type="hidden" name="tenant" value="%s">' % tid in x]
        assert len(f) == 1 and "ads" in _checked(f[0]) and _get_url(f[0]) == "/api/connect/start?p=admob&p=ga4&p=ads&tenant=" + tid
    pf = _forms(r["partner"])
    assert len(pf) == 1 and 'name="tenant"' not in pf[0]


@needs_node
@pytest.mark.check("C-D12")
def test_connect_status_and_kya_mila_render(report):
    r = O(report, "cn_render")
    P, B = r["partnerRows"], r["beforeRows"]
    # status texts exactly as the server sends them, per product
    a = _text(P[cid("pa")])
    assert "AdMob: " + TXT["ok"] in a and "Firebase + GA4: " + _fail("project") in a and "Google Ads: " + TXT["skipped"] in a
    assert "Kya mila: 1 account · 4 apps · 5 ad units" in a and "GA4 properties" not in a     # a failed product has no Kya mila
    assert "com.example.alpha" in a and _pub(1) in a and "Alpha Studio" in a
    assert 'data-cn-del="%s"' % cid("pa") in P[cid("pa")]
    assert "AdMob: " + TXT["pending"] in _text(P[cid("pb")])
    # disconnected: the one row line, a Reconnect link
    assert _line(P[cid("pc")], "Reconnect", cid("pc")) == (TXT["disconnected"], True)
    assert "AdMob: " not in _text(P[cid("pc")])
    # owner-made rows on the partner host: status + the Reconnect / Update link, no Disconnect, no Kya mila
    assert _line(P[cid("pd")], "Update", cid("pd")) == (TXT["update"], True)
    assert _line(P[cid("pe")], "Reconnect", cid("pe")) == (TXT["disconnected"], True)
    for k in ("pd", "pe"):
        assert "data-cn-del" not in P[cid(k)] and "Kya mila" not in P[cid(k)], k
    # GA4 Kya mila + an Update line on a partner-made row
    f = _text(P[cid("pf")])
    assert "Kya mila: 2 GA4 properties · 2 app streams · 1 Firebase project" in f and "projects/111" in f and "com.example.gamma" in f
    assert _line(P[cid("pf")], "Update", cid("pf")) == (TXT["update"], True)
    assert "Google Ads: " + TXT["ok"] in f and "Google Ads accounts" not in f      # an Ads item with no found (hidden): no Kya mila
    # Google Ads Kya mila: customers + a manager's listed children, their apps; names escaped
    g, gh = _text(P[cid("ph")]), P[cid("ph")]
    assert "Kya mila: 3 Google Ads accounts · 2 apps" in g and "Alpha MCC" in g and "manager" in g
    assert all(i in g for i in ("1234500001", "1234500002", "1234500003")) and "com.example.epsilon" in g and "GOOGLE_APP_STORE" not in g
    assert all('<span class="tid">%s</span>' % i in gh for i in ("1234500001", "1234500002", "1234500003"))   # (D23) ids only as chips
    # (D23 design) an IDs row's logo sits in the row's gutter (never alone on a line); its chips in a box of their own after
    # the name (a chip that wraps stays in their column)
    assert gh.count('<div class="cn-idr">') == gh.count('<div class="cn-idr"><span class="cn-ic">') == gh.count('</span><span class="cn-idv"><span class="tid">') >= 3
    assert "&lt;img" in gh and "<img" not in gh
    # (D23 design) an id chip breaks only after its ':' '~' '/' (a <wbr>), never 1-3 characters alone on a line
    f_ = P[cid("pf")]
    assert '<span class="tid">1:<wbr>111:<wbr>android:<wbr>aa</span>' in f_ and '<span class="tid">properties/<wbr>1</span>' in f_
    assert '<span class="tid">ca-app-%s~<wbr>%s</span>' % (_pub(1), "1" * 10) in P[cid("pa")]
    # the Data check app chip on a phone: its name from the left, "12 din" never split
    assert ".banner.dcheck .dc-go{text-align:left}" in _page() and "opacity:.85;white-space:nowrap}" in _page()
    # a row the list cut for size: its text + " +", then list?row=<id> is fetched and its Kya mila drawn
    assert "AdMob: " + TXT["ok"] + " +" in _text(B[cid("pg")]) and "Kya mila" not in B[cid("pg")]
    assert "GET /api/connect/list?row=" + cid("pg") in r["fetched"]
    assert "Kya mila: 1+ accounts · 7 apps · 9 ad units" in _text(P[cid("pg")])
    # the Match: a column per product the match has (Google Ads too when it carries ads), the hints whole
    m = _match(r["partner"])
    assert _mrow(m, "com.example.alpha") == ("Alpha Studio", [("p-g", "AdMob ✓"), ("p-g", "Firebase + GA4 ✓"), ("p-g", "Google Ads ✓")], [])
    # (D23 review) no grey ✗ here: a login's GA4 failed, another's AdMob is pending (the ✗ cases: test_match_cross_…)
    assert _mrow(m, "com.example.beta") == ("Beta Run", [("p-g", "AdMob ✓")], ["⚠️ AdMob↔Firebase link baaki ho sakta hai"])   # a package hint: under its app
    assert _mrow(m, "com.example.gamma")[0] == "Gamma prop"                                   # no AdMob app: the GA4 property's name
    # a match without ads keys (roas OFF / no Ads data): no Google Ads pill
    om = _match(r["ownerPanel"])
    assert [p for _, p in _mrow(om, "com.example.alpha")[1]] == ["AdMob ✓", "Firebase + GA4 ✓"] and "Google Ads" not in om
    assert "⚠️ GA4 property ka Firebase link baaki: Gamma prop" in _text(m)                   # a property hint: the property by its name
    # (D23) a property no login names: its id as a chip, never loose text
    assert '⚠️ GA4 property ka Firebase link baaki: <span class="tid">properties/9</span></div>' in r["unnamed"]
    # owner host: a partner-made row shows its lines + who / when, never a start?row link; an owner-made row has the links
    O_ = r["ownerRows"]
    assert _line(O_[cid("op1")], "Update", cid("op1")) == (TXT["update"], False)
    assert _line(O_[cid("op2")], "Reconnect", cid("op2")) == (TXT["disconnected"], False)
    for k in ("op1", "op2"):
        assert "start?row=" not in O_[cid(k)] and "by a@example.test · 29 Nov" in _text(O_[cid(k)]) and 'data-cn-del="%s"' % cid(k) in O_[cid(k)]
    assert _line(O_[cid("oo1")], "Update", cid("oo1")) == (TXT["update"], True) and 'data-cn-del="%s"' % cid("oo1") in O_[cid("oo1")]
    assert "Partner ka apna Gmail use karein" in r["ownerPanel"] and "Kya mila: 1 account" in _sp(r["ownerPanel"])
    d = r["ownerDel"]
    assert (d["fetched"], d["bodies"]) == (["POST /api/connect/delete"], [{"id": cid("oo1")}])
    # the reply is drawn in the owner's panel: the deleted row gone, the other rows and beta's block still there
    assert 'data-cn-del="%s"' % cid("oo1") not in d["painted"] and 'data-cn-del="%s"' % cid("op1") in d["painted"]
    assert '<div data-cn-t="beta"' in d["painted"] and '<input type="hidden" name="tenant" value="beta">' in d["painted"]
    # a partial match: "Match +" and no hint guessed
    assert '<span class="ac-nm">Match +</span>' in r["partial"] and "link baaki" not in r["partial"]
    # back from Google: ?cn=ok → Settings, the query dropped, the pending item looked at; ?cn_err=denied → the flash
    b = r["bootOk"]
    assert b["on"] == ["settings"] and b["repl"] == ["/"] and b["flash"] is None
    assert b["fetched"] == ["GET /api/connect/list", "POST /api/connect/scan"] and b["bodies"] == [{"id": cid("b1"), "product": "admob"}]
    assert "AdMob: " + TXT["ok"] in _text(b["html"])
    e = r["bootErr"]
    assert e["on"] == ["settings"] and e["repl"] == ["/"] and "Fail ❌ (aapne Allow nahi kiya)" in _text(e["html"])
    assert r["bootBad"] == {"on": ["overview"], "repl": [], "flash": None}       # an odd cn_err is ignored


@needs_node
@pytest.mark.check("C-D12")
def test_due_items_rescan_on_settings_open(report):
    r = O(report, "cn_due")
    # only the due item is looked at, without a click; the reply (token gone) shows Disconnected → Reconnect
    assert r["fetched"] == ["GET /api/connect/list", "POST /api/connect/scan"]
    assert r["bodies"] == [{"id": cid("d1"), "product": "admob"}]
    assert '<div class="cn-do">Disconnected → <a href="/api/connect/start?row=%s">Reconnect</a></div>' % cid("d1") in r["html"]
    # once per page load: Settings opened again lists, scans nothing
    assert r["again"] == {"fetched": ["GET /api/connect/list"], "bodies": []}
    # 409 not_due (another tab scanned first): the list again, its result drawn, no toast and no second scan
    n = r["notDue"]
    assert n["fetched"] == ["GET /api/connect/list", "POST /api/connect/scan", "GET /api/connect/list"]
    assert n["toast"] == ""
    assert "AdMob: " + TXT["ok"] in _text(n["html"]) and TXT["pending"] not in _text(n["html"])


@needs_node
@pytest.mark.check("C-D9")
def test_owner_add_partner_inputs_survive_the_automatic_scan_repaint(report):
    r = O(report, "cn_owner_typing")
    # the scan the page sent by itself while the owner typed (one run, as on a fresh load); the busy paint, then its reply repainted the block
    assert r["fetched"] == ["GET /api/connect/list?tenant=alpha", "GET /api/connect/list?tenant=beta", "POST /api/connect/scan"]
    assert "AdMob: " + TXT["pending"] in _text(r["atScan"]["alpha"])
    p = r["painted"]
    assert "AdMob: " + TXT["ok"] in _text(p) and TXT["pending"] not in _text(p)
    # the reply is drawn in the scanned partner's own block only
    a, b, od = r["blocks"]["alpha"], r["blocks"]["beta"], cid("od1")
    assert 'data-cn-del="%s"' % od in a and "Kya mila: 1 account" in _sp(a)
    assert od not in b and "data-cn-del" not in b and "Kya mila" not in b and '<input type="hidden" name="tenant" value="beta">' in b
    # R3-F-FOCUS: the list / busy / reply repaints touch only the [data-cn-t] blocks; #pu-root itself is built once (puEnsure),
    # so its inputs (value, focus, caret) are the same nodes, and the HTML outside the connect blocks is unchanged
    assert r["rebuilds"] == 1 and r["atScan"]["sets"] == r["sets"]
    assert r["atScan"]["rs"] == r["rs"]                         # no Settings rebuild (render / rerender) in the scan window either
    assert r["outside"] == r["atScan"]["outside"] and '<input id="pu-tid"' in r["outside"] and '<div data-cn-t="alpha"' in r["outside"]
    # a full repaint (puEnsure after a section toggle / user save) draws the typed "Add partner" values back, escaped
    q = r["repainted"]
    assert '<input id="pu-tid" placeholder="partner-a" autocomplete="off" value="gamma">' in q
    assert '<input id="pu-tname" placeholder="Partner A" autocomplete="off" value="Gamma &quot;Demo&quot;">' in q          # escaped, never raw
    assert '<input id="pu-thost" placeholder="partner.example.com" autocomplete="off" value="gamma.example.test">' in q
    assert r["refocus"] == ["focus", "2,4"]                     # ...and the field typed in gets its focus and caret back
    # Add partner sends what was typed; after its 200 the inputs are empty again
    a = r["added"]
    assert a["bodies"] == [{"id": "gamma", "name": 'Gamma "Demo"', "host": "gamma.example.test"}]
    assert '<input id="pu-tid" placeholder="partner-a" autocomplete="off" value="">' in a["painted"] and "gamma.example.test" not in a["painted"]


@needs_node
@pytest.mark.check("C-D12")
def test_owner_cn_err_flash_shows_only_in_the_clicked_partners_block(report):
    r = O(report, "cn_owner_flash")
    fail = "Fail ❌ (" + REASONS["denied"] + ")"
    assert r["stored"] == "beta"                       # the click inside beta's block, kept for the trip to Google
    c = r["clicked"]
    assert c["flash"] == {"err": "denied", "t": "beta"} and c["left"] is False      # read once, then dropped
    assert fail in _text(c["beta"]) and fail not in _text(c["alpha"])
    assert _text(c["panel"]).count(fail) == 1
    # no stored click (storage blocked, an old link): no telling which partner, so every block shows it
    u = r["unknown"]
    assert u["flash"] == {"err": "denied", "t": None} and fail in _text(u["alpha"]) and fail in _text(u["beta"])


@needs_node
@pytest.mark.check("C-D12")
def test_owner_connect_runs_one_at_a_time_so_no_due_item_is_left_unscanned(report):
    r = O(report, "cn_owner_serial")
    # two runs at once would scan two items of one row together; the server gives the second claim to no one
    assert r["maxFlying"] == 1
    assert r["bodies"] == [{"id": cid("od2"), "product": "admob"}, {"id": cid("od2"), "product": "ga4"}]
    assert r["fetched"].count("POST /api/connect/scan") == 2
    assert "AdMob: " + TXT["ok"] in _text(r["painted"]) and "Firebase + GA4: " + TXT["ok"] in _text(r["painted"])


@needs_node
@pytest.mark.check("C-D12")
def test_kya_mila_counts_are_singular_only_for_exactly_one(report):
    got = [_sp(re.search(r'<div class="cn-km">Kya mila: (.*?)</div>', h).group(1)) for h in O(report, "cn_plural")]
    # (D23 design) each count is one unit with its noun: a phone never breaks "5" from "Firebase projects"
    assert "3+\xa0GA4\xa0properties · 0\xa0app\xa0streams · 1\xa0Firebase\xa0project" in O(report, "cn_plural")[4]
    assert got == ["1 account · 1 app · 1 ad unit", "2 accounts · 0 apps · 2 ad units",
                   "1 GA4 property · 1 app stream · 1 Firebase project", "2 GA4 properties · 0 app streams · 2 Firebase projects",
                   "3+ GA4 properties · 0 app streams · 1 Firebase project", "1 Google Ads account · 1 app"]
    # LP31: the GA4 line under Kya mila — how many properties the scan read (never a silent cut)
    foot = [re.findall(r'<div class="cn-foot[^"]*">.*?</div>', _sp(h)) for h in O(report, "cn_plural")]
    assert foot == [[], [], ['<div class="cn-foot">GA4: 1 of 1 property read</div>'], ['<div class="cn-foot">GA4: 2 of 2 properties read</div>'],
                    ['<div class="cn-foot cn-cut">⚠️ GA4: 1 of 3+ properties read</div>'], []]
    assert _page().count("const cnN=") == 1 and len(re.findall(r"\bs=cnN\(", _page())) == 3     # the one helper, in all three summaries
    # (D23 review) a GA4 property never read (past the budget), web only (streams: []) or failed: no Firebase pill, ✓ or ✗
    assert not any("Firebase ✓" in h or "Firebase ✗" in h for h in O(report, "cn_plural"))


def _lines(h):
    """A login's Apps: [(name, package, [pills])] in order (a package's <wbr> break points left out)."""
    h, out = h.replace("<wbr>", ""), []
    for x in h.split('<div class="cn-app">')[1:]:
        nm = re.search(r'<span class="cn-nm">(.*?)</span>', x).group(1)
        pk = re.search(r'<span class="cn-pk">(.*?)</span>', x)
        out.append((unescape(nm), pk.group(1) if pk else "", re.findall(r'<span class="pill ([^"]+)"[^>]*>([^<]*)</span>', x)))
    return out


@needs_node
@pytest.mark.check("C-U6")
def test_kya_mila_is_one_line_per_app_across_the_products(report):
    one, two, nolink, ios, mcc = O(report, "cn_apps")
    # a package breaks after its dots on a phone (a <wbr> after each), never mid-word with one letter left over
    assert '<span class="cn-pk">com.<wbr>example.<wbr>one</span>' in one["apps"]
    assert one["apps"].startswith('<div class="cn-sec cn-apps"><div class="cn-sh"><b>Apps</b>: 3</div>')
    # an AdMob app is a line; a GA4 stream / Ads app joins the line of its package or starts its own; a ✓ per product that
    # found it, a grey ✗ where that product read all it found — GA4 here did not (a property past the budget, one failed): no
    # GA4 ✗ and no Firebase ✗ (another property may hold the app); Firebase ✓ = the stream's own Firebase app
    assert _lines(one["apps"]) == [
        ("One", "com.example.one", [("p-g", "AdMob ✓"), ("p-g", "Firebase ✓"), ("p-g", "GA4 ✓"), ("cn-no", "Google Ads ✗")]),
        ("com.example.two", "", [("cn-no", "AdMob ✗"), ("p-g", "GA4 ✓"), ("p-g", "Google Ads ✓")]),
        ("com.example.three", "", [("cn-no", "AdMob ✗"), ("p-g", "Google Ads ✓")])]
    # an Android AdMob app with no store link may be any package: no ✗ on it, and no AdMob ✗ on another line; a property read
    # with an error is its own line with the reason (its stream still a line: GA4 ✓, no Firebase pill)
    assert _lines(nolink["apps"]) == [
        ("No Store", "", [("p-g", "AdMob ✓"), ("p-y", "Store link nahi")]),
        ("com.example.nolink", "", [("p-g", "Firebase ✓"), ("p-g", "GA4 ✓"), ("p-g", "Google Ads ✓")]),
        ("com.example.lf", "", [("p-g", "GA4 ✓"), ("cn-no", "Google Ads ✗")])]
    g = nolink["heads"][1]
    assert [n for n, _, _ in _lines(g)] == ["linkfail-prop"] and '<span class="cn-why">google</span>' in g
    assert '<div class="cn-foot cn-cut">⚠️ GA4: 1 of 2 properties read</div>' in _sp(g)
    # iOS: the App Store id (AdMob, Ads) and the bundle id (GA4) are two lines, neither with a ✗; an iOS bundle id equal to
    # an Android app's package is another app (the Worker joins Android only): its own line, the Android one keeps its ✗
    assert _lines(ios["apps"]) == [
        ("Eye", "1234567890", [("p-b", "iOS"), ("p-g", "AdMob ✓"), ("p-g", "Google Ads ✓")]),
        ("Twin", "com.example.twin", [("p-g", "AdMob ✓"), ("cn-no", "GA4 ✗"), ("cn-no", "Google Ads ✗")]),
        ("com.example.eye.ios", "", [("p-b", "iOS"), ("p-g", "Firebase ✓"), ("p-g", "GA4 ✓")]),
        ("com.example.twin", "", [("p-b", "iOS"), ("p-g", "Firebase ✓"), ("p-g", "GA4 ✓")])]
    # a pill's tooltip names the account an app was found in — never its raw id (an account with no name here: "AdMob account")
    tips = [t for x in (one, nolink, ios, mcc) for t in re.findall(r' title="([^"]*)"', x["apps"])]
    assert "AdMob: AdMob account" in tips and not [t for t in tips if "pub-" in t], tips
    # a sub-MCC's apps were not read: no Google Ads ✗ (AdMob read whole: its ✗ on the Ads app's line)
    assert _lines(mcc["apps"]) == [
        ("Bee", "com.example.b", [("p-g", "AdMob ✓")]),
        ("com.example.leaf", "", [("cn-no", "AdMob ✗"), ("p-g", "Google Ads ✓")])]
    # the GA4 heading keeps only the properties that are no app's line: web only, not read, failed (its reason); no pill on them
    g = one["heads"][1]
    assert [n for n, _, _ in _lines(g)] == ["web-prop", "unread-prop", "failed-prop"] and "pill" not in g.split('<div class="cn-app">', 1)[1]
    assert '<span class="cn-why">google</span>' in g and '<div class="cn-foot cn-cut">⚠️ GA4: 3 of 5 properties read</div>' in _sp(g)
    # a login with GA4 alone, read whole: no AdMob / Ads pill (not joined there); a property with no Firebase link and a stream
    # with no Firebase app: a grey ✗; a linked property whose stream names no Firebase app: no Firebase pill (not known); one
    # package in two properties, one stream with its Firebase app: ✓; one package in an unlinked property and in a linked one
    # whose stream names no Firebase app: no Firebase pill (the linked one may hold it)
    assert _lines(two["apps"]) == [("com.example.four", "", [("cn-no", "Firebase ✗"), ("p-g", "GA4 ✓")]),
                                   ("com.example.five", "", [("p-g", "GA4 ✓")]),
                                   ("com.example.seven", "", [("p-g", "Firebase ✓"), ("p-g", "GA4 ✓")]),
                                   ("com.example.six", "", [("p-g", "GA4 ✓")])]


@needs_node
@pytest.mark.check("C-U6")
def test_match_cross_only_when_every_login_read_that_product_whole(report):
    r = O(report, "cn_match_whole")
    G, B, A = ("p-g", "Firebase + GA4 ✓"), ("cn-no", "Firebase + GA4 ✗"), ("cn-no", "Google Ads ✗")
    whole = {"com.example.beta": [("p-g", "AdMob ✓"), B, A], "com.example.gamma": [("cn-no", "AdMob ✗"), G, A]}
    no_ga4 = {"com.example.beta": [("p-g", "AdMob ✓"), A], "com.example.gamma": [("cn-no", "AdMob ✗"), G, A]}
    no_admob = {"com.example.beta": [("p-g", "AdMob ✓"), B, A], "com.example.gamma": [G, A]}
    want = {"whole": whole, "ga4_none": whole, "ads_skipped": whole, "gone_whole": whole,
            "ga4_failed": no_ga4, "ga4_budget": no_ga4, "owner_row": no_ga4, "gone": no_ga4,
            "admob_pending": no_admob, "admob_nostore": no_admob, "gone_unread": no_admob,
            "ads_submcc": {"com.example.beta": [("p-g", "AdMob ✓"), B], "com.example.gamma": [("cn-no", "AdMob ✗"), G]},
            "cut": {"com.example.beta": [("p-g", "AdMob ✓")], "com.example.gamma": [G]}}
    assert set(r) == set(want)
    for k, w in want.items():
        assert {p: _mrow(_match(r[k]), p)[1] for p in w} == w, k


@needs_node
@pytest.mark.check("C-U6")
def test_an_admob_account_with_no_name_is_named_never_by_its_id(report):
    one, two = O(report, "cn_plural")[:2]
    assert "<span>🏢 AdMob account</span>" in one and _pub(3) not in one
    assert "<span>🏢 AdMob account 1</span>" in two and "<span>🏢 AdMob account 2</span>" in two
    assert _pub(3) not in two and _pub(4) not in two


@needs_node
@pytest.mark.check("C-D9")
def test_owner_connect_block_has_the_partner_cards_connect_heading(report):
    r, head, sub = O(report, "cn_button"), "<h3>🔗 Connect</h3>", "<h5>🔗 Connect</h5>"
    assert _page().count("🔗 Connect") == 1                    # the partner_admin card's one heading string, reused (no new wording)
    for h in (r["owner"], r["ownerAfter"]):                     # each partner (D27): after its users and their form, above its Data line; a scan repaint keeps it
        assert h.count(sub) == 2 and head not in h              # one level under <h4>Partners</h4>, not the panel title's <h3>
        for t in ("alpha", "beta"):
            assert '</details><div data-cn-t="%s" onclick="cnClick(event)">%s<form method="get"' % (t, sub) in h, t
    assert r["partner"].count(head) == 1 and r["partnerAfter"].count(head) == 1    # the partner card keeps its one heading
    assert "<h5>" not in r["partner"] and "<h5>" not in r["partnerAfter"]
    assert "\n  [data-cn-t] h5{margin:8px 0 4px}" in _page()


@needs_node
@pytest.mark.check("C-D12")
def test_an_opened_kya_mila_or_match_stays_open_across_a_repaint(report):
    r = O(report, "cn_open")
    for k in r["keys"]:
        assert '<details class="ac-row cn-row" data-cn-k="%s" open ontoggle="this.isConnected&amp;&amp;cnOpen(this)">' % k in r["opened"], k
        assert '<details class="ac-row cn-row" data-cn-k="%s" ontoggle="this.isConnected&amp;&amp;cnOpen(this)">' % k in r["closed"], k
    assert r["opened"].count(" open ontoggle=") == 2 and " open ontoggle=" not in r["closed"]


@needs_node
@pytest.mark.check("C-U8")
def test_add_partner_takes_a_name_and_the_workers_domain_follows_it(report):
    """(D25) ＋ Add partner: the Website address box carries the Worker's domain after it; a name alone becomes <name>.<domain>."""
    r = O(report, "tadd_zone")
    z, n = r["zone"], r["none"]
    assert ('<label class="ac-f">Website address<span class="ac-sfx"><input id="pu-thost" placeholder="partner-a" autocomplete="off" value="">'
            '<span class="ac-sfx-z">.example.test</span></span></label>') in z["html"]
    assert '<label class="ac-f">Website address<input id="pu-thost" placeholder="partner.example.com" autocomplete="off" value=""></label>' in n["html"]
    assert "ac-sfx" not in n["html"]
    assert z["sent"] == [["gamma", ["gamma.example.test"]], [" Gamma. ", ["gamma.example.test"]], ["gamma.example.test", ["gamma.example.test"]],
                         ["x.gamma", ["x.gamma.example.test"]], ["GAMMA.Example.Test", ["gamma.example.test"]]], z["sent"]
    assert n["sent"] == [["gamma", ["gamma"]], [" Gamma. ", ["Gamma."]], ["gamma.example.test", ["gamma.example.test"]],
                         ["x.gamma", ["x.gamma"]], ["GAMMA.Example.Test", ["GAMMA.Example.Test"]]], n["sent"]   # no zone: as typed


def test_a_tenant_id_named_like_an_object_property_still_renders(report):
    r = O(report, "cn_proto_key")       # "constructor" passes TENANT_ID_RE; CNS.off must not read Object.prototype
    assert _checked(_forms(r["before"])[0]) == ["admob", "ga4", "ads"]
    assert _checked(_forms(r["after"])[0]) == ["admob", "ga4"]


def test_connect_links_use_the_page_link_colour():
    page = _page()
    # Update / Reconnect (owner blocks + partner card): the colour the page's .lnk links use, from its one (dark) :root theme
    assert "\n  [data-cn-t] a,#cn-root a{color:var(--cyan)}" in page
    assert re.search(r":root\{[^}]*--cyan:#[0-9a-f]{6}", page) and ".lnk{font-size:11.5px;color:var(--cyan)" in page
    assert page.count(":root{") == 1 and "prefers-color-scheme" not in page           # no light theme to cover


# ── Phase 3: the owner's partner dropdown and the /t/<id>/ pages ──────────────────────────────────────────────────────
def _opts(h):
    return re.findall(r'<option value="([^"]*)"( selected)?>([^<]*)</option>', h)


@needs_node
@pytest.mark.check("C-D6")
def test_partner_dropdown_lists_bases_and_moves_partner_staff(report):
    r = O(report, "tpick_owner")
    assert r["root_same"] is True and r["beta_same"] is True               # the owner's page loads as before, on / and on /t/beta/
    assert r["root"]["display"] == "" and _opts(r["root"]["html"]) == [("/", " selected", "Alpha Demo"), ("/t/beta/", "", "Beta Demo")]
    assert r["beta"]["display"] == "" and _opts(r["beta"]["html"]) == [("/", "", "Alpha Demo"), ("/t/beta/", " selected", "Beta Demo")]
    assert r["root_replaced"] is None and r["beta_replaced"] is None        # an admin is never moved
    for k in ("partner", "partner_bases", "legacy", "one_base"):            # a partner's own page, legacy, one dashboard only: no dropdown
        assert r[k]["display"] == "none", k
    assert r["partner"]["html"] == "" and r["partner_bases"]["html"] == "" and r["legacy"]["html"] == ""
    s = O(report, "tpick_staff")
    b = s["staff_beta"]                                                      # staff of beta only, on /: to /t/beta/, no root file asked
    assert b["replaced"] == "/t/beta/" and b["rejected"] == "moved" and b["data"] == []
    assert b["load"] == [] and b["refresh"] == []                           # boot and the 5-minute refresh: no /dashboard, no dashboard.json
    for k in ("staff_beta_on_t", "admin_beta_only", "owner", "staff_no_bases", "staff_root"):
        assert s[k]["replaced"] is None and s[k]["rejected"] is None, (k, s[k])
    page = _page()
    m = re.findall(r'<select[^>]*id="tpick"[^>]*>', page)
    assert len(m) == 1 and 'style="display:none"' in m[0] and " hidden" not in m[0]
    assert page.index('id="tpick"') < page.index('id="curtoggle"')


@needs_node
@pytest.mark.check("C-L1")
def test_t_page_reads_only_its_relative_files_and_never_the_owner_fallback(report):
    r = O(report, "t_page")
    for k in ("boot", "refresh"):
        assert r["beta"][k]["dash"] == [], (k, r["beta"][k])
        data = [u for u in r["beta"][k]["fetched"] if u != "GET /api/me" and not u.startswith(("GET /api/admin/", "GET /api/connect/"))]   # (D20b: the owner's lock card asks the admin lists and Connect)
        assert data and all(not u.split(" ", 1)[1].startswith("/") for u in data), data   # relative: the tree's own files
    assert r["root"]["boot"]["dash"] and r["root"]["refresh"]["dash"]       # control: the root page / keeps today's fallback


@pytest.mark.check("C-L1")
def test_no_unquoted_template_attribute():
    assert _page().count("=${") == 0           # every partner string sits in a quoted context, so the partner_clean pass suffices


def _skip_interp(s, i):
    """The index just past the ${ … } that starts at s[i] (braces balanced)."""
    d, j = 1, i + 2
    while j < len(s) and d:
        d += {"{": 1, "}": -1}.get(s[j], 0)
        j += 1
    return j


def _unquoted_handler_interps(page):
    """Every ${ … } inside an inline on…="…" handler that is not inside '…' there: it lands in the handler as code."""
    out = []
    for m in re.finditer(r'\bon[a-z]+="', page):
        i, q = m.end(), False
        while i < len(page) and page[i] != '"':
            if page.startswith("${", i):
                j = _skip_interp(page, i)
                if not q:
                    out.append(page[i + 2:j - 1])
                i = j
                continue
            q ^= page[i] == "'"
            i += 1
    return sorted(out)


# reviewed: each carries a code constant or a number, or a name quoted by uniQ / JSON.stringify + hAttr; a new one
# (a partner string as handler code) fails here until it is quoted and added
HANDLER_INTERPS = sorted(["apply", "fn", "fn", "fn", "fn", "hAttr(JSON.stringify(x.a))", "hAttr(JSON.stringify(app))", "idx", "idx", "r.go", "r.go", "call",
                          "f", "UNITRIPAGE-1", "UNITRIPAGE+1", "call(n)", "cx?cx.go(7):`uniImp('${uniQ(key)}','${impT(t)}',7)`",
                          "X", "X", "dt", "impA(t).slice(1)", "impA(t).slice(1)", "X.slice(1)", "go", "go", "go", "go", "N",
                          "late?\",'uni',30\":''", "k", "key==='pg'?'ASPGOLDOPEN':'ASOLDOPEN'",
                          "rw.goto==='unit'?`bGotoUnit('${rw.id}')`:`goPlacement('${rw.id}')`"])


@pytest.mark.check("C-L1")
def test_no_unquoted_handler_interpolation_or_concatenated_attribute():
    page = _page()
    assert _unquoted_handler_interps(page) == HANDLER_INTERPS
    assert re.findall(r"""[\s<][a-z-]+=(?:' ?\+|" ?\+)""", page) == []   # title='+x+' / title="+x+": an unquoted attribute
    assert _unquoted_handler_interps('<b onclick="f(\'${a}\', ${b})">') == ["b"]           # the scanner itself


@needs_node
@pytest.mark.check("C-D8")
def test_t_pages_send_t_and_never_use_the_browser_token(report):
    r = O(report, "t_cfg")
    d = r["beta_down"]                                                       # the API unreachable on /t/beta/: a toast, no GitHub call
    assert d["ret"] is False and d["gh"] == [] and d["toast"] == r["net"] and d["fetched"] == ["GET /api/config/status"]
    u = r["beta_up"]
    assert u["ret"] is True and u["fetched"] == ["GET /api/config/status", "POST /api/config/save?t=beta"]
    assert u["bodies"] == [{"file": "selected_apps", "content": {"v": 1, "ops": [{"path": ["accounts", "pub-1111111111"], "value": None}]}}]
    assert r["root_up"]["fetched"] == ["GET /api/config/status", "POST /api/config/save"]   # / as before
    rd = r["root_down"]                                                      # / too: no browser-token fallback since audit fix 2
    assert rd["ret"] is False and rd["gh"] == [] and rd["toast"] == r["net"]
    assert r["direct"] == "undefined"
    fx = r["fx"]                                                             # 💱 Reset to source on /t/beta/: beta's fx_month, no GitHub call
    assert "POST /api/config/save?t=beta" in fx["fetched"] and fx["gh"] == []
    assert {"file": "fx_month", "content": {"v": 1, "op": {"m": "2026-10", "rate": None}}} in fx["bodies"]


STORE_URL = re.compile(r"^(?:GET|POST) /api/(?:review|marks|levels)")


@needs_node
@pytest.mark.check("C-L2")
def test_t_pages_send_t_to_their_own_store(report):
    r = O(report, "t_store")
    b = r["beta"]                                                            # the owner on /t/beta/: beta's own store
    for u in ("GET /api/review/day?d=2026-10-02&t=beta", "POST /api/review/action?t=beta", "POST /api/marks?t=beta",
              "POST /api/marks/delete?t=beta", "GET /api/levels?t=beta", "POST /api/levels/act?t=beta"):
        assert u in b["fetched"], (u, b["fetched"])
    st = [u for u in b["fetched"] if STORE_URL.match(u)]
    assert len(st) == 6 and all(urllib.parse.parse_qs(urllib.parse.urlsplit(u.split(" ", 1)[1]).query).get("t") == ["beta"] for u in st), st
    root = [u for u in r["root"]["fetched"] if STORE_URL.match(u)]          # / as before: no t=
    assert len(root) == 6 and not any("t=" in u for u in root), root
    assert "POST /api/review/action" in root and "POST /api/marks" in root and "POST /api/levels/act" in root
    for k in ("partner", "skew"):                                            # partner users (D8); a Worker without stores (fail closed)
        x = r[k]
        assert x["rv"] is None and x["any"] == 403 and x["lv"] is False, (k, x)
        assert not any(u.startswith("POST") for u in x["fetched"]), (k, x["fetched"])
    assert r["skew_me"] is True                                              # the skew page did load the owner, only without stores
    page = _page()
    for name in ("async function rvPost(", "async function anyApi(", "async function lvSend("):
        i = page.index(name)
        guard = page[i:page.index("return", i)]                              # the guard: everything before the first return
        assert "ME.stores" in guard and "ME.ro" in guard, name
    for needle in ('"/api/review/"+path+tQ(path,t)', "'/api/marks'+path+tQ(path,t)", "(typeof tQ==='function'?tQ(path,t):'')",   # (t: All's one store; undefined = this page's)
                   '"rv_done_"+(tBase()?tBase()+":":"")+RV.doc.day'):
        assert page.count(needle) == 1, needle
    assert len(re.findall(r"""['"`]/api/(?:review|marks|levels)""", page)) == 3     # these three helpers are the only store calls


@needs_node
@pytest.mark.check("C-L2")
def test_t_pages_keep_their_own_pending_app_selection(report):
    r, A, B = O(report, "t_appsel"), _pub(1), _pub(3)
    assert r["root_tick"] == ["app_sel", "app_sel_v"]                        # / keeps today's key names
    assert r["beta_accs"] == [B]                                             # /t/beta/: no pending alpha account overlaid
    sv = r["beta_save"]
    assert "POST /api/config/save?t=beta" in sv["fetched"] and len(sv["bodies"]) == 1
    assert [o["path"] for o in sv["bodies"][0]["content"]["ops"]] == [["accounts", B]]   # only beta's ticked account
    assert {"app_sel:beta", "app_sel:beta_v", "app_sel", "app_sel_v"} <= set(r["beta_tick"])
    assert r["root_accs"] == [A] and sorted(r["root_pending"]["accounts"]) == [A]     # back on /: no beta account pending
    assert r["nav_beta_keys"] == ["navstate:beta"] and r["nav_root_keys"] == ["navstate"]
    assert r["nav_root_app"] == "" and r["nav_beta_app"] == "Beta App"       # beta's last view never opens on /; its own comes back
    assert r["nav_beta_app2"] == "" and r["nav_root_app2"] == "Alpha App"    # and the reverse
    assert r["nav_gone_app"] == "" and r["nav_kept_app"] == "Beta App"      # D22: a saved app this dashboard lacks (the company picker copied the view): All apps
    page = _page()
    assert re.findall(r"'app_sel[^']*'", page) == ["'app_sel'"] and "const selK=()=>'app_sel'+" in page
    assert re.findall(r"'navstate[^']*'", page) == ["'navstate'"] and "const navK=(t=tBase())=>'navstate'+" in page
    assert page.index("const selK=") < page.index("function appSelStore") and page.index("const navK=") < page.index("function _navSave")


@needs_node
@pytest.mark.check("C-U1")
def test_d20b_design_fixes_in_the_owner_list_the_settings_texts_and_the_save_bar(report):
    r = O(report, "d20bfix")
    # 1: the root company has no Connect lines by design → no pill (a partner company keeps "Not connected" / "1 connected")
    assert r["root_pill"]["root"] == "" and "🔗 Not connected" in r["root_pill"]["beta"] and "🔗 1 connected" in r["beta_connected"]
    # 3: "by <who tapped Connect> · 4 Dec" — the Google account stays in front, the date is the page's own (no ISO)
    assert '<span class="ac-nm">gmail.1@example.test</span><span class="ac-sub">by admin-a@example.test · 4 Dec</span>' in r["consent"]
    assert "2026-12-04" not in r["consent"]
    # 7: hours and minutes under a day
    assert r["rel"] == ["30 min ago", "59 min ago", "1 h ago", "1 h 40 min ago", "2 h ago", "2 h 5 min ago", "23 h 59 min ago", "1 days ago", "2 days ago"]
    # 6: the sidebar badge hides at 0
    assert r["badge0"] == {"hidden": True, "text": 0} and r["badge3"] == {"hidden": False, "text": 3}
    # 5: an undecided account's "all for now" and the $ rate row's "(finance)" are the owner's wording
    fx_line = lambda h: h.split('id="fxm-card"')[1].split("</div>")[0]   # (D24) the $ rate tab's first line
    assert "har mahine ka apna rate (finance)" in fx_line(r["s_owner_root"]) and fx_line(r["s_partner"]).endswith("₹ per $ · har mahine ka apna rate"), (fx_line(r["s_owner_root"]), fx_line(r["s_partner"]))
    assert "all for now (undecided)" in r["s_owner_root"] and "all for now (undecided)" not in r["s_partner"] and "1/1 visible" in r["s_partner"]
    # 8: the old-flow line is for the root company only (not a partner company; the owner's All page keeps it)
    root_only = "Naya AdMob account add karna hai?"
    assert root_only in r["s_owner_root"] and root_only in r["s_owner_all"]
    assert root_only not in r["s_owner_beta"] and root_only not in r["s_partner"]
    # 9: the accounts, then the bar that saves them — inside their card (D24: one card, one tab); "Save account names"
    for k in ("s_owner_root", "s_owner_beta", "s_partner"):
        h = r[k]
        assert h.index('id="aa-p-accounts"') < h.index("<h3>🏢 AdMob accounts</h3>") < h.index('<div class="ac-save"') < h.index('id="fxm-card"'), k
        assert "💾 Save account names</button>" in h and "💾 Save names</button>" not in h, k


@needs_node
@pytest.mark.check("C-U3")
def test_the_lock_cards_one_sentence_waits_for_the_connect_list_and_the_run(report):
    r = O(report, "d20bfix")
    # 2: a partner admin: nothing until its Connect list is in; a line there (the run going on) → nothing; no line → "Connect"
    assert r["admin_unknown"] == "" and r["admin_has_line"] == ""
    assert r["admin_no_line"] == "Neeche 🔗 Connect se apna Google account jodo. " and r["admin_el"] == r["admin_no_line"]
    # 4: a viewer is sent to the owner only when the run failed or never ran
    assert r["viewer"] == {"never": "Owner se baat karo. ", "failed": "Owner se baat karo. ", "running": "", "done": "", "none": ""}
    assert r["viewer_el_running"] == "" and r["viewer_el_never"] == "Owner se baat karo. "
    # D27 (C-U9): AdMob not connected yet (the run gate "connect") → the viewer is sent to the owner; a run going on → nothing
    assert r["viewer_gate"] == {"connect": "Owner se baat karo. ", "running": ""}


@needs_node
@pytest.mark.check("C-U9")
def test_partners_flow_users_inside_each_partner_its_next_step_and_per_partner_actions(report):
    r = O(report, "pu_flow")
    rows, at = r["rows"], r["loginTxt"]
    on, cn1 = ["g", "🔐 OTP on"], ["b", "🔗 1 connected"]
    # the next-step pill in every state (users? a login? the Worker's run gate run.k); "Not connected" is left out only while the
    # pill says the Connect step (plan: the same thing twice), never on another step or a real 🔒 Locked
    nxt = _ist_next(r["at"] / 1000)
    assert {k: v["pills"] for k, v in rows.items()} == {
        "op": [on, ["g", "✅ Open"], cn1],
        "lk": [on, ["r", "🔒 Locked"], ["y", "🔗 Not connected"]],          # other accounts in its build (its gate: connect)
        "nu": [on, ["y", "👤 User add karein"], ["y", "🔗 Not connected"]],
        "nl": [on, ["y", "⏳ User ka login baaki"], ["y", "🔗 Not connected"]],   # a login on another company is not this one's
        "nc": [on, ["y", "🔗 AdMob Connect baaki"]],
        "na": [on, ["r", "⚠️ AdMob account nahi juda"], cn1],
        "nr": [on, ["r", "⚠️ AdMob account nahi juda"], cn1],              # an account the root build holds too
        "nw": [on, ["y", "⏳ Pehla run " + nxt], cn1],                      # the list came 3 h ago (:10): the next :30 IST after that
        "ng": [on, ["y", "⏳ Run chal raha hai"], cn1],
        "nd": [on, ["y", "⏳ Publish ho raha hai"], cn1],
        "nn": [on, ["r", "⚠️ AdMob me data nahi"], cn1],                   # D27c: its run is over, AdMob gave no rows
        "nf": [on, ["r", "⚠️ Pichhla run fail"], cn1],
        "ox": [["y", "🔐 OTP not updated"], ["g", "✅ Open"], cn1],
        "oy": [["r", "🔐 OTP off"], ["g", "✅ Open"], cn1],
        "constructor": [on, ["y", "⏳ User ka login baaki"], ["y", "🔗 Not connected"]],   # an id that is an Object.prototype key
    }, {k: v["pills"] for k, v in rows.items()}
    assert (r["at"] // 1000) % 3600 == 600 and nxt != _ist_next(time.time()) and len(nxt) == 9, (r["at"], nxt)   # the clock's next run is another
    # the Data line: no data yet (its own words + the Worker's lines) vs a real lock vs open
    assert rows["nw"]["data"] == "⏳ Pehla data abhi nahi bana<br>x" and rows["lk"]["data"].startswith("🔒 Locked — build me is partner ke alawa accounts hain")
    assert rows["op"]["data"] == "✅ Open — build ke saare accounts is partner ke hain"
    # each Add user email box has an id (a repaint keeps its focus and caret: uiSaveFocus)
    assert {k: v["emailId"] for k, v in rows.items()} == {k: "pu-uf-email-%s|%s" % (k, k) for k in rows}
    # each partner's users inside its row: email · role · its last login on THIS partner; a staff of two companies in both
    assert rows["op"]["users"] == [["two@example.test", "Staff · login abhi nahi"], ["s-nl@example.test", "Staff · login " + at]]
    assert rows["nc"]["users"] == [["two@example.test", "Staff · login " + at]]
    assert rows["nl"]["users"] == [["v-nl@example.test", "Partner viewer · login abhi nahi"], ["s-nl@example.test", "Staff · login abhi nahi"]]
    assert rows["nu"]["users"] == [] and rows["nu"]["empty"] and not rows["op"]["empty"]
    assert rows["constructor"]["users"] == [["c@example.test", "Partner viewer · login abhi nahi"]]
    assert rows["op"]["btns"] == ["edit:two@example.test@op", "del:two@example.test@op", "edit:s-nl@example.test@op", "del:s-nl@example.test@op"]
    assert r["lone"] is False                                                # (a staff with no company: API only, drawn nowhere)
    for k, v in rows.items():
        assert v["form"], k                                                  # each partner its own "＋ Add user"
        o = v["order"]
        assert all(x >= 0 for x in o) and o == sorted(o), (k, o)            # Users → Connect → Data → AdMob accounts → Sections
        assert v["otpAfter"], k
    # the OTP line + 🔄 only when something is wrong (off / not updated); "on" is the pill alone
    assert [k for k, v in rows.items() if v["otpLine"] is not None] == ["ox", "oy"]
    assert "🔄 Update OTP login" in rows["ox"]["otpLine"] and "🔄 Set up OTP login" in rows["oy"]["otpLine"]
    # no 👥 Users tab or card any more
    assert "users" not in r["tabs"] and r["tabs"][:1] == ["partners"] and r["usersCard"] is False, r["tabs"]
    # Edit: in the partner's own form, the email fixed, the role picked; Cancel goes back to Add; Save keeps the other companies
    assert r["edit"] == {"sum": '<span class="ac-nm">✏️ Edit user</span><span class="ac-sub">two@example.test</span>', "emailInput": False, "role": "staff", "cancel": True}
    assert r["cancelled"] is True
    assert r["editSave"] == [{"email": "two@example.test", "role": "staff", "tenants": ["op", "nc"]}]
    assert r["editC"] == '<span class="ac-nm">✏️ Edit user</span><span class="ac-sub">c@example.test</span>'
    assert r["saveC"] == [{"email": "c@example.test", "role": "partner_viewer", "tenants": ["constructor"]}]
    assert r["seenC"] is True, "the constructor company's own row starts open on its page"
    assert r["typedC"] == {"bodies": [{"email": "typed@example.test", "role": "partner_admin", "tenants": ["constructor"]}], "leak": []}, r["typedC"]
    # Add: a new email → this partner only; one that exists (any case, spaces) → this partner added to its others
    assert r["addNew"] == [{"email": "new@example.test", "role": "partner_viewer", "tenants": ["nu"]}]
    assert r["addOld"] == [{"email": "two@example.test", "role": "staff", "tenants": ["op", "nc", "nw"]}]
    # a partner-role user of another company: the page says why, naming it, and sends nothing (partner role = one company)
    assert r["addPartnerRole"] == {"posts": [], "toast": "⚠️ v-nl@example.test pehle se P nl me hai — partner role ka user ek hi company me rehta hai. "
                                                         "Pehle wahan se Delete karein."}, r["addPartnerRole"]
    # Delete in one partner: with other companies → only off this one (POST users); its only company → deleted; No → nothing
    assert r["delRest"] == {"posts": ["POST /api/admin/users"], "bodies": [{"email": "two@example.test", "role": "staff", "tenants": ["op"]}]}
    assert r["delOnly"] == {"posts": ["POST /api/admin/users/delete"], "bodies": [{"email": "v-nl@example.test"}]}
    assert r["delNo"] == {"posts": [], "bodies": []}
    # (D28) the page's own "Pakka?" box, as the harness answers it: its title + who line
    assert r["confirms"] == ["Company se hatayein? two@example.test · P nc", "User delete karein? v-nl@example.test · P nl",
                             "Company se hatayein? two@example.test · P op"]
    # All companies: "abhi data nahi bana" + the next step, once the lists are in; open / unknown / no list: nothing added
    assert r["step"] == {"nu": " — User add karein", "nc": " — AdMob Connect baaki", "nf": " — Pichhla run fail", "op": "", "zz": ""}
    assert '<div class="banner dcheck">⚠️ P nu: abhi data nahi bana — User add karein</div>' in r["allHtml"]
    assert '<div class="banner fault">⚠️ other line</div>' in r["allHtml"]
    assert "P nu: abhi data nahi bana</div>" in r["allNoUsers"]


@needs_node
@pytest.mark.check("C-U16")
def test_d27c_a_run_over_with_no_admob_data_is_its_own_red_step_and_sends_a_viewer_to_the_owner(report):
    # the Worker's run.k "nodata" (its run is over, AdMob gave no rows): a red "⚠️ AdMob me data nahi" — never "⏳ Publish ho raha hai"
    rows = O(report, "pu_flow")["rows"]
    assert rows["nn"]["pills"] == [["g", "🔐 OTP on"], ["r", "⚠️ AdMob me data nahi"], ["b", "🔗 1 connected"]]
    assert rows["nd"]["pills"][1] == ["y", "⏳ Publish ho raha hai"]          # a build still being published: as before
    # the owner's Data line keeps its own words + the Worker's lines (as each no-data state)
    assert rows["nn"]["data"] == "⏳ Pehla data abhi nahi bana<br>Run poora hua, par AdMob se koi data nahi mila.<br>y"
    # a viewer is sent to the owner (as on a failed run or a Connect not done); its note element follows
    r = O(report, "d20bfix")
    assert r["viewer_nodata"] == "Owner se baat karo. " and r["viewer_el_nodata"] == "Owner se baat karo. "
    assert r["admin_nodata"] == ""                                         # a partner admin with a Connect line: it checks its Gmail there
    assert r["viewer"]["done"] == ""                                       # a build being published: nothing to do


def test_d20b_design_fixes_in_the_page_source():
    h = _page()
    # 10: Accounts & Apps reads no App / Period / month → the strip keeps the company picker + 💱 (as Review's does)
    for sel in ('body[data-screen="settings"] .topbar label.ctrl', 'body[data-screen="settings"] #rangecustom', 'body[data-screen="settings"] #rangemon',
                'body[data-screen="settings"] #smp-pick'):
        assert sel in h, sel
    # 11 + 12: the lock page drops the "Not ready yet" subtitle and a partner host's lock page has Logout
    assert "u.textContent='Not ready yet'" not in h
    assert h.count("LOGOUT_H+lockCard(") == 2 and "LOGOUT_H+lockCard(" not in h.split("function ownerNoData")[1].split("async function load")[0]
    # 13: a Connect fold is a tap target: a login / Match row is an .ac-row (48 px), the IDs fold 36 px (D23)
    assert re.search(r"\.cn-ids>summary\{[^}]*min-height:36px", h) and "'ac-row cn-row'" in h
    # 6: the Overview "Needs attention" pill is neutral at 0
    assert "uni-pn':'p-r'" in h.replace('"', "'") or "'p-r':'uni-pn'" in h.replace('"', "'")


# ── D26b (C-U12): the owner's own Google Ads (MCC) card ─────────────────────────────────────────────────────────────────────────
def _ticks(h):
    return re.findall(r'<input type="checkbox" name="p" value="([^"]+)"', h)


def _ids_in(h, tags):
    return [t for t in tags if cid(t) in h]


OA = ["oa1", "oa2", "oa3"]


@needs_node
@pytest.mark.check("C-U12")
def test_owner_card_in_every_company_view_above_the_tabs_never_in_a_row(report):
    r = O(report, "cn_owner_card")
    for v in ("root", "beta", "all"):
        h = r[v]["settings"]
        assert h.count('id="cn-own"') == 1 and h.index('id="cn-own"') < h.index(' aa-tabs" role="tablist"'), v   # above the tab bar
        assert 'id="cn-own"' not in r[v]["pu"], v                                                       # in no company's row
        card = r[v]["card"]
        assert '<input type="hidden" name="p" value="ads"><input type="hidden" name="tenant" value="alpha"><button type="submit">Connect</button>' in card, v
        assert _ticks(card) == [] and card.count("<form") == 1, v                                       # Google Ads only, nothing to tick
        assert _ids_in(card, OA + ["ra1", "pb1"]) == OA and "Match" not in card, v                      # its lines only, no Match
    # the company view's own list, plus the root company's (the card's) — never another company's
    assert r["root"]["fetched"] == ["GET /api/connect/list?tenant=alpha"]
    assert r["beta"]["fetched"] == ["GET /api/connect/list?tenant=alpha", "GET /api/connect/list?tenant=beta"]
    assert sorted(r["all"]["fetched"]) == ["GET /api/connect/list?tenant=alpha", "GET /api/connect/list?tenant=beta"]
    assert r["lock"]["fetched"] == ["GET /api/connect/list?tenant=beta"]      # the lock view has no card: the root company's list not read
    # the root company's own block: no Google Ads tick, none of the card's lines, its Match as before; a partner's: as before
    assert _ticks(r["root"]["root"]) == ["admob", "ga4"] and _ids_in(r["root"]["root"], OA + ["ra1"]) == ["ra1"] and "Match" in r["root"]["root"]
    assert _ticks(r["beta"]["beta"]) == ["admob", "ga4", "ads"] and _ids_in(r["beta"]["beta"], ["pb1"]) == ["pb1"]
    assert 'data-cn-t="beta"' in r["beta"]["pu"] and 'data-cn-t="alpha"' not in r["beta"]["pu"]


@needs_node
@pytest.mark.check("C-U12")
def test_owner_card_pills_say_each_state(report):
    r = O(report, "cn_owner_card")
    assert _text(r["root"]["sum"]) == "✓ 1 connected ⏳ Pakka karna baaki Disconnected"
    assert _text(r["none"]["sum"]) == "Not connected" and _text(r["wait"]["sum"]) == "⏳ Pakka karna baaki"
    assert 'class="pill p-g">✓ 1 connected' in r["root"]["sum"] and 'class="pill p-r">Disconnected' in r["root"]["sum"]


@needs_node
@pytest.mark.check("C-U12")
def test_owner_card_fails_safe_and_never_on_a_partner_host(report):
    r = O(report, "cn_owner_card")
    for v in ("noBases", "twoRoots"):      # no one root company: no card; each company's own Connect as before (Google Ads ticked)
        assert r[v]["card"] == "" and 'id="cn-own"' not in r[v]["settings"], v
        assert _ticks(r[v]["root"]) == ["admob", "ga4", "ads"], v
    assert r["partner"]["card"] == "" and 'id="cn-own"' not in r["partner"]["settings"] and "Owner Google Ads" not in r["partner"]["settings"]


@needs_node
@pytest.mark.check("C-U12")
def test_owner_card_refused_connect_flashes_where_it_was_clicked(report):
    r = O(report, "cn_owner_card")
    fail = "Fail ❌ (" + REASONS["denied"] + ")"
    c, w = r["fromCard"], r["fromRow"]
    assert c["kept"] == {"t": "alpha", "o": "1"} and c["flash"] == {"err": "denied", "t": "alpha", "o": True} and c["left"] == [False, False]
    assert fail in _text(c["card"]) and fail not in _text(c["row"]) and c["open"] is True      # the card's: there, the card open
    assert w["kept"] == {"t": "alpha", "o": None} and w["flash"] == {"err": "denied", "t": "alpha"}
    assert fail in _text(w["row"]) and fail not in _text(w["card"]) and w["open"] is False     # the row's: there only
