"""Provider-neutral backup v1 primitives. No storage mutations or credentials.

The manifest commits the complete logical file inventory. The complete marker
binds the exact manifest bytes; neither is a digital signature. Caller must
validate the logical graph and obtain a consistent source view before publish.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
from tempfile import mkdtemp
from uuid import UUID, uuid4

FORMAT = "idm-canonical"
VERSION = 1
CHUNK = 1024 * 1024
MAX_JSON = 32 * 1024 * 1024
MAX_MANIFEST = 64 * 1024 * 1024
MAX_FILES = 100_000
RECORD_TYPES = frozenset({
    "domains", "projects", "classes", "assets", "project_assets",
    "annotation_sets", "annotation_revisions", "datasets", "dataset_versions",
    "dataset_items", "jobs", "legacy_jobs", "audit",
})
FEATURES = ["historical-annotations", "job-snapshots", "logical-records", "sha256"]
HEX = re.compile(r"[0-9a-f]{64}\Z")


class BackupError(ValueError):
    """Stable code; message contains no source URLs or raw document values."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(ok, code):
    if not ok:
        raise BackupError(code)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def strict_json(raw, limit=MAX_JSON):
    require(len(raw) <= limit, "JSON_LIMIT")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "DUPLICATE_JSON_KEY")
            result[key] = value
        return result
    def constant(_):
        raise BackupError("INVALID_JSON")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, BackupError):
            raise
        raise BackupError("INVALID_JSON") from exc


def uuid_text(value):
    try:
        require(isinstance(value, str) and str(UUID(value)) == value, "INVALID_UUID")
    except (ValueError, TypeError, AttributeError) as exc:
        raise BackupError("INVALID_UUID") from exc
    return value


def digest_text(value):
    require(isinstance(value, str) and bool(HEX.fullmatch(value)), "INVALID_SHA256")
    return value


def utc(value):
    try:
        value = datetime.fromisoformat(value) if isinstance(value, str) else value
        require(isinstance(value, datetime), "INVALID_TIMESTAMP")
        # SQLite returns naive datetimes for UTC columns by schema convention.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, TypeError, OverflowError) as exc:
        raise BackupError("INVALID_TIMESTAMP") from exc


def record_path(kind, identity):
    require(kind in RECORD_TYPES, "UNKNOWN_RECORD_TYPE")
    parts = identity.split("_") if isinstance(identity, str) else []
    require(len(parts) == (2 if kind in ("project_assets", "dataset_items") else 1),
            "INVALID_RECORD_ID")
    for part in parts:
        uuid_text(part)
    return f"records/{kind}/{identity}.json"


def blob_path(digest):
    digest_text(digest)
    return f"blobs/sha256/{digest[:2]}/{digest}"


def preview_path(asset):
    return f"previews/{uuid_text(asset)}/thumb.webp"


def artifact_path(job, digest):
    return f"artifacts/{uuid_text(job)}/{digest_text(digest)}"


def snapshot_path(job, digest):
    return f"snapshots/{uuid_text(job)}/{digest_text(digest)}"


def path_type(path):
    require(isinstance(path, str) and len(path) <= 256, "INVALID_PATH")
    p = PurePosixPath(path)
    require(str(p) == path and not p.is_absolute() and all(x not in (".", "..") for x in p.parts)
            and "\\" not in path and ":" not in path, "INVALID_PATH")
    parts = p.parts
    if len(parts) == 3 and parts[0] == "records" and parts[2].endswith(".json"):
        require(path == record_path(parts[1], parts[2][:-5]), "INVALID_PATH")
        return "record"
    if len(parts) == 4 and parts[:2] == ("blobs", "sha256"):
        require(path == blob_path(parts[3]), "INVALID_PATH")
        return "original"
    if len(parts) == 3 and parts[0] == "previews":
        require(path == preview_path(parts[1]), "INVALID_PATH")
        return "preview"
    if len(parts) == 3 and parts[0] in ("artifacts", "snapshots"):
        expected = artifact_path(parts[1], parts[2]) if parts[0] == "artifacts" else snapshot_path(parts[1], parts[2])
        require(path == expected, "INVALID_PATH")
        return "artifact" if parts[0] == "artifacts" else "snapshot"
    raise BackupError("INVALID_PATH")


def hash_stream(source, target=None, checkpoint=lambda: None):
    h, size = sha256(), 0
    while True:
        checkpoint()
        block = source.read(CHUNK)
        if not block:
            return size, h.hexdigest()
        require(isinstance(block, bytes), "INVALID_BINARY")
        h.update(block)
        size += len(block)
        if target is not None:
            target.write(block)


