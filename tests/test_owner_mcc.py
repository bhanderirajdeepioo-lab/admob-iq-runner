"""D26 (plan checks C-P15 / C-P16): the owner's Google Ads (MCC) lines in a partner build — read only, after the
partner's own logins. Only the partner's apps' campaigns are kept (every row an owner login returns is filtered, fail
closed), an account the partner's own login lists stays theirs (counted once), the partner's page names the Ads account
that runs its app but never holds an id of the owner's (an error without ids; the site guard fails the build), an owner
failure keeps the partner's own data with a health line, and every other build asks exactly what it asked before.
Synthetic only."""

import gzip
import inspect
import json
import os
import threading
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq import build_static, health
from admob_iq.engine.roas import build_roas
from admob_iq.fetch import gads_geo, gads_store, google_ads

OWN = "9876500101"                       # the partner's own login (a manager)
M1, M2 = "9876500900", "9876500800"      # the owner's two MCC logins
A1 = "9876500111"                        # the partner's own account — under M1 too: theirs, read once through OWN
B1 = "9876500911"                        # under M1: the partner's app only
MX = "9876500922"                        # under M1: the partner's app + another partner's app
X1 = "9876500933"                        # under M1: another partner's app only
N1 = "9876500944"                        # under M1: cancelled (CUSTOMER_NOT_ENABLED)
B2 = "9876500811"                        # under M2: the partner's app
TREE = {OWN: [OWN, A1], M1: [M1, A1, B1, MX, X1, N1], M2: [M2, B2]}
CAMPS = {A1: [("71111", "com.synth.beta")], B1: [("79111", "com.synth.beta2")],
         MX: [("79221", "com.synth.beta3"), ("79222", "com.other.y")], X1: [("79331", "com.other.x")],
         B2: [("78111", "com.synth.beta4")], N1: []}
NAME = {B1: "Beta Ads", MX: "Shared_987-650-0922", B2: "",    # an account's name: plain, with its id in it, none set
        X1: "Other Ads", N1: "Gone Ads"}                     # accounts that run none of the partner's apps
acct = lambda c: NAME.get(c, "Acct " + c)
MINE = ["com.synth.beta", "com.synth.beta2", "com.synth.beta3", "com.synth.beta4"]
START, END = "2026-01-01", "2026-01-03"
RT = {OWN: "cn_OWNAAAAAAAAAAAAA", M1: "cn_OW1BBBBBBBBBBBBB", M2: "cn_OW2CCCCCCCCCCCCC"}
TOKENS = {RT[OWN]: "at-own", RT[M1]: "at-m1", RT[M2]: "at-m2"}
LOGIN_TOKEN = {OWN: "at-own", M1: "at-m1", M2: "at-m2"}
BASE = {"partner_build": True, "google_ads_dev_token": None, "google_client_id": "helsy-runner",
        "google_client_secret": "MK_TICKET_q.sig"}
OWN_S = dict(BASE, google_ads_login_customer_id=OWN, google_ads_refresh_token=RT[OWN],
             google_ads_logins=json.dumps([{"login_customer_id": OWN, "refresh_token": RT[OWN]}]))
OWNER = json.dumps([{"login_customer_id": M1, "refresh_token": RT[M1]}, {"login_customer_id": M2, "refresh_token": RT[M2]}])
S = dict(OWN_S, google_ads_owner_logins=OWNER, google_ads_owner_apps=",".join(MINE))
ONLY = dict(BASE, google_ads_owner_logins=OWNER, google_ads_owner_apps=",".join(MINE))   # no Google Ads of its own
NOT_ENABLED = "HTTP 403: customerError=CUSTOMER_NOT_ENABLED — synthetic"


def kind(q):
    if "FROM customer_client" in q:
        return "roster"
    if q == google_ads.Q_OWNER_CAMPS:
        return "camps"
    if "conversion_lag_bucket" in q:
        return "d1"
    if "biddable_app_install_conversions" in q:
        return "inst"
    if "FROM geographic_view" in q:
        return "geo"
    if "metrics.cost_micros" in q:
        return "spend"
    if q.startswith("SELECT campaign.id FROM campaign"):
        return "cid"
    for k, t in (("customer", "FROM customer"), ("conv", "FROM conversion_action"), ("ev", "FROM change_event"),
                 ("bill", "FROM billing_setup")):
        if q.rstrip().endswith(t) or (t + " ") in q:
            return k
    return "other"


class Ads:
    """Google as the logins see it: a customer answers only through a login whose tree holds it, with that login's own
    token (else HTTP 403); each campaign costs 1.00 on START; a cancelled account answers CUSTOMER_NOT_ENABLED."""

    def __init__(self, refuse=None):
        self.refuse, self.calls, self.lock = refuse or {}, [], threading.Lock()

    def __call__(self, customer_id, login, dev, token, query):
        k = kind(query)
        with self.lock:
            self.calls.append((customer_id, login, token, k))
        if (customer_id, k) in self.refuse:
            raise RuntimeError(self.refuse[(customer_id, k)])
        if token != LOGIN_TOKEN.get(login) or customer_id not in TREE.get(login, ()):
            raise RuntimeError("HTTP 403: authorizationError=USER_PERMISSION_DENIED — synthetic")
        if customer_id == N1:
            raise RuntimeError(NOT_ENABLED)
        if k == "roster":
            return [{"customerClient": {"id": c, "manager": c in TREE, "currencyCode": "USD", "descriptiveName": acct(c),
                                        "timeZone": "Asia/Calcutta", "status": "ENABLED"}} for c in TREE[login]]
        if customer_id in TREE:
            return []                                        # a manager has no campaigns
        camps = CAMPS[customer_id]
        app = lambda a: {"appCampaignSetting": {"appId": a}}
        if k == "camps":
            return [{"campaign": dict(app(a), id=c)} for c, a in camps]
        if k == "spend":
            return [{"campaign": dict(app(a), id=c, name="Camp " + c, status="ENABLED"), "metrics": {"costMicros": "1000000"},
                     "segments": {"date": START}} for c, a in camps]
        if k == "inst":
            return [{"campaign": dict(app(a), id=c), "metrics": {"biddableAppInstallConversions": 2, "conversionsValue": 3.0},
                     "segments": {"date": START}} for c, a in camps]
        if k == "d1":
            return [{"campaign": dict(app(a), id=c), "metrics": {"conversionsValue": 1.5},
                     "segments": {"date": START, "conversionLagBucket": "LESS_THAN_ONE_DAY"}} for c, a in camps]
        if k == "geo":
            return [{"campaign": dict(app(a), id=c, advertisingChannelType="MULTI_CHANNEL"),
                     "geographicView": {"countryCriterionId": "2356", "locationType": "LOCATION_OF_PRESENCE"},
                     "segments": {"date": START}, "metrics": {"costMicros": "1000000"}} for c, a in camps]
        if k == "cid":
            return [{"campaign": {"id": c}} for c, _a in camps]
        if k == "customer":
            return [{"customer": {"resourceName": "customers/" + customer_id, "id": customer_id, "currencyCode": "USD",
                                  "descriptiveName": acct(customer_id), "timeZone": "Asia/Calcutta", "status": "ENABLED",
                                  "testAccount": False}}]
        if k == "conv":
            return [{"conversionAction": {"resourceName": "customers/%s/conversionActions/5%s" % (customer_id, c), "id": "5" + c,
                                          "name": "Install " + a, "appId": a, "type": "GOOGLE_PLAY_DOWNLOAD",
                                          "status": "ENABLED", "category": "DOWNLOAD"}} for c, a in camps]
        if k == "ev":
            return [{"changeEvent": {"campaign": "customers/%s/campaigns/%s" % (customer_id, c), "changeResourceType": "CAMPAIGN"}}
                    for c, _a in camps] + [{"changeEvent": {"changeResourceType": "CUSTOMER"}}]
        if k == "bill":
            return [{"billingSetup": {"id": "1", "status": "APPROVED", "paymentsAccount": "customers/%s/x" % customer_id}}]
        return []

    def asked(self, k):
        return sorted((c, l, t) for c, l, t, kk in self.calls if kk == k)


@pytest.fixture(autouse=True)
def _fresh(monkeypatch, tmp_path):
    """Each test is a fresh build process (no owner id seen, no account's campaigns asked yet) with its own partner
    cache file (data/gads_owner.json in a build)."""
    monkeypatch.setattr(google_ads, "OWNER_SEEN", set())
    monkeypatch.setattr(google_ads, "OWN_SEEN", set())
    monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})
    monkeypatch.setattr(google_ads, "ASKED", set())
    monkeypatch.setattr(google_ads, "NAMES", {})
    monkeypatch.setenv("GADS_OWNER_CACHE", str(tmp_path / "gads_owner.json"))


def _patch(monkeypatch, fake, fail=()):
    def tok(cid, csec, rt):
        if rt in fail:
            raise RuntimeError("synthetic token failure")
        return TOKENS[rt]
    monkeypatch.setattr(google_ads, "_access_token", tok)
    monkeypatch.setattr(google_ads, "_search", fake)


def _sum(out):
    return {sid: sum(dd.values()) for sid, dd in out["daily"].items()}


# ── the manifest's owner lines → the build's logins and gates ───────────────────────────────────────────────────────

