"""Docker preflight mocks: no Docker Engine or containers are touched."""
from __future__ import annotations

import subprocess
from types import SimpleNamespace

from scripts.stage3_docker_preflight import check_docker_linux


def fake_run(*, output: str = "linux", code: int = 0):
    def run(argv, **kwargs):
        assert argv == ["docker-test-cli", "info", "--format", "{{.OSType}}"]
        assert kwargs["capture_output"] is True
        assert kwargs["text"] is True
        assert kwargs["check"] is False
        assert kwargs["timeout"] > 0
        return SimpleNamespace(returncode=code, stdout=output, stderr="")
    return run


def test_preflight_accepts_exact_linux_engine_without_shell() -> None:
    outcome = check_docker_linux(
        which=lambda name: "docker-test-cli",
        run=fake_run(output="linux\n"),
    )
    assert outcome.ok and outcome.code == "READY"


def test_preflight_rejects_missing_cli_without_running_anything() -> None:
    def unexpected(*args, **kwargs):
        raise AssertionError("Should not run Docker")
    outcome = check_docker_linux(which=lambda name: None, run=unexpected)
    assert not outcome.ok and outcome.code == "CLI_MISSING"


def test_preflight_distinguishes_unreachable_daemon_from_windows_mode() -> None:
    unreachable = check_docker_linux(
        which=lambda name: "docker-test-cli",
        run=fake_run(output="", code=1),
    )
    windows = check_docker_linux(
        which=lambda name: "docker-test-cli",
        run=fake_run(output="windows\n"),
    )
    assert not unreachable.ok and unreachable.code == "ENGINE_UNAVAILABLE"
    assert not windows.ok and windows.code == "WINDOWS_CONTAINER_MODE"


def test_preflight_rejects_unexpected_stdout_even_on_zero_exit() -> None:
    outcome = check_docker_linux(
        which=lambda name: "docker-test-cli",
        run=fake_run(output="{{.OSType}}"),
    )
    assert not outcome.ok and outcome.code == "UNEXPECTED_OUTPUT"


def test_preflight_reports_timeout_without_claiming_no_docker() -> None:
    def hanging(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=0.1)
    outcome = check_docker_linux(
        which=lambda name: "docker-test-cli", run=hanging, timeout=0.1,
    )
    assert not outcome.ok and outcome.code == "ENGINE_TIMEOUT"


def test_preflight_reports_cli_execution_failure() -> None:
    def broken(*args, **kwargs):
        raise FileNotFoundError("docker.exe")
    outcome = check_docker_linux(
        which=lambda name: "docker-test-cli", run=broken,
    )
    assert not outcome.ok and outcome.code == "CLI_EXEC_ERROR"
