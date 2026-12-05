"""Multi-publisher Phase 3: the Python side of a partner build (PARTNER_BUILD, GOOGLE_TOKEN_URI, GA4_PROPERTY_ALLOW, the
[ADS] gates, partner_clean) and the root tenant's build unchanged without them. Synthetic values only."""
import gzip
import json
import os
import shutil
import time
from datetime import date
from pathlib import Path

import pytest

from admob_iq import build_static, partner_clean, sections
from admob_iq.config import settings
from admob_iq.db import write_gz_stable
from admob_iq.fetch import admob_client, ga4, ga4_uninstall, gads_geo, gads_store, google_ads
from tests.test_partner_workflow import (BETA_MAN, KEY43, WRANGLER, Sh, apply_env, partner_build_env,
                                         partner_exports, pub, pull_partner)

TODAY = date(2026, 11, 20)
MARK = set('<>"\'&`\\')


# ── C-L3: one build = one partner ───────────────────────────────────────────────────────────────────────────────────

GAMMA = ["MK_GAMMA_APP", pub(7), "com.example.gamma", "987654.32", "MK_GAMMA_ALERT"]
ROOTM = ["MK_ROOT_", pub(9)]


def _gamma_file():
    return json.dumps({"apps": [{"name": "MK_GAMMA_APP", "account": pub(7), "store_id": "com.example.gamma",
                                 "revenue": "987654.32"}], "alerts": [{"message": "MK_GAMMA_ALERT"}]})


def _bytes(p):
    b = Path(p).read_bytes()
    return gzip.decompress(b) if str(p).endswith(".gz") else b


def _hits(paths_and_texts, markers):
    return sorted({(where, m) for where, b in paths_and_texts for m in markers if m.encode() in b})


def _scan(sh, recorded):
    items = [(str(p), _bytes(p)) for d in ("site", "data", "config") for p in sorted((sh.cwd / d).rglob("*")) if p.is_file()]
    items += [("send", t.encode()) for t, _ in recorded]
    return _hits(items, GAMMA + ROOTM + ["MK_TICKET_"])


def _record(monkeypatch):
    rec = []
    from admob_iq.alerting import notify

    def tg(text, token, chat_id, dry_run=True):
        rec.append((text, dry_run))
        return {"channel": "telegram", "dry_run": dry_run}

    def em(subject, body, cfg, dry_run=True):
        rec.append((subject + "\n" + body, dry_run))
        return {"channel": "email", "dry_run": dry_run}
    monkeypatch.setattr(notify, "send_telegram", tg)
    monkeypatch.setattr(notify, "send_email", em)
    return rec


@pytest.mark.check("C-L3")
def test_partner_build_outputs_hold_no_other_tenant_bytes(tmp_path, monkeypatch):
    sh = Sh(tmp_path)
    sh.commit({"wrangler.toml": WRANGLER,
               "data/root.json": json.dumps({"MK_ROOT_DATA": pub(9)}), "config/account_names.json":
               json.dumps({pub(9): "MK_ROOT_NAME"}), "site/dashboard.json.gz": gzip.compress(b'{"MK_ROOT_SITE":1}'),
               "t/beta/data/beta.json": "{}", "t/beta/config/account_names.json": json.dumps({pub(5): "MK_BETA_NAME"}),
               "site/t/beta/old.json": "{}",
               "t/gamma/data/g.json": _gamma_file(), "t/gamma/config/account_names.json": json.dumps({pub(7): "MK_GAMMA_APP"}),
               "site/t/gamma/g.json": _gamma_file(), "site/t/gamma/sec/g.json.gz": gzip.compress(_gamma_file().encode())})
    man = {"ok": True, "tenant": "beta", "ticket": "MK_TICKET_q.sig", "admob": [{"account_id": pub(5),
           "refresh_token": None}], "ga4": {}, "ga4_props": [], "ads": None}
    r = pull_partner(sh, man)
    assert r.returncode == 0, r.stdout + r.stderr
    env = dict(partner_build_env(), **partner_exports(sh))
    assert env["GOOGLE_CLIENT_SECRET"] == "MK_TICKET_q.sig" and env["PARTNER_BUILD"] == "1"
    apply_env(monkeypatch, env)
    monkeypatch.chdir(sh.cwd)
    rec = _record(monkeypatch)
    build_static.build(out_dir="site", data_dir="data", today=TODAY, mode="mock")
    s = settings()
    dash = json.loads(_bytes(sh.cwd / "site" / "dashboard.json.gz"))
    dash.setdefault("alerts", {}).setdefault("items", []).append(
        {"severity": "critical", "place": "MK_BETA_ALERT", "message": "revenue drop"})
    build_static.send_alerts(dash, s)
    partner_clean.clean_site("site")
    assert "MK_BETA_NAME" in (sh.cwd / "site" / "account_names.json").read_text(encoding="utf-8")   # positive control
    assert not (sh.cwd / "site" / "_apps.json").exists(), "D26: the root build's apps list only"
    assert rec and any("MK_BETA_ALERT" in t for t, _ in rec)
    assert _scan(sh, rec) == []
    assert all(d is True for _, d in rec)
    assert dash["notify"] == {"dry_run": True, "telegram": False, "email": False}
    for p in (sh.cwd / "site").rglob("*.json*"):
        json.loads(_bytes(p))
    # scanner self-check: one gamma file in the site is a hit
    shutil.copy(str(sh.tmp / "seed" / "site" / "t" / "gamma" / "g.json"), str(sh.cwd / "site" / "stray.json"))
    assert _scan(sh, rec) != []


