"""Stage 5-B SQL catalog; no provider-specific types escape the repository."""
from contextlib import contextmanager
from datetime import timezone
from uuid import UUID, uuid4

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, OperationalError

from app.domain.catalog import normalize_search
from app.domain.datasets import (
    DatasetError, DatasetRecord, DatasetVersionRecord, dataset_conflict,
    dataset_values, require_revision,
)
from app.storage.contracts.repositories import CatalogPage
from app.storage.sql import models

D, V, P = models.datasets, models.dataset_versions, models.projects
HEAD = "0005_dataset_catalog"


def _missing(entity):
    return DatasetError(404, "NOT_FOUND", f"{entity} not found")


def _unavailable():
    return DatasetError(503, "DATASET_STORAGE_UNAVAILABLE", "Dataset storage unavailable; refresh before retry")


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _dataset(row):
    return DatasetRecord(UUID(row.id), UUID(row.project_id), row.name, row.description,
                         row.revision, _utc(row.created_at), _utc(row.updated_at),
                         _utc(row.deleted_at) if row.deleted_at else None)


def _version(row):
    return DatasetVersionRecord(UUID(row.id), UUID(row.dataset_id), row.version_no,
                                row.state, row.revision, _utc(row.created_at),
                                _utc(row.published_at) if row.published_at else None)


class SQLDatasetRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def check_ready(self):
        try:
            with self.engine.connect() as conn:
                if conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() != HEAD:
                    raise _unavailable()
        except OperationalError as exc:
            raise _unavailable() from exc

    @contextmanager
    def _write(self):
        try:
            with self.engine.connect() as conn:
                if self.engine.dialect.name == "sqlite":
                    conn.exec_driver_sql("BEGIN IMMEDIATE")
                else:
                    conn.begin()
                try:
                    yield conn
                    conn.commit()
                except BaseException:
                    conn.rollback()
                    raise
        except OperationalError as exc:
            raise _unavailable() from exc
        except IntegrityError as exc:
            raise dataset_conflict("Duplicate dataset name, draft or conflicting relationship") from exc

    def _lock(self, statement):
        return statement.with_for_update() if self.engine.dialect.name == "postgresql" else statement

    def _project(self, conn, project_id, *, write=False):
        query = select(P.c.id).where(P.c.id == str(project_id), P.c.deleted_at.is_(None))
        if conn.execute(self._lock(query) if write else query).first() is None:
            raise _missing("Project")

    @staticmethod
    def _row(conn, table, entity_id):
        row = conn.execute(select(table).where(table.c.id == str(entity_id))).first()
        if row is None:
            raise _missing("Dataset" if table is D else "Dataset version")
        return row

    def _active_for_write(self, conn, dataset_id, expected):
        require_revision(expected)
        row = self._row(conn, D, dataset_id)
        self._project(conn, row.project_id, write=True)
        row = conn.execute(self._lock(select(D).where(D.c.id == str(dataset_id)))).one()
        if row.deleted_at is not None:
            raise dataset_conflict("Dataset is archived")
        if row.revision != expected:
            raise dataset_conflict("Dataset revision has changed")
        return row

    @staticmethod
    def _audit(conn, action, kind, entity_id):
        conn.execute(insert(models.audit_events).values(
            id=str(uuid4()), actor="api-token", action=action, entity_type=kind,
            entity_id=str(entity_id), details={},
        ))

    @staticmethod
    def _page(conn, table, criteria, order, limit, offset, mapper):
        total = conn.scalar(select(func.count()).select_from(table).where(criteria)) or 0
        rows = conn.execute(select(table).where(criteria).order_by(*order)
                            .limit(limit).offset(offset)).all()
        return CatalogPage([mapper(row) for row in rows], total, limit, offset)

    def list_datasets(self, project_id, limit, offset, include_archived=False):
        with self.engine.connect() as conn:
            self._project(conn, project_id)
            criteria = D.c.project_id == str(project_id)
            if not include_archived:
                criteria = criteria & D.c.deleted_at.is_(None)
            return self._page(conn, D, criteria, (D.c.created_at.desc(), D.c.id),
                              limit, offset, _dataset)

    def get_dataset(self, dataset_id):
        with self.engine.connect() as conn:
            return _dataset(self._row(conn, D, dataset_id))

    def create_dataset(self, project_id, values):
        payload = dataset_values(values, create=True)
        with self._write() as conn:
            self._project(conn, project_id, write=True)
            did = uuid4()
            conn.execute(insert(D).values(id=str(did), project_id=str(project_id),
                                          name_search=normalize_search(payload["name"]), **payload))
            self._audit(conn, "create", "dataset", did)
            return _dataset(self._row(conn, D, did))

    def _change(self, conn, dataset_id, expected, **payload):
        result = conn.execute(update(D).where(
            D.c.id == str(dataset_id), D.c.revision == expected,
            D.c.deleted_at.is_(None),
        ).values(**payload, revision=expected + 1, updated_at=models.utc_now()))
        if result.rowcount != 1:
            raise dataset_conflict("Dataset revision has changed")

    def patch_dataset(self, dataset_id, values, expected_revision):
        payload = dataset_values(values)
        if "name" in payload:
            payload["name_search"] = normalize_search(payload["name"])
        with self._write() as conn:
            self._active_for_write(conn, dataset_id, expected_revision)
            self._change(conn, dataset_id, expected_revision, **payload)
            self._audit(conn, "update", "dataset", dataset_id)
            return _dataset(self._row(conn, D, dataset_id))

    def archive_dataset(self, dataset_id, expected_revision):
        with self._write() as conn:
            self._active_for_write(conn, dataset_id, expected_revision)
            self._change(conn, dataset_id, expected_revision, deleted_at=models.utc_now())
            self._audit(conn, "archive", "dataset", dataset_id)

    def list_versions(self, dataset_id, limit, offset):
        with self.engine.connect() as conn:
            self._row(conn, D, dataset_id)
            return self._page(conn, V, V.c.dataset_id == str(dataset_id),
                              (V.c.version_no.desc(), V.c.id), limit, offset, _version)

    def get_version(self, version_id):
        with self.engine.connect() as conn:
            return _version(self._row(conn, V, version_id))

    def create_draft(self, dataset_id, expected_revision):
        with self._write() as conn:
            self._active_for_write(conn, dataset_id, expected_revision)
            criteria = V.c.dataset_id == str(dataset_id)
            if conn.scalar(select(V.c.id).where(criteria, V.c.state == "draft")):
                raise dataset_conflict("An active draft already exists")
            number = (conn.scalar(select(func.max(V.c.version_no)).where(criteria)) or 0) + 1
            vid = uuid4()
            conn.execute(insert(V).values(id=str(vid), dataset_id=str(dataset_id),
                                          version_no=number, state="draft", classes_snapshot=[]))
            self._change(conn, dataset_id, expected_revision)
            self._audit(conn, "create", "dataset_version", vid)
            return _version(self._row(conn, V, vid))
