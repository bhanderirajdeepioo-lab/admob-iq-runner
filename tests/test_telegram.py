"""Telegram (owner, 9 Dec 2026: "tg connect kr do / app live ye sab aa sake uspe / alert and all" → "Live revenue
summary"): an urgent AdMob / approved-range alert goes out ONCE, the live revenue summary is one silent message a day
that every build edits, and a failed Telegram call reaches the next build's health banner. Synthetic, hand-worked."""
from datetime import datetime, timedelta, timezone

from admob_iq import build_static as bs

T0 = datetime(2026, 12, 9, 5, 30, tzinfo=timezone.utc)          # 11:00 AM IST
CRIT = {"id": "u1", "place": "Home banner", "app": "A", "country": None, "severity": "critical", "started": "2026-12-08",
        "metrics": [{"message": "revenue −40%"}], "lost": 12}
WARN = {"id": "u2", "place": "Exit inter", "metric": "ecpm", "dir": "below", "severity": "warning",
        "message": "eCPM $1.00 — below approved range $2.00–$3.00"}
WATCH = {"id": "u3", "place": "Native", "metric": "ctr", "dir": "above", "severity": "watch", "message": "CTR high"}


def settings(dry=False):
    return {"notify_dry_run": dry, "telegram_token": "T", "telegram_chat": "C", "smtp": {}, "split": False}


def intraday(t_last=(660, 100_000_000, 40_000)):
    return {"today": "2026-12-09", "yday": "2026-12-08",
            "t": [[600, 50_000_000, 25_000], list(t_last)],
            "y": [[600, 40_000_000, 20_000], [720, 100_000_000, 50_000]],
            "apps": {"Bee": {"t": [[600, 20_000_000, 10_000], [t_last[0], 60_000_000, 25_000]],
                             "y": [[600, 10_000_000, 5_000], [720, 70_000_000, 30_000]]},
                     "Ant": {"t": [[600, 30_000_000, 15_000], [t_last[0], 40_000_000, 15_000]],
                             "y": [[600, 30_000_000, 15_000], [720, 30_000_000, 20_000]]}}}


def dash(items=(), ranges=(), today="2026-12-09", intra=None):
    d = {"alerts": {"items": list(items)}, "range_alerts": list(ranges), "today_date": today, "currency": "USD",
         "report_tz": "Asia/Calcutta", "report_tz_label": "India Standard Time (IST)",
         "kpis_by_range": {"yesterday": {"from": "2026-12-08", "to": "2026-12-08", "revenue": 123.456}}}
    if intra:
        d["ecpm_intraday"] = intra
    return d


class Tg:
    """The Telegram API as the build sees it: every call recorded; answers set per test."""
    def __init__(self, monkeypatch):
        self.sent, self.edits, self.status, self.edit_answer, self.mid = [], [], 200, {"status": 200}, 10
        monkeypatch.setattr(bs.notifier, "send_telegram", self.send)
        monkeypatch.setattr(bs.notifier, "edit_telegram", self.edit)
        monkeypatch.setattr(bs.notifier, "send_email", lambda subj, body, cfg, dry: {"channel": "email", "dry_run": True})

    def send(self, text, token, chat, dry, silent=False):
        if dry or not token:                       # the real one's answer without a bot
            return {"channel": "telegram", "dry_run": True, "text": text}
        self.sent.append((text, silent))
        self.mid += 1
        return {"channel": "telegram", "status": self.status, **({"message_id": self.mid} if self.status == 200 else {})}

    def edit(self, text, mid, token, chat):
        self.edits.append((text, mid))
        return dict({"channel": "telegram", "same": False}, **self.edit_answer)


def build(d, data, now, s=None):
    """The build's alerts step, as build_site runs it."""
    s = s or settings()
    res = bs.send_alerts(d, s, str(data), now=now)
    bs._telegram_step(d, str(data), s, res, now=now)
    return res


def test_the_live_summary_reads_the_today_tiles_numbers_the_same_way():
    txt = bs.live_text(dash(intra=intraday()))
    # yesterday at 11:00 AM = halfway between its 10:00 AM and 12:00 PM points: $70 on 35,000 impressions
    assert txt == ("📊 Live revenue · Wed 9 Dec · updated 11:00 AM IST\n"
                   "Today so far: $100.00 (▲ 42.9% vs $70.00 at this time yesterday)\n"
                   "eCPM: $2.50 (yesterday at this time $2.00)\n"
                   "Yesterday full day: $123.46\n"
                   "\n"
                   "Top apps today:\n"
                   "1. Bee: $60.00 (▲ 50.0%)\n"
                   "2. Ant: $40.00 (▲ 33.3%)")
    assert bs.live_text(dash()) is None                                          # no point today: nothing to send
    old = dash(intra=intraday())
    old["kpis_by_range"]["yesterday"]["to"] = "2026-12-07"                      # not yesterday's day: no such line
    assert "Yesterday full day" not in bs.live_text(old)
    assert bs.live_text(dash(today="2026-12-10", intra=intraday())) is None      # yesterday's points: not today
    no_y = intraday()
    no_y["y"], no_y["apps"]["Bee"]["y"] = [], []
    assert bs.live_text(dash(intra=no_y)).split("\n")[1:3] == ["Today so far: $100.00", "eCPM: $2.50"]


