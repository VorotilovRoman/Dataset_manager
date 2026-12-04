"""Final dataset security and real persisted S3 recovery checks."""
import json
from uuid import uuid4

import pytest

from tests.integration.test_asset_api import API, AUTH, make_client, make_image
from tests.integration.test_dataset_publication import _unannotated, _command, _publish
from tests.integration.test_dataset_closeout import get


def exercise_security(client):
    pid, aid, did, url = _unannotated(client)
    parent = f"{API}/datasets/{did}"
    before = get(client, url)
    before_parent = get(client, parent)
    before_items = get(client, url + "/items")
    before_stats = get(client, url + "/stats")
    command = _command(before["revision"], True)
    routes = [
        ("GET", f"{API}/projects/{pid}/datasets", None),
        ("POST", f"{API}/projects/{pid}/datasets", {"name":"Forbidden"}),
        ("GET", parent, None),
        ("PATCH", parent, {"expected_revision":before_parent["revision"],"name":"Forbidden"}),
        ("DELETE", parent + f'?expected_revision={before_parent["revision"]}', None),
        ("GET", parent+"/versions", None),
        ("POST", parent+"/versions", {"expected_revision":before_parent["revision"]}),
        ("GET", url, None),
        ("GET", url+"/items", None),
        ("GET", url+"/stats", None),
        ("PUT", url+"/items", {"expected_revision":before["revision"],"items":[]}),
        ("POST", url+"/split", {"expected_revision":before["revision"],"train":100,"val":0,"test":0,"seed":"42"}),
        ("POST", url+"/validate", {"expected_revision":before["revision"],"allow_unannotated":True}),
        ("POST", url+"/publish", command),
    ]
    for method, path, payload in routes:
        for headers in ({}, {"Authorization":"Bearer invalid-stage5-token"}):
            result = client.request(method, path, headers=headers, **({"json":payload} if payload is not None else {}))
            assert result.status_code == 401, (method, path, result.status_code)
            assert "invalid-stage5-token" not in result.text
            assert isinstance(result.json().get("error"),dict)
    for path, method, payload in (
        (url+"/items","PUT",{"expected_revision":True,"items":[]}),
        (url+"/items","PUT",{"expected_revision":before["revision"],"items":before_items["items"],"state":"published"}),
        (url+"/publish","POST",{**command,"allow_unannotated":"true"}),
        (url+"/publish","POST",{**command,"classes_snapshot":[]}),
        (url+"/split","POST",{"expected_revision":before["revision"],"train":100,"val":0,"test":0,"seed":"9223372036854775808"}),
        (parent,"PATCH",{"expected_revision":before_parent["revision"],"project_id":str(uuid4())}),
    ):
        response=client.request(method,path,headers=AUTH,json=payload)
        assert response.status_code==422,(method,path,response.status_code,response.text)
    malformed=client.post(url+"/publish",headers={**AUTH,"Content-Type":"application/json"},content=b'{"operation_id":')
    assert malformed.status_code==422 and malformed.json()["error"]["code"]=="VALIDATION_ERROR"
    for suffix in ("/items?limit=101","/items?offset=-1"):
        assert client.get(url+suffix,headers=AUTH).status_code==422
    unknown=f"{API}/dataset-versions/{uuid4()}"
    for suffix in ("","/items","/stats"):
        assert client.get(unknown+suffix,headers=AUTH).status_code==404
    assert get(client,url)==before and get(client,parent)==before_parent
    assert get(client,url+"/items")==before_items and get(client,url+"/stats")==before_stats
    published=_publish(client,url,command)
    assert published.status_code==200,published.text
    frozen=published.json()
    # The current API exposes unlink only. Verify there is no physical
    # delete route for a pinned asset/version (future GC remains Stage 6).
    for path in (f"{API}/assets/{aid}",url):
        assert client.delete(path,headers=AUTH).status_code==405
    assert client.delete(f"{API}/projects/{pid}/assets/{aid}",headers=AUTH).status_code==204
    assert get(client,url)==frozen
    assert client.get(f"{API}/assets/{aid}/file",headers=AUTH).content==make_image()
    print("STAGE5 DATASET SECURITY AND PINNED HISTORY PASS",flush=True)


