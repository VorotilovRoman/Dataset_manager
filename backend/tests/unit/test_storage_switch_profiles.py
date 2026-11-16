"""Offline tests of profile selection, .env preservation, and verification criteria."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import storage_profiles as profiles  # noqa: E402
import verify_stack as smoke  # noqa: E402


def temp_setup(tmp_path: Path) -> tuple[Path, Path, Path]:
    template = tmp_path / "config" / "storage-profiles.example.json"
    template.parent.mkdir()
    template.write_text((ROOT / "config" / "storage-profiles.example.json").read_text(encoding="utf-8"), encoding="utf-8")
    local = tmp_path / "config" / "storage-profiles.local.json"
    env = tmp_path / ".env"
    env.write_text(
        "# untouched header\nAPI_TOKEN=unique-test-secret-12345678\n"
        "STORAGE_MODE=sql\nDATABASE_URL=postgresql+psycopg://idm:custom-secret@127.0.0.1:5433/idm\n"
        "S3_ENDPOINT_URL=http://127.0.0.1:9000\nS3_ACCESS_KEY=idm-local\n"
        "S3_SECRET_KEY=custom-s3-secret\nAPP_LOG_LEVEL=DEBUG\n",
        encoding="utf-8",
    )
    return template, local, env


def test_profile_initialized_from_existing_env_and_not_overwritten(tmp_path):
    template, local, env = temp_setup(tmp_path)
    data = profiles.initialize(template, local, env)
    assert "custom-secret" in data["postgres"]["database_url"]
    assert data["s3"]["secret_key"] == "custom-s3-secret"
    data["s3"]["secret_key"] = "tampered-in-memory"
    again = profiles.initialize(template, local, env)
    assert again["s3"]["secret_key"] == "custom-s3-secret"


def test_switch_all_three_modes_preserves_api_token_and_other_settings(tmp_path):
    template, local, env = temp_setup(tmp_path)
    data = profiles.initialize(template, local, env)
    for mode, expected_mode, expected_provider in (("s3", "s3", "s3-compatible"),
                                                  ("sqlite", "sql", "sqlite"),
                                                  ("postgres", "sql", "postgresql")):
        profiles.atomic_update_env(env, profiles.selected_settings(mode, data))
        current = profiles.read_env(env)
        assert current["API_TOKEN"] == "unique-test-secret-12345678"
        assert current["APP_LOG_LEVEL"] == "DEBUG"
        assert current["STORAGE_MODE"] == expected_mode
        assert profiles.active_mode(current) == mode
        assert smoke.expected_identity(current) == (expected_mode, expected_provider)
    assert (tmp_path / ".env.before-storage-switch.bak").is_file()


def test_s3_switch_disables_sql_connection_and_preserves_secrets(tmp_path):
    template, local, env = temp_setup(tmp_path)
    data = profiles.initialize(template, local, env)
    profiles.atomic_update_env(env, profiles.selected_settings("s3", data))
    active = profiles.read_env(env)
    assert active["DATABASE_URL"] == ""
    assert active["S3_SECRET_KEY"] == "custom-s3-secret"
    assert active["API_TOKEN"] == "unique-test-secret-12345678"


def test_profile_fails_closed_if_missing_or_unknown_fields(tmp_path):
    template, local, env = temp_setup(tmp_path)
    data = profiles.initialize(template, local, env)
    data["s3"]["secret_key"] = "change-this-s3-password"
    with pytest.raises(ValueError, match="password"):
        profiles.selected_settings("s3", data)
    with pytest.raises(ValueError, match="Invalid profile"):
        profiles.selected_settings("hybrid", json.loads(template.read_text(encoding="utf-8")))


def test_expected_storage_provider_and_probe_validation():
    assert smoke.expected_identity({"STORAGE_MODE": "sql", "DATABASE_URL": "sqlite:///./data/x.sqlite3"}) == ("sql", "sqlite")
    assert smoke.expected_identity({"STORAGE_MODE": "sql", "DATABASE_URL": "postgresql+psycopg://u:p@127.0.0.1:5433/x"}) == ("sql", "postgresql")
    assert smoke.expected_identity({"STORAGE_MODE": "s3", "DATABASE_URL": ""}) == ("s3", "s3-compatible")
    with pytest.raises(smoke.VerificationError, match="provider mismatch"):
        smoke.assert_status({"mode": "sql", "provider": "sqlite", "state": "ready", "schema_version": 1},
                            {"STORAGE_MODE": "sql", "DATABASE_URL": "postgresql+psycopg://u:p@127.0.0.1:5433/x"})
    good = {"ok": True, "metadata_valid": True, "binary_valid": True,
            "checks": ["metadata_write_read", "binary_write_read", "sha256_equality", "cleanup"],
            "sha256": "a" * 64}
    smoke.assert_probe(good)
    with pytest.raises(smoke.VerificationError, match="SHA-256"):
        smoke.assert_probe({**good, "sha256": "malformed"})
    with pytest.raises(smoke.VerificationError, match="checks"):
        smoke.assert_probe({**good, "checks": ["binary_write_read"]})


def test_actual_http_verification_matches_running_backend(monkeypatch):
    env = {"STORAGE_MODE": "sql", "DATABASE_URL": "sqlite:///./data/idm.sqlite3", "API_TOKEN": "redacted-test-token-123456"}
    routes = {
        ("/health/live", "GET"): (200, {"status": "alive"}),
        ("/health/ready", "GET"): (200, {"status": "ready"}),
        ("/storage/status", "GET"): (200, {"mode": "sql", "provider": "sqlite", "state": "ready", "schema_version": 1}),
        ("/storage/self-test", "POST"): (200, {"ok": True, "metadata_valid": True, "binary_valid": True,
                                           "checks": ["metadata_write_read", "binary_write_read", "sha256_equality", "cleanup"],
                                           "sha256": "b" * 64}),
    }
    called = []

    def fake_request(url, token="", method="GET"):
        if url.endswith("/storage/status") and not token:
            return 401, "{}"
        path = url.split("/api/v1")[-1]
        called.append((path, method, bool(token)))
        code, obj = routes[(path, method)]
        return code, json.dumps(obj)

    monkeypatch.setattr(smoke, "request", fake_request)
    result = smoke.verify("http://127.0.0.1:8000", "http://127.0.0.1:5173", env, include_frontend=False)
    assert result["ok"] and result["provider"] == "sqlite"
    assert ("/storage/self-test", "POST", True) in called