@pytest.mark.check("C-L3")
def test_partner_notify_is_dry(monkeypatch):
    apply_env(monkeypatch, partner_build_env())
    s = settings()
    assert s["notify_dry_run"] is True and s["partner_build"] is True
    rec = _record(monkeypatch)
    dash = {"alerts": {"items": [{"severity": "critical", "place": "app a", "message": "drop"},
                                 {"severity": "warning", "place": "app b", "message": "dip"}]}}
    build_static.send_alerts(dash, s)
    assert len(rec) >= 2 and all(d is True for _, d in rec)
    assert build_static.notify_status(s) == {"dry_run": True, "telegram": False, "email": False}


# ── C-L2: month rates and CPI levels of a partner build (plan §8, 30 Nov) ─────────────────────────────────────────────

def _rates_levels_pull(tmp_path, root_fin=True):
    """The real Pull for beta: the root's finance rates, sheet/manual map and CPI levels, beta's and gamma's own config."""
    tmp_path.mkdir(exist_ok=True)
    sh = Sh(tmp_path)
    files = {"wrangler.toml": WRANGLER,
             "config/fx_month.json": json.dumps({"v": 1, "sheet": {"2026-08": 83.0}, "manual": {"2026-07": 82.0}}),
             "config/cpi_levels.json": json.dumps({"v": 1, "actions": [{"id": "a-000000000001", "act": "auto",
                                                                         "note": "MK_ROOT_LEVEL"}]}),
             "t/beta/data/b.json": "{}", "t/beta/config/fx_month.json": json.dumps({"v": 1, "manual": {"2026-10": 90.0}}),
             "t/beta/config/cpi_levels.json": json.dumps({"v": 1, "actions": [{"id": "a-0000000000b1", "act": "auto"}]}),
             "t/gamma/config/fx_month.json": json.dumps({"v": 1, "manual": {"2026-09": 70.0}})}
    if root_fin:
        files["data/fx_finance.json"] = json.dumps({"v": 1, "at": "2026-11-20T00:00:00Z",
                                                    "r": {"2026-09": 84.1, "2026-10": 84.5}})
    sh.commit(files)
    r = pull_partner(sh, BETA_MAN)
    assert r.returncode == 0, r.stdout + r.stderr
    return sh


def _mock_build(sh, monkeypatch):
    apply_env(monkeypatch, dict(partner_build_env(), **partner_exports(sh)))
    monkeypatch.chdir(sh.cwd)
    # the mock history is ~35 days: this "today" puts both 2026-09 and 2026-10 in the table
    build_static.build(out_dir="site", data_dir="data", today=date(2026, 10, 20), mode="mock")
    return json.loads(_bytes(sh.cwd / "site" / "dashboard.json.gz"))


