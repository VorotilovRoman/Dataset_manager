"""Stage 4 SQL annotations. One transaction for relational validation and append."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
from datetime import timezone
from uuid import UUID, uuid4

from sqlalchemy import and_, exists, func, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app.domain.annotations import (
    AnnotationError, AnnotationRevision, AnnotationSet, AppendResult, AppendRevision,
    ClassSnapshot, CreateAnnotationSet, Geometry, ImageLabel, ObjectAnnotation,
    RevisionSummary, annotation_state, revision_conflict, validate_revision,
)
from app.domain.catalog import ClassRecord
from app.storage.contracts.repositories import CatalogPage
from app.storage.sql import models

S = models.annotation_sets
R = models.annotation_revisions
L = models.image_labels
objects_table = models.object_annotations
P = models.projects
A = models.assets
C = models.classes
PA = models.project_assets
HEAD = "0004_annotation_revisions"


def _uuid(value):
    return UUID(value) if value is not None else None


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _missing(entity):
    return AnnotationError(404, f"ANNOTATION_{entity}_NOT_FOUND", f"Annotation {entity.lower()} not found")


def _unlinked():
    return AnnotationError(409, "ASSET_NOT_LINKED", "Asset is not linked to the project")


def _summary(row) -> RevisionSummary:
    return RevisionSummary(UUID(row.id), UUID(row.set_id), row.revision_no, _uuid(row.parent_revision_id),
                           _utc(row.created_at), row.status, row.image_label_count, row.object_count,
                           _uuid(row.operation_id))


def _set(row) -> AnnotationSet:
    if row.latest_revision_id is not None and row.latest_no is None:
        raise AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE", "Invalid latest revision pointer")
    return AnnotationSet(UUID(row.id), UUID(row.project_id), UUID(row.asset_id), row.name,
                         row.task_kind, _uuid(row.latest_revision_id), row.latest_no,
                         _utc(row.created_at), _utc(row.updated_at),
                         annotation_state(row.latest_no, row.label_count, row.object_count),
                         bool(row.linked))


def _revision_query(*, detail=False):
    columns = tuple(R.c) if detail else tuple(c for c in R.c if c.name != "classes_snapshot")
    return select(*columns, select(func.count()).select_from(L).where(L.c.revision_id == R.c.id)
                  .correlate(R).scalar_subquery().label("image_label_count"),
                  select(func.count()).select_from(objects_table).where(objects_table.c.revision_id == R.c.id)
                  .correlate(R).scalar_subquery().label("object_count"))


def _set_query():
    latest = R.alias("latest")
    return select(S, latest.c.revision_no.label("latest_no"),
                  select(func.count()).select_from(L).where(L.c.revision_id == latest.c.id)
                  .correlate(latest).scalar_subquery().label("label_count"),
                  select(func.count()).select_from(objects_table).where(objects_table.c.revision_id == latest.c.id)
                  .correlate(latest).scalar_subquery().label("object_count"),
                  exists(select(1).select_from(PA).where(
                      PA.c.project_id == S.c.project_id, PA.c.asset_id == S.c.asset_id
                  )).correlate(S).label("linked")).select_from(
        S.join(P, S.c.project_id == P.c.id).join(A, S.c.asset_id == A.c.id)
        .outerjoin(latest, and_(latest.c.id == S.c.latest_revision_id, latest.c.set_id == S.c.id))
    ).where(P.c.deleted_at.is_(None), A.c.deleted_at.is_(None))


class SQLAnnotationRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def check_ready(self) -> None:
        with self.engine.connect() as conn:
            version = conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()
            if version not in (HEAD, "0005_dataset_catalog", "0006_dataset_split", "0007_dataset_publication", "0008_durable_jobs", "0009_job_blobs", "0010_history_compat"):
                raise AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE", "Annotation schema upgrade required")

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
            raise AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE",
                                  "Annotation write unavailable; reconcile before retry") from exc

    def _locked(self, query):
        return query.with_for_update() if self.engine.dialect.name == "postgresql" else query

    def _pair(self, conn, project_id, asset_id, *, lock=False):
        project = select(P.c.id).where(P.c.id == project_id, P.c.deleted_at.is_(None))
        if conn.execute(self._locked(project) if lock else project).first() is None:
            raise AnnotationError(404, "PROJECT_NOT_FOUND", "Project not found")
        link = select(PA.c.asset_id).where(PA.c.project_id == project_id, PA.c.asset_id == asset_id)
        query = select(A.c.width, A.c.height).where(A.c.id == asset_id, A.c.deleted_at.is_(None))
        if not lock:
            query = query.add_columns(exists(link).label("linked"))
        asset = conn.execute(query).first()
        if asset is None:
            raise AnnotationError(404, "ASSET_NOT_FOUND", "Asset not found")
        linked = (conn.execute(self._locked(link)).first() is not None) if lock else bool(asset.linked)
        return asset, linked

    def _read_set(self, conn, set_id: UUID):
        row = conn.execute(_set_query().where(S.c.id == str(set_id))).first()
        if row is None:
            raise _missing("SET")
        return _set(row)

    @staticmethod
    def _audit(conn, action, entity_type, entity_id):
        conn.execute(insert(models.audit_events).values(
            id=str(uuid4()), actor="api-token", action=action, entity_type=entity_type,
            entity_id=str(entity_id), details={},
        ))

    def list_sets(self, project_id: UUID, asset_id: UUID, limit: int, offset: int):
        with self.engine.connect() as conn:
            _, linked = self._pair(conn, str(project_id), str(asset_id))
            criteria = and_(S.c.project_id == str(project_id), S.c.asset_id == str(asset_id))
            total = conn.scalar(select(func.count()).select_from(S).where(criteria)) or 0
            if not linked and not total:
                raise AnnotationError(404, "ASSET_NOT_FOUND", "Asset has no membership or annotation history")
            rows = conn.execute(_set_query().where(criteria).order_by(
                S.c.created_at.desc(), S.c.id).limit(limit).offset(offset)).all()
            return CatalogPage([_set(row) for row in rows], total, limit, offset)

    def get_set(self, set_id: UUID):
        with self.engine.connect() as conn:
            return self._read_set(conn, set_id)

    def create_set(self, command: CreateAnnotationSet):
        pid, aid = str(command.project_id), str(command.asset_id)
        with self._write() as conn:
            _, linked = self._pair(conn, pid, aid, lock=True)
            if not linked:
                raise _unlinked()
            if conn.scalar(select(S.c.id).where(S.c.project_id == pid, S.c.asset_id == aid,
                                                S.c.name == command.name)):
                raise AnnotationError(409, "ANNOTATION_SET_NAME_CONFLICT", "Annotation set name already exists")
            sid = uuid4()
            conn.execute(insert(S).values(id=str(sid), project_id=pid, asset_id=aid,
                                          name=command.name, task_kind=command.task_kind))
            self._audit(conn, "create", "annotation_set", sid)
            return self._read_set(conn, sid)

    def list_revisions(self, set_id: UUID, limit: int, offset: int):
        with self.engine.connect() as conn:
            self._read_set(conn, set_id)
            criterion = R.c.set_id == str(set_id)
            total = conn.scalar(select(func.count()).select_from(R).where(criterion)) or 0
            rows = conn.execute(_revision_query().where(criterion).order_by(
                R.c.revision_no.desc(), R.c.id).limit(limit).offset(offset)).all()
            return CatalogPage([_summary(row) for row in rows], total, limit, offset)

    def _read_revision(self, conn, revision_id: UUID):
        row = conn.execute(_revision_query(detail=True).join(S, R.c.set_id == S.c.id)
                           .join(P, S.c.project_id == P.c.id).join(A, S.c.asset_id == A.c.id)
                           .where(R.c.id == str(revision_id), P.c.deleted_at.is_(None),
                                  A.c.deleted_at.is_(None))).first()
        if row is None:
            raise _missing("REVISION")
        labels = tuple(ImageLabel(UUID(item.class_id)) for item in conn.execute(
            select(L.c.class_id).where(L.c.revision_id == str(revision_id)).order_by(L.c.class_id)))
        objects = tuple(ObjectAnnotation(UUID(item.object_key), UUID(item.class_id),
                                         Geometry(item.x, item.y, item.width, item.height), item.kind)
                        for item in conn.execute(select(objects_table).where(objects_table.c.revision_id == str(revision_id))
                                                 .order_by(objects_table.c.object_key)))
        if not isinstance(row.classes_snapshot, list):
            raise AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE", "Invalid class snapshot")
        snapshot = tuple(ClassSnapshot(**{**item, "id": UUID(item["id"])})
                         for item in row.classes_snapshot)
        return AnnotationRevision(**asdict(_summary(row)), image_labels=labels, objects=objects,
                                  classes_snapshot=snapshot)

    def read_revision_in_transaction(self, conn, revision_id: UUID):
        """Read pinned content using the dataset caller's existing SQL transaction."""
        return self._read_revision(conn, revision_id)

    def get_revision(self, revision_id: UUID):
        with self.engine.connect() as conn:
            return self._read_revision(conn, revision_id)

    def append_revision(self, set_id: UUID, command: AppendRevision) -> AppendResult:
        with self._write() as conn:
            row = conn.execute(select(S).where(S.c.id == str(set_id))).first()
            if row is None:
                raise _missing("SET")
            # Project -> active membership -> set -> sorted classes. A project
            # row lock also serializes set-name creation in this project.
            image, linked = self._pair(conn, row.project_id, row.asset_id, lock=True)
            row = conn.execute(self._locked(select(S).where(S.c.id == str(set_id)))).one()
            if command.operation_id is not None:
                previous = conn.scalar(select(R.c.id).where(R.c.set_id == str(set_id),
                                             R.c.operation_id == str(command.operation_id)))
                if previous is not None:
                    saved = self._read_revision(conn, UUID(previous))
                    if (saved.parent_revision_id != command.base_revision_id
                            or saved.image_labels != command.image_labels or saved.objects != command.objects):
                        raise AnnotationError(409, "OPERATION_ID_CONFLICT", "Operation ID already used for another payload")
                    return AppendResult(saved, False)
            if not linked:
                raise _unlinked()
            latest = _uuid(row.latest_revision_id)
            number = None
            if latest is not None:
                number = conn.scalar(select(R.c.revision_no).where(
                    R.c.id == str(latest), R.c.set_id == str(set_id)))
                if number is None:
                    raise AnnotationError(503, "ANNOTATION_STORAGE_UNAVAILABLE", "Invalid latest revision pointer")
            if latest != command.base_revision_id:
                raise revision_conflict(latest, number)
            # One batch query, lock classes in deterministic order.
            ids = [str(item) for item in sorted(command.class_ids, key=str)]
            records = {}
            if ids:
                for cls in conn.execute(self._locked(select(C).where(C.c.id.in_(ids)).order_by(C.c.id))):
                    record = ClassRecord(UUID(cls.id), UUID(cls.project_id), cls.code, cls.name,
                                         cls.color_hex, cls.kind, cls.is_active, cls.revision)
                    records[record.id] = record
            snapshot = validate_revision(command, project_id=UUID(row.project_id), task_kind=row.task_kind,
                                         width=image.width, height=image.height, classes=records)
            rid = uuid4()
            conn.execute(insert(R).values(
                id=str(rid), set_id=str(set_id), revision_no=(number or 0) + 1,
                parent_revision_id=row.latest_revision_id, status="saved",
                classes_snapshot=[{**asdict(item), "id": str(item.id)} for item in snapshot],
                operation_id=str(command.operation_id) if command.operation_id else None,
            ))
            if command.image_labels:
                conn.execute(insert(L), [{"id": str(uuid4()), "revision_id": str(rid),
                                          "class_id": str(item.class_id)} for item in command.image_labels])
            if command.objects:
                conn.execute(insert(objects_table), [{"id": str(uuid4()), "revision_id": str(rid),
                                          "object_key": str(item.id), "class_id": str(item.class_id),
                                          "kind": item.kind, **asdict(item.geometry), "attributes": {}}
                                         for item in command.objects])
            changed = conn.execute(update(S).where(
                S.c.id == str(set_id), S.c.latest_revision_id == row.latest_revision_id
            ).values(latest_revision_id=str(rid), updated_at=models.utc_now()))
            if changed.rowcount != 1:
                raise revision_conflict(latest, number)
            self._audit(conn, "append", "annotation_revision", rid)
            return AppendResult(self._read_revision(conn, rid), True)
