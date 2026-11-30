"""Stage 3-I: real SQLite backend TCP-abort and lost-POST-reply acceptance.

Uses only a NEW disposable SQLite database, token, loopback ports and proxy.
No Docker, working API/database, user bucket, React, Qt or CI is touched.
Run from repository root: python -m scripts.run_stage3_tcp_abort_sqlite
"""
from __future__ import annotations

import hashlib
import http.client
from concurrent.futures import ThreadPoolExecutor
import secrets
import shutil
import sys
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from random import Random
from urllib.parse import urlsplit
from uuid import uuid4

from PIL import Image

from frontend_2.app.api import assets as asset_api
from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.api.transfer import TransferControl
from scripts.run_stage3_react_e2e import (
    BACKEND, _ready, _spawn, _stop, free_port, isolated_env,
)
from scripts.stage3_h_resources import python_process_invocation


PREFIX = "idm-stage3-i-tcp-"


def require_empty_sqlite(status: dict) -> None:
    """Fail closed before sending even a single test upload."""
    if (status.get("mode") != "sql" or status.get("provider") != "sqlite"
            or status.get("state") != "ready"
            or type(status.get("records_count")) is not int
            or type(status.get("blobs_count")) is not int
            or status["records_count"] != 0 or status["blobs_count"] != 0):
        raise RuntimeError("Refusing TCP fault test on nonempty/non-SQLite backend")


def multipart(png: bytes, name: str = "tcp-fault.png") -> tuple[str, bytes]:
    boundary = "idm-" + secrets.token_hex(12)
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; '
        f'name="file"; filename="{name}"\r\n'
        'Content-Type: image/png\r\n\r\n'
    ).encode()
    return boundary, head + png + f'\r\n--{boundary}--\r\n'.encode()


def interrupt_multipart(base: str, token: str, project: str, png: bytes) -> None:
    """Cut a real POST while Content-Length promises more body than delivered."""
    parsed = urlsplit(base)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
        raise RuntimeError("TCP test requires loopback HTTP only")
    boundary, body = multipart(png)
    route = f"/api/v1/projects/{project}/assets"
    header = (
        f"POST {route} HTTP/1.1\r\n"
        f"Host: 127.0.0.1:{parsed.port}\r\n"
        f"Authorization: Bearer {token}\r\n"
        f"Content-Type: multipart/form-data; boundary={boundary}\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Connection: close\r\n\r\n"
    ).encode()
    # Includes multipart fields and half of the real image, but no closing boundary.
    cutoff = min(len(body) - 1, len(body) // 2)
    with socket.create_connection(("127.0.0.1", parsed.port), timeout=5) as sock:
        sock.sendall(header + body[:cutoff])
        sock.shutdown(socket.SHUT_RDWR)


class FaultProxy(BaseHTTPRequestHandler):
    """A test-only single-origin proxy with deterministic fault points."""

    def log_message(self, *_args) -> None:
        return

    def do_POST(self) -> None:
        srv = self.server
        if self.path != srv.upload_path or self.headers.get("Authorization") != f"Bearer {srv.token}":
            self.send_error(403)
            return
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size < 16 * 1024 * 1024:
            self.send_error(413)
            return
        payload = self.rfile.read(size)
        upstream = http.client.HTTPConnection("127.0.0.1", srv.upstream_port, timeout=25)
        try:
            upstream.request("POST", self.path, body=payload, headers={
                "Authorization": f"Bearer {srv.token}",
                "Content-Type": self.headers["Content-Type"],
            })
            response = upstream.getresponse()
            response.read()
            srv.upload_status = response.status
            srv.upload_committed.set()
        finally:
            upstream.close()
        # The backend has replied already, but the original HTTP client never sees it.
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.close_connection = True

    def do_GET(self) -> None:
        srv = self.server
        if self.path != srv.download_path or self.headers.get("Authorization") != f"Bearer {srv.token}":
            self.send_error(403)
            return
        upstream = http.client.HTTPConnection("127.0.0.1", srv.upstream_port, timeout=25)
        try:
            upstream.request("GET", self.path, headers={"Authorization": f"Bearer {srv.token}"})
            response = upstream.getresponse()
            if response.status != 200:
                raise RuntimeError("Real backend returned non-200 original")
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(srv.original_size))
            self.end_headers()
            first = response.read(min(1024, srv.original_size - 1))
            self.wfile.write(first)
            self.wfile.flush()
            srv.download_started.set()
            if srv.download_mode == "truncate":
                # Deliberately advertise full Content-Length and cut TCP after 1 KiB.
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self.close_connection = True
                return
            srv.download_release.wait(timeout=12)
            # For stalled reads, the client should cancel or time out before EOF.
            try:
                while chunk := response.read(64 * 1024):
                    self.wfile.write(chunk)
            except (OSError, ValueError):
                pass
        finally:
            upstream.close()


