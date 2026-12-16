"""Root build on Connect (admob_iq/fetch/connect_root.py; owner, 16 Dec 2026). A fake Worker and a fake Google (requests
stubbed, google-auth's Credentials faked): no network. Synthetic only: hosts *.example.test, row ids cn_…, tokens gh:/cx:.
Every Worker mint gives a new token cx:<row>:<product>#<n>; fake Google answers for it as for cx:<row>:<product>."""
import json
import time

import pytest

from admob_iq import health
from admob_iq.fetch import admob_client, connect_root, ga4, ga4_uninstall, google_ads

HOST = "owner.example.test"
ROW1, ROW2 = "cn_AAAAAAAAAAAAAAAA", "cn_BBBBBBBBBBBBBBBB"
LOGIN = "9876500100"
ADMIN = "https://analyticsadmin.googleapis.com/v1beta/accountSummaries"


class _Res:
    def __init__(self, status=200, body=None):
        self.status_code, self._b = status, body
        self.ok = status < 400
        self.text = json.dumps(body)

    def json(self):
        return self._b

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError("HTTP %s" % self.status_code)


class World:
    """Fake Worker (root list, token mint) + fake Google (AdMob accounts, GA4 summaries, Ads customer_client) per token."""

    def __init__(self):
        self.lines = {"admob": [], "ga4": [], "ads": []}
        self.root_status = 200
        self.mint_ok = {}            # row → False: the Worker refuses it
        self.sees = {}               # access token → {"admob": {...}, "ga4": {...}, "ads": {...}} (missing: 403)
        self.ads_status = {}         # access token → a forced status for every Ads call
        self.dev = []                # the developer-token header of each Ads call (None: left out)
        self.calls = []
        self.n = 0                   # mints so far: each one a new access token, as Google's refresh gives

    def get(self, url, headers=None, params=None, timeout=None, **k):
        self.calls.append(("GET", url, headers, None))
        if url.startswith("https://ci.example.test/oidc"):
            return _Res(200, {"value": "jwt-FAKE"})
        tok = (headers or {}).get("Authorization", "").split(" ", 1)[-1]
        seen = self.sees.get(tok.split("#")[0])
        if url.startswith("https://admob.googleapis.com/v1/accounts/"):
            return _Res(200, {}) if seen and url.rsplit("/", 1)[1] in seen.get("admob", ()) else _Res(403, {})
        if url == ADMIN:
            if not (seen and "ga4" in seen):
                return _Res(403, {"error": {"status": "PERMISSION_DENIED"}})
            return _Res(200, {"accountSummaries": [{"account": "accounts/1", "propertySummaries": [
                {"property": "properties/" + p, "displayName": "Demo"} for p in sorted(seen["ga4"])]}]})
        raise AssertionError("unexpected GET")

    def post(self, url, headers=None, json=None, data=None, timeout=None, **k):
        self.calls.append(("POST", url, headers, data))
        if url == "https://%s/api/runner/root" % HOST:
            if self.root_status != 200:
                return _Res(self.root_status, {})
            return _Res(200, {"ok": True, "ticket": "TICKET-FAKE.sig", "lines": self.lines})
        if url == "https://%s/api/runner/token" % HOST:
            row, p = data["refresh_token"], data["product"]
            if not self.mint_ok.get(row, True):
                return _Res(503, {"error": "temporarily_unavailable"})
            self.n += 1
            return _Res(200, {"access_token": "cx:%s:%s#%d" % (row, p, self.n), "expires_in": 3500, "token_type": "Bearer"})
        if url.startswith(google_ads._BASE):
            tok = headers["Authorization"].split(" ", 1)[1]
            self.dev.append(headers.get("developer-token"))
            if tok.split("#")[0] in self.ads_status:
                return _Res(self.ads_status[tok.split("#")[0]], {})
            seen = self.sees.get(tok.split("#")[0])
            if not (seen and "ads" in seen):
                return _Res(403, {"error": {"status": "PERMISSION_DENIED"}})
            if "customer_client" in json["query"]:
                return _Res(200, [{"results": [{"customerClient": {"id": c, "manager": False}} for c in sorted(seen["ads"])]}])
            return _Res(200, [{"results": [{"ok": tok.split("#")[0]}]}])
        raise AssertionError("unexpected POST")

    def worker_calls(self):
        return [c for c in self.calls if HOST in c[1]]

    def line(self, row, p):
        """The token of `row` for `p`, its mint number left off (what the fake Google answers by)."""
        return "cx:%s:%s" % (row, p)

    def minted(self):
        return [c[3]["product"] for c in self.worker_calls() if c[1].endswith("/token")]


