"""H.2.2 historical compatibility: real CRUD, old schema, exact roundtrip."""
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import json

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import insert, select, update, func, inspect

from app.main import create_app
from app.storage.canonical_backup import load_records, verify_backup
from app.storage.canonical_restore import restore_backup
from app.storage.sql import models as m
from app.storage.sql.backend import SQLBackend, BACKEND_ROOT
from app.storage.maintenance import scan
from tests.support.stage6_h import auth, seed, export, compare, fresh_sqlite, sqlite_settings

API="/api/v1"


def migrate_revision(storage, revision, *, downgrade=False):
    with storage.engine.begin() as conn:
        cfg=Config(str(BACKEND_ROOT/"alembic.ini"))
        cfg.attributes["connection"]=conn
        (command.downgrade if downgrade else command.upgrade)(cfg,revision)


def old_schema(storage):
    """Exercise actual 0009 -> 0010 with preexisting rows and sentinel."""
    migrate_revision(storage,"0009_job_blobs",downgrade=True)
    legacy=str(uuid4())
    missing=str(uuid4())
    normal=str(uuid4())
    now=datetime.now(timezone.utc)
    with storage.engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()=="0009_job_blobs"
        conn.execute(insert(m.jobs).values(id=legacy,kind="legacy_fixture",state="completed",
                                           progress=1.0,created_at=now,finished_at=now))
        for identity,actor in ((missing,"idm:canonical:absent-actor:v1"),(normal,"legacy-operator")):
            conn.execute(insert(m.audit_events).values(id=identity,actor=actor,action="legacy",
                         entity_type="fixture",entity_id=legacy,details={"historical":True},created_at=now))
        before=dict(conn.execute(select(m.jobs).where(m.jobs.c.id==legacy)).mappings().one())
    migrate_revision(storage,"head")
    with storage.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT version_num FROM schema_migrations").scalar_one()=="0010_history_compat"
        assert dict(conn.execute(select(m.jobs).where(m.jobs.c.id==legacy)).mappings().one())==before
        rows={r.id:r.actor for r in conn.execute(select(m.audit_events))}
        assert rows=={missing:None,normal:"legacy-operator"}
        assert conn.scalar(select(func.count()).select_from(m.catalog_history))==0
    with pytest.raises(RuntimeError,match="Absent audit actors"):
        migrate_revision(storage,"0009_job_blobs",downgrade=True)
    print("STAGE6 H22 SCHEMA UPGRADE PASS "+storage.engine.dialect.name,flush=True)


def historical_source(settings,tmp):
    seed(settings,tmp)
    with TestClient(create_app(settings)) as client:
        headers=auth(settings)
        def post(path,payload):
            r=client.post(API+path,headers=headers,json=payload)
            assert r.status_code==201,r.text
            return r
        slug="reuse-"+uuid4().hex
        parent=post("/domains",{"name":"Removed parent","slug":slug})
        child=post("/domains",{"name":"Removed child","slug":"child-"+uuid4().hex,
                               "parent_id":parent.json()["id"]})
        for row in (child,parent):
            assert client.delete(API+"/domains/"+row.json()["id"],
                       headers={**headers,"If-Match":row.headers["ETag"]}).status_code==204
            assert client.get(API+"/domains/"+row.json()["id"],headers=headers).status_code==404
        live=post("/domains",{"name":"Reused slug","slug":slug}).json()["id"]
        pid=post("/projects",{"name":"Historical fixture","slug":"historical-"+uuid4().hex,
                              "domain_id":live}).json()["id"]
        def upload(color):
            stream=BytesIO()
            Image.new("L",(19,17),color).save(stream,format="PNG")
            response=client.post(f"{API}/projects/{pid}/assets",headers=headers,
                         files={"file":("history.png",stream.getvalue(),"image/png")})
            assert response.status_code==201,response.text
            return response.json()["asset"]["id"]
        inactive=upload(73)
        deleted=upload(74)
        sid=post("/annotation-sets",{"project_id":pid,"asset_id":deleted,
                                    "name":"Deleted asset history","task_kind":"detection"}).json()["id"]
        rev=post(f"/annotation-sets/{sid}/revisions",{"base_revision_id":None,
                   "operation_id":str(uuid4()),"image_labels":[],"objects":[]}).json()["id"]
        link=f"/projects/{pid}/assets/{inactive}"
        assert client.delete(API+link,headers=headers).status_code==204
        assert client.delete(API+link,headers=headers).status_code==404
        assert post(link,{"display_name":"reactivated.png"}).json()["link_created"]
        assert client.delete(API+link,headers=headers).status_code==204
    storage=SQLBackend(settings)
    try:
        # No public asset-delete route: reproduce existing SQL soft-delete
        # records directly, preserving original, preview, and annotation pin.
        with storage.engine.begin() as conn:
            conn.execute(update(m.assets).where(m.assets.c.id==deleted).values(deleted_at=datetime.now(timezone.utc)))
        report=scan(storage)
        assert report.report()["status"]=="pass",report.report()
        r=report.records
        assert r["domains"][parent.json()["id"]]["tombstone"]
        assert r["domains"][child.json()["id"]]["parent_id"]==parent.json()["id"]
        assert r["project_assets"][pid+"_"+inactive]["active"] is False
        assert r["project_assets"][pid+"_"+inactive]["display_name"]=="reactivated.png"
        assert r["assets"][deleted]["deleted_at"] is not None
        assert r["annotation_revisions"][rev]["set_id"]==sid
        assert len(r["legacy_jobs"])==1
        assert any(a["actor"] is None for a in r["audit"].values())
        with pytest.raises(RuntimeError,match="Historical catalog records"):
            migrate_revision(storage,"0009_job_blobs",downgrade=True)
        root=tmp/"historical-backup"
        export(storage,root)
    finally:
        storage.close()
    return root


