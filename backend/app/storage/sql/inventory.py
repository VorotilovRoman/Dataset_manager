"""Offline SQL inventory. No initialize(), migrations, or recovery writes."""
from contextlib import contextmanager, nullcontext
from sqlalchemy import select, func, inspect

from app.storage.sql import models as m
from hashlib import sha256
from app.storage.canonical_backup import canonical
from app.storage.canonical_backup import (
    CHUNK, BackupError, require, blob_path, preview_path, snapshot_path, artifact_path, uuid_text,
)
from app.storage.inventory import PartsReader
from app.jobs.records import encode
from app.jobs.blobs import check_manifest, CHUNK as JOB_CHUNK


@contextmanager
def consistent_connection(engine):
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            conn.exec_driver_sql("PRAGMA query_only=ON")
            conn.commit()
            try:
                conn.exec_driver_sql("BEGIN")
                yield conn
            finally:
                conn.rollback()
                conn.exec_driver_sql("PRAGMA query_only=OFF")
                conn.commit()
        elif engine.dialect.name == "postgresql":
            with conn.begin():
                conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                yield conn
        else:
            raise BackupError("UNSUPPORTED_SQL_DIALECT")


def rows(conn,table,*where,columns=None):
    stmt = select(*(columns if columns is not None else list(table.c))).where(*where)
    yield from conn.execute(stmt.execution_options(yield_per=100)).mappings()


def binary_reader(conn,table,column,where):
    size = conn.scalar(select(func.length(column)).where(*where))
    require(type(size) is int and size > 0,"MISSING_BINARY")
    def parts():
        for offset in range(0,size,CHUNK):
            block = conn.scalar(select(func.substr(column,offset+1,min(CHUNK,size-offset))).where(*where))
            require(isinstance(block,bytes) and len(block)==min(CHUNK,size-offset),"BINARY_SIZE_MISMATCH")
            yield block
    return size,PartsReader(parts())


