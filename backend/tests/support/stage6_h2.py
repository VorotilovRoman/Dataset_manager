"""Stage6-H.2 cutover and actual process/TCP failure fixtures.

All tests use disposable databases or prefixes, never operator profiles.
"""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import load_settings
from app.main import create_app
from app.storage.canonical_backup import BackupError
from app.storage.canonical_restore import restore_backup
from app.storage.cutover import cutover, rollback, receipt, receipt_path
from app.storage.maintenance_lock import exclusive
from app.storage.maintenance import scan
from app.storage.sql.backend import SQLBackend
from app.storage.s3.backend import S3Backend
from tests.support.stage6_h import (
    auth, compare, export, fresh_sqlite, seed, s3_target,
)


def write_profile(path, settings):
    keys = ("database_url",) if settings.storage_mode == "sql" else (
        "s3_endpoint_url", "s3_bucket", "s3_prefix", "s3_region", "s3_access_key", "s3_secret_key")
    values = {"storage_mode": settings.storage_mode}
    for k in keys:
        v = getattr(settings, k)
        values[k] = v.get_secret_value() if hasattr(v, "get_secret_value") else v
    # JSON quoting is compatible with dotenv for these synthetic values.
    path.write_text("".join(k.upper()+"="+json.dumps(v)+"\n" for k,v in values.items()), encoding="utf-8")
    return path


def exercise_cutover(tmp, source_settings, target_settings, target, monkeypatch):
    import app.storage.cutover as module
    source = SQLBackend(source_settings)
    try:
        package = tmp/"package"
        export(source,package)
        sp=write_profile(tmp/"source.env",source_settings)
        tp=write_profile(tmp/"target.env",target_settings)
        root=tmp/"local"
        root.mkdir()
        with pytest.raises(BackupError,match="CUTOVER_GRAPH_MISMATCH"):
            cutover(root,package,sp,tp,offline_confirmed=True,base=source_settings)
        assert receipt(root) is None
        restore_backup(target,package,offline_confirmed=True)
        # Real managed lifespan blocks maintenance, including same-process
        # second handle. Explicit settings alone do not opt into local lock.
        with TestClient(create_app(source_settings,managed_root=root)) as client:
            assert client.get("/api/v1/health/ready").status_code==200
            with pytest.raises(BackupError,match="STORAGE_MAINTENANCE_BUSY"):
                cutover(root,package,sp,tp,offline_confirmed=True,base=source_settings)
        with exclusive(root):
            with pytest.raises(BackupError,match="STORAGE_MAINTENANCE_BUSY"):
                with TestClient(create_app(source_settings,managed_root=root)):
                    pytest.fail("backend served while maintenance lock held")
        assert receipt(root) is None
        # Failed actual lifespan check must not change the active profile.
        stale=create_app(source_settings,managed_root=root)
        def refused(_):
            raise RuntimeError("fixture startup refusal")
        with monkeypatch.context() as patch:
            patch.setattr(module,"startup_check",refused)
            with pytest.raises(RuntimeError,match="fixture startup refusal"):
                cutover(root,package,sp,tp,offline_confirmed=True,base=source_settings)
        assert receipt(root) is None
        compare(source,package)
        compare(target,package)
        real_publish=module.publish
        def refuse_replace(*_):
            raise OSError("fixture atomic replace failure")
        def held_publish(root,doc):
            with monkeypatch.context() as patch:
                patch.setattr(module.os,"replace",refuse_replace)
                real_publish(root,doc)
        with monkeypatch.context() as patch:
            patch.setattr(module,"publish",held_publish)
            with pytest.raises(OSError,match="fixture atomic replace failure"):
                cutover(root,package,sp,tp,offline_confirmed=True,base=source_settings)
        assert receipt(root) is None and not list(receipt_path(root).parent.glob(".cutover-*"))
        compare(source,package)
        compare(target,package)
        result=cutover(root,package,sp,tp,offline_confirmed=True,base=source_settings)
        assert result["state"]=="activated" and result["restart_required"]
        assert load_settings(root,source_settings).storage_mode==target_settings.storage_mode
        with pytest.raises(RuntimeError,match="Storage selection changed"):
            with TestClient(stale):
                pytest.fail("stale backend served")
        # Confirm normal managed startup routes to selected target.
        with TestClient(create_app(source_settings,managed_root=root)) as client:
            assert client.get("/api/v1/health/ready").status_code==200
            actual=client.app.state.storage
            if target_settings.storage_mode=="s3":
                assert actual.prefix==target.prefix and actual.bucket==target.bucket
            else:
                assert actual.database_url==target.database_url
            assert client.get("/api/v1/projects",headers=auth(source_settings)).status_code==200
        original=tp.read_bytes()
        try:
            tp.write_bytes(original+b"\n# changed\n")
            with pytest.raises(BackupError,match="PROFILE_CHANGED"):
                load_settings(root,source_settings)
        finally:
            tp.write_bytes(original)
        assert rollback(root,package,offline_confirmed=True)["state"]=="rolled_back"
        assert rollback(root,package,offline_confirmed=True)["state"]=="rolled_back"
        with TestClient(create_app(source_settings,managed_root=root)) as client:
            assert client.app.state.storage.database_url==source.database_url
        compare(source,package)
        compare(target,package)
        # New independent selector, same pristine target; now a real write
        # after activation must make rollback fail without switching source.
        other=tmp/"second-local"
        other.mkdir()
        cutover(other,package,sp,tp,offline_confirmed=True,base=source_settings)
        with TestClient(create_app(source_settings,managed_root=other)) as client:
            response=client.post("/api/v1/projects",headers=auth(source_settings),
                                 json={"name":"Post-cutover","slug":"post-"+uuid4().hex})
            assert response.status_code==201,response.text
        with pytest.raises(BackupError,match="CUTOVER_GRAPH_MISMATCH|CUTOVER_POST_WRITE"):
            rollback(other,package,offline_confirmed=True)
        assert receipt(other)["state"]=="activated"
        compare(source,package)
        print("STAGE6 H2 CUTOVER PASS - "+target_settings.storage_mode+
              " empty target refusal, startup/atomic publication failure, lock, stale app, profile tamper, rollback, post-write refusal",flush=True)
    finally:
        source.close()


