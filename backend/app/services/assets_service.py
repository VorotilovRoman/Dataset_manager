"""Provider-independent application service for the first Stage 3 Asset API slice.

Storage transactions and provider-specific operations remain in the repository.
The HTTP layer does not import image decoders or SQLAlchemy.
"""
from __future__ import annotations

from typing import BinaryIO
from io import BytesIO

from PIL import Image
from uuid import UUID

from app.core.config import Settings
from app.domain.assets import AssetError, AssetListQuery, AssetWriteResult, StoredAsset, Thumbnail
from app.imaging.inspection import prepare_image
from app.imaging.thumbnail import make_thumbnail, make_full_display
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

    def check_ready(self) -> None:
        self._repository.check_ready()

    def list_memberships(self, asset_id: UUID):
        self.require_asset(asset_id)
        return self._repository.list_memberships(asset_id)

    def open_verified_original_for_download(self, asset_id: UUID) -> BinaryIO:
        """Return an owned, rewound, checksum-verified stream from any provider."""
        return self._repository.open_verified_original(asset_id)

    def get_user_metadata(self, asset_id: UUID):
        return self._repository.get_user_metadata(asset_id)

    def patch_user_metadata(self, asset_id: UUID, description: str | None,
                            expected_revision: int):
        return self._repository.patch_user_metadata(asset_id, description, expected_revision)

    def open_display(self, asset_id: UUID) -> BinaryIO:
        asset = self.require_asset(asset_id)
        with self.open_verified_original_for_download(asset_id) as source:
            return make_full_display(source, width=asset.facts.width,
                                     height=asset.facts.height,
                                     max_pixels=self._settings.max_image_pixels)

    def check_integrity(self, asset_id: UUID) -> dict:
        """Read-only verification of one asset, not a full inventory/repair job."""
        asset = self.require_asset(asset_id)
        with self.open_verified_original_for_download(asset_id):
            pass
        preview = self.read_thumbnail(asset_id)
        try:
            with Image.open(BytesIO(preview.data)) as image:
                if image.format != "WEBP" or image.size != (preview.width, preview.height):
                    raise ValueError("Preview format or dimensions differ")
                image.load()
        except (OSError, ValueError, SyntaxError) as exc:
            raise AssetError(503, "PREVIEW_UNAVAILABLE", "Thumbnail is corrupt") from exc
        memberships = self.list_memberships(asset_id)
        return {"ok": True, "asset_id": str(asset_id),
                "sha256": asset.facts.sha256, "memberships": len(memberships)}

    def check_integrity_page(self, limit: int, offset: int) -> dict:
        """Bounded, read-only inventory of active Assets; no repair or orphan removal."""
        page = self.list_assets(AssetListQuery(limit=limit, offset=offset, sort="original_filename"))
        results = []
        for entry in page.items:
            aid = entry.asset.id
            try:
                self.check_integrity(aid)
                results.append({"asset_id": str(aid), "ok": True, "code": None})
            except AssetError as exc:
                results.append({"asset_id": str(aid), "ok": False, "code": exc.code})
        return {"items": results, "total": page.total, "limit": limit, "offset": offset,
                "ok": all(item["ok"] for item in results)}

    def read_original(self, asset_id: UUID) -> bytes:
        return self._repository.read_original(asset_id)

    def read_thumbnail(self, asset_id: UUID) -> Thumbnail:
        return self._repository.read_thumbnail(asset_id)

    def unlink(self, project_id: UUID, asset_id: UUID) -> None:
        self._repository.unlink_asset(project_id, asset_id)
