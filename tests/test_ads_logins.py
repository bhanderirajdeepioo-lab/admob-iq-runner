"""D16 (plan check C-P5): a partner build reads EVERY matching Google Ads login of its manifest (GOOGLE_ADS_LOGINS) —
each account through the first login that lists it, an account under two logins asked and counted once, a failing
login left out with a health line — while a build with one login (the root tenant's, or a partner's) asks exactly
what it asked before. All ids, tokens and packages are synthetic."""

import json
import threading
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq import health
from admob_iq.fetch import gads_geo, gads_store, google_ads

L1, L2 = "9876500101", "9876500202"                      # two logins (two Gmails), both managers
A1, SH, A3 = "9876500111", "9876500122", "9876500133"    # A1 under L1 only, SH under both, A3 under L2 only
STORE = {A1: "com.synth.one", SH: "com.synth.shared", A3: "com.synth.three"}
TOKENS = {"cn_RT1AAAAAAAAAAAAA": "at-one", "cn_RT2BBBBBBBBBBBBB": "at-two"}
LOGIN_TOKEN = {L1: "at-one", L2: "at-two"}
REACH = {L1: [L1, A1, SH], L2: [L2, SH, A3]}
START, END = "2026-01-01", "2026-01-03"
PARTNER = {"partner_build": True, "google_ads_dev_token": None, "google_ads_login_customer_id": L1,
           "google_ads_refresh_token": "cn_RT1AAAAAAAAAAAAA", "google_client_id": "helsy-runner",
           "google_client_secret": "MK_TICKET_q.sig"}
