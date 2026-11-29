"""Provider-independent application service for the first Stage 3 Asset API slice.

Storage transactions and provider-specific operations remain in the repository.
The HTTP layer does not import image decoders or SQLAlchemy.
"""
from __future__ import annotations

from typing import BinaryIO
from uuid import UUID

from app.core.config import Settings
from app.domain.assets import AssetError, AssetWriteResult, StoredAsset, Thumbnail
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

    def require_asset(self, asset_id: UUID) -> StoredAsset:
        entity = self._repository.get_asset(asset_id)
        if entity is None:
            raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
        return entity

    def read_original(self, asset_id: UUID) -> bytes:
        return self._repository.read_original(asset_id)

    def read_thumbnail(self, asset_id: UUID) -> Thumbnail:
        return self._repository.read_thumbnail(asset_id)

    def unlink(self, project_id: UUID, asset_id: UUID) -> None:
        self._repository.unlink_asset(project_id, asset_id)
