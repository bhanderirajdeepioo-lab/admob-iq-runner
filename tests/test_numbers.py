"""The AdMob / Google Ads numbers on their own clock: admob_iq/numbers_pass.py, build_static.build(quick=...), google_ads.fetch_recent_spend,
.github/workflows/numbers.yml and refresh.yml's push over newer numbers. Synthetic data only."""
import copy
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq import build_static, dash_split, health, intraday_build, numbers_pass as np
from admob_iq.db import InMemoryRepo
from admob_iq.fetch import admob_version, fetcher, google_ads as ga
from admob_iq.fetch.admob_client import MockAdMobClient
from tests.test_admob_version import Fake, TODAY, live        # noqa: F401  (the fixture: a live-mode build offline)
from tests.test_partner_workflow import REFRESH, ROOT, WRANGLER, Sh, load, run_of, step

NUMBERS = ROOT / ".github" / "workflows" / "numbers.yml"
NOW = None


@pytest.fixture(autouse=True)
def _now():
    """Each test's own moment: in a whole run this file starts half an hour after it was read."""
    global NOW
    NOW = datetime.now(timezone.utc)


def ago(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat(timespec="seconds")


def gz(path, obj=None):
    if obj is None:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(obj, f)


@pytest.fixture(autouse=True)
def no_faults(monkeypatch):
    monkeypatch.setattr(health, "FAULTS", {})


# ── Google Ads: the short read gives what the whole read gives ───────────────────────────────────

T = date(2026, 1, 20)
SET = {"google_ads_dev_token": "dev-SYNTH", "google_ads_login_customer_id": "1110001111", "google_ads_refresh_token": "rt-SYNTH",
       "google_ads_client_id": "cid", "google_ads_client_secret": "cs"}


def day(n):
    return (T - timedelta(days=n)).isoformat()


class Ads:
    """An MCC: {account: {store: {date: [cost, installs, value, D0 value]}}}. As Google does, a day row comes only when a
    number the query asks for is not zero. bad: account → the errors its next requests raise."""

    def __init__(self, world, ccy=None):
        self.world, self.ccy, self.calls, self.bad, self.only = world, ccy or {}, [], {}, ""       # only: in which of its requests

    def __call__(self, cid, login, dev, token, q):
        self.calls.append((cid, q))
        if "FROM customer_client" in q:
            return [{"customerClient": {"id": a, "currencyCode": self.ccy.get(a, "USD"), "timeZone": "Etc/UTC"}} for a in self.world]
        if self.bad.get(cid) and self.only in q:
            raise RuntimeError(self.bad[cid].pop(0))
        lo, hi = re.search(r"BETWEEN '(\S+)' AND '(\S+)'", q).groups()
        out = []
        for sid, dd in self.world[cid].items():
            for d, (cost, inst, val, d0) in sorted(dd.items()):
                camp = {"id": "9" + cid[-4:], "name": "Synth", "status": "ENABLED", "appCampaignSetting": {"appId": sid}}
                m = {"costMicros": str(cost)} if "cost_micros" in q else {}
                if "biddable_app_install_conversions" in q:
                    m["biddableAppInstallConversions"] = inst
                seg = {"date": d}
                if "conversion_lag_bucket" in q:
                    m, seg = {"conversionsValue": d0}, dict(seg, conversionLagBucket="LESS_THAN_ONE_DAY")
                elif "conversions_value" in q:
                    m["conversionsValue"] = val
                if lo <= d <= hi and any(float(v) for v in m.values()):
                    out.append({"campaign": camp, "metrics": m, "segments": seg})
        return out


def world(k=1):
    """11 accounts. …10 stopped 20 days ago; …00 and …01 run one store together, …02 is billed in EUR. k: as it stands later."""
    w = {}
    for i in range(11):
        a, dd = "22200000%02d" % i, {}
        for n in range(20 if i == 10 else 0, 40):
            late = k if n < 3 else 1                       # only the last 3 days move between the two reads
            dd[day(n)] = [1000 * (i + 1) * (n + 1) * late, (i + n) % 5 * late, 0.5 * ((i + n) % 7) * late, 0.25 * ((i + n) % 3) * late]
        w[a] = {"com.synth.a%d" % max(i, 1): dd}
    return w


@pytest.fixture
def ads(monkeypatch):
    fx = {"USD": 1.0, "EUR": 1.1}.get
    monkeypatch.setattr(ga, "_access_token", lambda *a: "tok")
    monkeypatch.setattr(ga, "_fx_to_usd", fx)
    monkeypatch.setattr(ga._aggregate, "__defaults__", (fx,))
    monkeypatch.setattr(ga._aggregate_convval, "__defaults__", (None, fx))

    def use(w):
        fake = Ads(w, {"2220000002": "EUR"})
        monkeypatch.setattr(ga, "_search", fake)
        return fake
    return use


def whole(cached, at):
    """A full build's read and merge at `at`."""
    fresh = ga.fetch_app_spend(SET, day(39), T.isoformat(), now=at, base=ga.spend_base(cached))
    return ga.merge_spend(cached, fresh, day(39), ok_till=day(0))


def test_the_short_read_is_the_whole_reads_numbers(ads):
    at = datetime(T.year, T.month, T.day, 9, tzinfo=timezone.utc)
    ads(world())
    cache = whole(None, at)
    assert cache["d1_fixed_till"] == day(2)                # (of the 3 days a pass reads, one D0 is fixed and two can still move)
    fake = ads(world(3))
    before = copy.deepcopy(cache)
    quick, full = ga.fetch_recent_spend(SET, cache, T), whole(copy.deepcopy(cache), at)
    for k in ("daily", "installs", "convval", "convval_day1"):
        assert quick[k] == full[k] and quick[k] != before[k], k
    assert cache == before                                 # (the caller's cache is not changed)
    assert {k: v for k, v in quick.items() if k not in ("daily", "installs", "convval", "convval_day1")} == \
        {k: v for k, v in before.items() if k not in ("daily", "installs", "convval", "convval_day1")}
    fake.calls.clear()
    ga.fetch_recent_spend(SET, cache, T)
    assert len(fake.calls) == 1 + 2 * 10 and "2220000010" not in {a for a, _q in fake.calls}   # the one that stopped is not asked
    fake.calls.clear()
    ga.fetch_recent_spend(SET, cache, T + timedelta(days=1))                 # just after midnight no store has cost yet: all are asked
    assert len(fake.calls) == 1 + 2 * 10
    # a D0 that is fixed stays, whatever Google says later
    assert ga.fetch_recent_spend(SET, dict(cache, d1_fixed_till=day(0)), T)["convval_day1"] == before["convval_day1"]


def test_a_short_read_is_at_most_59_requests(ads):
    """From 30 busy accounts on: the 29 with the most cost, and a store that another account runs too stays whole as it was."""
    for n in (28, 29, 30, 59):
        w = {"33300000%02d" % i: {"com.synth.b%d" % i: {day(0): [5, 1, 1.0, 1.0]}} for i in range(n)}
        w["3330000000"]["com.synth.b%d" % (n - 1)] = {day(0): [5, 1, 1.0, 1.0]}              # (two accounts run the last store)
        cache = {"daily": {"com.synth.b%d" % i: {day(0): 100 - i} for i in range(n)}, "convval_day1": {"com.synth.b%d" % i: {day(0): 9} for i in range(n)},
                 "campaigns": {"com.synth.b%d" % i: [{"account": "33300000%02d" % i}] for i in range(n)}}
        cache["campaigns"]["com.synth.b%d" % (n - 1)].append({"account": "3330000000"})
        fake = ads(w)
        out = ga.fetch_recent_spend(SET, cache, T)
        assert len(fake.calls) == 1 + 2 * min(n, 29)
        for i in range(n):
            s, two = "com.synth.b%d" % i, 2 if i == n - 1 else 1
            asked = i < 29
            assert out["daily"][s] == {day(0): 5 * two if asked else 100 - i} and out["convval_day1"][s] == {day(0): 1.0 * two if asked else 9}, (n, i)


def test_an_account_that_does_not_answer_is_never_a_part_of_the_money(ads, capsys):
    ads(world())
    cache = whole(None, datetime(T.year, T.month, T.day, 9, tzinfo=timezone.utc))
    full = ads(world(3)) and ga.fetch_recent_spend(SET, cache, T)
    fake = ads(world(3))
    fake.bad = {"2220000003": ["HTTP 500: synthetic"]}                      # once: asked again
    assert ga.fetch_recent_spend(SET, cache, T) == full
    fake.bad = {"2220000003": ["HTTP 500: synthetic"] * 2}
    with pytest.raises(RuntimeError, match="1 accounts did not answer"):
        ga.fetch_recent_spend(SET, cache, T)
    fake.bad = {"2220000000": ["HTTP 500: synthetic"] * 2}                  # the full build holds its store already: as held
    out = ga.fetch_recent_spend(SET, dict(cache, held_till={"com.synth.a1": day(5)}), T)
    assert out["daily"]["com.synth.a1"] == cache["daily"]["com.synth.a1"]
    assert {s: v for s, v in out["daily"].items() if s != "com.synth.a1"} == {s: v for s, v in full["daily"].items() if s != "com.synth.a1"}
    # its D0 alone does not come: its store stays as it was, all four numbers, and the banner gets the full build's own line
    fake.bad, fake.only = {"2220000003": ["HTTP 500: synthetic"] * 2}, "conversion_lag_bucket"
    out = ga.fetch_recent_spend(SET, cache, T)
    for k in ("daily", "installs", "convval", "convval_day1"):
        assert out[k]["com.synth.a3"] == cache[k]["com.synth.a3"] != full[k]["com.synth.a3"], k
        assert {s: v for s, v in out[k].items() if s != "com.synth.a3"} == {s: v for s, v in full[k].items() if s != "com.synth.a3"}, k
    assert "google ads day-1 skipped: RuntimeError\n" in capsys.readouterr().err and "google ads day-1" in np.PARTS
    fake.only = ""
    fake.bad = {"2220000004": ["HTTP 403: CUSTOMER_NOT_ENABLED"]}           # cancelled: no rows, as in the whole read
    assert ga.fetch_recent_spend(SET, cache, T)["daily"]["com.synth.a4"] == cache["daily"]["com.synth.a4"]
    assert ga.fetch_recent_spend(dict(SET, google_ads_dev_token=None), cache, T) is None
    with pytest.raises(RuntimeError):
        ga.fetch_recent_spend(SET, None, T)


# ── a pass = the full build's own blocks and day files ───────────────────────────────────────────

# what only a full build makes: a block that is in neither list must be decided (made before build()'s `if quick:` end
# → in both; after it → here: it is as old as the full build on the page, never the reason the numbers wait)
FULL_ONLY = {"range_alerts", "has_baseline", "notify", "data_quality", "uninstall", "active", "value", "roi", "audience", "firstopen",
             "source", "nvr", "scr", "cpi", "be", "build_faults", "cty_to"}


def same(path):
    """A site file's content (a country's days in any order: the page goes by each day's index)."""
    d = gz(path) if path.endswith(".gz") else json.load(open(path))
    if path.endswith("adunit_country_daily.json.gz"):
        d["data"] = {u: {c: sorted(days) for c, days in by.items()} for u, by in d["data"].items()}
    return d


def test_a_pass_makes_the_full_builds_numbers(tmp_path, live, monkeypatch, capsys):       # noqa: F811
    live(str(tmp_path))                                    # (the second build ends the version history: a pass has none left to fill)
    when, once, point, utc = [], fetcher.run_once, intraday_build.step, lambda: datetime.now(timezone.utc)
    monkeypatch.setattr(fetcher, "run_once", lambda *a, **k: (when.append(utc()), once(*a, **k), when.append(utc()))[1])
    monkeypatch.setattr(intraday_build, "step", lambda *a: (when.append(a[3]), point(*a)))
    full, site, data = live(str(tmp_path))
    out, whole = str(tmp_path / "numbers"), str(tmp_path / "whole")
    shutil.copytree(site, whole)
    # the page and the store an hour behind: the month's version file, and two days of the ad units' countries, come from the pass
    month = sorted(n for n in os.listdir(site) if n.startswith("ver_"))[-1]
    index = month[:month.rindex("_")] + ".json.gz"
    idx = gz(os.path.join(site, index))
    gz(os.path.join(site, index), {**idx, "h": {m: h for m, h in idx["h"].items() if m not in month}})
    gz(os.path.join(site, month), {"an": "older one"})
    acd = gz(os.path.join(data, "adunit_country_daily.json.gz"))
    assert acd["dates"][-2:] == [(TODAY - timedelta(days=n)).isoformat() for n in (1, 0)]
    last = len(acd["dates"]) - 2
    gz(os.path.join(data, "adunit_country_daily.json.gz"), {**acd, "dates": acd["dates"][:last], "data": {
        u: {c: [r for r in days if r[0] < last] for c, days in by.items()} for u, by in acd["data"].items()}})
    monkeypatch.setattr(Fake, "adunit_country_report", lambda self, a, b: [       # (the mock's numbers go by the read's first day)
        r for r in MockAdMobClient(self.account_id).adunit_country_report(TODAY - timedelta(days=15), TODAY) if a <= r["report_date"] <= b],
        raising=False)
    gone = admob_version.month_path(data, next(c["app_id"] for c in full["apps_catalog"] if admob_version.file_key(c["app_id"]) in index), idx["months"][0])
    os.remove(gone)                                        # a month the store lost: the page's own stays, as in a full build
    os.makedirs(os.path.join(data, "last_full"))
    with open(os.path.join(data, "last_full", "build.json"), "w") as f:
        json.dump({"sha": "x", "key": "k1"}, f)
    stored = {p: os.path.getmtime(os.path.join(data, p)) for p in os.listdir(data) if p.endswith(".gz")}
    for heavy in ("_uninstall_step", "_backfill_mediation_unit_history"):
        monkeypatch.setattr(build_static, heavy, lambda *a, **k: pytest.fail("a pass ran " + heavy))
    capsys.readouterr()
    build_static.build(out_dir=out, data_dir=data, today=TODAY, mode="live", quick=site)
    mark, quick = json.load(open(os.path.join(out, "numbers.json"))), gz(os.path.join(out, "dashboard.json.gz"))
    assert mark["keys"] == sorted(quick) and mark["at"] == quick["generated_at"] and mark["key"] == "k1" and mark["part"] == 0
    assert [k for k in quick if k not in ("generated_at", "ecpm_intraday") and quick[k] != full.get(k)] == []
    # the eCPM "same time yesterday" point: the same totals, at the moment AdMob was read (in both, long before the full build's end)
    assert quick["ecpm_intraday"]["t"][-1][1:] == full["ecpm_intraday"]["t"][-1][1:] and quick["ecpm_intraday"]["today"] == TODAY.isoformat()
    assert len(when) == 6 and when[0] < when[2] < when[1] < when[3] < when[5] < when[4]
    assert set(full) - set(quick) <= FULL_ONLY and not set(quick) & FULL_ONLY
    assert all(same(os.path.join(out, n)) == same(os.path.join(whole, n)) for n in mark["files"])
    assert {n for n in mark["files"] if n.startswith("ver_")} == {n for n in os.listdir(whole) if n.startswith("ver_")} >= {month, index}
    assert "adunit_country_daily.json.gz" in mark["files"]
    assert "version fetch: 1 account(s), 4+0 day(s) fetched" in capsys.readouterr().err
    assert {p: os.path.getmtime(os.path.join(data, p)) for p in stored} == stored           # the history is the full build's alone
    os.remove(os.path.join(data, ".backfilled"))                       # no whole history here: never a pass that fills it
    with pytest.raises(SystemExit):
        build_static.build(out_dir=out, data_dir=data, today=TODAY, mode="live", quick=site)


def test_a_country_report_that_fails_is_counted(monkeypatch):
    def no(*a, **k):
        raise RuntimeError("no answer")
    read = lambda: fetcher.run_once([{"account_id": "A"}], InMemoryRepo(), today=T, mode="mock", rolling_days=3, country_days=3)
    assert "country_errors" not in read()
    monkeypatch.setattr(MockAdMobClient, "country_report", no)
    one = read()["country_errors"]
    monkeypatch.setattr(MockAdMobClient, "placement_country_report", no)
    assert one == 1 and read()["country_errors"] == 2


def test_two_days_of_countries_go_over_the_stored_month():
    def row(unit, d, v):
        return {"report_date": d, "account_id": unit[0], "app_id": "app-" + unit, "app_name": "App", "ad_unit_id": unit, "unit_name": "Unit",
                "country": "US", "currency_code": "USD", "ad_requests": v, "matched_requests": v, "impressions": v, "clicks": 0,
                "estimated_earnings_micros": v}

    class Client:
        truncations = ()

        def __init__(self, acct):
            self.acct = acct["account_id"]

        def adunit_country_report(self, a, b):
            yield row(self.acct + "1", a, 2)
            if self.acct == "B":
                raise RuntimeError("no answer")                # (after a row: a part of an account is none of it)
            yield row(self.acct + "1", b, 2)

    def read(today):
        repo = InMemoryRepo()
        repo.replace_adunit_country_daily([row(u, T - timedelta(days=n), 1) for u in ("A1", "B1", "gone") for n in range(3)])
        bad = fetcher.recent_adunit_country([{"account_id": "A"}, {"account_id": "B"}], repo, today, Client)
        d = repo.fetch_adunit_country_daily()
        return bad, {(u, d["dates"][r[0]][-2:]): r[1] for u, by in d["data"].items() for r in by["US"]}
    assert read(T) == (1, {("A1", "18"): 1, ("A1", "19"): 2, ("A1", "20"): 2,
                           **{(u, d): 1 for u in ("B1", "gone") for d in ("18", "19", "20")}})
    assert read(date(2026, 2, 1)) == (1, {("A1", "01"): 2})                     # the first of a month: that month alone


def test_a_google_ads_failure_in_a_pass_is_the_full_builds_own_line():
    src = (ROOT / "admob_iq" / "build_static.py").read_text()
    quick = src[src.index("fresh_spend = fetch_recent_spend("):]
    assert quick.index('print(f"google ads spend skipped:') < quick.index("fresh_spend = cached_spend") < quick.index("fetch_app_spend(")
    assert "google ads spend skipped" in (ROOT / "admob_iq" / "fetch" / "google_ads.py").read_text()


# ── laying a pass over the site ─────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def made(tmp_path_factory):
    base = tmp_path_factory.mktemp("made")
    build_static.build(out_dir=str(base / "site"), data_dir=str(base / "data"), today=date(2026, 7, 23), mode="mock")
    return base / "site"


class World:
    """The private repo (root) with a full build's site, and a pass (src)."""

    def __init__(self, tmp, made, full_at=40, at=2, key="k1", last="k1", part=0, faults=(), said=()):
        self.run, self.root, self.src, self.site = tmp / "run", tmp / "root", tmp / "src", tmp / "root" / "site"
        shutil.copytree(made, self.site)
        (self.run / "config").mkdir(parents=True)                      # (where a pass runs: the full build's config)
        (self.run / "config" / "roas_app_aliases.json").write_text("{}")
        (self.root / "data" / "last_full").mkdir(parents=True)
        if last:
            (self.root / "data" / "last_full" / "build.json").write_text(json.dumps({"sha": "x", "key": last}))
        self.full = gz(self.site / "dashboard.json.gz")
        self.full.update(generated_at=ago(full_at), roi={"heavy": 1})
        if said:
            self.full["build_faults"] = [{"kind": k, **({"steps": [{"name": n, "error": "X"} for n in v]} if k == "step" else {})} for k, v in said]
        gz(self.site / "dashboard.json.gz", self.full)
        (self.site / "bqu_gone.json.gz").write_bytes(b"old")
        self.src.mkdir()
        self.new = {"generated_at": ago(at), "kpis": {"synth": at}, "apps": self.full["apps"]}
        gz(self.src / "dashboard.json.gz", self.new)
        gz(self.src / "bqu_new.json.gz", {"n": 1})
        self.mark = {"at": self.new["generated_at"], "key": key, "keys": sorted(self.new), "files": ["bqu_new.json.gz"], "faults": list(faults),
                     "part": part}
        (self.src / "numbers.json").write_text(json.dumps(self.mark))

    def lay(self):
        here = os.getcwd()
        os.chdir(self.run)
        try:
            return np.lay(str(self.src), str(self.root))
        finally:
            os.chdir(here)

    def page(self):
        return gz(self.site / "dashboard.json.gz")


def test_a_pass_goes_over_the_site_and_nothing_else_changes(tmp_path, made):
    w = World(tmp_path, made)
    names = set(os.listdir(w.site))
    assert w.lay() == ""
    d = w.page()
    assert d == {**w.full, **w.new, "full_at": w.full["generated_at"]}
    files = {n for n in os.listdir(w.site) if not n.startswith("dashboard_")}
    assert files == ({n for n in names if not n.startswith("dashboard_")} | {"bqu_new.json.gz", "_apps.json"}) - {"bqu_gone.json.gz"}
    # every form of the dashboard says the new numbers: the sections (partners' pages, All companies) and the phone's parts
    assert gz(w.site / "sec" / "_core.json.gz")["kpis"] == {"synth": 2} and gz(w.site / "sec" / "_core.json.gz")["full_at"] == ago(40)
    new = gz(w.site / (dash_split.NEW + ".gz"))
    assert new["generated_at"] == ago(2) and new["full_at"] == ago(40)
    assert json.loads((w.root / "numbers.json").read_text()) == w.mark
    assert w.lay() == "not newer than the page"
    # a later pass keeps the full build's own time
    w.new["generated_at"] = w.mark["at"] = ago(1)
    gz(w.src / "dashboard.json.gz", w.new)
    (w.src / "numbers.json").write_text(json.dumps(w.mark))
    assert w.lay() == "" and w.page()["full_at"] == ago(40)


@pytest.mark.parametrize("kw, why", [
    (dict(last=None), "no pass yet"),
    (dict(key="k2"), "made with another build's code or config"),
    (dict(full_at=1), "not newer than the page"),
    (dict(faults=["admob account"]), "failed steps: admob account"),
    (dict(faults=["admob account", "time zones"], said=[("step", ["admob account"])]), "failed steps: time zones"),
    (dict(part=1, full_at=20), "a part of AdMob did not answer"),
    (dict(faults=["version fetch"], full_at=20), "a part of AdMob did not answer"),
    (dict(faults=["admob account", "version fetch"]), "failed steps: admob account, version fetch"),
])
def test_a_pass_that_is_not_better_changes_nothing(tmp_path, made, kw, why):
    w = World(tmp_path, made, **kw)
    before = {p: p.read_bytes() for p in w.root.rglob("*") if p.is_file()}
    assert w.lay() == why
    assert {p: p.read_bytes() for p in w.root.rglob("*") if p.is_file()} == before


def steps_of(d):
    return {x["name"] for f in d.get("build_faults") or () if f["kind"] == "step" for x in f["steps"]}


def test_the_banner_stays_true(tmp_path, made):
    """A failed step the page already names does not hold the numbers back and stays named; the two sides watch each other."""
    for i, (kw, names) in enumerate((
            (dict(faults=["admob account"], said=[("step", ["admob account", np.PASS]), ("tz", ())]), {"admob account"}),
            (dict(faults=["time zones"], said=[("tz", ())]), set()),
            (dict(part=2, full_at=31), set()),
            (dict(faults=["version files"], full_at=31), set()),
            (dict(full_at=np.FULL_STALE_MIN + 5), {np.FULL}),
            (dict(full_at=60, said=[("step", [np.FULL])]), set()))):
        (tmp_path / str(i)).mkdir()
        w = World(tmp_path / str(i), made, **kw)
        assert w.lay() == "" and steps_of(w.page()) == names, i
        assert [f for f in w.page().get("build_faults") or () if f["kind"] == "tz"] == [f for f in w.full.get("build_faults") or ()
                                                                                      if f["kind"] == "tz"]


def test_a_site_whose_parts_do_not_come_out_is_not_published(tmp_path, made, monkeypatch):
    w = World(tmp_path, made)
    monkeypatch.setattr(dash_split, "join", lambda new, pieces: {})
    with pytest.raises(RuntimeError):
        w.lay()


def test_a_file_cloudflare_would_refuse_is_not_published(tmp_path, made, monkeypatch):
    w = World(tmp_path, made)
    monkeypatch.setattr("admob_iq.deploy_guard.MAX_FILE_BYTES", max(p.stat().st_size for p in w.site.rglob("*") if p.is_file()) // 2)
    with pytest.raises(RuntimeError, match="over the size"):
        w.lay()
    assert not (w.root / "numbers.json").exists()


def test_the_full_build_says_when_the_passes_stopped(tmp_path):
    f = tmp_path / "numbers.json"
    np.check_fresh(None)                                               # (a partner's build)
    np.check_fresh(str(f))                                             # (the first build: its push writes the file)
    f.write_text(json.dumps({"at": ago(np.PASS_STALE_MIN - 2)}))
    np.check_fresh(str(f))
    assert health.FAULTS == {}
    f.write_text(json.dumps({"at": ago(np.PASS_STALE_MIN + 2)}))
    np.check_fresh(str(f))
    assert health.FAULTS == {np.PASS: "Stale"}
    assert health.NAME.fullmatch(np.PASS) and health.NAME.fullmatch(np.FULL)      # names the public log may print


def test_the_command(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(build_static, "build", lambda **k: ran.append(k))
    monkeypatch.setattr("admob_iq.stage_clock.begin", lambda **k: None)
    monkeypatch.setattr("admob_iq.stage_clock.finish", lambda *a, **k: None)
    monkeypatch.setattr(health, "watch", lambda: None)
    np.main(["build", str(tmp_path), "out"])
    assert ran == [{"out_dir": "out", "quick": os.path.join(str(tmp_path), "site")}]
    with pytest.raises(SystemExit):
        np.main(["x", "a", "b"])


# ── the workflows, run for real against a local private repo ───────────────────────────────────────

# the runner repo's build_static.py of the shell tests: the real one, its build() replaced by a page of one number
FAKE_BUILD = '''

def build(out_dir="site", data_dir="data", quick=None, **_k):
    import os
    from datetime import datetime, timezone
    if os.environ.get("SYNTH_FAIL"):
        raise RuntimeError("synthetic 12345.67 pub-1234567890")
    os.makedirs(out_dir)
    assert os.path.exists(os.path.join(quick, "dashboard.json.gz")) and open("config/app_names.json").read() == "{}"
    _shipgz(out_dir, "bqu_new.json", {"n": 1})
    numbers_pass.stamp({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kpis": {"n": os.environ["SYNTH"]}},
                       {}, out_dir, data_dir)
'''
LOG_OK = re.compile(r"numbers read in \d+ s|pushed on attempt [1-5]|push attempt [1-5] rejected — retrying on latest main"
                    r"|no full build to lay numbers over yet: nothing to do"
                    r"|::(warning|error)::[A-Za-z0-9_ ():/,.'—-]+")


class NSh(Sh):
    """The runner's checkout (cwd) with its own origin, and the private repo with a full build's site."""

    def __init__(self, tmp, made):
        super().__init__(tmp)
        self.made, self.runner = made, self.tmp / "runner.git"
        self.git("init", "-q", "--bare", "-b", "main", str(self.runner))
        self.git("-C", str(self.runner), "config", "uploadpack.allowAnySHA1InWant", "true")
        c = str(self.cwd)
        self.git("init", "-q", "-b", "main", c)
        self.git("-C", c, "remote", "add", "origin", str(self.runner))
        for d in ("admob_iq", "review_worker/src", "config"):
            if (ROOT / d).exists():
                shutil.copytree(ROOT / d, self.cwd / d, ignore=shutil.ignore_patterns("__pycache__"))
        with open(self.cwd / "admob_iq" / "build_static.py", "a") as f:
            f.write(FAKE_BUILD)
        (self.cwd / "frontend").mkdir()
        (self.cwd / "frontend" / "index.html").write_text("page")
        self.sha = self.code("one")

    def code(self, msg):
        c = str(self.cwd)
        self.git("-C", c, "add", "admob_iq", "review_worker", "config", "frontend")
        self.git("-C", c, "commit", "-q", "--allow-empty", "-m", msg)
        self.git("-C", c, "push", "-q", "origin", "HEAD:main")
        return self.git("-C", c, "rev-parse", "HEAD").decode().strip()

    def env(self, **kw):
        return super().env(**{"GITHUB_ENV": str(self.out), "PYTHONDONTWRITEBYTECODE": "1", "SYNTH": "1", "GITHUB_SHA": "",
                              "GH_TOKEN": "t", "GITHUB_REPOSITORY": "o/runner", **kw})

    def full_build(self, name, at):
        """What refresh.yml's build leaves in the job: data/, config/ (the private one over the checkout's), site/."""
        for d in ("data", "site"):
            shutil.rmtree(self.cwd / d, ignore_errors=True)
        shutil.copytree(self.made, self.cwd / "site")
        (self.cwd / "data").mkdir()
        (self.cwd / "data" / "a.json").write_text(name)
        (self.cwd / "config").mkdir(exist_ok=True)
        (self.cwd / "config" / "app_names.json").write_text("{}")
        d = gz(self.cwd / "site" / "dashboard.json.gz")
        d.update(generated_at=at, kpis={"n": name}, roi={"of": name})
        gz(self.cwd / "site" / "dashboard.json.gz", d)

    def refresh_push(self, name, at, **env):
        self.full_build(name, at)
        r = self.run(run_of(load(REFRESH), "refresh", "Push refreshed data"), **env)
        assert r.returncode == 0 and "pushed on attempt" in r.stdout, r.stdout + r.stderr
        return r

    def clone(self):
        shutil.rmtree(self.cwd / "_private", ignore_errors=True)
        r = self.run(run_of(load(NUMBERS), "numbers", "Pull the PRIVATE repo"))
        assert r.returncode == 0, r.stdout + r.stderr
        return r

    def one_pass(self, **env):
        self.out.write_text("")
        text = run_of(load(NUMBERS), "numbers", "Read the numbers").replace("/tmp/numbers.log", str(self.tmp / "numbers.log"))
        r = self.run(text.replace("sleep 5", "true"), **env)
        assert not [x for x in r.stdout.splitlines() if not LOG_OK.fullmatch(x) and not x.startswith(("stage", "#", " ", "Traceback"))
                    and "####" not in x] or env.get("SYNTH_FAIL"), r.stdout
        return r

    def page(self):
        t = {k: v for k, v in self.tree().items() if k in ("site/dashboard.json.gz", "data/a.json", "site/index.html")}
        return json.loads(gzip.decompress(t["site/dashboard.json.gz"]))

    def subjects(self):
        return self.git("-C", str(self.remote), "log", "--format=%s", "main").decode().splitlines()


@pytest.fixture
def sh(tmp_path, made):
    s = NSh(tmp_path, made)
    s.commit({"wrangler.toml": WRANGLER, "site/x": "1", "data/a.json": "0", "config/app_names.json": "{}"})
    s.clone()
    return s


def at_run(r):
    return r.stdout.splitlines()[-1] if r.stdout else ""


def test_passes_and_full_builds_side_by_side(sh):
    """The two push loops for real: the page never goes back to older numbers, and each side changes only its own part."""
    assert at_run(sh.clone()) == "no full build to lay numbers over yet: nothing to do" and "GO=1" not in sh.outputs()
    assert "newer numbers" not in sh.refresh_push("full0", ago(55)).stdout
    mark = json.loads(sh.tree()["numbers.json"])                        # (no pass yet: check_fresh counts from here)
    assert mark["key"] == "" and 0 <= np._age(mark["at"]) < 2
    assert "newer numbers: no pass yet" in sh.refresh_push("full1", ago(50)).stdout
    assert json.loads(sh.tree()["numbers.json"]) == mark and sh.page()["kpis"] == {"n": "full1"}
    sh.out.write_text("")
    sh.clone()
    assert "GO=1" in sh.outputs()
    data = {k: v for k, v in sh.tree().items() if not k.startswith("site/") and k != "numbers.json"}
    assert json.loads(data["data/last_full/build.json"])["sha"] == sh.sha and data["data/last_full/config/app_names.json"] == b"{}"
    r = sh.one_pass(SYNTH="pass1")
    assert r.returncode == 0 and at_run(r) == "pushed on attempt 1", r.stdout + r.stderr
    assert re.fullmatch(r"PUSHED=\nLAST=\d{10}\nPUSHED=1\n", sh.outputs())
    d = sh.page()
    assert d["kpis"] == {"n": "pass1"} and d["roi"] == {"of": "full1"} and d["full_at"] == ago(50)
    after = sh.tree()
    assert {k: v for k, v in after.items() if not k.startswith("site/") and k != "numbers.json"} == data       # data/ is never a pass's
    assert json.loads(after["numbers.json"])["at"] == d["generated_at"] and sh.subjects()[0].startswith("numbers 20")
    # a full build whose numbers are older than the pass's: its GA4 / tabs go in, the numbers stay the newest
    r = sh.refresh_push("full2", ago(30))
    assert "newer numbers: laid" in r.stdout
    d2 = sh.page()
    assert d2["kpis"] == {"n": "pass1"} and d2["generated_at"] == d["generated_at"] and d2["roi"] == {"of": "full2"}
    assert d2["full_at"] == ago(30) and sh.tree()["data/a.json"] == b"full2" and not (sh.cwd / "site_own").exists()
    # one whose numbers are newer than the pass's: its own
    r = sh.refresh_push("full3", (NOW + timedelta(minutes=1)).isoformat(timespec="seconds"))
    assert "newer numbers: not newer than the page" in r.stdout and sh.page()["kpis"] == {"n": "full3"} and "full_at" not in sh.page()


def test_new_code_or_config_never_meets_the_old_ones_numbers(sh):
    sh.refresh_push("full1", ago(50))
    sh.clone()
    assert at_run(sh.one_pass(SYNTH="pass1")) == "pushed on attempt 1"
    with open(sh.cwd / "admob_iq" / "build_static.py", "a") as f:
        f.write("\n# later code\n")
    new = sh.code("two")
    r = sh.refresh_push("full2", ago(30))
    assert "newer numbers: made with another build's code or config" in r.stdout
    assert sh.page()["kpis"] == {"n": "full2"} and json.loads(sh.tree()["data/last_full/build.json"])["sha"] == new
    # the next pass runs that build's own code, whatever main is by then
    with open(sh.cwd / "admob_iq" / "build_static.py", "a") as f:
        f.write("\nraise SystemExit('never run by a pass')\n")
    sh.code("three")
    r = sh.one_pass(SYNTH="pass2")
    assert at_run(r) == "pushed on attempt 1" and sh.page()["kpis"] == {"n": "pass2"}, r.stdout + r.stderr


def test_a_passs_key_is_the_code_and_the_config(tmp_path):
    work, root = tmp_path / "work", tmp_path / "root"
    for p, text in (("admob_iq/a.py", "1"), ("config/a.json", "1"), ("config/sub/b.json", "1")):
        (work / p).parent.mkdir(parents=True, exist_ok=True)
        (work / p).write_text(text)
    git = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "one"]):
        subprocess.run(git + cmd, check=True)

    def key():
        np.opened(str(work), str(root))
        return json.loads((root / "data" / "last_full" / "build.json").read_text())["key"]
    keys = [key(), key()]
    (work / "config" / "sub" / "b.json").write_text("2")
    keys.append(key())
    (work / "config" / "a.json").rename(work / "config" / "c.json")
    keys.append(key())
    assert keys[0] == keys[1] and len(set(keys)) == 3
    assert {p.name for p in (root / "data" / "last_full" / "config").rglob("*.json")} == {"b.json", "c.json"}


def test_a_push_that_lands_first_is_kept(sh):
    sh.refresh_push("full1", ago(50))
    sh.clone()
    # git push is raced once: another push lands between this pass's fetch and its own push
    real = shutil.which("git")
    (sh.tmp / "race.sh").write_text('set -e\ncd "%s"\n"%s" fetch -q origin main && "%s" reset -q --hard origin/main\necho later > site/index.html\n'
                                    '"%s" add -A && "%s" -c user.name=t -c user.email=t@e.test commit -q -m other && "%s" push -q origin HEAD:main\n'
                                    % ((sh.seed,) + (real,) * 5))
    g = sh.tmp / "shim" / "git"
    g.write_text('#!/bin/sh\ncase " $* " in *" _private push "*) [ -e "%s" ] || { : > "%s"; PATH=/usr/bin:/bin bash "%s" >/dev/null 2>&1; } ;; esac\n'
                 'exec "%s" "$@"\n' % (sh.tmp / "raced", sh.tmp / "raced", sh.tmp / "race.sh", real))
    g.chmod(0o755)
    r = sh.one_pass(SYNTH="pass1")
    assert r.returncode == 0 and "push attempt 1 rejected" in r.stdout and at_run(r) == "pushed on attempt 2", r.stdout + r.stderr
    assert sh.page()["kpis"] == {"n": "pass1"} and sh.tree()["site/index.html"] == b"later\n"


def test_a_pass_that_fails_publishes_nothing_and_its_log_has_no_numbers(sh):
    sh.refresh_push("full1", ago(50))
    sh.clone()
    before = sh.tree()
    r = sh.one_pass(SYNTH_FAIL="1")
    assert r.returncode == 1 and "::error::numbers pass failed" in r.stdout and sh.tree() == before
    assert re.fullmatch(r"PUSHED=\nLAST=\d{10}\n", sh.outputs())                      # (the next one still keeps its distance)
    assert "12345" not in r.stdout and "1234567890" not in r.stdout and "#.##" in r.stdout


def test_a_lay_that_fails_never_blocks_or_half_changes_the_full_build(sh):
    sh.refresh_push("full1", ago(50))
    sh.clone()
    assert at_run(sh.one_pass(SYNTH="pass1")) == "pushed on attempt 1"
    with open(sh.cwd / "admob_iq" / "dash_split.py", "a") as f:        # (not committed: the key stays, only the parts fail)
        f.write("\ndef write(*a, **k):\n    import glob\n    [os.remove(p) for p in glob.glob('site/dashboard_*')]\n")
    r = sh.refresh_push("full2", ago(30))
    assert "::warning::the newer numbers could not be laid over this build: its own stay" in r.stdout
    t = sh.tree()
    assert sh.page()["kpis"] == {"n": "full2"} and "full_at" not in sh.page() and t["data/a.json"] == b"full2"
    assert gzip.decompress(t["site/dashboard_new.json.gz"]) and not (sh.cwd / "site_own").exists()


# ── the workflow itself ───────────────────────────────────────────────────────────────

def test_the_numbers_job_starts_at_every_request_of_the_refresh():
    wf = load(NUMBERS)
    on = wf[True]
    assert on["workflow_run"] == {"workflows": [load(REFRESH)["name"]], "types": ["requested"], "branches": ["main"]}
    assert set(on) == {"workflow_run", "workflow_dispatch"} and wf["permissions"] == {"contents": "read", "id-token": "write"}
    assert wf["concurrency"] == {"group": "admob-iq-numbers", "cancel-in-progress": False}
    job = wf["jobs"]["numbers"]
    assert job["runs-on"] == load(REFRESH)["jobs"]["refresh"]["runs-on"] and job["if"] == "github.ref == 'refs/heads/main'"
    assert job["timeout-minutes"] == 55 and step(wf, "numbers", "Read the numbers")["timeout-minutes"] < 15


def test_fifteen_minutes_from_pass_to_pass(sh):
    """Whoever asked: 15 minutes from this job's last pass, 10 from the numbers on the page, never a wait of hours."""
    text = run_of(load(NUMBERS), "numbers", "Wait until the last pass").replace('sleep "$left"', 'echo "slept $left"')

    def waits(at=None, last=None):
        f = sh.cwd / "_private" / "numbers.json"
        f.unlink(missing_ok=True)
        now = datetime.now(timezone.utc)
        if at is not None:
            f.write_text(json.dumps({"at": (now - timedelta(minutes=at)).isoformat(timespec="seconds")}))
        r = sh.run(text, **({} if last is None else {"LAST": str(int(now.timestamp() - last * 60))}))
        assert r.returncode == 0, r.stderr
        return round(int((re.findall(r"slept (\d+)", r.stdout) or ["0"])[0]) / 60)
    assert [waits(), waits(at=40), waits(at=11), waits(at=4), waits(at=-300)] == [0, 0, 0, 6, 15]
    # the second pass of a job: its first began 5 minutes ago (published 1 minute ago, or not at all), or took long
    assert [waits(at=1, last=5), waits(at=50, last=5), waits(at=1, last=12), waits(at=1, last=30)] == [10, 10, 9, 9]


def test_two_passes_each_with_its_own_deploy():
    wf, ref = load(NUMBERS), load(REFRESH)
    steps = wf["jobs"]["numbers"]["steps"]
    names = [s.get("name", s.get("uses")) for s in steps]
    read, dep = [s for s in steps if "Read the numbers" in s.get("name", "")], [s for s in steps if "Deploy the pushed" in s.get("name", "")]
    wait = [s for s in steps if "Wait until" in s.get("name", "")]
    assert names[-6:] == [wait[0]["name"], read[0]["name"], dep[0]["name"]] * 2 and "id" not in {k for s in steps for k in s}   # (an id may not come twice)
    assert read[0] == read[1] and dep[0] == dep[1] and wait[0] == wait[1]
    d = step(ref, "refresh", "Deploy the pushed site to Cloudflare")
    assert dep[0]["run"] == d["run"] and dep[0]["env"] == d["env"] and dep[0]["timeout-minutes"] == d["timeout-minutes"]
    assert dep[0]["if"] == "${{ !cancelled() && env.PUSHED == '1' }}"
    assert all(s["if"] == "${{ !cancelled() && env.GO == '1' }}" for s in read + wait)


def test_a_pass_reads_with_the_full_builds_own_settings():
    """The same accounts, keys and windows as refresh.yml's build: a pass is that build's numbers, not another page's."""
    env, full = step(load(NUMBERS), "numbers", "Read the numbers")["env"], step(load(REFRESH), "refresh", "Build dashboard")["env"]
    own = {"ROLLING_REPULL_DAYS", "VERSION_FILL_DAYS", "VERSION_FILL_BUDGET_SEC"}                 # (the history is the full build's to fill)
    assert {k: v for k, v in env.items() if k not in own} == {k: full[k] for k in env if k not in own}
    assert "|| '%s'" % env["ROLLING_REPULL_DAYS"] in full["ROLLING_REPULL_DAYS"] and "VERSION_FETCH" in env
    assert full["NUMBERS_MARK"] == "_private/numbers.json" and "NUMBERS_MARK" not in env
    # every switch of refresh.yml's build that the AdMob / Google Ads part reads is there too (a new one must be decided)
    src = "".join((ROOT / "admob_iq" / p).read_text() for p in ("fetch/fetcher.py", "fetch/admob_client.py", "fetch/google_ads.py", "db/__init__.py"))
    reads = {k for k in full if re.search(r'["\']%s["\']' % k, src)}
    assert reads - set(env) == {"AC_ACCOUNT_WORKERS", "AC_PRESPLIT", "AC_SKIP_DROPPED", "REPO_FAST_WRITE", "REPO_SKIP_UNCHANGED", "SNAPSHOT_PARTS",
                                "GADS_D0_LAG_HOURS", "GADS_D0_DAY_MAX_LATE_H"} & reads
    secrets = set(re.findall(r"secrets\.(\w+)", NUMBERS.read_text()))
    assert secrets - set(re.findall(r"secrets\.(\w+)", REFRESH.read_text())) == set() and not {s for s in secrets if "GA4" in s or "SMTP" in s or "TELEGRAM" in s}


def test_the_page_tells_the_tabs_own_time():
    page = (ROOT / "frontend" / "index.html").read_text()
    fn = re.search(r"^function fullAt\(\)\{.*\}$", page, re.M).group(0)
    js = fn + """;const at=(g,f)=>{ globalThis.DATA=g&&{generated_at:g,full_at:f}; return fullAt(); };
      console.log(JSON.stringify([at('T05:00','T04:00'),at('T05:00'),at('T05:00','T06:00'),at(null)]));"""
    assert json.loads(subprocess.check_output([shutil.which("node") or pytest.skip("no node"), "-e", js])) == ["T04:00", "T05:00", "T05:00", ""]
    assert "full_at:'gen'" in page
    for fn in ("howBody", "smpNowMs", "smpBuilt"):
        assert "fullAt()" in re.search(r"function %s\(.*" % fn, page).group(0), fn
    assert "full_at" in json.loads((ROOT / "review_worker" / "src" / "sections.json").read_text())["shared"]["keys"]
