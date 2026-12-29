"""After days without a read (a login that died, a switch turned off) every hourly GA4 store starts again at the first day
its last read did not leave final: no day stays unread or unfinished. Without a break: the window alone, as ever.
New vs returning (its Google Ads users' store too) and New users with their real reads: the days a gap left are read in
pieces, apart from the still-changing window, a cut catch-up goes on after its last piece, and a day the history lacks is
read once. SYNTHETIC values only."""
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq.fetch import (ga4_firstopen, ga4_newusers, ga4_nvr, ga4_nvr_paid, ga4_nvr_uc, ga4_source, ga4_source_cty,
                            ga4_uninstall as gu)
from tests import test_ga4_newusers as tu
from tests import test_ga4_nvr as tn

LAST = datetime(2026, 10, 1, 6, 0, tzinfo=timezone.utc)
DAY = date(2026, 10, 1)
HS = DAY - timedelta(days=300)
MONTH_FILES = (ga4_source_cty, ga4_nvr_uc)
MODS = pytest.mark.parametrize("m", [ga4_source, ga4_newusers, ga4_nvr, ga4_firstopen, *MONTH_FILES],
                               ids=lambda m: m.__name__.rsplit(".", 1)[-1])


class Cut(Exception):
    """The run stops here (quota, budget, call cap)."""


class Store:
    """One store's real step with its GA4 read replaced: which days each run asks for."""
    def __init__(self, monkeypatch, m):
        self.m, self.asked, self.left = m, [], 99
        reader = "read_chunk" if m is ga4_firstopen else "read_whole" if m in MONTH_FILES else "read"
        monkeypatch.setattr(m, reader, self.read)
        if m in MONTH_FILES:
            monkeypatch.setattr(m, "save_days", lambda *a: None)
        self.store = {"time_zone": "UTC", "steps": {"splash": "a", "home": "b"}, "days": self.days(HS, DAY),
                      "backfill": {"done": True, "from": HS.isoformat(),        # (next: the window's first day, as it is left)
                                   "next": (DAY - timedelta(days=m.RECENT_DAYS - 1)).isoformat()}}

    def days(self, a, b):
        """Every day of [a, b] as New vs returning / New users keep it (they read a day their history lacks)."""
        return {d.isoformat(): dict.fromkeys(ga4_nvr.PARTS, []) for d in span(a, b)} if self.m in (ga4_nvr, ga4_newusers) else {}

    def read(self, *a, **kw):
        if not self.left:
            raise Cut
        self.left -= 1
        self.asked.append(a[-2:])
        got = self.days(*a[-2:])
        return {ga4_nvr: (got, {}, got), ga4_newusers: (got, {}), ga4_source: (got, {})}.get(self.m, got)

    def run(self, after, calls=99):
        """The run `after` days after DAY → its days, oldest first."""
        now, today, self.left = LAST + timedelta(days=after), DAY + timedelta(days=after), calls
        self.store["steps_at"] = gu._now_iso(now)
        self.asked = []
        args = (self.store, "data", "x~1") if self.m in MONTH_FILES else (self.store,)
        try:
            self.m.step_app(None, *args, today, HS, now)
        except Cut:
            pass
        return sorted(a + timedelta(days=i) for a, b in self.asked for i in range((b - a).days + 1))


def span(a, b):
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


@MODS
def test_no_day_is_left_unread_or_unfinished_after_a_break(monkeypatch, m):
    s, r, lag = Store(monkeypatch, m), m.RECENT_DAYS, m.FINAL_LAG
    s.run(0)
    for n in (0.3, 1):                                              # hours, a day later: the window alone
        assert s.run(n)[0] == DAY + timedelta(days=int(n) - r + 1) and len(s.asked) == 1
    for last, n in ((1, 46), (46, 46 + r)):                         # a day less than `lag` old then was not final
        today = DAY + timedelta(days=n)
        first = min(DAY + timedelta(days=last - lag + 1), today - timedelta(days=r - 1))
        assert s.run(n) == span(first, today)                       # … each day once
    if m is ga4_firstopen:                                          # GA4's funnel names at most 15 days a call
        s.run(200)
        assert max((b - a).days for a, b in s.asked) < ga4_firstopen.CHUNK == 15


