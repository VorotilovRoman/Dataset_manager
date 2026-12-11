"""Safe Stage 2.4 seed contract over real SQLite and in-memory S3 adapters."""
from __future__ import annotations


import pytest

from app.core.config import Settings
from app.services.seed_service import apply_seed, plan_seed
from app.storage.contracts.repositories import CatalogListQuery
from app.storage.sql.backend import SQLBackend
from app.storage.sql.catalog_repository import SQLCatalogRepository
from tests.contract.test_s3_catalog import make_repo


@pytest.fixture(params=["sqlite", "s3"])
def catalog(request, tmp_path):
    if request.param == "s3":
        repo, fake = make_repo()
        yield repo, lambda: make_repo(fake)[0]
    else:
        backend = SQLBackend(Settings(
            _env_file=None, storage_mode="sql",
            database_url=f"sqlite:///{tmp_path / 'seed.sqlite3'}",
            api_token="test-stage2-seed-token",
        ))
        backend.initialize()
        try:
            repo = SQLCatalogRepository(backend.engine)
            yield repo, lambda: SQLCatalogRepository(backend.engine)
        finally:
            backend.close()


def test_seed_preview_repeat_and_restart(catalog):
    repo, restart = catalog
    before = plan_seed(repo, "stage2-demo", 5)
    assert before.report("test", "dry-run")["create"] == {
        "domains": 3, "projects": 5, "classes": 15,
    }
    assert repo.list_domains(CatalogListQuery()).total == 0
    assert repo.list_projects(CatalogListQuery()).total == 0
    assert apply_seed(repo, before) == {"domains": 3, "projects": 5, "classes": 15}
    repo = restart()
    after = plan_seed(repo, "stage2-demo", 5)
    assert not after.conflicts
    assert after.report("test", "dry-run")["create"] == {
        "domains": 0, "projects": 0, "classes": 0,
    }
    assert apply_seed(repo, after) == {"domains": 0, "projects": 0, "classes": 0}
    assert repo.list_domains(CatalogListQuery()).total == 3
    assert repo.list_projects(CatalogListQuery()).total == 5
    for item in repo.list_projects(CatalogListQuery()).items:
        assert repo.list_classes(CatalogListQuery(project_id=item.id, sort="code")).total == 3
    assert any(item.domain_id is None for item in repo.list_projects(CatalogListQuery()).items)


def test_seed_detects_foreign_slugs_without_mutation(catalog):
    repo, _ = catalog
    existing = repo.create_domain({
        "name": "Пользовательские данные",
        "slug": "stage2-demo-weld", "description": "Не изменять",
        "parent_id": None,
    })
    plan = plan_seed(repo, "stage2-demo", 2)
    assert plan.conflicts
    with pytest.raises(ValueError, match="collisions"):
        apply_seed(repo, plan)
    assert repo.get_domain(existing.id).name == "Пользовательские данные"
    assert repo.list_domains(CatalogListQuery()).total == 1
    assert repo.list_projects(CatalogListQuery()).total == 0


def test_seed_preserves_edits_and_detects_renamed_record(catalog):
    repo, _ = catalog
    apply_seed(repo, plan_seed(repo, "demo", 1))
    original = next(x for x in repo.list_projects(CatalogListQuery()).items)
    updated = repo.patch_project(original.id, {"name": "Моё новое имя"}, original.revision)
    result = plan_seed(repo, "demo", 1)
    assert not result.conflicts
    assert result.report("test", "dry-run")["skip"]["projects"] == 1
    assert apply_seed(repo, result)["projects"] == 0
    assert repo.get_project(original.id).name == "Моё новое имя"
    repo.patch_project(original.id, {"slug": "renamed-by-user"}, updated.revision)
    renamed = plan_seed(repo, "demo", 1)
    assert renamed.conflicts
    assert any("renamed" in item for item in renamed.conflicts)


def test_seed_rejects_invalid_inputs(catalog):
    repo, _ = catalog
    for namespace in ("A Bad", "a" * 33):
        with pytest.raises(ValueError):
            plan_seed(repo, namespace, 1)
    for projects in (0, 1001):
        with pytest.raises(ValueError):
            plan_seed(repo, "demo", projects)


