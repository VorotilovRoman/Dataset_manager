"""Opt-in lifecycle management for local Windows Docker Desktop during test runs.

Default test behavior is unchanged. Never stops Desktop unless this invocation
started it, the user opted into shutdown, and no containers remain running.
"""
from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any


def _is_windows() -> bool:
    return os.name == "nt"


class DockerLifecycleError(RuntimeError):
    """Startup/shutdown refused without changing unrelated Docker resources."""


class DockerCommandTimeout(DockerLifecycleError):
    """A slow CLI probe may be retried during a bounded Docker cold start."""


def _command(*arguments: str, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["docker", *arguments], check=False, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise DockerCommandTimeout(
            f"Docker CLI probe timed out after {timeout:g}s while waiting for Engine"
        ) from None
    except OSError as exc:
        raise DockerLifecycleError(
            f"Docker CLI unavailable ({type(exc).__name__})"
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


def _desktop_gui_running() -> bool:
    """Detect active Windows Desktop processes before using legacy GUI launch.

    tasklist is deliberately read-only; a localization-independent CSV process
    name is used instead of searching for English tasklist messages.
    """
    try:
        result = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"], check=False, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DockerLifecycleError(
            f"Cannot inspect existing Docker Desktop processes ({type(exc).__name__}); "
            "refusing duplicate GUI launch."
        ) from None
    if result.returncode != 0 or not result.stdout.strip():
        raise DockerLifecycleError(
            "Windows tasklist did not return a process list; refusing duplicate GUI launch."
        )
    return any(
        row and row[0].strip().lower() in ("docker desktop.exe", "com.docker.backend.exe")
        for row in csv.reader(result.stdout.splitlines())
    )


def _desktop_executable() -> Path:
    """Look in Docker's documented all-users/per-user Windows installations."""
    candidates = []
    if os.environ.get("ProgramFiles"):
        candidates.append(
            Path(os.environ["ProgramFiles"]) / "Docker" / "Docker" / "Docker Desktop.exe"
        )
    if os.environ.get("LOCALAPPDATA"):
        candidates.append(
            Path(os.environ["LOCALAPPDATA"]) / "Programs" /
            "DockerDesktop" / "Docker Desktop.exe"
        )
    for path in candidates:
        if path.is_file():
            return path
    raise DockerLifecycleError(
        "Docker Desktop CLI status is unavailable and Docker Desktop.exe was not "
        "found in the standard Windows installation paths. Start Desktop manually "
        "or update Docker Desktop."
    )


def _start_desktop_gui() -> None:
    """Older Docker Desktop releases: start GUI, never claim shutdown ownership."""
    if _desktop_gui_running():
        raise DockerLifecycleError(
            "Docker Desktop GUI or backend is already running, but Linux Engine "
            "is unavailable. Inspect Docker Desktop manually; refusing duplicate start."
        )
    executable = _desktop_executable()
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0) |
             getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    try:
        subprocess.Popen(
            [str(executable)], cwd=str(executable.parent),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags,
        )
    except OSError as exc:
        raise DockerLifecycleError(
            f"Could not launch the installed Docker Desktop GUI ({type(exc).__name__})."
        ) from None
    print("[docker] Docker Desktop CLI status unavailable; launched installed "
          "Docker Desktop.exe. Auto-shutdown is disabled for this legacy mode.",
          flush=True)


def start_desktop_if_stopped(*, wait_seconds: int = 360) -> bool:
    """Return True ONLY for confirmed CLI ownership eligible for later shutdown.

    Legacy GUI launch returns False so optional shutdown is never performed.
    Call only after docker info proved Linux Engine unavailable. Never switch
    engine selection or restart an already-running Desktop.
    """
    if not _is_windows():
        raise DockerLifecycleError(
            "Automatic Docker Desktop start is supported only on Windows; "
            "start your local Docker daemon manually on this platform."
        )
    if not 15 <= wait_seconds <= 900:
        raise ValueError("Docker startup wait must be between 15 and 900 seconds")
    _assert_local_desktop_context()
    cli_managed = True
    try:
        state = _desktop_status()
    except DockerLifecycleError:
        # Older installations may have Docker Compose but no "docker desktop"
        # subcommand. Start the installed GUI only after verifying it is not
        # already running, and NEVER stop it automatically afterwards.
        cli_managed = False
        _start_desktop_gui()
    else:
        if state != "stopped":
            raise DockerLifecycleError(
                f"Docker Desktop reports {state}, but Linux Engine is unavailable. "
                "Check Docker Desktop health and Linux container mode manually; "
                "refusing to restart or switch an existing session."
            )
        print("[docker] Docker Desktop was stopped; starting it for this test run...",
              flush=True)
        result = _command("desktop", "start", "--timeout", str(wait_seconds),
                          timeout=wait_seconds + 15)
        if result.returncode != 0:
            raise DockerLifecycleError(
                "Docker Desktop start failed. Open Docker Desktop and inspect "
                "its diagnostics; an automatic stop will NOT be attempted."
            )
    # A single `docker info` may block for 15+ seconds as Linux/WSL starts.
    # Its timeout must never abort the *overall* readiness deadline.
    deadline = time.monotonic() + wait_seconds
    next_progress = time.monotonic() + 30
    attempts = 0
    print(f"[docker] Waiting for Linux Engine (up to {wait_seconds}s)...", flush=True)
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        attempts += 1
        try:
            ready = _command("info", "--format", "{{.OSType}}",
                             timeout=min(15.0, max(0.5, remaining)))
        except DockerCommandTimeout:
            # Only retry an observed timeout. Missing CLI, invalid context and
            # other safety failures are not swallowed by the polling loop.
            ready = None
        if ready is not None and ready.returncode == 0:
            mode = ready.stdout.strip().lower()
            if mode == "linux":
                print("[docker] Docker Desktop Linux Engine ready.", flush=True)
                return cli_managed
            if mode == "windows":
                raise DockerLifecycleError(
                    "Docker Desktop started with Windows containers. Switch to "
                    "Linux containers manually; automatic shutdown is disabled."
                )
        now = time.monotonic()
        if now >= next_progress:
            print(f"[docker] Linux Engine still starting ({int(wait_seconds - max(0, deadline - now))}s "
                  f"elapsed, {attempts} probes).", flush=True)
            next_progress = now + 30
        remaining = deadline - now
        if remaining > 0:
            time.sleep(min(2.0, remaining))
    raise DockerLifecycleError(
        f"Docker Desktop Linux Engine was not ready within {wait_seconds}s. "
        "Desktop was left running for diagnosis; check Docker Desktop and WSL2."
    )

def stop_desktop_if_owned(*, started_this_run: bool) -> bool:
    """Best-effort optional shutdown; never force-stop a shared Docker daemon."""
    if not started_this_run:
        print("[docker] No verified CLI-managed Desktop startup; leaving Docker Desktop running.")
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
