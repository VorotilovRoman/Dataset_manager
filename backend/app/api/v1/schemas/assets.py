"""Typed public response contracts for the initial SQL-backed Asset REST slice."""
from __future__ import annotations

from datetime import datetime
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


class AssetUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset: AssetRead
    project_id: UUID
    asset_created: bool
    link_created: bool