def base(tok):
    return tok.split("#")[0]


class _FakeCreds:
    """google-auth Credentials stand-in: a GitHub refresh token rt refreshes to the access token gh:<rt>."""
    refreshed = []

    def __init__(self, token=None, refresh_token=None, token_uri=None, client_id=None, client_secret=None, **k):
        self.token, self.refresh_token, self.expiry = token, refresh_token, None

    @property
    def expired(self):
        return False

    def refresh(self, request):
        _FakeCreds.refreshed.append(self.refresh_token)
        self.token = "gh:" + self.refresh_token


@pytest.fixture
def w(monkeypatch, tmp_path):
    import google.oauth2.credentials
    import requests
    world = World()
    monkeypatch.setattr(requests, "get", world.get)
    monkeypatch.setattr(requests, "post", world.post)
    monkeypatch.setattr(google.oauth2.credentials, "Credentials", _FakeCreds)
    monkeypatch.setattr(ga4, "_sleep", lambda s: None)
    toml = tmp_path / "wrangler.toml"
    toml.write_text('[vars]\nOWNER_HOSTS = "%s, other.example.test"\n' % HOST)
    monkeypatch.setenv("ROOT_CONNECT", "true")
    monkeypatch.setenv("ROOT_CONNECT_TOML", str(toml))
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://ci.example.test/oidc?x=1")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "req-FAKE")
    monkeypatch.delenv("GA4_PROPERTY_ALLOW", raising=False)
    _FakeCreds.refreshed = []
    yield world
    connect_root.start({"partner_build": True}, [])        # leave nothing switched for other tests


def settings(**kw):
    s = {"partner_build": False, "google_client_id": "gcid", "google_client_secret": "gsec",
         "google_ads_client_id": None, "google_ads_client_secret": None, "google_ads_dev_token": "dev-FAKE",
         "google_ads_login_customer_id": LOGIN, "google_ads_refresh_token": "rt-ads",
         "ga4_client_id": "g4cid", "ga4_client_secret": "g4sec", "ga4_refresh_tokens": "", "ga4_refresh_token": "",
         "ga4_enabled": True}
    s.update(kw)
    return s


ACCOUNTS = [{"account_id": "pub-1111111111", "refresh_token": "rt-a1"}]


# ── off ──────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("env", ["", "false", "off"])
def test_off_keeps_every_github_token_and_asks_no_worker(w, monkeypatch, env):
    monkeypatch.setenv("ROOT_CONNECT", env)
    w.lines["ads"] = [ROW1]
    w.sees["cx:%s:ads" % ROW1] = {"ads": {"1"}}
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS == {"admob": "github:off", "ga4": "none", "ads": "github:off"}
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == "gh:rt-ads"
    assert w.worker_calls() == []


def test_a_partner_build_is_never_touched(w):
    connect_root.start(settings(partner_build=True), ACCOUNTS)
    assert health.TOKENS == {} and w.calls == []
    assert google_ads._access_token("helsy-runner", "T", "cn_CCCCCCCCCCCCCCCC") == "gh:cn_CCCCCCCCCCCCCCCC"


def test_a_list_switches_only_the_products_it_names(w, monkeypatch):
    monkeypatch.setenv("ROOT_CONNECT", "admob, ga4")
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:off" and health.TOKENS["admob"] == "github:no_line"


# ── a product with a root Connect line that reads all → Connect; without → GitHub as before ─────────────────────────────

def test_ads_switches_to_the_line_that_reaches_every_child_and_the_others_stay_on_github(w):
    w.sees["gh:rt-ads"] = {"ads": {"1", "2"}}
    w.lines["ads"] = [ROW1, ROW2]                           # ROW1's Gmail cannot reach the MCC (403); ROW2 sees more
    w.sees["cx:%s:ads" % ROW2] = {"ads": {"1", "2", "3"}}
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS == {"admob": "github:no_line", "ga4": "none", "ads": "connect"}
    assert base(google_ads._access_token("gcid", "gsec", "rt-ads")) == "cx:%s:ads" % ROW2
    assert set(w.minted()) == {"ads"}
    # AdMob has no line: its refresh goes to Google as before
    creds = admob_client.AdMobClient("pub-1111111111", "gcid", "gsec", "rt-a1")
    import googleapiclient.discovery
    seen = {}
    orig = googleapiclient.discovery.build
    googleapiclient.discovery.build = lambda *a, **k: seen.update(c=k["credentials"]) or object()
    try:
        creds._service()
    finally:
        googleapiclient.discovery.build = orig
    seen["c"].refresh(None)
    assert seen["c"].token == "gh:rt-a1"


