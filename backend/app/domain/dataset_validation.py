"""Provider-neutral publication preflight; no storage dependencies.

Validate exact historical annotation content. A null pin is not a saved
negative. Snapshot is a candidate only when every blocking check passes.
"""
from dataclasses import asdict
from typing import Callable
from uuid import UUID

from app.domain.annotations import (
    AnnotationError, AnnotationRevision, AppendRevision, ClassSnapshot, validate_revision,
)
from app.domain.catalog import ClassRecord, normalize_code, normalize_color, normalize_name
from app.domain.datasets import (
    DraftItem, DatasetError, SPLITS, bounded_items, assign_split, read_split_provenance,
)


def _snapshot(revision, project_id, width, height, task_kind):
    historical = {}
    for cls in revision.classes_snapshot:
        if (not isinstance(cls.id, UUID) or cls.id in historical
                or type(cls.class_revision) is not int or cls.class_revision < 1
                or cls.kind not in ("image", "object", "both")
                or not isinstance(cls.name, str) or not 1 <= len(cls.name) <= 200
                or normalize_name(cls.name) != cls.name
                or normalize_code(cls.code) != cls.code or normalize_color(cls.color_hex) != cls.color_hex):
            raise ValueError("Invalid historical class metadata")
        historical[cls.id] = ClassRecord(cls.id, project_id, cls.code, cls.name,
                                         cls.color_hex, cls.kind, True, cls.class_revision)
    command = AppendRevision(revision.parent_revision_id, revision.image_labels,
                             revision.objects, revision.operation_id)
    expected = validate_revision(command, project_id=project_id, task_kind=task_kind,
                                 width=width, height=height, classes=historical)
    if (revision.status != "saved" or expected != revision.classes_snapshot
            or revision.image_label_count != len(revision.image_labels)
            or revision.object_count != len(revision.objects)):
        raise ValueError("Historical snapshot or counts inconsistent")
    return expected


def validate_dataset(*, version_id: UUID, revision: int, project_id: UUID,
                     items: tuple[DraftItem, ...], provenance: dict | None,
                     allow_unannotated: bool,
                     resolve: Callable) -> dict:
    """resolve(item) -> (width, height, task_kind, pinned revision | None) or None.
    None denotes a missing/foreign/detached reference. Storage exceptions propagate.
    """
    if type(allow_unannotated) is not bool:
        raise DatasetError(422, "VALIDATION_ERROR", "allow_unannotated must be boolean")
    items = bounded_items(items)
    issues = []
    counts = dict.fromkeys((*SPLITS, "unassigned"), 0)
    states = dict.fromkeys(("unstarted", "empty", "annotated", "invalid"), 0)
    snapshots = {}
    codes = {}
    object_count = 0

    def issue(code, severity="error", asset_id=None, class_id=None, split=None):
        issues.append({"code": code, "severity": severity,
                       "asset_id": str(asset_id) if asset_id else None,
                       "class_id": str(class_id) if class_id else None, "split": split})

    if not items:
        issue("EMPTY_DATASET")
    if provenance is not None:
        try:
            if assign_split(items, read_split_provenance(provenance)) != items:
                issue("SPLIT_PROVENANCE_MISMATCH")
        except (ValueError, TypeError, DatasetError):
            issue("SPLIT_PROVENANCE_MISMATCH")
    for item in items:
        counts[item.split] += 1
        if item.split == "unassigned":
            issue("UNASSIGNED_SPLIT", asset_id=item.asset_id)
        resolved = resolve(item)
        if resolved is None:
            states["invalid"] += 1
            issue("INVALID_DATASET_REFERENCE", asset_id=item.asset_id)
            continue
        width, height, task_kind, pinned = resolved
        if item.annotation_revision_id is None:
            states["unstarted"] += 1
            issue("UNANNOTATED_IMAGE", "warning" if allow_unannotated else "error",
                  asset_id=item.asset_id)
            continue
        if pinned is None or pinned.id != item.annotation_revision_id:
            states["invalid"] += 1
            issue("INVALID_DATASET_REFERENCE", asset_id=item.asset_id)
            continue
        try:
            classes = _snapshot(pinned, project_id, width, height, task_kind)
        except (AnnotationError, ValueError, TypeError, KeyError, AttributeError):
            states["invalid"] += 1
            issue("INVALID_CLASS_SNAPSHOT", asset_id=item.asset_id)
            continue
        states["annotated" if pinned.image_labels or pinned.objects else "empty"] += 1
        object_count += len(pinned.objects)
        for cls in classes:
            previous = snapshots.setdefault(cls.id, cls)
            if previous != cls:
                issue("CLASS_SNAPSHOT_CONFLICT", asset_id=item.asset_id, class_id=cls.id)
            other = codes.setdefault(cls.code, cls.id)
            if other != cls.id:
                issue("CLASS_CODE_CONFLICT", asset_id=item.asset_id, class_id=cls.id)
    for split in SPLITS:
        if not counts[split]:
            issue("EMPTY_SPLIT", "warning", split=split)
    if not snapshots:
        issue("NO_CLASSES", "warning")
    if not object_count:
        issue("NO_OBJECTS", "warning")
    valid = not any(i["severity"] == "error" for i in issues)
    return {"version_id": str(version_id), "revision": revision,
            "allow_unannotated": allow_unannotated, "valid": valid,
            "total": len(items), "split_counts": counts, "annotation_counts": states,
            "issues": issues,
            "classes_snapshot": [{**asdict(snapshots[cid]), "id": str(cid)}
                                 for cid in sorted(snapshots, key=str)] if valid else []}


def require_valid_publication(report):
    if not report["valid"]:
        error = DatasetError(422, "DATASET_VALIDATION_FAILED", "Dataset is not ready for publication")
        error.details = {"codes": sorted({i["code"] for i in report["issues"] if i["severity"] == "error"})}
        raise error
    return report["classes_snapshot"]
