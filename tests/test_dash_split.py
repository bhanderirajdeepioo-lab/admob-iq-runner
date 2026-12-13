"""dashboard.json.gz in parts (admob_iq/dash_split.py; owner, 12 Dec 2026: "data dikhne me bahot time lag raha he", "mobile me hi nahi aa
raha he data"): put together they are the whole file exactly, the older days' pieces stay the same files from build to build, and the
page (dashParts + the shell's kept / pull, run by tests/dash_split_frontend.js) downloads each piece once per device — or reads the
whole file as before."""
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
from datetime import date, timedelta

import pytest

from admob_iq import build_static, dash_split as ds, deploy_guard, health, sections
from admob_iq.build_static import _shipgz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = date(2026, 10, 20)
FIRST = (TODAY - timedelta(days=ds.KEEP_DAYS)).isoformat()      # the first day that comes every time


def days(n, f, end=TODAY):
    return [[(end - timedelta(days=n - 1 - i)).isoformat(), *f(i)] for i in range(n)]


def world(today=TODAY, more=0):
    """A made-up dashboard (+ `more` later days): units of different ages, a country without a recent day, keys the split does not know."""
    end = today + timedelta(days=more)
    P = [{"id": f"u~1/{i}", "name": f"Unit {i}", "ecpm": 1.5, "daily": days(90 - 40 * i + more, lambda k, i=i: [k * 7 + i, k, 1], end),
          "hist": [round(k / 7 + i, 2) for k in range(89 - 40 * i + more)]} for i in range(3)]
    P.append({"id": "u~1/new", "name": "No day yet", "daily": [], "hist": []})
    return {"today_date": end.isoformat(), "report_tz": "Asia/Kolkata", "generated_at": end.isoformat() + "T05:00:00+00:00", "totals": {"rev": 12.5},
            "placements": P, "countries_daily": {
                "a~1": {"US": days(90 + more, lambda k: [k, 2], end), "IN": days(30, lambda k: [k, 3], today - timedelta(days=50))}, "a~2": {}},
            "apps": [{"app": "Ünïcode · ₹"}]}


class Site:
    def __init__(self, d):
        self.dir = str(d)

    def build(self, dash):
        _shipgz(self.dir, "dashboard.json", dash)
        ds.write(self.dir, _shipgz)
        return self

    def raw(self, name):
        p = os.path.join(self.dir, name + ".gz")
        return open(p, "rb").read() if os.path.exists(p) else None

    def get(self, name):
        return json.loads(gzip.decompress(self.raw(name)))

    @property
    def v(self):
        return self.get(ds.NEW)["__old__"]["v"]

    @property
    def files(self):
        """{piece: its bytes} as they lie in the site"""
        return {f: open(os.path.join(self.dir, f), "rb").read() for f in sorted(os.listdir(self.dir)) if f.startswith("dashboard_old_")}

    def whole(self):
        """The parts put together are the whole file, down to the order of its keys; no piece lies there unused."""
        both = json.dumps(ds.join(self.get(ds.NEW), [self.get(ds.OLD % v) for v in self.v])) == json.dumps(self.get("dashboard.json"))
        return both and sorted(self.files) == sorted(ds.OLD % v + ".gz" for v in self.v)


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(ds, "ROWS", 100)      # (the made-up world: 226 older day rows → three pieces)
    return Site(tmp_path)


def test_the_parts_are_the_whole_and_only_the_newest_days_come_every_time(site):
    assert site.build(world()).whole() and len(site.v) == 3
    new, pieces = site.get(ds.NEW), [site.get(ds.OLD % v) for v in site.v]
    assert [p["daily"][0][0] for p in new["placements"][:2]] == [FIRST] * 2 and new["countries_daily"]["a~1"]["IN"] == []
    assert len(new["placements"][0]["hist"]) == 89 - 79 and new["__old__"]["whole"] == []
    spans = []
    for s in pieces:
        x = [r[0] for k, rows in s.items() if not k.endswith("hist") for r in rows]
        assert len(x) <= 100 + 4                                     # (a piece ends on a whole day)
        spans.append((min(x), max(x)))
    assert spans == sorted(spans) and all(a[1] < b[0] for a, b in zip(spans, spans[1:])) and spans[-1][1] < FIRST
    assert new["totals"] == {"rev": 12.5} and new["apps"] == world()["apps"]


