"""Offline command and path safety tests."""
import argparse
from pathlib import Path
import tempfile
import unittest
import sys
from unittest.mock import patch

import installed_canonical as canonical

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.storage.installed_attach import AttachError, classify_failure, check_existing  # noqa: E402


def args(action, **kwargs):
    return argparse.Namespace(**({"action": action, "backup": None, "output": None,
                                  "target_profile": None, "target_sqlite": None,
                                  "offline_confirmed": False, "dry_run": False, "resume": False} | kwargs))


class InstalledCanonicalTests(unittest.TestCase):
    def test_explicit_ca_profile_preserves_tls_verification(self):
        import json
        from installed_profiles import load_profile
        from sqlalchemy.engine import make_url
        from app.core.config import Settings
        from app.storage.s3.backend import S3Backend

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            ca = root / "test ca.pem"
            ca.write_text("fixture CA path; actual TLS validation belongs to driver")
            path = root / "profile.json"
            pg = {"storage": "postgres", "host": "db.example.invalid", "port": 5432,
                  "database": "idm", "username": "runtime", "password": "fixture",
                  "sslmode": "verify-full", "ca_file": str(ca)}
            path.write_text(json.dumps(pg))
            _, env = load_profile(path)
            query = make_url(env["DATABASE_URL"]).query
            self.assertEqual(query["sslmode"], "verify-full")
            self.assertEqual(query["sslrootcert"], str(ca))
            from types import SimpleNamespace
            from app.storage.installed_attach import check_postgres
            with patch("psycopg.connect") as connect:
                cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
                cursor.fetchone.return_value = (170000,)
                cursor.fetchall.return_value = [("0010_history_compat",)]
                check_postgres(SimpleNamespace(database_url=env["DATABASE_URL"]))
                self.assertEqual(connect.call_args.kwargs["sslmode"], "verify-full")
                self.assertEqual(connect.call_args.kwargs["sslrootcert"], str(ca))
            path.write_text(json.dumps(dict(pg, host="127.0.0.1", sslmode="disable")))
            with self.assertRaisesRegex(ValueError, "verify-full"):
                load_profile(path)
            s3 = {"storage": "s3", "endpoint": "https://s3.example.invalid",
                  "bucket": "fixture-bucket", "prefix": "idm/v1", "region": "us-east-1",
                  "access_key": "fixture", "secret_key": "fixture", "ca_file": str(ca)}
            path.write_text(json.dumps(s3))
            _, env = load_profile(path)
            self.assertEqual(env["S3_CA_BUNDLE"], str(ca))
            settings = Settings(_env_file=None, storage_mode="s3", s3_endpoint_url=s3["endpoint"],
                                s3_access_key="fixture", s3_secret_key="fixture", s3_ca_bundle=str(ca),
                                api_token="test-token-change-me-123")
            with patch("app.storage.s3.backend.boto3.client") as client:
                backend = S3Backend(settings)
                self.assertEqual(client.call_args.kwargs["verify"], str(ca))
                backend.close()
            for extra in ({"endpoint": "http://127.0.0.1:9000"}, {"ca_file": "relative.pem"},
                          {"ca_file": str(root / "missing.pem")}):
                path.write_text(json.dumps(s3 | extra))
                with self.assertRaises(ValueError):
                    load_profile(path)

    def test_installed_s3_clients_require_explicit_tls_trust_and_no_proxy(self):
        from app.core.config import Settings
        from app.storage.installed_attach import check_s3
        from app.storage.s3.backend import S3Backend

        settings = Settings(_env_file=None, storage_mode="s3", s3_endpoint_url="https://s3.example.invalid",
                            s3_access_key="fixture", s3_secret_key="fixture",
                            api_token="test-token-change-me-123")
        with patch("app.storage.s3.backend.STATE_ROOT", Path("installed-state")), \
                patch("app.storage.s3.backend.boto3.client") as client, \
                patch.object(S3Backend, "check_ready"), \
                patch("app.storage.s3.dataset_layout.select_layout"):
            backend = S3Backend(settings)
            self.assertIs(client.call_args.kwargs["verify"], True)
            self.assertEqual(client.call_args.kwargs["config"].proxies, {})
            backend.close()
            check_s3(settings)
            self.assertIs(client.call_args.kwargs["verify"], True)
            self.assertEqual(client.call_args.kwargs["config"].proxies, {})

    def test_safe_postgres_classification(self):
        exc = RuntimeError("password=TOP_SECRET")
        exc.sqlstate = "28P01"
        self.assertEqual(classify_failure("postgres", exc), "PG_AUTH_REJECTED")
        self.assertEqual(classify_failure("postgres", RuntimeError("secret")), "PG_CONNECTION_OR_TLS_FAILED")

    def test_safe_s3_classification(self):
        from botocore.exceptions import ClientError
        exc = ClientError({"Error": {"Code": "SignatureDoesNotMatch", "Message": "SECRET"}}, "GetObject")
        self.assertEqual(classify_failure("s3", exc), "S3_AUTH_REJECTED")

    def test_existing_attach_never_initializes_and_redacts_failure(self):
        from types import SimpleNamespace
        settings = SimpleNamespace(auto_migrate=True, s3_allow_initialize=False,
                                   storage_mode="sql", database_url="postgresql+psycopg://private")
        with patch("app.storage.installed_attach.check_postgres") as check:
            with self.assertRaisesRegex(AttachError, "INITIALIZATION_NOT_ALLOWED"):
                check_existing(settings)
            check.assert_not_called()
        settings.auto_migrate = False
        with patch("app.storage.installed_attach.check_postgres", side_effect=RuntimeError("SECRET")):
            with self.assertRaisesRegex(AttachError, "^PG_CONNECTION_OR_TLS_FAILED$"):
                check_existing(settings)

    def test_requires_offline_confirmation(self):
        for action in ("storage-check", "storage-export", "storage-restore"):
            with self.assertRaisesRegex(ValueError, "offline-confirmed"):
                canonical.command_args(args(action))

    def test_rejects_mixed_target_and_invalid_actions(self):
        for extra in ({}, {"target_profile": Path("profile"), "target_sqlite": Path("db")}):
            with self.assertRaises(ValueError):
                canonical.command_args(args("storage-restore", backup=Path("package"),
                                            offline_confirmed=True, **extra))
        with self.assertRaises(ValueError):
            canonical.command_args(args("storage-check", offline_confirmed=True, resume=True))

    def test_verify_and_export_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            self.assertEqual(canonical.command_args(args("storage-verify", backup=root)),
                             ["storage-verify", "--backup", str(root)])
            output = root / "export"
            self.assertEqual(canonical.command_args(args("storage-export", output=output,
                                                         offline_confirmed=True)),
                             ["storage-export", "--output", str(output), "--offline-confirmed"])

    def test_separate_new_output(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = Path(folder).resolve()
            root, state = parent / "app", parent / "state"
            root.mkdir()
            state.mkdir()
            for path in (root, state, root / "backup", state / "backup", parent):
                with self.assertRaises(ValueError):
                    canonical.separate_output(path, root, state)
            self.assertEqual(canonical.separate_output(parent / "backup", root, state), parent / "backup")


if __name__ == "__main__":
    unittest.main()
