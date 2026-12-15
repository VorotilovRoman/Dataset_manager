"""Offline checks for installation profiles, launch-ticket replay and origin checks."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.engine import make_url

import installed_profiles as profiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from idm_lifecycle import runtime_dir  # noqa: E402
from idm_launch_ticket import consume, issue, ticket_path  # noqa: E402
from app.local_launch import install_local_launch, ORIGIN  # noqa: E402

NONCE = "a" * 32
OTHER = "b" * 32
TOKEN = "fixture-local-api-secret"
EXCHANGE = "/__idm/launch/exchange"


class ProfileTests(unittest.TestCase):
    def load(self, doc):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            return profiles.load_profile(path)

    def postgres(self, **changes):
        return dict(storage="postgres", host="db.example.invalid", port=5432,
                    database="idm", username="user@domain", password="a@b:c%#",
                    sslmode="verify-full") | changes

    def s3(self, **changes):
        return dict(storage="s3", endpoint="https://s3.example.invalid",
                    bucket="idm-data", prefix="idm/v1", region="us-east-1",
                    access_key="fixture-access", secret_key="a'b\\c #") | changes

    def test_postgres_credentials_and_tls(self):
        mode, env = self.load(self.postgres())
        self.assertEqual(mode, "postgres")
        url = make_url(env["DATABASE_URL"])
        self.assertEqual((url.username, url.password), ("user@domain", "a@b:c%#"))
        self.assertEqual(url.query["sslmode"], "verify-full")
        self.assertEqual(env["AUTO_MIGRATE"], "false")
        self.assertEqual(self.load(self.postgres(host="127.0.0.1", sslmode="disable"))[0], "postgres")

    def test_reject_unsafe_postgres(self):
        for doc in (self.postgres(sslmode="disable"), self.postgres(port=True),
                    self.postgres(host="x/y"), self.postgres(database="a/b"),
                    self.postgres(options="override"), self.postgres(password="x\ny")):
            with self.subTest(doc=doc["storage"]), self.assertRaises(ValueError):
                self.load(doc)

    def test_s3_and_dotenv_secret_roundtrip(self):
        mode, env = self.load(self.s3())
        self.assertEqual(mode, "s3")
        self.assertEqual(env["S3_ALLOW_INITIALIZE"], "false")
        value = env["S3_SECRET_KEY"]
        self.assertEqual(dotenv_values(stream=StringIO(profiles.dotenv_line("KEY", value)))["KEY"], value)
        self.assertEqual(self.load(self.s3(endpoint="http://127.0.0.1:9000"))[0], "s3")

    def test_reject_unsafe_s3(self):
        for doc in (self.s3(endpoint="http://external.invalid"), self.s3(prefix="a/../b"),
                    self.s3(endpoint="https://user:pass@external.invalid"),
                    self.s3(endpoint="https://external.invalid?x=1"),
                    self.s3(secret_key="${INHERITED}")):
            with self.assertRaises(ValueError):
                self.load(doc)

    def test_duplicate_json_fields_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private.json"
            path.write_text('{"storage":"s3","storage":"postgres"}')
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                profiles.load_profile(path)


class TicketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name).resolve()
        self.runtime = runtime_dir(self.state)

    def client(self, peer="127.0.0.1"):
        app = FastAPI()
        app.state.settings = type("Settings", (), {"api_token": SecretStr(TOKEN)})()
        install_local_launch(app, self.state, NONCE)
        return TestClient(app, base_url=ORIGIN, client=(peer, 12345))

    def test_hash_only_and_single_use(self):
        ticket = issue(self.runtime, NONCE)
        path = ticket_path(self.runtime, ticket)
        self.assertNotIn(ticket, path.name)
        self.assertNotIn(ticket, path.read_text())
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda _: consume(self.runtime, NONCE, ticket), range(8)))
        self.assertEqual(sum(outcomes), 1)

    def test_expired_and_wrong_instance(self):
        with patch("idm_launch_ticket.time.time", return_value=100):
            ticket = issue(self.runtime, NONCE)
        with patch("idm_launch_ticket.time.time", return_value=161):
            self.assertFalse(consume(self.runtime, NONCE, ticket))
        self.assertFalse(consume(self.runtime, OTHER, issue(self.runtime, NONCE)))

    def test_exchange_success_replay_and_openapi(self):
        ticket = issue(self.runtime, NONCE)
        with self.client() as client:
            response = client.post(EXCHANGE, json={"ticket": ticket}, headers={"Origin": ORIGIN})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"token": TOKEN})
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(client.post(EXCHANGE, json={"ticket": ticket},
                                         headers={"Origin": ORIGIN}).status_code, 403)
            self.assertNotIn(EXCHANGE, client.get("/openapi.json").json()["paths"])
            self.assertEqual(client.get(EXCHANGE).status_code, 405)

    def test_origin_host_and_peer_rejected_without_consuming(self):
        ticket = issue(self.runtime, NONCE)
        with self.client() as client:
            for headers in ({}, {"Origin": "https://foreign.invalid"},
                            {"Origin": ORIGIN, "Host": "foreign.invalid:8000"}):
                response = client.post(EXCHANGE, json={"ticket": ticket}, headers=headers)
                self.assertIn(response.status_code, (400, 403))
                self.assertNotIn(TOKEN, response.text)
        with self.client("192.0.2.1") as client:
            self.assertEqual(client.post(EXCHANGE, json={"ticket": ticket},
                                         headers={"Origin": ORIGIN}).status_code, 403)
        self.assertTrue(consume(self.runtime, NONCE, ticket))

    def test_bad_payload_never_reveals_token(self):
        with self.client() as client:
            for doc in ({"ticket": 123}, {"ticket": "x" * 200}, {"ticket": "../x"}, []):
                response = client.post(EXCHANGE, json=doc, headers={"Origin": ORIGIN})
                self.assertEqual(response.status_code, 403)
                self.assertNotIn(TOKEN, response.text)


if __name__ == "__main__":
    unittest.main()