CHILD = """
import sys,time
from pathlib import Path
from app.storage.maintenance_cli import target_settings
from app.storage.factory import make_storage_backend
from app.storage.canonical_restore import restore_backup
from app.storage.maintenance_lock import exclusive
root,profile,package,ready,kind=map(Path,sys.argv[1:])
def pause():
    ready.write_text("READY",encoding="ascii")
    while True: time.sleep(0.2)
with exclusive(root):
    backend=make_storage_backend(target_settings(profile))
    if str(kind)=="sql":
        from app.storage.sql import restore as m
        real=m.write_rows
        def held(*a,**kw):
            real(*a,**kw); pause()
        m.write_rows=held
    else:
        from app.storage.s3 import restore as m
        real=m.write
        def held(backend,key,*a,**kw):
            real(backend,key,*a,**kw)
            if key.startswith("records/projects/"): pause()
        m.write=held
    restore_backup(backend,package,offline_confirmed=True)
"""


@contextmanager
def reacquire_after_death(root, *, timeout=15):
    """Windows releases byte locks asynchronously after TerminateProcess.

    Retry only acquisition, never the body. The normal live-owner gate is
    still nonblocking. Never delete, truncate or replace the lock file.
    """
    started=time.monotonic()
    attempts=0
    with ExitStack() as stack:
        while True:
            attempts+=1
            try:
                stack.enter_context(exclusive(root))
                break
            except BackupError as exc:
                if exc.code!="STORAGE_MAINTENANCE_BUSY" or time.monotonic()-started>=timeout:
                    raise
                time.sleep(.1)
        print(f"STAGE6 H2 LOCK REACQUIRED attempts={attempts} seconds={time.monotonic()-started:.3f}",flush=True)
        yield


