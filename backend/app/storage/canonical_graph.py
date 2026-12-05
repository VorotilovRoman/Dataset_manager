"""Common logical validation used by inventory and canonical verification."""
from collections import defaultdict
from dataclasses import asdict
from uuid import UUID

from app.storage.canonical_backup import (
    RECORD_TYPES, BackupError, require, uuid_text, digest_text, utc,
    blob_path, preview_path, snapshot_path, artifact_path, record_path,
)

# Explicit record vocabulary. Never export arbitrary DB columns or provider keys.
FIELDS = {
    "domains": "id parent_id name slug description created_at revision tombstone",
    "projects": "id domain_id name slug description created_at updated_at deleted_at revision",
    "classes": "id project_id code name color_hex kind is_active revision",
    "assets": "id facts created_at deleted_at user_metadata preview",
    "project_assets": "project_id asset_id display_name added_at active",
    "annotation_sets": "id project_id asset_id name task_kind latest_revision_id created_at updated_at",
    "annotation_revisions": "id set_id revision_no parent_revision_id created_at status operation_id image_labels objects classes_snapshot",
    "datasets": "id project_id name description revision created_at updated_at deleted_at",
    "dataset_versions": "id dataset_id version_no state revision created_at published_at classes_snapshot split_provenance publication",
    "dataset_items": "version_id asset_id annotation_revision_id split",
    "jobs": "schema_version id kind state revision attempt done total cancel_requested retryable error_code created_at updated_at started_at finished_at key_sha256 request_sha256 snapshot artifact",
    "legacy_jobs": "id kind state progress result_ref error_code created_at finished_at",
    "audit": "id actor action entity_type entity_id details created_at",
}
FIELDS = {key: set(value.split()) for key, value in FIELDS.items()}


def project(kind, row):
    """Project only explicitly supported fields; caller supplies defaults."""
    fields = FIELDS[kind]
    result = {key: row[key] for key in fields}
    for key in fields & {"created_at", "updated_at", "deleted_at", "added_at", "published_at", "started_at", "finished_at"}:
        if result[key] is not None:
            result[key] = utc(result[key])
    return result


