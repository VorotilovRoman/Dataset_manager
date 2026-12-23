"""Autonomous S3 Asset metadata, immutable originals, previews and project links.

One writer process per bucket/prefix, sharing the S3 catalog's RLock. Source
bytes are stored only in S3 blobs; RAM indexes contain JSON metadata only.

Write protocol: verify source -> stage original+preview -> verify S3 reads ->
durable intent -> asset metadata -> link -> audit -> remove intent -> publish.
A crash leaves either unreferenced staging blobs or a replayable intent.
An uncertain write fails closed until startup recovery; never return 201.
No database, SQLAlchemy, local persistent file or S3-to-SQL fallback.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import tempfile
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, BinaryIO
from uuid import UUID, uuid4

from app.domain.assets import (
    AnnotationSummary, AssetError, AssetListEntry, AssetListQuery, AssetMembership, AssetUserMetadata, AssetWriteResult,
    ImageFacts, StoredAsset, Thumbnail, validate_original_filename, validate_user_description,
)
from app.domain.catalog import normalize_search, stale_revision
from app.storage.contracts.repositories import CatalogPage
from app.storage.s3.catalog_repository import S3CatalogRepository

LOG = logging.getLogger(__name__)
_DOC_VERSION = 1
_BLOCK = 1024 * 1024
_ALLOWED_MIME = {"image/jpeg", "image/png", "image/tiff", "image/webp"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _date(value: str) -> datetime:
    return datetime.fromisoformat(value)


class S3AssetRepository:
    """S3-backed asset port; singleton alongside S3CatalogRepository."""

    def __init__(self, backend: Any, catalog: S3CatalogRepository) -> None:
        self.client = backend.client
        self.bucket = backend.bucket
        self.prefix = backend.prefix
        self.catalog = catalog
        self._lock = catalog.writer_lock  # Shared single-process writer lock.
        self._dirty = True
        self._assets: dict[str, dict[str, Any]] = {}
        self._links: dict[tuple[str, str], dict[str, Any]] = {}
        self._sha_ids: dict[str, str] = {}
        self._annotation_index = None

    def _key(self, suffix: str) -> str:
        return f"{self.prefix}/{suffix}"

    def _asset_key(self, asset_id: str) -> str:
        return self._key(f"records/assets/{asset_id}.json")

    def _link_key(self, project_id: str, asset_id: str) -> str:
        return self._key(f"records/asset_links/{project_id}/{asset_id}.json")

    def _original_key(self, sha: str) -> str:
        return self._key(f"blobs/assets/{sha}")

    def _preview_key(self, asset_id: str) -> str:
        return self._key(f"blobs/previews/{asset_id}/thumb.webp")

    @staticmethod
    def _missing(exc: Exception) -> bool:
        from botocore.exceptions import ClientError
        return isinstance(exc, ClientError) and str(
            exc.response.get("Error", {}).get("Code", "")
        ) in {"404", "NoSuchKey", "NotFound"}

    def _keys(self, suffix: str) -> list[str]:
        prefix = self._key(suffix)
        results: list[str] = []
        token = None
        while True:
            args = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                args["ContinuationToken"] = token
            response = self.client.list_objects_v2(**args)
            results.extend(entry["Key"] for entry in response.get("Contents", []))
            if not response.get("IsTruncated"):
                break
            token = response["NextContinuationToken"]
        return sorted(results)

    def _json(self, key: str) -> dict[str, Any]:
        result = self.client.get_object(Bucket=self.bucket, Key=key)
        body = result["Body"]
        try:
            record = json.loads(body.read())
        finally:
            body.close()
        if not isinstance(record, dict):
            raise ValueError("S3 Asset document must contain a JSON object")
        return record

    def _optional_json(self, key: str) -> dict[str, Any] | None:
        try:
            return self._json(key)
        except Exception as exc:
            if self._missing(exc):
                return None
            raise

    def _put_json(self, key: str, record: dict[str, Any]) -> None:
        self.client.put_object(
            Bucket=self.bucket, Key=key,
            Body=json.dumps(record, ensure_ascii=False, sort_keys=True).encode("utf-8"),
            ContentType="application/json",
        )

    def _check_available(self) -> None:
        if self._dirty:
            raise AssetError(
                503, "ASSET_RECOVERY_REQUIRED",
                "S3 Asset recovery is required before further operations",
            )
        self.catalog._assert_available()

    def _uncertain(self, cause: Exception) -> AssetError:
        self._dirty = True
        # Also pause catalog mutations: a Project cannot disappear while an
        # Asset link is awaiting replay. Startup initializes both components.
        self.catalog._dirty = True
        LOG.error("S3 Asset write is uncertain; startup recovery is required")
        return AssetError(
            503, "ASSET_WRITE_UNCERTAIN",
            "S3 Asset write outcome is uncertain; restart/recover before retrying",
        )

    @staticmethod
    def _input_hash(source: BinaryIO) -> tuple[int, str]:
        digest = hashlib.sha256()
        total = 0
        source.seek(0)
        try:
            while True:
                chunk = source.read(_BLOCK)
                if not chunk:
                    break
                digest.update(chunk)
                total += len(chunk)
        finally:
            source.seek(0)
        return total, digest.hexdigest()

    def _binary_hash(self, key: str, *, capture: bool = False) -> tuple[int, str, bytes | None]:
        result = self.client.get_object(Bucket=self.bucket, Key=key)
        body = result["Body"]
        digest = hashlib.sha256()
        size = 0
        parts = [] if capture else None
        try:
            while True:
                chunk = body.read(_BLOCK)
                if not chunk:
                    break
                digest.update(chunk)
                size += len(chunk)
                if parts is not None:
                    parts.append(chunk)
        finally:
            body.close()
        return size, digest.hexdigest(), b"".join(parts) if parts is not None else None

    def _verify_original(self, doc: dict[str, Any], *, capture: bool = False) -> bytes | None:
        facts = doc["facts"]
        try:
            size, sha, original = self._binary_hash(
                self._original_key(facts["sha256"]), capture=capture,
            )
        except Exception as exc:
            LOG.warning("S3 original unavailable for Asset %s", doc["id"])
            raise AssetError(
                503, "ASSET_INTEGRITY_ERROR", "Original blob is missing or unreadable",
            ) from exc
        if size != facts["byte_size"] or sha != facts["sha256"]:
            raise AssetError(503, "ASSET_INTEGRITY_ERROR", "Original blob is corrupt")
        return original

    def _verify_preview(self, doc: dict[str, Any], *, capture: bool = False) -> bytes | None:
        info = doc["preview"]
        try:
            size, sha, data = self._binary_hash(
                self._preview_key(doc["id"]), capture=capture,
            )
        except Exception as exc:
            raise AssetError(
                503, "PREVIEW_UNAVAILABLE", "Thumbnail is missing or unreadable",
            ) from exc
        if size != info["byte_size"] or sha != info["sha256"]:
            raise AssetError(503, "PREVIEW_UNAVAILABLE", "Thumbnail is corrupt")
        return data

    def _verify_payload(self, doc: dict[str, Any]) -> None:
        self._verify_original(doc)
        self._verify_preview(doc)

    @staticmethod
    def _validate_asset(asset_id: str, row: dict[str, Any]) -> None:
        if row["id"] != asset_id or row["schema_version"] != _DOC_VERSION:
            raise ValueError("Invalid S3 Asset document identity/version")
        if str(UUID(asset_id)) != asset_id:
            raise ValueError("Invalid S3 Asset UUID")
        facts = ImageFacts(**row["facts"])
        if (not re.fullmatch(r"[0-9a-f]{64}", facts.sha256)
                or facts.byte_size <= 0 or facts.mime_type not in _ALLOWED_MIME
                or facts.width <= 0 or facts.height <= 0 or facts.channels <= 0
                or facts.bit_depth <= 0 or facts.frame_count <= 0):
            raise ValueError("Invalid S3 Asset image facts")
        if row.get("deleted_at") is not None:
            _date(row["deleted_at"])
        preview = row["preview"]
        if (preview["variant"] != "thumb" or preview["mime_type"] != "image/webp"
                or preview["width"] <= 0 or preview["height"] <= 0
                or preview["byte_size"] <= 0
                or not re.fullmatch(r"[0-9a-f]{64}", preview["sha256"])):
            raise ValueError("Invalid S3 preview metadata")
        _date(row["created_at"])
        meta = row.get("user_metadata", {"description": None, "revision": 1})
        if (not isinstance(meta, dict) or set(meta) != {"description", "revision"}
                or type(meta["revision"]) is not int or meta["revision"] < 1):
            raise ValueError("Invalid S3 Asset user metadata")
        validate_user_description(meta["description"])

    @staticmethod
    def _validate_link(project_id: str, asset_id: str, link: dict[str, Any]) -> None:
        if (link["project_id"] != project_id or link["asset_id"] != asset_id
                or link["schema_version"] != _DOC_VERSION
                or not isinstance(link["active"], bool)):
            raise ValueError("Invalid S3 Project-Asset link")
        if str(UUID(project_id)) != project_id or str(UUID(asset_id)) != asset_id:
            raise ValueError("Invalid S3 link UUID")
        if link["display_name"] is not None:
            validate_original_filename(link["display_name"])
        _date(link["added_at"])

    def _recover(self, key: str) -> None:
        intent = self._json(key)
        if intent.get("schema_version") != _DOC_VERSION:
            raise ValueError("Invalid S3 Asset journal record")
        if intent.get("kind") == "asset_metadata":
            self._recover_metadata(key, intent)
            return
        if intent.get("kind") != "asset_link":
            raise ValueError("Invalid S3 Asset journal record")
        pid, aid = intent["project_id"], intent["asset_id"]
        asset_after = intent["asset_after"]
        link_before, link_after = intent["link_before"], intent["link_after"]
        self._validate_link(pid, aid, link_after)
        if asset_after is not None:
            self._validate_asset(aid, asset_after)
            actual = self._optional_json(self._asset_key(aid))
            if actual not in (None, asset_after):
                raise RuntimeError("S3 Asset changed outside journal")
        else:
            asset_after = self._json(self._asset_key(aid))
            self._validate_asset(aid, asset_after)
        found_link = self._optional_json(self._link_key(pid, aid))
        if found_link not in (link_before, link_after):
            raise RuntimeError("S3 Asset link changed outside journal")
        if link_after["active"]:
            self._verify_payload(asset_after)
        if intent["asset_after"] is not None:
            self._put_json(self._asset_key(aid), asset_after)
        self._put_json(self._link_key(pid, aid), link_after)
        for event in intent["audits"]:
            self._put_json(event["key"], event["record"])
        self.client.delete_object(Bucket=self.bucket, Key=key)
        LOG.warning("Recovered pending S3 Asset operation %s", key)

    def _recover_metadata(self, key: str, intent: dict[str, Any]) -> None:
        aid = intent["asset_id"]
        before, after = intent["before"], intent["after"]
        self._validate_asset(aid, before)
        self._validate_asset(aid, after)
        if ({k: v for k, v in before.items() if k != "user_metadata"}
                != {k: v for k, v in after.items() if k != "user_metadata"}):
            raise ValueError("Metadata intent changes immutable Asset fields")
        if after["user_metadata"]["revision"] != before.get("user_metadata", {}).get("revision", 1) + 1:
            raise ValueError("Invalid metadata intent revision")
        if self._json(self._asset_key(aid)) not in (before, after):
            raise RuntimeError("S3 Asset metadata changed outside journal")
        audit = intent["audit"]
        record = audit["record"]
        event_id = str(UUID(record["id"]))
        if (event_id != record["id"] or audit["key"] != self._key(f"records/audit/{event_id}.json")
                or record["schema_version"] != _DOC_VERSION
                or record["entity_type"] != "asset" or record["entity_id"] != aid
                or record["action"] != "metadata_update"):
            raise ValueError("Invalid metadata audit record")
        _date(record["created_at"])
        self._put_json(self._asset_key(aid), after)
        self._put_json(audit["key"], record)
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def initialize(self) -> None:
        """Finish interrupted metadata commits, then rebuild RAM indexes."""
        with self._lock:
            self._dirty = True
            try:
                pending = self._keys("system/assets/transactions/")
                if len(pending) > 1:
                    raise RuntimeError("Multiple S3 Asset intents require manual recovery")
                if pending:
                    self._recover(pending[0])
                assets: dict[str, dict[str, Any]] = {}
                sha_ids: dict[str, str] = {}
                for key in self._keys("records/assets/"):
                    if not key.endswith(".json"):
                        raise ValueError("Unexpected S3 Asset key")
                    aid = key.rsplit("/", 1)[-1][:-5]
                    row = self._json(key)
                    self._validate_asset(aid, row)
                    if row["facts"]["sha256"] in sha_ids:
                        raise ValueError("Duplicate S3 Asset checksum")
                    assets[aid] = row
                    sha_ids[row["facts"]["sha256"]] = aid
                links: dict[tuple[str, str], dict[str, Any]] = {}
                prefix = self._key("records/asset_links/")
                for key in self._keys("records/asset_links/"):
                    path = key[len(prefix):]
                    parts = path.split("/")
                    if len(parts) != 2 or not parts[1].endswith(".json"):
                        raise ValueError("Unexpected S3 Asset link key")
                    pid, aid = parts[0], parts[1][:-5]
                    link = self._json(key)
                    self._validate_link(pid, aid, link)
                    if aid not in assets:
                        raise ValueError("S3 link references unknown Asset")
                    links[(pid, aid)] = link
                self._assets, self._links, self._sha_ids = assets, links, sha_ids
                self._dirty = False
            except Exception:
                self.catalog._dirty = True
                LOG.exception("S3 Asset startup/recovery failed")
                raise

    def _commit(
        self, project_id: str, asset_id: str, link_after: dict[str, Any],
        *, asset_after: dict[str, Any] | None, action: str,
    ) -> None:
        self._check_available()
        link_before = self._links.get((project_id, asset_id))
        self._validate_link(project_id, asset_id, link_after)
        if asset_after is not None:
            self._validate_asset(asset_id, asset_after)
        # Match SQL audit semantics: a newly created global Asset emits
        # separate immutable "create" and "link" events in one journal.
        audit_actions = ("create", "link") if asset_after is not None else (action,)
        audits = []
        for event_action in audit_actions:
            event_id = str(uuid4())
            audits.append({
                "key": self._key(f"records/audit/{event_id}.json"),
                "record": {
                    "schema_version": _DOC_VERSION, "id": event_id,
                    "entity_type": "asset", "entity_id": asset_id,
                    "action": event_action, "created_at": _now(),
                },
            })
        transaction_key = self._key(f"system/assets/transactions/{uuid4()}.json")
        intent = {
            "schema_version": _DOC_VERSION, "kind": "asset_link",
            "project_id": project_id, "asset_id": asset_id,
            "asset_after": asset_after, "link_before": link_before,
            "link_after": link_after, "audits": audits,
        }
        try:
            self._put_json(transaction_key, intent)
            if asset_after is not None:
                self._put_json(self._asset_key(asset_id), asset_after)
            self._put_json(self._link_key(project_id, asset_id), link_after)
            for event in audits:
                self._put_json(event["key"], event["record"])
            self.client.delete_object(Bucket=self.bucket, Key=transaction_key)
        except Exception as exc:
            raise self._uncertain(exc) from exc
        if asset_after is not None:
            self._assets[asset_id] = asset_after
            self._sha_ids[asset_after["facts"]["sha256"]] = asset_id
        self._links[(project_id, asset_id)] = link_after

    @staticmethod
    def _link_row(pid: str, aid: str, display_name: str | None) -> dict[str, Any]:
        return {
            "schema_version": _DOC_VERSION, "project_id": pid, "asset_id": aid,
            "display_name": display_name, "added_at": _now(), "active": True,
        }

    def _project(self, project_id: UUID) -> None:
        if self.catalog.get_project(project_id) is None:
            raise AssetError(404, "PROJECT_NOT_FOUND", "Active project not found")

    @staticmethod
    def _stored(row: dict[str, Any]) -> StoredAsset:
        return StoredAsset(UUID(row["id"]), ImageFacts(**row["facts"]), _date(row["created_at"]))

    def get_asset(self, asset_id: UUID) -> StoredAsset | None:
        with self._lock:
            self._check_available()
            row = self._assets.get(str(asset_id))
            return self._stored(row) if row and row.get("deleted_at") is None else None

    def get_historical_asset(self, asset_id: UUID) -> StoredAsset | None:
        """Internal validation only; never grants download or link access."""
        with self._lock:
            self._check_available()
            row=self._assets.get(str(asset_id))
            return self._stored(row) if row else None

    def create_linked_asset(
        self, project_id: UUID, facts: ImageFacts, source: BinaryIO,
        thumbnail: Thumbnail, *, display_name: str | None = None,
    ) -> AssetWriteResult:
        validate_original_filename(facts.original_filename)
        if display_name is not None:
            display_name = validate_original_filename(display_name)
        if (thumbnail.variant != "thumb" or thumbnail.mime_type != "image/webp"
                or not thumbnail.data or thumbnail.width <= 0 or thumbnail.height <= 0):
            raise AssetError(422, "INVALID_PREVIEW", "Invalid WebP thumbnail")
        length, sha = self._input_hash(source)
        if length != facts.byte_size or sha != facts.sha256:
            raise AssetError(422, "SOURCE_CHANGED", "Source changed since inspection")

        with self._lock:
            self._check_available()
            self._project(project_id)
            pid = str(project_id)
            existing = self._sha_ids.get(facts.sha256)
            if existing is not None:
                row = self._assets[existing]
                if row.get("deleted_at") is not None:
                    raise AssetError(409,"ASSET_ARCHIVED","Original belongs to a deleted Asset")
                self._verify_payload(row)
                prior = self._links.get((pid, existing))
                if prior is not None and prior["active"]:
                    return AssetWriteResult(UUID(existing), project_id, facts.sha256, False, False)
                self._commit(
                    pid, existing, self._link_row(pid, existing, display_name),
                    asset_after=None, action="link",
                )
                return AssetWriteResult(UUID(existing), project_id, facts.sha256, False, True)

            aid = str(uuid4())
            original_key = self._original_key(facts.sha256)
            preview_key = self._preview_key(aid)
            row = {
                "schema_version": _DOC_VERSION, "id": aid,
                "facts": asdict(facts), "created_at": _now(), "deleted_at": None,
                "preview": {
                    "variant": "thumb", "mime_type": "image/webp",
                    "width": thumbnail.width, "height": thumbnail.height,
                    "byte_size": len(thumbnail.data),
                    "sha256": hashlib.sha256(thumbnail.data).hexdigest(),
                },
            }
            try:
                source.seek(0)
                self.client.put_object(
                    Bucket=self.bucket, Key=original_key,
                    Body=source, ContentLength=facts.byte_size,
                    ContentType=facts.mime_type,
                )
                source.seek(0)
                self.client.put_object(
                    Bucket=self.bucket, Key=preview_key,
                    Body=thumbnail.data, ContentType="image/webp",
                )
                self._verify_payload(row)
            except Exception as exc:
                raise self._uncertain(exc) from exc
            finally:
                source.seek(0)
            self._commit(
                pid, aid, self._link_row(pid, aid, display_name),
                asset_after=row, action="create_link",
            )
            return AssetWriteResult(UUID(aid), project_id, facts.sha256, True, True)

    def link_existing_asset(
        self, project_id: UUID, asset_id: UUID, *,
        display_name: str | None = None,
    ) -> AssetWriteResult:
        if display_name is not None:
            display_name = validate_original_filename(display_name)
        with self._lock:
            self._check_available()
            self._project(project_id)
            row = self._assets.get(str(asset_id))
            if row is None or row.get("deleted_at") is not None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            self._verify_payload(row)
            prior = self._links.get((str(project_id), str(asset_id)))
            if prior and prior["active"]:
                return AssetWriteResult(asset_id, project_id, row["facts"]["sha256"], False, False)
            self._commit(
                str(project_id), str(asset_id),
                self._link_row(str(project_id), str(asset_id), display_name),
                asset_after=None, action="link",
            )
            return AssetWriteResult(asset_id, project_id, row["facts"]["sha256"], False, True)

    def unlink_asset(self, project_id: UUID, asset_id: UUID) -> None:
        with self._lock:
            self._check_available()
            prior = self._links.get((str(project_id), str(asset_id)))
            if prior is None or not prior["active"]:
                raise AssetError(
                    404, "ASSET_LINK_NOT_FOUND", "Project-Asset link not found",
                )
            self._commit(
                str(project_id), str(asset_id),
                {**prior, "active": False, "removed_at": _now()},
                asset_after=None, action="unlink",
            )

    def check_ready(self) -> None:
        with self._lock:
            self._check_available()

    def bind_annotation_index(self, index) -> None:
        """Bind once at composition, with the same shared writer lock."""
        with self._lock:
            self._annotation_index = index

    def has_membership(self, project_id: UUID, asset_id: UUID) -> bool:
        with self._lock:
            self._check_available()
            link = self._links.get((str(project_id), str(asset_id)))
            asset=self._assets.get(str(asset_id))
            return bool(asset and asset.get("deleted_at") is None and link and link["active"])

    def membership_page(self, asset_id: UUID, limit: int, offset: int) -> CatalogPage[AssetMembership]:
        rows = self.list_memberships(asset_id)
        return CatalogPage(rows[offset:offset + limit], len(rows), limit, offset)

    def list_memberships(self, asset_id: UUID) -> list[AssetMembership]:
        with self._lock:
            self._check_available()
            result = []
            asset=self._assets.get(str(asset_id))
            if not asset or asset.get("deleted_at") is not None:
                return result
            for (pid, aid), link in sorted(self._links.items()):
                if aid != str(asset_id) or not link["active"]:
                    continue
                project = self.catalog.get_project(UUID(pid))
                if project is not None:
                    result.append(AssetMembership(UUID(pid), project.name,
                                                  link["display_name"], _date(link["added_at"])))
            return result

    def get_user_metadata(self, asset_id: UUID) -> AssetUserMetadata:
        with self._lock:
            self._check_available()
            row = self._assets.get(str(asset_id))
            if row is None or row.get("deleted_at") is not None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            meta = row.get("user_metadata", {})
            return AssetUserMetadata(asset_id, meta.get("description"), meta.get("revision", 1))

    def patch_user_metadata(self, asset_id: UUID, description: str | None,
                            expected_revision: int) -> AssetUserMetadata:
        description = validate_user_description(description)
        aid = str(asset_id)
        with self._lock:
            current = self.get_user_metadata(asset_id)
            if current.revision != expected_revision:
                raise stale_revision()
            before = self._assets[aid]
            after = {**before, "user_metadata": {
                "description": description, "revision": expected_revision + 1,
            }}
            self._validate_asset(aid, after)
            event_id = str(uuid4())
            audit = {"key": self._key(f"records/audit/{event_id}.json"),
                     "record": {"schema_version": _DOC_VERSION, "id": event_id,
                                "entity_type": "asset", "entity_id": aid,
                                "action": "metadata_update", "created_at": _now()}}
            key = self._key(f"system/assets/transactions/{uuid4()}.json")
            intent = {"schema_version": _DOC_VERSION, "kind": "asset_metadata",
                      "asset_id": aid, "before": before, "after": after, "audit": audit}
            try:
                self._put_json(key, intent)
                self._recover_metadata(key, intent)
            except Exception as exc:
                raise self._uncertain(exc) from exc
            self._assets[aid] = after
            return AssetUserMetadata(asset_id, description, expected_revision + 1)

    def open_verified_original(self, asset_id: UUID) -> BinaryIO:
        """Spool in bounded chunks; verify all bytes before releasing HTTP 200."""
        with self._lock:
            self._check_available()
            row = self._assets.get(str(asset_id))
            if row is None or row.get("deleted_at") is not None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            facts = row["facts"]
            try:
                out = tempfile.SpooledTemporaryFile(max_size=_BLOCK, mode="w+b")
            except OSError as exc:
                raise AssetError(507, "TEMP_STORAGE_UNAVAILABLE", "Temporary download storage unavailable") from exc
            try:
                digest = hashlib.sha256()
                size = 0
                try:
                    body = self.client.get_object(Bucket=self.bucket,
                        Key=self._original_key(facts["sha256"]))["Body"]
                    try:
                        while piece := body.read(_BLOCK):
                            size += len(piece)
                            if size > facts["byte_size"]:
                                raise AssetError(503, "ASSET_INTEGRITY_ERROR", "Original blob is corrupt")
                            digest.update(piece)
                            try:
                                out.write(piece)
                            except OSError as exc:
                                raise AssetError(507, "TEMP_STORAGE_UNAVAILABLE",
                                                 "Temporary download storage unavailable") from exc
                    finally:
                        body.close()
                except AssetError:
                    raise
                except Exception as exc:
                    raise AssetError(503, "ASSET_INTEGRITY_ERROR",
                                     "Original blob is missing or unreadable") from exc
                if size != facts["byte_size"] or digest.hexdigest() != facts["sha256"]:
                    raise AssetError(503, "ASSET_INTEGRITY_ERROR", "Original blob is corrupt")
                try:
                    out.seek(0)
                except OSError as exc:
                    raise AssetError(507, "TEMP_STORAGE_UNAVAILABLE",
                                     "Temporary download storage unavailable") from exc
                return out
            except BaseException:
                try:
                    out.close()
                except OSError:
                    pass
                raise

    def read_original(self, asset_id: UUID) -> bytes:
        with self._lock:
            self._check_available()
            row = self._assets.get(str(asset_id))
            if row is None or row.get("deleted_at") is not None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            result = self._verify_original(row, capture=True)
            assert result is not None
            return result

    def read_thumbnail(self, asset_id: UUID, variant: str = "thumb") -> Thumbnail:
        with self._lock:
            self._check_available()
            row = self._assets.get(str(asset_id))
            if row is None or row.get("deleted_at") is not None:
                raise AssetError(404, "ASSET_NOT_FOUND", "Asset not found")
            if variant != "thumb":
                raise AssetError(503, "PREVIEW_UNAVAILABLE", "Thumbnail variant is unavailable")
            result = self._verify_preview(row, capture=True)
            assert result is not None
            details = row["preview"]
            return Thumbnail(
                result, details["width"], details["height"],
                details["mime_type"], details["variant"],
            )

    def list_assets(self, query: AssetListQuery) -> CatalogPage[AssetListEntry]:
        with self._lock:
            self._check_available()
            if query.limit < 1 or query.limit > 100 or query.offset < 0:
                raise AssetError(422, "INVALID_PAGE", "limit/offset out of range")
            if query.q is not None and len(query.q) > 200:
                raise AssetError(422, "INVALID_SEARCH", "Search is too long")
            if query.mime_type is not None and query.mime_type not in _ALLOWED_MIME:
                raise AssetError(422, "INVALID_MIME_FILTER", "Unsupported MIME type")
            if query.project_id is not None:
                self._project(query.project_id)
            if query.created_from is not None and query.created_to is not None:
                try:
                    if query.created_from > query.created_to:
                        raise AssetError(422, "INVALID_DATE_RANGE", "Invalid date interval")
                except TypeError as exc:
                    raise AssetError(
                        422, "INVALID_DATE_RANGE", "Date bounds must use compatible timezones",
                    ) from exc
            descending = query.sort.startswith("-")
            key = query.sort[1:] if descending else query.sort
            allowed = {"created_at", "original_filename", "byte_size", "mime_type"}
            if query.project_id is not None:
                allowed.add("added_at")
            if key not in allowed:
                raise AssetError(422, "INVALID_SORT", "Unsupported asset sort field")

            use_annotations = (query.class_id is not None or query.annotation_state is not None
                               or query.include_annotation_summary)
            if use_annotations and self._annotation_index is None:
                raise AssetError(503, "ANNOTATION_STORAGE_UNAVAILABLE", "Annotation index unavailable")
            if query.class_id is not None:
                cls = self.catalog.get_class(query.class_id)
                if cls is None or cls.project_id != query.project_id:
                    raise AssetError(422, "INVALID_ANNOTATION_FILTER", "Class is outside the selected project")
            summaries = {}
            search = normalize_search(query.q or "")
            records: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
            for aid, row in self._assets.items():
                if row.get("deleted_at") is not None:
                    continue
                facts = row["facts"]
                link = self._links.get((str(query.project_id), aid)) if query.project_id else None
                if query.project_id is not None and (link is None or not link["active"]):
                    continue
                if query.mime_type is not None and facts["mime_type"] != query.mime_type:
                    continue
                at = _date(row["created_at"])
                if query.created_from is not None:
                    try:
                        if at < query.created_from:
                            continue
                    except TypeError as exc:
                        raise AssetError(422, "INVALID_DATE_RANGE", "Invalid date timezone") from exc
                if query.created_to is not None:
                    try:
                        if at > query.created_to:
                            continue
                    except TypeError as exc:
                        raise AssetError(422, "INVALID_DATE_RANGE", "Invalid date timezone") from exc
                if search:
                    hit = search in normalize_search(facts["original_filename"])
                    if link and link["display_name"]:
                        hit = hit or search in normalize_search(link["display_name"])
                    if not hit:
                        continue
                if use_annotations:
                    state, count, saved, classes = self._annotation_index.current_summary(query.project_id, UUID(aid))
                    if query.annotation_state is not None and query.annotation_state != state:
                        continue
                    if query.class_id is not None and query.class_id not in classes:
                        continue
                    if query.include_annotation_summary:
                        summaries[aid] = AnnotationSummary(state, count, saved)
                records.append((row, link))

            # Secondary Asset.id ASC always, regardless of descending primary.
            records.sort(key=lambda item: item[0]["id"])
            def sort_value(item):
                row, link = item
                if key == "added_at":
                    assert link is not None
                    return link["added_at"]
                if key == "original_filename":
                    return normalize_search(row["facts"]["original_filename"])
                if key == "created_at":
                    return row["created_at"]
                return row["facts"][key]
            records.sort(key=sort_value, reverse=descending)
            total = len(records)
            page = records[query.offset:query.offset + query.limit]
            return CatalogPage(
                items=[
                    AssetListEntry(
                        asset=self._stored(row),
                        project_id=query.project_id,
                        display_name=link["display_name"] if link else None,
                        added_at=_date(link["added_at"]) if link else None,
                        annotation_summary=summaries.get(row["id"]),
                    ) for row, link in page
                ],
                total=total, limit=query.limit, offset=query.offset,
            )
