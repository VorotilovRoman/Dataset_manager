"""Stage6-B.1: bounded dataset-v2 document transaction primitive.

Not wired to the HTTP repository yet. Caller MUST hold the shared catalog
writer lock; no distributed CAS or concurrent independent writer is supported.
Domain/reference validation is supplied by the repository before commit and
again during recovery. No layout activation or legacy deletion here.
"""
from hashlib import sha256
import json
from uuid import UUID

from botocore.exceptions import ClientError

LAYOUT = 2
MAX_PAYLOAD = 32 * 1024 * 1024
MAX_METADATA = 16 * 1024
MAX_INTENT = 64 * 1024
HEAD_FIELDS = {"schema_version", "id", "project_id", "name", "description", "revision",
               "created_at", "updated_at", "deleted_at", "version_count", "latest_version_id",
               "draft_version_id"}
LOCATOR_FIELDS = {"schema_version", "dataset_id", "id", "version_no", "revision",
                  "state", "payload_sha256", "payload_bytes"}
ACTIONS = {"create", "update", "archive", "draft", "items", "split", "publish"}


def uuid_text(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("Invalid canonical UUID")
    return value


def positive(value, *, zero=False):
    if type(value) is not int or not (0 if zero else 1) <= value < 2**31 - 1:
        raise ValueError("Invalid document counter")
    return value


def digest_text(value):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("Invalid document digest")
    return value


def canonical(value, limit):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                     separators=(",", ":")).encode("utf-8")
    if len(raw) > limit:
        raise ValueError("Dataset v2 document exceeds configured limit")
    return raw


def decode(raw, limit):
    if len(raw) > limit:
        raise ValueError("Dataset v2 document exceeds configured limit")
    def pairs(entries):
        result = {}
        for k, v in entries:
            if k in result:
                raise ValueError("Duplicate dataset v2 JSON field")
            result[k] = v
        return result
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs)
    if not isinstance(value, dict) or canonical(value, limit) != raw:
        raise ValueError("Noncanonical dataset v2 document")
    return value


def head_check(head):
    if not isinstance(head, dict) or set(head) != HEAD_FIELDS or type(head["schema_version"]) is not int or head["schema_version"] != LAYOUT:
        raise ValueError("Invalid dataset v2 head")
    uuid_text(head["id"])
    uuid_text(head["project_id"])
    positive(head["revision"])
    n = positive(head["version_count"], zero=True)
    for field in ("latest_version_id", "draft_version_id"):
        if head[field] is not None:
            uuid_text(head[field])
    if (n == 0) != (head["latest_version_id"] is None):
        raise ValueError("Invalid latest pointer")
    if head["draft_version_id"] is not None and head["draft_version_id"] != head["latest_version_id"]:
        raise ValueError("Invalid draft pointer")
    canonical(head, MAX_METADATA)


def locator_check(locator):
    if not isinstance(locator, dict) or set(locator) != LOCATOR_FIELDS or type(locator["schema_version"]) is not int or locator["schema_version"] != LAYOUT:
        raise ValueError("Invalid dataset v2 locator")
    uuid_text(locator["id"])
    uuid_text(locator["dataset_id"])
    positive(locator["version_no"])
    positive(locator["revision"])
    if locator["state"] not in ("draft", "published"):
        raise ValueError("Invalid locator state")
    digest_text(locator["payload_sha256"])
    if type(locator["payload_bytes"]) is not int or not 0 < locator["payload_bytes"] <= MAX_PAYLOAD:
        raise ValueError("Invalid payload length")


def make_locator(payload):
    raw = canonical(payload, MAX_PAYLOAD)
    locator = {"schema_version": LAYOUT, **{k: payload[k] for k in
               ("id", "dataset_id", "version_no", "revision", "state")},
               "payload_sha256": sha256(raw).hexdigest(), "payload_bytes": len(raw)}
    locator_check(locator)
    return locator


