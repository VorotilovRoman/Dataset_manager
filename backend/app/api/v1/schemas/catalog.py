"""Strict Stage 2 request and response schemas.

No storage implementation types may cross the API boundary.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.catalog import (
    normalize_code,
    normalize_color,
    normalize_name,
    normalize_slug,
)


class CatalogSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class _Named(CatalogSchema):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        name = normalize_name(value)
        if not (1 <= len(name) <= 200):
            raise ValueError("name must not be empty or exceed 200 characters")
        return name


class _Description(CatalogSchema):
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        result = normalize_name(value)
        if len(result) > 2000:
            raise ValueError("description must not exceed 2000 characters")
        return result


class _Slug(CatalogSchema):
    slug: str

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str) -> str:
        return normalize_slug(value)


class _Code(CatalogSchema):
    code: str

    @field_validator("code")
    @classmethod
    def valid_code(cls, value: str) -> str:
        return normalize_code(value)


class _Color(CatalogSchema):
    color_hex: str

    @field_validator("color_hex")
    @classmethod
    def valid_color(cls, value: str) -> str:
        return normalize_color(value)


class DomainCreate(_Named, _Description, _Slug):
    parent_id: UUID | None = None


class ProjectCreate(_Named, _Description, _Slug):
    domain_id: UUID | None = None


class ClassCreate(_Named, _Code, _Color):
    kind: Literal["image", "object", "both"] = "both"


class _Patch(CatalogSchema):
    name: str | None = Field(default=None, max_length=200)
    slug: str | None = None
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str | None) -> str:
        if value is None:
            return value
        name = normalize_name(value)
        if not name or len(name) > 200:
            raise ValueError("name must not be empty or exceed 200 characters")
        return name

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str | None) -> str | None:
        return None if value is None else normalize_slug(value)

    @field_validator("description")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return None if value is None else normalize_name(value)

    @model_validator(mode="after")
    def nonempty_patch(self):
        if not self.model_fields_set:
            raise ValueError("PATCH requires at least one field")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        if "slug" in self.model_fields_set and self.slug is None:
            raise ValueError("slug cannot be null")
        return self


class DomainPatch(_Patch):
    parent_id: UUID | None = None


class ProjectPatch(_Patch):
    domain_id: UUID | None = None


class ClassPatch(CatalogSchema):
    name: str | None = Field(default=None, max_length=200)
    code: str | None = None
    color_hex: str | None = None
    kind: Literal["image", "object", "both"] | None = None

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = normalize_name(value)
        if not name or len(name) > 200:
            raise ValueError("name must not be empty or exceed 200 characters")
        return name

    @field_validator("code")
    @classmethod
    def valid_code(cls, value: str | None) -> str | None:
        return None if value is None else normalize_code(value)

    @field_validator("color_hex")
    @classmethod
    def valid_color(cls, value: str | None) -> str | None:
        return None if value is None else normalize_color(value)

    @model_validator(mode="after")
    def nonempty_patch(self):
        if not self.model_fields_set:
            raise ValueError("PATCH requires at least one field")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Class fields cannot be null")
        return self


class DomainRead(_Named, _Description, _Slug):
    id: UUID
    parent_id: UUID | None
    revision: int = Field(ge=1)
    created_at: datetime


class ProjectRead(_Named, _Description, _Slug):
    id: UUID
    domain_id: UUID | None
    revision: int = Field(ge=1)
    created_at: datetime
    updated_at: datetime


class ClassRead(_Named, _Code, _Color):
    id: UUID
    project_id: UUID
    kind: Literal["image", "object", "both"]
    is_active: bool
    revision: int = Field(ge=1)


T = TypeVar("T")


class Page(CatalogSchema, Generic[T]):
    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class PageParams(CatalogSchema):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    q: str | None = Field(default=None, max_length=200)
    sort: str = "-created_at"


class CatalogErrorBody(CatalogSchema):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class CatalogErrorResponse(CatalogSchema):
    error: CatalogErrorBody
    request_id: str
