"""Isolated PostgreSQL 17 acceptance of the Stage 2.1 business catalog.

Only runs against the disposable GitHub Actions PostgreSQL database, when
IDM_STAGE2_PG_ACCEPTANCE=1 is explicitly supplied. Every test creates its own
random *schema*, not a new database, and drops only that schema on teardown.
Never run against developer or production PostgreSQL.
"""
from __future__ import annotations

import json
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, insert, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.domain.catalog import CatalogError
from app.storage.contracts.repositories import CatalogListQuery
from app.storage.sql.backend import SQLBackend
from app.storage.sql.catalog_repository import SQLCatalogRepository
from app.storage.sql.models import audit_events, classes, domains, projects
from tests.support.catalog_query_budget import assert_catalog_query_budget
from app.storage.sql.asset_repository import SQLAssetRepository
from app.domain.assets import AssetListQuery
from app.imaging.inspection import prepare_image
from app.imaging.thumbnail import make_thumbnail
from app.storage.sql.models import assets, asset_blobs, asset_previews, project_assets
from io import BytesIO
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
DB_URL = os.getenv("IDM_TEST_POSTGRES_URL", "")
ENABLED = os.getenv("IDM_STAGE2_PG_ACCEPTANCE") == "1"
pytestmark = pytest.mark.skipif(
    not ENABLED, reason="Dedicated PostgreSQL stage-2 acceptance runs in CI only",
)


@pytest.fixture
def pg_schema():
    """Create a fresh random schema on the *known disposable* local CI DB."""
    if not ENABLED:
        pytest.skip("PostgreSQL stage-2 acceptance disabled")
    if not DB_URL:
        pytest.fail("IDM_TEST_POSTGRES_URL is required for Stage 2 PostgreSQL tests")
    url = make_url(DB_URL)
    if not (
        url.drivername == "postgresql+psycopg"
        and url.host in {"127.0.0.1", "localhost"}
        and url.database == "idm_stage1_ci"
        and url.username == "idm_ci"
    ):
        pytest.fail("Refusing non-CI PostgreSQL address/database/user")
    # Fail in seconds if the temporary PostgreSQL container is absent.
    # psycopg's default connection timeout can otherwise exceed 4 minutes.
    try:
        with socket.create_connection((url.host, url.port or 5432), timeout=2):
            pass
    except OSError:
        pytest.fail(
            "Disposable PostgreSQL is not reachable on the configured localhost port. "
            "Use scripts/test_stage3_postgres.cmd to start an isolated container.",
            pytrace=False,
        )
    schema = "idm_stage2_" + uuid4().hex
    admin = create_engine(url, connect_args={"connect_timeout": 5})
    with admin.begin() as conn:
        conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    # Every connection, including the ones Alembic opens, uses this search path.
    scoped = url.update_query_dict({"options": f"-csearch_path={schema}", "connect_timeout": "5"})
    storage = SQLBackend(Settings(
        _env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=scoped.render_as_string(hide_password=False),
        api_token="test-only-stage2-catalog-token",
    ))
    try:
        yield storage
    finally:
        storage.close()
        try:
            with admin.begin() as conn:
                conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        finally:
            admin.dispose()


def _domain(slug="weld", parent_id=None):
    return {
        "name": "Контроль сварных соединений", "slug": slug,
        "parent_id": parent_id, "description": None,
    }


def _project(slug="inspection", domain_id=None):
    return {
        "name": "Контроль изделия", "slug": slug,
        "domain_id": domain_id, "description": "Тест",
    }


def _klass(code="CRACK"):
    return {"name": "Трещина", "code": code, "kind": "object", "color_hex": "#AABBCC"}


def _expect_error(code, action):
    with pytest.raises(CatalogError) as exc:
        action()
    assert exc.value.status == code, (exc.value.status, exc.value.code)


