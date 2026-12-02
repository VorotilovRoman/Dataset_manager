"""Provider-neutral immutable annotation records and validation."""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Mapping
from uuid import UUID

from app.domain.catalog import ClassRecord, normalize_name

TaskKind = Literal["classification", "detection", "mixed"]
AnnotationState = Literal["unstarted", "empty", "annotated"]
MAX_LABELS = 1000
MAX_OBJECTS = 10000


class AnnotationError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.details = details or {}


@dataclass(frozen=True, slots=True)
class Geometry:
    x: float
    y: float
    width: float
    height: float

    def __post_init__(self):
        for key in ("x", "y", "width", "height"):
            value = getattr(self, key)
            if type(value) not in (int, float):
                raise AnnotationError(422, "INVALID_ANNOTATION_GEOMETRY", "Coordinates must be finite numbers")
            try:
                number = float(value)
            except OverflowError as exc:
                raise AnnotationError(422, "INVALID_ANNOTATION_GEOMETRY", "Coordinate out of range") from exc
            if not math.isfinite(number):
                raise AnnotationError(422, "INVALID_ANNOTATION_GEOMETRY", "Coordinates must be finite numbers")
            object.__setattr__(self, key, number if number != 0 else 0.0)
        if self.x < 0 or self.y < 0 or self.width <= 0 or self.height <= 0:
            raise AnnotationError(422, "INVALID_ANNOTATION_GEOMETRY", "Bounding box must have positive size and nonnegative origin")

    def validate_bounds(self, width: int, height: int) -> None:
        if self.x + self.width > width or self.y + self.height > height:
            raise AnnotationError(422, "INVALID_ANNOTATION_GEOMETRY", "Bounding box exceeds original image bounds")


@dataclass(frozen=True, slots=True)
class ImageLabel:
    class_id: UUID


@dataclass(frozen=True, slots=True)
class ObjectAnnotation:
    id: UUID
    class_id: UUID
    geometry: Geometry
    kind: Literal["bbox"] = "bbox"


@dataclass(frozen=True, slots=True)
class ClassSnapshot:
    id: UUID
    code: str
    name: str
    color_hex: str
    kind: str
    class_revision: int


@dataclass(frozen=True, slots=True)
class CreateAnnotationSet:
    project_id: UUID
    asset_id: UUID
    name: str
    task_kind: TaskKind

    def __post_init__(self):
        if not isinstance(self.name, str) or any(unicodedata.category(c).startswith("C") for c in self.name):
            raise AnnotationError(422, "VALIDATION_ERROR", "Invalid annotation set name")
        name = normalize_name(self.name)
        if not 1 <= len(name) <= 200:
            raise AnnotationError(422, "VALIDATION_ERROR", "Invalid annotation set name")
        if self.task_kind not in ("classification", "detection", "mixed"):
            raise AnnotationError(422, "INVALID_TASK_KIND", "Unsupported annotation task")
        object.__setattr__(self, "name", name)


@dataclass(frozen=True, slots=True)
class AppendRevision:
    base_revision_id: UUID | None
    image_labels: tuple[ImageLabel, ...]
    objects: tuple[ObjectAnnotation, ...]
    operation_id: UUID | None = None

    def __post_init__(self):
        if len(self.image_labels) > MAX_LABELS or len(self.objects) > MAX_OBJECTS:
            raise AnnotationError(422, "VALIDATION_ERROR", "Too many annotations")
        labels = tuple(sorted(self.image_labels, key=lambda item: str(item.class_id)))
        objects = tuple(sorted(self.objects, key=lambda item: str(item.id)))
        if len({item.class_id for item in labels}) != len(labels) or len({item.id for item in objects}) != len(objects):
            raise AnnotationError(422, "DUPLICATE_ANNOTATION", "Duplicate label or object identifier")
        if any(item.kind != "bbox" for item in objects):
            raise AnnotationError(422, "INVALID_ANNOTATION_GEOMETRY", "Only bbox objects are supported")
        if self.operation_id is not None and self.operation_id.version != 4:
            raise AnnotationError(422, "VALIDATION_ERROR", "operation_id must be UUIDv4")
        object.__setattr__(self, "image_labels", labels)
        object.__setattr__(self, "objects", objects)

    @property
    def class_ids(self) -> set[UUID]:
        return {item.class_id for item in (*self.image_labels, *self.objects)}


def validate_revision(command: AppendRevision, *, project_id: UUID, task_kind: TaskKind,
                      width: int, height: int, classes: Mapping[UUID, ClassRecord]) -> tuple[ClassSnapshot, ...]:
    if (task_kind == "classification" and command.objects
            or task_kind == "detection" and command.image_labels):
        raise AnnotationError(422, "INVALID_TASK_KIND", "Annotations do not match set task")
    for obj in command.objects:
        obj.geometry.validate_bounds(width, height)
    for items, accepted in ((command.image_labels, ("image", "both")),
                            (command.objects, ("object", "both"))):
        for item in items:
            cls = classes.get(item.class_id)
            if cls is None or cls.project_id != project_id or not cls.is_active or cls.kind not in accepted:
                raise AnnotationError(422, "INVALID_ANNOTATION_CLASS", "Class is missing, inactive or incompatible")
    return tuple(ClassSnapshot(c.id, c.code, c.name, c.color_hex, c.kind, c.revision)
                 for c in (classes[i] for i in sorted(command.class_ids, key=str)))


def annotation_state(revision_no: int | None, labels: int, objects: int) -> AnnotationState:
    if revision_no is None:
        return "unstarted"
    return "annotated" if labels or objects else "empty"


def revision_conflict(latest_id: UUID | None, latest_no: int | None) -> AnnotationError:
    return AnnotationError(409, "REVISION_CONFLICT", "Annotation set has changed; refresh history",
                           {"latest_revision_id": str(latest_id) if latest_id else None,
                            "latest_revision_no": latest_no})


@dataclass(frozen=True, slots=True)
class AnnotationSet:
    id: UUID
    project_id: UUID
    asset_id: UUID
    name: str
    task_kind: TaskKind
    latest_revision_id: UUID | None
    latest_revision_no: int | None
    created_at: datetime
    updated_at: datetime
    state: AnnotationState
    is_editable: bool


@dataclass(frozen=True, slots=True)
class RevisionSummary:
    id: UUID
    set_id: UUID
    revision_no: int
    parent_revision_id: UUID | None
    created_at: datetime
    status: str
    image_label_count: int
    object_count: int
    operation_id: UUID | None


@dataclass(frozen=True, slots=True)
class AnnotationRevision(RevisionSummary):
    image_labels: tuple[ImageLabel, ...]
    objects: tuple[ObjectAnnotation, ...]
    classes_snapshot: tuple[ClassSnapshot, ...]


@dataclass(frozen=True, slots=True)
class AppendResult:
    revision: AnnotationRevision
    created: bool