@pytest.mark.check("C-P15")
def test_owner_logins_only_in_a_partner_build_with_apps_and_never_a_login_of_its_own(capsys):
    assert google_ads.owner_logins(S) == [(M1, RT[M1]), (M2, RT[M2])] and google_ads.owner_apps(S) == frozenset(MINE)
    mine = dict(S, google_ads_owner_logins=json.dumps([{"login_customer_id": OWN, "refresh_token": "cn_X"},
                                                       {"login_customer_id": M1, "refresh_token": RT[M1]}]))
    assert google_ads.owner_logins(mine) == [(M1, RT[M1])], "the partner's own login stays theirs"
    for off in (dict(S, partner_build=False), dict(S, google_ads_owner_apps=""), dict(S, google_ads_owner_apps=" , "),
                dict(S, google_ads_owner_logins=""), dict(S, google_ads_owner_logins="[]"), OWN_S):
        assert google_ads.owner_logins(off) == [] and not google_ads.owner_on(off)
    assert capsys.readouterr().err == ""
    assert google_ads.owner_logins(dict(S, google_ads_owner_logins="{bad")) == []
    line = capsys.readouterr().err.strip()
    assert line == "google ads owner logins skipped: JSONDecodeError"
    assert health.SKIP.search(line).groups() == ("google ads owner logins", "JSONDecodeError")
    # Routes: the partner's own login first, then the owner's — with one login of its own, or none
    r = google_ads.routes_for(S)
    assert r.logins == [(OWN, RT[OWN]), (M1, RT[M1]), (M2, RT[M2])] and r.owner.ids == {M1, M2}
    assert google_ads.routes_for(ONLY).logins == [(M1, RT[M1]), (M2, RT[M2])]
    assert google_ads.routes_for(OWN_S) is None and google_ads.routes_for(dict(S, google_ads_owner_apps="")) is None
    # the four gates pass on the owner's lines alone (a partner build), never on a root build's or without them
    spend = {"daily": {}}
    assert google_ads.owner_on(ONLY) and gads_geo._usable(ONLY, spend) and gads_store.usable(ONLY)
    assert not gads_geo._usable(BASE, spend) and not gads_store.usable(BASE)
    assert google_ads.fetch_app_spend(BASE, START, END) is None and google_ads.fetch_campaign_accounts(BASE) == {}


# ── the spend read: the partner's apps only, a shared account once ──────────────────────────────────────────────────

@pytest.mark.check("C-P15")
def test_owner_spend_keeps_only_the_partners_apps_and_counts_a_shared_account_once(monkeypatch, capsys):
    fake = Ads()
    _patch(monkeypatch, fake)
    out = google_ads.fetch_app_spend(S, START, END)
    assert "error" not in out and not out.get("failed") and "seen" not in out
    assert _sum(out) == {p: 1_000_000 for p in MINE}, "another partner's app (X1, MX's second campaign) never"
    assert fake.asked("spend") == sorted([(A1, OWN, "at-own"), (B1, M1, "at-m1"), (MX, M1, "at-m1"), (B2, M2, "at-m2")])
    assert fake.asked("inst") == fake.asked("d1") == fake.asked("spend")
    # the owner's accounts were asked which apps they run — through the owner login, never the partner's own account
    assert fake.asked("camps") == sorted([(B1, M1, "at-m1"), (MX, M1, "at-m1"), (X1, M1, "at-m1"), (N1, M1, "at-m1"),
                                          (B2, M2, "at-m2")])
    c = out["campaigns"]
    assert c["com.synth.beta"] == [{"id": "71111", "name": "Camp 71111", "status": "ENABLED", "cost_micros": 1_000_000,
                                    "account": A1, "account_name": "Acct " + A1}], "the partner's own: as before"
    assert c["com.synth.beta3"] == [{"id": "79221", "name": "Camp 79221", "status": "ENABLED", "cost_micros": 1_000_000,
                                     "account": MX, "account_name": "Shared", "via": "owner"}], "the id in it left out"
    assert c["com.synth.beta2"][0]["account_name"] == "Beta Ads" and not c["com.synth.beta4"][0]["account_name"], "none set"
    assert {c[p][0]["via"] for p in MINE[1:]} == {"owner"}
    assert set(out["installs"]) == set(out["convval"]) == set(out["convval_day1"]) == set(MINE)
    assert out["logins"]["all"] == sorted([OWN, M1, M2]) and out["logins"]["ok"] == sorted([OWN, M1, M2])
    text = json.dumps(out)
    assert all(x not in text for x in ("com.other", "987-650-0922", X1, N1, "Other Ads", "Gone Ads", "79222", "79331"))
    assert google_ads.OWNER_SEEN == {M1, B1, MX, X1, N1, M2, B2} and A1 in google_ads.OWN_SEEN
    assert "skipped" not in capsys.readouterr().err
    # the campaign → account map: the owner's carry the mark, the shared account is the partner's
    cmap = google_ads.fetch_campaign_accounts(S)
    assert cmap == {"71111": {"account": A1, "account_name": "Acct " + A1},
                    "79111": {"account": B1, "account_name": "Beta Ads", "via": "owner"},
                    "79221": {"account": MX, "account_name": "Shared", "via": "owner"},
                    "78111": {"account": B2, "account_name": "", "via": "owner"}}
    assert fake.asked("camps").count((MX, M1, "at-m1")) == 1, "an account's apps are asked once a build"
    spend = {"campaigns": {"com.synth.beta2": [{"id": "79111", "name": "old"}], "com.synth.beta": [{"id": "71111"}]}}
    google_ads.apply_campaign_accounts(spend, cmap)
    assert spend["campaigns"]["com.synth.beta2"][0] == {"id": "79111", "name": "old", "account": B1,
                                                        "account_name": "Beta Ads", "via": "owner"}
    assert "via" not in spend["campaigns"]["com.synth.beta"][0]


@pytest.mark.check("C-P15")
def test_the_owners_accounts_are_asked_which_apps_they_run_once_a_day(monkeypatch, tmp_path, capsys):
    """The partner builds' Google Ads calls share one daily limit (Explorer: 2,880 a day): which owner accounts run the
    partner's apps is asked once a day (the partner's private cache, never its site), an account new under an MCC at
    once; another day, other apps or an unreadable cache: all asked again. The same spend either way."""
    cache = tmp_path / "gads_owner.json"
    now = datetime.now(timezone.utc)                                     # one clock: the output carries its read time
    fake = Ads()
    _patch(monkeypatch, fake)
    first = google_ads.fetch_app_spend(S, START, END, now=now)
    mine = {M1 + "/" + B1: True, M1 + "/" + MX: True, M1 + "/" + X1: False, M1 + "/" + N1: False, M2 + "/" + B2: True}
    assert len(fake.asked("camps")) == 5 and json.loads(cache.read_text())["has"] == mine
    assert json.loads(cache.read_text())["apps"] == sorted(MINE) and A1 not in cache.read_text(), "the partner's own: never"
    def build(s=S):
        monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})                # a new build: a new process
        f = Ads()
        _patch(monkeypatch, f)
        return google_ads.fetch_app_spend(s, START, END, now=now), f
    for _ in range(2):                                                    # the same day: nothing asked again
        out, f = build()
        assert out == first and f.asked("camps") == [] and {k for *_x, k in f.calls} == {"roster", "spend", "inst", "d1"}
    c = json.loads(cache.read_text())
    for stale in (dict(c, day="2000-01-01"), dict(c, apps=["com.synth.beta"]), "{bad"):
        cache.write_text(stale if isinstance(stale, str) else json.dumps(stale))
        out, f = build()
        assert out == first and len(f.asked("camps")) == 5 and json.loads(cache.read_text())["has"] == mine, stale
    # the day is the website's (IST): the first run after IST midnight asks again
    ist = lambda: (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
    before, day, after = ist(), google_ads.Owner(frozenset(MINE), {M1}).day, ist()
    assert day in (before, after) and c["day"] in (before, after)

    class _At(datetime):                                     # 20:00 UTC = 01:30 IST the next day: that day is the cache's
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc).astimezone(tz)
    with monkeypatch.context() as mp:
        mp.setattr("datetime.datetime", _At)                 # (Owner imports it when made)
        assert google_ads.Owner(frozenset(MINE), {M1}).day == "2026-12-05"
    # a new account under M1 (the partner's app): asked at once, alone
    nw = "9876500955"
    monkeypatch.setitem(TREE, M1, TREE[M1] + [nw])
    monkeypatch.setitem(CAMPS, nw, [("79551", "com.synth.beta")])
    out, f = build()
    assert f.asked("camps") == [(nw, M1, "at-m1")] and json.loads(cache.read_text())["has"][M1 + "/" + nw] is True
    assert _sum(out)["com.synth.beta"] == 2_000_000
    # an account asked, then one failing: the answers so far are kept (the failing one asked again next build)
    monkeypatch.setitem(TREE, M2, TREE[M2] + ["9876500966"])                # the last owner login
    monkeypatch.setitem(CAMPS, "9876500966", [])
    monkeypatch.setattr(google_ads, "_spend_workers", lambda: 1)
    cache.write_text("{bad")
    monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})
    f = Ads(refuse={("9876500966", "camps"): "HTTP 500: synthetic"})
    _patch(monkeypatch, f)
    google_ads.fetch_app_spend(S, START, END)
    assert set(json.loads(cache.read_text())["has"]) == set(mine) | {M1 + "/" + nw}
    assert "google ads login skipped: RuntimeError" in capsys.readouterr().err
    # the cache cannot be written: every build asks again — a line says so
    monkeypatch.setenv("GADS_OWNER_CACHE", str(tmp_path / "gads_owner.json" / "x.json"))
    build()
    err = capsys.readouterr().err
    assert health.SKIP.search(err).groups() == ("google ads owner cache", "NotADirectoryError") or \
        health.SKIP.search(err).groups() == ("google ads owner cache", "FileExistsError"), err