def test_ads_coverage_smaller_than_githubs_keeps_github(w):
    w.sees["gh:rt-ads"] = {"ads": {"1", "2"}}
    w.lines["ads"] = [ROW1]
    w.sees["cx:%s:ads" % ROW1] = {"ads": {"1"}}               # misses child 2
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:coverage"
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == "gh:rt-ads"


def test_ga4_one_line_for_two_owners_coverage_and_check(w):
    s = settings(ga4_refresh_tokens=json.dumps({"a@example.test": "rt-g1", "b@example.test": "rt-g2"}), google_ads_refresh_token=None)
    w.sees["gh:rt-g1"], w.sees["gh:rt-g2"] = {"ga4": {"11"}}, {"ga4": {"22"}}
    w.lines["ga4"] = [ROW1]
    w.sees["cx:%s:ga4" % ROW1] = {"ga4": {"11", "22", "33"}}
    connect_root.start(s, [])
    assert health.TOKENS == {"admob": "none", "ga4": "connect", "ads": "none"}
    assert base(ga4.access_token("g4cid", "g4sec", "rt-g2")) == "cx:%s:ga4" % ROW1
    w.sees["cx:%s:ga4" % ROW1] = {"ga4": {"11"}}               # reads one owner's properties only
    connect_root.start(s, [])
    assert health.TOKENS["ga4"] == "github:coverage" and ga4.access_token("g4cid", "g4sec", "rt-g2") == "gh:rt-g2"
    del w.sees["gh:rt-g2"]                                    # the GitHub side cannot be read: nothing to compare with
    connect_root.start(s, [])
    assert health.TOKENS["ga4"] == "github:check"


def test_admob_switches_per_account_and_the_client_refresh_uses_the_line(w, monkeypatch):
    accts = [{"account_id": "pub-1111111111", "refresh_token": "rt-a1"}, {"account_id": "pub-2222222222", "refresh_token": "rt-dead"}]
    w.lines["admob"] = [ROW1]
    w.sees["cx:%s:admob" % ROW1] = {"admob": {"pub-1111111111"}}
    connect_root.start(settings(google_ads_refresh_token=None), accts)
    assert health.TOKENS["admob"] == "github:coverage"        # pub-2222222222: no line reads it
    w.sees["cx:%s:admob" % ROW1] = {"admob": {"pub-1111111111", "pub-2222222222"}}
    connect_root.start(settings(google_ads_refresh_token=None), accts)
    assert health.TOKENS["admob"] == "connect"                 # a dead GitHub token's account a line reads: switched too
    import googleapiclient.discovery
    seen = {}
    monkeypatch.setattr(googleapiclient.discovery, "build", lambda *a, **k: seen.update(c=k["credentials"]) or object())
    admob_client.AdMobClient("pub-2222222222", "gcid", "gsec", "rt-dead")._service()
    c = seen["c"]
    c.refresh(None)                                            # first refresh (no token yet)
    assert base(c.token) == "cx:%s:admob" % ROW1 and c.expiry is not None and _FakeCreds.refreshed == []
    c.refresh(None)                                            # a refresh while fresh = Google refused it (401): GitHub now
    assert c.token == "gh:rt-dead" and health.TOKENS["admob"] == "github:fallback"


def test_the_same_github_token_in_admob_and_ads_uses_each_products_own_line(w):
    w.lines.update(admob=[ROW1], ads=[ROW2])
    w.sees["cx:%s:admob" % ROW1] = {"admob": {"pub-1111111111"}}
    w.sees["gh:rt-a1"] = {"ads": {"1"}}
    w.sees["cx:%s:ads" % ROW2] = {"ads": {"1"}}
    connect_root.start(settings(google_ads_refresh_token="rt-a1"), ACCOUNTS)
    assert health.TOKENS["admob"] == health.TOKENS["ads"] == "connect"
    assert base(google_ads._access_token("gcid", "gsec", "rt-a1")) == "cx:%s:ads" % ROW2
    assert base(connect_root.access("admob", "rt-a1")[0]) == "cx:%s:admob" % ROW1


# ── Worker / token failures → GitHub ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status", [404, 302, 503])
def test_the_worker_refusing_the_list_keeps_github(w, status):
    w.root_status = status
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:worker" and health.TOKENS["admob"] == "github:worker"
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == "gh:rt-ads"


