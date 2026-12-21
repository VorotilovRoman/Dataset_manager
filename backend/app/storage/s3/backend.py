"""Autonomous S3 backend: every persistent byte lives in one bucket.

Metadata is JSON and blobs are S3 objects. SQLite/PostgreSQL are never opened.
Catalog writes require one process per bucket/prefix. A journal-backed
in-memory catalog index is implemented in catalog_repository.py.
"""
import json
import time
from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, EndpointConnectionError

from app.core.config import PROJECT_ROOT, STATE_ROOT, Settings, validated_ca_file
from app.storage.contracts.base import ProbeObject, StorageBackend, StorageStatus, SCHEMA_VERSION


class S3Backend(StorageBackend):
    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        self.allow_initialize = settings.s3_allow_initialize
        self.bucket = settings.s3_bucket
        self.prefix = settings.s3_prefix.strip("/")
        self.region = settings.s3_region
        self.endpoint_url = settings.s3_endpoint_url
        installed = STATE_ROOT != PROJECT_ROOT
        trust = {"verify": True} if installed else {}
        if settings.s3_ca_bundle is not None:
            from urllib.parse import urlsplit
            if urlsplit(settings.s3_endpoint_url or "").scheme != "https":
                raise ValueError("S3 CA bundle requires HTTPS")
            trust["verify"] = validated_ca_file(settings.s3_ca_bundle)
        self.client = client if client is not None else boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url, **trust,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key.get_secret_value() if settings.s3_access_key else None,
            aws_secret_access_key=settings.s3_secret_key.get_secret_value() if settings.s3_secret_key else None,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, retries={"max_attempts": 3},
                          **({"proxies": {}} if installed else {})),
        )

    def _key(self, suffix: str) -> str:
        return f"{self.prefix}/{suffix}"

    @staticmethod
    def _is_missing(exc: ClientError) -> bool:
        return str(exc.response.get("Error", {}).get("Code", "")) in {"404", "NoSuchBucket", "NoSuchKey", "NotFound"}

    def initialize(self) -> None:
        if not self.allow_initialize:
            # Attaching existing storage never creates a bucket or schema.
            self.check_ready()
            return
        # Docker may start the API before MinIO begins accepting requests.
        for attempt in range(12):
            try:
                self._initialize_once()
                return
            except EndpointConnectionError:
                if attempt == 11:
                    raise
                time.sleep(1)

    def _initialize_once(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            if not self._is_missing(exc):
                raise
            options: dict[str, Any] = {"Bucket": self.bucket}
            if self.region != "us-east-1":
                options["CreateBucketConfiguration"] = {"LocationConstraint": self.region}
            self.client.create_bucket(**options)

        self._require_no_restore()
        schema_key = self._key("system/schema.json")
        try:
            schema_object = self.client.get_object(Bucket=self.bucket, Key=schema_key)
        except ClientError as exc:
            if not self._is_missing(exc):
                raise
            doc = {
                "schema_version": SCHEMA_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "storage_mode": "s3",
            }
            self.client.put_object(
                Bucket=self.bucket, Key=schema_key,
                Body=json.dumps(doc).encode("utf-8"), ContentType="application/json",
            )
        else:
            schema = json.loads(schema_object["Body"].read())
            if schema.get("schema_version") != SCHEMA_VERSION:
                raise RuntimeError("Incompatible S3 schema version")
        self.check_ready()

    def _require_no_restore(self) -> None:
        # Import intent is durable before any target records. An incomplete
        # prefix must never initialize as a normal application storage.
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=self._key("system/restore/intent.json"))
        except ClientError as exc:
            if self._is_missing(exc):
                return
            raise
        obj["Body"].close()
        raise RuntimeError("Canonical restore pending; explicit offline resume required")

    def check_ready(self) -> None:
        self.client.head_bucket(Bucket=self.bucket)
        self._require_no_restore()
        obj = self.client.get_object(Bucket=self.bucket, Key=self._key("system/schema.json"))
        schema = json.loads(obj["Body"].read())
        if schema.get("schema_version") != SCHEMA_VERSION:
            raise RuntimeError("S3 schema version mismatch")

    def _count(self, suffix: str) -> int:
        count = 0
        token = None
        while True:
            kwargs: dict[str, Any] = {"Bucket": self.bucket, "Prefix": self._key(suffix)}
            if token:
                kwargs["ContinuationToken"] = token
            page = self.client.list_objects_v2(**kwargs)
            count += len(page.get("Contents", []))
            if not page.get("IsTruncated"):
                return count
            token = page["NextContinuationToken"]

    def status(self) -> StorageStatus:
        self.check_ready()
        return StorageStatus(
            mode="s3", provider="s3-compatible", state="ready", schema_version=SCHEMA_VERSION,
            records_count=self._count("records/"), blobs_count=self._count("blobs/"),
            details={"bucket": self.bucket, "prefix": self.prefix, "binary_location": "s3_objects"},
        )

    def write_probe(self, probe_id: str, metadata: dict[str, Any], data: bytes) -> None:
        stem = self._key(f"system/probes/{probe_id}")
        self.client.put_object(Bucket=self.bucket, Key=stem + ".bin", Body=data,
                               ContentType="application/octet-stream")
        self.client.put_object(Bucket=self.bucket, Key=stem + ".json",
                               Body=json.dumps(metadata).encode("utf-8"), ContentType="application/json")

    def read_probe(self, probe_id: str) -> ProbeObject:
        stem = self._key(f"system/probes/{probe_id}")
        doc = self.client.get_object(Bucket=self.bucket, Key=stem + ".json")
        binary = self.client.get_object(Bucket=self.bucket, Key=stem + ".bin")
        return ProbeObject(metadata=json.loads(doc["Body"].read()), data=binary["Body"].read())

    def delete_probe(self, probe_id: str) -> None:
        stem = self._key(f"system/probes/{probe_id}")
        self.client.delete_object(Bucket=self.bucket, Key=stem + ".json")
        self.client.delete_object(Bucket=self.bucket, Key=stem + ".bin")

    def close(self) -> None:
        self.client.close() if hasattr(self.client, "close") else None