def test_postgres_catalog_crud_constraints_and_persistence(pg_schema):
    storage = pg_schema
    storage.initialize()
    repo = SQLCatalogRepository(storage.engine)
    root = repo.create_domain(_domain())
    child = repo.create_domain(_domain("child", parent_id=root.id))
    assert repo.get_domain(child.id).parent_id == root.id
    assert repo.list_domains(CatalogListQuery(parent_id=root.id)).total == 1
    _expect_error(409, lambda: repo.patch_domain(root.id, {"parent_id": child.id}, 1))
    _expect_error(409, lambda: repo.delete_domain(root.id, 1))
    _expect_error(409, lambda: repo.create_domain(_domain()))

    project = repo.create_project(_project(domain_id=root.id))
    assert repo.get_project(project.id).revision == 1
    # Casefold searching matches Cyrillic names independently of DB collation.
    found = repo.list_projects(CatalogListQuery(q="ИЗДЕЛИЯ", domain_id=root.id))
    assert found.total == 1 and found.items[0].id == project.id
    _expect_error(409, lambda: repo.create_project(_project()))
    _expect_error(422, lambda: repo.create_project(_project("orphan", uuid4())))
    klass = repo.create_class(project.id, _klass())
    _expect_error(409, lambda: repo.create_class(project.id, _klass()))
    assert repo.list_classes(CatalogListQuery(project_id=project.id, sort="code")).total == 1
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code", q="crack",
    )).total == 1
    updated = repo.patch_class(klass.id, {"name": "Пора"}, 1)
    assert updated.revision == 2
    repo.archive_class(klass.id, 2)
    assert repo.get_class(klass.id).is_active is False
    assert repo.list_classes(CatalogListQuery(project_id=project.id, sort="code")).total == 0
    assert repo.list_classes(CatalogListQuery(
        project_id=project.id, sort="code", include_inactive=True,
    )).total == 1

    edited = repo.patch_project(project.id, {"name": "КОНТРОЛЬ изделия"}, 1)
    assert edited.revision == 2
    _expect_error(412, lambda: repo.patch_project(project.id, {"name": "stale"}, 1))
    repo.delete_project(project.id, 2)
    assert repo.get_project(project.id) is None
    _expect_error(409, lambda: repo.create_project(_project()))
    assert repo.get_class(klass.id) is None

    # Re-opening a new connection pool must not lose the persisted state.
    reopened = SQLBackend(Settings(
        _env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=storage.database_url,
        api_token="test-only-stage2-catalog-token",
    ))
    try:
        reopened.initialize()
        with reopened.engine.connect() as conn:
            row = conn.execute(select(projects.c.deleted_at, projects.c.revision).where(
                projects.c.id == str(project.id)
            )).one()
            assert row.deleted_at is not None and row.revision == 3
            assert conn.scalar(select(func.count()).select_from(audit_events)) >= 8
    finally:
        reopened.close()


def test_postgres_actual_constraints_and_rollback(pg_schema, monkeypatch):
    storage = pg_schema
    storage.initialize()
    repo = SQLCatalogRepository(storage.engine)
    area = repo.create_domain(_domain())
    project = repo.create_project(_project(domain_id=area.id))
    with pytest.raises(IntegrityError):
        with storage.engine.begin() as conn:
            conn.execute(insert(projects).values(
                id=str(uuid4()), name="orphan", slug="orphan",
                domain_id=str(uuid4()), name_search="orphan",
            ))
    with pytest.raises(IntegrityError):
        with storage.engine.begin() as conn:
            conn.execute(insert(classes).values(
                id=str(uuid4()), project_id=str(project.id), code="INVALID",
                name="Invalid kind", name_search="invalid kind",
                kind="unsupported", color_hex="#000000", is_active=True,
            ))
    with pytest.raises(IntegrityError):
        with storage.engine.begin() as conn:
            conn.execute(insert(domains).values(
                id=str(uuid4()), name="duplicate", slug=area.slug,
                name_search="duplicate",
            ))

    with storage.engine.connect() as conn:
        original_audit = conn.scalar(select(func.count()).select_from(audit_events))
        original_projects = conn.scalar(select(func.count()).select_from(projects))
    def fail_audit(conn, action, kind, entity_id):
        raise RuntimeError("injected audit insert failure")
    with monkeypatch.context() as patch:
        patch.setattr(repo, "_audit", fail_audit)
        with pytest.raises(RuntimeError, match="injected audit"):
            repo.create_project(_project("rolled-back", area.id))
        with pytest.raises(RuntimeError, match="injected audit"):
            repo.patch_project(project.id, {"name": "Must roll back"}, 1)
    with storage.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(projects)) == original_projects
        assert conn.scalar(select(func.count()).select_from(audit_events)) == original_audit
        assert conn.scalar(select(projects.c.revision).where(
            projects.c.id == str(project.id)
        )) == 1
    assert repo.get_project(project.id).name == "Контроль изделия"


