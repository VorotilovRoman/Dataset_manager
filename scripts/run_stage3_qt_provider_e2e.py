"""Stage 3-I PySide6 real-backend gallery E2E, one disposable storage provider.

SQLite: new throwaway database. PostgreSQL17 / SILO: new Docker --rm
container, unique DB/bucket, random 127.0.0.1 ports and token. Starts its
own Uvicorn and offscreen Qt child. Never uses running Compose, active DB,
fixed production ports, browser, CI or existing S3 buckets.

This is a *gallery* UI+HTTP test. It includes stale-session UI protection
when disconnecting with an in-flight HTTP request; it does NOT abort network
I/O. Real mid-transfer cancel and TCP outage remain separate acceptance gates.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

import run_stage3_minio_acceptance as silo
import run_stage3_postgres_acceptance as pg
from run_stage3_h_provider_load import (
    configure_provider_env, start_container, verify_empty_provider,
)
from run_stage3_load import PREFIX, clean_test_directory, json_request, print_sanitized_backend_tail
from run_stage3_react_e2e import BACKEND, ROOT, _ready, _spawn, _stop, free_port, isolated_env
from stage3_h_resources import python_process_invocation

PROVIDERS = ("sqlite", "postgres", "s3")
CHILD = ROOT / "scripts" / "run_stage3_qt_gui_case.py"

# Run as a module from ROOT so Python includes the repository root on sys.path.
# Executing an absolute scripts/*.py path instead puts scripts/ first and
# breaks absolute 'frontend_2' imports on Windows.
CHILD_MODULE = "scripts.run_stage3_qt_gui_case"


def qt_child_command(python: str) -> list[str]:
    """Use an importable module, never direct file-path execution."""
    if not python or not CHILD.is_file():
        raise RuntimeError("Missing Python or native Qt case")
    return [python, "-m", CHILD_MODULE]



def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--annotations", action="store_true")
    group.add_argument("--datasets", action="store_true")
    group.add_argument("--jobs", action="store_true")
    return parser.parse_args(argv)


def assert_empty_store(doc: dict, provider: str, *,
                       bucket: str = "", prefix: str = "") -> None:
    """Refuse nonempty/incorrect existing storage before UI creates a project."""
    if provider not in PROVIDERS:
        raise ValueError("Unknown provider")
    expected = {
        "sqlite": ("sql", "sqlite"),
        "postgres": ("sql", "postgresql"),
        "s3": ("s3", "s3-compatible"),
    }
    mode, name = expected[provider]
    if (doc.get("mode") != mode or doc.get("provider") != name
            or doc.get("state") != "ready"
            or type(doc.get("records_count")) is not int
            or type(doc.get("blobs_count")) is not int
            or doc["records_count"] != 0 or doc["blobs_count"] != 0):
        raise RuntimeError("Refusing wrong or nonempty storage provider")
    if provider == "s3":
        details = doc.get("details")
        if (not isinstance(details, dict)
                or details.get("bucket") != bucket
                or details.get("prefix") != prefix):
            raise RuntimeError("Refusing unexpected bucket/prefix")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker") if args.provider != "sqlite" else None
    if args.provider != "sqlite" and docker is None:
        print("[STAGE3-I QT FAIL] Docker not available", file=sys.stderr)
        return 1
    if not CHILD.is_file():
        print("[STAGE3-I QT FAIL] Missing offscreen Qt case", file=sys.stderr)
        return 1
    token = "idm-stage3i-qt-" + secrets.token_urlsafe(24)
    password = secrets.token_hex(20)
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    suffix = uuid4().hex[:12]
    container_name = (
        "idm-stage3-h-pg-" if args.provider == "postgres"
        else "idm-stage3-h-silo-") + suffix
    bucket = container_name if args.provider == "s3" else ""
    prefix = "idm/stage3h/" + uuid4().hex
    backend = None
    cid = None
    passed = False
    backend_clean = docker_clean = files_clean = False
    phase = "preflight"
    with tempfile.TemporaryDirectory(
        prefix=PREFIX, ignore_cleanup_errors=True
    ) as folder:
        temp = Path(folder).resolve()
        log = temp / "qt-backend.log"
        try:
            if args.provider != "sqlite":
                phase = "launch new disposable provider"
                pg._ensure_docker(docker)
                cid = start_container(
                    docker, args.provider, container_name,
                    password, access, secret)
                if args.provider == "postgres":
                    store_port = pg._published_port(docker, cid)
                    pg._await_ready(docker, cid)
                else:
                    store_port = silo._port(docker, cid)
                    silo._await_ready(docker, cid, store_port)
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            database = temp / "stage3_qt.sqlite3"
            if args.provider == "sqlite":
                env = isolated_env(database, token, port)
            else:
                env = configure_provider_env(
                    args.provider, db=database, token=token,
                    api_port=port, store_port=store_port,
                    password=password, access=access, secret=secret,
                    bucket=bucket, prefix=prefix)
            env["QT_QPA_PLATFORM"] = "offscreen"
            env["IDM_STAGE3_QT_E2E_BASE_URL"] = base
            env["IDM_STAGE3_QT_E2E_TOKEN"] = token
            env["IDM_STAGE3_QT_E2E_PROVIDER"] = args.provider
            env["IDM_STAGE3_QT_E2E_DIR"] = str(temp)
            if args.jobs:
                env["IDM_GUI_TEST_ROOT"] = str(temp)
            exe, env = python_process_invocation(env)
            phase = "isolated uvicorn"
            backend = _spawn(
                [exe, "-m", "uvicorn", * (["tests.support.stage6_gui_server:create", "--factory"] if args.jobs else ["app.main:app"]),
                 "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=env, log=log)
            _ready(base + "/api/v1/health/ready",
                   process=backend, name="isolated Qt backend")
            phase = "attest empty provider"
            doc = json_request(base, token, "/api/v1/storage/status")
            assert_empty_store(doc, args.provider,
                               bucket=bucket, prefix=prefix)
            if args.provider != "sqlite":
                verify_empty_provider(base, token, args.provider,
                                      bucket=bucket, prefix=prefix)
            phase = "offscreen Qt MainWindow and real HTTP gallery"
            print(f"[STAGE3-I QT] Ready: fresh {args.provider} "
                  "backend, starting real PySide6 MainWindow E2E", flush=True)
            command = ([exe, "-m", "scripts.run_stage6_qt_jobs_case"] if args.jobs else [exe, "-m", "scripts.run_stage5_qt_dataset_case"] if args.datasets else
                       [exe, "-m", "scripts.run_stage4_qt_annotation_case"] if args.annotations else qt_child_command(exe))
            result = subprocess.run(command, cwd=ROOT, env=env, timeout=240 if args.datasets or args.jobs else 180, check=False)
            marker = temp / ("stage6-qt-jobs.pass" if args.jobs else "stage5-qt-dataset.pass" if args.datasets else "stage4-qt-annotation.pass")
            passed = result.returncode == 0 and (not (args.annotations or args.datasets or args.jobs) or
                marker.is_file() and marker.read_text(encoding="utf-8") == args.provider)
            if not passed:
                print("[STAGE3-I QT FAIL] Offscreen gallery child failed",
                      file=sys.stderr, flush=True)
        except (RuntimeError, ValueError, OSError, TypeError,
                json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            msg = str(exc)
            for sensitive in (token, password, access, secret, str(temp)):
                if sensitive:
                    msg = msg.replace(sensitive, "[REDACTED]")
            print(f"[STAGE3-I QT FAIL] provider={args.provider} "
                  f"phase={phase}: {type(exc).__name__}: {msg[:300]}",
                  file=sys.stderr, flush=True)
        finally:
            backend_clean = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(
                    log, token, temp,
                    extra_secrets=(password, access, secret))
            if cid is not None:
                try:
                    stopped = pg._docker(
                        docker, "stop", "--time", "5", cid, timeout=30)
                    docker_clean = stopped.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    docker_clean = False
                if not docker_clean:
                    print("[STAGE3-I QT FAIL] Inspect test-only container: "
                          f"docker ps -a --filter name={container_name}",
                          file=sys.stderr, flush=True)
            else:
                docker_clean = True
            files_clean = (
                clean_test_directory(temp) if backend_clean else False)
            if not files_clean:
                print("[STAGE3-I QT FAIL] Own temporary directory cleanup "
                      "unconfirmed", file=sys.stderr, flush=True)
    if passed and backend_clean and docker_clean and files_clean:
        print(("STAGE 6 PYSIDE6 " if args.jobs else "STAGE 5 PYSIDE6 " if args.datasets else "STAGE 4 PYSIDE6 " if args.annotations else "STAGE 3-I PYSIDE6 ")
              + {"sqlite": "SQLITE", "postgres": "POSTGRESQL17",
                 "s3": "REAL SILO/S3"}[args.provider]
              + (" JOBS E2E PASSED" if args.jobs else " DATASET E2E PASSED" if args.datasets else " ANNOTATION E2E PASSED" if args.annotations else " ISOLATED LIVE GALLERY E2E PASSED"), flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
