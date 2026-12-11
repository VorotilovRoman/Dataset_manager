"""Resumable S3 restore to a fresh, offline prefix. No destructive cleanup.

Durable intent is written before the first target object. Normal backend startup
refuses the prefix until exact verification and explicit final intent removal.
Only byte-identical previously staged objects are reused on an explicit resume.
"""
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from botocore.exceptions import ClientError

from app.storage.canonical_backup import (
    canonical, require, hash_stream, CHUNK, MAX_FILES, MAX_JSON,
    blob_path, preview_path,
)
from app.storage.canonical_restore import assert_graph
from app.storage.inventory import Inventory
from app.storage.s3.inventory import scan_s3
from app.storage.s3.dataset_v2_documents import head_check, make_locator, MAX_PAYLOAD, MAX_METADATA
from app.storage.s3.job_repository import pack, MAX_RECORD
from app.domain.catalog import normalize_search
from app.jobs.blobs import CHUNK as JOB_CHUNK

INTENT="system/restore/intent.json"


class Plan:
    def __init__(self,pkg):
        self.pkg=pkg
        self.files={}

    def put(self,key,size,digest,kind,value):
        require(key not in self.files and len(self.files)<MAX_FILES*4,"RESTORE_OBJECT_LIMIT")
        self.files[key]=(size,digest,kind,value)

    def raw(self,key,data):
        require(len(data)<=MAX_JSON,"RESTORE_DOCUMENT_LIMIT")
        self.put(key,len(data),sha256(data).hexdigest(),"raw",data)

    def doc(self,key,row):
        self.raw(key,canonical(row))

    def binary(self,key,path):
        entry=self.pkg.entries[path]
        self.put(key,entry["byte_size"],entry["sha256"],"file",path)

    def job_parts(self,doc,path):
        base=f"blobs/jobs/{doc['kind']}/{doc['id']}/"
        n,h=0,sha256()
        with self.pkg.file(path).open("rb") as stream:
            for i in range(doc["chunks"]):
                self.pkg.checkpoint()
                block=stream.read(JOB_CHUNK)
                require(len(block)==min(JOB_CHUNK,doc["byte_size"]-n),"PACKAGE_CHANGED")
                self.put(base+f"{i:08d}.bin",len(block),sha256(block).hexdigest(),
                         "part",(path,n))
                n+=len(block);h.update(block)
            require(not stream.read(1) and n==doc["byte_size"] and h.hexdigest()==doc["sha256"],
                    "PACKAGE_CHANGED")
        self.raw(base+"manifest.json",pack(doc,MAX_RECORD))

    @contextmanager
    def source(self,key):
        size,digest,kind,value=self.files[key]
        if kind=="raw":
            yield BytesIO(value)
        elif kind=="file":
            with self.pkg.file(value).open("rb") as stream:
                yield stream
        else:
            path,offset=value
            with self.pkg.file(path).open("rb") as stream:
                stream.seek(offset)
                block=stream.read(size)
            require(len(block)==size and sha256(block).hexdigest()==digest,"PACKAGE_CHANGED")
            yield BytesIO(block)


def build_plan(pkg):
    p=Plan(pkg)
    r=pkg.records
    generation=pkg.manifest["snapshot_id"]
    p.doc("system/schema.json",{"schema_version":1,"storage_mode":"s3","created_at":pkg.manifest["created_at"]})
    p.doc("system/datasets/layout.json",{"schema_version":2,"generation":generation})
    for kind in ("domains","projects","classes"):
        for row in r[kind].values():
            p.doc(f"records/{kind}/{row['id']}.json",
                  {**row,"schema_version":1,"name_search":normalize_search(row["name"])})
    for row in r["assets"].values():
        aid=row["id"]
        p.binary("blobs/assets/"+row["facts"]["sha256"],blob_path(row["facts"]["sha256"]))
        p.binary(f"blobs/previews/{aid}/thumb.webp",preview_path(aid))
        p.doc(f"records/assets/{aid}.json",{**row,"schema_version":1})
    for row in r["project_assets"].values():
        p.doc(f"records/asset_links/{row['project_id']}/{row['asset_id']}.json",{**row,"schema_version":1})
    for row in r["annotation_sets"].values():
        p.doc(f"records/annotation_sets/{row['id']}.json",{**row,"schema_version":1})
    for row in r["annotation_revisions"].values():
        p.doc(f"records/annotation_revisions/{row['id']}.json",
              {**row,"schema_version":1,"created_at":datetime.fromisoformat(row["created_at"]).isoformat(),
               "image_label_count":len(row["image_labels"]),"object_count":len(row["objects"])})
    base=f"datasets-v2/{generation}/"
    versions,items=defaultdict(list),defaultdict(list)
    for row in r["dataset_versions"].values():
        versions[row["dataset_id"]].append(row)
    for row in r["dataset_items"].values():
        items[row["version_id"]].append({k:v for k,v in row.items() if k!="version_id"})
    for row in r["datasets"].values():
        did=row["id"]
        seq=sorted(versions[did],key=lambda x:x["version_no"])
        last=seq[-1] if seq else None
        head={**row,"schema_version":2,"version_count":len(seq),
              "latest_version_id":last["id"] if last else None,
              "draft_version_id":last["id"] if last and last["state"]=="draft" else None}
        head_check(head)
        p.doc(base+f"heads/{did}.json",head)
        for v in seq:
            payload={**v,"items":sorted(items[v["id"]],key=lambda x:x["asset_id"])}
            loc=make_locator(payload)
            p.doc(base+f"version-heads/{did}/{v['version_no']:010d}.json",loc)
            p.doc(base+f"versions/{v['id']}/{loc['payload_sha256']}.json",payload)
    for doc,path in pkg.job_blobs():
        p.job_parts(doc,path)
    for row in r["jobs"].values():
        p.raw(f"records/jobs/{row['id']}.json",pack(row,MAX_RECORD))
    for row in r["legacy_jobs"].values():
        p.doc(f"records/legacy_jobs/{row['id']}.json",{**row,"schema_version":1})
    for row in r["audit"].values():
        p.doc(f"records/audit/{row['id']}.json",{**row,"schema_version":1})
    return p


