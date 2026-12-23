"""Stage 5-B SQL catalog; no provider-specific types escape the repository."""
from contextlib import contextmanager
from datetime import timezone
from uuid import UUID, uuid4

from sqlalchemy import delete, func, insert, literal, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, OperationalError

from app.domain.catalog import normalize_search
from app.domain.dataset_statistics import dataset_statistics
from app.domain.annotations import AnnotationError
from app.domain.dataset_validation import validate_dataset, require_valid_publication
from app.storage.sql.annotation_repository import SQLAnnotationRepository
from app.domain.datasets import (
    DatasetError, DatasetRecord, DatasetVersionRecord, dataset_conflict,
    dataset_values, require_revision, DraftItem, bounded_items,
    invalid_item_reference, check_draft_revision, assign_split, split_provenance,
    validate_publish_command, publication_retry, publication_metadata, check_publication,
)
from app.storage.contracts.repositories import CatalogPage
from app.storage.sql import models

D, V, P = models.datasets, models.dataset_versions, models.projects
HEAD = "0007_dataset_publication"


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
                                _utc(row.published_at) if row.published_at else None, row.split_provenance, row.classes_snapshot, row.publication)


class SQLDatasetRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def check_ready(self):
        try:
            with self.engine.connect() as conn:
                if conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one() not in (HEAD, "0008_durable_jobs", "0009_job_blobs", "0010_history_compat"):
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
            row = self._row(conn, V, version_id)
            if row.state == "published":
                self._check_published(conn, row)
            return _version(row)

    def create_draft(self, dataset_id, expected_revision):
        with self._write() as conn:
            self._active_for_write(conn, dataset_id, expected_revision)
            criteria = V.c.dataset_id == str(dataset_id)
            if conn.scalar(select(V.c.id).where(criteria, V.c.state == "draft")):
                raise dataset_conflict("An active draft already exists")
            previous = conn.execute(select(V).where(criteria, V.c.state == "published")
                                    .order_by(V.c.version_no.desc()).limit(1)).first()
            number = previous.version_no + 1 if previous else 1
            vid = uuid4()
            conn.execute(insert(V).values(id=str(vid), dataset_id=str(dataset_id),
                                          version_no=number, state="draft", classes_snapshot=[],
                                          split_provenance=previous.split_provenance if previous else None))
            if previous:
                items_table = models.dataset_items
                self._check_published(conn, previous)
                conn.execute(insert(items_table).from_select(["version_id", "asset_id", "split", "annotation_revision_id"],
                    select(literal(str(vid)), items_table.c.asset_id, items_table.c.split, items_table.c.annotation_revision_id)
                    .where(items_table.c.version_id == previous.id)))
            self._change(conn, dataset_id, expected_revision)
            self._audit(conn, "create", "dataset_version", vid)
            return _version(self._row(conn, V, vid))


    def list_items(self, version_id, limit, offset):
        # Keep revision, total and page in one snapshot, even past the last item.
        t = models.dataset_items
        criterion = t.c.version_id == str(version_id)
        total = select(func.count()).select_from(t).where(criterion).scalar_subquery()
        page = (select(t.c.version_id, t.c.asset_id, t.c.annotation_revision_id, t.c.split)
                .where(criterion).order_by(t.c.asset_id).limit(limit).offset(offset).subquery())
        with self.engine.connect() as conn:
            rows = conn.execute(select(V.c.revision, total.label("total"), page)
                                .select_from(V.outerjoin(page, page.c.version_id == V.c.id))
                                .where(V.c.id == str(version_id)).order_by(page.c.asset_id)).all()
            if not rows:
                raise _missing("Dataset version")
            items = [DraftItem(UUID(row.asset_id), UUID(row.annotation_revision_id)
                               if row.annotation_revision_id else None, row.split)
                     for row in rows if row.asset_id is not None]
            return rows[0].revision, CatalogPage(items, rows[0].total, limit, offset)

    def _draft_for_write(self, conn, version_id, expected):
        require_revision(expected)
        v = self._row(conn, V, version_id)
        d = self._row(conn, D, v.dataset_id)
        self._project(conn, d.project_id, write=True)
        d = conn.execute(self._lock(select(D).where(D.c.id == d.id))).one()
        v = conn.execute(self._lock(select(V).where(V.c.id == str(version_id)))).one()
        check_draft_revision(v.state, d.deleted_at is not None, v.revision, expected)
        return d, v

    def _validate_items(self, conn, project_id, items):
        # Chunk IN predicates for portable SQLite bind counts. Lock memberships
        # against concurrent unlink; project lock orders against annotation saves.
        A, PA = models.assets, models.project_assets
        R, S = models.annotation_revisions, models.annotation_sets
        for start in range(0, len(items), 400):
            chunk = items[start:start+400]
            aids = [str(item.asset_id) for item in chunk]
            query = (select(PA.c.asset_id).select_from(PA.join(A, PA.c.asset_id == A.c.id))
                     .where(PA.c.project_id == project_id, PA.c.asset_id.in_(aids),
                            A.c.deleted_at.is_(None)).order_by(PA.c.asset_id))
            linked = set(conn.scalars(self._lock(query)))
            if linked != set(aids):
                raise invalid_item_reference()
            pairs = {str(item.annotation_revision_id): str(item.asset_id)
                     for item in chunk if item.annotation_revision_id is not None}
            if pairs:
                # Compare each pair, not just the set of revision IDs.
                refs = dict(conn.execute(select(R.c.id, S.c.asset_id)
                            .select_from(R.join(S, R.c.set_id == S.c.id))
                            .where(S.c.project_id == project_id, R.c.id.in_(list(pairs)),
                                   R.c.status == "saved")).all())
                if any(refs.get(str(item.annotation_revision_id)) != str(item.asset_id)
                       for item in chunk if item.annotation_revision_id is not None):
                    raise invalid_item_reference()

    def _store_items(self, conn, d, v, items, provenance, action):
        items_table = models.dataset_items
        self._validate_items(conn, d.project_id, items)
        conn.execute(delete(items_table).where(items_table.c.version_id == v.id))
        if items:
            conn.execute(insert(items_table), [
                {"version_id": v.id, "asset_id": str(item.asset_id), "split": item.split,
                 "annotation_revision_id": str(item.annotation_revision_id) if item.annotation_revision_id else None}
                for item in items])
        changed = conn.execute(update(V).where(V.c.id == v.id, V.c.revision == v.revision,
                                               V.c.state == "draft")
                               .values(revision=v.revision + 1, split_provenance=provenance))
        if changed.rowcount != 1:
            raise dataset_conflict("Dataset version revision has changed")
        self._change(conn, d.id, d.revision)
        self._audit(conn, action, "dataset_version", UUID(v.id))
        return _version(self._row(conn, V, v.id))

    def replace_items(self, version_id, expected_revision, items):
        items = bounded_items(items)
        with self._write() as conn:
            d, v = self._draft_for_write(conn, version_id, expected_revision)
            return self._store_items(conn, d, v, items, None, "items")

    def auto_split(self, version_id, expected_revision, spec):
        items_table = models.dataset_items
        with self._write() as conn:
            d, v = self._draft_for_write(conn, version_id, expected_revision)
            rows = conn.execute(select(items_table).where(items_table.c.version_id == v.id)).all()
            items = bounded_items(DraftItem(UUID(row.asset_id),
                                  UUID(row.annotation_revision_id) if row.annotation_revision_id else None,
                                  row.split) for row in rows)
            return self._store_items(conn, d, v, assign_split(items, spec), split_provenance(spec), "split")


    def _validation_report(self, conn, d, v, allow_unannotated):
        """Use the caller's transaction; publish must call this under the same locks."""
        items_table, A, PA = models.dataset_items, models.assets, models.project_assets
        R, S = models.annotation_revisions, models.annotation_sets
        rows = conn.execute(select(items_table).where(items_table.c.version_id == v.id)).all()
        items = bounded_items(DraftItem(UUID(row.asset_id),
                              UUID(row.annotation_revision_id) if row.annotation_revision_id else None,
                              row.split) for row in rows)
        linked, scopes = {}, {}
        for start in range(0, len(items), 400):
            chunk = items[start:start+400]
            aids = [str(item.asset_id) for item in chunk]
            query = select(A.c.id, A.c.width, A.c.height).select_from(
                PA.join(A, PA.c.asset_id == A.c.id)).where(
                PA.c.project_id == d.project_id, A.c.id.in_(aids),
                A.c.deleted_at.is_(None)).order_by(A.c.id)
            linked.update({row.id: (row.width, row.height)
                           for row in conn.execute(self._lock(query))})
            rids = [str(item.annotation_revision_id) for item in chunk if item.annotation_revision_id]
            if rids:
                scopes.update({row.id: (row.asset_id, row.task_kind)
                               for row in conn.execute(select(R.c.id, S.c.asset_id, S.c.task_kind)
                                   .select_from(R.join(S, R.c.set_id == S.c.id))
                                   .where(S.c.project_id == d.project_id, R.c.id.in_(rids),
                                          R.c.status == "saved"))})
        annotations = SQLAnnotationRepository(self.engine)

        def resolve(item):
            dimensions = linked.get(str(item.asset_id))
            if dimensions is None:
                return None
            if item.annotation_revision_id is None:
                return (*dimensions, None, None)
            scope = scopes.get(str(item.annotation_revision_id))
            if scope is None or scope[0] != str(item.asset_id):
                return None
            try:
                pinned = annotations.read_revision_in_transaction(conn, item.annotation_revision_id)
            except (AnnotationError, ValueError, TypeError, KeyError, AttributeError) as exc:
                raise _unavailable() from exc
            return (*dimensions, scope[1], pinned)

        return validate_dataset(version_id=UUID(v.id), revision=v.revision,
                                project_id=UUID(d.project_id), items=items,
                                provenance=v.split_provenance,
                                allow_unannotated=allow_unannotated, resolve=resolve)

    def validate_version(self, version_id, expected_revision, allow_unannotated=False):
        # Read-only business operation, but take the same locks as publish.
        # This serializes draft changes, unlink, and project archival.
        with self._write() as conn:
            d, v = self._draft_for_write(conn, version_id, expected_revision)
            return self._validation_report(conn, d, v, allow_unannotated)


    @staticmethod
    def _items_in_transaction(conn, version_id):
        items_table = models.dataset_items
        return bounded_items(DraftItem(UUID(row.asset_id),
                UUID(row.annotation_revision_id) if row.annotation_revision_id else None, row.split)
                for row in conn.execute(select(items_table).where(items_table.c.version_id == str(version_id))))

    def _check_published(self, conn, version):
        try:
            check_publication(self._items_in_transaction(conn, version.id), version.split_provenance,
                              version.classes_snapshot, version.publication)
        except (DatasetError, ValueError, TypeError, KeyError) as exc:
            raise _unavailable() from exc

    def publish(self, version_id, expected_revision, allow_unannotated, operation_id):
        validate_publish_command(expected_revision, allow_unannotated, operation_id)
        with self._write() as conn:
            v = self._row(conn, V, version_id)
            d = self._row(conn, D, v.dataset_id)
            conn.execute(self._lock(select(P.c.id).where(P.c.id == d.project_id))).one()
            d = conn.execute(self._lock(select(D).where(D.c.id == d.id))).one()
            v = conn.execute(self._lock(select(V).where(V.c.id == str(version_id)))).one()
            if publication_retry(v.state, v.revision, v.publication, expected_revision,
                                 allow_unannotated, operation_id):
                self._check_published(conn, v)
                return _version(v)
            self._project(conn, d.project_id, write=True)
            check_draft_revision(v.state, d.deleted_at is not None, v.revision, expected_revision)
            snapshot = require_valid_publication(self._validation_report(conn, d, v, allow_unannotated))
            publication = publication_metadata(self._items_in_transaction(conn, v.id), v.split_provenance,
                                               snapshot, allow_unannotated, operation_id)
            changed = conn.execute(update(V).where(V.c.id == v.id, V.c.state == "draft",
                        V.c.revision == expected_revision).values(state="published", revision=v.revision+1,
                        published_at=models.utc_now(), classes_snapshot=snapshot, publication=publication))
            if changed.rowcount != 1:
                raise dataset_conflict("Dataset version revision has changed")
            self._change(conn, d.id, d.revision)
            self._audit(conn, "publish", "dataset_version", version_id)
            return _version(self._row(conn, V, v.id))


    def statistics(self, version_id):
        # Lock the version only: all supported mutations take this lock before
        # changing item rows. Historical annotation content and asset facts
        # are immutable; no dependence on active membership or current classes.
        items_table, A = models.dataset_items, models.assets
        R, S = models.annotation_revisions, models.annotation_sets
        L, objects_table = models.image_labels, models.object_annotations
        with self._write() as conn:
            v = conn.execute(self._lock(select(V).where(V.c.id == str(version_id)))).first()
            if v is None:
                raise _missing("Dataset version")
            d = self._row(conn, D, v.dataset_id)
            rows = conn.execute(select(items_table.c.asset_id, items_table.c.annotation_revision_id, items_table.c.split,
                         A.c.byte_size, A.c.deleted_at, R.c.status, R.c.classes_snapshot,
                         S.c.project_id, S.c.asset_id.label("revision_asset"))
                .select_from(items_table.outerjoin(A, items_table.c.asset_id == A.c.id)
                              .outerjoin(R, items_table.c.annotation_revision_id == R.c.id)
                              .outerjoin(S, R.c.set_id == S.c.id))
                .where(items_table.c.version_id == v.id)).all()
            items, facts = [], {}
            for row in rows:
                try:
                    aid = UUID(row.asset_id)
                    rid = UUID(row.annotation_revision_id) if row.annotation_revision_id is not None else None
                    if str(aid) != row.asset_id or (rid is not None and str(rid) != row.annotation_revision_id):
                        raise ValueError("Noncanonical persisted UUID")
                    item = DraftItem(aid, rid, row.split)
                except (DatasetError, ValueError, TypeError, AttributeError) as exc:
                    raise _unavailable() from exc
                if row.byte_size is None or row.deleted_at is not None:
                    raise _unavailable()
                if item.annotation_revision_id is not None and (
                    row.status != "saved" or row.project_id != d.project_id
                    or row.revision_asset != row.asset_id or not isinstance(row.classes_snapshot, list)
                ):
                    raise _unavailable()
                items.append(item)
                facts[row.asset_id] = row
            try:
                items = bounded_items(items)
            except DatasetError as exc:
                raise _unavailable() from exc
            if v.state == "published":
                try:
                    check_publication(items, v.split_provenance, v.classes_snapshot, v.publication)
                except (DatasetError, ValueError, TypeError, KeyError) as exc:
                    raise _unavailable() from exc
            def grouped(table):
                result = {}
                # Join through the version, no IN parameter explosion, no N+1.
                query = select(items_table.c.asset_id, table.c.class_id, func.count().label("n")).select_from(
                    items_table.join(table, items_table.c.annotation_revision_id == table.c.revision_id)
                ).where(items_table.c.version_id == v.id)
                grouping = [items_table.c.asset_id, table.c.class_id]
                if table is objects_table:
                    query = query.add_columns(objects_table.c.kind)
                    grouping.append(objects_table.c.kind)
                for row in conn.execute(query.group_by(*grouping)):
                    if table is objects_table and row.kind != "bbox":
                        raise _unavailable()
                    result.setdefault(row.asset_id, {})[row.class_id] = row.n
                return result
            labels, objects = grouped(L), grouped(objects_table)
            def resolve(item):
                aid = str(item.asset_id)
                row = facts[aid]
                label_counts, object_counts = labels.get(aid, {}), objects.get(aid, {})
                if item.annotation_revision_id is not None:
                    try:
                        ids = [c["id"] for c in row.classes_snapshot]
                        if len(ids) != len(set(ids)) or set(ids) != set(label_counts) | set(object_counts):
                            raise ValueError("Snapshot mismatch")
                    except (TypeError, KeyError, ValueError) as exc:
                        raise _unavailable() from exc
                return row.byte_size, label_counts, object_counts
            return dataset_statistics(_version(v), items, resolve)