def test_the_pieces_stay_the_same_files_from_build_to_build(site):
    before, d = site.build(world()).files, world()
    d["placements"][0]["daily"].append(["2026-10-21", 1, 1, 1])                                         # a new day
    d["placements"][1]["daily"][2][1] += 1                                                              # an old day corrected
    d["countries_daily"]["a~2"]["BR"] = days(60, lambda k: [k, 9])                                      # a country with its whole past
    assert site.build(d).whole() and site.files == before
    new = site.get(ds.NEW)
    assert new["__old__"]["whole"] == ["p/u~1/1/daily"] and len(new["placements"][1]["daily"]) == 50
    assert len(new["placements"][0]["daily"]) == 12 and len(new["countries_daily"]["a~2"]["BR"]) == 60
    del d["countries_daily"]["a~1"]["US"]                                                               # a country that left the list comes and goes
    assert site.build(d).whole() and site.files == before
    assert site.build(world()).whole() and site.files == before and site.get(ds.NEW)["__old__"]["whole"] == []


def test_days_that_are_old_by_now_become_one_more_piece(site, monkeypatch):
    monkeypatch.setattr(ds, "SLACK", 800)
    before, n = site.build(world()).files, site.get(ds.NEW)["__old__"]["n"]
    d = world(more=40)
    d["countries_daily"]["a~1"]["IN"][2][1] += 1                    # a corrected series stays whole in the new part, not in the piece
    assert site.build(d).whole()
    assert {k: v for k, v in site.files.items() if k in before} == before and len(site.files) == len(before) + 1
    new, last = site.get(ds.NEW), site.get(ds.OLD % site.v[-1])
    assert new["__old__"]["n"] == n and new["__old__"]["whole"] == ["c/a~1/IN"] and "c/a~1/IN" not in last
    assert last["p/u~1/0/daily"][0][0] == FIRST and new["placements"][0]["daily"][0][0] == (TODAY + timedelta(days=40 - ds.KEEP_DAYS)).isoformat()


def test_all_is_cut_afresh_when_one_more_piece_does_not_help(site, monkeypatch):
    monkeypatch.setattr(ds, "SLACK", 60)
    before, d = site.build(world()).files, world(more=2)
    for p in d["placements"][:3]:                                   # every unit's past was corrected
        p["daily"][0][1] += 1000
    assert site.build(d).whole() and site.get(ds.NEW)["__old__"]["whole"] == [] and not set(site.files) & set(before)


def test_all_is_cut_afresh_when_there_would_be_too_many_pieces(site, monkeypatch):
    monkeypatch.setattr(ds, "SLACK", 800)
    big = lambda: max(sum(len(x) for k, x in site.get(ds.OLD % v).items() if not k.endswith("hist")) for v in site.v)
    old = site.build(world()).v
    assert site.build(world(more=40)).whole() and len(site.v) == len(old) + 1 and big() > 104      # (one more piece: all the days since)
    shutil.rmtree(site.dir), os.mkdir(site.dir)
    site.build(world())
    monkeypatch.setattr(ds, "PIECES", len(old))
    assert site.build(world(more=40)).whole() and big() <= 104 and site.v[:2] == old[:2]           # (the oldest days are cut as before: the same files)


@pytest.mark.parametrize("gone", ["unit", "app"])
def test_a_unit_or_an_app_that_left_leaves_the_pieces_too(site, gone):
    before, d = site.build(world()).files, world()
    if gone == "unit":
        del d["placements"][1]
    else:
        del d["countries_daily"]["a~1"]
    assert site.build(d).whole() and len(site.v) == 3
    name = "p/u~1/1/" if gone == "unit" else "c/a~1/"
    assert not any(k.startswith(name) for v in site.v for k in site.get(ds.OLD % v))
    # only the pieces it was in are other files now (the unit is 50 days old: not in the oldest piece)
    assert bool(set(site.files) & set(before)) == (gone == "unit")


