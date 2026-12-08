"""GA4 → uninstall store (admob_iq.fetch.ga4_uninstall) — offline, against a synthetic GA4 (UniStub) that
honours dimensions, event filters, date ranges and paging: full history, incremental re-pulls of late data,
holes, self-healing rebuilds that never trim, the once-per-~20h plan, request shapes, failure isolation per
owner/app, the run budget and quota guard, cached discovery, deterministic files and the a28 fallback."""

import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from admob_iq.fetch import ga4
from admob_iq.fetch import ga4_uninstall as gu
from tests.uninstall_synth import AdminFake, Truth, UniStub

NOW = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)          # 17:30 IST → last settled day 23 Sep
END = date(2026, 9, 23)
EMAIL_A, EMAIL_B = "owner.a@secret-ws.test", "owner.b@secret-ws.test"
RT_A, RT_B, TOK_A, TOK_B = "rt-SECRET-a", "rt-SECRET-b", "tok-SECRET-a", "tok-SECRET-b"
PID, PID_B = "987654321", "123123123"
S1, S2, S5 = "5550001111", "5550002222", "5550005555"
PKG1, PKG2, PKG4, PKG5 = "com.secret.one", "com.secret.two", "com.secret.nostream", "com.secret.five"
A1, A2, A3, A4, A5 = ("ca-app-pub-1111111111111111~%d" % i for i in (1, 2, 3, 4, 5))
APPS = [{"app_id": A1, "app_name": "One", "package": PKG1}, {"app_id": A2, "app_name": "Two", "package": PKG2},
        {"app_id": A3, "app_name": "No Package", "package": None},
        {"app_id": A4, "app_name": "No Stream", "package": PKG4}, {"app_id": A5, "app_name": "Five", "package": PKG5}]
CFG = {"client_id": "cid", "client_secret": "sec", "refresh_tokens": json.dumps({EMAIL_A: RT_A, EMAIL_B: RT_B}),
       "refresh_token": "", "min_hours": 20.0, "retry_hours": 3.0, "refetch_days": 10, "rebuild_days": 28,
       "max_history_days": 1300, "run_budget_sec": 900, "streams_ttl_hours": 168.0}


class World:
    def __init__(self, monkeypatch):
        self.truths = {(PID, S1): Truth(END - timedelta(days=199), END, 1000, old_per_day=30),
                       (PID_B, S2): Truth(END - timedelta(days=59), END, 300),
                       (PID, S5): Truth(END - timedelta(days=99), END, 500)}
        self.admin = AdminFake({TOK_A: [PID], TOK_B: [PID_B]},
                               {PID: [(S1, PKG1), (S5, PKG5), ("9", "com.stranger")], PID_B: [(S2, PKG2)]})
        self.log, self.tokens_used, self.fail, self.quota, self.bad_rt = [], [], None, None, set()
        monkeypatch.setattr(ga4.requests, "get", self.admin.get)
        monkeypatch.setattr(ga4.requests, "post", self.admin.post)
        monkeypatch.setattr(ga4, "_sleep", lambda s: None)
        monkeypatch.setattr(ga4, "access_token", self._access)
        monkeypatch.setattr(ga4, "Ga4App", self._app)

    def _access(self, cid, sec, rt):
        assert (cid, sec) == ("cid", "sec")
        if rt in self.bad_rt:
            raise RuntimeError("invalid_grant: SECRETDETAIL")
        return {RT_A: TOK_A, RT_B: TOK_B}[rt]

    def _app(self, tok, pid, sid):
        self.tokens_used.append((tok, pid))
        return UniStub(self.truths[(pid, sid)], tok, pid, sid, log=self.log, quota=self.quota, fail=self.fail)

    def run(self, data_dir, now=NOW, cfg=None, apps=APPS, clock=lambda: 0.0):
        return gu.refresh_all(dict(CFG, **(cfg or {})), str(data_dir), apps, now, clock)


@pytest.fixture
def world(monkeypatch):
    return World(monkeypatch)


def _cells_of(truth):
    """The truth's cells as a store's cohorts {install day: {lag: users}}."""
    out = {}
    for (c, d), u in truth.cells.items():
        out.setdefault(c.isoformat(), {})[str((d - c).days)] = u
    return out


def _stub(truth, sid=S1, log=None):
    return UniStub(truth, TOK_A, PID, sid, log=log if log is not None else [])


IMPACT_DIMS = {("date", "newVsReturning"), ("date", "appVersion", "newVsReturning"), ("cohort", "cohortNthDay")}


def _dims(b):
    return tuple(x["name"] for x in b["dimensions"])


def _uni(log):
    """The uninstall requests of a log (daily, events, versions, cells) — without the update-impact ones."""
    return [e for e in log if _dims(e[2]) not in IMPACT_DIMS]


def _kind(b):
    """An update-impact request's kind: "usage", "vuse", "vads" (vuse's dimensions, ad_impression eventCount), "ret"."""
    d = _dims(b)
    if d == ("date", "appVersion", "newVsReturning"):
        return "vads" if [m["name"] for m in b["metrics"]] == ["eventCount"] else "vuse"
    return {("date", "newVsReturning"): "usage", ("cohort", "cohortNthDay"): "ret"}.get(d)


def _imp(log, kind=None):
    """The update-impact requests of a log: "usage", "vuse", "vads", "ret" (cohorts) or all of them."""
    return [e for e in log if _dims(e[2]) in IMPACT_DIMS and (kind is None or _kind(e[2]) == kind)]


# ── full fetch ───────────────────────────────────────────────────────────────────────────────────

def test_full_fetch_finds_the_history_pages_every_row_and_slices_cells_by_90_days(monkeypatch):
    t = Truth(END - timedelta(days=199), END, 1000, old_per_day=30)
    monkeypatch.setattr(gu, "UNI_PAGE_ROWS", 700)                  # force several pages per report
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    assert st["history_start"] == t.start.isoformat() and st["window_end"] == END.isoformat()
    assert st["history_capped"] is False and st["covered"] == [[t.start.isoformat(), END.isoformat()]]
    assert st["den"] == "a28" and st["flags"]["truncated"] == [] and st["flags"]["thresholded"] is False
    assert st["cohorts"] == _cells_of(t)                           # every cell, nothing cut or merged
    assert sum(st["unplaced"].values()) == 30 * 200                # old installs: kept visible, not guessed
    d = st["daily"][END.isoformat()]
    assert (d["new"], d["a1"], d["a28"], d["un"], d["upd"]) == (1000, t.a1[END], t.a28[END], t.un_by_day()[END], 0)
    assert d["un_ev"] > d["un"]
    bodies = [b for _, _, b in log]
    cells = [b for b in bodies if [x["name"] for x in b["dimensions"]] == ["firstSessionDate", "date"]]
    ranges = sorted({(b["dateRanges"][0]["startDate"], b["dateRanges"][0]["endDate"]) for b in cells})
    assert len(ranges) == 3 and all((date.fromisoformat(e) - date.fromisoformat(s)).days < 90 for s, e in ranges)
    assert len(cells) > len(ranges)                                # paged
    assert sum(1 for b in bodies if [x["name"] for x in b["dimensions"]] == ["date"]) == 1   # daily asked ONCE


def test_the_history_window_is_capped_and_a_capped_report_is_flagged(monkeypatch):
    t = Truth(END - timedelta(days=199), END, 1000)
    st = gu.fetch_full(_stub(t), END, 100)
    assert st["history_start"] == (END - timedelta(days=99)).isoformat() and st["history_capped"] is True
    assert min(st["cohorts"]) == st["history_start"] and sum(st["unplaced"].values()) > 0
    monkeypatch.setattr(gu, "UNI_PAGE_ROWS", 500)
    monkeypatch.setattr(ga4, "MAX_REPORT_PAGES", 2)
    st = gu.fetch_full(_stub(t), END, 1300)
    assert st["cohorts"] == _cells_of(t) and st["flags"]["truncated"] == []   # a capped cells slice falls short of
    assert st["cells_chunk_days"] < 90 and st["flags"]["incomplete_days"] == {}   # the events report: asked again
    monkeypatch.setattr(gu, "UNI_PAGE_ROWS", 60)                                  # in halves — complete, so no flag
    st = gu.fetch_full(_stub(t), END, 1300)
    assert "daily" in st["flags"]["truncated"]                     # a report that stays capped: never silent
    t.thresholded = True
    assert gu.fetch_full(_stub(t), END, 1300)["flags"]["thresholded"] is True


def test_a_property_that_rejects_active28dayusers_falls_back_to_daily_actives():
    t = Truth(END - timedelta(days=59), END, 300)
    t.reject_a28 = True
    st = gu.fetch_full(_stub(t), END, 1300)
    assert st["den"] == "dau" and st["daily"][END.isoformat()]["a28"] is None
    assert st["daily"][END.isoformat()]["a1"] == t.a1[END]
    from admob_iq.engine import uninstall as eng
    ds = eng.daily_series(st)
    assert ds["rate"][-1] == round(t.un_by_day()[END] * 1000 / t.a1[END], 3)


# ── incremental + rebuild ────────────────────────────────────────────────────────────────────────

def test_incremental_takes_late_data_keeps_old_cells_frozen_and_fills_holes():
    t = Truth(END - timedelta(days=199), END, 1000)
    st = gu.fetch_full(_stub(t), END - timedelta(days=5), 1300)
    late, old = (END - timedelta(days=12), END - timedelta(days=7)), (END - timedelta(days=80), END - timedelta(days=70))
    t.cells[late] += 50                                            # GA4 adds late data inside the last 10 days
    t.cells[old] += 50                                             # ... and (rarely) further back
    st["covered"] = [[st["history_start"], (END - timedelta(days=61)).isoformat()],
                     [(END - timedelta(days=55)).isoformat(), st["window_end"]]]   # a hole: 6 days never fetched
    hole_day = (END - timedelta(days=58)).isoformat()
    st["daily"].pop(hole_day)
    assert gu.holes(st) == [(END - timedelta(days=60), END - timedelta(days=56))]
    log = []
    gu.fetch_incr(_stub(t, log=log), st, END, 10)
    assert {b["dateRanges"][0]["startDate"] for _, _, b in log if "dateRanges" in b} == {
        (END - timedelta(days=60)).isoformat()}                    # every dated report over the same window
    assert st["window_end"] == END.isoformat() and gu.holes(st) == []
    assert st["covered"] == [[st["history_start"], END.isoformat()]]
    assert st["daily"][hole_day]["new"] == 1000
    got = st["cohorts"][late[0].isoformat()][str((late[1] - late[0]).days)]
    assert got == t.cells[late]                                    # the late uninstalls arrived
    assert st["cohorts"][old[0].isoformat()][str((old[1] - old[0]).days)] == t.cells[old] - 50   # frozen
    assert st["cohorts"] == {c: lags for c, lags in _cells_of(t).items()} | {
        old[0].isoformat(): dict(_cells_of(t)[old[0].isoformat()], **{str((old[1] - old[0]).days): t.cells[old] - 50})}
    assert st["daily"][END.isoformat()]["un"] == t.un_by_day()[END]


def test_a_rebuild_keeps_older_history_and_a_thin_rebuild_is_rejected():
    t_old = Truth(END - timedelta(days=199), END, 1000)
    old = gu.fetch_full(_stub(t_old), END - timedelta(days=3), 1300)
    t_new = Truth(END - timedelta(days=99), END, 1000)             # GA4 stopped returning the oldest days
    new = gu.fetch_full(_stub(t_new), END, 1300, old_store=old)
    st, ok = gu.apply_rebuild(json.loads(json.dumps(old)), new)
    assert ok and st["history_start"] == old["history_start"]      # never trimmed
    assert st["flags"]["kept_old_before"] == new["history_start"] and st["window_end"] == END.isoformat()
    assert st["daily"][old["history_start"]] == old["daily"][old["history_start"]]
    assert gu.holes(st) == []
    thin = gu.fetch_full(_stub(Truth(END - timedelta(days=199), END, 400)), END, 1300)
    kept, ok = gu.apply_rebuild(old, thin)                         # < half the installs we hold → suspect
    assert not ok and kept is old


def test_plan_is_once_per_20h_when_the_day_moved_retries_after_3h_and_rebuilds_on_its_day():
    cfg = dict(CFG)
    meta = {"v": gu.STORE_V, "history_start": "2026-01-01", "window_end": "2026-09-22", "next_rebuild": "2026-10-10",
            "covered": [["2026-01-01", "2026-09-22"]], "property_id": PID, "stream_id": S1}
    ok = {"property_id": PID, "stream_id": S1, "last_ok": "2026-09-24T12:00:00Z", "last_try": "2026-09-24T12:00:00Z"}
    assert gu.plan(ok, None, END, NOW, cfg) == "full"
    assert gu.plan(ok, meta, END, NOW, cfg) == "incr"                               # 24h ago, day moved
    assert gu.plan(dict(ok, last_ok="2026-09-25T00:00:00Z"), meta, END, NOW, cfg) is None   # 12h ago
    assert gu.plan(ok, dict(meta, window_end="2026-09-23", covered=[["2026-01-01", "2026-09-23"]]),
                   END, NOW, cfg) is None                                                   # nothing new
    hole = dict(meta, window_end="2026-09-23", covered=[["2026-01-01", "2026-09-01"], ["2026-09-05", "2026-09-23"]])
    assert gu.plan(ok, hole, END, NOW, cfg) == "incr"                                        # a recent hole
    hole["covered"] = [["2026-01-01", "2026-06-01"], ["2026-06-05", "2026-09-23"]]
    assert gu.plan(ok, hole, END, NOW, cfg) == "full"                                        # > 90 days back
    assert gu.plan(ok, dict(meta, window_end="2026-05-01", covered=[["2026-01-01", "2026-05-01"]]),
                   END, NOW, cfg) == "full"                                                  # gap > 90 days
    assert gu.plan(ok, dict(meta, next_rebuild="2026-09-23"), END, NOW, cfg) == "full"       # rebuild day
    assert gu.plan(dict(ok, stream_id="other"), meta, END, NOW, cfg) == "full"               # moved stream
    failed = dict(ok, fail="http", last_try="2026-09-25T10:00:00Z")
    assert gu.plan(failed, meta, END, NOW, cfg) is None and gu.plan(failed, None, END, NOW, cfg) is None
    assert gu.plan(dict(failed, last_try="2026-09-25T08:00:00Z"), meta, END, NOW, cfg) == "incr"   # 4h later
    assert gu.plan(dict(ok, last_ok="2026-09-25T00:00:00Z"), meta, END, NOW, dict(cfg, min_hours=6)) == "incr"
    fresh = dict(ok, last_ok="2026-09-25T11:00:00Z")                                         # fetched 1h ago …
    assert gu.plan(fresh, meta, END, NOW, cfg) is None
    for v in (None, 1):                                                                       # … but an older store
        assert gu.plan(fresh, dict(meta, v=v), END, NOW, cfg) == "full"                      # format: re-pulled NOW
    assert gu.plan(dict(failed, last_try="2026-09-25T10:00:00Z"), dict(meta, v=1), END, NOW, cfg) is None   # 3h wait
    v1 = dict(meta, v=1, next_rebuild=(END + timedelta(days=1)).isoformat())                  # its re-pull was REJECTED
    rej = dict(failed, fail="rebuild_mismatch", last_try="2026-09-25T06:00:00Z")              # (thin) 6h ago:
    assert gu.plan(rej, v1, END, NOW, cfg) is None                                            # tomorrow, not every 3h
    assert gu.plan(rej, v1, END + timedelta(days=1), NOW + timedelta(hours=24), cfg) == "full"


