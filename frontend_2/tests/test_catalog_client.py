"""Stage 2.6 desktop catalog client contract against a real local HTTP fixture."""
from __future__ import annotations

import json
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from frontend_2.app.api.client import ApiClient, ApiError

TOKEN = "local-unit-catalog-test-token"
DOMAIN = {
    "id": "11111111-1111-4111-8111-111111111111", "slug": "test-domain",
    "name": "Область", "description": None, "parent_id": None,
    "revision": 1, "created_at": "2026-11-22T00:00:00Z",
}


class CatalogHandler(BaseHTTPRequestHandler):
    calls: list[tuple[str, str, str, dict | None]] = []

    def do_GET(self):
        self.serve()

    def do_POST(self):
        self.serve()

    def do_PATCH(self):
        self.serve()

    def do_DELETE(self):
        self.serve()

    def respond(self, status: int, document: dict | None = None) -> None:
        data = json.dumps(document or {}, ensure_ascii=False).encode("utf-8") if status != 204 else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def serve(self):
        uri = urlsplit(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length)) if length else None
        self.calls.append((self.command, self.path, self.headers.get("If-Match", ""), payload))
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.respond(401, {"error": {"code": "UNAUTHORIZED", "message": "Invalid token"}})
        if uri.path == "/api/v1/domains" and self.command == "GET":
            params = parse_qs(uri.query)
            if params.get("q") == ["несуществующее"]:
                return self.respond(200, {"items": [], "total": 0, "limit": 20, "offset": 0})
            return self.respond(200, {"items": [self.server.domain], "total": 1, "limit": 100, "offset": 0})
        if uri.path == "/api/v1/projects" and self.command == "GET":
            return self.respond(200, {"items": [], "total": 0, "limit": 100, "offset": 0})
        if uri.path == "/api/v1/projects/test-project/classes" and self.command == "GET":
            return self.respond(200, {"items": [], "total": 0, "limit": 20, "offset": 0})
        if uri.path == "/api/v1/domains" and self.command == "POST":
            self.server.domain = {**DOMAIN, **payload}
            return self.respond(201, self.server.domain)
        if uri.path == "/api/v1/domains/" + DOMAIN["id"]:
            if self.command == "GET":
                return self.respond(200, self.server.domain)
            if self.headers.get("If-Match") != f'"rev-{self.server.domain["revision"]}"':
                return self.respond(412, {"error": {
                    "code": "REVISION_MISMATCH", "message": "Resource has changed",
                }})
            if self.command == "PATCH":
                self.server.domain = {**self.server.domain, **payload, "revision": self.server.domain["revision"] + 1}
                return self.respond(200, self.server.domain)
            if self.command == "DELETE":
                return self.respond(204)
        return self.respond(409, {"error": {"code": "CATALOG_CONFLICT", "message": "Related records exist"}})

    def log_message(self, *_):
        pass


@contextmanager
def catalog_server():
    handler = type("LocalCatalogHandler", (CatalogHandler,), {
        "calls": [], "domain": dict(DOMAIN),
    })
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.domain = dict(DOMAIN)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", handler
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


class CatalogClientTests(unittest.TestCase):
    def test_utf8_query_paginated_list_and_all(self):
        with catalog_server() as (url, handler):
            client = ApiClient(url, TOKEN)
            page = client.list_domains(limit=1, offset=0, q="Область", sort="name")
            self.assertEqual(page["total"], 1)
            self.assertEqual(len(client.all_domains()), 1)
            self.assertEqual(client.all_projects(), [])
            self.assertEqual(client.list_classes("test-project", include_inactive=True)["total"], 0)
            self.assertTrue(any("q=%D0%9E%D0%B1%D0%BB" in path for _, path, _, _ in handler.calls))
            self.assertTrue(any("include_inactive=true" in path for _, path, _, _ in handler.calls))

    def test_create_patch_if_match_412_and_delete_204(self):
        with catalog_server() as (url, handler):
            client = ApiClient(url, TOKEN)
            original = client.create_domain({
                "name": "Созданная область", "slug": "created-domain",
                "description": None, "parent_id": None,
            })
            self.assertEqual(original["revision"], 1)
            changed = client.patch_domain(DOMAIN["id"], {"name": "Изменена"}, 1)
            self.assertEqual(changed["revision"], 2)
            with self.assertRaises(ApiError) as raised:
                client.patch_domain(DOMAIN["id"], {"name": "Устаревшее"}, 1)
            self.assertEqual(raised.exception.status, 412)
            self.assertEqual(raised.exception.code, "REVISION_MISMATCH")
            self.assertEqual(client.get_domain(DOMAIN["id"])["name"], "Изменена")
            self.assertEqual(client.delete_domain(DOMAIN["id"], 2), {})
            self.assertIn(("DELETE", "/api/v1/domains/" + DOMAIN["id"],
                           '"rev-2"', None), handler.calls)

    def test_rejected_conflict_does_not_leak_credentials(self):
        with catalog_server() as (url, _handler):
            secret = "wrong-token-private-value"
            with self.assertRaises(ApiError) as raised:
                ApiClient(url, secret).list_domains()
            self.assertEqual(raised.exception.status, 401)
            self.assertNotIn(secret, str(raised.exception))
            client = ApiClient(url, TOKEN)
            with self.assertRaises(ApiError) as failed:
                client.create_project({"name": "Дубликат", "slug": "duplicate"})
            self.assertEqual(failed.exception.status, 409)

    def test_invalid_catalog_page_is_rejected(self):
        with catalog_server() as (url, _):
            client = ApiClient(url, TOKEN)
            with self.assertRaises(ApiError):
                client.list_classes("missing-project")

    def test_revisions_are_required(self):
        with catalog_server() as (url, _):
            client = ApiClient(url, TOKEN)
            with self.assertRaises(ValueError):
                client.delete_domain(DOMAIN["id"], 0)


if __name__ == "__main__":
    unittest.main()
