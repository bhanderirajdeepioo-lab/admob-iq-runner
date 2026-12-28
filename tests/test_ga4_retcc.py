"""🌍 Users by country (admob_iq.fetch.ga4_retcc), offline with a fake GA4 and SYNTHETIC countries: the day record of the
three reads, the store as a second instance of ga4_cecpm (which stays as it is), the build's read of it."""
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq.fetch import ga4_cecpm as ce
from admob_iq.fetch import ga4_cube as gcu
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_retcc as rc
from admob_iq.fetch import ga4_uninstall as gu

M = rc.MOD
NOW = datetime(2026, 10, 15, 6, 0, tzinfo=timezone.utc)
TODAY = date(2026, 10, 15)
HS = date(2026, 6, 20)
AID, SID = "ca-app-pub-0000000000000000~71", "9000000071"
KEY = gu.file_key(AID)
NEW = {"XA": 100, "XB": 40, "(not set)": 3}                         # new users a day; back on day a: 1 % less a day of age


def back(cc, a):
    return NEW[cc] * (100 - a) // 100


def usd(cc, a):
    return back(cc, a) / 1000                                       # each user back: $0.001


class FakeGA:
    """Answers the three reads of activity day D for an app whose history starts at HS. fold: the countries GA4 rolls into
    "(other)" in the install-day read; stop_after: a Stop after that many calls."""

    def __init__(self, fold=(), cut=(), stop_after=None):
        self.fold, self.cut, self.stop_after, self.calls, self.tok, self.last_metas, self.days = set(fold), set(cut), stop_after, 0, 0, [{}], []
        self.light = []                                             # the days whose money alone was read, and how

    def _call(self, D):
        if self.stop_after is not None and self.calls >= self.stop_after:
            raise gf.Stop("calls")
        self.calls += 1
        self.days.append(D)

    def report_all(self, body, event=None, events=None, extra=None, page_rows=None):
        r = body["dateRanges"][0]
        assert r["startDate"] == r["endDate"] and event is None and page_rows == gu.UNI_PAGE_ROWS      # one day a call,
        assert body["currencyCode"] == "USD"                        # … in dollars whatever the property's own currency
        D, dims, mets = date.fromisoformat(r["startDate"]), [x["name"] for x in body["dimensions"]], [x["name"] for x in body["metrics"]]
        self._call(D)
        d = D.strftime("%Y%m%d")
        if dims == ["date", "countryId"]:
            assert mets == ["activeUsers", "newUsers"] and extra is None
            return [{"date": d, "countryId": c, "activeUsers": 10 * n, "newUsers": n} for c, n in NEW.items()]
        assert dims[:2] == ["date", "firstSessionDate"] and dims[2:] in ([], ["countryId"])
        assert mets in (["activeUsers", "totalAdRevenue"], ["totalAdRevenue"])
        ages, xs = rc.AGES if mets[1:] else (45, 60), extra[0]["filter"]["inListFilter"]["values"]
        assert xs == sorted((D - timedelta(days=a)).strftime("%Y%m%d") for a in ages)
        if not mets[1:]:
            self.light.append((D, len(dims)))
        self.cutting = bool(dims[2:]) and D in self.cut
        self.last_metas = [{"dataLossFromOtherRow": True}] if self.fold and dims[2:] else [{}]
        if not dims[2:]:                                            # every country together: the "(other)" row's users too
            return [{"date": d, "firstSessionDate": (D - timedelta(days=a)).strftime("%Y%m%d"), "activeUsers": sum(back(c, a) for c in NEW),
                     "totalAdRevenue": str(sum(usd(c, a) for c in NEW))} for a in ages if D - timedelta(days=a) >= HS]
        out = []
        for x in xs:
            X = datetime.strptime(x, "%Y%m%d").date()
            if X >= HS:
                out += [{"date": d, "firstSessionDate": x, "countryId": "(other)" if c in self.fold else c,
                         "activeUsers": back(c, (D - X).days), "totalAdRevenue": str(usd(c, (D - X).days))} for c in NEW]
        return out + ([{"date": d, "firstSessionDate": "(other)", "countryId": "(other)", "activeUsers": 9, "totalAdRevenue": "7"}] if self.fold else [])

    def truncated(self, rows):
        return getattr(self, "cutting", False)