def test_same_time_yesterday_follows_the_tile_rules():
    pts = [[0, 1, 1], [300, 5, 5]]
    assert bs._intra_at(pts, 300) == (5, 5)                  # its own point
    assert bs._intra_at(pts, 60) == (1, 1)                   # two points 5 h apart: the last one ≤ 90 min before
    assert bs._intra_at(pts, 120) is None                    # … and none past 90 min
    assert bs._intra_at(pts, 350) == (5, 5) and bs._intra_at(pts, 400) is None
    assert bs._intra_at([[0, 0, 0], [180, 9, 9]], 60) == (3, 3)   # ≤ 3 h apart: in between


def test_an_admob_alert_goes_to_telegram_once_and_again_only_after_it_was_gone(tmp_path, monkeypatch):
    tg = Tg(monkeypatch)
    d = dash(items=[CRIT], ranges=[WARN, WATCH])
    build(d, tmp_path, T0)
    assert len(tg.sent) == 1 and "Home banner" in tg.sent[0][0] and "Exit inter" in tg.sent[0][0]
    assert "Native" not in tg.sent[0][0] and tg.sent[0][1] is False              # a watch stays off; alerts ring
    build(d, tmp_path, T0 + timedelta(hours=1))
    assert len(tg.sent) == 1                                                       # still on: not again
    build(dash(), tmp_path, T0 + timedelta(hours=2))                               # gone …
    build(d, tmp_path, T0 + timedelta(days=2))                                     # … back within 3 days: same one
    assert len(tg.sent) == 1
    build(dash(), tmp_path, T0 + timedelta(days=2, hours=1))
    build(d, tmp_path, T0 + timedelta(days=5, hours=1))                            # gone 3 days (no build between)
    assert len(tg.sent) == 2
    worse = dict(WARN, severity="critical")                                        # worse = another alert
    build(dash(items=[CRIT], ranges=[worse]), tmp_path, T0 + timedelta(days=5, hours=2))
    assert len(tg.sent) == 3 and "Exit inter" in tg.sent[2][0] and "Home banner" not in tg.sent[2][0]


def test_a_failed_send_goes_again_and_a_dry_run_counts_as_sent(tmp_path, monkeypatch):
    tg = Tg(monkeypatch)
    d = dash(items=[CRIT])
    build(d, tmp_path, T0, settings(dry=True))                                     # dry run: counted as sent
    build(d, tmp_path, T0 + timedelta(hours=1))                                    # switched on: no backlog
    assert tg.sent == []
    d2 = dash(items=[CRIT, dict(CRIT, id="u9", place="Splash inter")])
    tg.status = 429
    build(d2, tmp_path, T0 + timedelta(hours=2))
    tg.status = 200
    build(d2, tmp_path, T0 + timedelta(hours=3))
    build(d2, tmp_path, T0 + timedelta(hours=4))
    assert [("Splash inter" in t, "Home banner" in t) for t, _ in tg.sent] == [(True, False), (True, False)]


def test_the_live_summary_is_one_silent_message_a_day_edited_at_every_build(tmp_path, monkeypatch, capsys):
    tg = Tg(monkeypatch)
    build(dash(intra=intraday()), tmp_path, T0)
    assert len(tg.sent) == 1 and tg.sent[0][1] is True and tg.sent[0][0].startswith("📊 Live revenue")
    build(dash(intra=intraday((720, 120_000_000, 50_000))), tmp_path, T0 + timedelta(hours=1))
    assert len(tg.sent) == 1 and tg.edits[-1][1] == 11 and "updated 12:00 PM IST" in tg.edits[-1][0]
    tg.edit_answer = {"status": 400}                                               # the owner deleted it: a new one
    build(dash(intra=intraday((780, 130_000_000, 55_000))), tmp_path, T0 + timedelta(hours=2))
    assert len(tg.sent) == 2 and bs._tg_state(str(tmp_path))["live"] == {"day": "2026-12-09", "mid": 12}
    tg.edit_answer = {"status": 400, "same": True}                                 # the same text: fine, no new one
    build(dash(intra=intraday((780, 130_000_000, 55_000))), tmp_path, T0 + timedelta(hours=3))
    assert len(tg.sent) == 2 and "fail" not in bs._tg_state(str(tmp_path))
    tg.edit_answer = {"status": 429}                                               # Telegram busy: no second message …
    build(dash(intra=intraday((840, 140_000_000, 60_000))), tmp_path, T0 + timedelta(hours=4))
    assert len(tg.sent) == 2
    capsys.readouterr()
    bs._telegram_fault_line(str(tmp_path), settings())                            # … and the next build's banner says so
    assert capsys.readouterr().err == "telegram skipped: HTTP429\n"
    def down(*a):
        raise OSError("no network")
    monkeypatch.setattr(bs.notifier, "edit_telegram", down)                      # no network: no second message
    build(dash(intra=intraday((870, 145_000_000, 62_000))), tmp_path, T0 + timedelta(hours=4, minutes=30))
    assert len(tg.sent) == 2 and bs._tg_state(str(tmp_path))["fail"]["err"] == "OSError"
    monkeypatch.setattr(bs.notifier, "edit_telegram", tg.edit)
    tg.edit_answer = {"status": 200}
    build(dash(intra=intraday((900, 150_000_000, 65_000))), tmp_path, T0 + timedelta(hours=5))
    bs._telegram_fault_line(str(tmp_path), settings())
    assert capsys.readouterr().err == ""                                           # fixed: the line goes away
    nxt = {"today": "2026-12-10", "yday": "2026-12-09", "t": [[30, 1_000_000, 500]], "y": [], "apps": {}}
    build(dash(today="2026-12-10", intra=nxt), tmp_path, T0 + timedelta(hours=14))
    assert len(tg.sent) == 3 and tg.sent[2][1] is True and "Thu 10 Dec" in tg.sent[2][0]   # a new day: a new message


