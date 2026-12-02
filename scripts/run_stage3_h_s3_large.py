"""Stage 3-H NFR-05: isolated real SILO/S3 128 MiB TIFF HTTP boundary.

Uses a brand-new --rm pgsty/SILO Docker container, new bucket/prefix,
ephemeral credentials, random 127.0.0.1 ports and its own uvicorn.
Default 4 MiB smoke; --full explicitly opts into 128 MiB original, +1 byte
HTTP 413, S3 object-count attestation, SHA-verifying streamed HTTP GET,
real uvicorn CPU/peak RSS, Docker one-shot stats and store footprint.

This runner does not simulate an outage during the 128MiB transfer.
Separate real-SILO integration tests inject an EndpointConnectionError into
the S3 client while using a real server, and verify error/restart recovery;
they are NOT actual TCP outage measurements.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import run_stage3_minio_acceptance as silo
import run_stage3_postgres_acceptance as pg
from run_stage3_h_provider_load import (
    configure_provider_env, container_snapshot, start_container,
    verify_empty_provider,
)
from run_stage3_h_postgres_large import (
    resource_summary, validate_oversize_response,
)
from run_stage3_large_upload import (
    check_original, post_file, write_rgb_tiff, _connection,
)
from run_stage3_load import (
    MIB, PREFIX, clean_test_directory, git_sha, json_request,
    print_sanitized_backend_tail,
)
from run_stage3_react_e2e import (
    BACKEND, _ready, _spawn, _stop, free_port,
)
from stage3_h_resources import python_process_invocation, read_process_resources


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="Explicit true 128 MiB + one byte boundary")
    parser.add_argument("--size-mib", type=int,
                        help="Smoke size 1..16 MiB; requires --full for 128 MiB")
    parser.add_argument("--seed", type=int, default=31337)
    parser.add_argument("--report-json", type=Path,
                        help="Optional JSON report in existing directory")
    args = parser.parse_args(argv)
    if args.full and args.size_mib is not None:
        parser.error("--full always uses exactly 128MiB")
    args.size_mib = 128 if args.full else (
        4 if args.size_mib is None else args.size_mib)
    if not 1 <= args.size_mib <= (128 if args.full else 16) or args.seed < 0:
        parser.error("Invalid TIFF size or seed")
    return args


def s3_counts(base: str, token: str, bucket: str, prefix: str) -> tuple[int, int]:
    doc = json_request(base, token, "/api/v1/storage/status")
    if (doc.get("provider") != "s3-compatible" or doc.get("mode") != "s3"
            or doc.get("state") != "ready"
            or doc.get("details", {}).get("bucket") != bucket
            or doc.get("details", {}).get("prefix") != prefix):
        raise RuntimeError("Refusing non-disposable S3 storage status")
    records = doc.get("records_count")
    blobs = doc.get("blobs_count")
    if not isinstance(records, int) or not isinstance(blobs, int):
        raise RuntimeError("Malformed S3 storage object counters")
    return records, blobs


def check_preview(base: str, token: str, asset_id: str) -> int:
    """Prove preview can be served separately from immutable original."""
    conn = _connection(base, timeout=60)
    try:
        conn.request("GET", f"/api/v1/assets/{asset_id}/thumbnail",
                     headers={"Authorization": f"Bearer {token}"})
        response = conn.getresponse()
        blob = response.read(2 * MIB + 1)
        if (response.status != 200
                or not response.getheader("Content-Type", "").startswith("image/webp")
                or not 0 < len(blob) <= 2 * MIB):
            raise RuntimeError("Independent S3 WebP preview missing/oversized")
        return len(blob)
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    if not docker:
        print("[STAGE3-H S3 NFR05 FAIL] Docker CLI missing", file=sys.stderr)
        return 1
    access = "idm3_" + secrets.token_hex(8)
    secret = secrets.token_hex(24)
    token = "idm-stage3h-s3-nfr05-" + secrets.token_urlsafe(24)
    name = "idm-stage3-h-silo-" + uuid4().hex[:12]
    bucket = name
    prefix = "idm/stage3h/" + uuid4().hex
    report = None
    backend = None
    cid = None
    phase = "preflight"
    passed = False
    backend_stopped = False
    docker_stopped = False
    temp_cleaned = False
    with tempfile.TemporaryDirectory(
        prefix=PREFIX, ignore_cleanup_errors=True
    ) as folder:
        root = Path(folder).resolve()
        image = root / "silo-nfr05.tif"
        unused_db = root / "must-not-exist.sqlite3"
        try:
            if shutil.disk_usage(root).free < args.size_mib * MIB * 4 + 512 * MIB:
                raise RuntimeError("Insufficient host temp disk")
            pg._ensure_docker(docker)
            phase = "generate exact-size genuine RGB TIFF"
            sha, width, height = write_rgb_tiff(
                image, size_mib=args.size_mib, seed=args.seed)
            phase = "start isolated SILO/MinIO Docker"
            cid = start_container(
                docker, "s3", name, "unused", access, secret)
            service_port = silo._port(docker, cid)
            silo._await_ready(docker, cid, service_port)
            backend_port = free_port()
            base = f"http://127.0.0.1:{backend_port}"
            env = configure_provider_env(
                "s3", db=unused_db, token=token, api_port=backend_port,
                store_port=service_port, password="unused",
                access=access, secret=secret,
                bucket=bucket, prefix=prefix)
            env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)
            phase = "start isolated Uvicorn"
            interpreter, child_env = python_process_invocation(env)
            backend = _spawn(
                [interpreter, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(backend_port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=root / "backend.log")
            _ready(base + "/api/v1/health/ready",
                   process=backend, name="backend")
            verify_empty_provider(
                base, token, "s3", bucket=bucket, prefix=prefix)
            project = json_request(
                base, token, "/api/v1/projects", method="POST",
                payload=json.dumps({
                    "name": "SILO/S3 128MiB boundary experiment",
                    "slug": "stage3-h-silo-nfr05",
                }).encode())
            phase = "valid boundary TIFF upload"
            before = read_process_resources(backend.pid)
            started = time.perf_counter()
            status, result = post_file(base, token, project["id"], image)
            upload_elapsed = time.perf_counter() - started
            if status != 201:
                raise RuntimeError(f"Expected 201 for valid S3 TIFF, got {status}")
            asset = result.get("asset", {})
            if (asset.get("sha256") != sha
                    or asset.get("byte_size") != image.stat().st_size
                    or asset.get("width") != width
                    or asset.get("height") != height
                    or not result.get("asset_created")
                    or not result.get("link_created")):
                raise RuntimeError("S3 TIFF metadata or SHA mismatch")
            after_post = read_process_resources(backend.pid)
            phase = "verify separate WebP thumbnail"
            preview_size = check_preview(base, token, asset["id"])
            before_rejected = s3_counts(base, token, bucket, prefix)
            if before_rejected[0] < 1 or before_rejected[1] < 2:
                raise RuntimeError("Expected S3 asset record and original/preview blobs")
            phase = "reject 128MiB plus one byte"
            status, rejected = post_file(
                base, token, project["id"], image, extra=b"\x00")
            validate_oversize_response(status, rejected)
            after_rejected = s3_counts(base, token, bucket, prefix)
            if after_rejected != before_rejected:
                raise RuntimeError("Rejected S3 upload left extra records/blobs")
            page = json_request(base, token, "/api/v1/assets?limit=50&offset=0")
            if page.get("total") != 1 or len(page.get("items", [])) != 1:
                raise RuntimeError("Rejected S3 upload modified catalogue")
            phase = "streaming original SHA and size GET"
            before_get = read_process_resources(backend.pid)
            download_start = time.perf_counter()
            check_original(
                base, token, asset["id"], sha, image.stat().st_size)
            download_elapsed = time.perf_counter() - download_start
            after_get = read_process_resources(backend.pid)
            metrics = resource_summary(
                before, after_post, before_get, after_get, require=args.full)
            if backend.poll() is not None:
                raise RuntimeError("Backend exited during S3 128MiB test")
            phase = "one-shot Docker snapshot and report"
            provider = container_snapshot(docker, cid, "s3")
            report = {
                "stage": "3-H real SILO/S3 NFR-05 TIFF 128MiB",
                "status": "BOUNDARY_AND_SHA_PASS" if args.full else "SMOKE_PASS",
                "git_sha": git_sha(), "provider": "s3-compatible",
                "original_bytes": image.stat().st_size,
                "sha256": sha, "dimensions": [width, height],
                "max_upload_bytes": args.size_mib * MIB,
                "cap_plus_one_http_413": True,
                "s3_records_and_blobs_after_upload": list(before_rejected),
                "s3_no_extra_objects_after_413": True,
                "preview_webp_bytes": preview_size,
                "download_sha256_verified": True,
                "upload_wall_seconds": round(upload_elapsed, 3),
                "download_wall_seconds": round(download_elapsed, 3),
                "download_mib_per_second": round(
                    (image.stat().st_size / MIB) / download_elapsed, 2),
                "backend_resources": metrics,
                "provider_container": provider,
                "hardware": {
                    "os": platform.platform(), "cpu_count": os.cpu_count(),
                },
                "note": (
                    "Actual S3 transport errors and restart/replay belong to "
                    "separate live SILO integration fault-injection tests. "
                    "This exact boundary runner does not interrupt its 128MiB "
                    "S3 PUT or GET. Docker stats are current, not peak; "
                    "target 4vCPU/8GiB/SSD hardware not attested."),
            }
            print("[STAGE3-H S3 NFR05] " +
                  json.dumps(report, ensure_ascii=False), flush=True)
            passed = True
        except (RuntimeError, ValueError, OSError, TypeError, KeyError,
                json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            msg = str(exc)
            for sensitive in (token, access, secret, str(root)):
                if sensitive:
                    msg = msg.replace(sensitive, "[REDACTED]")
            print(
                f"[STAGE3-H S3 NFR05 FAIL] phase={phase}: "
                f"{type(exc).__name__}: {msg[:500]}",
                file=sys.stderr, flush=True)
        finally:
            backend_stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(
                    root / "backend.log", token, root,
                    extra_secrets=(access, secret))
            if cid is not None:
                try:
                    stopped = pg._docker(
                        docker, "stop", "--time", "10", cid, timeout=35)
                    docker_stopped = stopped.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    docker_stopped = False
                if not docker_stopped:
                    print(
                        "[STAGE3-H S3 NFR05 FAIL] Check disposable container "
                        f"cleanup: docker ps -a --filter name={name}",
                        file=sys.stderr, flush=True)
            else:
                docker_stopped = True
            temp_cleaned = backend_stopped and clean_test_directory(root)
    if args.report_json is not None and report is not None:
        output = args.report_json.resolve()
        if output.suffix.lower() != ".json" or not output.parent.is_dir():
            print("[STAGE3-H S3 NFR05 FAIL] Report requires existing .json parent",
                  file=sys.stderr)
            return 1
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    if passed and backend_stopped and docker_stopped and temp_cleaned:
        print(
            "STAGE 3-H REAL SILO/S3 NFR-05 128MIB BOUNDARY AND SHA PASSED"
            if args.full else "STAGE 3-H REAL SILO/S3 NFR-05 SMOKE PASSED",
            flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
