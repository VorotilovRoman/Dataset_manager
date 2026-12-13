"""Final K workload: actual unique images, pinned revisions, verified large ZIP.

The in-process ASGI fixture uses real persistence and worker, not a transport
RSS benchmark. Process counters include the test process and backend together.
"""
from hashlib import sha256
from io import BytesIO
import json
import os
import random
import time
from uuid import uuid4
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.storage.maintenance import integrity, export_backup, scan
from app.storage.canonical_backup import BackupError, verify_backup
from app.storage.canonical_restore import restore_backup
from tests.support.stage6_h import auth, compare
from scripts.stage3_h_resources import read_process_resources

API="/api/v1"
COUNT=1000
SIDE=384
CHUNK=1024*1024


def exercise_large_export(settings, factory, tmp, monkeypatch):
    started=time.monotonic()
    before=read_process_resources(os.getpid())
    headers=auth(settings)
    expected={}
    rng=random.Random(602026)
    with TestClient(create_app(settings)) as client:
        def post(path,body,status=201):
            res=client.post(API+path,headers=headers,json=body)
            assert res.status_code==status,res.text[:500]
            return res.json()
        pid=post("/projects",{"name":"Stage6 K large export","slug":"k-"+uuid4().hex})["id"]
        cid=post(f"/projects/{pid}/classes",{"name":"Defect","code":"DEFECT","kind":"object","color_hex":"#123456"})["id"]
        items=[]
        for i in range(COUNT):
            stream=BytesIO()
            with Image.frombytes("L",(SIDE,SIDE),rng.randbytes(SIDE*SIDE)) as img:
                img.save(stream,format="PNG",compress_level=0)
            raw=stream.getvalue()
            res=client.post(f"{API}/projects/{pid}/assets",headers=headers,
                            files={"file":("same-name.png",raw,"image/png")})
            assert res.status_code==201,res.text[:500]
            aid=res.json()["asset"]["id"]
            assert aid not in expected
            sid=post("/annotation-sets",{"project_id":pid,"asset_id":aid,"name":"Pinned","task_kind":"detection"})["id"]
            pin=post(f"/annotation-sets/{sid}/revisions",{"base_revision_id":None,"operation_id":str(uuid4()),
                "image_labels":[],"objects":[{"id":str(uuid4()),"class_id":cid,"kind":"bbox",
                  "geometry":{"x":8,"y":16,"width":32,"height":48}}]})["id"]
            split=("train","val","test")[i%3]
            items.append({"asset_id":aid,"annotation_revision_id":pin,"split":split})
            expected[aid]=(sha256(raw).hexdigest(),len(raw),pin,split)
            if (i+1)%100==0:
                print(f"STAGE6 K LARGE SOURCE {i+1}/{COUNT}",flush=True)
        dataset=post(f"/projects/{pid}/datasets",{"name":"Large export"})
        version=post(f"/datasets/{dataset['id']}/versions",{"expected_revision":dataset["revision"]})
        route=f"/dataset-versions/{version['id']}"
        res=client.put(API+route+"/items",headers=headers,json={"expected_revision":version["revision"],"items":items})
        assert res.status_code==200,res.text[:500]
        pub=post(route+"/publish",{"expected_revision":res.json()["revision"],"operation_id":str(uuid4()),"allow_unannotated":False},200)
        response=client.post(API+route+"/exports",headers={**headers,"Idempotency-Key":str(uuid4())},
                             json={"expected_revision":pub["revision"]})
        assert response.status_code==202,response.text[:500]
        jid=response.json()["id"]
        deadline=time.monotonic()+1800
        while True:
            res=client.get(API+"/jobs/"+jid,headers=headers)
            assert res.status_code==200
            job=res.json()
            if job["state"]=="completed":
                break
            assert job["state"] in ("queued","running"),job
            assert time.monotonic()<deadline,"large export deadline"
            time.sleep(.25)
        artifact=job["artifact"]
        assert artifact["byte_size"]>=128*1024*1024
        output=tmp/"large-export.zip"
        # Read actual persisted job artifact through the authenticated endpoint.
        # TestClient may buffer HTTP in-process; do not call this a network or
        # constant-memory benchmark. Stream independently into a local file.
        size=0
        digest=sha256()
        with client.stream("GET",API+"/jobs/"+jid+"/download",headers=headers) as response:
            assert response.status_code==200
            assert response.headers["X-Content-SHA256"]==artifact["sha256"]
            assert int(response.headers["Content-Length"])==artifact["byte_size"]
            with output.open("xb") as out:
                for block in response.iter_bytes(chunk_size=CHUNK):
                    size+=len(block)
                    digest.update(block)
                    out.write(block)
        assert size==artifact["byte_size"] and digest.hexdigest()==artifact["sha256"]
        with ZipFile(output) as z:
            assert z.testzip() is None
            assert len(z.namelist())==len(set(z.namelist()))
            manifest=json.loads(z.read("manifest.json"))
            assert manifest["version_id"]==pub["id"] and manifest["revision"]==pub["revision"]
            assert manifest["exported_counts"]=={"train":334,"val":333,"test":333}
            assert len(manifest["items"])==COUNT
            assert {x["asset_id"] for x in manifest["items"]}==set(expected)
            assert [x["id"] for x in manifest["class_mapping"]]==[cid]
            for row in manifest["items"]:
                original_sha,n,pin,split=expected[row["asset_id"]]
                assert row["annotation_revision_id"]==pin and row["split"]==split
                assert row["skipped_reason"] is None and row["output_sha256"]==original_sha
                data=z.read(row["image_path"])
                assert len(data)==n and sha256(data).hexdigest()==original_sha
                assert row["image_path"].startswith("images/"+split+"/")
                assert row["label_path"].startswith("labels/"+split+"/")
                index,cx,cy,w,h=z.read(row["label_path"]).decode("ascii").split()
                assert index=="0"
                for actual,wanted in zip((float(cx)*SIDE,float(cy)*SIDE,float(w)*SIDE,float(h)*SIDE),(24,40,32,48)):
                    assert abs(actual-wanted)<1e-7
        assert client.get(API+route,headers=headers).json()==pub
        print(f"STAGE6 K LARGE EXPORT PASS assets={COUNT} bytes={size} sha256={digest.hexdigest()}",flush=True)
    output.unlink()
    with TestClient(create_app(settings)) as client:
        assert client.get(API+"/jobs/"+jid,headers=headers).json()["artifact"]==artifact
    storage=factory()
    try:
        # A real populated graph, including the large artifact, must survive
        # offline interruption, lowered bounds, and canonical backup.
        baseline=scan(storage).report()
        assert baseline["status"]=="pass",baseline
        from app.storage import inventory as module
        class Cancelled(Exception):
            pass
        real=module.Inventory.binary
        def interrupted(inv,*a,**kw):
            real(inv,*a,**kw)
            raise Cancelled()
        with monkeypatch.context() as patch:
            patch.setattr(module.Inventory,"binary",interrupted)
            with pytest.raises(Cancelled):
                integrity(storage)
            with pytest.raises(Cancelled):
                export_backup(storage,tmp/"cancelled",offline_confirmed=True)
        assert not (tmp/"cancelled").exists() and not list(tmp.glob(".idm-incomplete-*"))
        assert scan(storage).report()==baseline
        for field,value in (("MAX_FILES",2),("MAX_MANIFEST",64)):
            with monkeypatch.context() as patch:
                patch.setattr(module,field,value)
                report=scan(storage).report()
                assert report["status"]=="inconclusive",report
                assert {"DUPLICATE_OR_FILE_LIMIT","RECORD_MEMORY_LIMIT"} & {i["code"] for i in report["issues"]}
        assert scan(storage).report()==baseline
        print("STAGE6 K SCAN CANCEL/LIMIT PASS",flush=True)
        package=tmp/"large-backup"
        manifest,report=export_backup(storage,package,offline_confirmed=True)
        assert report==baseline
        assert verify_backup(package)["graph_sha256"]==baseline["source_sha256"]
        compare(storage,package)
        print(f"STAGE6 K LARGE BACKUP PASS files={len(manifest['files'])} graph={manifest['graph_sha256']}",flush=True)
    finally:
        storage.close()
    after=read_process_resources(os.getpid())
    assert before and after and after["peak_working_set_bytes"]>0 and after["cpu_seconds"]>before["cpu_seconds"]
    print("STAGE6 K RESOURCE REPORT "+json.dumps({"assets":COUNT,"artifact_bytes":size,
          "seconds":time.monotonic()-started,"peak_working_set_bytes":after["peak_working_set_bytes"],
          "cpu_seconds":after["cpu_seconds"]-before["cpu_seconds"],"scope":"in-process ASGI fixture",
          "target_certified":False}),flush=True)


def ambiguous_commit(target,package,monkeypatch):
    """Commit actual transaction, then inject lost *caller* acknowledgement.
    This does not emulate physical wire-level COMMIT acknowledgement loss.
    """
    from sqlalchemy.engine import Connection
    real=Connection.commit
    fired=[]
    def lost(conn):
        real(conn)
        if conn.engine is target.engine and not fired:
            fired.append(True)
            raise OSError("fixture lost caller acknowledgement after real COMMIT")
    with monkeypatch.context() as patch:
        patch.setattr(Connection,"commit",lost)
        with pytest.raises(OSError,match="lost caller acknowledgement"):
            restore_backup(target,package,offline_confirmed=True)
    assert fired==[True]
    compare(target,package)
    with pytest.raises(BackupError,match="TARGET_NOT_EMPTY"):
        restore_backup(target,package,offline_confirmed=True)
    result=restore_backup(target,package,offline_confirmed=True,resume=True)
    assert result["mode"]=="already_restored"
    compare(target,package)
    print("STAGE6 K POSTCOMMIT RECONCILIATION PASS "+target.engine.dialect.name,flush=True)
