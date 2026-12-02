"""Stage 3: additive 0003 migration backfills Unicode Asset search on old data."""
from __future__ import annotations

import hashlib
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import insert, inspect, select, text

from app.core.config import Settings
from app.domain.assets import AssetListQuery
from app.storage.sql import models
from app.storage.sql.asset_repository import SQLAssetRepository
from app.storage.sql.backend import BACKEND_ROOT, SQLBackend


def test_migration_0002_to_0003_retains_assets_links_and_binary(tmp_path):
    backend = SQLBackend(Settings(
        _env_file=None, storage_mode="sql",
        database_url=f"sqlite:///{tmp_path / 'old_0002.sqlite3'}",
        api_token="stage3-migration-test-only",
    ))
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    try:
        with backend.engine.begin() as connection:
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "0002_stage2_catalog")
        with backend.engine.connect() as connection:
            assert "filename_search" not in {
                col["name"] for col in inspect(connection).get_columns("assets")
            }

        project_id = str(uuid4())
        asset_id = str(uuid4())
        original = b"legacy binary data from a 0002 database"
        checksum = hashlib.sha256(original).hexdigest()
        with backend.engine.begin() as connection:
            connection.execute(insert(models.projects).values(
                id=project_id, name="Project", slug="stage3-search-migration",
                domain_id=None, name_search="project", revision=1,
            ))
            connection.execute(insert(models.assets).values(
                id=asset_id, sha256=checksum,
                original_filename="  ТЕСТОВЫЙ ФАЙЛ.png  ",
                mime_type="image/png", byte_size=len(original),
                width=4, height=2, channels=3, bit_depth=8,
                image_metadata={"frame_count": 1, "source_mode": "RGB"},
            ))
            connection.execute(insert(models.asset_blobs).values(
                asset_id=asset_id, data=original, sha256=checksum,
            ))
            connection.execute(insert(models.asset_previews).values(
                id=str(uuid4()), asset_id=asset_id, variant="thumb",
                mime_type="image/webp", width=2, height=1, data=b"preview",
            ))
            connection.execute(insert(models.project_assets).values(
                project_id=project_id, asset_id=asset_id,
                display_name="  СЛАЙД.png  ",
            ))

        backend.initialize()  # real Alembic upgrade from 0002 to 0003
        with backend.engine.connect() as connection:
            assert connection.exec_driver_sql(
                "SELECT version_num FROM schema_migrations"
            ).scalar_one() == "0004_annotation_revisions"
            row = connection.execute(select(models.assets).where(
                models.assets.c.id == asset_id,
            )).one()
            link = connection.execute(select(models.project_assets).where(
                models.project_assets.c.asset_id == asset_id,
            )).one()
            assert row.original_filename == "  ТЕСТОВЫЙ ФАЙЛ.png  "
            assert row.filename_search == "тестовый файл.png"
            assert link.display_name == "  СЛАЙД.png  "
            assert link.display_name_search == "слайд.png"

        repo = SQLAssetRepository(backend.engine)
        assert repo.read_original(UUID(asset_id)) == original
        assert repo.read_thumbnail(UUID(asset_id)).data == b"preview"
        global_page = repo.list_assets(AssetListQuery(q="тЕстОвЫй"))
        assert global_page.total == 1
        project_page = repo.list_assets(AssetListQuery(
            project_id=UUID(project_id), q="сЛаЙд",
        ))
        assert project_page.total == 1
        assert project_page.items[0].display_name == "  СЛАЙД.png  "
    finally:
        backend.close()
