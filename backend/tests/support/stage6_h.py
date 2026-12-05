"""Stage6-H cross-provider tests; packages contain only synthetic fixtures."""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
from uuid import uuid4, UUID
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.main import create_app
from app.storage.canonical_backup import BackupError, canonical, verify_backup, load_records, graph_hash, counts, record_path
from app.storage.canonical_restore import restore_backup, Package
from app.storage.maintenance import export_backup, scan
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from tests.support.stage6_yolo_export import exercise_export

API="/api/v1"


def transfer_dir(default=None):
    value=os.getenv("IDM_STAGE6_H_TRANSFER_DIR")
    if value is None:
        if default is None:
            pytest.skip("Stage6-H cross-provider transfer requires consolidated gate")
        return default
    root=Path(value)
    assert root.is_dir() and root.name.startswith("idm-stage6-h-transfer-")
    return root


def sqlite_settings(path):
    return Settings(_env_file=None,storage_mode="sql",auto_migrate=True,
                    database_url=f"sqlite:///{path}",api_token="test-token-change-me-123")


@contextmanager
def fresh_sqlite(path):
    settings=sqlite_settings(path)
    storage=SQLBackend(settings)
    try:
        storage.initialize()
        yield settings,storage
    finally:
        storage.close()


@contextmanager
def fresh_pg(source):
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    url=make_url(source.database_url)
    assert url.host in ("127.0.0.1","localhost") and url.database=="idm_stage1_ci" and url.username=="idm_ci"
    schema="idm_stage2_"+uuid4().hex
    admin=create_engine(url)
    with admin.begin() as conn:
        conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    scoped=url.update_query_dict({"options":f"-csearch_path={schema}"})
    settings=Settings(_env_file=None,storage_mode="sql",auto_migrate=True,
                      database_url=scoped.render_as_string(hide_password=False),
                      api_token="test-only-stage2-catalog-token")
    storage=SQLBackend(settings)
    try:
        storage.initialize()
        yield settings,storage
    finally:
        storage.close()
        try:
            with admin.begin() as conn:
                conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        finally:
            admin.dispose()


def s3_target(settings):
    return settings.model_copy(update={"s3_prefix":"idm/stage3/"+uuid4().hex})


def auth(settings):
    return {"Authorization":"Bearer "+settings.api_token.get_secret_value()}


def seed(settings,tmp,*,large=False):
    exercise_export(settings)
    with TestClient(create_app(settings)) as client:
        headers=auth(settings)
        root=client.post(API+"/domains",headers=headers,json={"name":"Restore domain","slug":"restore-"+uuid4().hex})
        assert root.status_code==201,root.text
        domain=client.post(API+"/domains",headers=headers,json={"name":"Nested","slug":"nested-"+uuid4().hex,
                    "parent_id":root.json()["id"]})
        assert domain.status_code==201,domain.text
        project=client.post(API+"/projects",headers=headers,json={"name":"Historical corpus","slug":"history-"+uuid4().hex,
                        "domain_id":domain.json()["id"]})
        assert project.status_code==201,project.text
        pid=project.json()["id"]
        image=BytesIO()
        Image.new("L",(16,16),91).save(image,format="PNG")
        response=client.post(f"{API}/projects/{pid}/assets",headers=headers,
                  files={"file":("archived.png",image.getvalue(),"image/png")})
        assert response.status_code==201,response.text
        aid=response.json()["asset"]["id"]
        assert client.patch(f"{API}/assets/{aid}",headers={**headers,"If-Match":'"rev-1"'},
                            json={"description":"Migration history"}).status_code==200
        if large:
            source=tmp/"large.tiff"
            with source.open("wb") as stream:
                Image.new("I;16",(32,32),1234).save(stream,format="TIFF")
                stream.truncate(128*1024*1024)
            with source.open("rb") as stream:
                uploaded=client.post(f"{API}/projects/{pid}/assets",headers=headers,
                         files={"file":("128MiB.tiff",stream,"image/tiff")})
            assert uploaded.status_code==201,uploaded.text
        assert client.delete(f"{API}/projects/{pid}",headers={**headers,"If-Match":project.headers["ETag"]}).status_code==204


