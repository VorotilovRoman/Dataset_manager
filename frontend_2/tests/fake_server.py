"""Local HTTP fixture for desktop client's real API tests (no SQL, Docker or external backend)."""
from __future__ import annotations

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

TEST_TOKEN = "test-token-for-http-fixture"
STATUS = {
    "mode": "sql", "provider": "sqlite", "state": "ready", "schema_version": 1,
    "records_count": 0, "blobs_count": 0,
    "details": {"engine": "sqlite", "binary_location": "sql_largebinary"},
}
TEST_RESULT = {
    "ok": True, "checks": ["metadata_write_read", "binary_write_read", "sha256_equality", "cleanup"],
    "metadata_valid": True, "binary_valid": True, "sha256": "a" * 64,
}


class Handler(BaseHTTPRequestHandler):
    calls = []

    def do_GET(self):
        self._serve()

    def do_POST(self):
        self._serve()

    def _serve(self):
        self.calls.append((self.command, self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") != f"Bearer {TEST_TOKEN}":
            self._json(401, {"error": {"code": "HTTP_401", "message": "Invalid token"}})
        elif self.path == "/api/v1/storage/status" and self.command == "GET":
            self._json(200, self.server.status_payload)
        elif self.path == "/api/v1/storage/self-test" and self.command == "POST":
            self._json(200, TEST_RESULT)
        elif self.path == "/api/v1/invalid":
            self._json(200, [1, 2])
        else:
            self._json(404, {"error": {"code": "HTTP_404"}})

    def _json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


@contextmanager
def fake_server(status_payload=None):
    handler = type("LocalHandler", (Handler,), {"calls": []})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.status_payload = STATUS if status_payload is None else status_payload
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", handler.calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
