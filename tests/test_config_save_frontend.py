"""Settings saves through the dashboard Worker (SPEC_CONFIG_SAVE), frontend side. tests/config_save_frontend.js runs the
page's own script (frontend/index.html's largest <script>, after `node --check`) in a node vm with a scripted fetch and
reports what each saver sent. Checked here: the error texts (API errors carry the API's Hinglish message and the HTTP
status); the save goes only to POST /api/config/save — not reachable (404 / network error) says "Save fail (network) —
dobara try karo" and never falls back to GitHub (the browser-token path and its token boxes are gone); every saver sends
only the keys its click changes ({v: 1, ops}), whatever the page's own copy holds (a failed load, an old build): two
forecast starts in one tab both go, a rename sends one app, Approve sends that placement's metric and its countries; an
Approve clicked while the country list loads is saved once, a failed country load says so; an empty or reversed range
is refused with a toast and "Approve all pending" skips a metric that has no range; a failed save puts the page's copy
back so a retry sends the same ops; a failed load of the served copy refuses the save and every tick; a reload never
sends back an account this device did not change, keeps this device's own still-pending ones (over two reloads too) and
drops an older page version's overlay; a change made while its own save is on the way is sent by the next Save (a toast
says so); two saves of one file go in click order; an old browser GitHub token is removed on load; the Settings screen says when the
server cannot save and turns the save buttons off for a non-admin. Skipped where node is not installed."""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
SERVER_NOTE = "Save dashboard ke server se hota hai (aapke login se) — GitHub token ki zaroorat nahi"
NO_SERVER = "Server se save abhi band hai — admin ko batao"
ADMIN_ONLY = "Sirf admin settings badal sakta hai"
NET = "❌ Save fail (network) — dobara try karo"
BAD_RANGE = "❌ Range galat — low aur high dono number chahiye, low ≤ high (kuch save nahi hua)"
OK = "OK-MSG"
NOLOAD = "❌ Selection load nahi hua — page reload karo, phir save karo"
NO_CHANGE = "Selection me kuch nahi badla"
SAVING = "⏳ Saving…"
ACC_OK = "✅ Account naam save — robot agle refresh me apply karega"
SEL_OK = "✅ Save ho gaya — robot agle run me poora apply karega (hide + fetch band)"
MORE = "✅ Save ho gaya — beech me kiya badlav abhi baaki hai, Save dobara dabao"
A1, A2, A3 = "ca-app-pub-1111111111~2222222222", "ca-app-pub-1111111111~3333333333", "ca-app-pub-1111111111~4444444444"
U1 = "ca-app-pub-1111111111/5555555555"
B1, B2 = "ca-app-pub-2222222222~1111111111", "ca-app-pub-2222222222~3333333333"
P1, P2 = "pub-1111111111", "pub-2222222222"
CHANGE = {"v": 1, "ops": [{"path": ["accounts", "pub-1111111111"], "value": {"decided": True, "selected": [A1]}}]}
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


@pytest.fixture(scope="module")
def rep(tmp_path_factory):
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        html = f.read()
    js = max(re.findall(r"<script>(.*?)</script>", html, re.S), key=len)
    path = str(tmp_path_factory.mktemp("cfgfe") / "app.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(js)
    subprocess.run([NODE, "--check", path], check=True, capture_output=True)
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "config_save_frontend.js"), path],
                         check=True, capture_output=True, text=True, timeout=300)
    return json.loads(out.stdout)


def F(rep, name):
    assert name in rep["flows"], (name, rep["errors"])
    return rep["flows"][name]


def urls(flow):
    return [(c["method"], c["url"]) for c in flow["calls"]]


def saves(flow):
    """The body of every POST /api/config/save, in order."""
    return [c["body"] for c in flow["calls"] if c["url"] == "/api/config/save"]


def paths(body):
    return [op["path"] for op in body["content"]["ops"]]


def test_page_functions_exist_and_run_cleanly(rep):
    assert rep["errors"] == []
    for f in ("ghCommitFile", "ghCommit", "cfgFileKey", "cfgStatusOf", "cfgApiErrMsg", "cfgStatus", "renderSettings",
              "loadBaselineGeo"):
        assert rep["fns"][f] == "function", f
    for f in ("ghCommitDirect", "ghErrMsg", "ghToken", "ghSetToken", "ghForget", "GH_REPO"):   # the browser-token path: gone
        assert rep["fns"][f] == "undefined", f


