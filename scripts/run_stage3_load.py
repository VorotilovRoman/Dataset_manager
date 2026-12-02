"""Stage 3-H: disposable SQLite Asset load/latency gate (no working databases).

Opt-in --full writes >=1000 real 1-10 MiB PNG originals, verifies every
catalogue ID, and measures HTTP GET first 50 assets after warm-up.
The default is a five-image smoke, not an NFR certification.
No Docker, Vite, S3, existing API, working .env or fixed ports are used.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import platform
import random
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image

from stage3_h_resources import python_process_invocation, read_process_resources, sqlite_file_size
from run_stage3_react_e2e import (
    BACKEND, ROOT, _ready, _spawn, _stop, free_port, isolated_env,
)

MIB = 1024 * 1024
PREFIX = "idm-stage3-h-load-"


def percentile(values: list[float], percent: float) -> float:
    """Nearest-rank percentile, explicitly defined for reproducibility."""
    if not values or not 0 < percent <= 100:
        raise ValueError("Nonempty samples and 0 < percentile <= 100 required")
    ordered = sorted(values)
    return ordered[math.ceil(percent / 100 * len(ordered)) - 1]


def image_bytes(seed: int, index: int, size_mib: int) -> bytes:
    """Unique, reproducible, minimally compressible *real PNG* of ~size MiB."""
    if not 1 <= size_mib <= 10 or index < 0:
        raise ValueError("Image size must be 1..10 MiB; index nonnegative")
    width = 1024
    target = size_mib * MIB
    # Stay at or below 10 MiB, accounting for PNG row/zlib overhead.
    budget = target - 16384 if size_mib == 10 else target + 4096
    height = max(1, budget // (width * 3))
    rng = random.Random(f"stage3-h:{seed}:{index}")
    pixels = rng.randbytes(width * height * 3)
    with Image.frombytes("RGB", (width, height), pixels) as image:
        with io.BytesIO() as stream:
            image.save(stream, format="PNG", compress_level=0)
            payload = stream.getvalue()
    if not MIB <= len(payload) <= 10 * MIB:
        raise RuntimeError("Generated PNG is outside the required 1..10 MiB interval")
    return payload


def request(base: str, token: str, path: str, *, method: str = "GET",
            payload: bytes | None = None, content_type: str = "application/json",
            limit: int = 2 * MIB) -> tuple[int, bytes]:
    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        headers["Content-Type"] = content_type
    req = Request(base + path, data=payload, method=method, headers=headers)
    started = time.perf_counter()
    phase = "open/send/wait headers"
    try:
        with urlopen(req, timeout=120 if payload is not None else 20) as response:
            phase = "read response body"
            result = response.read(limit + 1)
            if len(result) > limit:
                raise RuntimeError("Unexpectedly large response")
            return response.status, result
    except HTTPError as exc:
        # Report status and route, never request headers, token, body or URL.
        raise RuntimeError(
            f"Isolated HTTP {exc.code} during {method} {path.split('?')[0]}"
        ) from None
    except (URLError, OSError, TimeoutError) as exc:
        reason = exc.reason if isinstance(exc, URLError) else exc
        kind = type(reason).__name__
        winerror = getattr(reason, "winerror", None)
        errno = getattr(reason, "errno", None)
        numeric = (f" WinError={winerror}" if winerror is not None else
                   f" errno={errno}" if errno is not None else "")
        raise RuntimeError(
            f"Isolated transport error: {method} {path.split('?')[0]}: "
            f"{kind}{numeric}; phase={phase}; "
            f"elapsed={time.perf_counter() - started:.3f}s"
        ) from None


def json_request(base: str, token: str, path: str, *,
                 method: str = "GET", payload: bytes | None = None,
                 content_type: str = "application/json") -> dict:
    status, raw = request(base, token, path, method=method,
                          payload=payload, content_type=content_type)
    if status not in (200, 201):
        raise RuntimeError(f"Unexpected HTTP status {status}")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise RuntimeError("Invalid HTTP JSON object")
    return parsed


def verify_fresh_storage(base: str, token: str, *, backend: subprocess.Popen) -> None:
    if backend.poll() is not None:
        raise RuntimeError("Temporary backend exited before attestation")
    status = json_request(base, token, "/api/v1/storage/status")
    if any((status.get("mode") != "sql",
            status.get("provider") != "sqlite",
            status.get("records_count") != 0,
            status.get("blobs_count") != 0)):
        raise RuntimeError("Refusing nonempty or non-SQLite storage")
    if backend.poll() is not None:
        raise RuntimeError("Temporary backend exited during attestation")


def upload_png(base: str, token: str, project: str,
               index: int, original: bytes) -> dict:
    boundary = "idm-" + secrets.token_hex(12)
    name = f"stage3-h-{index:06d}.png"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; '
            f'name="file"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n').encode()
    body = head + original + f"\r\n--{boundary}--\r\n".encode()
    return json_request(base, token, f"/api/v1/projects/{project}/assets",
                        method="POST", payload=body,
                        content_type=f"multipart/form-data; boundary={boundary}")


def measure(base: str, token: str, *, iterations: int) -> list[float]:
    path = "/api/v1/assets?" + urlencode({"limit": 50, "offset": 0, "sort": "-created_at"})
    for _ in range(5):
        warm = json_request(base, token, path)
        if not isinstance(warm.get("items"), list):
            raise RuntimeError("Invalid warm-up page")
    durations = []
    for _ in range(iterations):
        start = time.perf_counter()
        data = json_request(base, token, path)
        duration = (time.perf_counter() - start) * 1000
        if len(data.get("items", [])) == 0:
            raise RuntimeError("Measured page was empty")
        durations.append(duration)
    return durations


def validate_all_pages(base: str, token: str, uploaded: set[str]) -> None:
    found: list[str] = []
    for offset in range(0, len(uploaded), 50):
        result = json_request(base, token, "/api/v1/assets?" + urlencode({
            "limit": 50, "offset": offset, "sort": "-created_at",
        }))
        if result.get("total") != len(uploaded):
            raise RuntimeError("Catalogue total does not match uploaded count")
        found.extend(row["asset"]["id"] for row in result["items"])
    if len(found) != len(uploaded) or len(set(found)) != len(found):
        raise RuntimeError("Pagination contains missing or repeated Asset IDs")
    if set(found) != uploaded:
        raise RuntimeError("Catalogue does not match uploaded originals")


def clean_test_directory(path: Path, *, attempts: int = 12,
                         delay: float = 0.75) -> bool:
    root = Path(tempfile.gettempdir()).resolve()
    if path.resolve().parent != root or not path.name.startswith(PREFIX):
        raise ValueError("Refusing to remove a non-test directory")
    if attempts < 1:
        raise ValueError("Cleanup requires at least one attempt")
    for index in range(attempts):
        try:
            shutil.rmtree(path)
            return True
        except FileNotFoundError:
            return True
        except OSError as exc:
            import errno
            temporary = (isinstance(exc, PermissionError)
                         or getattr(exc, "winerror", None) in (5, 32)
                         or exc.errno in (errno.EACCES, errno.EPERM))
            if not temporary or index == attempts - 1:
                return False
            time.sleep(delay)
    return False



def print_sanitized_backend_tail(
    logfile: Path, token: str, temp: Path, *,
    extra_secrets: tuple[str, ...] = (),
) -> None:
    """Expose bounded, redacted backend diagnostics before deleting the temp DB."""
    try:
        with logfile.open("rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - 6000))
            tail = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return
    if not tail.strip():
        return
    # Replace the disposable DB and project locations; never print bearer tokens.
    for secret in (token, str(temp), str(ROOT), str(BACKEND), *extra_secrets):
        if secret:
            tail = tail.replace(secret, "[REDACTED]")
    # Backend tracebacks can contain local source/site-packages paths.
    import re
    tail = re.sub(r'[A-Za-z]:\\[^\s"\']+|/(?:home|tmp|mnt)/[^\s"\']+', "[PATH]", tail)
    print("[STAGE3-H] Redacted backend log tail:\n" + tail[-6000:],
          file=sys.stderr, flush=True)


def git_sha() -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True, check=False, timeout=5)
    return result.stdout.strip() if result.returncode == 0 else "unavailable"


def run_load(base: str, token: str, project: str, *, count: int,
             image_mib: int, iterations: int, seed: int,
             progress: dict | None = None, annotations: bool = False) -> dict:
    first: tuple[str, str] | None = None
    last: tuple[str, str] | None = None
    ids: set[str] = set()
    ordered_ids = []
    for index in range(count):
        if progress is not None:
            progress.update(phase="upload", image_index=index + 1)
        original = image_bytes(seed, index, image_mib)
        outcome = upload_png(base, token, project, index, original)
        asset = outcome.get("asset", {})
        sha = hashlib.sha256(original).hexdigest()
        aid = asset.get("id")
        if (not outcome.get("asset_created") or not outcome.get("link_created")
                or asset.get("sha256") != sha
                or asset.get("byte_size") != len(original) or not aid or aid in ids):
            raise RuntimeError(f"Invalid upload/dedup result at index {index}")
        ids.add(aid)
        ordered_ids.append(aid)
        if progress is not None:
            progress["uploaded"] = len(ids)
        if index == 0:
            first = (aid, sha)
        if index == count - 1:
            last = (aid, sha)
        if (index + 1) % 10 == 0 or index + 1 == count:
            print(f"[STAGE3-H] Uploaded {index + 1}/{count} genuine PNG Assets",
                  flush=True)

    if progress is not None:
        progress["phase"] = "pagination integrity"
    validate_all_pages(base, token, ids)
    if progress is not None:
        progress["phase"] = "original/preview SHA checks"
    for aid, digest in (first, last):
        status, raw = request(base, token, f"/api/v1/assets/{aid}/file",
                              limit=10 * MIB + 64 * 1024)
        if status != 200 or hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("Download differs from original SHA-256")
        status, thumb = request(base, token, f"/api/v1/assets/{aid}/thumbnail",
                                limit=4 * MIB)
        with Image.open(io.BytesIO(thumb)) as image:
            if status != 200 or image.format != "WEBP":
                raise RuntimeError("Invalid WebP preview")
    if progress is not None:
        progress["phase"] = "latency measurement"
    durations = measure(base, token, iterations=iterations)
    full = count >= 1000 and iterations >= 30 and 1 <= image_mib <= 10
    p95 = percentile(durations, 95)
    result = {
        "stage": "3-H SQLite NFR-04 catalogue HTTP",
        "status": ("NFR_PASS" if p95 <= 2000 else "NFR_FAIL") if full else "SMOKE_PASS",
        "git_sha": git_sha(), "provider": "sqlite", "assets_uploaded": count,
        "original_size_mib": image_mib, "seed": seed,
        "page_size": 50, "warmups": 5, "samples": iterations,
        "p50_ms": round(percentile(durations, 50), 3),
        "p95_ms": round(p95, 3), "max_ms": round(max(durations), 3),
        "hardware": {"os": platform.platform(), "cpu_count": os.cpu_count()},
        "pages_complete": True, "samples_sha_verified": 2,
    }
    if annotations:
        from stage4_annotation_load import exercise
        if progress is not None:
            progress["phase"] = "annotation load"
        result["annotations"] = exercise(base, token, project, ordered_ids, iterations, full=full)
        if full and not result["annotations"]["p95_pass"]:
            result["status"] = "NFR_FAIL"
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true",
                        help="Opt in to >=1000 real Assets and 30+ HTTP samples")
    parser.add_argument("--annotations", action="store_true", help="Also verify annotated project catalogue")
    parser.add_argument("--count", type=int)
    parser.add_argument("--image-mib", type=int, default=1)
    parser.add_argument("--iterations", type=int)
    parser.add_argument("--seed", type=int, default=31337)
    parser.add_argument("--report-json", type=Path,
                        help="Optional JSON report path; no CSV is created")
    result = parser.parse_args(argv)
    result.count = result.count if result.count is not None else (1000 if result.full else 5)
    result.iterations = result.iterations if result.iterations is not None else (30 if result.full else 5)
    if (not 1 <= result.image_mib <= 10
            or not 1 <= result.count <= 10000
            or not 1 <= result.iterations <= 1000
            or result.seed < 0):
        parser.error("Invalid count (1..10000), size (1..10 MiB), iterations or seed")
    if result.full and (result.count < 1000 or result.iterations < 30):
        parser.error("--full requires >=1000 Assets and >=30 measurements")
    if not result.full and (result.count > 20 or result.iterations > 20):
        parser.error("Large workload requires explicit --full")
    return result


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    passed = False
    report = None
    progress = {"phase": "startup", "image_index": 0, "uploaded": 0}
    with tempfile.TemporaryDirectory(prefix=PREFIX, ignore_cleanup_errors=True) as folder:
        temp = Path(folder).resolve()
        db = temp / "load.sqlite3"
        min_free = args.count * args.image_mib * MIB * 3 + 512 * MIB
        if shutil.disk_usage(temp).free < min_free:
            print("[STAGE3-H FAIL] Insufficient free disk for isolated SQLite load",
                  file=sys.stderr)
            return 1
        token = "idm-stage3h-" + secrets.token_urlsafe(24)
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        env = isolated_env(db, token, port)
        # Windows venv python.exe is a redirector: it launches the *actual*
        # interpreter in another PID. Start that interpreter directly with
        # __PYVENV_LAUNCHER__ to preserve venv prefix/import paths. This is
        # the same mechanism CPython multiprocessing uses on Windows.
        backend = None
        stopped = False
        cleanup = False
        try:
            interpreter, backend_env = python_process_invocation(env)
            backend = _spawn(
                [interpreter, "-m", "uvicorn", "app.main:app",
                 "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                cwd=BACKEND, env=backend_env, log=temp / "backend.log",
            )
            _ready(base + "/api/v1/health/ready", process=backend, name="backend")
            verify_fresh_storage(base, token, backend=backend)
            print("[STAGE3-H] Isolated empty SQLite confirmed", flush=True)
            progress["phase"] = "creating disposable project"
            project = json_request(base, token, "/api/v1/projects",
                                   method="POST", payload=json.dumps({
                                       "name": "Temporary Stage 3-H load",
                                       "slug": f"stage3-h-{args.seed:x}",
                                   }).encode())
            project_id = project["id"]
            # OS process peak working-set is tracked by the kernel, so
            # snapshots do not need a polling thread or extra dependency.
            before = read_process_resources(backend.pid)
            load_started = time.perf_counter()
            report = run_load(base, token, project_id, count=args.count,
                              image_mib=args.image_mib,
                              iterations=args.iterations, seed=args.seed,
                              progress=progress, annotations=args.annotations)
            load_elapsed = time.perf_counter() - load_started
            after = read_process_resources(backend.pid)
            delta_cpu = (max(0.0, after["cpu_seconds"] - before["cpu_seconds"])
                         if before is not None and after is not None else None)
            # No CPU consumed while decoding, checksumming and writing five
            # or more PNG files is an invalid sample, never a zero-RSS PASS.
            credible = (before is not None and after is not None
                        and delta_cpu is not None and delta_cpu > 0)
            report["backend_resources"] = {
                "sampling": "OS process counters of actual uvicorn interpreter",
                "available": credible,
                "process_pid": backend.pid,
                "invalid_reason": (
                    None if credible else
                    "Counters unavailable or CPU unchanged during real uploads"
                ),
                "peak_working_set_mib": (
                    round(after["peak_working_set_bytes"] / MIB, 2)
                    if credible else None
                ),
                "working_set_end_mib": (
                    round(after["working_set_bytes"] / MIB, 2)
                    if credible else None
                ),
                "cpu_seconds_during_load": (
                    round(delta_cpu, 3)
                    if credible else None
                ),
                "load_wall_seconds": round(load_elapsed, 3),
            }
            report["sqlite_file_size_mib"] = round(
                sqlite_file_size(db) / MIB, 2)
            print("[STAGE3-H] " + json.dumps(report, ensure_ascii=False), flush=True)
            passed = report["status"] != "NFR_FAIL" and (not args.annotations or not args.full or credible)
        except (RuntimeError, ValueError, OSError, KeyError, TypeError,
                json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
            # Never echo bearer token or underlying HTTP bodies.
            backend_rc = None if backend is None else backend.poll()
            print(
                f"[STAGE3-H FAIL] phase={progress['phase']}; "
                f"image={progress['image_index']}/{args.count}; "
                f"uploaded={progress['uploaded']}; backend_returncode={backend_rc}; "
                f"{type(exc).__name__}: {str(exc).replace(token, '[REDACTED]')}",
                file=sys.stderr, flush=True,
            )
        finally:
            stopped = _stop(backend)
            if not passed:
                print_sanitized_backend_tail(temp / "backend.log", token, temp)
            cleanup = stopped and clean_test_directory(temp)
            if not cleanup:
                print("[STAGE3-H FAIL] Temporary process/file cleanup unconfirmed",
                      file=sys.stderr, flush=True)
    if args.report_json is not None and report is not None:
        output = args.report_json.resolve()
        if not output.parent.is_dir() or output.suffix.lower() != ".json":
            print("[STAGE3-H FAIL] JSON report parent must exist, extension .json",
                  file=sys.stderr)
            return 1
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
    if passed and stopped and cleanup:
        if args.annotations:
            print("STAGE4 SQLITE ANNOTATED LOAD " + ("FULL" if args.full else "SMOKE") + " PASS", flush=True)
        print("STAGE 3-H SQLITE CATALOG NFR-04 PASSED" if args.full
              else "STAGE 3-H SQLITE LOAD SMOKE PASSED", flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
