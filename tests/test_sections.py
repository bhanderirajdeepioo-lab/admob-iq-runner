"""Section registry + the partner copy of the dashboard (admob_iq/sections.py, review_worker/src/sections.json).
Synthetic data only; the real-site variants run only when QA_SITE points at a built site (read-only)."""

import copy
import gzip
import inspect
import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from admob_iq import build_static, health, sections

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "review_worker" / "test" / "sections_cases.json"
QA_SITE = os.environ.get("QA_SITE")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("sections")
    out, data = str(base / "site"), str(base / "data")
    build_static.build(out_dir=out, data_dir=data, today=date(2026, 7, 23), mode="mock")
    return out


def _gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _synthetic():
    """Every registry key present, each holding a unique marker string; placements are rows carrying every strip field."""
    reg = sections.load()
    d = {k: {"m": "<%s>" % k} for k in sections.key_owner(reg)}       # <key>: no marker is a prefix of another
    d["generated_at"] = "2026-01-01T00:00:00Z"
    d["placements"] = [dict({"id": "u1", "m": "<placements>"}, **{f: "<strip:%s>" % f for f in _strip_fields(reg)}),
                       {"id": "u2", "m": "<placements>"}]
    return d


def _strip_fields(reg):
    return [f for s in reg["sections"] for e in s.get("strip") or [] for f in e["fields"]]


def _markers(reg, sid):
    """Every planted marker that belongs to section sid: its keys' and its strip fields'."""
    s = next(x for x in reg["sections"] if x["id"] == sid)
    return ["<%s>" % k for k in s["keys"]] + ["<strip:%s>" % f for e in s.get("strip") or [] for f in e["fields"]]


def _owner(site):
    return _gz(os.path.join(site, "dashboard.json.gz"))


@pytest.mark.check("C-G1")
def test_split_then_merge_is_exact_synthetic(built):
    d = _synthetic()
    core, parts = sections.split(d)
    assert sections.canon(sections.merge(core, parts)) == sections.canon(d)
    assert sections.canon(sections.merge(*sections.split(core))) == sections.canon(core)    # idempotent on the core
    snapshot = sections.canon(d)
    sections.split(d)
    assert sections.canon(d) == snapshot                                                     # never mutates the input
    # a real (mock) build: the owner file is the whole dashboard, and what a partner with every section ON puts
    # together from sec/ is that same dashboard
    full = _owner(built)
    assert sections.canon(sections.read_partner(built)) == sections.canon(full)
    assert set(_gz(os.path.join(built, "sec", "_core.json.gz"))) < set(full)                 # sections left the partner core
    assert any("deduction_pct" in p for p in full["placements"])
    assert not any("deduction_pct" in p for p in _gz(os.path.join(built, "sec", "_core.json.gz"))["placements"])


@pytest.mark.check("C-G1")
@pytest.mark.skipif(not QA_SITE, reason="QA_SITE not set")
def test_split_then_merge_is_exact_real_site(tmp_path):
    full = _owner(QA_SITE)
    assert full, "no dashboard in QA_SITE"
    out = str(tmp_path)
    sections.write(out, full, build_static._shipgz)                    # the partner copy of the real dashboard, in a tmp dir
    assert sections.canon(sections.read_partner(out)) == sections.canon(full)
    core = _gz(os.path.join(out, "sec", "_core.json.gz"))
    owner = sections.key_owner()
    assert not sorted(k for k in core if owner.get(k, "shared") != "shared"), "owned keys left in the partner core"
    for e in (e for s in sections.load()["sections"] for e in s.get("strip") or []):
        assert not any(f in r for r in core[e["key"]] for f in e["fields"]), "strip fields left in %s" % e["key"]
    if os.path.isdir(os.path.join(QA_SITE, "sec")):                    # a site built with this code: its own sec/ too
        assert sections.canon(sections.read_partner(QA_SITE)) == sections.canon(full)