def export(storage,root):
    before=scan(storage).report()
    assert before["status"]=="pass",before
    manifest,report=export_backup(storage,root,offline_confirmed=True)
    assert before==report and scan(storage).report()==before
    return manifest


def compare(storage,root):
    doc=verify_backup(root)
    inv=scan(storage)
    assert inv.report()["status"]=="pass",inv.report()
    expected={x["path"]:x for x in doc["files"]}
    changed=sorted(k for k in set(expected)|set(inv.files) if expected.get(k)!=inv.files.get(k))
    assert not changed,changed[:20]
    assert inv.report()["source_sha256"]==doc["graph_sha256"]


def smoke(settings,root):
    doc=verify_backup(root)
    r=load_records(root,doc["files"])
    with TestClient(create_app(settings)) as client:
        headers=auth(settings)
        active=[x for x in r["projects"].values() if x["deleted_at"] is None]
        page=client.get(API+"/projects",headers=headers)
        assert page.status_code==200
        assert {x["id"] for x in page.json()["items"]}=={x["id"] for x in active}
        for row in r["dataset_versions"].values():
            res=client.get(f"{API}/dataset-versions/{row['id']}",headers=headers)
            assert res.status_code==200,res.text
            assert res.json()["revision"]==row["revision"] and res.json()["state"]==row["state"]
        for row in r["annotation_revisions"].values():
            res=client.get(f"{API}/annotation-revisions/{row['id']}",headers=headers)
            assert res.status_code==200,res.text
            assert res.json()["id"]==row["id"]
        regenerated=0
        for row in r["jobs"].values():
            res=client.get(f"{API}/jobs/{row['id']}",headers=headers)
            assert res.status_code==200 and res.json()["state"]==row["state"]
            if row["artifact"]:
                data=client.get(f"{API}/jobs/{row['id']}/download",headers=headers)
                assert data.status_code==200
                assert len(data.content)==row["artifact"]["byte_size"]
                assert sha256(data.content).hexdigest()==row["artifact"]["sha256"]
                if row["kind"]=="yolo_detect_export":
                    from app.storage.canonical_backup import snapshot_path
                    snapshot=json.loads((root/snapshot_path(row["id"],row["snapshot"]["sha256"])).read_bytes())
                    if snapshot["state"]=="published":
                        from app.jobs.yolo_export import capture_export,YoloExport
                        st=client.app.state
                        with capture_export(st.datasets,st.annotations,st.assets,UUID(snapshot["version_id"]),snapshot["policy"]) as stream:
                            assert sha256(stream.read()).hexdigest()==row["snapshot"]["sha256"]
                            stream.seek(0)
                            handler=YoloExport(st.assets)
                            _,plan=handler.prepare(stream)
                        output=BytesIO()
                        handler.run(plan,output,lambda *_:None)
                        assert output.getvalue()==data.content
                        regenerated+=1
        assert regenerated>=1,"No published YOLO regeneration exercised"


def restore(settings,storage,root,label):
    plan=restore_backup(storage,root,offline_confirmed=True,dry_run=True)
    assert plan["mode"]=="dry_run" and not plan["activated"]
    result=restore_backup(storage,root,offline_confirmed=True)
    assert result["mode"]=="restored" and result["graph_sha256"]==verify_backup(root)["graph_sha256"]
    compare(storage,root)
    with pytest.raises(BackupError,match="TARGET_NOT_EMPTY"):
        restore_backup(storage,root,offline_confirmed=True)
    result=restore_backup(storage,root,offline_confirmed=True,resume=True)
    assert result["mode"]=="already_restored"
    smoke(settings,root)
    compare(storage,root)
    print("STAGE6 H TRANSFER PASS "+label+" graph="+result["graph_sha256"],flush=True)


