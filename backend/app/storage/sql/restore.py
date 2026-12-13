"""SQL restore into an existing, initialized, empty offline database.

All business data and the in-transaction full graph verification are atomic.
No normal CRUD calls, no generated business IDs, no source writes.
"""
from datetime import datetime
from hashlib import sha256
from uuid import uuid4
from sqlalchemy import inspect, select, func, insert
from app.storage.sql import models as m
from app.storage.sql.inventory import scan_sql
from app.storage.inventory import Inventory
from app.storage.canonical_backup import require, CHUNK, blob_path, preview_path
from app.storage.canonical_restore import assert_graph
from app.storage.sql.job_repository import values
from app.jobs.records import decode
from app.jobs.blobs import CHUNK as JOB_CHUNK
from app.domain.catalog import normalize_search


def typed(table,row):
    from sqlalchemy import DateTime
    return {k:datetime.fromisoformat(v) if v is not None and isinstance(table.c[k].type,DateTime) else v
            for k,v in row.items() if k in table.c}


def write_rows(conn,pkg):
    r=pkg.records
    def add(table,row):
        pkg.checkpoint()
        conn.execute(insert(table).values(**typed(table,row)))
    # Topological order, without recursive depth limits.
    for row in r["domains"].values():
        if row["tombstone"]:
            add(m.catalog_history,{"kind":"domains","identity":row["id"],"document":row})
    pending={k:v for k,v in r["domains"].items() if not v["tombstone"]}
    done=set()
    while pending:
        ready=[k for k,v in pending.items() if v["parent_id"] is None or v["parent_id"] in done]
        require(ready,"DOMAIN_CYCLE")
        for k in sorted(ready):
            row=pending.pop(k)
            add(m.domains,{**row,"name_search":normalize_search(row["name"])})
            done.add(k)
    for kind in ("projects","classes"):
        for row in r[kind].values():
            add(m.metadata.tables[kind],{**row,"name_search":normalize_search(row["name"])})
    for row in r["assets"].values():
        aid=row["id"]
        facts=row["facts"]
        add(m.assets,{**row,**facts,"filename_search":normalize_search(facts["original_filename"]),
            "image_metadata":{"frame_count":facts["frame_count"],"source_mode":facts["source_mode"],
                              "user_description":row["user_metadata"]["description"],
                              "user_revision":row["user_metadata"]["revision"]}})
        path=blob_path(facts["sha256"])
        if conn.dialect.name=="sqlite":
            conn.execute(insert(m.asset_blobs).values(asset_id=aid,sha256=facts["sha256"],
                         data=func.zeroblob(facts["byte_size"])))
            rowid=conn.exec_driver_sql("SELECT rowid FROM asset_blobs WHERE asset_id=?",(aid,)).scalar_one()
            h,n=sha256(),0
            with pkg.file(path).open("rb") as source, conn.connection.driver_connection.blobopen(
                    "asset_blobs","data",rowid,readonly=False) as blob:
                while block:=source.read(CHUNK):
                    pkg.checkpoint()
                    n+=len(block)
                    require(n<=facts["byte_size"],"PACKAGE_CHANGED")
                    h.update(block)
                    blob.write(block)
            require(n==facts["byte_size"] and h.hexdigest()==facts["sha256"],"PACKAGE_CHANGED")
        else:
            # PostgreSQL BYTEA follows the existing Asset writer: one bounded
            # parameter. Not a claim of constant RSS for the 512MiB cap.
            add(m.asset_blobs,{"asset_id":aid,"sha256":facts["sha256"],
                               "data":pkg.bytes(path,512*1024*1024)})
        add(m.asset_previews,{**row["preview"],"id":str(uuid4()),"asset_id":aid,
                             "data":pkg.bytes(preview_path(aid),16*1024*1024)})
    for row in r["project_assets"].values():
        if not row["active"]:
            add(m.catalog_history,{"kind":"project_assets","identity":row["project_id"]+"_"+row["asset_id"],"document":row})
            continue
        add(m.project_assets,{**row,"display_name_search":normalize_search(row["display_name"])
                              if row["display_name"] else None})
    for row in r["annotation_sets"].values():
        add(m.annotation_sets,row)
    for row in sorted(r["annotation_revisions"].values(),key=lambda x:(x["set_id"],x["revision_no"])):
        add(m.annotation_revisions,row)
        for label in row["image_labels"]:
            add(m.image_labels,{**label,"id":str(uuid4()),"revision_id":row["id"]})
        for obj in row["objects"]:
            add(m.object_annotations,{**obj["geometry"],"id":str(uuid4()),"object_key":obj["id"],
                "class_id":obj["class_id"],"kind":obj["kind"],"revision_id":row["id"],"attributes":{}})
    for row in r["datasets"].values():
        add(m.datasets,{**row,"name_search":normalize_search(row["name"])})
    for kind in ("dataset_versions","dataset_items"):
        for row in r[kind].values():
            add(m.metadata.tables[kind],row)
    for doc,path in pkg.job_blobs():
        add(m.job_blobs,{"id":doc["id"],"document":doc})
        n,h=0,sha256()
        with pkg.file(path).open("rb") as source:
            for part in range(doc["chunks"]):
                block=source.read(JOB_CHUNK)
                require(len(block)==min(JOB_CHUNK,doc["byte_size"]-n),"PACKAGE_CHANGED")
                n+=len(block)
                h.update(block)
                add(m.job_blob_chunks,{"blob_id":doc["id"],"part":part,"data":block})
            require(not source.read(1) and n==doc["byte_size"] and h.hexdigest()==doc["sha256"],
                    "PACKAGE_CHANGED")
    for row in r["jobs"].values():
        pkg.checkpoint()
        conn.execute(insert(m.jobs).values(**values(decode(row))))
    for row in r["legacy_jobs"].values():
        add(m.jobs,row)
    for row in r["audit"].values():
        add(m.audit_events,row)


