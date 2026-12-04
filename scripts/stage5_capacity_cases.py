"""Actual 10,000-item boundary and SILO aggregate history capacity.
Called only after the shared load runner attests a fresh disposable store.
No direct fixture inserts, reduced limits, fake storage, or production data.
"""
import hashlib
import json
import time
from io import BytesIO
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from PIL import Image

from run_stage3_load import upload_png
from run_stage3_i_s3_tcp_live import s3_key_count

LIMIT = 10000
MAX_DOCUMENT = 32*1024*1024


def exercise(base,token,provider,*,direct=None,bucket=None,prefix=None,context=None):
    def call(path,method="GET",payload=None,expected=200,allow_history_limit=False,raw=False):
        headers={"Authorization":"Bearer "+token}
        if payload is not None:
            headers["Content-Type"]="application/json"
        req=Request(base+"/api/v1"+path,method=method,headers=headers,
                    data=json.dumps(payload,separators=(",",":")).encode() if payload is not None else None)
        try:
            response=urlopen(req,timeout=900)
        except HTTPError as exc:
            response=exc
        with response:
            data=response.read(MAX_DOCUMENT+1)
            assert len(data)<=MAX_DOCUMENT
            if response.status==422 and allow_history_limit:
                doc=json.loads(data)
                assert doc["error"]["code"]=="DATASET_HISTORY_LIMIT",doc["error"]["code"]
                return None
            assert response.status==expected,(method,path,response.status,expected)
            if raw:
                return data
            doc=json.loads(data)
            if "revision" in doc and path.startswith(("/datasets/","/dataset-versions/")):
                assert response.headers.get("ETag")==f'"rev-{doc["revision"]}"'
            return doc

    pid=call("/projects","POST",{"name":"Capacity","slug":"stage5-capacity"},201)["id"]
    items=[]
    digests={}
    for i in range(LIMIT+1):
        with Image.new("RGB",(16,16),(i%256,(i//256)%256,117)) as img,BytesIO() as buf:
            img.save(buf,format="PNG")
            png=buf.getvalue()
        result=upload_png(base,token,pid,i,png)
        asset=result["asset"]
        aid=asset["id"]
        digest=hashlib.sha256(png).hexdigest()
        assert result["asset_created"] and result["link_created"] and aid not in digests
        assert asset["sha256"]==digest and asset["byte_size"]==len(png)
        digests[aid]=(digest,len(png))
        items.append({"asset_id":aid,"annotation_revision_id":None,"split":("train","val","test")[i%3]})
        if (i+1)%250==0 or i==LIMIT:
            print(f"[STAGE5 CAPACITY] {provider} uploaded {i+1}/{LIMIT+1}",flush=True)
    d=call(f"/projects/{pid}/datasets","POST",{"name":"Capacity"},201)
    dp="/datasets/"+d["id"]
    v=call(dp+"/versions","POST",{"expected_revision":d["revision"]},201)
    vp="/dataset-versions/"+v["id"]
    payload={"expected_revision":v["revision"],"items":items[:LIMIT]}
    started=time.perf_counter()
    v=call(vp+"/items","PUT",payload)
    replace_ms=(time.perf_counter()-started)*1000
    assert v["revision"]==2 and v["state"]=="draft"
    canonical=sorted(items[:LIMIT],key=lambda row:row["asset_id"])
    def pages(path,version):
        seen=[]
        for offset in range(0,LIMIT,100):
            doc=call(path+f"/items?limit=100&offset={offset}")
            assert doc["revision"]==version["revision"] and doc["total"]==LIMIT
            assert doc["offset"]==offset and doc["limit"]==100
            seen.extend(doc["items"])
        assert seen==canonical
    def stats(path,version):
        doc=call(path+"/stats")
        assert doc["revision"]==version["revision"] and doc["state"]==version["state"]
        assert doc["totals"]=={"images":LIMIT,"unstarted":LIMIT,"empty":0,"annotated":0,
                              "image_labels":0,"bboxes":0,"original_bytes":sum(digests[r["asset_id"]][1] for r in canonical)}
        assert doc["classes"]==[]
        assert {k:x["images"] for k,x in doc["splits"].items()}=={
            k:sum(row["split"]==k for row in canonical) for k in ("train","val","test","unassigned")}
        return doc
    pages(vp,v)
    stats(vp,v)
    parent=call(dp)
    error=call(vp+"/items","PUT",{"expected_revision":v["revision"],"items":items},422)
    assert error["error"]["code"]=="VALIDATION_ERROR"
    assert any(e["type"]=="too_long" and "items" in e["loc"] for e in error["error"]["details"]["errors"])
    assert call(vp)==v and call(dp)==parent
    pages(vp,v)
    report=call(vp+"/validate","POST",{"expected_revision":v["revision"],"allow_unannotated":True})
    assert report["valid"] and report["total"]==LIMIT and report["annotation_counts"]["unstarted"]==LIMIT
    history=[]
    publish_ms=[]
    # For SILO, use real persisted aggregates and grow history until the
    # actual production 32 MiB before/after journal limit refuses a mutation.
    def persisted():
        body=direct.get_object(Bucket=bucket,Key=prefix+"/records/datasets/"+d["id"]+".json")["Body"]
        try:
            value=body.read(MAX_DOCUMENT+1)
        finally:
            body.close()
        assert len(value)<=MAX_DOCUMENT
        assert s3_key_count(direct,bucket,prefix+"/system/datasets/transactions/")==0
        audits=s3_key_count(direct,bucket,prefix+"/records/audit/")
        return value,audits
    refusal=None
    for _ in range(64 if provider=="s3" else 2):
        command={"expected_revision":v["revision"],"allow_unannotated":True,"operation_id":str(uuid4())}
        prior=persisted() if direct else None
        before_parent=call(dp)
        started=time.perf_counter()
        published=call(vp+"/publish","POST",command,allow_history_limit=bool(direct))
        if published is None:
            assert history and prior==persisted() and call(dp)==before_parent and call(vp)==v
            call("/health/ready")
            refusal={"phase":"publish","record_bytes":len(prior[0]),"draft_preserved":True}
            break
        elapsed=(time.perf_counter()-started)*1000
        assert published["revision"]==v["revision"]+1 and published["state"]=="published"
        assert published["publication"]["operation_id"]==command["operation_id"]
        assert call(vp+"/publish","POST",command)==published
        history.append((vp,published,stats(vp,published)))
        publish_ms.append(round(elapsed,3))
        print(f"[STAGE5 CAPACITY] {provider} version {published['version_no']} publish_ms={elapsed:.1f}",flush=True)
        if not direct and len(history)==2:
            break
        parent=call(dp)
        prior=persisted() if direct else None
        v=call(dp+"/versions","POST",{"expected_revision":parent["revision"]},201,allow_history_limit=bool(direct))
        if v is None:
            assert prior==persisted() and call(dp)==parent
            refusal={"phase":"next_draft","record_bytes":len(prior[0]),"draft_preserved":False}
            break
        vp="/dataset-versions/"+v["id"]
        assert v["state"]=="draft" and v["version_no"]==published["version_no"]+1
        # Full composition is verified on the first published version and
        # latest published/draft after restart; avoid 100 HTTP pages per clone.
        first=call(vp+"/items?limit=100")
        assert first["total"]==LIMIT and first["items"]==canonical[:100]
    assert history
    if direct:
        assert refusal is not None,"Actual history limit was not exercised"
        assert refusal["record_bytes"]>MAX_DOCUMENT//3
        call("/health/ready")
        print("[STAGE5 CAPACITY] S3 HISTORY LIMIT",json.dumps(refusal),flush=True)
    final_parent=call(dp)
    all_versions=call(dp+"/versions?limit=100")
    assert all_versions["total"]==len(history)+(1 if refusal and refusal["draft_preserved"] else 0)
    if refusal and refusal["draft_preserved"]:
        draft=(vp,v)
    else:
        draft=None
    def verify():
        assert call(dp)==final_parent and call(dp+"/versions?limit=100")==all_versions
        for path,version,summary in history:
            assert call(path)==version and call(path+"/stats")==summary
        pages(history[0][0],history[0][1])
        if len(history)>1:
            pages(history[-1][0],history[-1][1])
        if draft:
            pages(*draft)
        # Verify samples including the valid 10,001st asset rejected from composition.
        for row in (items[0],items[LIMIT//2],items[-1]):
            aid=row["asset_id"]
            assert hashlib.sha256(call("/assets/"+aid+"/file",raw=True)).hexdigest()==digests[aid][0]
        if direct:
            persisted()
    result={"provider":provider,"real_assets":LIMIT+1,"accepted_items":LIMIT,
            "rejected_items":LIMIT+1,"replace_ms":round(replace_ms,3),
            "published_versions":len(history),"history_limit":refusal,
            "sha_samples_after_restart":3,"target_certified":False}
    if context is not None:
        context.update(project_id=pid, dataset_path=dp, items=items, digests=digests,
                       history=history, draft=draft, parent=final_parent, publish_ms=publish_ms)
    return result,verify
