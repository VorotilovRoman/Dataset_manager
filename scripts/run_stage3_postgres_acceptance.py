"""Run Stage 3-C PostgreSQL acceptance in a fresh, disposable Docker container.

No developer database, Compose project, named volume, or fixed host port is
modified. The runner itself never echoes the ephemeral PostgreSQL credentials.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TEST_FILE = "backend/tests/integration/test_postgres_stage2_catalog.py"
READY_TIMEOUT_SECONDS = 60


def _docker(docker: str, *args: str, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [docker, *args], cwd=ROOT, text=True, capture_output=True,
        check=False, timeout=timeout,
    )


def _ensure_docker(docker: str) -> None:
    result = _docker(docker, "info", "--format", "{{.ServerVersion}}", timeout=15)
    if result.returncode != 0:
        raise RuntimeError("Docker Engine is not available. Start Docker Desktop and retry.")


def _published_port(docker: str, container_id: str) -> int:
    result = _docker(docker, "port", container_id, "5432/tcp")
    if result.returncode != 0:
        raise RuntimeError("Cannot inspect disposable PostgreSQL host port.")
    for line in result.stdout.splitlines():
        match = re.fullmatch(r"127\.0\.0\.1:(\d+)", line.strip())
        if match:
            port = int(match.group(1))
            if 1 <= port <= 65535:
                return port
    raise RuntimeError("Disposable PostgreSQL is not bound to 127.0.0.1.")


def _await_ready(docker: str, container_id: str) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        ready = _docker(
            docker, "exec", container_id, "pg_isready",
            "-U", "idm_ci", "-d", "idm_stage1_ci", timeout=8,
        )
        if ready.returncode == 0:
            return
        state = _docker(docker, "inspect", "-f", "{{.State.Running}}", container_id)
        if state.returncode or state.stdout.strip() != "true":
            raise RuntimeError("Disposable PostgreSQL exited before becoming ready.")
        time.sleep(1)
    raise RuntimeError("Disposable PostgreSQL failed its readiness check in 60 seconds.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all-postgres", action="store_true",
        help="Run the full dedicated Stage 2/3 PostgreSQL file instead of only two Stage 3-C cases",
    )
    args = parser.parse_args(argv)
    docker = shutil.which("docker")
    if not docker:
        print("[STAGE3 PG FAIL] Docker CLI is missing.", file=sys.stderr)
        return 1

    name = "idm-stage3-pg-" + uuid4().hex[:12]
    password = secrets.token_hex(20)
    container_id = None
    exit_code = 1
    cleanup_ok = True
    try:
        _ensure_docker(docker)
        print("[STAGE3 PG] Starting a fresh PostgreSQL 17 container (no named volume).", flush=True)
        result = _docker(
            docker, "run", "--rm", "-d",
            "--name", name, "--label", "idm.stage3.acceptance=true",
            "-e", "POSTGRES_USER=idm_ci",
            "-e", "POSTGRES_DB=idm_stage1_ci",
            "-e", "POSTGRES_PASSWORD=" + password,
            "-p", "127.0.0.1::5432",
            "postgres:17-alpine", timeout=180,
        )
        if result.returncode != 0:
            raise RuntimeError("Cannot create disposable PostgreSQL. Check Docker and free disk space.")
        candidate = result.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{12,64}", candidate):
            raise RuntimeError("Docker did not return a valid container ID.")
        container_id = candidate
        port = _published_port(docker, container_id)
        _await_ready(docker, container_id)
        print(f"[STAGE3 PG] Ready at 127.0.0.1:{port} (temporary, isolated).", flush=True)

        env = os.environ.copy()
        env.update({
            "PYTHONNOUSERSITE": "1",
            "IDM_STAGE2_PG_ACCEPTANCE": "1",
            "IDM_TEST_POSTGRES_URL": (
                f"postgresql+psycopg://idm_ci:{password}@127.0.0.1:{port}/idm_stage1_ci"
            ),
            "PGCONNECT_TIMEOUT": "5",
        })
        cmd = [sys.executable, "-m", "pytest", TEST_FILE, "-v", "-s"]
        if not args.all_postgres:
            cmd.extend(["-k", "postgres_stage3"])
        print("[STAGE3 PG] Executing real PostgreSQL tests.", flush=True)
        exit_code = subprocess.run(
            cmd, cwd=ROOT, env=env, check=False,
        ).returncode
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        # Do not print commands or DSNs that contain the ephemeral password.
        print(f"[STAGE3 PG FAIL] {exc}", file=sys.stderr, flush=True)
    finally:
        if container_id:
            print("[STAGE3 PG] Stopping only the disposable test container.", flush=True)
            try:
                stopped = _docker(docker, "stop", "--time", "5", container_id, timeout=30)
                if stopped.returncode:
                    cleanup_ok = False
                    print(
                        "[STAGE3 PG WARNING] Could not confirm test container cleanup; "
                        f"inspect: docker ps -a --filter name={name}",
                        file=sys.stderr,
                    )
            except (OSError, subprocess.TimeoutExpired):
                cleanup_ok = False
                print(
                    f"[STAGE3 PG WARNING] Check test container cleanup: docker ps -a --filter name={name}",
                    file=sys.stderr,
                )

    if exit_code == 0 and cleanup_ok:
        label = "FULL POSTGRESQL TEST FILE" if args.all_postgres else "POSTGRESQL ASSET"
        print(f"STAGE 3-C {label} ACCEPTANCE PASSED")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
