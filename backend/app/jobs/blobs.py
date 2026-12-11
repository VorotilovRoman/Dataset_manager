"""Bounded immutable job blobs. Temporary spool is not authoritative."""
from contextlib import contextmanager
from hashlib import sha256
from tempfile import SpooledTemporaryFile
from uuid import uuid4

from app.domain.jobs import Artifact, Snapshot, JobError

CHUNK = 4 * 1024 * 1024
SPOOL = 1024 * 1024
LIMITS = {"snapshot": 32 * 1024 * 1024, "artifact": 512 * 1024 * 1024}


def invalid():
    return JobError(503, "JOB_ARTIFACT_INVALID", "Job blob is missing or fails integrity verification")


def limit_error():
    return JobError(422, "JOB_RESOURCE_LIMIT", "Job blob exceeds configured size or is empty")


def check_manifest(doc, kind, ref):
    try:
        size = doc["byte_size"]
        if (set(doc) != {"schema_version", "id", "kind", "byte_size", "sha256", "chunks"}
                or type(doc["schema_version"]) is not int or doc["schema_version"] != 1
                or doc["id"] != str(ref.id) or doc["kind"] != kind or doc["sha256"] != ref.sha256
                or type(size) is not int or not 1 <= size <= LIMITS[kind]
                or type(doc["chunks"]) is not int or doc["chunks"] != (size+CHUNK-1)//CHUNK
                or (kind == "artifact" and size != ref.byte_size)):
            raise invalid()
        return size
    except (TypeError, KeyError, AttributeError) as exc:
        raise invalid() from exc


class JobBlobStore:
    def save(self, kind, source):
        if kind not in LIMITS:
            raise ValueError("Unknown job blob kind")
        with SpooledTemporaryFile(max_size=SPOOL, mode="w+b") as spool:
            size, digest = 0, sha256()
            while True:
                block = source.read(CHUNK)
                if not isinstance(block, bytes) or len(block) > CHUNK:
                    raise ValueError("Expected a binary stream")
                if not block:
                    break
                size += len(block)
                if size > LIMITS[kind]:
                    raise limit_error()
                digest.update(block)
                spool.write(block)
            if not size:
                raise limit_error()
            blob_id, checksum = uuid4(), digest.hexdigest()
            doc = {"schema_version": 1, "id": str(blob_id), "kind": kind, "byte_size": size,
                   "sha256": checksum, "chunks": (size+CHUNK-1)//CHUNK}
            spool.seek(0)
            self._persist(doc, spool)
        ref = Snapshot(blob_id, checksum) if kind == "snapshot" else Artifact(blob_id, size, checksum)
        with self.open_verified(kind, ref):
            pass
        return ref

    @contextmanager
    def open_verified(self, kind, ref):
        if not ((kind == "snapshot" and isinstance(ref, Snapshot))
                or (kind == "artifact" and isinstance(ref, Artifact))):
            raise invalid()
        with SpooledTemporaryFile(max_size=SPOOL, mode="w+b") as spool:
            try:
                with self._read_parts(kind, ref) as (doc, parts):
                    size = check_manifest(doc, kind, ref)
                    digest, count, seen = sha256(), 0, 0
                    for block in parts:
                        if (count >= doc["chunks"] or not isinstance(block, bytes)
                                or len(block) != min(CHUNK, size-seen)):
                            raise invalid()
                        count += 1
                        seen += len(block)
                        digest.update(block)
                        spool.write(block)
                    if count != doc["chunks"] or seen != size or digest.hexdigest() != ref.sha256:
                        raise invalid()
            except JobError:
                raise
            except Exception as exc:
                raise invalid() from exc
            spool.seek(0)
            yield spool