def test_no_browser_token_path_left_in_the_page(rep):
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        html = f.read()
    for s in ('id="ghtok"', 'id="astok"', "api.github.com/repos", "GitHub token daalo", "Save token"):
        assert s not in html, s
    # the one place left: a token an admin pasted earlier is removed from the browser when the page loads
    assert html.count("gh_tok") == 1 and "localStorage.removeItem('gh_tok')" in html
    assert "gh_tok" in rep["removedAtLoad"]


def test_path_to_file_key_mapping(rep):
    assert rep["pure"]["file_keys"] == ["account_names", "app_names", "selected_apps", "approved_ranges",
                                        None, None, None, None, None]


def test_status_answer_decides_reachability(rep):
    s = rep["pure"]["status_of"]
    assert s[0] == {"reach": False}                                    # network error
    assert s[1] == {"reach": False}                                    # 404: no config API behind this host
    assert s[2] == {"reach": True, "server_save": True, "admin": True}
    assert s[3] == {"reach": True, "server_save": False, "admin": False}
    assert s[4] == {"reach": False} and s[5] == {"reach": False}       # a 200 that is not the API's JSON
    assert s[6]["reach"] is True and s[6]["admin"] is None and s[6]["status"] == 401
    assert s[7]["reach"] is True and s[7]["server_save"] is False


def test_api_error_text_is_the_hinglish_message_plus_the_status(rep):
    assert rep["pure"]["api_err"] == [
        "❌ Save fail — Sirf admin settings badal sakta hai (HTTP 403)",
        "❌ Save fail — GitHub token abhi Cloudflare me nahi daala (HTTP 503)",
        "❌ Save fail — GitHub token expire/galat (HTTP 502 · GitHub 401)",
        "❌ Save fail — Token ko repo me likhne ki permission nahi (HTTP 502 · GitHub 403)",
        "❌ Save fail — Kisi aur ne abhi save kiya — dobara try karo (HTTP 409 · GitHub 409)",
        "❌ Save fail — Account id galat (HTTP 400)",
        "❌ Save fail — Login zaroori — page reload karo (HTTP 401)",
        "❌ Save fail — Server me dikkat — thodi der baad try karo (HTTP 500)",
        "❌ Save fail — x (HTTP 502)",
    ]


def test_the_server_save_sends_the_change(rep):
    f = F(rep, "server_ok")
    assert f["ret"] is True and f["toasts"][-1] == OK
    assert urls(f) == [("GET", "/api/config/status"), ("POST", "/api/config/save")]
    assert saves(f) == [{"file": "selected_apps", "content": CHANGE}]
    for name, toast in (("server_gh401", "❌ Save fail — GitHub token expire/galat (HTTP 502 · GitHub 401)"),
                        ("server_admin403", "❌ Save fail — Sirf admin settings badal sakta hai (HTTP 403)"),
                        ("server_no_token503", "❌ Save fail — GitHub token abhi Cloudflare me nahi daala (HTTP 503)"),
                        ("server_auth401", "❌ Save fail — Login zaroori — page reload karo (HTTP 401)")):
        f = F(rep, name)
        assert f["ret"] is False and f["toasts"][-1] == toast, name


def test_a_network_error_says_try_again_and_never_goes_to_github(rep):
    # an old browser token is still in localStorage in some of these: it is never read
    for name in ("unreach_404", "unreach_net", "unreach_html", "save_net", "save_404"):
        f = F(rep, name)
        assert f["ret"] is False and f["toasts"][-1] == NET, name
        assert all(u.startswith("/api/config/") for _, u in urls(f)), name
        assert f["st"] == {"reach": False}, name
    assert urls(F(rep, "unreach_net")) == [("GET", "/api/config/status")]
    assert urls(F(rep, "save_net")) == [("GET", "/api/config/status"), ("POST", "/api/config/save")]


def test_status_is_asked_once_per_page_and_again_after_unreachable(rep):
    f = F(rep, "status_cached")
    assert urls(f) == [("GET", "/api/config/status"), ("POST", "/api/config/save"), ("POST", "/api/config/save")]
    f = F(rep, "reask_after_unreachable")
    assert f["ret"] == [False, True]
    assert urls(f) == [("GET", "/api/config/status"), ("GET", "/api/config/status"), ("POST", "/api/config/save")]
    assert f["st"] == {"reach": True, "server_save": True, "admin": True}