def validate_graph(records, files):
    """Return stable, bounded, deduplicated issue records; no raw values/messages."""
    from app.domain.annotations import (Geometry, AppendRevision, ImageLabel,
        ObjectAnnotation, ClassSnapshot, validate_revision, CreateAnnotationSet)
    from app.domain.catalog import ClassRecord, normalize_name, normalize_slug, normalize_code, normalize_color, normalize_search
    from app.domain.datasets import DraftItem, bounded_items, check_publication, assign_split, read_split_provenance
    from app.domain.assets import ImageFacts, validate_original_filename, validate_user_description
    from app.jobs.records import decode
    issues, seen, required_binary = [], set(), set()
    def issue(code, kind, identity, severity="error"):
        key = (code, kind, identity, severity)
        if key in seen:
            return
        if len(issues) >= 10000:
            if ("ISSUE_LIMIT", "graph", None, "error") not in seen:
                seen.add(("ISSUE_LIMIT", "graph", None, "error"))
                issues.append(dict(code="ISSUE_LIMIT", entity_type="graph", entity_id=None, severity="error"))
            return
        seen.add(key)
        issues.append(dict(code=code, entity_type=kind, entity_id=identity, severity=severity))
    def ref(kind, identity):
        require(identity in records[kind], "MISSING_REFERENCE")
        return records[kind][identity]
    def positive(value):
        require(type(value) is int and value >= 1, "INVALID_REVISION")
    def binary(path, size=None, digest=None):
        required_binary.add(path)
        require(path in files, "MISSING_BINARY")
        entry = files[path]
        require(size is None or entry["byte_size"] == size, "BINARY_SIZE_MISMATCH")
        require(digest is None or entry["sha256"] == digest, "BINARY_HASH_MISMATCH")
    def unique(values):
        require(len(values) == len(set(values)), "DUPLICATE_IDENTITY")

    sequences, versions, items, operations = defaultdict(list), defaultdict(list), defaultdict(list), set()
    for kind in sorted(RECORD_TYPES):
        for identity, row in records[kind].items():
            try:
                record_path(kind, identity)
                expected = (row["project_id"]+"_"+row["asset_id"] if kind == "project_assets"
                            else row["version_id"]+"_"+row["asset_id"] if kind == "dataset_items"
                            else row["id"])
                require(expected == identity, "RECORD_ID_MISMATCH")
                if kind == "jobs":
                    # Job documents use their established serializer and UTC
                    # precision; no projection that could alter strict decode.
                    require(set(row) == FIELDS[kind], "INVALID_RECORD_FIELDS")
                    decode(row)
                else:
                    require(set(row) == FIELDS[kind] and project(kind, row) == row, "INVALID_RECORD_FIELDS")
                for key in ("revision", "revision_no", "version_no"):
                    if key in row:
                        positive(row[key])
                if kind in ("domains","projects","classes","datasets"):
                    require(isinstance(row["name"],str) and normalize_name(row["name"])==row["name"] and 1<=len(row["name"])<=200,"INVALID_NAME")
                if kind in ("domains","projects"):
                    require(normalize_slug(row["slug"])==row["slug"],"INVALID_SLUG")
                if kind == "domains":
                    require(type(row["tombstone"]) is bool, "INVALID_DOMAIN")
                    parent, chain = row["parent_id"], {identity}
                    while parent is not None:
                        require(parent not in chain, "DOMAIN_CYCLE")
                        chain.add(parent)
                        p=ref("domains",parent)
                        require(row["tombstone"] or not p["tombstone"],"INACTIVE_DOMAIN_PARENT")
                        parent=p["parent_id"]
                elif kind == "projects":
                    if row["domain_id"] is not None:
                        require(not ref("domains",row["domain_id"])["tombstone"],"INACTIVE_PROJECT_DOMAIN")
                elif kind == "classes":
                    ref("projects", row["project_id"])
                    require(row["kind"] in ("image","object","both") and type(row["is_active"]) is bool
                            and normalize_code(row["code"])==row["code"] and normalize_color(row["color_hex"])==row["color_hex"], "INVALID_CLASS")
                elif kind == "assets":
                    facts = ImageFacts(**row["facts"])
                    digest_text(facts.sha256)
                    require(validate_original_filename(facts.original_filename)==facts.original_filename and facts.mime_type in ("image/png","image/jpeg","image/tiff","image/webp"),"INVALID_IMAGE_FACTS")
                    require(all(type(x) is int and x > 0 for x in (facts.byte_size, facts.width,
                        facts.height, facts.channels, facts.bit_depth, facts.frame_count)), "INVALID_IMAGE_FACTS")
                    binary(blob_path(facts.sha256), facts.byte_size, facts.sha256)
                    info = row["preview"]
                    require(set(info) == {"variant","mime_type","width","height","byte_size","sha256"}
                            and info["variant"] == "thumb" and info["mime_type"] == "image/webp"
                            and all(type(info[x]) is int and info[x] > 0 for x in ("width","height","byte_size")),
                            "INVALID_PREVIEW")
                    binary(preview_path(identity), info["byte_size"], digest_text(info["sha256"]))
                    require(set(row["user_metadata"]) == {"description","revision"}, "INVALID_ASSET_METADATA")
                    positive(row["user_metadata"]["revision"])
                    require(validate_user_description(row["user_metadata"]["description"])==row["user_metadata"]["description"],"INVALID_ASSET_METADATA")
                elif kind == "project_assets":
                    ref("projects", row["project_id"]); ref("assets", row["asset_id"])
                    require(type(row["active"]) is bool, "INVALID_MEMBERSHIP")
                elif kind == "annotation_sets":
                    ref("projects", row["project_id"]); ref("assets", row["asset_id"])
                    require(CreateAnnotationSet(UUID(row["project_id"]), UUID(row["asset_id"]),
                            row["name"], row["task_kind"]).name == row["name"], "INVALID_ANNOTATION_SET")
                elif kind == "annotation_revisions":
                    scope = ref("annotation_sets", row["set_id"])
                    asset = ref("assets", scope["asset_id"])["facts"]
                    require(row["status"] == "saved", "INVALID_ANNOTATION_REVISION")
                    snapshots = tuple(ClassSnapshot(**{**x,"id":UUID(x["id"])}) for x in row["classes_snapshot"])
                    unique([s.id for s in snapshots])
                    historical = {}
                    pid = UUID(scope["project_id"])
                    for s in snapshots:
                        require(ref("classes", str(s.id))["project_id"] == str(pid), "FOREIGN_CLASS")
                        historical[s.id] = ClassRecord(s.id,pid,s.code,s.name,s.color_hex,s.kind,True,s.class_revision)
                    labels = tuple(ImageLabel(UUID(x["class_id"])) for x in row["image_labels"])
                    objects = tuple(ObjectAnnotation(UUID(x["id"]),UUID(x["class_id"]),
                                      Geometry(**x["geometry"]),x["kind"]) for x in row["objects"])
                    command = AppendRevision(UUID(row["parent_revision_id"]) if row["parent_revision_id"] else None,
                                   labels, objects, UUID(row["operation_id"]) if row["operation_id"] else None)
                    require(validate_revision(command,project_id=pid,task_kind=scope["task_kind"],
                            width=asset["width"],height=asset["height"],classes=historical) == snapshots,
                            "INVALID_CLASS_SNAPSHOT")
                    sequences[row["set_id"]].append(row)
                    if row["operation_id"]:
                        key = (row["set_id"],row["operation_id"])
                        require(key not in operations,"DUPLICATE_OPERATION"); operations.add(key)
                elif kind == "datasets":
                    ref("projects", row["project_id"])
                elif kind == "dataset_versions":
                    ref("datasets", row["dataset_id"])
                    versions[row["dataset_id"]].append(row)
                elif kind == "dataset_items":
                    version = ref("dataset_versions", row["version_id"])
                    parent = ref("datasets", version["dataset_id"])
                    ref("assets", row["asset_id"])
                    if row["annotation_revision_id"]:
                        pin = ref("annotation_revisions", row["annotation_revision_id"])
                        scope = ref("annotation_sets", pin["set_id"])
                        require(scope["asset_id"] == row["asset_id"] and scope["project_id"] == parent["project_id"],
                                "FOREIGN_DATASET_PIN")
                    items[row["version_id"]].append(DraftItem(UUID(row["asset_id"]),
                          UUID(row["annotation_revision_id"]) if row["annotation_revision_id"] else None,row["split"]))
                elif kind == "jobs":
                    binary(snapshot_path(identity,row["snapshot"]["sha256"]),digest=row["snapshot"]["sha256"])
                    if row["artifact"]:
                        art = row["artifact"]
                        binary(artifact_path(identity,art["sha256"]),art["byte_size"],art["sha256"])
                elif kind == "legacy_jobs":
                    # An opaque legacy provider result pointer cannot be
                    # translated safely; fail closed until explicit migration.
                    require(row["result_ref"] is None, "LEGACY_RESULT_UNSUPPORTED")
                    require(identity not in records["jobs"],"DUPLICATE_JOB_ID")
                    require(isinstance(row["kind"],str) and 0<len(row["kind"])<=50 and
                            isinstance(row["state"],str) and 0<len(row["state"])<=30 and
                            type(row["progress"]) in (int,float) and 0<=row["progress"]<=100 and
                            (row["error_code"] is None or isinstance(row["error_code"],str) and len(row["error_code"])<=100),
                            "INVALID_LEGACY_JOB")
                elif kind == "audit":
                    uuid_text(row["entity_id"])
                    # Historical audit may refer to deleted domains/links;
                    # never treat a historical target as a live FK.
                    require(isinstance(row["action"],str) and isinstance(row["entity_type"],str)
                            and (row["actor"] is None or isinstance(row["actor"],str))
                            and isinstance(row["details"],dict), "INVALID_AUDIT")
            except Exception as exc:
                issue(exc.code if isinstance(exc,BackupError) else "INVALID_RECORD",kind,identity)

    for sid, scope in records["annotation_sets"].items():
        try:
            seq = sorted(sequences[sid], key=lambda x:x["revision_no"])
            previous = None
            for index, row in enumerate(seq,1):
                require(row["revision_no"] == index and row["parent_revision_id"] == previous, "ANNOTATION_CHAIN")
                previous = row["id"]
            require(scope["latest_revision_id"] == previous, "ANNOTATION_LATEST_POINTER")
        except Exception as exc:
            issue(exc.code if isinstance(exc,BackupError) else "ANNOTATION_CHAIN","annotation_sets",sid)
    for did, parent in records["datasets"].items():
        try:
            seq = sorted(versions[did],key=lambda x:x["version_no"])
            for number, version in enumerate(seq,1):
                require(version["version_no"] == number,"DATASET_VERSION_SEQUENCE")
                members = bounded_items(items[version["id"]])
                if version["split_provenance"] is not None:
                    require(assign_split(members,read_split_provenance(version["split_provenance"])) == members,
                            "SPLIT_PROVENANCE_MISMATCH")
                if version["state"] == "published":
                    require(version["published_at"] is not None,"INVALID_PUBLICATION")
                    try:
                        check_publication(members,version["split_provenance"],version["classes_snapshot"],version["publication"])
                    except Exception:
                        raise BackupError("PUBLICATION_DIGEST_MISMATCH")
                    # Snapshot must equal union of exact historical class revisions.
                    from types import SimpleNamespace
                    from app.domain.dataset_validation import validate_dataset, require_valid_publication
                    def resolve(item):
                        a = ref("assets",str(item.asset_id))["facts"]
                        if item.annotation_revision_id is None:
                            return a["width"],a["height"],None,None
                        r = ref("annotation_revisions",str(item.annotation_revision_id))
                        scope = ref("annotation_sets",r["set_id"])
                        pin = SimpleNamespace(id=UUID(r["id"]), status=r["status"],
                              parent_revision_id=UUID(r["parent_revision_id"]) if r["parent_revision_id"] else None,
                              operation_id=UUID(r["operation_id"]) if r["operation_id"] else None,
                              image_label_count=len(r["image_labels"]), object_count=len(r["objects"]),
                              image_labels=tuple(ImageLabel(UUID(x["class_id"])) for x in r["image_labels"]),
                              objects=tuple(ObjectAnnotation(UUID(x["id"]),UUID(x["class_id"]),Geometry(**x["geometry"]),x["kind"]) for x in r["objects"]),
                              classes_snapshot=tuple(ClassSnapshot(**{**x,"id":UUID(x["id"])}) for x in r["classes_snapshot"]))
                        return a["width"],a["height"],scope["task_kind"],pin
                    report = validate_dataset(version_id=UUID(version["id"]),revision=version["revision"],
                           project_id=UUID(parent["project_id"]),items=members,
                           provenance=version["split_provenance"],allow_unannotated=version["publication"]["allow_unannotated"],
                           resolve=resolve)
                    require(require_valid_publication(report) == version["classes_snapshot"],"PUBLICATION_CLASS_MISMATCH")
                else:
                    require(version["state"] == "draft" and number == len(seq)
                            and version["published_at"] is None and version["publication"] is None
                            and version["classes_snapshot"] == [],"INVALID_DRAFT")
        except Exception as exc:
            issue(exc.code if isinstance(exc,BackupError) else "INVALID_DATASET_VERSION","datasets",did)
    for kind, fields in (("domains",("slug",)),("projects",("slug",)),("classes",("project_id","code")),
                         ("annotation_sets",("project_id","asset_id","name")),("datasets",("project_id","name")),("assets",("facts",))):
        used = set()
        for identity,row in records[kind].items():
            try:
                if kind == "domains" and row["tombstone"]:
                    continue
                key = row["facts"]["sha256"] if kind == "assets" else (row["project_id"],normalize_search(row["name"])) if kind=="datasets" else tuple(row[k] for k in fields)
                if key in used:
                    issue("DUPLICATE_IDENTITY",kind,identity)
                used.add(key)
            except (KeyError,TypeError):
                issue("INVALID_RECORD",kind,identity)
    job_events = defaultdict(list)
    for event in records["audit"].values():
        if event.get("entity_type")=="job":
            job_events[event.get("entity_id")].append(event)
    job_keys=set()
    for jid,row in records["jobs"].items():
        try:
            key=(row["kind"],row["key_sha256"])
            require(key not in job_keys,"DUPLICATE_JOB_KEY")
            job_keys.add(key)
            events=job_events[jid]
            require(len(events)==row["revision"] and sum(e["action"]=="create" for e in events)==1
                    and sum(e["action"]=="complete" for e in events)==int(row["state"]=="completed"),"JOB_AUDIT_MISMATCH")
        except Exception as exc:
            issue(exc.code if isinstance(exc,BackupError) else "INVALID_JOB_AUDIT","jobs",jid)
    for path,entry in files.items():
        if entry["type"] != "record" and path not in required_binary:
            issue("UNREFERENCED_BINARY","binary",None)
    return sorted(issues,key=lambda x:(x["severity"],x["code"],x["entity_type"],x["entity_id"] or ""))
