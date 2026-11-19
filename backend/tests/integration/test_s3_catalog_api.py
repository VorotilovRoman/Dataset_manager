"""Stage 2.2 HTTP integration: the *same* REST API runs on S3, without SQL."""
from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings

AUTH = {"Authorization": "Bearer test-token-change-me-123"}


def _client(monkeypatch, fake):
    from app import main as main_module
    monkeypatch.setattr(
        main_module, "make_storage_backend",
        lambda settings: S3Backend(settings, client=fake),
    )
    return TestClient(create_app(s3_settings()))


def test_s3_http_catalog_crud_pagination_etag_and_restart(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    fake = MemoryS3Client()
    with _client(monkeypatch, fake) as client:
        assert client.get("/api/v1/projects").status_code == 401
        area = client.post("/api/v1/domains", headers=AUTH, json={
            "name": "Проверка", "slug": "inspection-domain",
        })
        assert area.status_code == 201, area.text
        area_id = area.json()["id"]
        project = client.post("/api/v1/projects", headers=AUTH, json={
            "name": "Проект", "slug": "inspection", "domain_id": area_id,
        })
        assert project.status_code == 201, project.text
        project_id = project.json()["id"]
        assert project.headers["ETag"] == '"rev-1"'
        assert project.headers["Location"] == f"/api/v1/projects/{project_id}"
        assert client.post("/api/v1/projects", headers=AUTH, json={
            "name": "Дубликат", "slug": "inspection",
        }).status_code == 409
        assert client.get("/api/v1/projects?q=ПРОЕКТ&limit=1", headers=AUTH).json()["total"] == 1
        assert client.patch(f"/api/v1/projects/{project_id}", headers=AUTH, json={
            "name": "No precondition",
        }).status_code == 428
        changed = client.patch(f"/api/v1/projects/{project_id}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }, json={"name": "Проект обновлён"})
        assert changed.status_code == 200, changed.text
        assert changed.headers["ETag"] == '"rev-2"'
        assert client.patch(f"/api/v1/projects/{project_id}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }, json={"name": "Старые данные"}).status_code == 412
        klass = client.post(f"/api/v1/projects/{project_id}/classes", headers=AUTH, json={
            "name": "Трещина", "code": "CRACK", "color_hex": "#aa11bb", "kind": "object",
        })
        assert klass.status_code == 201, klass.text
        klass_id = klass.json()["id"]
        assert klass.json()["color_hex"] == "#AA11BB"
        assert client.get(f"/api/v1/projects/{project_id}/classes?sort=code",
                          headers=AUTH).json()["total"] == 1

    # Reconstruct both the ASGI app and the S3 RAM index from the same bucket.
    with _client(monkeypatch, fake) as restarted:
        item = restarted.get(f"/api/v1/projects/{project_id}", headers=AUTH)
        assert item.status_code == 200
        assert item.json()["name"] == "Проект обновлён"
        assert item.json()["revision"] == 2
        assert restarted.get(f"/api/v1/classes/{klass_id}", headers=AUTH).status_code == 200
        assert restarted.get(f"/api/v1/domains/{area_id}", headers=AUTH).status_code == 200
        assert restarted.delete(f"/api/v1/classes/{klass_id}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }).status_code == 204
        assert restarted.get(f"/api/v1/classes/{klass_id}",
                             headers=AUTH).json()["is_active"] is False
        assert restarted.delete(f"/api/v1/projects/{project_id}", headers={
            **AUTH, "If-Match": '"rev-2"',
        }).status_code == 204
        assert restarted.get(f"/api/v1/projects/{project_id}", headers=AUTH).status_code == 404
        assert restarted.post("/api/v1/projects", headers=AUTH, json={
            "name": "Not allowed", "slug": "inspection",
        }).status_code == 409

    assert list(tmp_path.iterdir()) == []  # S3 only, never local database
    assert all(not x.endswith(".sqlite3") for x in fake.objects)
