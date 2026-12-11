"""Read-only provider scan shared by offline check and canonical export."""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from tempfile import SpooledTemporaryFile

from app.storage.canonical_backup import (
    BackupError, RECORD_TYPES, MAX_FILES, MAX_MANIFEST, MAX_JSON, CHUNK,
    canonical, record_path, path_type, hash_stream, graph_hash, require,
)
from app.storage.canonical_graph import validate_graph, project


class Inventory:
    def __init__(self, writer=None, checkpoint=lambda: None, *, require_terminal=True):
        self.writer, self.checkpoint = writer, checkpoint
        self.records = {kind: {} for kind in RECORD_TYPES}
        self.files = {}
        self.issues = []
        self.budget = 0
        self.inconclusive = False
        self.physical_count = 0
        self.physical_sha256 = None
        self.require_terminal = require_terminal
        self.raw_digests = {}

    def issue(self, code, kind="storage", identity=None, severity="error"):
        from app.storage.canonical_backup import uuid_text
        if identity is not None:
            try:
                uuid_text(identity)
            except BackupError:
                identity = sha256(str(identity).encode("utf-8",errors="replace")).hexdigest()
        if len(self.issues) >= 10000:
            if not self.inconclusive:
                self.issues.append(dict(code="ISSUE_LIMIT",entity_type="storage",entity_id=None,severity="error"))
            self.inconclusive = True
            return
        self.issues.append(dict(code=code,entity_type=kind,entity_id=identity,severity=severity))

    @contextmanager
    def guard(self, kind, identity=None):
        try:
            self.checkpoint()
            yield
        except BackupError as exc:
            self.issue(exc.code,kind,identity)
            if exc.code in ("SOURCE_CHANGED","RECORD_MEMORY_LIMIT","DUPLICATE_OR_FILE_LIMIT"):
                self.inconclusive=True
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            self.issue("INVALID_SOURCE_RECORD",kind,identity)

    def record(self, kind, row, identity=None):
        row = row if kind == "jobs" else project(kind,row)
        if identity is None:
            identity = (row["project_id"]+"_"+row["asset_id"] if kind == "project_assets"
                        else row["version_id"]+"_"+row["asset_id"] if kind == "dataset_items" else row["id"])
        path = record_path(kind,identity)
        require(path not in self.files and len(self.files) < MAX_FILES,"DUPLICATE_OR_FILE_LIMIT")
        raw = canonical(row)
        self.budget += len(raw)
        require(len(raw) <= MAX_JSON and self.budget <= MAX_MANIFEST,"RECORD_MEMORY_LIMIT")
        entry = (self.writer.record(kind,identity,row) if self.writer else
                 dict(path=path,type="record",byte_size=len(raw),sha256=sha256(raw).hexdigest()))
        self.records[kind][identity] = row
        self.files[path] = entry

    def binary(self,path,source,size=None,digest=None):
        kind = path_type(path)
        require(path not in self.files and len(self.files) < MAX_FILES,"DUPLICATE_OR_FILE_LIMIT")
        if self.writer:
            entry = self.writer.add(path,source,expected_size=size,expected_sha=digest)
        else:
            n,h = hash_stream(source,checkpoint=self.checkpoint)
            require(size is None or n == size,"BINARY_SIZE_MISMATCH")
            require(digest is None or h == digest,"BINARY_HASH_MISMATCH")
            entry = dict(path=path,type=kind,byte_size=n,sha256=h)
        self.files[path] = entry
        return entry

    def preview(self,path,source,meta):
        # SQL does not store preview SHA/size, but decode and compare geometry.
        from PIL import Image
        with SpooledTemporaryFile(max_size=CHUNK,mode="w+b") as spool:
            size,digest = hash_stream(source,spool,self.checkpoint)
            require(0 < size <= 16*CHUNK,"PREVIEW_LIMIT")
            spool.seek(0)
            try:
                with Image.open(spool) as image:
                    require(image.format == "WEBP" and image.size == (meta["width"],meta["height"]),
                            "INVALID_PREVIEW")
                    image.load()
            except (OSError, ValueError) as exc:
                raise BackupError("INVALID_PREVIEW") from exc
            require(meta.get("sha256",digest) == digest and meta.get("byte_size",size) == size,
                    "BINARY_HASH_MISMATCH")
            spool.seek(0)
            self.binary(path,spool,size,digest)
            return {**meta,"sha256":digest,"byte_size":size}

    def report(self):
        issues = self.issues + validate_graph(self.records,self.files)
        truncated = len(issues)>10000 or any(x["code"]=="ISSUE_LIMIT" for x in issues)
        if truncated:
            self.inconclusive=True
            issues=[x for x in issues if x["code"]!="ISSUE_LIMIT"][:9999]
            issues.append(dict(code="ISSUE_LIMIT",entity_type="storage",entity_id=None,severity="error"))
        # Never call truncated/unstable scans a global PASS.
        status = "inconclusive" if self.inconclusive else "fail" if any(x["severity"]=="error" for x in issues) else "pass"
        counts = Counter(x["severity"] for x in issues)
        return {"schema_version":1,"status":status,"source_sha256":graph_hash(list(self.files.values())),
                "record_counts":{k:len(v) for k,v in sorted(self.records.items())},
                "files":len(self.files),"bytes":sum(x["byte_size"] for x in self.files.values()),
                "physical_count":self.physical_count,"physical_sha256":self.physical_sha256,"issue_counts":dict(counts),
                "issues":sorted(issues,key=lambda x:(x["severity"],x["code"],x["entity_type"],x["entity_id"] or ""))}


class PartsReader:
    """Adapt an iterator of bounded binary chunks to a read(size) stream."""
    def __init__(self,parts):
        self.parts = iter(parts)
        self.remaining = b""
    def read(self,n):
        require(type(n) is int and n > 0,"INVALID_READ_SIZE")
        if not self.remaining:
            self.remaining = next(self.parts,b"")
        result,self.remaining = self.remaining[:n],self.remaining[n:]
        return result