def graph_hash(entries):
    # Canonical logical file identity, not provider, time, or export UUID.
    return sha256(canonical(sorted(entries, key=lambda x: x["path"]))).hexdigest()


def write_bytes(path, data):
    with path.open("xb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())


def atomic_publish(source, target):
    # Never replace even an empty existing directory. POSIX rename alone
    # permits that; use Linux RENAME_NOREPLACE or refuse unsupported hosts.
    if os.name == "nt":
        os.rename(source, target)
    elif os.name == "posix":
        import ctypes
        import sys
        require(sys.platform.startswith("linux"), "ATOMIC_PUBLISH_UNSUPPORTED")
        libc = ctypes.CDLL(None, use_errno=True)
        rename = getattr(libc, "renameat2", None)
        require(rename is not None, "ATOMIC_PUBLISH_UNSUPPORTED")
        rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        rename.restype = ctypes.c_int
        if rename(-100, os.fsencode(source), -100, os.fsencode(target), 1):
            raise OSError(ctypes.get_errno(), "Atomic backup publication failed")
    else:
        raise BackupError("ATOMIC_PUBLISH_UNSUPPORTED")


class BackupWriter:
    def __init__(self, output, *, source_version, checkpoint=lambda: None):
        self.output = Path(output).absolute()
        self.source_version = source_version
        self.checkpoint = checkpoint
        self.entries = {}
        self.stage = None

    def __enter__(self):
        require(self.output.parent.is_dir() and not self.output.exists() and not self.output.is_symlink(),
                "OUTPUT_EXISTS_OR_INVALID")
        self.stage = Path(mkdtemp(prefix=".idm-incomplete-", dir=self.output.parent))
        return self

    def __exit__(self, *_):
        if self.stage is not None:
            shutil.rmtree(self.stage)

    def add(self, path, source, *, expected_size=None, expected_sha=None):
        kind = path_type(path)
        require(path not in self.entries and len(self.entries) < MAX_FILES, "DUPLICATE_OR_FILE_LIMIT")
        if expected_size is not None:
            require(type(expected_size) is int and expected_size >= 0, "INVALID_SIZE")
            require(shutil.disk_usage(self.stage).free >= expected_size, "DISK_FULL")
        target = self.stage / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as dest:
            size, digest = hash_stream(source, dest, self.checkpoint)
            dest.flush()
            os.fsync(dest.fileno())
        require(expected_size is None or size == expected_size, "SIZE_MISMATCH")
        require(expected_sha is None or digest == expected_sha, "HASH_MISMATCH")
        entry = {"path": path, "type": kind, "byte_size": size, "sha256": digest}
        self.entries[path] = entry
        return entry

    def record(self, kind, identity, row):
        from io import BytesIO
        raw = canonical(row)
        require(len(raw) <= MAX_JSON, "JSON_LIMIT")
        return self.add(record_path(kind, identity), BytesIO(raw), expected_size=len(raw))

    def finish(self):
        from app.storage.canonical_graph import validate_graph
        entries = sorted(self.entries.values(), key=lambda x: x["path"])
        records = load_records(self.stage, entries)
        issues = validate_graph(records, self.entries)
        require(not any(i["severity"] == "error" for i in issues), "GRAPH_INVALID")
        manifest = {"format": FORMAT, "version": VERSION, "source_version": self.source_version,
                    "snapshot_id": str(uuid4()), "created_at": utc(datetime.now(timezone.utc)),
                    "required_features": FEATURES, "files": entries,
                    "counts": counts(entries), "graph_sha256": graph_hash(entries)}
        raw = canonical(manifest)
        require(len(raw) <= MAX_MANIFEST, "MANIFEST_LIMIT")
        write_bytes(self.stage / "manifest.json", raw)
        write_bytes(self.stage / "complete.json", canonical({"manifest_sha256": sha256(raw).hexdigest()}))
        verify_backup(self.stage, checkpoint=self.checkpoint, _staged=True)
        atomic_publish(self.stage, self.output)
        self.stage = None
        return manifest


def counts(entries):
    result = {}
    for entry in entries:
        key = entry["path"].split("/")[1] if entry["type"] == "record" else entry["type"]
        result[key] = result.get(key, 0) + 1
    return result


def read_small(path, limit):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, "JSON_LIMIT")
    return raw