def kill_restore(tmp,settings,storage,package):
    profile=write_profile(tmp/"kill-target.env",settings)
    ready=tmp/"child-ready"
    root=tmp/"kill-lock"
    backend_dir=Path(__file__).resolve().parents[2]
    env={**os.environ,"PYTHONPATH":str(backend_dir),"PYTHONUNBUFFERED":"1"}
    proc=subprocess.Popen([sys.executable,"-c",CHILD,str(root),str(profile),str(package),
                           str(ready),settings.storage_mode],env=env,
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        deadline=time.monotonic()+90
        while not ready.is_file() and proc.poll() is None and time.monotonic()<deadline:
            time.sleep(.05)
        assert ready.is_file() and proc.poll() is None,"child did not reach actual write boundary"
        with pytest.raises(BackupError,match="STORAGE_MAINTENANCE_BUSY"):
            with exclusive(root):
                pytest.fail("child lock not held")
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=15)
    # A signaled process handle does not guarantee Windows has finished
    # releasing byte locks. Verify actual release within a bounded deadline.
    assert proc.returncode is not None and proc.returncode!=0
    with reacquire_after_death(root):
        if settings.storage_mode=="sql":
            inv=scan(storage)
            assert inv.report()["status"]=="pass" and inv.physical_count==0,inv.report()
        else:
            from app.storage.s3.restore import keys,INTENT
            assert INTENT in keys(storage)
            with pytest.raises(RuntimeError,match="restore pending"):
                storage.initialize()
        result=restore_backup(storage,package,offline_confirmed=True,resume=True)
        assert result["mode"]=="restored"
        compare(storage,package)
    print("STAGE6 H2 PROCESS KILL PASS "+settings.storage_mode,flush=True)


def tcp_restore(settings,package,monkeypatch):
    from botocore.exceptions import BotoCoreError,ClientError
    from app.storage.s3.restore import INTENT,keys
    endpoint=urlsplit(settings.s3_endpoint_url)
    assert endpoint.scheme=="http" and endpoint.hostname=="127.0.0.1" and endpoint.port
    assert settings.s3_bucket.startswith("idm-stage3-minio-")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3]/"scripts"))
    from stage3_i_s3_tcp_proxy import s3_fault_proxy
    phases=(("intent","PUT","/system/restore/intent.json"),
            ("original","PUT","/blobs/assets/"),
            ("record","PUT","/records/projects/"),
            ("manifest","PUT","/manifest.json"),
            ("finalize","DELETE","/system/restore/intent.json"))
    with s3_fault_proxy(endpoint.port) as (port,gate):
        for phase,method,path in phases:
            for after in (False,True):
                direct_settings=s3_target(settings)
                proxied=direct_settings.model_copy(update={"s3_endpoint_url":f"http://127.0.0.1:{port}"})
                direct=S3Backend(direct_settings)
                proxy=S3Backend(proxied)
                try:
                    assert not keys(direct)
                    if after:
                        gate.arm_after_commit(method,path_contains=path)
                    else:
                        gate.arm(method,after_bytes=0 if method=="DELETE" else 1,path_contains=path)
                    try:
                        with pytest.raises((BotoCoreError,ClientError,OSError)):
                            restore_backup(proxy,package,offline_confirmed=True)
                        assert gate.fired.is_set() and gate.snapshot().cut_count>0
                    finally:
                        evidence=gate.snapshot()
                        gate.disarm()
                    present=keys(direct)
                    if phase=="intent" and not after:
                        assert not present
                    elif phase=="finalize" and after:
                        assert INTENT not in present
                        compare(direct,package)
                    else:
                        assert INTENT in present
                        with pytest.raises(RuntimeError,match="restore pending"):
                            direct.initialize()
                    result=restore_backup(direct,package,offline_confirmed=True,resume=True)
                    assert result["mode"]==("already_restored" if phase=="finalize" and after else "restored")
                    assert INTENT not in keys(direct)
                    compare(direct,package)
                    print(f"STAGE6 H2 TCP CASE PASS phase={phase} after={after} cuts={evidence.cut_count}",flush=True)
                finally:
                    proxy.close()
                    direct.close()
    print("STAGE6 H2 TCP 10/10 PASS",flush=True)
