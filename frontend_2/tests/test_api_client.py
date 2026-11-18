"""Verify the independent desktop client against a real local HTTP server."""
import tempfile
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError
import unittest
from pathlib import Path

from fake_server import STATUS, TEST_TOKEN, fake_server
from frontend_2.app.api.client import ApiClient, ApiError
from frontend_2.app.config import read_local_token


class ApiClientTests(unittest.TestCase):
    def test_read_status_and_post_self_test(self):
        with fake_server() as (url, calls):
            client = ApiClient(url, TEST_TOKEN)
            self.assertEqual(client.storage_status()["provider"], "sqlite")
            self.assertEqual(client.storage_self_test()["sha256"], "a" * 64)
            self.assertEqual([(method, path) for method, path, _ in calls], [
                ("GET", "/api/v1/storage/status"),
                ("POST", "/api/v1/storage/self-test"),
            ])
            self.assertTrue(all(token == f"Bearer {TEST_TOKEN}" for _, _, token in calls))

    def test_one_client_handles_all_storage_providers(self):
        for mode, provider in (("sql", "sqlite"), ("sql", "postgresql"),
                               ("s3", "s3-compatible")):
            with self.subTest(provider=provider):
                payload = {**STATUS, "mode": mode, "provider": provider}
                with fake_server(payload) as (url, _):
                    self.assertEqual(ApiClient(url, TEST_TOKEN).storage_status()["provider"], provider)

    def test_rejected_credentials_do_not_appear_in_error(self):
        with fake_server() as (url, _):
            secret = "wrong-secret-should-not-leak"
            with self.assertRaises(ApiError) as context:
                ApiClient(url, secret).storage_status()
            self.assertIn("401", str(context.exception))
            self.assertNotIn(secret, str(context.exception))

    def test_http_errors_close_the_underlying_response(self):
        # A real HTTPError owns a file/socket until explicitly closed.
        for status in (401, 403, 503, 500):
            with self.subTest(status=status):
                body = BytesIO(b"server error")
                error = HTTPError("http://127.0.0.1/", status, "error", {}, body)
                with patch("frontend_2.app.api.client.urlopen", side_effect=error):
                    with self.assertRaises(ApiError):
                        ApiClient("http://127.0.0.1:8000", TEST_TOKEN).storage_status()
                self.assertTrue(body.closed, f"HTTP {status} response was not closed")

    def test_bad_api_url_rejected(self):
        for url in (
            "", "file:///tmp/dataset", "http://admin:password@localhost:8000",
            "http://localhost:8000/api/v1", "http://localhost:badport",
            "http://example.org:8000", "ftp://127.0.0.1",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ApiClient(url, TEST_TOKEN)
        self.assertEqual(ApiClient("https://api.example.org/", TEST_TOKEN).base_url,
                         "https://api.example.org")

    def test_invalid_json_structure(self):
        with fake_server() as (url, _):
            with self.assertRaises(ApiError):
                ApiClient(url, TEST_TOKEN)._request("/invalid")

    def test_error_on_unavailable_port(self):
        with fake_server() as (url, _):
            pass
        with self.assertRaises(ApiError) as context:
            ApiClient(url, TEST_TOKEN, timeout=0.5).storage_status()
        self.assertIn("Не удалось подключиться", str(context.exception))


class ConfigTests(unittest.TestCase):
    def test_local_env_token_only_explicitly_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / ".env"
            p.write_text('# comment\nAPI_TOKEN="sample-secret-test-token"\n', encoding="utf-8")
            self.assertEqual(read_local_token(p), "sample-secret-test-token")
            p.write_text("STORAGE_MODE=sql\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_local_token(p)


if __name__ == "__main__":
    unittest.main()