@pytest.mark.check("C-P15")
def test_the_builds_lines_an_app_another_company_lists(capsys):
    google_ads.owner_health(dict(S, google_ads_owner_left="2"))
    line = capsys.readouterr().err.splitlines()
    assert line == ["google ads owner 2 shared apps skipped: SharedApp"], "the count in the line (the banner shows names)"
    assert health.SKIP.search(line[0]).groups() == ("google ads owner 2 shared apps", "SharedApp")
    google_ads.owner_health(dict(OWN_S, google_ads_owner_unread="1"))    # no owner line: another company's apps unknown
    assert capsys.readouterr().err.splitlines() == ["google ads owner apps skipped: OtherAppsUnread"]
    for s in (S, OWN_S, dict(OWN_S, partner_build=False), dict(S, google_ads_owner_left="x"),
              dict(S, google_ads_owner_unread="0"), dict(OWN_S, partner_build=False, google_ads_owner_unread="1")):
        google_ads.owner_health(s)
    assert capsys.readouterr().err == ""
    # once a build, before the spend read; the hold after it, with the last day a read went through, before the merge
    src = inspect.getsource(build_static.build)
    assert "base=spend_base(cached_spend))" in src                        # review 6: the read in the cache's currency
    at = [src.index(x) for x in ("owner_health(s)", "fresh_spend = fetch_app_spend(s, refetch_start", "prev_ok = spend_ok_till(",
                                 "cached_spend, fresh_spend = owner_hold(s, cached_spend, fresh_spend, today, prev_ok)",
                                 "spend = merge_spend(cached_spend, fresh_spend,")]
    assert at == sorted(at), at


HELD = "google ads owner mcc skipped: OwnerRoadHeld"
D3 = date(2026, 1, 3)


def _held_line(err):
    assert err.splitlines().count(HELD) == 1, err
    assert health.SKIP.search(HELD).groups() == ("google ads owner mcc", "OwnerRoadHeld")


@pytest.mark.check("C-P15")
def test_an_owner_account_the_run_does_not_read_holds_its_stores_never_a_day_fixed_or_cut_without_it(monkeypatch, capsys):
    """Review 3 + 4 + 5: an owner account the spend cache read and this run did not ask — its line gone (one of two
    lines, or every one: disconnected, a dead token, fail closed), the account out of the owner's MCC — keeps its
    stores' days, campaigns and D0 (it waits) with a line, counted from its own first day not read (the cache's
    owner_road), never another account's hold; owner-only and nothing read: the cache whole."""
    early, late = datetime(2026, 1, 1, 12, tzinfo=timezone.utc), datetime(2026, 1, 3, 12, tzinfo=timezone.utc)
    monkeypatch.setitem(CAMPS, A1, [("71111", "com.synth.beta"), ("71112", "com.synth.beta2")])   # beta2: both roads
    _patch(monkeypatch, Ads())
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END, now=early), START)   # the road open
    assert _sum(c1) == {"com.synth.beta": 1_000_000, "com.synth.beta2": 2_000_000, "com.synth.beta3": 1_000_000,
                        "com.synth.beta4": 1_000_000} and c1["logins"] == sorted([OWN, M1, M2])
    for p in ("com.synth.beta3", "com.synth.beta4"):
        c1["convval_day1"].pop(p)                            # their D0 not in yet at that read (Google's D0 comes later)
    # one line of two gone (M2's token died: the Worker disconnected it): its account B2 is not asked
    one = dict(S, google_ads_owner_logins=json.dumps([{"login_customer_id": M1, "refresh_token": RT[M1]}]))
    f1 = google_ads.fetch_app_spend(one, START, END, now=late)
    assert google_ads.ASKED == {A1, B1, MX} and "seen" not in f1
    bad = google_ads.merge_spend(c1, dict(f1), START, ok_till="2026-01-02")       # without the hold: the bug
    assert bad["convval_day1"]["com.synth.beta4"][START] == 0.0 and "held_till" not in bad
    capsys.readouterr()
    cached, fresh = google_ads.owner_hold(one, c1, f1, D3, "2026-01-02")
    _held_line(capsys.readouterr().err)
    assert cached == dict(c1, owner_road={"gone": {B2: "2026-01-03"}}) and "owner_road" not in c1
    assert fresh["seen"] == sorted([A1, B1, MX]) and f1.get("seen") is None
    out = google_ads.merge_spend(cached, fresh, START, ok_till="2026-01-02")
    assert out["held_till"] == {"com.synth.beta4": "2026-01-02"} and _sum(out) == _sum(c1)
    assert out["owner_road"] == {"gone": {B2: "2026-01-03"}}, "merge_spend keeps the record"
    assert START not in out["convval_day1"].get("com.synth.beta4", {}), "never a false 0.0"
    assert START in out["d1_open"]["com.synth.beta4"]["days"] and B2 in out["d1_open"]["com.synth.beta4"]["wait"]
    assert out["campaigns"]["com.synth.beta4"] == c1["campaigns"]["com.synth.beta4"]
    assert out["convval_day1"]["com.synth.beta3"][START] == 1.5 and "com.synth.beta3" not in out["d1_open"], "M1's: read"
    # the road back: M2 is a login new to the cache (a read from the start), the complete numbers fixed, no record left
    assert google_ads.logins_new(S, out)
    back = google_ads.merge_spend(*google_ads.owner_hold(S, out, google_ads.fetch_app_spend(S, START, END, now=late), D3,
                                                         "2026-01-03"), START, ok_till="2026-01-03")
    assert back["convval_day1"]["com.synth.beta4"][START] == 1.5 and "d1_open" not in back and "held_till" not in back
    assert "owner_road" not in back
    # an account missing one run while its store is held for a month (as if another account of it failed): its own
    # first day not read counts — held with the line, never let go at once (review 5: no D0 fixed at 0.0 without it)
    old = dict(c1, held_till={"com.synth.beta4": "2025-12-01"})
    google_ads.fetch_app_spend(one, START, END, now=late)
    cached, fresh = google_ads.owner_hold(one, old, f1, D3, "2026-01-02")
    _held_line(capsys.readouterr().err)
    assert cached["campaigns"] == c1["campaigns"] and cached["owner_road"] == {"gone": {B2: "2026-01-03"}}
    out = google_ads.merge_spend(cached, fresh, START, ok_till="2026-01-02")
    assert START not in out["convval_day1"].get("com.synth.beta4", {}) and B2 in out["d1_open"]["com.synth.beta4"]["wait"]
    # every line gone (none in the manifest: disconnected, fail closed): only its own login's account A1 is asked
    f2 = google_ads.fetch_app_spend(OWN_S, START, END, now=late)
    assert google_ads.ASKED == {A1} and _sum(f2) == {"com.synth.beta": 1_000_000, "com.synth.beta2": 1_000_000}
    bad = google_ads.merge_spend(c1, dict(f2), START, ok_till="2025-12-31")
    assert bad["daily"]["com.synth.beta2"][START] == 1_000_000 and bad["convval_day1"]["com.synth.beta3"][START] == 0.0
    cached, fresh = google_ads.owner_hold(OWN_S, c1, f2, D3, "2025-12-31")
    _held_line(capsys.readouterr().err)
    out = google_ads.merge_spend(cached, fresh, START, ok_till="2025-12-31")
    assert _sum(out) == _sum(c1), "a shared store's day is never cut to its own part, the owner's stores keep theirs"
    assert out["held_till"] == {p: "2025-12-31" for p in ("com.synth.beta2", "com.synth.beta3", "com.synth.beta4")}
    assert out["owner_road"] == {"gone": {a: "2026-01-03" for a in (B1, MX, B2)}}
    assert out["convval_day1"]["com.synth.beta2"][START] == 3.0, "a held store's D0 never drops to the read's part"
    assert out["convval_day1"]["com.synth.beta"][START] == 1.5 and "com.synth.beta" not in out["d1_open"]   # its own: fixed
    for p, acc in (("com.synth.beta2", B1), ("com.synth.beta3", MX), ("com.synth.beta4", B2)):
        assert START in out["d1_open"][p]["days"] and acc in out["d1_open"][p]["wait"], p     # live (D16), never fixed
        assert out["campaigns"][p] == c1["campaigns"][p]
    assert google_ads.refetch_from(out, "2026-01-02") == "2025-12-31" and google_ads.logins_new(S, out)
    back = google_ads.merge_spend(*google_ads.owner_hold(S, out, google_ads.fetch_app_spend(S, START, END, now=late), D3,
                                                         "2026-01-03"), START, ok_till="2026-01-03")
    assert back["convval_day1"]["com.synth.beta2"][START] == 3.0 and back["convval_day1"]["com.synth.beta3"][START] == 1.5
    assert "d1_open" not in back and "held_till" not in back and "owner_road" not in back and _sum(back) == _sum(c1)
    # owner-only (no Google Ads of its own): no owner line, or a line whose accounts left its MCC — nothing read → the
    # cache whole (its days, never "not configured"), the same line
    o1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(ONLY, START, END, now=early), START)
    closed = dict(ONLY, google_ads_owner_logins="[]")
    assert google_ads.fetch_app_spend(closed, START, END) is None and google_ads.merge_spend(o1, None, START) is None
    tree = dict(TREE)
    monkeypatch.setitem(TREE, M1, [M1])
    monkeypatch.setitem(TREE, M2, [M2])
    assert google_ads.fetch_app_spend(ONLY, START, END) is None and google_ads.ASKED == set()
    capsys.readouterr()
    road = {str(c["account"]): "2026-01-03" for cc in o1["campaigns"].values() for c in cc if c.get("via")}
    assert set(road) == {A1, B1, MX, B2}
    for s in (closed, ONLY):
        cached, held = google_ads.owner_hold(s, o1, None, D3, "2026-01-02")
        _held_line(capsys.readouterr().err)
        assert held.get("error") and cached == dict(o1, held_till={sid: "2026-01-02" for sid in o1["campaigns"]},
                                                    owner_road={"gone": road})
        assert google_ads.merge_spend(cached, held, START) == dict(cached, d1_incomplete=True) and "held_till" not in o1
    # an account its own login now reads is not held (A1, connected by the partner while the road is closed)
    google_ads.fetch_app_spend(OWN_S, START, END, now=late)
    assert google_ads.owner_hold(OWN_S, o1, f2, D3, "2026-01-02")[1]["seen"] == [A1]
    # every other case: both as they are, no line
    capsys.readouterr()
    for s, cache, fr in ((dict(OWN_S, partner_build=False), c1, f2), (OWN_S, None, f2),
                         (OWN_S, {"campaigns": {"com.synth.beta": [{"id": "71111", "account": A1}]}}, f2),
                         (OWN_S, c1, {"error": "x"}), (OWN_S, {"campaigns": "x"}, None)):
        got = google_ads.owner_hold(s, cache, fr, D3, "2026-01-02")
        assert got[0] is cache and got[1] is fr, s
    assert capsys.readouterr().err == ""
    # a login left out (D16: fetch's own "seen"): that list stays, the line once, the record as any hold's
    seen = dict(f2, seen=[A1, "9876500555"])
    got = google_ads.owner_hold(OWN_S, c1, seen, D3, "2026-01-02")
    assert got[1]["seen"] == seen["seen"] and got[0] == dict(c1, owner_road={"gone": {a: "2026-01-03" for a in (B1, MX, B2)}})
    assert capsys.readouterr().err.count(HELD) == 1
    TREE.update(tree)
    google_ads.fetch_app_spend(S, START, END, now=late)
    got = google_ads.owner_hold(S, c1, f1, D3, "2026-01-02")
    assert got[0] is c1 and got[1] is f1, "every account read: nothing held"
    assert HELD not in capsys.readouterr().err
    # the partner's own account this run did not ask (it left the partner's MCC): never the owner road's hold (as before)
    monkeypatch.setitem(TREE, OWN, [OWN])
    monkeypatch.setitem(TREE, M1, [x for x in tree[M1] if x != A1])
    f5 = google_ads.fetch_app_spend(S, START, END, now=late)
    assert google_ads.ASKED == {B1, MX, B2}
    got = google_ads.owner_hold(S, c1, f5, D3, "2026-01-02")
    assert got[0] is c1 and got[1] is f5 and HELD not in capsys.readouterr().err


