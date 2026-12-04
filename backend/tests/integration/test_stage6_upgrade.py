import pytest

from app.storage.s3.backend import S3Backend
from app.storage.s3.dataset_layout import activate_empty
from app.storage.s3.dataset_upgrade import plan_legacy_upgrade
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.integration.test_s3_asset_api import s3_client
from tests.support.stage6_upgrade import exercise_preflight


def test_legacy_upgrade_read_only_preflight(monkeypatch):
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    exercise_preflight(backend, lambda: s3_client(monkeypatch, fake))


def test_legacy_upgrade_refuses_activated_v2():
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    backend.initialize()
    activate_empty(backend)
    before = dict(fake.objects)
    with pytest.raises(ValueError, match="already activated"):
        plan_legacy_upgrade(backend)
    assert fake.objects == before


def test_legacy_upgrade_refuses_missing_source():
    from botocore.exceptions import ClientError
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    with pytest.raises(ClientError):
        plan_legacy_upgrade(backend)
    assert not fake.bucket_exists and not fake.objects