def sql_rollback(storage,root,monkeypatch):
    from app.storage.sql import restore as module
    real=module.write_rows
    def fail(conn,pkg):
        real(conn,pkg)
        raise KeyboardInterrupt()
    with monkeypatch.context() as p:
        p.setattr(module,"write_rows",fail)
        with pytest.raises(KeyboardInterrupt):
            restore_backup(storage,root,offline_confirmed=True)
    inv=scan(storage)
    assert inv.report()["status"]=="pass" and inv.physical_count==0,inv.report()
    print("STAGE6 H SQL ROLLBACK PASS - all rows and bytes absent after actual inserts",flush=True)


def s3_resume(settings,storage,root,monkeypatch):
    from app.storage.s3.restore import INTENT, keys
    real=storage.client.put_object
    fired=[]
    def fail(**kwargs):
        result=real(**kwargs)
        if "/records/projects/" in kwargs["Key"] and not fired:
            fired.append(1)
            raise OSError("simulated lost response after actual S3 PUT")
        return result
    with monkeypatch.context() as p:
        p.setattr(storage.client,"put_object",fail)
        with pytest.raises(OSError):
            restore_backup(storage,root,offline_confirmed=True)
    assert fired and INTENT in keys(storage)
    assert scan(storage).report()["status"]=="fail"
    with pytest.raises(RuntimeError,match="restore pending"):
        storage.initialize()
    with pytest.raises(BackupError,match="RESTORE_PENDING"):
        restore_backup(storage,root,offline_confirmed=True)
    # A foreign staged key refuses resume without any additional writes.
    key=storage._key("foreign.bin")
    real(Bucket=storage.bucket,Key=key,Body=b"foreign")
    before=keys(storage)
    try:
        with pytest.raises(BackupError,match="TARGET_OBJECT_COLLISION"):
            restore_backup(storage,root,offline_confirmed=True,resume=True)
        assert keys(storage)==before
    finally:
        storage.client.delete_object(Bucket=storage.bucket,Key=key)
    real_delete=storage.client.delete_object
    def lost_delete(**kwargs):
        response=real_delete(**kwargs)
        if kwargs["Key"]==storage._key(INTENT):
            raise OSError("simulated lost final delete response")
        return response
    with monkeypatch.context() as p:
        p.setattr(storage.client,"delete_object",lost_delete)
        with pytest.raises(OSError):
            restore_backup(storage,root,offline_confirmed=True,resume=True)
    assert INTENT not in keys(storage)
    result=restore_backup(storage,root,offline_confirmed=True,resume=True)
    assert result["mode"]=="already_restored"
    compare(storage,root)
    smoke(settings,root)
    compare(storage,root)
    print("STAGE6 H S3 RESUME PASS - lost PUT and final delete responses, startup blocked, collision refused, exact resume",flush=True)