@pytest.mark.check("C-P15")
def test_the_hold_ends_after_14_days_the_road_closed_and_its_way_back_fixes_the_d0_once_more(monkeypatch, capsys):
    """Review 4 + 5: a hold never lasts for good — past OWNER_HOLD_DAYS from the account's first day not read the road
    counts as closed (plan: owner line gone → nothing): its campaigns leave the cache, the partner's own data goes on,
    no line, no hold again, and a store's history keeps the owner's part it was read with (its days up to then only go
    up, in every later read too); an owner-only partner: no Google Ads. A login taken out comes back new to the cache: a
    read from the start, the D0 fixed once more (N2); a failing login stays in the cache's logins (no read from the
    start on every run while it fails)."""
    early, late = datetime(2026, 1, 1, 12, tzinfo=timezone.utc), datetime(2026, 1, 3, 12, tzinfo=timezone.utc)
    monkeypatch.setitem(CAMPS, A1, [("71111", "com.synth.beta"), ("71112", "com.synth.beta2")])   # beta2: both roads
    _patch(monkeypatch, Ads())
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END, now=early), START)
    c1["convval_day1"].pop("com.synth.beta3")
    f = google_ads.fetch_app_spend(OWN_S, START, END, now=late)        # every owner line gone
    h1 = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, c1, f, D3, "2026-01-02"), START, ok_till="2026-01-02")
    assert set(h1["held_till"].values()) == {"2026-01-02"} and set(h1["owner_road"]["gone"].values()) == {"2026-01-03"}
    capsys.readouterr()
    # its first day not read counts (D3), never a later run's: OWNER_HOLD_DAYS later still held, one day more let go
    assert google_ads.OWNER_HOLD_DAYS == 14
    for day in (date(2026, 1, 17), date(2026, 1, 18)):
        cached, fresh = google_ads.owner_hold(OWN_S, h1, f, day, (day - timedelta(days=1)).isoformat())
        err = capsys.readouterr().err
        if day.day == 17:
            assert cached is h1 and fresh["seen"] == [A1] and HELD in err
            continue
        assert HELD not in err and "roas: the owner road closed for 3 accounts" in err
        assert cached["campaigns"] == {"com.synth.beta": c1["campaigns"]["com.synth.beta"],
                                       "com.synth.beta2": [c for c in c1["campaigns"]["com.synth.beta2"] if not c.get("via")]}
        assert cached["owner_road"] == {"kept": {p: "2026-01-03" for p in ("com.synth.beta2", "com.synth.beta3",
                                                                            "com.synth.beta4")},
                                        "let": {a: "2026-01-03" for a in (B1, MX, B2)}}
        assert h1["campaigns"]["com.synth.beta3"] and "kept" not in h1["owner_road"], "the cache given is not changed"
        assert START not in fresh["daily"]["com.synth.beta2"] and f["daily"]["com.synth.beta2"][START] == 1_000_000
    out = google_ads.merge_spend(cached, fresh, START, ok_till="2026-01-17")
    assert "held_till" not in out and "d1_open" not in out and "logins" not in out
    assert out["daily"]["com.synth.beta2"][START] == 2_000_000, "a store both roads ran keeps the owner's part it had"
    assert out["daily"]["com.synth.beta3"][START] == 1_000_000 and out["daily"]["com.synth.beta4"][START] == 1_000_000
    assert out["convval_day1"]["com.synth.beta2"][START] == 3.0 and out["convval_day1"]["com.synth.beta4"][START] == 1.5
    assert out["convval_day1"]["com.synth.beta3"][START] == 0.0 and out["owner_road"] == cached["owner_road"]
    # let go for good: the next run holds nothing again, no line, and the history still keeps the owner's part
    capsys.readouterr()
    c2, f2 = google_ads.owner_hold(OWN_S, out, f, date(2026, 1, 19), "2026-01-18")
    assert c2 is out and HELD not in capsys.readouterr().err
    nxt = google_ads.merge_spend(c2, f2, START, ok_till="2026-01-18")
    assert nxt["daily"]["com.synth.beta2"][START] == 2_000_000 and nxt["convval_day1"]["com.synth.beta2"][START] == 3.0
    # a read in another currency takes its own numbers (two currencies do not compare: as keep_before)
    inr = dict(f, currency_src="INR")
    assert google_ads.owner_hold(OWN_S, out, inr, date(2026, 1, 19), "2026-01-18") == (out, inr)
    # the road back of a login taken out: new to the cache — read from the start, the D0 fixed once more (N2)
    assert google_ads.logins_new(S, out)
    back = google_ads.merge_spend(*google_ads.owner_hold(S, out, google_ads.fetch_app_spend(S, START, END, now=late),
                                                         date(2026, 1, 19), "2026-01-18"), START, ok_till="2026-01-19")
    assert back["convval_day1"]["com.synth.beta2"][START] == 3.0 and back["convval_day1"]["com.synth.beta3"][START] == 1.5
    assert back["daily"]["com.synth.beta2"][START] == 2_000_000 and back["logins"] == sorted([OWN, M1, M2])
    assert back["owner_road"] == {"kept": out["owner_road"]["kept"]} and "d1_refix" not in back   # read again: out of "let"
    capsys.readouterr()
    # an owner login still in the manifest that keeps failing (D16 holds its accounts): let go the same way, but it
    # stays in the cache's logins, so no read from the start on every run while it fails (review 5)
    _patch(monkeypatch, Ads(), fail={RT[M2]})
    f4 = google_ads.fetch_app_spend(S, START, END, now=late)
    assert f4["seen"] == sorted([A1, B1, MX]) and f4["logins"]["by"][M2] == []
    h4 = google_ads.merge_spend(*google_ads.owner_hold(S, dict(c1, logins=sorted([OWN, M1, M2])), f4, D3, "2026-01-02"),
                                START, ok_till="2026-01-02")
    assert h4["held_till"] == {"com.synth.beta4": "2026-01-02"} and M2 in h4["logins"]
    assert h4["owner_road"] == {"gone": {B2: "2026-01-03"}}
    capsys.readouterr()
    cached, fresh = google_ads.owner_hold(S, h4, f4, date(2026, 1, 18), "2026-01-17")
    assert cached["logins"] == sorted([OWN, M1, M2]) and "com.synth.beta4" not in cached["campaigns"]
    out4 = google_ads.merge_spend(cached, fresh, START, ok_till="2026-01-17")
    assert "held_till" not in out4 and M2 in out4["logins"] and not google_ads.logins_new(S, out4)
    assert out4["daily"]["com.synth.beta4"][START] == 1_000_000 and HELD not in capsys.readouterr().err
    # owner-only: let go → no Google Ads (the setup hint), never a hold again; its cache file stays as the hold left it,
    # so the road back reads every day it was closed (held_till), though the usual window starts later
    _patch(monkeypatch, Ads())
    o1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(ONLY, START, END, now=early), START)
    closed = dict(ONLY, google_ads_owner_logins="[]")
    assert google_ads.fetch_app_spend(closed, START, END) is None
    held = google_ads.merge_spend(*google_ads.owner_hold(closed, o1, None, D3, "2026-01-02"), START)  # the hold's file
    capsys.readouterr()
    assert google_ads.owner_hold(closed, held, None, date(2026, 1, 17), "2026-01-02")[1]["error"]
    cached, fresh = google_ads.owner_hold(closed, held, None, date(2026, 1, 18), "2026-01-02")
    assert fresh is None and google_ads.merge_spend(cached, fresh, START) is None
    assert "roas: the owner road closed for 4 accounts" in capsys.readouterr().err
    assert google_ads.refetch_from(held, "2026-04-01") == "2026-01-02"
    # an odd record (a hand edit) counts as none: this run is the first day not read, never raises
    odd = dict(held, owner_road={"gone": {B1: "x", MX: 7}, "kept": "y"})
    assert google_ads.owner_hold(closed, odd, None, date(2026, 1, 18), None)[0]["owner_road"]["gone"][B1] == "2026-01-18"
    # no record of the last read (a lost file): held_till is the cache's own last day
    assert set(google_ads.owner_hold(closed, o1, None, D3, None)[0]["held_till"].values()) == {START}
    capsys.readouterr()


