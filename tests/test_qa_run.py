import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

from qa import run

ROOT = Path(run.__file__).resolve().parents[1]
PLAN = """| Check | Kya | Kaise | Phase |
|---|---|---|---|
| C-X1 | one | auto | 1 |
| C-X2 | two | auto | 1–2 |
| C-X3 | three | auto | 2 |
| C-X9 | nine | reviewer agent | har phase |
"""


def _res(cid, outcome):
    return {"nodeid": f"t::{cid}::{outcome}", "checks": [cid], "outcome": outcome}


def _by(rows):
    return {r["id"]: r["result"] for r in rows}


def test_parse_plan():
    c = {x["id"]: x for x in run.parse_plan(PLAN)}
    assert [x for x in c] == ["C-X1", "C-X2", "C-X3", "C-X9"]
    assert (c["C-X1"]["phase_min"], c["C-X2"]["phase_min"], c["C-X3"]["phase_min"], c["C-X9"]["phase_min"]) == (1, 1, 2, 0)
    assert (c["C-X1"]["phase_max"], c["C-X2"]["phase_max"], c["C-X3"]["phase_max"], c["C-X9"]["phase_max"]) == (1, 2, 2, 0)


def test_parse_plan_errors():
    with pytest.raises(SystemExit) as e:
        run.parse_plan("nothing here")
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        run.parse_plan("| C-X1 | a | auto | soon |")
    assert e.value.code == 2


def test_parse_tap_skip_and_multitag():
    t = run.parse_tap("ok 1 - [C-L1][C-D6] both\nnot ok 2 - [C-L2] bad\nok 3 - [C-L3] s # SKIP why\n")
    assert [x["outcome"] for x in t] == ["passed", "failed", "skipped"]
    assert run._tap_results(t)[0]["checks"] == ["C-L1", "C-D6"]


def test_decide():
    checks = run.parse_plan(PLAN)
    rows, unk = run.decide(checks, 1, [_res("C-X1", "passed"), _res("C-X2", "passed"), _res("C-X2", "failed")], None)
    assert _by(rows) == {"C-X1": "✅", "C-X2": "❌", "C-X3": "⏳", "C-X9": "❌"}
    assert rows[3]["note"] == "reviewer report missing" and unk == []
    rows, _ = run.decide(checks, 1, [_res("C-X2", "skipped")], {"C-X9": {"status": "pass"}})
    r = _by(rows)
    assert r["C-X1"] == "❌" and rows[0]["note"] == "koi test nahi"
    assert r["C-X2"] == "❌" and rows[1]["note"] == "sab skip" and r["C-X9"] == "✅"
    _, unk = run.decide(checks, 1, [_res("C-ZZ", "passed")], None)
    assert unk == ["C-ZZ"]


def test_decide_ranged_phase():
    checks = run.parse_plan(PLAN)
    x2 = lambda rows: next(r for r in rows if r["id"] == "C-X2")
    r = x2(run.decide(checks, 2, [_res("C-X2", "passed")], None)[0])
    assert (r["result"], r["note"]) == ("❌", "phase 2 ka test nahi")
    r = x2(run.decide(checks, 2, [_res("C-X2", "passed"), _res("C-X2@2", "skipped")], None)[0])
    assert (r["result"], r["note"]) == ("❌", "phase 2 ka test nahi")
    rows, unk = run.decide(checks, 2, [_res("C-X2", "passed"), _res("C-X2@2", "passed")], None)
    assert x2(rows)["result"] == "✅" and x2(rows)["counts"]["passed"] == 2 and unk == []
    assert x2(run.decide(checks, 2, [_res("C-X2@2", "passed")], None)[0])["result"] == "✅"
    assert x2(run.decide(checks, 2, [_res("C-X2@2", "passed"), _res("C-X2", "failed")], None)[0])["result"] == "❌"
    assert x2(run.decide(checks, 1, [_res("C-X2", "passed")], None)[0])["result"] == "✅"
    assert x2(run.decide(checks, 1, [_res("C-X2", "passed"), _res("C-X2@2", "failed")], None)[0])["result"] == "❌"
    assert _by(run.decide(checks, 2, [_res("C-X3", "passed")], None)[0])["C-X3"] == "✅"   # single phase: no @ tag needed
    assert run.decide(checks, 2, [_res("C-ZZ@2", "passed"), _res("C-X1@1", "passed")], None)[1] == ["C-ZZ@2"]
    t = run.parse_tap("ok 1 - [C-X2@2] x\nok 2 - [C-X1][C-X2@2] y\n")
    assert [x["checks"] for x in run._tap_results(t)] == [["C-X2@2"], ["C-X1", "C-X2@2"]]


def test_out_inside_repo_refused(tmp_path):
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN)
    p = subprocess.run([sys.executable, str(ROOT / "qa" / "run.py"), "--plan", str(plan), "--phase", "1",
                        "--out", str(ROOT / "x.md")], capture_output=True, text=True)
    assert p.returncode == 2 and not (ROOT / "x.md").exists()


PLAN_B = PLAN + """| C-A1 | all one | auto | 3b |
| C-A2 | all two | auto | 3–3b |
| C-A3 | four b | auto | 4b |
"""


