"""Provider-independent application service for the first Stage 3 Asset API slice.

Storage transactions and provider-specific operations remain in the repository.
The HTTP layer does not import image decoders or SQLAlchemy.
"""
from __future__ import annotations

from typing import BinaryIO
from uuid import UUID

from app.core.config import Settings
from app.domain.assets import AssetError, AssetListQuery, AssetWriteResult, StoredAsset, Thumbnail
from app.imaging.inspection import prepare_image
from app.imaging.thumbnail import make_thumbnail
from app.storage.contracts.repositories import AssetRepository


class AssetService:
    def __init__(self, repository: AssetRepository, settings: Settings) -> None:
        self._repository = repository
        self._settings = settings

    def upload(self, project_id: UUID, source: BinaryIO, filename: str,
               content_type: str | None, *, display_name: str | None = None) -> AssetWriteResult:
        """Validate actual bytes and persist source+preview+link before success."""
        with prepare_image(
            source, filename,
            declared_content_type=content_type,
            max_bytes=self._settings.max_upload_bytes,
            max_pixels=self._settings.max_image_pixels,
            max_frames=self._settings.max_image_frames,
        ) as prepared:
            preview = make_thumbnail(
                prepared, max_edge=self._settings.thumbnail_max_edge,
            )
            return self._repository.create_linked_asset(
                project_id, prepared.facts, prepared.stream, preview,
                display_name=display_name,
            )

    def validate_batch(self, count: int, byte_sizes: list[int]) -> None:
        """Bound file count and total *actual* bytes before persisting a file."""
        if count < 1:
            raise AssetError(422, "EMPTY_BATCH", "At least one image is required")
        if count > self._settings.max_batch_files:
            raise AssetError(413, "BATCH_FILE_LIMIT", "Too many files in one batch")
        if len(byte_sizes) != count or any(x < 0 for x in byte_sizes):
            raise AssetError(422, "INVALID_BATCH", "Invalid file sizes")
        if sum(byte_sizes) > self._settings.max_batch_bytes:
            raise AssetError(413, "BATCH_TOO_LARGE", "Batch exceeds configured size limit")

    def list_assets(self, query: AssetListQuery):
        return self._repository.list_assets(query)

    def link_existing(
        self, project_id: UUID, asset_id: UUID, *,
        display_name: str | None = None,
    ) -> AssetWriteResult:
        return self._repository.link_existing_asset(
            project_id, asset_id, display_name=display_name,
        )

    def require_asset(self, asset_id: UUID) -> StoredAsset:
        entity = self._repository.get_asset(asset_id)
        if entity is None:
            raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
        return entity

    def open_sqlite_original_for_download(self, asset_id: UUID) -> BinaryIO | None:
        """Retained SQLite-only helper for existing callers."""
        repository = self._repository
        engine = getattr(repository, "engine", None)
        if getattr(getattr(engine, "dialect", None), "name", None) != "sqlite":
            return None
        opener = getattr(repository, "open_verified_sqlite_original", None)
        return opener(asset_id) if callable(opener) else None

    def open_verified_original_for_download(self, asset_id: UUID) -> BinaryIO | None:
        """Verified bounded-RSS spool for SQL; legacy S3 path unchanged."""
        repository = self._repository
        engine = getattr(repository, "engine", None)
        dialect = getattr(getattr(engine, "dialect", None), "name", None)
        if dialect == "sqlite":
            opener = getattr(repository, "open_verified_sqlite_original", None)
        elif dialect == "postgresql":
            opener = getattr(repository, "open_verified_postgres_original", None)
        else:
            return None
        return opener(asset_id) if callable(opener) else None

    def read_original(self, asset_id: UUID) -> bytes:
        return self._repository.read_original(asset_id)

    def read_thumbnail(self, asset_id: UUID) -> Thumbnail:
        return self._repository.read_thumbnail(asset_id)

    def unlink(self, project_id: UUID, asset_id: UUID) -> None:
        self._repository.unlink_asset(project_id, asset_id)