def intent_check(intent, generation):
    if not isinstance(intent, dict) or set(intent) != {"schema_version", "generation", "id", "action",
            "head_before", "head_after", "locator_before", "locator_after", "audit"}:
        raise ValueError("Invalid dataset v2 intent fields")
    if type(intent["schema_version"]) is not int or intent["schema_version"] != LAYOUT or intent["generation"] != generation:
        raise ValueError("Invalid dataset v2 intent generation")
    uuid_text(intent["id"])
    action = intent["action"]
    if action not in ACTIONS:
        raise ValueError("Unknown dataset v2 action")
    before, after, old, new, audit = (intent[k] for k in
        ("head_before", "head_after", "locator_before", "locator_after", "audit"))
    head_check(after)
    if action == "create":
        if before is not None or old is not None or new is not None or after["revision"] != 1 or after["version_count"] or after["deleted_at"] is not None:
            raise ValueError("Invalid dataset create transition")
    else:
        head_check(before)
        if before["deleted_at"] is not None or after["revision"] != before["revision"] + 1:
            raise ValueError("Invalid dataset head transition")
        mutable = {"revision", "updated_at"}
        if action == "update":
            mutable |= {"name", "description"}
        elif action == "archive":
            mutable.add("deleted_at")
            if after["deleted_at"] is None:
                raise ValueError("Invalid archive transition")
        elif action == "draft":
            mutable |= {"version_count", "latest_version_id", "draft_version_id"}
            if before["draft_version_id"] is not None or old is not None or after["version_count"] != before["version_count"] + 1:
                raise ValueError("Invalid new draft transition")
            locator_check(new)
            if (new["state"] != "draft" or new["revision"] != 1 or new["version_no"] != after["version_count"]
                    or new["id"] != after["latest_version_id"] or new["id"] != after["draft_version_id"]):
                raise ValueError("Invalid draft locator")
        else:
            locator_check(old)
            locator_check(new)
            if (old["state"] != "draft" or new["revision"] != old["revision"] + 1
                    or old["id"] != before["draft_version_id"] or old["version_no"] != before["version_count"]
                    or any(old[k] != new[k] for k in ("id", "dataset_id", "version_no"))):
                raise ValueError("Invalid existing draft transition")
            if action == "publish":
                mutable.add("draft_version_id")
                if new["state"] != "published" or after["draft_version_id"] is not None:
                    raise ValueError("Invalid publish locator")
            elif new["state"] != "draft":
                raise ValueError("Invalid draft state")
        if any(before[k] != after[k] for k in before if k not in mutable):
            raise ValueError("Immutable dataset head field changed")
    if action in ("create", "update", "archive"):
        if old is not None or new is not None:
            raise ValueError("Head-only action must not modify locator")
        entity_type, entity_id = "dataset", after["id"]
    else:
        if new["dataset_id"] != after["id"] or (old is not None and old["dataset_id"] != after["id"]):
            raise ValueError("Foreign dataset locator")
        entity_type, entity_id = "dataset_version", new["id"]
    if not isinstance(audit, dict) or set(audit) != {"schema_version", "id", "action", "entity_type", "entity_id", "created_at"}:
        raise ValueError("Invalid audit record")
    uuid_text(audit["id"])
    if (type(audit["schema_version"]) is not int or audit["schema_version"] != 1
            or audit["entity_type"] != entity_type or audit["entity_id"] != entity_id
            or audit["action"] != ("create" if action == "draft" else action)):
        raise ValueError("Audit does not match intent")
    canonical(intent, MAX_INTENT)


