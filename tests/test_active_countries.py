"""🌍 The Overview row by country (active_build.country_step), offline with SYNTHETIC records of fetch.ga4_retcc: what each
array holds, what is null instead of 0, the scaling of a day GA4 named only partly, and that a failure costs the filter only."""
import gzip
import json
import os
from datetime import date, timedelta

import pytest

from admob_iq import active_build as ab
from admob_iq.fetch import ga4_retcc as rc

T0, N = date(2026, 3, 1), 70                                    # an app's first day · its days up to data_till
iso = lambda i: (T0 + timedelta(days=i)).isoformat()


def part(key="k1", n=N, a1=100, **over):
    return dict({"key": key, "app_id": "app-" + key, "app": "App " + key, "start": iso(0), "to": iso(n - 1),
                 "data_till": iso(n - 1), "settled_till": iso(n - 4), "a1": [a1] * n, "new": [30] * n, "ret": [80] * n,
                 "d1": [6] * (n - 1) + [None], "stopped": False, "stale": False, "currency": "USD", "rev_est": False, "brk": [],
                 **{k: [None] * n for k in ("d7", "d14", "d30", "u", "s", "t", "rev")}}, **over)


def recs(n=N, first=0):
    """Day i: XA 100 + i users / 20 new, XB 10 / 10 new from day `first`; back at age a: XA a (+ i on day 1), XB 1."""
    out = {}
    for i in range(n):
        u, c = {"XA": [100 + i, 20]}, {"XA": [(a + (i if a == 1 else 0)) if i >= a else 0 for a in rc.AGES]}
        if i >= first:
            u["XB"], c["XB"] = [10, 10], [1 if i - a >= first else 0 for a in rc.AGES]
        out[iso(i)] = {"st": "ok", "f": 0, "u": u, "c": c, "w": [sum(v[k] for v in c.values()) for k in range(6)]}
    return out


def run(tmp_path, monkeypatch, stores, parts=None, data_dir="d", frm=None):
    monkeypatch.setattr(rc, "load_days", lambda data, key: (stores.get(key) or {}, frm))
    parts = parts or [part(k) for k in stores]
    P = ab.portfolio_step(str(tmp_path), [({"app_id": p["app_id"], "app": p["app"], "status": "ok"}, p) for p in parts], data_dir)
    rd = lambda f: json.load(gzip.open(os.path.join(str(tmp_path), f), "rt", encoding="utf-8"))
    cc = {f[10:12]: {a["app_id"]: a for a in rd(f)["apps"]} for f in os.listdir(str(tmp_path)) if f.startswith("active_cc_")}
    return P, {a["key"]: a for a in rd(P["file"])["apps"]}, cc, rd(P["file"])


def test_a_country_file_has_each_install_days_users_back_on_day_n(tmp_path, monkeypatch):
    P, apps, cc, body = run(tmp_path, monkeypatch, {"k1": recs(first=5)})
    assert sorted(cc) == ["XA", "XB"] and body["cc_sig"] and len(P) == 8
    a, b = cc["XA"]["app-k1"], cc["XB"]["app-k1"]
    assert a["start"] == iso(0) and a["data_till"] == iso(N - 1) and a["a1"] == [100 + i for i in range(N)] and a["new"] == [20] * N
    assert a["d1"] == [1 + i + 1 for i in range(N - 1)]              # install day i: back on activity day i + 1
    for d in (7, 14, 30, 45, 60):
        assert a["d%d" % d] == [d] * (N - d)
    assert b["start"] == iso(5) and b["a1"] == [10] * (N - 5) and b["d60"] == [1] * (N - 5 - 60)
    k = apps["k1"]
    assert k["d45"] == [45 + (i >= 5) for i in range(N - 45)] and k["d60"] == [60 + (i >= 5) for i in range(N - 60)]
    assert k["cc"] == {"XA": 100 + N - 15.5, "XB": 10}              # users a day, the last 30 days


def test_a_day_not_read_or_half_filled_is_null_never_a_drop(tmp_path, monkeypatch):
    r = recs()
    del r[iso(20)]                                                  # not read
    r[iso(30)]["u"] = {"XA": [60, 20], "XB": [10, 10], "(other)": [40, 0]}      # 70 of the app's own 100 users: still being
                                                                    # filled ("(other)": users the named countries have already)
    r[iso(N - 1)]["u"] = {"XA": [5, 1]}                             # … and the newest day
    a = run(tmp_path, monkeypatch, {"k1": r})[2]["XA"]["app-k1"]
    assert a["data_till"] == iso(N - 2) and len(a["a1"]) == N - 1
    assert [i for i, v in enumerate(a["a1"]) if v is None] == [20, 30] == [i for i, v in enumerate(a["new"]) if v is None]
    assert [i for i, v in enumerate(a["d1"]) if v is None] == [19, 29] and [i for i, v in enumerate(a["d7"]) if v is None] == [13, 23]