@pytest.mark.check("C-L2")
def test_partner_month_rates_are_finance_plus_its_own_manual(tmp_path, monkeypatch):
    fx = _mock_build(_rates_levels_pull(tmp_path / "a"), monkeypatch)["fx_month"]
    assert (fx["src"]["2026-09"], fx["r"]["2026-09"]) == ("finance", 84.1)          # gamma's 70.0 never applies
    assert (fx["src"]["2026-10"], fx["r"]["2026-10"]) == ("manual", 90.0)
    assert "sheet" not in fx["src"].values()
    assert fx["cfg"] == {"sheet": {}, "manual": {"2026-10": 90.0}}                 # the root's maps never reach a partner
    assert fx["fin_at"] is None                                                    # the root's read time is not copied
    # control: no root file and no copy of beta's own → no finance month at all
    fx = _mock_build(_rates_levels_pull(tmp_path / "b", root_fin=False), monkeypatch)["fx_month"]
    assert "finance" not in fx["src"].values()


@pytest.mark.check("C-L2")
def test_partner_build_reads_only_its_own_levels(tmp_path, monkeypatch):
    from admob_iq import cpi_build
    sh = _rates_levels_pull(tmp_path)
    monkeypatch.chdir(sh.cwd)
    assert [a["id"] for a in cpi_build.load_actions("data")] == ["a-0000000000b1"]
    assert [str(p) for p in (sh.cwd / "config").rglob("*") if p.is_file() and b"MK_ROOT_LEVEL" in p.read_bytes()] == []


# ── C-G1: the root tenant's build without the partner switches ──────────────────────────────────────────────────────

class _Creds:
    seen = []

    def __init__(self, **kw):
        _Creds.seen.append(kw["token_uri"])
        self.token = None

    def refresh(self, req):
        self.token = "at-fake"


@pytest.mark.check("C-G1")
def test_root_token_uri_unchanged_without_override(monkeypatch):
    import google.oauth2.credentials
    import googleapiclient.discovery
    monkeypatch.setattr(google.oauth2.credentials, "Credentials", _Creds)
    monkeypatch.setattr(googleapiclient.discovery, "build", lambda *a, **k: object())

    def both():
        _Creds.seen = []
        admob_client.AdMobClient(pub(5), "cid", "csec", "rt")._service()
        assert google_ads._access_token("cid", "csec", "rt") == "at-fake"
        return _Creds.seen
    monkeypatch.delenv("GOOGLE_TOKEN_URI", raising=False)
    assert both() == ["https://oauth2.googleapis.com/token"] * 2
    monkeypatch.setenv("GOOGLE_TOKEN_URI", "")
    assert both() == ["https://oauth2.googleapis.com/token"] * 2
    monkeypatch.setenv("GOOGLE_TOKEN_URI", "https://owner.example.test/api/runner/token")
    assert both() == ["https://owner.example.test/api/runner/token"] * 2
    # GA4 refreshes through the same helper
    assert ga4.access_token("cid", "csec", "rt") == "at-fake" and _Creds.seen[-1].startswith("https://owner.example.test/")


def _no_creds_env(monkeypatch, tmp_path, **kw):
    apply_env(monkeypatch, dict({"FETCH_MODE": "live", "ADMOB_ACCOUNTS_JSON": json.dumps([{"account_id": pub(5)}])}, **kw))
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.mark.check("C-G1")
def test_root_mock_fallback_unchanged_without_partner_build(tmp_path, monkeypatch):
    _no_creds_env(monkeypatch, tmp_path)
    assert build_static.build(out_dir="site", data_dir="data", today=TODAY)["mode"] == "mock"
    assert (tmp_path / "site" / "dashboard.json.gz").exists()
    p = tmp_path / "p"
    p.mkdir()
    _no_creds_env(monkeypatch, p, PARTNER_BUILD="1")
    with pytest.raises(SystemExit) as e:
        build_static.build(out_dir="site", data_dir="data", today=TODAY)
    assert str(e.value) == "partner build: no accounts"
    assert not (p / "site").exists() and not (p / "data").exists()