def verify_visibility(settings,package):
    manifest=verify_backup(package)
    r=load_records(package,manifest["files"])
    deleted=next(x["id"] for x in r["assets"].values() if x["deleted_at"])
    inactive=next(x for x in r["project_assets"].values() if not x["active"])
    pid,aid=inactive["project_id"],inactive["asset_id"]
    with TestClient(create_app(settings)) as client:
        headers=auth(settings)
        def get(path):
            return client.get(API+path,headers=headers)
        for row in r["domains"].values():
            assert get("/domains/"+row["id"]).status_code==(404 if row["tombstone"] else 200)
        assert get("/assets/"+deleted).status_code==404
        assert get("/assets/"+deleted+"/metadata").status_code==404
        assert get("/assets/"+deleted+"/file").status_code==404
        for row in r["annotation_sets"].values():
            if row["asset_id"]==deleted:
                assert get("/annotation-sets/"+row["id"]).status_code==404
                for revision in r["annotation_revisions"].values():
                    if revision["set_id"]==row["id"]:
                        assert get("/annotation-revisions/"+revision["id"]).status_code==404
        page=get(f"/projects/{pid}/assets")
        assert page.status_code==200 and aid not in {x["asset"]["id"] for x in page.json()["items"]},page.text
        assert get("/assets/"+aid).status_code==200
        assert client.post(f"{API}/projects/{pid}/assets/{deleted}",headers=headers,json={}).status_code==404
        from app.storage.canonical_backup import blob_path
        data=(package/blob_path(r["assets"][deleted]["facts"]["sha256"])).read_bytes()
        response=client.post(f"{API}/projects/{pid}/assets",headers=headers,
                             files={"file":("history.png",data,"image/png")})
        assert response.status_code==409,response.text
        for row in r["legacy_jobs"].values():
            assert get("/jobs/"+row["id"]).status_code==404
        for row in r["jobs"].values():
            assert get("/jobs/"+row["id"]).status_code==200
            if row["artifact"]:
                from hashlib import sha256
                a=get("/jobs/"+row["id"]+"/download")
                assert a.status_code==200 and sha256(a.content).hexdigest()==row["artifact"]["sha256"]


def historical_roundtrip(settings,target,package,tmp,label):
    result=restore_backup(target,package,offline_confirmed=True,dry_run=True)
    assert result["mode"]=="dry_run"
    assert restore_backup(target,package,offline_confirmed=True)["mode"]=="restored"
    compare(target,package)
    verify_visibility(settings,package)
    compare(target,package)
    out=tmp/"roundtrip"
    export(target,out)
    assert verify_backup(out)["graph_sha256"]==verify_backup(package)["graph_sha256"]
    with fresh_sqlite(tmp/"roundtrip.sqlite3") as (ts,sql):
        restore_backup(sql,out,offline_confirmed=True)
        compare(sql,package)
        verify_visibility(ts,package)
        compare(sql,package)
    print("STAGE6 H22 HISTORY ROUNDTRIP PASS "+label,flush=True)


def sqlite_source(tmp):
    settings=sqlite_settings(tmp/"source.sqlite3")
    storage=SQLBackend(settings)
    try:
        storage.initialize()
        old_schema(storage)
    finally:
        storage.close()
    return settings,historical_source(settings,tmp)


