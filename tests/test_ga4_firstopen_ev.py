"""🆕 First open — the app's own events (admob_iq.fetch.ga4_firstopen_ev), offline with a fake GA4 and made-up apps /
events / numbers: which event names read as a step, the pick (most users, "created" on a tie), the two reports a chunk asks
(first-session users only, the countries without GA4's "(not set)"), the one-time backfill + the recent refresh every 6
hours, the weekly look at the events, and a counts-only log line."""
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq.db import write_json_gz_stable
from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_ev as fe

NOW = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 18)
VALS = {"first_open": 100, "app_splash_created": 90, "app_home_created": 80, "screen_lang_open": 70}
DISC = [["first_open", 100], ["native_lang_sp_req", 95], ["app_splash_created", 90], ["app_home_created", 80],
        ["screen_lang_open", 70], ["permission_allowed", 60], ["level_start", 99]]


class FakeGA:
    """Answers the events read (DISC) and every day report: VALS per day; per country XA = n − 10, XB = 7, "(not set)" 3."""

    def __init__(self, disc=DISC, stop_after=None, miss=()):
        self.calls, self.asked, self.stop_after, self.tok, self.thresholded = 0, [], stop_after, 0, False
        self.disc, self.miss = disc, set(miss)

    def report_all(self, body, event=None, events=None, extra=None, page_rows=None):
        if self.stop_after is not None and self.calls >= self.stop_after:
            raise gf.Stop("calls")
        self.calls += 1
        dims = [d["name"] for d in body["dimensions"]]
        rng = body["dateRanges"][0]
        self.asked.append({"dims": dims, "from": rng["startDate"], "to": rng["endDate"], "events": list(events or []),
                           "extra": extra, "page_rows": page_rows, "metric": body["metrics"][0]["name"]})
        if dims == ["eventName"]:
            return [{"eventName": e, "totalUsers": n} for e, n in self.disc]
        a, b = date.fromisoformat(rng["startDate"]), date.fromisoformat(rng["endDate"])
        rows, d = [], a
        while d <= b:
            k = d.strftime("%Y%m%d")
            for e in events if d not in self.miss else ():
                n = VALS.get(e, 0)
                if not n:
                    continue
                if "countryId" in dims:
                    rows += [{"date": k, "countryId": c, "eventName": e, "totalUsers": v}
                             for c, v in (("XA", n - 10), ("XB", 7), ("(not set)", 3))]
                else:
                    rows.append({"date": k, "eventName": e, "totalUsers": n})
            d += timedelta(days=1)
        return rows


def main_store(first):
    return {"v": gf.STORE_V, "steps": {"splash": "S", "home": "H"}, "property_id": "111", "stream_id": "222",
            "days": {(first + timedelta(days=i)).isoformat(): {} for i in range((TODAY - first).days + 1)}}


# ── which events ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name,kind", [
    ("app_splash_created", "splash"), ("act_splash1_created", "splash"), ("app_splash_1", "splash"),
    ("app_home_created_nf", "home"), ("act_main1_created", "home"), ("HomeScreenShown", "home"),
    ("LanguageActivity", "language"), ("app_lang_created_1", "language"), ("PermissionActivity", "permission"),
    ("app_permission2_created", "permission"), ("app_intro_created", "intro"), ("onboarding_start", "intro"),
    # an ad / a button / a later moment on the screen, two steps in one name, Firebase's own events, other words
    ("native_lang_sp_req", None), ("permission_allowed", None), ("cad_call_allow_permission", None),
    ("app_splash_open_ad_show", None), ("app_default_Screen_enter_from_splash", None), ("intro_permission", None),
    ("AllFiles_Permission_Later_0", None), ("analytic_lang_done", None), ("first_open", None), ("screen_view", None),
    ("level_start", None), ("firebase_splash_x", None), ("domain_check", None), ("", None), (None, None)])
def test_an_event_reads_as_a_step_by_its_words_only(name, kind):
    assert fe.kind_of(name) == kind


