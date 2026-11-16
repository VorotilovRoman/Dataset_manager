"""Relational backend: files and metadata in the *same SQL database*."""
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, delete, event, func, insert, select, text
from sqlalchemy.engine import Engine, make_url

from app.core.config import Settings
from app.storage.contracts.base import ProbeObject, StorageBackend, StorageStatus, SCHEMA_VERSION
from app.storage.sql import models

BACKEND_ROOT = Path(__file__).resolve().parents[3]


class SQLBackend(StorageBackend):
    def __init__(self, settings: Settings) -> None:
        assert settings.database_url is not None
        self.database_url = settings.database_url
        self.auto_migrate = settings.auto_migrate
        url = make_url(self.database_url)
        if url.get_backend_name() not in ("sqlite", "postgresql"):
            raise ValueError("MVP SQL mode supports only SQLite and PostgreSQL")
        if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
            Path(url.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
        options: dict[str, Any] = {"pool_pre_ping": True}
        if url.get_backend_name() == "sqlite":
            options["connect_args"] = {"check_same_thread": False}
        self.engine: Engine = create_engine(self.database_url, **options)
        if self.engine.dialect.name == "sqlite":
            @event.listens_for(self.engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    def initialize(self) -> None:
        if self.auto_migrate:
            cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
            with self.engine.begin() as connection:
                cfg.attributes["connection"] = connection
                command.upgrade(cfg, "head")
        self.check_ready()

    def check_ready(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            # A DB without Alembic initialization must not be reported as ready.
            conn.execute(text("SELECT version_num FROM schema_migrations"))

    def status(self) -> StorageStatus:
        self.check_ready()
        with self.engine.connect() as conn:
            record_count = sum(int(conn.scalar(select(func.count()).select_from(table)) or 0)
                               for table in (models.domains, models.projects, models.assets, models.project_assets,
                                             models.classes, models.annotation_sets, models.annotation_revisions,
                                             models.image_labels, models.object_annotations, models.datasets,
                                             models.dataset_versions, models.dataset_items, models.jobs, models.audit_events))
            blob_count = int(conn.scalar(select(func.count()).select_from(models.asset_blobs)) or 0)
        return StorageStatus(
            mode="sql", provider=self.engine.dialect.name, state="ready",
            schema_version=SCHEMA_VERSION, records_count=record_count, blobs_count=blob_count,
            details={"binary_location": "sql_largebinary", "engine": self.engine.dialect.name},
        )

    def write_probe(self, probe_id: str, metadata: dict[str, Any], data: bytes) -> None:
        with self.engine.begin() as conn:
            conn.execute(insert(models.probe_records).values(id=probe_id, payload=metadata))
            conn.execute(insert(models.probe_blobs).values(id=probe_id, data=data))

    def read_probe(self, probe_id: str) -> ProbeObject:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(models.probe_records.c.payload, models.probe_blobs.c.data)
                .join(models.probe_blobs, models.probe_records.c.id == models.probe_blobs.c.id)
                .where(models.probe_records.c.id == probe_id)
            ).first()
        if row is None:
            raise KeyError("Storage probe not found")
        return ProbeObject(metadata=row.payload, data=row.data)

    def delete_probe(self, probe_id: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(delete(models.probe_blobs).where(models.probe_blobs.c.id == probe_id))
            conn.execute(delete(models.probe_records).where(models.probe_records.c.id == probe_id))

    def close(self) -> None:
        self.engine.dispose()
