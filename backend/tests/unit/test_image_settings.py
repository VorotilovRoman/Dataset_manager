"""Stage 3 upload limits are explicit, configurable and validated."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_stage3_default_resource_limits(monkeypatch):
    for name in (
        "MAX_UPLOAD_BYTES", "MAX_BATCH_BYTES", "MAX_BATCH_FILES",
        "MAX_IMAGE_PIXELS", "MAX_IMAGE_FRAMES", "THUMBNAIL_MAX_EDGE",
        "MAX_HTTP_MULTIPART_OVERHEAD_BYTES",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None, api_token="stage3-test-token-1234")
    assert settings.max_upload_bytes == 128 * 1024 * 1024
    assert settings.max_batch_bytes == 512 * 1024 * 1024
    assert settings.max_batch_files == 20
    assert settings.max_http_multipart_overhead_bytes == 1024 * 1024
    assert settings.max_image_pixels == 80_000_000
    assert settings.max_image_frames == 32
    assert settings.thumbnail_max_edge == 320


@pytest.mark.parametrize(("field", "value"), [
    ("max_upload_bytes", 0),
    ("max_batch_bytes", 0),
    ("max_batch_files", 101),
    ("max_image_pixels", 0),
    ("max_http_multipart_overhead_bytes", 0),
    ("max_image_frames", 0),
    ("thumbnail_max_edge", 3),
])
def test_stage3_resource_limits_reject_unsafe_values(field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_token="stage3-test-token-1234", **{field: value})
