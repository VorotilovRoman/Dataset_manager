"""Fail-closed unit checks for isolated Stage 3-I PostgreSQL/SILO TCP gate.

These tests do not start Docker, a backend, or touch working DB/S3 storage.
"""
from __future__ import annotations

import re

import pytest

from scripts.run_stage3_tcp_abort_provider import disposable_target, parse_args
from scripts.run_stage3_tcp_abort_sqlite import run_case
from scripts.run_stage3_h_provider_load import verify_empty_provider


def test_tcp_provider_parser_accepts_only_pg17_or_s3() -> None:
    assert parse_args(["--provider", "postgres"]).provider == "postgres"
    assert parse_args(["--provider", "s3"]).provider == "s3"
    for args in ([], ["--provider", "sqlite"], ["--provider", "production"]):
        with pytest.raises(SystemExit):
            parse_args(args)


def test_tcp_provider_identity_is_disposable_and_rejects_arbitrary_names() -> None:
    pg, bucket, prefix = disposable_target("postgres", "a" * 12)
    assert pg == "idm-stage3-h-pg-" + "a" * 12
    assert bucket == ""
    assert re.fullmatch(r"idm/stage3h/[0-9a-f]{32}", prefix)
    name, bucket, prefix = disposable_target("s3", "a" * 12)
    assert name == bucket == "idm-stage3-h-silo-" + "a" * 12
    assert re.fullmatch(r"idm/stage3h/[0-9a-f]{32}", prefix)
    for provider, identity in [
        ("postgres", "../work"), ("s3", "NOTHEXABC123"),
        ("mysql", "a" * 12), ("postgres", "b" * 11),
    ]:
        with pytest.raises(ValueError, match="Refusing"):
            disposable_target(provider, identity)


def test_tcp_case_rejects_unknown_provider_before_request(tmp_path) -> None:
    with pytest.raises(ValueError, match="Unknown isolated provider"):
        run_case("http://127.0.0.1:1", "test-only-token",
                 tmp_path, provider="production")


def test_tcp_provider_empty_attestation_rejects_wrong_bucket_or_prefix(
    monkeypatch,
) -> None:
    from scripts import run_stage3_h_provider_load as provider
    wrong = {
        "mode": "s3", "provider": "s3-compatible", "state": "ready",
        "records_count": 0, "blobs_count": 0,
        "details": {"bucket": "wrong", "prefix": "wrong"},
    }
    monkeypatch.setattr(provider, "json_request", lambda *a, **kw: wrong)
    with pytest.raises(RuntimeError, match="mismatched disposable S3"):
        verify_empty_provider("http://127.0.0.1:1", "test-only", "s3",
                              bucket="idm-stage3-h-silo-" + "a" * 12,
                              prefix="idm/stage3h/" + "b" * 32)


def test_tcp_provider_nonempty_postgres_fails_closed(monkeypatch) -> None:
    from scripts import run_stage3_h_provider_load as provider
    wrong = {
        "mode": "sql", "provider": "postgresql", "state": "ready",
        "records_count": 1, "blobs_count": 0,
    }
    monkeypatch.setattr(provider, "json_request", lambda *a, **kw: wrong)
    with pytest.raises(RuntimeError, match="nonempty provider"):
        verify_empty_provider("http://127.0.0.1:1", "test-only", "postgres")