def test_postgres_upgrade_existing_0001_keeps_all_rows(pg_schema):
    storage = pg_schema
    cfg = Config(str(ROOT / "alembic.ini"))
    with storage.engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0001_initial")
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() == "0001_initial"
        assert "name_search" not in {c["name"] for c in inspect(conn).get_columns("domains")}
    ids = [str(uuid4()) for _ in range(3)]
    with storage.engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO domains (id,name,slug,description,created_at) "
            "VALUES (:id,'  СВАРКА  ','legacy-domain',NULL,now())"
        ), {"id": ids[0]})
        conn.execute(text(
            "INSERT INTO projects (id,domain_id,name,slug,description,created_at,updated_at) "
            "VALUES (:id,:domain,'  ПРОЕКТ  ','legacy-project',NULL,now(),now())"
        ), {"id": ids[1], "domain": ids[0]})
        conn.execute(text(
            "INSERT INTO classes (id,project_id,code,name,color_hex,kind,is_active) "
            "VALUES (:id,:project,'DEFECT','  ДЕФЕКТ  ','#AABBCC','object',true)"
        ), {"id": ids[2], "project": ids[1]})
    storage.initialize()  # upgrades through 0002 and additive 0003, without editing historical migrations
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql(
            "SELECT version_num FROM schema_migrations"
        ).scalar_one() == "0010_history_compat"
        for table, row_id, original, search in (
            (domains, ids[0], "  СВАРКА  ", "сварка"),
            (projects, ids[1], "  ПРОЕКТ  ", "проект"),
            (classes, ids[2], "  ДЕФЕКТ  ", "дефект"),
        ):
            record = conn.execute(select(table).where(table.c.id == row_id)).one()
            assert record.name == original and record.name_search == search
            assert record.revision == 1
        assert conn.scalar(select(projects.c.domain_id).where(
            projects.c.id == ids[1]
        )) == ids[0]
        assert conn.scalar(select(classes.c.project_id).where(
            classes.c.id == ids[2]
        )) == ids[1]
    # A second initialization must be idempotent: no duplicate DDL or records.
    storage.initialize()
    assert SQLCatalogRepository(storage.engine).get_project(UUID(ids[1])).slug == "legacy-project"


def test_postgres_concurrent_patch_same_revision_one_winner(pg_schema, monkeypatch):
    storage = pg_schema
    storage.initialize()
    repo = SQLCatalogRepository(storage.engine)
    project = repo.create_project(_project())
    barrier = Barrier(2)
    original = SQLCatalogRepository._ensure_revision

    def synchronized_revision(row, expected):
        original(row, expected)
        barrier.wait(timeout=12)  # both transactions read the same rev=1

    with monkeypatch.context() as patch:
        patch.setattr(SQLCatalogRepository, "_ensure_revision", staticmethod(synchronized_revision))
        def patch_one(name):
            try:
                return repo.patch_project(project.id, {"name": name}, 1).revision
            except CatalogError as exc:
                return exc.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(patch_one, ["Concurrent A", "Concurrent B"]))
    assert sorted(results) == [2, 412], results
    current = repo.get_project(project.id)
    assert current.revision == 2 and current.name in {"Concurrent A", "Concurrent B"}
    with storage.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(audit_events).where(
            audit_events.c.entity_id == str(project.id), audit_events.c.action == "update",
        )) == 1


def _explain(conn, query, params):
    payload = conn.execute(text(
        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query
    ), params).scalar_one()
    if isinstance(payload, str):
        payload = json.loads(payload)
    assert isinstance(payload, list) and len(payload) == 1
    plan = payload[0]["Plan"]
    assert "Actual Rows" in plan and "Total Cost" in plan
    return plan


def _index_names(plan):
    names = set()
    if "Index Name" in plan:
        names.add(plan["Index Name"])
    for child in plan.get("Plans", []):
        names.update(_index_names(child))
    return names


