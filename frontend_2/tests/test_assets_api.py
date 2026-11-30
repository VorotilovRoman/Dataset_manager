"""Stage 3-G: real HTTP fixtures for the PySide6 Asset transport.

No SQL/Qt/S3/external service. Multipart bytes and original SHA are checked.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from uuid import UUID

from PIL import Image

from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.api import assets as api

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
            content = self.server.source
            self._send(200, content, "image/png")
        elif url.path.endswith("/assets") and self.command == "POST":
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
def asset_server():
    handler = type("LocalAssetHandler", (AssetHandler,), {})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.source = png()
    server.preview = webp()
    server.calls = []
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


if __name__ == "__main__":
    unittest.main()
