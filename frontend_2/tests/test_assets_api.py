"""Stage 3-G: real HTTP fixtures for the PySide6 Asset transport.

No SQL/Qt/S3/external service. Multipart bytes and original SHA are checked.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import socket
import tempfile
import time
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

from PIL import Image

from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.api import assets as api
from frontend_2.app.api.transfer import TransferControl

TOKEN = "stage3-unit-token-not-secret"
PROJECT = "22222222-2222-4222-8222-222222222222"
ASSET = "33333333-3333-4333-8333-333333333333"


def png() -> bytes:
    with Image.new("RGB", (12, 9), (55, 101, 201)) as image, BytesIO() as stream:
        image.save(stream, format="PNG")
        return stream.getvalue()


def webp() -> bytes:
    with Image.new("RGB", (12, 9), (55, 101, 201)) as image, BytesIO() as stream:
        image.save(stream, format="WEBP")
        return stream.getvalue()


class AssetHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._serve()

    def do_POST(self):
        self._serve()

    def _send(self, code, content, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _serve(self):
        url = urlsplit(self.path)
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self._send(401, json.dumps({
                "error": {"code": "HTTP_401", "message": "Invalid token"},
            }).encode(), "application/json")
        if url.path == "/api/v1/assets":
            self.server.calls.append(("list", self.path))
            self._send(200, json.dumps({
                "items": [{"asset": self.server.asset, "project_id": None,
                           "display_name": None, "added_at": None}],
                "limit": 20, "offset": 0, "total": 1,
            }).encode(), "application/json")
        elif url.path.endswith("/thumbnail"):
            self._send(200, self.server.preview, "image/webp")
        elif url.path.endswith("/file"):
            self.server.get_connections.append(self.headers.get("Connection", ""))
            content = self.server.source
            if self.server.hold_get_headers:
                self.server.get_headers_requested.set()
                self.server.get_headers_release.wait(timeout=8)
                try:
                    self._send(200, content, "image/png")
                except (OSError, ValueError):
                    pass
                return
            if self.server.drip_download:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                for index in range(len(content)):
                    try:
                        self.wfile.write(content[index:index + 1])
                        self.wfile.flush()
                    except (OSError, ValueError):
                        break
                    time.sleep(0.06)
                return
            if self.server.block_download:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content[:1])
                self.wfile.flush()
                self.server.download_started.set()
                self.server.download_release.wait(timeout=8)
                try:
                    self.wfile.write(content[1:])
                except (OSError, ValueError):
                    pass
                return
            self._send(200, content, "image/png")
        elif url.path.endswith("/assets") and self.command == "POST":
            if self.server.block_upload:
                self.rfile.read(1)
                self.server.upload_started.set()
                self.server.upload_release.wait(timeout=8)
                try:
                    self._send(503, b'{"error":{"code":"BUSY","message":"test only"}}',
                               "application/json")
                except (OSError, ValueError):
                    pass
                return
            data = self.rfile.read(int(self.headers["Content-Length"]))
            self.server.calls.append(("upload", self.path, data))
            fields = {
                "asset": self.server.asset, "project_id": PROJECT,
                "asset_created": True, "link_created": True,
            }
            self._send(201, json.dumps(fields).encode(), "application/json")
        elif url.path.endswith("/assets/batch") and self.command == "POST":
            data = self.rfile.read(int(self.headers["Content-Length"]))
            self.server.calls.append(("batch", self.path, data))
            self._send(200, json.dumps({
                "items": [{"index": 0, "status": "created",
                           "asset": self.server.asset}],
                "total": 1, "success": 1, "failed": 0,
            }).encode(), "application/json")
        else:
            self._send(404, json.dumps({
                "error": {"code": "HTTP_404", "message": "Not found"},
            }).encode(), "application/json")

    def log_message(self, *_):
        pass


@contextmanager
def asset_server(*, http11: bool = False):
    handler = type("LocalAssetHandler", (AssetHandler,),
                   {"protocol_version": "HTTP/1.1"} if http11 else {})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    server.block_download = False
    server.drip_download = False
    server.hold_get_headers = False
    server.get_headers_requested = Event()
    server.get_headers_release = Event()
    server.block_upload = False
    server.download_started = Event()
    server.upload_started = Event()
    server.download_release = Event()
    server.upload_release = Event()
    server.source = png()
    server.preview = webp()
    server.calls = []
    server.get_connections = []
    server.asset = {
        "id": ASSET, "original_filename": "плата.png",
        "sha256": hashlib.sha256(server.source).hexdigest(),
        "byte_size": len(server.source), "width": 12, "height": 9,
        "mime_type": "image/png", "bit_depth": 8,
    }
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", server
    finally:
        server.download_release.set()
        server.get_headers_release.set()
        server.upload_release.set()
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


class AssetApiTests(unittest.TestCase):
    def test_page_utf8_filter_and_protected_thumbnail(self):
        with asset_server() as (url, server):
            client = ApiClient(url, TOKEN)
            page = api.list_assets(client, q="ПЛАТА")
            self.assertEqual(page["total"], 1)
            self.assertTrue(any("q=%D0%9F%D0%9B" in x[1] for x in server.calls))
            self.assertEqual(api.preview(client, ASSET), server.preview)
            with self.assertRaises(ApiError) as exc:
                api.preview(ApiClient(url, "wrong-token"), ASSET)
            self.assertEqual(exc.exception.status, 401)
            with self.assertRaises(ApiError):
                api.preview(client, "not-a-uuid")

    def test_stream_original_integrity_and_no_partial_file(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            client = ApiClient(url, TOKEN)
            target = Path(tmp) / "снимок.png"
            result = api.download_original(client, ASSET, str(target),
                                           server.asset["sha256"], len(server.source))
            self.assertEqual(target.read_bytes(), server.source)
            self.assertEqual(result["bytes"], len(server.source))
            target.unlink()
            with self.assertRaises(ApiError):
                api.download_original(client, ASSET, str(target), "f" * 64,
                                      len(server.source))
            self.assertFalse(target.exists())
            self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))

    def test_stream_single_and_multiple_multipart_utf8_filename(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            client = ApiClient(url, TOKEN)
            image_file = Path(tmp) / "плата.png"
            image_file.write_bytes(server.source)
            single = api.upload(client, PROJECT, [str(image_file)])
            self.assertEqual(single["asset"]["id"], ASSET)
            request_body = server.calls[-1][2]
            self.assertIn("плата.png".encode(), request_body)
            self.assertIn(server.source, request_body)
            second = Path(tmp) / "duplicate.png"
            second.write_bytes(server.source)
            batch = api.upload(client, PROJECT, [str(image_file), str(second)])
            self.assertIn("items", batch)
            self.assertEqual(server.calls[-1][0], "batch")
            self.assertIn(b'name="files"', server.calls[-1][2])

    def test_optional_asset_filters_are_omitted_unless_selected(self):
        """A blank MIME is not equivalent to no MIME on the real backend."""
        with asset_server() as (url, server):
            client = ApiClient(url, TOKEN)
            empty = api.list_assets(client)
            self.assertEqual(empty["total"], 1)
            query = server.calls[-1][1]
            self.assertNotIn("mime_type=", query)
            self.assertNotIn("q=", query)
            self.assertIn("limit=20", query)

            selected = api.list_assets(
                client, q="ПЛАТА", mime_type="image/png",
            )
            self.assertEqual(selected["total"], 1)
            query = server.calls[-1][1]
            self.assertIn("mime_type=image%2Fpng", query)
            self.assertIn("q=%D0%9F%D0%9B", query)

    def test_transfer_deadline_and_cancel_have_distinct_codes(self):
        timed = TransferControl(max_seconds=0)
        with self.assertRaises(ApiError) as cm:
            timed.check()
        self.assertEqual(cm.exception.code, "TRANSFER_TIMEOUT")
        stopped = TransferControl()
        stopped.cancel()
        with self.assertRaises(ApiError) as cm:
            stopped.check()
        self.assertEqual(cm.exception.code, "TRANSFER_CANCELLED")

    def test_cancel_during_real_delayed_http_download_preserves_destination(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_download = True
            dest = Path(tmp) / "existing.png"
            dest.write_bytes(b"keep existing file")
            control = TransferControl()
            failures = []
            def operation():
                try:
                    api.download_original(ApiClient(url, TOKEN, timeout=2), ASSET,
                                          str(dest), server.asset["sha256"],
                                          len(server.source), cancel=control)
                except ApiError as exc:
                    failures.append(exc.code)
            worker = Thread(target=operation, daemon=True)
            worker.start()
            try:
                self.assertTrue(server.download_started.wait(timeout=4))
                control.cancel()
                worker.join(timeout=5)
                self.assertFalse(worker.is_alive(), "Cancelled HTTP GET still blocking")
                self.assertEqual(failures, ["TRANSFER_CANCELLED"])
                self.assertEqual(dest.read_bytes(), b"keep existing file")
                self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))
            finally:
                server.download_release.set()
                worker.join(timeout=4)

    def test_timeout_during_real_delayed_http_download_removes_partial(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_download = True
            dest = Path(tmp) / "timed-out.png"
            try:
                with self.assertRaises(ApiError) as cm:
                    api.download_original(ApiClient(url, TOKEN, timeout=0.2), ASSET,
                                          str(dest), server.asset["sha256"],
                                          len(server.source))
                self.assertEqual(cm.exception.code, "TRANSFER_TIMEOUT")
                self.assertFalse(dest.exists())
                self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))
            finally:
                server.download_release.set()

    def test_cancel_during_real_delayed_http_upload(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_upload = True
            source = Path(tmp) / "upload.png"
            source.write_bytes(server.source)
            control = TransferControl()
            failures = []
            def operation():
                try:
                    api.upload(ApiClient(url, TOKEN, timeout=2), PROJECT,
                               [str(source)], cancel=control)
                except ApiError as exc:
                    failures.append(exc.code)
            worker = Thread(target=operation, daemon=True)
            worker.start()
            try:
                self.assertTrue(server.upload_started.wait(timeout=4))
                control.cancel()
                worker.join(timeout=5)
                self.assertFalse(worker.is_alive(), "Cancelled HTTP POST still blocking")
                self.assertEqual(failures, ["TRANSFER_CANCELLED"])
            finally:
                server.upload_release.set()
                worker.join(timeout=4)

    def test_reading_body_signal_only_after_transport_entered_consume_phase(self):
        control = TransferControl(max_seconds=5)
        self.assertFalse(control.wait_until_reading_body(0))
        control.mark_reading_body()
        self.assertTrue(control.wait_until_reading_body(0))
        control.cancel()
        with self.assertRaises(ApiError) as cm:
            control.mark_reading_body()
        self.assertEqual(cm.exception.code, "TRANSFER_CANCELLED")

    def test_large_original_read1_streams_full_sha_and_atomic_destination(self):
        """Exercise multi-chunk Content-Length responses with read1(), not read()."""
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.source = b"binary-original-" * (2 * api.CHUNK // 16 + 47)
            server.asset["sha256"] = hashlib.sha256(server.source).hexdigest()
            dest = Path(tmp) / "large.png"
            dest.write_bytes(b"previous version")
            result = api.download_original(
                ApiClient(url, TOKEN, timeout=5),
                ASSET, str(dest), server.asset["sha256"], len(server.source),
            )
            self.assertEqual(result["bytes"], len(server.source))
            self.assertEqual(dest.read_bytes(), server.source)
            self.assertEqual(list(Path(tmp).glob(".idm-asset-*.part")), [])

    def test_select_poll_cancelled_without_stalled_recv(self):
        """Socket readability wait must notice explicit Cancel within a poll."""
        sock, peer = socket.socketpair()
        connection = http.client.HTTPConnection("127.0.0.1")
        connection.sock = sock
        control = TransferControl(max_seconds=25)
        errors = []
        started = Event()

        def operation():
            started.set()
            try:
                control.wait_for_body_data()
            except ApiError as exc:
                errors.append(exc.code)

        try:
            control.bind(connection)
            control.track_socket(connection)
            worker = Thread(target=operation, daemon=True)
            worker.start()
            self.assertTrue(started.wait(timeout=1))
            time.sleep(0.05)
            control.cancel()
            worker.join(timeout=1.5)
            self.assertFalse(worker.is_alive(), "Windows select poll ignored cancellation")
            self.assertEqual(errors, ["TRANSFER_CANCELLED"])
        finally:
            control.cancel()
            control.release(connection)
            peer.close()
            connection.close()

    def test_select_poll_responds_to_socket_readability(self):
        sock, peer = socket.socketpair()
        connection = http.client.HTTPConnection("127.0.0.1")
        connection.sock = sock
        control = TransferControl(max_seconds=5)
        try:
            control.bind(connection)
            control.track_socket(connection)
            peer.sendall(b"one byte")
            control.wait_for_body_data()
            self.assertFalse(control.cancelled)
            self.assertEqual(sock.recv(8), b"one byte")
        finally:
            control.cancel()
            control.release(connection)
            peer.close()
            connection.close()

    def test_select_poll_enforces_idle_timeout_before_long_total_deadline(self):
        sock, peer = socket.socketpair()
        connection = http.client.HTTPConnection("127.0.0.1")
        connection.sock = sock
        control = TransferControl(max_seconds=30)
        try:
            control.bind(connection)
            control.track_socket(connection)
            started = time.monotonic()
            with self.assertRaises(ApiError) as failure:
                control.wait_for_body_data(idle_seconds=0.2)
            self.assertEqual(failure.exception.code, "TRANSFER_TIMEOUT")
            self.assertLess(time.monotonic() - started, 1.5)
            self.assertTrue(control.cancelled)
        finally:
            control.cancel()
            control.release(connection)
            peer.close()
            connection.close()

    def test_http11_original_connection_close_multi_megabyte_integrity(self):
        """Buffered HTTP/1.1 body must drain after peer closes the response."""
        with asset_server(http11=True) as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.source = b"HTTP11 original" * (2 * api.CHUNK // 15 + 25)
            server.asset["sha256"] = hashlib.sha256(server.source).hexdigest()
            target = Path(tmp) / "http11.png"
            result = api.download_original(
                ApiClient(url, TOKEN, timeout=10), ASSET, str(target),
                server.asset["sha256"], len(server.source),
            )
            self.assertEqual(result["bytes"], len(server.source))
            self.assertEqual(target.read_bytes(), server.source)
            self.assertEqual(server.get_connections, ["close"])

    def test_cancel_get_before_response_headers_is_bounded(self):
        with asset_server(http11=True) as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.hold_get_headers = True
            destination = Path(tmp) / "previous.png"
            destination.write_bytes(b"protected")
            control = TransferControl(max_seconds=40)
            failures = []

            def operation():
                try:
                    api.download_original(
                        ApiClient(url, TOKEN, timeout=25), ASSET,
                        str(destination), server.asset["sha256"],
                        len(server.source), cancel=control,
                    )
                except ApiError as exc:
                    failures.append(exc.code)

            thread = Thread(target=operation, daemon=True)
            thread.start()
            try:
                self.assertTrue(server.get_headers_requested.wait(timeout=3))
                control.cancel()
                thread.join(timeout=2)
                self.assertFalse(thread.is_alive(), "GET status/header wait ignored cancel")
                self.assertEqual(failures, ["TRANSFER_CANCELLED"])
                self.assertEqual(destination.read_bytes(), b"protected")
                self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))
            finally:
                server.get_headers_release.set()
                thread.join(timeout=3)

    def test_get_before_headers_honors_absolute_deadline(self):
        with asset_server(http11=True) as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.hold_get_headers = True
            destination = Path(tmp) / "timedout.png"
            control = TransferControl(max_seconds=0.45)
            started = time.monotonic()
            try:
                with self.assertRaises(ApiError) as exc:
                    api.download_original(
                        ApiClient(url, TOKEN, timeout=25), ASSET,
                        str(destination), server.asset["sha256"],
                        len(server.source), cancel=control,
                    )
                self.assertEqual(exc.exception.code, "TRANSFER_TIMEOUT")
                self.assertLess(time.monotonic() - started, 2.5)
                self.assertFalse(destination.exists())
                self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))
            finally:
                server.get_headers_release.set()

    def test_server_content_length_mismatch_preserves_previous_file(self):
        with asset_server(http11=True) as (url, server), tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "important-existing.png"
            dest.write_bytes(b"original must survive")
            # Valid SHA and actual source, but catalogue byte count is stale.
            with self.assertRaises(ApiError) as failure:
                api.download_original(
                    ApiClient(url, TOKEN, timeout=5), ASSET,
                    str(dest), server.asset["sha256"], len(server.source) + 1,
                )
            self.assertIn("Длина HTTP", str(failure.exception))
            self.assertEqual(dest.read_bytes(), b"original must survive")
            self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))

    def test_http11_stalled_body_cancel_without_socket_timeout(self):
        with asset_server(http11=True) as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_download = True
            server.source = b"content" * (2 * api.CHUNK // 7 + 29)
            server.asset["sha256"] = hashlib.sha256(server.source).hexdigest()
            target = Path(tmp) / "protected.png"
            target.write_bytes(b"preserve original")
            control = TransferControl(max_seconds=35)
            errors = []

            def operation():
                try:
                    api.download_original(
                        ApiClient(url, TOKEN, timeout=25), ASSET,
                        str(target), server.asset["sha256"], len(server.source),
                        cancel=control,
                    )
                except ApiError as exc:
                    errors.append(exc.code)

            worker = Thread(target=operation, daemon=True)
            worker.start()
            try:
                self.assertTrue(server.download_started.wait(timeout=3))
                self.assertTrue(control.wait_until_reading_body(timeout=3))
                control.cancel()
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive(), "HTTP/1.1 body ignored cancellation")
                self.assertEqual(errors, ["TRANSFER_CANCELLED"])
                self.assertEqual(target.read_bytes(), b"preserve original")
                self.assertFalse(list(Path(tmp).glob(".idm-asset-*.part")))
                self.assertEqual(server.get_connections, ["close"])
            finally:
                server.download_release.set()
                worker.join(timeout=3)

    def test_cancel_stalled_http10_original_without_waiting_for_socket_timeout(self):
        """Regression: getresponse() detaches HTTP/1.0 socket before body read.

        A 25s client socket timeout must NOT be the mechanism that unblocks
        a cancelled 1MiB read. The cancellation must shut down the held FD.
        """
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_download = True
            server.source = b"partial-" * (2 * api.CHUNK // 8 + 79)
            server.asset["sha256"] = hashlib.sha256(server.source).hexdigest()
            dest = Path(tmp) / "protected.png"
            dest.write_bytes(b"original contents")
            control = TransferControl(max_seconds=60)
            failures = []
            def operation():
                try:
                    api.download_original(
                        ApiClient(url, TOKEN, timeout=25), ASSET,
                        str(dest), server.asset["sha256"],
                        len(server.source), cancel=control,
                    )
                except ApiError as exc:
                    failures.append(exc.code)
            worker = Thread(target=operation, daemon=True)
            worker.start()
            try:
                self.assertTrue(server.download_started.wait(timeout=3))
                self.assertTrue(control.wait_until_reading_body(timeout=3))
                # Cancellation must interrupt the body reader, not race GET setup.
                time.sleep(0.05)
                started = time.monotonic()
                control.cancel()
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive(), "HTTP/1.0 read ignored immediate cancel")
                self.assertLess(time.monotonic() - started, 2)
                self.assertEqual(failures, ["TRANSFER_CANCELLED"])
                self.assertEqual(dest.read_bytes(), b"original contents")
                self.assertEqual(list(Path(tmp).glob(".idm-asset-*.part")), [])
            finally:
                server.download_release.set()
                worker.join(timeout=3)

    def test_total_deadline_interrupts_stalled_http10_body_without_long_client_timeout(self):
        """Deadline applies to recv blocking mid-body, not just chunk boundaries."""
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_download = True
            dest = Path(tmp) / "deadline.png"
            control = TransferControl(max_seconds=0.45)
            try:
                started = time.monotonic()
                with self.assertRaises(ApiError) as cm:
                    api.download_original(
                        ApiClient(url, TOKEN, timeout=25), ASSET,
                        str(dest), server.asset["sha256"],
                        len(server.source), cancel=control,
                    )
                self.assertEqual(cm.exception.code, "TRANSFER_TIMEOUT")
                self.assertLess(time.monotonic() - started, 3)
                self.assertFalse(dest.exists())
                self.assertEqual(list(Path(tmp).glob(".idm-asset-*.part")), [])
            finally:
                server.download_release.set()

    def test_watchdog_enforces_absolute_deadline_on_slow_drip_http10(self):
        """Frequent 1-byte reads defeat naive per-socket timeout resetting."""
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.drip_download = True
            dest = Path(tmp) / "drip.png"
            dest.write_bytes(b"protected")
            control = TransferControl(max_seconds=0.40)
            started = time.monotonic()
            with self.assertRaises(ApiError) as cm:
                api.download_original(
                    ApiClient(url, TOKEN, timeout=25), ASSET,
                    str(dest), server.asset["sha256"],
                    len(server.source), cancel=control,
                )
            self.assertEqual(cm.exception.code, "TRANSFER_TIMEOUT")
            self.assertLess(time.monotonic() - started, 2.5)
            self.assertTrue(control.cancelled)
            self.assertEqual(dest.read_bytes(), b"protected")
            self.assertEqual(list(Path(tmp).glob(".idm-asset-*.part")), [])

    def test_cancel_stalled_upload_response_without_long_client_timeout(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            server.block_upload = True
            source = Path(tmp) / "stalled.png"
            source.write_bytes(server.source)
            control = TransferControl(max_seconds=60)
            failures = []
            def operation():
                try:
                    api.upload(ApiClient(url, TOKEN, timeout=25), PROJECT,
                               [str(source)], cancel=control)
                except ApiError as exc:
                    failures.append(exc.code)
            worker = Thread(target=operation, daemon=True)
            worker.start()
            try:
                self.assertTrue(server.upload_started.wait(timeout=3))
                started = time.monotonic()
                control.cancel()
                worker.join(timeout=2)
                self.assertFalse(worker.is_alive(), "Stalled POST response ignored cancel")
                self.assertLess(time.monotonic() - started, 2)
                self.assertEqual(failures, ["TRANSFER_CANCELLED"])
            finally:
                server.upload_release.set()
                worker.join(timeout=3)

    def test_input_validation_no_upload_unsafe_filename(self):
        with asset_server() as (url, server), tempfile.TemporaryDirectory() as tmp:
            client = ApiClient(url, TOKEN)
            bad = Path(tmp) / "unsafe.txt"
            bad.write_bytes(b"none")
            with self.assertRaises(ApiError):
                api.upload(client, PROJECT, [str(bad)])
            empty = Path(tmp) / "empty.png"
            empty.touch()
            with self.assertRaises(ApiError):
                api.upload(client, PROJECT, [str(empty)])
            self.assertFalse(any(x[0] in ("upload", "batch") for x in server.calls))


class MembershipPages(unittest.TestCase):
    def test_all_pages_and_legacy_response(self):
        from unittest.mock import Mock
        client = Mock()
        first = [{"project_id": str(i)} for i in range(100)]
        last = [{"project_id": "100"}]
        client._request.side_effect = [{"items": first, "total": 101}, {"items": last, "total": 101},
                                       {"items": first}]
        self.assertEqual(api.memberships(client, ASSET), first + last)
        client._request.assert_called_with(f"/assets/{ASSET}/memberships?limit=100&offset=100")
        self.assertEqual(api.memberships(client, ASSET), first)


if __name__ == "__main__":
    unittest.main()
