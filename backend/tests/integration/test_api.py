from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

TOKEN = "test-token-change-me-123"


def test_api_auth_health_status_and_self_test(tmp_path: Path):
    settings = Settings(_env_file=None, storage_mode="sql", database_url=f"sqlite:///{tmp_path / 'api.sqlite3'}", api_token=TOKEN)
    with TestClient(create_app(settings)) as client:
        live = client.get("/api/v1/health/live")
        assert live.status_code == 200
        assert live.json() == {"status": "alive"}
        assert "X-Request-ID" in live.headers
        assert client.get("/api/v1/health/ready").json() == {"status": "ready"}
        unauth = client.get("/api/v1/storage/status")
        assert unauth.status_code == 401
        assert "request_id" in unauth.json()
        headers = {"Authorization": f"Bearer {TOKEN}"}
        status = client.get("/api/v1/storage/status", headers=headers)
        assert status.status_code == 200
        assert status.json()["provider"] == "sqlite"
        result = client.post("/api/v1/storage/self-test", headers=headers)
        assert result.status_code == 200
        assert result.json()["metadata_valid"] is True
        assert result.json()["binary_valid"] is True
        assert status.json()["details"]["binary_location"] == "sql_largebinary"


def test_api_does_not_expose_credentials(tmp_path: Path):
    settings = Settings(_env_file=None, storage_mode="sql", database_url=f"sqlite:///{tmp_path / 'safe.sqlite3'}", api_token=TOKEN)
    with TestClient(create_app(settings)) as client:
        text = client.get("/api/v1/storage/status", headers={"Authorization": f"Bearer {TOKEN}"}).text
        assert TOKEN not in text
        assert "password" not in text.lower()