def test_postgres_catalog_indexes_and_explain(pg_schema):
    storage = pg_schema
    storage.initialize()
    repo = SQLCatalogRepository(storage.engine)
    domain = repo.create_domain(_domain())
    project = repo.create_project(_project(domain_id=domain.id))
    now = datetime.now(timezone.utc)
    with storage.engine.begin() as conn:
        conn.execute(insert(projects), [
            {
                "id": str(uuid4()), "domain_id": str(domain.id),
                "name": f"Generated project {i}", "name_search": f"generated project {i}",
                "slug": f"generated-{i}", "created_at": now, "updated_at": now,
            }
            for i in range(250)
        ])
        conn.execute(insert(classes), [
            {
                "id": str(uuid4()), "project_id": str(project.id),
                "code": f"CODE_{i:04d}", "name": f"Class {i}",
                "name_search": f"class {i}", "kind": "object",
                "color_hex": "#112233", "is_active": True,
            }
            for i in range(250)
        ])
        conn.exec_driver_sql("ANALYZE projects")
        conn.exec_driver_sql("ANALYZE classes")

    sql_project = (
        "SELECT id, name FROM projects WHERE domain_id = :domain "
        "AND deleted_at IS NULL ORDER BY created_at ASC, id ASC LIMIT 20"
    )
    sql_class = (
        "SELECT id, code FROM classes WHERE project_id = :project "
        "AND is_active = true ORDER BY code ASC LIMIT 20"
    )
    with storage.engine.begin() as conn:
        expected = {
            "projects": "ix_projects_domain_active_created",
            "classes": "ix_classes_project_active_code",
        }
        for table, index in expected.items():
            indexes = set(conn.execute(text(
                "SELECT indexname FROM pg_indexes "
                "WHERE schemaname = current_schema() AND tablename = :name"
            ), {"name": table}).scalars())
            assert index in indexes, indexes
        # Report natural planner choice without asserting index selection on a
        # small dataset. PostgreSQL may legitimately choose a sequential scan.
        normal_projects = _explain(conn, sql_project, {"domain": str(domain.id)})
        normal_classes = _explain(conn, sql_class, {"project": str(project.id)})
        assert normal_projects["Actual Rows"] > 0
        assert normal_classes["Actual Rows"] > 0
        # Demonstrate the indexes are usable for the exact catalog queries.
        # This forced check is not a claim that production will always use them.
        conn.exec_driver_sql("SET LOCAL enable_seqscan TO off")
        conn.exec_driver_sql("SET LOCAL enable_bitmapscan TO off")
        forced_projects = _explain(conn, sql_project, {"domain": str(domain.id)})
        forced_classes = _explain(conn, sql_class, {"project": str(project.id)})
        assert "ix_projects_domain_active_created" in _index_names(forced_projects)
        # Both indexes are valid for the class query. The original UNIQUE
        # (project_id, code) may be preferred to the newer covering index;
        # the planner must remain free to choose the cheaper correct plan.
        class_plan_indexes = _index_names(forced_classes)
        assert class_plan_indexes & {
            "ix_classes_project_active_code", "uq_class_project_code",
        }, class_plan_indexes
        print("PostgreSQL project plan:", normal_projects["Node Type"])
        print("PostgreSQL class plan:", normal_classes["Node Type"])
        print("PostgreSQL class indexes selected:", sorted(class_plan_indexes))



def test_postgres_seed_dry_run_idempotent_and_preserves_user_data(pg_schema):
    """Stage 2.4 seed uses the isolated PostgreSQL schema, never user DBs."""
    from app.services.seed_service import apply_seed, plan_seed

    storage = pg_schema
    storage.initialize()
    repo = SQLCatalogRepository(storage.engine)
    user = repo.create_domain(_domain(slug="my-real-domain"))
    preview = plan_seed(repo, "stage2-demo", 4)
    assert not preview.conflicts
    assert preview.report("postgresql", "dry-run")["create"] == {
        "domains": 3, "projects": 4, "classes": 12,
    }
    assert repo.list_projects(CatalogListQuery()).total == 0
    assert apply_seed(repo, preview) == {"domains": 3, "projects": 4, "classes": 12}
    reopened = SQLCatalogRepository(storage.engine)
    repeat = plan_seed(reopened, "stage2-demo", 4)
    assert not repeat.conflicts
    assert apply_seed(reopened, repeat) == {"domains": 0, "projects": 0, "classes": 0}
    assert reopened.get_domain(user.id).name == user.name
    assert reopened.list_projects(CatalogListQuery()).total == 4

@pytest.mark.parametrize("size", [1, 20, 100])
def test_postgres_catalog_pagination_uses_bounded_queries(pg_schema, size):
    """Stage 2.8-B N+1 regression on a disposable PostgreSQL 17 schema.

    Uses the same SQL statement counter and fixtures as the SQLite contract.
    The existing safety gate refuses non-CI PostgreSQL URLs.
    """
    pg_schema.initialize()
    assert_catalog_query_budget(pg_schema.engine, size)