TWO = json.dumps([{"login_customer_id": L1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"},
                  {"login_customer_id": L2, "refresh_token": "cn_RT2BBBBBBBBBBBBB"}])


def kind(q):
    if "FROM customer_client" in q:
        return "roster"
    if "conversion_lag_bucket" in q:
        return "d1"
    if "biddable_app_install_conversions" in q:
        return "inst"
    if "metrics.cost_micros" in q:
        return "spend"
    return "other"


class Ads:
    """Two logins as Google answers them: a customer is reachable only through a login whose tree holds it, with that
    login's own token (else HTTP 403, as Google); each account has one app campaign costing 1.00 on START."""

    def __init__(self, reach=REACH, managers=tuple(REACH), tokens=LOGIN_TOKEN, refuse=None, stores=STORE, d1=None):
        self.reach, self.managers, self.tokens, self.refuse = reach, managers, tokens, refuse or {}
        self.stores, self.d1 = stores, d1 or {}           # d1: {account: its day-1 (D0) value on START}
        self.calls, self.lock = [], threading.Lock()

    def __call__(self, customer_id, login, dev, token, query):
        with self.lock:
            self.calls.append((customer_id, login, token, kind(query)))
        if (customer_id, kind(query)) in self.refuse:                  # a set answer, e.g. a 429 or a 500
            raise RuntimeError(self.refuse[(customer_id, kind(query))])
        if token != self.tokens.get(login) or customer_id not in self.reach.get(login, ()):
            raise RuntimeError("HTTP 403: authorizationError=USER_PERMISSION_DENIED — synthetic")
        k = kind(query)
        if k == "roster":
            return [{"customerClient": {"id": c, "manager": c in self.managers, "currencyCode": "USD",
                                        "descriptiveName": "Demo " + c, "timeZone": "Asia/Calcutta", "status": "ENABLED"}}
                    for c in self.reach[login]]
        if k == "spend":
            return [{"campaign": {"id": "7" + customer_id[-4:], "name": "Demo", "status": "ENABLED",
                                  "appCampaignSetting": {"appId": self.stores[customer_id]}},
                     "metrics": {"costMicros": "1000000"}, "segments": {"date": START}}]
        if k == "d1" and customer_id in self.d1:
            return [{"campaign": {"id": "7" + customer_id[-4:], "appCampaignSetting": {"appId": self.stores[customer_id]}},
                     "metrics": {"conversionsValue": self.d1[customer_id]},
                     "segments": {"date": START, "conversionLagBucket": "LESS_THAN_ONE_DAY"}}]
        if query.startswith("SELECT campaign.id FROM campaign"):
            return [{"campaign": {"id": "7" + customer_id[-4:]}}]
        return []

    def asked(self, k):
        return sorted((c, l, t) for c, l, t, kk in self.calls if kk == k)


def _patch(monkeypatch, fake, fail=(), tokens=TOKENS, asked=None):
    def tok(cid, csec, rt):
        if asked is not None:
            asked.append(rt)
        if rt in fail:
            raise RuntimeError("synthetic token failure")
        return tokens[rt]
    monkeypatch.setattr(google_ads, "_access_token", tok)
    monkeypatch.setattr(google_ads, "_search", fake)


# ── the manifest list → logins ───────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-P5")
def test_ads_logins_parse_and_guard(capsys):
    s = {"google_ads_logins": json.dumps([{"login_customer_id": "987-650-0101", "refresh_token": "cn_RT1AAAAAAAAAAAAA"},
                                          {"login_customer_id": L2, "refresh_token": "cn_RT2BBBBBBBBBBBBB"},
                                          {"login_customer_id": L1, "refresh_token": "cn_OTHERCCCCCCCCCC"}])}
    assert google_ads.ads_logins(s) == [(L1, "cn_RT1AAAAAAAAAAAAA"), (L2, "cn_RT2BBBBBBBBBBBBB")]   # dashes off, id once
    assert capsys.readouterr().err == ""
    assert google_ads.ads_logins({}) == [] and google_ads.ads_logins({"google_ads_logins": "[]"}) == []
    assert capsys.readouterr().err == ""
    for raw, typ in (("{nope", "JSONDecodeError"), ('{"a": 1}', "ValueError"),
                     (json.dumps([{"login_customer_id": "x1", "refresh_token": "cn_RT1AAAAAAAAAAAAA"}]), "ValueError"),
                     (json.dumps([{"login_customer_id": L1, "refresh_token": ""}, "cn_x"]), "ValueError")):
        assert google_ads.ads_logins({"google_ads_logins": raw}) == []
        line = capsys.readouterr().err.strip()
        assert line == "google ads logins skipped: %s" % typ and health.SKIP.search(line).groups() == ("google ads logins", typ)
        assert "cn_" not in line and L1 not in line
    # 2+ → Routes; 0 or 1 → None (the one-login code, untouched)
    assert google_ads.routes_for(dict(PARTNER, google_ads_logins=TWO)) is not None
    one = json.dumps([{"login_customer_id": L1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"}])
    assert google_ads.routes_for(PARTNER) is None and google_ads.routes_for(dict(PARTNER, google_ads_logins=one)) is None


@pytest.mark.check("C-P5")
def test_routes_roster_lists_each_account_once_and_routes_it_through_its_own_login(capsys):
    got = []
    r = google_ads.Routes([(L1, "rt-1"), (A3, "rt-3"), (L2, "rt-2"), (SH, "rt-sh")], lambda rt: got.append(rt) or "at-" + rt)
    tree = {L1: [L1, A1, SH], L2: [L2, SH, A3], A3: [A3], SH: [SH]}
    out = r.roster(lambda login, tok: [{"id": c} for c in tree[login]], lambda it: it["id"])
    assert [it["id"] for it in out] == [L1, A1, SH, A3, L2]
    assert got == ["rt-1", "rt-3", "rt-2"], "a login an earlier one lists (SH) is not read"
    assert r.by[SH] == (L1, "at-rt-1") and r.by[A3] == (A3, "at-rt-3") and r.first == (L1, "at-rt-1")
    seen = []
    routed = r.wrap(lambda *a, **kw: seen.append((a, kw)))
    routed(SH, "x", "dev", "tok", "Q", 5, k=1)
    routed("9876500999", "x", "dev", "tok", "Q")                       # a customer no roster listed: as asked
    assert seen == [((SH, L1, "dev", "at-rt-1", "Q", 5), {"k": 1}), (("9876500999", "x", "dev", "tok", "Q"), {})]
    assert capsys.readouterr().err == ""


@pytest.mark.check("C-P5")
def test_routes_one_login_failing_is_left_out_with_a_line_and_none_answering_raises(capsys):
    class Stop(Exception):
        pass

    def tok(rt):
        if rt == "rt-1":
            raise RuntimeError("synthetic")
        return "at-" + rt

    def ask(login, t):
        if login == L2:
            raise RuntimeError("HTTP 403: synthetic")
        return [{"id": login}]
    r = google_ads.Routes([(L1, "rt-1"), (L2, "rt-2"), (A3, "rt-3")], tok)
    assert [it["id"] for it in r.roster(ask, lambda it: it["id"])] == [A3] and r.first == (A3, "at-rt-3")
    assert [(login, st) for login, st, _e in r.skips] == [(L1, "token"), (L2, "roster")]
    err = capsys.readouterr().err
    assert err.splitlines() == ["google ads login skipped: RuntimeError"] * 2
    assert health.SKIP.search(err).groups() == ("google ads login", "RuntimeError")
    assert all(x not in err for x in ("rt-", "at-", L1, L2, A3))
    with pytest.raises(RuntimeError):
        google_ads.Routes([(L1, "rt-1"), (L2, "rt-2")], tok).roster(ask, lambda it: it["id"])
    with pytest.raises(Stop):                                         # a step's stop ends the roster at once
        google_ads.Routes([(L1, "rt-2"), (L2, "rt-3")], tok).roster(
            lambda login, t: (_ for _ in ()).throw(Stop()), lambda it: it["id"], fatal=lambda e: isinstance(e, Stop))
    capsys.readouterr()


# ── the spend fetch, the campaign roster, the geo / archive steps ────────────────────────────────────────────────────

@pytest.mark.check("C-P5")
def test_spend_fetch_reads_every_login_and_counts_a_shared_account_once(monkeypatch, capsys):
    fake = Ads()
    _patch(monkeypatch, fake)
    out = google_ads.fetch_app_spend(dict(PARTNER, google_ads_logins=TWO), START, END)
    assert "error" not in out and not out.get("failed")
    assert out["logins"] == {"all": [L1, L2], "ok": [L1, L2], "by": {L1: [A1, SH], L2: [A3]}} and "seen" not in out
    assert {sid: sum(dd.values()) for sid, dd in out["daily"].items()} == {STORE[A1]: 1_000_000, STORE[SH]: 1_000_000,
                                                                            STORE[A3]: 1_000_000}
    assert fake.asked("spend") == [(A1, L1, "at-one"), (SH, L1, "at-one"), (A3, L2, "at-two")]
    assert fake.asked("inst") == fake.asked("spend") == fake.asked("d1")
    assert not any(c in (L1, L2) for c, _l, _t, k in fake.calls if k != "roster"), "a login itself is no account"
    assert "skipped" not in capsys.readouterr().err
    cmap = google_ads.fetch_campaign_accounts(dict(PARTNER, google_ads_logins=TWO))
    assert sorted(v["account"] for v in cmap.values()) == sorted([A1, SH, A3])
    assert sorted((c, l, t) for c, l, t, k in fake.calls if k == "other") == [(A1, L1, "at-one"), (SH, L1, "at-one"),
                                                                               (A3, L2, "at-two")]


@pytest.mark.check("C-P5")
def test_spend_fetch_one_login_failing_keeps_the_others_data_and_names_it(monkeypatch, capsys):
    fake = Ads()
    _patch(monkeypatch, fake, fail={"cn_RT1AAAAAAAAAAAAA"})
    try:
        out = google_ads.fetch_app_spend(dict(PARTNER, google_ads_logins=TWO), START, END)
    finally:
        err = capsys.readouterr().err
    assert set(out["daily"]) == {STORE[SH], STORE[A3]} and fake.asked("spend") == [(SH, L2, "at-two"), (A3, L2, "at-two")]
    assert out["seen"] == sorted([SH, A3]) and out["logins"] == {"all": [L1, L2], "ok": [L2], "by": {L1: [], L2: [SH, A3]}}   # L1 left out
    assert "google ads login skipped: RuntimeError" in err.splitlines()
    assert all(x not in err for x in ("cn_RT", "at-one", "at-two"))
    # no login's token answers: the one login's own answer (OAuth fail), never a roster complaint
    fake2 = Ads()
    _patch(monkeypatch, fake2, fail=set(TOKENS))
    bad = google_ads.fetch_app_spend(dict(PARTNER, google_ads_logins=TWO), START, END)
    assert bad["error"].startswith("OAuth fail") and fake2.calls == []
    assert "google ads spend skipped: RuntimeError" in capsys.readouterr().err.splitlines()
    # tokens fine, no roster answers: the roster's own answer
    fake3 = Ads(refuse={(L1, "roster"): "HTTP 500: synthetic", (L2, "roster"): "HTTP 500: synthetic"})
    _patch(monkeypatch, fake3)
    assert google_ads.fetch_app_spend(dict(PARTNER, google_ads_logins=TWO), START, END)["error"].startswith(
        "MCC accounts nahi mile")
    capsys.readouterr()


@pytest.mark.check("C-P5")
def test_geo_and_archive_steps_read_every_login_and_route_each_account(monkeypatch):
    fake = Ads()
    _patch(monkeypatch, fake)
    s = dict(PARTNER, google_ads_logins=TWO)
    ctx = gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), fake, None, lambda c: 1.0, "USD")
    assert ctx.ready() and sorted(ctx.ccy) == sorted([A1, SH, A3]) and (ctx.mcc, ctx.token) == (L1, "at-one")
    for acct, want in ((A1, (L1, "at-one")), (SH, (L1, "at-one")), (A3, (L2, "at-two"))):
        ctx.search(acct, ctx.mcc, ctx.dev, ctx.token, "SELECT campaign.id FROM campaign")
        assert fake.calls[-1][:3] == (acct,) + want
    sess = gads_store.Session(s, gads_geo._Run(lambda: 0.0), fake, None, date(2026, 1, 4))
    assert sess.ready() and sess.live() == sorted([A1, SH, A3]) and (sess.mcc, sess.token) == (L1, "at-one")
    rows, _used = gads_store.robust(sess, A3, "probe", "campaign", ("campaign.id",), ())
    assert rows and fake.calls[-1][:3] == (A3, L2, "at-two")
    assert sess.run.errors == 0 and ctx.run.errors == 0
    # a login answering 403 (no access / disabled): left out like a disabled account, counted once, the step goes on
    fake2 = Ads(refuse={(L2, "roster"): "HTTP 403: authorizationError=USER_PERMISSION_DENIED — synthetic"})
    _patch(monkeypatch, fake2)
    ctx2 = gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), fake2, None, lambda c: 1.0, "USD")
    assert ctx2.ready() and sorted(ctx2.ccy) == sorted([A1, SH]) and ctx2.run.errors == 1


