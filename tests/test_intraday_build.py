"""📈 eCPM "same time yesterday" store (admob_iq/intraday_build.py), on SYNTHETIC data only: each build's point of
today's totals so far, by minute of the day in the report time zone; 8 days kept; the page payload; never for the
sample data; failure-isolated."""
import gzip
import json
import os
from datetime import datetime, timezone

from admob_iq import intraday_build as ib

TZ = "Asia/Kolkata"            # UTC+5:30


def _dash(today, rows_by_app, demo=False):
    pl = []
    for app, rows in rows_by_app.items():
        pl.append({"id": "u-" + app, "app": app, "daily": [[d, e, i, 0, 0, 0] for d, e, i in rows]})
    return {"today_date": today, "placements": pl, "is_demo": demo}


def _utc(h, m, day=6):
    return datetime(2026, 10, day, h, m, tzinfo=timezone.utc)


def test_points_by_local_minute_and_per_app(tmp_path):
    d = _dash("2026-10-06", {"Alpha": [("2026-10-05", 9_000_000, 3000), ("2026-10-06", 2_000_000, 1000)],
                             "Beta": [("2026-10-06", 1_000_000, 500)], "Idle": [("2026-10-06", 0, 0)]})
    st = ib.record(d, str(tmp_path), TZ, now=_utc(4, 30))            # 04:30 UTC = 10:00 IST
    pt = st["days"]["2026-10-06"]
    assert pt == [[600, 3_000_000, 1500, {"Alpha": [2_000_000, 1000], "Beta": [1_000_000, 500]}]]   # yesterday's row left out
    assert st["tz"] == TZ and st["since"] == "2026-10-06"
    # a second build later the same day adds a point; the same minute again replaces it
    d["placements"][0]["daily"][1][1:3] = [4_000_000, 2000]
    ib.record(d, str(tmp_path), TZ, now=_utc(5, 30))
    d["placements"][0]["daily"][1][1:3] = [4_500_000, 2100]
    st = ib.record(d, str(tmp_path), TZ, now=_utc(5, 30))
    assert [p[0] for p in st["days"]["2026-10-06"]] == [600, 660] and st["days"]["2026-10-06"][1][1:3] == [5_500_000, 2600]
    with open(tmp_path / "ecpm_intraday.json", encoding="utf-8") as f:
        assert json.load(f) == st


def test_keeps_eight_days_and_payload(tmp_path):
    for day in range(1, 11):
        d = _dash("2026-10-%02d" % day, {"Alpha": [("2026-10-%02d" % day, day * 1_000_000, day * 100)]})
        st = ib.record(d, str(tmp_path), TZ, now=_utc(6, 0, day))
    assert sorted(st["days"]) == ["2026-10-%02d" % k for k in range(3, 11)] and st["since"] == "2026-10-01"
    pl = ib.payload(st, "2026-10-10")
    assert (pl["today"], pl["yday"]) == ("2026-10-10", "2026-10-09")
    assert pl["t"] == [[690, 10_000_000, 1000]] and pl["y"] == [[690, 9_000_000, 900]]     # 06:00 UTC = 11:30 IST
    assert pl["apps"]["Alpha"] == {"t": [[690, 10_000_000, 1000]], "y": [[690, 9_000_000, 900]]}


def test_step_attaches_payload_never_for_demo_and_survives_a_bad_store(tmp_path):
    d = _dash("2026-10-06", {"Alpha": [("2026-10-06", 1_000_000, 100)]})
    ib.step(d, str(tmp_path), TZ, now=_utc(4, 30))
    assert d["ecpm_intraday"]["t"] == [[600, 1_000_000, 100]]
    line = ib.pop_line()
    assert line == "ecpm intraday: 1 points today, 0 yesterday, 1 days kept" and not any(c.isalpha() and c.isupper() for c in line)
    demo = _dash("2026-10-06", {"Alpha": [("2026-10-06", 1, 1)]}, demo=True)
    ib.step(demo, str(tmp_path / "demo"), TZ, now=_utc(4, 30))
    assert "ecpm_intraday" not in demo and not os.path.exists(tmp_path / "demo" / "ecpm_intraday.json")
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "ecpm_intraday.json").write_text("{not json", encoding="utf-8")
    d2 = _dash("2026-10-06", {"Alpha": [("2026-10-06", 1_000_000, 100)]})
    ib.step(d2, str(tmp_path / "bad"), TZ, now=_utc(4, 30))           # a broken file: a fresh store, not a failure
    assert d2["ecpm_intraday"]["t"] == [[600, 1_000_000, 100]]
    broken = {"today_date": "2026-10-06", "placements": [{"app": "A", "daily": [["2026-10-06", "x", 1]]}]}
    ib.step(broken, str(tmp_path / "x"), TZ, now=_utc(4, 30))
    assert "ecpm_intraday" not in broken and ib.pop_line() == "ecpm intraday skipped: ValueError"


