"""Strict API schemas; domain objects carry shared storage invariants."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.api.v1.schemas.catalog import CatalogSchema
from app.domain.annotations import (
    AppendRevision, CreateAnnotationSet, Geometry, ImageLabel, ObjectAnnotation,
    MAX_LABELS, MAX_OBJECTS,
)


class SetCreate(CatalogSchema):
    project_id: UUID
    asset_id: UUID
    name: str = Field(max_length=200)
    task_kind: Literal["classification", "detection", "mixed"]

    def command(self):
        return CreateAnnotationSet(**self.model_dump())


class GeometryRead(CatalogSchema):
    x: float
    y: float
    width: float
    height: float

    @field_validator("x", "y", "width", "height", mode="before")
    @classmethod
    def numeric(cls, value):
        if type(value) not in (int, float):
            raise ValueError("Coordinate must be a number")
        return value

    def domain(self):
        return Geometry(**self.model_dump())


class LabelRead(CatalogSchema):
    class_id: UUID


class ObjectRead(CatalogSchema):
    id: UUID
    class_id: UUID
    kind: Literal["bbox"]
    geometry: GeometryRead


class RevisionCreate(CatalogSchema):
    base_revision_id: UUID | None
    operation_id: UUID | None = None
    image_labels: list[LabelRead] = Field(max_length=MAX_LABELS)
    objects: list[ObjectRead] = Field(max_length=MAX_OBJECTS)

    def command(self):
        return AppendRevision(
            self.base_revision_id,
            tuple(ImageLabel(item.class_id) for item in self.image_labels),
            tuple(ObjectAnnotation(item.id, item.class_id, item.geometry.domain(), item.kind)
                  for item in self.objects),
            self.operation_id,
        )


class SetRead(SetCreate):
    id: UUID
    latest_revision_id: UUID | None
    latest_revision_no: int | None
    created_at: datetime
    updated_at: datetime
    state: Literal["unstarted", "empty", "annotated"]
    is_editable: bool


class SummaryRead(CatalogSchema):
    id: UUID
    set_id: UUID
    revision_no: int
    parent_revision_id: UUID | None
    created_at: datetime
    status: Literal["saved"]
    image_label_count: int
    object_count: int
    operation_id: UUID | None


class SnapshotRead(CatalogSchema):
    id: UUID
    code: str
    name: str
    color_hex: str
    kind: Literal["image", "object", "both"]
    class_revision: int


class RevisionRead(SummaryRead):
    image_labels: list[LabelRead]
    objects: list[ObjectRead]
    classes_snapshot: list[SnapshotRead]
