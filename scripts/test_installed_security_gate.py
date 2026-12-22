"""Offline checks for installation profiles, launch-ticket replay and origin checks."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Barrier
import time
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
from idm_launch_ticket import TTL, consume, issue, prune, ticket_path  # noqa: E402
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


class PrivateACLTests(unittest.TestCase):
    def test_acl_request_has_named_array_and_individual_paths(self):
        import installed_permissions as permissions

        root = Path("private directory")
        for paths in ([root], [root, root / ".env", root / "data"]):
            request = json.loads(permissions.acl_request(paths))
            self.assertEqual(request, {"paths": [
                {"path": str(path), "protected": index == 0} for index, path in enumerate(paths)]})
        self.assertIn("$paths = $request.paths", permissions.AUDIT)

    def test_acl_protocol_is_fail_closed_and_redacted(self):
        from types import SimpleNamespace
        import installed_permissions as permissions

        def result(code, output):
            return SimpleNamespace(returncode=code, stdout=output, stderr="SECRET_RAW_OUTPUT")

        self.assertEqual(permissions.check_acl_result(result(0, "3\n"), 3), 3)
        for code in permissions.ACL_CODES:
            with self.assertRaisesRegex(permissions.PrivateACLError, code + r" \(path index 1\)"):
                permissions.check_acl_result(result(1, "IDM_ACL_FAIL:" + code + ":1\n"), 3)
        for code, output in ((0, "2"), (1, "3"), (0, "IDM_ACL_FAIL:UNEXPECTED_ACE:1"),
                             (1, "IDM_ACL_FAIL:UNEXPECTED_ACE:3"), (1, "SECRET_RAW_OUTPUT"),
                             (1, "IDM_ACL_FAIL:UNKNOWN:1"), (1, "IDM_ACL_FAIL:UNEXPECTED_ACE:1\nSECRET")):
            with self.assertRaisesRegex(permissions.PrivateACLError, "AUDIT_PROTOCOL_ERROR") as error:
                permissions.check_acl_result(result(code, output), 3)
            self.assertNotIn("SECRET", str(error.exception))

    def test_protect_refuses_nonempty_directory_without_mutation(self):
        import installed_permissions as permissions

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            marker = root / "existing.txt"
            marker.write_text("preserve")
            with patch.object(permissions.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "empty"):
                    permissions.protect_state(root)
                run.assert_not_called()
            self.assertEqual(marker.read_text(), "preserve")

    def test_safe_acl_diagnostics_only_allow_fixed_messages(self):
        import installed_permissions as permissions

        error = permissions.PrivateACLError("Private Windows DACL check failed: UNEXPECTED_ACE (path index 2)")
        self.assertEqual(permissions.safe_acl_failure(error), str(error))
        self.assertIsNone(permissions.safe_acl_failure(RuntimeError("secret")))
        self.assertNotIn("secret", permissions.safe_acl_failure(permissions.PrivateACLError("secret")))

    @unittest.skipUnless(os.name == "nt", "Windows DACL path gate")
    def test_windows_audit_rejects_unsafe_paths_before_shell(self):
        import installed_permissions as permissions

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            state = root / "state"
            state.mkdir()
            foreign = root / "foreign"
            foreign.touch()
            with patch.object(permissions, "account_sid") as sid, \
                    patch.object(permissions.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    permissions.assert_private_acl(state, foreign)
                sid.assert_not_called()
                run.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "actual Windows DACL gate")
    def test_actual_private_dacl_and_inheritance(self):
        import installed_permissions as permissions

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            state = root / "private"
            state.mkdir(mode=0o700)
            # An explicit foreign ACE simulates the pre-existing explicit
            # OWNER RIGHTS/Administrators ACL installed by CPython.
            subprocess.run(["icacls.exe", str(state), "/grant", "*S-1-1-0:(OI)(CI)R"],
                           check=True, capture_output=True, timeout=20)
            with self.assertRaises(permissions.PrivateACLError):
                permissions.assert_private_acl(state)
            permissions.protect_state(state)
            data = state / "data"
            data.mkdir()
            secret = data / "fixture.txt"
            secret.write_text("fixture")
            self.assertEqual(permissions.assert_private_acl(state), 1)
            self.assertEqual(permissions.assert_private_acl(state, data, secret), 3)
            # Only mutate this newly created disposable fixture.
            subprocess.run(["icacls.exe", str(secret), "/grant", "*S-1-1-0:R"],
                           check=True, capture_output=True, timeout=20)
            with self.assertRaisesRegex(permissions.PrivateACLError, "UNEXPECTED_ACE"):
                permissions.assert_private_acl(state, secret)

    @unittest.skipUnless(os.name == "nt", "actual installed state DACL gate")
    def test_actual_create_state_and_nested_registry_acl(self):
        from install_windows import create_state
        from installed_permissions import assert_private_acl, audit_state, protect_state
        from installed_sqlite_backup import atomic_json

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            state = root / "separate state"
            create_state(state)
            self.assertEqual(audit_state(state)["checked_paths"], 5)
            registry = root / "registry"
            registry.mkdir(mode=0o700)
            protect_state(registry)
            atomic_json(registry / "provider.json", {"status": "fixture"})
            atomic_json(registry / "pending-profile.json", {"storage": "fixture"})
            (registry / "pending-profile.json").replace(registry / "profile.json")
            nested = registry / "initialization-state"
            create_state(nested)
            self.assertEqual(assert_private_acl(registry, registry / "provider.json",
                                               registry / "profile.json", nested, nested / ".env"), 5)

    def test_audit_state_never_reads_secret_contents(self):
        import installed_permissions as permissions

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / "logs").mkdir()
            with patch.object(permissions, "assert_private_acl", return_value=6) as audit:
                result = permissions.audit_state(root)
            self.assertEqual(result, {"status": "PASS", "scope": "private DACL", "checked_paths": 6})
            self.assertIn(root / ".env", audit.call_args.args)
            self.assertIn(root / "logs", audit.call_args.args)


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

    def test_concurrent_ticket_claim_stress(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            for _ in range(32):
                ticket = issue(self.runtime, NONCE)
                barrier = Barrier(8, timeout=10)

                def redeem(_worker):
                    barrier.wait()
                    return consume(self.runtime, NONCE, ticket)

                self.assertEqual(sum(pool.map(redeem, range(8))), 1)
                self.assertFalse(consume(self.runtime, NONCE, ticket))

    def test_deferred_unlink_cannot_replay(self):
        ticket = issue(self.runtime, NONCE)
        path = ticket_path(self.runtime, ticket)
        # Model a successful Windows unlink whose name remains visible.
        with patch.object(Path, "unlink", return_value=None):
            self.assertTrue(consume(self.runtime, NONCE, ticket))
            self.assertTrue(path.is_file())
            self.assertFalse(consume(self.runtime, NONCE, ticket))
        marker = path.with_suffix(".used")
        self.assertEqual(marker.read_bytes(), b"")
        old = time.time() - TTL - 10
        os.utime(marker, (old, old))
        prune(self.runtime, time.time())
        self.assertTrue(marker.is_file(), "Claim must survive while ticket exists")
        self.assertFalse(consume(self.runtime, NONCE, ticket))
        path.unlink()
        prune(self.runtime, time.time())
        self.assertFalse(marker.exists())
        self.assertFalse(consume(self.runtime, NONCE, ticket))

    def test_failed_read_retains_claim(self):
        ticket = issue(self.runtime, NONCE)
        path = ticket_path(self.runtime, ticket)
        with patch.object(Path, "read_text", side_effect=PermissionError("fixture")):
            self.assertFalse(consume(self.runtime, NONCE, ticket))
        self.assertTrue(path.is_file())
        self.assertTrue(path.with_suffix(".used").is_file())
        self.assertFalse(consume(self.runtime, NONCE, ticket))

    def test_claim_is_exclusive_across_processes(self):
        ticket = issue(self.runtime, NONCE)
        start = self.runtime / "start-fixture"
        code = (
            "import sys,time; from pathlib import Path; "
            "sys.path.insert(0,sys.argv[1]); from idm_launch_ticket import consume; "
            "start=Path(sys.argv[5]); deadline=time.monotonic()+15; "
            "exec('while not start.exists():\\n if time.monotonic()>deadline: raise TimeoutError()\\n time.sleep(0.01)'); "
            "print(int(consume(Path(sys.argv[2]),sys.argv[3],sys.argv[4])))"
        )
        children = []
        try:
            for _ in range(8):
                children.append(subprocess.Popen(
                    [sys.executable, "-I", "-c", code, str(ROOT / "backend"),
                     str(self.runtime), NONCE, ticket, str(start)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
            start.touch()
            outcomes = []
            for child in children:
                stdout, stderr = child.communicate(timeout=20)
                self.assertEqual(child.returncode, 0, stderr)
                outcomes.append(int(stdout.strip()))
            self.assertEqual(sum(outcomes), 1)
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.communicate(timeout=10)

    def test_expired_and_wrong_instance(self):
        with patch("idm_launch_ticket.time.time", return_value=100):
            ticket = issue(self.runtime, NONCE)
        with patch("idm_launch_ticket.time.time", return_value=161):
            self.assertFalse(consume(self.runtime, NONCE, ticket))
        self.assertFalse(consume(self.runtime, OTHER, issue(self.runtime, NONCE)))

    def test_alternate_port_requires_exact_origin_and_host(self):
        app = FastAPI()
        app.state.settings = type("Settings", (), {"api_token": SecretStr(TOKEN)})()
        install_local_launch(app, self.state, NONCE, port=8001)
        origin = "http://127.0.0.1:8001"
        body = {"ticket": issue(self.runtime, NONCE)}
        with TestClient(app, base_url=origin, client=("127.0.0.1", 12345)) as client:
            for headers in ({"Origin": ORIGIN}, {"Origin": origin, "Host": "127.0.0.1:8000"}):
                self.assertEqual(client.post(EXCHANGE, json=body, headers=headers).status_code, 403)
            self.assertEqual(client.post(EXCHANGE, json=body, headers={"Origin": origin}).status_code, 200)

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
