"""Real child-process log tests; no Docker or working provider accessed."""
import importlib.util
import json
import os
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "stage6_gate.py"
spec = importlib.util.spec_from_file_location("stage6_gate_test", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def test_redacts_known_values_and_credentials():
    value = "synthetic-unit-secret-" + "xyz"
    clean = gate.redactor({"API_TOKEN": value})
    result = clean("known=" + value + " Bearer fake-bearer-value postgresql://user:pass@host/db")
    assert value not in result and "fake-bearer-value" not in result and "user:pass" not in result
    assert result.count("[REDACTED]") == 3


def run(tmp_path, code, marker=None, timeout=10):
    path = tmp_path / "output.log"
    log = gate.Log(path, {})
    try:
        result = gate.run_command([sys.executable, "-u", "-c", code], log,
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                                  cwd=tmp_path, timeout=timeout, marker=marker)
    finally:
        log.close()
    return result, path.read_text(encoding="utf-8")


def test_process_stdout_stderr_and_nonzero(tmp_path):
    result, output = run(tmp_path, "import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)")
    assert result["exit_code"] == 7 and not result["passed"]
    assert "out" in output and "err" in output


def test_missing_marker_fails(tmp_path):
    result, output = run(tmp_path, "print('not the marker')", marker="EXACT")
    assert result["exit_code"] == 0 and not result["passed"]


def test_timeout_fails(tmp_path):
    result, output = run(tmp_path, "import time; print('before timeout'); time.sleep(60)", timeout=2)
    assert result["timed_out"] and not result["passed"]
    assert "timeout" in output


def test_junit_exact_nodes(tmp_path):
    path = tmp_path / "junit.xml"
    def write(body):
        path.write_text("<testsuite>" + body + "</testsuite>", encoding="utf-8")
    assert not gate.exact_junit(path, ["x"])
    write('<testcase name="x"/>')
    assert gate.exact_junit(path, ["x"])
    for body in ('<testcase name="y"/>', '<testcase name="x"><skipped/></testcase>',
                 '<testcase name="x"><failure/></testcase>', '<testcase name="x"><error/></testcase>',
                 '<testcase name="x"/><testcase name="x"/>'):
        write(body)
        assert not gate.exact_junit(path, ["x"])
    assert gate.junit_issues(path, ["x", "y"]) == {"missing": ["y"], "unexpected": ["x"]}
    write('<testcase name="x"><skipped/></testcase>')
    assert gate.junit_issues(path, ["x"]) == {"not_passed": ["x"]}


def test_groups_continue_and_block(tmp_path):
    log = gate.Log(tmp_path / "groups.log", {})
    called = []
    def execute(command, *args, **kwargs):
        called.append(command[0])
        return {"passed": command[0] != "bad"}
    groups = [dict(name="one", command=["bad"], timeout=1),
              dict(name="two", command=["blocked"], timeout=1, requires=["one"]),
              dict(name="three", command=["ok"], timeout=1)]
    try:
        result = gate.run_groups(groups, log, env={}, cwd=tmp_path, execute=execute)
    finally:
        log.close()
    assert called == ["bad", "ok"] and result["two"]["blocked"] and result["three"]["passed"]


def test_summary_atomic(tmp_path):
    path = tmp_path / "summary.json"
    gate.write_summary(path, {"passed": False})
    gate.write_summary(path, {"passed": True})
    assert json.loads(path.read_text()) == {"passed": True}
    assert not path.with_suffix(".tmp").exists()


def test_launch_error_identifies_tool_without_arguments(tmp_path):
    log = gate.Log(tmp_path / "error.log", {})
    try:
        result = gate.run_command([str(tmp_path / "missing.exe"), "sensitive-argument"],
                                  log, env=os.environ.copy(), cwd=tmp_path, timeout=5)
    finally:
        log.close()
    message = (tmp_path / "error.log").read_text(encoding="utf-8")
    assert not result["passed"]
    assert "missing.exe" in message and "FileNotFoundError" in message
    assert "sensitive-argument" not in message
