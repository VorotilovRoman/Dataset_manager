"""Independent HTTP/ZIP checks for real exported dataset content."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from threading import Barrier, Event
from unittest.mock import patch
from uuid import UUID, uuid4
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.jobs.yolo_export import YoloExport
from tests.support.stage6_executor import wait_state

API = "/api/v1"


def exercise_export(settings):
    auth = {"Authorization": "Bearer " + settings.api_token.get_secret_value()}
    def headers(key):
        return {**auth, "Idempotency-Key": key}

    with TestClient(create_app(settings)) as client:
        def post(route, value, expected=201, extra=None):
            response = client.post(API + route, headers=extra or auth, json=value)
            assert response.status_code == expected, response.text
            return response.json()

        pid = post("/projects", {"name": "Export corpus", "slug": "export-" + uuid4().hex})["id"]
        def klass(code, kind):
            return post(f"/projects/{pid}/classes", {"name": code, "code": code,
                       "kind": kind, "color_hex": "#123456"})["id"]
        a, b, image_class = klass("DEFECT_A", "object"), klass("DEFECT_B", "both"), klass("IMAGE", "image")
        raw = {}
        def asset(index, tiff=False):
            with Image.new("I;16" if tiff else "RGB", (12, 9),
                           1234 if tiff else (index, 40, 80)) as img, BytesIO() as stream:
                img.save(stream, format="TIFF" if tiff else "PNG")
                data = stream.getvalue()
            response = client.post(f"{API}/projects/{pid}/assets", headers=auth, files={
                "file": ("original.tiff" if tiff else "original.png", data,
                         "image/tiff" if tiff else "image/png")})
            assert response.status_code == 201, response.text
            aid = response.json()["asset"]["id"]
            raw[aid] = data
            return aid

        def pin(aid, task, labels=(), objects=()):
            sid = post("/annotation-sets", {"project_id": pid, "asset_id": aid,
                       "name": "Historical", "task_kind": task})["id"]
            revision = post(f"/annotation-sets/{sid}/revisions", {
                "base_revision_id": None, "operation_id": str(uuid4()),
                "image_labels": [{"class_id": cid} for cid in labels], "objects": list(objects)})
            return sid, revision["id"]

        positive, negative, unstarted, tiff, classification = (
            asset(1), asset(2), asset(3), asset(4, True), asset(5))
        boxes = [{"id": str(uuid4()), "class_id": cid, "kind": "bbox",
                  "geometry": {"x": x, "y": 1, "width": 4, "height": 3}}
                 for cid, x in ((a, 2), (b, 6))]
        sid, pinned = pin(positive, "mixed", [image_class], boxes)
        _, empty = pin(negative, "detection")
        _, tiff_pin = pin(tiff, "detection", objects=[{**boxes[0], "id": str(uuid4())}])
        _, classification_pin = pin(classification, "classification", [image_class])
        items = [{"asset_id": aid, "annotation_revision_id": rev, "split": split}
                 for aid, rev, split in ((positive, pinned, "train"), (negative, empty, "val"),
                     (unstarted, None, "test"), (tiff, tiff_pin, "test"),
                     (classification, classification_pin, "val"))]
        dataset = post(f"/projects/{pid}/datasets", {"name": "Export"})
        version = post(f"/datasets/{dataset['id']}/versions", {"expected_revision": dataset["revision"]})
        route = f"{API}/dataset-versions/{version['id']}"
        def replace_items(expected, values):
            result = client.put(route + "/items", headers=auth,
                                json={"expected_revision": expected, "items": values})
            assert result.status_code == 200, result.text
            return result.json()
        version = replace_items(version["revision"], items)
        command = {"expected_revision": version["revision"], "allow_draft": True, "allow_unannotated": True}
        assert client.post(route + "/exports", json=command).status_code == 401
        assert client.post(route + "/exports", headers=auth, json=command).status_code == 422
        assert client.post(route + "/exports", headers=headers("no-opt-in"),
                           json={**command, "allow_draft": False}).status_code == 422
        assert client.post(route + "/exports", headers=headers("no-null"),
                           json={**command, "allow_unannotated": False}).status_code == 422
        assert client.post(route + "/exports", headers=headers("stale"),
                           json={**command, "expected_revision": 1}).status_code == 409
        gate = Barrier(2)
        def submit():
            gate.wait(timeout=15)
            response = client.post(route + "/exports", headers=headers("draft-race"), json=command)
            assert response.status_code == 202, response.text
            job = response.json()
            assert response.headers["Location"] == f"{API}/jobs/{job['id']}"
            return job["id"]
        # Hold the actual production handler until draft and annotation
        # drift is committed. This makes execution-after-drift deterministic.
        original_run = YoloExport.run
        entered, release = Event(), Event()

        def held(self, plan, output, checkpoint):
            entered.set()
            if not release.wait(60):
                raise RuntimeError("Export test fixture timeout")
            return original_run(self, plan, output, checkpoint)

        with patch.object(YoloExport, "run", held):
            try:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = [pool.submit(submit) for _ in range(2)]
                    ids = [f.result(timeout=120) for f in futures]
                assert ids[0] == ids[1]
                assert entered.wait(30)
                assert client.get(API + "/jobs", headers=auth).json()["total"] == 1
                assert client.get(f"{API}/jobs/{ids[0]}", headers=auth).json()["state"] == "running"
                queued = client.post(route + "/exports", headers=headers("cancel-queued"), json=command)
                assert queued.status_code == 202
                qid = queued.json()["id"]
                cancelled = client.post(f"{API}/jobs/{qid}/cancel", headers=auth,
                                        json={"expected_revision": queued.json()["revision"]})
                assert cancelled.status_code == 200 and cancelled.json()["state"] == "cancelled"
                assert client.get(f"{API}/jobs/{qid}/download", headers=auth).status_code == 409
                # Mutate both draft composition and latest annotation after acceptance.
                altered = replace_items(version["revision"], items[1:])
                post(f"/annotation-sets/{sid}/revisions", {
                    "base_revision_id": pinned, "operation_id": str(uuid4()), "image_labels": [], "objects": []})
                assert client.post(route + "/exports", headers=headers("draft-race"),
                                   json=command).json()["id"] == ids[0]
                assert client.post(route + "/exports", headers=headers("draft-race"),
                                   json={**command, "allow_unannotated": False}).status_code == 409
            finally:
                release.set()

        def downloaded(job_id):
            wait_state(client.app.state.jobs, UUID(job_id), "completed")
            response = client.get(f"{API}/jobs/{job_id}/download", headers=auth)
            assert response.status_code == 200, response.text
            assert response.headers["content-type"] == "application/zip"
            assert sha256(response.content).hexdigest() == response.headers["X-Content-SHA256"]
            assert int(response.headers["Content-Length"]) == len(response.content)
            return response.content

        def inspect_zip(data, state, expected_revision):
            with ZipFile(BytesIO(data)) as archive:
                assert archive.testzip() is None
                names = archive.namelist()
                assert len(names) == len(set(names))
                assert all(not name.startswith("/") and ".." not in name.split("/") for name in names)
                manifest = json.loads(archive.read("manifest.json"))
                assert manifest["state"] == state and manifest["revision"] == expected_revision
                assert manifest["version_id"] == version["id"]
                assert manifest["exported_counts"] == {"train": 1, "val": 1, "test": 0}
                mapping = manifest["class_mapping"]
                assert [row["id"] for row in mapping] == sorted([a, b])
                assert json.loads(archive.read("data.yaml"))["names"] == [row["name"] for row in mapping]
                indexed = {row["asset_id"]: row for row in manifest["items"]}
                row = indexed[positive]
                assert row["annotation_revision_id"] == pinned and row["image_labels"] == [image_class]
                assert archive.read(row["image_path"]) == raw[positive]
                assert row["output_sha256"] == sha256(raw[positive]).hexdigest()
                assert archive.read(indexed[negative]["label_path"]) == b""
                assert archive.read(indexed[negative]["image_path"]) == raw[negative]
                by_index = {entry["index"]: entry["id"] for entry in mapping}
                expected = {box["class_id"]: box["geometry"] for box in boxes}
                lines = archive.read(row["label_path"]).decode("ascii").splitlines()
                assert len(lines) == 2
                for line in lines:
                    cid, cx, cy, w, h = line.split()
                    cx, cy, w, h = map(float, (cx, cy, w, h))
                    geometry = expected[by_index[int(cid)]]
                    for actual, wanted in zip(((cx-w/2)*12, (cy-h/2)*9, w*12, h*9),
                                              (geometry["x"], geometry["y"], geometry["width"], geometry["height"])):
                        assert abs(actual-wanted) < 1e-10
                for aid, reason in ((unstarted, "UNANNOTATED_SKIPPED"), (tiff, "UNSUPPORTED_FORMAT_SKIPPED"),
                                    (classification, "CLASSIFICATION_ONLY_SKIPPED")):
                    assert indexed[aid]["skipped_reason"] == reason
                    assert indexed[aid]["image_path"] is None and indexed[aid]["label_path"] is None
                assert len(json.loads(archive.read("warnings.json"))) >= 3

        inspect_zip(downloaded(ids[0]), "draft", version["revision"])
        version = replace_items(altered["revision"], items)
        published = client.post(route + "/publish", headers=auth, json={
            "expected_revision": version["revision"], "operation_id": str(uuid4()), "allow_unannotated": True})
        assert published.status_code == 200, published.text
        published = published.json()
        payload = {"expected_revision": published["revision"], "allow_unannotated": True}
        results = []
        for key in ("published-one", "published-two"):
            response = client.post(route + "/exports", headers=headers(key), json=payload)
            assert response.status_code == 202, response.text
            results.append((response.json()["id"], downloaded(response.json()["id"])))
        assert results[0][0] != results[1][0] and results[0][1] == results[1][1]
        inspect_zip(results[0][1], "published", published["revision"])
        assert client.get(route, headers=auth).json() == published
        original_sha = sha256(results[0][1]).hexdigest()
        # A change in policy changes the idempotency binding, explicit skip is legacy-compatible.
        def convert(key, policy):
            return client.post(route + "/exports", headers=headers(key),
                               json={**payload, "unsupported_format": policy})
        assert convert("published-one", "skip").json()["id"] == results[0][0]
        assert convert("published-one", "png").status_code == 409
        assert convert("bad-format", "bmp").status_code == 422
        for policy, suffix in (("png", ".png"), ("jpeg", ".jpg")):
            result = convert("convert-" + policy, policy)
            assert result.status_code == 202, result.text
            data = downloaded(result.json()["id"])
            with ZipFile(BytesIO(data)) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                assert manifest["policy"]["unsupported_format"] == policy
                by_id = {row["asset_id"]: row for row in manifest["items"]}
                assert archive.read(by_id[positive]["image_path"]) == raw[positive]
                assert by_id[unstarted]["skipped_reason"] == "UNANNOTATED_SKIPPED"
                assert by_id[classification]["skipped_reason"] == "CLASSIFICATION_ONLY_SKIPPED"
                row = by_id[tiff]
                assert row["converted_to"] == policy and row["skipped_reason"] is None
                assert row["original"]["sha256"] == sha256(raw[tiff]).hexdigest()
                assert row["image_path"].endswith(suffix)
                content = archive.read(row["image_path"])
                assert sha256(content).hexdigest() == row["output_sha256"]
                assert len(content) == row["output_byte_size"]
                with Image.open(BytesIO(content)) as decoded:
                    assert decoded.format == policy.upper() and decoded.size == (12, 9)
                    assert decoded.mode == "L" and decoded.getpixel((0, 0)) == 5
                box = archive.read(row["label_path"]).decode().split()
                assert list(map(float, box[1:])) == [4/12, 2.5/9, 4/12, 3/9]
                assert {"code": "IMAGE_CONVERTED", "asset_id": tiff, "format": policy} in json.loads(
                    archive.read("warnings.json"))
        assert client.get(f"{API}/assets/{tiff}/file", headers=auth).content == raw[tiff]
    with TestClient(create_app(settings)) as client:
        response = client.get(f"{API}/jobs/{results[0][0]}/download", headers=auth)
        assert response.status_code == 200 and sha256(response.content).hexdigest() == original_sha
        assert client.post(route + "/exports", headers=headers("published-one"), json=payload).json()["id"] == results[0][0]
    print("STAGE6 E YOLO EXPORT PASS - pinned draft/published, concurrent replay, original SHA, BBox, negative/skip, deterministic ZIP, reopen", flush=True)
