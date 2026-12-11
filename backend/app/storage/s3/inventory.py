"""Read-only S3 v1/v2 inventory; never initializes or replays source journals."""
from contextlib import contextmanager
from hashlib import sha256

from app.storage.canonical_backup import (
    BackupError, MAX_FILES, MAX_JSON, canonical, strict_json, require, uuid_text,
    blob_path, preview_path, snapshot_path, artifact_path,
)
from app.storage.s3.dataset_layout import select_layout
from app.storage.s3.dataset_v2_documents import head_check, locator_check, make_locator
from app.storage.s3.asset_repository import S3AssetRepository
from app.storage.s3.job_blobs import S3JobBlobStore
from app.jobs.records import decode, encode
from app.domain.jobs import TERMINAL


def scan_s3(backend,inv,*,restore_intent=None):
    prefix=backend.prefix+"/"
    client,bucket=backend.client,backend.bucket
    from app.domain.catalog import normalize_search
    used=set()
    def listing():
        token=None
        result={}
        while True:
            inv.checkpoint()
            args=dict(Bucket=bucket,Prefix=prefix)
            if token:
                args["ContinuationToken"]=token
            page=client.list_objects_v2(**args)
            for row in page.get("Contents",[]):
                k=row["Key"]
                require(k.startswith(prefix) and k not in result and len(result)<MAX_FILES*4,"S3_INVENTORY_LIMIT")
                result[k[len(prefix):]]=(row.get("Size"),row.get("ETag"),str(row.get("LastModified","")))
            if not page.get("IsTruncated"):
                return result
            new=page["NextContinuationToken"]
            require(new and new!=token,"S3_PAGINATION")
            token=new
    initial=listing()
    inv.physical_count=len(initial)
    inv.physical_sha256=sha256(canonical(initial)).hexdigest()

    @contextmanager
    def body(key):
        require(key in initial,"MISSING_BINARY")
        used.add(key)
        from botocore.exceptions import ClientError
        try:
            response=client.get_object(Bucket=bucket,Key=prefix+key)
        except ClientError as exc:
            if backend._is_missing(exc):
                raise BackupError("MISSING_BINARY") from exc
            raise
        stream=response["Body"]
        try:
            if initial[key][1] is not None:
                require(response.get("ETag")==initial[key][1],"SOURCE_CHANGED")
            yield stream
        finally:
            stream.close()

    def document(key):
        with body(key) as stream:
            row=strict_json(stream.read(MAX_JSON+1))
        require(isinstance(row,dict),"INVALID_SOURCE_RECORD")
        inv.raw_digests[key]=sha256(canonical(row)).hexdigest()
        return row

    def keys(stem):
        return sorted(k for k in initial if k.startswith(stem))
    def identity(key):
        require(key.endswith(".json"),"INVALID_RECORD_KEY")
        return uuid_text(key.rsplit("/",1)[-1][:-5])
    def doc1(key):
        row=document(key)
        require(type(row.get("schema_version")) is int and row["schema_version"]==1,"UNSUPPORTED_RECORD_SCHEMA")
        return row

    restore_key="system/restore/intent.json"
    if restore_key in initial:
        if restore_intent is None:
            inv.issue("RESTORE_PENDING")
            return
        with body(restore_key) as stream:
            require(stream.read(MAX_JSON+1)==restore_intent,"RESTORE_PACKAGE_MISMATCH")
    else:
        require(restore_intent is None,"RESTORE_PENDING")
    schema=doc1("system/schema.json")
    require(schema.get("storage_mode")=="s3","UNSUPPORTED_SCHEMA")
    for key in initial:
        if key.startswith("system/") and ("/transactions/" in key or "/transactions-v2/" in key):
            inv.issue("PENDING_JOURNAL")
            used.add(key)
    # Do not trust a logical view while a transaction is unresolved.
    if any(x["code"]=="PENDING_JOURNAL" for x in inv.issues):
        return
    try:
        generation=select_layout(backend)
    except Exception as exc:
        raise BackupError("DATASET_LAYOUT_INVALID") from exc
    for key in ("system/datasets/layout.json","system/datasets/upgrade.json","system/datasets/upgrade-ready.json"):
        if key in initial:
            used.add(key)

    for kind in ("domains","projects","classes","annotation_sets","annotation_revisions"):
        for key in keys(f"records/{kind}/"):
            with inv.guard(kind):
                row=doc1(key)
                ident=identity(key)
                require(row["id"]==ident,"RECORD_ID_MISMATCH")
                if kind in ("domains","projects","classes") and row.get("name_search")!=normalize_search(row["name"]):
                    inv.issue("SEARCH_INDEX_MISMATCH",kind,ident)
                if kind=="domains":
                    row.setdefault("tombstone",False)
                if kind=="annotation_revisions":
                    require(row["image_label_count"]==len(row["image_labels"]) and row["object_count"]==len(row["objects"]),
                            "ANNOTATION_COUNT_MISMATCH")
                inv.record(kind,row,ident)
    for key in keys("records/asset_links/"):
        with inv.guard("project_assets"):
            row=doc1(key)
            require(key==f"records/asset_links/{uuid_text(row['project_id'])}/{uuid_text(row['asset_id'])}.json",
                    "RECORD_ID_MISMATCH")
            S3AssetRepository._validate_link(row["project_id"],row["asset_id"],row)
            inv.record("project_assets",row)
    for key in keys("records/assets/"):
        with inv.guard("assets"):
            row=doc1(key)
            aid=identity(key)
            S3AssetRepository._validate_asset(aid,row)
            facts=row["facts"]
            original=f"blobs/assets/{facts['sha256']}"
            preview=f"blobs/previews/{aid}/thumb.webp"
            with inv.guard("original",aid):
                with body(original) as stream:
                    inv.binary(blob_path(facts["sha256"]),stream,facts["byte_size"],facts["sha256"])
            with inv.guard("preview",aid):
                with body(preview) as stream:
                    inv.preview(preview_path(aid),stream,row["preview"])
            row.setdefault("user_metadata",{"description":None,"revision":1})
            inv.record("assets",row,aid)
    def version(row,did):
        require(row["dataset_id"]==did,"FOREIGN_DATASET_VERSION")
        inv.record("dataset_versions",{**row,"classes_snapshot":row.get("classes_snapshot",[]),
                   "split_provenance":row.get("split_provenance"),"publication":row.get("publication")})
        for item in row.get("items",[]):
            inv.record("dataset_items",{"version_id":row["id"],**item})
    if generation is None:
        for key in keys("records/datasets/"):
            with inv.guard("datasets"):
                row=doc1(key)
                did=identity(key)
                require(row["id"]==did,"RECORD_ID_MISMATCH")
                inv.record("datasets",row,did)
                for item in row["versions"]:
                    version(item,did)
        # Rollback marker: preserved candidate is not a logical backup record.
        used.update(keys("datasets-v2/"))
    else:
        used.update(keys("records/datasets/"))
        base=f"datasets-v2/{generation}/"
        heads,locators={},{}
        for key in keys(base+"heads/"):
            with inv.guard("datasets"):
                row=document(key)
                head_check(row)
                did=identity(key)
                require(row["id"]==did,"RECORD_ID_MISMATCH")
                heads[did]=row
                inv.record("datasets",row,did)
        for key in keys(base+"version-heads/"):
            with inv.guard("dataset_versions"):
                row=document(key)
                locator_check(row)
                did=row["dataset_id"]
                require(did in heads and key==base+f"version-heads/{did}/{row['version_no']:010d}.json",
                        "DATASET_LOCATOR_INVALID")
                locators.setdefault(did,[]).append(row)
                payload=base+f"versions/{row['id']}/{row['payload_sha256']}.json"
                with body(payload) as stream:
                    raw=stream.read(MAX_JSON+1)
                require(len(raw)==row["payload_bytes"] and sha256(raw).hexdigest()==row["payload_sha256"],
                        "DATASET_PAYLOAD_HASH_MISMATCH")
                value=strict_json(raw)
                require(canonical(value)==raw and make_locator(value)==row,"DATASET_PAYLOAD_IDENTITY")
                version(value,did)
        for did,head in heads.items():
            with inv.guard("datasets",did):
                loc=sorted(locators.get(did,[]),key=lambda x:x["version_no"])
                require(len(loc)==head["version_count"] and [x["version_no"] for x in loc]==list(range(1,len(loc)+1)),
                        "DATASET_LOCATOR_SEQUENCE")
                require(head["latest_version_id"]==(loc[-1]["id"] if loc else None)
                        and head["draft_version_id"]==(loc[-1]["id"] if loc and loc[-1]["state"]=="draft" else None),
                        "DATASET_HEAD_POINTER")
    for key in keys("records/audit/"):
        with inv.guard("audit"):
            row=doc1(key)
            ident=identity(key)
            require(row["id"]==ident,"RECORD_ID_MISMATCH")
            inv.record("audit",{"actor":None,"details":{},**row},ident)
    for key in keys("records/legacy_jobs/"):
        with inv.guard("legacy_jobs"):
            row=doc1(key)
            ident=identity(key)
            require(row["id"]==ident,"RECORD_ID_MISMATCH")
            inv.record("legacy_jobs",row,ident)
    store=S3JobBlobStore(backend)
    for key in keys("records/jobs/"):
        with inv.guard("jobs"):
            job=decode(doc1(key))
            jid=identity(key)
            require(str(job.id)==jid,"RECORD_ID_MISMATCH")
            inv.record("jobs",encode(job),jid)
            if inv.require_terminal and job.state not in TERMINAL:
                inv.issue("JOB_NOT_TERMINAL","jobs",jid)
            for kind,ref in (("snapshot",job.snapshot),("artifact",job.artifact)):
                if ref is None:
                    continue
                with inv.guard(kind,jid):
                    stem=f"blobs/jobs/{kind}/{ref.id}/"
                    used.update(keys(stem))
                    path=snapshot_path(jid,ref.sha256) if kind=="snapshot" else artifact_path(jid,ref.sha256)
                    from app.domain.jobs import JobError
                    try:
                        with store.open_verified(kind,ref) as stream:
                            inv.binary(path,stream,getattr(ref,"byte_size",None),ref.sha256)
                    except JobError as exc:
                        raise BackupError("JOB_BLOB_INVALID") from exc
    for key in sorted(set(initial)-used):
        if key.startswith(("blobs/","datasets-v2/")):
            inv.issue("ORPHAN_PHYSICAL_OBJECT","binary",None,"warning")
        elif key.startswith("system/probes/"):
            inv.issue("STALE_PROBE","storage",None,"warning")
        else:
            inv.issue("UNKNOWN_PHYSICAL_OBJECT")
    if listing()!=initial:
        inv.inconclusive=True
        inv.issue("SOURCE_CHANGED")
