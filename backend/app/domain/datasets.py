"""Provider-neutral Stage 5 split and draft-item primitives."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import unicodedata
from hashlib import sha256
from typing import Iterable, Literal
from uuid import UUID

from app.domain.catalog import normalize_name

Split = Literal["train", "val", "test", "unassigned"]
SPLITS = ("train", "val", "test")
SPLIT_ALGORITHM = "sha256-largest-remainder-v1"


class DatasetError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.details: dict = {}


@dataclass(frozen=True, slots=True)
class SplitSpec:
    train: int
    val: int
    test: int
    seed: int

    def __post_init__(self):
        ratios = (self.train, self.val, self.test)
        if any(type(r) is not int or not 0 <= r <= 100 for r in ratios) or sum(ratios) != 100:
            raise DatasetError(422, "INVALID_SPLIT", "Integer percentages must sum to 100")
        if type(self.seed) is not int or not -(2**63) <= self.seed < 2**63:
            raise DatasetError(422, "INVALID_SPLIT", "Seed must be a signed 64-bit integer")

    def quotas(self, count: int) -> tuple[int, int, int]:
        if type(count) is not int or count < 0:
            raise DatasetError(422, "INVALID_SPLIT", "Invalid item count")
        products = [count * r for r in (self.train, self.val, self.test)]
        quotas = [p // 100 for p in products]
        order = sorted(range(3), key=lambda i: (-(products[i] % 100), i))
        for i in order[:count - sum(quotas)]:
            quotas[i] += 1
        return quotas[0], quotas[1], quotas[2]


@dataclass(frozen=True, slots=True)
class DraftItem:
    asset_id: UUID
    annotation_revision_id: UUID | None = None
    split: Split = "unassigned"

    def __post_init__(self):
        if not isinstance(self.asset_id, UUID) or (
            self.annotation_revision_id is not None
            and not isinstance(self.annotation_revision_id, UUID)
        ):
            raise DatasetError(422, "INVALID_DATASET_ITEM", "Identifiers must be UUIDs")
        if self.split not in (*SPLITS, "unassigned"):
            raise DatasetError(422, "INVALID_SPLIT", "Unknown split")


def canonical_items(items: Iterable[DraftItem]) -> tuple[DraftItem, ...]:
    """Canonical ordering and uniqueness; repositories check referential scope."""
    result = tuple(items)
    if len({item.asset_id for item in result}) != len(result):
        raise DatasetError(422, "DUPLICATE_DATASET_ASSET", "Asset occurs more than once")
    return tuple(sorted(result, key=lambda item: str(item.asset_id)))


def assign_split(items: Iterable[DraftItem], spec: SplitSpec) -> tuple[DraftItem, ...]:
    """Stable rank and exact largest-remainder quotas, without changing pinned revisions."""
    canonical = canonical_items(items)
    ranked = sorted(canonical, key=lambda item: (
        sha256(f"{spec.seed}:{item.asset_id}".encode("ascii")).digest(),
        str(item.asset_id),
    ))
    train, val, _ = spec.quotas(len(ranked))
    return canonical_items(
        DraftItem(item.asset_id, item.annotation_revision_id,
                  "train" if i < train else "val" if i < train + val else "test")
        for i, item in enumerate(ranked)
    )


# Stage 5-B catalog records and common input validation.
def dataset_name(value: str) -> str:
    if not isinstance(value, str) or any(unicodedata.category(c).startswith("C") for c in value):
        raise DatasetError(422, "INVALID_DATASET_NAME", "Invalid dataset name")
    name = normalize_name(value)
    if not 1 <= len(name) <= 200:
        raise DatasetError(422, "INVALID_DATASET_NAME", "Dataset name must contain 1–200 characters")
    return name


def dataset_values(values: dict, *, create: bool = False) -> dict:
    if not values or set(values) - {"name", "description"} or (create and "name" not in values):
        raise DatasetError(422, "VALIDATION_ERROR", "Invalid dataset fields")
    result = dict(values)
    if "name" in result:
        result["name"] = dataset_name(result["name"])
    if "description" in result and result["description"] is not None:
        if not isinstance(result["description"], str) or len(result["description"]) > 2000:
            raise DatasetError(422, "VALIDATION_ERROR", "Invalid description")
    return result


def require_revision(value: int) -> None:
    if type(value) is not int or not 1 <= value < 2**31 - 1:
        raise DatasetError(422, "VALIDATION_ERROR", "Invalid expected_revision")


def dataset_conflict(message: str) -> DatasetError:
    return DatasetError(409, "DATASET_CONFLICT", message)


@dataclass(frozen=True, slots=True)
class DatasetRecord:
    id: UUID
    project_id: UUID
    name: str
    description: str | None
    revision: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


@dataclass(frozen=True, slots=True)
class DatasetVersionRecord:
    id: UUID
    dataset_id: UUID
    version_no: int
    state: Literal["draft", "published"]
    revision: int
    created_at: datetime
    published_at: datetime | None
    split_provenance: dict | None = None
    classes_snapshot: list[dict] = field(default_factory=list)
    publication: dict | None = None


MAX_DATASET_ITEMS = 10000
MAX_DATASET_JSON_BYTES = 4 * 1024 * 1024


def bounded_items(items: Iterable[DraftItem]) -> tuple[DraftItem, ...]:
    result = []
    for item in items:
        if len(result) >= MAX_DATASET_ITEMS:
            raise DatasetError(422, "TOO_MANY_DATASET_ITEMS", "Dataset item limit exceeded")
        if not isinstance(item, DraftItem):
            raise DatasetError(422, "INVALID_DATASET_ITEM", "Invalid draft item")
        result.append(item)
    return canonical_items(result)


def invalid_item_reference():
    return DatasetError(422, "INVALID_DATASET_REFERENCE",
                        "Asset or annotation revision does not belong to the project and image")


def check_draft_revision(state: str, archived: bool, actual: int, expected: int) -> None:
    require_revision(expected)
    if archived or state != "draft":
        raise dataset_conflict("Only active drafts can be changed")
    if actual != expected:
        raise dataset_conflict("Dataset version revision has changed")


def parse_split_seed(value: int | str) -> int:
    # Decimal string wire form preserves all signed 64-bit values in JavaScript.
    if type(value) is str:
        if len(value) > 20:
            raise DatasetError(422, "INVALID_SPLIT", "Invalid seed")
        try:
            parsed = int(value)
        except ValueError as exc:
            raise DatasetError(422, "INVALID_SPLIT", "Invalid seed") from exc
        if str(parsed) != value:
            raise DatasetError(422, "INVALID_SPLIT", "Seed must be canonical decimal")
        value = parsed
    if type(value) is not int or not -(2**63) <= value < 2**63:
        raise DatasetError(422, "INVALID_SPLIT", "Seed must be signed 64-bit")
    return value


def split_provenance(spec: SplitSpec) -> dict:
    return {"algorithm": SPLIT_ALGORITHM, "train": spec.train, "val": spec.val,
            "test": spec.test, "seed": str(spec.seed)}


def read_split_provenance(value: dict) -> SplitSpec:
    if not isinstance(value, dict) or set(value) != {"algorithm", "train", "val", "test", "seed"}:
        raise ValueError("Invalid split provenance fields")
    if value["algorithm"] != SPLIT_ALGORITHM or type(value["seed"]) is not str:
        raise ValueError("Invalid split provenance algorithm or seed")
    spec = SplitSpec(value["train"], value["val"], value["test"], parse_split_seed(value["seed"]))
    if split_provenance(spec) != value:
        raise ValueError("Noncanonical split provenance")
    return spec


def validate_publish_command(expected_revision, allow_unannotated, operation_id):
    require_revision(expected_revision)
    if type(allow_unannotated) is not bool or not isinstance(operation_id, UUID) or operation_id.version != 4:
        raise DatasetError(422, "VALIDATION_ERROR", "Publication requires boolean policy and UUIDv4 operation_id")


def publication_retry(state, revision, publication, expected, allow_unannotated, operation_id):
    if state != "published":
        return False
    if (publication is not None and publication.get("operation_id") == str(operation_id)
            and publication.get("allow_unannotated") is allow_unannotated and revision == expected + 1):
        return True
    raise dataset_conflict("Version already published with a different publication command")


def publication_metadata(items, provenance, snapshot, allow_unannotated, operation_id):
    import json
    payload = {"items": [{"asset_id": str(i.asset_id),
                           "annotation_revision_id": str(i.annotation_revision_id) if i.annotation_revision_id else None,
                           "split": i.split} for i in bounded_items(items)],
               "split_provenance": provenance, "classes_snapshot": snapshot,
               "allow_unannotated": allow_unannotated}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                         allow_nan=False).encode("utf-8")
    return {"operation_id": str(operation_id), "allow_unannotated": allow_unannotated,
            "content_sha256": sha256(encoded).hexdigest()}


def check_publication(items, provenance, snapshot, publication):
    if (not isinstance(publication, dict) or set(publication) !=
            {"operation_id", "allow_unannotated", "content_sha256"}
            or type(publication["allow_unannotated"]) is not bool
            or not isinstance(snapshot, list) or not items
            or any(i.split == "unassigned" or (i.annotation_revision_id is None
                       and not publication["allow_unannotated"]) for i in items)):
        raise ValueError("Invalid published dataset metadata")
    operation = UUID(publication["operation_id"])
    if operation.version != 4 or publication_metadata(items, provenance, snapshot,
            publication["allow_unannotated"], operation) != publication:
        raise ValueError("Published dataset digest mismatch")