@pytest.mark.check("C-P15")
def test_a_store_both_roads_ran_keeps_its_fixed_d0_and_spend_after_the_let_go_no_false_drift(monkeypatch, capsys):
    """Review 5: a store's D0 fixed with both roads' parts before the road closed keeps its spend at both parts after
    the let-go too (its days only go up), so its D0 ROAS and the page's drift note never show a false drop."""
    late = datetime(2026, 1, 3, 12, tzinfo=timezone.utc)
    monkeypatch.setitem(CAMPS, A1, [("71111", "com.synth.beta"), ("71112", "com.synth.beta2")])   # beta2: both roads
    _patch(monkeypatch, Ads())
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END, now=late), START)
    assert c1["d1_fixed_till"] >= START and c1["convval_day1"]["com.synth.beta2"][START] == 3.0
    f = google_ads.fetch_app_spend(OWN_S, START, END, now=late)        # every owner line gone
    h1 = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, c1, f, D3, "2026-01-02"), START, ok_till="2026-01-02")
    out = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, h1, f, date(2026, 1, 18), "2026-01-17"), START,
                                 ok_till="2026-01-17")
    assert out["daily"]["com.synth.beta2"][START] == 2_000_000 and out["convval_day1"]["com.synth.beta2"][START] == 3.0
    assert not (out.get("d1_drift") or {}).get("pct"), out.get("d1_drift")
    bad = google_ads.merge_spend(dict(h1, campaigns={k: [c for c in v if not c.get("via")] for k, v in h1["campaigns"].items()},
                                      held_till={}), dict(f), START, ok_till="2026-01-17")
    assert bad["daily"]["com.synth.beta2"][START] == 1_000_000 and (bad.get("d1_drift") or {}).get("pct"), "without: drop"
    capsys.readouterr()


@pytest.mark.check("C-P15")
def test_an_owner_account_back_on_its_login_after_the_let_go_has_its_stores_d0_fixed_once_more(monkeypatch, capsys):
    """Review 6: an owner login that failed past OWNER_HOLD_DAYS (its accounts let go) and then works again — the same
    login, never new to the cache: its accounts leave the record's "let" and their stores' D0 is fixed once more with
    their part (N2, never lower), so the page shows no false "late events" drift and the D0 ROAS has both parts —
    once: the next read measures drift as for any store."""
    early, late = datetime(2026, 1, 1, 12, tzinfo=timezone.utc), datetime(2026, 1, 3, 12, tzinfo=timezone.utc)
    _patch(monkeypatch, Ads())
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END, now=early), START)
    c1["convval_day1"].pop("com.synth.beta3")                        # its D0 not in yet when M1 stops
    c1 = dict(c1, logins=sorted([OWN, M1, M2]))
    _patch(monkeypatch, Ads(), fail={RT[M1]})                       # M1's token fails: B1 and MX not asked
    f = google_ads.fetch_app_spend(S, START, END, now=late)
    h = google_ads.merge_spend(*google_ads.owner_hold(S, c1, f, D3, "2026-01-02"), START, ok_till="2026-01-02")
    out = google_ads.merge_spend(*google_ads.owner_hold(S, h, f, date(2026, 1, 18), "2026-01-17"), START,
                                 ok_till="2026-01-17")
    assert out["owner_road"]["let"] == {B1: "2026-01-03", MX: "2026-01-03"} and M1 in out["logins"]
    assert out["convval_day1"]["com.synth.beta3"][START] == 0.0, "fixed while let go: no D0 in, a cost day"
    capsys.readouterr()
    # M1 works again: the same login (never new), its accounts asked again
    _patch(monkeypatch, Ads())
    f2 = google_ads.fetch_app_spend(S, START, END, now=late)
    assert not google_ads.logins_new(S, out)
    cached, fresh = google_ads.owner_hold(S, out, f2, date(2026, 1, 19), "2026-01-18")
    assert "let" not in cached["owner_road"] and cached["d1_refix"] == ["com.synth.beta2", "com.synth.beta3"]
    assert "d1_refix" not in out and "let" in out["owner_road"], "the cache given is not changed"
    back = google_ads.merge_spend(cached, fresh, START, ok_till="2026-01-18")
    assert back["convval_day1"]["com.synth.beta3"][START] == 1.5 and back["convval_day1"]["com.synth.beta2"][START] == 1.5
    assert not (back.get("d1_drift") or {}).get("pct") and "d1_refix" not in back, back.get("d1_drift")
    assert "roas: D0 fixed once more for 2 stores" in capsys.readouterr().err
    plain = google_ads.merge_spend(out, f2, START, ok_till="2026-01-18")          # without it: 0.0 + a false drift
    assert plain["convval_day1"]["com.synth.beta3"][START] == 0.0 and (plain.get("d1_drift") or {}).get("pct") > 0
    # once: the next run fixes nothing once more (drift measured as for any store)
    c3, f3 = google_ads.owner_hold(S, back, google_ads.fetch_app_spend(S, START, END, now=late), date(2026, 1, 20),
                                   "2026-01-19")
    assert "d1_refix" not in c3 and c3["owner_road"] == back["owner_road"]
    nxt = google_ads.merge_spend(c3, f3, START, ok_till="2026-01-19")
    assert "D0 fixed once more" not in capsys.readouterr().err and nxt["convval_day1"]["com.synth.beta3"][START] == 1.5
    # an account let go that the partner's own login now reaches (the owner gave it access; M1 still failing): read
    # again, not through the owner — its stores are fixed once more too (review 7)
    capsys.readouterr()
    _patch(monkeypatch, Ads(), fail={RT[M1]})
    monkeypatch.setitem(TREE, OWN, TREE[OWN] + [MX])
    f5 = google_ads.fetch_app_spend(S, START, END, now=late)
    assert MX in google_ads.ASKED and B1 not in google_ads.ASKED
    c5, r5 = google_ads.owner_hold(S, out, f5, date(2026, 1, 19), "2026-01-18")
    assert c5["owner_road"]["let"] == {B1: "2026-01-03"} and "com.synth.beta3" in c5["d1_refix"]
    own = google_ads.merge_spend(c5, r5, START, ok_till="2026-01-18")
    assert own["convval_day1"]["com.synth.beta3"][START] == 1.5 and not (own.get("d1_drift") or {}).get("pct")
    assert "d1_refix" not in own and "roas: D0 fixed once more for 1 stores" in capsys.readouterr().err
    monkeypatch.setitem(TREE, OWN, [OWN, A1])
    # the same with one login of its own and no owner line at all (the read carries no "logins"), and a read that
    # cannot fix the store yet (MX's day-1 query fails: an incomplete read): the re-fix waits in d1_refix for the next
    # read (review 8)
    _patch(monkeypatch, Ads())
    o = google_ads.fetch_app_spend(OWN_S, START, END, now=late)        # every owner line gone
    h1 = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, c1, o, D3, "2026-01-02"), START, ok_till="2026-01-02")
    gone = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, h1, o, date(2026, 1, 18), "2026-01-17"), START,
                                  ok_till="2026-01-17")
    assert set(gone["owner_road"]["let"]) == {B1, MX, B2} and gone["convval_day1"]["com.synth.beta3"][START] == 0.0
    monkeypatch.setitem(TREE, OWN, [OWN, A1, MX])
    _patch(monkeypatch, Ads(refuse={(MX, "d1"): "HTTP 500: internalError — synthetic"}))
    o2 = google_ads.fetch_app_spend(OWN_S, START, END, now=late)
    assert "logins" not in o2 and o2["d1_ok"] is False
    w = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, gone, o2, date(2026, 1, 19), "2026-01-18"), START,
                               ok_till="2026-01-18")
    assert w["d1_refix"] == ["com.synth.beta3"] and w["convval_day1"]["com.synth.beta3"][START] == 0.0
    assert set(w["owner_road"]["let"]) == {B1, B2}
    _patch(monkeypatch, Ads())
    o3 = google_ads.fetch_app_spend(OWN_S, START, END, now=late)
    one = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, w, o3, date(2026, 1, 20), "2026-01-19"), START,
                                 ok_till="2026-01-19")
    assert one["convval_day1"]["com.synth.beta3"][START] == 1.5 and "d1_refix" not in one
    assert not (one.get("d1_drift") or {}).get("pct"), one.get("d1_drift")
    monkeypatch.setitem(TREE, OWN, [OWN, A1])
    _patch(monkeypatch, Ads())
    google_ads.fetch_app_spend(S, START, END, now=late)              # every account asked again (ASKED, as f2's)
    # an account let go that answers with an error this run: still "let" (its campaigns did not come)
    bad = dict(f2, failed=[MX])
    assert google_ads.owner_hold(S, out, bad, date(2026, 1, 19), "2026-01-18")[0]["owner_road"]["let"] == {MX: "2026-01-03"}
    capsys.readouterr()


