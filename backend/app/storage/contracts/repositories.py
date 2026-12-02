"""Provider-independent storage contracts for the catalog and future stages.

SQL and S3 implementations must obey the same business behavior. No SQLAlchemy,
boto3 or FastAPI is imported here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, BinaryIO, Generic, Protocol, TypeVar
from uuid import UUID

from app.domain.catalog import ClassRecord, DomainRecord, ProjectRecord
from app.domain.assets import (
    AssetListEntry, AssetListQuery, AssetMembership, AssetUserMetadata, AssetWriteResult, ImageFacts, StoredAsset, Thumbnail,
)

T = TypeVar("T")


@dataclass(frozen=True)
class CatalogPage(Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True)
class CatalogListQuery:
    limit: int = 20
    offset: int = 0
    q: str | None = None
    sort: str = "-created_at"
    parent_id: UUID | None = None
    domain_id: UUID | None = None
    project_id: UUID | None = None
    include_inactive: bool = False


class CatalogRepository(Protocol):
    """Complete catalog contract. Create/update methods must be atomic per store.

    The revision is checked against the committed value before modification.
    A missing record raises NOT_FOUND; uniqueness and FK violations raise
    CatalogError with stable codes. No operation silently overwrites a newer
    record. SQL implementations use a DB transaction, S3 uses one-writer mode
    with a documented recovery protocol.
    """

    def list_domains(self, query: CatalogListQuery) -> CatalogPage[DomainRecord]: ...
    def get_domain(self, domain_id: UUID) -> DomainRecord | None: ...
    def create_domain(self, values: dict[str, Any]) -> DomainRecord: ...
    def patch_domain(
        self, domain_id: UUID, values: dict[str, Any], expected_revision: int,
    ) -> DomainRecord: ...
    def delete_domain(self, domain_id: UUID, expected_revision: int) -> None: ...

    def list_projects(self, query: CatalogListQuery) -> CatalogPage[ProjectRecord]: ...
    def get_project(self, project_id: UUID) -> ProjectRecord | None: ...
    def create_project(self, values: dict[str, Any]) -> ProjectRecord: ...
    def patch_project(
        self, project_id: UUID, values: dict[str, Any], expected_revision: int,
    ) -> ProjectRecord: ...
    def delete_project(self, project_id: UUID, expected_revision: int) -> None: ...

    def list_classes(self, query: CatalogListQuery) -> CatalogPage[ClassRecord]: ...
    def get_class(self, class_id: UUID) -> ClassRecord | None: ...
    def create_class(self, project_id: UUID, values: dict[str, Any]) -> ClassRecord: ...
    def patch_class(
        self, class_id: UUID, values: dict[str, Any], expected_revision: int,
    ) -> ClassRecord: ...
    def archive_class(self, class_id: UUID, expected_revision: int) -> None: ...


class AssetRepository(Protocol):
    """Provider-independent SQL/S3 contract for immutable originals and links."""

    def get_asset(self, asset_id: UUID) -> StoredAsset | None: ...
    def create_linked_asset(
        self, project_id: UUID, facts: ImageFacts, source: BinaryIO,
        thumbnail: Thumbnail, *, display_name: str | None = None,
    ) -> AssetWriteResult: ...
    def list_assets(self, query: AssetListQuery) -> CatalogPage[AssetListEntry]: ...
    def link_existing_asset(
        self, project_id: UUID, asset_id: UUID, *,
        display_name: str | None = None,
    ) -> AssetWriteResult: ...
    def check_ready(self) -> None: ...
    def list_memberships(self, asset_id: UUID) -> list[AssetMembership]: ...
    def get_user_metadata(self, asset_id: UUID) -> AssetUserMetadata: ...
    def patch_user_metadata(self, asset_id: UUID, description: str | None,
                            expected_revision: int) -> AssetUserMetadata: ...
    def open_verified_original(self, asset_id: UUID) -> BinaryIO: ...
    def read_original(self, asset_id: UUID) -> bytes: ...
    def read_thumbnail(self, asset_id: UUID, variant: str = "thumb") -> Thumbnail: ...
    def unlink_asset(self, project_id: UUID, asset_id: UUID) -> None: ...


class BinaryStore(Protocol):
    def put(self, sha256: str, source: BinaryIO) -> None: ...
    def open(self, sha256: str) -> BinaryIO: ...


class AnnotationRepository(Protocol):
    def get_revision(self, revision_id: UUID) -> dict[str, Any] | None: ...


class DatasetRepository(Protocol):
    def get_dataset(self, dataset_id: UUID) -> dict[str, Any] | None: ...


class JobRepository(Protocol):
    def get_job(self, job_id: UUID) -> dict[str, Any] | None: ...


class AuditRepository(Protocol):
    def append_event(self, event: dict[str, Any]) -> None: ...
