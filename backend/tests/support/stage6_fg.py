"""Stage6-F/G shared golden gate; only disposable databases/prefixes."""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.storage.canonical_backup import (BackupError, verify_backup, canonical,
    blob_path, record_path, CHUNK, strict_json)
from app.storage.maintenance import integrity, export_backup
from tests.support.stage6_yolo_export import exercise_export
from tests.support.stage6_executor import wait_state

API="/api/v1"


def codes(report):
    return {i["code"] for i in report["issues"]}


def offline(storage):
    report=integrity(storage)
    assert report["status"]=="pass",report
    return report


def malformed_backup(root):
    """Independently re-seal manifest so path/graph checks cannot rely only on SHA."""
    def write_manifest(doc):
        raw=canonical(doc)
        (root/"manifest.json").write_bytes(raw)
        (root/"complete.json").write_bytes(canonical({"manifest_sha256":sha256(raw).hexdigest()}))
    manifest=verify_backup(root)
    for name in ("../escape","C:/outside","records/domains/../../outside.json"):
        altered={**manifest,"files":[*manifest["files"],{"path":name,"type":"record","byte_size":0,"sha256":"0"*64}]}
        write_manifest(altered)
        with pytest.raises(BackupError):
            verify_backup(root)
    write_manifest(manifest)
    extra=root/"unexpected.bin"
    extra.write_bytes(b"x")
    with pytest.raises(BackupError,match="UNEXPECTED_OR_MISSING_ENTRY"):
        verify_backup(root)
    extra.unlink()
    marker=(root/"complete.json").read_bytes()
    (root/"complete.json").unlink()
    with pytest.raises(BackupError,match="INCOMPLETE_BACKUP"):
        verify_backup(root)
    (root/"complete.json").write_bytes(marker)
    entry=next(x for x in manifest["files"] if x["type"]=="original")
    file=root/entry["path"]
    with file.open("r+b") as stream:
        first=stream.read(1)
        stream.seek(0);stream.write(bytes([first[0]^1]))
    with pytest.raises(BackupError,match="FILE_HASH_MISMATCH"):
        verify_backup(root)
    with file.open("r+b") as stream:
        stream.write(first)
    raw=(root/"manifest.json").read_bytes()
    duplicated=b'{"format":"idm-canonical",'+raw[1:]
    (root/"manifest.json").write_bytes(duplicated)
    (root/"complete.json").write_bytes(canonical({"manifest_sha256":sha256(duplicated).hexdigest()}))
    with pytest.raises(BackupError,match="DUPLICATE_JSON_KEY"):
        verify_backup(root)
    write_manifest(manifest)
    # Windows symlink creation may require privileges; do not silently claim it tested.
    link=root/"forbidden-link"
    try:
        link.symlink_to(root/"manifest.json")
    except OSError:
        print("STAGE6 G SYMLINK FIXTURE UNAVAILABLE - OS privilege",flush=True)
    else:
        try:
            with pytest.raises(BackupError,match="LINK_FORBIDDEN"):
                verify_backup(root)
        finally:
            link.unlink()
    assert verify_backup(root)==manifest


