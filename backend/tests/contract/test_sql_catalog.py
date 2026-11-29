"""Stage 2.1 SQL repository behavior on a real migrated SQLite database."""
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.domain.catalog import CatalogError
from app.storage.contracts.repositories import CatalogListQuery
from app.storage.sql.backend import SQLBackend
from app.storage.sql.catalog_repository import SQLCatalogRepository
from app.storage.sql.models import audit_events, projects


@pytest.fixture
def sql_catalog(tmp_path):
    url = f"sqlite:///{tmp_path / 'catalog.sqlite3'}"
    storage = SQLBackend(Settings(
        _env_file=None, storage_mode="sql",
        database_url=url, api_token="test-token-for-catalog",
    ))
    storage.initialize()
    try:
        yield SQLCatalogRepository(storage.engine), url
    finally:
        storage.close()


def domain_data(slug="weld", parent_id=None):
    return {"name": "Сварные соединения", "slug": slug,
            "parent_id": parent_id, "description": "Контроль"}


def project_data(slug="inspection", domain_id=None):
    return {"name": "Контроль", "slug": slug,
            "domain_id": domain_id, "description": "Тестовая запись"}


def class_data(code="DEFECT"):
    return {"name": "Дефект", "code": code,
            "color_hex": "#FF00AA", "kind": "object"}


def status(error):
    return error.value.status


def test_domain_create_parent_pagination_revision_and_references(sql_catalog):
    repo, _ = sql_catalog
    parent = repo.create_domain(domain_data())
    child = repo.create_domain(domain_data("child", parent.id))
    assert child.parent_id == parent.id
    assert repo.get_domain(child.id) == child
    assert repo.list_domains(CatalogListQuery(
        parent_id=parent.id, limit=1, offset=0,
    )).total == 1
    with pytest.raises(CatalogError) as exc:
        repo.patch_domain(parent.id, {"parent_id": child.id}, 1)
    assert status(exc) == 409
    with pytest.raises(CatalogError) as exc:
        repo.create_domain(domain_data("weld"))
    assert status(exc) == 409
    with pytest.raises(CatalogError) as exc:
        repo.delete_domain(parent.id, 1)
    assert status(exc) == 409
    updated = repo.patch_domain(parent.id, {"name": "Другая область"}, 1)
    assert updated.revision == 2
    with pytest.raises(CatalogError) as exc:
        repo.patch_domain(parent.id, {"name": "Old version"}, 1)
    assert status(exc) == 412
    repo.delete_domain(child.id, 1)
    assert repo.get_domain(child.id) is None
    repo.delete_domain(parent.id, 2)


def test_project_crud_search_soft_delete_and_persistent_slug(sql_catalog):
    repo, _ = sql_catalog
    area = repo.create_domain(domain_data())
    project = repo.create_project(project_data(domain_id=area.id))
    assert repo.get_project(project.id).slug == "inspection"
    page = repo.list_projects(CatalogListQuery(q="КОНТРОЛЬ", domain_id=area.id))
    assert page.total == 1
    assert page.items[0].id == project.id
    updated = repo.patch_project(
        project.id, {"name": "Контроль 2", "domain_id": None}, 1,
    )
    assert updated.revision == 2
    assert updated.domain_id is None
    with pytest.raises(CatalogError) as exc:
        repo.delete_project(project.id, 1)
    assert status(exc) == 412
    repo.delete_project(project.id, 2)
    assert repo.get_project(project.id) is None
    assert repo.list_projects(CatalogListQuery()).total == 0
    with pytest.raises(CatalogError) as exc:
        repo.delete_project(project.id, 3)
    assert status(exc) == 404
    with pytest.raises(CatalogError) as exc:
        repo.create_project(project_data(slug="inspection"))
    assert status(exc) == 409


def test_invalid_relation_and_audit_are_transactional(sql_catalog, monkeypatch):
    repo, _ = sql_catalog
    with pytest.raises(CatalogError) as exc:
        repo.create_project(project_data(domain_id=uuid4()))
    assert status(exc) == 422
    with repo.engine.connect() as conn:
        before = conn.scalar(select(func.count()).select_from(audit_events))
    def fail_audit(conn, action, kind, entity_id):
        raise RuntimeError("simulated audit failure")
    monkeypatch.setattr(repo, "_audit", fail_audit)
    with pytest.raises(RuntimeError, match="audit failure"):
        repo.create_project(project_data(slug="rollback"))
    with repo.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(projects)) == 0
        assert conn.scalar(select(func.count()).select_from(audit_events)) == before


def test_class_create_update_archive_and_read_archived(sql_catalog):
    repo, _ = sql_catalog
    project = repo.create_project(project_data())
    klass = repo.create_class(project.id, class_data())
    assert klass.is_active is True
    assert repo.get_class(klass.id).code == "DEFECT"
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code",
    )).total == 1
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code", q="crack",
    )).total == 0  # code is DEFECT in this fixture
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code", q="defect",
    )).total == 1
    with pytest.raises(CatalogError) as exc:
        repo.create_class(project.id, class_data())
    assert status(exc) == 409
    changed = repo.patch_class(klass.id, {"name": "Трещина"}, 1)
    assert changed.revision == 2
    repo.archive_class(klass.id, 2)
    archived = repo.get_class(klass.id)
    assert archived.is_active is False
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code",
    )).total == 0
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code", include_inactive=True,
    )).total == 1
    with pytest.raises(CatalogError) as exc:
        repo.archive_class(klass.id, 3)
    assert status(exc) == 409
    with pytest.raises(CatalogError) as exc:
        repo.patch_class(klass.id, {"name": "Нельзя"}, 3)
    assert status(exc) == 409


def test_records_survive_restart(sql_catalog):
    repo, url = sql_catalog
    created = repo.create_project(project_data())
    second = SQLBackend(Settings(
        _env_file=None, storage_mode="sql",
        database_url=url, api_token="test-token-for-catalog",
    ))
    try:
        second.initialize()
        assert SQLCatalogRepository(second.engine).get_project(created.id).name == "Контроль"
    finally:
        second.close()