def scan_sql(backend,inv,*,connection=None):
    from app.storage.sql.job_repository import from_row
    from app.domain.jobs import TERMINAL
    from app.domain.assets import ImageFacts
    from app.domain.catalog import normalize_search
    from dataclasses import asdict
    with (consistent_connection(backend.engine) if connection is None else nullcontext(connection)) as conn:
        head = conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalars().all()
        require(head==["0010_history_compat"],"UNSUPPORTED_SCHEMA")
        actual = set(inspect(conn).get_table_names())
        require(actual==set(m.metadata.tables)|{"schema_migrations"},"UNKNOWN_SQL_TABLE")
        table_counts = {t.name:conn.scalar(select(func.count()).select_from(t)) for t in m.metadata.tables.values()}
        inv.physical_count = sum(table_counts.values())
        inv.physical_sha256 = sha256(canonical(table_counts)).hexdigest()
        # SQL FK constraints may have been bypassed by an external writer.
        for t in m.metadata.tables.values():
            for fk in t.foreign_keys:
                col, dest = fk.parent, fk.column
                target = dest.table.alias()
                n = conn.scalar(select(func.count()).select_from(t.outerjoin(target,col==target.c[dest.name]))
                                .where(col.is_not(None),target.c[dest.name].is_(None)))
                if n:
                    inv.issue("SQL_FOREIGN_KEY",t.name)
        for kind in ("domains","projects","classes","annotation_sets","datasets","dataset_versions","dataset_items"):
            table=m.metadata.tables[kind]
            for row in rows(conn,table):
                with inv.guard(kind,row.get("id")):
                    data=dict(row)
                    if "name_search" in data and data["name_search"]!=normalize_search(data["name"]):
                        inv.issue("SEARCH_INDEX_MISMATCH",kind,row.get("id"))
                    if kind=="domains":
                        data["tombstone"]=False
                    inv.record(kind,data)
        for row in rows(conn,m.project_assets):
            with inv.guard("project_assets"):
                expected=normalize_search(row["display_name"]) if row["display_name"] else None
                if row["display_name_search"]!=expected:
                    inv.issue("SEARCH_INDEX_MISMATCH","project_assets")
                inv.record("project_assets",{**row,"active":True})
        for row in rows(conn,m.catalog_history):
            with inv.guard("catalog_history"):
                kind,identity,doc=row["kind"],row["identity"],row["document"]
                require(isinstance(doc,dict),"INVALID_HISTORY_RECORD")
                require((kind=="domains" and doc.get("tombstone") is True) or
                        (kind=="project_assets" and doc.get("active") is False),"INVALID_HISTORY_RECORD")
                inv.record(kind,doc,identity)
        for row in rows(conn,m.assets):
            aid=row["id"]
            with inv.guard("assets",aid):
                uuid_text(aid)
                if row["filename_search"]!=normalize_search(row["original_filename"]):
                    inv.issue("SEARCH_INDEX_MISMATCH","assets",aid)
                meta=row["image_metadata"]
                require(isinstance(meta,dict) and not set(meta)-{"frame_count","source_mode","user_description","user_revision"},
                        "UNKNOWN_ASSET_METADATA")
                facts=ImageFacts(**{k:row[k] for k in ("original_filename","sha256","byte_size","mime_type","width","height","channels","bit_depth")},
                                 frame_count=meta.get("frame_count",1),source_mode=meta.get("source_mode",""))
                original=m.asset_blobs
                with inv.guard("original",aid):
                    criteria=(original.c.asset_id==aid,)
                    checksum=conn.scalar(select(original.c.sha256).where(*criteria))
                    require(checksum==facts.sha256,"ORIGINAL_DESCRIPTOR_MISMATCH")
                    size,source=binary_reader(conn,original,original.c.data,criteria)
                    require(size==facts.byte_size,"BINARY_SIZE_MISMATCH")
                    inv.binary(blob_path(facts.sha256),source,size,facts.sha256)
                p=m.asset_previews
                previews=list(rows(conn,p,p.c.asset_id==aid,columns=[p.c.id,p.c.variant,p.c.mime_type,p.c.width,p.c.height]))
                require(len(previews)==1 and previews[0]["variant"]=="thumb","MISSING_OR_EXTRA_PREVIEW")
                preview={k:previews[0][k] for k in ("variant","mime_type","width","height")}
                with inv.guard("preview",aid):
                    size,source=binary_reader(conn,p,p.c.data,(p.c.id==previews[0]["id"],))
                    require(size<=16*CHUNK,"PREVIEW_LIMIT")
                    preview=inv.preview(preview_path(aid),source,preview)
                inv.record("assets",{"id":aid,"facts":asdict(facts),"created_at":row["created_at"],
                    "deleted_at":row["deleted_at"],"preview":preview,
                    "user_metadata":{"description":meta.get("user_description"),"revision":meta.get("user_revision",1)}})
        for row in rows(conn,m.annotation_revisions):
            rid=row["id"]
            with inv.guard("annotation_revisions",rid):
                labels=[{"class_id":x["class_id"]} for x in rows(conn,m.image_labels,m.image_labels.c.revision_id==rid)]
                objects=[]
                for o in rows(conn,m.object_annotations,m.object_annotations.c.revision_id==rid):
                    require(o["object_key"] is not None and o["attributes"]=={},"UNSUPPORTED_ANNOTATION_FIELDS")
                    objects.append({"id":o["object_key"],"class_id":o["class_id"],"kind":o["kind"],
                                    "geometry":{k:o[k] for k in ("x","y","width","height")}})
                inv.record("annotation_revisions",{**row,"image_labels":sorted(labels,key=lambda x:x["class_id"]),
                           "objects":sorted(objects,key=lambda x:x["id"])})
        for row in rows(conn,m.audit_events):
            with inv.guard("audit",row["id"]):
                inv.record("audit",row)
        used=set()
        for row in conn.execute(select(m.jobs).execution_options(yield_per=100)):
            jid=row.id
            with inv.guard("jobs",jid):
                if row.job_document is None:
                    require(row.job_revision is None and row.job_key_sha256 is None,"INVALID_LEGACY_JOB")
                    require(row.result_ref is None,"LEGACY_RESULT_UNSUPPORTED")
                    inv.record("legacy_jobs",row._mapping)
                    continue
                try:
                    job=from_row(row)
                except Exception as exc:
                    raise BackupError("JOB_PROJECTION_MISMATCH") from exc
                inv.record("jobs",encode(job))
                if inv.require_terminal and job.state not in TERMINAL:
                    inv.issue("JOB_NOT_TERMINAL","jobs",jid)
                for kind,ref in (("snapshot",job.snapshot),("artifact",job.artifact)):
                    if ref is None:
                        continue
                    bid=str(ref.id)
                    used.add(bid)
                    with inv.guard(kind,jid):
                        doc=conn.scalar(select(m.job_blobs.c.document).where(m.job_blobs.c.id==bid))
                        try:
                            size=check_manifest(doc,kind,ref)
                        except Exception as exc:
                            raise BackupError("JOB_BLOB_MANIFEST_INVALID") from exc
                        t=m.job_blob_chunks
                        require(conn.scalar(select(func.count()).select_from(t).where(t.c.blob_id==bid))==doc["chunks"],
                                "JOB_BLOB_CHUNK_COUNT")
                        def parts():
                            for index in range(doc["chunks"]):
                                criteria=(t.c.blob_id==bid,t.c.part==index)
                                n=conn.scalar(select(func.length(t.c.data)).where(*criteria))
                                require(n==min(JOB_CHUNK,size-index*JOB_CHUNK),"JOB_BLOB_CHUNK_SIZE")
                                yield conn.scalar(select(t.c.data).where(*criteria))
                        path=snapshot_path(jid,ref.sha256) if kind=="snapshot" else artifact_path(jid,ref.sha256)
                        inv.binary(path,PartsReader(parts()),size,ref.sha256)
        for row in rows(conn,m.job_blobs,columns=[m.job_blobs.c.id]):
            if row["id"] not in used:
                inv.issue("ORPHAN_JOB_BLOB","job_blob",row["id"],"warning")