def test_a_store_still_backfilling_its_impact_or_return_history_is_read_on_without_waiting_for_a_new_day():
    cfg = dict(CFG)
    ok = {"property_id": PID, "stream_id": S1, "last_ok": "2026-09-24T12:00:00Z", "last_try": "2026-09-24T12:00:00Z"}
    store = {"v": gu.STORE_V, "history_start": "2026-01-01", "window_end": "2026-09-23", "next_rebuild": "2026-10-10",
             "covered": [["2026-01-01", "2026-09-23"]], "property_id": PID, "stream_id": S1}
    whole = gu.store_meta(dict(store, impact_v=gu.IMPACT_V, ret_from="2026-01-01"))
    assert whole["impact_v"] == gu.IMPACT_V and whole["ret_done"] is True
    assert gu.plan(ok, whole, END, NOW, cfg) is None                                         # nothing new, all whole
    no_usage = gu.store_meta(dict(store, ret_from="2026-01-01"))                             # usage / vuse not read yet
    walking = gu.store_meta(dict(store, impact_v=gu.IMPACT_V, ret_to="2026-05-01"))          # return history mid-way
    for meta in (no_usage, walking):
        assert gu.backfill_due(meta) and gu.plan(ok, meta, END, NOW, cfg) == "incr"         # read on now …
        assert gu.plan(dict(ok, last_ok="2026-09-25T00:00:00Z"), meta, END, NOW, cfg) is None   # … min_hours still rules
        assert gu.plan(dict(ok, last_ok="2026-09-25T10:00:00Z"), meta, END, NOW, dict(cfg, min_hours=1)) == "incr"
    old_meta = {k: v for k, v in no_usage.items() if k not in ("impact_v", "ret_done")}      # a meta from before the keys
    assert not gu.backfill_due(old_meta) and gu.plan(ok, old_meta, END, NOW, cfg) is None
    assert not gu.backfill_due(dict(store, impact_v=gu.IMPACT_V))                             # a full store: no ret_done
    assert gu.plan(ok, dict(no_usage, window_end="2026-05-01", covered=[["2026-01-01", "2026-05-01"]]),
                   END, NOW, cfg) == "full"                                                  # a big gap still re-pulls


def test_env_overrides_reach_the_uninstall_config(monkeypatch):
    from admob_iq.config import settings
    from admob_iq.uninstall_build import ga4_cfg
    for k, v in {"GA4_CLIENT_ID": "gcid", "GA4_CLIENT_SECRET": "gsec", "GA4_REFRESH_TOKENS": '{"a@x": "rt"}',
                 "GA4_MIN_HOURS": "6", "GA4_RETRY_HOURS": "1.5", "GA4_REFETCH_DAYS": "21", "GA4_REBUILD_DAYS": "7",
                 "GA4_LATE_DAYS": "5",
                 "GA4_MAX_HISTORY_DAYS": "400", "GA4_RUN_BUDGET_SEC": "120", "GA4_STREAMS_TTL_HOURS": "24",
                 "GOOGLE_CLIENT_ID": "admob-cid", "GOOGLE_CLIENT_SECRET": "admob-sec"}.items():
        monkeypatch.setenv(k, v)
    c = ga4_cfg(settings())
    assert (c["client_id"], c["client_secret"]) == ("gcid", "gsec")
    assert (c["min_hours"], c["retry_hours"], c["refetch_days"], c["rebuild_days"], c["max_history_days"],
            c["run_budget_sec"], c["streams_ttl_hours"], c["late_days"]) == (6.0, 1.5, 21, 7, 400, 120, 24.0, 5)
    monkeypatch.setenv("GA4_CLIENT_ID", "")                        # no GA4 client → the AdMob PAIR, never mixed
    c = ga4_cfg(settings())
    assert (c["client_id"], c["client_secret"]) == ("admob-cid", "admob-sec")
    monkeypatch.setenv("GA4_ENABLED", "false")
    assert ga4_cfg(settings()) is None


# ── orchestration ────────────────────────────────────────────────────────────────────────────────

def test_every_request_is_pinned_to_the_stream_with_the_right_event_filter(world, tmp_path):
    out = world.run(tmp_path)
    assert out["counts"]["fetched"] == 3 and out["counts"]["full"] == 3
    want = {("date",): None, ("date", "eventName"): ["app_remove", "app_update"],
            ("firstSessionDate", "date"): ["app_remove"], ("date", "appVersion"): None,
            ("date", "newVsReturning"): None, ("date", "appVersion", "newVsReturning"): None,
            ("cohort", "cohortNthDay"): None}
    seen = set()
    for pid, sid, body in world.log:                               # UniStub asserts Android + streamId + quota
        dims = tuple(d["name"] for d in body["dimensions"])
        ex = [e["filter"] for e in body["dimensionFilter"]["andGroup"]["expressions"][2:]]
        got = None
        if ex:
            assert len(ex) == 1 and ex[0]["fieldName"] == "eventName"
            got = [ex[0]["stringFilter"]["value"]] if "stringFilter" in ex[0] else ex[0]["inListFilter"]["values"]
        assert got == (["ad_impression"] if _kind(body) == "vads" else want[dims]), dims   # vads: vuse's dimensions
        if dims == ("cohort", "cohortNthDay"):                     # a cohort request: no dateRanges, no paging order
            assert "dateRanges" not in body and "orderBys" not in body and len(body["cohortSpec"]["cohorts"]) <= 14
        else:
            assert [o["dimension"]["dimensionName"] for o in body["orderBys"]][:1] == [dims[0]]
        seen.add(_kind(body) if _kind(body) == "vads" else dims)
    assert seen == set(want) | {"vads"}
    assert set(world.tokens_used) == {(TOK_A, PID), (TOK_B, PID_B)}   # each property with its owner's token


def test_a_run_fetches_what_is_due_then_nothing_until_the_next_day(world, tmp_path):
    out = world.run(tmp_path)
    assert out["apps"] == {A1: "fetched", A2: "fetched", A5: "fetched"}
    assert out["no_ga4"] == {A3: "no_package", A4: "no_stream"}
    c = out["counts"]
    assert (c["selected"], c["with_ga4"], c["fetched"], c["full"], c["no_ga4"], c["failed"]) == (5, 3, 3, 3, 2, 0)
    st = gu.load_store(gu.store_path(str(tmp_path), A1))
    assert st["app_id"] == A1 and st["time_zone"] == "Asia/Kolkata" and st["window_end"] == END.isoformat()
    state = gu.load_state(str(tmp_path))
    assert state["fetch"][A1]["last_kind"] == "full" and state["tz"] == {PID: "Asia/Kolkata", PID_B: "Asia/Kolkata"}
    # no OAuth token anywhere — the only "tokens" are the private GA4 quota tokens the impact reads spent (counts)
    assert all(set(f["tokens"]) == {"usage", "vuse", "vads", "ret"} and all(isinstance(v, int) for v in f["tokens"].values())
               for f in state["fetch"].values())
    bare = dict(state, fetch={a: {k: v for k, v in f.items() if k != "tokens"} for a, f in state["fetch"].items()})
    assert "token" not in json.dumps(bare).lower() and RT_A not in json.dumps(state) and TOK_A not in json.dumps(state)
    n = len(world.log)
    admin = len(world.admin.calls)
    out = world.run(tmp_path, now=NOW + timedelta(hours=1))        # the next hourly run: nothing due
    assert out["apps"] == {A1: "fresh", A2: "fresh", A5: "fresh"} and len(world.log) == n
    assert len(world.admin.calls) == admin                          # discovery cached (zero Admin calls)
    out = world.run(tmp_path, now=NOW + timedelta(hours=21))       # a day later (day moved): incremental
    assert out["apps"] == {A1: "fetched", A2: "fetched", A5: "fetched"} and out["counts"]["full"] == 0
    assert gu.load_state(str(tmp_path))["fetch"][A1]["last_kind"] == "incr"
    incr = world.log[n:]
    assert len(_uni(incr)) == 3 * 4                                # 4 uninstall reports per app, one page each
    assert len(_imp(incr, "usage")) == len(_imp(incr, "vuse")) == len(_imp(incr, "vads")) == 3   # + usage / vuse /
    # vads, over the same window
    assert len(_imp(incr, "ret")) <= 3 * gu.COH_MAX_CALLS          # + the return cohorts (maturing + backfill)
    assert {b["dateRanges"][0]["startDate"] for _, _, b in incr if "dateRanges" in b} == {
        (END - timedelta(days=8)).isoformat()}


def test_a_failing_app_or_owner_never_stops_the_others(world, tmp_path):
    world.run(tmp_path)
    before = open(gu.store_path(str(tmp_path), A5), "rb").read()

    def fail(body):
        if body["dimensionFilter"]["andGroup"]["expressions"][1]["filter"]["stringFilter"]["value"] == S5:
            raise RuntimeError("HTTP 500: INTERNAL: SECRETDETAIL")
    world.fail, world.bad_rt = fail, {RT_B}
    out = world.run(tmp_path, now=NOW + timedelta(hours=21))       # owner B's token is revoked, S5 errors
    assert out["apps"] == {A1: "fetched", A2: "failed", A5: "failed"}
    assert out["counts"]["fetched"] == 1 and out["counts"]["failed"] == 2 and "error" not in out
    state = gu.load_state(str(tmp_path))
    assert state["fetch"][A5]["fail"] == "http" and state["fetch"][A2]["fail"] == "auth"
    assert state["routes"]["by_package"][PKG2]["property_id"] == PID_B      # route kept while B is down
    assert open(gu.store_path(str(tmp_path), A5), "rb").read() == before    # the old store stays as it was
    world.fail, world.bad_rt = None, set()
    out = world.run(tmp_path, now=NOW + timedelta(hours=22))       # a failed app waits 3h
    assert out["apps"] == {A1: "fresh", A2: "failed", A5: "failed"}
    out = world.run(tmp_path, now=NOW + timedelta(hours=25))
    assert out["apps"] == {A1: "fresh", A2: "fetched", A5: "fetched"} and out["discovery"] == "ok"
    assert gu.load_state(str(tmp_path))["fetch"][A2]["fail"] is None


def test_budget_zero_defers_everything_without_a_call_and_low_quota_stops_that_property(world, tmp_path):
    out = world.run(tmp_path, cfg={"run_budget_sec": 0})
    assert out["apps"] == {A1: "deferred", A2: "deferred", A5: "deferred"} and world.log == []
    assert out["counts"]["deferred"] == 3
    world.quota = lambda ga: {"tokensPerHour": {"consumed": 30, "remaining": 1000}}   # < 10% of 40,000 left
    out = world.run(tmp_path, now=NOW + timedelta(minutes=5))
    assert sorted(out["apps"].values()) == ["deferred", "fetched", "fetched"]
    assert out["apps"][A2] == "fetched"                             # another property: unaffected
    assert {out["apps"][A1], out["apps"][A5]} == {"fetched", "deferred"}


def test_discovery_keeps_a_route_whose_stream_list_failed_this_time(world, tmp_path):
    world.run(tmp_path)
    world.admin.fail_streams = {(TOK_A, PID)}
    out = world.run(tmp_path, now=NOW + timedelta(days=8))         # TTL passed → re-listed, PID's list fails
    assert out["discovery"] == "ok" and A1 in out["apps"] and A5 in out["apps"]
    assert gu.load_state(str(tmp_path))["routes"]["stream_errors"] == 1


S6, PKG6, PKG7 = "5550006666", "com.secret.six", "com.secret.seven"
A6, A7 = "ca-app-pub-1111111111111111~6", "ca-app-pub-1111111111111111~7"


@pytest.mark.check("C-U21")
def test_a_new_login_or_app_lists_the_streams_again_without_waiting_20h(world, tmp_path):
    out = world.run(tmp_path, cfg={"refresh_tokens": json.dumps({EMAIL_A: RT_A})})    # owner B not joined yet
    assert out["discovery"] == "ok" and out["no_ga4"][A2] == "no_stream"
    out = world.run(tmp_path, now=NOW + timedelta(hours=4))        # (a) B's login joins: listed at once, A2's GA4 comes
    assert out["discovery"] == "ok" and out["apps"][A2] == "fetched" and A2 not in out["no_ga4"]
    out = world.run(tmp_path, now=NOW + timedelta(hours=8))        # (c) nothing new (A4: no stream, known) → no list
    assert out["discovery"] is None and out["no_ga4"][A4] == "no_stream"
    world.admin.streams[PID].append((S6, PKG6))                    # (b) a new app, its stream in a known property
    world.truths[(PID, S6)] = Truth(END - timedelta(days=29), END, 100)
    apps = APPS + [{"app_id": A6, "app_name": "Six", "package": PKG6}]
    out = world.run(tmp_path, now=NOW + timedelta(hours=12), apps=apps)
    assert out["discovery"] == "ok" and out["apps"][A6] == "fetched" and A6 not in out["no_ga4"]
    apps = apps + [{"app_id": A7, "app_name": "Seven", "package": PKG7}]     # another one 1 h after a list: waits 3 h
    out = world.run(tmp_path, now=NOW + timedelta(hours=13), apps=apps)
    assert out["discovery"] is None and out["no_ga4"][A7] == "no_stream"
    assert world.run(tmp_path, now=NOW + timedelta(hours=15), apps=apps)["discovery"] == "ok"
    assert world.run(tmp_path, now=NOW + timedelta(hours=19), apps=apps)["discovery"] is None   # A7 has none: known


@pytest.mark.check("C-U21")
def test_an_old_state_or_a_new_property_list_lists_once_and_a_failed_list_waits(world, tmp_path, monkeypatch):
    world.run(tmp_path)
    st = gu.load_state(str(tmp_path))
    for k in ("inputs", "unrouted"):
        del st["routes"][k]
    gu.save_state(str(tmp_path), st)                               # a state from before D33
    assert world.run(tmp_path, now=NOW + timedelta(hours=1))["discovery"] == "ok"     # listed once, at once
    assert world.run(tmp_path, now=NOW + timedelta(hours=5))["discovery"] is None
    monkeypatch.setenv("GA4_PROPERTY_ALLOW", PID)                  # a partner build: its property list …
    out = world.run(tmp_path, now=NOW + timedelta(hours=6))
    assert out["discovery"] == "ok" and out["no_ga4"][A2] == "no_stream"
    monkeypatch.setenv("GA4_PROPERTY_ALLOW", ",".join((PID, PID_B)))   # … grows 1 h later: listed at once
    out = world.run(tmp_path, now=NOW + timedelta(hours=7))
    assert out["discovery"] == "ok" and A2 in out["apps"] and A2 not in out["no_ga4"]
    world.bad_rt = {RT_A, RT_B}                                    # every login fails: a changed list is tried …
    monkeypatch.setenv("GA4_PROPERTY_ALLOW", PID)
    assert world.run(tmp_path, now=NOW + timedelta(hours=8))["discovery"] == "failed"
    assert world.run(tmp_path, now=NOW + timedelta(hours=9))["discovery"] is None      # … not every run: 3 h apart
    assert world.run(tmp_path, now=NOW + timedelta(hours=11))["discovery"] == "failed"
    world.bad_rt = set()
    assert world.run(tmp_path, now=NOW + timedelta(hours=14))["discovery"] == "ok"