FX = {"USD": 1.0, "INR": 0.012}


@pytest.mark.check("C-P15")
def test_a_read_comes_in_the_caches_currency_so_a_hold_or_an_idle_login_never_relabels_its_days(monkeypatch, capsys):
    """Review 6: a spend cache holds one currency (its currency_src). A read is aggregated into it (build_static:
    base=spend_base(cache)): one with no row (the partner's own login idle while the owner road is held or let go)
    keeps the label, and rows billed in another currency come converted (as a minority currency's always did) — so
    the owner's INR days never show as USD on the partner's page (~85x)."""
    late = datetime(2026, 1, 3, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(google_ads._aggregate, "__defaults__", (FX.get,))
    monkeypatch.setattr(google_ads._aggregate_convval, "__defaults__", (None, FX.get))
    _patch(monkeypatch, Ads())
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END, now=late), START)
    inr = dict(c1, currency_src="INR")                             # the owner's accounts bill in INR (synthetic)
    assert google_ads.spend_base(inr) == "INR" and google_ads.spend_base(c1) == "USD"
    assert google_ads.spend_base(None) is None and google_ads.spend_base(dict(c1, daily={})) is None
    assert google_ads.spend_base(dict(c1, daily={"com.synth.beta": {}})) is None
    # the partner's own login idle in the window (no row), every owner line gone: held, the label stays INR
    monkeypatch.setitem(CAMPS, A1, [])
    f = google_ads.fetch_app_spend(OWN_S, START, END, now=late, base=google_ads.spend_base(inr))
    assert f["currency_src"] == "INR" and f["daily"] == {}
    assert google_ads.fetch_app_spend(OWN_S, START, END, now=late)["currency_src"] == "USD", "no cache: as before"
    out = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, inr, f, D3, "2026-01-02"), START, ok_till="2026-01-02")
    assert out["currency_src"] == "INR" and out["daily"] == inr["daily"]
    gone = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, out, f, date(2026, 1, 18), "2026-01-17"), START,
                                  ok_till="2026-01-17")
    assert gone["currency_src"] == "INR" and gone["daily"]["com.synth.beta4"] == inr["daily"]["com.synth.beta4"]
    # its own account bills in USD: this read comes in INR (at the rate), the cache's days stay as they were
    monkeypatch.setitem(CAMPS, A1, [("71111", "com.synth.beta")])
    f2 = google_ads.fetch_app_spend(OWN_S, START, END, now=late, base="INR")
    assert f2["currency_src"] == "INR" and f2["daily"]["com.synth.beta"][START] == round(1_000_000 / FX["INR"])
    assert f2["convval_day1"]["com.synth.beta"][START] == round(1.5 / FX["INR"], 2)
    out2 = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, inr, f2, D3, "2026-01-02"), START, ok_till="2026-01-02")
    assert out2["currency_src"] == "INR" and out2["daily"]["com.synth.beta2"] == inr["daily"]["com.synth.beta2"]
    assert out2["daily"]["com.synth.beta"][START] == round(1_000_000 / FX["INR"])
    capsys.readouterr()


@pytest.mark.check("C-P15")
def test_the_site_guard_looks_for_every_account_the_cache_read_through_the_owner(monkeypatch, tmp_path):
    """Review 5: a run whose owner line is gone (its stores held) still looks for each account the cache read through
    the owner — never for the partner's own."""
    early = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    _patch(monkeypatch, Ads())
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END, now=early), START)
    google_ads.OWNER_SEEN.clear()
    google_ads.OWN_SEEN.clear()
    f2 = google_ads.fetch_app_spend(OWN_S, START, END, now=early)     # a new run: no owner line
    assert google_ads.OWNER_SEEN == set()
    google_ads.owner_hold(OWN_S, c1, f2, D3, "2026-01-02")
    assert google_ads.OWNER_SEEN == {B1, MX, B2}
    site = tmp_path / "site"
    site.mkdir()
    (site / "a.json").write_text('{"own": "%s"}' % A1)
    assert google_ads.owner_leaks(str(site), {}) == []
    (site / "b.json").write_text('{"x": "%s"}' % B2)
    assert google_ads.owner_leaks(str(site), {}) == ["b.json"]
    google_ads.OWNER_SEEN.clear()
    google_ads.owner_hold(OWN_S, c1, {"error": "x"}, D3, "2026-01-02")    # a failed read too
    assert google_ads.OWNER_SEEN == {B1, MX, B2}


@pytest.mark.check("C-P15")
def test_owner_rows_are_the_partners_only_fail_closed():
    o = google_ads.Owner(frozenset(MINE), {M1})
    asked = []
    search = lambda *a: asked.append(a) or Ads()(*a)
    app = lambda a, **k: {"appCampaignSetting": {"appId": a}, **k}
    rows = [{"campaign": app("com.synth.beta3", id="79221"), "metrics": {"costMicros": "5"}},
            {"campaign": app("com.other.y", id="79222"), "metrics": {"costMicros": "5"}},
            {"campaign": app("2:com.synth.beta3", id="79223")},                      # a platform prefix: the same app
            {"campaign": {"id": "79221"}, "adGroupAd": {"ad": {"id": "1"}}},          # no app: by its campaign id
            {"campaign": {"id": "79222"}, "adGroupAd": {"ad": {"id": "2"}}},
            {"campaign": {"resourceName": "customers/%s/campaigns/79221" % MX}, "customer": {"descriptiveName": "Acct"}},
            {"changeEvent": {"campaign": "customers/%s/campaigns/79221" % MX}},
            {"changeEvent": {"campaign": "customers/%s/campaigns/79222" % MX}},
            {"changeEvent": {"changeResourceType": "CUSTOMER"}},
            {"customerClient": {"id": B1, "descriptiveName": "Acct B", "currencyCode": "USD"}},
            {"geoTargetConstant": {"id": "2356", "countryCode": "IN"}},
            {"geoTargetConstant": {"id": "2356"}, "metrics": {"costMicros": "5"}},
            {"customer": {"id": MX, "descriptiveName": "Acct", "currencyCode": "USD", "timeZone": "Asia/Calcutta",
                          "status": "ENABLED", "testAccount": False}},
            {"conversionAction": {"id": "5", "name": "Install com.other.y", "appId": "com.other.y", "type": "T",
                                  "status": "ENABLED", "category": "DOWNLOAD"}},
            {"billingSetup": {"id": "1"}}, {"accountBudget": {"id": "1"}}, {"recommendationSubscription": {"type": "X"}},
            {"customer": {"id": MX}, "metrics": {"costMicros": "5"}}, {}]
    got = o.rows(M1, "at-m1", MX, rows, search)
    assert got == [rows[0], rows[2], rows[3], {"campaign": {"resourceName": "customers/%s/campaigns/79221" % MX}}, rows[6],
                   {"customerClient": {"id": B1, "currencyCode": "USD"}}, rows[10],
                   {"customer": {"id": MX, "currencyCode": "USD", "timeZone": "Asia/Calcutta", "status": "ENABLED"}},
                   {"conversionAction": {"id": "5", "type": "T", "status": "ENABLED", "category": "DOWNLOAD"}}]
    assert asked == [(MX, M1, None, "at-m1", google_ads.Q_OWNER_CAMPS)], "the account's apps asked once, for the rows"
    assert o.rows(M1, "at-m1", N1, [{"campaign": {"id": "1"}}], search) == [], "a cancelled account: none"
    with pytest.raises(RuntimeError):                                       # any other error: the login is left out
        google_ads.Owner(frozenset(MINE), {M1}).rows(M1, "at-x", B1, [{"campaign": {"id": "1"}}], Ads())


