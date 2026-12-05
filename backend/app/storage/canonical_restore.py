"""Canonical restore: explicit offline target, no implicit switch or deletion."""
from pathlib import Path
from hashlib import sha256
from datetime import datetime

from app.storage.canonical_backup import (
    BackupError, verify_backup, load_records, require, canonical, hash_stream,
    blob_path, preview_path, snapshot_path, artifact_path,
)
from app.jobs.records import decode
from app.domain.jobs import TERMINAL
from app.jobs.blobs import CHUNK as JOB_CHUNK, check_manifest

# SQL actor is NOT NULL in schema 0009. This reserved internal value encodes
# an absent S3 actor without fabricating a real historical actor.
ABSENT_ACTOR = "idm:canonical:absent-actor:v1"


class Package:
    def __init__(self, root, checkpoint=lambda: None):
        self.root=Path(root)
        self.checkpoint=checkpoint
        self.manifest=verify_backup(self.root,checkpoint=checkpoint)
        self.entries={e["path"]:e for e in self.manifest["files"]}
        self.records=load_records(self.root,self.manifest["files"])
        self.digest=sha256(canonical(self.manifest)).hexdigest()
        # Bind the loaded record set to the already verified manifest.
        from app.storage.canonical_backup import record_path
        for kind, rows in self.records.items():
            for identity,row in rows.items():
                raw=canonical(row)
                entry=self.entries[record_path(kind,identity)]
                require(len(raw)==entry["byte_size"] and sha256(raw).hexdigest()==entry["sha256"],
                        "PACKAGE_CHANGED")
        for row in self.records["jobs"].values():
            require(decode(row).state in TERMINAL,"JOB_NOT_TERMINAL")
        for row in self.records["audit"].values():
            require(row["actor"]!=ABSENT_ACTOR,"RESERVED_AUDIT_ACTOR")

    def file(self,path):
        return self.root/path

    def bytes(self,path,limit):
        entry=self.entries[path]
        require(entry["byte_size"]<=limit,"RESTORE_BINARY_LIMIT")
        with self.file(path).open("rb") as f:
            raw=f.read(entry["byte_size"]+1)
        require(len(raw)==entry["byte_size"] and sha256(raw).hexdigest()==entry["sha256"],
                "PACKAGE_CHANGED")
        return raw

    def job_blobs(self):
        seen={}
        for jid,row in sorted(self.records["jobs"].items()):
            job=decode(row)
            for kind,ref in (("snapshot",job.snapshot),("artifact",job.artifact)):
                if ref is None:
                    continue
                path=snapshot_path(jid,ref.sha256) if kind=="snapshot" else artifact_path(jid,ref.sha256)
                size=self.entries[path]["byte_size"]
                doc={"schema_version":1,"id":str(ref.id),"kind":kind,"byte_size":size,
                     "sha256":ref.sha256,"chunks":(size+JOB_CHUNK-1)//JOB_CHUNK}
                check_manifest(doc,kind,ref)
                if str(ref.id) in seen:
                    require(seen[str(ref.id)]==doc,"JOB_BLOB_ID_COLLISION")
                    continue
                seen[str(ref.id)]=doc
                yield doc,path

    def recheck(self):
        require(verify_backup(self.root,checkpoint=self.checkpoint)==self.manifest,"PACKAGE_CHANGED")


def preflight(package,provider):
    r=package.records
    require(provider in ("sqlite","postgresql","s3"),"UNSUPPORTED_RESTORE_TARGET")
    if provider in ("sqlite","postgresql"):
        # SQL 0009 physically removes these records. Never silently discard
        # S3 history or overload an unrelated field to make a hash match.
        require(not any(x["tombstone"] for x in r["domains"].values()),"SQL_TOMBSTONE_UNSUPPORTED")
        require(not any(not x["active"] for x in r["project_assets"].values()),"SQL_INACTIVE_LINK_UNSUPPORTED")
        require(all(x["facts"]["byte_size"]<=512*1024*1024 for x in r["assets"].values()),"RESTORE_BINARY_LIMIT")
    else:
        require(not r["legacy_jobs"],"S3_LEGACY_JOB_UNSUPPORTED")
        require(all(x["deleted_at"] is None for x in r["assets"].values()),"S3_DELETED_ASSET_UNSUPPORTED")
        require(all(x["facts"]["byte_size"]<=512*1024*1024 for x in r["assets"].values()),"RESTORE_BINARY_LIMIT")
    # Materialize only the bounded descriptors, not the bytes.
    tuple(package.job_blobs())
    return {"status":"pass","provider":provider,"package_sha256":package.digest,
            "graph_sha256":package.manifest["graph_sha256"],"counts":package.manifest["counts"]}


def assert_graph(package,inventory):
    report=inventory.report()
    require(report["status"]=="pass" and not report["issues"],"TARGET_INTEGRITY_FAILED")
    require(inventory.files==package.entries and report["source_sha256"]==package.manifest["graph_sha256"],
            "TARGET_GRAPH_MISMATCH")


def restore_backup(backend,root,*,offline_confirmed=False,resume=False,dry_run=False,
                   checkpoint=lambda: None):
    require(offline_confirmed is True,"OFFLINE_CONFIRMATION_REQUIRED")
    pkg=Package(root,checkpoint)
    provider=backend.engine.dialect.name if hasattr(backend,"engine") else "s3"
    if provider=="sqlite":
        from sqlalchemy.engine import make_url
        db=make_url(backend.database_url).database
        require(db not in (None,":memory:") and Path(db).is_file(),"SQLITE_TARGET_NOT_INITIALIZED")
    result=preflight(pkg,provider)
    if provider=="s3":
        from app.storage.s3.restore import restore_s3
        mode=restore_s3(backend,pkg,resume=resume,dry_run=dry_run)
    else:
        from app.storage.sql.restore import restore_sql
        mode=restore_sql(backend,pkg,resume=resume,dry_run=dry_run)
    return {**result,"mode":mode,"activated":False}

def distinct(source,target):
    """Conservative identity check; aliases cannot authorize shared writes."""
    from sqlalchemy.engine import make_url
    if hasattr(source,"engine") and hasattr(target,"engine"):
        a,b=make_url(source.database_url),make_url(target.database_url)
        if a.get_backend_name()==b.get_backend_name()=="sqlite":
            require(not Path(a.database).samefile(Path(b.database)),"SAME_STORAGE")
        elif a.get_backend_name()==b.get_backend_name()=="postgresql":
            # Require different databases, even if host aliases differ.
            require(a.database!=b.database,"SAME_OR_AMBIGUOUS_STORAGE")
    elif not hasattr(source,"engine") and not hasattr(target,"engine"):
        if source.bucket==target.bucket:
            a,b=source.prefix.rstrip("/")+"/",target.prefix.rstrip("/")+"/"
            require(not (a.startswith(b) or b.startswith(a)),"OVERLAPPING_STORAGE")


def migrate(source,target,output,*,offline_confirmed=False,checkpoint=lambda: None):
    """Keep the canonical package and never switch or delete either storage."""
    from app.storage.maintenance import export_backup, scan, stable
    require(offline_confirmed is True,"OFFLINE_CONFIRMATION_REQUIRED")
    distinct(source,target)
    before=scan(source,checkpoint=checkpoint).report()
    require(before["status"]=="pass","SOURCE_INTEGRITY_FAILED")
    manifest,report=export_backup(source,output,offline_confirmed=True,checkpoint=checkpoint)
    require(stable(before,report),"SOURCE_CHANGED")
    result=restore_backup(target,output,offline_confirmed=True,checkpoint=checkpoint)
    require(stable(before,scan(source,checkpoint=checkpoint).report()),"SOURCE_CHANGED")
    return {**result,"source_sha256":manifest["graph_sha256"]}