@pytest.mark.check("C-U21")
def test_a_property_time_zone_change_re_reads_its_apps_in_the_same_run(world, tmp_path):
    cfg = dict(CFG)
    m = gu.store_meta({"v": gu.STORE_V, "history_start": "2026-01-01", "window_end": "2026-09-23",
                       "next_rebuild": "2026-10-10", "covered": [["2026-01-01", "2026-09-23"]], "property_id": PID,
                       "stream_id": S1, "time_zone": "Asia/Kolkata", "impact_v": gu.IMPACT_V, "ret_from": "2026-01-01"})
    fresh = {"property_id": PID, "stream_id": S1, "last_ok": "2026-09-25T11:00:00Z", "last_try": "2026-09-25T11:00:00Z"}
    assert gu.plan(fresh, m, END, NOW, cfg, tz="Asia/Kolkata") is None     # same zone: min_hours rules
    assert gu.plan(fresh, m, END, NOW, cfg) is None                         # zone not known: as before
    assert gu.plan(fresh, m, END, NOW, cfg, tz="Etc/GMT") == "incr"         # zone changed: re-read now
    failed = dict(fresh, fail="http")
    assert gu.plan(failed, m, END, NOW, cfg, tz="Etc/GMT") is None          # a failed app still waits retry_hours
    world.run(tmp_path, cfg={"refresh_tokens": json.dumps({EMAIL_A: RT_A})})
    world.admin.tz = "Etc/GMT"                                               # the owner moves the properties' zone;
    out = world.run(tmp_path, now=NOW + timedelta(hours=4))                 # a new login lists them again (D33) …
    assert out["discovery"] == "ok" and (out["apps"][A1], out["apps"][A5]) == ("fetched", "fetched")   # … read now
    for aid in (A1, A2, A5):
        assert gu.load_store(gu.store_path(str(tmp_path), aid))["time_zone"] == "Etc/GMT"
    assert world.run(tmp_path, now=NOW + timedelta(hours=5))["apps"][A1] == "fresh"   # once, not every run


def test_files_are_deterministic_and_rewritten_only_on_change(world, tmp_path):
    t = world.truths[(PID, S1)]
    a = gu.fetch_full(_stub(t), END, 1300)
    b = gu.fetch_full(_stub(t), END, 1300)
    pa, pb = str(tmp_path / "a.json.gz"), str(tmp_path / "b.json.gz")
    assert gu.save_store(pa, a) and gu.save_store(pb, b)
    assert open(pa, "rb").read() == open(pb, "rb").read()         # same data → the same bytes
    mtime = os.stat(pa).st_mtime_ns
    assert gu.save_store(pa, json.loads(json.dumps(a))) is False and os.stat(pa).st_mtime_ns == mtime
    world.run(tmp_path)
    state_path = tmp_path / "ga4_uninstall" / "state.json"
    before = state_path.read_bytes()
    stores = {f: (tmp_path / "ga4_uninstall" / f).read_bytes() for f in os.listdir(tmp_path / "ga4_uninstall")}
    world.run(tmp_path, now=NOW + timedelta(hours=1))
    assert state_path.read_bytes() == before
    assert stores == {f: (tmp_path / "ga4_uninstall" / f).read_bytes() for f in os.listdir(tmp_path / "ga4_uninstall")}


def test_a_broken_state_file_or_store_is_never_fatal(world, tmp_path):
    d = tmp_path / "ga4_uninstall"
    d.mkdir()
    (d / "state.json").write_text("{not json")
    assert gu.load_state(str(tmp_path))["episodes"] == {}
    (d / (gu.file_key(A1) + ".json.gz")).write_bytes(b"garbage")
    assert gu.load_store(gu.store_path(str(tmp_path), A1)) is None
    out = world.run(tmp_path)
    assert out["apps"][A1] == "fetched"


def test_a_store_with_a_damaged_deflate_stream_is_fetched_again_and_rewritten(world, tmp_path):
    world.run(tmp_path)
    path = gu.store_path(str(tmp_path), A1)
    raw = bytearray(open(path, "rb").read())
    for i in range(30, 60):                                        # a valid gzip header, a broken body: zlib.error
        raw[i] ^= 0xFF
    open(path, "wb").write(bytes(raw))
    assert gu.load_store(path) is None
    out = world.run(tmp_path, now=NOW + timedelta(hours=21))       # its next fetch: nothing to add to → full, saved
    assert out["apps"][A1] == "fetched" and gu.load_state(str(tmp_path))["fetch"][A1]["last_kind"] == "full"
    assert gu.load_store(path)["window_end"] == (END + timedelta(days=1)).isoformat()
    open(path, "wb").write(bytes(raw))
    assert gu.save_store(path, {"v": 1}) is True and gu.load_store(path) == {"v": 1}


def test_the_newest_day_is_fetched_only_from_noon_in_the_propertys_timezone(world, tmp_path):
    early = datetime(2026, 9, 24, 19, 17, tzinfo=timezone.utc)    # 00:47 IST 25 Sep: 23 Sep ended only 24h ago
    assert gu.settled_end("Asia/Kolkata", early) == END - timedelta(days=1)
    assert gu.settled_end("Asia/Kolkata", early + timedelta(hours=11, minutes=13)) == END      # 12:00 IST
    assert gu.settled_end("No/Such_Zone", datetime(2026, 9, 25, 11, 59, tzinfo=timezone.utc)) == END - timedelta(days=1)
    world.run(tmp_path, now=early)
    assert gu.load_store(gu.store_path(str(tmp_path), A1))["window_end"] == (END - timedelta(days=1)).isoformat()
    out = world.run(tmp_path, now=early + timedelta(hours=21))     # 21:47 IST: 23 Sep has had ≥36h
    assert out["apps"][A1] == "fetched" and gu.load_store(gu.store_path(str(tmp_path), A1))["window_end"] == END.isoformat()


def test_refresh_never_prints(world, tmp_path, capsys):
    world.fail = lambda body: (_ for _ in ()).throw(RuntimeError("HTTP 403: PERMISSION_DENIED " + PID))
    world.run(tmp_path)
    world.fail = None
    world.run(tmp_path, now=NOW + timedelta(hours=5))
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_old_installs_and_unusable_rows_go_to_unplaced_never_guessed():
    t = Truth(END - timedelta(days=29), END, 200)
    t.cells[("(other)", END)] = 7                                  # GA4's "(other)" bucket
    t.cells[(END, END - timedelta(days=1))] = 3                    # uninstall BEFORE the first session
    st = gu.fetch_full(_stub(t), END, 1300)
    assert st["unplaced"][END.isoformat()] == 7
    assert st["unplaced"][(END - timedelta(days=1)).isoformat()] == 3
    assert all(int(l) >= 0 for lags in st["cohorts"].values() for l in lags)


def test_rebuilds_are_staggered_and_a_thin_rebuild_keeps_the_old_store(world, tmp_path):
    import zlib
    world.run(tmp_path)
    for aid in (A1, A2, A5):
        st = gu.load_store(gu.store_path(str(tmp_path), aid))
        assert st["next_rebuild"] == (END + timedelta(days=28 + zlib.crc32(aid.encode()) % 7)).isoformat()
        assert st["full_at"] == "2026-09-25T12:00:00Z"
    path = gu.store_path(str(tmp_path), A1)
    st = gu.load_store(path)
    st["next_rebuild"] = (END + timedelta(days=1)).isoformat()      # its rebuild day is tomorrow
    gu.save_store(path, st)
    state = gu.load_state(str(tmp_path))
    state["fetch"][A1]["meta"] = gu.store_meta(st)
    gu.save_state(str(tmp_path), state)
    old_hs = st["history_start"]
    world.truths[(PID, S1)] = Truth(END - timedelta(days=199), END + timedelta(days=1), 300)   # GA4 answers thin
    out = world.run(tmp_path, now=NOW + timedelta(hours=21))
    assert out["apps"][A1] == "failed"
    kept = gu.load_store(path)
    fx = gu.load_state(str(tmp_path))["fetch"][A1]
    assert fx["fail"] == "rebuild_mismatch" and kept["history_start"] == old_hs
    assert kept["daily"][END.isoformat()]["new"] == 1000                # the good history was not overwritten
    assert kept["next_rebuild"] == (END + timedelta(days=2)).isoformat()   # tried again tomorrow


# ── cells checked against the events report ──────────────────────────────────────────────────────

def _cells_asked(log, metric="totalUsers"):
    """The cells ranges asked, in order: the users report's (default), or the events path's ("eventCount")."""
    return [(date.fromisoformat(b["dateRanges"][0]["startDate"]), date.fromisoformat(b["dateRanges"][0]["endDate"]))
            for _, _, b in log if [x["name"] for x in b["dimensions"]] == ["firstSessionDate", "date"]
            and [x["name"] for x in b["metrics"]] == [metric]]


def _events_asked(log):
    return _cells_asked(log, "eventCount")


def test_a_long_cells_range_that_undercounts_is_split_until_complete_and_the_size_is_remembered():
    # the live bug: a firstSessionDate × date report over > 11 days silently returns 30% of its users
    t = Truth(END - timedelta(days=199), END, 1000, old_per_day=30)
    t.short = lambda s, e: 1.0 if (e - s).days + 1 <= 11 else 0.3
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    assert st["cohorts"] == _cells_of(t) and sum(st["unplaced"].values()) == 30 * 200    # the truth: nothing
    assert st["flags"]["incomplete_days"] == {} and st["flags"]["truncated"] == []       # lost, nothing twice
    assert st["cells_chunk_days"] == 11                            # the longest size that verified
    asked = _cells_asked(log)
    assert asked[1] == (t.start, t.start) and st["users_ok_days"] is None   # short: its oldest day asked ALONE —
    del asked[1]                                                   # complete, so the slice's LENGTH, no loss by age
    assert asked[:4] == [(t.start, t.start + timedelta(days=89)), (t.start, t.start + timedelta(days=44)),
                         (t.start, t.start + timedelta(days=21)), (t.start, t.start + timedelta(days=10))]  # halves
    assert _events_asked(log) == []                                # nothing short: nothing re-read by events
    rest = [(s, e) for s, e in asked if s > t.start + timedelta(days=89)]
    assert len(rest) == 10 and all((e - s).days + 1 == 11 for s, e in rest[:-1])   # then straight at what worked
    log2 = []                                                      # the next fetch starts at 11: no short slice
    st2 = gu.fetch_full(_stub(t, log=log2), END, 1300, old_store=st)
    assert len(_cells_asked(log2)) == 19 and st2["cohorts"] == _cells_of(t)
    assert st2["cells_chunk_days"] == 16                           # all comfortably complete → try 1.5× next time
    st3 = gu.fetch_full(_stub(t, log=[]), END, 1300, old_store=st2)
    assert st3["cohorts"] == _cells_of(t) and st3["cells_chunk_days"] <= 11   # too long again → back down


def test_the_next_slice_size_grows_back_and_ignores_a_day_that_is_short_at_any_size():
    daily = {"2026-09-%02d" % d: {"un": 1000} for d in range(1, 31)}
    ok = lambda n, cov=1.0: {"days": n, "cov": cov, "ok": True}                                   # noqa: E731
    assert gu.next_chunk([ok(20), ok(20), ok(5)], 20, daily, {}) == 30                  # comfortable: 1.5×
    assert gu.next_chunk([ok(20, 0.98)], 20, daily, {}) == 20                           # complete, not comfortable
    assert gu.next_chunk([ok(14)], 20, daily, {}) == 20                                 # 20 never tried: no growth
    assert gu.next_chunk([ok(1, None), ok(1, None)], 1, daily, {}) == 2                 # a quiet app grows back
    assert gu.next_chunk([ok(60), ok(60)], 60, daily, {}) == gu.FULL_CHUNK_DAYS         # never above 90
    bad = {"days": 2, "cov": 0.75, "ok": False, "span": ["2026-09-01", "2026-09-02"],
           "got": {"2026-09-01": 500, "2026-09-02": 1000}}
    one = {"days": 1, "cov": 0.5, "ok": False, "span": ["2026-09-01"], "got": {"2026-09-01": 500}}
    # 1 Sep is short even alone (GA4 itself): its failures say nothing about the slice length
    assert gu.next_chunk([bad, one, ok(1)], 2, daily, {"2026-09-01": 0.5}) == 2
    assert gu.next_chunk([bad, ok(1), ok(1)], 2, daily, {}) == 1                        # a real shortfall


def test_a_day_short_even_alone_is_kept_flagged_and_never_shrinks_the_slices():
    t = Truth(END - timedelta(days=99), END, 1000)
    bad = END - timedelta(days=40)
    t.short_day = {bad: 0.5}                                       # GA4 returns half that day's cells, at any range
    st = gu.fetch_full(_stub(t), END, 1300)
    inc = st["flags"]["incomplete_days"]
    assert list(inc) == [bad.isoformat()] and 0.47 < inc[bad.isoformat()] <= 0.5   # kept, recorded: shown, not hidden
    got = {(c, int(l)): u for c, lags in st["cohorts"].items() for l, u in lags.items()}
    for (c, d), u in t.cells.items():
        assert got.get((c.isoformat(), (d - c).days), 0) == (int(u * 0.5) if d == bad else u)   # only that day
    assert st["cells_chunk_days"] == gu.FULL_CHUNK_DAYS            # one odd day doesn't cost 1-day slices forever
    assert gu.stored_coverage(st, bad - timedelta(days=5), bad + timedelta(days=5)) == inc
    t.short_day = {}                                               # GA4 answers that day in full later:
    gu.fetch_incr(_stub(t), st, END + timedelta(days=0), 45)       # re-read → the flag goes with the old verdict
    assert st["flags"]["incomplete_days"] == {} and st["cohorts"] == _cells_of(t)


def test_the_incremental_window_is_checked_and_split_too():
    t = Truth(END - timedelta(days=119), END, 2000)
    st = gu.fetch_full(_stub(t), END - timedelta(days=1), 1300)
    assert st["cells_chunk_days"] == gu.FULL_CHUNK_DAYS
    t.short = lambda s, e: 1.0 if (e - s).days + 1 <= 4 else 0.2   # now even 14 days come back short
    t.cells[(END - timedelta(days=9), END - timedelta(days=3))] += 40          # (and some late data arrived)
    log = []
    gu.fetch_incr(_stub(t, log=log), st, END, 14)
    assert st["cohorts"] == _cells_of(t) and st["flags"]["incomplete_days"] == {}
    a = END - timedelta(days=13)
    D = lambda i, j: (a + timedelta(days=i), a + timedelta(days=j))                       # noqa: E731
    assert _cells_asked(log) == [D(0, 13), D(0, 6), D(0, 2), D(3, 6), D(7, 13), D(7, 9), D(10, 13)]   # halves
    assert st["cells_chunk_days"] == 4                             # the longest that verified
    assert st["last_window"] == [(END - timedelta(days=13)).isoformat(), END.isoformat()]


