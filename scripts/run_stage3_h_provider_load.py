"""Stage 3-H NFR-04: isolated real PostgreSQL17 / SILO Asset HTTP load.

Reuses the exact Stage3-H SQLite PNG generator, pagination and p95 logic.
The default is a 5-Asset safety smoke; --full explicitly opts into
1000 genuine PNGs (>=1MiB each) and 30 measured first-page HTTP queries.
Creates ONLY its own disposable --rm Docker container, empty DB/bucket,
loopback-only Uvicorn, random ports and ephemeral credentials.
Never operates on existing Compose, databases, volumes or S3 buckets.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import run_stage3_minio_acceptance as silo_runner
import run_stage3_postgres_acceptance as pg_runner
from run_stage3_load import (
    MIB, PREFIX, clean_test_directory, git_sha, json_request,
    percentile, run_load, print_sanitized_backend_tail,
)
from run_stage3_react_e2e import (
    BACKEND, _ready, _spawn, _stop, free_port, isolated_env,
)
from stage3_h_resources import python_process_invocation, read_process_resources


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True,
                        choices=("postgres", "s3"))
    parser.add_argument("--full", action="store_true",
                        help="1000 genuine PNG Assets + 30 timed list requests")
    parser.add_argument("--annotations", action="store_true", help="Also verify annotated project catalogue")
    parser.add_argument("--count", type=int,
                        help="1..20 for smoke; full requires >=1000")
    parser.add_argument("--image-mib", type=int, default=1,
                        help="Each genuine PNG original 1..10 MiB")
    parser.add_argument("--iterations", type=int,
                        help="1..20 for smoke; full requires >=30")
    parser.add_argument("--report-json", type=Path,
                        help="Write optional JSON report to existing directory")
    parser.add_argument("--seed", type=int, default=31337)
    args = parser.parse_args(argv)
    args.count = args.count if args.count is not None else (
        1000 if args.full else 5)
    args.iterations = args.iterations if args.iterations is not None else (
        30 if args.full else 5)
    if (not 1 <= args.image_mib <= 10 or args.seed < 0
            or not 1 <= args.count <= 10000
            or not 1 <= args.iterations <= 1000):
        parser.error("Invalid Asset count, image size, iteration count or seed")
    if args.full and (args.count < 1000 or args.iterations < 30):
        parser.error("--full requires >=1000 Assets and >=30 timed queries")
    if not args.full and (args.count > 20 or args.iterations > 20):
        parser.error("Large workloads require explicit --full")
    return args


def verify_empty_provider(base: str, token: str, provider: str, *,
                          bucket: str = "", prefix: str = "") -> dict:
    """Fail closed if an unexpected/nonempty DB or bucket was selected."""
    doc = json_request(base, token, "/api/v1/storage/status")
    wanted = "postgresql" if provider == "postgres" else "s3-compatible"
    if (doc.get("mode") != ("sql" if provider == "postgres" else "s3")
            or doc.get("provider") != wanted
            or doc.get("state") != "ready"
            or doc.get("records_count") != 0
            or doc.get("blobs_count") != 0):
        raise RuntimeError("Refusing unexpected or nonempty provider")
    if provider == "s3":
        details = doc.get("details", {})
        if (details.get("bucket") != bucket
                or details.get("prefix") != prefix):
            raise RuntimeError("Refusing mismatched disposable S3 target")
    return {"mode": doc["mode"], "provider": doc["provider"],
            "records_count": 0, "blobs_count": 0}


def start_container(docker: str, provider: str, name: str,
                    password: str, access: str, secret: str) -> str:
    """Return disposable container ID, never use existing volumes/ports."""
    prefix = ("idm-stage3-h-pg-" if provider == "postgres"
              else "idm-stage3-h-silo-" if provider == "s3" else None)
    if prefix is None or not re.fullmatch(prefix + r"[0-9a-f]{12}", name):
        raise ValueError("Refusing non-disposable Docker container identity")
    if provider == "postgres":
        params = [
            "run", "--rm", "-d", "--name", name,
            "--label", "idm.stage3.h.load=true",
            "-e", "POSTGRES_USER=idm_ci",
            "-e", "POSTGRES_DB=idm_stage1_ci",
            "-e", "POSTGRES_PASSWORD=" + password,
            "-p", "127.0.0.1::5432", "postgres:17-alpine@sha256:69bacad2d537e24ac7f3e54cf875c3f0c2e8a985a40db3f63d27ab777748cd67",
        ]
    else:
        params = [
            "run", "--rm", "-d", "--name", name,
            "--label", "idm.stage3.h.load=true",
            "-e", "MINIO_ROOT_USER=" + access,
            "-e", "MINIO_ROOT_PASSWORD=" + secret,
            "-p", "127.0.0.1::9000", silo_runner.IMAGE,
            "server", "/data", "--console-address", ":9001",
        ]
    result = pg_runner._docker(docker, *params, timeout=240)
    if result.returncode:
        raise RuntimeError("Failed to start disposable provider container")
    cid = result.stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{12,64}", cid):
        raise RuntimeError("Disposable Docker container ID is invalid")
    return cid


def configure_provider_env(provider: str, *,
                           db: Path, token: str, api_port: int,
                           store_port: int, password: str, access: str,
                           secret: str, bucket: str, prefix: str) -> dict[str, str]:
    if not 1 <= store_port <= 65535:
        raise ValueError("A local Docker-published port is required")
    env = isolated_env(db, token, api_port)
    env["APP_LOG_LEVEL"] = "WARNING"
    if provider == "postgres":
        env["STORAGE_MODE"] = "sql"
        env["DATABASE_URL"] = (
            f"postgresql+psycopg://idm_ci:{password}@127.0.0.1:"
            f"{store_port}/idm_stage1_ci"
        )
    elif provider == "s3":
        if (not re.fullmatch(r"idm-stage3-h-silo-[0-9a-f]{12}", bucket)
                or not re.fullmatch(r"idm/stage3h/[0-9a-f]{32}", prefix)):
            raise ValueError("S3 target is not a disposable test bucket/prefix")
        env.update({
            "STORAGE_MODE": "s3",
            "DATABASE_URL": (
                "postgresql+psycopg://no-sql:invalid@127.0.0.1:1/forbidden"),
            "S3_ENDPOINT_URL": f"http://127.0.0.1:{store_port}",
            "S3_BUCKET": bucket,
            "S3_REGION": "us-east-1",
            "S3_ACCESS_KEY": access,
            "S3_SECRET_KEY": secret,
            "S3_PREFIX": prefix,
        })
    else:
        raise ValueError("Unknown storage provider")
    return env


def container_snapshot(docker: str, cid: str, provider: str) -> dict:
    """Informational current container statistics, not a peak RSS sample."""
    result: dict = {"available": False, "peak_metrics": False}
    try:
        stat = pg_runner._docker(
            docker, "stats", "--no-stream", "--format", "{{json .}}",
            cid, timeout=25)
        if stat.returncode == 0:
            parsed = json.loads(stat.stdout.strip().splitlines()[0])
            result = {
                "available": True, "peak_metrics": False,
                "memory_current": parsed.get("MemUsage"),
                "cpu_percent_instant": parsed.get("CPUPerc"),
                "note": "Docker snapshot only, NOT per-container peak",
            }
    except (RuntimeError, ValueError, IndexError, KeyError, TypeError,
            json.JSONDecodeError, OSError, subprocess.TimeoutExpired):
        pass
    try:
        if provider == "postgres":
            size = pg_runner._docker(
                docker, "exec", cid, "psql", "-U", "idm_ci",
                "-d", "idm_stage1_ci", "-At", "-c",
                "SELECT pg_database_size(current_database());", timeout=25)
            if size.returncode == 0 and size.stdout.strip().isdigit():
                result["database_mib"] = round(
                    int(size.stdout.strip()) / MIB, 2)
        else:
            size = pg_runner._docker(
                docker, "exec", cid, "du", "-sk", "/data", timeout=25)
            if size.returncode == 0:
                match = re.match(r"(\d+)\s+", size.stdout)
                if match:
                    result["data_directory_mib"] = round(
                        int(match.group(1)) / 1024, 2)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return result


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    if not docker:
        print("[STAGE3-H PROVIDER FAIL] Docker CLI missing", file=sys.stderr)
        return 1
    passed = False
    stopped = False
    cleaned = False
    container_stopped = False
    report = None
    cid = None
    backend = None
    phase = "validate Docker"
    progress = {"phase": "startup", "image_index": 0, "uploaded": 0}
    password = secrets.token_hex(20)
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    unique = uuid4().hex[:12]
    name = ("idm-stage3-h-pg-" if args.provider == "postgres"
            else "idm-stage3-h-silo-") + unique
    bucket = name if args.provider == "s3" else ""
    prefix = "idm/stage3h/" + uuid4().hex
    token = "idm-stage3h-provider-" + secrets.token_urlsafe(24)
    with tempfile.TemporaryDirectory(
        prefix=PREFIX, ignore_cleanup_errors=True
    ) as folder:
        temp = Path(folder).resolve()
        db = temp / "must-not-exist.sqlite3"
        try:
            # Host free space does not measure Docker's separate VM disk.
            min_host_free = args.count * args.image_mib * MIB + 512 * MIB
            if shutil.disk_usage(temp).free < min_host_free:
                raise RuntimeError("Not enough free host temporary disk space")
            pg_runner._ensure_docker(docker)
            phase = "start isolated storage Docker container"
            cid = start_container(
                docker, args.provider, name, password, access, secret)
            if args.provider == "postgres":
                store_port = pg_runner._published_port(docker, cid)
                pg_runner._await_ready(docker, cid)
            else:
                store_port = silo_runner._port(docker, cid)
                silo_runner._await_ready(docker, cid, store_port)
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            env = configure_provider_env(
                args.provider, db=db, token=token, api_port=port,
                store_port=store_port, password=password, access=access,
                secret=secret, bucket=bucket, prefix=prefix)
            phase = "start independent loopback uvicorn"
            interpreter, child_env = python_process_invocation(env)
            backend = _spawn(
                [interpreter, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=temp / "backend.log",
            )
            _ready(base + "/api/v1/health/ready",
                   process=backend, name="backend")
            verify_empty_provider(base, token, args.provider,
                                  bucket=bucket, prefix=prefix)
            print(f"[STAGE3-H PROVIDER] Fresh isolated {args.provider} "
                  "storage confirmed", flush=True)
            phase = "create disposable project"
            project = json_request(
                base, token, "/api/v1/projects", method="POST",
                payload=json.dumps({
                    "name": "Stage 3-H disposable provider load",
                    "slug": f"stage3-h-provider-{args.seed:x}",
                }).encode())
            phase = "genuine PNG uploads, pages, samples and first-page p95"
            start_resources = read_process_resources(backend.pid)
            started = time.perf_counter()
            run_report = run_load(
                base, token, project["id"], count=args.count,
                image_mib=args.image_mib, iterations=args.iterations,
                seed=args.seed, progress=progress, annotations=args.annotations)
            wall = time.perf_counter() - started
            after = read_process_resources(backend.pid)
            delta = (after["cpu_seconds"] - start_resources["cpu_seconds"]
                     if start_resources is not None and after is not None
                     else None)
            resource_valid = bool(
                delta is not None and delta > 0 and
                after["peak_working_set_bytes"] > 0)
            is_full = (args.full and args.count >= 1000
                       and args.iterations >= 30)
            if is_full and not resource_valid:
                raise RuntimeError("CPU/RSS measurement unavailable in full NFR")
            if backend.poll() is not None:
                raise RuntimeError("Backend process exited under load")
            phase = "provider Docker resource and storage snapshots"
            storage = container_snapshot(docker, cid, args.provider)
            nfr_ok = run_report["p95_ms"] <= 2000 and (not args.annotations or run_report["annotations"]["p95_pass"])
            report = {
                **run_report,
                "stage": "3-H real provider NFR-04 first-page HTTP",
                "status": (
                    "NFR04_PASS_ON_OBSERVED_HOST" if nfr_ok
                    else "NFR04_FAIL_P95")
                if is_full else "SMOKE_PASS",
                "provider": "postgresql" if args.provider == "postgres"
                            else "s3-compatible",
                "backend_resources": {
                    "available": resource_valid,
                    "actual_uvicorn_pid": backend.pid,
                    "peak_working_set_mib": (
                        round(after["peak_working_set_bytes"] / MIB, 2)
                        if resource_valid else None),
                    "working_set_end_mib": (
                        round(after["working_set_bytes"] / MIB, 2)
                        if resource_valid else None),
                    "cpu_seconds_during_load": (
                        round(delta, 3) if resource_valid else None),
                    "wall_seconds": round(wall, 3),
                    "scope": "actual uvicorn only; Docker provider separate",
                },
                "provider_container": storage,
                "disposable_storage_confirmed": True,
                "nfr04_p95_limit_ms": 2000,
                "note": (
                    "Host hardware is not verified as 4vCPU/8GiB/SSD; "
                    "provider Docker stats are current snapshots, not peaks; "
                    "this is NFR-04 only, NOT 128MiB upload NFR-05"),
            }
            print("[STAGE3-H PROVIDER] "
                  + json.dumps(report, ensure_ascii=False), flush=True)
            passed = nfr_ok if is_full else True
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            # Redact all generated auth data and the temporary DSN.
            msg = str(exc)
            for sensitive in (token, password, access, secret, str(temp)):
                msg = msg.replace(sensitive, "[REDACTED]")
            print(f"[STAGE3-H PROVIDER FAIL] provider={args.provider} "
                  f"phase={phase}; load_phase={progress['phase']}; "
                  f"image={progress['image_index']}/{args.count}; "
                  f"uploaded={progress['uploaded']}; "
                  f"backend_returncode={None if backend is None else backend.poll()}; "
                  f"{type(exc).__name__}: {msg[:600]}",
                  file=sys.stderr, flush=True)
            if backend is not None:
                print_sanitized_backend_tail(temp / "backend.log", token, temp,
                                             extra_secrets=(password, access, secret))
        finally:
            stopped = _stop(backend)
            if cid is not None:
                try:
                    finish = pg_runner._docker(
                        docker, "stop", "--time", "5", cid, timeout=30)
                    container_stopped = finish.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    container_stopped = False
                if not container_stopped:
                    print(f"[STAGE3-H PROVIDER WARNING] Check isolated "
                          f"container cleanup: docker ps -a --filter name={name}",
                          file=sys.stderr, flush=True)
            else:
                container_stopped = True
            cleaned = stopped and clean_test_directory(temp)
            if not cleaned:
                print("[STAGE3-H PROVIDER FAIL] Own temp cleanup unconfirmed",
                      file=sys.stderr, flush=True)
    if args.report_json is not None and report is not None:
        output = args.report_json.resolve()
        if output.suffix.lower() != ".json" or not output.parent.is_dir():
            print("[STAGE3-H PROVIDER FAIL] JSON report requires existing dir",
                  file=sys.stderr)
            return 1
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)
                          + "\n", encoding="utf-8")
    if passed and stopped and cleaned and container_stopped:
        if args.annotations:
            print("STAGE4 " + args.provider.upper() + " ANNOTATED LOAD " + ("FULL" if args.full else "SMOKE") + " PASS", flush=True)
        print("STAGE 3-H "
              + ("POSTGRESQL17" if args.provider == "postgres" else "REAL SILO/S3")
              + (" 1000-ASSET NFR-04 PASSED" if args.full
                 else " ISOLATED SMOKE PASSED"), flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