@pytest.mark.check("C-D3")
def test_registry_validates_and_new_keys_files_are_reported(built):
    reg = sections.load()
    sections.validate(reg)
    assert sections.check_dashboard(_owner(built)) == []
    assert sections.check_site(built) == []
    assert sections.check_dashboard({"kpis": 1, "zeta": 2}) == ["zeta"]
    extra = os.path.join(built, "zeta_a1a1a1a1a1a1.json.gz")
    Path(extra).write_bytes(b"x")
    try:
        assert sections.check_site(built) == ["zeta_a1a1a1a1a1a1.json.gz"]
    finally:
        os.remove(extra)
    # a new section never moves what is already classified
    reg2 = copy.deepcopy(reg)
    reg2["sections"].append({"id": "zeta", "label": "Z", "tabs": [], "keys": ["zeta"], "files": [],
                             "prefixes": ["zeta_"], "api": [], "needs": []})
    sections.validate(reg2)
    paths = [p[1:] for p, _ in json.loads(CASES.read_text()) if not p.startswith("/api")]
    paths += [os.path.relpath(os.path.join(r, n), built) for r, _, fs in os.walk(built) for n in fs]
    assert all(sections.classify(p, reg) == sections.classify(p, reg2) for p in paths)
    assert sections.classify("zeta_a1a1a1a1a1a1.json.gz", reg) is None
    assert sections.classify("zeta_a1a1a1a1a1a1.json.gz", reg2) == "zeta"
    assert sections.key_owner(reg2)["zeta"] == "zeta" and "zeta" not in sections.key_owner(reg)


@pytest.mark.check("C-D3")
@pytest.mark.skipif(not QA_SITE, reason="QA_SITE not set")
def test_real_site_is_fully_classified():
    assert sections.check_site(QA_SITE) == []
    assert sections.check_dashboard(_owner(QA_SITE)) == []


