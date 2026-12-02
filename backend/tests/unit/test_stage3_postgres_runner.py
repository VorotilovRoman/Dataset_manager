"""Unit coverage for isolated Docker/PostgreSQL acceptance orchestration.

Tests only exercise mocked Docker commands: never start/stop real containers.
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "run_stage3_postgres_acceptance.py"
spec = importlib.util.spec_from_file_location("stage3_postgres_runner", SCRIPT)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def cp(*, code=0, stdout=""):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr="")


def test_port_detection_requires_loopback_and_valid_port(monkeypatch):
    monkeypatch.setattr(runner, "_docker", lambda *args, **kwargs: cp(stdout="127.0.0.1:43871\n"))
    assert runner._published_port("docker", "abc123") == 43871
    monkeypatch.setattr(runner, "_docker", lambda *args, **kwargs: cp(stdout="0.0.0.0:5432\n"))
    with pytest.raises(RuntimeError, match="not bound"):
        runner._published_port("docker", "abc123")


def test_docker_unavailable_fails_without_creating_container(monkeypatch, capsys):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    events = []

    def fake_docker(docker, *args, **kwargs):
        events.append(args)
        return cp(code=1)

    monkeypatch.setattr(runner, "_docker", fake_docker)
    assert runner.main([]) == 1
    assert events == [("info", "--format", "{{.ServerVersion}}")]
    assert "PASSED" not in capsys.readouterr().out


def test_success_uses_random_port_and_cleans_only_own_container(monkeypatch, capsys):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    events = []
    id_value = "a" * 64
    spawned = []

    def fake_docker(docker, *args, **kwargs):
        events.append(args)
        if args[0] == "run":
            assert "--rm" in args
            assert "127.0.0.1::5432" in args
            assert any(str(a).startswith("POSTGRES_PASSWORD=") for a in args)
            return cp(stdout=id_value + "\n")
        if args[0] == "port":
            return cp(stdout="127.0.0.1:40771\n")
        return cp(stdout="true")

    def fake_pytest(args, **kwargs):
        spawned.append((args, kwargs))
        return cp()

    monkeypatch.setattr(runner, "_docker", fake_docker)
    monkeypatch.setattr(runner, "_await_ready", lambda *args: None)
    monkeypatch.setattr(runner.subprocess, "run", fake_pytest)
    assert runner.main([]) == 0
    assert len(spawned) == 1
    args, kwargs = spawned[0]
    assert "-k" in args and "postgres_stage3" in args
    env = kwargs["env"]
    assert env["IDM_TEST_POSTGRES_URL"].endswith("@127.0.0.1:40771/idm_stage1_ci")
    assert env["IDM_STAGE2_PG_ACCEPTANCE"] == "1"
    assert env["PYTHONNOUSERSITE"] == "1"
    assert events[-1][:3] == ("stop", "--time", "5")
    assert events[-1][-1] == id_value
    console = capsys.readouterr().out
    assert "STAGE 3-C POSTGRESQL ASSET ACCEPTANCE PASSED" in console
    assert env["IDM_TEST_POSTGRES_URL"] not in console


def test_failed_pg_tests_still_stop_test_owned_container(monkeypatch, capsys):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    calls = []

    def fake_docker(docker, *args, **kwargs):
        calls.append(args)
        if args[0] == "run":
            return cp(stdout="b" * 64)
        if args[0] == "port":
            return cp(stdout="127.0.0.1:47912")
        return cp(stdout="true")

    monkeypatch.setattr(runner, "_docker", fake_docker)
    monkeypatch.setattr(runner, "_await_ready", lambda *args: None)
    monkeypatch.setattr(runner.subprocess, "run", lambda *args, **kwargs: cp(code=1))
    assert runner.main([]) == 1
    assert calls[-1][0] == "stop"
    assert "ACCEPTANCE PASSED" not in capsys.readouterr().out



@pytest.mark.parametrize("result,expected", [
    ("pass", 0), ("skipped", 1), ("missing", 1), ("wrong", 1),
    ("failure", 1), ("error", 1), ("malformed", 1),
])
def test_stage4_requires_exact_executed_test(monkeypatch, capsys, result, expected):
    monkeypatch.setattr(runner.shutil, "which", lambda _: "docker")
    calls = []

    def fake_docker(docker, *args, **kwargs):
        calls.append(args)
        if args[0] == "run":
            return cp(stdout="c" * 64)
        if args[0] == "port":
            return cp(stdout="127.0.0.1:40771")
        return cp(stdout="true")

    def fake_pytest(args, **kwargs):
        assert f"{runner.TEST_FILE}::{runner.STAGE4_TEST}" in args
        assert "-k" not in args
        assert kwargs["env"]["IDM_STAGE2_PG_ACCEPTANCE"] == "1"
        report = Path(args[args.index("--junitxml") + 1])
        if result == "missing":
            return cp()
        if result == "malformed":
            report.write_text("<broken", encoding="utf-8")
            return cp()
        name = "other_test" if result == "wrong" else runner.STAGE4_TEST
        child = f"<{result}/>" if result in ("skipped", "failure", "error") else ""
        report.write_text(f'<testsuites><testsuite><testcase name="{name}">{child}</testcase>'
                          '</testsuite></testsuites>', encoding="utf-8")
        return cp()

    monkeypatch.setattr(runner, "_docker", fake_docker)
    monkeypatch.setattr(runner, "_await_ready", lambda *args: None)
    monkeypatch.setattr(runner.subprocess, "run", fake_pytest)
    assert runner.main(["--stage4-annotations"]) == expected
    assert calls[-1][0] == "stop"
    assert ("STAGE 4 POSTGRESQL ANNOTATION ACCEPTANCE PASSED" in capsys.readouterr().out) == (expected == 0)


def test_stage4_sql_wrapper_requires_annotation_gate():
    wrapper = (SCRIPT.parent / "test_stage4_sql.cmd").read_text(encoding="utf-8")
    gate = "call scripts\\test_stage3_postgres.cmd --stage4-annotations"
    success = "echo STAGE 4 SQL SLICE PASS"
    assert gate in wrapper
    assert wrapper.index(gate) < wrapper.index(success)
    assert "if errorlevel 1 exit /b 1" in wrapper.split(gate, 1)[1].split(success, 1)[0]
