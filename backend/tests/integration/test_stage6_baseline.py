"""Golden Stage5 contract before Stage6 storage changes."""
from tests.contract.test_s3_storage import MemoryS3Client
from tests.integration.test_s3_asset_api import s3_client
from tests.integration.test_asset_api import make_client
from tests.support.stage6_corpus import exercise


def test_stage6_sqlite_golden(tmp_path):
    exercise(lambda: make_client(tmp_path))


def test_stage6_fake_s3_golden(monkeypatch):
    fake = MemoryS3Client()
    exercise(lambda: s3_client(monkeypatch, fake))