def tree(root):
    require(root.is_dir() and not root.is_symlink(), "INVALID_BACKUP_ROOT")
    files, dirs = set(), set()
    for current, subdirs, names in os.walk(root, followlinks=False):
        for name in subdirs + names:
            path = Path(current) / name
            require(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)(),
                    "LINK_FORBIDDEN")
            relative = path.relative_to(root).as_posix()
            if name in subdirs:
                require(path.is_dir(), "INVALID_ENTRY")
                dirs.add(relative)
            else:
                require(path.is_file(), "INVALID_ENTRY")
                files.add(relative)
                require(len(files) <= MAX_FILES + 2, "FILE_LIMIT")
    return files, dirs


def load_records(root, entries):
    result = {kind: {} for kind in RECORD_TYPES}
    budget = 0
    for entry in entries:
        if entry["type"] != "record":
            continue
        raw = read_small(root / entry["path"], MAX_JSON)
        budget += len(raw)
        require(budget <= MAX_MANIFEST, "RECORD_MEMORY_LIMIT")
        value = strict_json(raw)
        require(isinstance(value, dict) and canonical(value) == raw, "NONCANONICAL_RECORD")
        _, kind, filename = entry["path"].split("/")
        result[kind][filename[:-5]] = value
    return result


def verify_backup(root, *, checkpoint=lambda: None, _staged=False):
    from app.storage.canonical_graph import validate_graph
    root = Path(root)
    require(_staged or not root.name.startswith(".idm-incomplete-"), "INCOMPLETE_BACKUP")
    actual, dirs = tree(root)
    require({"manifest.json", "complete.json"} <= actual, "INCOMPLETE_BACKUP")
    raw = read_small(root / "manifest.json", MAX_MANIFEST)
    doc = strict_json(raw, MAX_MANIFEST)
    marker = strict_json(read_small(root / "complete.json", 1024), 1024)
    require(marker == {"manifest_sha256": sha256(raw).hexdigest()}, "MANIFEST_HASH_MISMATCH")
    require(isinstance(doc, dict) and canonical(doc) == raw and set(doc) == {
        "format", "version", "source_version", "snapshot_id", "created_at",
        "required_features", "files", "counts", "graph_sha256"}, "INVALID_MANIFEST")
    require(doc["format"] == FORMAT and type(doc["version"]) is int and doc["version"] == VERSION
            and doc["required_features"] == FEATURES and type(doc["source_version"]) is int and doc["source_version"] == 1, "UNSUPPORTED_FORMAT")
    uuid_text(doc["snapshot_id"])
    require(utc(doc["created_at"]) == doc["created_at"], "INVALID_TIMESTAMP")
    entries = doc["files"]
    require(isinstance(entries, list) and len(entries) <= MAX_FILES, "FILE_LIMIT")
    expected, seen = {"manifest.json", "complete.json"}, {}
    expected_dirs = set()
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) == {"path", "type", "byte_size", "sha256"}, "INVALID_ENTRY")
        path = entry["path"]
        require(path_type(path) == entry["type"] and path not in expected, "DUPLICATE_OR_INVALID_PATH")
        require(type(entry["byte_size"]) is int and entry["byte_size"] >= 0, "INVALID_SIZE")
        digest_text(entry["sha256"])
        expected.add(path)
        seen[path] = entry
        expected_dirs.update(str(p) for p in PurePosixPath(path).parents if str(p) != ".")
    require(actual == expected and dirs == expected_dirs, "UNEXPECTED_OR_MISSING_ENTRY")
    require(entries == sorted(entries, key=lambda x: x["path"]), "NONCANONICAL_MANIFEST")
    require(counts(entries) == doc["counts"] and graph_hash(entries) == doc["graph_sha256"],
            "GRAPH_HASH_MISMATCH")
    for path, entry in seen.items():
        with (root / path).open("rb") as stream:
            size, digest = hash_stream(stream, checkpoint=checkpoint)
        require(size == entry["byte_size"] and digest == entry["sha256"], "FILE_HASH_MISMATCH")
    records = load_records(root, entries)
    from PIL import Image
    for asset_id, asset in records["assets"].items():
        try:
            with Image.open(root / preview_path(asset_id)) as image:
                require(image.format == "WEBP" and image.size == (asset["preview"]["width"], asset["preview"]["height"]), "INVALID_PREVIEW")
                image.load()
        except (OSError, ValueError, KeyError) as exc:
            raise BackupError("INVALID_PREVIEW") from exc
    issues = validate_graph(records, seen)
    require(not any(i["severity"] == "error" for i in issues), "GRAPH_INVALID")
    require(tree(root) == (actual, dirs), "BACKUP_CHANGED")
    return doc