def test_the_pick_is_the_step_event_with_the_most_users_a_created_one_on_a_tie():
    got = fe.pick_events([["app_splash_1", 960], ["app_splash_created_1", 3], ["app_home_open", 50],
                          ["app_home_created", 50], ["native_lang_sp_req", 900], ["app_language_open", 120],
                          ["app_permission_created", 0], ["app_intro_created", None]])
    assert got == {"splash": "app_splash_1", "home": "app_home_created", "language": "app_language_open"}
    assert fe.pick_events(DISC) == {"splash": "app_splash_created", "home": "app_home_created",
                                    "language": "screen_lang_open"}
    assert fe.pick_events([["first_open", 9], ["level_start", 8]]) == {} and fe.pick_events(None) == {}


def test_an_event_under_2_in_100_new_users_is_no_step_and_without_a_splash_event_there_are_none():
    disc = [["first_open", 1000], ["app_splash_created", 900], ["app_permission2_created", 19], ["app_intro_created", 20],
            ["app_home_created", 600]]
    assert fe.pick_events(disc) == {"splash": "app_splash_created", "intro": "app_intro_created", "home": "app_home_created"}
    assert fe.pick_events([["first_open", 100], ["app_home_created", 80], ["permission_open", 50]]) == {}
    assert fe.pick_events([["first_open", 1000], ["app_splash_created", 19], ["app_home_created", 800]]) == {}


def test_the_events_read_is_first_sessions_by_event_name_over_28_days():
    ga = FakeGA()
    assert fe.discover(ga, TODAY)[:2] == [["first_open", 100], ["native_lang_sp_req", 95]]
    q = ga.asked[0]
    assert q["dims"] == ["eventName"] and q["extra"] == gf.NEW_USERS and q["metric"] == "totalUsers"
    assert (q["from"], q["to"]) == ("2026-11-20", "2026-12-18")


# ── the day reports ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_chunk_is_two_first_session_reports_totals_and_three_events_by_country():
    ga = FakeGA(miss={date(2026, 12, 2)})
    ev = {"splash": "app_splash_created", "home": "app_home_created", "language": "screen_lang_open"}
    days = fe.read_days(ga, ev, date(2026, 12, 1), date(2026, 12, 3), "T")
    assert sorted(days) == ["2026-12-01", "2026-12-03"]                     # a day GA4 has no row for: not stored
    r = days["2026-12-01"]
    assert r["t"] == [100, 90, 80, 70, None, None]                          # not picked: null
    assert r["c"] == {"XA": [90, 80, 70], "XB": [7, 7, 7]}                  # "(not set)" left out; language not per country
    assert r["ev"] == ev and r["at"] == "T"
    tot, cc = ga.asked
    assert tot["dims"] == ["date", "eventName"] and cc["dims"] == ["date", "countryId", "eventName"]
    assert tot["extra"] == cc["extra"] == gf.NEW_USERS and tot["metric"] == cc["metric"] == "totalUsers"
    assert tot["events"] == ["first_open", "app_splash_created", "app_home_created", "screen_lang_open"]
    assert cc["events"] == ["first_open", "app_splash_created", "app_home_created"] and cc["page_rows"] == fe.PAGE_ROWS


def test_a_picked_event_nobody_logged_that_day_is_zero_and_an_app_without_a_splash_event_has_null_there():
    ga = FakeGA()
    days = fe.read_days(ga, {"home": "app_home_created", "intro": "app_intro_created"}, TODAY, TODAY, "T")
    assert days[TODAY.isoformat()]["t"] == [100, None, 80, None, None, 0]
    assert days[TODAY.isoformat()]["c"]["XA"] == [90, None, 70]