def exercise_fg(settings,backend_factory,tmp_path,monkeypatch,*,large):
    exercise_export(settings)
    auth={"Authorization":"Bearer "+settings.api_token.get_secret_value()}
    with TestClient(create_app(settings)) as client:
        # Archived project and original metadata must survive backup despite
        # normal catalog filters. Create a separate domain and project.
        domain=client.post(API+"/domains",headers=auth,json={"name":"Archive domain","slug":"archive-"+uuid4().hex})
        assert domain.status_code==201,domain.text
        project=client.post(API+"/projects",headers=auth,json={"name":"Archived corpus","slug":"archive-"+uuid4().hex,
                            "domain_id":domain.json()["id"]})
        assert project.status_code==201,project.text
        pid=project.json()["id"]
        image=BytesIO()
        Image.new("L",(16,16),91).save(image,format="PNG")
        response=client.post(f"{API}/projects/{pid}/assets",headers=auth,
                  files={"file":("archived.png",image.getvalue(),"image/png")})
        assert response.status_code==201,response.text
        archived_asset=response.json()["asset"]["id"]
        assert client.patch(f"{API}/assets/{archived_asset}",headers={**auth,"If-Match":'"rev-1"'},
                            json={"description":"Retained metadata"}).status_code==200
        assert client.delete(f"{API}/projects/{pid}",headers={**auth,"If-Match":project.headers["ETag"]}).status_code==204
        url=API+"/admin/integrity-check"
        assert client.post(url).status_code==401
        assert client.post(url,headers=auth).status_code==422
        headers={**auth,"Idempotency-Key":"fg-report"}
        created=client.post(url,headers=headers)
        assert created.status_code==202,created.text
        jid=created.json()["id"]
        assert client.post(url,headers=headers).json()["id"]==jid
        wait_state(client.app.state.jobs,UUID(jid),"completed")
        report=client.get(f"{API}/jobs/{jid}/download",headers=auth)
        assert report.status_code==200 and report.headers["content-type"]=="application/json"
        assert report.json()["status"]=="pass",report.text
        page=client.get(f"{API}/jobs/{jid}/issues",headers=auth,params={"limit":1})
        assert page.status_code==200 and page.json()["status"]=="pass"
        if settings.storage_mode=="s3":
            # Deliberate RAM-only damage, then restore the exact original.
            cache=client.app.state.catalog._records["projects"]
            key=next(iter(cache))
            old=cache[key]
            try:
                cache[key]={**old,"name":"RAM-only altered"}
                response=client.post(url,headers={**auth,"Idempotency-Key":"fg-ram"})
                rid=response.json()["id"]
                wait_state(client.app.state.jobs,UUID(rid),"completed")
                bad=client.get(f"{API}/jobs/{rid}/download",headers=auth).json()
                assert bad["status"]=="fail" and "RAM_INDEX_MISMATCH" in codes(bad),bad
            finally:
                cache[key]=old
    storage=backend_factory()
    try:
        before=offline(storage)
        root=tmp_path/"backup-small"
        with pytest.raises(BackupError,match="OFFLINE_CONFIRMATION_REQUIRED"):
            export_backup(storage,root)
        manifest,report=export_backup(storage,root,offline_confirmed=True)
        assert all(before[k]==v for k,v in report.items())
        assert verify_backup(root)==manifest
        assert manifest["graph_sha256"]==before["source_sha256"]
        assert before==offline(storage)
        expected_files={entry["path"]:entry for entry in manifest["files"]}

        def assert_source_unchanged(phase):
            from app.storage.maintenance import scan
            current=scan(storage)
            report=current.report()
            changed=sorted(path for path in set(expected_files)|set(current.files)
                           if expected_files.get(path)!=current.files.get(path))
            # Paths contain only canonical entity IDs or digests, not source secrets.
            assert report["status"]=="pass", (phase,report)
            assert not changed, (phase,changed[:20],len(changed))
            assert report["source_sha256"]==before["source_sha256"], (phase,report["source_sha256"],before["source_sha256"])
        archived=json.loads((root/record_path("assets",archived_asset)).read_bytes())
        assert archived["user_metadata"]=={"description":"Retained metadata","revision":2}
        assert json.loads((root/record_path("projects",pid)).read_bytes())["deleted_at"] is not None
        assert manifest["counts"]["annotation_revisions"]>=5 and manifest["counts"]["dataset_versions"]>=1
        assert manifest["counts"]["artifact"]>=4
        with pytest.raises(BackupError,match="OUTPUT_EXISTS_OR_INVALID"):
            export_backup(storage,root,offline_confirmed=True)
        malformed_backup(root)
        # Inject a damaged source original (not the backup). Restore exact bytes.
        entry=next(x for x in manifest["files"] if x["type"]=="original")
        checksum=entry["sha256"]
        original=(root/entry["path"]).read_bytes()
        damaged=bytes([original[0]^1])+original[1:]
        if settings.storage_mode=="sql":
            from sqlalchemy import select,update
            from app.storage.sql import models as m
            with storage.engine.begin() as conn:
                aid=conn.scalar(select(m.assets.c.id).where(m.assets.c.sha256==checksum))
                conn.execute(update(m.asset_blobs).where(m.asset_blobs.c.asset_id==aid).values(data=damaged))
            try:
                bad=integrity(storage)
                assert bad["status"]=="fail" and "BINARY_HASH_MISMATCH" in codes(bad),bad
                with pytest.raises(BackupError,match="SOURCE_INTEGRITY_FAILED"):
                    export_backup(storage,tmp_path/"bad-backup",offline_confirmed=True)
            finally:
                with storage.engine.begin() as conn:
                    conn.execute(update(m.asset_blobs).where(m.asset_blobs.c.asset_id==aid).values(data=original))
        else:
            key=storage.prefix+"/blobs/assets/"+checksum
            sdk,bucket=storage.client,storage.bucket
            def put(k,data):
                sdk.put_object(Bucket=bucket,Key=k,Body=data)
            try:
                put(key,damaged)
                bad=integrity(storage)
                assert bad["status"]=="fail" and "BINARY_HASH_MISMATCH" in codes(bad),bad
                sdk.delete_object(Bucket=bucket,Key=key)
                bad=integrity(storage)
                assert bad["status"]=="fail" and "MISSING_BINARY" in codes(bad),bad
            finally:
                put(key,original)
            orphan=storage.prefix+"/blobs/assets/"+"0"*64
            pending=storage.prefix+"/system/jobs/transactions/"+str(uuid4())+".json"
            try:
                put(orphan,b"orphan")
                report=integrity(storage)
                assert report["status"]=="pass" and "ORPHAN_PHYSICAL_OBJECT" in codes(report)
                put(pending,b"{}")
                report=integrity(storage)
                assert report["status"]=="fail" and "PENDING_JOURNAL" in codes(report)
            finally:
                sdk.delete_object(Bucket=bucket,Key=orphan)
                sdk.delete_object(Bucket=bucket,Key=pending)
        assert_source_unchanged("after original/journal fault restoration")
        # Force a real source mutation between two independent scan views.
        from app.storage import maintenance
        original_scan=maintenance.scan
        if settings.storage_mode=="sql":
            from sqlalchemy import select,update
            from app.storage.sql import models as m
            with storage.engine.connect() as conn:
                saved=conn.execute(select(m.projects).where(m.projects.c.id==pid)).mappings().one()
            def mutate():
                with storage.engine.begin() as conn:
                    conn.execute(update(m.projects).where(m.projects.c.id==pid)
                                 .values(description="drift fixture",revision=saved["revision"]+1))
            def restore():
                with storage.engine.begin() as conn:
                    conn.execute(update(m.projects).where(m.projects.c.id==pid)
                                 .values(description=saved["description"],revision=saved["revision"],
                                         updated_at=saved["updated_at"]))
                    # Explicit updated_at suppresses Column.onupdate; a raw
                    # fixture must restore every changed field, not only revision.
                    restored=conn.execute(select(m.projects).where(m.projects.c.id==pid)).mappings().one()
                    assert dict(restored)==dict(saved), "SQL drift fixture did not restore exact project row"
        else:
            drift_key=storage.prefix+"/blobs/assets/"+"1"*64
            def mutate():
                storage.client.put_object(Bucket=storage.bucket,Key=drift_key,Body=b"drift")
            def restore():
                storage.client.delete_object(Bucket=storage.bucket,Key=drift_key)
        calls=[]
        def changing(*args,**kwargs):
            result=original_scan(*args,**kwargs)
            if not calls:
                mutate()
            calls.append(1)
            return result
        try:
            with monkeypatch.context() as p:
                p.setattr(maintenance,"scan",changing)
                report=integrity(storage)
                assert report["status"]=="inconclusive" and "SOURCE_CHANGED" in codes(report),report
        finally:
            restore()
        assert_source_unchanged("after drift restoration")
        assert not (tmp_path/"bad-backup").exists()
        with monkeypatch.context() as p:
            from types import SimpleNamespace
            p.setattr(shutil,"disk_usage",lambda *_: SimpleNamespace(total=100,used=100,free=0))
            with pytest.raises(BackupError,match="SOURCE_INTEGRITY_FAILED"):
                export_backup(storage,tmp_path/"disk-full",offline_confirmed=True)
        assert not (tmp_path/"disk-full").exists()
        assert_source_unchanged("after disk-full refusal")
        assert offline(storage)["source_sha256"]==before["source_sha256"]
        # Interrupt before publication; no partial final path and no staging leak.
        def stop():
            raise KeyboardInterrupt()
        with pytest.raises(KeyboardInterrupt):
            export_backup(storage,tmp_path/"interrupted",offline_confirmed=True,checkpoint=stop)
        assert not (tmp_path/"interrupted").exists()
        assert not list(tmp_path.glob(".idm-incomplete-*"))
        assert_source_unchanged("after interrupted export")
        print("STAGE6 F-G SOURCE RESTORATION PASS - exact canonical files and graph SHA",flush=True)
    finally:
        storage.close()
    if large:
        # Actual valid TIFF with trailing bytes to exact 128 MiB; upload via
        # production HTTP path, then scan and back up through the provider.
        with TestClient(create_app(settings)) as client:
            active=client.get(API+"/projects",headers=auth).json()["items"][0]["id"]
            source=tmp_path/"128MiB.tiff"
            with source.open("wb") as stream:
                Image.new("I;16",(32,32),1234).save(stream,format="TIFF")
                stream.truncate(128*1024*1024)
            digest=sha256()
            with source.open("rb") as stream:
                while block:=stream.read(CHUNK):
                    digest.update(block)
            with source.open("rb") as stream:
                uploaded=client.post(f"{API}/projects/{active}/assets",headers=auth,
                         files={"file":("128MiB.tiff",stream,"image/tiff")})
            assert uploaded.status_code==201,uploaded.text
        storage=backend_factory()
        try:
            root=tmp_path/"backup-large"
            manifest,report=export_backup(storage,root,offline_confirmed=True)
            path=root/blob_path(digest.hexdigest())
            assert path.stat().st_size==128*1024*1024
            assert verify_backup(root)["graph_sha256"]==report["source_sha256"]
            print("STAGE6 G LARGE BACKUP PASS bytes=134217728 sha256="+digest.hexdigest(),flush=True)
        finally:
            storage.close()
    print("STAGE6 F-G INVENTORY BACKUP PASS - online report, offline graph, archived records, corruption, exact bytes, deep verify, interruption",flush=True)
