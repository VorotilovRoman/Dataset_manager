"""Provider-independent catalog rules and immutable domain records.

No API, SQLAlchemy or S3 SDK imports are allowed here.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

ClassKind = Literal["image", "object", "both"]

_SLUG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_CODE_PATTERN = re.compile(r"[A-Za-z0-9_-]+\Z")
_COLOR_PATTERN = re.compile(r"#[0-9A-Fa-f]{6}\Z")


def normalize_name(value: str) -> str:
    """Normalize display names consistently across SQL and S3."""
    return unicodedata.normalize("NFKC", value).strip()


def normalize_search(value: str) -> str:
    """Provider-independent Unicode search representation."""
    return normalize_name(value).casefold()


def normalize_slug(value: str) -> str:
    slug = value.strip().lower()
    if not (1 <= len(slug) <= 200 and _SLUG_PATTERN.fullmatch(slug)):
        raise ValueError("slug must contain lowercase ASCII words separated by hyphens")
    return slug


def normalize_code(value: str) -> str:
    code = value.strip()
    if not (1 <= len(code) <= 100 and _CODE_PATTERN.fullmatch(code)):
        raise ValueError("code must contain ASCII letters, digits, underscores or hyphens")
    return code


def normalize_color(value: str) -> str:
    if not _COLOR_PATTERN.fullmatch(value):
        raise ValueError("color_hex must be formatted as #RRGGBB")
    return value.upper()


@dataclass(frozen=True)
class DomainRecord:
    id: UUID
    parent_id: UUID | None
    name: str
    slug: str
    description: str | None
    created_at: datetime
    revision: int


@dataclass(frozen=True)
class ProjectRecord:
    id: UUID
    domain_id: UUID | None
    name: str
    slug: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    revision: int


@dataclass(frozen=True)
class ClassRecord:
    id: UUID
    project_id: UUID
    code: str
    name: str
    color_hex: str
    kind: ClassKind
    is_active: bool
    revision: int


class CatalogError(Exception):
    """Safe application error mapped to a stable HTTP code by the API layer."""

    def __init__(
        self, status: int, code: str, message: str,
        details: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


def not_found(entity: str) -> CatalogError:
    return CatalogError(404, "NOT_FOUND", f"{entity} not found")


def conflict(message: str) -> CatalogError:
    return CatalogError(409, "CATALOG_CONFLICT", message)


def stale_revision() -> CatalogError:
    return CatalogError(412, "REVISION_MISMATCH", "Resource has been changed; refresh and retry")


def missing_precondition() -> CatalogError:
    return CatalogError(428, "PRECONDITION_REQUIRED", "If-Match revision is required")


def invalid_relation(message: str) -> CatalogError:
    return CatalogError(422, "INVALID_RELATION", message)


def entity_tag(revision: int) -> str:
    if revision < 1:
        raise ValueError("revision must be positive")
    return f'"rev-{revision}"'


def parse_entity_tag(value: str | None) -> int:
    if value is None:
        raise missing_precondition()
    found = re.fullmatch(r'"rev-([1-9][0-9]*)"', value)
    if not found:
        raise CatalogError(422, "INVALID_ETAG", "Expected If-Match: \"rev-N\"")
    return int(found.group(1))