def _live_offline(monkeypatch):
    """A live-mode build with every Google / network call faked (the AdMob mock client, mock spend, a fixed FX rate)."""
    import socket
    from admob_iq.fetch import fetcher

    def no_net(*a, **k):
        raise OSError("network is off in this test")
    monkeypatch.setattr(socket.socket, "connect", no_net)
    monkeypatch.setattr(fetcher, "make_client", lambda a, mode="mock", *x, **k: admob_client.MockAdMobClient(a["account_id"]))
    monkeypatch.setattr(google_ads, "fetch_app_spend", lambda s, a, b, **k: google_ads._mock_spend(a, b))   # any keyword (D26: base)
    monkeypatch.setattr(google_ads, "fetch_campaign_accounts", lambda s, mode="live": {})
    monkeypatch.setattr(google_ads, "resolve_store_ids", lambda *a, **k: {})
    monkeypatch.setattr(google_ads, "_fx_to_usd", lambda c: 1.0 if c == "USD" else 0.012)


@pytest.mark.check("C-G1")
def test_fx_finance_fetch_only_without_partner_build(tmp_path, monkeypatch, capfd):
    from admob_iq import value_build
    calls = []

    def fin(data_dir):
        calls.append(data_dir)
        raise RuntimeError("no finance env")              # what a read without the FIN env does (FinanceEnvError)
    monkeypatch.setattr(value_build, "fetch_fx_finance", fin)
    _live_offline(monkeypatch)
    live = {"FETCH_MODE": "live", "ADMOB_ACCOUNTS_JSON": json.dumps([{"account_id": pub(5), "refresh_token": "rt-fake"}]),
            "GOOGLE_CLIENT_ID": "cid", "GOOGLE_CLIENT_SECRET": "csec", "REPORT_TIMEZONE": "America/Los_Angeles",
            "GA4_ENABLED": "false", "GADS_ARCHIVE": "false", "GADS_INST": "false", "GADS_GEO": "false"}
    for flag, want in (("", 1), ("1", 0)):
        d = tmp_path / ("p" + flag)
        d.mkdir()
        apply_env(monkeypatch, dict(live, PARTNER_BUILD=flag) if flag else live)
        monkeypatch.chdir(d)
        calls.clear()
        capfd.readouterr()
        assert build_static.build(out_dir="site", data_dir="data", today=TODAY)["mode"] == "live"
        err = capfd.readouterr().err
        assert "roas build skipped" not in err, (flag, err[-2000:])     # the stubs above still fit the build's calls
        assert len(calls) == want, (flag, err[-2000:])
        assert ("fx finance skipped" in err) == bool(want), flag


@pytest.mark.check("C-G1")
def test_partner_build_reads_its_own_time_zone_and_a_failed_read_is_its_health_line(tmp_path, monkeypatch, capfd):
    # LP31: partner.yml never mirrors the root's REPORT_TIMEZONE, so a partner build asks its own AdMob account; a failed
    # read prints audit fix 4's house-form line, which health.py puts on that partner's own banner (its own build)
    from admob_iq import health
    _live_offline(monkeypatch)
    asked = []

    def meta(self):
        asked.append(self.account_id)
        raise RuntimeError("zone read failed")
    monkeypatch.setattr(admob_client.AdMobClient, "account_meta", meta)
    apply_env(monkeypatch, {"FETCH_MODE": "live", "PARTNER_BUILD": "1", "GOOGLE_CLIENT_ID": "cid", "GOOGLE_CLIENT_SECRET": "csec",
                            "ADMOB_ACCOUNTS_JSON": json.dumps([{"account_id": pub(5), "refresh_token": "rt-fake"}]),
                            "GA4_ENABLED": "false", "GADS_ARCHIVE": "false", "GADS_INST": "false", "GADS_GEO": "false"})
    monkeypatch.chdir(tmp_path)
    capfd.readouterr()
    assert build_static.build(out_dir="site", data_dir="data", today=TODAY)["mode"] == "live"
    err = capfd.readouterr().err
    assert "roas build skipped" not in err, err[-2000:]
    line = next(ln for ln in err.splitlines() if "account timezone skipped" in ln)
    assert set(asked) == {pub(5)} and line == "account timezone skipped: RuntimeError" and pub(5) not in line   # its own account only
    assert health.SKIP.search(line).groups() == ("account timezone", "RuntimeError")