# ── the schedule ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_first_run_backfills_from_the_first_open_stores_first_day_then_reads_the_recent_window():
    ga, store, first = FakeGA(), {}, TODAY - timedelta(days=60)
    assert fe.step_app(ga, store, main_store(first), TODAY, NOW) == "fetched"
    recent = TODAY - timedelta(days=fe.RECENT_DAYS - 1)
    assert store["events"] == {"splash": "app_splash_created", "home": "app_home_created", "language": "screen_lang_open"}
    assert min(store["days"]) == first.isoformat() and max(store["days"]) == TODAY.isoformat()
    assert len(store["days"]) == 61 and store["backfill"] == {"from": first.isoformat(), "next": recent.isoformat(), "done": True}
    reads = [(q["from"], q["to"]) for q in ga.asked if q["dims"] == ["date", "eventName"]]
    assert reads == [(first.isoformat(), (first + timedelta(days=30)).isoformat()),
                     ((first + timedelta(days=31)).isoformat(), (recent - timedelta(days=1)).isoformat()),
                     (recent.isoformat(), TODAY.isoformat())]
    assert ga.calls == 1 + 2 * 3
    ga2 = FakeGA()
    assert fe.step_app(ga2, store, main_store(first), TODAY, NOW + timedelta(hours=5)) == "fresh" and ga2.calls == 0
    assert fe.step_app(ga2, store, main_store(first), TODAY, NOW + timedelta(hours=6)) == "fetched"
    assert [(q["from"], q["to"]) for q in ga2.asked] == [(recent.isoformat(), TODAY.isoformat())] * 2


def test_the_events_are_looked_at_again_after_7_days_and_a_changed_pick_is_kept():
    store, first = {}, TODAY - timedelta(days=40)
    fe.step_app(FakeGA(), store, main_store(first), TODAY, NOW)
    disc = [["first_open", 100], ["app_splash_v2", 95], ["app_home_created", 80]]
    later = NOW + timedelta(days=7)
    ga = FakeGA(disc=disc)
    fe.step_app(ga, store, main_store(first), TODAY + timedelta(days=7), later)
    assert store["events"] == {"splash": "app_splash_v2", "home": "app_home_created"}
    assert store["events_changed"] == [{"at": "2026-12-25", "from": {"splash": "app_splash_created",
                                                                     "home": "app_home_created",
                                                                     "language": "screen_lang_open"}}]
    # a day out of the recent window keeps the events it was read with; a day read again (≤ 14 days old) takes the new ones
    old, again, new = store["days"]["2026-12-08"], store["days"]["2026-12-18"], store["days"]["2026-12-25"]
    assert old["ev"]["splash"] == "app_splash_created" and old["t"][3] == 70
    assert again["ev"]["splash"] == new["ev"]["splash"] == "app_splash_v2" and new["t"][3] is None


def test_an_empty_re_pick_keeps_the_pick_and_its_days_and_logs_no_change():
    store, first = {}, TODAY - timedelta(days=40)
    fe.step_app(FakeGA(), store, main_store(first), TODAY, NOW)
    picked, n = dict(store["events"]), len(store["days"])
    for k, disc in ((7, []), (14, [["first_open", 100], ["app_home_created", 80]])):   # GA4 answered nothing / no splash
        later, day = NOW + timedelta(days=k), TODAY + timedelta(days=k)
        assert fe.step_app(FakeGA(disc=disc), store, main_store(first), day, later) == "fetched"
        assert store["events"] == picked and "events_changed" not in store and len(store["days"]) >= n
        assert store["days"][day.isoformat()]["ev"] == picked and store["events_at"] == fe.gu._now_iso(later)


def test_no_step_event_reads_no_day_and_looks_again_only_a_week_later():
    ga, store = FakeGA(disc=[["first_open", 100], ["level_start", 90]]), {}
    assert fe.step_app(ga, store, main_store(TODAY - timedelta(days=30)), TODAY, NOW) == "no_events"
    assert ga.calls == 1 and "days" not in store
    ga2 = FakeGA()
    assert fe.step_app(ga2, store, main_store(TODAY), TODAY, NOW + timedelta(days=6)) == "no_events" and ga2.calls == 0


def test_a_stop_keeps_every_whole_chunk_and_the_next_run_goes_on_from_there():
    store, first = {}, TODAY - timedelta(days=90)
    with pytest.raises(gf.Stop):
        fe.step_app(FakeGA(stop_after=4), store, main_store(first), TODAY, NOW)     # events + one whole chunk + half
    assert store["backfill"]["next"] == (first + timedelta(days=31)).isoformat() and not store["backfill"]["done"]
    assert max(store["days"]) == (first + timedelta(days=30)).isoformat()
    ga = FakeGA()
    assert fe.step_app(ga, store, main_store(first), TODAY, NOW + timedelta(minutes=30)) == "fetched"
    assert ga.asked[0]["from"] == (first + timedelta(days=31)).isoformat() and len(store["days"]) == 91