def restore_sql(backend,pkg,*,resume,dry_run):
    with backend.engine.connect() as conn:
        if conn.dialect.name=="sqlite":
            conn.exec_driver_sql("BEGIN IMMEDIATE" if not dry_run else "BEGIN")
        else:
            conn.begin()
        try:
            require(set(inspect(conn).get_table_names())==set(m.metadata.tables)|{"schema_migrations"},
                    "TARGET_SCHEMA_INVALID")
            require(conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalars().all()
                    ==["0010_history_compat"],"TARGET_SCHEMA_INVALID")
            if conn.dialect.name=="postgresql" and not dry_run:
                # Names are fixed schema constants, never user input.
                conn.exec_driver_sql("LOCK TABLE "+", ".join(
                    conn.dialect.identifier_preparer.quote(x) for x in sorted(m.metadata.tables))
                    +" IN ACCESS EXCLUSIVE MODE")
            counts={name:conn.scalar(select(func.count()).select_from(table))
                    for name,table in m.metadata.tables.items()}
            if any(counts.values()):
                require(resume,"TARGET_NOT_EMPTY")
                require(not counts[m.probe_records.name] and not counts[m.probe_blobs.name],"TARGET_NOT_EMPTY")
                inv=Inventory(checkpoint=pkg.checkpoint)
                scan_sql(backend,inv,connection=conn)
                assert_graph(pkg,inv)
                pkg.recheck()
                conn.rollback()
                return "already_restored"
            if dry_run:
                conn.rollback()
                return "dry_run"
            write_rows(conn,pkg)
            inv=Inventory(checkpoint=pkg.checkpoint)
            scan_sql(backend,inv,connection=conn)
            assert_graph(pkg,inv)
            pkg.recheck()
            conn.commit()
            return "restored"
        except BaseException:
            conn.rollback()
            raise
