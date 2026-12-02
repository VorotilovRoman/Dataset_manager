"""Stage 3-H: real loopback TCP aborts + parallel original HTTP GETs.

Own fresh SQLite, own uvicorn, ephemeral token/port, deterministic RGB TIFF.
The default is a 4 MiB, four-client safety smoke; --full is an explicit
16 MiB, eight-client stress. No existing API, Docker, S3, .env, or DB used.
A TCP close is NOT proof of server-side ASGI cancellation; separately,
the ASGI-level cancellation tests assert file closure.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import socket
import sys
import tempfile
import time
from threading import Barrier

from run_stage3_large_upload import (
    _connection, post_file, write_rgb_tiff,
)
from run_stage3_load import (
    MIB, clean_test_directory, git_sha, json_request,
    print_sanitized_backend_tail, verify_fresh_storage,
)
from run_stage3_react_e2e import (
    BACKEND, _ready, _spawn, _stop, free_port, isolated_env,
)
from stage3_h_resources import (
    python_process_invocation, read_process_resources,
)

CHUNK = 256 * 1024


def fetch_verified(
    base: str, token: str, asset_id: str, expected_size: int,
    expected_sha: str, *, barrier: Barrier | None = None,
) -> int:
    """Independent HTTP socket, SHA-verified chunk-by-chunk; bounded RAM."""
    conn = _connection(base, timeout=90)
    try:
        if barrier is not None:
            barrier.wait(timeout=30)
        conn.request("GET", f"/api/v1/assets/{asset_id}/file",
                     headers={"Authorization": f"Bearer {token}"})
        response = conn.getresponse()
        if (response.status != 200
                or response.getheader("X-Content-SHA256") != expected_sha
                or response.getheader("Content-Length") != str(expected_size)):
            raise RuntimeError("Parallel original response headers invalid")
        digest = hashlib.sha256()
        received = 0
        while block := response.read(CHUNK):
            received += len(block)
            if received > expected_size:
                raise RuntimeError("Original response exceeds expected length")
            digest.update(block)
        if received != expected_size or digest.hexdigest() != expected_sha:
            raise RuntimeError("Parallel original SHA/length mismatch")
        return received
    finally:
        conn.close()


def abort_after_first_chunk(
    base: str, token: str, asset_id: str, expected_size: int,
    expected_sha: str,
) -> int:
    """Close a real client TCP socket after headers and a small body prefix."""
    conn = _connection(base, timeout=90)
    try:
        conn.request("GET", f"/api/v1/assets/{asset_id}/file",
                     headers={"Authorization": f"Bearer {token}"})
        response = conn.getresponse()
        if (response.status != 200
                or response.getheader("Content-Length") != str(expected_size)
                or response.getheader("X-Content-SHA256") != expected_sha):
            raise RuntimeError("Abort probe did not receive valid original headers")
        prefix = response.read(min(32 * 1024, expected_size // 4))
        if not 0 < len(prefix) < expected_size:
            raise RuntimeError("Abort probe could not read a partial original")
        # This is an actual local TCP shutdown, not a simulated ASGI send
        # exception. Whether the server observes a cancellation before
        # completing send is timing-dependent, so do not assert that here.
        if conn.sock is not None:
            try:
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        return len(prefix)
    finally:
        conn.close()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true",
                   help="Explicit 16 MiB and 8 simultaneous sockets")
    p.add_argument("--report-json", type=Path,
                   help="Optional JSON report in an existing directory")
    args = p.parse_args(argv)
    args.size_mib = 16 if args.full else 4
    args.clients = 8 if args.full else 4
    args.aborts = 6 if args.full else 3
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    passed = False
    report = None
    stopped = False
    cleaned = False
    with tempfile.TemporaryDirectory(prefix="idm-stage3-h-load-",
                                     ignore_cleanup_errors=True) as path:
        root = Path(path).resolve()
        db = root / "tcp-faults.sqlite3"
        image_path = root / "tcp-faults.tif"
        spool_dir = root / "backend-temp"
        spool_dir.mkdir()
        needed = max(512 * MIB, (args.clients + 5) * args.size_mib * MIB)
        if shutil.disk_usage(root).free < needed:
            print("[STAGE3-H TCP FAIL] Insufficient free temp disk", file=sys.stderr)
            return 1
        token = "idm-stage3h-tcp-" + secrets.token_urlsafe(24)
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env = isolated_env(db, token, port)
        env["MAX_UPLOAD_BYTES"] = str(args.size_mib * MIB)
        # Temp environment affects only the spawned backend. Keep a dedicated
        # directory so named spools can be checked after all responses finish.
        for key in ("TMP", "TEMP", "TMPDIR"):
            env[key] = str(spool_dir)
        backend = None
        phase = "generate deterministic TIFF"
        try:
            sha, _, _ = write_rgb_tiff(
                image_path, size_mib=args.size_mib, seed=31337)
            phase = "start own backend"
            python, child_env = python_process_invocation(env)
            backend = _spawn(
                [python, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=child_env, log=root / "backend.log",
            )
            _ready(base + "/api/v1/health/ready",
                   process=backend, name="backend")
            verify_fresh_storage(base, token, backend=backend)
            project = json_request(
                base, token, "/api/v1/projects", method="POST",
                payload=json.dumps({
                    "name": "Disposable TCP fault probe",
                    "slug": "stage3-h-tcp-faults",
                }).encode(),
            )
            phase = "upload original"
            status, upload = post_file(base, token, project["id"], image_path)
            asset = upload.get("asset", {})
            aid = asset.get("id")
            if (status != 201 or not aid or asset.get("sha256") != sha
                    or asset.get("byte_size") != image_path.stat().st_size):
                raise RuntimeError("Disposable original upload verification failed")
            before = read_process_resources(backend.pid)

            phase = "real TCP client aborts"
            read_prefixes = []
            for index in range(args.aborts):
                part = abort_after_first_chunk(
                    base, token, aid, image_path.stat().st_size, sha)
                read_prefixes.append(part)
                if backend.poll() is not None:
                    raise RuntimeError("Backend exited during client disconnect")
            print(f"[STAGE3-H TCP] Closed {args.aborts} real client sockets "
                  "during original GET", flush=True)

            phase = "parallel complete HTTP GETs"
            barrier = Barrier(args.clients, timeout=30)
            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=args.clients) as executor:
                futures = [
                    executor.submit(fetch_verified, base, token, aid,
                                    image_path.stat().st_size, sha,
                                    barrier=barrier)
                    for _ in range(args.clients)
                ]
                downloaded = [future.result(timeout=120) for future in futures]
            elapsed = time.perf_counter() - start
            if downloaded != [image_path.stat().st_size] * args.clients:
                raise RuntimeError("Concurrent downloads differed in length")

            phase = "verify original and backend recovery"
            final_count = fetch_verified(
                base, token, aid, image_path.stat().st_size, sha)
            page = json_request(base, token, "/api/v1/assets?limit=50&offset=0")
            if (final_count != image_path.stat().st_size
                    or page.get("total") != 1
                    or backend.poll() is not None):
                raise RuntimeError("Backend/catalog did not recover after aborts")
            # Some platforms unlink rolled TemporaryFile paths immediately;
            # this only checks residual named files, NOT leaked OS handles.
            named_entries = []
            for _ in range(10):
                named_entries = list(spool_dir.iterdir())
                if not named_entries:
                    break
                time.sleep(0.25)
            if named_entries:
                raise RuntimeError("Named temporary spool files remain after GET")
            after = read_process_resources(backend.pid)
            report = {
                "stage": "3-H SQLite real TCP abort and parallel HTTP GET",
                "status": "FULL_PASS" if args.full else "SMOKE_PASS",
                "git_sha": git_sha(),
                "provider": "sqlite",
                "original_mib": args.size_mib,
                "real_client_tcp_closes": len(read_prefixes),
                "all_aborts_read_partial_body": all(
                    0 < length < image_path.stat().st_size
                    for length in read_prefixes),
                "parallel_http_clients": args.clients,
                "parallel_sha_verified": len(downloaded),
                "recovery_get_sha_verified": True,
                "catalog_assets": page.get("total"),
                "parallel_wall_seconds": round(elapsed, 3),
                "named_temp_spools_remaining": len(named_entries),
                "backend_alive": backend.poll() is None,
                "backend_resources": {
                    "available": before is not None and after is not None,
                    "peak_working_set_mib": (
                        round(after["peak_working_set_bytes"] / MIB, 2)
                        if after is not None else None),
                },
                "hardware": {
                    "os": platform.platform(), "cpu_count": os.cpu_count(),
                },
                "note": (
                    "Live TCP close confirmed; not proof of ASGI cancellation "
                    "or absence of anonymous open OS file handles"),
            }
            print("[STAGE3-H TCP] " + json.dumps(report), flush=True)
            passed = True
        except (RuntimeError, OSError, ValueError, KeyError, TypeError,
                TimeoutError, json.JSONDecodeError) as exc:
            print("[STAGE3-H TCP FAIL] "
                  f"phase={phase}: {type(exc).__name__}: "
                  f"{str(exc).replace(token, '[REDACTED]')}",
                  file=sys.stderr, flush=True)
        finally:
            stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(root / "backend.log", token, root)
            cleaned = stopped and clean_test_directory(root)
            if not cleaned:
                print("[STAGE3-H TCP FAIL] Temp backend/files cleanup unconfirmed",
                      file=sys.stderr, flush=True)
    if report is not None and args.report_json is not None:
        target = args.report_json.resolve()
        if target.suffix.lower() != ".json" or not target.parent.is_dir():
            print("[STAGE3-H TCP FAIL] Report must be .json in existing directory",
                  file=sys.stderr)
            return 1
        target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if passed and stopped and cleaned:
        print("STAGE 3-H SQLITE REAL TCP ABORT AND PARALLEL GET PASSED",
              flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