# ── an owner line that fails: the partner's own data still comes, with a line ──────────────────────────────────────

@pytest.mark.check("C-P15")
def test_an_owner_login_failing_keeps_the_partners_own_data_with_a_line(monkeypatch, capsys):
    for fail, refuse in (({RT[M1]}, {}), ((), {(MX, "camps"): "HTTP 500: synthetic"})):
        monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})
        fake = Ads(refuse=refuse)
        _patch(monkeypatch, fake, fail=fail)
        out = google_ads.fetch_app_spend(S, START, END)
        err = capsys.readouterr().err
        assert _sum(out) == {"com.synth.beta": 1_000_000, "com.synth.beta4": 1_000_000}, (fail, refuse)
        assert out["seen"] == sorted([A1, B2]) and out["logins"]["ok"] == sorted([OWN, M2])   # M1's stores held
        assert "google ads login skipped: RuntimeError" in err.splitlines()
        assert all(x not in err for x in ("cn_", "at-", M1, MX, OWN))
        assert not any(c in (B1, MX) for c, _l, _t, k in fake.calls if k in ("spend", "inst", "d1"))
    # the owner's only line fails and the partner has none of its own: the error, without an id
    fake = Ads(refuse={(M1, "roster"): "HTTP 500: synthetic for 987-650-0900 and customers/9876500900"})
    _patch(monkeypatch, fake)
    one = dict(ONLY, google_ads_owner_logins=json.dumps([{"login_customer_id": M1, "refresh_token": RT[M1]}]))
    bad = google_ads.fetch_app_spend(one, START, END)
    assert bad["error"].startswith("MCC accounts nahi mile") and M1 not in bad["error"] and "987-650-0900" not in bad["error"]
    capsys.readouterr()


@pytest.mark.check("C-P15")
def test_a_partner_with_only_the_owners_google_ads(monkeypatch, capsys):
    fake = Ads()
    _patch(monkeypatch, fake)
    out = google_ads.fetch_app_spend(ONLY, START, END)
    assert _sum(out) == {p: 1_000_000 for p in MINE}, "both MCCs read; A1 now through the owner (no login of its own)"
    assert out["campaigns"]["com.synth.beta"][0]["via"] == "owner" and out["logins"]["all"] == sorted([M1, M2])
    assert not any(l == OWN for _c, l, _t, _k in fake.calls)
    # none of its apps in the owner's Google Ads: as with no Google Ads (the setup hint), nothing asked but the rosters
    fake = Ads()
    _patch(monkeypatch, fake)
    none = dict(ONLY, google_ads_owner_apps="com.synth.none")
    monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})
    assert google_ads.fetch_app_spend(none, START, END) is None and google_ads.fetch_campaign_accounts(none) == {}
    assert {k for _c, _l, _t, k in fake.calls} == {"roster", "camps"}
    assert "skipped" not in capsys.readouterr().err


@pytest.mark.check("C-P15")
def test_spend_errors_hide_ids_only_when_the_owner_is_read(monkeypatch, capsys):
    msg = "HTTP 500: synthetic for customer 9876500911 (987-650-0922)"
    for s, hidden in ((S, True), (OWN_S, False)):
        monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})
        fake = Ads(refuse={(a, "spend"): msg for a in (A1, B1, MX, B2)})
        _patch(monkeypatch, fake)
        out = google_ads.fetch_app_spend(s, START, END)
        assert out["error"].startswith("Spend query fail")
        assert ("9876500911" in out["error"], "987-650-0922" in out["error"]) == (not hidden, not hidden)
        assert ("…" in out["error"]) is hidden
    capsys.readouterr()


@pytest.mark.check("C-P15")
def test_a_new_owner_login_reads_the_spend_from_the_start_once(monkeypatch):
    assert google_ads.logins_new(S, {}) and google_ads.logins_new(ONLY, {"logins": [M1]})
    assert not google_ads.logins_new(S, {"logins": [OWN, M1, M2]}) and not google_ads.logins_new(ONLY, {"logins": [M1, M2]})
    assert not google_ads.logins_new(OWN_S, {}), "one login of its own, no owner: as before"


# ── the geo / archive steps ─────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-P15")
def test_geo_and_archive_steps_ask_only_the_partners_accounts_and_rows(monkeypatch):
    fake = Ads()
    _patch(monkeypatch, fake)
    ctx = gads_geo._Ctx(S, gads_geo._Run(lambda: 0.0), fake, None, lambda c: 1.0, "USD")
    assert ctx.ready() and sorted(ctx.ccy) == sorted([A1, B1, MX, B2]) and ctx.run.errors == 0
    rows = ctx.search(MX, ctx.mcc, ctx.dev, ctx.token, "SELECT campaign.id FROM geographic_view WHERE x")
    assert [r["campaign"]["id"] for r in rows] == ["79221"] and fake.calls[-1][:3] == (MX, M1, "at-m1")
    sess = gads_store.Session(S, gads_geo._Run(lambda: 0.0), fake, None, date(2026, 1, 4))
    assert sess.ready() and sess.live() == sorted([A1, B1, MX, B2])
    got = {k: gads_store.robust(sess, MX, k, frm, core, ())[0] for k, frm, core in (
        ("cust", "customer", ("customer.id", "customer.descriptive_name")), ("bill", "billing_setup", ("billing_setup.id",)),
        ("ev", "change_event", ("change_event.campaign",)), ("conv", "conversion_action", ("conversion_action.id",)))}
    assert got["cust"] == [{"customer": {"resourceName": "customers/" + MX, "id": MX, "currencyCode": "USD",
                                         "timeZone": "Asia/Calcutta", "status": "ENABLED"}}]
    assert got["bill"] == [] and [r["changeEvent"]["campaign"] for r in got["ev"]] == ["customers/%s/campaigns/79221" % MX]
    assert all("name" not in r["conversionAction"] and "appId" not in r["conversionAction"] for r in got["conv"])
    # the partner's own account: its rows as Google gives them (D16, untouched)
    assert gads_store.robust(sess, A1, "cust", "customer", ("customer.id",), ())[0][0]["customer"]["descriptiveName"] == "Acct " + A1
    assert not any(n in json.dumps([ctx.ccy, sess.accounts, got]) for n in ("Shared", "Beta Ads")), "no name needed here"


# ── the page: the Ads account's name, and the site guard ─────────────────────────────────────────────────────────────────────────

def _spend():
    camp = lambda i, acct, name, via=None: dict({"id": i, "name": "Camp " + i, "status": "ENABLED", "cost_micros": 1,
                                                 "account": acct, "account_name": name}, **({"via": via} if via else {}))
    return {"daily": {"com.synth.beta": {START: 1}, "com.synth.beta2": {START: 1}, "com.synth.lost": {START: 1}},
            "campaigns": {"com.synth.beta": [camp("71111", A1, "Acct " + A1)],
                          "com.synth.beta2": [camp("79111", B1, "Beta Ads", "owner")],
                          "com.synth.lost": [camp("79444", MX, "", "owner")]}}


@pytest.mark.check("C-P16")
def test_roas_shows_an_owner_campaigns_ads_account_by_its_name_never_its_id():
    spend = _spend()
    before = json.dumps(spend, sort_keys=True)
    cat = [{"app_id": "a1", "app_name": "Beta", "rev": 2}, {"app_id": "a2", "app_name": "Beta Two", "rev": 1}]
    r = build_roas(spend, {"a1": "com.synth.beta", "a2": "com.synth.beta2"}, cat)
    assert r["by_app"]["Beta"]["campaigns"] == spend["campaigns"]["com.synth.beta"], "the partner's own: unchanged"
    shown = lambda e: [(c["account"], c["account_name"]) for c in e["campaigns"]]
    assert shown(r["by_app"]["Beta Two"]) == [("owner-1", "Beta Ads")]
    assert shown(r["unmatched_apps"][0]) == [("owner-2", "Google Ads (no name)")], "no name set in Google Ads: said so"
    assert json.dumps(spend, sort_keys=True) == before, "the cache's campaigns keep their account (by copy)"
    assert not any(x in json.dumps(r) for x in (B1, MX, "Owner MCC"))
    # two accounts on one app stay two, even named alike (the page's "2 adwords accounts" line counts them)
    spend["campaigns"]["com.synth.beta2"].append(dict(spend["campaigns"]["com.synth.beta2"][0], id="79112", account=B2))
    two = build_roas(spend, {"a1": "com.synth.beta", "a2": "com.synth.beta2"}, cat)["by_app"]["Beta Two"]
    assert shown(two) == [("owner-2", "Beta Ads"), ("owner-1", "Beta Ads")], "B2's id sorts first"
    # no campaign with the mark (the root tenant, every build before D26): the payload exactly as before
    plain = {"daily": {"com.synth.beta": {START: 1}}, "campaigns": {"com.synth.beta": _spend()["campaigns"]["com.synth.beta"]}}
    assert build_roas(plain, {"a1": "com.synth.beta"}, cat)["by_app"]["Beta"]["campaigns"][0] is plain["campaigns"]["com.synth.beta"][0]


