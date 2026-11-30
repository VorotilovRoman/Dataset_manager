"""Isolated Stage 3-H NFR-05 large single-file upload and memory probe.

A valid *uncompressed RGB TIFF* exactly 128 MiB is produced in bounded
1 MiB chunks. Upload and download use streaming HTTP, not a 128 MiB bytes
object. A second 128 MiB + 1 byte upload must be rejected with HTTP 413.

No existing database, API, fixed port, Docker service or user image is used.
This probe MEASURES RSS; it does not silently claim a 128 MiB RSS budget.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import platform
import random
import secrets
import struct
import sys
import tempfile
import time
import shutil
from pathlib import Path
from urllib.parse import urlsplit

from run_stage3_load import (
    clean_test_directory, git_sha, json_request, print_sanitized_backend_tail,
    verify_fresh_storage, MIB,
)
from run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port, isolated_env
from stage3_h_resources import (
    python_process_invocation, read_process_resources, sqlite_file_size,
)

CHUNK = MIB
MAX_IMAGE_PIXELS = 80_000_000


def write_rgb_tiff(path: Path, *, size_mib: int, seed: int) -> tuple[str, int, int]:
    """Stream an actual decodable 8-bit RGB TIFF with an exact byte size.

    One TIFF strip holds the raw RGB pixels. Only the <6144-byte final
    alignment gap is trailing bytes; it is not counted as encoded pixels.
    """
    if not 1 <= size_mib <= 128 or seed < 0:
        raise ValueError("TIFF size must be 1..128 MiB and seed nonnegative")
    target = size_mib * MIB
    width = 2048
    num_tags = 10
    header_bytes = 8 + 2 + num_tags * 12 + 4 + 6
    height = (target - header_bytes) // (width * 3)
    raw_size = width * height * 3
    if height < 1 or width * height > MAX_IMAGE_PIXELS:
        raise ValueError("TIFF image dimensions exceed the configured pixel limit")

    def tag(number: int, dtype: int, count: int, data: int) -> bytes:
        return struct.pack("<HHII", number, dtype, count, data)

    random_source = random.Random(seed)
    with path.open("xb") as stream:
        stream.write(struct.pack("<2sHIH", b"II", 42, 8, num_tags))
        stream.write(tag(256, 4, 1, width))
        stream.write(tag(257, 4, 1, height))
        stream.write(tag(258, 3, 3, header_bytes - 6))
        stream.write(tag(259, 3, 1, 1))
        stream.write(tag(262, 3, 1, 2))
        stream.write(tag(273, 4, 1, header_bytes))
        stream.write(tag(277, 3, 1, 3))
        stream.write(tag(278, 4, 1, height))
        stream.write(tag(279, 4, 1, raw_size))
        stream.write(tag(284, 3, 1, 1))
        stream.write(struct.pack("<I", 0))
        stream.write(struct.pack("<3H", 8, 8, 8))
        if stream.tell() != header_bytes:
            raise RuntimeError("TIFF header layout mismatch")
        remaining = raw_size
        while remaining:
            chunk = random_source.randbytes(min(CHUNK, remaining))
            stream.write(chunk)
            remaining -= len(chunk)
        stream.write(b"\x00" * (target - stream.tell()))
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(CHUNK):
            checksum.update(chunk)
    if path.stat().st_size != target:
        raise RuntimeError("Invalid output TIFF byte length")
    return checksum.hexdigest(), width, height


def _connection(base: str, *, timeout: int = 300) -> http.client.HTTPConnection:
    parts = urlsplit(base)
    if (parts.scheme != "http" or parts.hostname != "127.0.0.1"
            or not parts.port or parts.path not in ("", "/")
            or parts.username or parts.password):
        raise ValueError("Large-upload runner connects exclusively to loopback")
    return http.client.HTTPConnection("127.0.0.1", parts.port, timeout=timeout)


def post_file(base: str, token: str, project_id: str, source: Path, *,
              extra: bytes = b"") -> tuple[int, dict]:
    """Single multipart file sent in bounded chunks, including edge +1 case."""
    if len(extra) > 1:
        raise ValueError("Only a one-byte boundary probe is permitted")
    boundary = "idm-" + secrets.token_hex(12)
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; '
        'name="file"; filename="boundary.tif"\r\n'
        'Content-Type: image/tiff\r\n\r\n'
    ).encode("ascii")
    tail = f"\r\n--{boundary}--\r\n".encode("ascii")
    payload_length = source.stat().st_size + len(head) + len(extra) + len(tail)
    conn = _connection(base)
    try:
        conn.putrequest("POST", f"/api/v1/projects/{project_id}/assets")
        conn.putheader("Authorization", f"Bearer {token}")
        conn.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
        conn.putheader("Content-Length", str(payload_length))
        conn.endheaders()
        conn.send(head)
        with source.open("rb") as infile:
            while chunk := infile.read(CHUNK):
                conn.send(chunk)
        if extra:
            conn.send(extra)
        conn.send(tail)
        response = conn.getresponse()
        body = response.read(128 * 1024 + 1)
        if len(body) > 128 * 1024:
            raise RuntimeError("Unexpectedly large upload response")
        parsed = json.loads(body)
        if not isinstance(parsed, dict):
            raise RuntimeError("Invalid upload JSON response")
        return response.status, parsed
    except (OSError, http.client.HTTPException, TimeoutError) as exc:
        raise RuntimeError(
            f"Isolated upload transport error: {type(exc).__name__}"
        ) from None
    finally:
        conn.close()


def check_original(base: str, token: str, asset_id: str, expected_sha: str,
                   expected_size: int) -> None:
    """Verify original byte-for-byte via stream, never materialise full body."""
    conn = _connection(base)
    digest = hashlib.sha256()
    received = 0
    try:
        conn.request("GET", f"/api/v1/assets/{asset_id}/file",
                     headers={"Authorization": f"Bearer {token}"})
        response = conn.getresponse()
        if response.status != 200 or response.getheader("X-Content-SHA256") != expected_sha:
            raise RuntimeError("Original download header/integrity failure")
        while chunk := response.read(CHUNK):
            digest.update(chunk)
            received += len(chunk)
        if digest.hexdigest() != expected_sha or received != expected_size:
            raise RuntimeError("Original stream differs from uploaded TIFF")
    finally:
        conn.close()


def args_for(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="Explicitly write and POST a genuine 128 MiB TIFF")
    parser.add_argument("--profile", action="store_true",
                        help="Opt in to a medium-size 17..127 MiB resource profile")
    parser.add_argument("--size-mib", type=int,
                        help="Smoke 1..16 MiB; with --profile, 1..127 MiB; --full is 128 MiB")
    parser.add_argument("--seed", type=int, default=31337)
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args(argv)
    if args.full and (args.size_mib is not None or args.profile):
        parser.error("--full always uses 128 MiB and cannot combine with --profile")
    if args.profile and args.size_mib is None:
        parser.error("--profile requires an explicit --size-mib")
    args.size_mib = 128 if args.full else (4 if args.size_mib is None else args.size_mib)
    if not 1 <= args.size_mib <= (128 if args.full else (127 if args.profile else 16)):
        parser.error("Invalid size: smoke <=16 MiB, --profile <=127 MiB, --full=128 MiB")
    if args.seed < 0:
        parser.error("Seed must be nonnegative")
    return args


def main(argv: list[str] | None = None) -> int:
    args = args_for(argv)
    passed = False
    report = None
    stopped = False
    cleaned = False
    with tempfile.TemporaryDirectory(
        prefix="idm-stage3-h-load-", ignore_cleanup_errors=True
    ) as folder:
        temp = Path(folder).resolve()
        db = temp / "large.sqlite3"
        src = temp / "boundary.tif"
        needed = args.size_mib * MIB * 4 + 256 * MIB
        if shutil.disk_usage(temp).free < needed:
            print("[STAGE3-H LARGE FAIL] Insufficient free disk for temporary storage",
                  file=sys.stderr, flush=True)
            return 1
        token = "idm-stage3h-" + secrets.token_urlsafe(24)
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env = isolated_env(db, token, port)
        # The negative test must exercise the active file-size cap, not the
        # global 128 MiB default when running a 4 MiB smoke. The full test
        # uses the unchanged standard 128 MiB cap.
        env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)
        backend = None
        phase = "generate exact-size TIFF"
        try:
            sha, width, height = write_rgb_tiff(
                src, size_mib=args.size_mib, seed=args.seed)
            print(f"[STAGE3-H LARGE] Generated valid {args.size_mib} MiB "
                  f"RGB TIFF ({width}x{height}), isolated temporary file",
                  flush=True)
            phase = "start isolated backend"
            interpreter, child_env = python_process_invocation(env)
            backend = _spawn(
                [interpreter, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=temp / "backend.log",
            )
            _ready(base + "/api/v1/health/ready", process=backend, name="backend")
            verify_fresh_storage(base, token, backend=backend)
            project = json_request(
                base, token, "/api/v1/projects", method="POST",
                payload=json.dumps({
                    "name": "Isolated large file acceptance",
                    "slug": f"stage3-h-large-{args.seed:x}",
                }).encode(),
            )
            phase = "exact-limit upload"
            before = read_process_resources(backend.pid)
            started = time.perf_counter()
            status, result = post_file(base, token, project["id"], src)
            elapsed = time.perf_counter() - started
            if status != 201:
                raise RuntimeError(f"Expected 201 for valid TIFF; got HTTP {status}")
            asset = result.get("asset", {})
            if (asset.get("sha256") != sha
                    or asset.get("byte_size") != src.stat().st_size
                    or asset.get("width") != width or asset.get("height") != height
                    or not result.get("asset_created") or not result.get("link_created")):
                raise RuntimeError("Large upload response metadata/SHA mismatch")
            after_upload = read_process_resources(backend.pid)
            phase = "rejected over-limit upload"
            status, failed = post_file(base, token, project["id"], src,
                                       extra=b"\x00")
            actual_code = failed.get("error", {}).get("code")
            if status != 413 or actual_code != "IMAGE_TOO_LARGE":
                # Never expose raw response, filenames, credentials or body.
                raise RuntimeError(
                    "Expected 413/IMAGE_TOO_LARGE for active cap "
                    f"{args.size_mib}MiB + 1 byte; got HTTP {status}/{actual_code}"
                )
            page = json_request(base, token, "/api/v1/assets?limit=50&offset=0")
            if page.get("total") != 1 or len(page.get("items", [])) != 1:
                raise RuntimeError("Rejected upload modified Asset catalogue")
            phase = "streamed download integrity"
            before_get = read_process_resources(backend.pid)
            check_original(base, token, asset["id"], sha, src.stat().st_size)
            after_all = read_process_resources(backend.pid)
            measured = (before is not None and after_upload is not None
                        and before_get is not None and after_all is not None
                        and after_upload["cpu_seconds"] > before["cpu_seconds"])
            if args.full and not measured:
                raise RuntimeError("CPU/RSS measurement unavailable: full gate not accepted")
            report = {
                "stage": "3-H NFR-05 SQLite large upload resource probe",
                "status": ("BOUNDARY_AND_SHA_PASS" if args.full else
                           "PROFILE_PASS" if args.profile else "SMOKE_PASS"),
                "git_sha": git_sha(), "provider": "sqlite",
                "original_bytes": src.stat().st_size, "original_sha256": sha,
                "pixel_dimensions": [width, height],
                "active_max_upload_bytes": args.size_mib * MIB,
                "oversize_by_one_byte_http_413": True,
                "dedup_catalog_total": 1,
                "download_sha256_verified": True,
                "upload_wall_seconds": round(elapsed, 3),
                "backend_resources": {
                    "available": measured,
                    "pid": backend.pid,
                    "baseline_working_set_mib": (
                        round(before["working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "peak_rss_mib_before_upload": (
                        round(before["peak_working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "peak_rss_added_during_upload_mib": (
                        round(max(0, after_upload["peak_working_set_bytes"] -
                                      before["peak_working_set_bytes"]) / MIB, 2)
                        if measured else None),
                    "working_set_after_upload_mib": (
                        round(after_upload["working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "working_set_after_download_mib": (
                        round(after_all["working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "peak_rss_mib_after_upload": (
                        round(after_upload["peak_working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "peak_rss_mib_after_download": (
                        round(after_all["peak_working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "peak_rss_mib_before_download": (
                        round(before_get["peak_working_set_bytes"] / MIB, 2)
                        if measured else None),
                    "peak_rss_added_during_download_mib": (
                        round(max(0, after_all["peak_working_set_bytes"] -
                                      before_get["peak_working_set_bytes"]) / MIB, 2)
                        if measured else None),
                    "cpu_seconds_upload": (
                        round(after_upload["cpu_seconds"] - before["cpu_seconds"], 3)
                        if measured else None),
                    "measurement_scope": "actual uvicorn process; OS peak since startup",
                },
                "sqlite_footprint_mib": round(sqlite_file_size(db) / MIB, 2),
                "hardware": {"os": platform.platform(), "cpu_count": os.cpu_count()},
            }
            print("[STAGE3-H LARGE] " + json.dumps(report), flush=True)
            passed = True
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                json.JSONDecodeError) as exc:
            print(f"[STAGE3-H LARGE FAIL] phase={phase}: "
                  f"{type(exc).__name__}: {str(exc).replace(token, '[REDACTED]')}",
                  file=sys.stderr, flush=True)
        finally:
            stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(temp / "backend.log", token, temp)
            cleaned = stopped and clean_test_directory(temp)
            if not cleaned:
                print("[STAGE3-H LARGE FAIL] Temporary process/file cleanup unconfirmed",
                      file=sys.stderr, flush=True)
    if report is not None and args.report_json is not None:
        output = args.report_json.resolve()
        if output.suffix.lower() != ".json" or not output.parent.is_dir():
            print("[STAGE3-H LARGE FAIL] Report path must be existing dir + .json",
                  file=sys.stderr)
            return 1
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if passed and stopped and cleaned:
        label = ("STAGE 3-H SQLITE 128MIB UPLOAD BOUNDARY AND INTEGRITY PASSED"
                 if args.full else
                 "STAGE 3-H SQLITE LARGE UPLOAD PROFILE PASSED"
                 if args.profile else
                 "STAGE 3-H SQLITE LARGE UPLOAD SMOKE PASSED")
        print(label, flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
