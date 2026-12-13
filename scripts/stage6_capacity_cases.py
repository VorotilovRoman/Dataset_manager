"""C.4 real S3: extend migrated capacity history and measure actual SDK I/O.

Uses HTTP ASGI TestClient with real boto3/MinIO; no fake writes, no direct
fixture insertion. All storage is the runner-created disposable namespace.
"""
import hashlib
import time
from contextlib import contextmanager
from unittest.mock import patch
from uuid import UUID, uuid4

from run_stage3_load import percentile


def api_call(api, token, path, method="GET", payload=None, expected=200, raw=False):
    options = {"headers": {"Authorization": "Bearer " + token}}
    if payload is not None:
        options["json"] = payload
    response = api.request(method, "/api/v1" + path, **options)
    assert response.status_code == expected, (method, path, response.status_code, response.text[:250])
    return response.content if raw else response.json()


@contextmanager
def measured(repo, forbidden_reads, frozen):
    sdk = repo.documents.client
    get, put, listing = sdk.get_object, sdk.put_object, sdk.list_objects_v2
    metrics = dict(get_calls=0, get_object_bytes=0, put_calls=0, put_body_bytes=0,
                   list_calls=0, listed_keys=0, journal_max_bytes=0)
    read_keys, written_keys = set(), set()

    def tracked_get(**kw):
        key = kw["Key"]
        assert key not in forbidden_reads and "/records/datasets/" not in key, "Read of unrelated published history"
        metrics["get_calls"] += 1
        read_keys.add(key)
        response = get(**kw)
        metrics["get_object_bytes"] += response["ContentLength"]
        return response

    def tracked_put(**kw):
        key = kw["Key"]
        assert key not in frozen and "/records/datasets/" not in key, "Rewriting frozen history"
        size = len(kw["Body"])
        metrics["put_calls"] += 1
        metrics["put_body_bytes"] += size
        written_keys.add(key)
        if "/system/datasets/transactions-v2/" in key:
            metrics["journal_max_bytes"] = max(metrics["journal_max_bytes"], size)
            assert size <= 65536
        return put(**kw)

    def tracked_list(**kw):
        metrics["list_calls"] += 1
        result = listing(**kw)
        metrics["listed_keys"] += len(result.get("Contents", []))
        return result

    start = time.perf_counter()
    with patch.object(sdk, "get_object", tracked_get), patch.object(sdk, "put_object", tracked_put), patch.object(sdk, "list_objects_v2", tracked_list):
        yield metrics
    metrics.update(ms=round((time.perf_counter()-start)*1000, 3),
                   distinct_read_keys=len(read_keys), distinct_written_keys=len(written_keys))
    assert metrics["journal_max_bytes"] > 0 and metrics["put_calls"] > 0


def extend_history(factory, token, context, direct, bucket, prefix):
    from app.storage.s3.dataset_v2_repository import S3DatasetV2Repository, CACHE_BYTES
    from app.storage.s3.dataset_upgrade import _hash_object
    from types import SimpleNamespace

    dp = context["dataset_path"]
    items = sorted(context["items"][:10000], key=lambda row: row["asset_id"])
    old = context["history"]
    history = list(old)
    measurements = []
    frozen = {}
    storage = SimpleNamespace(client=direct, bucket=bucket, prefix=prefix)
    with factory() as api:
        repo = api.app.state.datasets
        assert isinstance(repo, S3DatasetV2Repository)
        def call(path, method="GET", payload=None, expected=200, raw=False):
            return api_call(api, token, path, method, payload, expected, raw)
        for path, version, stats in old:
            assert call(path) == version and call(path+"/stats") == stats
            loc = repo._locators[UUID(version["id"])]
            name = repo.documents.payload_key(loc)
            frozen[name] = _hash_object(storage, name)
        assert call(dp) == context["parent"]
        draft = context["draft"]
        # 32 new publications after real v1 refusal, not simply 32 total.
        for index in range(1, 33):
            previous = history[-1][1]
            latest_key = repo.documents.payload_key(repo._locators[UUID(previous["id"])])
            row = {"v2_publication_index": index}
            if draft:
                path, version = draft
                assert call(path) == version
                draft = None
            else:
                parent = call(dp)
                with measured(repo, set(frozen)-{latest_key}, set(frozen)) as clone:
                    version = call(dp+"/versions", "POST", {"expected_revision":parent["revision"]}, 201)
                row["clone_io"] = clone
                path = "/dataset-versions/"+version["id"]
            assert version["version_no"] == previous["version_no"]+1 and version["state"] == "draft"
            command = {"expected_revision":version["revision"],"allow_unannotated":True,"operation_id":str(uuid4())}
            with measured(repo, set(frozen), set(frozen)) as publication:
                result = call(path+"/publish", "POST", command)
            row["publish_io"] = publication
            row["version_no"] = result["version_no"]
            assert result["state"] == "published" and result["revision"] == version["revision"]+1
            assert result["publication"]["operation_id"] == command["operation_id"]
            assert call(path+"/publish","POST",command) == result
            stats = call(path+"/stats")
            assert stats["totals"] == old[-1][2]["totals"]
            assert stats["splits"] == old[-1][2]["splits"] and stats["classes"] == []
            first = call(path+"/items?limit=100")
            assert first["total"] == 10000 and first["items"] == items[:100]
            history.append((path,result,stats))
            name = repo.documents.payload_key(repo._locators[UUID(result["id"])])
            frozen[name] = _hash_object(storage, name)
            assert not repo.documents.pending() and repo._cache_bytes <= CACHE_BYTES
            measurements.append(row)
            print("[STAGE6 C4 V2 IO]", row, flush=True)
        final_parent = call(dp)
        versions = call(dp+"/versions?limit=100")
        assert versions["total"] == len(history) and len(history) >= 32
        assert [v["id"] for v in versions["items"]] == [v["id"] for _,v,_ in reversed(history)]
    # Actual reopen and full pagination of earliest and latest publication.
    started = time.perf_counter()
    with factory() as api:
        startup_seconds = time.perf_counter()-started
        def call(path):
            return api_call(api, token, path)
        assert call(dp) == final_parent and call(dp+"/versions?limit=100") == versions
        for path, version, stats in history:
            assert call(path) == version and call(path+"/stats") == stats
        for path, version, _ in (history[0],history[-1]):
            seen=[]
            for offset in range(0,10000,100):
                page=call(path+f"/items?limit=100&offset={offset}")
                assert page["total"] == 10000 and page["revision"] == version["revision"]
                seen.extend(page["items"])
            assert seen == items
        for row in (context["items"][0],context["items"][5000],context["items"][-1]):
            aid=row["asset_id"]
            raw=api_call(api,token,"/assets/"+aid+"/file",raw=True)
            assert hashlib.sha256(raw).hexdigest() == context["digests"][aid][0]
        assert not api.app.state.datasets.documents.pending()
    assert all(_hash_object(storage, name) == value for name,value in frozen.items())
    # Counts and byte budgets must not scale with number of frozen publications.
    # Structural assertion above excludes unrelated published payloads; counts
    # additionally bound later operations relative to the first comparable op.
    for label in ("clone_io","publish_io"):
        rows=[m[label] for m in measurements if label in m]
        first=rows[0]
        for row in rows:
            assert row["put_calls"] <= first["put_calls"]+2
            assert row["get_calls"] <= first["get_calls"]+4
            assert row["put_body_bytes"] <= first["put_body_bytes"]*1.15+65536
            assert row["get_object_bytes"] <= first["get_object_bytes"]*1.5+2*1024*1024
            assert row["listed_keys"] <= first["listed_keys"]+4
    return {"legacy_published":len(old),"v2_new_publications":32,"total_published":len(history),
            "restart_seconds":startup_seconds,"io":measurements,
            "immutable_payload_hashes_verified":len(frozen)}