def test_quota_running_low_while_re_asking_keeps_the_old_store_and_holds_the_property(world, tmp_path):
    world.run(tmp_path)
    before = {a: open(gu.store_path(str(tmp_path), a), "rb").read() for a in (A1, A5)}
    for k in ((PID, S1), (PID, S5)):
        world.truths[k].short = lambda s, e: 1.0 if (e - s).days + 1 <= 3 else 0.5
    world.quota = lambda ga: {"tokensPerHour": {"consumed": 30, "remaining": 1000}}
    out = world.run(tmp_path, now=NOW + timedelta(hours=21))
    got = sorted((out["apps"][A1], out["apps"][A5]))
    assert got == ["deferred", "failed"]                           # the first one stopped mid-way, the other held
    failed = A1 if out["apps"][A1] == "failed" else A5
    assert gu.load_state(str(tmp_path))["fetch"][failed]["fail"] == "quota"
    for a in (A1, A5):                                             # no half-verified store written
        assert open(gu.store_path(str(tmp_path), a), "rb").read() == before[a]


def _silent(st, t):
    """Event days whose stored cells fall short of the truth WITHOUT an incomplete flag — the owner's rule: none."""
    want, got = {}, {}
    for (c, d), u in t.cells.items():
        want[d] = want.get(d, 0) + u
    for c, lags in st["cohorts"].items():
        for lag, u in lags.items():
            d = date.fromisoformat(c) + timedelta(days=int(lag))
            got[d] = got.get(d, 0) + u
    return sorted(d for d in want if got.get(d, 0) < want[d] and d.isoformat() not in st["flags"]["incomplete_days"])


def test_a_shortfall_at_every_size_is_flagged_day_by_day_at_a_bounded_cost():
    # GA4 itself returns 85% of EVERY day's cells, users and events alike, even asked alone (thresholding, say):
    # splitting can't help. The oldest day alone is short, and so is every age the halving probes: users cells
    # are trusted at no age (edge −1), every day goes by events — as short — and after 3 such days a slice that
    # reads like them is kept and flagged day by day, not split to single days
    t = Truth(END - timedelta(days=999), END, 1000, old_per_day=30)
    t.short_day = {END - timedelta(days=i): 0.85 for i in range(1000)}
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    inc = st["flags"]["incomplete_days"]
    assert st["users_ok_days"] == -1 and len(_cells_asked(log)) <= 1 + 2 * 11   # the first slice + ≤ 11 probes,
                                                                                # each short one confirmed
    assert len(_events_asked(log)) <= 30                           # was 1,988 (every slice down to single days)
    assert len(inc) == 1000 and all(0.8 < c <= 0.85 for c in inc.values()) and _silent(st, t) == []
    assert st["cells_chunk_days"] == st["events_chunk_days"] == gu.FULL_CHUNK_DAYS   # shorter slices would not help
    log = []
    gu.fetch_incr(_stub(t, log=log), st, END, 14)
    assert len(_cells_asked(log) + _events_asked(log)) <= 10                                         # was 27
    assert len(st["flags"]["incomplete_days"]) == 1000
    # a length limit on top of it is still found (11 days: 85%, longer: a third of that) and used
    t.short = lambda s, e: 1.0 if (e - s).days + 1 <= 11 else 0.3
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    assert st["events_chunk_days"] == 11 and len(_cells_asked(log) + _events_asked(log)) < 150
    assert all(0.8 < c <= 0.85 for c in st["flags"]["incomplete_days"].values()) and _silent(st, t) == []


def test_past_the_call_cap_or_the_run_budget_a_short_slice_is_kept_and_flagged_never_split(monkeypatch):
    t = Truth(END - timedelta(days=199), END, 1000, old_per_day=30)
    t.short = lambda s, e: 1.0 if (e - s).days + 1 <= 11 else 0.3
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300, stop=lambda: True)      # the run budget is spent
    D = lambda i, j: (t.start + timedelta(days=i), t.start + timedelta(days=j))       # noqa: E731
    assert _cells_asked(log) == [D(0, 89), D(90, 179), D(180, 199)]                    # none split …
    inc = st["flags"]["incomplete_days"]
    assert len(inc) == 200 and all(0.25 < c <= 0.3 for c in inc.values()) and _silent(st, t) == []   # … all shown
    t.short = lambda s, e: 1.0 if (e - s).days + 1 <= 3 else 0.3
    monkeypatch.setattr(gu, "CELLS_MAX_CALLS", -90)                # a 200-day window: splitting stops at 10 slices
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    asked = _cells_asked(log)
    assert asked[1] == D(0, 0)                                     # (the first slice read short: its oldest day
    late = [a + timedelta(days=i) for a, b in asked[10:] for i in range((b - a).days + 1)]   # asked alone — fine)
    assert len(late) == len(set(late))                             # from the 10th slice on, none split again …
    assert st["flags"]["incomplete_days"] and _silent(st, t) == []  # … the short ones kept, their days flagged
    assert st["cells_chunk_days"] == 3                             # and the next fetch starts at what verified


def test_halves_too_small_to_judge_keep_the_shortfall_their_parent_proved():
    # ~180 uninstalls a day: one day alone is too few to judge (CELLS_MIN_USERS). Ranges over 3 days come back
    # half full — and one day GA4 returns at 30% at ANY size: the slices around it prove that, so it's flagged
    t = Truth(END - timedelta(days=199), END, 200)
    t.short = lambda s, e: 1.0 if (e - s).days + 1 <= 3 else 0.5
    bad = END - timedelta(days=60)
    t.short_day = {bad: 0.3}
    st = gu.fetch_full(_stub(t), END, 1300)
    inc = st["flags"]["incomplete_days"]
    assert list(inc) == [bad.isoformat()] and 0.25 < inc[bad.isoformat()] <= 0.3 and _silent(st, t) == []
    assert st["cells_chunk_days"] == 3                             # an unjudged 1-day slice proves nothing (was 1)


def test_other_rows_read_short_so_a_folded_slice_is_split_not_passed():
    # GA4's high-cardinality answer: long ranges fold half of each cell into "(other)" — every user is there,
    # their install day is not. Counted as covered, the slice passed at 100% with half its cohorts missing
    t = Truth(END - timedelta(days=199), END, 1000)
    t.other = lambda s, e: 0.5 if (e - s).days + 1 > 11 else 0.0
    st = gu.fetch_full(_stub(t), END, 1300)
    assert st["cohorts"] == _cells_of(t) and st["flags"]["incomplete_days"] == {} and not st["unplaced"]
    t.other = lambda s, e: 0.2                                     # folded even for a single day: flagged
    st = gu.fetch_full(_stub(t), END, 1300)
    inc = st["flags"]["incomplete_days"]
    assert len(inc) == 200 and all(0.75 < c < 0.85 for c in inc.values()) and _silent(st, t) == []


def test_the_slice_size_grows_only_when_longer_slices_read_like_the_shorter_ones():
    daily = {"2026-09-%02d" % d: {"un": 1000} for d in range(1, 30)}
    daily["2026-09-30"] = {"un": 300}

    def rec(a, n, cov):
        span = ["2026-09-%02d" % d for d in range(a, a + n)]
        return {"days": n, "cov": cov, "ok": True, "span": span, "got": {d: int(daily[d]["un"] * cov) for d in span}}
    # this app's complete slices read 107%: 20-day ones at 100% lose ~7% — "≥99%" alone would grow them
    assert gu.next_chunk([rec(1, 20, 1.0), rec(21, 5, 1.07)], 20, daily, {}) == 20
    assert gu.next_chunk([rec(1, 20, 1.06), rec(21, 5, 1.07)], 20, daily, {}) == 30
    assert gu.next_chunk([rec(1, 20, 1.0), rec(30, 1, 1.07)], 20, daily, {}) == 30     # 300 users: too few to say


def test_a_short_re_read_never_replaces_cells_we_hold_in_full():
    t = Truth(END - timedelta(days=99), END, 1000)
    st = gu.fetch_full(_stub(t), END - timedelta(days=1), 1300)
    glitch = END - timedelta(days=5)
    t.short_day = {glitch: 0.4}                                    # a GA4 hiccup on the re-read — not news
    gu.fetch_incr(_stub(t), st, END, 14)
    assert st["cohorts"] == _cells_of(t) and st["flags"]["incomplete_days"] == {}    # what we held stays
    held = {c: dict(l) for c, l in st["cohorts"].items()}
    t.cells[(glitch - timedelta(days=3), glitch)] += 300           # late app_remove arrived since, and the re-read
    gu.fetch_incr(_stub(t), st, END, 14)                           # is short again: we keep ours — lacking those 300
    inc = st["flags"]["incomplete_days"]
    assert st["cohorts"] == held and list(inc) == [glitch.isoformat()] and 0.7 < inc[glitch.isoformat()] < 0.97
    t.short_day = {}
    gu.fetch_incr(_stub(t), st, END, 14)                           # answered in full: replaced, flag gone
    assert st["cohorts"] == _cells_of(t) and st["flags"]["incomplete_days"] == {}
    t.short_day = {glitch: 0.4}                                    # a full re-pull is held the same way
    st2, ok = gu.apply_rebuild(st, gu.fetch_full(_stub(t), END, 1300))
    assert ok and st2["cohorts"] == _cells_of(t) and st2["flags"]["incomplete_days"] == {}


def test_a_full_re_pull_the_day_after_a_full_one_records_only_what_a_daily_re_read_covers():
    from admob_iq.engine import uninstall as eng
    t = Truth(END - timedelta(days=99), END, 1000)
    old = gu.fetch_full(_stub(t), END - timedelta(days=1), 1300)
    old.update(time_zone="UTC", fetched_at="2026-09-24T12:00:00Z", full_at="2026-09-24T12:00:00Z")
    base = gu.revision_base(old, "UTC")                            # the whole history (≤ 30 days old) was read
    new = gu.fetch_full(_stub(t), END, 1300)                       # the v2 re-pull, next day
    gu.record_revisions(new, base, date(2026, 9, 25), new["last_window"], 14)
    assert set(new["revisions"]["2026-09-25"]["un"]) == {str(a) for a in range(2, 15)}   # not 2..30: one thin
    assert eng.lateness(eng.revision_sums(new))["final_age"] == 15                        # age 30 ends no chain


# ── store format v2: a clean re-pull, and the old alert history starts over ─────────────────────────

