"""Stage 3-H NFR-05: isolated PostgreSQL 17 real 128 MiB TIFF HTTP boundary.

This is NOT the SQLite large-file test. A new, --rm PostgreSQL 17 Docker
container, random loopback port, fresh DB and a separately spawned uvicorn
are used. The runner does not touch active Compose, local DBs, or volumes.

Default 4 MiB smoke. --full explicitly creates a real 128 MiB uncompressed
RGB TIFF, POSTs it in <=1 MiB chunks, sends exactly one extra byte (HTTP 413),
checks SQL Asset/BLOB/preview/link/audit row counts did not change, downloads
the original by streaming SHA-256, and measures actual uvicorn CPU/RSS plus
a separately scoped Docker snapshot and database size.

Note: 413 verifies no mutation by a rejected upload; the independent
test_postgres_stage3_atomic_asset_rollback covers injected mid-transaction
audit failure. The PostgreSQL driver may materialise a 128MiB BLOB in RAM.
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

import run_stage3_postgres_acceptance as pg
from run_stage3_h_provider_load import (
    configure_provider_env, container_snapshot, start_container,
    verify_empty_provider,
)
from run_stage3_large_upload import (
    check_original, post_file, write_rgb_tiff,
)
from run_stage3_load import (
    MIB, PREFIX, clean_test_directory, git_sha, json_request,
    print_sanitized_backend_tail,
)
from run_stage3_react_e2e import (
    BACKEND, _ready, _spawn, _stop, free_port,
)
from stage3_h_resources import python_process_invocation, read_process_resources


# Deliberately only read-only SQL against the runner's fresh container.
COUNT_SQL = (
    "SELECT "
    "(SELECT count(*) FROM assets),"
    "(SELECT count(*) FROM asset_blobs),"
    "(SELECT count(*) FROM asset_previews),"
    "(SELECT count(*) FROM project_assets),"
    "(SELECT count(*) FROM audit_events);"
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="Explicit 128 MiB original (+1-byte 413)")
    parser.add_argument("--size-mib", type=int,
                        help="Smoke only: 1..16 MiB; --full uses 128 MiB")
    parser.add_argument("--seed", type=int, default=31337)
    parser.add_argument("--report-json", type=Path,
                        help="Optional JSON report in an existing directory")
    args = parser.parse_args(argv)
    if args.full and args.size_mib is not None:
        parser.error("--full uses exactly 128 MiB, no --size-mib")
    args.size_mib = 128 if args.full else (
        4 if args.size_mib is None else args.size_mib)
    if (not 1 <= args.size_mib <= (128 if args.full else 16)
            or args.seed < 0):
        parser.error("Invalid TIFF size/seed; 128 MiB requires --full")
    return args


def sql_counts(docker: str, cid: str) -> tuple[int, int, int, int, int]:
    """Attest no additional Asset/BLOB/preview/link/audit after HTTP 413."""
    result = pg._docker(
        docker, "exec", cid, "psql", "-X", "-U", "idm_ci",
        "-d", "idm_stage1_ci", "-A", "-t", "-c", COUNT_SQL, timeout=30)
    if result.returncode != 0:
        raise RuntimeError("Could not inspect disposable PostgreSQL row counts")
    fields = result.stdout.strip().split("|")
    if len(fields) != 5 or not all(x.isdecimal() for x in fields):
        raise RuntimeError("Unexpected PostgreSQL row-count output")
    return tuple(int(x) for x in fields)


def validate_oversize_response(status: int, payload: dict) -> None:
    code = payload.get("error", {}).get("code")
    if status != 413 or code != "IMAGE_TOO_LARGE":
        raise RuntimeError(
            f"Expected 413 IMAGE_TOO_LARGE for cap + 1 byte; "
            f"got HTTP {status} / {str(code)[:48]}"
        )


def resource_summary(start: dict | None, after_post: dict | None,
                     before_get: dict | None,
                     after_get: dict | None, *, require: bool) -> dict:
    measured = (start is not None and after_post is not None
                and before_get is not None and after_get is not None
                and after_post["cpu_seconds"] > start["cpu_seconds"]
                and after_get["peak_working_set_bytes"] > 0)
    if require and not measured:
        raise RuntimeError("Full PostgreSQL NFR-05 requires real uvicorn CPU/RSS")
    if not measured:
        return {"available": False, "scope": "uvicorn process only"}
    return {
        "available": True,
        "scope": "actual uvicorn; historical process peak, not allocated bytes",
        "baseline_working_set_mib": round(start["working_set_bytes"] / MIB, 2),
        "peak_after_post_mib":
            round(after_post["peak_working_set_bytes"] / MIB, 2),
        "peak_before_download_mib":
            round(before_get["peak_working_set_bytes"] / MIB, 2),
        "peak_after_download_mib":
            round(after_get["peak_working_set_bytes"] / MIB, 2),
        "download_added_to_lifetime_peak_mib": round(max(
            0, after_get["peak_working_set_bytes"] -
            before_get["peak_working_set_bytes"]) / MIB, 2),
        "working_set_after_download_mib":
            round(after_get["working_set_bytes"] / MIB, 2),
        "cpu_seconds_post": round(
            after_post["cpu_seconds"] - start["cpu_seconds"], 3),
        "cpu_seconds_total": round(
            after_get["cpu_seconds"] - start["cpu_seconds"], 3),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    docker = shutil.which("docker")
    if not docker:
        print("[STAGE3-H PG NFR05 FAIL] Docker CLI missing", file=sys.stderr)
        return 1
    token = "idm-stage3h-pg-nfr05-" + secrets.token_urlsafe(24)
    password = secrets.token_hex(20)
    access = "unused"
    secret = "unused"
    name = "idm-stage3-h-pg-" + uuid4().hex[:12]
    prefix = "idm/stage3h/" + uuid4().hex
    report = None
    passed = False
    backend = None
    cid = None
    phase = "preflight"
    process_stopped = False
    container_stopped = False
    temp_cleaned = False
    with tempfile.TemporaryDirectory(
        prefix=PREFIX, ignore_cleanup_errors=True
    ) as folder:
        root = Path(folder).resolve()
        original = root / "nfr05.tif"
        db = root / "not-used.sqlite3"
        try:
            # Host free disk excludes the Docker VM; state that separately.
            needed = args.size_mib * MIB * 4 + 512 * MIB
            if shutil.disk_usage(root).free < needed:
                raise RuntimeError("Insufficient host temp space for large TIFF")
            pg._ensure_docker(docker)
            phase = "generate genuine TIFF"
            digest, width, height = write_rgb_tiff(
                original, size_mib=args.size_mib, seed=args.seed)
            if original.stat().st_size != args.size_mib * MIB:
                raise RuntimeError("Not an exact-size TIFF")
            phase = "start dedicated PostgreSQL17"
            cid = start_container(
                docker, "postgres", name, password, access, secret)
            pg_port = pg._published_port(docker, cid)
            pg._await_ready(docker, cid)
            port = free_port()
            base = f"http://127.0.0.1:{port}"
            env = configure_provider_env(
                "postgres", db=db, token=token, api_port=port,
                store_port=pg_port, password=password, access=access,
                secret=secret, bucket="", prefix=prefix)
            env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)
            phase = "start isolated HTTP API"
            executable, child_env = python_process_invocation(env)
            backend = _spawn(
                [executable, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=root / "backend.log")
            _ready(base + "/api/v1/health/ready",
                   process=backend, name="backend")
            verify_empty_provider(base, token, "postgres")
            if sql_counts(docker, cid) != (0, 0, 0, 0, 0):
                raise RuntimeError("Refusing nonempty Asset SQL tables")
            project = json_request(
                base, token, "/api/v1/projects", method="POST",
                payload=json.dumps({
                    "name": "Dedicated 128MiB PostgreSQL boundary probe",
                    "slug": "stage3-h-pg-nfr05",
                }).encode())
            phase = "POST valid exact-limit TIFF"
            baseline = read_process_resources(backend.pid)
            start = time.perf_counter()
            status, payload = post_file(
                base, token, project["id"], original)
            post_seconds = time.perf_counter() - start
            if status != 201:
                raise RuntimeError(f"Expected HTTP 201 for TIFF; got {status}")
            asset = payload.get("asset", {})
            if (asset.get("sha256") != digest
                    or asset.get("byte_size") != original.stat().st_size
                    or asset.get("width") != width
                    or asset.get("height") != height
                    or not payload.get("asset_created")
                    or not payload.get("link_created")):
                raise RuntimeError("Created TIFF Asset metadata/SHA mismatch")
            created_counts = sql_counts(docker, cid)
            if created_counts[:4] != (1, 1, 1, 1):
                raise RuntimeError("Expected exactly one SQL Asset, binary, preview, link")
            after_post = read_process_resources(backend.pid)
            phase = "POST exact cap plus 1 byte"
            rejected_status, rejected = post_file(
                base, token, project["id"], original, extra=b"\x00")
            validate_oversize_response(rejected_status, rejected)
            after_reject_counts = sql_counts(docker, cid)
            if after_reject_counts != created_counts:
                raise RuntimeError("Rejected upload changed SQL Asset/audit counts")
            page = json_request(
                base, token, "/api/v1/assets?limit=50&offset=0")
            if page.get("total") != 1 or len(page.get("items", [])) != 1:
                raise RuntimeError("Rejected upload added an Asset")
            before_get = read_process_resources(backend.pid)
            phase = "stream SHA-verifying original GET"
            download_start = time.perf_counter()
            check_original(
                base, token, asset["id"], digest, original.stat().st_size)
            download_elapsed = time.perf_counter() - download_start
            after_get = read_process_resources(backend.pid)
            resources = resource_summary(
                baseline, after_post, before_get, after_get, require=args.full)
            if backend.poll() is not None:
                raise RuntimeError("Backend process exited during large file test")
            phase = "provider resource snapshot"
            store = container_snapshot(docker, cid, "postgres")
            report = {
                "stage": "3-H NFR-05 PostgreSQL17 exact TIFF boundary",
                "status": "BOUNDARY_AND_SHA_PASS" if args.full else "SMOKE_PASS",
                "git_sha": git_sha(),
                "provider": "postgresql",
                "original_bytes": original.stat().st_size,
                "sha256": digest,
                "dimensions": [width, height],
                "max_upload_bytes": args.size_mib * MIB,
                "cap_plus_one_413": True,
                "sql_rows_before_and_after_rejected_upload": list(created_counts),
                "sql_rollback_no_mutation_after_413": True,
                "note": (
                    "HTTP 413 no-mutation is separate from the independently "
                    "tested mid-transaction audit rollback; no separate "
                    "large-BLOB injected database failure was performed."),
                "original_get_sha_verified": True,
                "upload_wall_seconds": round(post_seconds, 3),
                "download_wall_seconds": round(download_elapsed, 3),
                "download_mib_per_second": round(
                    (original.stat().st_size / MIB) / download_elapsed, 2),
                "backend_resources": resources,
                "provider_container": store,
                "hardware": {
                    "os": platform.platform(),
                    "cpu_count": os.cpu_count(),
                },
            }
            print("[STAGE3-H PG NFR05] " +
                  json.dumps(report, ensure_ascii=False), flush=True)
            passed = True
        except (RuntimeError, ValueError, OSError, TypeError, KeyError,
                json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            msg = str(exc)
            for sensitive in (token, password, access, secret, str(root)):
                if sensitive:
                    msg = msg.replace(sensitive, "[REDACTED]")
            print(
                f"[STAGE3-H PG NFR05 FAIL] phase={phase}: "
                f"{type(exc).__name__}: {msg[:500]}",
                file=sys.stderr, flush=True)
        finally:
            process_stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(
                    root / "backend.log", token, root,
                    extra_secrets=(password, access, secret))
            if cid is not None:
                try:
                    ended = pg._docker(
                        docker, "stop", "--time", "10", cid, timeout=35)
                    container_stopped = ended.returncode == 0
                except (OSError, subprocess.TimeoutExpired):
                    container_stopped = False
                if not container_stopped:
                    print(
                        "[STAGE3-H PG NFR05 FAIL] Disposable PostgreSQL cleanup "
                        f"unconfirmed: docker ps -a --filter name={name}",
                        file=sys.stderr, flush=True)
            else:
                container_stopped = True
            temp_cleaned = process_stopped and clean_test_directory(root)
    if report is not None and args.report_json is not None:
        target = args.report_json.resolve()
        if target.suffix.lower() != ".json" or not target.parent.is_dir():
            print("[STAGE3-H PG NFR05 FAIL] Report needs existing .json directory",
                  file=sys.stderr)
            return 1
        target.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
    if passed and process_stopped and container_stopped and temp_cleaned:
        print("STAGE 3-H POSTGRESQL17 NFR-05 128MIB BOUNDARY AND SHA PASSED"
              if args.full
              else "STAGE 3-H POSTGRESQL17 NFR-05 SMOKE PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
