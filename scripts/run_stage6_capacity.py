"""Real isolated SILO Stage6 C.4, full capacity migration and measured v2 growth."""
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from uuid import uuid4

import run_stage3_postgres_acceptance as pg
import run_stage3_minio_acceptance as silo
from run_stage3_h_provider_load import configure_provider_env, start_container, verify_empty_provider, container_snapshot
from run_stage3_load import PREFIX, clean_test_directory, git_sha, print_sanitized_backend_tail
from run_stage3_react_e2e import BACKEND, _server_snapshot, _spawn, _stop, free_port
from stage3_h_resources import python_process_invocation, read_process_resources
from stage5_capacity_cases import exercise as legacy_capacity
from stage6_capacity_cases import extend_history, annotated_stats


def main():
    if len(sys.argv)!=1:
        return 2
    docker=shutil.which("docker")
    if not docker:
        return 1
    token="idm-stage6-capacity-"+secrets.token_urlsafe(24)
    password,access,secret=secrets.token_hex(20),"idm6_"+secrets.token_hex(8),secrets.token_hex(24)
    name="idm-stage3-h-silo-"+uuid4().hex[:12]
    prefix="idm/stage3h/"+uuid4().hex
    cid=process=direct=storage=None
    passed=False
    phase="setup"
    with tempfile.TemporaryDirectory(prefix=PREFIX,ignore_cleanup_errors=True) as folder:
        root=Path(folder).resolve()
        log=root/"backend.log"
        try:
            pg._ensure_docker(docker)
            cid=start_container(docker,"s3",name,password,access,secret)
            store_port=silo._port(docker,cid)
            silo._await_ready(docker,cid,store_port)
            port=free_port()
            base=f"http://127.0.0.1:{port}"
            env=configure_provider_env("s3",db=root/"forbidden.sqlite3",token=token,api_port=port,
                store_port=store_port,password=password,access=access,secret=secret,bucket=name,prefix=prefix)
            sys.path.insert(0,str(BACKEND))
            from app.core.config import Settings
            from app.storage.s3.backend import S3Backend
            from app.storage.s3.dataset_layout import legacy_hash, select_layout
            from app.storage.s3.dataset_upgrade import plan_legacy_upgrade
            from app.storage.s3.dataset_upgrade_copy import create_legacy_backup, stage_legacy_upgrade
            from app.storage.s3.dataset_upgrade_cutover import activate_legacy_upgrade
            from app.main import create_app
            from fastapi.testclient import TestClient
            settings=Settings(_env_file=None,storage_mode="s3",database_url=env["DATABASE_URL"],
                local_docker_autostart=False,local_docker_autocreate=False,s3_endpoint_url=env["S3_ENDPOINT_URL"],
                s3_bucket=name,s3_prefix=prefix,s3_access_key=access,s3_secret_key=secret,s3_region="us-east-1",
                api_token=token,app_log_level="WARNING")
            storage=S3Backend(settings)
            direct=storage.client
            def start():
                nonlocal process
                exe,child=python_process_invocation(env)
                process=_spawn([exe,"-X","faulthandler","-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port),
                                "--log-level","warning"],cwd=BACKEND,env=child,log=log)
                deadline=time.monotonic()+1800
                while time.monotonic()<deadline:
                    if process.poll() is not None:
                        raise RuntimeError("Capacity backend exited")
                    try:
                        with urlopen(base+"/api/v1/health/ready",timeout=5) as response:
                            if response.status==200 and response.read(65536):
                                return
                    except (HTTPError,URLError,OSError,TimeoutError):
                        pass
                    time.sleep(1)
                raise RuntimeError("Capacity startup timeout")
            def stop():
                nonlocal process
                if process.poll() is not None:
                    raise RuntimeError("Capacity backend exited before planned stop")
                if not _stop(process):
                    raise RuntimeError("Capacity backend did not stop")
                process=None
            phase="legacy capacity"
            start()
            verify_empty_provider(base,token,"s3",bucket=name,prefix=prefix)
            assert select_layout(storage) is None
            context={}
            started=time.perf_counter()
            old,verify=legacy_capacity(base,token,"s3",direct=direct,bucket=name,prefix=prefix,context=context)
            old_resources=read_process_resources(process.pid)
            assert old_resources and old_resources["peak_working_set_bytes"]>0
            old["wall_seconds"]=time.perf_counter()-started
            old["publish_ms"]=context["publish_ms"]
            old["process_resources"]=old_resources
            print("[STAGE6 C4 LEGACY]",json.dumps(old),flush=True)
            stop()
            phase="legacy restart regression"
            legacy_restart=time.perf_counter()
            start()
            assert select_layout(storage) is None
            verify()
            old["legacy_restart_seconds"]=time.perf_counter()-legacy_restart
            old["legacy_restart_process_resources"]=read_process_resources(process.pid)
            assert old["legacy_restart_process_resources"] and old["legacy_restart_process_resources"]["peak_working_set_bytes"]>0
            stop()
            print("STAGE6 K LEGACY CAPACITY RESTART PASS",flush=True)
            phase="offline migration"
            migration={}
            def timed(label, action):
                print("[STAGE6 C4 MIGRATION START]",label,flush=True)
                start_time=time.perf_counter()
                result=action()
                migration[label+"_seconds"]=time.perf_counter()-start_time
                print("[STAGE6 C4 MIGRATION DONE]",label,migration[label+"_seconds"],flush=True)
                return result
            plan=timed("preflight",lambda:plan_legacy_upgrade(storage))
            assert plan["counts"]["assets"]==10001 and plan["counts"]["published"]==old["published_versions"]
            assert plan["counts"]["items"]>=old["published_versions"]*10000
            backup=root/"legacy-backup"
            backup_hash=timed("backup",lambda:create_legacy_backup(storage,backup))
            staged=timed("copy",lambda:stage_legacy_upgrade(storage,backup))
            active=timed("activate",lambda:activate_legacy_upgrade(storage,backup))
            assert staged["generation"]==active["generation"]==select_layout(storage)
            frozen=legacy_hash(storage)
            migration.update(plan=plan,backup_sha256=backup_hash,process_resources=read_process_resources(os.getpid()))
            phase="migrated HTTP reopen"
            started=time.perf_counter()
            start()
            migration["http_start_seconds"]=time.perf_counter()-started
            verify()
            migration["http_process_resources"]=read_process_resources(process.pid)
            stop()
            # In-process HTTP client permits counting the actual SDK requests
            # on the active repository. No simultaneous uvicorn writer.
            def factory():
                return TestClient(create_app(settings))
            phase="v2 capacity"
            v2=extend_history(factory,token,context,direct,name,prefix)
            assert legacy_hash(storage)==frozen
            phase="1000 annotated stats"
            stats=annotated_stats(factory,token,context)
            assert legacy_hash(storage)==frozen
            resources=read_process_resources(os.getpid())
            assert resources and resources["peak_working_set_bytes"]>0
            report={"git_sha":git_sha(),"legacy":old,"migration":migration,"v2":v2,"annotated_stats":stats,
                    "test_process_resources":resources,"provider_snapshot":container_snapshot(docker,cid,"s3"),
                    "target_certified":False}
            print("[STAGE6 C4 REPORT]",json.dumps(report),flush=True)
            passed=True
        except Exception as exc:
            message=str(exc)
            for value in (token,password,access,secret,str(root)):
                message=message.replace(value,"[REDACTED]")
            print(f"[STAGE6 C4 FAIL] phase={phase} {type(exc).__name__}: {message[:500]}",file=sys.stderr,flush=True)
        finally:
            if not passed and process is not None:
                _server_snapshot("SILO backend", process, port)
            stopped=_stop(process)
            if not passed:
                print_sanitized_backend_tail(log,token,root,extra_secrets=(password,access,secret))
            if storage is not None:
                storage.close()
            try:
                removed=cid is None or pg._docker(docker,"stop","--time","10",cid,timeout=35).returncode==0
            except Exception:
                removed=False
            cleaned=stopped and clean_test_directory(root)
    if passed and stopped and removed and cleaned:
        print("STAGE6 C4 REAL SILO CAPACITY PASS",flush=True)
        return 0
    return 1


if __name__=="__main__":
    raise SystemExit(main())