@pytest.mark.check("C-P5")
def test_geo_and_archive_steps_wait_when_a_login_fails_for_a_passing_reason(monkeypatch, capsys):
    """A login left out for its token or an error but a 403 is not gone: the step waits for the next build (as when the
    one login fails) instead of taking its accounts' days for lost. A quota error stops at once: no login left out for
    it, no red line, nothing asked after it."""
    s = dict(PARTNER, google_ads_logins=TWO)
    cases = (("token", {"cn_RT2BBBBBBBBBBBBB"}, {}, None, True),
             ("500", (), {(L2, "roster"): "HTTP 500: synthetic"}, None, True),
             ("quota", (), {(L1, "roster"): "HTTP 429: RESOURCE_EXHAUSTED synthetic"}, "quota", False))
    for name, fail, refuse, stop, line in cases:
        for make in (lambda f: gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), f, None, lambda c: 1.0, "USD"),
                     lambda f: gads_store.Session(s, gads_geo._Run(lambda: 0.0), f, None, date(2026, 1, 4))):
            fake = Ads(refuse=refuse)
            _patch(monkeypatch, fake, fail=fail)
            ctx = make(fake)
            assert not ctx.ready() and ctx.run.errors == 1 and ctx.run.stop == stop, name
            assert ("google ads login skipped" in capsys.readouterr().err) is line, name
            if name == "quota":
                assert [c for c, _l, _t, _k in fake.calls] == [L1], "nothing asked after a quota error"


