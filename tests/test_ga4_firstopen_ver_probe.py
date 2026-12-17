"""The First open by-version probe: bodies, parse, picks by rule, P1-P5 verdicts. Synthetic data only (public repo)."""
from datetime import date

from admob_iq.fetch import ga4_firstopen as gf
from admob_iq.fetch import ga4_firstopen_ver_probe as vp

STEPS = {"splash": "SplashScreen", "home": "HomeScreen", "intro": "IntroScreen"}


def _table(rows, dim):
    return {"funnelTable": {"dimensionHeaders": [{"name": "funnelStepName"}, {"name": dim}],
                            "metricHeaders": [{"name": "activeUsers"}],
                            "rows": [{"dimensionValues": [{"value": s}, {"value": b}], "metricValues": [{"value": str(v)}]}
                                     for s, b, v in rows]}}


def _rows(data, dim_rt=True):
    rows = []
    for i, s in enumerate(("first_open", "splash", "step")):
        if dim_rt:
            rows.append(("%d. %s" % (i + 1, s), vp.RT, sum(v[i] for v in data.values())))
        rows += [("%d. %s" % (i + 1, s), k, v[i]) for k, v in data.items()]
    return rows


class FakeGa:
    """3 synthetic versions; by date = the same population; refuse=True answers like an INVALID_ARGUMENT."""

    def __init__(self, refuse=False, versions=None, tok=7):
        self.tok, self.calls, self.bodies, self.refuse, self.step = 0, 0, [], refuse, tok
        self.data = versions or {"V1": (100, 90, 50), "V2": (40, 30, 20), "V3": (10, 8, 5)}

    def funnel(self, body):
        self.calls += 1
        self.tok += self.step
        self.bodies.append(body)
        dim = body["funnelBreakdown"]["breakdownDimension"]["name"]
        f = body["funnel"]["steps"][0]["filterExpression"]
        if dim == "appVersion" and self.refuse:
            raise RuntimeError("HTTP 400: INVALID_ARGUMENT: x")
        if dim == "date":
            return _table(_rows({"20261001": tuple(sum(v[i] for v in self.data.values()) for i in range(3))}), "date")
        if "andGroup" in f:                                       # country group with appVersion EXACT
            ccs = f["andGroup"]["expressions"][1]["funnelFieldFilter"]["inListFilter"]["values"]
            return _table(_rows({c: (30, 25, 10) for c in ccs}), "countryId")
        return _table(_rows(self.data), dim)


def _app(ga, cc=None, **kw):
    store = {"steps": STEPS, "property_id": "1", "stream_id": "2", "time_zone": "UTC"}
    real = gf.App
    gf.App = lambda *a, **k: ga
    try:
        return vp.probe_app(store, cc, "tok", {"quota": None, "stop": None}, lambda: None,
                            today_of=lambda tz: date(2026, 10, 20), **kw)
    finally:
        gf.App = real


CC = {"days": {"2026-08-01": {"t": [5, 4, 3], "c": {"A": [3, 2, 1], "B": [2, 2, 2]}}, "2026-08-02": {"none": True}}}


def test_bodies_breakdown_and_exact_filter():
    b = vp.version_body(STEPS, "intro", date(2026, 10, 1))
    assert b["funnelBreakdown"]["breakdownDimension"]["name"] == "appVersion" and b["funnel"]["steps"][2]["filterExpression"]
    g = vp.country_group_body(STEPS, date(2026, 10, 1), ["B", "A"], "V1")
    ex = g["funnel"]["steps"][0]["filterExpression"]["andGroup"]["expressions"]
    assert ex[1]["funnelFieldFilter"]["inListFilter"]["values"] == ["A", "B"]
    assert ex[2]["funnelFieldFilter"] == {"fieldName": "appVersion", "stringFilter": {"matchType": "EXACT", "value": "V1"}}
    assert g["funnelBreakdown"]["breakdownDimension"]["name"] == "countryId"


def test_all_parts_pass_and_days_include_the_oldest_cc_day():
    ga = FakeGa()
    r = _app(ga, CC)
    assert r["complete"] and set(r["days"]) == {"2026-10-17", "2026-09-20", "2026-08-01"} and r["extra_step"]
    d = r["days"]["2026-10-17"]
    assert d["p1"]["n"] == 3 and d["p1"]["within"] and d["p1"]["whole"] and vp.RT not in d["p1"]["versions"]
    assert d["p2"]["n"] == 3 and "p3" not in d                    # no cc day for it: no country call
    p3 = r["days"]["2026-08-01"]["p3"]
    assert p3["ok"] and p3["version_f"] == 100 and p3["countries"] == 2
    v = vp.verdicts({"k": r})
    assert v == {"P1": "pass", "P2": "pass", "P3": "pass", "P4": "pass", "P5": "pass"}


def test_refused_appversion_is_a_p1_fail_with_status_only():
    r = _app(FakeGa(refuse=True), CC)
    assert r["days"]["2026-10-17"]["p1"]["err"] == {"http": 400, "status": "INVALID_ARGUMENT"}
    v = vp.verdicts({"k": r})
    assert v["P1"] == "fail" and v["P2"] == "na" and v["P3"] == "na"


def test_sum_off_fifteen_values_and_tokens_fail_their_parts():
    many = {"V%02d" % i: (100, 90, 50) for i in range(15)}
    assert vp.verdicts({"k": _app(FakeGa(versions=many), CC)})["P1"] == "fail"       # 15 values = maybe cut
    assert vp.verdicts({"k": _app(FakeGa(tok=101), CC)})["P5"] == "fail"
    assert vp.tol(10) == 20 and vp.tol(5000) == 100


def test_pick_by_rule_distinct_and_no_ids_needed():
    day = lambda n: {"first_open": n}
    mk = lambda i, n, steps, first: {"app_id": "a%d" % i, "steps": steps, "days": {first: day(n), "2026-10-01": day(n)}}
    s = [mk(1, 900, {"splash": 1, "home": 1}, "2026-01-01"), mk(2, 5, dict(STEPS, language="L", permission="P"), "2026-02-01"),
         mk(3, 50, {"splash": 1, "home": 1}, "2026-09-01")]
    p = vp.pick(s)
    assert {k: v["app_id"] for k, v in p.items()} == {"biggest": "a1", "most_steps": "a2", "latest": "a3"}
    assert len(vp.pick(s[:1])) == 1


def test_stop_ends_the_app_without_raising_and_line_is_counts_only():
    ga = FakeGa()
    real = ga.funnel

    def funnel(body):
        if ga.calls >= 2:
            raise gf.Stop("quota")
        return real(body)
    ga.funnel = funnel
    r = _app(ga, CC)
    assert r["stopped"] == "quota" and not r.get("complete")
    line = vp.public_line(vp.counts({"k": r}))
    assert line.startswith("firstopen ver probe: apps 1") and "P1 " in line and "2026" not in line and "V1" not in line


def test_the_probe_keeps_the_fetchs_own_names_and_their_three_step_bodies_without_step_screens():
    from admob_iq.fetch import ga4_firstopen_ver as gfv
    assert (vp.version_body, vp.country_group_body, vp.split) == (gfv.version_body, gfv.country_group_body, gfv.split)
    d = date(2026, 10, 1)
    assert len(vp.version_body(STEPS, "home", d)["funnel"]["steps"]) == 3
    assert len(vp.country_group_body(STEPS, d, ["AA"], "1.0")["funnel"]["steps"]) == 3
