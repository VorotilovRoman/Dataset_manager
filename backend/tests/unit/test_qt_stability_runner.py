from types import SimpleNamespace
import subprocess

from scripts.run_qt_stability import execute, plan


def test_profiles():
    assert plan("quick") == [("test_gallery_ui.py", 3), ("test_*.py", 1)]
    assert sum(n for _, n in plan("full")) == 23
    assert len(plan("isolate")) >= 7


def test_all_runs_continue_and_native_failure_is_not_masked(capsys):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        assert kw["env"]["QT_QPA_PLATFORM"] == "offscreen"
        return SimpleNamespace(returncode=-1073741819 if len(calls) == 2 else 0)

    assert execute("quick", run=run) == 1
    assert len(calls) == 4
    assert "TOTAL=4 PASS=3 FAIL=1" in capsys.readouterr().out


def test_timeout_fails_and_other_runs_continue():
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        return SimpleNamespace(returncode=0)

    assert execute("quick", run=run) == 1
    assert len(calls) == 4


def test_success():
    assert execute("quick", run=lambda *a, **kw: SimpleNamespace(returncode=0)) == 0