def _stage3_png_bytes() -> bytes:
    with Image.new("RGB", (11, 7), (20, 70, 120)) as image, BytesIO() as buffer:
        image.save(buffer, "PNG")
        return buffer.getvalue()


def _stage3_persist(repo, project_id, data: bytes):
    with prepare_image(BytesIO(data), "part.png") as source:
        thumbnail = make_thumbnail(source)
        return repo.create_linked_asset(project_id, source.facts, source.stream, thumbnail)


def test_postgres_stage3_asset_dedup_and_project_unlink(pg_schema):
    """Dedicated PG 17: SQL BLOB + preview + SHA, two projects, one global asset."""
    pg_schema.initialize()
    catalog = SQLCatalogRepository(pg_schema.engine)
    first = catalog.create_project(_project("stage3-assets-1"))
    second = catalog.create_project(_project("stage3-assets-2"))
    repo = SQLAssetRepository(pg_schema.engine)
    data = _stage3_png_bytes()

    a = _stage3_persist(repo, first.id, data)
    again = _stage3_persist(repo, first.id, data)
    b = _stage3_persist(repo, second.id, data)
    assert a.asset_id == again.asset_id == b.asset_id
    assert (a.asset_created, a.link_created) == (True, True)
    assert (again.asset_created, again.link_created) == (False, False)
    assert (b.asset_created, b.link_created) == (False, True)
    assert repo.read_original(a.asset_id) == data
    assert repo.get_asset(a.asset_id).facts.sha256 == a.sha256
    with Image.open(BytesIO(repo.read_thumbnail(a.asset_id).data)) as preview:
        assert preview.format == "WEBP"
    with pg_schema.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(assets)) == 1
        assert conn.scalar(select(func.count()).select_from(asset_blobs)) == 1
        assert conn.scalar(select(func.count()).select_from(asset_previews)) == 1
        assert conn.scalar(select(func.count()).select_from(project_assets)) == 2
    repo.unlink_asset(first.id, a.asset_id)
    assert repo.read_original(a.asset_id) == data
    with pg_schema.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(project_assets)) == 1


def test_postgres_stage3_atomic_asset_rollback(pg_schema, monkeypatch):
    """Failure in audit must rollback new metadata, binary and preview."""
    pg_schema.initialize()
    project = SQLCatalogRepository(pg_schema.engine).create_project(
        _project("stage3-rollback")
    )
    repo = SQLAssetRepository(pg_schema.engine)

    def fail_audit(*args):
        raise RuntimeError("test-only stage3 audit failure")

    monkeypatch.setattr(repo, "_audit", fail_audit)
    with pytest.raises(RuntimeError, match="audit failure"):
        _stage3_persist(repo, project.id, _stage3_png_bytes())
    with pg_schema.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(assets)) == 0
        assert conn.scalar(select(func.count()).select_from(asset_blobs)) == 0
        assert conn.scalar(select(func.count()).select_from(asset_previews)) == 0
        assert conn.scalar(select(func.count()).select_from(project_assets)) == 0


def test_postgres_stage3_asset_metadata_listing_and_unicode_attach(pg_schema):
    """New PostgreSQL 0003 fields: normalized search, project names and 2-query page."""
    pg_schema.initialize()
    catalog = SQLCatalogRepository(pg_schema.engine)
    p1 = catalog.create_project(_project("stage3-pg-search-owner"))
    p2 = catalog.create_project(_project("stage3-pg-search-target"))
    repo = SQLAssetRepository(pg_schema.engine)
    data = _stage3_png_bytes()
    with prepare_image(BytesIO(data), "МОДУЛЬ.png") as prepared:
        thumb = make_thumbnail(prepared)
        first = repo.create_linked_asset(p1.id, prepared.facts, prepared.stream, thumb)
    result = repo.link_existing_asset(
        p2.id, first.asset_id, display_name="ПЛАТА.png",
    )
    assert result.link_created and not result.asset_created
    assert repo.link_existing_asset(
        p2.id, first.asset_id, display_name="Не заменять.png",
    ).link_created is False
    assert repo.list_assets(AssetListQuery(q="модуль")).total == 1
    assert repo.list_assets(AssetListQuery(q="плата")).total == 0
    page = repo.list_assets(AssetListQuery(project_id=p2.id, q="плата"))
    assert page.total == 1 and len(page.items) == 1
    assert page.items[0].display_name == "ПЛАТА.png"
    assert repo.read_original(first.asset_id) == data
    with pg_schema.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(assets)) == 1
        assert conn.scalar(select(func.count()).select_from(asset_blobs)) == 1
        assert conn.scalar(select(func.count()).select_from(project_assets)) == 2
        assert conn.exec_driver_sql(
            "SELECT version_num FROM schema_migrations"
        ).scalar_one() == "0010_history_compat"