def test_a_dry_run_or_a_partner_build_never_sends_the_summary_or_shows_a_failure(tmp_path, monkeypatch, capsys):
    tg = Tg(monkeypatch)
    tg.edit_answer, tg.status = {"status": 500}, 500
    build(dash(intra=intraday()), tmp_path, T0)                                    # live, failing
    assert bs._tg_state(str(tmp_path))["fail"]["err"] == "HTTP500"
    capsys.readouterr()
    bs._telegram_fault_line(str(tmp_path), settings(dry=True))                    # switched to dry: no old banner
    assert capsys.readouterr().err == ""
    bs._telegram_fault_line(str(tmp_path), settings())
    assert capsys.readouterr().err == "telegram skipped: HTTP500\n"
    build(dash(intra=intraday()), tmp_path, T0 + timedelta(hours=1), settings(dry=True))
    assert len(tg.sent) == 1 and "fail" not in bs._tg_state(str(tmp_path))       # dry: no call, the failure cleared
    s = dict(settings(), telegram_token="")                                        # no bot yet: no call at all …
    build(dash(items=[CRIT], intra=intraday()), tmp_path, T0 + timedelta(hours=2), s)
    assert len(tg.sent) == 1 and tg.edits == []
    tg.status = 200                                                                # … so the bot's first build sends it
    build(dash(items=[CRIT], intra=intraday()), tmp_path, T0 + timedelta(hours=3))
    assert [("Home banner" in t, silent) for t, silent in tg.sent[1:]] == [(True, False), (False, True)]


def test_the_build_runs_the_telegram_step_after_the_alerts_and_its_line_before_the_banner():
    import os
    src = open(os.path.join(os.path.dirname(bs.__file__), "build_static.py"), encoding="utf-8").read()
    body = src[src.index("def build("):]
    i_f, i_h = body.index("_telegram_fault_line(data_dir, s)"), body.index("health.attach(dashboard)")
    i_a, i_m = body.index("alerts = send_alerts(dashboard, s, data_dir)"), body.index("_uninstall_mark_sent(dashboard, data_dir, s, alerts)")
    i_t = body.index("_telegram_step(dashboard, data_dir, s, alerts)")
    assert i_f < i_h < i_a < i_m < i_t


def test_a_cards_moving_start_or_easing_never_sends_it_again_and_worse_does(tmp_path, monkeypatch):
    tg = Tg(monkeypatch)
    build(dash(items=[CRIT]), tmp_path, T0)
    build(dash(items=[dict(CRIT, started="2026-12-06")]), tmp_path, T0 + timedelta(hours=1))   # start moved
    build(dash(items=[dict(CRIT, severity="warning")]), tmp_path, T0 + timedelta(hours=2))     # easing
    build(dash(items=[CRIT]), tmp_path, T0 + timedelta(days=3, hours=1))                       # still the same one
    assert len(tg.sent) == 1
    w = dict(CRIT, id="u7", place="Rewarded", severity="warning")
    build(dash(items=[w]), tmp_path, T0 + timedelta(days=3, hours=2))
    build(dash(items=[dict(w, severity="critical")]), tmp_path, T0 + timedelta(days=3, hours=3))  # worse: news
    assert [("Rewarded" in t, "[CRITICAL]" in t) for t, _ in tg.sent[1:]] == [(True, False), (True, True)]


def test_a_broken_summary_keeps_the_sent_marks_and_shows_the_failure(tmp_path, monkeypatch):
    tg = Tg(monkeypatch)

    def broken(d, top=5):
        raise KeyError("t")
    monkeypatch.setattr(bs, "live_text", broken)
    build(dash(items=[CRIT], intra=intraday()), tmp_path, T0)
    build(dash(items=[CRIT], intra=intraday()), tmp_path, T0 + timedelta(hours=1))
    assert len(tg.sent) == 1 and bs._tg_state(str(tmp_path))["fail"]["err"] == "KeyError"
