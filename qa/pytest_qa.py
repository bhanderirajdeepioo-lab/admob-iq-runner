"""pytest plugin for qa/run.py: registers @pytest.mark.check(*ids) and dumps per-test outcomes as JSON."""
import json
import os

_ids = {}
_out = {}


def pytest_configure(config):
    config.addinivalue_line("markers", "check(*ids): QA plan check ids (qa/run.py)")


def pytest_collection_modifyitems(items):
    for it in items:
        _ids[it.nodeid] = [a for m in it.iter_markers("check") for a in m.args]


def pytest_runtest_logreport(report):
    if report.failed:
        _out[report.nodeid] = "failed"
    elif report.when == "call" and report.passed:
        _out.setdefault(report.nodeid, "passed")
    elif report.skipped:
        _out.setdefault(report.nodeid, "skipped")


def pytest_sessionfinish(session):
    path = os.environ.get("QA_PYTEST_JSON")
    if path:
        rows = [{"nodeid": n, "checks": c, "outcome": _out.get(n, "skipped")} for n, c in _ids.items() if c]
        with open(path, "w") as f:
            json.dump(rows, f)