def keys(backend):
    result=set()
    token=None
    prefix=backend.prefix+"/"
    while True:
        args={"Bucket":backend.bucket,"Prefix":prefix}
        if token:
            args["ContinuationToken"]=token
        page=backend.client.list_objects_v2(**args)
        for obj in page.get("Contents",[]):
            key=obj["Key"]
            require(key.startswith(prefix) and key not in result and len(result)<MAX_FILES*4+1,
                    "RESTORE_OBJECT_LIMIT")
            result.add(key)
        if not page.get("IsTruncated"):
            return {k[len(prefix):] for k in result}
        new=page["NextContinuationToken"]
        require(new and new!=token,"S3_PAGINATION")
        token=new


def read_hash(backend,key,checkpoint):
    response=backend.client.get_object(Bucket=backend.bucket,Key=backend._key(key))
    body=response["Body"]
    try:
        return hash_stream(body,checkpoint=checkpoint)
    finally:
        body.close()


def validate_existing(backend,plan,existing):
    require(existing<=set(plan.files),"TARGET_OBJECT_COLLISION")
    for key in sorted(existing):
        require(read_hash(backend,key,plan.pkg.checkpoint)==plan.files[key][:2],"TARGET_OBJECT_COLLISION")


def write(backend,key,stream,size,kind):
    backend.client.put_object(Bucket=backend.bucket,Key=backend._key(key),Body=stream,
        ContentLength=size,ContentType="application/json" if kind=="raw" else "application/octet-stream",
        IfNoneMatch="*")


def native_validate(backend,generation):
    # No journals may be present; exact key inventory is checked before and
    # after. Rebuild native RAM indexes without running worker recovery.
    from app.storage.s3.catalog_repository import S3CatalogRepository
    from app.storage.s3.asset_repository import S3AssetRepository
    from app.storage.s3.annotation_repository import S3AnnotationRepository
    from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository
    from app.storage.s3.job_repository import S3JobRepository
    catalog=S3CatalogRepository(backend);catalog.initialize()
    assets=S3AssetRepository(backend,catalog);assets.initialize()
    annotations=S3AnnotationRepository(backend,catalog,assets);annotations.initialize()
    assets.bind_annotation_index(annotations)
    datasets=S3DatasetV2Repository(backend,catalog,annotations,generation=generation)
    datasets.initialize()
    jobs=S3JobRepository(backend,catalog);jobs.initialize()


def restore_s3(backend,pkg,*,resume,dry_run):
    plan=build_plan(pkg)
    expected=set(plan.files)
    intent=canonical({"schema_version":1,"package_sha256":pkg.digest,
        "graph_sha256":pkg.manifest["graph_sha256"],"generation":pkg.manifest["snapshot_id"],
        "objects":len(expected)})
    # Require an existing bucket; never implicitly create or delete a bucket.
    backend.client.head_bucket(Bucket=backend.bucket)
    existing=keys(backend)
    pending=INTENT in existing
    if pending:
        require(resume,"RESTORE_PENDING")
        require(read_hash(backend,INTENT,pkg.checkpoint)==(len(intent),sha256(intent).hexdigest()),
                "RESTORE_PACKAGE_MISMATCH")
        existing.remove(INTENT)
        validate_existing(backend,plan,existing)
    elif existing:
        require(resume and existing==expected,"TARGET_NOT_EMPTY")
        validate_existing(backend,plan,existing)
        inv=Inventory(checkpoint=pkg.checkpoint)
        scan_s3(backend,inv)
        assert_graph(pkg,inv)
        pkg.recheck()
        return "already_restored"
    if dry_run:
        return "dry_run"
    if not pending:
        write(backend,INTENT,BytesIO(intent),len(intent),"raw")
    require(read_hash(backend,INTENT,pkg.checkpoint)==(len(intent),sha256(intent).hexdigest()),
            "RESTORE_PACKAGE_MISMATCH")
    for key in plan.files:
        pkg.checkpoint()
        if key in existing:
            continue
        size,digest,kind,_=plan.files[key]
        with plan.source(key) as stream:
            write(backend,key,stream,size,kind)
        require(read_hash(backend,key,pkg.checkpoint)==(size,digest),"TARGET_OBJECT_COLLISION")
    require(keys(backend)==expected|{INTENT},"TARGET_OBJECT_COLLISION")
    validate_existing(backend,plan,expected)
    native_validate(backend,pkg.manifest["snapshot_id"])
    inv=Inventory(checkpoint=pkg.checkpoint)
    scan_s3(backend,inv,restore_intent=intent)
    assert_graph(pkg,inv)
    pkg.recheck()
    require(keys(backend)==expected|{INTENT},"TARGET_OBJECT_COLLISION")
    require(read_hash(backend,INTENT,pkg.checkpoint)==(len(intent),sha256(intent).hexdigest()),
            "RESTORE_PACKAGE_MISMATCH")
    # This is the only deletion, of our own exactly matched intent. Lost
    # acknowledgement is handled by explicit exact-package resume.
    backend.client.delete_object(Bucket=backend.bucket,Key=backend._key(INTENT))
    require(keys(backend)==expected,"RESTORE_PENDING")
    return "restored"
