"""Stage 2.3: one HTTP contract shared by SQLite, PostgreSQL and autonomous S3.

The PostgreSQL variant is intentionally restricted to the dedicated CI-only
database via the existing pg_schema fixture. The default Windows run checks
SQLite and an S3-compatible in-memory API; real SILO remains in Compose CI.
"""
from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.storage.s3.backend import S3Backend
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings
from tests.integration.test_postgres_stage2_catalog import pg_schema  # noqa: F401

AUTH = {"Authorization": "Bearer test-token-change-me-123"}
ETAG1 = {"If-Match": '"rev-1"'}
ETAG2 = {"If-Match": '"rev-2"'}


@pytest.fixture(params=["sqlite", "s3"])
def catalog_client(request, tmp_path, monkeypatch):
    """Two providers execute exactly the same REST assertions."""
    if request.param == "sqlite":
        settings = Settings(
            _env_file=None, storage_mode="sql",
            database_url=f"sqlite:///{tmp_path / 'stage2_api_parity.sqlite3'}",
            api_token="test-token-change-me-123",
        )
    else:
        from app import main as main_module
        fake = MemoryS3Client()
        monkeypatch.setattr(
            main_module, "make_storage_backend",
            lambda settings: S3Backend(settings, client=fake),
        )
        settings = s3_settings()
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def postgres_catalog_client(request):
    """Real PostgreSQL 17, isolated random schema, CI-only access guard."""
    storage = request.getfixturevalue("pg_schema")
    settings = Settings(
        _env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=storage.database_url,
        api_token="test-token-change-me-123",
    )
    # Reuse the isolated-schema URL only. The ASGI application constructs a
    # separate SQLBackend with the same migration/search_path configuration.
    with TestClient(create_app(settings)) as client:
        yield client


def assert_error(response, status, code=None):
    assert response.status_code == status, response.text
    payload = response.json()
    assert isinstance(payload["request_id"], str) and payload["request_id"]
    assert payload["error"]["message"]
    assert isinstance(payload["error"]["details"], dict)
    if code is not None:
        assert payload["error"]["code"] == code
    assert response.headers["X-Request-ID"] == payload["request_id"]


def request(client, method, url, *, body=None, if_match=None):
    headers = dict(AUTH)
    if if_match is not None:
        headers["If-Match"] = if_match
    return client.request(method, url, headers=headers, json=body)


def create(client, path, data, resource_path):
    response = request(client, "POST", path, body=data)
    assert response.status_code == 201, response.text
    item = response.json()
    UUID(item["id"])
    assert response.headers["ETag"] == '"rev-1"'
    assert response.headers["Location"] == f"/api/v1/{resource_path}/{item['id']}"
    assert item["revision"] == 1
    return item