@MODS
def test_a_catch_up_cut_in_the_middle_goes_on_where_it_stopped(monkeypatch, m):
    s = Store(monkeypatch, m)
    s.run(0)
    seen, runs = set(), 0
    while s.store["recent_at"] == gu._now_iso(LAST):                # two calls a run, a run a day
        seen |= set(s.run(120 + runs, calls=2))
        runs += 1
        assert runs < 20
    assert seen == set(span(DAY - timedelta(days=m.FINAL_LAG - 1), DAY + timedelta(days=119 + runs)))


@pytest.mark.parametrize("m", MONTH_FILES, ids=("source_cty", "nvr_uc"))
def test_a_store_of_the_code_before_it_starts_at_its_last_reads_first_open_day(monkeypatch, m):
    s = Store(monkeypatch, m)
    s.store.update(recent_at=gu._now_iso(LAST), upto=DAY.isoformat())
    assert s.run(12) == span(DAY - timedelta(days=m.FINAL_LAG - 1), DAY + timedelta(days=12))


def test_the_last_reads_day_is_the_propertys():
    recent = date(2026, 10, 20)
    s = {"recent_at": "2026-09-30T21:00:00Z", "time_zone": "Asia/Kolkata"}         # 02:30 on 1 October
    assert gu.refresh_from(s, recent, 8) == date(2026, 9, 25)
    assert gu.refresh_from(dict(s, time_zone=None), recent, 8) == date(2026, 9, 24)
    assert gu.refresh_from({}, recent, 8) == recent


# ── New vs returning and New users: a gap with their real reads ─────────────────────────────────────────────────────
REAL = pytest.mark.parametrize("m", [ga4_nvr, ga4_nvr_paid.MOD, ga4_newusers], ids=["nvr", "nvr_paid", "newusers"])
ONE = timedelta(days=1)


def run(m, store, after, hs=HS, stop_after=None):
    """The run `after` days after DAY on the store suite's fake GA4: a day under FINAL_LAG days old reads half its
    numbers, and a range that holds one comes from a sample → (the ranges it asked, in order; its result, None: cut)."""
    today = DAY + timedelta(days=int(after))
    old = (today - timedelta(days=m.FINAL_LAG)).strftime("%Y%m%d")

    class GA((tu if m is ga4_newusers else tn).FakeGA):
        def report_all(self, body, **kw):
            rows = super().report_all(body, **kw)
            self.last_metas = [{"samplingMetadatas": [{"samplesReadCount": "1"}]}] if rows[-1]["date"] > old else [{}]
            return [{k: v / 2 if r["date"] > old and not isinstance(v, str) else v for k, v in r.items()} for r in rows]
    ga, res = GA(stop_after=stop_after), None
    try:
        res = m.step_app(ga, store, today, hs, LAST + timedelta(days=after))
    except ga4_firstopen.Stop:
        pass
    rng = [(x[0] if isinstance(x, tuple) else x)["dateRanges"][0] for x in ga.asked]
    return list(dict.fromkeys((date.fromisoformat(r["startDate"]), date.fromisoformat(r["endDate"])) for r in rng)), res


def settled(m, hs=HS):
    """A store read up to DAY, its history done."""
    store = {"v": m.STORE_V, "time_zone": "UTC"}
    assert run(m, store, 0, hs)[1] == "fetched" and store["backfill"]["done"]
    return store


def whole(m, store, a, b):
    """Every day of [a, b] is there with its final numbers (those of a day long final)."""
    return all(store["days"].get(d.isoformat()) == store["days"][HS.isoformat()] for d in span(a, b))