def test_no_oidc_or_no_toml_keeps_github(w, monkeypatch):
    monkeypatch.delenv("ACTIONS_ID_TOKEN_REQUEST_URL")
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:worker" and w.calls == []
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://ci.example.test/oidc?x=1")
    monkeypatch.setenv("ROOT_CONNECT_TOML", "/nonexistent/wrangler.toml")
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:worker"


def test_every_mint_failing_keeps_github(w):
    w.sees["gh:rt-ads"] = {"ads": {"1"}}
    w.lines["ads"] = [ROW1, ROW2]
    w.mint_ok.update({ROW1: False, ROW2: False})
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:token"
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == "gh:rt-ads"


def _ads_on(w):
    w.sees["gh:rt-ads"] = {"ads": {"1"}}
    w.lines["ads"] = [ROW1]
    w.sees["cx:%s:ads" % ROW1] = {"ads": {"1"}}
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "connect"
    assert w.dev == ["dev-FAKE", None]                       # start's check: GitHub side as today, Connect side without (LD9)


def test_mid_run_remint_after_expiry_and_a_failed_remint_falls_back_for_good(w, monkeypatch):
    _ads_on(w)
    first = google_ads._access_token("gcid", "gsec", "rt-ads")
    n = len(w.minted())
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == first and len(w.minted()) == n   # fresh: no Worker call
    t = connect_root.TOK[("ads", "rt-ads")]
    connect_root.TOK[("ads", "rt-ads")] = (t[0], time.time() + 3299)   # an hour's callers would outlive it: a new one
    again = google_ads._access_token("gcid", "gsec", "rt-ads")
    assert again != first and base(again) == "cx:%s:ads" % ROW1 and len(w.minted()) == n + 1
    connect_root.TOK[("ads", "rt-ads")] = (t[0], 0)
    w.mint_ok[ROW1] = False
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == "gh:rt-ads"
    assert health.TOKENS["ads"] == "github:fallback"
    m = len(w.worker_calls())
    assert google_ads._access_token("gcid", "gsec", "rt-ads") == "gh:rt-ads" and len(w.worker_calls()) == m


def test_search_429_on_a_connect_token_retries_once_on_github_then_maps_it(w):
    _ads_on(w)
    cx = google_ads._access_token("gcid", "gsec", "rt-ads")
    w.ads_status[base(cx)] = 429
    w.sees["gh:rt-ads"]["ads"] = {"1"}
    assert google_ads._search("1", LOGIN, "dev-FAKE", cx, "SELECT x") == [{"ok": "gh:rt-ads"}]
    assert health.TOKENS["ads"] == "github:fallback"
    n = len(w.calls)
    assert google_ads._search("1", LOGIN, "dev-FAKE", cx, "SELECT x") == [{"ok": "gh:rt-ads"}]
    assert len(w.calls) == n + 1                              # live(): straight to the GitHub token
    assert w.dev[-3:] == [None, "dev-FAKE", "dev-FAKE"]      # the Connect call went without the developer token (LD9)
    w.ads_status["gh:rt-ads"] = 429
    with pytest.raises(RuntimeError):                         # a 429 on a GitHub token raises as before
        google_ads._search("1", LOGIN, "dev-FAKE", "gh:rt-ads", "SELECT x")


def test_a_429_during_starts_check_means_that_line_covers_nothing(w):
    w.sees["gh:rt-ads"] = {"ads": {"1"}}
    w.lines["ads"] = [ROW1]
    w.ads_status["cx:%s:ads" % ROW1] = 429
    connect_root.start(settings(), ACCOUNTS)
    assert health.TOKENS["ads"] == "github:coverage"


def test_ga4_call_401_on_a_connect_token_retries_on_github(w):
    s = settings(ga4_refresh_tokens=json.dumps({"a@example.test": "rt-g1"}), google_ads_refresh_token=None)
    w.sees["gh:rt-g1"] = {"ga4": {"11"}}
    w.lines["ga4"] = [ROW1]
    w.sees["cx:%s:ga4" % ROW1] = {"ga4": {"11"}}
    connect_root.start(s, [])
    assert health.TOKENS["ga4"] == "connect"
    cx = ga4.access_token("g4cid", "g4sec", "rt-g1")
    del w.sees[base(cx)]                                      # the line lost access: 403 is no trigger …
    with pytest.raises(RuntimeError):
        ga4.list_properties(cx)
    assert health.TOKENS["ga4"] == "connect"
    real_get = w.get
    w.get = lambda url, headers=None, **k: _Res(401, {}) if headers["Authorization"].endswith(cx) else real_get(url, headers=headers, **k)
    import requests
    requests.get = w.get                                      # (fixture's monkeypatch restores it)
    assert [p["property_id"] for p in ga4.list_properties(cx)] == ["11"]   # … a 401 is: retried on GitHub
    assert health.TOKENS["ga4"] == "github:fallback"


