from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings


def test_s3_api_uses_only_s3_storage(monkeypatch, tmp_path):
    from app import main as main_module
    fake = MemoryS3Client()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main_module, "make_storage_backend", lambda settings: S3Backend(settings, client=fake))
    with TestClient(create_app(s3_settings())) as client:
        assert client.get("/api/v1/health/ready").json()["status"] == "ready"
        headers = {"Authorization": "Bearer test-token-change-me-123"}
        status = client.get("/api/v1/storage/status", headers=headers)
        assert status.status_code == 200
        assert status.json()["mode"] == "s3"
        assert client.post("/api/v1/storage/self-test", headers=headers).json()["ok"] is True
    assert set(fake.objects) == {"idm/v1/system/schema.json"}
    assert list(tmp_path.iterdir()) == []
