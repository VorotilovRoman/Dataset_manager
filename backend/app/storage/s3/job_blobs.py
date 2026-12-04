"""Immutable S3 chunks, manifest published last; no SQL dependency."""
from contextlib import contextmanager

from app.jobs.blobs import JobBlobStore, CHUNK, check_manifest, invalid
from app.jobs.records import unavailable
from app.storage.s3.job_repository import pack, unpack, MAX_RECORD


class S3JobBlobStore(JobBlobStore):
    def __init__(self, backend):
        self.client, self.bucket, self.prefix = backend.client, backend.bucket, backend.prefix

    def stem(self, kind, blob_id):
        return f"{self.prefix}/blobs/jobs/{kind}/{blob_id}/"

    def _put(self, key, data, content_type):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type,
                               IfNoneMatch="*")

    def _read(self, key, cap):
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        body = response["Body"]
        try:
            if response.get("ContentLength", 0) > cap:
                raise invalid()
            raw = body.read(cap+1)
            if len(raw) > cap:
                raise invalid()
            return raw
        finally:
            body.close()

    def _persist(self, doc, source):
        stem = self.stem(doc["kind"], doc["id"])
        try:
            for index in range(doc["chunks"]):
                key = stem + f"{index:08d}.bin"
                block = source.read(CHUNK)
                if len(block) != min(CHUNK, doc["byte_size"]-index*CHUNK):
                    raise invalid()
                self._put(key, block, "application/octet-stream")
                if self._read(key, len(block)) != block:
                    raise invalid()
            if source.read(1):
                raise invalid()
            self._put(stem+"manifest.json", pack(doc, MAX_RECORD), "application/json")
        except Exception as exc:
            raise unavailable() from exc

    @contextmanager
    def _read_parts(self, kind, ref):
        stem = self.stem(kind, ref.id)
        doc = unpack(self._read(stem+"manifest.json", MAX_RECORD), MAX_RECORD)
        check_manifest(doc, kind, ref)
        expected = {stem+"manifest.json"} | {stem+f"{i:08d}.bin" for i in range(doc["chunks"])}
        keys, token = set(), None
        while True:
            options = {"Bucket": self.bucket, "Prefix": stem}
            if token:
                options["ContinuationToken"] = token
            page = self.client.list_objects_v2(**options)
            for item in page.get("Contents", []):
                key = item["Key"]
                if key not in expected or key in keys:
                    raise invalid()
                keys.add(key)
            if not page.get("IsTruncated"):
                break
            next_token = page["NextContinuationToken"]
            if not next_token or next_token == token:
                raise invalid()
            token = next_token
        if keys != expected:
            raise invalid()

        def parts():
            for i in range(doc["chunks"]):
                yield self._read(stem+f"{i:08d}.bin", min(CHUNK, doc["byte_size"]-i*CHUNK))
        yield doc, parts()