@REAL
@pytest.mark.parametrize("gap", (3, 6, 8))
def test_a_gap_leaves_no_day_missing_or_unfinished(m, gap):
    store, today, kept = settled(m), DAY + timedelta(days=gap), DAY - timedelta(days=m.FINAL_LAG - 1)
    recent = today - timedelta(days=m.RECENT_DAYS - 1)
    assert not whole(m, store, DAY, DAY)                            # (the last run's own day: half its numbers)
    asked, _ = run(m, store, gap)
    assert asked[:2] == [(kept, recent - ONE), (recent, today)]     # the days not final then, apart from the window
    assert sorted(store["days"]) == [d.isoformat() for d in span(HS, today)] and whole(m, store, HS, recent)
    assert not {d.isoformat() for d in span(kept, recent - ONE)} & set(store["mark"])   # never from a sample
    assert "upto" not in store and store["recent_at"] == gu._now_iso(LAST + timedelta(days=gap))
    assert run(m, store, gap + 0.1)[0] == [(recent, today)]         # the next refresh: the window alone


@REAL
def test_a_catch_up_cut_in_the_middle_keeps_its_pieces_and_goes_on_after_them(monkeypatch, m):
    store, kept, per = settled(m), DAY - timedelta(days=m.FINAL_LAG - 1), 2 if m is not ga4_nvr else 3
    monkeypatch.setattr(m, "CHUNK_DAYS", 3)
    p1, p2 = (kept, kept + 2 * ONE), (kept + 3 * ONE, kept + 5 * ONE)
    assert run(m, store, 12, stop_after=per + 1) == ([p1, p2], None)                    # cut inside the second piece
    assert store["upto"] == p1[1].isoformat() and store["recent_at"] == gu._now_iso(LAST)
    assert whole(m, store, HS, p1[1]) and not whole(m, store, *p2)
    today = DAY + 12 * ONE                                          # from the second piece … cut inside the window's read
    recent = today - timedelta(days=m.RECENT_DAYS - 1)
    left = ga4_firstopen._chunks(p2[0], recent - ONE, 3)
    assert run(m, store, 12.1, stop_after=per * len(left) + 1) == (left + [(recent, today)], None)
    assert store["upto"] == (recent - ONE).isoformat() and store["recent_at"] == gu._now_iso(LAST)      # (not done yet)
    today, recent = today + ONE, recent + ONE                       # a day on: the day that left the window, the window
    assert run(m, store, 13)[0][:2] == [(recent - ONE, recent - ONE), (recent, today)]
    assert whole(m, store, HS, recent) and today.isoformat() in store["days"] and "upto" not in store


@REAL
def test_a_gap_never_starts_before_the_apps_history(m):
    hs = DAY - ONE                                                  # (its first day: a day before the last run)
    assert run(m, settled(m, hs), 20, hs)[0][0][0] == hs


@REAL
def test_a_day_the_history_lacks_is_read_once_and_no_stored_day_is_touched(monkeypatch, m):
    store, ago, edge = settled(m), lambda n: DAY - timedelta(days=n), DAY - timedelta(days=m.RECENT_DAYS)
    lost = [ago(62), ago(60), *span(ago(40), ago(31)), edge]        # (edge: the day before the window)
    for d in lost:
        del store["days"][d.isoformat()]
    beside = [store["days"][ago(n).isoformat()] for n in (61, 59, 41, 30)]
    monkeypatch.setattr(m, "CHUNK_DAYS", 6)
    per = 2 if m is not ga4_nvr else 3
    cut = [(ago(62), ago(62)), (ago(60), ago(60)), (ago(40), ago(35))]
    assert run(m, store, 0.01, stop_after=3 * per) == (cut, None)
    assert run(m, store, 0.02) == ([(ago(34), ago(31)), (edge, edge)], "fetched") and whole(m, store, HS, edge)
    assert all(store["days"][ago(n).isoformat()] is x for n, x in zip((61, 59, 41, 30), beside))
    assert run(m, store, 0.03) == ([], "fresh")
    assert run(m, store, 0.03, HS - 4 * ONE) == ([(HS - 4 * ONE, HS - ONE)], "fetched")     # its history start moved back
