"""Unit-only Docker Desktop lifecycle contract. Never starts a real daemon."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import docker_desktop_lifecycle as lifecycle  # noqa: E402
import test_stage1_matrix as matrix  # noqa: E402


def result(code: int = 0, output: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=code, stdout=output)


def test_status_json_accepts_known_states_only():
    with patch.object(lifecycle, "_command", return_value=result(0, '{"status":"stopped"}')):
        assert lifecycle._desktop_status() == "stopped"
    with patch.object(lifecycle, "_command", return_value=result(0, '{"state":"running"}')):
        assert lifecycle._desktop_status() == "running"
    with patch.object(lifecycle, "_command", return_value=result(0, '{"state":"unknown"}')):
        with pytest.raises(lifecycle.DockerLifecycleError, match="Cannot determine"):
            lifecycle._desktop_status()


def test_remote_context_override_is_rejected():
    with patch.dict(lifecycle.os.environ, {"DOCKER_HOST": "tcp://example.invalid:2375"}):
        with pytest.raises(lifecycle.DockerLifecycleError, match="explicit host/context"):
            lifecycle._assert_local_desktop_context()


def test_start_only_when_desktop_is_certainly_stopped():
    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status", return_value="running"), \
         patch.object(lifecycle, "_command") as command:
        with pytest.raises(lifecycle.DockerLifecycleError, match="reports running"):
            lifecycle.start_desktop_if_stopped()
        command.assert_not_called()


def test_start_owned_desktop_waits_for_linux_engine():
    calls = []

    def call(*args, **_):
        calls.append(args)
        if args[:2] == ("desktop", "start"):
            return result()
        if args[:1] == ("info",):
            return result(0, "linux\n")
        raise AssertionError(args)

    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status", return_value="stopped"), \
         patch.object(lifecycle, "_command", side_effect=call):
        assert lifecycle.start_desktop_if_stopped()
    assert any(x[:2] == ("desktop", "start") for x in calls)
    assert any(x[:1] == ("info",) for x in calls)


def test_start_windows_containers_is_rejected_without_shutdown():
    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status", return_value="stopped"), \
         patch.object(lifecycle, "_command", side_effect=[result(), result(0, "windows\n")]):
        with pytest.raises(lifecycle.DockerLifecycleError, match="Windows containers"):
            lifecycle.start_desktop_if_stopped()


def test_preexisting_engine_is_never_stopped():
    with patch.object(lifecycle, "_command") as command:
        assert lifecycle.stop_desktop_if_owned(started_this_run=False) is False
        command.assert_not_called()


def test_running_unrelated_container_prevents_desktop_stop():
    called = []

    def call(*args, **_):
        called.append(args)
        if args[:1] == ("info",):
            return result(0, "linux")
        if args[:1] == ("ps",):
            return result(0, "other-project-container-id\n")
        raise AssertionError(args)

    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status", return_value="running"), \
         patch.object(lifecycle, "_command", side_effect=call):
        with pytest.raises(lifecycle.DockerLifecycleError, match="running containers"):
            lifecycle.stop_desktop_if_owned(started_this_run=True)
    assert not any(x[:2] == ("desktop", "stop") for x in called)


def test_owned_idle_engine_can_stop_without_force():
    called = []

    def call(*args, **_):
        called.append(args)
        if args[:1] == ("info",):
            return result(0, "linux")
        if args[:1] == ("ps",):
            return result(0, "")
        if args[:2] == ("desktop", "stop"):
            return result()
        raise AssertionError(args)

    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status", return_value="running"), \
         patch.object(lifecycle, "_command", side_effect=call):
        assert lifecycle.stop_desktop_if_owned(started_this_run=True)
    assert ("desktop", "stop", "--timeout", "45") in called
    assert not any("--force" in x for x in called)


def test_matrix_start_stop_flags_propagate_to_lifecycle():
    with patch.object(matrix.shutil, "which", return_value="docker"), \
         patch.object(matrix, "run", return_value=result(0, "Docker Compose")), \
         patch.object(matrix, "require_docker_engine", return_value=True) as startup, \
         patch.object(matrix, "exercise_profile") as profile, \
         patch.object(matrix, "stop_desktop_if_owned") as shutdown, \
         patch.object(sys, "argv", [
             "test_stage1_matrix.py", "--profile", "sqlite", "--skip-unit",
             "--skip-browser", "--skip-desktop", "--start-docker",
             "--stop-started-docker",
         ]):
        assert matrix.main() == 0
    startup.assert_called_once_with(auto_start=True, docker_startup_timeout=360)
    shutdown.assert_called_once_with(started_this_run=True)
    profile.assert_called_once()


def test_preexisting_running_engine_is_left_alone_even_if_stop_flag_set():
    with patch.object(matrix.shutil, "which", return_value="docker"), \
         patch.object(matrix, "run", return_value=result(0, "Docker Compose")), \
         patch.object(matrix, "require_docker_engine", return_value=False), \
         patch.object(matrix, "exercise_profile"), \
         patch.object(matrix, "stop_desktop_if_owned") as shutdown, \
         patch.object(sys, "argv", [
             "test_stage1_matrix.py", "--profile", "sqlite", "--skip-unit",
             "--skip-browser", "--skip-desktop", "--start-docker",
             "--stop-started-docker",
         ]):
        assert matrix.main() == 0
    shutdown.assert_called_once_with(started_this_run=False)


def test_failed_matrix_does_not_stop_desktop_for_diagnosis():
    with patch.object(matrix.shutil, "which", return_value="docker"), \
         patch.object(matrix, "run", return_value=result(0, "Docker Compose")), \
         patch.object(matrix, "require_docker_engine", return_value=True), \
         patch.object(matrix, "exercise_profile", side_effect=RuntimeError("test failed")), \
         patch.object(matrix, "stop_desktop_if_owned") as shutdown, \
         patch.object(sys, "argv", [
             "test_stage1_matrix.py", "--profile", "sqlite", "--skip-unit",
             "--skip-browser", "--skip-desktop", "--start-docker",
             "--stop-started-docker",
         ]):
        assert matrix.main() == 1
    shutdown.assert_not_called()



def test_legacy_cli_missing_uses_installed_gui_and_disables_autostop():
    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status",
                      side_effect=lifecycle.DockerLifecycleError("CLI unavailable")), \
         patch.object(lifecycle, "_desktop_gui_running", return_value=False), \
         patch.object(lifecycle, "_desktop_executable",
                      return_value=Path("C:/") / "Program Files/Docker/Docker/Docker Desktop.exe"), \
         patch.object(lifecycle.subprocess, "Popen") as launch, \
         patch.object(lifecycle, "_command", return_value=result(0, "linux\n")):
        # False means GUI-launched Desktop is never eligible for automatic stop.
        assert lifecycle.start_desktop_if_stopped(wait_seconds=15) is False
    launch.assert_called_once()
    assert launch.call_args.args[0][-1].endswith("Docker Desktop.exe")


def test_legacy_cli_missing_with_desktop_process_refuses_duplicate_launch():
    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status",
                      side_effect=lifecycle.DockerLifecycleError("CLI unavailable")), \
         patch.object(lifecycle, "_desktop_gui_running", return_value=True), \
         patch.object(lifecycle.subprocess, "Popen") as launch:
        with pytest.raises(lifecycle.DockerLifecycleError, match="already running"):
            lifecycle.start_desktop_if_stopped()
    launch.assert_not_called()


def test_gui_launch_refuses_when_process_listing_is_unavailable():
    with patch.object(lifecycle.subprocess, "run",
                      return_value=SimpleNamespace(returncode=1, stdout="")):
        with pytest.raises(lifecycle.DockerLifecycleError, match="tasklist"):
            lifecycle._desktop_gui_running()


def test_gui_launch_recognizes_docker_desktop_tasklist_csv():
    report = ('"explorer.exe","1","Console","1","15,000 K"\n'
              '"Docker Desktop.exe","234","Console","1","180,000 K"\n')
    with patch.object(lifecycle.subprocess, "run",
                      return_value=SimpleNamespace(returncode=0, stdout=report)):
        assert lifecycle._desktop_gui_running()
    with patch.object(lifecycle.subprocess, "run",
                      return_value=SimpleNamespace(returncode=0, stdout='"explorer.exe","1"\n')):
        assert not lifecycle._desktop_gui_running()


def test_gui_not_found_refuses_without_starting_process():
    with patch.dict(lifecycle.os.environ, {"ProgramFiles": "C:/NonexistentDocker",
                                           "LOCALAPPDATA": "C:/NonexistentDocker"}), \
         patch.object(Path, "is_file", return_value=False), \
         patch.object(lifecycle.subprocess, "Popen") as launch:
        with pytest.raises(lifecycle.DockerLifecycleError, match="not found"):
            lifecycle._desktop_executable()
        launch.assert_not_called()


def test_docker_info_subprocess_timeout_is_classified_separately():
    import subprocess

    with patch.object(lifecycle.subprocess, "run",
                      side_effect=subprocess.TimeoutExpired(["docker", "info"], 15)):
        with pytest.raises(lifecycle.DockerCommandTimeout, match="timed out"):
            lifecycle._command("info", "--format", "{{.OSType}}", timeout=15)


def test_legacy_desktop_cold_start_retries_transient_docker_info_timeout():
    calls = []

    def probe(*args, **_):
        calls.append(args)
        if len(calls) == 1:
            raise lifecycle.DockerCommandTimeout("Docker info timed out")
        if len(calls) == 2:
            return result(1, "Linux Engine booting")
        return result(0, "linux\n")

    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status",
                      side_effect=lifecycle.DockerLifecycleError("CLI unavailable")), \
         patch.object(lifecycle, "_start_desktop_gui") as launch, \
         patch.object(lifecycle, "_command", side_effect=probe), \
         patch.object(lifecycle.time, "sleep") as sleep:
        assert lifecycle.start_desktop_if_stopped(wait_seconds=15) is False
    launch.assert_called_once()
    assert len(calls) == 3
    assert all(call[0] == "info" for call in calls)
    assert sleep.call_count == 2


def test_cli_desktop_cold_start_retries_info_timeout_and_keeps_owned_status():
    calls = []

    def probe(*args, **_):
        calls.append(args)
        if args[:2] == ("desktop", "start"):
            return result()
        if args[0] == "info":
            if sum(c[0] == "info" for c in calls) == 1:
                raise lifecycle.DockerCommandTimeout("Docker info timed out")
            return result(0, "linux\n")
        raise AssertionError(args)

    with patch.object(lifecycle, "_is_windows", return_value=True), \
         patch.object(lifecycle, "_assert_local_desktop_context"), \
         patch.object(lifecycle, "_desktop_status", return_value="stopped"), \
         patch.object(lifecycle, "_command", side_effect=probe), \
         patch.object(lifecycle.time, "sleep"):
        assert lifecycle.start_desktop_if_stopped(wait_seconds=15) is True
    assert sum(c[0] == "info" for c in calls) == 2