def test_two_forecast_starts_in_one_tab_both_go(rep):
    f = F(rep, "fc_two")
    assert saves(f) == [{"file": "forecast_starts", "content": {"v": 1, "ops": [{"path": [A1], "value": "2025-10-01"}]}},
                        {"file": "forecast_starts", "content": {"v": 1, "ops": [{"path": [A2], "value": "2025-11-01"}]}},
                        {"file": "forecast_starts", "content": {"v": 1, "ops": [{"path": [A3], "value": None}]}}]
    f = F(rep, "fc_fail")
    assert len(saves(f)) == 1 and f["toasts"][-1].startswith("❌ Save fail")


def test_names_and_selection_send_only_what_changed(rep):
    f = F(rep, "app_name")                                  # the page's copy failed to load / holds another app
    assert [b["content"] for b in saves(f)] == [{"v": 1, "ops": [{"path": [A1], "value": "New Name"}]},
                                                {"v": 1, "ops": [{"path": [A2], "value": None}]}]
    assert f["after"] == {A1: "New Name"}
    f = F(rep, "acc_names")
    assert [b["content"] for b in saves(f)] == [{"v": 1, "ops": [{"path": ["pub-1111111111"], "value": "Main"}]},
                                                {"v": 1, "ops": [{"path": ["pub-2222222222"], "value": None}]}]
    assert "Koi naam nahi badla" in f["toasts"]              # a second Save with nothing typed sends nothing
    f = F(rep, "app_pick")                                  # the picker also names the rows it leaves unticked (off, D17b)
    assert saves(f) == [{"file": "selected_apps", "content": {"v": 1, "ops": [{**CHANGE["ops"][0], "off": [A2]}]}}]
    assert f["toasts"][-1] == "Selection me kuch nahi badla"
    f = F(rep, "app_pick_none")                             # "none" then Save: that account, nothing selected
    assert [b["content"] for b in saves(f)] == [{"v": 1, "ops": [{"path": ["accounts", P1], "value": {"decided": True, "selected": []}, "off": [A1, A2]}]}]


def test_a_failed_save_keeps_the_change_for_the_next_save(rep):
    for name in ("acc_names_retry", "app_pick_retry"):
        f = F(rep, name)
        a, b = saves(f)
        assert a == b and len(a["content"]["ops"]) == 1, name
        assert f["toasts"][-1] != "Koi naam nahi badla" and f["toasts"][-1] != "Selection me kuch nahi badla", name


def test_selection_is_not_changed_or_saved_when_its_load_failed(rep):
    f = F(rep, "app_pick_load_failed")
    assert saves(f) == []
    assert f["toasts"] == [NOLOAD, NOLOAD, NO_CHANGE, NO_CHANGE]             # the tick and Select all on the guess: refused
    g = f["ret"]["guess"]                                                   # nothing built on the guess, nothing kept for a reload
    assert g["sel"] == {} and g["dirty"] == [] and json.loads(g["stored"]) == {"accounts": {}, "dirty": [], "off": {}}
    assert f["ret"]["shown"] == {P1: {"decided": True, "selected": [A2]}}  # after the reload: the saved choice, not the guess


def test_saves_of_one_file_go_in_click_order(rep):
    f = F(rep, "same_file_in_order")
    assert f["ret"] == [2, False, True, True]          # first on the way: the other file's save went, the second waited
    assert [b["content"]["ops"][0]["value"] for b in saves(f)] == ["First", "Other file", "Second"]


def test_the_load_keeps_only_the_still_pending_accounts(rep):
    f = F(rep, "appsel_load_rewrites")
    assert f["ret"]["stored"] == {"accounts": {P1: {"decided": True, "selected": [A1]}}, "dirty": [P1], "off": {}}   # caught-up P2: gone
    assert f["ret"]["shown"] == {P1: {"decided": True, "selected": [A1]}, P2: {"decided": True, "selected": [B1, B2]}}
    assert [paths(b) for b in saves(f)] == [[["accounts", P1]]]           # another device's P2 save is never sent over
    assert f["ret"]["last"] is None                                         # nothing pending after the build caught up


def test_a_reload_never_sends_back_an_account_this_device_did_not_change(rep):
    f = F(rep, "appsel_other_device")
    assert f["ret"] == {P1: {"decided": True, "selected": [A1]},           # this device's save, until the build catches up
                        P2: {"decided": True, "selected": [B1, B2]}}       # another device's save: shown as saved
    a, b = saves(f)
    assert paths(a) == paths(b) == [["accounts", P1]]
    assert "Selection me kuch nahi badla" in f["toasts"]                   # nothing pending after the reload
    f = F(rep, "appsel_unsaved")                                           # a save that failed: sent again after a reload
    a, b = saves(f)
    assert a == b and paths(a) == [["accounts", P1]] and a["content"]["ops"][0]["value"] == {"decided": True, "selected": [A1]}