def annotated_stats(factory, token, context):
    """All 1000 actual assets carry explicit BBox and classification pins."""
    pid=context["project_id"]
    rows=[]
    with factory() as api:
        def call(path, method="GET", payload=None, expected=200):
            return api_call(api,token,path,method,payload,expected)
        cid=call(f"/projects/{pid}/classes","POST",{"name":"C4 capacity defect","code":"C4DEF",
                  "color_hex":"#446688","kind":"both"},201)["id"]
        for i,item in enumerate(context["items"][:1000]):
            aid=item["asset_id"]
            sid=call("/annotation-sets","POST",{"project_id":pid,"asset_id":aid,"name":"C4","task_kind":"mixed"},201)["id"]
            rev=call(f"/annotation-sets/{sid}/revisions","POST",
                     {"base_revision_id":None,"operation_id":str(uuid4()),"image_labels":[{"class_id":cid}],
                      "objects":[{"id":str(uuid4()),"class_id":cid,"kind":"bbox",
                                  "geometry":{"x":1,"y":2,"width":10,"height":10}}]},201)
            rows.append({**item,"annotation_revision_id":rev["id"]})
            if (i+1)%100==0:
                print(f"[STAGE6 C4 ANNOTATED] {i+1}/1000",flush=True)
        d=call(f"/projects/{pid}/datasets","POST",{"name":"C4 annotated stats"},201)
        v=call("/datasets/"+d["id"]+"/versions","POST",{"expected_revision":d["revision"]},201)
        vp="/dataset-versions/"+v["id"]
        v=call(vp+"/items","PUT",{"expected_revision":v["revision"],"items":rows})
        totals={"images":1000,"unstarted":0,"empty":0,"annotated":1000,
                "image_labels":1000,"bboxes":1000,
                "original_bytes":sum(context["digests"][row["asset_id"]][1] for row in rows)}
        def check(doc, version):
            assert doc["version_id"]==version["id"] and doc["revision"]==version["revision"]
            assert doc["state"]==version["state"] and doc["totals"]==totals
            assert len(doc["classes"])==1 and doc["classes"][0]["class_id"]==cid
            assert doc["classes"][0]["bboxes"]==1000
        def timed(version):
            for _ in range(5):
                check(call(vp+"/stats"),version)
            times=[]
            for _ in range(30):
                start=time.perf_counter()
                check(call(vp+"/stats"),version)
                times.append((time.perf_counter()-start)*1000)
            return {"samples":30,"p95_ms":round(percentile(times,95),3),"max_ms":round(max(times),3)}
        draft=timed(v)
        command={"expected_revision":v["revision"],"allow_unannotated":False,"operation_id":str(uuid4())}
        v=call(vp+"/publish","POST",command)
        published=timed(v)
        stats=call(vp+"/stats")
    with factory() as api:
        assert api_call(api,token,vp+"/stats")==stats and api_call(api,token,vp)==v
    result={"assets":1000,"totals":totals,"draft":draft,"published":published}
    print("[STAGE6 C4 ANNOTATED STATS]",result,flush=True)
    assert max(draft["p95_ms"],published["p95_ms"]) <= 2000
    return result
