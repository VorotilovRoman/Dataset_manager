"""Deterministic Stage4 annotated catalogue and revision load on an isolated HTTP store."""
from __future__ import annotations

import json
import time
from urllib.parse import urlencode
from uuid import uuid4

from run_stage3_load import json_request, request, percentile


def exercise(base, token, project, ordered_ids, iterations, *, full):
    def get(path):
        return json_request(base, token, path)
    def post(path, doc):
        status, raw = request(base, token, path, method="POST",
                              payload=json.dumps(doc, separators=(",", ":")).encode(),
                              limit=32*1024*1024)
        if status != 201:
            raise RuntimeError(f"Expected fresh annotation write, got {status}")
        return json.loads(raw)
    def create_class(code):
        return post(f"/api/v1/projects/{project}/classes", {
            "code": code, "name": code, "color_hex": "#446688", "kind": "both"
        })["id"]
    def create_set(aid, name):
        return post("/api/v1/annotation-sets", {
            "project_id": project, "asset_id": aid, "name": name, "task_kind": "mixed"
        })["id"]
    def append(sid, prior, labels, objects):
        return post(f"/api/v1/annotation-sets/{sid}/revisions", {
            "base_revision_id": prior, "operation_id": str(uuid4()),
            "image_labels": [{"class_id": cid} for cid in labels], "objects": objects
        })
    def object_(cid):
        return {"id": str(uuid4()), "class_id": cid, "kind": "bbox",
                "geometry": {"x": 1, "y": 2, "width": 10, "height": 10}}
    classes = [create_class(code) for code in ("LOAD_A", "LOAD_B")]
    expected = {state: set() for state in ("unstarted", "empty", "annotated")}
    expected_class = {cid: set() for cid in classes}
    summaries = {}
    history_aid = ordered_ids[-1]
    for i, aid in enumerate(ordered_ids):
        state = ("unstarted", "empty", "annotated")[i % 3]
        sets = saved = 0
        if state != "unstarted":
            sid = create_set(aid, "Main")
            sets = saved = 1
            if state == "empty":
                append(sid, None, [], [])
            else:
                cid = classes[(i // 3) % 2]
                append(sid, None, [cid], [object_(cid)])
                expected_class[cid].add(aid)
                if i % 5 == 2:
                    sid = create_set(aid, "Second")
                    append(sid, None, [classes[1]], [])
                    expected_class[classes[1]].add(aid)
                    sets += 1
                    saved += 1
        expected[state].add(aid)
        summaries[aid] = {"state": state, "set_count": sets, "saved_set_count": saved}
        if (i + 1) % 100 == 0 or i + 1 == len(ordered_ids):
            print(f"[STAGE4 LOAD] Annotated fixture {i+1}/{len(ordered_ids)}", flush=True)
    # Separate history set on an existing image; account for its effect on current summaries.
    sid = create_set(history_aid, "History")
    old_state = summaries[history_aid]["state"]
    expected[old_state].remove(history_aid)
    expected["annotated"].add(history_aid)
    expected_class[classes[0]].add(history_aid)
    summaries[history_aid]["state"] = "annotated"
    summaries[history_aid]["set_count"] += 1
    summaries[history_aid]["saved_set_count"] += 1
    prior = None
    checkpoints = {}
    start = time.perf_counter()
    history_size = 100 if full else 20
    for n in range(1, history_size + 1):
        rev = append(sid, prior, [classes[0]], [])
        assert rev["revision_no"] == n and rev["parent_revision_id"] == prior
        prior = rev["id"]
        if n in (1, 20, 100):
            checkpoints[n] = rev
            page = get(f"/api/v1/annotation-sets/{sid}/revisions?limit=100")
            assert page["total"] == n and len(page["items"]) == n
            assert page["items"][0]["id"] == prior
            for earlier in checkpoints.values():
                assert get(f"/api/v1/annotation-revisions/{earlier['id']}") == earlier
    history_seconds = time.perf_counter() - start
    # Full gate persists both maximum label and object cardinalities together.
    # Separate class creation is excluded from append/read timing, included in
    # total load wall/CPU/RSS. Only two classes are needed for diagnostic smoke.
    label_count = 1000 if full else 2
    object_count = 10000 if full else 100
    labels = classes + [create_class(f"LOAD_EXTRA_{i:04d}") for i in range(label_count - 2)]
    expected_class[classes[1]].add(history_aid)
    objects = [object_(classes[0]) for _ in range(object_count)]
    start = time.perf_counter()
    maximum = append(sid, prior, labels, objects)
    assert maximum["object_count"] == object_count and maximum["revision_no"] == history_size + 1
    assert maximum["image_label_count"] == label_count
    assert {row["class_id"] for row in maximum["image_labels"]} == set(labels)
    status, raw = request(base, token, f"/api/v1/annotation-revisions/{maximum['id']}", limit=32*1024*1024)
    assert status == 200 and json.loads(raw) == maximum
    assert {row["id"] for row in maximum["objects"]} == {row["id"] for row in objects}
    max_seconds = time.perf_counter() - start
    for earlier in checkpoints.values():
        assert get(f"/api/v1/annotation-revisions/{earlier['id']}") == earlier

    route = f"/api/v1/projects/{project}/assets?"
    scenarios = [("unfiltered", {}, set(ordered_ids))]
    scenarios += [(state, {"annotation_state": state}, ids) for state, ids in expected.items()]
    scenarios += [("class_" + str(i), {"class_id": cid}, expected_class[cid]) for i, cid in enumerate(classes)]
    scenarios += [("combined", {"class_id": classes[0], "annotation_state": "annotated",
                                "q": "stage3-h", "mime_type": "image/png"}, expected_class[classes[0]])]
    metrics = {}
    for name, filters, wanted in scenarios:
        def fetch(offset=0):
            return get(route + urlencode({**filters, "limit": 50, "offset": offset,
                                          "sort": "original_filename", "include_annotation_summary": "true"}))
        def validate(page, offset):
            assert page["total"] == len(wanted)
            assert len(page["items"]) == min(50, max(0, len(wanted)-offset))
            ids = []
            for row in page["items"]:
                aid = row["asset"]["id"]
                assert aid in wanted and row["annotation_summary"] == summaries[aid]
                ids.append(aid)
            assert len(ids) == len(set(ids))
            return ids
        seen = []
        for offset in range(0, max(1, len(wanted)), 50):
            seen += validate(fetch(offset), offset)
        assert len(seen) == len(wanted) and set(seen) == wanted
        assert seen == [aid for aid in ordered_ids if aid in wanted]
        for _ in range(5):
            validate(fetch(), 0)
        durations = []
        for _ in range(iterations):
            start = time.perf_counter()
            page = fetch()
            durations.append((time.perf_counter()-start)*1000)
            validate(page, 0)
        metrics[name] = {"total":len(wanted), "p50_ms":round(percentile(durations,50),3),
                         "p95_ms":round(percentile(durations,95),3), "max_ms":round(max(durations),3)}
        print("[STAGE4 LOAD]", name, json.dumps(metrics[name]), flush=True)
    result = {"assets":len(ordered_ids), "distribution":{k:len(v) for k,v in expected.items()},
              "metrics":metrics, "warmups":5,"samples":iterations,"page_size":50,
              "history_revisions":history_size+1,"history_append_read_seconds":round(history_seconds,3),
              "max_objects":object_count,"max_labels":label_count,"max_payload_append_read_seconds":round(max_seconds,3),
              "p95_pass":all(m["p95_ms"] <= 2000 for m in metrics.values()),
              "target_certified":False}
    print("[STAGE4 ANNOTATED LOAD]", json.dumps(result), flush=True)
    return result