def test_postgres_stage3_asset_rest_parity(pg_schema):
    """Same Asset HTTP scenario as SQLite/S3, against real isolated PostgreSQL."""
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.support.asset_rest_parity import exercise_asset_rest_parity

    settings = Settings(
        _env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=pg_schema.database_url,
        api_token="test-token-change-me-123",
    )
    with TestClient(create_app(settings)) as client:
        exercise_asset_rest_parity(client)



def test_postgres_stage3_verified_original_stream_http_and_failure(pg_schema, monkeypatch):
    """PostgreSQL HTTP GET must not materialize the complete LargeBinary."""
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.integration.test_asset_api import (
        API, AUTH, assert_error, new_project, upload,
    )
    from app.domain.assets import AssetError
    import hashlib

    pg_schema.initialize()
    with Image.new("RGB", (1024, 700), (31, 84, 117)) as image:
        with BytesIO() as stream:
            image.save(stream, format="TIFF")
            payload = stream.getvalue()
    settings = Settings(
        _env_file=None, storage_mode="sql", auto_migrate=True,
        database_url=pg_schema.database_url,
        api_token="test-token-change-me-123",
    )
    with TestClient(create_app(settings)) as client:
        project = new_project(client, "pg-verified-stream")
        uploaded = upload(
            client, project, payload, filename="pg-verified.tif",
            mime="image/tiff",
        )
        assert uploaded.status_code == 201, uploaded.text
        aid = UUID(uploaded.json()["asset"]["id"])
        repo = client.app.state.assets._repository

        def refuse_legacy(*_args):
            raise AssertionError("Whole-BYTEA read_original is forbidden for PG GET")

        monkeypatch.setattr(repo, "read_original", refuse_legacy)
        owned = repo.open_verified_postgres_original(aid, chunk_bytes=65536)
        try:
            assert owned.read() == payload
        finally:
            owned.close()
        assert owned.closed
        downloaded = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert downloaded.status_code == 200
        assert downloaded.content == payload
        assert downloaded.headers["X-Content-SHA256"] == hashlib.sha256(payload).hexdigest()
        assert downloaded.headers["Content-Length"] == str(len(payload))

        # Simulate a full temporary spool: no partial 200, close the source,
        # and prove an unmodified PostgreSQL Asset remains downloadable.
        import errno

        created = []

        class FullSpool(BytesIO):
            def write(self, data):
                raise OSError(errno.ENOSPC, "test-only temporary disk full")

        with monkeypatch.context() as local:
            def cannot_write():
                stream = FullSpool()
                created.append(stream)
                return stream

            local.setattr(repo, "_verified_download_spool", cannot_write)
            assert_error(
                client.get(f"{API}/assets/{aid}/file", headers=AUTH),
                507, "TEMP_STORAGE_FULL",
            )
        assert len(created) == 1 and created[0].closed
        assert client.get(f"{API}/assets/{aid}/file", headers=AUTH).content == payload

        with pg_schema.engine.begin() as conn:
            conn.execute(update(asset_blobs).where(
                asset_blobs.c.asset_id == str(aid),
            ).values(data=b"corrupt-test-BYTEA"))
        with pytest.raises(AssetError) as broken:
            repo.open_verified_postgres_original(aid, chunk_bytes=65536)
        assert broken.value.status == 503
        assert broken.value.code == "ASSET_INTEGRITY_ERROR"
        assert_error(
            client.get(f"{API}/assets/{aid}/file", headers=AUTH),
            503, "ASSET_INTEGRITY_ERROR",
        )



