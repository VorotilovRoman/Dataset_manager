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
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TEST_FILE = "backend/tests/integration/test_postgres_stage2_catalog.py"
READY_TIMEOUT_SECONDS = 60
STAGE4_TEST = "test_postgres_stage4_annotation_parity_and_concurrent_save"
STAGE5_TEST = "test_postgres_stage5_dataset_catalog"


def _mandatory_passed(report: Path, name: str) -> bool:
    """A successful pytest process alone does not prove a mandatory test ran."""
    try:
        cases = list(ET.parse(report).getroot().iter("testcase"))
    except (OSError, ET.ParseError):
        return False
    return (len(cases) == 1 and cases[0].get("name") == name
            and not any(child.tag in {"skipped", "failure", "error"} for child in cases[0]))


def _stage4_passed(report: Path) -> bool:
    return _mandatory_passed(report, STAGE4_TEST)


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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--all-postgres", action="store_true",
        help="Run the full dedicated PostgreSQL test file",
    )
    modes.add_argument("--stage4-annotations", action="store_true",
                       help="Require the exact Stage 4 annotation parity/concurrency test")
    modes.add_argument("--stage5-datasets", action="store_true",
                       help="Require the exact Stage 5 dataset catalog test")
    modes.add_argument("--stage6-baseline", action="store_true")
    modes.add_argument("--stage6-jobs", action="store_true")
    modes.add_argument("--stage6-job-blobs", action="store_true")
    modes.add_argument("--stage6-executor", action="store_true")
    modes.add_argument("--stage6-jobs-api", action="store_true")
    modes.add_argument("--stage6-d4-e", action="store_true")
    modes.add_argument("--stage6-fg", action="store_true")
    modes.add_argument("--stage6-h", action="store_true")
    modes.add_argument("--stage6-h2", action="store_true")
    modes.add_argument("--stage6-h22", action="store_true")
    modes.add_argument("--postcommit-tcp", action="store_true")
    modes.add_argument("--stage6-k", action="store_true")
    modes.add_argument("--stage6-h-return", action="store_true")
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
            "postgres:17-alpine@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67", timeout=180,
        )
        if result.returncode != 0:
            if __package__:
                from .distribution_diagnostics import docker_failure_labels
            else:
                from distribution_diagnostics import docker_failure_labels
            print("Docker start:", docker_failure_labels(result.stderr or ""), file=sys.stderr)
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
        if args.postcommit_tcp or args.stage6_baseline or args.stage6_jobs or args.stage6_job_blobs or args.stage6_executor or args.stage6_jobs_api or args.stage6_d4_e or args.stage6_fg or args.stage6_h or args.stage6_h_return or args.stage6_h2 or args.stage6_h22 or args.stage6_k:
            required = ("test_postgres_postcommit_tcp" if args.postcommit_tcp else
                        "test_postgres_stage6_k" if args.stage6_k else
                        "test_postgres_stage6_h22" if args.stage6_h22 else
                        "test_postgres_stage6_h2" if args.stage6_h2 else
                        "test_postgres_stage6_h_return" if args.stage6_h_return else
                        "test_postgres_stage6_h" if args.stage6_h else
                        "test_postgres_stage6_fg" if args.stage6_fg else
                        "test_postgres_stage6_d4_e" if args.stage6_d4_e else
                        "test_postgres_stage6_jobs_api" if args.stage6_jobs_api else
                        "test_postgres_stage6_executor" if args.stage6_executor else
                        "test_postgres_stage6_job_blobs" if args.stage6_job_blobs else
                        "test_postgres_stage6_jobs" if args.stage6_jobs else "test_postgres_stage6_golden")
            with tempfile.TemporaryDirectory(prefix="idm-stage6-pg-") as directory:
                report = Path(directory) / "golden.xml"
                exit_code = subprocess.run([sys.executable, "-m", "pytest", f"{TEST_FILE}::{required}",
                                            "-v", "-s", "--junitxml", str(report)], cwd=ROOT, env=env,
                                           check=False).returncode
                if exit_code == 0 and not _mandatory_passed(report, required):
                    exit_code = 1
        elif args.stage5_datasets:
            with tempfile.TemporaryDirectory(prefix="idm-stage5-pg-") as directory:
                report = Path(directory) / "datasets.xml"
                cmd = [sys.executable, "-m", "pytest", f"{TEST_FILE}::{STAGE5_TEST}",
                       "-v", "-s", "--junitxml", str(report)]
                print("[STAGE5 PG] Executing mandatory dataset catalog gate.", flush=True)
                exit_code = subprocess.run(cmd, cwd=ROOT, env=env, check=False).returncode
                if exit_code == 0 and not _mandatory_passed(report, STAGE5_TEST):
                    print("[STAGE5 PG FAIL] Mandatory test did not pass.", file=sys.stderr)
                    exit_code = 1
        elif args.stage4_annotations:
            # Select the mandatory node explicitly; a renamed/missing node
            # fails pytest. JUnit additionally rejects a skipped test.
            with tempfile.TemporaryDirectory(prefix="idm-stage4-pg-") as directory:
                report = Path(directory) / "annotations.xml"
                cmd = [sys.executable, "-m", "pytest", f"{TEST_FILE}::{STAGE4_TEST}",
                       "-v", "-s", "--junitxml", str(report)]
                print("[STAGE4 PG] Executing mandatory annotation parity/concurrency.", flush=True)
                exit_code = subprocess.run(cmd, cwd=ROOT, env=env, check=False).returncode
                if exit_code == 0 and not _stage4_passed(report):
                    print("[STAGE4 PG FAIL] Mandatory test did not report a passing result.", file=sys.stderr)
                    exit_code = 1
        else:
            cmd = [sys.executable, "-m", "pytest", TEST_FILE, "-v", "-s"]
            if not args.all_postgres:
                cmd.extend(["-k", "postgres_stage3"])
            print("[STAGE3 PG] Executing real PostgreSQL tests.", flush=True)
            exit_code = subprocess.run(cmd, cwd=ROOT, env=env, check=False).returncode
    except subprocess.TimeoutExpired:
        # TimeoutExpired.__str__ includes the complete command with credentials.
        print("[FAIL] IDM Docker command timed out or acceptance timed out", file=sys.stderr, flush=True)
    except (RuntimeError, OSError) as exc:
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
        if args.postcommit_tcp:
            print("POSTGRESQL17 TCP POSTCOMMIT PASS")
        elif args.stage6_k:
            print("STAGE6 REAL POSTGRESQL K PASS")
        elif args.stage6_h22:
            print("STAGE6 REAL POSTGRESQL H22 PASS")
        elif args.stage6_h2:
            print("STAGE6 REAL POSTGRESQL H2 PASS")
        elif args.stage6_h_return:
            print("STAGE6 REAL POSTGRESQL H RETURN PASS")
        elif args.stage6_h:
            print("STAGE6 REAL POSTGRESQL H PASS")
        elif args.stage6_fg:
            print("STAGE6 REAL POSTGRESQL F-G PASS")
        elif args.stage6_d4_e:
            print("STAGE6 REAL POSTGRESQL D4-E PASS")
        elif args.stage6_jobs_api:
            print("STAGE6 REAL POSTGRESQL JOBS API PASS")
        elif args.stage6_executor:
            print("STAGE6 REAL POSTGRESQL EXECUTOR PASS")
        elif args.stage6_job_blobs:
            print("STAGE6 REAL POSTGRESQL JOB BLOBS PASS")
        elif args.stage6_jobs:
            print("STAGE6 REAL POSTGRESQL JOBS PASS")
        elif args.stage6_baseline:
            print("STAGE6 REAL POSTGRESQL GOLDEN PASS")
        elif args.stage5_datasets:
            print("STAGE 5 POSTGRESQL DATASET CATALOG ACCEPTANCE PASSED")
        elif args.stage4_annotations:
            print("STAGE 4 POSTGRESQL ANNOTATION ACCEPTANCE PASSED")
        else:
            label = "FULL POSTGRESQL TEST FILE" if args.all_postgres else "POSTGRESQL ASSET"
            print(f"STAGE 3-C {label} ACCEPTANCE PASSED")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