def test_a_day_ga4_named_only_partly_is_scaled_and_carries_a_fraction(tmp_path, monkeypatch):
    r = recs()
    r[iso(40)]["w"] = [54, 10, 15, 31, 0, 0]                        # day 1: 41 + 1 named of 54 · day 7: 7 + 1 of 10, 2 short: few
    r[iso(41)]["c"] = {"--": [0] * 6}                               # GA4 named nobody
    a = run(tmp_path, monkeypatch, {"k1": r})[2]["XA"]["app-k1"]
    assert a["d1"][39] == round(41 * 54 / 42, 2) and a["d1"][38] == 40 and a["d7"][33] == 7
    assert a["d1"][40] is None and a["d30"][11] is None and a["d1"][41] == 43


def test_a_whole_0_beside_users_of_the_countries_is_their_sum(tmp_path, monkeypatch):
    # one stored day has it (its whole read came without a day 60): that install day was not 0 %
    r = recs()
    r[iso(60)]["w"][5] = 0
    r[iso(61)]["w"][5], r[iso(61)]["f"] = 0, rc.gcu.F_SMP
    for v in (r[iso(62)]["w"], *r[iso(62)]["c"].values()):          # nobody back, whole and by country: a real 0
        v[5] = 0
    _, apps, cc, _ = run(tmp_path, monkeypatch, {"k1": r})
    assert apps["k1"]["d60"][:4] == [61, 61, 0, 61] and cc["XA"]["app-k1"]["d60"][:4] == [60, 60, 0, 60]


def test_a_day_ga4_answered_from_a_part_of_the_users_adds_up_to_the_whole_number(tmp_path, monkeypatch):
    r = recs()
    r[iso(40)].update(f=rc.gcu.F_SMP, w=[21, 8, 16, 31, 0, 0])      # day 1: 41 + 1 named, 21 in all · the others: as named
    r[iso(41)].update(f=rc.gcu.F_THR, w=[21, 8, 15, 31, 0, 0])      # (another flag: GA4's own number stays)
    cc = run(tmp_path, monkeypatch, {"k1": r})[2]
    a, b = cc["XA"]["app-k1"], cc["XB"]["app-k1"]
    assert (a["d1"][39], b["d1"][39]) == (20.5, 0.5) and a["d7"][33] == 7 and a["d14"][26] == round(14 * 16 / 15, 2)
    assert a["d1"][40] == 42 and b["d1"][40] == 1


def test_an_install_day_without_usable_return_data_has_no_day_n_anywhere(tmp_path, monkeypatch):
    p = part(d1=[None, None] + [6] * (N - 3) + [None])
    _, apps, cc, _ = run(tmp_path, monkeypatch, {"k1": recs()}, [p])
    for a in (cc["XA"]["app-k1"], apps["k1"]):
        assert a["d60"][:3] == [None, None, a["d60"][2]] and a["d60"][2] is not None
    assert cc["XA"]["app-k1"]["a1"][0] == 100


def test_a_half_read_history_is_null_before_its_oldest_day_never_a_later_start(tmp_path, monkeypatch):
    r = {d: v for d, v in recs().items() if d >= iso(9)}
    _, apps, cc, _ = run(tmp_path, monkeypatch, {"k1": r}, frm=iso(9))
    a, k = cc["XA"]["app-k1"], apps["k1"]
    assert k["cc_from"] == iso(9) and a["start"] == iso(0) and a["a1"][:10] == a["new"][:9] + [109] == [None] * 9 + [109]
    assert a["d1"][:9] == [None] * 8 + [10] and k["d60"] == a["d60"][:0] + [61] * 10    # (day 9 says who came back on day 1 …)
    assert "cc_from" not in run(tmp_path, monkeypatch, {"k1": r}, [part(start=iso(9), n=N - 9, data_till=iso(N - 1))], frm=iso(9))[1]["k1"]


def test_an_app_without_a_read_day_waits_and_the_others_do_not(tmp_path, monkeypatch):
    _, apps, cc, body = run(tmp_path, monkeypatch, {"k1": None, "k2": recs()})
    assert "cc" not in apps["k1"] and "d45" not in apps["k1"] and apps["k2"]["cc"] and list(cc["XA"]) == ["app-k2"]
    _, apps, cc, body = run(tmp_path, monkeypatch, {"k1": None})    # nobody's yet: no file, the old ones go
    assert not cc and "cc_sig" not in body


def test_new_numbers_change_the_address_and_a_failure_costs_the_filter_only(tmp_path, monkeypatch, capsys):
    P0 = run(tmp_path, monkeypatch, {"k1": recs()})[0]
    r = recs()
    r[iso(50)]["c"]["XA"][1] += 1                                    # one country's cell, every whole number the same
    r[iso(50)]["c"]["XB"][1] -= 1
    assert run(tmp_path, monkeypatch, {"k1": r})[0]["sig"] != P0["sig"]
    monkeypatch.setattr(rc, "load_days", lambda *a: 1 / 0)
    P = ab.portfolio_step(str(tmp_path), [({"app_id": "app-k1"}, part())], "d")
    assert P["apps"] == 1 and sorted(os.listdir(str(tmp_path))) == [ab.PORT_FILE]
    assert capsys.readouterr().err.splitlines() == ["ga4 active countries skipped: ZeroDivisionError"]


@pytest.mark.parametrize("on", (False, True))
def test_the_switch(on):
    assert ab.cfg_from({"ga4_retcc": on})["retcc"] is on