def test_postgres_stage4_annotation_parity_and_concurrent_save(pg_schema):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.support.annotation_parity import exercise_annotation_filters, exercise_annotation_parity, exercise_annotation_race

    from tests.integration.test_annotation_migration import exercise_populated_postgres_upgrade
    exercise_populated_postgres_upgrade(pg_schema)
    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
                        database_url=pg_schema.database_url, api_token="test-token-change-me-123")
    with TestClient(create_app(settings)) as client:
        exercise_annotation_parity(client)
        exercise_annotation_race(client)
        exercise_annotation_filters(client)
        from tests.support.annotation_parity import exercise_annotation_cross_operations, exercise_sql_annotation_budget
        exercise_annotation_cross_operations(client)
        from tests.support.annotation_parity import exercise_annotation_security, exercise_annotation_display
        exercise_annotation_security(client)
        exercise_annotation_display(client)
        exercise_sql_annotation_budget(client)
        from tests.support.annotation_parity import exercise_sql_annotation_phase_rollback
        exercise_sql_annotation_phase_rollback(client)


def test_postgres_stage5_dataset_catalog(pg_schema):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.integration.test_dataset_api import exercise_catalog, exercise_races, exercise_upgrade

    exercise_upgrade(pg_schema)
    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
                        database_url=pg_schema.database_url, api_token="test-token-change-me-123")
    with TestClient(create_app(settings)) as client:
        from tests.integration.test_dataset_closeout import (exercise_populated_upgrade, exercise_sql_phases,
            exercise_body_boundary, exercise_cross_races)
        exercise_populated_upgrade(client)
        exercise_sql_phases(client)
        exercise_body_boundary(client)
        exercise_cross_races(client)
        from tests.integration.test_dataset_final_security import exercise_security
        exercise_security(client)
        exercise_catalog(client)
        exercise_races(client)
        from tests.integration.test_dataset_items import exercise_items, exercise_sql_rollback
        exercise_items(client)
        exercise_sql_rollback(client)
        from tests.integration.test_dataset_split import exercise_split
        exercise_split(client)
        from tests.integration.test_dataset_validation import exercise_validation
        exercise_validation(client)
        from tests.integration.test_dataset_publication import exercise_publication, exercise_sql_publish_rollback
        exercise_publication(client)
        exercise_sql_publish_rollback(client)
        from tests.integration.test_dataset_statistics import exercise_statistics, assert_sql_budget
        url, expected = exercise_statistics(client)
        assert_sql_budget(client, url, expected)
    print("STAGE5 REAL POSTGRESQL DATASET STATISTICS PASS", flush=True)


def test_postgres_stage6_golden(pg_schema):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from tests.support.stage6_corpus import exercise

    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
                        database_url=pg_schema.database_url, api_token="test-token-change-me-123")
    exercise(lambda: TestClient(create_app(settings)))


def test_postgres_stage6_jobs(pg_schema, monkeypatch):
    from tests.support.stage6_jobs import exercise_sql
    exercise_sql(pg_schema, monkeypatch)


def test_postgres_stage6_job_blobs(pg_schema, monkeypatch):
    from tests.support.stage6_job_blobs import exercise_sql
    exercise_sql(pg_schema, monkeypatch)


def test_postgres_stage6_executor(pg_schema, monkeypatch):
    from tests.support.stage6_executor import exercise_sql
    exercise_sql(pg_schema, monkeypatch)


def test_postgres_stage6_jobs_api(pg_schema, monkeypatch):
    from tests.support.stage6_jobs_api import exercise_api
    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
                        database_url=pg_schema.database_url, api_token="test-only-stage2-catalog-token")
    exercise_api(settings, monkeypatch)


def test_postgres_stage6_d4_e(pg_schema):
    from tests.support.stage6_yolo_export import exercise_export
    from tests.support.stage6_jobs_sql_fault import exercise_sql_completion
    settings = Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
                        database_url=pg_schema.database_url, api_token="test-only-stage2-catalog-token")
    exercise_export(settings)
    exercise_sql_completion(settings)


def test_postgres_stage6_fg(pg_schema,tmp_path,monkeypatch):
    from app.storage.sql.backend import SQLBackend
    from tests.support.stage6_fg import exercise_fg
    settings=Settings(_env_file=None,storage_mode="sql",auto_migrate=True,
                      database_url=pg_schema.database_url,api_token="test-only-stage2-catalog-token")
    exercise_fg(settings,lambda:SQLBackend(settings),tmp_path,monkeypatch,large=True)

