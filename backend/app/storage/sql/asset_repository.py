"""Stage 3-C: atomic SQL Asset, original blob, preview and Project link.

SQLAlchemy Core works with SQLite and PostgreSQL. The same database owns
metadata and binary data: no filesystem, S3 or HTTP dependencies.
"""
from __future__ import annotations

import errno
import hashlib
import sqlite3
import tempfile
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, exists, func, insert, not_, or_, select, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.domain.assets import (
    AnnotationSummary, AssetError, AssetListEntry, AssetListQuery, AssetMembership, AssetUserMetadata, AssetWriteResult,
    ImageFacts, StoredAsset, Thumbnail, validate_original_filename, validate_user_description,
)
from app.domain.catalog import normalize_search, stale_revision
from app.storage.contracts.repositories import CatalogPage
from app.storage.sql import models
from app.storage.sql.history import history_enabled


class SQLAssetRepository:
    """One SQL transaction per upload; global SHA dedup and per-project M:N links.

    The original input has passed ImageInspector, but is rehashed before write
    to reject mutation between validation and persistence. LargeBinary values
    are inserted incrementally on SQLite; PostgreSQL BYTEA binds one value.
    """

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @staticmethod
    def _audit(conn: Connection, action: str, entity_id: UUID) -> None:
        conn.execute(insert(models.audit_events).values(
            id=str(uuid4()), actor="api-token", action=action,
            entity_type="asset", entity_id=str(entity_id), details={},
        ))

    @staticmethod
    def _is_dedup_conflict(exc: IntegrityError) -> bool:
        """Retry only the two known uniqueness races, not arbitrary FK errors."""
        name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if name in {"assets_sha256_key", "project_assets_pkey"}:
            return True
        detail = str(exc.orig).lower()
        return (
            "unique constraint failed: assets.sha256" in detail
            or "unique constraint failed: project_assets.project_id, project_assets.asset_id" in detail
        )

    @staticmethod
    def _ensure_project(conn: Connection, project_id: UUID) -> None:
        exists = conn.scalar(select(models.projects.c.id).where(
            models.projects.c.id == str(project_id),
            models.projects.c.deleted_at.is_(None),
        ))
        if exists is None:
            raise AssetError(404, "PROJECT_NOT_FOUND", "Active project not found")

    @staticmethod
    def _find_sha(conn: Connection, sha: str):
        row=conn.execute(select(models.assets).where(models.assets.c.sha256==sha)).first()
        if row is not None and row.deleted_at is not None:
            raise AssetError(409,"ASSET_ARCHIVED","Original belongs to a deleted Asset")
        return row

    @staticmethod
    def _get_asset(conn: Connection, asset_id: UUID):
        return conn.execute(select(models.assets).where(
            models.assets.c.id == str(asset_id),
            models.assets.c.deleted_at.is_(None),
        )).first()

    @staticmethod
    def _require_existing_payload(conn: Connection, asset_id: UUID) -> None:
        if conn.scalar(select(models.asset_blobs.c.asset_id).where(
                models.asset_blobs.c.asset_id == str(asset_id))) is None:
            raise AssetError(503, "ASSET_INTEGRITY_ERROR", "Original blob missing")
        if conn.scalar(select(models.asset_previews.c.id).where(
                models.asset_previews.c.asset_id == str(asset_id),
                models.asset_previews.c.variant == "thumb",
        )) is None:
            raise AssetError(503, "PREVIEW_UNAVAILABLE", "Thumbnail is missing")

    @staticmethod
    def _link(conn: Connection, project_id: UUID, asset_id: UUID,
              display_name: str | None) -> bool:
        prior = conn.scalar(select(models.project_assets.c.asset_id).where(
            models.project_assets.c.project_id == str(project_id),
            models.project_assets.c.asset_id == str(asset_id),
        ))
        if prior is not None:
            return False
        if history_enabled(conn):
            conn.execute(delete(models.catalog_history).where(
                models.catalog_history.c.kind=="project_assets",
                models.catalog_history.c.identity==f"{project_id}_{asset_id}",
            ))
        conn.execute(insert(models.project_assets).values(
            project_id=str(project_id), asset_id=str(asset_id),
            display_name=display_name,
            display_name_search=normalize_search(display_name) if display_name else None,
        ))
        return True

    def _save(self, conn: Connection, project_id: UUID,
              facts: ImageFacts, original: BinaryIO, thumbnail: Thumbnail,
              display_name: str | None) -> AssetWriteResult:
        self._ensure_project(conn, project_id)
        row = self._find_sha(conn, facts.sha256)
        created = row is None
        if created:
            asset_id = uuid4()
            conn.execute(insert(models.assets).values(
                id=str(asset_id), sha256=facts.sha256,
                original_filename=facts.original_filename,
                filename_search=normalize_search(facts.original_filename),
                mime_type=facts.mime_type, byte_size=facts.byte_size,
                width=facts.width, height=facts.height,
                channels=facts.channels, bit_depth=facts.bit_depth,
                image_metadata={"frame_count": facts.frame_count,
                                "source_mode": facts.source_mode},
            ))
            if self.engine.dialect.name == "sqlite":
                conn.execute(insert(models.asset_blobs).values(
                    asset_id=str(asset_id), data=func.zeroblob(facts.byte_size),
                    sha256=facts.sha256,
                ))
                rowid = conn.exec_driver_sql(
                    "SELECT rowid FROM asset_blobs WHERE asset_id = ?",
                    (str(asset_id),),
                ).scalar_one()
                digest = hashlib.sha256()
                length = 0
                original.seek(0)
                try:
                    with conn.connection.driver_connection.blobopen(
                        "asset_blobs", "data", int(rowid), readonly=False,
                    ) as blob:
                        while piece := original.read(1024 * 1024):
                            length += len(piece)
                            if length > facts.byte_size:
                                raise AssetError(422, "SOURCE_CHANGED", "Image bytes changed since inspection")
                            digest.update(piece)
                            blob.write(piece)
                    if length != facts.byte_size or digest.hexdigest() != facts.sha256:
                        raise AssetError(422, "SOURCE_CHANGED", "Image bytes changed since inspection")
                finally:
                    original.seek(0)
            else:
                # A fresh BYTEA insertion requires one driver parameter.
                # Do not allocate it for an already deduplicated Asset.
                original.seek(0)
                try:
                    payload = original.read(facts.byte_size + 1)
                finally:
                    original.seek(0)
                if len(payload) != facts.byte_size or hashlib.sha256(payload).hexdigest() != facts.sha256:
                    raise AssetError(422, "SOURCE_CHANGED", "Image bytes changed since inspection")
                conn.execute(insert(models.asset_blobs).values(
                    asset_id=str(asset_id), data=payload, sha256=facts.sha256,
                ))
            conn.execute(insert(models.asset_previews).values(
                id=str(uuid4()), asset_id=str(asset_id),
                variant=thumbnail.variant, mime_type=thumbnail.mime_type,
                width=thumbnail.width, height=thumbnail.height,
                data=thumbnail.data,
            ))
            self._audit(conn, "create", asset_id)
        else:
            asset_id = UUID(row.id)
            self._require_existing_payload(conn, asset_id)
        linked = self._link(conn, project_id, asset_id, display_name)
        if linked:
            self._audit(conn, "link", asset_id)
        return AssetWriteResult(asset_id, project_id, facts.sha256, created, linked)

    def create_linked_asset(self, project_id: UUID, facts: ImageFacts,
                            source: BinaryIO, thumbnail: Thumbnail, *,
                            display_name: str | None = None) -> AssetWriteResult:
        """Commit source+metadata+preview+link before returning success.

        Source is borrowed and rewound, never closed. The entire operation is
        independent of S3 and never modifies the source bytes.
        """
        validate_original_filename(facts.original_filename)
        if display_name is not None:
            display_name = validate_original_filename(display_name)
        if not thumbnail.data or thumbnail.width <= 0 or thumbnail.height <= 0:
            raise ValueError("Thumbnail must be nonempty with positive dimensions")
        source.seek(0)
        digest = hashlib.sha256()
        length = 0
        try:
            while piece := source.read(1024 * 1024):
                length += len(piece)
                if length > facts.byte_size:
                    raise AssetError(422, "SOURCE_CHANGED", "Image bytes changed since inspection")
                digest.update(piece)
        finally:
            source.seek(0)
        if length != facts.byte_size or digest.hexdigest() != facts.sha256:
            raise AssetError(422, "SOURCE_CHANGED", "Image bytes changed since inspection")

        try:
            with self.engine.begin() as conn:
                return self._save(conn, project_id, facts, source, thumbnail, display_name)
        except IntegrityError as exc:
            if not self._is_dedup_conflict(exc):
                raise
            # On a concurrent SHA/link uniqueness race, retry by reading the
            # committed winner using a fresh transaction. Do not conceal
            # unrelated constraint failures.
            with self.engine.begin() as conn:
                row = self._find_sha(conn, facts.sha256)
                if row is None:
                    raise exc
                self._ensure_project(conn, project_id)
                asset_id = UUID(row.id)
                self._require_existing_payload(conn, asset_id)
                linked = self._link(conn, project_id, asset_id, display_name)
                if linked:
                    self._audit(conn, "link", asset_id)
                return AssetWriteResult(asset_id, project_id, facts.sha256, False, linked)

    @staticmethod
    def _asset_from_row(row) -> StoredAsset:
        meta = row.image_metadata or {}
        facts = ImageFacts(
            original_filename=row.original_filename, sha256=row.sha256,
            byte_size=row.byte_size, mime_type=row.mime_type,
            width=row.width, height=row.height, channels=row.channels,
            bit_depth=row.bit_depth, frame_count=int(meta.get("frame_count", 1)),
            source_mode=str(meta.get("source_mode", "")),
        )
        return StoredAsset(UUID(row.id), facts, row.created_at)

    def get_asset(self, asset_id: UUID) -> StoredAsset | None:
        with self.engine.connect() as conn:
            row = self._get_asset(conn, asset_id)
        return self._asset_from_row(row) if row is not None else None

    def check_ready(self) -> None:
        # StorageBackend already checks the SQL connection/schema.
        pass

    def list_memberships(self, asset_id: UUID) -> list[AssetMembership]:
        return self.membership_page(asset_id, None, 0).items

    def membership_page(self, asset_id: UUID, limit: int | None, offset: int) -> CatalogPage[AssetMembership]:
        links, projects = models.project_assets, models.projects
        source = links.join(projects, links.c.project_id == projects.c.id)
        criteria = and_(links.c.asset_id == str(asset_id), projects.c.deleted_at.is_(None))
        query = select(links.c.project_id, projects.c.name, links.c.display_name,
                       links.c.added_at).select_from(source).where(criteria).order_by(links.c.project_id)
        with self.engine.connect() as conn:
            total = None
            if limit is not None:
                total = conn.scalar(select(func.count()).select_from(source).where(criteria))
                query = query.limit(limit).offset(offset)
            rows = conn.execute(query).all()
        items = [AssetMembership(UUID(row.project_id), row.name, row.display_name, row.added_at)
                 for row in rows]
        return CatalogPage(items, len(items) if total is None else total, limit or len(items), offset)

    def get_user_metadata(self, asset_id: UUID) -> AssetUserMetadata:
        with self.engine.connect() as conn:
            row = self._get_asset(conn, asset_id)
        if row is None:
            raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
        meta = row.image_metadata or {}
        return AssetUserMetadata(asset_id, meta.get("user_description"),
                                 int(meta.get("user_revision", 1)))

    def patch_user_metadata(self, asset_id: UUID, description: str | None,
                            expected_revision: int) -> AssetUserMetadata:
        description = validate_user_description(description)
        table = models.assets
        with self.engine.begin() as conn:
            row = self._get_asset(conn, asset_id)
            if row is None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            meta = dict(row.image_metadata or {})
            if int(meta.get("user_revision", 1)) != expected_revision:
                raise stale_revision()
            # JSON contains immutable decoder facts and additive user fields.
            # A portable SQL CAS on the integer revision prevents lost updates.
            meta.update(user_description=description, user_revision=expected_revision + 1)
            changed = conn.execute(update(table).where(
                table.c.id == str(asset_id), table.c.deleted_at.is_(None),
                func.coalesce(table.c.image_metadata["user_revision"].as_integer(), 1)
                == expected_revision,
            ).values(image_metadata=meta))
            if changed.rowcount != 1:
                raise stale_revision()
            self._audit(conn, "metadata_update", asset_id)
        return AssetUserMetadata(asset_id, description, expected_revision + 1)

    def open_verified_original(self, asset_id: UUID) -> BinaryIO:
        if self.engine.dialect.name == "sqlite":
            return self.open_verified_sqlite_original(asset_id)
        if self.engine.dialect.name == "postgresql":
            return self.open_verified_postgres_original(asset_id)
        raise RuntimeError("Unsupported SQL dialect")

    def list_assets(self, query: AssetListQuery) -> CatalogPage[AssetListEntry]:
        """Two metadata-only statements, or three with active project lookup.

        No source/preview LargeBinary column appears in SELECT or COUNT.
        The ID tie-break makes pages deterministic even at equal timestamps.
        """
        if not 1 <= query.limit <= 100 or query.offset < 0:
            raise AssetError(422, "INVALID_PAGE", "limit/offset are out of range")
        if query.q is not None and len(query.q) > 200:
            raise AssetError(422, "INVALID_SEARCH", "Search is too long")
        if query.mime_type is not None and query.mime_type not in {
            "image/jpeg", "image/png", "image/tiff", "image/webp",
        }:
            raise AssetError(422, "INVALID_MIME_FILTER", "Unsupported MIME type")
        if query.created_from is not None and query.created_to is not None:
            try:
                invalid_range = query.created_from > query.created_to
            except TypeError as exc:
                raise AssetError(
                    422, "INVALID_DATE_RANGE", "Date bounds must use compatible timezones",
                ) from exc
            if invalid_range:
                raise AssetError(422, "INVALID_DATE_RANGE", "Invalid date interval")

        a = models.assets
        pa = models.project_assets
        allowed = {
            "created_at": a.c.created_at, "original_filename": a.c.filename_search,
            "byte_size": a.c.byte_size, "mime_type": a.c.mime_type,
        }
        if query.project_id is not None:
            allowed["added_at"] = pa.c.added_at
        desc = query.sort.startswith("-")
        sort_key = query.sort[1:] if desc else query.sort
        if sort_key not in allowed:
            raise AssetError(422, "INVALID_SORT", "Unsupported asset sort field")
        order = allowed[sort_key].desc() if desc else allowed[sort_key].asc()

        relation = a.join(pa, a.c.id == pa.c.asset_id) if query.project_id else a
        conditions = [a.c.deleted_at.is_(None)]
        if query.project_id is not None:
            conditions.append(pa.c.project_id == str(query.project_id))
        if query.mime_type:
            conditions.append(a.c.mime_type == query.mime_type)
        if query.created_from is not None:
            conditions.append(a.c.created_at >= query.created_from)
        if query.created_to is not None:
            conditions.append(a.c.created_at <= query.created_to)
        if query.q:
            key = normalize_search(query.q)
            if key:
                search = a.c.filename_search.contains(key, autoescape=True)
                if query.project_id is not None:
                    search = or_(
                        search, pa.c.display_name_search.contains(key, autoescape=True),
                    )
                conditions.append(search)
        extra = (
            [pa.c.display_name, pa.c.added_at]
            if query.project_id is not None else []
        )
        if query.class_id is not None or query.annotation_state is not None or query.include_annotation_summary:
            sets = models.annotation_sets
            revisions = models.annotation_revisions
            labels = models.image_labels
            objects = models.object_annotations
            pair = and_(sets.c.project_id == str(query.project_id), sets.c.asset_id == a.c.id)
            current = sets.join(revisions, and_(sets.c.latest_revision_id == revisions.c.id,
                                               revisions.c.set_id == sets.c.id))

            def has_content(class_id=None):
                label_where = [labels.c.revision_id == revisions.c.id]
                object_where = [objects.c.revision_id == revisions.c.id]
                if class_id is not None:
                    label_where.append(labels.c.class_id == str(class_id))
                    object_where.append(objects.c.class_id == str(class_id))
                return or_(exists(select(1).select_from(labels).where(*label_where).correlate(revisions)),
                           exists(select(1).select_from(objects).where(*object_where).correlate(revisions)))

            saved = exists(select(1).select_from(current).where(pair).correlate(a))
            annotated = exists(select(1).select_from(current).where(pair, has_content()).correlate(a))
            if query.annotation_state == "unstarted":
                conditions.append(not_(saved))
            elif query.annotation_state == "empty":
                conditions.extend([saved, not_(annotated)])
            elif query.annotation_state == "annotated":
                conditions.append(annotated)
            if query.class_id is not None:
                conditions.append(exists(select(1).select_from(current).where(
                    pair, has_content(query.class_id)).correlate(a)))
            if query.include_annotation_summary:
                extra.extend([
                    select(func.count()).select_from(sets).where(pair).correlate(a).scalar_subquery().label("ann_sets"),
                    select(func.count()).select_from(current).where(pair).correlate(a).scalar_subquery().label("ann_saved"),
                    annotated.label("ann_has_content"),
                ])
        stmt = select(*a.c, *extra).select_from(relation).where(*conditions)
        with self.engine.connect() as conn:
            if query.project_id is not None:
                self._ensure_project(conn, query.project_id)
            if query.class_id is not None:
                classes = models.classes
                if conn.scalar(select(classes.c.id).where(classes.c.id == str(query.class_id),
                                                          classes.c.project_id == str(query.project_id))) is None:
                    raise AssetError(422, "INVALID_ANNOTATION_FILTER", "Class is outside the selected project")
            total = int(conn.scalar(
                select(func.count()).select_from(relation).where(*conditions)
            ) or 0)
            rows = conn.execute(
                stmt.order_by(order, a.c.id.asc()).limit(query.limit).offset(query.offset)
            ).all()
        return CatalogPage(
            items=[
                AssetListEntry(
                    asset=self._asset_from_row(row),
                    project_id=query.project_id,
                    display_name=row.display_name if query.project_id else None,
                    added_at=row.added_at if query.project_id else None,
                    annotation_summary=AnnotationSummary(
                        "annotated" if row.ann_has_content else "empty" if row.ann_saved else "unstarted",
                        row.ann_sets, row.ann_saved,
                    ) if query.include_annotation_summary else None,
                ) for row in rows
            ],
            total=total, limit=query.limit, offset=query.offset,
        )

    def link_existing_asset(
        self, project_id: UUID, asset_id: UUID, *,
        display_name: str | None = None,
    ) -> AssetWriteResult:
        """Add only the M:N link; never duplicate the binary or overwrite names."""
        if display_name is not None:
            display_name = validate_original_filename(display_name)
        try:
            with self.engine.begin() as conn:
                self._ensure_project(conn, project_id)
                row = self._get_asset(conn, asset_id)
                if row is None:
                    raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
                self._require_existing_payload(conn, asset_id)
                linked = self._link(conn, project_id, asset_id, display_name)
                if linked:
                    self._audit(conn, "link", asset_id)
                return AssetWriteResult(asset_id, project_id, row.sha256, False, linked)
        except IntegrityError as exc:
            if not self._is_dedup_conflict(exc):
                raise
            # Only a concurrent creation of this exact link may be idempotent.
            with self.engine.connect() as conn:
                self._ensure_project(conn, project_id)
                row = self._get_asset(conn, asset_id)
                if row is None:
                    raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
                self._require_existing_payload(conn, asset_id)
                exists = conn.scalar(select(models.project_assets.c.asset_id).where(
                    models.project_assets.c.project_id == str(project_id),
                    models.project_assets.c.asset_id == str(asset_id),
                ))
                if exists is None:
                    raise exc
                return AssetWriteResult(asset_id, project_id, row.sha256, False, False)

    @staticmethod
    def _verified_download_spool() -> BinaryIO:
        """Owned 1MiB-memory-then-disk snapshot; injectable for fault tests."""
        return tempfile.SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b")

    @staticmethod
    def _temporary_download_error(exc: OSError) -> AssetError:
        """Distinguish exhausted temp disk from a corrupt immutable BLOB."""
        full = (
            exc.errno in {errno.ENOSPC, getattr(errno, "EDQUOT", -1)}
            or getattr(exc, "winerror", None) in {39, 112}
        )
        if full:
            return AssetError(
                507, "TEMP_STORAGE_FULL",
                "Insufficient temporary space for verified download",
            )
        return AssetError(
            503, "TEMP_STORAGE_UNAVAILABLE",
            "Temporary storage for verified download is unavailable",
        )

    def open_verified_sqlite_original(
        self, asset_id: UUID, *, chunk_bytes: int = 1024 * 1024,
    ) -> BinaryIO:
        """Validate then spool SQLite BLOB bytes without whole-BLOB reads.

        sqlite3.blobopen reads B-tree payload incrementally through its rowid.
        Complete the checksum and size check before HTTP headers are sent.
        A SpooledTemporaryFile keeps up to 1 MiB in RAM, then rolls to disk;
        the HTTP response is responsible for closing the owned stream.
        This is SQLite-only; PostgreSQL and S3 keep the established behavior.
        """
        if self.engine.dialect.name != "sqlite":
            raise RuntimeError("Incremental SQLite BLOB reader requires SQLite")
        if not 1 <= chunk_bytes <= 1024 * 1024:
            raise ValueError("Chunk size must be 1..1048576 bytes")
        try:
            out = self._verified_download_spool()
        except OSError as exc:
            raise self._temporary_download_error(exc) from exc
        try:
            with self.engine.connect() as conn:
                asset, blobs = models.assets, models.asset_blobs
                row = conn.execute(
                    select(
                        asset.c.sha256, asset.c.byte_size,
                        blobs.c.sha256.label("blob_sha"),
                    ).select_from(
                        asset.outerjoin(blobs, asset.c.id == blobs.c.asset_id),
                    ).where(
                        asset.c.id == str(asset_id),
                        asset.c.deleted_at.is_(None),
                    ),
                ).first()
                if row is None:
                    raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
                if row.blob_sha is None or row.blob_sha != row.sha256:
                    raise AssetError(
                        503, "ASSET_INTEGRITY_ERROR",
                        "Original blob is missing or corrupt",
                    )
                rowid = conn.exec_driver_sql(
                    "SELECT rowid FROM asset_blobs WHERE asset_id = ?",
                    (str(asset_id),),
                ).scalar_one_or_none()
                if rowid is None:
                    raise AssetError(
                        503, "ASSET_INTEGRITY_ERROR",
                        "Original blob is missing or corrupt",
                    )
                digest = hashlib.sha256()
                size = 0
                try:
                    driver = conn.connection.driver_connection
                    with driver.blobopen(
                        "asset_blobs", "data", int(rowid), readonly=True,
                    ) as blob:
                        if len(blob) != row.byte_size:
                            raise AssetError(
                                503, "ASSET_INTEGRITY_ERROR",
                                "Original blob is missing or corrupt",
                            )
                        while piece := blob.read(chunk_bytes):
                            size += len(piece)
                            if size > row.byte_size:
                                raise AssetError(
                                    503, "ASSET_INTEGRITY_ERROR",
                                    "Original blob is missing or corrupt",
                                )
                            digest.update(piece)
                            try:
                                out.write(piece)
                            except OSError as exc:
                                raise self._temporary_download_error(exc) from exc
                except (sqlite3.Error, ValueError) as exc:
                    raise AssetError(
                        503, "ASSET_INTEGRITY_ERROR",
                        "Original blob is unavailable",
                    ) from exc
                if size != row.byte_size or digest.hexdigest() != row.sha256:
                    raise AssetError(
                        503, "ASSET_INTEGRITY_ERROR",
                        "Original blob is missing or corrupt",
                    )
            try:
                out.seek(0)
            except OSError as exc:
                raise self._temporary_download_error(exc) from exc
            return out
        except BaseException:
            try:
                out.close()
            except OSError:
                # Preserve the primary error, including disk exhaustion.
                pass
            raise


    def open_verified_postgres_original(
        self, asset_id: UUID, *, chunk_bytes: int = 1024 * 1024,
    ) -> BinaryIO:
        """Verify and spool PostgreSQL BYTEA in bounded Python memory.

        PostgreSQL has no sqlite3.blobopen equivalent for inline BYTEA. Fetch
        substring(bytea) chunks (at most 1MiB), not a complete LargeBinary
        row. Verify length and SHA before HTTP 200. Each query can detoast the
        stored BYTEA server-side; this trades PostgreSQL CPU/I/O for bounded
        uvicorn RSS and does not guarantee faster downloads.
        """
        if self.engine.dialect.name != "postgresql":
            raise RuntimeError("Incremental PostgreSQL BYTEA reader requires PostgreSQL")
        if not 1 <= chunk_bytes <= 1024 * 1024:
            raise ValueError("Chunk size must be 1..1048576 bytes")
        try:
            out = self._verified_download_spool()
        except OSError as exc:
            raise self._temporary_download_error(exc) from exc
        try:
            asset, blobs = models.assets, models.asset_blobs
            try:
                with self.engine.connect() as conn:
                    row = conn.execute(
                        select(
                            asset.c.sha256, asset.c.byte_size,
                            blobs.c.sha256.label("blob_sha"),
                            func.octet_length(blobs.c.data).label("blob_bytes"),
                        ).select_from(
                            asset.outerjoin(blobs, asset.c.id == blobs.c.asset_id),
                        ).where(
                            asset.c.id == str(asset_id),
                            asset.c.deleted_at.is_(None),
                        ),
                    ).first()
                    if row is None:
                        raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
                    if (row.blob_sha is None or row.blob_sha != row.sha256
                            or row.blob_bytes != row.byte_size):
                        raise AssetError(
                            503, "ASSET_INTEGRITY_ERROR",
                            "Original blob is missing or corrupt",
                        )
                    digest = hashlib.sha256()
                    size = 0
                    while size < row.byte_size:
                        amount = min(chunk_bytes, row.byte_size - size)
                        # 1-based bytea substring; do not select full data.
                        # The same DB connection is retained until verified.
                        piece = conn.exec_driver_sql(
                            "SELECT substring(data FROM %s FOR %s) "
                            "FROM asset_blobs WHERE asset_id = %s",
                            (size + 1, amount, str(asset_id)),
                        ).scalar_one_or_none()
                        if piece is None or len(piece) != amount:
                            raise AssetError(
                                503, "ASSET_INTEGRITY_ERROR",
                                "Original blob is missing or corrupt",
                            )
                        digest.update(piece)
                        try:
                            written = out.write(piece)
                        except OSError as exc:
                            raise self._temporary_download_error(exc) from exc
                        if written != len(piece):
                            raise AssetError(
                                503, "TEMP_STORAGE_UNAVAILABLE",
                                "Temporary storage for verified download is unavailable",
                            )
                        size += amount
                    if digest.hexdigest() != row.sha256:
                        raise AssetError(
                            503, "ASSET_INTEGRITY_ERROR",
                            "Original blob is missing or corrupt",
                        )
            except SQLAlchemyError as exc:
                raise AssetError(
                    503, "ASSET_INTEGRITY_ERROR",
                    "Original blob is unavailable",
                ) from exc
            try:
                out.seek(0)
            except OSError as exc:
                raise self._temporary_download_error(exc) from exc
            return out
        except BaseException:
            try:
                out.close()
            except OSError:
                pass
            raise

    def read_original(self, asset_id: UUID) -> bytes:
        with self.engine.connect() as conn:
            row = conn.execute(select(
                models.assets.c.sha256, models.assets.c.byte_size,
                models.asset_blobs.c.data, models.asset_blobs.c.sha256.label("blob_sha"),
            ).outerjoin(models.asset_blobs,
                models.assets.c.id == models.asset_blobs.c.asset_id,
            ).where(models.assets.c.id == str(asset_id),
                    models.assets.c.deleted_at.is_(None))).first()
        if row is None:
            raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
        if (row.data is None or len(row.data) != row.byte_size
                or row.blob_sha != row.sha256
                or hashlib.sha256(row.data).hexdigest() != row.sha256):
            raise AssetError(503, "ASSET_INTEGRITY_ERROR", "Original blob is missing or corrupt")
        return bytes(row.data)

    def read_thumbnail(self, asset_id: UUID, variant: str = "thumb") -> Thumbnail:
        with self.engine.connect() as conn:
            if self._get_asset(conn, asset_id) is None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            row = conn.execute(select(models.asset_previews).where(
                models.asset_previews.c.asset_id == str(asset_id),
                models.asset_previews.c.variant == variant,
            )).first()
        if row is None:
            raise AssetError(503, "PREVIEW_UNAVAILABLE", "Thumbnail is missing")
        return Thumbnail(bytes(row.data), row.width, row.height, row.mime_type, row.variant)

    def unlink_asset(self, project_id: UUID, asset_id: UUID) -> None:
        """Unlink only one project; do not delete shared source or metadata."""
        with self.engine.begin() as conn:
            prior=conn.execute(select(models.project_assets).where(
                models.project_assets.c.project_id==str(project_id),
                models.project_assets.c.asset_id==str(asset_id),
            )).mappings().first()
            if prior is None:
                raise AssetError(404,"ASSET_LINK_NOT_FOUND","Project-Asset link not found")
            from app.storage.canonical_graph import project
            historical=project("project_assets",{**prior,"active":False})
            changed = conn.execute(delete(models.project_assets).where(
                models.project_assets.c.project_id == str(project_id),
                models.project_assets.c.asset_id == str(asset_id),
            ))
            if changed.rowcount != 1:
                raise AssetError(404, "ASSET_LINK_NOT_FOUND", "Project-Asset link not found")
            if history_enabled(conn):
                conn.execute(insert(models.catalog_history).values(kind="project_assets",
                             identity=f"{project_id}_{asset_id}",document=historical))
            self._audit(conn, "unlink", asset_id)