@pytest.mark.check("C-P5")
def test_a_login_left_out_holds_its_accounts_stores_and_their_d0_waits(monkeypatch, capsys):
    """L2's token fails: A3 (only under L2) is not asked. Its store keeps the cached days and campaigns, gets held_till,
    its D0 is not fixed (it waits for A3) — never a silent $0 or a D0 fixed without A3 — while the other stores go on
    and fix theirs. L2 back: nothing held, A3's store fixed."""
    s = dict(PARTNER, google_ads_logins=TWO)
    _patch(monkeypatch, Ads())
    first = google_ads.fetch_app_spend(s, START, END, now=datetime(2026, 1, 1, 20, tzinfo=timezone.utc))
    cache = google_ads.merge_spend(None, first, START)
    assert cache["logins"] == [L1, L2] and (cache.get("d1_fixed_till") or "") < START and "seen" not in cache
    _patch(monkeypatch, Ads(), fail={"cn_RT2BBBBBBBBBBBBB"})
    fresh = google_ads.fetch_app_spend(s, START, END, now=datetime(2026, 1, 6, 12, tzinfo=timezone.utc))
    assert fresh["seen"] == sorted([A1, SH]) and fresh["logins"]["ok"] == [L1] and STORE[A3] not in fresh["daily"]
    out = google_ads.merge_spend(json.loads(json.dumps(cache)), fresh, START, ok_till="2026-01-05")
    assert out["held_till"] == {STORE[A3]: "2026-01-05"}
    assert out["daily"][STORE[A3]] == cache["daily"][STORE[A3]] and out["campaigns"][STORE[A3]] == cache["campaigns"][STORE[A3]]
    assert out["d1_fixed_till"] >= START and out["convval_day1"].get(STORE[A1]) == {START: 0.0}
    assert STORE[A3] not in out["convval_day1"] and out["d1_open"][STORE[A3]] == {"days": [START], "wait": [A3]}
    assert out["logins"] == [L1, L2] and "seen" not in out          # L2 keeps its place: not new when back
    assert STORE[A3] not in (out.get("convval_d0day") or {})          # no install-day number without A3 either
    _patch(monkeypatch, Ads())
    back = google_ads.fetch_app_spend(s, START, END, now=datetime(2026, 1, 7, 12, tzinfo=timezone.utc))
    out2 = google_ads.merge_spend(json.loads(json.dumps(out)), back, START, ok_till="2026-01-06")
    assert "held_till" not in out2 and out2["convval_day1"][STORE[A3]] == {START: 0.0}
    assert STORE[A3] not in (out2.get("d1_open") or {}) and out2["logins"] == [L1, L2]
    capsys.readouterr()


@pytest.mark.check("C-P5")
def test_a_cancelled_login_is_left_out_as_gone_not_held(monkeypatch, capsys):
    """A login answering 403 CUSTOMER_NOT_ENABLED (a cancelled account) is gone, as a cancelled account under an MCC
    is: nothing held (a hold would never end) and the login stays in "logins" (no read from the start every build)."""
    fake = Ads(refuse={(L2, "roster"): "HTTP 403: authorizationError=CUSTOMER_NOT_ENABLED — synthetic"})
    _patch(monkeypatch, fake)
    fresh = google_ads.fetch_app_spend(dict(PARTNER, google_ads_logins=TWO), START, END)
    assert "seen" not in fresh and fresh["logins"]["ok"] == [L1, L2] and set(fresh["daily"]) == {STORE[A1], STORE[SH]}
    assert "google ads login skipped: RuntimeError" in capsys.readouterr().err.splitlines()