def test_this_devices_selection_survives_two_reloads(rep):
    f = F(rep, "appsel_unsaved_twice")                                     # failed, reload, failed, reload: still sent
    a, b, c = saves(f)
    assert a == b == c and a["content"]["ops"] == [{"path": ["accounts", P1], "value": {"decided": True, "selected": [A1]}, "off": [A2]}]
    f = F(rep, "appsel_saved_two_reloads")                                 # saved, build not caught up: still shown
    assert f["ret"] == {P1: {"decided": True, "selected": [A1]}}
    f = F(rep, "appsel_old_overlay")                                       # an older page's overlay: dropped
    assert f["ret"] == {P2: {"decided": True, "selected": [B1, B2]}}
    assert saves(f) == [] and f["toasts"][-1] == "Selection me kuch nahi badla"
    assert json.loads(f["after"]) == {"accounts": {}, "dirty": [], "off": {}}   # and not written back


def test_a_change_made_during_its_own_save_is_sent_next(rep):
    f = F(rep, "acc_names_during_save")
    assert [b["content"]["ops"] for b in saves(f)] == [[{"path": [P1], "value": "First"}], [{"path": [P1], "value": "Second"}]]
    assert f["toasts"] == [SAVING, ACC_OK, MORE, SAVING, ACC_OK]            # the first save's toast says one is left
    f = F(rep, "app_pick_during_save")
    assert [b["content"]["ops"][0]["value"] for b in saves(f)] == [{"decided": True, "selected": [A1]},
                                                                   {"decided": True, "selected": []}]
    assert f["toasts"] == [SAVING, SEL_OK, MORE, SAVING, SEL_OK]
    assert f["after"] == {"accounts": {P1: {"decided": True, "selected": []}}, "dirty": [], "off": {P1: [A1, A2]}}
    for name in ("acc_names", "app_pick"):                                  # nothing changed during the save: no such toast
        assert MORE not in F(rep, name)["toasts"], name


def test_approve_sends_that_placement_only_with_its_countries(rep):
    f = F(rep, "appr_metric")
    (b,) = saves(f)
    assert b["file"] == "approved_ranges"
    assert paths(b) == [["placements", U1, "metrics", "ctr"], ["placements", U1, "countries", "US", "metrics", "ctr"],
                        ["placements", U1, "countries", "IN", "metrics", "ctr"]]     # the other placement in the old copy: not sent
    assert b["content"]["ops"][0] == {"path": ["placements", U1, "metrics", "ctr"], "value": {"range": [0.011, 0.021], "approved_at": "2026-09"}}
    assert all(op.get("keep") is True for op in b["content"]["ops"][1:])   # a country snapshot never replaces a saved range
    (b,) = saves(F(rep, "appr_half_geo"))                                  # GB: half-empty suggested CTR range, not snapshotted
    assert ["placements", U1, "countries", "GB", "metrics", "ctr"] not in paths(b) and len(paths(b)) == 3
    (b,) = saves(F(rep, "appr_after_country_edit"))
    assert ["placements", U1] not in paths(b)                              # not flat: never sent whole
    (b,) = saves(F(rep, "appr_mixed"))
    assert paths(b)[0] == ["placements", U1]
    assert b["content"]["ops"][0]["value"]["countries"]["US"]["metrics"]["ecpm"] == {"range": [2, 3], "approved_at": None}
    f = F(rep, "appr_country_edit")
    (b,) = saves(f)
    assert b["content"]["ops"] == [
        {"path": ["placements", U1, "countries", "US", "metrics", "ctr"], "value": {"range": [0.012, 0.018000000000000002], "approved_at": "2026-09"}},
        {"path": ["placements", U1, "metrics", "ctr"], "value": None}]
    (b,) = saves(F(rep, "appr_keep"))
    assert b["content"]["ops"] == [{"path": ["placements", U1, "metrics", "ecpm"],
                                    "value": {"range": [2, 3], "approved_at": "2026-08", "kept_at": "2026-10"}}]
    # an old flat entry is sent whole first (in the new shape), so its other ranges are not hidden
    (b,) = saves(F(rep, "appr_old_flat"))
    first = b["content"]["ops"][0]
    assert first["path"] == ["placements", U1]
    assert first["value"]["metrics"]["show"] == {"range": [0.8, 0.9], "approved_at": "2026-05"}
    assert first["value"]["countries"]["US"]["metrics"]["ecpm"] == {"range": [2, 3], "approved_at": "2026-05"}