def exercise_real_s3_corruption(factory, direct, bucket, prefix, monkeypatch):
    def raw(key):
        body=direct.get_object(Bucket=bucket,Key=key)["Body"]
        try:
            return body.read()
        finally:
            body.close()
    def put(key,value):
        direct.put_object(Bucket=bucket,Key=key,Body=value,ContentType="application/json")
    def snapshot():
        result={}
        pager=direct.get_paginator("list_objects_v2")
        for page in pager.paginate(Bucket=bucket,Prefix=prefix+"/"):
            for entry in page.get("Contents",[]):
                result[entry["Key"]]=(entry["ETag"],entry["Size"])
        return result
    def reject(key, damaged, expected_exception):
        put(key,damaged)
        before=snapshot()
        with pytest.raises(expected_exception):
            with factory():
                pytest.fail("Corrupt persistent S3 state accepted")
        assert snapshot()==before and raw(key)==damaged

    with factory() as client:
        _,aid,did,url=_unannotated(client)
        command=_command(2,True)
        response=_publish(client,url,command)
        assert response.status_code==200,response.text
        frozen=response.json()
        items=get(client,url+"/items")
        summary=get(client,url+"/stats")
        key=client.app.state.datasets._record_key(did)
    correct=raw(key)
    broken=json.loads(correct)
    broken["versions"][0]["items"][0]["split"]="test"
    try:
        reject(key,json.dumps(broken).encode(),ValueError)
        broken=json.loads(correct)
        broken["versions"][0]["dataset_id"]=str(uuid4())
        reject(key,json.dumps(broken).encode(),ValueError)
    finally:
        put(key,correct)
    with factory() as client:
        assert get(client,url)==frozen and get(client,url+"/items")==items
        assert get(client,url+"/stats")==summary
        assert client.get(f"{API}/assets/{aid}/file",headers=AUTH).content==make_image()
        # Persist a genuine publication intent, then fail before record write.
        _,aid2,did2,url2=_unannotated(client)
        command2=_command(2,True)
        repo=client.app.state.datasets
        before_record=get(client,url2)
        s3=repo.client
        actual=s3.put_object
        fired=[]
        def fail(**kwargs):
            if "/records/datasets/" in kwargs["Key"]:
                fired.append(kwargs["Key"])
                raise OSError("controlled post-intent failure")
            return actual(**kwargs)
        with monkeypatch.context() as patch:
            patch.setattr(s3,"put_object",fail)
            result=_publish(client,url2,command2)
            assert result.status_code==503 and result.json()["error"]["code"]=="DATASET_WRITE_UNCERTAIN"
        assert len(fired)==1
        pending=repo._keys("system/datasets/transactions/")
        assert len(pending)==1
        intent_key=pending[0]
        record_key=repo._record_key(did2)
        assert client.get(API+"/health/ready").status_code==503
    valid_intent=raw(intent_key)
    valid_record=raw(record_key)
    corrupted=json.loads(valid_intent)
    corrupted["after"]["versions"][-1]["publication"]["content_sha256"]="0"*64
    try:
        reject(intent_key,json.dumps(corrupted).encode(),ValueError)
        assert raw(record_key)==valid_record
    finally:
        put(intent_key,valid_intent)
    with factory() as client:
        recovered=get(client,url2)
        assert recovered["state"]=="published" and recovered["revision"]==before_record["revision"]+1
        assert recovered["publication"]["operation_id"]==command2["operation_id"]
        assert _publish(client,url2,command2).json()==recovered
        repo=client.app.state.datasets
        assert not repo._keys("system/datasets/transactions/")
        audits=[repo._read(k) for k in repo._keys("records/audit/")]
        assert sum(a.get("action")=="publish" and a.get("entity_id")==recovered["id"] for a in audits)==1
        assert client.get(f"{API}/assets/{aid2}/file",headers=AUTH).content==make_image()
        assert get(client,url)==frozen and get(client,url+"/stats")==summary
    print("STAGE5 REAL S3 CORRUPTION REJECTION AND RESTORE PASS",flush=True)


def test_sqlite_stage5_security(tmp_path):
    with make_client(tmp_path) as client:
        exercise_security(client)
