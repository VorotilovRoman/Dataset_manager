"""Real HTTP dataset workload: small unique PNGs, historical annotation pins,
30 timed reads, validation, actual publication and process restart.

Never operates on an existing database or bucket. --full selects 1000 assets;
default smoke cannot certify the observed-host gate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import shutil
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from PIL import Image

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_stage3_postgres_acceptance as pg
import run_stage3_minio_acceptance as silo
from run_stage3_h_provider_load import configure_provider_env, start_container, verify_empty_provider, container_snapshot
from run_stage3_load import PREFIX, clean_test_directory, git_sha, upload_png, percentile, verify_fresh_storage, print_sanitized_backend_tail
from run_stage3_react_e2e import BACKEND, _ready, _spawn, _stop, free_port, isolated_env
from stage3_h_resources import python_process_invocation, read_process_resources, sqlite_file_size

MIB = 1024*1024


def call(base, token, path, method="GET", payload=None, expected=200, raw=False):
    headers = {"Authorization":"Bearer "+token}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(base+"/api/v1"+path, method=method, headers=headers,
                      data=json.dumps(payload,separators=(",",":")).encode() if payload is not None else None)
    try:
        response = urlopen(request,timeout=180)
    except HTTPError as exc:
        response = exc
    with response:
        body = response.read(32*MIB+1)
        if response.status != expected or len(body)>32*MIB:
            raise RuntimeError(f"{method} {path.split('?')[0]}: HTTP {response.status}, expected {expected}")
        if raw:
            return body
        data = json.loads(body)
        if "revision" in data and path.startswith(("/datasets/","/dataset-versions/")):
            assert response.headers.get("ETag") == f'"rev-{data["revision"]}"'
        return data


def exercise(base,token,count,samples):
    def get(path): return call(base,token,path)
    def post(path,doc,expected=201): return call(base,token,path,"POST",doc,expected)
    pid = post("/projects",{"name":"Stage5 load","slug":"stage5-load"})["id"]
    cid = post(f"/projects/{pid}/classes",{"name":"Load defect","code":"LOAD","color_hex":"#446688","kind":"both"})["id"]
    items, facts = [], {}
    for i in range(count):
        with Image.new("RGB",(64,48),(i%256,(i//256)%256,100)) as img, BytesIO() as stream:
            img.save(stream,format="PNG")
            png = stream.getvalue()
        sha = hashlib.sha256(png).hexdigest()
        result = upload_png(base,token,pid,i,png)
        asset = result["asset"]
        aid = asset["id"]
        assert result["asset_created"] and result["link_created"] and aid not in facts
        assert asset["sha256"]==sha and asset["byte_size"]==len(png)
        state = ("unstarted","empty","annotated")[i%3]
        pin = None
        if state!="unstarted":
            sid = post("/annotation-sets",{"project_id":pid,"asset_id":aid,"name":"Load","task_kind":"mixed"})["id"]
            labels = [{"class_id":cid}] if state=="annotated" else []
            boxes = [{"id":str(uuid4()),"class_id":cid,"kind":"bbox","geometry":{"x":1,"y":2,"width":10,"height":10}}] if labels else []
            rev = post(f"/annotation-sets/{sid}/revisions",{"base_revision_id":None,"operation_id":str(uuid4()),"image_labels":labels,"objects":boxes})
            pin = rev["id"]
        items.append({"asset_id":aid,"annotation_revision_id":pin,"split":("train","val","test")[i%3]})
        facts[aid] = (sha,len(png),state)
        if (i+1)%100==0 or i+1==count:
            print(f"[STAGE5 LOAD] uploaded and pinned {i+1}/{count}",flush=True)
    d = post(f"/projects/{pid}/datasets",{"name":"Measured"})
    dpath = "/datasets/"+d["id"]
    v = post(dpath+"/versions",{"expected_revision":d["revision"]})
    vpath = "/dataset-versions/"+v["id"]
    v = call(base,token,vpath+"/items","PUT",{"expected_revision":v["revision"],"items":items})
    expected = {r["asset_id"]:r for r in items}
    def counts(rows):
        out = dict(images=len(rows),unstarted=0,empty=0,annotated=0,image_labels=0,bboxes=0,original_bytes=0)
        for row in rows:
            _,size,state = facts[row["asset_id"]]
            out[state]+=1
            out["original_bytes"]+=size
            if state=="annotated":
                out["image_labels"]+=1
                out["bboxes"]+=1
        return out
    totals = counts(items)
    splits = {s:counts([r for r in items if r["split"]==s]) for s in ("train","val","test","unassigned")}
    expected_classes = [{"class_id":cid,"images":totals["annotated"],"image_labels":totals["annotated"],"bboxes":totals["annotated"],
                         "splits":{s:{"images":row["annotated"],"image_labels":row["image_labels"],"bboxes":row["bboxes"]}
                                   for s,row in splits.items()}}]
    def check_stats(doc,version):
        assert doc["version_id"]==version["id"] and doc["revision"]==version["revision"] and doc["state"]==version["state"]
        assert doc["totals"]==totals and doc["splits"]==splits and doc["classes"]==expected_classes
    def pages(path,version):
        seen = {}
        for offset in range(0,count,100):
            doc = get(path+f"/items?limit=100&offset={offset}")
            assert doc["revision"]==version["revision"] and doc["total"]==count and doc["offset"]==offset
            for row in doc["items"]:
                assert row["asset_id"] not in seen
                seen[row["asset_id"]]=row
        assert seen==expected
    def validate(version,path):
        doc = post(path+"/validate",{"expected_revision":version["revision"],"allow_unannotated":True},200)
        assert doc["valid"] and doc["total"]==count and doc["revision"]==version["revision"]
        assert doc["annotation_counts"]=={k:totals[k] for k in ("unstarted","empty","annotated")}|{"invalid":0}
        assert doc["split_counts"]=={s:row["images"] for s,row in splits.items()}
        assert len(doc["classes_snapshot"])==1 and doc["classes_snapshot"][0]["id"]==cid
        return doc
    pages(vpath,v)
    metrics = {}
    for name,action in (("draft_stats",lambda:check_stats(get(vpath+"/stats"),v)),
                        ("validate",lambda:validate(v,vpath))):
        for _ in range(5):
            action()
        times=[]
        for _ in range(samples):
            start=time.perf_counter()
            action()
            times.append((time.perf_counter()-start)*1000)
        metrics[name]={"samples":samples,"p50_ms":round(percentile(times,50),3),
                       "p95_ms":round(percentile(times,95),3),"max_ms":round(max(times),3)}
        print("[STAGE5 LOAD]",name,json.dumps(metrics[name]),flush=True)
    # Three actual publications, not replay timings. Each next draft copies
    # the same immutable pins. Report individual write latencies, not p95.
    history=[]
    for i in range(3):
        report=validate(v,vpath)
        command={"expected_revision":v["revision"],"allow_unannotated":True,"operation_id":str(uuid4())}
        start=time.perf_counter()
        published=post(vpath+"/publish",command,200)
        elapsed=(time.perf_counter()-start)*1000
        assert published["state"]=="published" and published["revision"]==v["revision"]+1
        assert published["classes_snapshot"]==report["classes_snapshot"]
        assert published["publication"]["operation_id"]==command["operation_id"]
        assert post(vpath+"/publish",command,200)==published
        summary=get(vpath+"/stats")
        check_stats(summary,published)
        pages(vpath,published)
        history.append((vpath,published,summary))
        metrics.setdefault("publish_ms",[]).append(round(elapsed,3))
        if i<2:
            v=post(dpath+"/versions",{"expected_revision":get(dpath)["revision"]})
            assert v["state"]=="draft" and v["version_no"]==i+2
            vpath="/dataset-versions/"+v["id"]
            pages(vpath,v)
    path,version,summary=history[-1]
    for _ in range(5):
        check_stats(get(path+"/stats"),version)
    times=[]
    for _ in range(samples):
        start=time.perf_counter()
        check_stats(get(path+"/stats"),version)
        times.append((time.perf_counter()-start)*1000)
    metrics["published_stats"]={"samples":samples,"p50_ms":round(percentile(times,50),3),
                                "p95_ms":round(percentile(times,95),3),"max_ms":round(max(times),3)}
    def verify_history():
        for path,version,summary in history:
            assert get(path)==version and get(path+"/stats")==summary
            pages(path,version)
        for aid in facts:
            data=call(base,token,f"/assets/{aid}/file",raw=True)
            assert hashlib.sha256(data).hexdigest()==facts[aid][0]
    return metrics,verify_history,totals,history[-1][1]['id']


def sql_explain(database_url, version_id):
    # Use only the runner-created database. Capture actual repository SQL,
    # then obtain its plans without EXPLAIN ANALYZE or modifying production code.
    if str(BACKEND) not in sys.path:
        sys.path.insert(0,str(BACKEND))
    from sqlalchemy import create_engine, event
    from app.storage.sql.dataset_repository import SQLDatasetRepository
    from uuid import UUID
    engine=create_engine(database_url)
    statements=[]
    def capture(conn,cursor,statement,parameters,context,many):
        if statement.lstrip().lower().startswith("select"):
            statements.append((statement,parameters))
        else:
            assert not statement.lstrip().lower().startswith(("insert","update","delete"))
    try:
        event.listen(engine,"before_cursor_execute",capture)
        try:
            SQLDatasetRepository(engine).statistics(UUID(version_id))
        finally:
            event.remove(engine,"before_cursor_execute",capture)
        assert 0<len(statements)<=6, "Statistics SELECT budget exceeded"
        assert all("asset_blobs" not in s.lower() and "asset_previews" not in s.lower() for s,_ in statements)
        plans=[]
        with engine.connect() as conn:
            prefix="EXPLAIN (FORMAT JSON) " if engine.dialect.name=="postgresql" else "EXPLAIN QUERY PLAN "
            for sql,params in statements:
                rows=conn.exec_driver_sql(prefix+sql,params).all()
                assert rows, "Empty query plan"
                plans.append([list(row) for row in rows])
        print("[STAGE5 SQL EXPLAIN]",json.dumps({"select_count":len(statements),"plans":plans},default=str),flush=True)
        return {"select_count":len(statements),"plans_captured":len(plans)}
    finally:
        engine.dispose()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider",choices=("sqlite","postgres","s3"),required=True)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--full",action="store_true")
    modes.add_argument("--capacity",action="store_true",help="10,001 genuine assets; real journal capacity on S3")
    args=parser.parse_args()
    count,samples=(1000,30) if args.full else (6,5)
    docker=shutil.which("docker") if args.provider!="sqlite" else None
    if args.provider!="sqlite" and not docker:
        return 1
    token="idm-stage5-load-"+secrets.token_urlsafe(24)
    password,access,secret=secrets.token_hex(20),"idm5_"+secrets.token_hex(8),secrets.token_hex(24)
    name=("idm-stage3-h-pg-" if args.provider=="postgres" else "idm-stage3-h-silo-")+uuid4().hex[:12]
    prefix="idm/stage3h/"+uuid4().hex
    cid=backend=direct=None
    passed=False
    phase="setup"
    with tempfile.TemporaryDirectory(prefix=PREFIX,ignore_cleanup_errors=True) as folder:
        root=Path(folder).resolve()
        db=root/"load.sqlite3"
        log=root/"backend.log"
        try:
            port=free_port()
            base=f"http://127.0.0.1:{port}"
            if args.provider=="sqlite":
                env=isolated_env(db,token,port)
            else:
                pg._ensure_docker(docker)
                cid=start_container(docker,args.provider,name,password,access,secret)
                if args.provider=="postgres":
                    storage_port=pg._published_port(docker,cid)
                    pg._await_ready(docker,cid)
                else:
                    storage_port=silo._port(docker,cid)
                    silo._await_ready(docker,cid,storage_port)
                env=configure_provider_env(args.provider,db=db,token=token,api_port=port,store_port=storage_port,
                    password=password,access=access,secret=secret,bucket=name if args.provider=="s3" else "",prefix=prefix)
            def start():
                nonlocal backend
                exe,child_env=python_process_invocation(env)
                backend=_spawn([exe,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port),"--log-level","warning"],
                               cwd=BACKEND,env=child_env,log=log)
                if args.capacity:
                    # Large real S3 startup rebuild can exceed the normal 60s E2E budget.
                    from urllib.error import URLError
                    deadline=time.monotonic()+1800
                    while time.monotonic()<deadline:
                        if backend.poll() is not None:
                            raise RuntimeError("Capacity backend exited during startup")
                        try:
                            with urlopen(base+"/api/v1/health/ready",timeout=5) as response:
                                if response.status==200 and response.read(65536):
                                    break
                        except (HTTPError,URLError,OSError,TimeoutError):
                            pass
                        time.sleep(1)
                    else:
                        raise RuntimeError("Capacity backend readiness timeout")
                else:
                    _ready(base+"/api/v1/health/ready",process=backend,name="Stage5 load backend")
            start()
            if args.provider=="sqlite":
                verify_fresh_storage(base,token,backend=backend)
            else:
                verify_empty_provider(base,token,args.provider,bucket=name,prefix=prefix)
            phase="workload"
            before=read_process_resources(backend.pid)
            begin=time.perf_counter()
            if args.capacity:
                from stage5_capacity_cases import exercise as capacity
                if args.provider=="s3":
                    import boto3
                    from botocore.config import Config
                    direct=boto3.client("s3",endpoint_url=f"http://127.0.0.1:{storage_port}",
                        aws_access_key_id=access,aws_secret_access_key=secret,
                        config=Config(signature_version="s3v4",s3={"addressing_style":"path"}))
                report,verify_history=capacity(base,token,args.provider,direct=direct,bucket=name,prefix=prefix)
                after=read_process_resources(backend.pid)
                assert before and after and after["cpu_seconds"]>before["cpu_seconds"]
                report.update(git_sha=git_sha(),backend_peak_working_set_bytes=after["peak_working_set_bytes"],
                              backend_cpu_seconds=after["cpu_seconds"]-before["cpu_seconds"],
                              workload_wall_seconds=time.perf_counter()-begin)
                phase="capacity restart"
                assert _stop(backend)
                backend=None
                start()
                verify_history()
                print("[STAGE5 CAPACITY REPORT]",json.dumps(report),flush=True)
                passed=True
            else:
                metrics,verify_history,totals,version_id=exercise(base,token,count,samples)
                after=read_process_resources(backend.pid)
                wall=time.perf_counter()-begin
                assert before and after and after["cpu_seconds"]>before["cpu_seconds"] and after["peak_working_set_bytes"]>0, "Missing real process counters"
                storage=container_snapshot(docker,cid,args.provider) if cid else {"sqlite_bytes":sqlite_file_size(db)}
                explain=sql_explain(env["DATABASE_URL"],version_id) if args.provider!="s3" else None
                phase="restart"
                assert _stop(backend), "Backend failed to stop"
                backend=None
                start()
                verify_history()
                restarted=read_process_resources(backend.pid)
                assert restarted and restarted["peak_working_set_bytes"]>0
                report={"git_sha":git_sha(),"provider":args.provider,"assets":count,"original_dimensions":[64,48],
                        "totals":totals,"metrics":metrics,"versions":3,"originals_sha_verified_after_restart":count,
                        "backend_peak_working_set_bytes":after["peak_working_set_bytes"],
                        "backend_cpu_seconds":after["cpu_seconds"]-before["cpu_seconds"],
                        "restart_peak_working_set_bytes":restarted["peak_working_set_bytes"],
                        "workload_wall_seconds":wall,"provider_snapshot":storage,"sql_explain":explain,"target_certified":False}
                print("[STAGE5 LOAD REPORT]",json.dumps(report),flush=True)
                # 2s is the read-stats threshold. Validation and actual publication
                # durations are reported separately, not silently certified.
                passed=not args.full or all(metrics[k]["p95_ms"]<=2000 for k in ("draft_stats","published_stats"))
                if not passed:
                    print("[STAGE5 LOAD FAIL] statistics p95 exceeds 2000ms",flush=True)
        except Exception as exc:
            msg=str(exc)
            for private in (token,password,access,secret,str(root)):
                msg=msg.replace(private,"[REDACTED]")
            print(f"[STAGE5 LOAD FAIL] {args.provider} phase={phase}: {type(exc).__name__}: {msg[:400]}",file=sys.stderr,flush=True)
        finally:
            stopped=_stop(backend)
            if not passed:
                print_sanitized_backend_tail(log,token,root,extra_secrets=(password,access,secret))
            if direct is not None:
                direct.close()
            try:
                container=cid is None or pg._docker(docker,"stop","--time","10",cid,timeout=35).returncode==0
            except Exception:
                container=False
            cleaned=stopped and clean_test_directory(root)
    if passed and stopped and container and cleaned:
        if args.capacity:
            print(f"STAGE5 CAPACITY {args.provider.upper()} 10000/10001 PASS",flush=True)
        else:
            print(f"STAGE5 DATASET LOAD {args.provider.upper()} {'1000 ASSETS PASS' if args.full else 'SMOKE PASS - NOT ATTESTATION'}",flush=True)
        return 0
    return 1


if __name__=="__main__":
    raise SystemExit(main())
