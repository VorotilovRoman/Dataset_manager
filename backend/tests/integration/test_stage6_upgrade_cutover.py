from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.integration.test_s3_asset_api import s3_client
from tests.support.stage6_upgrade_cutover import exercise_cutover


def test_legacy_cutover_and_prewrite_rollback(monkeypatch, tmp_path):
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    exercise_cutover(backend, lambda: s3_client(monkeypatch, fake), tmp_path, monkeypatch, rollback=True)


def test_legacy_cutover_refuses_rollback_after_v2_write(monkeypatch, tmp_path):
    fake = MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    exercise_cutover(backend, lambda: s3_client(monkeypatch, fake), tmp_path, monkeypatch, rollback=False)
