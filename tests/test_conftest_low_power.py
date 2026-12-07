"""The health line of a slow run (tests/conftest.py, TODO #5): macOS Low Power Mode read from `pmset -g`, and the
summary's warning only when it was on at the session's start or end."""
from tests import conftest


def test_pmset_read():
    assert conftest.low_power("Currently in use:\n lowpowermode         1\n sleep                1\n") is True
    assert conftest.low_power(" standby              1\n lowpowermode         0\n") is False
    assert conftest.low_power("Currently in use:\n sleep                1\n") is None      # an older macOS: no such line


def test_the_warning_only_when_it_was_on(monkeypatch):
    lines = []

    class Rep:
        def write_line(self, s, **kw):
            lines.append(s)

    monkeypatch.setattr(conftest, "low_power_now", lambda: False)
    for start, said in ((False, 0), (None, 0), (True, 1)):
        monkeypatch.setattr(conftest, "LOW_POWER", [start])
        conftest.pytest_terminal_summary(Rep())
        assert len(lines) == said and all("Low Power Mode ON" in s for s in lines), (start, lines)
    monkeypatch.setattr(conftest, "LOW_POWER", [False])
    monkeypatch.setattr(conftest, "low_power_now", lambda: True)              # switched on during the run
    conftest.pytest_terminal_summary(Rep())
    assert len(lines) == 2
