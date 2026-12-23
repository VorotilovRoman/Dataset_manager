"""Shell-independent Docker Desktop Linux Engine preflight for Stage 3-I.

Windows cmd.exe pipes and findstr can hide Docker's real exit status or
misclassify a formatting issue. Invoke Docker CLI as an argument vector and
explain what *kind* of prerequisite is missing. No containers are created.
"""
from __future__ import annotations

import argparse
import shutil
import time
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class DockerPreflight:
    ok: bool
    code: str
    explanation: str


def engine_hint(stderr: str) -> str:
    # Docker errors may include private endpoint URLs. Log only known categories.
    message = stderr.casefold()
    for keywords, hint in (
        (("access is denied", "permission denied", "отказано в доступе"),
         "ACCESS_DENIED: check Docker Desktop access for this Windows account."),
        (("virtual machine platform", "virtualmachineplatform", "0x80370102"),
         "VIRTUALIZATION: check Virtual Machine Platform, virtualization and reboot status."),
        (("wsl",), "WSL: check Docker Desktop diagnostics and wsl --status."),
        (("cannot find the file", "no such file", "не удается найти", "pipe/dockerdesktoplinuxengine"),
         "PIPE_UNAVAILABLE: local Docker endpoint not available yet."),
        (("internal server error", "bad gateway", "service unavailable"),
         "ENGINE_API: Docker backend is not responding normally."),
    ):
        if any(key in message for key in keywords):
            return hint
    return "Check Docker Desktop and the selected context."


def check_docker_linux(
    *,
    which: Callable[[str], str | None] = shutil.which,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: float = 35.0,
) -> DockerPreflight:
    """Check the actual selected Docker context without shell/pipes.

    A nonzero Docker CLI exit code is never treated as proof of Windows mode.
    The result is suitable for unattended Windows gates and mock unit tests.
    """
    executable = which("docker")
    if not executable:
        return DockerPreflight(
            False, "CLI_MISSING",
            "Docker CLI not found in PATH; install/start Docker Desktop.",
        )

    try:
        result = run(
            [executable, "info", "--format", "{{.OSType}}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return DockerPreflight(
            False, "ENGINE_TIMEOUT",
            "Docker info timed out; Docker Desktop/Engine may still be starting.",
        )
    except (OSError, ValueError):
        return DockerPreflight(
            False, "CLI_EXEC_ERROR",
            "Docker CLI could not be executed by the local Python interpreter.",
        )

    if result.returncode != 0:
        return DockerPreflight(
            False, "ENGINE_UNAVAILABLE",
            f"Docker info failed (exit {result.returncode}). " + engine_hint(result.stderr or ""),
        )

    kind = result.stdout.strip().lower()
    if kind == "linux":
        return DockerPreflight(True, "READY", "Docker Linux Engine is available.")
    if kind == "windows":
        return DockerPreflight(
            False, "WINDOWS_CONTAINER_MODE",
            "Docker is in Windows containers mode; switch to Linux containers.",
        )
    return DockerPreflight(
        False, "UNEXPECTED_OUTPUT",
        "Docker info returned an unexpected OS type; check the current context.",
    )


def desktop_ready(*, start: bool) -> DockerPreflight:
    from scripts import docker_desktop_lifecycle as desktop

    if not desktop._is_windows():
        return DockerPreflight(False, "HOST", "Windows Docker Desktop required.")
    try:
        desktop._assert_local_desktop_context()
    except desktop.DockerLifecycleError as exc:
        return DockerPreflight(False, "CONTEXT", str(exc))

    for attempt in range(1, 13):
        result = check_docker_linux(timeout=6)
        if result.code not in ("ENGINE_UNAVAILABLE", "ENGINE_TIMEOUT"):
            return result
        if attempt == 1:
            print(f"[Docker] {result.explanation}", flush=True)
            if "ACCESS_DENIED:" in result.explanation or "VIRTUALIZATION:" in result.explanation:
                return result
            try:
                state = desktop._desktop_status()
            except desktop.DockerLifecycleError:
                state = "unknown"
            print(f"[Docker] local context, Desktop={state}", flush=True)
            if state == "stopped" and not start:
                return DockerPreflight(False, "DESKTOP_STOPPED",
                                       "Start Docker Desktop or use IDM_MASTER_START_DOCKER=1.")
            if start and state in ("stopped", "unknown"):
                try:
                    desktop.start_desktop_if_stopped(wait_seconds=120)
                    desktop._assert_local_desktop_context()
                except desktop.DockerLifecycleError as exc:
                    return DockerPreflight(False, "DESKTOP_START", str(exc))
                return check_docker_linux(timeout=15)
        if attempt < 12:
            print(f"[Docker] Waiting for Linux Engine ({attempt}/12): {result.code}", flush=True)
            time.sleep(4)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--wait-desktop", action="store_true")
    mode.add_argument("--start-desktop", action="store_true")
    args = parser.parse_args()
    result = (desktop_ready(start=args.start_desktop) if args.wait_desktop or args.start_desktop
              else check_docker_linux())
    if result.ok:
        print("[STAGE3-I DOCKER PASS] Linux Engine READY", flush=True)
        return 0

    print(f"[STAGE3-I DOCKER FAIL] {result.code}: {result.explanation}",
          file=sys.stderr, flush=True)
    print(
        "[STAGE3-I DOCKER] Diagnostics from PowerShell:\n"
        "  docker desktop status\n"
        "  docker context show\n"
        "  docker version\n"
        "  docker info --format '{{.OSType}}'\n"
        "[STAGE3-I DOCKER] Check Docker Desktop and wait for Linux Engine.",
        file=sys.stderr, flush=True,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
