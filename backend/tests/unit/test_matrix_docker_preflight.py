"""The acceptance matrix must reject an unavailable Docker daemon before tests."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import test_stage1_matrix as matrix  # noqa: E402


def result(code: int, output: str) -> SimpleNamespace:
    return SimpleNamespace(returncode=code, stdout=output)


def test_docker_client_without_daemon_is_rejected():
    with patch.object(matrix, "run", return_value=result(1, "Docker Desktop Linux Engine missing")):
        with pytest.raises(RuntimeError, match="Docker Engine is unavailable"):
            matrix.require_docker_engine()


def test_windows_container_mode_is_rejected():
    with patch.object(matrix, "run", return_value=result(0, "windows\n")):
        with pytest.raises(RuntimeError, match="requires Linux containers"):
            matrix.require_docker_engine()


def test_ready_linux_engine_is_accepted():
    with patch.object(matrix, "run", return_value=result(0, "linux\n")):
        matrix.require_docker_engine()


def test_missing_daemon_fails_before_tests_or_compose_up():
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        if argv[:3] == ["docker", "compose", "version"]:
            return result(0, "Docker Compose version 2.0")
        if argv[:2] == ["docker", "info"]:
            return result(1, "cannot connect to npipe")
        raise AssertionError(f"Unexpected command: {argv}")

    with patch.object(matrix.shutil, "which", return_value="docker"), \
         patch.object(matrix, "run", side_effect=fake_run), \
         patch.object(sys, "argv", ["test_stage1_matrix.py", "--skip-unit",
                                    "--skip-browser", "--skip-desktop"]), \
         patch.object(matrix, "exercise_profile") as exercise:
        assert matrix.main() == 1
    exercise.assert_not_called()
    assert [call[:2] for call in calls] == [["docker", "compose"], ["docker", "info"]]
