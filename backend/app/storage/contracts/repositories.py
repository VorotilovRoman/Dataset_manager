"""Domain-oriented ports reserved for stages 2–6 (no ORM/S3 types)."""
from typing import Any, BinaryIO, Protocol
from uuid import UUID


class CatalogRepository(Protocol):
    def get_project(self, project_id: UUID) -> dict[str, Any] | None: ...


class AssetRepository(Protocol):
    def get_asset(self, asset_id: UUID) -> dict[str, Any] | None: ...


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