@pytest.mark.check("C-P5")
def test_a_login_new_to_the_spend_cache_is_read_from_the_start_once(monkeypatch, capsys):
    """build_static reads the spend from the start when logins_new: a login the cache's "logins" lacks (connected
    later, or never answered yet) — once it answered, never again; a one-login build never."""
    s = dict(PARTNER, google_ads_logins=TWO)
    one = dict(PARTNER, google_ads_logins=json.dumps([{"login_customer_id": L1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"}]))
    assert not google_ads.logins_new(PARTNER, None) and not google_ads.logins_new(one, {})
    assert google_ads.logins_new(s, None) and google_ads.logins_new(s, {"daily": {}})       # a one-login build's cache
    assert google_ads.logins_new(s, {"logins": [L1]}) and not google_ads.logins_new(s, {"logins": [L2, L1, A3]})
    for odd in ("9876500101", 7, {"a": 1}, [None, 7]):                    # a hand-edited value: none (never raises)
        assert google_ads.logins_new(s, {"logins": odd}) and google_ads._logins_kept({"logins": odd}, {}) == []
    def build(settings, cache):                       # build_static's read + merge (the window aside)
        return google_ads.merge_spend(cache, google_ads.fetch_app_spend(settings, START, END), START)
    _patch(monkeypatch, Ads(), fail={"cn_RT2BBBBBBBBBBBBB"})
    cache = build(s, None)
    assert cache["logins"] == [L1] and google_ads.logins_new(s, cache)
    cache = build(s, cache)
    assert cache["logins"] == [L1] and google_ads.logins_new(s, cache)                      # still not read: still new
    _patch(monkeypatch, Ads())
    cache = build(s, cache)
    assert cache["logins"] == [L1, L2] and not google_ads.logins_new(s, cache)
    # a login gone from the manifest leaves "logins" (re-added later, it is read from the start again)
    _patch(monkeypatch, Ads(reach=dict(REACH, **{A3: [A3]}), tokens=dict(LOGIN_TOKEN, **{A3: "at-one"})))
    s3 = dict(PARTNER, google_ads_logins=json.dumps([{"login_customer_id": L1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"},
                                                     {"login_customer_id": A3, "refresh_token": "cn_RT1AAAAAAAAAAAAA"}]))
    cache = build(s3, cache)
    assert cache["logins"] == sorted([L1, A3]) and google_ads.logins_new(s, cache)
    src = open(google_ads.__file__.replace("fetch/google_ads.py", "build_static.py"), encoding="utf-8").read()
    assert "elif logins_new(s, cached_spend):" in src                     # the build's one use (its refetch start)
    capsys.readouterr()


@pytest.mark.check("C-P5")
def test_a_new_login_counts_only_once_all_its_accounts_answered(monkeypatch, capsys):
    """The read from the start for a login new to the cache: one of ITS accounts failing (cost, installs or day-1) leaves
    the login out of "logins", so the next build reads from the start again (never only the last 90 days, which would
    lose its older days for good). An account of a login the cache holds failing does not make that login new again."""
    s = dict(PARTNER, google_ads_logins=TWO)
    def kept(cached, q, acct):
        _patch(monkeypatch, Ads(refuse={(acct, q): "HTTP 500: synthetic"}))
        return google_ads._logins_kept(cached, google_ads.fetch_app_spend(s, START, END))
    for q in ("spend", "inst", "d1"):
        assert kept({"logins": [L1]}, q, A3) == [L1] and google_ads.logins_new(s, {"logins": [L1]}), q   # still new
        assert kept({"logins": [L1]}, q, A1) == [L1, L2], q             # L1's account failing: L2 counts, L1 stays
        assert kept({"logins": [L1, L2]}, q, A3) == [L1, L2], q         # held, not new again
    _patch(monkeypatch, Ads(refuse={(A3, "d1"): "HTTP 500: synthetic"}))
    first = google_ads.merge_spend(None, google_ads.fetch_app_spend(s, START, END), START)   # a first run: the same
    assert first["logins"] == [L1] and google_ads.logins_new(s, first)
    capsys.readouterr()


@pytest.mark.check("C-P5")
def test_a_login_another_login_lists_is_not_read_again_nor_left_out(monkeypatch, capsys):
    """A sub-MCC login under another login's MCC is listed by that roster: not read again (no token or roster call for
    it, so no false red line even when its token is dead). A login whose token fails but a later login's roster lists
    it is not left out: its accounts were read through that login — no red line, no hold, and it counts as read."""
    SUB, RT3 = "9876500144", "cn_RT3CCCCCCCCCCCCC"
    toks = dict(TOKENS, **{RT3: "at-sub"})
    fake = Ads(reach={L1: [L1, SUB, A1, SH], SUB: [SUB, A1], L2: [L2, SH, A3]}, managers=(L1, SUB, L2),
               tokens=dict(LOGIN_TOKEN, **{SUB: "at-sub"}))
    asked = []
    _patch(monkeypatch, fake, fail={RT3}, tokens=toks, asked=asked)
    s = dict(PARTNER, google_ads_logins=json.dumps([{"login_customer_id": L1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"},
                                                    {"login_customer_id": SUB, "refresh_token": RT3},
                                                    {"login_customer_id": L2, "refresh_token": "cn_RT2BBBBBBBBBBBBB"}]))
    out = google_ads.fetch_app_spend(s, START, END)
    assert RT3 not in asked and not any(l == SUB for _c, l, _t, _k in fake.calls)
    assert "seen" not in out and out["logins"]["ok"] == sorted([L1, SUB, L2]) and set(out["daily"]) == set(STORE.values())
    ctx = gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), fake, None, lambda c: 1.0, "USD")
    assert ctx.ready() and sorted(ctx.ccy) == sorted([A1, SH, A3]) and ctx.run.errors == 0
    assert "skipped" not in capsys.readouterr().err
    # a direct account's login whose token fails, listed later by L2's roster
    fake2 = Ads()
    _patch(monkeypatch, fake2, fail={RT3}, tokens=toks)
    s2 = dict(PARTNER, google_ads_logins=json.dumps([{"login_customer_id": A3, "refresh_token": RT3},
                                                     {"login_customer_id": L2, "refresh_token": "cn_RT2BBBBBBBBBBBBB"}]))
    out2 = google_ads.fetch_app_spend(s2, START, END)
    assert "seen" not in out2 and out2["logins"]["ok"] == sorted([A3, L2]) and (A3, L2, "at-two") in fake2.asked("spend")
    assert "skipped" not in capsys.readouterr().err


@pytest.mark.check("C-P5")
def test_a_first_run_with_a_login_left_out_fixes_no_d0(monkeypatch, capsys):
    """No cache yet and a login left out: the stores it shares are unknown, so this read fixes no D0 date and takes no
    install-day number (an unread account's rule) — the next complete read does."""
    s, clock = dict(PARTNER, google_ads_logins=TWO), datetime(2026, 1, 1, 23, tzinfo=timezone.utc)   # on time for START
    _patch(monkeypatch, Ads())
    both = google_ads.merge_spend(None, google_ads.fetch_app_spend(s, START, END, now=clock), START)
    assert both["d1_fixed_till"] and len(both["convval_d0day"]) == 3      # the control: both logins answer
    _patch(monkeypatch, Ads(), fail={"cn_RT2BBBBBBBBBBBBB"})
    fresh = google_ads.fetch_app_spend(s, START, END, now=clock)
    assert fresh["d1_ok"] and fresh["seen"] == sorted([A1, SH])
    first = google_ads.merge_spend(None, fresh, START)
    assert first["d1_fixed_till"] is None and first["d1_incomplete"] is True and "seen" not in first
    assert not first.get("convval_d0day")
    capsys.readouterr()


@pytest.mark.check("C-P5")
def test_one_gmail_with_two_direct_accounts_reads_both(monkeypatch, capsys):
    """One Gmail, two Google Ads accounts, no MCC: the manifest names both with the same connection (refresh token) —
    each is read through itself, and both accounts' data comes."""
    fake = Ads(reach={A1: [A1], A3: [A3]}, managers=(), tokens={A1: "at-one", A3: "at-one"})
    _patch(monkeypatch, fake)
    s = dict(PARTNER, google_ads_login_customer_id=A1, google_ads_logins=json.dumps(
        [{"login_customer_id": A1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"},
         {"login_customer_id": A3, "refresh_token": "cn_RT1AAAAAAAAAAAAA"}]))
    out = google_ads.fetch_app_spend(s, START, END)
    assert set(out["daily"]) == {STORE[A1], STORE[A3]} and out["logins"]["ok"] == [A1, A3] and "seen" not in out
    assert fake.asked("spend") == [(A1, A1, "at-one"), (A3, A3, "at-one")]
    ctx = gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), fake, None, lambda c: 1.0, "USD")
    sess = gads_store.Session(s, gads_geo._Run(lambda: 0.0), fake, None, date(2026, 1, 4))
    assert ctx.ready() and sorted(ctx.ccy) == sorted([A1, A3]) and sess.ready() and sess.live() == sorted([A1, A3])
    assert "skipped" not in capsys.readouterr().err


# ── N2: a new login's shared store has its fixed D0 fixed once more ──────────────────────────────────────────────────

@pytest.mark.check("C-P5")
def test_a_new_logins_shared_store_has_its_fixed_d0_fixed_once_more(capsys):
    """N2 (the owner's yes of 4 Dec): a store whose D0 was fixed with one account's part (A1) and that a new login's
    account (A3) also runs gets its D0 fixed once more — this read's number, both parts — by the read from the start;
    after that it is frozen again — never below the number fixed before (an account the read cannot ask, e.g.
    cancelled, keeps its part). A store no new account runs stays frozen (its late events only measured: drift); a store
    only the new account runs had no fixed D0 (fixed as usual, not counted as "once more")."""
    S, T, N, D2 = "com.synth.one", "com.synth.two", "com.synth.three", "2026-01-02"

    def camp(*accs):
        return [{"id": "7" + a[-4:], "account": a} for a in accs]
    cache = {"v": google_ads.SPEND_CACHE_V, "daily": {S: {START: 1000000, D2: 1000000}, T: {START: 1000000}},
             "campaigns": {S: camp(A1), T: camp(A1)}, "convval_day1": {S: {START: 5.0, D2: 3.0}, T: {START: 2.0}},
             "d1_fixed_till": D2}                                         # a one-login build's cache: no "logins"

    def read(d1, ok=True, logins_ok=(L1, L2)):
        return {"daily": {S: {START: 2000000, D2: 2000000}, T: {START: 1000000}, N: {START: 1000000}},
                "campaigns": {S: camp(A1, A3), T: camp(A1), N: camp(A3)}, "convval_day1": d1, "d1_ok": ok,
                "d1_final_till": D2,
                "logins": {"all": [L1, L2], "ok": list(logins_ok), "by": {L1: [A1], L2: [A3]}}}
    both = {S: {START: 9.0, D2: 7.0}, T: {START: 2.5}, N: {START: 1.0}}
    out = google_ads.merge_spend(json.loads(json.dumps(cache)), read(both), START)
    assert out["convval_day1"] == {S: {START: 9.0, D2: 7.0}, T: {START: 2.0}, N: {START: 1.0}}
    assert out["d1_drift"]["pct"] == 25.0 and out["logins"] == [L1, L2] and "d1_refix" not in out   # drift: T only
    assert "roas: D0 fixed once more for 1 stores" in capsys.readouterr().err   # S: N had no fixed D0
    low = google_ads.merge_spend(json.loads(json.dumps(cache)), read({S: {START: 0.3, D2: 9.0}, T: {START: 2.5}}), START)
    assert low["convval_day1"][S] == {START: 5.0, D2: 9.0} and "d1_refix" not in low   # never below: A1 not asked
    assert "roas: D0 fixed once more for 1 stores" in capsys.readouterr().err
    flip = google_ads.merge_spend(dict(json.loads(json.dumps(cache)), currency_src="INR"),
                                  dict(read({S: {START: 0.3, D2: 9.0}, T: {START: 2.5}}), currency_src="USD"), START)
    assert flip["convval_day1"][S] == {START: 0.3, D2: 9.0}   # the base flipped: two currencies never compare
    capsys.readouterr()
    later = google_ads.merge_spend(json.loads(json.dumps(out)), read({S: {START: 11.0, D2: 8.0}, T: {START: 2.5}}), START)
    assert later["convval_day1"] == out["convval_day1"] and "fixed once more" not in capsys.readouterr().err
    # a read that cannot fix S (incomplete): S keeps its number and waits in d1_refix; no new login counts, so the next
    # build reads from the start again — and fixes it then, though A3's campaigns are in the cache by now
    held = google_ads.merge_spend(json.loads(json.dumps(cache)), read(both, ok=False, logins_ok=(L1,)), START)
    assert held["convval_day1"][S] == {START: 5.0, D2: 3.0} and held["d1_refix"] == [S] and held["logins"] == []
    s = dict(PARTNER, google_ads_logins=TWO)
    assert google_ads.logins_new(s, held) and "· 1 wait" in capsys.readouterr().err
    again = google_ads.merge_spend(json.loads(json.dumps(held)), read(both), START)
    assert again["convval_day1"] == out["convval_day1"] and "d1_refix" not in again and again["logins"] == [L1, L2]
    assert not google_ads.logins_new(s, again)
    for odd in ("x", 7, [None, 7], {"a": 1}):                             # a hand-edited d1_refix: none (never raises)
        assert google_ads._d0_refix(dict(cache, d1_refix=odd), {"logins": {"all": [L1]}}, {}, {}) == set()


@pytest.mark.check("C-P5")
def test_a_second_gmail_running_the_same_app_refixes_its_d0_once_end_to_end(monkeypatch, capsys):
    """N2 through the fake Google: a partner on one Gmail (L1: A1 runs com.synth.one, its D0 fixed at 5.0); a second
    Gmail (L2) connects whose A3 runs the same app → the read from the start fixes that app's D0 once more with both
    parts (6.0 + 4.0: A1's late events too); the next reads keep it. A3's day-1 failing on that read: the app keeps 5.0
    and waits (d1_refix), the next build reads from the start again and fixes it then."""
    stores, s = dict(STORE, **{A3: STORE[A1]}), dict(PARTNER, google_ads_logins=TWO)

    def build(settings, cache, fake, day):
        _patch(monkeypatch, fake)
        fresh = google_ads.fetch_app_spend(settings, START, END, now=datetime(2026, 1, day, 12, tzinfo=timezone.utc))
        return google_ads.merge_spend(json.loads(json.dumps(cache)) if cache else None, fresh, START)
    one = build(PARTNER, None, Ads(stores=stores, d1={A1: 5.0}), 6)      # one login (no list): as before D16
    assert one["convval_day1"][STORE[A1]] == {START: 5.0} and one["d1_fixed_till"] >= START and "logins" not in one
    assert google_ads.logins_new(s, one)
    two = build(s, one, Ads(stores=stores, d1={A1: 6.0, A3: 4.0}), 7)
    assert two["convval_day1"][STORE[A1]] == {START: 10.0} and two["logins"] == [L1, L2] and "d1_refix" not in two
    assert two["convval_day1"][STORE[SH]] == one["convval_day1"][STORE[SH]] and not google_ads.logins_new(s, two)
    three = build(s, two, Ads(stores=stores, d1={A1: 7.0, A3: 4.0}), 8)
    assert three["convval_day1"][STORE[A1]] == {START: 10.0}                           # frozen again
    bad = build(s, one, Ads(stores=stores, d1={A1: 6.0, A3: 4.0}, refuse={(A3, "d1"): "HTTP 500: synthetic"}), 7)
    assert bad["convval_day1"][STORE[A1]] == {START: 5.0} and bad["d1_refix"] == [STORE[A1]]
    assert google_ads.logins_new(s, bad)
    after = build(s, bad, Ads(stores=stores, d1={A1: 6.0, A3: 4.0}), 8)
    assert after["convval_day1"][STORE[A1]] == {START: 10.0} and "d1_refix" not in after and after["logins"] == [L1, L2]
    # A3's installs failing: the app is held (its cost / installs are not whole) — no fix once more on any such build
    # (it would move again on each), it waits; A3 whole again: fixed once more, once
    slow = Ads(stores=stores, d1={A1: 6.0, A3: 4.0}, refuse={(A3, "inst"): "HTTP 500: synthetic"})
    held = build(s, build(s, one, slow, 7), Ads(stores=stores, d1={A1: 6.5, A3: 4.5},
                                                refuse={(A3, "inst"): "HTTP 500: synthetic"}), 8)
    assert held["convval_day1"][STORE[A1]] == {START: 5.0} and held["d1_refix"] == [STORE[A1]] and held["logins"] == []
    assert build(s, held, Ads(stores=stores, d1={A1: 6.0, A3: 4.0}), 9)["convval_day1"][STORE[A1]] == {START: 10.0}
    # A1 cancelled (403 CUSTOMER_NOT_ENABLED: gone, not asked for day-1) when L2 joins: A3's 4.0 alone never lowers
    # the 5.0 fixed with A1 — the app keeps it (A3's part is then not added: the shortcut in _merge_d0)
    gone = Ads(stores=stores, d1={A3: 4.0}, refuse={(A1, "spend"): "HTTP 403: authorizationError=CUSTOMER_NOT_ENABLED"})
    kept = build(s, one, gone, 7)
    assert kept["convval_day1"][STORE[A1]] == {START: 5.0} and "d1_refix" not in kept and kept["logins"] == [L1, L2]
    capsys.readouterr()


@pytest.mark.check("C-P5")
def test_a_read_from_the_start_for_a_new_login_never_lowers_an_older_day(capsys):
    """The read from the start for a new login (build_static logins_new → merge_spend keep_before): an account that no
    longer answers (cancelled, unlinked) is not in it, so a shared app's older days would drop to the other accounts'
    part for good — they only go up (a new account adds its part); the usual window's days are as before."""
    OLD, NEW, KB = "2025-06-01", "2026-01-01", "2025-10-04"
    cache = {"v": google_ads.SPEND_CACHE_V, "daily": {"com.synth.one": {OLD: 3000000, NEW: 3000000},
                                                      "com.synth.two": {OLD: 1000000}},
             "installs": {"com.synth.one": {OLD: 3.0, NEW: 3.0}}, "convval": {"com.synth.one": {OLD: 6.0, NEW: 6.0}},
             "campaigns": {"com.synth.one": [{"id": "71", "account": A1}]}}
    fresh = {"daily": {"com.synth.one": {OLD: 1000000, NEW: 1000000}, "com.synth.two": {OLD: 2500000}},
             "installs": {"com.synth.one": {OLD: 1.0, NEW: 1.0}}, "convval": {"com.synth.one": {OLD: 2.0, NEW: 2.0}},
             "campaigns": {"com.synth.one": [{"id": "72", "account": SH}]}, "d1_ok": True}
    out = google_ads.merge_spend(json.loads(json.dumps(cache)), json.loads(json.dumps(fresh)), OLD, keep_before=KB)
    assert out["daily"] == {"com.synth.one": {OLD: 3000000, NEW: 1000000}, "com.synth.two": {OLD: 2500000}}
    assert out["installs"]["com.synth.one"] == {OLD: 3.0, NEW: 1.0} and out["convval"]["com.synth.one"] == {OLD: 6.0, NEW: 2.0}
    plain = google_ads.merge_spend(json.loads(json.dumps(cache)), json.loads(json.dumps(fresh)), OLD)   # as before
    assert plain["daily"]["com.synth.one"] == {OLD: 1000000, NEW: 1000000}
    flip = google_ads.merge_spend(dict(json.loads(json.dumps(cache)), currency_src="INR"),
                                  dict(json.loads(json.dumps(fresh)), currency_src="USD"), OLD, keep_before=KB)
    assert flip["daily"]["com.synth.one"] == {OLD: 1000000, NEW: 1000000}   # the base flipped: this read's numbers
    assert google_ads._lower(1, 2) and not google_ads._lower(2, 1) and not google_ads._lower(None, 2)
    assert not google_ads._lower(True, 2) and not google_ads._lower("1", 2)
    src = open(google_ads.__file__.replace("fetch/google_ads.py", "build_static.py"), encoding="utf-8").read()
    assert "if cached_spend and logins_new(s, cached_spend) else None" in src and "keep_before=_keep_before)" in src
    capsys.readouterr()


# ── one login: exactly as before ─────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.check("C-P5", "C-G1")
def test_one_login_builds_ask_and_return_exactly_what_they_did(monkeypatch):
    """GOOGLE_ADS_LOGINS unset (the root tenant) or naming one login (a partner with one): the very same calls, in the
    same order, and the same answers — the one-login code is not touched by D16."""
    one = json.dumps([{"login_customer_id": L1, "refresh_token": "cn_RT1AAAAAAAAAAAAA"}])
    runs = []
    for extra in ({}, {"google_ads_logins": one}, {"google_ads_logins": "{bad"}):
        fake = Ads()
        _patch(monkeypatch, fake)
        s = dict(PARTNER, **extra)
        spend = google_ads.fetch_app_spend(s, START, END)
        cmap = google_ads.fetch_campaign_accounts(s)
        ctx = gads_geo._Ctx(s, gads_geo._Run(lambda: 0.0), fake, None, lambda c: 1.0, "USD")
        sess = gads_store.Session(s, gads_geo._Run(lambda: 0.0), fake, None, date(2026, 1, 4))
        ok = (ctx.ready(), sess.ready())
        assert ctx.routes is None and sess.routes is None
        runs.append(json.dumps([spend, cmap, ok, ctx.ccy, sess.accounts, sorted(fake.calls)], sort_keys=True, default=str))
    assert runs[0] == runs[1] == runs[2]
    assert all(l == L1 and t == "at-one" for _c, l, t, _k in json.loads(runs[0])[-1])