def test_postgres_stage6_h(pg_schema,tmp_path,monkeypatch):
    from tests.support.stage6_h import transfer_dir,fresh_pg,fresh_sqlite,restore,export,compare,sql_rollback,source_corruption
    root=transfer_dir()
    source=root/"sqlite-backup"
    with fresh_pg(pg_schema) as (settings,pg):
        sql_rollback(pg,source,monkeypatch)
        restore(settings,pg,source,"SQLite->PostgreSQL17")
        package=root/"postgres-backup"
        export(pg,package)
        source_corruption(pg,package)
        with fresh_sqlite(tmp_path/"pg-to-sqlite.sqlite3") as (ts,target):
            restore(ts,target,package,"PostgreSQL17->SQLite")
        with fresh_pg(pg_schema) as (ts,target):
            restore(ts,target,package,"PostgreSQL17->PostgreSQL17")
        compare(pg,package)


def test_postgres_stage6_h_return(pg_schema):
    from tests.support.stage6_h import transfer_dir,fresh_pg,restore
    with fresh_pg(pg_schema) as (settings,pg):
        restore(settings,pg,transfer_dir()/"silo-backup","SILO->PostgreSQL17")


def test_postgres_stage6_h2(pg_schema,tmp_path,monkeypatch):
    from tests.support.stage6_h import fresh_pg,sqlite_settings,seed
    from tests.support.stage6_h2 import exercise_cutover,kill_restore
    source=sqlite_settings(tmp_path/"source.sqlite3")
    seed(source,tmp_path)
    with fresh_pg(pg_schema) as (settings,target):
        exercise_cutover(tmp_path,source,settings,target,monkeypatch)
    with fresh_pg(pg_schema) as (settings,target):
        kill_restore(tmp_path,settings,target,tmp_path/"package")

def test_postgres_stage6_h22(pg_schema,tmp_path_factory,monkeypatch):
    # Keep UUID/SHA256 snapshot paths below MAX_PATH in nested Windows runs.
    tmp_path = tmp_path_factory.mktemp("h22")
    from tests.support.stage6_h import fresh_pg,fresh_sqlite,compare
    from tests.support.stage6_h22 import old_schema,historical_source,verify_visibility,historical_roundtrip,repeated_cutover,pg_tcp_rollback
    with fresh_pg(pg_schema) as (settings,source):
        old_schema(source)
        package=historical_source(settings,tmp_path)
        verify_visibility(settings,package)
        compare(source,package)
        with fresh_sqlite(tmp_path/"target.sqlite3") as (ts,target):
            historical_roundtrip(ts,target,package,tmp_path,"PostgreSQL17->SQLite->SQLite")
            repeated_cutover(tmp_path,settings,ts,package,monkeypatch)
        with fresh_pg(pg_schema) as (ts,target):
            pg_tcp_rollback(ts,target,package,monkeypatch)
            verify_visibility(ts,package)
            compare(target,package)
        from tests.support.postcommit_tcp import verify_postcommit_cut
        with fresh_pg(pg_schema) as (ts, target):
            verify_postcommit_cut(ts, target, package)
        compare(source,package)


def test_postgres_postcommit_tcp(pg_schema, tmp_path):
    from tests.support.stage6_h import fresh_pg, fresh_sqlite, export
    from tests.support.postcommit_tcp import verify_postcommit_cut
    from tests.support.stage6_yolo_export import exercise_export
    package = tmp_path / "postcommit"
    with fresh_sqlite(tmp_path / "source.sqlite3") as (settings, source):
        exercise_export(settings)
        export(source, package)
    with fresh_pg(pg_schema) as (settings, target):
        verify_postcommit_cut(settings, target, package)


def test_postgres_stage6_k(pg_schema,tmp_path,monkeypatch):
    import os
    import pytest
    if os.environ.get("IDM_STAGE6_K_WORKLOAD")!="1":
        pytest.skip("K large workload requires explicit full gate; dedicated group verifies execution")
    from tests.support.stage6_h import fresh_pg
    from tests.support.stage6_k import exercise_large_export, ambiguous_commit
    from app.storage.sql.backend import SQLBackend
    with fresh_pg(pg_schema) as (settings,source):
        exercise_large_export(settings,lambda:SQLBackend(settings),tmp_path,monkeypatch)
        with fresh_pg(pg_schema) as (_,target):
            ambiguous_commit(target,tmp_path/"large-backup",monkeypatch)


def test_postgres_page_budget(pg_schema):
    from tests.support.page_budget import exercise_pages
    exercise_pages(Settings(_env_file=None, storage_mode="sql", auto_migrate=True,
                            database_url=pg_schema.database_url, api_token="test-token-change-me-123"))
