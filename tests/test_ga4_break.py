"""After days without a read (a login that died, a switch turned off) every hourly GA4 store starts again at the first day
its last read did not leave final: no day stays unread or unfinished. Without a break: the window alone, as ever."""
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq.fetch import (ga4_firstopen, ga4_newusers, ga4_nvr, ga4_nvr_uc, ga4_source, ga4_source_cty,
                            ga4_uninstall as gu)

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
        self.empty = {ga4_source: ({}, {}), ga4_newusers: ({}, {}), ga4_nvr: ({}, {}, {})}.get(m, {})
        reader = "read_chunk" if m is ga4_firstopen else "read_whole" if m in MONTH_FILES else "read"
        monkeypatch.setattr(m, reader, self.read)
        if m in MONTH_FILES:
            monkeypatch.setattr(m, "save_days", lambda *a: None)
        self.store = {"time_zone": "UTC", "steps": {"splash": "a", "home": "b"},
                      "backfill": {"done": True, "from": HS.isoformat(),        # (next: the window's first day, as it is left)
                                   "next": (DAY - timedelta(days=m.RECENT_DAYS - 1)).isoformat()}}

    def read(self, *a, **kw):
        if not self.left:
            raise Cut
        self.left -= 1
        self.asked.append(a[-2:])
        return self.empty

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