@pytest.mark.check("C-D3")
def test_check_site_checks_each_partner_tree_as_its_own_site(tmp_path):
    for rel in ("sec/_core.json.gz", "dashboard.json.gz", "t/beta/sec/_core.json.gz", "t/beta/dashboard.json.gz"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    assert sections.classify("t/beta/sec/_core.json.gz") is None      # a tree path is not a root registry path
    assert sections.check_site(str(tmp_path)) == []
    (tmp_path / "t" / "beta" / "zz_unknown.json").write_bytes(b"x")
    assert sections.check_site(str(tmp_path)) == ["t/beta/zz_unknown.json"]


@pytest.mark.check("C-D2a", "C-L2")
def test_off_sections_leave_no_bytes_in_the_partner_core_or_parts(tmp_path, built):
    reg = sections.load()
    d = _synthetic()
    out = str(tmp_path)
    written = sections.write(out, d, build_static._shipgz)
    assert written == sorted("sec/%s.json.gz" % s["id"] for s in reg["sections"] if s["keys"])
    raw = {n[:-8]: gzip.open(os.path.join(out, "sec", n)).read().decode() for n in os.listdir(os.path.join(out, "sec"))}
    for s in reg["sections"]:
        if s["keys"]:
            assert {m for o in reg["sections"] for m in _markers(reg, o["id"]) if m in raw[s["id"]]} == set(_markers(reg, s["id"])), s["id"]
    for m in (m for o in reg["sections"] for m in _markers(reg, o["id"])):
        assert m not in raw["_core"], m                                    # the core holds no section marker at all
    assert "deduction_pct" not in raw["_core"]
    # the partner of ONE off section (and everything that needs it) is served the core + the parts still on
    for s in reg["sections"]:
        off = sections.effective_off({s["id"]})
        served = raw["_core"] + "".join(raw.get(o["id"], "") for o in reg["sections"] if o["id"] not in off)
        assert not [m for o in off for m in _markers(reg, o) if m in served], s["id"]
    assert "/sec/*\n  Cache-Control: no-store" in build_static.headers_text([], {})
    assert "/sec/*" in Path(built, "_headers").read_text()
    # a stale file in sec/ (the private repo's previous site/) is removed by the next write
    Path(out, "sec", "gone.json.gz").write_bytes(b"x")
    sections.write(out, d, build_static._shipgz)
    assert not os.path.exists(os.path.join(out, "sec", "gone.json.gz"))


def test_the_account_list_holds_every_account_in_the_dashboard(tmp_path, built):
    d = {"accounts": [{"account_id": "pub-1000000001"}, {"account_id": "pub-1000000002"}], "known_accounts": ["pub-1000000002", "pub-1000000003"],
         "apps_catalog": [{"account_id": "pub-1000000004"}, {"account_id": ""}], "placements": [{"account": "pub-1000000005"}, {"id": "x"}]}
    assert sections.accounts(d) == ["pub-100000000%d" % i for i in range(1, 6)]
    assert sections.accounts({"known_accounts": None}) == []
    sections.write(str(tmp_path), d, build_static._shipgz)
    assert json.loads(Path(tmp_path, "_accounts.json").read_text()) == sections.accounts(d)
    assert json.loads(Path(built, "_accounts.json").read_text()) == sections.accounts(_owner(built)) != []


def test_the_apps_list_holds_the_android_packages_and_is_owner_only(tmp_path, built, monkeypatch, capsys):
    """D26: _apps.json (the root build only) = its Android packages (app_store_ids values; an all-digit id is an App
    Store one, an empty or odd value none) + the Google Ads store ids its ROAS alias file joins to its apps (no linked
    store listing) — the Worker reads it to keep the root's apps off the owner's Google Ads road; owner-only (a partner
    host never gets it). An alias file that cannot be read: no file + a health line (the Worker: unknown, fail closed)."""
    d = {"app_store_ids": {"a1": "com.example.b", "a2": "1234567890", "a3": "com.example.a", "a4": "", "a5": None,
                           "a6": "com.example.a", "a7": 7}}
    assert sections.android_apps(d) == ["com.example.a", "com.example.b"]
    assert sections.android_apps({}) == [] == sections.android_apps({"app_store_ids": None})
    sections.write(str(tmp_path), d, build_static._shipgz)
    assert not Path(tmp_path, "_apps.json").exists(), "the partner copy writes no apps list"
    sections.write_apps(str(tmp_path), d)
    assert json.loads(Path(tmp_path, "_apps.json").read_text()) == ["com.example.a", "com.example.b"]
    assert json.loads(Path(built, "_apps.json").read_text()) == sections.android_apps(_owner(built))
    assert sections.classify("_apps.json") == "owner"
    # the alias file, read from the build's folder (as build_static reads it for the ROAS join)
    monkeypatch.chdir(tmp_path)
    Path("config").mkdir()
    al = Path(sections.ALIASES)
    al.write_text(json.dumps({" com.example.c ": "App C", "1234567891": "App D", "com.example.a": ["App A", "App A2"]}))
    sections.write_apps(".", d)
    assert json.loads(Path("_apps.json").read_text()) == ["com.example.a", "com.example.b", "com.example.c"]
    for bad, err in (("{not json", "JSONDecodeError"), ("[]", "ValueError"), ('"x"', "ValueError")):
        al.write_text(bad)
        sections.write_apps(".", d)
        assert not Path("_apps.json").exists(), bad
        assert health.SKIP.search(capsys.readouterr().err).groups() == ("owner apps list", err), bad
    # no alias file: the live root build (required: its config copy may not have come) writes no list + its line; any
    # other build lists without it
    al.unlink()
    sections.write_apps(".", d)
    assert json.loads(Path("_apps.json").read_text()) == ["com.example.a", "com.example.b"] and capsys.readouterr().err == ""
    sections.write_apps(".", d, required=True)
    assert not Path("_apps.json").exists()
    assert health.SKIP.search(capsys.readouterr().err).groups() == ("owner apps list", "FileNotFoundError")
    assert 'sections.write_apps(out_dir, dashboard, required=mode == "live")' in inspect.getsource(build_static.build)


def test_cases_classify_like_the_worker():
    for p, want in json.loads(CASES.read_text()):
        if not p.startswith("/api"):                       # Python classifies files only
            assert sections.classify(p[1:]) == want, p


def test_effective_off_follows_needs():
    assert sections.effective_off({"deductions"}) == {"deductions", "reco", "review", "health"}
    assert sections.effective_off({"roas"}) == {"roas", "cpx", "review", "value", "uninstall", "active", "audience"}
    assert sections.effective_off(set()) == set()


@pytest.mark.parametrize("edit, msg", [
    (lambda r: r.update(v=2), "v must be 1"),
    (lambda r: r["sections"][0].update(id="Bad"), "bad section id"),
    (lambda r: r["sections"][1].update(id="review"), "duplicate"),
    (lambda r: r["sections"][1]["keys"].append("kpis"), "kpis"),
    (lambda r: r["sections"][1]["needs"].append("nope"), "needs"),
    (lambda r: r["sections"][1]["api"].append("/x"), "/api/"),
    (lambda r: r["sections"][1].update(strip=[{"key": "nope", "list": "", "id": "id", "fields": ["f"], "when": None}]), "strip"),
    (lambda r: r["owner_only"]["files"].append("index.html"), "index.html"),
])
def test_validate_rejects(edit, msg):
    reg = copy.deepcopy(sections.load())
    edit(reg)
    with pytest.raises(ValueError, match=msg):
        sections.validate(reg)


def test_check_now_answers_are_owner_only():
    assert sections.classify("check_a1a1a1a1a1a1.json.gz") == "owner"
    assert "/api/checks" in sections.load()["owner_only"]["api"]


def test_sections_js_is_generated_from_the_json(tmp_path):
    out = tmp_path / "sections.js"
    sections.write_js(sections.REG_PATH, out)
    assert out.read_bytes() == sections.JS_PATH.read_bytes()


@pytest.mark.skipif(not shutil.which("node"), reason="node missing")
def test_sections_js_equals_the_registry():
    r = subprocess.run(["node", "--input-type=module", "-e",
                        "import('%s').then(m=>process.stdout.write(JSON.stringify(m.REG)))" % sections.JS_PATH],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == sections.load()


@pytest.mark.check("C-D2a", "C-L2")
def test_strip_moves_rows_fields_to_the_part_and_back():
    reg = copy.deepcopy(sections.load())
    reg["sections"][2]["strip"] = [{"key": "kpis", "list": "a.rows", "id": "id", "fields": ["x", "y"], "when": {"field": "k", "in": ["hit"]}}]
    d = {"kpis": {"a": {"rows": [{"id": 1, "k": "hit", "x": 0.5, "y": None, "z": 1}, {"id": 2, "k": "miss", "x": 9},
                                 {"id": 3, "k": "hit", "z": 2}]}, "b": 1}}
    core, parts = sections.split(d, reg)
    assert core["kpis"]["a"]["rows"] == [{"id": 1, "k": "hit", "z": 1}, {"id": 2, "k": "miss", "x": 9}, {"id": 3, "k": "hit", "z": 2}]
    assert parts["deductions"]["__strip__"] == {"kpis": {"1": {"x": 0.5, "y": None}}}
    assert d["kpis"]["a"]["rows"][0]["x"] == 0.5                                      # the input is not mutated
    assert sections.canon(sections.merge(core, parts, reg)) == sections.canon(d)
    off = sections.merge(core, {}, reg)                                              # section OFF: fields simply absent
    assert off["kpis"]["a"]["rows"][0] == {"id": 1, "k": "hit", "z": 1}
    for bad in ([{"id": 1, "k": "hit", "x": 1}, {"id": 1, "k": "hit", "x": 2}], [{"k": "hit", "x": 1}]):     # id repeated / missing
        with pytest.raises(ValueError, match="strip kpis"):
            sections.split({"kpis": {"a": {"rows": bad}}}, reg)


def test_a_section_missing_from_the_build_still_gets_an_empty_part(tmp_path):
    reg = sections.load()
    d = _synthetic()
    for k in next(s for s in reg["sections"] if s["id"] == "firstopen")["keys"]:
        d.pop(k, None)                     # an optional GA4 step that failed or is off
    sections.write(str(tmp_path), d, build_static._shipgz)
    assert _gz(os.path.join(str(tmp_path), "sec", "firstopen.json.gz")) == {}