def start_proxy(backend_port: int, token: str, upload_path: str):
    # Never bind even an ephemeral test proxy to known interactive service ports.
    for _ in range(8):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FaultProxy)
        if server.server_port not in {8000, 5173}:
            break
        server.server_close()
    else:
        raise RuntimeError("Could not allocate a safe isolated proxy port")
    server.daemon_threads = True
    server.upstream_port = backend_port
    server.token = token
    server.upload_path = upload_path
    server.download_path = ""
    server.download_mode = "stall"
    server.original_size = 0
    server.upload_committed = threading.Event()
    server.download_started = threading.Event()
    server.download_release = threading.Event()
    server.upload_status = 0
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def check(condition: bool, explanation: str) -> None:
    if not condition:
        raise AssertionError(explanation)


def require_deduplicated_uploads(outcomes: list[dict], asset_id: str) -> None:
    """Exactly one asset/link must survive concurrent duplicate POST requests."""
    check(len(outcomes) >= 2, "Parallel dedup coverage requires >=2 uploads")
    for outcome in outcomes:
        check(isinstance(outcome, dict)
              and isinstance(outcome.get("asset"), dict)
              and outcome["asset"].get("id") == asset_id
              and outcome.get("link_created") is False,
              "Concurrent duplicate POST created another Asset or membership")