def test_numbers_read_across_midnight_are_the_end_of_their_day(tmp_path):
    d = _dash("2026-10-06", {"Alpha": [("2026-10-06", 1_000_000, 100)]})
    ib.step(d, str(tmp_path), TZ, now=_utc(4, 30))
    ib.step(d, str(tmp_path), TZ, now=_utc(18, 34))                   # 00:04 on the 7th: not minute 4 of the 6th
    assert [p[0] for p in d["ecpm_intraday"]["t"]] == [600, 1439]


def test_the_points_kept_at_the_end_of_their_build_move_once(tmp_path):
    """13 Dec 2026: a point stood 25-50 minutes after AdMob was read; a numbers pass ends minutes after it, so the same minute of two
    days would not be the same moment of the numbers."""
    def build(start, total):                                          # (as the real clock writes it: "at" = the start)
        return {"at": start, "ok": True, "total": total, "s": {"setup": 4, "admob_fetch": 280, "repo_flush": 120, "ga4": 900}}
    old = {"v": 1, "tz": TZ, "since": "2026-10-04", "days": {
        "2026-10-04": [[600, 1, 1, {}]],                              # its build is not known any more
        # the day's first build and the one over its midnight, a minute apart; one not known; two in a queue
        "2026-10-05": [[22, 9, 9, {}], [23, 900, 900, {}], [500, 40, 40, {}], [632, 50, 50, {}], [668, 60, 60, {}]],
        "2026-10-06": [[63, 1, 1, {}]]}}
    (tmp_path / "ecpm_intraday.json").write_text(json.dumps(old))
    with gzip.open(tmp_path / "build_profile.json.gz", "wt") as f:
        json.dump({"history": [build("2026-10-04T18:30:30Z", 1440),   # 00:00:30 → 00:24:30
                               build("2026-10-05T04:23:20Z", 2400),   # 09:53:20 → 10:33:20
                               build("2026-10-05T05:05:40Z", 2000),   # 10:35:40 → 11:09:00
                               build("2026-10-05T18:16:00Z", 2280),   # 23:46:00 → 00:24:00
                               build("2026-10-05T19:02:00Z", 1980),   # 00:32:00 → 01:05:00
                               build("2026-10-06T04:52:00Z", 2400)]}, f)      # 10:22:00 → 11:02:00: the second point below is no old one
    d = _dash("2026-10-06", {"Alpha": [("2026-10-06", 2, 2)]})
    for now in (_utc(4, 30), _utc(5, 30), _utc(6, 30)):
        st = ib.record(d, str(tmp_path), TZ, now=now)
    assert {k: [p[:2] for p in v] for k, v in st["days"].items()} == {
        "2026-10-04": [[600, 1]], "2026-10-05": [[2, 9], [500, 40], [595, 50], [638, 60], [1428, 900]],
        "2026-10-06": [[34, 1], [600, 2], [660, 2], [720, 2]]}
    (tmp_path / "x").mkdir()                                          # no clock kept: they stay, nothing fails
    (tmp_path / "x" / "ecpm_intraday.json").write_text(json.dumps(old))
    assert [p[0] for p in ib.record(d, str(tmp_path / "x"), TZ, now=_utc(4, 30))["days"]["2026-10-05"]] == [22, 23, 500, 632, 668]
