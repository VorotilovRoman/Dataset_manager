from types import SimpleNamespace

import pytest

from app.storage.s3.backend import S3Backend
from app.storage.s3.dataset_layout import activate_empty, marker, select_layout
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_dataset_publication import _unannotated
from tests.support.stage6_layout import exercise_layout


def test_v2_explicit_layout_and_corruption(monkeypatch):
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    exercise_layout(backend, lambda: s3_client(monkeypatch, fake))


def test_v2_activation_refuses_populated_legacy(monkeypatch):
    fake = MemoryS3Client()
    with s3_client(monkeypatch, fake) as client:
        _unannotated(client)
    backend = S3Backend(s3_settings(), client=fake)
    before = dict(fake.objects)
    assert select_layout(backend) is None
    with pytest.raises(ValueError, match="empty dataset namespace"):
        activate_empty(backend)
    assert marker(backend) is None and fake.objects == before


def test_v2_activation_requires_initialized_storage():
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    from botocore.exceptions import ClientError
    with pytest.raises(ClientError):
        activate_empty(backend)
    assert not fake.objects and not fake.bucket_exists
