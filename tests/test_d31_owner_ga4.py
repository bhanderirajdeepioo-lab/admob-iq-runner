"""D31 (plan §3, 8 Dec): a partner build whose GA4 comes only from the owner's Connect on its line (C-U19). The manifest's
ga4 map + ga4_props go through the real partner.yml exports; the owner's Gmail also sees the root's properties (one with a
root app alone, one with a partner app + a root app): only the partner's property is read, its app gets the GA4 tab, no
red line, and no file holds a root package, property or stream. The Worker's "not known" flag (ga4_unread) is the build's
line — in a partner build only. Synthetic values only."""
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq import build_static, health, roi_build  # noqa: F401  (roi_build before Ga4App is stubbed: a GA4 module subclasses it at import)
from admob_iq.config import settings
from admob_iq.fetch import ga4
from tests.test_partner_workflow import Sh, apply_env, partner_build_env, partner_exports, pub
from tests.uninstall_synth import AdminFake, Truth, UniStub

NOW = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)
END = date(2026, 9, 23)
OM = "cn_MKOWNERLINEAAAAAA"                     # the owner's line on the partner's line (its row id = its token's name)
TOK = "tok-MKOWNER"
OURS, MIXED, ROOT = "7101", "7104", "7103"      # the partner's property; a partner app + a root app; a root app alone
S_OURS, S_B2, S_ROOT, S_ROOT2 = "5550001111", "5550002222", "5550009999", "5550008888"
A1, A2 = "ca-app-pub-5555555555555555~1", "ca-app-pub-5555555555555555~2"
PKG1, PKG2 = "com.synth.beta", "com.synth.beta2"
ROOT_MARKS = ["com.synth.root", ROOT, MIXED, "Prop " + ROOT, "Prop " + MIXED, S_ROOT, S_ROOT2, S_B2]


def _exports(tmp_path, man):
    sh = Sh(tmp_path)
    (sh.rt / "m.json").write_text(json.dumps(man))
    return partner_exports(sh)


def _manifest(**kw):
    return dict({"ok": True, "tenant": "beta", "ticket": "MK_TICKET_q.sig", "admob": [{"account_id": pub(5), "refresh_token": OM}],
                 "ga4": {OM: OM}, "ga4_props": [OURS], "ads": None, "ads_logins": [], "new_apps": []}, **kw)


def _bytes(p):
    b = p.read_bytes()
    return gzip.decompress(b) if p.name.endswith(".gz") else b


@pytest.mark.check("C-U19")
def test_partner_build_with_only_the_owners_line_reads_its_own_property_and_no_root_one(tmp_path, monkeypatch, capsys):
    env = _exports(tmp_path, _manifest())
    assert (json.loads(env["GA4_REFRESH_TOKENS"]), env["GA4_PROPERTY_ALLOW"], env["GA4_OWNER_UNREAD"]) == ({OM: OM}, OURS, "0")
    apply_env(monkeypatch, dict(partner_build_env(), **env))
    admin = AdminFake({TOK: [OURS, MIXED, ROOT]},
                      {OURS: [(S_OURS, PKG1)], MIXED: [(S_B2, PKG2), (S_ROOT2, "com.synth.root2")], ROOT: [(S_ROOT, "com.synth.root")]})
    truth = Truth(END - timedelta(days=99), END, 500)
    monkeypatch.setattr(ga4.requests, "get", admin.get)
    monkeypatch.setattr(ga4.requests, "post", admin.post)
    monkeypatch.setattr(ga4, "_sleep", lambda s: None)
    monkeypatch.setattr(ga4, "access_token", lambda cid, sec, rt: {OM: TOK}[rt])

    def app(tok, pid, sid):
        assert (tok, pid, sid) == (TOK, OURS, S_OURS), (pid, sid)      # only the partner's app's stream is ever asked
        return UniStub(truth, tok, pid, sid)
    monkeypatch.setattr(ga4, "Ga4App", app)
    s = settings()
    assert s["partner_build"]
    s = dict(s, **{k: False for k, v in s.items() if k.startswith("ga4_") and v is True and k != "ga4_enabled"})   # the tab alone
    data, site = tmp_path / "data", tmp_path / "site"
    data.mkdir()
    site.mkdir()
    (data / "app_store_ids.json").write_text(json.dumps({"by_id": {A1: PKG1, A2: PKG2}}))
    dash = {"apps_catalog": [{"app_id": a, "app_name": n, "account_id": pub(5), "selected": True} for a, n in ((A1, "Beta One"), (A2, "Beta Two"))],
            "kpis": {"revenue": 1.0}}
    capsys.readouterr()
    files = build_static._uninstall_step(dash, str(data), str(site), s, now=NOW)
    err = capsys.readouterr().err
    assert files and "uninstall" in dash, err
    u = dash["uninstall"]
    assert [a["app_id"] for a in u["apps"]] == [A1], "the partner's app has its GA4 tab"
    asset = json.loads(_bytes(site / "uninstall.json.gz"))
    assert [(n["app_id"], n["reason"]) for n in asset["no_ga4"]] == [(A2, "no_stream")], "its stream sits in a root property"
    assert [ln for ln in err.splitlines() if " skipped: " in ln] == [], err       # no red line
    # the root's properties were seen by the owner's token, never opened; no file holds any of them
    assert not [c for c in admin.calls if "/properties/%s" % ROOT in c or "/properties/%s" % MIXED in c]
    hits = sorted({(str(p.relative_to(tmp_path)), m) for d in (data, site) for p in d.rglob("*") if p.is_file()
                   for m in ROOT_MARKS if m.encode() in _bytes(p)})
    assert hits == []
    assert any(PKG1.encode() in _bytes(p) for p in data.rglob("*") if p.is_file())   # scanner self-check: the partner's own


@pytest.mark.check("C-U18")
def test_the_workers_not_known_flag_is_a_partner_builds_red_line_only(tmp_path, monkeypatch, capsys):
    env = _exports(tmp_path, _manifest(ga4={}, ga4_props=[], ga4_unread=1))
    assert (env["GA4_REFRESH_TOKENS"], env["GA4_PROPERTY_ALLOW"], env["GA4_OWNER_UNREAD"]) == ("", "", "1")
    apply_env(monkeypatch, dict(partner_build_env(), **env))
    capsys.readouterr()
    assert build_static._uninstall_step({"apps_catalog": []}, str(tmp_path), str(tmp_path), settings()) == []
    err = capsys.readouterr().err.splitlines()
    assert err == ["ga4 owner apps skipped: OtherAppsUnread"]
    health.FAULTS.clear()
    for ln in err:
        health.scan(ln)
    assert health.FAULTS == {"ga4 owner apps": "error"}, "a failed step: the red line (as D26's OtherAppsUnread)"
    health.FAULTS.clear()
    # the root build (no PARTNER_BUILD) never says it, nor a partner build without the flag
    for e in ({"PARTNER_BUILD": "", "GA4_OWNER_UNREAD": "1"}, {"GA4_OWNER_UNREAD": "0"}):
        for k, v in e.items():
            monkeypatch.setenv(k, v)
        build_static._uninstall_step({"apps_catalog": []}, str(tmp_path), str(tmp_path), settings())
        assert "ga4 owner" not in capsys.readouterr().err, e
    # an older manifest (no ga4_unread): "0"
    (tmp_path / "old").mkdir()
    assert _exports(tmp_path / "old", _manifest())["GA4_OWNER_UNREAD"] == "0"
