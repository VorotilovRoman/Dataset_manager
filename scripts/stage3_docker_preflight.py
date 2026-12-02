"""Shell-independent Docker Desktop Linux Engine preflight for Stage 3-I.

Windows cmd.exe pipes and findstr can hide Docker's real exit status or
misclassify a formatting issue. Invoke Docker CLI as an argument vector and
explain what *kind* of prerequisite is missing. No containers are created.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class DockerPreflight:
    ok: bool
    code: str
    explanation: str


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
            capture_output=True, text=True, check=False, timeout=timeout,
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
            f"Docker info failed (exit {result.returncode}); inspect the "
            "daemon/context using the commands below.",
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


def main() -> int:
    result = check_docker_linux()
    if result.ok:
        print("[STAGE3-I DOCKER PASS] Linux Engine READY", flush=True)
        return 0

    print(f"[STAGE3-I DOCKER FAIL] {result.code}: {result.explanation}",
          file=sys.stderr, flush=True)
    print(
        "[STAGE3-I DOCKER] Diagnostics from PowerShell:\n"
        "  docker context show\n"
        "  docker version\n"
        "  docker info --format '{{.OSType}}'\n"
        "[STAGE3-I DOCKER] Start Docker Desktop, wait for Linux Engine, "
        "or run --local for a Docker-free partial regression.",
        file=sys.stderr, flush=True,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
