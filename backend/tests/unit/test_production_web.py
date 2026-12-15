"""Production UI must never mask API errors or require a frontend server."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.production_web import mount_production_web


def test_production_web_isolated_from_api(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "main.js").write_text("console.log('idm')", encoding="utf-8")
    (tmp_path / "index.html").write_text("<html>IDM</html>", encoding="utf-8")
    (tmp_path / ".env").write_text("private", encoding="utf-8")
    app = FastAPI()

    @app.get("/api/v1/example")
    def example():
        return {"ok": True}

    schema = app.openapi()
    mount_production_web(app, tmp_path)
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert response.text == "<html>IDM</html>"
        assert response.headers["cache-control"] == "no-store"
        assert client.head("/").status_code == 200
        assert client.get("/assets/main.js").text == "console.log('idm')"
        assert client.get("/api/v1/example").json() == {"ok": True}
        assert client.get("/api/v1/unknown").status_code == 404
        assert client.post("/api/v1/example").status_code == 405
        assert client.get("/assets/unknown.js").status_code == 404
        assert client.get("/.env").status_code == 404
        assert client.get("/assets/%2e%2e/.env").status_code == 404
        assert client.get("/openapi.json").json() == schema


def test_incomplete_distribution_rejected(tmp_path):
    app = FastAPI()
    with pytest.raises(ValueError, match="Incomplete"):
        mount_production_web(app, tmp_path)
