"""Provider-independent Stage 3 image facts and safe upload errors.

No HTTP framework, image decoder, SQLAlchemy or S3 dependency belongs here.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ImageFacts:
    """Immutable facts about the *original bytes*, never about a preview."""

    original_filename: str
    sha256: str
    byte_size: int
    mime_type: str
    width: int
    height: int
    channels: int
    bit_depth: int
    frame_count: int
    source_mode: str


@dataclass(frozen=True, slots=True)
class Thumbnail:
    data: bytes
    width: int
    height: int
    mime_type: str = "image/webp"
    variant: str = "thumb"


@dataclass(frozen=True, slots=True)
class AssetWriteResult:
    """Persistence outcome; repeat requests expose dedup and link idempotency."""

    asset_id: UUID
    project_id: UUID
    sha256: str
    asset_created: bool
    link_created: bool


@dataclass(frozen=True, slots=True)
class StoredAsset:
    id: UUID
    facts: ImageFacts
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AssetListQuery:
    """Whitelisted metadata listing; backend-neutral and deterministic."""

    limit: int = 20
    offset: int = 0
    q: str | None = None
    sort: str = "-created_at"
    project_id: UUID | None = None
    mime_type: str | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None
    class_id: UUID | None = None
    annotation_state: str | None = None
    include_annotation_summary: bool = False

    def __post_init__(self):
        if self.annotation_state not in (None, "unstarted", "empty", "annotated"):
            raise AssetError(422, "INVALID_ANNOTATION_FILTER", "Unknown annotation state")
        if self.project_id is None and (self.class_id is not None or self.annotation_state is not None
                                        or self.include_annotation_summary):
            raise AssetError(422, "INVALID_ANNOTATION_FILTER", "Annotation filters require project scope")


@dataclass(frozen=True, slots=True)
class AnnotationSummary:
    state: str
    set_count: int
    saved_set_count: int


@dataclass(frozen=True, slots=True)
class AssetListEntry:
    asset: StoredAsset
    project_id: UUID | None = None
    display_name: str | None = None
    added_at: datetime | None = None
    annotation_summary: AnnotationSummary | None = None


@dataclass(frozen=True, slots=True)
class AssetMembership:
    project_id: UUID
    project_name: str
    display_name: str | None
    added_at: datetime


@dataclass(frozen=True, slots=True)
class AssetUserMetadata:
    """Mutable description, independently versioned from immutable image facts."""
    asset_id: UUID
    description: str | None = None
    revision: int = 1


class AssetError(Exception):
    """Stable, non-sensitive error; mapped to HTTP only in an API layer."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def validate_original_filename(value: str) -> str:
    """Keep a display name only; never interpret it as a filesystem path."""
    if not isinstance(value, str):
        raise AssetError(422, "INVALID_FILENAME", "Filename must be a string")
    filename = unicodedata.normalize("NFKC", value).strip()
    if (
        not filename or len(filename) > 500 or filename in {".", ".."}
        or "/" in filename or "\\" in filename
        or any(unicodedata.category(char).startswith("C") for char in filename)
    ):
        raise AssetError(422, "INVALID_FILENAME", "Filename is not a safe display name")
    return filename



def validate_user_description(value: str | None) -> str | None:
    if value is None:
        return None
    if (not isinstance(value, str) or len(value) > 4000
            or any(unicodedata.category(ch).startswith("C") and ch not in "\n\t\r"
                   for ch in value)):
        raise AssetError(422, "INVALID_ASSET_DESCRIPTION", "Invalid asset description")
    return value