def run_case(base: str, token: str, test_dir: Path, *,
             provider: str = "sqlite", bucket: str = "", prefix: str = "") -> None:
    """One real HTTP fault case, with mandatory provider-specific empty attestation."""
    if provider not in ("sqlite", "postgres", "s3"):
        raise ValueError("Unknown isolated provider")
    client = ApiClient(base, token, timeout=20 if provider != "sqlite" else 5)
    if provider == "sqlite":
        require_empty_sqlite(client.storage_status())
    else:
        from scripts.run_stage3_h_provider_load import verify_empty_provider
        verify_empty_provider(base, token, provider, bucket=bucket, prefix=prefix)
    project = client.create_project({
        "name": "Stage3 TCP fault " + uuid4().hex[:8],
        "slug": "stage3-tcp-" + uuid4().hex[:12],
    })["id"]

    # A noncompressible but deterministic real ~3MiB PNG in our temporary folder.
    source = test_dir / "tcp-original.png"
    pixels = Random(20261201).randbytes(1024 * 1024 * 3)
    image = Image.frombytes("RGB", (1024, 1024), pixels)
    image.save(source, format="PNG")
    original = source.read_bytes()
    expected_sha = hashlib.sha256(original).hexdigest()

    interrupt_multipart(base, token, project, original)
    for _ in range(8):
        time.sleep(0.25)
        check(asset_api.list_assets(client, project_id=project)["total"] == 0,
              "Partially transmitted HTTP POST created a visible Asset")
    print("[STAGE3-I TCP] Incomplete multipart / real socket disconnect: no phantom Asset PASS",
          flush=True)

    upload_path = f"/api/v1/projects/{project}/assets"
    proxy, worker = start_proxy(urlsplit(base).port, token, upload_path)
    proxy_client = ApiClient(f"http://127.0.0.1:{proxy.server_port}", token,
                             timeout=20 if provider != "sqlite" else 5)
    try:
        try:
            asset_api.upload(proxy_client, project, [str(source)])
            raise AssertionError("Lost HTTP response unexpectedly reported a successful upload")
        except ApiError:
            pass
        check(proxy.upload_committed.wait(timeout=40) and proxy.upload_status == 201,
              "Proxy did not observe a completed upstream server commit")
        state = asset_api.list_assets(client, project_id=project)
        check(state["total"] == 1 and len(state["items"]) == 1,
              "Lost POST response caused a missing or duplicate Asset")
        asset = state["items"][0]["asset"]
        check(asset["sha256"] == expected_sha and asset["byte_size"] == len(original),
              "POST after lost reply violated SHA/byte count")
        again = asset_api.upload(client, project, [str(source)])
        check(again["asset"]["id"] == asset["id"] and not again["link_created"],
              "Retry of committed POST failed to deduplicate")
        check(asset_api.list_assets(client, project_id=project)["total"] == 1,
              "Repeat upload duplicated membership")
        print("[STAGE3-I TCP] Lost POST response after server commit: reconcilable, SHA and dedup PASS",
              flush=True)

        # Two real concurrent requests must reuse one content-addressed Asset/link.
        def duplicate_request(_index: int) -> dict:
            dedicated = ApiClient(base, token, timeout=45)
            return asset_api.upload(dedicated, project, [str(source)])
        with ThreadPoolExecutor(max_workers=2) as pool:
            duplicates = list(pool.map(duplicate_request, range(2)))
        require_deduplicated_uploads(duplicates, asset["id"])
        check(asset_api.list_assets(client, project_id=project)["total"] == 1,
              "Concurrent duplicate POSTs produced phantom catalogue entries")
        print("[STAGE3-I TCP] Two concurrent duplicate uploads: one Asset/link PASS",
              flush=True)

        # Real upstream verified GET; proxy sends only the beginning, then stalls.
        proxy.download_path = f"/api/v1/assets/{asset['id']}/file"
        proxy.original_size = len(original)
        destination = test_dir / "existing.png"
        destination.write_bytes(b"preserve this destination")
        control = TransferControl(max_seconds=15)
        failures: list[str] = []
        unexpected: list[str] = []

        def get_original():
            try:
                asset_api.download_original(
                    proxy_client, asset["id"], str(destination),
                    expected_sha, len(original), cancel=control,
                )
            except ApiError as exc:
                failures.append(exc.code)
            except Exception as exc:
                # Deliberately report type only: no temporary credential/path leak.
                unexpected.append(type(exc).__name__)

        reader = threading.Thread(target=get_original, daemon=True)
        reader.start()
        try:
            check(proxy.download_started.wait(timeout=10),
                  "Proxy did not start a real backend original stream")
            check(control.wait_until_reading_body(timeout=8),
                  "Client never reached original body read")
            time.sleep(0.06)
            started_cancel = time.monotonic()
            control.cancel()
            reader.join(timeout=3)
            elapsed = time.monotonic() - started_cancel
            check(not reader.is_alive() and failures == ["TRANSFER_CANCELLED"]
                  and not unexpected and elapsed < 3,
                  "Cancelled real backend GET did not stop correctly: "
                  f"thread_alive={reader.is_alive()} "
                  f"codes={failures!r} other_errors={unexpected!r} "
                  f"cancelled={control.cancelled} elapsed={elapsed:.3f}s")
            check(destination.read_bytes() == b"preserve this destination",
                  "Client cancellation replaced existing output")
            check(not list(test_dir.glob(".idm-asset-*.part")),
                  "Cancelled real backend GET leaked a temporary file")
        finally:
            proxy.download_release.set()
            reader.join(timeout=4)
        # Truncated Content-Length after real verified upstream GET must fail
        # without replacing an existing file or retaining a .part sibling.
        proxy.download_started.clear()
        proxy.download_mode = "truncate"
        broken = test_dir / "truncated.png"
        broken.write_bytes(b"keep existing output")
        try:
            asset_api.download_original(
                proxy_client, asset["id"], str(broken),
                expected_sha, len(original),
            )
            raise AssertionError("Short HTTP GET body incorrectly returned success")
        except ApiError:
            pass
        check(proxy.download_started.is_set(),
              "Truncated GET fault was not served by the real upstream proxy")
        check(broken.read_bytes() == b"keep existing output",
              "Truncated GET changed an existing destination")
        check(not list(test_dir.glob(".idm-asset-*.part")),
              "Truncated GET leaked a temporary file")
        print("[STAGE3-I TCP] Truncated Content-Length: file integrity/cleanup PASS",
              flush=True)

        # Stalled HTTP/1.0 response: total deadline must stop the read before
        # a much larger client socket timeout is reached.
        proxy.download_mode = "stall"
        proxy.download_started.clear()
        proxy.download_release.clear()
        timed_file = test_dir / "timed-out.png"
        deadline = TransferControl(max_seconds=4.0)
        started = time.monotonic()
        try:
            try:
                asset_api.download_original(
                    proxy_client, asset["id"], str(timed_file),
                    expected_sha, len(original), cancel=deadline,
                )
                raise AssertionError("Stalled response escaped its total deadline")
            except ApiError as exc:
                check(exc.code == "TRANSFER_TIMEOUT",
                      "Unexpected error rather than total transfer deadline")
            check(time.monotonic() - started < 9.5,
                  "Deadline was not enforced during blocking recv")
            check(not timed_file.exists()
                  and not list(test_dir.glob(".idm-asset-*.part")),
                  "Deadline left a partial download on disk")
        finally:
            proxy.download_release.set()
        print("[STAGE3-I TCP] Long socket timeout vs total HTTP deadline: PASS",
              flush=True)

        # A later normal GET must still be exact after all interrupted streams.
        downloaded = test_dir / "recovered.png"
        asset_api.download_original(client, asset["id"], str(downloaded),
                                    expected_sha, len(original))
        check(downloaded.read_bytes() == original,
              "Original cannot be recovered byte-for-byte after TCP abort")
        print("[STAGE3-I TCP] Mid-GET stalled proxy + socket abort: SHA/cleanup/retry PASS",
              flush=True)
    finally:
        proxy.download_release.set()
        proxy.shutdown()
        proxy.server_close()
        worker.join(timeout=4)