def run(ga, data, now=NOW, today=TODAY, hs=HS):
    st = M.Store(data, AID, SID)
    try:
        M.step_app(ga, st, today, hs, now)
    except gf.Stop:
        pass
    st.save()
    st.save_head()
    return st


def test_a_day_holds_users_new_users_and_who_came_back_by_country_and_whole():
    D = date(2026, 9, 30)
    rec = rc.read_day(FakeGA(), D, "t")
    assert rec["u"] == {"XA": [1000, 100], "XB": [400, 40], "--": [30, 3]} and rec["st"] == "ok"
    assert rec["c"]["XA"] == [back("XA", a) for a in rc.AGES] and rec["c"]["--"] == [back("(not set)", a) for a in rc.AGES]
    assert rec["w"] == [sum(back(c, a) for c in NEW) for a in rc.AGES]              # each age from its own install day
    early = rc.read_day(FakeGA(), HS + timedelta(days=20), "t")
    assert early["c"]["XB"][3:] == [0, 0, 0] and early["w"][3:] == [0, 0, 0] and early["w"][2] > 0


def test_users_ga4_folds_are_in_no_country_but_in_the_whole():
    rec = rc.read_day(FakeGA(fold=("XB",)), date(2026, 9, 30), "t")
    assert set(rec["c"]) == {"XA", "--"} and rec["u"]["XB"] == [400, 40]
    assert rec["w"][0] - sum(v[0] for v in rec["c"].values()) == back("XB", 1)
    assert rc.users({"u": {"XA": [5, 1], "(other)": [9, 0], "--": [1, 0]}}) == 6     # (the day's own fold row: users counted already)


mic = lambda cc: [back(cc, a) * 1000 for a in (45, 60)]            # micros


def test_a_day_holds_the_money_of_day_45_and_60():
    rec = rc.read_day(FakeGA(), date(2026, 9, 30), "t")             # (day 0 … 30: the ROI section's own reads)
    assert rec["r"] == {"XA": mic("XA"), "XB": mic("XB"), "--": mic("(not set)")}
    assert rec["rw"] == [sum(v) for v in zip(*rec["r"].values())]
    fold = rc.read_day(FakeGA(fold=("XB",)), date(2026, 9, 30), "t")
    assert set(fold["r"]) == {"XA", "--"} and fold["rw"] == rec["rw"]                     # … never lost in the whole
    young = rc.read_day(FakeGA(), HS + timedelta(days=50), "t")
    assert young["r"]["XA"] == [mic("XA")[0], 0] and rc.read_day(FakeGA(), HS + timedelta(days=9), "t")["r"] == {}


@pytest.mark.parametrize("fold", ((), ("XB",)))
def test_days_stored_before_their_money_was_read_get_it_once_the_newest_first(tmp_path, monkeypatch, fold):
    data, full = str(tmp_path), rc.read_day
    bare = lambda *a, **k: {x: v for x, v in full(*a, **k).items() if x not in ("r", "rw")}
    monkeypatch.setattr(M, "read_day", bare)
    monkeypatch.setattr(M, "_fill", rc._users_fill)
    st = run(FakeGA(fold=fold), data)
    monkeypatch.undo()
    old = rc.load_days(data, KEY)[0]
    edge, calls = TODAY - timedelta(days=M.FINAL_LAG), 1 + bool(fold)                     # (GA4 folded: the whole is asked too)
    later = NOW + timedelta(hours=1)                                # (nothing else due)
    assert M._fill_due(st.head, HS, later) and not rc._users_due(st.head, HS, later)      # (the build's walk stops at this app)
    ga = FakeGA(fold=fold, stop_after=10 * calls)
    run(ga, data, now=later)
    assert ga.light[::calls] == [(edge - timedelta(days=i), 3) for i in range(10)]
    rest = FakeGA(fold=fold)
    st = run(rest, data, now=later)
    assert rest.light[0] == (edge - timedelta(days=10), 3) and rest.light[-1] == (HS + timedelta(days=45), 3 - bool(fold))
    assert st.head["rv"] == (HS + timedelta(days=45)).isoformat() and not M._fill_due(st.head, HS, later)
    got = rc.load_days(data, KEY)[0]
    for i in range((edge - HS).days + 1):
        D = HS + timedelta(days=i)
        rec, was = got[D.isoformat()], old[D.isoformat()]
        assert {k: rec[k] for k in was} == was                      # the rest of the day as it was
        if i >= 45:
            want = full(FakeGA(fold=fold), D, "t")
            assert (rec["r"], rec["rw"]) == (want["r"], want["rw"])
    again = FakeGA(fold=fold)
    run(again, data, now=later)
    assert not again.calls
    was = HS - timedelta(days=20)                                   # its history starts earlier after all: the days that are
    more = FakeGA(fold=fold)                                        # 45 days old from there on get theirs too
    st = run(more, data, now=later, hs=was)
    assert more.light[::calls] == [(was + timedelta(days=64 - i), 3) for i in range(20)] and not M._fill_due(st.head, was, later)