def graph_negatives(root,target):
    # Re-seal the manifest to exercise logical validation, not merely hashes.
    manifest=verify_backup(root)
    original_manifest=(root/"manifest.json").read_bytes()
    original_marker=(root/"complete.json").read_bytes()
    def seal(doc):
        raw=canonical(doc)
        (root/"manifest.json").write_bytes(raw)
        (root/"complete.json").write_bytes(canonical({"manifest_sha256":sha256(raw).hexdigest()}))
    try:
        seal({**manifest,"version":999})
        with pytest.raises(BackupError,match="UNSUPPORTED_FORMAT"):
            restore_backup(target,root,offline_confirmed=True)
    finally:
        (root/"manifest.json").write_bytes(original_manifest)
        (root/"complete.json").write_bytes(original_marker)
    records=load_records(root,manifest["files"])
    project=next(iter(records["projects"].values()))
    version=next(x for x in records["dataset_versions"].values() if x["state"]=="published")
    link_id,link=next(iter(records["project_assets"].items()))
    mutations=[("projects",project["id"],{**project,"domain_id":str(uuid4())},"GRAPH_INVALID"),
               ("dataset_versions",version["id"],{**version,"publication":{**version["publication"],"content_sha256":"0"*64}},"GRAPH_INVALID"),
               ("project_assets",link_id,{**link,"active":False},"SQL_INACTIVE_LINK_UNSUPPORTED")]
    for kind,identity,row,code in mutations:
        path=record_path(kind,identity)
        f=root/path
        raw=f.read_bytes()
        try:
            changed=canonical(row)
            f.write_bytes(changed)
            entries=[{**e,"byte_size":len(changed),"sha256":sha256(changed).hexdigest()} if e["path"]==path else e
                     for e in manifest["files"]]
            seal({**manifest,"files":entries,"counts":counts(entries),"graph_sha256":graph_hash(entries)})
            with pytest.raises(BackupError,match=code):
                restore_backup(target,root,offline_confirmed=True)
        finally:
            f.write_bytes(raw)
            (root/"manifest.json").write_bytes(original_manifest)
            (root/"complete.json").write_bytes(original_marker)
    assert scan(target).physical_count==0
    print("STAGE6 F-G-H CORRUPT PACKAGE PASS - unknown format, resealed dangling FK and publication digest, unrepresentable inactive membership",flush=True)


def source_corruption(storage,root):
    from app.storage.maintenance import integrity
    def check(code):
        report=integrity(storage)
        assert report["status"]=="fail" and code in {x["code"] for x in report["issues"]},report
    if hasattr(storage,"engine"):
        from sqlalchemy import select,update
        from app.storage.sql import models as m
        with storage.engine.begin() as conn:
            old=conn.execute(select(m.projects).limit(1)).mappings().one()
            conn.execute(update(m.projects).where(m.projects.c.id==old["id"]).values(
                         name_search="damaged-search",updated_at=old["updated_at"]))
        try:
            check("SEARCH_INDEX_MISMATCH")
        finally:
            with storage.engine.begin() as conn:
                conn.execute(update(m.projects).where(m.projects.c.id==old["id"]).values(
                             name_search=old["name_search"],updated_at=old["updated_at"]))
        with storage.engine.begin() as conn:
            conn.exec_driver_sql("UPDATE schema_migrations SET version_num='unknown_test'")
        try:
            check("UNSUPPORTED_SCHEMA")
        finally:
            with storage.engine.begin() as conn:
                conn.exec_driver_sql("UPDATE schema_migrations SET version_num='0009_job_blobs'")
    else:
        from app.storage.s3.restore import keys
        key=storage._key(next(k for k in keys(storage) if k.startswith("records/projects/")))
        response=storage.client.get_object(Bucket=storage.bucket,Key=key)
        body=response["Body"]
        try:
            saved=body.read()
        finally:
            body.close()
        def put(raw):
            storage.client.put_object(Bucket=storage.bucket,Key=key,Body=raw)
        try:
            row=json.loads(saved)
            put(canonical({**row,"name_search":"damaged-search"}))
            check("SEARCH_INDEX_MISMATCH")
            put(canonical({**row,"schema_version":999}))
            check("UNSUPPORTED_RECORD_SCHEMA")
            put(b"{broken JSON")
            check("INVALID_JSON")
        finally:
            put(saved)
    compare(storage,root)
    print("STAGE6 F RESIDUAL SOURCE PASS - schema/search/JSON corruption as applicable, exact restoration",flush=True)


def bounded_issues():
    from app.storage.inventory import Inventory
    inv=Inventory()
    for _ in range(10001):
        inv.issue("SYNTHETIC_LIMIT")
    report=inv.report()
    assert report["status"]=="inconclusive" and len(report["issues"])==10000
    assert report["issue_counts"]["error"]==10000
    assert any(x["code"]=="ISSUE_LIMIT" for x in report["issues"])
    print("STAGE6 F ISSUE LIMIT PASS",flush=True)