def test_routes_key_stays_todays_on_connect(w):
    tokens = [("a@example.test", "rt-g1")]
    s = settings(ga4_refresh_tokens=json.dumps({"a@example.test": "rt-g1"}), google_ads_refresh_token=None)
    connect_root.start(settings(partner_build=True), [])
    today = ga4_uninstall._routes_key(tokens)
    w.sees["gh:rt-g1"] = {"ga4": {"11"}}
    w.lines["ga4"] = [ROW1]
    w.sees["cx:%s:ga4" % ROW1] = {"ga4": {"11"}}
    connect_root.start(s, [])
    assert health.TOKENS["ga4"] == "connect" and ga4_uninstall._routes_key(tokens) == today   # the routes are GitHub's


def test_ga4_two_owners_one_line_each_owner_its_own_token_and_routes(w):
    s = settings(ga4_refresh_tokens=json.dumps({"a@example.test": "rt-g1", "b@example.test": "rt-g2"}), google_ads_refresh_token=None)
    w.sees["gh:rt-g1"], w.sees["gh:rt-g2"] = {"ga4": {"11"}}, {"ga4": {"22"}}
    w.lines["ga4"] = [ROW1]
    w.sees["cx:%s:ga4" % ROW1] = {"ga4": {"11", "22", "33"}}   # sees more than GitHub (33: another company's)
    connect_root.start(s, [])
    assert health.TOKENS["ga4"] == "connect"
    t_a, t_b = ga4.access_token("g4cid", "g4sec", "rt-g1"), ga4.access_token("g4cid", "g4sec", "rt-g2")
    assert t_a != t_b
    assert [p["property_id"] for p in ga4.list_properties(t_a)] == ["11"]     # discovery: the slot's GitHub view only
    assert [p["property_id"] for p in ga4.list_properties(t_b)] == ["22"]
    assert connect_root.drop("ga4", t_b) == "gh:rt-g2"                       # B's retry: B's own GitHub token
    assert health.TOKENS["ga4"] == "github:fallback"


def test_one_token_for_two_slots_falls_back(w, monkeypatch):
    s = settings(ga4_refresh_tokens=json.dumps({"a@example.test": "rt-g1", "b@example.test": "rt-g2"}), google_ads_refresh_token=None)
    w.sees["gh:rt-g1"], w.sees["gh:rt-g2"] = {"ga4": {"11"}}, {"ga4": {"22"}}
    w.lines["ga4"] = [ROW1]
    w.sees["cx:%s:ga4" % ROW1] = {"ga4": {"11", "22"}}
    connect_root.start(s, [])
    real = w.post
    monkeypatch.setattr(__import__("requests"), "post", lambda url, **k: _Res(200, {"access_token": "cx:same", "expires_in": 3500})
                        if url.endswith("/api/runner/token") else real(url, **k))
    assert ga4.access_token("g4cid", "g4sec", "rt-g1") == "cx:same"
    assert ga4.access_token("g4cid", "g4sec", "rt-g2") == "gh:rt-g2" and health.TOKENS["ga4"] == "github:fallback"


# ── privacy: nothing printed; the health line holds fixed words only ─────────────────────────────

def test_nothing_printed_and_the_health_line_is_fixed_words(w, tmp_path, capsys):
    _ads_on(w)
    google_ads._access_token("gcid", "gsec", "rt-ads")
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""
    f = tmp_path / "h.json"
    health.FAULTS.clear()
    health.write_public(str(f))
    health.public(str(f))
    lines = capsys.readouterr().out.splitlines()
    assert lines == ["health: every build step ran", "health: tokens — admob github:no_line · ga4 none · ads connect"]
    for secret in (ROW1, HOST, "TICKET", "cx:", "rt-ads", LOGIN):
        assert secret not in "\n".join(lines)
    f.write_text(json.dumps({"steps": [], "tokens": {"admob": "pub-1111111111", "ads": "connect x", "ga4": "github:fallback"}}))
    health.public(str(f))
    assert capsys.readouterr().out.splitlines() == ["health: every build step ran", "health: tokens — ga4 github:fallback"]