def test_sql_dry_run_does_not_create_database(monkeypatch, tmp_path):
    from app import cli
    path = tmp_path / "must-not-exist.sqlite3"
    settings = Settings(
        _env_file=None, storage_mode="sql", database_url=f"sqlite:///{path}",
        api_token="test-stage2-seed-token",
    )
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    from argparse import Namespace
    with pytest.raises(ValueError, match="does not exist"):
        cli._seed(Namespace(
            namespace="demo", projects=2, apply=False, confirm_provider=None,
        ))
    assert not path.exists()


@pytest.mark.parametrize("revision", [
    "0002_stage2_catalog", "0003_asset_search", "0004_annotation_revisions",
    "0005_dataset_catalog", "0006_dataset_split", "0007_dataset_publication",
    "0008_durable_jobs", "0009_job_blobs", "0010_history_compat",
])
def test_cli_seed_compatible_catalog_revisions(monkeypatch, tmp_path, capsys, revision):
    import json
    from argparse import Namespace
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from app import cli
    from app.storage.sql.backend import BACKEND_ROOT

    path = tmp_path / "cli-seed.sqlite3"
    settings = Settings(_env_file=None, storage_mode="sql",
                        database_url=f"sqlite:///{path}",
                        api_token="test-stage3-seed-token")
    backend = SQLBackend(settings)
    try:
        cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
        with backend.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, revision)
        monkeypatch.setattr(cli, "get_settings", lambda: settings)
        args = Namespace(namespace="demo", projects=2, apply=False, confirm_provider=None)
        assert cli._seed(args) == 0
        assert json.loads(capsys.readouterr().out)["create"]["projects"] == 2
        assert SQLCatalogRepository(backend.engine).list_projects(CatalogListQuery()).total == 0
        args.apply = True
        args.confirm_provider = "sqlite"
        assert cli._seed(args) == 0
        assert json.loads(capsys.readouterr().out)["created"]["projects"] == 2
        assert cli._seed(args) == 0
        assert json.loads(capsys.readouterr().out)["created"]["projects"] == 0
        with backend.engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM schema_migrations")).scalar_one() == revision
        with backend.engine.begin() as conn:
            conn.execute(text("UPDATE schema_migrations SET version_num='unknown_revision'"))
        args.apply = False
        with pytest.raises(ValueError, match="Unsupported catalog migration revision"):
            cli._seed(args)
    finally:
        backend.close()


def test_cli_seed_preserves_published_dataset_on_current_schema(monkeypatch, tmp_path, capsys):
    """Seed must not migrate, change pinned history, or overwrite original bytes."""
    import json
    from argparse import Namespace
    from sqlalchemy import text
    from app import cli
    from tests.integration.test_asset_api import API, AUTH, TOKEN, make_client, make_image
    from tests.integration.test_dataset_publication import _unannotated, _command, _publish

    with make_client(tmp_path) as client:
        pid, aid, did, url = _unannotated(client)
        result = _publish(client, url, _command(2, True))
        assert result.status_code == 200, result.text
        paths = (url, url + "/items", url + "/stats", f"{API}/datasets/{did}",
                 f"{API}/projects/{pid}")
        snapshot = {path: client.get(path, headers=AUTH).json() for path in paths}
        with client.app.state.storage.engine.connect() as conn:
            revision = conn.execute(text("SELECT version_num FROM schema_migrations")).scalar_one()
        assert revision == "0010_history_compat"

    settings = Settings(_env_file=None, storage_mode="sql",
                        database_url=f"sqlite:///{tmp_path / 'assets_http.sqlite3'}",
                        api_token=TOKEN)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    args = Namespace(namespace="demo", projects=2, apply=False, confirm_provider=None)
    assert cli._seed(args) == 0
    assert json.loads(capsys.readouterr().out)["create"]["projects"] == 2
    args.apply = True
    args.confirm_provider = "sqlite"
    assert cli._seed(args) == 0
    assert json.loads(capsys.readouterr().out)["created"]["projects"] == 2
    assert cli._seed(args) == 0
    assert json.loads(capsys.readouterr().out)["created"] == {"domains": 0, "projects": 0, "classes": 0}

    # Check the on-disk revision before opening another auto-migrating app.
    backend = SQLBackend(settings)
    try:
        with backend.engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM schema_migrations")).scalar_one() == revision
    finally:
        backend.close()
    with make_client(tmp_path, auto_migrate=False) as client:
        for path, expected in snapshot.items():
            response = client.get(path, headers=AUTH)
            assert response.status_code == 200 and response.json() == expected
        original = client.get(f"{API}/assets/{aid}/file", headers=AUTH)
        assert original.status_code == 200 and original.content == make_image()
