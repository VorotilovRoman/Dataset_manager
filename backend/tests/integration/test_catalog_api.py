"""HTTP acceptance for real stage-2 catalog CRUD in SQLite mode.

S3 parity is a separate stage 2.2 acceptance item and is not claimed here.
"""
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

TOKEN = "test-token-change-me-123"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def make_client(tmp_path):
    settings = Settings(
        _env_file=None, storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'catalog_api.sqlite3'}",
        api_token=TOKEN,
    )
    return TestClient(create_app(settings))


def test_project_and_class_rest_lifecycle(tmp_path):
    with make_client(tmp_path) as client:
        assert client.get("/api/v1/projects").status_code == 401
        created_domain = client.post("/api/v1/domains", headers=AUTH, json={
            "name": "Контроль", "slug": "weld", "description": None,
        })
        assert created_domain.status_code == 201, created_domain.text
        domain_id = created_domain.json()["id"]
        created = client.post("/api/v1/projects", headers=AUTH, json={
            "name": "Проект", "slug": "weld-inspection", "domain_id": domain_id,
        })
        assert created.status_code == 201, created.text
        project = created.json()
        project_id = project["id"]
        assert created.headers["Location"] == f"/api/v1/projects/{project_id}"
        assert created.headers["ETag"] == '"rev-1"'
        resp = client.get(f"/api/v1/projects/{project_id}", headers=AUTH)
        assert resp.status_code == 200
        assert resp.headers["ETag"] == '"rev-1"'
        page = client.get("/api/v1/projects?limit=1&offset=0&q=ПРОЕКТ", headers=AUTH)
        assert page.status_code == 200, page.text
        assert page.json()["total"] == 1

        assert client.patch(f"/api/v1/projects/{project_id}", headers=AUTH,
                            json={"name": "New"}).status_code == 428
        edited = client.patch(f"/api/v1/projects/{project_id}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }, json={"name": "Изменённый", "domain_id": None})
        assert edited.status_code == 200, edited.text
        assert edited.headers["ETag"] == '"rev-2"'
        assert edited.json()["domain_id"] is None
        stale = client.patch(f"/api/v1/projects/{project_id}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }, json={"name": "Старый"})
        assert stale.status_code == 412
        assert stale.json()["error"]["code"] == "REVISION_MISMATCH"

        klass = client.post(f"/api/v1/projects/{project_id}/classes", headers=AUTH, json={
            "name": "Трещина", "code": "CRACK", "kind": "object",
            "color_hex": "#11aaff",
        })
        assert klass.status_code == 201, klass.text
        klass_id = klass.json()["id"]
        assert klass.json()["color_hex"] == "#11AAFF"
        assert client.get(f"/api/v1/projects/{project_id}/classes", headers=AUTH).json()["total"] == 1
        assert client.delete(f"/api/v1/classes/{klass_id}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }).status_code == 204
        assert client.get(f"/api/v1/classes/{klass_id}", headers=AUTH).json()["is_active"] is False
        assert client.get(f"/api/v1/projects/{project_id}/classes", headers=AUTH).json()["total"] == 0

        deleted = client.delete(f"/api/v1/projects/{project_id}", headers={
            **AUTH, "If-Match": '"rev-2"',
        })
        assert deleted.status_code == 204
        assert not deleted.content
        assert client.get(f"/api/v1/projects/{project_id}", headers=AUTH).status_code == 404
        assert client.post("/api/v1/projects", headers=AUTH, json={
            "name": "Try same slug", "slug": "weld-inspection",
        }).status_code == 409


def test_invalid_body_and_domain_conflicts(tmp_path):
    with make_client(tmp_path) as client:
        assert client.post("/api/v1/projects", headers=AUTH, json={
            "name": "", "slug": "BAD SLUG",
        }).status_code == 422
        a = client.post("/api/v1/domains", headers=AUTH, json={
            "name": "Parent", "slug": "parent",
        })
        b = client.post("/api/v1/domains", headers=AUTH, json={
            "name": "Child", "slug": "child", "parent_id": a.json()["id"],
        })
        assert a.status_code == b.status_code == 201
        assert client.patch(f"/api/v1/domains/{a.json()['id']}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }, json={"parent_id": b.json()["id"]}).status_code == 409
        assert client.delete(f"/api/v1/domains/{a.json()['id']}", headers={
            **AUTH, "If-Match": '"rev-1"',
        }).status_code == 409
        assert client.get("/api/v1/projects?limit=0", headers=AUTH).status_code == 422


def test_openapi_catalog_is_documented(tmp_path):
    with make_client(tmp_path) as client:
        spec = client.get("/openapi.json").json()
        for path in ("/api/v1/domains", "/api/v1/projects",
                     "/api/v1/projects/{project_id}",
                     "/api/v1/projects/{project_id}/classes"):
            assert path in spec["paths"]