def test_b_phase_parse_and_order(capsys):
    c = {x["id"]: x for x in run.parse_plan(PLAN_B)}
    assert (c["C-A1"]["phase_min"], c["C-A1"]["phase_max"]) == (3.5, 3.5)
    assert (c["C-A2"]["phase_min"], c["C-A2"]["phase_max"]) == (3, 3.5)
    assert (c["C-A3"]["phase_min"], c["C-A3"]["phase_max"]) == (4.5, 4.5)
    assert (c["C-X2"]["phase_min"], c["C-X2"]["phase_max"]) == (1, 2)          # old cells read as before
    assert [run.phase_num(s) for s in ("0", "3", "3b", " 4b ", "10b")] == [0, 3, 3.5, 4.5, 10.5]
    assert [run.phase_txt(n) for n in (0, 3, 3.5, 4, 4.5, 10, 10.5)] == ["0", "3", "3b", "4", "4b", "10", "10b"]
    for bad in ("3c", "b", "", "3.5", "-1", "3B"):
        with pytest.raises(ValueError):
            run.phase_num(bad)
    ok = {x["id"]: x for x in run.parse_plan("| C-A1 | a | auto | 3b–4 |\n| C-A2 | b | auto | 3 - 3b |\n"
                                              "| C-A3 | c | auto | 1-2 |\n| C-A4 | d | auto | 10–12b |")}
    assert [(x["phase_min"], x["phase_max"]) for x in ok.values()] == [(3.5, 4), (3, 3.5), (1, 2), (10, 12.5)]
    capsys.readouterr()
    for bad in ("3B", "3 b", "b3", "3c", "3.5", "3bb", "1bar", "3B har", "–3", "3–", "1–2–3", "3 4", "3–4B"):   # a typo stops the run, never a guessed phase
        with pytest.raises(SystemExit) as e:
            run.parse_plan(f"| C-A1 | a | auto | {bad} |")
        assert e.value.code == 2 and f"C-A1 {bad!r}" in capsys.readouterr().err


def test_b_phase_decide():
    checks = run.parse_plan(PLAN_B)
    r = {x["id"]: x for x in run.decide(checks, 3, [], None)[0]}
    assert r["C-A1"]["result"] == r["C-A3"]["result"] == "⏳"                 # --phase 3: a 3b row is not due yet
    assert (r["C-A2"]["result"], r["C-A2"]["note"]) == ("❌", "koi test nahi")  # a range is due from its first phase (3–3b: Phase 3)
    r = {x["id"]: x for x in run.decide(checks, run.phase_num("3b"), [], None)[0]}
    assert (r["C-A1"]["result"], r["C-A1"]["note"]) == ("❌", "koi test nahi") and r["C-A3"]["result"] == "⏳"
    ok = [_res("C-A1", "passed"), _res("C-A2", "passed")]
    r = {x["id"]: x for x in run.decide(checks, 3.5, ok, None)[0]}
    assert r["C-A1"]["result"] == "✅" and (r["C-A2"]["result"], r["C-A2"]["note"]) == ("❌", "phase 3b ka test nahi")
    r = {x["id"]: x for x in run.decide(checks, 3.5, ok + [_res("C-A2@3b", "passed")], None)[0]}
    assert r["C-A2"]["result"] == "✅"
    assert {x["id"]: x["result"] for x in run.decide(checks, 4, ok, None)[0]}["C-A1"] == "✅"   # phase 4 includes 3b
    t = run.parse_tap("ok 1 - [C-A2@3b] x\nok 2 - [C-A1][C-A2@3b] y\n")
    assert [x["checks"] for x in run._tap_results(t)] == [["C-A2@3b"], ["C-A1", "C-A2@3b"]]


def test_b_phase_render():
    rows, unk = run.decide(run.parse_plan(PLAN_B), 3.5, [_res("C-A1", "passed")], None)
    out = run.render(rows, {"phase": run.phase_txt(3.5), "time": "t", "plan": "p", "site": "-", "review": "-"}, unk)
    assert out.startswith("QA phase 3b |")
    assert "| C-A1 | 3b | ✅ |" in out and "| C-A2 | 3 | ❌ |" in out and "| C-A3 | 4b | ⏳ |" in out
    assert "| C-X2 | 1 | " in out and "3.5" not in out


def test_main_report_header_and_exit(tmp_path, monkeypatch):
    plan, rv = tmp_path / "plan.md", tmp_path / "rv.json"
    plan.write_text(PLAN_B)
    rv.write_text(json.dumps({"C-X9": {"status": "pass"}}))
    ids = ["C-X1", "C-X2", "C-X2@2", "C-X3", "C-A2", "C-A2@3b"]   # no C-A1 test: due only from --phase 3b

    def fake(cmd, **kw):   # stands in for the pytest and node runs
        pj = kw.get("env", {}).get("QA_PYTEST_JSON")
        if pj:
            Path(pj).write_text(json.dumps([_res(i, "passed") for i in ids]))
        return types.SimpleNamespace(stdout="")
    monkeypatch.setattr(run.subprocess, "run", fake)
    for ph, rc in (("3", 0), ("3b", 1)):
        out = tmp_path / f"r{ph}.md"
        assert run.main(["--plan", str(plan), "--phase", ph, "--review", str(rv), "--out", str(out)]) == rc
        txt = out.read_text()
        assert txt.startswith(f"QA phase {ph} |") and "3.5" not in txt


def test_phase_arg(tmp_path):
    assert [run.parse_args(["--plan", "p", "--phase", s]).phase for s in ("3", "3b", "4b")] == [3, 3.5, 4.5]
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN_B)
    with pytest.raises(SystemExit) as e:
        run.main(["--plan", str(plan), "--phase", "3c"])
    assert e.value.code == 2
