"""💱 One $→₹ rate per month (owner, 28 Nov 2026: the finance site's month rate is the truth; Settings can change it):
the month table (value_build.fx_month_table: manual > finance > sheet > auto), the finance site's month rates
(value_build.fetch_fx_finance, HTTP mocked), the lookup every dated number takes (engine.value._fx_fn through
value_build._load_fx), the $ view's spend (build_static._spend_daily_dated + engine.roas.build_roas spend_fx), the
build step with its health lines, the ECB series refilled from the first AdMob day, and the ROI lifetime ₹
(roi_build._life_inr). Every month, rate, id, token and amount here is SYNTHETIC; the expected numbers are worked out
by hand (not through the code under test)."""

import json
import os
from datetime import date, datetime, timezone

import pytest
import requests

from admob_iq import health, roi_build as rb, value_build as vb
from admob_iq.build_static import _first_day, _fx_month_off, _fx_month_step, _spend_daily_dated, _spend_to_usd
from admob_iq.engine import value as val
from admob_iq.engine.roas import build_roas

INR = 1_000_000                                       # ₹1 in micros
TOK, ACCT, DB = "tok-SYNTH-0123456789abcdef", "acct0000synth1111", "db0000synth2222"
ENV = {"CLOUDFLARE_API_TOKEN": TOK, "CLOUDFLARE_ACCOUNT_ID": ACCT, "FIN_D1_ID": DB}
AT = datetime(2026, 11, 28, 6, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clean():
    health.FAULTS.clear()
    yield
    health.FAULTS.clear()


def world(tmp_path, cfg=None, fin=None, series=None, raw_cfg=None):
    """data/ (+ config/ next to it, as the build has them) with the files given."""
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    if cfg is not None or raw_cfg is not None:
        (tmp_path / "config").mkdir(exist_ok=True)
        (tmp_path / "config" / vb.FX_MONTH_CFG).write_text(raw_cfg if raw_cfg is not None else json.dumps(cfg))
    if fin is not None:
        (data / vb.FX_FIN_FILE).write_text(json.dumps(fin))
    if series is not None:
        (data / vb.FX_FILE).write_text(json.dumps({"INR": series, "_ts": 1}))
    return str(data)


# ── the month table ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_precedence_manual_finance_sheet_auto_and_the_auto_mean(tmp_path):
    # auto, by hand: Jan ₹80 and ₹100 days → (80 + 100) / 2 = 90 (each day inverted first; inverting the mean of
    # 0.0125 and 0.01 would give 88.89); Feb 80; Mar 64; Apr (the current month, to date) 100
    series = {"2026-01-05": 1 / 80, "2026-01-06": 1 / 100, "2026-02-02": 1 / 80, "2026-03-02": 1 / 64,
              "2026-04-01": 1 / 100}
    data = world(tmp_path, cfg={"v": 1, "sheet": {"2026-01": 70, "2026-02": 71, "2026-03": 72}, "manual": {"2026-03": 60}},
                 fin={"v": 1, "at": "2026-04-10T01:00:00Z", "r": {"2026-02": 75, "2026-03": 76}}, series=series)
    tab, bad, odd = vb.fx_month_table(data, "2026-01-15", date(2026, 4, 10))
    assert bad == 0
    assert odd == 3        # Jan sheet 70 vs 90, Feb finance 75 vs 80, Mar manual 60 vs 64: each more than 5% off (kept)
    assert tab["r"] == {"2026-01": 70.0, "2026-02": 75.0, "2026-03": 60.0, "2026-04": 100.0}
    assert tab["src"] == {"2026-01": "sheet", "2026-02": "finance", "2026-03": "manual", "2026-04": "auto"}
    assert tab["prov"] == "2026-04" and tab["fin_at"] == "2026-04-10T01:00:00Z" and tab["v"] == 1
    assert tab["cfg"] == {"sheet": {"2026-01": 70.0, "2026-02": 71.0, "2026-03": 72.0}, "manual": {"2026-03": 60.0}}
    only_auto, _, odd = vb.fx_month_table(world(tmp_path / "a", series=series), "2026-01-15", date(2026, 4, 10))
    assert odd == 0
    assert only_auto["r"] == {"2026-01": 90.0, "2026-02": 80.0, "2026-03": 64.0, "2026-04": 100.0}
    assert set(only_auto["src"].values()) == {"auto"} and only_auto["fin_at"] is None
    assert only_auto["cfg"] == {"sheet": {}, "manual": {}}


def test_every_month_from_the_first_data_month_to_the_current_one(tmp_path):
    """A month no source has takes the nearest earlier month's rate (the current month before its first ECB day), one
    before every covered month the first covered month's; months outside first … today are not in the table (a rate
    typed for them stays in cfg, so Settings never drops it)."""
    data = world(tmp_path, cfg={"sheet": {"2025-06": 70}, "manual": {"2026-05": 60}},
                 series={"2025-12-01": 1 / 80, "2026-01-05": 1 / 100})
    tab, bad, odd = vb.fx_month_table(data, "2025-11-20", date(2026, 2, 1))
    assert bad == odd == 0
    assert tab["r"] == {"2025-11": 80.0, "2025-12": 80.0, "2026-01": 100.0, "2026-02": 100.0}
    assert tab["src"] == {"2025-11": "auto", "2025-12": "auto", "2026-01": "auto", "2026-02": "auto"}
    assert tab["prov"] == "2026-02" and list(tab["r"]) == sorted(tab["r"])
    assert tab["cfg"] == {"sheet": {"2025-06": 70.0}, "manual": {"2026-05": 60.0}}
    # the year turns over; without a first day the table starts at the first month any source has
    across, _, _ = vb.fx_month_table(world(tmp_path / "y", series={"2025-11-03": 1 / 125}), None, "2026-01-02")
    assert across["r"] == {"2025-11": 125.0, "2025-12": 125.0, "2026-01": 125.0}
    # nothing to give at all: an empty table (build_static then ships no key)
    empty, bad, odd = vb.fx_month_table(world(tmp_path / "e"), "2026-01-01", date(2026, 2, 1))
    assert (empty["r"], empty["src"], empty["prov"], bad, odd) == ({}, {}, "2026-02", 0, 0)


def test_invalid_input_is_left_out_and_counted(tmp_path):
    sheet = {"2026-1": 70, "2026-13": 70, "2026-00": 70, "2026-02": "75", "2026-03": True, "2026-04": 49.99,
             "2026-05": 200.01, "2026-06": None, "2026-07": float("nan"), "2026-08": float("inf"), "2026-09": 50,
             "2026-10": 200}
    data = world(tmp_path, cfg={"v": 1, "sheet": sheet, "manual": {"2026-09": 80}, "Sheet": {"2026-09": 81}},
                 fin={"v": 1, "at": "x", "r": {"2026-10": 300, "2026-09": 120}})
    tab, bad, _ = vb.fx_month_table(data, "2026-09-01", date(2026, 10, 3))
    assert bad == 10 + 1 + 1                        # 10 sheet entries + the unknown key "Sheet" + the finance 300
    assert tab["cfg"] == {"sheet": {"2026-09": 50.0, "2026-10": 200.0}, "manual": {"2026-09": 80.0}}   # the edges count
    assert tab["r"] == {"2026-09": 80.0, "2026-10": 200.0} and tab["src"] == {"2026-09": "manual", "2026-10": "sheet"}
    assert tab["fin_at"] == "x"                     # a finance rate was read (and lost to manual there)
    for i, raw in enumerate(("{not json", "[1, 2]", '"text"')):     # a config file that is no map: one, nothing used
        t, b, _ = vb.fx_month_table(world(tmp_path / ("r%d" % i), raw_cfg=raw, series={"2026-01-02": 0.01}),
                                 "2026-01-01", date(2026, 1, 5))
        assert b == 1 and t["r"] == {"2026-01": 100.0} and t["cfg"] == {"sheet": {}, "manual": {}}, raw
    t, b, _ = vb.fx_month_table(world(tmp_path / "l", cfg={"sheet": [70], "manual": "80"}), None, None)
    assert b == 2 and t["r"] == {}


# ── the lookup every dated number takes ─────────────────────────────────────────────────────────────────────────────
DASH = {"usd_inr": 90.0, "fx_month": {"r": {"2026-01": 80.0, "2026-02": 100.0}}}


def test_load_fx_hands_the_month_table_on_and_fx_fn_takes_it_first(tmp_path):
    data = world(tmp_path, series={"2026-01-02": 0.011, "2026-03-02": 0.0105})
    fx = vb._load_fx(data, DASH, "INR")
    assert fx["month"] == {"2026-01": 1 / 80, "2026-02": 1 / 100} and fx["mode"] == "dated"
    f, mode = val._fx_fn(fx, "INR")
    assert mode == "dated"
    assert f(date(2026, 1, 15)) == 1 / 80 and f(date(2026, 1, 2)) == 1 / 80      # the month's rate, not the day's
    assert f(date(2026, 2, 28)) == 1 / 100
    assert f(date(2026, 3, 10)) == 0.0105                                         # a month the table has not: the day's
    assert f(date(2025, 12, 1)) == 0.011                                          # before the series: its first rate
    # no series yet, a table: the month's rate, else the one current rate
    g, mode = val._fx_fn(vb._load_fx(world(tmp_path / "n"), DASH, "INR"), "INR")
    assert mode == "dated" and g(date(2026, 1, 9)) == 1 / 80 and g(date(2026, 3, 9)) == pytest.approx(1 / 90)
    # the table is ₹ per $: another spend currency never takes it; USD needs no rate; no table: each day's own (as before)
    assert vb._load_fx(data, DASH, "EUR")["month"] == {}
    assert val._fx_fn(fx, "USD")[0](date(2026, 1, 5)) == 1.0
    old = vb._load_fx(data, {"usd_inr": 90.0}, "INR")
    assert old["month"] == {} and val._fx_fn(old, "INR")[0](date(2026, 1, 15)) == 0.011
    assert vb._load_fx(world(tmp_path / "z"), {"usd_inr": 90.0}, "INR")["mode"] == "one"
    # the readers take it from the build's dashboard with no edit of their own: CPI vs eCPM, and the prepass that
    # ROI, Install value, Breakeven and the forecast share
    from admob_iq import cpi_build
    assert cpi_build._fx(data, DASH)(date(2026, 1, 15)) == 1 / 80
    pre = vb.prepass(data, [], {}, DASH, {}, {})
    assert pre["fx"]["month"] == {"2026-01": 1 / 80, "2026-02": 1 / 100}
    assert val._fx_fn(pre["fx"], "INR")[0](date(2026, 2, 3)) == 1 / 100


SID = "com.example.alpha"
SPEND = {"v": 2, "currency_src": "INR", "fx": {}, "daily": {SID: {"2026-01-30": 8_000 * INR, "2026-02-02": 10_000 * INR}},
         "installs": {}, "convval": {}, "convval_day1": {}, "campaigns": {}}
IDS = {"ca-app-pub-0000000000000009~1000000009": SID}
CATALOG = [{"app_id": "ca-app-pub-0000000000000009~1000000009", "app_name": "Alpha Synth", "rev": 10,
            "account_id": "pub-0000000000000009"}]


def test_dollar_spend_takes_each_days_month_rate_and_says_so(tmp_path, capsys):
    data = world(tmp_path, series={"2026-01-30": 0.011, "2026-02-02": 0.0105})
    dated = _spend_daily_dated(SPEND, data, DASH)
    # by hand: ₹8,000 ÷ 80 = $100 (30 Jan) · ₹10,000 ÷ 100 = $100 (2 Feb) — not the days' own 0.011 / 0.0105
    assert dated == {SID: {"2026-01-30": 100 * INR, "2026-02-02": 100 * INR}}
    assert _spend_daily_dated(SPEND, data)[SID]["2026-01-30"] == 88 * INR     # no table: the day's own rate (as before)
    capsys.readouterr()
    assert _fx_month_off(SPEND, dated, DASH["fx_month"]) == 0                   # $ × the month rate = the bill
    assert capsys.readouterr().err == ""
    assert _fx_month_off(SPEND, {SID: {**dated[SID], "2026-02-02": 102 * INR}}, DASH["fx_month"]) == 1
    march = {**SPEND, "daily": {SID: {"2026-03-02": 5_000 * INR}}}
    assert _fx_month_off(march, {SID: {"2026-03-02": 50 * INR}}, DASH["fx_month"]) == 1   # a day the table has not
    lines = capsys.readouterr().err.splitlines()
    assert lines == ["fx spend check skipped: DataWarning"] * 2        # one per check, its own step (not "fx month")
    for line in lines:
        health.scan(line)
    assert health.FAULTS == {"fx spend check": "DataWarning"}
    usd = _spend_to_usd(SPEND, 1 / 90)
    r = build_roas(usd, IDS, CATALOG, daily_dated=dated, spend_fx="month")
    assert r["spend_fx"] == "month" and r["by_app"]["Alpha Synth"]["daily_dated"] == dated[SID]
    assert build_roas(usd, IDS, CATALOG, daily_dated=dated)["spend_fx"] == "dated"
    assert "spend_fx" not in build_roas(usd, IDS, CATALOG)
    for d, v in r["by_app"]["Alpha Synth"]["daily"].items():                   # ₹ = "daily" × usd_inr: the exact bill
        assert abs(v * 90.0 / 1e6 - SPEND["daily"][SID][d] / 1e6) < 0.01, d


# ── the finance site's month rates ──────────────────────────────────────────────────────────────────────────────────
class Res:
    def __init__(self, status, body=None, bad_json=False):
        self.status_code, self.body, self.bad_json = status, body, bad_json

    def json(self):
        if self.bad_json:
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
        return self.body


def d1(rows, success=True):
    return {"success": success, "errors": [], "messages": [], "result": [{"results": rows, "success": success,
                                                                           "meta": {"rows_read": len(rows)}}]}


# the answer's rows as FIN_SQL selects them: id + the two rates (a = adRate, m = metaRate; None = not in that row's json)
ROWS = [{"id": "2026-01", "a": 61.5, "m": 62},
        {"id": "2026-02", "a": None, "m": 57.25},                              # no adRate: metaRate
        {"id": "2026-03", "a": None, "m": None},                               # not filled in yet: no rate, not counted
        {"id": "2026-04", "a": 5000, "m": 59},                                 # a typo adRate: metaRate
        {"id": "2026-05", "a": 5000, "m": None},                               # counted
        {"id": "2026-5", "a": 80, "m": None},                                  # counted (month)
        ["2026-06", 80, None],                                                 # counted (no row object)
        {"id": "2026-07", "a": "80", "m": None}]                               # counted (a text)


def poster(*answers):
    """A fake requests.post answering in order (a raise when the answer is an exception); calls recorded."""
    calls, todo = [], list(answers)

    def post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        a = todo.pop(0)
        if isinstance(a, BaseException):
            raise a
        return a
    post.calls = calls
    return post


def test_finance_read_writes_the_months_and_counts_the_invalid(tmp_path):
    data = world(tmp_path)
    post = poster(Res(200, d1(ROWS)))
    assert vb.fetch_fx_finance(data, env=ENV, post=post, now=AT) == 4
    assert post.calls == [{"url": "https://api.cloudflare.com/client/v4/accounts/%s/d1/database/%s/query" % (ACCT, DB),
                           "json": {"sql": "SELECT id, json_extract(json,'$.adRate') AS a, json_extract(json,'$.metaRate') AS m "
                                            "FROM docs WHERE col = ? AND json_valid(json)", "params": ["months"]},
                           "headers": {"Authorization": "Bearer " + TOK}, "timeout": 10}]
    with open(os.path.join(data, vb.FX_FIN_FILE)) as f:
        assert json.load(f) == {"v": 1, "at": "2026-11-28T06:00:00Z",
                                "r": {"2026-01": 61.5, "2026-02": 57.25, "2026-04": 59.0}}
    tab, bad, _ = vb.fx_month_table(data, "2026-01-02", date(2026, 4, 2))
    assert tab["r"] == {"2026-01": 61.5, "2026-02": 57.25, "2026-03": 57.25, "2026-04": 59.0} and bad == 0
    assert tab["src"]["2026-01"] == "finance" and tab["src"]["2026-03"] == "auto" and tab["fin_at"] == "2026-11-28T06:00:00Z"
    # one retry: a 5xx, then the answer
    post = poster(Res(503), Res(200, d1(ROWS[:1])))
    assert vb.fetch_fx_finance(data, env=ENV, post=post, now=AT) == 0 and len(post.calls) == 2


@pytest.mark.parametrize("answers, exc", [
    ((Res(403), Res(403)), vb.FinanceHTTPError),
    ((requests.exceptions.ReadTimeout("read timed out: /accounts/%s/d1/database/%s" % (ACCT, DB)),) * 2,
     requests.exceptions.ReadTimeout),
    ((Res(200, bad_json=True), Res(200, bad_json=True)), ValueError),
    ((Res(200, d1(ROWS, success=False)), Res(200, {"result": "x", "success": True})), ValueError),
    ((Res(200, d1([])), Res(200, d1([{"id": "2026-03", "a": None, "m": None}, {"id": "2026-05", "a": 5000, "m": None}]))),
     vb.FinanceEmptyError),                                                   # a 200 with no usable rate: never written
])
def test_a_failed_finance_read_raises_after_one_retry_and_keeps_the_last_good_copy(tmp_path, answers, exc):
    good = {"v": 1, "at": "2026-11-27T06:00:00Z", "r": {"2026-01": 61.5}}
    data = world(tmp_path, fin=good)
    post = poster(*answers)
    with pytest.raises(exc):
        vb.fetch_fx_finance(data, env=ENV, post=post, now=AT)
    assert len(post.calls) == 2
    with open(os.path.join(data, vb.FX_FIN_FILE)) as f:
        assert json.load(f) == good


def test_a_missing_secret_asks_nothing(tmp_path):
    post = poster()
    for k in ENV:
        with pytest.raises(vb.FinanceEnvError):
            vb.fetch_fx_finance(world(tmp_path), env={**ENV, k: "  "}, post=post)
    with pytest.raises(vb.FinanceEnvError):
        vb.fetch_fx_finance(world(tmp_path), env={}, post=post)
    assert post.calls == [] and not os.path.exists(os.path.join(world(tmp_path), vb.FX_FIN_FILE))


# ── the build step: the table, its health lines, nothing secret printed ────────────────────────────────────────────
def _step(tmp_path, monkeypatch, capsys, answers=None, env=ENV, cfg=None, fetch=True):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    post = poster(*(answers or ()))
    monkeypatch.setattr(requests, "post", post)
    data = world(tmp_path, cfg=cfg, fin={"v": 1, "at": "2026-11-27T06:00:00Z", "r": {"2026-10": 78.0}},
                 series={"2026-10-05": 1 / 80, "2026-11-02": 1 / 80})
    dash = {}
    _fx_month_step(dash, data, "2026-10-05", date(2026, 11, 28), fetch=fetch)
    cap = capsys.readouterr()
    for line in cap.err.splitlines():
        health.scan(line)
    for s in (TOK, ACCT, DB):
        assert s not in cap.out + cap.err
    return dash, cap.err.splitlines(), post


def test_the_step_builds_the_table_and_a_failed_read_is_one_health_line(tmp_path, monkeypatch, capsys):
    dash, lines, post = _step(tmp_path, monkeypatch, capsys, answers=[Res(200, d1([{"id": "2026-11", "a": 79.0, "m": None}]))])
    assert lines == [] and health.FAULTS == {} and len(post.calls) == 1
    assert dash["fx_month"]["r"] == {"2026-10": 80.0, "2026-11": 79.0}        # the fresh read replaced the old copy
    assert dash["fx_month"]["src"] == {"2026-10": "auto", "2026-11": "finance"}
    for answers, err in (([Res(403), Res(403)], "FinanceHTTPError"),
                         ([requests.exceptions.ConnectTimeout("to /accounts/%s/d1/database/%s" % (ACCT, DB))] * 2,
                          "ConnectTimeout"),
                         ([Res(200, d1([]))] * 2, "FinanceEmptyError")):     # a 200 with no rate: the last good copy too
        health.FAULTS.clear()
        dash, lines, post = _step(tmp_path / err, monkeypatch, capsys, answers=answers)
        assert lines == ["fx finance skipped: " + err] and health.FAULTS == {"fx finance": err}
        assert dash["fx_month"]["r"] == {"2026-10": 78.0, "2026-11": 80.0}    # the last good copy
        assert dash["fx_month"]["src"] == {"2026-10": "finance", "2026-11": "auto"}


def test_the_step_without_secrets_bad_input_or_no_read(tmp_path, monkeypatch, capsys):
    dash, lines, post = _step(tmp_path / "a", monkeypatch, capsys, env={})
    assert lines == ["fx finance skipped: FinanceEnvError"] and post.calls == [] and dash["fx_month"]["r"]
    health.FAULTS.clear()
    dash, lines, post = _step(tmp_path / "b", monkeypatch, capsys, fetch=False, cfg={"manual": {"2026-11": 500}})
    assert lines == ["fx month skipped: DataWarning"] and health.FAULTS == {"fx month": "DataWarning"}
    assert post.calls == [] and dash["fx_month"]["src"]["2026-11"] == "auto"   # the typo never used
    health.FAULTS.clear()
    empty = {}
    _fx_month_step(empty, world(tmp_path / "c"), "2026-10-05", date(2026, 11, 28), fetch=False)
    assert empty == {} and capsys.readouterr().err == ""                      # no rate at all: no key, no line


def test_a_rate_far_from_the_ecb_mean_is_kept_and_flagged_with_its_own_line(tmp_path, capsys):
    """A manual / finance / sheet rate in use more than 5% off its month's ECB mean (₹80 every month here): kept as it is,
    ONE amber line "fx rate check skipped: DataWarning" — its own step, apart from the invalid-input line. Exactly 5% (84,
    76) is not flagged; 84.01 is; a rate that lost to a higher source, or a month without an ECB day, is not checked."""
    series = {"2026-08-03": 1 / 80, "2026-09-01": 1 / 80, "2026-10-01": 1 / 80}
    data = world(tmp_path, cfg={"sheet": {"2026-09": 76, "2026-08": 99}, "manual": {"2026-08": 84, "2026-11": 99}},
                 fin={"v": 1, "at": "2026-11-27T06:00:00Z", "r": {"2026-10": 84.01}}, series=series)
    tab, bad, odd = vb.fx_month_table(data, "2026-08-03", date(2026, 11, 28))
    assert (bad, odd) == (0, 1)                                    # Oct only (Nov 99: no ECB day in Nov to judge it by)
    assert tab["r"] == {"2026-08": 84.0, "2026-09": 76.0, "2026-10": 84.01, "2026-11": 99.0}   # kept
    assert tab["src"] == {"2026-08": "manual", "2026-09": "sheet", "2026-10": "finance", "2026-11": "manual"}
    dash = {}
    _fx_month_step(dash, data, "2026-08-03", date(2026, 11, 28), fetch=False)
    lines = capsys.readouterr().err.splitlines()
    assert lines == ["fx rate check skipped: DataWarning"] and dash["fx_month"]["r"]["2026-10"] == 84.01
    with open(os.path.join(os.path.dirname(data), "config", vb.FX_MONTH_CFG), "w") as f:       # + an invalid entry
        json.dump({"sheet": {"2026-09": 76, "2026-13": 80}, "manual": {"2026-08": 84}}, f)
    _fx_month_step({}, data, "2026-08-03", date(2026, 11, 28), fetch=False)
    lines = capsys.readouterr().err.splitlines()
    assert lines == ["fx month skipped: DataWarning", "fx rate check skipped: DataWarning"]
    for line in lines:
        health.scan(line)
    assert health.FAULTS == {"fx month": "DataWarning", "fx rate check": "DataWarning"}       # two amber lines, apart


# ── the ECB series from the first AdMob day ─────────────────────────────────────────────────────────────────────────
def test_the_series_is_refilled_from_an_earlier_start(tmp_path):
    calls = []

    class R:
        def json(self):
            return {"rates": {"2026-01-15": {"USD": 0.0125}, "2026-03-03": {"USD": 0.01}}}

    def get(url, timeout=None):
        calls.append(url)
        return R()
    data = str(tmp_path)
    with open(os.path.join(data, vb.FX_FILE), "w") as f:
        json.dump({"INR": {"2026-03-02": 0.011}, "_ts": 1}, f)
    assert vb.update_fx_series(data, "INR", "2026-01-15", date(2026, 3, 3), get=get, now=1_800_000_000) == 2
    assert calls[0].split("/v1/")[1].startswith("2026-01-15..2026-03-03")       # 46 days before the series: from start
    with open(os.path.join(data, vb.FX_FILE)) as f:
        assert json.load(f)["INR"] == {"2026-01-15": 0.0125, "2026-03-02": 0.011, "2026-03-03": 0.01}
    with open(os.path.join(data, vb.FX_FILE), "w") as f:
        json.dump({"INR": {"2026-03-02": 0.011}, "_ts": 1}, f)
    vb.update_fx_series(data, "INR", "2026-02-24", date(2026, 3, 3), get=get, now=1_800_000_000)
    assert calls[1].split("/v1/")[1].startswith("2026-03-03..")                 # ≤ 7 days (a weekend / holiday): as before


def test_the_first_placements_day():
    pl = [{"daily": [["2026-02-01", 1, 2]]}, {"daily": [["2026-01-15", 1, 2], ["2026-01-16", 1, 2]]}, {"daily": []}, {}]
    assert _first_day({"placements": pl}) == "2026-01-15"
    assert _first_day({}) is None and _first_day({"placements": [{"daily": [[]]}]}) is None and _first_day(None) is None


# ── G9: an app's lifetime revenue in ₹ at each day's month rate ─────────────────────────────────────────────────────
def test_lifetime_revenue_in_rupees_at_each_days_month_rate():
    life = [["2026-01-31", 10.0, 1.0, 80.0], ["2026-02-01", 5.0, 0.0, 0.0], ["2026-03-09", 0, 2.0, 200.0]]
    month = {"2026-01": 1 / 80, "2026-02": 1 / 100}
    assert rb._life_inr(life, month) == [1300.0]                    # 10 × 80 + 5 × 100 (a spend-only day needs no rate)
    assert rb._life_inr(life, {}) == [] and rb._life_inr(life, None) == []
    assert rb._life_inr(life + [["2026-03-10", 1.0, 0, 0]], month) == []        # revenue in a month the table has not
    assert rb._life_inr([], month) == [0.0]