@pytest.mark.check("C-P16")
def test_an_id_written_in_an_ads_accounts_name_never_reaches_the_site(monkeypatch, tmp_path):
    """From Google's answers to the site: each app shows its account's name; the guard finds no id, so the build ends."""
    _patch(monkeypatch, Ads())
    ids = {"a%d" % i: p for i, p in enumerate(MINE)}
    cat = [{"app_id": a, "app_name": p, "rev": 1} for a, p in ids.items()]
    r = build_roas(google_ads.fetch_app_spend(S, START, END), ids, cat)
    assert {p: [c["account_name"] for c in r["by_app"][p]["campaigns"]] for p in MINE} == {
        "com.synth.beta": ["Acct " + A1], "com.synth.beta2": ["Beta Ads"], "com.synth.beta3": ["Shared"],
        "com.synth.beta4": ["Google Ads (no name)"]}
    site = tmp_path / "site"
    site.mkdir()
    (site / "dashboard.json").write_text(json.dumps({"roas": r}))
    assert MX in google_ads.OWNER_SEEN and google_ads.owner_leaks(str(site), r) == []
    name = lambda n: google_ads._blank({"id": MX, "name": n})["name"]
    for n in ("9876500922", "987 650 0922", "987.650.0922", "987_650_0922", "987\u2013650\u20130922", "(987-650-0922"):
        assert not any(d in name("Shared " + n) for d in ("987", "650", "0922")) and name("Shared " + n).startswith("Shared"), n
    assert name("Photos 2026-12-14 (v100) 24/7") == "Photos 2026-12-14 (v100) 24/7", "a date or a number is no id"


@pytest.mark.check("C-P16")
def test_an_app_whose_ads_stopped_long_ago_shows_its_accounts_name_too(monkeypatch):
    """This read has no campaign of the app (its ads ran before the read's window): the cached one, from before the
    names or before the account was renamed, takes the name the account has now. Google gives none: the cache's stays."""
    fake = Ads()
    _patch(monkeypatch, fake)
    c1 = google_ads.merge_spend(None, google_ads.fetch_app_spend(S, START, END), START)
    for p, old in zip(MINE[1:], (None, "Renamed since", "Old name")):
        c1["campaigns"][p][0]["account_name"] = old
    _patch(monkeypatch, lambda cid, login, dev, token, q: [] if cid != A1 and kind(q) in ("spend", "inst", "d1")
           else fake(cid, login, dev, token, q))
    f = google_ads.fetch_app_spend(S, "2026-01-02", END)
    assert set(f["campaigns"]) == {"com.synth.beta"}
    out = google_ads.merge_spend(*google_ads.owner_hold(S, c1, f, D3, "2026-01-02"), "2026-01-02", ok_till="2026-01-02")
    assert [out["campaigns"][p][0]["account_name"] for p in MINE] == ["Acct " + A1, "Beta Ads", "Shared", "Old name"]
    # the account is in the partner's own login now, the owner's line gone: its name comes raw, the id in it left out too
    monkeypatch.setitem(TREE, OWN, [OWN, A1, MX])
    f = google_ads.fetch_app_spend(OWN_S, "2026-01-02", END)
    assert google_ads.NAMES[MX] == NAME[MX]
    out = google_ads.merge_spend(*google_ads.owner_hold(OWN_S, out, f, D3, "2026-01-02"), "2026-01-02", ok_till="2026-01-02")
    assert out["campaigns"]["com.synth.beta3"][0]["account_name"] == "Shared"


@pytest.mark.check("C-P15")
def test_the_site_guard_finds_an_owner_id_in_any_file_and_fails_the_build(tmp_path, capsys):
    # every owner login from the manifest is looked for before any roster answers (review 3: a failed token or roster)
    assert google_ads.routes_for(OWN_S) is None and google_ads.OWNER_SEEN == set()
    google_ads.routes_for(S)
    assert google_ads.OWNER_SEEN == {M1, M2}
    mine = "9876500122"                              # an account another step read through the partner's own login
    google_ads.OWNER_SEEN.update({M1, B1, MX, X1, A1, mine})
    google_ads.OWN_SEEN.update({OWN, mine})
    roas = build_roas(_spend(), {"a1": "com.synth.beta"}, [{"app_id": "a1", "app_name": "Beta", "rev": 1}])
    site = tmp_path / "site"
    (site / "t").mkdir(parents=True)
    with gzip.open(site / "dashboard.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"roas": roas, "n": [98765009331, 19876500911]}, f)       # longer digit runs are no id
    (site / "index.html").write_text('<p>"%s" %s</p>' % (mine, A1))      # the partner's own accounts
    # an owner account's NAME is no leak: the page shows the one that runs the partner's app (the test above)
    (site / "t" / "own.json").write_text(json.dumps({"account_name": "Acct B", "label": "Café Ads"}, ensure_ascii=False))
    assert google_ads.owner_leaks(str(site), roas) == [], "A1 is the partner's own (its campaign carries it)"
    assert build_static._owner_guard_step(str(site), roas) is None and capsys.readouterr().err == ""
    for name, body in (("t/a.json", '{"x": "%s"}' % X1), ("t/b.txt", "acct 987-650-0911 ok"),
                       ("t/c.json", '"customers/%s/campaigns/1"' % MX), ("t/d.json.gz", None),
                       ("t/e.html", "<b>%s</b>" % M1), ("t/f.json", '{"n": [%s]}' % B1), ("t/g.txt", "id=%sx" % MX)):
        p = site / name
        if body is None:
            with gzip.open(p, "wt", encoding="utf-8") as f:
                f.write('{"login": "%s"}' % M1)
        else:
            p.write_text(body)
        assert google_ads.owner_leaks(str(site), roas) == [name], name
        with pytest.raises(RuntimeError):
            build_static._owner_guard_step(str(site), roas)
        err = capsys.readouterr().err
        assert health.SKIP.search(err).groups() == ("owner mcc guard", "LeakFound") and name in err
        assert all(i not in err for i in (M1, B1, MX, X1))
        p.unlink()
    (site / "t" / "e.json.gz").write_bytes(b"not gzip " + ('"%s"' % B1).encode())   # not gzip: read as it is
    assert google_ads.owner_leaks(str(site), roas) == ["t/e.json.gz"]
    (site / "t" / "e.json.gz").unlink()
    # a match across two of the guard's pieces (4 MiB) is still seen: bare and dashed
    for body in ("x" * ((1 << 22) - 5) + '"%s"' % X1, "x" * ((1 << 22) - 6) + "987-650-0933"):
        (site / "t" / "k.json").write_text(body)
        assert google_ads.owner_leaks(str(site), roas) == ["t/k.json"]
    (site / "t" / "k.json").unlink()
    # no owner line read in this process (the root tenant, a partner without it): nothing is scanned
    google_ads.OWNER_SEEN.clear()
    assert google_ads.owner_leaks(str(site), roas) == []
    # the build runs the guard on the finished site: after the deploy guard, its last word on the site
    src = inspect.getsource(build_static.build)
    assert src.index('_owner_guard_step(out_dir, dashboard.get("roas"))') > src.index("_deploy_guard_step(out_dir, guard_prev)")


# ── every other build: exactly as before ────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-P15", "C-P5", "C-G1")
def test_builds_without_the_owners_lines_ask_and_return_exactly_what_they_did(monkeypatch):
    """The root tenant (no partner build), a partner whose manifest gave no owner line, or no app: the same calls in the
    same order and the same answers as without the D26 settings."""
    root = dict(OWN_S, partner_build=False, google_ads_dev_token="dev-x")
    cases = ((root, dict(root, google_ads_owner_logins=OWNER, google_ads_owner_apps=",".join(MINE))),
             (OWN_S, dict(OWN_S, google_ads_owner_logins="[]", google_ads_owner_apps=",".join(MINE))),
             (OWN_S, dict(OWN_S, google_ads_owner_logins=OWNER, google_ads_owner_apps="")))
    now = datetime.now(timezone.utc)
    for plain, extra in cases:
        runs = []
        for s in (plain, extra):
            monkeypatch.setattr(google_ads, "_OWNER_CAMPS", {})
            fake = Ads()
            _patch(monkeypatch, fake)
            spend = google_ads.fetch_app_spend(s, START, END, now=now)
            cmap = google_ads.fetch_campaign_accounts(s)
            ctx = gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), fake, None, lambda c: 1.0, "USD")
            sess = gads_store.Session(s, gads_geo._Run(lambda: 0.0), fake, None, date(2026, 1, 4))
            ok = (ctx.ready(), sess.ready())
            assert ctx.routes is None and sess.routes is None and not google_ads.owner_on(s)
            runs.append(json.dumps([spend, cmap, ok, ctx.ccy, sess.accounts, fake.calls, google_ads.logins_new(s, {})],
                                   sort_keys=True, default=str))
        assert runs[0] == runs[1]
        assert google_ads.OWNER_SEEN == set()
        assert not os.path.exists(os.environ["GADS_OWNER_CACHE"]), "no owner cache file either"