def exercise_catalog(client):
    """Provider-agnostic exercise of success and negative REST contracts."""
    prefix = "/api/v1"
    assert_error(client.get(prefix + "/projects"), 401, "HTTP_401")
    assert client.get(prefix + "/projects", headers={"Authorization": "Bearer invalid"}).status_code == 401

    for invalid_path in ("/projects?limit=0", "/projects?limit=101", "/projects?offset=-1",
                         "/projects?limit=abc", "/projects?sort=unknown"):
        assert_error(request(client, "GET", prefix + invalid_path), 422)
    assert_error(request(client, "GET", prefix + "/projects/not-a-uuid"), 422)
    assert_error(request(client, "GET", prefix + "/classes/" + str(uuid4())), 404)
    assert_error(request(client, "GET", prefix + "/projects/" + str(uuid4())), 404)
    assert_error(request(client, "POST", prefix + "/projects",
                         body={"slug": "missing-name"}), 422)
    assert_error(request(client, "POST", prefix + "/projects",
                         body={"name": "Unexpected", "slug": "extra", "revision": 10}), 422)

    parent = create(client, prefix + "/domains", {
        "name": "  ＳＶＡＲＫＡ  ", "slug": "weld", "description": "  Линия  ",
    }, "domains")
    assert parent["name"] == "SVARKA"
    assert parent["description"] == "Линия"
    child = create(client, prefix + "/domains", {
        "name": "Область", "slug": "child", "parent_id": parent["id"],
    }, "domains")
    assert_error(request(client, "POST", prefix + "/domains",
                         body={"name": "Duplicate", "slug": "weld"}), 409)
    assert_error(request(client, "POST", prefix + "/domains",
                         body={"name": "Missing parent", "slug": "orphan",
                               "parent_id": str(uuid4())}), 422, "INVALID_RELATION")
    domains = request(client, "GET", prefix + "/domains?parent_id=" + parent["id"])
    assert domains.status_code == 200
    assert domains.json()["total"] == 1
    assert domains.json()["items"][0]["id"] == child["id"]
    assert_error(request(client, "PATCH", prefix + "/domains/" + parent["id"],
                         body={"parent_id": child["id"]}, if_match='"rev-1"'), 409)
    assert_error(request(client, "DELETE", prefix + "/domains/" + parent["id"],
                         if_match='"rev-1"'), 409)
    updated_domain = request(client, "PATCH", prefix + "/domains/" + child["id"],
                             body={"description": None, "name": "Изменено"},
                             if_match='"rev-1"')
    assert updated_domain.status_code == 200 and updated_domain.headers["ETag"] == '"rev-2"'
    assert_error(request(client, "PATCH", prefix + "/domains/" + child["id"],
                         body={"name": "Old"}, if_match='"rev-1"'), 412, "REVISION_MISMATCH")

    root = create(client, prefix + "/projects", {
        "name": "СВАРКА", "slug": "alpha", "domain_id": parent["id"], "description": None,
    }, "projects")
    second = create(client, prefix + "/projects", {
        "name": "СВАРКА", "slug": "bravo", "domain_id": parent["id"],
    }, "projects")
    third = create(client, prefix + "/projects", {
        "name": "Контроль", "slug": "charlie",
    }, "projects")
    assert_error(request(client, "POST", prefix + "/projects",
                         body={"name": "Duplicate", "slug": "alpha"}), 409)
    assert_error(request(client, "POST", prefix + "/projects",
                         body={"name": "Invalid relation", "slug": "unrelated",
                               "domain_id": str(uuid4())}), 422, "INVALID_RELATION")

    page = request(client, "GET", prefix + "/projects?limit=1&offset=1&sort=slug")
    assert page.status_code == 200
    assert (page.json()["total"], page.json()["limit"], page.json()["offset"]) == (3, 1, 1)
    assert [x["slug"] for x in page.json()["items"]] == ["bravo"]
    descending = request(client, "GET", prefix + "/projects?sort=-slug")
    assert [x["slug"] for x in descending.json()["items"]] == [
        "charlie", "bravo", "alpha",
    ]
    text_search = request(client, "GET", prefix + "/projects?q=сварка&sort=slug")
    assert text_search.json()["total"] == 2
    assert [x["slug"] for x in text_search.json()["items"]] == ["alpha", "bravo"]
    filtered = request(client, "GET", prefix + "/projects?domain_id=" + parent["id"])
    assert filtered.json()["total"] == 2

    root_url = prefix + "/projects/" + root["id"]
    assert request(client, "GET", root_url).headers["ETag"] == '"rev-1"'
    assert_error(request(client, "PATCH", root_url, body={"name": "no header"}),
                 428, "PRECONDITION_REQUIRED")
    assert_error(request(client, "PATCH", root_url, body={"name": "bad header"},
                         if_match="rev-1"), 422, "INVALID_ETAG")
    assert_error(request(client, "PATCH", root_url, body={},
                         if_match='"rev-1"'), 422)
    assert_error(request(client, "PATCH", root_url, body={"name": None},
                         if_match='"rev-1"'), 422)
    assert_error(request(client, "PATCH", root_url, body={"unknown": 1},
                         if_match='"rev-1"'), 422)
    changed = request(client, "PATCH", root_url,
                      body={"name": "Новая сварка", "domain_id": None},
                      if_match='"rev-1"')
    assert changed.status_code == 200, changed.text
    assert changed.json()["domain_id"] is None
    assert changed.headers["ETag"] == '"rev-2"'
    assert_error(request(client, "PATCH", root_url, body={"name": "stale"},
                         if_match='"rev-1"'), 412, "REVISION_MISMATCH")
    assert_error(request(client, "PATCH", root_url, body={"slug": "bravo"},
                         if_match='"rev-2"'), 409)
    assert request(client, "GET", root_url).json()["revision"] == 2

    class_url = prefix + "/projects/" + root["id"] + "/classes"
    klass = create(client, class_url, {
        "name": "Трещина", "code": "CRACK", "color_hex": "#aabbcc", "kind": "object",
    }, "classes")
    assert klass["color_hex"] == "#AABBCC"
    assert_error(request(client, "POST", class_url, body={
        "name": "Duplicate", "code": "CRACK", "color_hex": "#000000",
    }), 409)
    assert_error(request(client, "POST", class_url, body={
        "name": "Bad color", "code": "BAD", "color_hex": "#123",
    }), 422)
    assert_error(request(client, "POST", class_url, body={
        "name": "Bad kind", "code": "BAD", "color_hex": "#abcdef", "kind": "segment",
    }), 422)
    assert_error(request(client, "POST", prefix + "/projects/" + str(uuid4()) +
                         "/classes", body={"name": "X", "code": "X", "color_hex": "#112233"}), 404)

    klass_get = request(client, "GET", prefix + "/classes/" + klass["id"])
    assert klass_get.status_code == 200 and klass_get.headers["ETag"] == '"rev-1"'
    class_page = request(client, "GET", class_url + "?q=crack&sort=code")
    assert class_page.json()["total"] == 1
    assert_error(request(client, "GET", class_url + "?sort=created_at"), 422)
    class_edit = request(client, "PATCH", prefix + "/classes/" + klass["id"],
                         body={"name": "Пора", "color_hex": "#1122ab"},
                         if_match='"rev-1"')
    assert class_edit.status_code == 200 and class_edit.headers["ETag"] == '"rev-2"'
    assert class_edit.json()["color_hex"] == "#1122AB"
    assert_error(request(client, "DELETE", prefix + "/classes/" + klass["id"],
                         if_match='"rev-1"'), 412, "REVISION_MISMATCH")
    archived = request(client, "DELETE", prefix + "/classes/" + klass["id"],
                       if_match='"rev-2"')
    assert archived.status_code == 204 and archived.content == b""
    assert request(client, "GET", prefix + "/classes/" + klass["id"]).json()["is_active"] is False
    assert request(client, "GET", class_url).json()["total"] == 0
    assert request(client, "GET", class_url + "?include_inactive=true").json()["total"] == 1
    assert_error(request(client, "DELETE", prefix + "/classes/" + klass["id"],
                         if_match='"rev-3"'), 409)

    assert_error(request(client, "DELETE", root_url), 428)
    deleted = request(client, "DELETE", root_url, if_match='"rev-2"')
    assert deleted.status_code == 204 and deleted.content == b""
    assert_error(request(client, "GET", root_url), 404)
    assert_error(request(client, "GET", prefix + "/classes/" + klass["id"]), 404)
    assert_error(request(client, "DELETE", root_url, if_match='"rev-3"'), 404)
    assert_error(request(client, "POST", prefix + "/projects",
                         body={"name": "Old slug", "slug": "alpha"}), 409)
    assert request(client, "GET", prefix + "/projects").json()["total"] == 2

    assert_error(request(client, "DELETE", prefix + "/domains/" + parent["id"],
                         if_match='"rev-1"'), 409)
    assert request(client, "DELETE", prefix + "/domains/" + child["id"],
                   if_match='"rev-2"').status_code == 204
    assert_error(request(client, "GET", prefix + "/domains/" + child["id"]), 404)
    # Another live project still references the parent domain.
    assert_error(request(client, "DELETE", prefix + "/domains/" + parent["id"],
                         if_match='"rev-1"'), 409)
    # Exercise all collection routing without hardcoding generated UUIDs.
    assert request(client, "GET", prefix + "/projects/" + third["id"]).status_code == 200
    assert request(client, "GET", prefix + "/projects/" + second["id"]).status_code == 200