# ── [ADS] ────────────────────────────────────────────────────────────────────────────────────────────────────────────

class _Resp:
    ok, status_code, text = True, 200, "[]"

    def json(self):
        return []


def _capture_posts(monkeypatch):
    import requests
    seen = []
    monkeypatch.setattr(requests, "post", lambda url, headers=None, json=None, timeout=None:
                        seen.append((url, dict(headers))) or _Resp())
    return seen


@pytest.mark.check("C-D7")
def test_partner_ads_calls_send_no_developer_token_and_the_manifest_login(monkeypatch):
    seen = _capture_posts(monkeypatch)
    google_ads._search("111", "9876500001", None, "at-fake", "SELECT 1")
    assert seen[-1][1] == {"Authorization": "Bearer at-fake", "login-customer-id": "9876500001",
                           "Content-Type": "application/json"}
    # the gates: a partner build passes without a developer token, the root tenant's settings still need one
    s = {"partner_build": True, "google_ads_dev_token": None, "google_ads_login_customer_id": "9876500001",
         "google_ads_refresh_token": "cn_BBBBBBBBBBBBBBBB", "google_client_id": "helsy-runner",
         "google_client_secret": "MK_TICKET_q.sig"}
    spend = {"daily": {}}
    assert gads_store.usable(s) and gads_geo._usable(s, spend)
    assert not gads_store.usable(dict(s, partner_build=False)) and not gads_geo._usable(dict(s, partner_build=False), spend)
    assert google_ads.fetch_app_spend(dict(s, partner_build=False), TODAY, TODAY) is None
    assert google_ads.fetch_campaign_accounts(dict(s, partner_build=False)) == {}
    monkeypatch.setattr(google_ads, "_access_token", lambda cid, csec, rt: "at-fake")
    seen.clear()
    google_ads.fetch_app_spend(s, TODAY, TODAY)
    google_ads.fetch_campaign_accounts(s)
    assert seen and all("developer-token" not in h and h["login-customer-id"] == "9876500001" for _, h in seen)
    assert all(u.startswith("https://googleads.googleapis.com/") for u, _ in seen)


@pytest.mark.check("C-G1")
def test_root_ads_headers_unchanged_with_dev_token(monkeypatch):
    seen = _capture_posts(monkeypatch)
    google_ads._search("111", "222", "devtok-FAKE", "at-fake", "SELECT 1")
    assert list(seen[-1][1].items()) == [("Authorization", "Bearer at-fake"), ("developer-token", "devtok-FAKE"),
                                         ("login-customer-id", "222"), ("Content-Type", "application/json")]
    s = {"google_ads_dev_token": "devtok-FAKE", "google_ads_login_customer_id": "222",
         "google_ads_refresh_token": "rt", "google_client_id": "cid", "google_client_secret": "csec"}
    assert gads_store.usable(s) and gads_geo._usable(s, {"daily": {}})
    assert not gads_store.usable(dict(s, google_ads_dev_token=None))


# ── C-L2: the GA4 allow list ────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-L2")
def test_ga4_allow_list_keeps_a_foreign_property_out(tmp_path, monkeypatch):
    summ = [{"account": "accounts/1", "propertySummaries": [{"property": "properties/123", "displayName": "a"},
                                                            {"property": "properties/999", "displayName": "b"}]}]
    monkeypatch.setattr(ga4, "_paged", lambda url, token, key, info=None: summ)
    ids = lambda: [p["property_id"] for p in ga4.list_properties("at-fake")]
    monkeypatch.setenv("GA4_PROPERTY_ALLOW", "123")
    assert ids() == ["123"]
    monkeypatch.setenv("GA4_PROPERTY_ALLOW", "")
    assert ids() == []
    monkeypatch.delenv("GA4_PROPERTY_ALLOW")
    assert ids() == ["123", "999"]
    routes = {"com.example.a": {"property_id": "123", "stream_id": "1"},
              "com.example.b": {"property_id": "999", "stream_id": "2"}}
    d = tmp_path / ga4_uninstall.DIR
    d.mkdir()
    (d / "state.json").write_text(json.dumps({"v": 1, "routes": {"by_package": routes}}))
    assert json.dumps(ga4_uninstall.load_state(str(tmp_path))["routes"]["by_package"]) == json.dumps(routes)
    monkeypatch.setenv("GA4_PROPERTY_ALLOW", "123")
    assert ga4_uninstall.load_state(str(tmp_path))["routes"]["by_package"] == {"com.example.a": routes["com.example.a"]}


