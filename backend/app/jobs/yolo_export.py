"""Stage6-E: freeze exact version/pins; reproducible YOLO Detect export.

No provider-specific reads, no mutation of datasets/annotations/originals.
Conversion is opt-in and never changes image geometry or the stored original.
"""
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from tempfile import SpooledTemporaryFile
from uuid import UUID
from zipfile import ZipFile, ZipInfo, ZIP_STORED

from PIL import Image

from app.domain.dataset_validation import validate_dataset, require_valid_publication
from app.domain.datasets import bounded_items, check_publication, MAX_DATASET_ITEMS
from app.domain.jobs import JobError
from app.domain.assets import AssetError
from app.jobs.blobs import CHUNK, LIMITS, SPOOL, limit_error
from app.jobs.executor import BoundedOutput

KIND = "yolo_detect_export"
EXTENSIONS = {"image/png": ".png", "image/jpeg": ".jpg"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def invalid(message="Invalid export input"):
    return JobError(422, "JOB_INVALID_INPUT", message)


def changed():
    return JobError(409, "JOB_SNAPSHOT_CHANGED", "Dataset revision changed during capture")


def jsonable(value):
    # Historical records contain UUIDs; only trusted typed domain fields.
    return json.loads(json.dumps(value, default=str, allow_nan=False))


@contextmanager
def capture_export(datasets, annotations, assets, version_id, command):
    version = datasets.get_version(version_id)
    if version.revision != command["expected_revision"]:
        raise changed()
    draft = version.state == "draft"
    if draft and not command["allow_draft"]:
        raise invalid("Draft export requires explicit opt-in")
    parent = datasets.get_dataset(version.dataset_id)
    allow_null = command["allow_unannotated"]
    if draft:
        require_valid_publication(datasets.validate_version(version_id, version.revision, allow_null))
    items = []
    offset = 0
    while True:
        revision, page = datasets.list_items(version_id, 100, offset)
        if revision != version.revision:
            raise changed()
        if page.total > MAX_DATASET_ITEMS:
            raise limit_error()
        items.extend(page.items)
        offset += len(page.items)
        if offset == page.total:
            break
        if not page.items or offset > page.total:
            raise changed()
    items = bounded_items(items)
    if not draft:
        try:
            check_publication(items, version.split_provenance, version.classes_snapshot, version.publication)
        except (ValueError, TypeError, KeyError) as exc:
            raise JobError(503, "JOB_ARTIFACT_INVALID", "Published dataset failed verification") from exc

    # Validate historical pins using the common Stage5 validation algorithm.
    # Published membership may later be detached; historical scope still
    # comes from the immutable annotation set and pinned revision.
    rows = []
    byte_budget = 0

    def resolve(item):
        nonlocal byte_budget
        facts = assets.require_asset(item.asset_id).facts
        pin = annotations.get_revision(item.annotation_revision_id) if item.annotation_revision_id else None
        scope = annotations.get_set(pin.set_id) if pin else None
        if scope and (scope.asset_id != item.asset_id or scope.project_id != parent.project_id):
            return None
        row = {
            "asset_id": str(item.asset_id),
            "annotation_revision_id": str(pin.id) if pin else None,
            "split": item.split,
            "original": jsonable(asdict(facts)),
            "task_kind": scope.task_kind if scope else None,
            "image_labels": [str(label.class_id) for label in pin.image_labels] if pin else [],
            "objects": [jsonable(asdict(obj)) for obj in pin.objects] if pin else [],
        }
        byte_budget += len(canonical(row)) + 1
        if byte_budget > LIMITS["snapshot"]:
            raise limit_error()
        rows.append(row)
        return facts.width, facts.height, row["task_kind"], pin

    report = validate_dataset(version_id=version.id, revision=version.revision,
                              project_id=parent.project_id, items=items,
                              provenance=version.split_provenance,
                              allow_unannotated=allow_null, resolve=resolve)
    classes = require_valid_publication(report)
    if not draft and classes != version.classes_snapshot:
        raise invalid("Published historical classes differ from pinned revisions")
    if draft:
        # Final locked validation catches detach/archive and revision drift
        # during paged reads. The captured refs and original facts are immutable.
        final = datasets.validate_version(version_id, version.revision, allow_null)
        if require_valid_publication(final) != classes or final != report:
            raise changed()
    if datasets.get_version(version_id) != version:
        raise changed()
    document = {
        "schema_version": 1, "kind": KIND, "dataset_id": str(parent.id),
        "project_id": str(parent.project_id), "version_id": str(version.id),
        "version_no": version.version_no, "revision": version.revision,
        "state": version.state, "publication": version.publication,
        "split_provenance": version.split_provenance,
        "policy": command, "classes_snapshot": classes, "items": rows,
        "validation_warnings": [i for i in report["issues"] if i["severity"] == "warning"],
    }
    payload = canonical(document)
    if len(payload) > LIMITS["snapshot"]:
        raise limit_error()
    with BytesIO(payload) as stream:
        yield stream


def label_bytes(item, indices):
    width, height = item["original"]["width"], item["original"]["height"]
    from app.domain.annotations import Geometry
    lines = []
    for obj in sorted(item["objects"], key=lambda row: row["id"]):
        if obj["kind"] != "bbox" or obj["class_id"] not in indices:
            raise invalid("Invalid detection class or object")
        box = Geometry(**obj["geometry"])
        box.validate_bounds(width, height)
        numbers = ((box.x + box.width / 2) / width, (box.y + box.height / 2) / height,
                   box.width / width, box.height / height)
        lines.append(str(indices[obj["class_id"]]) + " " + " ".join(format(x, ".17g") for x in numbers))
    return ("\n".join(lines) + ("\n" if lines else "")).encode("ascii")


def member(path):
    info = ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_STORED
    info.create_system = 3
    info.external_attr = ((0o40755 << 16) | 0x10) if path.endswith("/") else (0o100644 << 16)
    return info


def empty_export_code(rows):
    reasons = {row["skipped_reason"] for row in rows}
    if reasons == {"UNANNOTATED_SKIPPED"}:
        return "JOB_NO_PINNED_ANNOTATIONS"
    if reasons and reasons <= {"UNANNOTATED_SKIPPED", "CLASSIFICATION_ONLY_SKIPPED"}:
        return "JOB_NO_DETECTION_ANNOTATIONS"
    return "JOB_NO_SUPPORTED_IMAGES"


def skip_reason(item):
    if item["annotation_revision_id"] is None:
        return "UNANNOTATED_SKIPPED"
    if item["task_kind"] == "classification":
        return "CLASSIFICATION_ONLY_SKIPPED"
    facts = item["original"]
    if (facts["mime_type"] not in EXTENSIONS or facts["bit_depth"] != 8
            or facts["frame_count"] != 1 or facts["channels"] not in (1, 3)):
        return "UNSUPPORTED_FORMAT_SKIPPED"
    return None


@contextmanager
def verified_original(assets, asset_id):
    try:
        stream = assets.open_verified_original_for_download(asset_id)
    except AssetError as exc:
        if exc.status == 404 or exc.code == "ASSET_INTEGRITY_ERROR":
            raise JobError(503, "JOB_INTEGRITY_FAILED", "Original is missing or fails verification") from exc
        if exc.status == 507:
            raise JobError(503, "JOB_INTERNAL_ERROR", "Temporary export storage unavailable") from exc
        raise JobError(503, "JOB_STORAGE_UNAVAILABLE", "Original storage unavailable") from exc
    with stream:
        yield stream


def conversion_pixels(image):
    """Return an 8-bit copy in the original coordinate system, without EXIF."""
    if image.mode.startswith("I;16"):
        # Fixed, rounded full-range mapping. Never stretch contrast per image.
        pixels = image.convert("I").point(lambda x: (x + 128) / 257).convert("L")
    elif image.mode in ("I", "F"):
        raise invalid("Signed or floating point conversion needs an explicit range")
    elif "A" in image.getbands() or "transparency" in image.info:
        with image.convert("RGBA") as rgba:
            pixels = Image.new("RGB", image.size, "white")
            pixels.paste(rgba, mask=rgba.getchannel("A"))
    else:
        pixels = image.convert("L" if image.mode in ("1", "L") else "RGB")
    pixels.info.clear()
    return pixels


@contextmanager
def export_source(source, facts, convert, checkpoint):
    if convert is None:
        yield source, EXTENSIONS[facts["mime_type"]]
        return
    # Even converted rows must match the immutable admission snapshot.
    digest, size = sha256(), 0
    while block := source.read(CHUNK):
        checkpoint()
        digest.update(block)
        size += len(block)
    if size != facts["byte_size"] or digest.hexdigest() != facts["sha256"]:
        raise JobError(503, "JOB_ARTIFACT_INVALID", "Original differs from frozen snapshot")
    source.seek(0)
    with SpooledTemporaryFile(max_size=SPOOL, mode="w+b") as encoded:
        with Image.open(source) as image, conversion_pixels(image) as pixels:
            checkpoint()
            if convert == "jpeg":
                pixels.save(encoded, format="JPEG", quality=95, subsampling=0)
            else:
                pixels.save(encoded, format="PNG", compress_level=6)
        checkpoint()
        encoded.seek(0)
        yield encoded, ".jpg" if convert == "jpeg" else ".png"


class YoloExport:
    def __init__(self, assets):
        self.assets = assets

    def prepare(self, stream):
        raw = stream.read(LIMITS["snapshot"] + 1)
        if len(raw) > LIMITS["snapshot"]:
            raise limit_error()
        doc = json.loads(raw)
        if doc["schema_version"] != 1 or doc["kind"] != KIND or canonical(doc) != raw:
            raise invalid("Invalid export snapshot")
        if not 1 <= len(doc["items"]) <= MAX_DATASET_ITEMS:
            raise invalid("Invalid export item count")
        return len(doc["items"]), (doc, sha256(raw).hexdigest())

    def run(self, plan, output, checkpoint):
        doc, snapshot_sha = plan
        policy = doc["policy"].get("unsupported_format", "skip")
        if policy not in ("skip", "png", "jpeg"):
            raise invalid("Unknown export conversion policy")
        classes = sorted((row for row in doc["classes_snapshot"] if row["kind"] in ("object", "both")),
                         key=lambda row: row["id"])
        mapping = [{"index": index, **row} for index, row in enumerate(classes)]
        indices = {row["id"]: row["index"] for row in mapping}
        rows, warnings = [], list(doc["validation_warnings"])
        counts = {"train": 0, "val": 0, "test": 0}
        # ZIP_STORED retains original bytes; the bounded sequential writer
        # makes zipfile use data descriptors. Verify CRC before persistence.
        with SpooledTemporaryFile(max_size=SPOOL, mode="w+b") as spool:
            bounded = BoundedOutput(spool)
            with ZipFile(bounded, "w", allowZip64=True) as archive:
                for index, item in enumerate(doc["items"], 1):
                    checkpoint()
                    facts = item["original"]
                    row = {**item, "image_path": None, "label_path": None,
                           "output_sha256": None, "output_byte_size": None, "skipped_reason": None}
                    reason = skip_reason(item)
                    convert = None
                    if reason == "UNSUPPORTED_FORMAT_SKIPPED" and policy != "skip":
                        if facts["frame_count"] != 1:
                            reason = "MULTIFRAME_SKIPPED"
                        elif facts["source_mode"] in ("I", "F"):
                            reason = "UNSUPPORTED_RANGE_SKIPPED"
                        else:
                            reason, convert = None, policy
                    if reason is None:
                        with verified_original(self.assets, UUID(item["asset_id"])) as source:
                            # EXIF orientation must not alter Stage4 pixel coordinates.
                            with Image.open(source) as image:
                                if image.getexif().get(274, 1) != 1:
                                    reason = "ORIENTATION_SKIPPED"
                                if image.size != (facts["width"], facts["height"]):
                                    raise invalid("Original dimensions differ from snapshot")
                            source.seek(0)
                            if reason is None:
                                with export_source(source, facts, convert, checkpoint) as (payload, suffix):
                                    path = f"images/{item['split']}/{item['asset_id']}{suffix}"
                                    labels = f"labels/{item['split']}/{item['asset_id']}.txt"
                                    digest, size = sha256(), 0
                                    with archive.open(member(path), "w", force_zip64=True) as target:
                                        while block := payload.read(CHUNK):
                                            checkpoint()
                                            digest.update(block)
                                            size += len(block)
                                            target.write(block)
                                if convert:
                                    row["converted_to"] = convert
                                    warnings.append({"code": "IMAGE_CONVERTED", "asset_id": item["asset_id"],
                                                     "format": convert})
                                elif size != facts["byte_size"] or digest.hexdigest() != facts["sha256"]:
                                    raise JobError(503, "JOB_ARTIFACT_INVALID", "Original differs from frozen snapshot")
                                label = label_bytes(item, indices)
                                archive.writestr(member(labels), label)
                                row.update(image_path=path, label_path=labels,
                                           output_sha256=digest.hexdigest(), output_byte_size=size,
                                           label_sha256=sha256(label).hexdigest(), label_byte_size=len(label))
                                counts[item["split"]] += 1
                    if reason:
                        row["skipped_reason"] = reason
                        warnings.append({"code": reason, "asset_id": item["asset_id"]})
                    rows.append(row)
                    checkpoint(index)
                if not sum(counts.values()):
                    raise JobError(422, empty_export_code(rows), "No eligible detection images in export")
                if not counts["train"]:
                    warnings.append({"code": "NO_EXPORTED_TRAIN_IMAGES"})
                if not mapping:
                    warnings.append({"code": "NO_DETECTION_CLASSES"})
                yaml = {"train": "images/train", "val": "images/val",
                        "test": "images/test", "names": [row["name"] for row in mapping]}
                # JSON is a YAML 1.2 subset; quoting is unambiguous.
                for split in counts:
                    for folder in ("images", "labels"):
                        archive.writestr(member(f"{folder}/{split}/"), b"")
                archive.writestr(member("data.yaml"), canonical(yaml) + b"\n")
                manifest = {**doc, "snapshot_sha256": snapshot_sha, "items": rows,
                            "class_mapping": mapping, "exported_counts": counts,
                            "format_policy": "original 8-bit single-frame PNG/JPEG; skip others",
                            "null_policy": "skip", "classification_policy": "skip"}
                if policy != "skip":
                    manifest["format_policy"] = f"keep compatible originals; convert eligible others to {policy}"
                archive.writestr(member("manifest.json"), canonical(manifest))
                archive.writestr(member("warnings.json"), canonical(warnings))
            spool.seek(0)
            with ZipFile(spool) as archive:
                # Read each member with CRC verification, and remain cooperative.
                for info in archive.infolist():
                    with archive.open(info) as check:
                        while check.read(CHUNK):
                            checkpoint()
            spool.seek(0)
            while block := spool.read(CHUNK):
                checkpoint()
                output.write(block)