def test_approve_while_the_countries_load_is_saved_once(rep):
    f = F(rep, "appr_geo_loading")
    assert f["ret"] == 1, "one load for both callers"
    (b,) = saves(f)
    assert paths(b) == [["placements", U1, "metrics", "show"], ["placements", U1, "countries", "US", "metrics", "show"],
                        ["placements", U1, "countries", "IN", "metrics", "show"]]
    assert f["after"] == {"pageCb": 1, "wait": 0, "geo": [U1]}
    (b,) = saves(F(rep, "appr_geo_throwing_cb"))                           # a callback before it threw: still saved
    assert paths(b)[0] == ["placements", U1, "metrics", "show"]
    f = F(rep, "appr_geo_fail")
    assert saves(f) == [] and f["toasts"] == ["❌ Countries load nahi hue — kuch save nahi hua, dobara try karo"]
    assert f["after"] == {"wait": 0, "loading": False}


def test_an_empty_or_reversed_range_is_refused_with_a_toast(rep):
    f = F(rep, "appr_bad_boxes")
    assert f["ret"] == [False, False, False, False, [0.015, 0.025], None]   # '' / reversed / text / both empty; a good pair; no boxes
    assert saves(f) == [] and f["after"] == {"placements": {}}
    assert f["toasts"] and set(f["toasts"]) == {BAD_RANGE}
    assert len(f["toasts"]) == 4 * 3 + 2                    # each box read, Approve and the country Save; then the two direct calls


def test_approve_all_skips_a_metric_with_no_range(rep):
    f = F(rep, "appr_all")
    (b,) = saves(f)
    mets = [p[3] for p in paths(b) if len(p) == 4]
    assert mets == ["ctr", "match", "show"]                 # eCPM has no suggested range and empty boxes: skipped
    assert not any(p[-1] == "ecpm" for p in paths(b))
    assert f["toasts"][-1] == "✅ Saved to GitHub (robot agle run me apply karega) · skip: eCPM (range nahi / galat)"
    f = F(rep, "appr_all_none")
    assert saves(f) == [] and f["toasts"][-1] == "❌ Kuch approve nahi hua · skip: eCPM (range nahi / galat)"


def test_a_failed_approval_save_puts_the_copy_back_and_a_retry_sends_the_same(rep):
    f = F(rep, "appr_retry")
    assert f["ret"] == '{"placements":{}}'                                 # after the failure: as before the click
    a, b = saves(f)
    assert a == b and len(paths(a)) == 3                                   # the retry carries the country snapshots too
    assert f["after"]["placements"][U1]["metrics"]["ctr"]["range"] == [0.011, 0.021]
    f = F(rep, "appr_all_retry")
    assert f["ret"] == '{"placements":{}}'
    a, b = saves(f)
    assert a == b and [p[3] for p in paths(a) if len(p) == 4] == ["ctr", "match", "show"]


def test_approvals_are_not_saved_when_their_load_failed(rep):
    f = F(rep, "appr_load_failed")
    assert f["ret"] is False and saves(f) == [] and f["after"] == {"placements": {}}
    assert f["toasts"] == ["❌ Approvals load nahi hue — page reload karo, phir save karo"] * 3
    f = F(rep, "appr_load_ok")
    assert f["ret"] is True and len(saves(f)) == 1


def test_settings_screen_server_note_and_admin_lock(rep):
    r = rep["render"]
    for k, v in r.items():
        assert (NO_SERVER if k.startswith("noserver") else SERVER_NOTE) in v, k
        assert (SERVER_NOTE if k.startswith("noserver") else NO_SERVER) not in v, k
        for s in ("Selection save karne ke liye GitHub token", 'id="astok"', "token set ✓", 'type="password"'):
            assert s not in v, (k, s)
    for k in ("server_team", "server_team_tok", "noserver_team", "noserver_team_tok"):
        assert ADMIN_ONLY in r[k], k
        assert 'onclick="appPickSave()"' not in r[k] and 'onclick="accNameSave()"' not in r[k], k
        assert "<button disabled" in r[k] and r[k].count('aria-disabled="true"') == 2, k
    for k in ("none", "unreachable", "server_admin", "noserver_admin", "auth_unknown"):
        assert ADMIN_ONLY not in r[k], k
        assert 'onclick="appPickSave()"' in r[k] and 'onclick="accNameSave()"' in r[k], k
        assert "aria-disabled" not in r[k], k


def test_roman_script_only(rep):
    blob = json.dumps(rep, ensure_ascii=False)
    assert re.search(r"[ऀ-ॿ]", blob) is None
