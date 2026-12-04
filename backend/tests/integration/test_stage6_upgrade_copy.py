import pytest

from app.storage.s3.backend import S3Backend
from app.storage.s3 import dataset_upgrade_copy as copy
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.integration.test_s3_asset_api import s3_client
from tests.support.stage6_corpus import exercise as golden
from tests.support.stage6_upgrade_copy import exercise_copy, snapshot


def test_legacy_backup_and_resumable_stage(monkeypatch, tmp_path):
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    exercise_copy(backend, lambda: s3_client(monkeypatch, fake), tmp_path, monkeypatch)


def test_legacy_backup_disk_failure_is_not_complete(monkeypatch, tmp_path):
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    golden(lambda: s3_client(monkeypatch, fake))
    before = snapshot(backend)
    root = tmp_path / "incomplete"
    def disk_failure(*args, **kwargs):
        raise OSError("simulated disk failure before manifest")
    monkeypatch.setattr(copy, "_write_file", disk_failure)
    with pytest.raises(OSError, match="simulated disk failure"):
        copy.create_legacy_backup(backend, root)
    assert not (root / "manifest.json").exists()
    with pytest.raises(ValueError, match="Incomplete"):
        copy.stage_legacy_upgrade(backend, root)
    assert snapshot(backend) == before
