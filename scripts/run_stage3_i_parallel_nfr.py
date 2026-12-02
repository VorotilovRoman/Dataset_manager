"""Stage 3-I NFR-05: real parallel exact-size TIFF POST/GET on disposable storage.

Default: two concurrent, distinct 4 MiB originals (smoke only).
--full: two to four concurrent, distinct EXACT 128 MiB originals.
Each worker streams its own TIFF in 1 MiB pieces and independently validates
SHA/byte count after concurrent original GET. No 128 MiB in-memory bytes.

Each invocation starts a fresh loopback-only backend and disposable provider:
SQLite temp file, or --rm PostgreSQL17 / SILO container with unique bucket.
Never connects to active Compose profiles, working databases or named volumes.

This measures host-process resource usage; it does NOT emulate or certify
a 4vCPU/8GiB/SSD target or force per-container CPU/memory limits.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import threading
from pathlib import Path
from uuid import uuid4

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_stage3_postgres_acceptance as pg
import run_stage3_minio_acceptance as silo
from run_stage3_h_provider_load import (
    configure_provider_env, container_snapshot, start_container,
    verify_empty_provider,
)
from run_stage3_large_upload import check_original, post_file, write_rgb_tiff
from run_stage3_load import (
    MIB, PREFIX, clean_test_directory, git_sha, json_request,
    print_sanitized_backend_tail, verify_fresh_storage,
)
from run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port, isolated_env
from stage3_h_resources import python_process_invocation, read_process_resources

PROVIDERS = ("sqlite", "postgres", "s3")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    parser.add_argument("--full", action="store_true",
                        help="Explicit concurrent 128 MiB per file")
    parser.add_argument("--workers", type=int, default=2,
                        help="2..4 concurrent uploaders and downloaders")
    parser.add_argument("--size-mib", type=int,
                        help="Smoke only, 1..16; --full always 128")
    parser.add_argument("--report-json", type=Path,
                        help="Optional .json report in existing directory")
    args = parser.parse_args(argv)
    if args.workers not in (2, 3, 4):
        parser.error("Parallel NFR requires 2..4 real clients")
    if args.full and args.size_mib is not None:
        parser.error("--full always uses exactly 128 MiB, no override")
    args.size_mib = 128 if args.full else (4 if args.size_mib is None else args.size_mib)
    if not (1 <= args.size_mib <= (128 if args.full else 16)):
        parser.error("Smoke permits only 1..16 MiB; opt into 128 MiB with --full")
    return args


def assert_safe_target(provider: str, name: str, bucket: str, prefix: str) -> None:
    """Never allow arbitrary Docker names or existing S3 bucket/prefix."""
    import re
    if provider == "sqlite":
        if name or bucket or prefix:
            raise ValueError("SQLite must not select any Docker/S3 target")
        return
    expected = "idm-stage3-h-pg-" if provider == "postgres" else "idm-stage3-h-silo-"
    if provider not in PROVIDERS or not re.fullmatch(expected + r"[a-f0-9]{12}", name):
        raise ValueError("Refusing non-disposable provider container")
    if not re.fullmatch(r"idm/stage3h/[a-f0-9]{32}", prefix):
        raise ValueError("Refusing unsafe S3 prefix")
    if (provider == "s3" and bucket != name) or (provider == "postgres" and bucket):
        raise ValueError("Refusing non-disposable bucket")


def attest_distinct_results(results: list[dict], expected: list[tuple[str, int]],
                            *, workers: int) -> list[str]:
    """All concurrent uploads must independently commit distinct immutable Assets."""
    if len(results) != workers or len(expected) != workers:
        raise RuntimeError("Missing parallel upload result")
    ids: list[str] = []
    for result, (digest, size) in zip(results, expected):
        if result.get("status") != 201:
            raise RuntimeError("Parallel upload HTTP status not 201")
        payload = result.get("payload", {})
        asset = payload.get("asset", {})
        if not (asset.get("sha256") == digest
                and asset.get("byte_size") == size
                and payload.get("asset_created") is True
                and payload.get("link_created") is True
                and isinstance(asset.get("id"), str) and asset["id"]):
            raise RuntimeError("Parallel Asset identity/SHA/link mismatch")
        ids.append(asset["id"])
    if len(set(ids)) != workers:
        raise RuntimeError("Parallel distinct originals unexpectedly deduplicated")
    return ids


def run_parallel(base: str, token: str, project: str,
                 originals: list[Path], metadata: list[tuple[str, int]]) -> dict:
    """Barrier-synchronised real parallel HTTP POST and SHA-validating GET."""
    workers = len(originals)
    barrier = threading.Barrier(workers + 1)

    def upload_one(index: int) -> dict:
        barrier.wait(timeout=30)
        started = time.perf_counter()
        status, payload = post_file(base, token, project, originals[index])
        return {"status": status, "payload": payload,
                "elapsed_seconds": time.perf_counter() - started}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(upload_one, i) for i in range(workers)]
        barrier.wait(timeout=30)
        uploads = [job.result(timeout=240) for job in jobs]

    ids = attest_distinct_results(uploads, metadata, workers=workers)
    page = json_request(base, token, "/api/v1/assets?limit=100&offset=0")
    if page.get("total") != workers or len(page.get("items", [])) != workers:
        raise RuntimeError("Parallel catalog must contain exactly N Assets")
    observed = {item["asset"]["id"] for item in page["items"]}
    if observed != set(ids):
        raise RuntimeError("Parallel catalog has missing or phantom Asset IDs")

    download_gate = threading.Barrier(workers + 1)

    def download_one(index: int) -> float:
        download_gate.wait(timeout=30)
        started = time.perf_counter()
        check_original(base, token, ids[index], metadata[index][0],
                       metadata[index][1])
        return time.perf_counter() - started

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(download_one, i) for i in range(workers)]
        download_gate.wait(timeout=30)
        seconds_get = [job.result(timeout=240) for job in jobs]

    # Reuse existing paths only; dedup should not create a second link.
    status, duplicate = post_file(base, token, project, originals[0])
    if (status != 200 or duplicate.get("asset", {}).get("id") != ids[0]
            or duplicate.get("asset_created") is not False
            or duplicate.get("link_created") is not False):
        raise RuntimeError("Post-concurrency repeat did not preserve dedup")
    after = json_request(base, token, "/api/v1/assets?limit=100&offset=0")
    if after.get("total") != workers:
        raise RuntimeError("Parallel duplicate retry modified Asset count")

    return {
        "parallel_upload_seconds": [round(x["elapsed_seconds"], 3) for x in uploads],
        "parallel_download_seconds": [round(x, 3) for x in seconds_get],
        "all_original_sha256_verified": True,
        "all_distinct_assets_and_links": True,
        "deduplicated_retry_verified": True,
        "catalog_assets": workers,
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker") if args.provider != "sqlite" else None
    if args.provider != "sqlite" and not docker:
        print("[STAGE3-I PARALLEL FAIL] Docker CLI missing", file=sys.stderr)
        return 1

    identity = uuid4().hex[:12]
    name = (("idm-stage3-h-pg-" if args.provider == "postgres"
            else "idm-stage3-h-silo-") + identity) if args.provider != "sqlite" else ""
    bucket = name if args.provider == "s3" else ""
    prefix = "idm/stage3h/" + uuid4().hex if args.provider != "sqlite" else ""
    assert_safe_target(args.provider, name, bucket, prefix)

    token = "idm-stage3-i-parallel-" + secrets.token_urlsafe(24)
    password = secrets.token_hex(20)
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    process = None
    cid = None
    phase = "preflight"
    report = None
    passed = backend_stopped = provider_stopped = directory_cleaned = False

    with tempfile.TemporaryDirectory(prefix=PREFIX, ignore_cleanup_errors=True) as folder:
        root = Path(folder).resolve()
        log = root / "backend.log"
        try:
            required = (args.workers * args.size_mib * MIB * 4 + 512 * MIB)
            if shutil.disk_usage(root).free < required:
                raise RuntimeError("Insufficient host temp disk for parallel uploads")
            db = root / "disposable-only.sqlite3"
            store_port = 0
            if args.provider != "sqlite":
                phase = "Docker readiness"
                pg._ensure_docker(docker)
                phase = "start disposable provider"
                cid = start_container(docker, args.provider, name,
                                      password, access, secret)
                if args.provider == "postgres":
                    store_port = pg._published_port(docker, cid)
                    pg._await_ready(docker, cid)
                else:
                    store_port = silo._port(docker, cid)
                    silo._await_ready(docker, cid, store_port)

            port = free_port()
            base = f"http://127.0.0.1:{port}"
            if args.provider == "sqlite":
                env = isolated_env(db, token, port)
            else:
                env = configure_provider_env(
                    args.provider, db=db, token=token, api_port=port,
                    store_port=store_port, password=password, access=access,
                    secret=secret, bucket=bucket, prefix=prefix)
            env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)

            phase = "generate distinct valid exact-size RGB TIFF originals"
            originals = []
            metadata = []
            for i in range(args.workers):
                path = root / f"parallel-{i}.tif"
                digest, width, height = write_rgb_tiff(
                    path, size_mib=args.size_mib, seed=14137 + i)
                originals.append(path)
                metadata.append((digest, path.stat().st_size))

            phase = "start isolated loopback uvicorn"
            executable, child_env = python_process_invocation(env)
            process = _spawn(
                [executable, "-m", "uvicorn", "app.main:app", "--host",
                 "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=log)
            _ready(base + "/api/v1/health/ready", process=process,
                   name="parallel NFR backend")
            if args.provider == "sqlite":
                verify_fresh_storage(base, token, backend=process)
            else:
                verify_empty_provider(base, token, args.provider,
                                      bucket=bucket, prefix=prefix)

            project = json_request(base, token, "/api/v1/projects", method="POST",
                                   payload=json.dumps({
                                      "name": "Disposable Stage 3-I parallel NFR",
                                      "slug": "stage3-i-parallel-" + uuid4().hex[:10],
                                   }).encode())
            phase = "simultaneous distinct TIFF POST/GET and dedup reconciliation"
            before = read_process_resources(process.pid)
            start = time.perf_counter()
            details = run_parallel(base, token, project["id"], originals, metadata)
            wall = time.perf_counter() - start
            after = read_process_resources(process.pid)
            if process.poll() is not None:
                raise RuntimeError("Isolated backend exited during parallel transfer")
            measured = (before is not None and after is not None
                        and after["peak_working_set_bytes"] > 0
                        and after["cpu_seconds"] > before["cpu_seconds"])
            if args.full and not measured:
                raise RuntimeError("Full parallel NFR requires real backend RSS/CPU metrics")
            provider_snapshot = (container_snapshot(docker, cid, args.provider)
                                 if cid is not None else None)
            report = {
                "stage": "3-I parallel exact-size TIFF NFR05",
                "status": "PARALLEL_128MIB_PASS_ON_OBSERVED_HOST"
                          if args.full else "PARALLEL_SMOKE_PASS",
                "git_sha": git_sha(),
                "provider": args.provider,
                "workers": args.workers,
                "original_bytes_each": args.size_mib * MIB,
                "total_source_bytes": args.workers * args.size_mib * MIB,
                "parallel_wall_seconds": round(wall, 3),
                **details,
                "backend_resources": ({
                    "available": True, "scope": "actual uvicorn process lifetime",
                    "baseline_working_set_mib":
                        round(before["working_set_bytes"] / MIB, 2),
                    "peak_working_set_mib":
                        round(after["peak_working_set_bytes"] / MIB, 2),
                    "cpu_seconds_delta":
                        round(after["cpu_seconds"] - before["cpu_seconds"], 3),
                } if measured else {"available": False}),
                "provider_container": provider_snapshot,
                "hardware": {"os": platform.platform(),
                             "reported_logical_cpu_count": os.cpu_count()},
                "target_4vcpu_8gib_ssd_attested": False,
                "note": "Backend RSS is a process lifetime high-water mark. "
                        "Docker metrics are instantaneous, not provider peak. "
                        "No CPU affinity, 8GiB hard limit or SSD proof.",
            }
            # A successful transfer is NOT acceptance until shutdown, Docker
            # removal and owned temporary files have all been confirmed.
            passed = True
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                json.JSONDecodeError, subprocess.TimeoutExpired,
                TimeoutError, threading.BrokenBarrierError) as exc:
            sanitized = str(exc)
            for private in (token, password, access, secret, str(root)):
                if private:
                    sanitized = sanitized.replace(private, "[REDACTED]")
            print(f"[STAGE3-I PARALLEL FAIL] provider={args.provider} "
                  f"phase={phase}: {type(exc).__name__}: {sanitized[:450]}",
                  file=sys.stderr, flush=True)
        finally:
            backend_stopped = _stop(process)
            if not passed:
                print_sanitized_backend_tail(
                    log, token, root, extra_secrets=(password, access, secret))
            if cid is not None:
                try:
                    stop = pg._docker(docker, "stop", "--time", "10", cid,
                                      timeout=35)
                    provider_stopped = stop.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    provider_stopped = False
                if not provider_stopped:
                    print("[STAGE3-I PARALLEL FAIL] Inspect only own container: "
                          f"docker ps -a --filter name={name}",
                          file=sys.stderr, flush=True)
            else:
                provider_stopped = True
            directory_cleaned = backend_stopped and clean_test_directory(root)
            if not directory_cleaned:
                print("[STAGE3-I PARALLEL FAIL] Temp cleanup unconfirmed",
                      file=sys.stderr, flush=True)

    cleanup_ok = passed and backend_stopped and provider_stopped and directory_cleaned
    if cleanup_ok and report is not None:
        report["cleanup"] = {
            "backend_stopped": backend_stopped,
            "provider_stopped": provider_stopped,
            "owned_temp_cleaned": directory_cleaned,
        }
        print("[STAGE3-I PARALLEL] " + json.dumps(report, ensure_ascii=False),
              flush=True)

    if args.report_json is not None and cleanup_ok and report is not None:
        output = args.report_json.resolve()
        if output.suffix.lower() != ".json" or not output.parent.is_dir():
            print("[STAGE3-I PARALLEL FAIL] Report must be .json in existing directory",
                  file=sys.stderr)
            return 1
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")

    if cleanup_ok:
        label = ("POSTGRESQL17" if args.provider == "postgres" else
                 "SILO/S3" if args.provider == "s3" else "SQLITE")
        print("STAGE 3-I " + label + " PARALLEL "
              + ("128MIB NFR05" if args.full else "SMOKE") + " PASSED",
              flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