# ── C-L1: partner_clean ─────────────────────────────────────────────────────────────────────────────────────────────

PAYLOADS = ["x\"'><img src=x onerror=alert(1)>&#39;`", "\\x3cimg src=x onerror=alert(1)\\x3e", "<", "ends\\"]


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)
    elif isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _strings(v)


def _others(o):
    if isinstance(o, list):
        return [_others(v) for v in o]
    if isinstance(o, dict):
        return [_others(v) for v in o.values()]
    return None if isinstance(o, str) else o


def _raw_site(site):
    os.makedirs(os.path.join(site, "sec"), exist_ok=True)
    doc = {"n": 1.5, "b": True, "z": None, "v": "0f3a9c", "apps": [{p: p for p in PAYLOADS}, [list(PAYLOADS)]],
           **{p: [p, {"k": p}] for p in PAYLOADS}}
    raw = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
    with open(os.path.join(site, "a.json"), "wb") as f:
        f.write(raw)
    write_gz_stable(os.path.join(site, "sec", "b.json.gz"), raw)
    with open(os.path.join(site, "index.html"), "wb") as f:
        f.write(b"<html>page code</html>")
    return doc, raw


@pytest.mark.check("C-L1")
def test_partner_clean_leaves_no_markup_chars(tmp_path, monkeypatch):
    site = str(tmp_path / "s1")
    doc, raw = _raw_site(site)
    before = sorted(os.listdir(site)), sorted(os.listdir(os.path.join(site, "sec")))
    partner_clean.clean_site(site)
    assert (sorted(os.listdir(site)), sorted(os.listdir(os.path.join(site, "sec")))) == before
    first = {}
    for rel in ("a.json", "sec/b.json.gz"):
        p = os.path.join(site, rel)
        o = json.loads(_bytes(p))
        assert [s for s in _strings(o) if MARK & set(s)] == []
        assert _others(o) == _others(doc) and o["n"] == 1.5 and o["b"] is True and o["z"] is None and o["v"] == "0f3a9c"
        first[rel] = Path(p).read_bytes()
    assert Path(site, "index.html").read_bytes() == b"<html>page code</html>"     # page code is not cleaned
    partner_clean.clean_site(site)                                                 # idempotent
    assert {r: Path(site, r).read_bytes() for r in first} == first
    # two fresh copies cleaned at different times give the same bytes
    site2 = str(tmp_path / "s2")
    _raw_site(site2)
    t0 = time.time()
    monkeypatch.setattr(time, "time", lambda: t0 + 86400 * 3)
    partner_clean.clean_site(site2)
    assert {r: Path(site2, r).read_bytes() for r in first} == first
    # the builder writes the raw file again, the clean runs again: the same cleaned bytes
    write_gz_stable(os.path.join(site, "sec", "b.json.gz"), raw)
    partner_clean.clean_site(site)
    assert Path(site, "sec", "b.json.gz").read_bytes() == first["sec/b.json.gz"]
    # a file that does not parse fails the build step
    Path(site, "bad.json").write_text("{not json")
    with pytest.raises(ValueError):
        partner_clean.clean_site(site)
    # the accepted collision (§14.14): two keys differing only by a mapped character become one, the later wins
    assert partner_clean.clean({"a'b": 1, "a’b": 2}) == {"a’b": 2}


# ── C-P7 (D17b): a 🆕 app — off every view until ticked, listed unticked ────────────────────────────────────────────

def _site_hits(sh, needle, but=None):
    """The site files holding `needle`; `but`: a top-level key of a JSON file not looked in."""
    site, out = sh.cwd / "site", []
    for p in sorted(site.rglob("*")):
        b = _bytes(p) if p.is_file() else b""
        if but and p.name.endswith((".json", ".json.gz")):
            o = json.loads(b)
            b = json.dumps({k: v for k, v in o.items() if k != but} if isinstance(o, dict) else o, ensure_ascii=False).encode()
        if needle.encode() in b:
            out.append(str(p.relative_to(site)))
    return out


