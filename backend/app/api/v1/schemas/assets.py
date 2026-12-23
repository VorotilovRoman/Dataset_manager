"""Typed public response contracts for the initial SQL-backed Asset REST slice."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AssetRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    original_filename: str
    sha256: str = Field(min_length=64, max_length=64)
    byte_size: int = Field(gt=0)
    mime_type: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    channels: int = Field(gt=0)
    bit_depth: int = Field(gt=0)
    frame_count: int = Field(ge=1)
    source_mode: str
    created_at: datetime


class AssetUserMetadataRead(BaseModel):
    asset_id: UUID
    description: str | None
    revision: int = Field(ge=1)


class AssetUserMetadataPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str | None = Field(max_length=4000)


class AssetIntegrityItem(BaseModel):
    asset_id: UUID
    ok: bool
    code: str | None


class AssetIntegrityPage(BaseModel):
    items: list[AssetIntegrityItem]
    total: int
    limit: int
    offset: int
    ok: bool


class AssetMembershipRead(BaseModel):
    project_id: UUID
    project_name: str
    display_name: str | None
    added_at: datetime


class AssetMemberships(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AssetMembershipRead]


class AssetIntegrityRead(BaseModel):
    ok: bool
    asset_id: UUID
    sha256: str
    memberships: int


class AssetUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: AssetRead
    project_id: UUID
    asset_created: bool
    link_created: bool

class BatchFileError(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    status: int


class BatchUploadItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=0)
    filename: str
    status: str
    asset: AssetRead | None = None
    asset_created: bool = False
    link_created: bool = False
    error: BatchFileError | None = None


class BatchUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    total: int = Field(ge=0)
    success: int = Field(ge=0)
    failed: int = Field(ge=0)
    items: list[BatchUploadItem]


class AssetLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=500)


class AnnotationSummaryRead(BaseModel):
    state: Literal["unstarted", "empty", "annotated"]
    set_count: int = Field(ge=0)
    saved_set_count: int = Field(ge=0)


class AssetListItemRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: AssetRead
    project_id: UUID | None = None
    display_name: str | None = None
    added_at: datetime | None = None
    annotation_summary: AnnotationSummaryRead | None = None


class AssetPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AssetListItemRead]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