def test_rest_catalog_sqlite_and_s3_parity(catalog_client):
    exercise_catalog(catalog_client)


def test_openapi_and_cors_contract(catalog_client):
    spec = catalog_client.get("/openapi.json").json()
    expected = {
        "/api/v1/domains": {"get", "post"},
        "/api/v1/domains/{domain_id}": {"get", "patch", "delete"},
        "/api/v1/projects": {"get", "post"},
        "/api/v1/projects/{project_id}": {"get", "patch", "delete"},
        "/api/v1/projects/{project_id}/classes": {"get", "post"},
        "/api/v1/classes/{class_id}": {"get", "patch", "delete"},
    }
    assert set(expected) <= spec["paths"].keys()
    assert sum(len(operations) for operations in expected.values()) == 15
    for path, operations in expected.items():
        assert operations <= spec["paths"][path].keys()
        for operation in operations:
            responses = spec["paths"][path][operation]["responses"]
            assert {"401", "404", "409", "412", "422", "428", "503"} <= responses.keys()
            assert responses["422"]["content"]["application/json"]["schema"]
    preflight = catalog_client.options("/api/v1/projects/00000000-0000-4000-8000-000000000000", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": "authorization,content-type,if-match",
    })
    assert preflight.status_code == 200
    assert "if-match" in preflight.headers["access-control-allow-headers"].lower()
    response = request(catalog_client, "POST", "/api/v1/projects", body={
        "name": "Browser", "slug": "browser",
    })
    assert response.status_code == 201
    browser = catalog_client.get(
        "/api/v1/projects/" + response.json()["id"],
        headers={**AUTH, "Origin": "http://localhost:5173"},
    )
    assert browser.status_code == 200
    exposed = browser.headers["access-control-expose-headers"].lower()
    for name in ("etag", "location", "x-request-id"):
        assert name in exposed


def test_postgres_rest_catalog_parity(postgres_catalog_client):
    exercise_catalog(postgres_catalog_client)
