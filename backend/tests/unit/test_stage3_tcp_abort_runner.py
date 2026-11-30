"""Safety checks for the disposable Stage 3-I real TCP fault runner.

No network writes, backend, Docker, real S3 or working database.
"""
from __future__ import annotations

import pytest

from scripts.run_stage3_tcp_abort_sqlite import (
    interrupt_multipart, multipart, require_empty_sqlite, start_proxy,
    require_deduplicated_uploads, FaultProxy,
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

def test_tcp_concurrent_reuse_rejects_duplicate_asset_or_link() -> None:
    correct = {"asset": {"id": "test-id"}, "link_created": False}
    require_deduplicated_uploads([correct.copy(), correct.copy()], "test-id")
    for invalid in (
        [],
        [correct],
        [correct, {"asset": {"id": "other"}, "link_created": False}],
        [correct, {"asset": {"id": "test-id"}, "link_created": True}],
        [correct, {"asset": None, "link_created": False}],
    ):
        with pytest.raises(AssertionError):
            require_deduplicated_uploads(invalid, "test-id")


def test_tcp_proxy_fault_modes_are_isolated_and_released() -> None:
    assert FaultProxy.protocol_version == "HTTP/1.0"
    proxy, thread = start_proxy(1, "test-only-token", "/api/v1/projects/test/assets")
    try:
        assert proxy.download_mode == "stall"
        assert proxy.download_path == ""
        assert proxy.upload_status == 0
        proxy.download_mode = "truncate"
        assert proxy.download_mode == "truncate"
        assert not proxy.download_release.is_set()
    finally:
        proxy.download_release.set()
        proxy.shutdown()
        proxy.server_close()
        thread.join(timeout=3)
    assert not thread.is_alive()

def test_tcp_cancel_requires_reading_body_phase_not_just_proxy_first_chunk() -> None:
    from frontend_2.app.api.transfer import TransferControl
    control = TransferControl(max_seconds=10)
    assert not control.wait_until_reading_body(0)
    control.mark_reading_body()
    assert control.wait_until_reading_body(0)
    control.cancel()
    assert control.cancelled


def test_tcp_pre_cancelled_transfer_never_announces_body_reading() -> None:
    from frontend_2.app.api.client import ApiError
    from frontend_2.app.api.transfer import TransferControl

    control = TransferControl(max_seconds=5)
    control.cancel()
    with pytest.raises(ApiError) as failure:
        control.mark_reading_body()
    assert failure.value.code == "TRANSFER_CANCELLED"
    assert not control.wait_until_reading_body(0)
