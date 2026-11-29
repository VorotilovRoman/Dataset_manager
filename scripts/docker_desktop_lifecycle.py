"""Opt-in lifecycle management for local Windows Docker Desktop during test runs.

Default test behavior is unchanged. Never stops Desktop unless this invocation
started it, the user opted into shutdown, and no containers remain running.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from typing import Any


def _is_windows() -> bool:
    return os.name == "nt"


class DockerLifecycleError(RuntimeError):
    """Startup/shutdown refused without changing unrelated Docker resources."""


def _command(*arguments: str, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *arguments], check=False, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DockerLifecycleError(
            f"Docker CLI unavailable or timed out ({type(exc).__name__})"
        ) from None


def _state_from_json(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("status", "Status", "state", "State"):
            if key in value:
                return _state_from_json(value[key])
    if isinstance(value, str):
        state = value.strip().lower()
        if state in ("running", "stopped", "starting", "stopping"):
            return state
    return ""


def _desktop_status() -> str:
    result = _command("desktop", "status", "--format", "json")
    if result.returncode != 0:
        raise DockerLifecycleError(
            "Docker Desktop CLI status is unavailable. Update Docker Desktop "
            "or start it manually; no processes were modified."
        )
    try:
        status = _state_from_json(json.loads(result.stdout))
    except (ValueError, TypeError):
        status = ""
    if not status:
        # Some Docker Desktop releases report plain text even for --format json.
        cleaned = result.stdout.strip().lower()
        matches = set(re.findall(r"\b(running|stopped|starting|stopping)\b", cleaned))
        # Do not interpret "not stopped" or multi-state diagnostics as stopped.
        if re.search(r"\bnot\s+(?:running|stopped)\b", cleaned):
            matches.clear()
        status = next(iter(matches)) if len(matches) == 1 else ""
    if status not in ("running", "stopped", "starting", "stopping"):
        raise DockerLifecycleError(
            "Cannot determine Docker Desktop state confidently; refusing "
            "automatic start/stop. Run: docker desktop status."
        )
    return status


def _assert_local_desktop_context() -> None:
    if any(os.environ.get(k) for k in
           ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY")):
        raise DockerLifecycleError(
            "Docker CLI has explicit host/context override; automatic Desktop "
            "management is forbidden to avoid affecting a remote daemon."
        )
    info = _command("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    endpoint = info.stdout.strip().lower()
    if info.returncode != 0 or endpoint not in (
        "npipe:////./pipe/dockerdesktoplinuxengine",
        "npipe:////./pipe/docker_engine",
    ):
        raise DockerLifecycleError(
            "Docker context is not the local Windows Docker Desktop named pipe; "
            "no start/stop performed. Select a local Desktop Linux context first."
        )


def start_desktop_if_stopped(*, wait_seconds: int = 180) -> bool:
    """Return True only if THIS invocation started Docker Desktop.

    Call only after an initial docker info proved the engine was unavailable.
    Never change Windows/Linux engine selection or an already-starting Desktop.
    """
    if not _is_windows():
        raise DockerLifecycleError(
            "Automatic Docker Desktop start is supported only on Windows; "
            "start your local Docker daemon manually on this platform."
        )
    _assert_local_desktop_context()
    state = _desktop_status()
    if state != "stopped":
        raise DockerLifecycleError(
            f"Docker Desktop reports {state}, but Linux Engine is unavailable. "
            "Check Docker Desktop health and Linux container mode manually; "
            "refusing to restart or switch an existing session."
        )
    print("[docker] Docker Desktop was stopped; starting it for this test run...", flush=True)
    result = _command("desktop", "start", "--timeout", str(wait_seconds),
                      timeout=wait_seconds + 15)
    if result.returncode != 0:
        raise DockerLifecycleError(
            "Docker Desktop start failed. Open Docker Desktop and inspect "
            "its diagnostics; an automatic stop will NOT be attempted."
        )
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        ready = _command("info", "--format", "{{.OSType}}", timeout=15)
        if ready.returncode == 0:
            if ready.stdout.strip().lower() == "linux":
                print("[docker] Docker Desktop Linux Engine ready.", flush=True)
                return True
            raise DockerLifecycleError(
                "Docker Desktop started with Windows containers. Switch to "
                "Linux containers manually; automatic shutdown is disabled."
            )
        time.sleep(2)
    raise DockerLifecycleError(
        "Docker Desktop launched but Linux Engine did not become ready. "
        "Desktop was left running for diagnosis."
    )


def stop_desktop_if_owned(*, started_this_run: bool) -> bool:
    """Best-effort optional shutdown; never force-stop a shared Docker daemon."""
    if not started_this_run:
        print("[docker] Engine was already running before tests; leaving it running.")
        return False
    if not _is_windows():
        raise DockerLifecycleError("Automatic shutdown is Windows-only.")
    _assert_local_desktop_context()
    if _desktop_status() != "running":
        raise DockerLifecycleError(
            "Docker Desktop state changed externally; refusing automatic stop."
        )
    ready = _command("info", "--format", "{{.OSType}}")
    if ready.returncode != 0 or ready.stdout.strip().lower() != "linux":
        raise DockerLifecycleError(
            "Linux Engine cannot be verified for shutdown; leaving Docker Desktop running."
        )
    processes = _command("ps", "-q")
    if processes.returncode != 0:
        raise DockerLifecycleError(
            "Cannot enumerate active Docker containers; refusing Desktop shutdown."
        )
    if processes.stdout.strip():
        raise DockerLifecycleError(
            "Docker has running containers (possibly other projects). "
            "Leaving Docker Desktop running to avoid interrupting them."
        )
    result = _command("desktop", "stop", "--timeout", "45", timeout=55)
    if result.returncode:
        raise DockerLifecycleError(
            "Docker Desktop did not stop cleanly; left it running. "
            "Use the Desktop UI to inspect its state."
        )
    print("[docker] Docker Desktop was started by this run and stopped safely.", flush=True)
    return True