class DatasetV2Documents:
    """Private staged generation IO; not an active DatasetRepository.

    validate(intent, old_payload, new_payload) must raise on any semantic
    violation. All public methods require the caller's shared writer lock.
    A failed commit/recovery leaves dirty=True until a successful recovery
    and a repository-level full validation. Never clear dirty on a live
    failed request by blindly retrying.
    """
    def __init__(self, backend, generation, *, validate):
        self.client, self.bucket, self.prefix = backend.client, backend.bucket, backend.prefix
        self.generation = uuid_text(generation)
        self.validate = validate
        self.dirty = True

    def key(self, suffix):
        return f"{self.prefix}/{suffix}"

    def base(self):
        return f"datasets-v2/{self.generation}"

    def head_key(self, did):
        return self.key(f"{self.base()}/heads/{uuid_text(did)}.json")

    def locator_key(self, did, number):
        return self.key(f"{self.base()}/version-heads/{uuid_text(did)}/{positive(number):010d}.json")

    def payload_key(self, locator):
        locator_check(locator)
        return self.key(f"{self.base()}/versions/{locator['id']}/{locator['payload_sha256']}.json")

    def intent_key(self, operation):
        return self.key(f"system/datasets/transactions-v2/{uuid_text(operation)}.json")

    def audit_key(self, audit):
        return self.key(f"records/audit/{uuid_text(audit['id'])}.json")

    def _raw(self, key, limit, optional=False):
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if optional and str(exc.response.get("Error", {}).get("Code")) in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise
        body = response["Body"]
        try:
            raw = body.read(limit + 1)
        finally:
            body.close()
        if len(raw) > limit:
            raise ValueError("Oversized dataset v2 document")
        return raw

    def _read(self, key, limit, optional=False):
        raw = self._raw(key, limit, optional)
        return None if raw is None else decode(raw, limit)

    def _put(self, key, raw):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=raw, ContentType="application/json")

    def read_payload(self, locator):
        locator_check(locator)
        raw = self._raw(self.payload_key(locator), MAX_PAYLOAD)
        if len(raw) != locator["payload_bytes"] or sha256(raw).hexdigest() != locator["payload_sha256"]:
            raise ValueError("Dataset payload length/hash mismatch")
        payload = decode(raw, MAX_PAYLOAD)
        if make_locator(payload) != locator:
            raise ValueError("Dataset payload identity mismatch")
        return payload

    def pending(self):
        prefix = self.key("system/datasets/transactions-v2/")
        token, result = None, []
        while True:
            args = {"Bucket": self.bucket, "Prefix": prefix}
            if token is not None:
                args["ContinuationToken"] = token
            page = self.client.list_objects_v2(**args)
            result.extend(obj["Key"] for obj in page.get("Contents", []))
            if len(result) > 1:
                raise ValueError("Multiple pending dataset v2 intents")
            if not page.get("IsTruncated"):
                return result
            token = page["NextContinuationToken"]

    def _plan(self, intent):
        intent_check(intent, self.generation)
        old, new = intent["locator_before"], intent["locator_after"]
        before, after = intent["head_before"], intent["head_after"]
        changes = [(self.head_key(after["id"]), before, after, MAX_METADATA)]
        if new is not None:
            changes.insert(0, (self.locator_key(new["dataset_id"], new["version_no"]), old, new, MAX_METADATA))
        changes.append((self.audit_key(intent["audit"]), None, intent["audit"], MAX_METADATA))
        return changes

    def _inspect(self, changes, *, recovery):
        actual = []
        for key, old, new, limit in changes:
            current = self._read(key, limit, optional=True)
            if current != old and (not recovery or current != new):
                raise ValueError("Dataset v2 target differs from permitted state")
            actual.append(current)
        if recovery:
            # Writes occur locator -> head -> audit. A later new state
            # with an earlier old state cannot result from that sequence.
            seen_old = False
            for (_, old, new, _), current in zip(changes, actual):
                if current == old:
                    seen_old = True
                elif seen_old:
                    raise ValueError("Impossible dataset v2 partial write order")
        return actual

    def _apply(self, intent):
        changes = self._plan(intent)
        old, new = intent["locator_before"], intent["locator_after"]
        old_payload = self.read_payload(old) if old is not None else None
        new_payload = self.read_payload(new) if new is not None else None
        self.validate(intent, old_payload, new_payload)
        actual = self._inspect(changes, recovery=True)
        # All touched keys and payloads checked before first mutation.
        for (key, _, after, limit), current in zip(changes, actual):
            if current != after:
                self._put(key, canonical(after, limit))
        for key, _, after, limit in changes:
            if self._read(key, limit) != after:
                raise ValueError("Dataset v2 post-write verification failed")
        self.client.delete_object(Bucket=self.bucket, Key=self.intent_key(intent["id"]))
        if self._raw(self.intent_key(intent["id"]), MAX_INTENT, optional=True) is not None:
            raise ValueError("Dataset v2 intent cleanup failed")

    def recover(self):
        self.dirty = True
        pending = self.pending()
        if pending:
            intent = self._read(pending[0], MAX_INTENT)
            if self.intent_key(intent["id"]) != pending[0]:
                raise ValueError("Dataset v2 intent key mismatch")
            self._apply(intent)
        # Full graph validation is separately required before serving requests.
        self.dirty = False

    def commit(self, intent, payload=None):
        if self.dirty:
            raise RuntimeError("Dataset v2 documents require recovery")
        changes = self._plan(intent)
        old, new = intent["locator_before"], intent["locator_after"]
        if (new is None) != (payload is None) or (new is not None and make_locator(payload) != new):
            raise ValueError("Dataset v2 staged payload does not match locator")
        # Mark dirty before any network IO: a failure must not permit further writes.
        self.dirty = True
        if self.pending():
            raise ValueError("Pending dataset v2 transaction")
        self._inspect(changes, recovery=False)
        self.validate(intent, self.read_payload(old) if old is not None else None, payload)
        if payload is not None:
            raw = canonical(payload, MAX_PAYLOAD)
            key = self.payload_key(new)
            existing = self._raw(key, MAX_PAYLOAD, optional=True)
            if existing is None:
                self._put(key, raw)
            elif existing != raw:
                raise ValueError("Immutable dataset payload collision")
            self.read_payload(new)
        self._put(self.intent_key(intent["id"]), canonical(intent, MAX_INTENT))
        if self._read(self.intent_key(intent["id"]), MAX_INTENT) != intent:
            raise ValueError("Dataset v2 intent verification failed")
        self._apply(intent)
        self.dirty = False
