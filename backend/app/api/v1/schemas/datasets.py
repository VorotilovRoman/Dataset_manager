"""Stage 5-B HTTP schemas."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, StrictInt, StrictStr, model_validator

from app.api.v1.schemas.catalog import CatalogSchema, Page
from app.domain.datasets import DraftItem, Split, MAX_DATASET_ITEMS, SplitSpec, parse_split_seed


class DatasetCreate(CatalogSchema):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class DatasetPatch(CatalogSchema):
    expected_revision: StrictInt = Field(ge=1, lt=2**31 - 1)
    name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set - {"expected_revision"}:
            raise ValueError("PATCH requires at least one field")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self


class DraftCreate(CatalogSchema):
    expected_revision: StrictInt = Field(ge=1, lt=2**31 - 1)


class DatasetRead(DatasetCreate):
    id: UUID
    project_id: UUID
    revision: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class DatasetVersionRead(CatalogSchema):
    id: UUID
    dataset_id: UUID
    version_no: int
    state: Literal["draft", "published"]
    revision: int
    created_at: datetime
    published_at: datetime | None
    split_provenance: dict | None = None
    classes_snapshot: list[dict] = Field(default_factory=list)
    publication: dict | None = None


class DatasetItemRead(CatalogSchema):
    asset_id: UUID
    annotation_revision_id: UUID | None = None
    split: Split = "unassigned"

    def command(self):
        return DraftItem(self.asset_id, self.annotation_revision_id, self.split)


class ReplaceItems(CatalogSchema):
    expected_revision: StrictInt = Field(ge=1, lt=2**31 - 1)
    items: list[DatasetItemRead] = Field(max_length=MAX_DATASET_ITEMS)


class DatasetItemsPage(Page[DatasetItemRead]):
    revision: int


class AutoSplit(DraftCreate):
    train: StrictInt = Field(ge=0, le=100)
    val: StrictInt = Field(ge=0, le=100)
    test: StrictInt = Field(ge=0, le=100)
    seed: StrictInt | StrictStr

    def command(self):
        return SplitSpec(self.train, self.val, self.test, parse_split_seed(self.seed))


class ValidateVersion(DraftCreate):
    allow_unannotated: StrictBool = False


class ValidationIssue(CatalogSchema):
    code: str
    severity: Literal["error", "warning"]
    asset_id: UUID | None = None
    class_id: UUID | None = None
    split: Split | None = None


class DatasetClassSnapshot(CatalogSchema):
    id: UUID
    code: str
    name: str
    color_hex: str
    kind: Literal["image", "object", "both"]
    class_revision: int


class DatasetValidationRead(CatalogSchema):
    version_id: UUID
    revision: int
    allow_unannotated: bool
    valid: bool
    total: int
    split_counts: dict[Split, int]
    annotation_counts: dict[str, int]
    issues: list[ValidationIssue]
    classes_snapshot: list[DatasetClassSnapshot]


class PublishVersion(ValidateVersion):
    operation_id: UUID


class DatasetStatsCounts(CatalogSchema):
    images: int = Field(ge=0)
    image_labels: int = Field(ge=0)
    bboxes: int = Field(ge=0)


class DatasetStatsTotals(DatasetStatsCounts):
    unstarted: int = Field(ge=0)
    empty: int = Field(ge=0)
    annotated: int = Field(ge=0)
    original_bytes: int = Field(ge=0)


class DatasetClassStats(DatasetStatsCounts):
    class_id: UUID
    splits: dict[Split, DatasetStatsCounts]


class DatasetStatsRead(CatalogSchema):
    version_id: UUID
    revision: int
    state: Literal["draft", "published"]
    totals: DatasetStatsTotals
    splits: dict[Split, DatasetStatsTotals]
    classes: list[DatasetClassStats]
