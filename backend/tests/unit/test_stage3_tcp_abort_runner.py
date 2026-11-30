"""Safety checks for the disposable Stage 3-I real TCP fault runner.

No network writes, backend, Docker, real S3 or working database.
"""
from __future__ import annotations

import pytest

from scripts.run_stage3_tcp_abort_sqlite import (
    interrupt_multipart, multipart, require_empty_sqlite, start_proxy,
)


def empty_status() -> dict:
    return {
        "mode": "sql", "provider": "sqlite", "state": "ready",
        "records_count": 0, "blobs_count": 0,
    }


def test_tcp_runner_rejects_nonempty_and_wrong_storage() -> None:
    require_empty_sqlite(empty_status())
    for key, value in [
        ("mode", "s3"), ("provider", "postgresql"), ("state", "unavailable"),
        ("records_count", 1), ("blobs_count", 1), ("records_count", False),
        ("blobs_count", None),
    ]:
        bad = {**empty_status(), key: value}
        with pytest.raises(RuntimeError, match="Refusing"):
            require_empty_sqlite(bad)


def test_tcp_runner_builds_valid_single_image_multipart_without_persisting() -> None:
    blob = b"\x89PNG\r\n\x1a\nunit-test"
    boundary, body = multipart(blob, "fault.png")
    assert boundary.startswith("idm-")
    assert body.startswith(("--" + boundary + "\r\n").encode())
    assert b'name="file"; filename="fault.png"' in body
    assert blob in body
    assert body.endswith(("\r\n--" + boundary + "--\r\n").encode())


def test_tcp_interruption_refuses_non_loopback_target() -> None:
    with pytest.raises(RuntimeError, match="loopback"):
        interrupt_multipart(
            "http://example.com:8000", "nonsecret-test-token",
            "22222222-2222-4222-8222-222222222222", b"test",
        )


def test_tcp_proxy_uses_random_loopback_listener() -> None:
    proxy, worker = start_proxy(
        1, "disposable-only-token", "/api/v1/projects/test-only/assets",
    )
    try:
        assert proxy.server_address[0] == "127.0.0.1"
        assert proxy.server_port not in (8000, 5173)
        assert worker.is_alive()
        assert proxy.upload_status == 0
        assert not proxy.upload_committed.is_set()
    finally:
        proxy.shutdown()
        proxy.server_close()
        worker.join(timeout=3)
    assert not worker.is_alive()