def _new_apps_build(tmp_path, monkeypatch, new_apps):
    tmp_path.mkdir(exist_ok=True)
    sh = Sh(tmp_path)
    sh.commit({"wrangler.toml": WRANGLER, "t/beta/data/b.json": "{}"})
    r = pull_partner(sh, dict(BETA_MAN, **({} if new_apps is None else {"new_apps": new_apps})))
    assert r.returncode == 0, r.stdout + r.stderr
    return sh, _mock_build(sh, monkeypatch)


@pytest.mark.check("C-P7")
def test_partner_build_keeps_a_new_app_off_every_view_and_lists_it_unticked(tmp_path, monkeypatch):
    # control: the mock's two apps, both in their views (the manifest of an older Worker: no new_apps)
    sh0, d0 = _new_apps_build(tmp_path / "a", monkeypatch, None)
    assert {c["app_id"] for c in d0["apps_catalog"]} == {"app~puzzle", "app~photo"}
    assert all("new" not in c and c["selected"] for c in d0["apps_catalog"])
    assert len(_site_hits(sh0, "Photo Editor Pro")) > 1
    quiet = "ca-app-%s~9" % pub(5)
    sh, d = _new_apps_build(tmp_path / "b", monkeypatch, [{"app_id": "app~photo", "account_id": pub(5), "name": "Photo Editor Pro"},
                                                           {"app_id": quiet, "account_id": pub(5), "name": "MK_QUIET_APP"}])
    cat = {c["app_id"]: c for c in d["apps_catalog"]}
    assert (cat["app~photo"]["new"], cat["app~photo"]["selected"]) == (True, False) and cat["app~photo"]["rev"] > 0
    assert "new" not in cat["app~puzzle"] and cat["app~puzzle"]["selected"] is True
    assert cat[quiet] == {"account_id": pub(5), "app_id": quiet, "app_name": "MK_QUIET_APP", "rev": 0.0, "selected": False,
                          "account_decided": False, "new": True}                     # no traffic yet: listed too
    # the 🆕 app's name is in the picker's list only (the dashboard and the partner core carry it); the other app's views
    # are as in the control
    assert _site_hits(sh, "Photo Editor Pro") == ["dashboard.json.gz", "sec/_core.json.gz"]
    assert _site_hits(sh, "Photo Editor Pro", but="apps_catalog") == [] and _site_hits(sh0, "Photo Editor Pro", but="apps_catalog")
    assert _site_hits(sh, "Puzzle Blast") == _site_hits(sh0, "Puzzle Blast")


@pytest.mark.check("C-P7")
def test_new_apps_env_is_read_strictly(monkeypatch, capsys):
    monkeypatch.delenv("PARTNER_NEW_APPS", raising=False)
    assert build_static._new_apps() == {}                                           # the root build
    monkeypatch.setenv("PARTNER_NEW_APPS", "[]")
    assert build_static._new_apps() == {}
    monkeypatch.setenv("PARTNER_NEW_APPS", json.dumps([{"app_id": "a~1", "account_id": pub(5), "name": "x" * 90},
                                                       {"app_id": 3, "account_id": pub(5)}, {"app_id": "a~2", "account_id": pub(5)}]))
    assert build_static._new_apps() == {"a~1": {"account_id": pub(5), "name": "x" * 80}, "a~2": {"account_id": pub(5), "name": "a~2"}}
    capsys.readouterr()
    for bad in ("{bad", "[1]"):
        monkeypatch.setenv("PARTNER_NEW_APPS", bad)
        assert build_static._new_apps() == {}
        assert "new apps skipped: " in capsys.readouterr().err                       # the health banner's line

    class Repo:
        def fetch_network(self):
            return [{"app_id": "a~1", "account_id": pub(5)}, {"app_id": "a~3", "account_id": pub(5)}]
    assert build_static._hidden_app_ids(Repo(), "/nonexistent/data", {"a~1"}) == {"a~1"}   # no selection file: the 🆕 one only
    assert build_static._hidden_app_ids(Repo(), "/nonexistent/data") == set()