def test_an_older_store_is_re_pulled_at_once_and_only_its_alert_history_is_reset(world, tmp_path):
    world.run(tmp_path)
    path = gu.store_path(str(tmp_path), A1)
    old = gu.load_store(path)
    old["v"] = 1                                                   # what the first production run wrote
    old.pop("cells_chunk_days", None)
    for lags in old["cohorts"].values():                           # … with its big-app undercount
        for k in lags:
            lags[k] = max(1, lags[k] // 50)
    gu.save_store(path, old)
    state = gu.load_state(str(tmp_path))
    state["fetch"][A1]["meta"] = dict(gu.store_meta(old), v=None)
    for a in (A1, A2):
        state["eval"][a] = {"end": END.isoformat(), "stage": "stable", "stable_hold": 7, "streak": {},
                            "claimed": {"up": [["2026-09-01", "2026-09-07"]]}}
        state["episodes"]["%s|cohort|up" % a] = {"id": a + "|x", "app_id": a, "family": "cohort", "dir": "up"}
        state["closed"].append({"id": a + "|y", "app_id": a, "family": "cohort", "dir": "down"})
    gu.save_state(str(tmp_path), state)
    out = world.run(tmp_path, now=NOW + timedelta(hours=1))        # 1h later — far inside min_hours
    assert out["apps"][A1] == "fetched" and out["apps"][A2] == "fresh" and out["counts"]["full"] == 1
    st = gu.load_store(path)
    assert st["v"] == gu.STORE_V and st["cohorts"] == _cells_of(world.truths[(PID, S1)])
    state = gu.load_state(str(tmp_path))
    assert A1 not in state["eval"] and not [e for e in state["episodes"].values() if e["app_id"] == A1]
    assert not [e for e in state["closed"] if e["app_id"] == A1]
    assert A2 in state["eval"] and "%s|cohort|up" % A2 in state["episodes"]              # the others: untouched
    assert [e["id"] for e in state["closed"]] == [A2 + "|y"]
    assert gu.plan(state["fetch"][A1], state["fetch"][A1]["meta"], END, NOW + timedelta(hours=2), CFG) is None


def test_an_unreadable_older_store_still_starts_its_alert_history_over(world, tmp_path):
    world.run(tmp_path)
    state = gu.load_state(str(tmp_path))
    state["fetch"][A1]["meta"]["v"] = 1                            # a v1 store (its alerts from unchecked data) …
    state["eval"][A1] = {"end": END.isoformat(), "stage": "stable", "stable_hold": 7, "streak": {"cohort|up": 3},
                         "claimed": {"up": [["2026-09-01", "2026-09-07"]]}}
    state["episodes"]["%s|cohort|up" % A1] = {"id": A1 + "|x", "app_id": A1, "family": "cohort", "dir": "up"}
    gu.save_state(str(tmp_path), state)
    with open(gu.store_path(str(tmp_path), A1), "wb") as f:       # … that can't be read any more
        f.write(b"\x1f\x8b\x08\x00broken")
    out = world.run(tmp_path, now=NOW + timedelta(hours=1))
    assert out["apps"][A1] == "fetched" and gu.load_store(gu.store_path(str(tmp_path), A1))["v"] == gu.STORE_V
    state = gu.load_state(str(tmp_path))
    assert A1 not in state["eval"] and not [e for e in state["episodes"].values() if e["app_id"] == A1]


def test_a_kept_older_day_from_an_unchecked_store_is_checked_from_what_is_stored():
    t = Truth(END - timedelta(days=199), END, 1000)
    old = gu.fetch_full(_stub(t), END - timedelta(days=3), 1300)
    old["v"] = 1
    thin = old["history_start"]                                    # a day GA4 no longer returns …
    for c, lags in old["cohorts"].items():                         # … whose cells the v1 fetch undercounted
        for lag in list(lags):
            if (date.fromisoformat(c) + timedelta(days=int(lag))).isoformat() == thin:
                lags[lag] //= 4
    new = gu.fetch_full(_stub(Truth(END - timedelta(days=99), END, 1000)), END, 1300)
    st, ok = gu.apply_rebuild(old, new)
    assert ok and st["history_start"] == thin                      # kept, never trimmed — and flagged
    assert list(st["flags"]["incomplete_days"]) == [thin] and st["flags"]["incomplete_days"][thin] < 0.5


# ── late data: how late GA4 really is, measured from the day-to-day re-reads ───────────────────────

LATE = {2: 0.7, 3: 0.85, 4: 0.95, 5: 0.99}


def test_lateness_is_measured_from_the_daily_re_reads(world, tmp_path):
    from admob_iq.engine import uninstall as eng
    for t in world.truths.values():
        t.late = lambda age: LATE.get(age, 1.0 if age > 5 else 0.7)
        t.late_new = lambda age: 0.9 if age == 2 else 1.0
    for k in range(6):                                             # six daily runs (IST fetch day 25 Sep … 30 Sep)
        now = NOW + timedelta(days=k)
        for t in world.truths.values():
            t.asof = (now + timedelta(hours=5, minutes=30)).date()
        world.run(tmp_path, now=now)
    st = gu.load_store(gu.store_path(str(tmp_path), A1))
    assert sorted(st["revisions"]) == ["2026-09-%02d" % d for d in range(26, 31)]     # one entry per daily re-read
    rec = st["revisions"]["2026-09-26"]["un"]
    assert set(rec) == {str(a) for a in range(2, 11)}              # the days that fetch read again, by their age
    L = eng.lateness(eng.revision_sums(st))
    assert L["ages"][0] == 2 and L["final_age"] == 11
    assert [round(x, 2) for x in L["un"][:5]] == [0.7, 0.85, 0.95, 0.99, 1.0]        # exactly GA4's lateness
    assert L["new"][:2] == [0.9, 1.0] and L["fetches"] == 5
    for t in world.truths.values():                                # a run that skipped a day records nothing
        t.asof += timedelta(days=2)
    world.run(tmp_path, now=NOW + timedelta(days=7))
    assert sorted(gu.load_store(gu.store_path(str(tmp_path), A1))["revisions"])[-1] == "2026-09-30"


# ── users lost by age: the events path, the best read per day, the v2 repair ────────────────────────

def _aged(days, new, lost_after=70, lost=0.03, recent_ev=0.85, old_ev=1.0, old_per_day=100):
    """The live picture: install-day USERS come back at `lost` of the truth for event days older than
    `lost_after` days before t.today — at ANY range, even one day — while install-day EVENTS come back at
    `recent_ev` of the truth up to that age (~85% on some apps) and `old_ev` past it."""
    t = Truth(END - timedelta(days=days - 1), END, new, old_per_day=old_per_day)
    t.today = END
    t.users_day = lambda d: 1.0 if (t.today - d).days <= lost_after else lost
    t.events_day = lambda d: recent_ev if (t.today - d).days <= lost_after else old_ev
    return t


def _off(st, t, tol=0.03):
    """Event days (not flagged incomplete) whose stored cell users are more than `tol` off the truth's."""
    want = {d.isoformat(): u for d, u in t.un_by_day().items() if d <= date.fromisoformat(st["window_end"])}
    got = gu._day_totals(st, sorted(want))
    inc = st["flags"]["incomplete_days"]
    return sorted(k for k, u in want.items() if k not in inc and u and abs(got[k] - u) > tol * u)


def _asked_days(ranges):
    return {(a + timedelta(days=i)).isoformat() for a, b in ranges for i in range((b - a).days + 1)}


def _src(st, kind):
    return {k for k, s in st["cell_src"].items() if s["src"] == kind}


def _as_v2(t, end=END):
    """What the v2 code wrote for `t`: users cells only (no age probe, no events path), the short days flagged."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gu, "_probe", lambda *a, **k: (None, None))
        mp.setattr(gu, "_events_pass", lambda ga, p, start, end, place_from, cut, echunk, *a, **k: echunk)
        st = gu.fetch_full(_stub(t), end, 1300)
    for k in ("cell_src", "users_ok_days", "events_chunk_days", "impact_v", "usage", "vuse", "vads", "vads_mark", "ret",
              "ret_from", "ret_to"):
        del st[k]                                                  # (nor the update-impact data: that came later)
    del st["flags"]["users_k"], st["flags"]["impact"]
    st["v"] = 2
    return st


def test_users_lost_by_age_come_from_the_events_path_and_recent_days_stay_users():
    t = _aged(400, 3000)
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    days = [d.isoformat() for d in gu._days(t.start, END)]
    young = {k for k in days if (END - date.fromisoformat(k)).days <= 70}
    assert st["users_ok_days"] == 70 and st["flags"]["incomplete_days"] == {}      # the edge, to the day
    assert _src(st, "users") == young and _src(st, "events_scaled") == set(days) - young
    assert _off(st, t) == []                                       # every day within 3% of the truth
    # the cost: the first (oldest) slice, its oldest day alone + halving to the edge (one day a probe, a short one
    # confirmed by the day past it), ONE users slice over the young days and 90-day events slices over the old
    assert len(_cells_asked(log)) <= 1 + 10 + 6 + 1                # ones — the recent days' 85% events never read:
                                                                   # users are complete there
    assert len(_events_asked(log)) == 4 and _asked_days(_events_asked(log)) == set(days) - young
    log = []
    gu.fetch_incr(_stub(t, log=log), st, END, 14)                  # the daily re-read: users, nothing by events
    assert len(_cells_asked(log)) == 1 and _events_asked(log) == [] and _off(st, t) == []
    assert _src(st, "users") == young and st["users_ok_days"] == 70


def test_events_are_scaled_to_users_by_the_days_ratio_in_whole_users():
    got = gu._scale_day([(("2026-01-01", "0"), 105), (("2026-01-01", "3"), 10), (None, 1)], 0.95)
    assert got == {("2026-01-01", "0"): 100, ("2026-01-01", "3"): 9, None: 1}     # 116 × 0.95 = 110.2 → 110
    assert sum(gu._scale_day([(i, 21) for i in range(7)], 20 / 21).values()) == 140   # the day adds up


def test_a_rebuild_never_overwrites_a_day_verified_from_users_while_it_was_young():
    t = _aged(1000, 3000)
    t.today = END - timedelta(days=28)
    old = gu.fetch_full(_stub(t), END - timedelta(days=28), 1300)
    young = _src(old, "users")                                     # verified from users 28 days ago …
    held = gu._day_totals(old, sorted(young))
    assert len(young) == 71 and _off(old, t) == []
    t.today = END                                                  # … the oldest 28 of them are past the edge now:
    log = []                                                       # GA4 answers them short by users
    new = gu.fetch_full(_stub(t, log=log), END, 1300, old_store=json.loads(json.dumps(old)))
    assert not _asked_days(_events_asked(log)) & young             # nothing could beat them: never even asked
    assert len(_cells_asked(log)) == 2 and new["users_ok_days"] == 70   # one probe past the edge (short) + 1 slice
    st, ok = gu.apply_rebuild(json.loads(json.dumps(old)), new)
    assert ok and young <= _src(st, "users") and gu._day_totals(st, sorted(young)) == held
    assert st["flags"]["incomplete_days"] == {} and _off(st, t) == []
    # a re-pull that asks for them anyway (nothing to go by): neither an events estimate nor a short read wins
    for ev in (1.0, 0.5):
        t.events_day = lambda d, ev=ev: 0.85 if (t.today - d).days <= 70 else ev
        new = gu.fetch_full(_stub(t), END, 1300)
        assert young - _src(new, "users")                          # (read as events / short this time)
        st, ok = gu.apply_rebuild(json.loads(json.dumps(old)), new)
        assert ok and young <= _src(st, "users") and gu._day_totals(st, sorted(young)) == held
        assert st["flags"]["incomplete_days"] == {} and _off(st, t) == []   # older: the complete estimate held


def test_a_known_edge_moves_when_the_day_past_it_reads_complete():
    t = _aged(400, 3000)
    old = gu.fetch_full(_stub(t), END, 1300)
    old["users_ok_days"] = 30                                      # learned too young (say, a GA4 hiccup)
    log = []
    new = gu.fetch_full(_stub(t, log=log), END, 1300, old_store=old)
    assert new["users_ok_days"] == 70 and len(_cells_asked(log)) <= 2 + 9 + 2 + 5   # probe 31, the oldest, halving
                                                                                    # (a short probe confirmed)
    assert _src(new, "users") == {k for k in new["cell_src"] if (END - date.fromisoformat(k)).days <= 70}
    old.pop("users_ok_days")                                       # a v2 store: read off its flags — never a young
    old["flags"]["incomplete_days"] = {(END - timedelta(days=i)).isoformat(): 0.5 for i in range(20)}   # run
    assert gu._stored_edge(old) is None
    old["flags"]["incomplete_days"] = {k: 0.03 for k in old["daily"] if (END - date.fromisoformat(k)).days > 70}
    assert gu._stored_edge(old) == 70


def test_a_day_short_by_users_and_by_events_stays_flagged():
    t = _aged(300, 3000, old_ev=0.5)                               # old days: users 3%, events 50% — both short
    glitch = END - timedelta(days=20)
    t.short_day = {glitch: 0.4}                                    # and one young day GA4 answers at 40%, both ways
    st = gu.fetch_full(_stub(t), END, 1300)
    inc = st["flags"]["incomplete_days"]
    old = {d.isoformat() for d in gu._days(t.start, END) if (END - d).days > 70}
    assert set(inc) == old | {glitch.isoformat()} and _silent(st, t) == [] and _off(st, t) == []
    assert all(0.45 < inc[k] <= 0.5 for k in old) and old <= _src(st, "events_scaled")   # the better short read
    assert 0.37 < inc[glitch.isoformat()] <= 0.4 and glitch.isoformat() in _src(st, "users")   # 40% × 85% < 40%
    from admob_iq.engine import uninstall as eng
    d, _ = eng.evaluate_app(st, A1, "One", {}, "2026-09-25T12:00:00Z")
    assert d["flags"]["cell_days"] == {"users": 300 - len(inc), "events": 0, "estimated": 0, "incomplete": len(inc)}


def test_an_old_events_day_sits_on_the_users_cells_scale_so_a_stable_app_raises_no_alert():
    # users cells are sketches: a complete users day reads ~98–107% of the day's app_remove users (un), app by
    # app. An events day scaled to un alone (or left at its events coverage) sits a few % under the recent users
    # days every alert compares it with — a stable app then shows a false "all-time normal se zyada"
    from admob_iq.engine import uninstall as eng

    def fetch(users, old_ev):
        t = _aged(600, 3000, old_ev=old_ev)
        t.users_day = lambda d: users if (t.today - d).days <= 70 else 0.03
        return t, gu.fetch_full(_stub(t), END, 1300)
    for users, old_ev in ((1.03, 1.0), (1.0, 0.98)):
        t, st = fetch(users, old_ev)
        k = st["flags"]["users_k"]
        assert st["users_ok_days"] == 70 and st["flags"]["incomplete_days"] == {} and abs(k - users) < 0.005
        old = sorted(_src(st, "events_scaled"))
        un, tot = t.un_by_day(), gu._day_totals(st, old)
        assert len(old) == 529 and all(abs(tot[x] - un[date.fromisoformat(x)] * k) <= 0.5 for x in old)
        assert {st["cell_src"][x]["k"] for x in old} == {k}        # the scale each day was put on, kept
        d, _ = eng.evaluate_app(st, A1, "One", {}, "2026-09-25T12:00:00Z")
        assert d["alerts"] == [], (users, old_ev)
    with pytest.MonkeyPatch.context() as mp:                       # (the same app with every events day on un
        mp.setattr(gu, "_users_k", lambda p, held=None: 1.0)       #  alone: the false alert this prevents)
        _, st = fetch(1.03, 1.0)
    d, _ = eng.evaluate_app(st, A1, "One", {}, "2026-09-25T12:00:00Z")
    assert d["alerts"] and "all-time normal se zyada" in d["alerts"][0]["text"]


def test_old_events_days_nearly_complete_are_taken_whole_far_short_ones_stay_flagged():
    # eventCount is an exact count (a complete read is 100%), judged at EVENTS_MIN_COVERAGE: old days read 96.8%
    # live (taken — the day scaled as one to its users) and 77% (flagged, its shortfall in sight)
    t = _aged(300, 3000, old_ev=0.968)
    st = gu.fetch_full(_stub(t), END, 1300)
    old = sorted(_src(st, "events_scaled"))
    un, tot = t.un_by_day(), gu._day_totals(st, old)
    assert len(old) == 229 and st["flags"]["incomplete_days"] == {}
    assert all(tot[x] == un[date.fromisoformat(x)] for x in old)          # the day's users (its scale is 1 here)
    assert all(0.95 < st["cell_src"][x]["cov"] < 0.97 for x in old)       # and what the read held of it, kept
    t = _aged(300, 3000, old_ev=0.77)
    st = gu.fetch_full(_stub(t), END, 1300)
    inc = st["flags"]["incomplete_days"]
    assert set(inc) == set(old) and all(0.75 < c <= 0.77 for c in inc.values()) and _silent(st, t) == []


def test_late_data_leaves_a_held_users_day_short_so_a_complete_events_read_replaces_it_else_it_is_flagged():
    t = Truth(END - timedelta(days=199), END, 3000)
    t.late = lambda age: 1.0 if age > 3 else {2: 0.909, 3: 1.0}.get(age, 0.8)
    day = END - timedelta(days=1)
    k = day.isoformat()
    for ev_share in (1.0, 0.5):
        t.asof, t.users_day, t.events_day = END + timedelta(days=1), None, None
        st = gu.fetch_full(_stub(t), END, 1300)                    # the day read complete at 2 days old (91% of it
        held = gu._day_totals(st, [k])[k]                          # is in by then) …
        assert held == st["daily"][k]["un"] and k not in st["flags"]["incomplete_days"]
        t.asof = END + timedelta(days=2)                           # … a day later its late 10% is in, and GA4
        t.users_day = lambda d: 0.5 if d == day else 1.0           # answers its users at half
        t.events_day = lambda d, e=ev_share: e if d == day else 1.0
        gu.fetch_incr(_stub(t), st, END, 14)
        un, got = st["daily"][k]["un"], gu._day_totals(st, [k])[k]
        assert un > 1.09 * held
        if ev_share == 1.0:                                        # its events read complete: that replaces ours
            assert got == un and st["cell_src"][k]["src"] == "events_scaled"
            assert k not in st["flags"]["incomplete_days"]
        else:                                                      # short too: ours stays — FLAGGED at what it
            assert got == held and st["flags"]["incomplete_days"][k] == round(held / un, 4)   # holds now
            assert st["cell_src"][k]["src"] == "users" and st["cell_src"][k]["cov"] == round(held / un, 4)


def test_a_complete_re_read_lower_than_the_day_we_hold_does_not_replace_it():
    # late data only adds: a re-read still "complete" that holds less of the day than ours lost something
    t = _aged(300, 3000)
    old = gu.fetch_full(_stub(t), END, 1300)
    ev_days = sorted(_src(old, "events_scaled"))[:4]
    us_days = sorted(_src(old, "users"))[20:24]                    # users days past any late data
    t.events_day = lambda d: 0.96 if d.isoformat() in ev_days else 0.85 if (t.today - d).days <= 70 else 1.0
    t.users_day = lambda d: 0.975 if d.isoformat() in us_days else 1.0 if (t.today - d).days <= 70 else 0.03
    new = gu.fetch_full(_stub(t), END, 1300)                       # (nothing held: every day asked again)
    assert new["flags"]["incomplete_days"] == {} and all(new["cell_src"][x]["cov"] < 0.97 for x in ev_days + us_days)
    st, ok = gu.apply_rebuild(json.loads(json.dumps(old)), new)
    assert ok and st["flags"]["incomplete_days"] == {}
    assert gu._day_totals(st, ev_days + us_days) == gu._day_totals(old, ev_days + us_days)   # ours stayed …
    assert all(st["cell_src"][x]["cov"] == 1.0 for x in ev_days + us_days)                    # … with their source


def test_one_day_short_at_any_range_does_not_move_the_users_edge():
    # a day GA4 answers short at ANY range (seen live) is no loss by age: a probe landing on it is confirmed by the
    # day past it — complete there, so the edge stays where users really go short and only that day is flagged
    for ages in ((49,), (49, 24, 12), (61, 30)):
        t = _aged(400, 3000)
        t.short_day = {END - timedelta(days=a): 0.6 for a in ages}
        st = gu.fetch_full(_stub(t), END, 1300)
        assert st["users_ok_days"] == 70, ages
        assert set(st["flags"]["incomplete_days"]) == {(END - timedelta(days=a)).isoformat() for a in ages}
        assert _off(st, t) == [] and _silent(st, t) == []
    t = _aged(400, 3000, lost_after=10)                            # a users loss that young is something else: the
    st = gu.fetch_full(_stub(t), END, 1300)                        # edge never goes under EDGE_MIN_DAYS (the days
    assert st["users_ok_days"] == gu.EDGE_MIN_DAYS                 # past the loss read short go by events anyway)
    assert st["flags"]["incomplete_days"] == {} and _off(st, t) == []


def test_launch_weeks_too_small_to_judge_still_lead_to_the_users_edge_at_a_bounded_cost():
    # an app's first weeks often hold < CELLS_MIN_USERS uninstalls even 7 days together: the probe goes to the
    # oldest day that CAN be judged — never "no loss by age" for want of one (that read all 1,000 days by users)
    t = _aged(1000, lambda c: 5 if (c - (END - timedelta(days=999))).days < 20 else 3000, old_per_day=0)
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    assert st["users_ok_days"] == 70 and len(_uni(log)) <= 40 and _off(st, t) == [] and _silent(st, t) == []
    assert len(_imp(log)) <= 2 + -(-1000 // gu.VADS_CHUNK_DAYS) + gu.COH_MAX_CALLS   # usage + vuse + vads (90-day
    # pieces) + ≤ COH_MAX_CALLS cohort requests
    for edge in (None, 60):                                        # a store that learned 1-day slices, with no edge
        old = json.loads(json.dumps(st))                           # / one the property's longer data retention
        old.update(users_ok_days=edge, cells_chunk_days=1)         # has moved since: 1,014 calls before
        log = []
        new = gu.fetch_full(_stub(t, log=log), END, 1300, old_store=old)
        assert new["users_ok_days"] == 70 and len(_uni(log)) <= 65 and len(_imp(log)) <= 3 + gu.COH_MAX_CALLS, edge
    t = Truth(END - timedelta(days=299), END, 1000)                # no loss at all, but 1-day slices learned: the
    old = gu.fetch_full(_stub(t), END, 1300)                       # base slices, too, stay within the call cap —
    old["cells_chunk_days"] = 1                                    # the rest read in longer ones, every day read
    for stop, most in ((None, gu.CELLS_MAX_CALLS + 300 // 2 + 1), (lambda: True, 4)):   # (run budget spent: in
        log = []                                                                        #  90-day ones)
        st = gu.fetch_full(_stub(t, log=log), END, 1300, old_store=old, stop=stop)
        assert len(_cells_asked(log)) <= most and st["cohorts"] == _cells_of(t) and st["flags"]["incomplete_days"] == {}


def test_a_day_with_users_but_no_app_remove_event_is_not_taken_from_the_events_unchecked():
    t = _aged(300, 3000)
    st = _as_v2(t)
    day = sorted(st["flags"]["incomplete_days"])[100]
    flag = st["flags"]["incomplete_days"][day]
    st["daily"][day]["un_ev"] = 0                                  # the events report: users, but no event
    gu.fetch_repair(_stub(t), st)
    assert st["flags"]["incomplete_days"] == {day: flag} and st["cell_src"][day]["src"] == "users"


def test_a_v2_store_is_repaired_reading_only_its_incomplete_days_by_events():
    t = _aged(1000, 3000)
    st = _as_v2(t)
    inc = set(st["flags"]["incomplete_days"])
    old = {d.isoformat() for d in gu._days(t.start, END) if (END - d).days > 70}
    assert inc == old                                              # the live picture: every old day short
    verified = {(c, lag): u for c, lags in st["cohorts"].items() for lag, u in lags.items()
                if (date.fromisoformat(c) + timedelta(days=int(lag))).isoformat() not in inc}
    st["cells_chunk_days"] = 1                                     # (v2 took the loss by age for a length limit)
    log = []
    moved = gu.fetch_repair(_stub(t, log=log), st, at="2026-09-26")
    assert len(log) == len(_events_asked(log)) <= 11               # events cells only: no daily / events / versions
    assert _asked_days(_events_asked(log)) == inc                   # / users call, and only the days it lacked
    assert st["flags"]["incomplete_days"] == {} and _off(st, t) == [] and st["users_ok_days"] == 70
    assert _src(st, "events_scaled") == inc
    assert _src(st, "users") == {d.isoformat() for d in gu._days(t.start, END)} - inc
    assert {(c, lag): u for c, lags in st["cohorts"].items() for lag, u in lags.items()
            if (date.fromisoformat(c) + timedelta(days=int(lag))).isoformat() not in inc} == verified   # untouched
    assert moved > 0.9 * sum(u for d, u in t.un_by_day().items() if d.isoformat() in inc)
    log = []
    assert gu.fetch_repair(_stub(t, log=log), st) == 0 and log == []     # nothing short left: no call
    assert st["cells_chunk_days"] == gu.FULL_CHUNK_DAYS            # its users slices start over: the daily re-read
    log = []                                                       # is ONE users slice, not 14 one-day ones
    gu.fetch_incr(_stub(t, log=log), st, END, 14)
    assert len(_uni(log)) == 4 and len(_cells_asked(log)) == 1
    assert len(_imp(log, "usage")) == len(_imp(log, "vuse")) == 2     # the window + the history before it (backfill)
    assert len(_imp(log, "ret")) <= gu.COH_MAX_CALLS and st["impact_v"] == gu.IMPACT_V


def _world_v2(world, tmp_path, lost_after=100):
    """A world whose v2 run already happened: every store as the v2 code wrote it (A1's install-day users lost
    past `lost_after` days, its old days flagged), and some alert history for A1, A2, A5."""
    world.truths[(PID, S1)].users_day = lambda d: 1.0 if (END - d).days <= lost_after else 0.03
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gu, "_probe", lambda *a, **k: (None, None))
        mp.setattr(gu, "_events_pass", lambda ga, p, start, end, place_from, cut, echunk, *a, **k: echunk)
        world.run(tmp_path)
    state = gu.load_state(str(tmp_path))
    for a in (A1, A2, A5):
        path = gu.store_path(str(tmp_path), a)
        st = gu.load_store(path)
        for k in ("cell_src", "users_ok_days", "events_chunk_days"):
            st.pop(k, None)
        st["flags"].pop("users_k", None)
        st["v"] = 2
        gu.save_store(path, st)
        state["fetch"][a]["meta"] = gu.store_meta(st)
        state["eval"][a] = {"end": END.isoformat(), "stage": "stable", "stable_hold": 7, "streak": {}}
        state["episodes"]["%s|cohort|up" % a] = {"id": a + "|x", "app_id": a, "family": "cohort", "dir": "up"}
    gu.save_state(str(tmp_path), state)
    return state


def test_a_v2_store_is_repaired_at_once_and_its_alerts_start_over_only_if_that_moved_its_cells(world, tmp_path):
    _world_v2(world, tmp_path)
    path = gu.store_path(str(tmp_path), A1)
    before = gu.load_store(path)
    assert len(before["flags"]["incomplete_days"]) == 99           # 200 days, the oldest 99 lost by users
    n = len(world.log)
    out = world.run(tmp_path, now=NOW + timedelta(hours=1))        # 1h later — far inside min_hours
    assert out["apps"] == {A1: "fetched", A2: "fetched", A5: "fetched"} and out["counts"]["repair"] == 3
    assert out["counts"]["full"] == 0
    calls = world.log[n:]
    assert calls and all([m["name"] for m in b["metrics"]] == ["eventCount"] for _, _, b in calls)
    assert {s for _, s, _ in calls} == {S1}                        # A2, A5 had nothing short: no call at all
    st = gu.load_store(path)
    assert st["v"] == gu.STORE_V and st["flags"]["incomplete_days"] == {} and st["users_ok_days"] == 100
    assert _off(st, world.truths[(PID, S1)]) == [] and len(_src(st, "events_scaled")) == 99
    assert st["fetched_at"] == before["fetched_at"] and st["window_end"] == before["window_end"]   # no new day
    state = gu.load_state(str(tmp_path))
    assert A1 not in state["eval"] and not [e for e in state["episodes"].values() if e["app_id"] == A1]   # moved
    assert A2 in state["eval"] and A5 in state["eval"] and "%s|cohort|up" % A5 in state["episodes"]       # didn't
    assert state["fetch"][A1]["last_kind"] == "repair" and state["fetch"][A1]["last_ok"] == "2026-09-25T12:00:00Z"
    out = world.run(tmp_path, now=NOW + timedelta(hours=2))        # repaired: nothing due until the next day
    assert set(out["apps"].values()) == {"fresh"}
    out = world.run(tmp_path, now=NOW + timedelta(hours=21))       # the day moved: the usual incremental
    assert out["apps"] == {A1: "fetched", A2: "fetched", A5: "fetched"} and out["counts"]["repair"] == 0
    assert gu.load_state(str(tmp_path))["fetch"][A1]["last_kind"] == "incr"
    assert gu.load_store(path)["flags"]["incomplete_days"] == {}


def test_quota_running_low_mid_repair_keeps_the_v2_store(world, tmp_path):
    _world_v2(world, tmp_path)
    path = gu.store_path(str(tmp_path), A1)
    before = open(path, "rb").read()
    world.truths[(PID, S1)].short = lambda s, e: 1.0 if (e - s).days + 1 <= 3 else 0.5   # events slices split …
    world.quota = lambda ga: {"tokensPerHour": {"consumed": 30, "remaining": 1000}}      # … with the quota low
    out = world.run(tmp_path, now=NOW + timedelta(hours=1))
    assert out["apps"][A1] == "failed" and gu.load_state(str(tmp_path))["fetch"][A1]["fail"] == "quota"
    assert open(path, "rb").read() == before                        # the old store, as it was
    assert A1 in gu.load_state(str(tmp_path))["eval"]              # and its alert history


def test_a_repair_that_keeps_failing_is_tried_once_a_day_and_the_incrementals_go_on(world, tmp_path):
    _world_v2(world, tmp_path)

    def fail(body):                                                # every events-path request rejected
        if [m["name"] for m in body["metrics"]] == ["eventCount"]:
            raise RuntimeError("HTTP 400: INVALID_ARGUMENT")
    world.fail = fail
    tried = []
    for h in range(1, 52):                                         # every hour for two days
        n = len(world.log)
        world.run(tmp_path, now=NOW + timedelta(hours=h))
        if any([m["name"] for m in b["metrics"]] == ["eventCount"] and _dims(b) == ("firstSessionDate", "date")
               for _, _, b in world.log[n:]):
            tried.append(h)
    st = gu.load_store(gu.store_path(str(tmp_path), A1))
    assert tried == [1, 25, 49]                                    # the repair: once a day …
    assert st["v"] == 2 and st["window_end"] == (END + timedelta(days=2)).isoformat()   # … the new days: every day
    assert len(st["flags"]["incomplete_days"]) == 99               # (its short days still flagged, never hidden)


def test_a_repair_that_makes_no_day_usable_keeps_the_alert_history(world, tmp_path):
    _world_v2(world, tmp_path)
    t = world.truths[(PID, S1)]
    t.events_day = lambda d: 0.77 if (END - d).days > 100 else 1.0   # its old days' events: 77% (seen live)
    world.run(tmp_path, now=NOW + timedelta(hours=1))
    st = gu.load_store(gu.store_path(str(tmp_path), A1))
    assert st["v"] == gu.STORE_V and len(st["flags"]["incomplete_days"]) == 99 and _silent(st, t) == []
    assert len(_src(st, "events_scaled")) == 99                    # a better short read of each, still flagged …
    state = gu.load_state(str(tmp_path))
    assert A1 in state["eval"] and "%s|cohort|up" % A1 in state["episodes"]   # … no alert can use them: kept


def test_ga4_calls_for_a_1000_day_big_app():
    # 1,000 days × 3,000 installs, users lost past 70 days, events 85% on the recent ones. Two GA4 shapes: long
    # slices fine, or (worst case) every slice over 11 days short — users and events alike
    eleven = lambda s, e: 1.0 if (e - s).days + 1 <= 11 else 0.3                               # noqa: E731
    for short, first_max, rebuild_max, repair_max in ((None, 36, 6, 11), (eleven, 135, 20, 115)):
        t = _aged(1000, 3000)
        t.short = short
        t.today = END - timedelta(days=28)
        log = []
        st = gu.fetch_full(_stub(t, log=log), END - timedelta(days=28), 1300)
        assert len(_uni(log)) <= first_max and _off(st, t) == [] and st["flags"]["incomplete_days"] == {}
        assert len(_imp(log)) <= 2 + -(-1000 // gu.VADS_CHUNK_DAYS) + gu.COH_MAX_CALLS   # + usage, vuse, vads (90-day
        # pieces), ≤ COH_MAX_CALLS cohort requests
        t.today = END
        log = []
        gu.fetch_incr(_stub(t, log=log), st, END - timedelta(days=27), 14)
        assert len(_uni(log)) <= 5                                 # daily, events, versions + users cells
        assert len(_imp(log)) <= 3 + gu.COH_MAX_CALLS              # (the cohort backfill still walking back)
        log = []
        new = gu.fetch_full(_stub(t, log=log), END, 1300, old_store=json.loads(json.dumps(st)))
        st, ok = gu.apply_rebuild(st, new)                         # (the old days it holds complete are not
        assert ok and len(_uni(log)) <= rebuild_max and _off(st, t) == [] and st["flags"]["incomplete_days"] == {}
        assert len(_imp(log)) <= 3 + gu.COH_MAX_CALLS
        v2 = _as_v2(t)                                             #  asked again: a re-read ties at best) — and
        log = []                                                   # the v2 store of the same app, repaired
        gu.fetch_repair(_stub(t, log=log), v2)
        assert len(log) <= repair_max and _silent(v2, t) == []


# ── update impact: usage / vuse / return cohorts ────────────────────────────────────────────────────

def _impact_truth(days=200, **kw):
    """A truth whose actives are made of the installs, their return cohorts and the older users (Truth ret)."""
    return Truth(END - timedelta(days=days - 1), END, 1000, ret=lambda c, k: 0.3 * k ** -0.5, **kw)


def test_incremental_fetches_usage_and_vuse_over_its_window_and_they_add_up():
    t = _impact_truth(versions=lambda d, a1: {"1.0": a1 - a1 // 3, "1.1": a1 // 3 - 5, "0.9": 5})
    st = gu.fetch_full(_stub(t), END - timedelta(days=5), 1300)
    assert st["impact_v"] == gu.IMPACT_V and st["flags"]["impact"]["vuse_split"] is True
    log = []
    gu.fetch_incr(_stub(t, log=log), st, END, 10)
    for kind in ("usage", "vuse"):
        (_, _, b), = _imp(log, kind)
        assert b["dateRanges"] == [{"startDate": (END - timedelta(days=9)).isoformat(), "endDate": END.isoformat()}]
        assert [m["name"] for m in b["metrics"]] == ["activeUsers", "sessions", "userEngagementDuration"]
    k = END.isoformat()
    u, a1, new = st["usage"][k], t.a1[END], t.new[END]
    assert u["n"][0] == new and u["n"][0] + u["r"][0] == a1 and u["o"] == [0, 0, 0]
    assert u["r"][1] == sum(x[4] for x in st["vuse"][k].values()) and u["n"][2] == sum(x[2] for x in st["vuse"][k].values())
    assert set(st["vuse"][k]) == {"1.0", "1.1", "_rest"} and st["vuse"][k]["_rest"][0] + st["vuse"][k]["_rest"][3] == 5
    assert sum(x[0] + x[3] for x in st["vuse"][k].values()) == a1           # pooled: every user still counted once


def test_a_property_rejecting_new_vs_returning_by_version_is_asked_again_without_it():
    t = _impact_truth(days=60)
    t.reject_nvr = True
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    assert st["flags"]["impact"]["vuse_split"] is False and st["impact_v"] == gu.IMPACT_V
    assert st["flags"]["impact"]["vads_split"] is False
    asked = [tuple(x["name"] for x in b["dimensions"]) for _, _, b in log]
    assert ("date", "appVersion", "newVsReturning") in asked
    assert sum(1 for a in asked if a == ("date", "appVersion") and True) == 3          # versions + vuse + vads unsplit
    v = st["vuse"][END.isoformat()]["1.0"]
    assert v[:3] == [0, 0, 0] and v[3] == t.a1[END]                                    # all in the returning slots
    assert st["vads"][END.isoformat()]["1.0"] == [0, 4 * t.a1[END]]                    # (vads too)


def test_rest_and_not_set_pooling_keeps_the_sums_exact():
    p = {"daily": {"2026-09-01": {"a1": 10000}}, "vuse": {}, "vuse_split": True, "bad_rows": 0}
    rows = [{"date": "20260901", "appVersion": v, "newVsReturning": n, "activeUsers": a, "sessions": s,
             "userEngagementDuration": t} for v, n, a, s, t in (
        ("2.0", "returning", 9000, 20000, 2.5e6), ("2.0", "new", 500, 800, 70000.4), ("1.9", "returning", 60, 90, 9000),
        ("1.8", "returning", 30, 40, 3000), ("(not set)", "returning", 7, 9, 700), ("(other)", "new", 3, 3, 300),
        ("2.1", "(not set)", 150, 300, 30000))]
    gu._merge_vuse(p, rows)
    v = p["vuse"]["2026-09-01"]
    assert v == {"2.0": [500, 800, 70000, 9000, 20000, 2500000], "_rest": [0, 0, 0, 90, 130, 12000],
                 "_x": [3, 3, 300, 7, 9, 700], "2.1": [0, 0, 0, 150, 300, 30000]}
    assert sum(x[0] + x[3] for x in v.values()) == sum(r["activeUsers"] for r in rows)


def test_a_lower_re_read_of_usage_never_replaces_the_day_we_hold():
    held = {"usage": {"2026-09-01": {"n": [5, 8, 900], "r": [100, 300, 30000], "o": [0, 0, 0]},
                      "2026-09-02": {"n": [5, 8, 900], "r": [100, 300, 30000], "o": [0, 0, 0]},
                      "2026-09-03": {"n": [5, 8, 900], "r": [100, 300, 30000], "o": [0, 0, 0]}}}
    fetched = {"usage": {"2026-09-01": {"n": [5, 8, 900], "r": [95, 285, 28000], "o": [0, 0, 0]},     # 5% lower
                         "2026-09-02": {"n": [5, 8, 900], "r": [101, 305, 30100], "o": [0, 0, 0]}}}  # late data added
    assert gu.keep_best_days(held, fetched, "usage", "2026-09-01", "2026-09-03") == 2   # the lower one + the missing one
    assert fetched["usage"]["2026-09-01"] == held["usage"]["2026-09-01"]
    assert fetched["usage"]["2026-09-02"]["r"][1] == 305 and fetched["usage"]["2026-09-03"] == held["usage"]["2026-09-03"]
    t = _impact_truth(days=60)
    st = gu.fetch_full(_stub(t), END, 1300)
    k = (END - timedelta(days=3)).isoformat()
    before = json.loads(json.dumps(st["usage"][k]))
    t.spu = lambda d, v, new: 1.2 if d == END - timedelta(days=3) else (1.6 if new else 2.4)   # GA4 answers it degraded
    gu.fetch_incr(_stub(t), st, END, 10)
    assert st["usage"][k] == before and st["flags"]["impact"]["usage_kept"] == 1


def test_cohorts_keep_only_their_settled_days_and_short_ones_are_flagged_small_ones_judged_together():
    c0 = END - timedelta(days=3)
    rows = [{"cohort": "c" + c0.strftime("%Y%m%d"), "cohortNthDay": "%04d" % n, "cohortActiveUsers": a,
             "cohortTotalUsers": 1000} for n, a in ((0, 1000), (1, 300), (3, 170), (5, 130))]   # day 2 left out: empty
    got = gu._ret_rows(rows, [c0, c0 - timedelta(days=1)], END)
    assert got[c0.isoformat()] == {"t": 1000, "a": [1000, 300, 0, 170]}                        # day 5 past END: dropped
    assert got[(c0 - timedelta(days=1)).isoformat()] == {"t": 0, "a": [0, 0, 0, 0, 0]}          # no row at all
    daily = {(END - timedelta(days=i)).isoformat(): {"new": n} for i, n in enumerate((1000, 1000, 1000, 80, 90, 60))}
    g = {k: {"t": t_, "a": [t_]} for k, t_ in zip(sorted(daily, reverse=True), (1000, 850, 1010, 70, 85, 50))}
    judged, short = gu._ret_judge(g, daily, 1.0)
    assert (judged, short) == (6, 4) and [g[k]["ok"] for k in sorted(g, reverse=True)] == [True, False, True] + [False] * 3
    assert g[END.isoformat()]["cov"] == 1.0                           # (the 3 small ones: 205 of 230 = 89% together)
    t = _impact_truth(days=80)
    t.ret_day = lambda age: 1.0 if age != 20 else 0.5                  # one cohort GA4 answers at half
    st = gu.fetch_full(_stub(t), END, 1300)
    bad = (t.asof or END) if False else END - timedelta(days=20)
    assert st["ret"][bad.isoformat()]["ok"] is False and st["flags"]["impact"]["ret_short"] == {bad.isoformat(): 0.5}
    assert all(e["ok"] for k, e in st["ret"].items() if k != bad.isoformat())
    e = st["ret"][(END - timedelta(days=40)).isoformat()]
    assert len(e["a"]) == 31 and e["t"] == 1000 and e["a"][1] == 300 and st["ret_from"] == st["history_start"]


def test_the_cohort_backfill_walks_back_finds_gas_user_data_edge_and_stops_quietly_at_the_call_cap_or_low_quota():
    t = _impact_truth(days=400)
    t.ret_day = lambda age: 1.0 if age <= 90 else 0.3                  # GA4 keeps user data ~3 months here
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    asked = [b["cohortSpec"]["cohorts"][0]["dateRange"]["startDate"] for _, _, b in _imp(log, "ret")]
    assert len(_imp(log, "ret")) <= gu.COH_MAX_CALLS and asked == sorted(asked, reverse=True)   # newest → oldest
    edge = END - timedelta(days=90)                                    # (asof = END: ages ≤ 90 complete)
    assert st["ret_from"] == (edge).isoformat()                        # the day after the newest short cohort
    assert all(e["ok"] for k, e in st["ret"].items() if k >= st["ret_from"])
    assert st["ret_to"] < st["ret_from"] and st["flags"]["impact"]["ret_run"] == []
    n = len(log)
    gu.fetch_incr(_stub(t, log=log), st, END, 10)                      # edge found: only the maturing ones now
    assert len(_imp(log[n:], "ret")) == 3
    nb = gu.COH_MAX_CALLS - 3                                          # 3 calls read the maturing cohorts
    reach = 34 + 14 * nb                                               # one fetch's reach back
    t2 = _impact_truth(days=reach + 300)                               # no edge, longer than one fetch reaches (and
    assert reach + 300 < 1300                                          # inside the history cap)
    st2 = gu.fetch_full(_stub(t2), END, 1300)                          # the call cap, then resume next fetch
    assert st2["ret_from"] is None and st2["ret_to"] == (END - timedelta(days=reach)).isoformat()
    log2 = []
    gu.fetch_incr(_stub(t2, log=log2), st2, END, 10)                   # the rest, from the cursor on
    assert len(_imp(log2, "ret")) <= gu.COH_MAX_CALLS
    assert st2["ret_from"] == st2["history_start"]                    # reached the start: every cohort complete
    low = {"tokensPerHour": {"consumed": 30, "remaining": 1000}}       # < 10% left: no cohort call, no failure
    st3 = gu.fetch_full(UniStub(_impact_truth(days=100), TOK_A, PID, S1, quota=lambda ga: low), END, 1300)
    assert st3["ret"] == {} and st3["ret_from"] is None and st3["impact_v"] == gu.IMPACT_V
    st4 = gu.fetch_full(_stub(_impact_truth(days=100)), END, 1300, stop=lambda: True)   # run budget spent: the same
    assert st4["ret"] == {} and st4["ret_to"] is None


def test_a_fetch_cut_before_its_oldest_recent_cohorts_leaves_them_to_the_backfill_and_a_hole_is_repaired():
    t = _impact_truth(days=100)
    st = gu.fetch_full(_stub(t), END, 1300)
    base = json.loads(json.dumps(st))
    st.update(ret={}, ret_from=None, ret_to=None)
    log = []
    gu.fetch_ret(_stub(t, log=log), st, END, stop=lambda: len(_imp(log, "ret")) >= 1)   # budget: one call only
    lo = END - timedelta(days=gu.COHORT_DAYS + gu.ACT_LATE_DAYS + 1)
    assert len(_imp(log, "ret")) == 1 and st["ret_to"] == (END - timedelta(days=13)).isoformat()   # the oldest ASKED
    assert (END - timedelta(days=14)).isoformat() not in st["ret"]      # (ret_to = lo would skip 14 days for good)
    gu.fetch_ret(_stub(t), st, END + timedelta(days=1))                 # tomorrow: those days left the recent window …
    assert all(d.isoformat() in st["ret"] for d in gu._days(lo, END))   # … the backfill read them
    # a hole older than the recent window (left by a cut fetch before this rule): the repair reads it
    hole = (END - timedelta(days=50)).isoformat()
    st = json.loads(json.dumps(base))
    assert st["ret_from"] and st["ret_from"] <= hole
    del st["ret"][hole]
    log = []
    gu.fetch_ret(_stub(t, log=log), st, END)
    assert hole in st["ret"] and st["ret"][hole]["ok"] and len(st["ret"][hole]["a"]) == gu.COHORT_DAYS + 1
    gu.fetch_ret(_stub(t, log=log), st, END)                            # nothing left to repair: 3 recent calls only
    assert len(_imp(log, "ret")) == 3 + 3 + 1


def test_a_complete_cohort_is_never_replaced_by_a_short_re_read_and_a_maturing_one_gains_its_days():
    t = _impact_truth(days=100)
    st = gu.fetch_full(_stub(t), END - timedelta(days=10), 1300)
    young = (END - timedelta(days=12)).isoformat()
    assert len(st["ret"][young]["a"]) == 3                             # day 0..2 so far
    k = (END - timedelta(days=30)).isoformat()
    held = json.loads(json.dumps(st["ret"][k]))
    t.ret_day = lambda age: 0.5 if age == 30 else 1.0                  # GA4 answers that cohort short now
    gu.fetch_incr(_stub(t), st, END, 10)
    assert st["ret"][k]["ok"] and st["ret"][k]["t"] == held["t"] and st["ret"][k]["a"][:len(held["a"])] == held["a"]
    assert len(st["ret"][young]["a"]) == 13 and st["ret"][young]["ok"]   # the maturing one: now day 0..12


def test_a_v3_store_from_before_the_impact_data_is_backfilled_at_its_next_fetch_and_keeps_its_alerts(world, tmp_path):
    world.run(tmp_path)
    path = gu.store_path(str(tmp_path), A1)
    st = gu.load_store(path)
    for k in ("impact_v", "usage", "vuse", "vads", "vads_mark", "ret", "ret_from", "ret_to"):
        st.pop(k)
    st["flags"].pop("impact")
    gu.save_store(path, st)
    state = gu.load_state(str(tmp_path))
    state["eval"][A1] = {"end": "2026-09-22", "streak": {"cohort|up": 1}}
    state["episodes"]["x"] = {"id": "x", "app_id": A1, "family": "cohort", "dir": "up", "notified_at": None,
                              "last": {}}
    gu.save_state(str(tmp_path), state)
    fail = {"on": True}

    def boom(body):
        if fail["on"] and [x["name"] for x in body["dimensions"]] == ["date", "newVsReturning"]:
            raise RuntimeError("HTTP 500: INTERNAL")
    world.fail = boom
    world.run(tmp_path, now=NOW + timedelta(hours=21))                 # the impact read fails: uninstall saved anyway
    st = gu.load_store(path)
    assert "impact_v" not in st and st["window_end"] == (END + timedelta(days=1)).isoformat()
    assert gu.load_state(str(tmp_path))["fetch"][A1]["fail"] is None
    fail["on"] = False
    n = len(world.log)
    world.run(tmp_path, now=NOW + timedelta(hours=45))                 # next day: the whole history backfilled
    st = gu.load_store(path)
    assert st["impact_v"] == gu.IMPACT_V and min(st["usage"]) == st["history_start"] and st["v"] == gu.STORE_V
    assert len([e for e in _imp(world.log[n:], "usage") if e[1] == S1]) == 2   # its window + the history before
    state = gu.load_state(str(tmp_path))
    assert state["eval"][A1]["streak"] == {"cohort|up": 1} and "x" in state["episodes"]   # no alert reset


def _vads_fail(body):
    if [m["name"] for m in body["metrics"]] == ["eventCount"] and "appVersion" in _dims(body):
        raise RuntimeError("HTTP 500: INTERNAL")


def test_an_impact_v1_store_gets_only_vads_read_over_its_history_once_and_keeps_its_alerts(world, tmp_path):
    one = gu.fetch_full(UniStub(world.truths[(PID, S1)], TOK_A, PID, S1, fail=_vads_fail), END, 1300)
    assert one["impact_v"] == 1 and one["vads"] == {}     # a full fetch whose vads read failed: usage / vuse still whole
    world.run(tmp_path)
    path = gu.store_path(str(tmp_path), A1)
    st = gu.load_store(path)
    assert st["impact_v"] == gu.IMPACT_V == 2 and min(st["vads"]) == st["history_start"]   # a new store: all three
    want = {k: v for k, v in st["vads"].items()}
    usage0 = dict(st["usage"])
    for k in ("vads", "vads_mark"):                                    # what the impact_v 1 code wrote
        st.pop(k)
    st["impact_v"] = 1
    st["flags"]["impact"].pop("vads_split")
    gu.save_store(path, st)
    assert gu.backfill_due(gu.store_meta(st))
    state = gu.load_state(str(tmp_path))
    state["episodes"]["x"] = {"id": "x", "app_id": A1, "family": "cohort", "dir": "up", "notified_at": None, "last": {}}
    gu.save_state(str(tmp_path), state)
    world.fail = _vads_fail
    n = len(world.log)
    world.run(tmp_path, now=NOW + timedelta(hours=21))                 # the vads read fails: impact_v stays 1
    st = gu.load_store(path)
    assert st["impact_v"] == 1 and st.get("vads") == {} and gu.load_state(str(tmp_path))["fetch"][A1]["fail"] is None
    world.fail = None
    n = len(world.log)
    world.run(tmp_path, now=NOW + timedelta(hours=45))                 # next day: ONLY vads over the history
    log = [e for e in world.log[n:] if e[1] == S1]
    assert len(_imp(log, "usage")) == len(_imp(log, "vuse")) == 1                      # (window only)
    rng = [(date.fromisoformat(b["dateRanges"][0]["startDate"]), date.fromisoformat(b["dateRanges"][0]["endDate"]))
           for _, _, b in _imp(log, "vads")]
    win = max(rng, key=lambda r: r[1])                                 # the window's own read
    chunks = [r for r in rng if r != win]                              # the history: ≤ VADS_CHUNK_DAYS a call, newest
    hs = date.fromisoformat(st["history_start"])                       # first, end to end, nothing twice
    assert (win[0] - hs).days > gu.VADS_CHUNK_DAYS                     # (a history long enough to need pieces)
    assert chunks[0][1] == win[0] - timedelta(days=1) and chunks[-1][0] == hs
    assert all((e - s).days + 1 <= gu.VADS_CHUNK_DAYS for s, e in chunks)
    assert all(nxt[1] == cur[0] - timedelta(days=1) for cur, nxt in zip(chunks, chunks[1:]))
    hist = [{"dateRanges": [{"endDate": chunks[0][1].isoformat()}]}]
    st = gu.load_store(path)
    assert st["impact_v"] == 2 and st["flags"]["impact"]["vads_split"] is True and st["vads_mark"] == {}
    assert {k: v for k, v in st["vads"].items() if k in want} == want and min(st["vads"]) == st["history_start"]
    assert {k: v for k, v in st["usage"].items() if k in usage0 and k < hist[0]["dateRanges"][0]["endDate"]} == {
        k: v for k, v in usage0.items() if k < hist[0]["dateRanges"][0]["endDate"]}
    t = world.truths[(PID, S1)]
    k = END.isoformat()
    assert st["vads"][k] == {"1.0": [4 * t.new[END], 4 * (t.a1[END] - t.new[END])]}     # [new, returning] impressions
    assert "x" in gu.load_state(str(tmp_path))["episodes"]             # no alert reset
    n = len(world.log)
    world.run(tmp_path, now=NOW + timedelta(hours=69))                 # done: the window's read only, from now on
    assert len(_imp([e for e in world.log[n:] if e[1] == S1], "vads")) == 1


def _vads_ranges(log):
    return [(date.fromisoformat(b["dateRanges"][0]["startDate"]), date.fromisoformat(b["dateRanges"][0]["endDate"]))
            for _, _, b in _imp(log, "vads")]


def test_a_full_fetch_over_more_than_90_days_reads_vads_in_pieces_newest_first_end_to_end():
    # one event-filtered read of a busy app's whole history comes back sampled: a full fetch / rebuild / new app / a
    # gap over VADS_CHUNK_DAYS reads it in pieces, like the migration backfill
    t = _impact_truth(days=300)
    log = []
    st = gu.fetch_full(_stub(t, log=log), END, 1300)
    rng, hs = _vads_ranges(log), date.fromisoformat(st["history_start"])
    assert len(rng) == -(-300 // gu.VADS_CHUNK_DAYS) and rng[0][1] == END and rng[-1][0] == hs
    assert all((e - s).days + 1 <= gu.VADS_CHUNK_DAYS for s, e in rng)
    assert all(nxt[1] == cur[0] - timedelta(days=1) for cur, nxt in zip(rng, rng[1:]))     # end to end, nothing twice
    assert st["impact_v"] == gu.IMPACT_V and min(st["vads"]) == st["history_start"] and max(st["vads"]) == END.isoformat()
    assert len(st["vads"]) == 300 and st["vads"][END.isoformat()] == {"1.0": [4 * t.new[END], 4 * (t.a1[END] - t.new[END])]}


def test_a_sampled_vads_read_is_marked_per_day_and_never_replaces_a_whole_one():
    t = _impact_truth(days=60)
    t.sampled = True
    log = []
    st = gu.fetch_full(_stub(t, log=log), END - timedelta(days=3), 1300)
    assert len(_vads_ranges(log)) == 1                                 # (a history ≤ VADS_CHUNK_DAYS: one read)
    assert st["impact_v"] == gu.IMPACT_V and set(st["vads_mark"]) == set(st["vads"]) and set(st["vads_mark"].values()) == {"s"}
    t.sampled = False
    gu.fetch_incr(_stub(t), st, END, 10)                               # a whole re-read replaces a sampled day
    win = {(END - timedelta(days=i)).isoformat() for i in range(10)}
    assert set(st["vads_mark"]) == set(st["vads"]) - win and win <= set(st["vads"])
    held = {k: st["vads"][k] for k in win}
    t.sampled, t.ipu = True, lambda d, v, isnew: 5.0                   # a sampled re-read, even a higher one: kept out
    gu.fetch_incr(_stub(t), st, END, 10)
    assert {k: st["vads"][k] for k in win} == held and not win & set(st["vads_mark"])
    assert st["flags"]["impact"]["vads_kept"] == 10
    t.thresholded = True                                               # thresholded beats sampled (as fetch.ga4_nvr)
    held2 = {k: v for k, v in st["vads"].items() if k not in win}
    p = gu._parse(END - timedelta(days=59), END - timedelta(days=10), "a28")
    gu._merge_vads(p, gu.rep_vads(_stub(t), END - timedelta(days=59), END - timedelta(days=10)))
    assert set(p["vads_mark"].values()) == {"s"}                       # (both flags: sampled wins)
    t.sampled, t.ipu = False, lambda d, v, isnew: 3.0
    p = gu._parse(END - timedelta(days=59), END - timedelta(days=10), "a28")
    gu._merge_vads(p, gu.rep_vads(_stub(t), END - timedelta(days=59), END - timedelta(days=10)))
    assert set(p["vads_mark"].values()) == {"t"} and gu.keep_best_days(st, p, "vads", min(held2), max(held2)) == 0
    assert all(p["vads"][k]["1.0"][1] < held2[k]["1.0"][1] for k in held2)   # "t" over "s": taken though lower


def _v1_store(days=300):
    """A whole store over `days` with its vads taken out: what the impact_v 1 code wrote."""
    t = _impact_truth(days=days)
    st = gu.fetch_full(_stub(t), END, 1300)
    want = dict(st["vads"])
    for k in ("vads", "vads_mark"):
        st.pop(k)
    st["impact_v"] = 1
    return t, st, want


def test_the_vads_backfill_waits_for_the_run_budget_and_quota_and_saves_nothing_half_read(monkeypatch):
    t, st, want = _v1_store()
    start, p = END - timedelta(days=9), {"impact_failed": []}
    snap = json.dumps(st, sort_keys=True)
    log = []
    gu.impact_backfill(_stub(t, log=log), st, start, p, stop=lambda: True)          # run budget spent: no read
    assert log == [] and json.dumps(st, sort_keys=True) == snap
    ga = _stub(t, log=log)
    ga.quota = {"tokensPerDay": {"consumed": 199000, "remaining": 1000}}             # quota under 10%: no read
    gu.impact_backfill(ga, st, start, p)
    assert log == [] and json.dumps(st, sort_keys=True) == snap
    gu.impact_backfill(_stub(t, log=log), st, start, p, stop=lambda: len(log) >= 1)  # spent after the first piece
    assert len(_vads_ranges(log)) == 1 and json.dumps(st, sort_keys=True) == snap    # nothing of it saved
    n = []

    def second_fails(body):
        if _kind(body) == "vads":
            n.append(1)
            if len(n) == 2:
                raise RuntimeError("HTTP 500: INTERNAL")
    log = []
    gu.impact_backfill(UniStub(t, TOK_A, PID, S1, log=log, fail=second_fails), st, start, p)   # a piece fails mid-way
    assert len(_vads_ranges(log)) == 2 and json.dumps(st, sort_keys=True) == snap
    log = []
    gu.impact_backfill(_stub(t, log=log), st, start, p)                              # the next fetch completes it
    assert len(_vads_ranges(log)) == -(-290 // gu.VADS_CHUNK_DAYS) and st["impact_v"] == gu.IMPACT_V
    assert st["vads"] == {k: v for k, v in want.items() if k < start.isoformat()}
    got = []
    monkeypatch.setattr(gu, "impact_backfill", lambda ga, store, start, p, stop=None: got.append(stop))
    budget = lambda: False                                                           # noqa: E731
    gu.fetch_incr(_stub(t), st, END, 10, stop=budget)                                # the caller hands its budget on
    assert got == [budget]


def test_a_rebuild_whose_vads_read_failed_keeps_a_whole_stores_impact_v():
    t = _impact_truth(days=120)
    old = gu.fetch_full(_stub(t), END, 1300)
    assert old["impact_v"] == 2
    for longer in (False, True):                                       # same history / the old one reaching further
        o = json.loads(json.dumps(old))
        if longer:
            o["history_start"] = (date.fromisoformat(o["history_start"]) - timedelta(days=5)).isoformat()
        new = gu.fetch_full(UniStub(t, TOK_A, PID, S1, fail=_vads_fail), END, 1300)
        assert new["impact_v"] == 1 and new["vads"] == {}
        st, ok = gu.apply_rebuild(o, new)
        assert ok and st["impact_v"] == 2 and st["vads"] == old["vads"]          # the old vads days kept: still whole
        moved, _ = gu.apply_rebuild(json.loads(json.dumps(o)), gu.fetch_full(
            UniStub(t, TOK_A, PID, S1, fail=_vads_fail), END, 1300), check_ratio=False)
        assert moved["impact_v"] == 1                                  # another stream's days are not kept: backfilled


def test_vads_rows_keep_every_version_and_split_new_from_returning():
    p = {"daily": {"2026-09-01": {"a1": 10000}}, "vads": {}, "vads_mark": {}, "vads_split": True, "bad_rows": 0}
    rows = gu._Vads({"date": "20260901", "appVersion": v, "newVsReturning": n, "eventCount": c} for v, n, c in (
        ("2.0", "returning", 9000), ("2.0", "new", 500), ("1.8", "returning", 3), ("(not set)", "returning", 7),
        ("(other)", "new", 3), ("2.1", "(not set)", 150), ("2.0", "new", 1)))
    gu._merge_vads(p, rows)
    assert p["vads"]["2026-09-01"] == {"2.0": [501, 9000], "1.8": [0, 3], "_x": [3, 7], "2.1": [0, 150]}
    assert p["vads_mark"] == {} and p["vads_split"] is True                       # (1.8: under 1%, still its own)
    un = gu._Vads([{"date": "20260901", "appVersion": "2.0", "eventCount": 10}])
    un.split, un.mark = False, "t"
    gu._merge_vads(p, un)
    assert p["vads"]["2026-09-01"]["2.0"] == [501, 9010] and p["vads_split"] is False and p["vads_mark"] == {"2026-09-01": "t"}


def test_revisions_record_daily_active_users_too(world, tmp_path):
    for t in world.truths.values():
        t.asof = END + timedelta(days=2)
    world.run(tmp_path)
    for t in world.truths.values():
        t.asof += timedelta(days=1)
    world.run(tmp_path, now=NOW + timedelta(days=1))
    st = gu.load_store(gu.store_path(str(tmp_path), A1))
    rec = list(st["revisions"].values())[-1]
    assert set(rec) == {"un", "new", "a1"} and set(rec["a1"]) == set(rec["un"]) and all(
        a == b for a, b in rec["a1"].values())


def test_a_steady_daily_fetch_costs_at_most_6_more_calls(world, tmp_path):
    for t in world.truths.values():
        t.ret = None
    world.run(tmp_path)
    for i in range(1, 4):                                              # the cohort backfill finishes …
        world.run(tmp_path, now=NOW + timedelta(hours=21 + 24 * i))
    n = len(world.log)
    world.run(tmp_path, now=NOW + timedelta(hours=21 + 24 * 4))       # … then a plain daily incremental
    incr = world.log[n:]
    per_app = {}
    for pid, sid, b in incr:
        per_app.setdefault(sid, []).append(b)
    for sid, bodies in per_app.items():
        uni = [b for b in bodies if tuple(x["name"] for x in b["dimensions"]) not in IMPACT_DIMS]
        assert len(uni) == 4 and len(bodies) <= len(uni) + 6, (sid, len(bodies))   # + usage, vuse, vads, 3 cohort
    tok = gu.load_state(str(tmp_path))["fetch"][A1]["tokens"]                       # requests
    assert set(tok) == {"usage", "vuse", "vads", "ret"}


def test_a_cohort_batch_ga4_refuses_is_halved_and_a_full_re_pull_sees_a_moved_edge():
    t = _impact_truth(days=100)
    sizes = []

    def fail(body):
        if "cohortSpec" in body:
            n = len(body["cohortSpec"]["cohorts"])
            sizes.append(n)
            if n > 7:
                raise RuntimeError("HTTP 400: INVALID_ARGUMENT: too many cohorts in cohortSpec")
    st = gu.fetch_full(UniStub(t, TOK_A, PID, S1, fail=fail), END, 1300)
    assert sizes[:3] == [14, 7, 7] and max(sizes) == 14 and len(sizes) <= gu.COH_MAX_CALLS
    assert all(len(e["a"]) for e in st["ret"].values()) and st["ret"][END.isoformat()]["ok"]
    t = _impact_truth(days=200)                                     # GA4 kept user data 60 days …
    t.ret_day = lambda age: 1.0 if age <= 60 else 0.3
    st = gu.fetch_full(_stub(t), END, 1300)                        # (the batch holding days 61–62 is not short: the
    assert st["ret_from"] == (END - timedelta(days=62)).isoformat()  # edge sits after the first short one; those two
    assert set(st["flags"]["impact"]["ret_short"]) >= {(END - timedelta(days=d)).isoformat() for d in (61, 62)}
    t.ret_day = None                                                # stay flagged) … and keeps it longer now (14 months)
    log = []
    new = gu.fetch_full(_stub(t, log=log), END, 1300, old_store=json.loads(json.dumps(st)))
    probe = [b for _, _, b in _imp(log, "ret") if b["cohortSpec"]["cohorts"][-1]["dateRange"]["startDate"]
             == (END - timedelta(days=63)).isoformat()]
    assert probe and (new["ret_from"] is None or new["ret_from"] < st["ret_from"])   # the edge moved back, backfill on
    assert new["ret"][(END - timedelta(days=65)).isoformat()]["ok"]  # re-read complete: replaces the short one