def test_the_first_open_store_reaching_further_back_starts_the_backfill_there():
    store = {}
    fe.step_app(FakeGA(), store, main_store(TODAY - timedelta(days=20)), TODAY, NOW)
    ga = FakeGA()
    fe.step_app(ga, store, main_store(TODAY - timedelta(days=50)), TODAY, NOW + timedelta(hours=1))
    assert store["backfill"]["from"] == (TODAY - timedelta(days=50)).isoformat()
    assert ga.asked[0]["from"] == (TODAY - timedelta(days=50)).isoformat() and len(store["days"]) == 51


def test_after_a_break_the_days_the_last_read_left_young_are_read_again():
    store, first = {}, TODAY - timedelta(days=40)
    fe.step_app(FakeGA(), store, main_store(first), TODAY, NOW)
    later, today2 = NOW + timedelta(days=20), TODAY + timedelta(days=20)
    ga = FakeGA()
    fe.step_app(ga, store, main_store(first), today2, later)
    reads = [(q["from"], q["to"]) for q in ga.asked if q["dims"] == ["date", "eventName"]]
    recent2 = today2 - timedelta(days=fe.RECENT_DAYS - 1)
    assert reads == [((TODAY - timedelta(days=2)).isoformat(), (recent2 - timedelta(days=1)).isoformat()),
                     (recent2.isoformat(), today2.isoformat())]


# ── the run ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_refresh_all_reads_only_apps_with_a_first_open_store_and_logs_counts_only(monkeypatch, tmp_path):
    data = str(tmp_path)
    route = {"property_id": "111", "stream_id": "222", "owner": "o"}
    monkeypatch.setattr(fe.gu, "load_state", lambda d: {"routes": {"by_package": {"com.example.alpha": route,
                                                                                  "com.example.beta": route}},
                                                        "tz": {"111": "Asia/Kolkata"}, "fetch": {}})
    monkeypatch.setattr(fe.ga4, "access_token", lambda c, s, r: "tok")

    class A(FakeGA):
        def __init__(self, token, pid, sid, prop, over=None, max_calls=gf.MAX_CALLS):
            assert max_calls == fe.MAX_CALLS
            super().__init__()
    monkeypatch.setattr(fe.gf, "App", A)
    a1, a2 = "ca-app-pub-0000000000000001~1", "ca-app-pub-0000000000000001~2"
    os.makedirs(os.path.dirname(gf.store_path(data, a1)), exist_ok=True)
    write_json_gz_stable(gf.store_path(data, a1), main_store(TODAY - timedelta(days=5)))
    cfg = {"client_id": "c", "client_secret": "s", "refresh_tokens": json.dumps({"o": "rt"})}
    out = fe.refresh_all(cfg, data, [{"app_id": a1, "package": "com.example.alpha"},
                                     {"app_id": a2, "package": "com.example.beta"},
                                     {"app_id": "x~3", "package": "com.example.none"}], NOW)
    assert out["apps"] == {a1: "fetched", a2: "waiting"} and out["counts"]["with_ga4"] == 2
    with gzip.open(fe.store_path(data, a1), "rt", encoding="utf-8") as f:
        st = json.load(f)
    assert st["v"] == fe.STORE_V and st["package"] == "com.example.alpha" and st["time_zone"] == "Asia/Kolkata"
    assert min(st["days"]) == (TODAY - timedelta(days=5)).isoformat()
    assert not os.path.exists(fe.store_path(data, a2))
    line = fe.log_line(out)
    assert line.startswith("ga4 first open events: apps 3, with GA4 2, fetched 1, fresh 0, no events 0, failed 0, "
                           "deferred 0, waiting 1, calls 3") and "example" not in line and "created" not in line
