"""Stage 2.2: autonomous S3/SILO catalog contract and recovery semantics.

A memory boto3 fake gives deterministic faults without requiring SQL or Docker.
Real S3/SILO verification is added separately to the isolated Compose matrix.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app.domain.catalog import CatalogError
from app.storage.contracts.repositories import CatalogListQuery
from app.storage.s3.backend import S3Backend
from app.storage.s3.catalog_repository import S3CatalogRepository
from tests.contract.test_s3_storage import MemoryS3Client, s3_settings


def make_repo(fake=None):
    fake = fake if fake is not None else MemoryS3Client()
    backend = S3Backend(s3_settings(), client=fake)
    backend.initialize()
    repo = S3CatalogRepository(backend)
    repo.initialize()
    return repo, fake


def domain(slug="weld", parent_id=None):
    return {"name": "Сварные соединения", "slug": slug,
            "parent_id": parent_id, "description": None}


def project(slug="inspection", domain_id=None):
    return {"name": "Контроль изделия", "slug": slug,
            "domain_id": domain_id, "description": None}


def klass(code="CRACK"):
    return {"name": "Трещина", "code": code,
            "kind": "object", "color_hex": "#AABBCC"}


def raises_status(number, callable_):
    with pytest.raises(CatalogError) as exc:
        callable_()
    assert exc.value.status == number, exc.value.code


def test_s3_catalog_domain_hierarchy_cycles_and_delete():
    repo, fake = make_repo()
    root = repo.create_domain(domain())
    child = repo.create_domain(domain("child", root.id))
    assert repo.get_domain(root.id).slug == "weld"
    assert repo.list_domains(CatalogListQuery(parent_id=root.id)).total == 1
    raises_status(409, lambda: repo.patch_domain(root.id, {"parent_id": child.id}, 1))
    raises_status(409, lambda: repo.delete_domain(root.id, 1))
    raises_status(409, lambda: repo.create_domain(domain()))
    raises_status(422, lambda: repo.create_domain(domain("missing-parent", uuid4())))
    new_parent = repo.patch_domain(root.id, {"name": "  Изменение  "}, 1)
    assert new_parent.revision == 2
    raises_status(412, lambda: repo.patch_domain(root.id, {"name": "stale"}, 1))
    repo.delete_domain(child.id, 1)
    assert repo.get_domain(child.id) is None
    repo.delete_domain(root.id, 2)
    assert repo.get_domain(root.id) is None
    # SQL physically deletes domains, so slug can be reused; S3 retains
    # tombstones without giving up that external contract.
    assert repo.create_domain(domain()).slug == "weld"
    assert any("/records/domains/" in key for key in fake.objects)


def test_s3_project_crud_search_soft_delete_and_reserved_slug():
    repo, fake = make_repo()
    area = repo.create_domain(domain())
    item = repo.create_project(project(domain_id=area.id))
    assert item.domain_id == area.id
    assert repo.get_project(item.id).revision == 1
    assert repo.list_projects(CatalogListQuery(
        q="ИЗДЕЛИЯ", domain_id=area.id,
    )).total == 1
    raises_status(422, lambda: repo.create_project(project("orphan", uuid4())))
    raises_status(409, lambda: repo.create_project(project()))
    updated = repo.patch_project(item.id, {"name": "Изменено", "domain_id": None}, 1)
    assert updated.revision == 2 and updated.domain_id is None
    raises_status(412, lambda: repo.patch_project(item.id, {"name": "stale"}, 1))
    repo.delete_project(item.id, 2)
    assert repo.get_project(item.id) is None
    assert repo.list_projects(CatalogListQuery()).total == 0
    raises_status(404, lambda: repo.delete_project(item.id, 3))
    raises_status(409, lambda: repo.create_project(project()))
    # Soft deletion is persistent, rather than deleting the underlying JSON.
    rows = [v for k, v in fake.objects.items() if "/records/projects/" in k]
    assert len(rows) == 1
    assert json.loads(rows[0])["deleted_at"] is not None


def test_s3_classes_archives_and_filters():
    repo, _ = make_repo()
    parent = repo.create_project(project())
    record = repo.create_class(parent.id, klass())
    assert repo.get_class(record.id).kind == "object"
    raises_status(409, lambda: repo.create_class(parent.id, klass()))
    assert repo.list_classes(CatalogListQuery(
        project_id=parent.id, sort="code", q="crack",
    )).total == 1
    changed = repo.patch_class(record.id, {"name": "Пора"}, 1)
    assert changed.revision == 2
    repo.archive_class(record.id, 2)
    assert repo.get_class(record.id).is_active is False
    assert repo.list_classes(CatalogListQuery(project_id=parent.id, sort="code")).total == 0
    assert repo.list_classes(CatalogListQuery(
        project_id=parent.id, sort="code", include_inactive=True,
    )).total == 1
    raises_status(409, lambda: repo.archive_class(record.id, 3))
    raises_status(409, lambda: repo.patch_class(record.id, {"name": "active"}, 3))
    repo.delete_project(parent.id, 1)
    assert repo.get_class(record.id) is None
    raises_status(404, lambda: repo.create_class(parent.id, klass("OTHER")))


def test_s3_index_rebuilt_after_restart_and_no_sql(monkeypatch):
    from app.storage.sql import backend as sql_module

    monkeypatch.setattr(sql_module, "SQLBackend", lambda *_: (
        _ for _ in ()
    ).throw(AssertionError("S3 touched SQL")))
    repo, fake = make_repo()
    area = repo.create_domain(domain())
    parent = repo.create_project(project(domain_id=area.id))
    record = repo.create_class(parent.id, klass())
    restarted, _ = make_repo(fake)
    assert restarted.get_domain(area.id).name == "Сварные соединения"
    assert restarted.get_project(parent.id).domain_id == area.id
    assert restarted.get_class(record.id).code == "CRACK"
    raises_status(409, lambda: restarted.create_domain(domain()))
    raises_status(409, lambda: restarted.create_project(project()))


def test_s3_pagination_stable_tie_breaker_and_unicode_search():
    repo, _ = make_repo()
    area = repo.create_domain(domain())
    records = [repo.create_project(project(
        slug=f"project-{i}", domain_id=area.id,
    )) for i in range(5)]
    # Force duplicate primary sort value (same name) to check id ascending.
    expected = sorted((r.id for r in records))
    query = CatalogListQuery(limit=2, offset=1, sort="-name", domain_id=area.id)
    page = repo.list_projects(query)
    assert page.total == 5
    assert [r.id for r in page.items] == expected[1:3]
    assert repo.list_projects(CatalogListQuery(q="КОНТРОЛЬ")).total == 5
    raises_status(422, lambda: repo.list_projects(CatalogListQuery(sort="invalid")))


def test_s3_revision_competition_single_winner():
    repo, _ = make_repo()
    item = repo.create_project(project())
    start = Barrier(2)

    def edit(name):
        start.wait(timeout=10)
        try:
            return repo.patch_project(item.id, {"name": name}, 1).revision
        except CatalogError as exc:
            return exc.status

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(edit, ("writer-a", "writer-b")))
    assert sorted(results) == [2, 412]
    assert repo.get_project(item.id).revision == 2


@pytest.mark.parametrize("fail_stage", ["journal", "entity", "audit", "delete"])
def test_s3_commit_failure_is_fail_closed_and_recovers(monkeypatch, fail_stage):
    repo, fake = make_repo()
    parent = repo.create_project(project())
    put = fake.put_object
    delete = fake.delete_object
    failures = {"seen": False}

    def faulty_put(*, Bucket, Key, Body, **kwargs):
        is_target = (
            fail_stage == "journal" and "/system/catalog/transactions/" in Key
            or fail_stage == "entity" and "/records/projects/" in Key
            or fail_stage == "audit" and "/records/audit/" in Key
        )
        if is_target and not failures["seen"]:
            failures["seen"] = True
            raise OSError("injected put_object failure")
        return put(Bucket=Bucket, Key=Key, Body=Body, **kwargs)

    def faulty_delete(*, Bucket, Key, **kwargs):
        if fail_stage == "delete" and "/system/catalog/transactions/" in Key and not failures["seen"]:
            failures["seen"] = True
            raise OSError("injected delete_object failure")
        return delete(Bucket=Bucket, Key=Key, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(fake, "put_object", faulty_put)
        patch.setattr(fake, "delete_object", faulty_delete)
        raises_status(503, lambda: repo.patch_project(parent.id, {"name": "Recovery"}, 1))
    assert failures["seen"]
    raises_status(503, lambda: repo.get_project(parent.id))
    raises_status(503, lambda: repo.create_domain(domain()))
    # A journal failure may mean the remote server never got the intent.
    # For entity/audit/delete failures, recovery must replay to completion.
    restarted, _ = make_repo(fake)
    name = restarted.get_project(parent.id).name
    assert name == ("Контроль изделия" if fail_stage == "journal" else "Recovery")
    assert restarted.get_project(parent.id).revision == (
        1 if fail_stage == "journal" else 2
    )
    assert not any("/system/catalog/transactions/" in k for k in fake.objects)
    assert restarted.create_domain(domain()).slug == "weld"


def test_s3_corrupt_document_fails_startup_without_repairing_user_data():
    repo, fake = make_repo()
    item = repo.create_project(project())
    key = f"idm/v1/records/projects/{item.id}.json"
    fake.objects[key] = b'{"bad":"data"}'
    with pytest.raises((ValueError, KeyError)):
        make_repo(fake)
    assert fake.objects[key] == b'{"bad":"data"}'


def test_s3_legacy_bucket_schema_stays_version_one():
    repo, fake = make_repo()
    repo.create_domain(domain())
    schema = json.loads(fake.objects["idm/v1/system/schema.json"])
    assert schema["schema_version"] == 1
    assert all("schema_migrations" not in key for key in fake.objects)