def repeated_cutover(tmp, source_settings, target_settings, package, monkeypatch):
    from app.storage.cutover import cutover,rollback,receipt
    from app.core.config import load_settings
    from tests.support.stage6_h2 import write_profile
    from app.storage.canonical_backup import BackupError
    root=tmp/"selector"
    root.mkdir()
    src=write_profile(tmp/"source.env",source_settings)
    dst=write_profile(tmp/"target.env",target_settings)
    assert cutover(root,package,src,dst,offline_confirmed=True,base=source_settings)["state"]=="activated"
    first=receipt(root)
    with pytest.raises(BackupError,match="ACTIVE_SOURCE_MISMATCH"):
        cutover(root,package,src,dst,offline_confirmed=True,base=source_settings)
    assert receipt(root)==first
    # A second verified switch must use the effective active profile.
    assert cutover(root,package,dst,src,offline_confirmed=True,base=source_settings)["state"]=="activated"
    second=receipt(root)
    assert second["source"]==first["target"] and second["target"]==first["source"]
    with TestClient(create_app(source_settings,managed_root=root)) as client:
        assert client.app.state.storage.database_url==source_settings.database_url
    # Failure to reach either store cannot establish absence of post-switch
    # writes. Refuse automatic rollback, preserving current pointer.
    from app.storage import cutover as module
    with monkeypatch.context() as p:
        def unavailable(*a,**k):
            raise OSError("fixture unreachable target")
        p.setattr(module,"view",unavailable)
        with pytest.raises(OSError,match="unreachable target"):
            rollback(root,package,offline_confirmed=True)
    assert receipt(root)==second
    assert rollback(root,package,offline_confirmed=True)["state"]=="rolled_back"
    assert load_settings(root,source_settings).storage_mode==target_settings.storage_mode
    # A rolled-back receipt is also eligible for a new verified cutover.
    assert cutover(root,package,dst,src,offline_confirmed=True,base=source_settings)["state"]=="activated"
    print("STAGE6 H22 REPEATED CUTOVER PASS - active/rolled back receipts, stale source and unavailable rollback refusal",flush=True)


def pg_tcp_rollback(settings, target, package, monkeypatch):
    """Loopback relay; sever real PG socket after writes and before COMMIT."""
    import socket
    import socketserver
    import select as socket_select
    import threading
    from contextlib import suppress
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import SQLAlchemyError, OperationalError
    from app.storage.sql import restore as module
    from app.storage.canonical_restore import restore_backup

    url=make_url(settings.database_url)
    assert url.host in ("127.0.0.1","localhost") and url.port
    assert url.database=="idm_stage1_ci" and url.username=="idm_ci"
    active=set()
    lock=threading.Lock()
    stopped=threading.Event()
    cuts=[]
    class Relay(socketserver.BaseRequestHandler):
        def handle(self):
            peer=None
            try:
                peer=socket.create_connection(("127.0.0.1",url.port),timeout=5)
                with lock:
                    active.add(self.request); active.add(peer)
                while not stopped.is_set():
                    ready,_,_=socket_select.select([self.request,peer],[],[],.2)
                    for sock in ready:
                        data=sock.recv(65536)
                        if not data:
                            return
                        (peer if sock is self.request else self.request).sendall(data)
            except OSError:
                pass
            finally:
                with lock:
                    active.discard(self.request)
                    if peer is not None:
                        active.discard(peer)
                if peer is not None:
                    peer.close()
    class Server(socketserver.ThreadingTCPServer):
        daemon_threads=True
    def cut():
        with lock:
            sockets=list(active)
            assert len(sockets)>=2,"No real PostgreSQL connection to cut"
            stopped.set()
            for sock in sockets:
                with suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)
            cuts.append(len(sockets))
    server=Server(("127.0.0.1",0),Relay)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    proxied=settings.model_copy(update={"database_url":url.set(host="127.0.0.1",port=server.server_address[1]).render_as_string(hide_password=False)})
    storage=SQLBackend(proxied)
    real=module.write_rows
    def injected(conn,pkg):
        real(conn,pkg)
        # ACCESS EXCLUSIVE locks acquired by restore must fence a competing
        # direct client even if it does not cooperate with the local OS lock.
        with pytest.raises(OperationalError) as exc:
            with target.engine.begin() as outsider:
                outsider.exec_driver_sql("SET LOCAL lock_timeout='200ms'")
                outsider.execute(insert(m.domains).values(id=str(uuid4()),name="Competing writer",slug="competing"))
        assert getattr(exc.value.orig,"sqlstate",None)=="55P03"
        print("STAGE6 H22 PG WRITER FENCE PASS",flush=True)
        cut()
    try:
        with monkeypatch.context() as p:
            p.setattr(module,"write_rows",injected)
            with pytest.raises(SQLAlchemyError):
                restore_backup(storage,package,offline_confirmed=True)
        assert cuts and stopped.is_set()
    finally:
        storage.close()
        stopped.set()
        server.shutdown();server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()
    # The server may finish rollback asynchronously after TCP disconnect.
    # A new direct restore obtains the real table lock before inserting.
    assert scan(target).report()["status"]=="pass"
    assert scan(target).physical_count==0
    assert restore_backup(target,package,offline_confirmed=True,resume=True)["mode"]=="restored"
    compare(target,package)
    print("STAGE6 H22 PG TCP ROLLBACK PASS - real sockets cut before COMMIT, empty rollback and exact restore",flush=True)