@pytest.mark.parametrize("bad", [None, b"", b"not gzip", gzip.compress(b"[]"), gzip.compress(b'{"p/u~1/0/daily":5}'), "half", "bits"])
@pytest.mark.parametrize("which", ["new", "piece"])
def test_parts_of_the_last_build_that_cannot_be_read_are_cut_again(site, which, bad, capsys):
    site.build(world())
    p = os.path.join(site.dir, (ds.NEW if which == "new" else ds.OLD % site.v[1]) + ".gz")
    raw = open(p, "rb").read()
    if bad is None:
        os.remove(p)
    else:
        with open(p, "wb") as f:
            f.write(raw[:len(raw) // 2] if bad == "half" else raw[:60] + bytes(b ^ 255 for b in raw[60:90]) + raw[90:] if bad == "bits" else bad)
    assert site.build(world()).whole() and capsys.readouterr().err == ""


def test_parts_that_are_not_the_whole_are_never_shipped(site, monkeypatch, capsys):
    site.build(world())
    monkeypatch.setattr(ds, "join", lambda new, pieces: {**new, "totals": {"rev": 12.4}})
    site.build(world())
    assert site.raw(ds.NEW) is None and site.files == {} and site.get("dashboard.json") == world()
    assert capsys.readouterr().err == "dashboard split skipped: ValueError\n"


def test_a_failed_split_is_on_the_pages_banner(tmp_path, monkeypatch):
    """The real build: the split runs after the banner was made, so its failure makes it again. The whole file is there as ever."""
    monkeypatch.setattr(ds, "join", lambda new, pieces: {})
    monkeypatch.setattr(health, "FAULTS", {})
    monkeypatch.setattr(sys, "stderr", health._Tee(io.StringIO()))
    out = tmp_path / "site"
    build_static.build(out_dir=str(out), data_dir=str(tmp_path / "data"), today=date(2026, 7, 23), mode="mock")
    d = json.loads(gzip.decompress((out / "dashboard.json.gz").read_bytes()))
    assert {"name": "dashboard split", "error": "ValueError"} in [x for f in d["build_faults"] if f["kind"] == "step" for x in f["steps"]]
    assert d["placements"] and not list(out.glob("dashboard_*"))


def test_a_dashboard_without_days_has_no_parts_and_no_fault_line(site, capsys):
    site.build(world())
    site.build({"today_date": None, "placements": [], "countries_daily": {}})
    assert site.raw(ds.NEW) is None and site.files == {} and capsys.readouterr().err == ""


def test_the_parts_are_the_owners_only():
    assert [sections.classify(n + ".gz") for n in (ds.NEW, ds.OLD % "0123456789ab")] == ["owner", "owner"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_parts_are_never_served_from_a_stale_cache():
    h = build_static.headers_text([], {})
    assert all(deploy_guard.headers_cover(h, n) for n in ("dashboard.json.gz", "dashboard_new.json.gz", "dashboard_old_0123456789ab.json.gz"))


def test_the_page_reads_the_parts_and_downloads_each_piece_once(site, tmp_path, monkeypatch):
    """The last build, then one with a corrected old day and one more piece: what a device that saw the first asks for now."""
    monkeypatch.setattr(ds, "SLACK", 800)
    site.build(world())
    shutil.copytree(site.dir, tmp_path / "before")
    d = world(more=40)
    d["countries_daily"]["a~1"]["IN"][2][1] += 1
    site.build(d)
    r = subprocess.run(["node", os.path.join(ROOT, "tests", "dash_split_frontend.js"), os.path.join(ROOT, "frontend", "index.html"), site.dir,
                        str(tmp_path / "before")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    out = json.loads(r.stdout)
    assert len(out) == 76 and all(out.values()), {k: v for k, v in out.items() if not v}