def main() -> int:
    backend = None
    backend_clean = False
    files_clean = False
    passed = False
    with tempfile.TemporaryDirectory(prefix=PREFIX, ignore_cleanup_errors=True) as folder:
        temporary = Path(folder).resolve()
        if not temporary.name.startswith(PREFIX):
            raise RuntimeError("Refusing unsafe test directory")
        port = free_port()
        token = "idm-stage3-i-tcp-" + secrets.token_urlsafe(20)
        base = f"http://127.0.0.1:{port}"
        env = isolated_env(temporary / "assets.sqlite3", token, port)
        log = temporary / "backend.log"
        try:
            exe, env = python_process_invocation(env)
            backend = _spawn(
                [exe, "-m", "uvicorn",
                 "app.main:app", "--host", "127.0.0.1", "--port", str(port),
                 "--log-level", "warning"],
                cwd=BACKEND, env=env, log=log,
            )
            _ready(base + "/api/v1/health/ready",
                   process=backend, name="isolated TCP-fault SQLite backend")
            run_case(base, token, temporary)
            passed = True
        except Exception as exc:
            # Diagnostics are sanitized before publication, including backend URLs.
            message = str(exc)
            for secret in (token, str(temporary), base):
                message = message.replace(secret, "[REDACTED]")
            print(f"[STAGE3-I TCP FAIL] {type(exc).__name__}: {message[:320]}",
                  flush=True)
        finally:
            backend_clean = _stop(backend)
            if backend_clean:
                for _ in range(12):
                    try:
                        shutil.rmtree(temporary)
                    except OSError:
                        time.sleep(0.3)
                    if not temporary.exists():
                        files_clean = True
                        break
    if passed and backend_clean and files_clean:
        print("STAGE 3-I SQLITE REAL TCP FAULT AND COMMIT RECONCILIATION PASSED",
              flush=True)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