def test_the_money_waits_for_the_users_history(tmp_path):
    st = run(FakeGA(stop_after=90), str(tmp_path))
    assert "rv" not in st.head and not rc._money_due(st.head, HS)
    ga = FakeGA()
    st = run(ga, str(tmp_path), now=NOW + timedelta(hours=1))
    assert not ga.light and not rc._money_due(st.head, HS)          # (each day came with its money: nothing read twice)
    young = run(FakeGA(), str(tmp_path / "young"), hs=TODAY - timedelta(days=20))     # nobody is 45 days old yet: not asked for
    assert young.head["done"] and not rc._money_due(young.head, TODAY - timedelta(days=20))


def test_a_cut_answer_is_read_again():
    D = TODAY - timedelta(days=M.FINAL_LAG)
    rec = rc.read_day(FakeGA(cut=(D,)), D, "t")
    assert rec["st"] == "cut" and rec["f"] & gcu.F_CUT


def test_the_store_is_a_second_instance_and_the_base_stays_as_it_is():
    assert (M.DIR, M.AGES, ce.DIR, ce.AGES) == ("ga4_retcc", rc.AGES, "ga4_cecpm", (0, 1, 2, 3, 6, 13))
    assert M.read_day is rc.read_day and ce.read_day is not rc.read_day
    assert rc.log_line({}).startswith("ga4 users by country: apps 0") and ce.log_line({}).startswith("ga4 cohort ecpm: apps 0")


def test_the_build_reads_every_day_and_knows_where_a_half_read_history_begins(tmp_path):
    data = str(tmp_path)
    span = lambda a: [(a + timedelta(days=i)).isoformat() for i in range((TODAY - a).days + 1)]
    assert rc.load_days(data, KEY) == ({}, None)                    # no store
    run(FakeGA(stop_after=90), data)                                # 30 days of three calls, the newest first
    got, frm = rc.load_days(data, KEY)
    assert sorted(got) == span(TODAY - timedelta(days=29)) and frm == min(got)
    run(FakeGA(), data)
    got, frm = rc.load_days(data, KEY)
    assert sorted(got) == span(HS) and frm is None
    later = run(FakeGA(), data, now=NOW + timedelta(hours=1))       # nothing due an hour later
    assert not later.folded and not later.hot


@pytest.mark.parametrize("age", (0, 3))
def test_a_new_app_is_whole_from_its_first_run(tmp_path, age):
    hs = TODAY - timedelta(days=age)
    run(FakeGA(), str(tmp_path), hs=hs)
    got, frm = rc.load_days(str(tmp_path), KEY)
    assert sorted(got) == [(hs + timedelta(days=i)).isoformat() for i in range(age + 1)] and frm is None


def test_a_slow_apps_newest_days_fit_in_one_run(tmp_path):
    """About 7 s a call on the biggest app: a run that ends before its last hot day starts over every time."""
    data, later = str(tmp_path), NOW + timedelta(hours=4)
    run(FakeGA(), data)
    st = run(FakeGA(stop_after=M.pick_budget(None, [M.Store(data, AID, SID)]) // 7), data, now=later)
    assert st.hot and st.head["hot_at"] == gu._now_iso(later)


def test_a_day_ga4_empties_never_replaces_its_fuller_copy(tmp_path):
    data = str(tmp_path)
    run(FakeGA(), data)
    ga = FakeGA()
    real = ga.report_all
    ga.report_all = lambda body, **k: [dict(r, activeUsers=1) for r in real(body, **k)]
    run(ga, data, now=NOW + timedelta(hours=4))                     # the hot days again: GA4 answers almost nobody
    d = (TODAY - timedelta(days=2)).isoformat()
    assert rc.load_days(data, KEY)[0][d]["u"]["XA"][0] == 1000
